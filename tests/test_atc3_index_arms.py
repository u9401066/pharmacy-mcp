"""A paper may explain several leads without confirming clinical transfer."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_index_arms.py"))
read = M["read"]


def test_preserve_dual_direction_and_reject_incomplete_notes():
    roles = read(D / "u54-roles.json")
    notes = read(D / "u56-notes.json")
    targets, mapping = M["assign"](roles, notes)
    assert sorted(targets["41035301"]) == ["Fusidic Acid", "Teicoplanin"]
    assert notes[mapping["41035301"]]["decision"] == "hold"
    for changed in [
        notes[:-1],
        notes + notes[:1],
        notes + [dict(notes[0], pmids=["0"])],
        notes + [dict(notes[0], pmids=["999999999"])],
        [dict(notes[0], decision="credit"), *notes[1:]],
    ]:
        with pytest.raises(ValueError):
            M["assign"](roles, changed)


def test_replay_review_and_xml():
    report = read(D / "u56-arms.json")
    files = [
        D / p
        for p in (
            "u54-roles.json",
            "u56-notes.json",
            "u54-receipts.json",
            "u54-preflight.json",
        )
    ]
    assert report["inputs"] == {f.name: M["sha"](f) for f in files}
    assert report["pmids"] == 119 and report["directions"] == 120
    assert len(report["extract"]) == 6 and len(report["xml"]) == 8
    assert {pid for pid, row in report["xml"].items() if row["body_text"]} == {
        "21798674",
        "29370836",
    }
    assert not report["credit"] and not report["clinical_transfer"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        assert M["audit"](*files, c) == report
        xml = c / "review" / report["xml"]["21798674"]["file"]
        with pytest.raises(ValueError, match="Wrong PMC"):
            M["M"]["xml_scope"](xml, "29370836", "PMC3214692")
