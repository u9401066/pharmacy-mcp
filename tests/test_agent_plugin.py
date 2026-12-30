"""Host manifests, plugin discovery and actual MCP SDK stdio calls."""

import hashlib
import json
import runpy
import tomllib
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from pharmacy_mcp import __version__
from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.domain.models.provider import QueryCapability
from pharmacy_mcp.domain.models.response import QueryResponse
from pharmacy_mcp.infrastructure.providers.registry import (
    ProviderRegistry,
    build_default_registry,
)

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/pharmacy"


def test_manifests_and_contract():
    item = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text())[
        "plugins"
    ][0]
    assert ROOT / item["source"]["path"] == PLUGIN
    for host in ("codex", "claude"):
        manifest = json.loads((PLUGIN / f".{host}-plugin/plugin.json").read_text())
        assert manifest["name"] == item["name"]
        assert (
            __version__
            == tomllib.loads((ROOT / "pyproject.toml").read_text())["project"][
                "version"
            ]
        )
        assert manifest["version"] == runpy.run_path(
            str(ROOT / "scripts/release_plugin.py")
        )["semver"](__version__)
        assert (PLUGIN / manifest["skills"] / "pharmacy/SKILL.md").is_file()
        assert (PLUGIN / manifest["mcpServers"]).is_file()
    contract = json.loads((ROOT / "agent-contract.json").read_text())
    assert set(contract["provides"]["required_fields"]) == set(
        QueryResponse.model_fields
    )


@pytest.mark.asyncio
async def test_registry_has_separate_nhi_and_tfda(monkeypatch, tmp_path):
    from pharmacy_mcp.config import settings

    monkeypatch.setattr(settings, "nhi_index_path", str(tmp_path / "missing"))
    monkeypatch.setattr(settings, "nhi_auto_download", False)
    registry = build_default_registry()
    providers, missing = registry.resolve(
        source_ids=None, capabilities=(QueryCapability.REIMBURSEMENT,)
    )
    assert [p.descriptor.id for p in providers] == ["tw-nhi"]
    assert not missing
    result = await PharmacyHarness(registry).query("x", capabilities=["reimbursement"])
    assert result.status == "error"
    assert result.errors[0].code == "index_unavailable"
    empty = await PharmacyHarness(ProviderRegistry()).query("x")
    assert empty.status == "error" and empty.errors[0].code == "no_matching_provider"


