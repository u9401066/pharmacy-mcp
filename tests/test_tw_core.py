"""Real TCP loopback with synthetic R4 records and no hospital dependencies."""

import asyncio
import csv
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import SecretStr

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.application.services.taiwan_drug import TaiwanDrugService
from pharmacy_mcp.config import settings
from pharmacy_mcp.domain.models.tw_core import (
    ATC_SYSTEM,
    SYSTEMS,
    SiteCatalog,
    SiteEntry,
    project,
    versioned_reference,
)
from pharmacy_mcp.infrastructure.api.fhir import FHIRClient
from pharmacy_mcp.infrastructure.api.nhi import NHIClient
from pharmacy_mcp.infrastructure.api.tw_core import PatientGrant, patient_scope
from pharmacy_mcp.infrastructure.providers.builtin import (
    FHIRKnowledgeProvider,
    NHIProvider,
)
from pharmacy_mcp.infrastructure.providers.registry import ProviderRegistry
from pharmacy_mcp.infrastructure.storage import nhi_index
from pharmacy_mcp.infrastructure.storage.tw_graph import SOURCES, build_graph

PERMIT = "衛署藥製字第049719號"


def concept(system, code):
    return {
        "coding": [{"system": SYSTEMS[system], "code": code}],
        "text": "internal-note",
    }


@pytest.fixture
def loopback():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, payload, status=200):
            self.send_response(status)
            self.send_header("Content-Type", "application/fhir+json")
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        def search(self, r, links=None):
            self.respond(
                {
                    "resourceType": "Bundle",
                    "type": "searchset",
                    "entry": [{"resource": r}],
                    "link": links or [],
                }
            )

        def do_GET(self):
            url = urlsplit(self.path)
            seen.append(url.path)
            if url.path == "/r4/metadata":
                resources = []
                for kind in [
                    "Medication",
                    "MedicationRequest",
                    "MedicationDispense",
                    "MedicationStatement",
                ]:
                    param = (
                        {"name": "code", "type": "token"}
                        if kind == "Medication"
                        else {"name": "subject", "type": "reference"}
                    )
                    resources.append(
                        {
                            "type": kind,
                            "interaction": [{"code": "search-type"}]
                            + (
                                [{"code": "vread"}]
                                if kind == "Medication"
                                and self.headers.get("Authorization")
                                != "Bearer synthetic-nocap"
                                else []
                            ),
                            "searchParam": [param],
                        }
                    )
                self.respond(
                    {
                        "resourceType": "CapabilityStatement",
                        "fhirVersion": "4.0.1",
                        "rest": [{"mode": "server", "resource": resources}],
                    }
                )
                return
            if url.path.startswith("/r4/Medication/"):
                assert url.path == "/r4/Medication/local-rx/_history/7"
                auth = self.headers["Authorization"]
                assert auth in {
                    "Bearer synthetic-site1",
                    "Bearer synthetic-site2",
                    "Bearer synthetic-wrongversion",
                }
                self.respond(
                    {
                        "resourceType": "Medication",
                        "id": "local-rx",
                        "meta": {
                            "versionId": "8" if auth.endswith("wrongversion") else "7"
                        },
                        "code": {
                            "coding": [
                                {
                                    "system": "urn:example:hospital",
                                    "version": "v2",
                                    "code": "internal-88",
                                }
                            ],
                            "text": "private-note",
                        },
                    }
                )
                return
            assert url.path == "/r4/Medication"
            assert self.headers["Authorization"] == "Bearer synthetic-catalog"
            params = parse_qs(url.query)
            assert params["_count"] == ["2"]
            system, code = params["code"][0].split("|")
            if system == SYSTEMS["nhi"]:
                self.respond(
                    {
                        "resourceType": "OperationOutcome",
                        "issue": [{"diagnostics": "internal-note"}],
                    },
                    403,
                )
                return
            assert system == SYSTEMS["fda"] and code == PERMIT
            self.search({"resourceType": "Medication", "code": concept("fda", code)})

        def do_POST(self):
            seen.append(self.path)
            _, _, kind, suffix = self.path.split("/")
            assert suffix == "_search"
            params = parse_qs(
                self.rfile.read(int(self.headers["Content-Length"])).decode()
            )
            subject = params["subject"][0]
            identifier = subject.split("/")[1]
            assert self.headers["Authorization"] == "Bearer synthetic-" + identifier
            code = "A000015421" if identifier == "one" else "B000015421"
            if identifier in {
                "site1",
                "site2",
                "wrongversion",
                "nocap",
                "outside",
                "badpath",
            }:
                path = {
                    "outside": "https://outside.invalid/Medication/local-rx/_history/7",
                    "badpath": "Medication/../_history/7",
                }.get(identifier, "Medication/local-rx/_history/7")
                self.search(
                    {
                        "resourceType": kind,
                        "subject": {"reference": subject},
                        "medicationReference": {"reference": path},
                    }
                )
                return
            if identifier in {"local", "ref", "next", "broken"}:
                item = {"resourceType": kind, "subject": {"reference": subject}}
                links = []
                if identifier == "ref":
                    item["medicationReference"] = {
                        "reference": "Medication/private-id",
                        "display": "private-note",
                    }
                elif identifier == "local":
                    item["medicationCodeableConcept"] = {
                        "coding": [
                            {
                                "system": "https://example.invalid/site",
                                "code": "A000015421",
                            }
                        ],
                        "text": PERMIT,
                    }
                else:
                    item["medicationCodeableConcept"] = concept("nhi", code)
                    links = (
                        [
                            {
                                "relation": "next",
                                "url": "https://example.invalid/private-cursor",
                            }
                        ]
                        if identifier == "next"
                        else [{"url": "https://example.invalid/private-cursor"}]
                    )
                self.search(item, links)
                return
            if identifier == "mismatch":
                subject = "Patient/other"
            self.search(
                {
                    "resourceType": kind,
                    "subject": {"reference": subject},
                    "medicationCodeableConcept": concept("nhi", code),
                    "note": [{"text": "internal-note"}],
                }
            )

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/r4/", seen
        finally:
            server.shutdown()
            thread.join(timeout=2)


