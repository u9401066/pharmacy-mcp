"""Do not retire changed versions or different exposure arms."""

import os
import runpy
from pathlib import Path

import pytest

M = runpy.run_path(str(Path(__file__).parents[1] / "scripts/atc3_label_reading.py"))
D = M["D"]
R = M["T"]["read"]
OLD = D / "s60-label-queue.json"
NEW = D / "s62-label-queue.json"
NOTES = D / "s63-abstracts.json"


def test_followup_and_exposure_roles():
    notes = R(NOTES)["notes"]
    report = R(D / "s63-followup.json")
    assert report["credit"] is False and report["clinical_transfer"] is False
    assert report["inputs"] == {p.name: M["T"]["sha"](p) for p in (OLD, NEW, NOTES)}
    assert report["reviewed"] == 32 and len(notes) == 32
    assert {k for k, r in notes.items() if r["reason"] == "measured_response"} == {
        "24057153",
        "37836548",
    }
    assert notes["34491372"]["reason"] == "different_drug"
    assert set(report["added"]) == {"41129723", "15989586"}
    assert len(report["removed"]) == 25 and report["pmids_after"] == 83
    tasks = report["schedule"]
    assert {k: len(v) for k, v in tasks.items()} == {
        "read_abstract": 56,
        "keep_exclusion": 14,
        "seek_methods": 13,
    }
    assert "16120067" in tasks["seek_methods"] and "34491372" in tasks["keep_exclusion"]
    assert len(set().union(*tasks.values())) == 83
    assert len(report["access"]) == 10
    assert all(
        x["state"] in {"notice", "unavailable"}
        for v in report["access"].values()
        for x in v
    )
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["report"](OLD, NEW, NOTES, Path(base)) == report


def test_do_not_inherit_conclusions_after_arm_or_version_change():
    pid = "24057153"
    old = {pid: R(NOTES)["notes"][pid]}
    for field, val, action in [
        ("pairs", [{**old[pid]["pairs"][0], "partner": "other"}], "recheck_arms"),
        ("pairs", [{**old[pid]["pairs"][0], "insert_sha256": ["new"]}], "recheck_arms"),
        ("source", {"abstract_sha256": "new"}, "recheck_version"),
    ]:
        after = {pid: {**old[pid], field: val}}
        assert M["classify"](old, after, old) == {action: [pid]}
        with pytest.raises(ValueError, match="Review does not match"):
            M["classify"](old, after, after)
    with pytest.raises(ValueError, match="Unbound"):
        M["classify"]({}, old, old)


def test_s62_leads_with_no_credit():
    Q = runpy.run_path(str(Path(__file__).parents[1] / "scripts/atc3_label_queue.py"))
    queue = R(NEW)
    labels = D / "s62-labels.json"
    assert queue["delta"]["removed"] == ["G02C-3", "H01C-3", "L01D-2"]
    assert queue["delta"]["unchanged"] == len(queue["schedule"]) == 172
    assert queue["task_seats"]["read_abstract"] == 15
    assert R(labels)["with_mentions"] == 34
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base)
        patch = D / "progress-114-s62b.json"
        assert Q["L"]["report"](patch, cache / "s59labels") == R(labels)
        sweep = D / "sweep-114-s62b.json"
        status = D / "s62b-status.json"
        variants = Q["V"]["report"](
            patch, sweep, status, cache, [D / "s50index-receipts.json"]
        )
        assert (
            Q["build"](D / "s60-labels.json", labels, sweep, status, variants) == queue
        )