@pytest.mark.asyncio
async def test_plugin_stdio_integration(tmp_path):
    config = json.loads((PLUGIN / ".mcp.json").read_text())["mcpServers"]["pharmacy"]
    config["env"]["PHARMACY_MCP_CACHE_DIR"] = str(tmp_path)
    server = StdioServerParameters(**config, cwd=tmp_path)
    async with (
        stdio_client(server) as (reader, writer),
        ClientSession(reader, writer) as session,
    ):
        await session.initialize()
        catalog = await session.list_tools()
        assert {tool.name for tool in catalog.tools} == {
            "query_pharmacy",
            "list_knowledge_sources",
            "get_nhi_data_status",
        }
        frozen = json.loads((ROOT / "agent-contract.json").read_bytes())["core_1_0"]
        schemas = {t.name: [t.inputSchema, t.outputSchema] for t in catalog.tools}
        assert sorted(schemas) == frozen["tools"]
        assert len(catalog.tools) == len(schemas)
        assert (
            hashlib.sha256(
                json.dumps(schemas, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()
            == frozen["tool_schemas_sha256"]
        )
        raw = await session.call_tool(
            "list_knowledge_sources", {"source": "ddi-evidence"}
        )
        catalog_result = QueryResponse.model_validate(raw.structuredContent)
        assert catalog_result.schema_version == frozen["response_schema"]
        assert catalog_result.data["count"] == 1
        assert catalog_result.data["providers"][0]["registered"] is True
        for args in ({"query": "x"}, {"query": "x", "sources": []}):
            raw = await session.call_tool("query_pharmacy", args)
            refusal = QueryResponse.model_validate(raw.structuredContent)
            assert refusal.errors[0].code == "missing_query_route"
            assert not refusal.data["providers_queried"]
        raw = await session.call_tool(
            "query_pharmacy",
            {
                "intent": "interaction",
                "query": "clopidogrel",
                "context": {"partner": "warfarin"},
            },
        )
        assert json.loads(raw.content[0].text) == raw.structuredContent
        intent_result = QueryResponse.model_validate(raw.structuredContent)
        assert intent_result.meta.output_format == "json_compact"
        assert intent_result.data["providers_queried"] == ["ddi-evidence"]
        request = {
            "sources": ["ddi-evidence"],
            "query": "clopidogrel",
            "context": {"partner": "warfarin"},
        }
        raw = await session.call_tool("query_pharmacy", request)
        result = QueryResponse.model_validate(raw.structuredContent)
        assert result.status == "ok"
        claim = result.data["provider_results"]["ddi-evidence"]["claims"][0]
        assert intent_result.data["provider_results"] == result.data["provider_results"]
        assert claim["endpoint"] == "bleeding risk" and claim["sections"] == ["7.5"]
        request.update(
            query="apixaban",
            context={"system": "compare", "axis": "study", "partner": "rivaroxaban"},
        )
        raw = await session.call_tool("query_pharmacy", request)
        result = QueryResponse.model_validate(raw.structuredContent)
        assert result.status == "partial"
        assert result.data["provider_results"]["ddi-evidence"]["comparisons"]
        assert any(s.uri.endswith("/34273071/") for s in result.sources)


@pytest.mark.asyncio
async def test_ddi_direction_and_unknown():
    harness = PharmacyHarness()
    for drug, partner in [
        ("repaglinide", "clopidogrel"),
        ("clopidogrel", "repaglinide"),
    ]:
        result = await harness.query(
            drug, sources=["ddi-evidence"], context={"partner": partner}
        )
        claim = result.data["provider_results"]["ddi-evidence"]["claims"][0]
        assert claim["affected"] == "repaglinide"
        assert [v["auc_ratio"] for v in claim["observations"]] == [5.1, 3.9]
    result = await harness.query(
        "clopidogrel", sources=["ddi-evidence"], context={"partner": "unknown"}
    )
    assert result.data["provider_results"]["ddi-evidence"]["resolution"] == "unknown"
    assert result.status == "partial"
    assert any("不能排除交互作用" in w for w in result.warnings)


def test_release_assets_exclude_local_evidence():
    check = runpy.run_path(str(ROOT / "scripts/audit_release_artifacts.py"))[
        "_forbidden_name_errors"
    ]
    assert (
        len(
            check(
                "sdist",
                [
                    "root/.cache/x",
                    "root/.env",
                    "root/local.db",
                    "root/raw.PDF",
                    "root/facts.jsonl",
                    "root/data/ddi.json",
                ],
                strip_root=True,
            )
        )
        == 5
    )


def test_release_rejects_retired_order_code_but_keeps_tfda_tables():
    check = runpy.run_path(str(ROOT / "scripts/audit_release_artifacts.py"))[
        "_forbidden_name_errors"
    ]
    assert (
        len(
            check(
                "wheel",
                [
                    "pharmacy_mcp/application/services/prescription.py",
                    "pharmacy_mcp/domain/entities/order.py",
                    "pharmacy_mcp/infrastructure/api/his_mock.py",
                    "pharmacy_mcp/domain/value_objects/order_result.py",
                    "pharmacy_mcp/domain/value_objects/drug_reference.py",
                ],
                strip_root=False,
            )
        )
        == 4
    )
    assert (
        len(
            check(
                "source",
                [
                    "root/examples/langgraph_prescription/demo.py",
                    "root/src/pharmacy_mcp/domain/entities/order.py",
                    "root/scripts/tw_prescription_tables.py",
                ],
                strip_root=True,
            )
        )
        == 2
    )


@pytest.mark.asyncio
async def test_intents_stop_before_provider_resolution():
    harness = PharmacyHarness(ProviderRegistry())
    for request in [
        {"intent": "product", "sources": ["tw-graph"]},
        {"intent": "product", "capabilities": ["search"]},
        {"intent": "product", "context": {"patient_id": "x"}},
        {"intent": "interaction"},
        {"intent": "interaction", "context": {"partner": "drug1+drug2"}},
        {"intent": "antibiotic", "context": {"view": "full"}},
        {"intent": "nhi"},
        {"intent": "permit"},
    ]:
        result = await harness.query("041013", **request)
        assert result.errors[0].code == "invalid_lookup"
        assert result.data["providers_queried"] == []


def test_lookup_plans():
    from pharmacy_mcp.application.query_intent import plan_lookup

    screen = plan_lookup("antibiotic", "ceftazidime", {"cursor": "next"})
    assert screen.context == {
        "scope": "listed",
        "system": "antibiotic",
        "view": "screen",
        "cursor": "next",
    }
    assert screen.source == "tw-graph" and screen.default_limit == 100
    name = plan_lookup("product", "藥名", None)
    assert name.source == "tw-graph" and name.context == {
        "system": "name",
        "scope": "listed",
    }
    assert name.default_limit == 3
    assert plan_lookup("permit", "衛署藥製字第041013號", None).source == "tw-profile"
    nhi = plan_lookup("nhi", "A000015421", None)
    assert nhi.context == {"nhi_exact": True} and nhi.source == "tw-nhi"


def test_cli_local_intent(capsys):
    from pharmacy_mcp.presentation.cli import run_cli

    assert (
        run_cli(
            [
                "clopidogrel",
                "--intent",
                "interaction",
                "--context-json",
                '{"partner":"warfarin"}',
            ]
        )
        == 0
    )
    result = QueryResponse.model_validate_json(capsys.readouterr().out)
    assert result.data["providers_queried"] == ["ddi-evidence"]
    assert result.data["capabilities"] == ["interaction"]


def test_release_bundle_has_versioned_agent_only_payload(tmp_path):
    import zipfile

    script = runpy.run_path(str(ROOT / "scripts/release_plugin.py"))
    assert script["semver"]("1.0.0rc1") == "1.0.0-rc.1"
    assert script["semver"]("1.0.0") == "1.0.0"
    archive = script["bundle"](ROOT, tmp_path)
    with zipfile.ZipFile(archive) as payload:
        assert len(payload.namelist()) == 8
        assert all(
            p == "LICENSE" or p.startswith(("plugins/pharmacy/", ".agents/plugins/"))
            for p in payload.namelist()
        )
        assert all(
            payload.read(p) == (ROOT / p).read_bytes() for p in payload.namelist()
        )
