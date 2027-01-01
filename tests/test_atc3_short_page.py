"""Summary-only IDs must stay explicit even after a complete detail retry."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_short_page.py"))
D = ROOT / "docs/architecture/atc3"


def test_t19_preserves_all_short_pages_and_unconfirmed_record():
    source = D / "t17-incomplete.json"
    row = M["read"](D / "t19-short.json")
    assert row["input_sha256"] == M["sha"](source)
    assert not row["credit"] and not row["clinical_transfer"]
    assert len(row["parents"]) == 5 and row["book_filter"]["unresolved"] == ["32491699"]
    assert row["book_filter"]["matched"] == ["32119434", "32809438"]
    assert row["parents"]["t17-epo"]["new_pmids"] == ["19143877"]
    for prior in M["read"](source):
        link = row["parents"][prior["id"]]
        child = row["receipts"][link["follow_up"]]
        assert M["exclude"](prior["q"], link["summary_only"]) == child["q"]
        assert len(child["pmids"]) == min(child["total"], prior["limit"])
        assert set(link["summary_only"]).isdisjoint(child["pmids"])
        assert link["retained"] == prior["returned"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["report"](source, Path(folder), "t19") == row


def test_drift_is_not_a_missing_pmid():
    full = {
        "q": "test",
        "items": [{"pmid": "1", "abstract": "first"}],
        "total": 2,
        "limit": 2,
    }
    found = {
        "id": "a",
        "warnings": [],
        "metadata": {
            "query_executed": True,
            "logical_query": "test",
            "physical_query": "test",
            "requested_limit": 2,
            "materialized_count": 2,
            "provider_sort": "relevance",
            "detail_level": "summary",
        },
        **full,
        "items": [{"pmid": "1"}, {"pmid": "2"}],
    }
    assert M["gap"]({"id": "a"}, full, found) == ["2"]
    for change in (
        {"warnings": ["relaxed"]},
        {"total": 4},
        {"items": [{"pmid": "2"}, {"pmid": "3"}]},
        {"items": [{"pmid": "1"}, {"pmid": "1"}]},
    ):
        with pytest.raises(ValueError):
            M["gap"]({"id": "a"}, full, {**found, **change})
    for result in ({"pmid": "2"}, {"pmid": "1", "abstract": "changed"}):
        with pytest.raises(ValueError):
            M["compare"](full, {"items": [result], "total": 1}, ["2"])
