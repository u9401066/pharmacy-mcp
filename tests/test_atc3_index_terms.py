"""MeSH indexing is a reading lead, even with a human heading and a registry number."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_index_terms.py"))
read = M["read"]


def test_t50_batched_index_and_manual_screen():
    path = D / "t50-preflight.json"
    gate = read(path)
    report = read(D / "t50-index.json")
    assert report["preflight_sha256"] == M["sha"](path)
    assert not report["credit"] and not report["clinical_transfer"]
    assert set(M["select"](gate)) == report["records"].keys()
    assert (report["total"], report["selected"]) == (313, 159)
    assert gate["records"]["37042928"]["holds"] == ["version_conflict"]
    assert "37042928" not in report["records"]
    assert len(read(D / "t50-receipts.json")) == 17
    for row in read(D / "t50-retries.json").values():
        assert (
            row["follow_up"] in gate["current_sha256"]
            and row["id"] not in gate["current_sha256"]
        )
    notes = read(D / "t50-notes.json")
    targets = {
        pid for pid, r in report["records"].items() if r["action"] == "read_kinetics"
    }
    assert targets == notes["records"].keys() and len(targets) == 6
    assert all(r["next"] and r["reason"] for r in notes["records"].values())
    assert report["records"]["376211"]["action"] == "seek_original"
    assert "Trazodone" in report["records"]["9029745"]["substances"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["audit"](path, Path(folder) / "t50-index.json") == report
        assert (
            runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["replay"](
                Path(folder), path
            )
            == gate
        )


def test_index_excludes_repeats_and_cannot_rescue_an_alert():
    gate = read(D / "t50-preflight.json")
    row = gate["records"]["9029745"]
    for change in (
        {"holds": ["version_conflict"]},
        {"title_matches": ["8"]},
        {"previous": ["old"]},
        {"action": "quarantine"},
    ):
        assert "9029745" not in M["select"](
            {**gate, "records": {"9029745": {**row, **change}}}
        )
    citation = {
        "PMID": "9029745",
        "Article": {"Abstract": {"AbstractText": ["changed"]}},
    }
    capture = {"version": "1", "citation": citation}
    assert M["summarize"]("9029745", capture, row)["action"] == "recheck_source"
    with pytest.raises(ValueError):
        M["summarize"]("123", capture, row)
    citation["CommentsCorrectionsList"] = [{}]
    assert (
        M["summarize"](
            "9029745",
            capture,
            {
                "abstract_sha256": M["hashlib"].sha256(b"changed").hexdigest(),
                "action": "read_other",
            },
        )["action"]
        == "recheck_source"
    )


def test_index_requires_complete_set(tmp_path):
    path = D / "t50-preflight.json"
    f = tmp_path / "fixture.json"
    f.write_text(
        json.dumps(
            {"engine": M["ENGINE"], "gate_sha256": M["sha"](path), "records": {}}
        )
    )
    with pytest.raises(ValueError):
        M["audit"](path, f)
