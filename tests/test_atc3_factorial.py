"""Preserve disagreements despite internally balanced arm counts."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
S = ROOT / "scripts"
F = runpy.run_path(str(S / "atc3_factorial.py"))
M = F["M"]


def test_factorial_requires_unique_subsets_and_matching_denominators():
    labels = ["a", "b", "a/b", "placebo"]
    rows = [(label, 3, 1, 2) for label in labels]

    def check(r):
        return F["reconcile"](r, ["a", "b"], [12, 4, 8])

    assert list(check(rows)) == labels
    for other in ["b/a", "a/a", "unknown"]:
        with pytest.raises(ValueError, match="arm"):
            check([*rows[:-1], (other, 3, 1, 2)])
    with pytest.raises(ValueError, match="denominator"):
        check([("a", 3, 0, 2), *rows[1:]])
    with pytest.raises(ValueError, match="Incomplete"):
        check(rows[:-1])
    with pytest.raises(ValueError, match="totals"):
        check([("a", 4, 1, 3), *rows[1:]])


def test_factorial_hold_and_receipts():
    def read(tag):
        return M["read"](D / f"u70-{tag}.json")

    table = read("factorial")
    assert not table["credit"] and not table["clinical_transfer"]
    assert table["allocated_excluded_analyzed"] == [2308, 709, 1599]
    assert table["arms"]["dicyclomine/doxylamine"] == [301, 83, 218]
    assert "dicylomine/pyridoxine" in table["abstract_only_spellings"]
    assert "dicyclomine/doxylamine" in table["table_only_spellings"]
    assert table["pyridoxine_salt_mentions"] == ["hydrochloride", "succinate"]
    p = runpy.run_path(str(S / "atc3_preflight.py"))
    with pytest.raises(ValueError, match="Unresolved intervention identity 28052111"):
        p["check_name_holds"]({"findings": [{"pmid": "28052111"}]})
    report = read("methods")
    assert len(report["records"]) == 1222
    assert len(read("checked")["records"]) == 41
    assert read("reading")["counts"] == {"fulltext_review": 7, "read_abstract": 34}
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        files = [cache / name for name in report["queries"]]
        assert M["join"](cache, D / "sweep-114-u66b.json", files) == report
        assert M["trial_queue"](report, files, "u70-trial") == read("trials")
        checked = M["reconcile"](
            cache, report, read("selection"), read("receipts"), read("preflight")
        )
        assert checked == read("checked")
        assert M["trace_sources"](cache / "u70", checked, read("notes")) == read(
            "sources"
        )
        assert M["reading_pages"](
            cache / "u70", report, checked, read("preflight"), read("notes"), {}
        ) == read("reading")
        assert F["audit"](cache, D) == table