@pytest.mark.asyncio
async def test_stdio_to_real_http_and_denial(loopback, tmp_path):
    base, seen = loopback
    for source, (_, _, keys) in SOURCES.items():
        with (tmp_path / f"tfda-{source}.csv").open(
            "w", encoding="utf-8-sig", newline=""
        ) as out:
            writer = csv.DictWriter(out, fieldnames=["許可證字號", *keys.split()])
            writer.writeheader()
            row = {"許可證字號": PERMIT}
            if source == 43:
                row.update(
                    {
                        "成分代碼": "2012600220",
                        "成分名稱": "CLOPIDOGREL HYDROGEN SULPHATE",
                    }
                )
            writer.writerow(row)
    graph = tmp_path / "demo.db"
    build_graph(tmp_path, graph)
    command = StdioServerParameters(
        command="pharmacy-mcp",
        args=["--transport", "stdio"],
        cwd=tmp_path,
        env={
            "PHARMACY_MCP_FHIR_BASE_URL": base,
            "PHARMACY_MCP_TW_GRAPH_PATH": str(graph),
            "PHARMACY_MCP_FHIR_BEARER_TOKEN": "synthetic-catalog",
            "PHARMACY_MCP_CACHE_DIR": str(tmp_path),
        },
    )
    async with stdio_client(command) as streams, ClientSession(*streams) as session:
        await session.initialize()

        async def call(system, text):
            raw = await session.call_tool(
                "query_pharmacy",
                {
                    "query": text,
                    "sources": ["fhir"],
                    "limit": 2,
                    "context": {"tw_core": "Medication", "system": system},
                },
            )
            assert raw.structuredContent
            assert "internal-note" not in str(raw) and "synthetic-catalog" not in str(
                raw
            )
            return raw.structuredContent

        found = await call("fda", PERMIT)
        assert found["status"] == "partial"
        links = found["data"]["provider_results"]["fhir"]["results"][0]["lookups"]
        assert links == [
            {"query": PERMIT, "sources": ["tw-profile"], "system": SYSTEMS["fda"]}
        ]
        lookup = links[0]
        local = await session.call_tool(
            "query_pharmacy",
            {
                "query": lookup["query"],
                "sources": lookup["sources"],
                "context": {"interactor": "esomeprazole"},
            },
        )
        profile = local.structuredContent["data"]["provider_results"]["tw-profile"]
        assert profile["products"][0]["mechanisms"]["clopidogrel"]["target"] == "P2Y12"
        assert profile["ddi"][0]["result"]["uncertainty"] == "unresolved"
        # A coding fragment goes directly to the local profile, never the remote server.
        direct = await session.call_tool(
            "query_pharmacy",
            {
                "query": "Medication",
                "intent": "tw_core",
                "context": {
                    "coding": [
                        {
                            "system": SYSTEMS["fda"],
                            "code": PERMIT,
                            "display": "ignored-label",
                        }
                    ]
                },
            },
        )
        assert direct.structuredContent["data"]["providers_queried"] == ["tw-profile"]
        assert (
            direct.structuredContent["data"]["provider_results"]["tw-profile"][
                "products"
            ][0]["permit"]
            == PERMIT
        )
        assert "ignored-label" not in str(direct)
        denied = await call("nhi", "A000015421")
        assert denied["errors"][0]["code"] == "fhir_access_denied"
    assert seen == ["/r4/metadata", "/r4/Medication"] * 2


