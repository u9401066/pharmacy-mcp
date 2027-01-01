"""Trial reports can describe subsets, extensions or new denominators."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_registry_reports.py"))
read = M["read"]


def test_flow_counts_are_not_assumed_to_be_enrollment():
    group = {"id": "a", "title": "A"}
    entry = {"type": "STARTED", "achievements": [{"groupId": "a", "numSubjects": "9"}]}
    period = {"title": "Initial", "milestones": [entry]}
    flow = {"groups": [group], "periods": [period]}
    trial = {"hasResults": True, "resultsSection": {"participantFlowModule": flow}}
    assert M["started"](trial, {"count": 9})["state"] == "verify_enrollment_type"
    assert (
        M["started"](trial, {"type": "ACTUAL", "count": 10})["state"]
        == "check_difference"
    )
    with pytest.raises(ValueError, match="availability"):
        M["started"]({**trial, "hasResults": False}, {})
    entry["achievements"].append({"groupId": "a", "numSubjects": "1"})
    with pytest.raises(ValueError, match="counts"):
        M["started"](trial, {})


def test_nine_reviewed_registration_groups():
    path = D / "t11-registry-plan.json"
    doc = read(D / "t11-registry.json")
    rows = doc["records"]
    assert all(M["sha"](D / name) == digest for name, digest in doc["inputs"].items())
    assert not doc["credit"] and not doc["clinical_transfer"]
    assert (
        len(rows) == 9 and sum(len(item["references"]) for item in rows.values()) == 20
    )
    assert not any(row["not_listed"] for row in rows.values())
    assert {n: sorted(row["articles"]) for n, row in rows.items()} == read(
        D / "t09-links.json"
    )["review"]
    stage = rows["NCT02913482"]
    assert stage["registered"]["count"] == 62
    assert [g["participants"] for g in stage["flow"]["groups"].values()] == [4, 17, 41]
    assert rows["NCT02475681"]["flow"]["first_period_total"] == 535
    assert "type" not in rows["NCT01629550"]["registered"]
    assert rows["NCT01629550"]["flow"]["state"] == "no_posted_results"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["audit"](
                Path(folder),
                D / "t09all-receipts.json",
                D / "t09all-preflight.json",
                path,
            )
            == doc
        )
