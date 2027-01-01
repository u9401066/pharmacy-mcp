"""Check every named section 4 finding without treating it as a new clinical study."""

import hashlib
import os
import runpy
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_contraindications.py"))
D = ROOT / "docs/architecture/atc3"
read = M["read"]


def test_bound_section4_does_not_clear_unknowns():
    raw = (
        '<input id="txtPdrNo" value="demo">'
        '<span class="title-name">4 禁忌</span><div class="toggle-inner">aspirins warfarin</div>'
        '<span class="title-name">7 交互作用</span><div class="toggle-inner">未知</div>'
    ).encode()
    source = {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "section_sha256": {"7": hashlib.sha256("未知".encode()).hexdigest()},
    }
    scan = M["scan"]
    assert scan(raw, "demo", source, ["aspirin", "warfarin"])[
        "absent_from_section7"
    ] == ["warfarin"]
    assert scan(raw, "demo", source, ["aspirin"])["state"] == "no_named_hit"
    with pytest.raises(ValueError, match="source"):
        scan(raw + b" ", "demo", source, [])
    with pytest.raises(ValueError, match="product"):
        scan(raw, "other", source, [])
    with pytest.raises(ValueError, match="section 7"):
        scan(raw, "demo", {**source, "section_sha256": {"7": "changed"}}, [])
    broken = raw.replace("禁忌".encode(), "用法".encode())
    assert scan(
        broken, "demo", {**source, "sha256": hashlib.sha256(broken).hexdigest()}, []
    ) == {"state": "verify_heading"}


def test_all_frozen_mentions_have_an_individual_review():
    path = D / "t08-section4.json"
    report = read(path)
    notes = read(D / "t08-section4-review.json")
    assert notes["source_sha256"] == M["sha"](path)
    assert all(
        not obj["credit"] and not obj["clinical_transfer"] for obj in (report, notes)
    )
    assert report["counts"] == {
        "seats": 306,
        "files": 308,
        "no_named_hit": 234,
        "review_context": 10,
        "other_format": 64,
    }
    assert Counter(r["attempt"] for r in report["records"].values()) == {
        "original": 232,
        "recovery": 56,
        "no_capture": 18,
    }
    assert all(
        M["sha"](D / name) == digest for name, digest in report["inputs"].items()
    )
    hits = {
        (seat, term): (r["code"], check["section4_sha256"])
        for seat, r in report["records"].items()
        for check in r["checks"]
        for term in check.get("mentions", [])
    }
    assert len(hits) == 13 and hits == {
        (seat, term): (note["code"], note["section4_sha256"])
        for seat, items in notes["records"].items()
        for term, note in items.items()
        if note["basis"] and note["next_step"]
    }
    cases = notes["records"]
    assert cases["M01A-2"]["aspirin"]["kind"] == "allergy_history"
    assert cases["C04A-1"]["theophylline"]["kind"] == "allergy_history"
    assert cases["C09C-1"]["aliskiren"]["kind"] == "population_condition"
    assert cases["B01A-1"]["methotrexate"]["kind"] == "dose_condition"
    assert cases["J01F-2"]["midazolam"]["kind"] == "section_difference"
    assert cases["C01E-1"]["warfarin"]["kind"] == "named_restriction"
    retry = report["records"]["A16A-1"]
    assert retry["attempt"] == "recovery" and "coenzyme q10" in retry["partners"]
    assert retry["checks"][0]["state"] == "no_named_hit"
    if folder := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert (
            M["report"]("t07b", Path(folder), Path(folder).parent / "s76tw") == report
        )


def test_replay_incremental_reading_and_review():
    reader = runpy.run_path(str(ROOT / "scripts/atc3_reading_batch.py"))
    batch = read(D / "t08-assays.json")
    assert batch["counts"]["pairs"] == 3
    follow = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/atc3_reading_review.py")
    )
    prior = D / "sweep-114-t05b.json"
    current = D / "sweep-114-t07b.json"
    changes = D / "reading-changes-t07b.json"
    triage = D / "triage-114-t07b.json"
    previous = D / "t06-screen.json"
    gate = D / "t08-follow-preflight.json"
    assert follow["follow_pages"](
        prior, read(current), read(previous), read(triage)
    ) == read(D / "t08-follow.json")
    assert follow["changed_pages"](prior, read(current)) == read(D / "t08-plan.json")
    carry = read(D / "t08-carry.json")
    assert carry.pop("inputs") == {
        p.name: follow["sha"](p) for p in (previous, changes, triage, gate)
    }
    assert (
        follow["carry_candidates"](
            read(previous), read(changes), read(triage), read(gate)
        )
        == carry
    )
    result = read(D / "t08-screen.json")
    assert result["counts"]["one_short"] == 11 and result["counts"]["papers"] == 14
    assert result["records"]["15481"]["state"] == "hold"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            reader["batch"](
                prior,
                current,
                changes,
                Path(folder),
                assay_preflight=D / "t08-plan-preflight.json",
                progress=[D / f"progress-114-{tag}.json" for tag in ("t05b", "t07b")],
                viability_markers=True,
                split_aliases=True,
            )
            == batch
        )
        assert (
            follow["replay_follow_up"](
                Path(folder), changes, triage, gate, D / "t08-notes.json"
            )
            == result
        )