@pytest.mark.asyncio
async def test_patient_grants_are_isolated_and_expire(loopback, monkeypatch, tmp_path):
    base, seen = loopback
    monkeypatch.setattr(settings, "fhir_max_parallel", 1)
    registry = ProviderRegistry()
    registry.register(FHIRKnowledgeProvider(FHIRClient(base)))
    monkeypatch.setattr(nhi_index, "_roc_today", lambda: "1151213")
    index = nhi_index.NHIIndex(tmp_path / "local.db", auto_download=False)
    source = tmp_path / "nhi.csv"
    with source.open("w", encoding="utf-8-sig", newline="") as out:
        csv_writer = csv.DictWriter(
            out, fieldnames=list(nhi_index._CSV_FIELDS.values())
        )
        csv_writer.writeheader()
        for code, ingredient, end in [
            ("A000015421", "FORMER", "1151212"),
            ("A000015421", "SYNTHETIC-A", "1151213"),
            ("B000015421", "FORMER-B", "1151212"),
            ("C000015421", "B000015421", "9991231"),
            ("D000015421", "CONFLICT-1", "9991231"),
            ("D000015421", "CONFLICT-2", "9991231"),
        ]:
            csv_writer.writerow(
                {
                    "藥品代號": code,
                    "成分": ingredient,
                    "ATC代碼": "J01DD04" if code == "A000015421" else "",
                    "有效起日": "1150101",
                    "有效迄日": end,
                    "支付價": "1.00",
                }
            )
    index.build_from_csv(source)
    registry.register(NHIProvider(TaiwanDrugService(nhi_client=NHIClient(index))))
    harness = PharmacyHarness(registry)

    async def query(kind):
        return await harness.query(
            "medications", sources=["fhir"], context={"tw_core": kind}
        )

    async def scoped(subject, kind, ttl=60):
        grant = PatientGrant(
            base,
            subject,
            frozenset({kind}),
            SecretStr("synthetic-" + subject),
            time.time() + ttl,
        )
        with patient_scope(grant):
            return await query(kind)

    denied = await query("MedicationRequest")
    expired = await scoped("one", "MedicationRequest", -10)
    assert denied.errors[0].code == expired.errors[0].code == "fhir_access_denied"
    assert not seen
    first, second = await asyncio.gather(
        scoped("one", "MedicationRequest"), scoped("two", "MedicationDispense")
    )
    for result, code in [(first, "A000015421"), (second, "B000015421")]:
        assert result.status == "partial", result.errors
        row = result.data["provider_results"]["fhir"]["results"][0]
        assert row["lookups"] == [
            {
                "query": code,
                "sources": ["tw-nhi"],
                "system": SYSTEMS["nhi"],
                "context": {"nhi_exact": True},
            }
        ]
        assert all(
            s not in result.model_dump_json()
            for s in ["internal-note", "synthetic-", "Patient/"]
        )

    async def follow(result):
        link = result.data["provider_results"]["fhir"]["results"][0]["lookups"][0]
        return await harness.query(
            link["query"], sources=link["sources"], context=link["context"]
        )

    matched, missing = await asyncio.gather(follow(first), follow(second))
    assert matched.status == "ok"
    data = matched.data["provider_results"]["tw-nhi"]
    assert data["resolution"] == "exact" and data["result_count"] == 1
    assert data["as_of_roc"] == "1151213"
    assert data["results"][0]["ingredient"] == "SYNTHETIC-A"
    assert data["index"]["sha256"] == index.status()["sha256"]
    assert "database_path" not in matched.model_dump_json()
    assert missing.status == "partial"
    data = missing.data["provider_results"]["tw-nhi"]
    assert data["resolution"] == "no_current_match" and data["results"] == []
    conflict = await harness.query(
        "D000015421", sources=["tw-nhi"], context={"nhi_exact": True}, limit=1
    )
    assert (
        conflict.status == "partial" and "CONFLICT-" not in conflict.model_dump_json()
    )
    assert conflict.data["provider_results"]["tw-nhi"]["resolution"] == "ambiguous"
    for atc, code, expected in [
        ("J01DD04", "A000015421", "exact"),
        ("J01CA04", "A000015421", "atc_conflict"),
        ("J01DD04", "C000015421", "atc_missing"),
    ]:
        checked = await harness.query(
            code, sources=["tw-nhi"], context={"nhi_exact": True, "expected_atc": atc}
        )
        item = checked.data["provider_results"]["tw-nhi"]
        assert item["resolution"] == expected
        if expected != "exact":
            assert (
                checked.status == "partial"
                and item["results"] == []
                and not item["result_count"]
            )
            assert "SYNTHETIC-A" not in checked.model_dump_json()
    for atc, expected in [("J01DD04", "exact"), ("S01AB91", "atc_conflict")]:
        coding = [
            {"system": ATC_SYSTEM, "code": atc},
            {"system": SYSTEMS["nhi"], "code": "A000015421"},
        ]
        direct = await harness.query(
            "Medication", intent="tw_core", context={"coding": coding}
        )
        assert direct.data["providers_queried"] == ["tw-nhi"]
        checked_row = direct.data["provider_results"]["tw-nhi"]
        assert checked_row["resolution"] == expected
        assert checked_row["expected_atc"] == atc
        if expected == "atc_conflict":
            assert checked_row["next_action"]["retry_same_query"] is False
        assert bool(checked_row["results"]) == (expected == "exact")
        assert project(
            {"code": {"coding": list(reversed(coding))}}, "Medication", None
        )["lookups"][0]["context"] == {"nhi_exact": True, "expected_atc": atc}
    for ctx in [
        {"expected_atc": "J01DD04"},
        {"nhi_exact": True, "expected_atc": "J01"},
        {"expected_ingredients": ["amoxicillin"]},
        {"vial_mg": {"ceftriaxone": 500}},
    ]:
        rejected = await harness.query("A000015421", sources=["tw-nhi"], context=ctx)
        assert rejected.status == "error" and not rejected.data["providers_queried"]
    for text, sources, flag in [
        ("A000015421", ["tw-nhi", "fhir"], True),
        ("A00001", ["tw-nhi"], True),
        ("A000015421", ["tw-nhi"], 1),
    ]:
        invalid = await harness.query(
            text, sources=sources, context={"nhi_exact": flag}
        )
        assert invalid.errors[0].code == "invalid_nhi_context"
        assert not invalid.data["providers_queried"]

    mixed = await scoped("mismatch", "MedicationStatement")
    assert (
        mixed.errors[0].code == "fhir_access_denied"
        and not mixed.data["provider_results"]
    )
    assert (await query("MedicationStatement")).errors[0].code == "fhir_access_denied"
    assert len(seen) == 6


