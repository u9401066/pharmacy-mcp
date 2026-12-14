"""Only synthetic exports are used. No Internet or local credentials."""

import json
import runpy
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
URL = "https://docs.google.com/spreadsheets/d/example/edit#gid=12"
TODAY = date(2026, 12, 14)


@pytest.fixture
def leads(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return runpy.run_path(str(ROOT / "scripts/tw_leads.py"))


def test_hospital_code_is_not_a_permit_or_a_timeline(leads):
    check = leads["hospital"]
    page = "查詢關鍵字 <span>example</span>"
    row = '<td data-th="藥品資訊">AAA1<br>商品名：Example<br>學名：Example 1mg<br>異動日期：2021-01-01<br></td>'
    single = check((page + row).encode(), "example", TODAY)
    assert single["rows"][0]["status"] == "candidate_only"
    assert "Example" not in str(single)
    double = check(
        (page + row + row.replace("2021", "2025").replace("1mg", "2mg")).encode(),
        "example",
        TODAY,
    )
    assert [r["status"] for r in double["rows"]] == ["stop_multiple_products"] * 2
    assert (
        check((page + "<div>查無相關資訊!</div>").encode(), "example", TODAY)["status"]
        == "no_result_on_page"
    )
    for bad in [
        page,
        page.replace("example", "other") + row,
        page + row.replace("異動日期", "生效日期"),
    ]:
        with pytest.raises(ValueError):
            check(bad.encode(), "example", TODAY)


def test_sheet_rejects_formulas_and_excludes_raw_rows(leads, monkeypatch):
    check = leads["sheet"]
    env = check.__globals__
    data = {
        "edges_truncated": False,
        "edges": [
            {"source": 37, "attributes": {"劑型": "糖漿劑"}},
            {
                "source": 43,
                "attributes": {"成分代碼": "0100000000", "成分名稱": "example"},
            },
        ],
    }
    monkeypatch.setitem(env, "metadata", lambda _db: {"snapshot": "demo"})
    monkeypatch.setitem(env, "_edges", lambda _db, _permit: data)
    head = "permit,form,code,name\n"
    row = "衛署藥製字第000001號,糖漿劑,0100000000,Example\n"

    def read(text, url=URL):
        return check(None, text.encode(), url, TODAY)

    item = read(head + row)
    assert item["records"] == [{"row": 2, "status": "candidate_only"}]
    assert "example" not in str(item).lower() and "衛署" not in str(item)
    assert [
        x["status"] for x in read(head + row + row.replace("糖漿劑", "錠劑"))["records"]
    ] == ["stop_duplicate", "stop_conflict"]
    assert (
        read(head + row.replace("Example", "other"))["records"][0]["status"]
        == "stop_conflict"
    )
    for bad in [
        head,
        head + row.replace("Example", "=A1"),
        head.replace("name", "name,private") + row,
    ]:
        with pytest.raises(ValueError):
            read(bad)
    with pytest.raises(ValueError):
        read(head + row, URL + "&token=secret")


def test_plan_requires_frozen_snapshot(leads, monkeypatch):
    plan = leads["plan"]
    from tw_gap_history import read_report

    report = json.loads(
        read_report(ROOT / "docs/architecture/audits", "tw-profile-gaps-r4-v7.json")
    )
    monkeypatch.setitem(plan.__globals__, "metadata", lambda _db: {"snapshot": "other"})
    with pytest.raises(ValueError, match="Wrong snapshot"):
        plan(None, report)


def test_insert_search_form_and_wrong_permit_cannot_supply_a_label(leads, tmp_path):
    receipt = leads["page_receipt"]
    permit = "衛署藥製字第001234號"
    target = tmp_path / (permit + ".raw")
    with pytest.raises(ValueError, match="Missing"):
        receipt(tmp_path, permit)
    with pytest.raises(ValueError, match="full permit"):
        receipt(tmp_path, "../001234")
    field = '<input id="txtPdrNo" value="{}">'
    search = "<title>藥品仿單查詢平台-西藥品仿單資料查詢</title>"
    target.write_text(search + field.format("") + "有效成分及含量")
    assert receipt(tmp_path, permit)["status"] == "search_form"
    heading = '<span class="title-name">1 成分</span>'
    title = "<title>藥品仿單查詢平台-仿單資料</title>"
    for page in (
        search + field.format(permit) + heading,
        title + field.format("內衛藥製字第001234號") + heading,
        title + field.format(permit) * 2 + heading,
        title + field.format(permit),
    ):
        target.write_text(page)
        assert receipt(tmp_path, permit)["status"] == "stop_unverified"
    target.write_text(title + field.format(permit) + heading)
    assert receipt(tmp_path, permit)["status"] == "candidate_only"


def test_insert_batch_keeps_box_only_and_requires_control(leads, tmp_path, monkeypatch):
    check = leads["insert_pages"]
    control, missing, box, linked = (f"衛署藥製字第{i:06}號" for i in range(4))
    edges = {
        p: [{"source": 37}, {"source": 43}] for p in [control, missing, box, linked]
    }
    for p in [control, box, linked]:
        edges[p].append(
            {
                "source": 39,
                "row": 7,
                "attributes": {
                    "insert_urls": [] if p == box else [leads["EXPORT"] + p],
                    "box_urls": ["box"] if p == box else [],
                },
            }
        )
    env = check.__globals__
    monkeypatch.setitem(env, "validate", lambda _report: {missing, box, linked})
    monkeypatch.setitem(
        env,
        "metadata",
        lambda _db: {"snapshot": "after", "sources": [{"id": 39, "sha256": "digest"}]},
    )
    monkeypatch.setitem(
        env, "_edges", lambda _db, p: {"edges": edges[p], "edges_truncated": False}
    )
    report = {"snapshot": "before", "permits": 4, "cohort_sha256": "cohort"}
    page = '<title>藥品仿單查詢平台-仿單資料</title><input id="txtPdrNo" value="{}"><span class="title-name">1 成分</span>'
    for p in [control, missing, box]:
        (tmp_path / (p + ".raw")).write_text(page.format(control))
    result = check(None, report, tmp_path, TODAY, control)
    assert result["counts"] == {"stop_unverified": 2}
    assert [(r["permit"], r["box_links"]) for r in result["records"]] == [
        (missing, 0),
        (box, 1),
    ]
    edges[control].pop()
    with pytest.raises(ValueError, match="Unbound"):
        check(None, report, tmp_path, TODAY, control)
