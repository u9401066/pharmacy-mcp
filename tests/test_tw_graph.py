"""Offline regression cases for evidence links, lifecycle and paging."""

import csv
import io
import json
import zipfile

import pytest

from pharmacy_mcp.domain.models.provider import ProviderQuery
from pharmacy_mcp.domain.models.tw_graph import GraphFilters
from pharmacy_mcp.infrastructure.providers.tw_graph import TaiwanGraphProvider
from pharmacy_mcp.infrastructure.storage.tw_graph import (
    SOURCES,
    build_graph,
    diff_graph,
    export_events,
    query_graph,
)


@pytest.fixture
def graph(tmp_path):
    for source, (_, _, columns) in SOURCES.items():
        path = tmp_path / f"tfda-{source}.csv"
        fields = ["許可證字號", *columns.split()]
        if source >= 104:
            fields.append("編號")
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            if source == 105:
                writer.writerow({"編號": "沒有資料"})
                continue
            values = {
                36: {
                    "中文品名": "測試Ａ",
                    "申請商統一編號": "00123456",
                    "申請商名稱": "甲",
                    "製造商名稱": "乙工廠",
                },
                37: {
                    "許可證種類": "製　劑",
                    "適應症": "高血壓。",
                    "申請商統一編號": "00123456",
                    "申請商名稱": "甲新名",
                    "製造商名稱": "乙台中廠",
                },
                39: {
                    "仿單圖檔連結": "https://mcp.fda.gov.tw/exportpdf/P1; https://mcp.fda.gov.tw/exportpdf/P1;https://mcp.fda.gov.tw/insert/b",
                    "外盒圖檔連結": "https://mcp.fda.gov.tw/insert/box",
                },
                43: {"成分代碼": "0100", "成分名稱": "Example"},
                41: {"代碼": "N02BE01"},
                104: {"供應狀態": "未停產"},
                34: {"批號": "L-1", "產品": "舊名Ａ Cold", "許可證持有者": "舊持有者"},
            }
            writer.writerow({"許可證字號": "P1", **values.get(source, {})})
            if source in (36, 43):
                writer.writerow({"許可證字號": "P2", **values[source]})
            if source == 34:
                writer.writerow(
                    {"許可證字號": "unlinked", "批號": "L-2", "產品": "錯證舊名"}
                )
        if source == 43:
            body = path.read_bytes()
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("ingredients.csv", body)
    path = tmp_path / "snapshot.db"
    build_graph(tmp_path, path)
    return path


def test_filters_retain_combinations_and_do_not_infer_status(graph):
    data = query_graph(graph, "0100", GraphFilters(system="ingredient_code"), 1)
    assert data["results"][0]["permit"] == "P1"
    edges = data["results"][0]["edges"]
    assert any(
        e["attributes"].get("review") == "review_production_mention" for e in edges
    )
    assert any(e["attributes"].get("批號") == "L-1" for e in edges)
    assert "discontinued" not in json.dumps(data)
    page = GraphFilters(system="ingredient_code", cursor=data["next_cursor"])
    assert query_graph(graph, "0100", page, 1)["results"][0]["permit"] == "P2"
    with pytest.raises(ValueError):
        query_graph(graph, "0101", page, 1)
    assert not query_graph(graph, "100", GraphFilters(system="ingredient_code"), 5)[
        "results"
    ]
    assert (
        len(
            query_graph(graph, "測試a", GraphFilters(system="name", scope="listed"), 5)[
                "results"
            ]
        )
        == 1
    )
    assert (
        query_graph(graph, "n02be01", GraphFilters(system="atc"), 1)["results"][0][
            "permit"
        ]
        == "P1"
    )


def test_graph_literal_substring_and_permit_scopes(graph):
    def permits(text, system, scope="all"):
        result = query_graph(graph, text, GraphFilters(system=system, scope=scope), 5)
        return [row["permit"] for row in result["results"]]

    assert permits("amp", "ingredient") == ["P1", "P2"]
    assert permits("AMP", "ingredient", "listed") == ["P1"]
    assert permits("%", "ingredient") == []
    assert permits("P", "permit") == []
    assert permits(" P2 ", "permit") == ["P2"]
    assert permits("P2", "permit", "listed") == []