@pytest.mark.asyncio
async def test_loopback_stops_at_unknown_system_external_reference_or_page(loopback):
    base, seen = loopback
    kind = "MedicationRequest"
    registry = ProviderRegistry()
    registry.register(FHIRKnowledgeProvider(FHIRClient(base)))
    harness = PharmacyHarness(registry)
    for subject, expected in [
        ("local", "unknown_system"),
        ("ref", "unresolved_reference"),
        ("next", "candidate"),
        ("broken", None),
    ]:
        grant = PatientGrant(
            base,
            subject,
            frozenset({kind}),
            SecretStr("synthetic-" + subject),
            time.time() + 60,
        )
        with patient_scope(grant):
            result = await harness.query(
                "medications", sources=["fhir"], context={"tw_core": kind}
            )
        assert (
            "private-" not in result.model_dump_json()
            and PERMIT not in result.model_dump_json()
        )
        if not expected:
            assert result.errors[0].code == "fhir_contract_mismatch"
            continue
        assert result.status == "partial"
        data = result.data["provider_results"]["fhir"]
        assert data["has_next"] is (subject == "next")
        row = data["results"][0]
        assert row["resolution"] == expected
        assert bool(row["lookups"]) is (subject == "next")
    assert seen == ["/r4/metadata", "/r4/MedicationRequest/_search"] * 4


