"""Read-only TW Core R4 projections. Credentials enter from a trusted host only."""

import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import SecretStr

from pharmacy_mcp.domain.models.tw_core import (
    PATIENT_TYPES,
    SYSTEMS,
    SiteCatalog,
    project,
    valid_code,
    versioned_reference,
)
from pharmacy_mcp.infrastructure.api.fhir import FHIRClient


@dataclass(frozen=True, repr=False)
class PatientGrant:
    """Host-verified, short-lived grant bound to one subject and FHIR base."""

    audience: str
    subject: str
    resources: frozenset[str]
    token: SecretStr
    expires_at: float
    catalog: SiteCatalog | None = None
    allow_medication_vread: bool = False


_grant: ContextVar[PatientGrant | None] = ContextVar("fhir_grant", default=None)


@contextmanager
def patient_scope(grant: PatientGrant) -> Iterator[None]:
    """Bind a verified grant only around one awaited trusted-host call."""
    marker = _grant.set(grant)
    try:
        yield
    finally:
        _grant.reset(marker)


def _authorize(client: FHIRClient, kind: str) -> PatientGrant:
    grant = _grant.get()
    if not (
        grant
        and grant.audience == client.base_url
        and kind in grant.resources
        and grant.expires_at > time.time()
        and (
            grant.catalog is None
            or (
                grant.catalog.audience == client.base_url
                and grant.catalog.valid_from <= time.time() < grant.catalog.expires_at
            )
        )
        and grant.token.get_secret_value()
        and re.fullmatch(r"[A-Za-z0-9.-]{1,64}", grant.subject)
    ):
        raise PermissionError("No matching patient grant")
    return grant


async def search_tw_core(
    client: FHIRClient, context: dict[str, Any], text: str, limit: int
) -> dict[str, Any]:
    """Verify capability and each returned subject. Reject mixed batches atomically."""
    kind = context["tw_core"]
    url = httpx.URL(client.base_url)
    if not (
        client.verify_tls
        and (
            url.scheme == "https" or (url.scheme == "http" and url.host == "127.0.0.1")
        )
        and client.fhir_version == "R4"
        and not url.userinfo
        and not url.query
        and not url.fragment
    ):
        raise ValueError("Invalid TW Core transport")
    expected = None
    grant = None
    if kind == "Medication":
        system = context.get("system")
        if (
            set(context) != {"tw_core", "system"}
            or not isinstance(system, str)
            or not valid_code(system, text)
        ):
            raise ValueError("Expected exact product code")
        if "Medication" not in client.medication_resources:
            raise PermissionError("Medication disabled")
        param = "code"
        expected = (system, text)
        value = SYSTEMS[system] + "|" + text
    elif (
        kind in PATIENT_TYPES and text == "medications" and set(context) == {"tw_core"}
    ):
        grant = _authorize(client, kind)
        param = "subject"
        value = "Patient/" + grant.subject
    else:
        raise ValueError("Unknown TW Core resource")
    token = grant.token.get_secret_value() if grant else None
    caps = await client.inspect_capabilities(access_token=token)
    if caps["reported_fhir_version"] != "4.0.1" or not any(
        r["resource_type"] == kind
        and "search-type" in r["interactions"]
        and any(
            p["name"] == param and p["type"] == ("token" if expected else "reference")
            for p in r["search_parameters"]
        )
        for r in caps["pharmacy_resources"]
    ):
        raise ValueError("Required R4 search was not advertised")
    if grant:
        _authorize(client, kind)
    response = await client.search_http(
        kind, {param: value, "_count": str(limit)}, access_token=token
    )
    response.raise_for_status()
    bundle = response.json()
    entries = bundle.get("entry", [])
    if (
        bundle.get("resourceType") != "Bundle"
        or bundle.get("type") != "searchset"
        or not isinstance(entries, list)
        or len(entries) > limit
    ):
        raise ValueError("Invalid search response")
    links = bundle.get("link", [])
    if not isinstance(links, list) or any(
        not isinstance(link, dict)
        or not isinstance(link.get("relation"), str)
        or not link["relation"].strip()
        or not isinstance(link.get("url"), str)
        or not link["url"].strip()
        for link in links
    ):
        raise ValueError("Invalid bundle links")
    catalog = grant.catalog if grant else None
    results: list[dict[str, Any]] = []
    pending: dict[str, list[int]] = {}
    can_read = bool(
        grant
        and grant.allow_medication_vread is True
        and "Medication" in grant.resources
        and "Medication" in client.medication_resources
        and any(
            cap["resource_type"] == "Medication" and "vread" in cap["interactions"]
            for cap in caps["pharmacy_resources"]
        )
    )
    for entry in entries:
        r = entry["resource"]
        if (
            r["resourceType"] != kind
            or entry.get("search", {}).get("mode", "match") != "match"
        ):
            raise ValueError("Unexpected entry")
        if grant and r["subject"]["reference"] != value:
            raise PermissionError("Unverified subject")
        row = project(r, kind, expected, catalog)
        if row["resolution"] == "unresolved_reference" and can_read:
            reference = r["medicationReference"]
            path = reference["reference"]
            if versioned_reference(path) and not (
                set(reference) - {"reference", "type", "display"}
            ):
                pending.setdefault(path, []).append(len(results))
        results.append(row)
    # Validate the entire page before reading any additional resources.
    if len(pending) > 4:
        raise ValueError("Too many medication references")
    for path, indices in pending.items():
        access = _authorize(client, kind)
        medication = await client.read_medication_version(
            path, access_token=access.token.get_secret_value()
        )
        _authorize(client, kind)
        resolved = project(medication, "Medication", None, catalog)
        for index in indices:
            results[index] = {**resolved, "version_checked": True}
    if grant:
        _authorize(client, kind)
    return {
        "resource_type": kind,
        "fhir_version": "4.0.1",
        "tw_core_ig": "1.0.0",
        "results": results,
        "has_next": any(x.get("relation") == "next" for x in links),
    }