def test_frozen_snapshot_diff_and_unmatched_rows(graph, tmp_path):
    with pytest.raises(FileExistsError):
        build_graph(tmp_path, graph)
    events = io.StringIO()
    export_events(graph, events)
    rows = [json.loads(r) for r in events.getvalue().splitlines()]
    assert len(rows) == 4
    assert sum(not row["linked"] for row in rows) == 1
    file = tmp_path / "tfda-104.csv"
    file.write_text(file.read_text().replace("未停產", "暫停供應"))
    new = tmp_path / "new.db"
    build_graph(tmp_path, new)
    stream = io.StringIO()
    diff_graph(graph, new, stream)
    changes = [json.loads(r) for r in stream.getvalue().splitlines()]
    assert sorted(r["observed_count_delta"] for r in changes) == [-1, 1]
    assert all(r["source"] == 104 for r in changes)
    file.write_text("bad header")
    with pytest.raises(ValueError):
        build_graph(tmp_path, tmp_path / "bad.db")
    assert not (tmp_path / "bad.db").exists()


@pytest.mark.asyncio
async def test_graph_provider_invalid_input_and_provenance(graph):
    provider = TaiwanGraphProvider(graph)
    invalid = await provider.query(ProviderQuery(text="P1", context={"path": "other"}))
    assert invalid.status == "error"
    result = await provider.query(ProviderQuery(text="P1"))
    assert result.data["results"][0]["permit"] == "P1"
    assert len(result.sources) == 10
    assert all(len(r.version) == 64 for r in result.sources)


def test_diagram_shows_notice_and_not_a_publication(graph):
    from pharmacy_mcp.presentation.tw_snapshot import render_dot

    diagram = render_dot(graph, "P1")
    assert "未停產" in diagram and "TFDA 104" in diagram and "L-1" in diagram
    with pytest.raises(ValueError):
        render_dot(graph, "missing")


def test_fetch_fixed_urls_and_rollback(tmp_path, respx_mock):
    import httpx

    from pharmacy_mcp.infrastructure.storage.tw_graph import fetch_sources

    first = next(iter(SOURCES))
    url = f"https://data.fda.gov.tw/data/opendata/export/{first}/csv"
    respx_mock.get(url).mock(return_value=httpx.Response(503))
    with pytest.raises(httpx.HTTPStatusError):
        fetch_sources(tmp_path / "missing")
    assert not (tmp_path / "missing").exists()
    for source in SOURCES:
        url = f"https://data.fda.gov.tw/data/opendata/export/{source}/csv"
        respx_mock.get(url).mock(return_value=httpx.Response(200, content=b"data"))
    fetch_sources(tmp_path / "inputs")
    assert len(json.loads((tmp_path / "inputs/retrieval.json").read_text())) == len(
        SOURCES
    )
    with pytest.raises(FileExistsError):
        fetch_sources(tmp_path / "inputs")


@pytest.mark.asyncio
async def test_graph_capability_through_harness(graph, monkeypatch):
    from pharmacy_mcp.application.harness import PharmacyHarness
    from pharmacy_mcp.config import settings

    monkeypatch.setattr(settings, "tw_graph_path", str(graph))
    result = await PharmacyHarness().query("P1", capabilities=["lifecycle"])
    assert result.status == "ok"
    assert result.data["providers_queried"] == ["tw-graph"]
    assert result.data["provider_results"]["tw-graph"]["unlinked_source_rows"] == {
        "34": 1
    }


def _candidate(**changes):
    return {
        "permit": "P1",
        "url": "https://mcp.fda.gov.tw/exportpdf/P1",
        "document_sha256": "d" * 64,
        "observed_at": "2026-12-13T00:00:00Z",
        "effective_on": None,
        "extractor": "fixture-v1",
        "section": "7",
        "paragraph": 1,
        "kind": "interaction",
        "exposure": "example_pair",
        "comparator": "example_alone",
        "direction": "increased",
        "assertion": "negated",
        "population": "unspecified",
        "concept": "example_endpoint",
        **changes,
    }