def test_reference_and_conflicting_identifiers_stop():
    resource = {
        "medicationReference": {"reference": "https://outside.invalid/Medication/id"}
    }
    assert not project(resource, "MedicationRequest", None)["lookups"]
    resource["medicationReference"]["reference"] = "#rx"
    resource["contained"] = [
        {"resourceType": "Medication", "id": "rx", "code": concept("fda", PERMIT)}
    ]
    assert project(resource, "MedicationRequest", None)["lookups"][0]["query"] == PERMIT
    different = concept("fda", "衛署藥製字第000001號")
    different["coding"].extend(concept("fda", PERMIT)["coding"])
    with pytest.raises(ValueError):
        project({"code": different}, "Medication", None)
    with pytest.raises(ValueError):
        project({"code": concept("fda", PERMIT)}, "Medication", ("nhi", "A000015421"))


@pytest.mark.asyncio
async def test_capability_and_scope_fail_before_search(monkeypatch, caplog):
    monkeypatch.setattr(settings, "fhir_tw_core_only", True)
    caplog.set_level("INFO", logger="pharmacy_mcp.audit")
    calls = []

    async def handle(request):
        calls.append(request.url.path)
        return httpx.Response(
            200,
            json={
                "resourceType": "CapabilityStatement",
                "fhirVersion": "4.0.1",
                "rest": [],
            },
        )

    base = "https://synthetic.invalid/r4/"
    registry = ProviderRegistry()
    registry.register(
        FHIRKnowledgeProvider(FHIRClient(base, transport=httpx.MockTransport(handle)))
    )
    h = PharmacyHarness(registry)
    raw = await h.query("raw", sources=["fhir"])
    assert raw.errors[0].code == "invalid_fhir_context"
    for audience, kind in [
        (base + "wrong", "MedicationRequest"),
        (base, "MedicationDispense"),
    ]:
        with patient_scope(
            PatientGrant(
                audience,
                "demo",
                frozenset({"MedicationRequest"}),
                SecretStr("unused"),
                time.time() + 30,
            )
        ):
            denied = await h.query(
                "medications", sources=["fhir"], context={"tw_core": kind}
            )
            assert denied.errors[0].code == "fhir_access_denied"
    assert not calls
    invalid = await h.query(
        PERMIT, sources=["fhir"], context={"tw_core": "Medication", "system": "fda"}
    )
    assert invalid.errors[0].code == "fhir_contract_mismatch"
    assert calls == ["/r4/metadata"]
    events = [
        rec.getMessage() for rec in caplog.records if rec.name == "pharmacy_mcp.audit"
    ]
    assert len(events) == 3 and all(
        PERMIT not in e and "demo" not in e and "unused" not in e for e in events
    )


@pytest.mark.asyncio
async def test_shared_http_capacity_and_cancellation_recovery(monkeypatch):
    monkeypatch.setattr(settings, "fhir_max_parallel", 1)
    started = asyncio.Event()
    release = asyncio.Event()
    active = peak = 0

    async def handle(_request):
        nonlocal active, peak
        active += 1
        peak = max(active, peak)
        started.set()
        try:
            await release.wait()
            return httpx.Response(200, json={"resourceType": "CapabilityStatement"})
        finally:
            active -= 1

    client = FHIRClient(
        "https://example.invalid", transport=httpx.MockTransport(handle)
    )
    first = asyncio.create_task(client.capability_statement())
    await asyncio.wait_for(started.wait(), 1)
    second = asyncio.create_task(client.capability_statement())
    await asyncio.sleep(0)
    first.cancel()
    with pytest.raises(asyncio.CancelledError):
        await first
    release.set()
    await asyncio.wait_for(second, 1)
    assert peak == 1 and active == 0


def fake_catalog(audience, code, ttl=60):
    return SiteCatalog(
        audience=audience,
        system="urn:example:hospital",
        version="v2",
        valid_from=time.time() - 100,
        expires_at=time.time() + ttl,
        entries=(SiteEntry(local="internal-88", target="nhi", code=code),),
    )


