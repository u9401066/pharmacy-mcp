"""Classify capture differences without resolving the underlying quarantines."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_conflict_review.py"))
D = ROOT / "docs/architecture/atc3"
read = M["read"]


def test_snippet_must_match_every_body_and_be_shorter():
    state = M["preview_state"]
    item = {"abstract_snippet": "Dose 1.2 …", "abstract_truncated": True}
    assert state(item, {"Dose 1.2 mg"}) == "prefix"
    assert state(item, {"Dose\u00a01.2 mg"}) == "whitespace_prefix"
    assert state(item, {"Dose 1.2 mg", "Dose 12 mg"}) == "different"
    assert state(item, {"Dose 1.2"}) == "different"
    assert state(item, set()) == "no_reference"
    assert state({}, {"Dose 1.2"}) == "missing"
    assert state({"abstract_snippet": "Dose 1.2"}, {"Dose 1.2"}) == "exact"
    assert state({"abstract_snippet": "Dose 1.2"}, {"Dose 1.2 mg"}) == "different"


def test_text_disagreement_and_metadata_take_precedence_over_format():
    body = {"abstract": "Dose 1 mg", "title": "Study", "doi": "X", "mesh_terms": ["a"]}

    def action(**fields):
        result = M["classify"]([body, {**body, **fields}], False)
        assert result["hold"]
        return result["action"]

    assert action(abstract="Dose 2 mg") == "compare_text"
    assert action(doi="Y") == "check_identity"
    assert action(doi="x", mesh_terms=["b"]) == "check_indexing"
    assert action(title="Another") == "check_identity"
    assert action(publication_types=["Published Erratum"]) == "check_publication_status"
    assert M["classify"]([body], True)["action"] == "check_publication_status"
    assert action(abstract=None) == "retrieve_text"


def test_conflict_dispositions_remain_bound_to_both_sources(tmp_path):
    sweep = D / "sweep-114-t03b.json"
    status = D / "t03b-status.json"
    report = read(D / "t04-conflicts.json")
    assert report["sweep_sha256"] == M["sha"](sweep)
    assert report["status_sha256"] == M["sha"](status)
    assert set(report["records"]) == set(read(sweep)["conflicts"])
    assert all(row["hold"] for row in report["records"].values())
    assert not report["credit"] and not report["clinical_transfer"]
    assert report["counts"] == {
        "check_capture_format": 179,
        "check_spacing": 8,
        "retrieve_text": 40,
    }
    assert report["records"]["6897933"]["previews"] == {"prefix": 1}
    wrong = tmp_path / "mixed.json"
    wrong.write_text(json.dumps({**read(status), "sweep_sha256": "different"}))
    with pytest.raises(ValueError, match="Mixed"):
        M["report"](tmp_path, sweep, wrong)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["report"](Path(folder), sweep, status) == report


def test_changed_receipts_are_distinct_from_changed_text_and_dropped_holds():
    def sample(study, review):
        return {
            "through": study,
            "sweep_sha256": study,
            "status_sha256": study,
            "records": {p: {"hold": True, "action": v} for p, v in review.items()},
        }

    old = sample("old", {"a": "x", "b": "x", "c": "x", "d": "x"})
    new = sample("new", {"b": "x", "c": "y", "d": "x", "e": "x"})
    prior = {pid: {"v1": ["a"], "v2": ["b"]} for pid in old["records"]}
    current = {pid: {"v1": ["a"], "v2": ["b"]} for pid in new["records"]}
    current["b"]["v1"].append("extra")
    current["d"]["v3"] = ["extra"]
    result = M["changes"](old, prior, new, current)
    assert {pid: row["action"] for pid, row in result["changes"].items()} == {
        "a": "missing_hold",
        "b": "changed_receipts",
        "c": "changed_review",
        "d": "changed_versions",
        "e": "new_hold",
    }
    assert result["changes"]["a"]["current"] is None
    assert all(row["hold"] for row in result["changes"].values())


def test_t79_prior_abstract_preview_is_not_a_second_finding():
    report = read(D / "t79-conflicts.json")
    delta = read(D / "t79-changes.json")
    assert delta["counts"] == {"new_hold": 1, "changed_receipts": 4, "unchanged": 223}
    assert delta["changes"]["30704023"]["action"] == "new_hold"
    row = delta["changes"]["9241098"]
    assert row["prior"] == row["current"] == report["records"]["9241098"]
    assert row["current"]["full_abstract_variants"] == 1
    assert row["current"]["previews"] == {"prefix": 1}
    assert row["current"]["changed"] == ["abstract", "mesh_terms"]
    assert row["hold"] and not delta["credit"] and not delta["clinical_transfer"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        args = (Path(folder), D / "sweep-114-t78b.json", D / "t78b-status.json")
        assert M["report"](*args) == report
        assert (
            M["compare"](*args, D / "sweep-114-t03b.json", D / "t03b-status.json")
            == delta
        )