@pytest.mark.asyncio
async def test_tw_facts_use_explicit_source_and_keep_provenance(
    graph, tmp_path, monkeypatch
):
    from contextlib import closing

    from pharmacy_mcp.application.harness import PharmacyHarness
    from pharmacy_mcp.config import settings
    from pharmacy_mcp.domain.models.tw_facts import indication_code
    from pharmacy_mcp.infrastructure.storage.tw_facts import (
        coverage_rows,
        coverage_summary,
        export_indications,
    )
    from pharmacy_mcp.infrastructure.storage.tw_graph import connect

    assert indication_code("不適用於高血壓") is None
    assert indication_code("高血壓、心絞痛") is None
    assert indication_code("第二型糖尿病") != indication_code("糖尿病")
    path = tmp_path / "candidates.jsonl"
    path.write_text(
        json.dumps(_candidate())
        + "\n"
        + json.dumps(_candidate(document_sha256="f" * 64, assertion="affirmed"))
    )
    target = tmp_path / "facts.db"
    info = build_graph(tmp_path, target, facts=path)
    assert info["snapshot"] != query_graph(graph, "P1", GraphFilters(), 1)["snapshot"]
    with closing(connect(target)) as db:
        summary = coverage_summary(db, info)
        assert summary["by_category"]["製劑"]["multiple_inserts"] == 1
        assert summary["listed"]["label_candidate"] == 1
        assert summary["listed"]["reviewed"] == 0
        data = list(coverage_rows(db))
        assert len(data) == 1
        assert data[0]["insert_links"] == 2 and data[0]["box_links"] == 1
        assert data[0]["label_candidates"] == 2 and data[0]["reviewed"] == 0
        out = io.StringIO()
        export_indications(db, out)
        assert json.loads(out.getvalue())["concept"] == "hypertension"
        assert "document_sha256" not in out.getvalue()

    monkeypatch.setattr(settings, "tw_graph_path", str(target))
    harness = PharmacyHarness()

    async def get(text, limit=10, **filters):
        return await harness.query(
            text, limit=limit, sources=["tw-facts"], context=filters
        )

    response = await get("0100", system="ingredient_code", origin="label", section="7")
    assert response.status == "partial"
    assert {s.version for s in response.sources if s.title == "P1"} == {
        "d" * 64,
        "f" * 64,
    }
    results = response.data["provider_results"]["tw-facts"]["results"]
    assert {r["assertion"] for r in results} == {"negated", "affirmed"}
    assert all(r["review"] == "unreviewed" for r in results)
    first = (await get("P1", 1, kind="interaction")).data["provider_results"][
        "tw-facts"
    ]
    second = (await get("P1", 1, kind="interaction", cursor=first["next_cursor"])).data[
        "provider_results"
    ]["tw-facts"]
    assert second["results"] != first["results"] and second["next_cursor"] is None
    assert (await get("P1", 1, cursor=first["next_cursor"])).status == "error"
    assert (await get("P1", path="invalid")).status == "error"
    for text, system in [
        ("高血壓", "concept"),
        ("hypertension", "concept"),
        ("n02be01", "atc"),
    ]:
        hit = (await get(text, system=system, origin="permit_field")).data[
            "provider_results"
        ]["tw-facts"]
        assert hit["results"][0]["permit"] == "P1"
    none = await get("P1", kind="warning")
    assert none.data["provider_results"]["tw-facts"]["resolution"] == "unknown"
    hit = await get(
        "example_endpoint",
        system="concept",
        assertion="negated",
        exposure="example_pair",
    )
    assert len(hit.data["provider_results"]["tw-facts"]["results"]) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"permit": "P2"},
        {"review": "reviewed"},
        {"fulltext": "do not store"},
        {"url": "https://mcp.fda.gov.tw/insert/box"},
        {"url": "https://other.invalid/insert/b"},
        {"document_sha256": "missing"},
        {"observed_at": "2026-12-13"},
        {"exposure": None},
        {"comparator": None},
        {"paragraph": 0},
    ],
)
def test_fact_import_rejects_invalid_rows_atomically(graph, tmp_path, changes):
    path = tmp_path / "bad.jsonl"
    path.write_text(json.dumps(_candidate(**changes)))
    target = tmp_path / "bad.db"
    with pytest.raises(ValueError):
        build_graph(graph.parent, target, facts=path)
    assert not target.exists()