@pytest.mark.asyncio
async def test_versioned_medication_is_opt_in_and_bound_to_each_grant(loopback):
    base, seen = loopback
    registry = ProviderRegistry()
    registry.register(FHIRKnowledgeProvider(FHIRClient(base)))
    harness = PharmacyHarness(registry)
    kind = "MedicationRequest"

    async def search(subject, catalog, allow=True, medication=True):
        grant = PatientGrant(
            base,
            subject,
            frozenset([kind, "Medication"] if medication else [kind]),
            SecretStr("synthetic-" + subject),
            time.time() + 60,
            catalog,
            allow,
        )
        with patient_scope(grant):
            response = await harness.query(
                "medications", sources=["fhir"], context={"tw_core": kind}
            )
        assert not any(
            v in response.model_dump_json()
            for v in (
                "internal-88",
                "private-note",
                "urn:example",
                "local-rx",
                "synthetic-",
                "Patient/",
            )
        )
        return response

    one = fake_catalog(base, "A000015421")
    two = fake_catalog(base, "B000015421")
    for catalog in (
        fake_catalog(base + "other", "A000015421"),
        fake_catalog(base, "A000015421", -1),
    ):
        assert (await search("site1", catalog)).errors[0].code == "fhir_access_denied"
    assert not seen
    for subject, allow, read in [
        ("site1", False, True),
        ("site1", True, False),
        ("nocap", True, True),
        ("outside", True, True),
        ("badpath", True, True),
    ]:
        response = await search(subject, one, allow, read)
        row = response.data["provider_results"]["fhir"]["results"][0]
        assert row == {"resolution": "unresolved_reference", "lookups": []}
    assert seen == ["/r4/metadata", "/r4/MedicationRequest/_search"] * 5
    a, b = await asyncio.gather(search("site1", one), search("site2", two))
    for response, catalog in ((a, one), (b, two)):
        assert response.status == "partial"
        row = response.data["provider_results"]["fhir"]["results"][0]
        assert (
            row["version_checked"] and row["site_catalog_sha256"] == catalog.fingerprint
        )
        assert row["lookups"][0]["query"] == catalog.entries[0].code
        assert row["lookups"][0]["context"] == {"nhi_exact": True}
    invalid = await search("wrongversion", one)
    assert (
        invalid.errors[0].code == "fhir_contract_mismatch"
        and not invalid.data["provider_results"]
    )
    assert seen.count("/r4/Medication/local-rx/_history/7") == 3


def test_catalog_disagreement_and_unsafe_reference_never_resolve():
    catalog = fake_catalog("https://example.invalid/r4/", "A000015421")
    with pytest.raises(ValueError, match="Ambiguous"):
        SiteCatalog.model_validate(
            {**catalog.model_dump(), "entries": catalog.entries * 2}
        )
    site = {"system": catalog.system, "version": "v2", "code": "internal-88"}

    def resolve(*codes):
        return project({"code": {"coding": list(codes)}}, "Medication", None, catalog)

    assert (
        resolve({**site, "version": "v3"})["resolution"] == "unresolved_local_version"
    )
    assert resolve({**site, "code": "unknown"})["resolution"] == "unknown_local_code"
    with pytest.raises(ValueError, match="disagree"):
        resolve(site, {"system": SYSTEMS["nhi"], "code": "B000015421"})
    for v in (
        "Medication/id",
        "Medication/../_history/a",
        "Medication/a/_history/..",
        "Medication/a/_history/7?other",
        "Medication/a%2fb/_history/x",
        "Patient/a/_history/x",
    ):
        assert versioned_reference(v) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["mixed", "overflow", "repeat"])
