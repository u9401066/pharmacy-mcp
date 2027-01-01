"""Distinguish retractions from treatment withdrawal and replay PMID gap queries."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_publication_status.py"))
DATA = ROOT / "docs/architecture/atc3"


def read(name):
    return json.loads((DATA / f"s50{name}.json").read_bytes())


def test_title_cues_do_not_replace_publication_types():
    flag = M["flags"]
    assert not flag({"title": "Outcomes in patients withdrawn from therapy"})
    assert flag({"title": "Retraction Note to: A study"}) == ["check_title"]
    assert flag({"publication_types": ["Retracted Publication"]}) == ["retracted"]
    assert flag({"publication_types": ["Retraction Notice"]}) == ["notice"]
    assert flag({"publication_types": ["Expression of Concern"]}) == ["concern"]


def test_plan_only_requests_missing_pmids():
    before = read("-status-history")
    after = read("-status-complete")
    assert before["graph"]["seen"] == 954
    plan = M["missing_plan"](before, "s50")
    receipts = read("index-receipts")
    assert plan == [{k: r[k] for k in ("id", "q", "limit")} for r in receipts.values()]
    assert len(plan) == 5
    assert (
        sorted(p for r in receipts.values() for p in r["pmids"])
        == before["graph"]["missing"]
    )
    assert after["graph"] == {"total": 1049, "seen": 1049, "missing": [], "flagged": []}
    assert M["missing_plan"](after, "s51") == []
    assert before["pending"] == after["pending"] and len(after["pending"]) == 39
    before["graph"]["missing"][0] = "1 OR all"
    with pytest.raises(ValueError):
        M["missing_plan"](before, "s50")


def test_s50_status_receipts_and_replay():
    status = read("-status")
    pending = status["pending"]
    assert pending["29532287"]["s50-bet-sele2"]["flags"] == ["retracted"]
    assert pending["32189109"]["s50-bet-sele2"]["flags"] == ["notice"]
    assert set(pending) == {"29532287", "32189109", "17339748"}
    ledger = read("-access")
    assert len(ledger["studies"]) == 13
    assert ledger["studies"]["37920833"]["access"] == "preview"
    assert "9407741" in ledger["studies"]["28674307"]["next_step"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        receipts = DATA / "s50-receipts.json"
        sweep = DATA / "sweep-114-s49b.json"
        assert M["scan"](cache, [receipts]) == status
        assert M["history"](cache, sweep, [receipts]) == read("-status-history")
        assert M["history"](
            cache, sweep, [receipts, DATA / "s50index-receipts.json"]
        ) == read("-status-complete")
        m = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        assert m["replay_intake"](
            cache / "hits", read("-intake"), read("-receipts")
        ) == {
            "ready": 66,
            "excluded": 3,
            "replaced": 1,
            "prior_pmids": 6,
            "zero_hits": 3,
        }
        assert m["replay_intake"](
            cache / "hits", read("index-intake"), read("index-receipts")
        ) == {
            "ready": 5,
            "excluded": 0,
            "replaced": 0,
            "prior_pmids": 95,
            "zero_hits": 0,
        }
        notes = [
            {"pmid": pid, "basis": v["basis"], "next_step": v["next_step"]}
            for pid, v in ledger["studies"].items()
        ]
        replay = m["study_access"](cache / "review", receipts, "s50", notes)
        for report in (ledger, replay):
            for row in report["studies"].values():
                row.pop("observed")
        assert replay == ledger


def test_newer_metadata_does_not_erase_a_warning(monkeypatch):
    searches = [
        {"id": key, "name": key, "observed": "2027-01-01", "sha256": key}
        for key in ("old", "new")
    ]
    monkeypatch.setitem(M["M"], "read", lambda _path: {r["id"]: r for r in searches})
    monkeypatch.setitem(M["M"], "sha", lambda _path: "sample")
    monkeypatch.setitem(
        M["M"],
        "verified_articles",
        lambda row, _cache: [
            {
                "pmid": "123",
                "publication_types": ["Retracted Publication"]
                if row["id"] == "old"
                else [],
            }
        ],
    )
    r = M["scan"](None, [None], research={"123": {}})
    assert r["graph"]["flagged"] == ["123"]
    assert r["pending"]["123"]["new"]["flags"] == []