def test_html_locator_excludes_menu_empty_paragraphs_and_wrong_permit(tmp_path):
    from hashlib import sha256

    from pharmacy_mcp.infrastructure.storage.tw_label_html import verify_html

    html = tmp_path / "page.html"
    proposals = tmp_path / "agent.jsonl"
    html.write_text("""<span class="title-name">7 交互作用</span>
    <div class="toggle-inner"><div><p>&nbsp;</p><p>fixture <b>one</b></p></div></div>
    <div class="popup"><span class="title-name">7 交互作用</span>
    <div class="toggle-inner"><p>menu</p></div></div>
    <input id="txtPdrNo" value="P1">""")
    row = _candidate(document_sha256=sha256(html.read_bytes()).hexdigest())
    proposals.write_text(json.dumps(row))
    assert verify_html(html, proposals)["locators_checked"] == 1
    for changes in [
        {"paragraph": 2},
        {"section": "8"},
        {"permit": "P2", "url": "https://mcp.fda.gov.tw/exportpdf/P2"},
        {"document_sha256": "a" * 64},
    ]:
        proposals.write_text(json.dumps({**row, **changes}))
        with pytest.raises(ValueError):
            verify_html(html, proposals)


@pytest.mark.asyncio
async def test_facts_through_sdk_stdio(graph):
    from pathlib import Path

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    from pharmacy_mcp.domain.models.response import QueryResponse

    config = json.loads(
        (Path(__file__).resolve().parents[1] / "plugins/pharmacy/.mcp.json").read_text()
    )["mcpServers"]["pharmacy"]
    config["env"].update(
        PHARMACY_MCP_CACHE_DIR=str(graph.parent), PHARMACY_MCP_TW_GRAPH_PATH=str(graph)
    )
    server = StdioServerParameters(**config, cwd=graph.parent)
    async with (
        stdio_client(server) as (reader, writer),
        ClientSession(reader, writer) as session,
    ):
        await session.initialize()
        raw = await session.call_tool(
            "query_pharmacy",
            {
                "query": "高血壓",
                "sources": ["tw-facts"],
                "context": {"system": "concept", "origin": "permit_field"},
            },
        )
        result = QueryResponse.model_validate(raw.structuredContent)
        assert result.status == "partial"
        assert (
            result.data["provider_results"]["tw-facts"]["results"][0]["permit"] == "P1"
        )
        profile = await session.call_tool(
            "query_pharmacy", {"query": "P1", "sources": ["tw-profile"]}
        )
        response = QueryResponse.model_validate(profile.structuredContent)
        assert response.status == "partial"
        assert (
            response.data["provider_results"]["tw-profile"]["products"][0]["mapping"]
            == "unknown"
        )


def test_reject_interrupted_zip_even_on_http_success(tmp_path, respx_mock):
    import httpx

    from pharmacy_mcp.infrastructure.storage.tw_graph import fetch_sources

    url = "https://data.fda.gov.tw/data/opendata/export/36/csv"
    respx_mock.get(url).mock(
        return_value=httpx.Response(200, content=b"PK\x03\x04partial")
    )
    with pytest.raises(ValueError, match="Truncated"):
        fetch_sources(tmp_path / "partial")
    assert not (tmp_path / "partial").exists()


def test_section_two_whole_field_and_no_dose_or_negative_extrapolation():
    from pharmacy_mcp.infrastructure.storage.tw_label_html import match_indication

    def parse(text, title="用途(適應症)", key="P1"):
        body = f'<input id="txtPdrNo" value="P1"><span class="title-name">2 {title}</span><div class="toggle-inner"><p>{text}</p></div>'
        return match_indication(body.encode(), key)

    line = "緩解感冒之各種症狀（頭痛、咽喉痛）。"
    assert parse(line) == "common_cold_symptom_relief"
    for value in (
        "不得" + line,
        "成人每次服用",
        line + "</p><p>僅限成人",
        line + '<img src="figure">',
        line.replace("頭痛", "未確定"),
    ):
        assert parse(value) is None
    assert parse(line, "適應症限制") is None
    with pytest.raises(ValueError, match="permit"):
        parse(line, key="P2")