async def test_validate_full_page_and_bound_history_reads(case):
    kind = "MedicationRequest"
    base = "https://synthetic.invalid/r4/"
    seen = []

    async def handle(request):
        path = request.url.path
        seen.append(path)
        if path.endswith("/metadata"):
            return httpx.Response(
                200,
                json={
                    "resourceType": "CapabilityStatement",
                    "fhirVersion": "4.0.1",
                    "rest": [
                        {
                            "mode": "server",
                            "resource": [
                                {
                                    "type": kind,
                                    "interaction": [{"code": "search-type"}],
                                    "searchParam": [
                                        {"name": "subject", "type": "reference"}
                                    ],
                                },
                                {
                                    "type": "Medication",
                                    "interaction": [{"code": "vread"}],
                                },
                            ],
                        }
                    ],
                },
            )
        if path.endswith("/_search"):
            entries = [
                {
                    "resource": {
                        "resourceType": kind,
                        "subject": {
                            "reference": "Patient/other"
                            if case == "mixed" and i == 4
                            else "Patient/demo"
                        },
                        "medicationReference": {
                            "reference": f"Medication/m{0 if case == 'repeat' else i}/_history/2"
                        },
                    }
                }
                for i in range(5)
            ]
            return httpx.Response(
                200,
                json={"resourceType": "Bundle", "type": "searchset", "entry": entries},
            )
        return httpx.Response(
            200,
            json={
                "resourceType": "Medication",
                "id": "m0",
                "meta": {"versionId": "2"},
                "code": concept("fda", PERMIT),
            },
        )

    registry = ProviderRegistry()
    registry.register(
        FHIRKnowledgeProvider(FHIRClient(base, transport=httpx.MockTransport(handle)))
    )
    grant = PatientGrant(
        base,
        "demo",
        frozenset({kind, "Medication"}),
        SecretStr("test"),
        time.time() + 30,
        allow_medication_vread=True,
    )
    with patient_scope(grant):
        result = await PharmacyHarness(registry).query(
            "medications", sources=["fhir"], context={"tw_core": kind}
        )
    paths = ["/r4/metadata", "/r4/MedicationRequest/_search"]
    if case == "repeat":
        assert seen == paths + ["/r4/Medication/m0/_history/2"]
        assert len(result.data["provider_results"]["fhir"]["results"]) == 5
    else:
        assert seen == paths
        assert result.errors[0].code == (
            "fhir_access_denied" if case == "mixed" else "fhir_contract_mismatch"
        )
        assert not result.data["provider_results"]


def test_mohw_public_medication_example_routes_only_by_code():
    from pharmacy_mcp.application.query_intent import plan_lookup

    # Medication-med-example.json, tw.gov.mohw.twcore#1.0.0
    public = {
        "system": SYSTEMS["fda"],
        "code": "衛署藥輸字第025485號",
        "display": "阿立批挫",
    }
    plan = plan_lookup("tw_core", "Medication", {"coding": [public]})
    assert plan.text == "衛署藥輸字第025485號" and plan.source == "tw-profile"
    assert plan.context == {}


@pytest.mark.asyncio
async def test_tw_core_local_stops_before_any_provider():
    harness = PharmacyHarness(ProviderRegistry())
    nhi = {"system": SYSTEMS["nhi"], "code": "A000015421"}
    fda = {"system": SYSTEMS["fda"], "code": PERMIT}
    atc = {"system": ATC_SYSTEM, "code": "J01DD04"}
    unknown = {"system": "urn:unknown", "code": "private-value"}
    for codings, reason in [
        ([], "invalid_coding"),
        ([{"display": "private-value"}], "invalid_coding"),
        ([{**nhi, "_code": "private-value"}], "invalid_coding"),
        ([nhi] * 7, "invalid_coding"),
        ([nhi, unknown], "unknown_system"),
        ([unknown, nhi], "unknown_system"),
        ([{**nhi, "version": "private-value"}], "unverified_coding_version"),
        ([{**nhi, "code": "a000015421"}], "invalid_product_code"),
        ([{**fda, "code": "049719"}], "invalid_product_code"),
        ([nhi, {**nhi, "code": "B000015421"}], "duplicate_product_system"),
        ([fda, fda], "duplicate_product_system"),
        ([nhi, fda], "multiple_product_systems"),
        ([atc], "atc_requires_nhi"),
        ([atc, fda], "atc_requires_nhi"),
        ([nhi, atc, atc], "invalid_atc"),
        ([nhi, {**atc, "code": "J01"}], "invalid_atc"),
    ]:
        stopped = await harness.query(
            "Medication", intent="tw_core", context={"coding": codings}
        )
        assert stopped.status == "error" and stopped.errors[0].code == reason
        assert stopped.data["next_action"]["retry_same_query"] is False
        assert stopped.data["providers_queried"] == []
        assert "private-value" not in stopped.model_dump_json()
    for extra in (
        {"patient_id": "private-value"},
        {"tw_core": "Medication"},
        {"resourceType": "Medication"},
    ):
        stopped = await harness.query(
            "Medication", intent="tw_core", context={"coding": [nhi], **extra}
        )
        assert stopped.errors[0].code == "invalid_coding"
        assert (
            not stopped.data["providers_queried"]
            and "private-value" not in stopped.model_dump_json()
        )
