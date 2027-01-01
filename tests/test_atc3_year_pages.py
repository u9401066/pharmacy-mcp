"""Cross-year visibility is not independent replication."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_year_pages.py"))


def test_epoetin_windows_reconcile_with_original_and_summary_follow_up():
    source = D / "t19-short.json"
    parent = M["read"](source)["receipts"]["t19-epo-listed"]
    result = M["read"](D / "t19-years.json")
    assert result["source_sha256"] == M["sha"](source)
    assert not result["credit"] and not result["clinical_transfer"]
    years = [1900, 2000, 2006, 2011, 2017, 2028]
    assert M["plan"](parent, "t19-epoy", years) == M["P"]["plan"](result["receipts"])
    assert set(result["overlap"]) == {"21450214", "28203295"}
    assert (result["hits"], result["unique"], len(result["additional_pmids"])) == (
        170,
        168,
        88,
    )
    partial = D / "t19-partial.json"
    short = M["read"](D / "t19s-short.json")
    assert short["input_sha256"] == M["sha"](partial)
    assert short["book_filter"]["unresolved"] == ["32491699"]
    assert short["book_filter"]["matched"] == ["30969664"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert M["report"](source, parent["id"], "t19-epoy", years, cache) == result
        recover = runpy.run_path(str(ROOT / "scripts/atc3_short_page.py"))
        assert recover["report"](partial, cache, "t19s") == short


def test_subdivision_stops_on_drift_truncation_or_equal_count_substitution():
    hit = {"pmid": "11", "title": "A", "abstract": "same"}
    parent = {
        "id": "p",
        "engine": "sdk",
        "q": "term[ti]",
        "limit": 1,
        "total": 2,
        "pmids": ["11"],
    }
    with pytest.raises(ValueError):
        M["plan"](parent, "yr", [2001, 2001, 2004])

    def merge(a, b, total):
        return M["merge"](
            parent,
            {"y": {"total": total, "pmids": [a["pmid"], b["pmid"]]}},
            {"p": [hit], "y": [a, b]},
        )

    other = {**hit, "pmid": "22"}
    assert merge(hit, other, 2)["additional_pmids"] == ["22"]
    with pytest.raises(ValueError, match="Changed paper"):
        merge({**hit, "abstract": "changed"}, other, 2)
    with pytest.raises(ValueError, match="Subdivide"):
        merge(hit, other, 3)
    with pytest.raises(ValueError, match="Unreconciled"):
        merge({**hit, "pmid": "33"}, other, 2)