@pytest.mark.asyncio
async def test_explicit_retain_requires_matching_previous_and_warns(graph, tmp_path):
    import runpy
    import shutil
    from pathlib import Path

    select = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/tw_refresh.py")
    )["prepare"]
    received = tmp_path / "incoming"
    received.mkdir()
    for no in SOURCES:
        name = f"tfda-{no}.csv"
        shutil.copy(tmp_path / name, received / name)
    (received / "retrieval.json").write_text(
        json.dumps([{"source": s} for s in SOURCES])
    )
    (received / "tfda-37.csv").write_bytes(b"PK\x03\x04partial")
    with pytest.raises(ValueError, match="retention"):
        select(graph, tmp_path, received, tmp_path / "bad", set())
    out = tmp_path / "mixed"
    select(graph, tmp_path, received, out, {37})
    path = tmp_path / "mixed.db"
    build_graph(out, path)
    response = await TaiwanGraphProvider(path).query(ProviderQuery(text="P1"))
    assert response.status == "partial" and response.data["retained_exports"] == [37]
    assert "舊快照" in response.warnings[-1]
    with (out / "tfda-37.csv").open("a") as file:
        file.write("\n")
    with pytest.raises(ValueError, match="Selection hash"):
        build_graph(out, tmp_path / "mismatch.db")


def test_spasm_full_indication_does_not_substitute_anatomy_or_drop_conditions():
    from pharmacy_mcp.domain.models.tw_facts import indication_code

    text = "緩解由脊髓或肌肉痙攣引起的疼痛"
    assert indication_code(text) == "spinal_or_muscle_spasm_pain_relief"
    assert (
        indication_code(text + "、神經緊張、精神性焦慮")
        == "spinal_or_muscle_spasm_pain_relief_nervous_tension_and_anxiety"
    )
    assert indication_code("緩解脊椎或肌肉痙攣引起的疼痛。") is None
    assert indication_code(text + "、神經緊張") is None


def test_organization_roles_scope_and_legacy_index(graph):
    import sqlite3

    from pharmacy_mcp.infrastructure.storage.tw_graph import organization_coverage

    def permits(system, query, scope="listed"):
        data = query_graph(graph, query, GraphFilters(system=system, scope=scope), 10)
        assert data["organizations"] == "tw-organizations/1"
        return [r["permit"] for r in data["results"]]

    assert permits("applicant_ubn", "00123456", "all") == ["P1", "P2"]
    assert permits("applicant_ubn", "00123456") == ["P1"]
    assert permits("manufacturer", "乙台中廠") == ["P1"]
    assert not permits("manufacturer", "乙工廠")
    assert not permits("applicant", "乙台中廠")
    assert not permits("applicant", "甲")
    assert permits("applicant", "甲新名") == ["P1"]
    with pytest.raises(ValueError, match="eight-digit"):
        permits("applicant_ubn", "123456")
    with sqlite3.connect(graph) as db:
        assert organization_coverage(db)["36"]["permits"] == 2
        db.execute("UPDATE manifest SET body=json_remove(body,'$.organizations')")
    with pytest.raises(ValueError, match="Rebuild"):
        permits("applicant", "甲")
    assert query_graph(graph, "P1", GraphFilters(), 1)["organizations"] is None


def test_observed_name_diff_is_not_a_legal_event(graph, tmp_path):
    path = tmp_path / "tfda-37.csv"
    path.write_text(
        path.read_text(encoding="utf-8-sig").replace("甲新名", "甲別名"),
        encoding="utf-8-sig",
    )
    newer = tmp_path / "newer.db"
    build_graph(tmp_path, newer)
    out = io.StringIO()
    diff_graph(graph, newer, out)
    delta = [json.loads(line) for line in out.getvalue().splitlines()]
    assert {
        x["attributes"]["申請商名稱"]: x["observed_count_delta"] for x in delta
    } == {"甲新名": -1, "甲別名": 1}
    assert all(
        x["relation"] == "listed_in_uncancelled_file" and x["source"] == 37
        for x in delta
    )


def test_unknown_tfda_export_does_not_inherit_ingredient_checks(graph):
    filters = GraphFilters(
        system="atc", scope="listed", expected_ingredients=["amoxicillin"]
    )
    with pytest.raises(ValueError, match="vocabulary"):
        query_graph(graph, "J01CA04", filters, 1)


