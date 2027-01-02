"""Distinguish summary-only PMIDs from verified detail pages."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_short_index.py"))
read = M["read"]


def test_resolve_exact_missing_set_and_reject_drift():
    parent = {
        "id": "test",
        "limit": 20,
        "q": "a OR b",
        "sha256": "old",
        "pmids": ["1"],
        "total": 3,
    }
    snap = {
        "pmids": ["3", "2", "1"],
        "count": 3,
        "sdk": "0.12.0",
        "parent": "old",
        "observed": "2027-01-02T00:00:00Z",
        "logical_query": "a OR b",
        "physical_query": "a OR b",
        "query_translation": "a OR b",
        "provider_errors": {},
        "provider_warnings": {},
    }
    missing, job = M["recovery"](parent, snap)
    assert missing == ["2", "3"]
    assert job["q"] == "(a OR b) NOT (2[pmid] OR 3[pmid])"
    with pytest.raises(ValueError, match="population"):
        M["recovery"](parent, snap | {"pmids": ["2", "3", "4"]})
    with pytest.raises(ValueError, match="diagnostics"):
        M["recovery"](parent, snap | {"provider_warnings": {"x": ["ignored"]}})


def test_only_completed_replacements_reach_preflight():
    result = read(D / "u91-recovery.json")
    receipts = read(D / "u91-receipts.json")
    assert not result["credit"] and result["verified_remainders"]
    assert result["unique_missing"] == ["30000658"]
    assert result["detail_queries"] == ["30000658[pmid]"]
    for k, row in result["rows"].items():
        assert k not in receipts
        assert row["replacement_sha256"] == receipts[row["replacement"]]["sha256"]
    if root := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(root)
        parents = M["partial_pages"](read(D / "u91-partial.json"), cache)
        assert M["audit"](parents, cache / "u91-index", cache, True) == result
        gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
        assert gate["replay"](cache, D / "u91-preflight.json")["counts"]["pmids"] == 58
