"""A complete PMID index can direct retrieval but never counts as clinical evidence."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_capped_index.py"))
read = M["read"]


def test_only_same_population_with_exact_translation_inputs_may_expand():
    parent = {"q": "term", "pmids": ["1"], "total": 3, "sha256": "original"}
    snapshot = {
        "parent": "original",
        "physical_query": "term",
        "logical_query": "term",
        "sdk": M["SDK"],
        "observed": "2027-01-01T00:00:00Z",
        "query_translation": "term[All Fields]",
        "provider_errors": {},
        "provider_warnings": {},
        "pmids": ["2", "3", "1"],
        "count": 3,
    }
    assert M["validate"](parent, snapshot) == ["2", "3"]
    for delta in [
        {"pmids": ["4", "2", "3"]},
        {"count": 4},
        {"pmids": ["1", "1", "3"]},
        {"pmids": ["1", "2", "na"]},
        {"physical_query": "other"},
        {"logical_query": "other"},
        {"parent": "other"},
        {"query_translation": ""},
        {"provider_warnings": {"output_messages": ["changed"]}},
        {"provider_errors": {"fields_not_found": ["x"]}},
        {"observed": "2027-01-01"},
    ]:
        with pytest.raises(ValueError):
            M["validate"](parent, snapshot | delta)


def test_u86_deduplicate_before_collecting_all_eight_overflows():
    source = D / "u83all-receipts.json"
    sweep = D / "sweep-114-u84b.json"
    report = read(D / "u86-index.json")
    receipts = read(D / "u86-receipts.json")
    capped = M["parents"](source)
    assert report["source_sha256"] == M["sha"](source)
    assert report["sweep_sha256"] == M["sha"](sweep)
    assert (
        not report["held"] and not report["credit"] and not report["clinical_transfer"]
    )
    assert report["reconciled"].keys() == capped.keys() and len(capped) == 8
    ids = set()
    for k, v in report["reconciled"].items():
        row = capped[k]
        assert (
            len(set(v["additional"]) | set(row["pmids"])) == row["total"] == v["count"]
        )
        assert len(v["additional"]) == row["total"] - row["limit"]
        ids.update(v["additional"])
    assert len(ids) == report["unique_additional"] == 1361
    assert report["already_archived"] == 271
    pages = [p for v in receipts.values() for p in v["pmids"]]
    assert len(receipts) == 11 and len(pages) == len(set(pages)) == 1090
    assert sorted(pages, key=int) == report["missing"]
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(base)
        assert M["plan"](source, c / "u86-index", sweep, "u86") == report
        assert M["reconcile"](report, c) == receipts
        with pytest.raises(ValueError, match="Missing detail page"):
            M["reconcile"](report | {"plan": report["plan"][:-1]}, c)
        gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
        assert gate["replay"](c, D / "u86-preflight.json")["counts"]["repeated"] == 0