def test_full_section_disagreement_cannot_pass_through_shared_concept(tmp_path):
    import hashlib
    import runpy
    from pathlib import Path

    from pharmacy_mcp.domain.models.tw_facts import indication_code
    from pharmacy_mcp.infrastructure.storage.tw_label_html import (
        IndicationMismatch,
        match_indication,
    )

    def page(text):
        return f'<input id="txtPdrNo" value="P1"><span class="title-name">2 適應症</span><div class="toggle-inner"><p>{text}</p></div>'.encode()

    a = "感冒諸症狀(頭痛、咳嗽)之緩解"
    b = a.replace("咳嗽", "流鼻水")
    assert indication_code(a) == indication_code(b) == "common_cold_symptom_relief"
    assert (
        match_indication(page(a + "。"), "P1", expected_fields={a})
        == "common_cold_symptom_relief"
    )
    for expected in [{b}, {a, b}, set()]:
        with pytest.raises(IndicationMismatch):
            match_indication(page(a), "P1", expected_fields=expected)
    compare = runpy.run_path(str(Path(__file__).parents[1] / "scripts/tw_refresh.py"))[
        "comparison"
    ]
    previous = tmp_path / "P1"
    previous.write_bytes(page(a))
    prior = {hashlib.sha256(page(a)).hexdigest()}
    assert compare(previous, prior, "P1", page(a + "。")) == "same_normalized_text"
    assert compare(previous, prior, "P1", page(b)) == "different_text"
    with pytest.raises(ValueError, match="Previous page"):
        compare(previous, {"1" * 64}, "P1", page(a))
    specific = "鎮咳、袪痰(支氣管炎、喉頭炎、咽頭炎等引起之咳嗽及喀痰)"
    assert indication_code(specific) and indication_code(specific) != indication_code(
        "鎮咳、袪痰"
    )
    assert not indication_code(specific.replace("咽頭炎", "肺炎"))
    assert not indication_code("不適用於咳嗽、喀痰")


def test_antibiotic_indication_keeps_all_restrictions(graph, tmp_path):
    from pharmacy_mcp.domain.models.tw_facts import FactFilters, indication_code
    from pharmacy_mcp.infrastructure.storage.tw_facts import query_facts
    from pharmacy_mcp.infrastructure.storage.tw_graph import connect, metadata

    text = "限用於一般抗生素無效，且具多重抗藥性之革蘭氏陰性菌之嚴重感染。"
    for bad in [
        "不" + text,
        text.split("，且")[1],
        text.replace("嚴重", ""),
        text.replace("陰性", "陽性"),
    ]:
        assert indication_code(bad) is None
    source = graph.parent / "tfda-37.csv"
    source.write_text(
        source.read_text(encoding="utf-8-sig").replace("高血壓。", text),
        encoding="utf-8-sig",
    )
    target = tmp_path / "restriction.db"
    build_graph(tmp_path, target)
    db = connect(target)
    try:
        (row,) = query_facts(db, metadata(db), "P1", FactFilters(), 5)["results"]
        assert row["label_scope"]["qualifiers"] == [
            "severe_infection",
            "multidrug_resistance",
            "standard_antibiotics_ineffective",
        ]
        assert row["susceptibility"] == "not_assessed"
        assert row["origin"] == "permit_field" and row["review"] == "unreviewed"
    finally:
        db.close()


def test_recall_names_are_notice_scoped_and_fail_on_an_old_graph(graph, tmp_path):
    import sqlite3

    def find(system, text):
        return query_graph(graph, text, GraphFilters(system=system), 10)["results"]

    (title,) = find("recall_product", "舊名a")
    (holder,) = find("recall_holder", "舊持有者")
    assert title == holder
    assert title["permit"] == "P1" and title["recall_match_rows"] == [1]
    assert not find("recall_product", "錯證舊名")
    assert not find("name", "舊名")
    assert not find("recall_holder", "持有者")
    assert not find("applicant", "舊持有者")
    assert not find("recall_product", "測試Ａ")
    with sqlite3.connect(graph) as db:
        db.execute("UPDATE manifest SET body=json_remove(body,'$.recall_names')")
    with pytest.raises(ValueError, match="Rebuild"):
        find("recall_product", "舊名")
    assert find("permit", "P1")
    new = tmp_path / "new.db"
    build_graph(tmp_path, new)
    with pytest.raises(ValueError, match="Rebuild"):
        diff_graph(graph, new, io.StringIO())


