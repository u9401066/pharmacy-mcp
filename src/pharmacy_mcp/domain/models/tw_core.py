"""TW Core IG 1.0.0 medication identifiers. No inference from display text."""

import re
from collections.abc import Mapping
from functools import cached_property
from hashlib import sha256
from types import MappingProxyType
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pharmacy_mcp.domain.models.tw_core_subset import (
    CODE_VERSION,
    DISPLAY_SHA256,
    label_match,
)

ROOT = "https://twcore.mohw.gov.tw/ig/twcore"
ATC_SYSTEM = "http://www.whocc.no/atc"
SYSTEMS = {
    "fda": f"{ROOT}/CodeSystem/medication-fda-tw",
    "nhi": f"{ROOT}/CodeSystem/medication-nhi-tw",
}
PATIENT_TYPES = frozenset(
    {"MedicationRequest", "MedicationDispense", "MedicationStatement"}
)


class CodingIssue(ValueError):
    """Stable, non-retryable reason without any supplied coding or narrative."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def valid_atc(code: object) -> bool:
    return isinstance(code, str) and bool(
        re.fullmatch(r"[A-Z][0-9]{2}[A-Z]{2}[0-9]{2}", code)
    )


def valid_code(system: str, code: str) -> bool:
    pattern = {"nhi": r"[A-Z0-9]{10}", "fda": r"[\u4e00-\u9fff]+字第[0-9]{6}號"}.get(
        system
    )
    return bool(pattern and re.fullmatch(pattern, code))


class SiteEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    local: str = Field(min_length=1, max_length=128)
    target: Literal["nhi", "fda"]
    code: str


class SiteCatalog(BaseModel):
    """One trusted, versioned coding system bound to a single server."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, allow_inf_nan=False
    )
    audience: str = Field(min_length=1)
    system: str = Field(min_length=1)
    version: str = Field(min_length=1, max_length=128)
    valid_from: float
    expires_at: float
    entries: tuple[SiteEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check(self) -> Self:
        if (
            self.system in SYSTEMS.values()
            or self.system == ATC_SYSTEM
            or self.valid_from >= self.expires_at
        ):
            raise ValueError("Invalid local coding system or validity")
        if len({r.local for r in self.entries}) != len(self.entries) or any(
            not valid_code(r.target, r.code) or not r.local.strip()
            for r in self.entries
        ):
            raise ValueError("Ambiguous or invalid crosswalk")
        return self

    @cached_property
    def by_code(self) -> Mapping[str, SiteEntry]:
        return MappingProxyType({r.local: r for r in self.entries})

    @cached_property
    def fingerprint(self) -> str:
        return sha256(self.model_dump_json().encode()).hexdigest()


def versioned_reference(value: Any) -> tuple[str, str] | None:
    if not isinstance(value, str):
        return None
    match = re.fullmatch(
        r"Medication/([A-Za-z0-9.-]{1,64})/_history/([A-Za-z0-9.-]{1,64})", value
    )
    if match is None or any(part in {".", ".."} for part in match.groups()):
        return None
    return match[1], match[2]


def project(
    resource: dict[str, Any],
    kind: str,
    expected: tuple[str, str] | None,
    catalog: SiteCatalog | None = None,
) -> dict[str, Any]:
    """Generate local-only lookup candidates. Do not return subject or narrative."""
    if (
        resource.get("modifierExtension")
        or resource.get("status") == "entered-in-error"
    ):
        raise ValueError("Unsupported modifier or invalid record")
    if kind == "Medication":
        concept = resource.get("code")
    else:
        concept = resource.get("medicationCodeableConcept")
        if "medicationReference" in resource:
            if concept is not None:
                raise ValueError("Ambiguous medication choice")
            reference = resource["medicationReference"]
            if reference.get("type", "Medication") != "Medication":
                raise ValueError("Unexpected reference type")
            ref = reference["reference"]
            if not isinstance(ref, str) or not ref.startswith("#") or len(ref) < 2:
                return {"resolution": "unresolved_reference", "lookups": []}
            contained = [
                r for r in resource.get("contained", []) if r.get("id") == ref[1:]
            ]
            if len(contained) != 1 or contained[0].get("resourceType") != "Medication":
                return {"resolution": "unresolved_reference", "lookups": []}
            return project(contained[0], "Medication", None, catalog)
    identifiers: dict[str, str] = {}
    if not isinstance(concept, dict) or not isinstance(concept.get("coding", []), list):
        raise ValueError("Missing code concept")
    local = None
    atc = None
    unsupported = False
    for coding in concept.get("coding", []):
        if not isinstance(coding, dict):
            raise CodingIssue("invalid_coding")
        system = coding.get("system")
        if system == ATC_SYSTEM or system in SYSTEMS.values():
            code = coding.get("code")
            known = (
                system == SYSTEMS["fda"]
                and isinstance(code, str)
                and code in DISPLAY_SHA256
            )
            if "version" in coding and not (
                known and coding["version"] == CODE_VERSION
            ):
                raise CodingIssue("unverified_coding_version")
            if (
                known
                and "display" in coding
                and (
                    not isinstance(coding["display"], str)
                    or label_match(str(code), coding["display"]) == "display_conflict"
                )
            ):
                raise CodingIssue("display_conflict")
            if system == ATC_SYSTEM:
                if atc is not None or not valid_atc(coding.get("code")):
                    raise CodingIssue("invalid_atc")
                atc = coding["code"]
                continue
        if catalog and coding.get("system") == catalog.system:
            if coding.get("version") != catalog.version:
                return {"resolution": "unresolved_local_version", "lookups": []}
            match = catalog.by_code.get(coding.get("code", ""))
            if not match:
                return {"resolution": "unknown_local_code", "lookups": []}
            if local and match != local:
                raise ValueError("Conflicting local identifiers")
            local = match
            continue
        for key, uri in SYSTEMS.items():
            if coding.get("system") != uri:
                continue
            code = coding.get("code")
            if not isinstance(code, str) or not valid_code(key, code):
                raise CodingIssue("invalid_product_code")
            if key in identifiers:
                raise CodingIssue("duplicate_product_system")
            identifiers[key] = code
            break
        else:
            unsupported = True
    if local:
        if identifiers and identifiers != {local.target: local.code}:
            raise ValueError("Local and official coding disagree")
        identifiers[local.target] = local.code
    if expected and identifiers.get(expected[0]) != expected[1]:
        raise ValueError("Unmatched product")
    if unsupported:
        return {"resolution": "unknown_system", "lookups": []}
    if atc is not None and set(identifiers) != {"nhi"}:
        return {"resolution": "atc_requires_nhi", "lookups": []}
    nhi_context: dict[str, object] = {"nhi_exact": True}
    if atc is not None:
        nhi_context["expected_atc"] = atc
    return {
        "resolution": "candidate" if identifiers else "unknown_system",
        **({"site_catalog_sha256": catalog.fingerprint} if local and catalog else {}),
        "lookups": [
            {
                "query": code,
                "sources": ["tw-profile" if key == "fda" else "tw-nhi"],
                "system": SYSTEMS[key],
                **({"context": nhi_context} if key == "nhi" else {}),
            }
            for key, code in sorted(identifiers.items())
        ],
    }
