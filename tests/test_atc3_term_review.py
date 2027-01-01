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


def test_select_pages_keeps_overlap_deterministic_and_does_not_grant_credit():
    tool = runpy.run_path(str(ROOT / "scripts/atc3_term_delta.py"))
    choose = tool["select_pages"]
    sample = {
        "scope": "term_reading_delta_only",
        "credit": False,
        "clinical_transfer": False,
        "records": {
            "123": {"searches": ["a", "b"]},
            "456": {"searches": ["b"]},
            "789": {"searches": ["z", "c"]},
        },
    }
    assert choose(sample) == {"reuse_searches": ["b", "c"]}
    assert choose({**sample, "records": {}}) == {"reuse_searches": []}
    with pytest.raises(ValueError):
        choose({**sample, "credit": True})
    sample["records"]["123"]["searches"] = []
    with pytest.raises(ValueError):
        choose(sample)


@pytest.mark.parametrize(
    ("prior", "current", "unchanged", "added", "attempts"),
    [("t16", "t18", 160, 21, 2), ("t18", "t20", 181, 1, 0), ("t20", "t23", 182, 8, 0)],
)
def test_archived_triage_reopens_only_new_papers(
    prior, current, unchanged, added, attempts
):
    tool = runpy.run_path(str(ROOT / "scripts/atc3_term_delta.py"))
    delta = D / f"{current}-term-delta.json"
    gate = D / f"{current}-archive-preflight.json"
    frozen = M["read"](D / f"{current}-review.json")
    notes, files = M["decisions"](frozen)
    changes = tool["report"](D / f"{prior}-terms.json", D / f"{current}-terms.json")
    assert changes == M["read"](delta)
    assert changes["counts"] == {
        "unchanged": unchanged,
        "new_to_recovery": added,
        "removed": 0,
    }
    assert tool["select_pages"](changes) == M["read"](D / f"{current}-archive.json")
    assert len(notes) == added and len(files) == attempts
    if current == "t18":
        assert notes["25944557"]["action"] == "separate"
        assert notes["12881464"]["action"] == "retrieve"
    elif current == "t20":
        assert notes["26900268"]["action"] == "separate"
    else:
        assert notes["7470183"]["action"] == "evaluate"
        assert notes["23200389"]["action"] == "methods"
    assert M["bind"](changes, M["read"](gate), notes) == frozen["records"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["review"](delta, gate, notes, Path(folder), files) == frozen
