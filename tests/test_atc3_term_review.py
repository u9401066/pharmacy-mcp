"""Every changed lead has a traceable decision. None grants clinical credit."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_term_review.py"))
DELTA = D / "t16-term-delta.json"
GATE = D / "t17-archive-preflight.json"
REPORT = D / "t17-review.json"


def test_manual_triage_exhausts_only_changed_reports():
    report = json.loads(REPORT.read_bytes())
    notes, files = M["decisions"](report)
    assert M["bind"](M["read"](DELTA), M["read"](GATE), notes) == report["records"]
    assert report["inputs"] == {p.name: M["sha"](p) for p in (DELTA, GATE)}
    assert not report["credit"] and not report["clinical_transfer"]
    assert report["counts"] == {
        "separate": 24,
        "methods": 18,
        "context": 42,
        "retrieve": 10,
        "indexed": 1,
        "evaluate": 2,
    }
    assert len(notes) == 97 and notes["17309451"]["action"] == "separate"
    assert notes["1962651"]["action"] == "methods"
    assert {pid for pid, item in notes.items() if item["action"] == "evaluate"} == {
        "15230343",
        "18806105",
    }
    assert all(
        entry["state"] in {"notice", "unavailable", "preview"}
        for group in report["access"].values()
        for entry in group
    )
    assert len(files) == 14 and report["access"]["25582578"][0]["state"] == "preview"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["review"](DELTA, GATE, notes, Path(folder), files) == report


@pytest.mark.parametrize(
    "issue", ["absent", "scope", "source", "held", "different_page", "empty_step"]
)
def test_cannot_silently_skip_or_reuse_notes(issue):
    notes, _ = M["decisions"](M["read"](REPORT))
    gate = M["read"](GATE)
    pid = "18806105"
    source = gate["records"][pid]
    if issue == "absent":
        del notes[pid]
    elif issue == "scope":
        gate["through"] = "20270101-t17b"
    elif issue == "source":
        source["abstract_sha256"] = "0" * 64
    elif issue == "held":
        source["holds"] = ["correction"]
    elif issue == "different_page":
        source["current"] = ["other"]
    else:
        notes[pid]["next_step"] = " "
    with pytest.raises(ValueError):
        M["bind"](M["read"](DELTA), gate, notes)
