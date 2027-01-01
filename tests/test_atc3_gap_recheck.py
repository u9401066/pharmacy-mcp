"""Bounded rechecks report coverage of search pages, not interaction claims."""

import os
import runpy
from pathlib import Path

import pytest

S = Path(__file__).resolve().parents[1] / "scripts"
D = S.parent / "docs/architecture/atc3"
M = runpy.run_path(str(S / "atc3_gap_recheck.py"))
read = M["read"]


def test_overlapping_or_substituted_pmids_cannot_close_a_truncated_page():
    pages = {
        "parent": {"total": 3, "pmids": ["1", "2"], "q": "abc"},
        "a": {"total": 1, "pmids": ["1"], "q": "abc AND 1990:1999[dp]"},
        "b": {"total": 2, "pmids": ["2", "3"], "q": "abc AND 2000:2009[dp]"},
    }
    windows = {"a": "1990:1999", "b": "2000:2009"}
    assert M["split_ids"](pages, "parent", windows) == {"1", "2", "3"}
    for ids in (["3", "4"], ["1", "3"], ["2"], ["2", "2"]):
        pages["b"]["pmids"] = ids
        with pytest.raises(ValueError):
            M["split_ids"](pages, "parent", windows)


def test_t69_one_short_queries_are_bound_to_all_frozen_gaps():
    r = read(D / "t69-recheck.json")
    assert not r["credit"] and not r["clinical_transfer"]
    assert (r["page_hits"], r["distinct"], r["new"]) == (445, 338, 44)
    assert len(r["additional_after_split"]["t69-dan"]) == 17
    assert "3574693" in r["additional_after_split"]["t69-dan"]
    assert len(r["records"]) == 11
    assert r["records"].keys() == read(D / "t67-one-short.json")["records"].keys()
    assert r["records"]["NC01796100"]["access"]["1497051"][0]["state"] == "unavailable"
    assert all(M["sha"](D / name) == digest for name, digest in r["inputs"].items())
    intake = read(D / "t69all-intake.json")
    assert (
        len(intake["excluded"]) == 4
        and intake["ready"] == read(D / "t69all-preflight.json")["current_sha256"]
    )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["report"](
                Path(folder),
                D / "t67-one-short.json",
                D / "t69all-receipts.json",
                D / "t69all-preflight.json",
                D / "t69-notes.json",
            )
            == r
        )
