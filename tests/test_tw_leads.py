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