def test_recall_rows_keep_distinct_batches_and_notice_names(graph, tmp_path):
    path = tmp_path / "tfda-34.csv"
    with path.open("a", encoding="utf8", newline="") as stream:
        fields = ["許可證字號", *SOURCES[34][2].split()]
        csv.DictWriter(stream, fieldnames=fields).writerow(
            {
                "許可證字號": "P1",
                "批號": "L-3",
                "產品": "近名",
                "許可證持有者": "新持有者",
            }
        )
    new = tmp_path / "new.db"
    build_graph(tmp_path, new)
    (item,) = query_graph(
        new, "近名", GraphFilters(system="recall_product", scope="listed"), 10
    )["results"]
    assert item["recall_match_rows"] == [3]
    assert [
        edge["attributes"]["批號"] for edge in item["edges"] if edge["source"] == 34
    ] == ["L-1", "L-3"]
    out = io.StringIO()
    diff_graph(graph, new, out)
    change = json.loads(out.getvalue())
    assert (
        change["observed_count_delta"] == 1 and change["attributes"]["產品"] == "近名"
    )


def test_unchanged_receipt_binds_both_exports_and_databases(graph, tmp_path):
    import runpy
    import sqlite3
    from contextlib import closing
    from pathlib import Path

    from pharmacy_mcp.infrastructure.storage.nhi_index import (
        _CSV_FIELDS,
        NHI_DATASET_URL,
        NHIIndex,
    )

    script = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/tw_refresh.py")
    )
    selected = tmp_path / "selected"
    when = "2026-12-14T04:00:00+00:00"
    observations = [
        {
            "source": i,
            "url": f"https://data.fda.gov.tw/data/opendata/export/{i}/csv",
            "retrieved_at": when,
            "last_modified": None,
        }
        for i in SOURCES
    ]
    retrieval = tmp_path / "retrieval.json"
    retrieval.write_text(json.dumps(observations))
    script["prepare"](graph, tmp_path, tmp_path, selected, set())
    nhi = tmp_path / "nhi.csv"
    with nhi.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=_CSV_FIELDS.values())
        writer.writeheader()
        writer.writerow(
            {
                "藥品代號": "A000000001",
                "藥品英文名稱": "Example",
                "支付價": "1",
                "有效起日": "1150101",
                "有效迄日": "9991231",
            }
        )
    db = tmp_path / "nhi.db"
    NHIIndex(db, auto_download=False).build_from_csv(nhi)
    log = tmp_path / "nhi-retrieval.json"
    log.write_text(json.dumps({"url": NHI_DATASET_URL, "retrieved_at": when}))

    def write(out):
        script["unchanged"](graph, tmp_path, selected, db, out)

    out = tmp_path / "receipt.json"
    write(out)
    receipt = json.loads(out.read_bytes())
    assert receipt.pop("nhi")["received_sha256"] == script["sha"](nhi)
    selection = selected / "selection.json"
    assert receipt == json.loads(selection.read_bytes())
    with pytest.raises(FileExistsError):
        write(out)
    rejected = tmp_path / "bad.json"

    def reject(message):
        with pytest.raises(ValueError, match=message):
            write(rejected)
        assert not rejected.exists()

    def changed(file, data, message):
        prior = file.read_bytes()
        file.write_bytes(data)
        reject(message)
        file.write_bytes(prior)

    changed(
        retrieval, json.dumps(observations + observations[:1]).encode(), "duplicate"
    )
    changed(
        retrieval,
        json.dumps(
            [{**observations[0], "url": "https://example.test"}, *observations[1:]]
        ).encode(),
        "Unverified TFDA",
    )
    changed(
        log,
        json.dumps({"url": NHI_DATASET_URL, "retrieved_at": "2026-12-14"}).encode(),
        "UTC offset",
    )
    changed(
        log,
        json.dumps({"url": "https://example.test", "retrieved_at": when}).encode(),
        "unverified NHI",
    )
    changed(nhi, b"changed", "unverified NHI")
    for folder in (tmp_path, selected):
        changed(folder / "tfda-43.csv", b"changed", "Changed TFDA")
    receipt["sources"][0]["status"] = "retained_truncated_zip"
    changed(selection, json.dumps(receipt).encode(), "selection mismatch")
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("DELETE FROM nhi_drugs")
        conn.commit()
    reject("count mismatch")


@pytest.mark.asyncio
async def test_antibiotic_route_does_not_transfer_to_unverified_snapshot(graph):
    result = await TaiwanGraphProvider(graph).query(
        ProviderQuery(
            text="ceftazidime",
            context={"system": "antibiotic", "scope": "listed", "view": "screen"},
            limit=5,
        )
    )
    assert result.status == "error" and result.data is None
    assert result.errors[0].code == "antibiotic_name_unresolved"
