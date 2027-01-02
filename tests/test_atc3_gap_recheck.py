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


def test_each_new_study_needs_a_supported_disposition_for_each_code():
    gate = {
        "records": {
            "1": {"abstract_sha256": "x", "holds": []},
            "2": {"abstract_sha256": None, "holds": []},
            "3": {"abstract_sha256": None, "holds": ["version_conflict"]},
        }
    }

    def tasks():
        return {
            "a": {"read_sha256": {"1": "x"}, "new_pmids": ["1", "2", "3"]},
            "b": {"read_sha256": {"1": "x"}, "new_pmids": ["1"]},
        }

    def entry(code, pid, status):
        return {
            "code": code,
            "pmids": [pid],
            "status": status,
            "basis": "review",
            "next_step": "verify",
        }

    groups = {
        "first": entry("a", "1", "abstract_review"),
        "second": entry("a", "2", "retrieve_text"),
        "third": entry("a", "3", "hold"),
    }
    check = M["adjudicate_new"]
    with pytest.raises(ValueError, match="Missing new"):
        check(gate, tasks(), groups)
    groups["other"] = entry("b", "1", "abstract_review")
    assert check(gate, tasks(), groups)["new_code_pmids"] == 4
    for changed in (
        {"other": entry("a", "1", "abstract_review")},
        {"second": entry("a", "2", "abstract_review")},
        {"third": entry("a", "3", "retrieve_text")},
        {"first": entry("b", "3", "hold")},
    ):
        with pytest.raises(ValueError):
            check(gate, tasks(), groups | changed)


def test_t80_complete_mapping_includes_a_missing_abstract_and_an_empty_query():
    r = read(D / "t80-recheck.json")
    assert r["new"] == r["new_code_pmids"] == 22
    assert r["distinct"] == 231 and not r["credit"] and not r["clinical_transfer"]
    assert len(r["records"]) == 10
    assert r["records"]["BC09146100"]["decisions"]["29170253"] == "letter"
    assert "29170253" not in r["records"]["BC09146100"]["read_sha256"]
    assert r["decisions"]["letter"]["status"] == "retrieve_text"
    assert read(D / "t80-receipts.json")["t80-ri"]["total"] == 0
    intake = read(D / "t80-intake.json")
    assert len(intake["excluded"]) == 7 and all(
        row["replacement"] in intake["ready"] for row in intake["excluded"].values()
    )
    assert all(M["sha"](D / name) == digest for name, digest in r["inputs"].items())
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["report"](
                Path(folder),
                *(
                    D / f"t80-{tag}.json"
                    for tag in ["one-short", "receipts", "preflight", "notes"]
                ),
            )
            == r
        )


def test_u03_reuses_six_pages_without_counting_archived_pmids_as_new():
    r = read(D / "u03-recheck.json")
    assert (r["archived_pages"], r["archived_pmids"]) == (6, 80)
    assert (r["distinct"], r["page_hits"]) == (422, 522)
    assert r["new"] == r["new_code_pmids"] == 67
    assert not r["credit"] and not r["clinical_transfer"]
    assert len(r["records"]) == 11
    assert r["records"]["AC49339321"]["held"] == ["33478218"]
    assert r["records"]["AC49339321"]["new_pmids"] == []
    assert len(r["additional_after_split"]["u03-per"]) == 96
    assert len(r["decisions"]["missing"]["pmids"]) == 9
    assert all(M["sha"](D / name) == digest for name, digest in r["inputs"].items())
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["report"](
                Path(folder),
                *(
                    D / f"u03-{tag}.json"
                    for tag in ["one-short", "receipts", "preflight", "notes"]
                ),
            )
            == r
        )


def test_reject_shared_pmids_and_stale_archive_baselines(monkeypatch):
    old = read(D / "u03-archive-preflight.json")
    fresh = read(D / "u03-preflight.json")
    monkeypatch.setitem(M["G"], "replay", lambda *_: old)
    for change in (
        {"records": old["records"]},
        {"current_sha256": old["current_sha256"]},
        {"through": "20270102-t99b"},
    ):
        with pytest.raises(ValueError, match="disjoint"):
            M["attach_archive"](D, {**fresh, **change}, D / "archive.json")
    for key in ("u02b-status.json", "sweep-114-u02b.json"):
        with pytest.raises(ValueError, match="baseline"):
            M["attach_archive"](
                D,
                {**fresh, "inputs": {**fresh["inputs"], key: "different"}},
                D / "archive.json",
            )
