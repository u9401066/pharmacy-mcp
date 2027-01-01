"""An independent arithmetic check never replaces the article's analysis."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_response_audit.py"))


def test_exact_response_counts_are_symmetric_and_keep_ties():
    exact = M["fisher"]
    # Both extreme tables have weight 1 out of 70.
    assert exact(0, 4, 4, 4) == exact(4, 4, 0, 4) == 2 / 70
    assert exact(4, 8, 4, 8) == 1
    for bad in (
        (True, 4, 1, 4),
        (5, 4, 1, 4),
        (0, 0, 1, 4),
        (0, 4, 0, 4),
        (4, 4, 4, 4),
    ):
        with pytest.raises(ValueError):
            exact(*bad)


def test_binary_screen_rejects_paired_and_incomplete_evidence():
    plan = {
        "design": "independent_parallel_response",
        "format": "ratios",
        "arms": ["A", "B"],
        "analyzed_n": 20,
        "reported": "NS",
    }
    text = "3/10 (30%) vs 5/10 (50%) (P = NS). Time to failure (P = 0.01)."
    result = M["extract"](text, plan)
    assert result["review"] == "same_side_at_0.05"
    for bad in [
        text.replace("3/10", "3)10"),
        text.replace("50%", "51%"),
        text + " 2/4 (50%)",
        text.replace(" (P = NS)", ". Another outcome (P = NS)"),
    ]:
        with pytest.raises(ValueError):
            M["extract"](bad, plan)
    for invalid in [
        {"arms": ["A", "A"]},
        {"design": "crossover"},
        {"analyzed_n": 21},
        {"reported": "not_reported"},
    ]:
        with pytest.raises(ValueError):
            M["extract"](text, plan | invalid)


def test_t43_replay_preserves_reported_claims_without_adding_credit():
    report = json.loads((D / "t43-audit.json").read_bytes())
    assert not report["credit"] and not report["clinical_transfer"]
    rows = report["records"]
    assert rows["22574377"]["reported"] == "lt_0.05"
    assert rows["22574377"]["fisher_two_sided"] == round(M["fisher"](18, 32, 25, 36), 9)
    assert rows["22574377"]["review"] == "check_analysis"
    assert rows["1799473"]["review"] == "same_side_at_0.05"
    assert rows["17107904"]["review"] == "no_numeric_claim"
    assert rows["30650266"]["review"] == "hold" and "arms" not in rows["30650266"]
    gate = json.loads((D / "t43-preflight.json").read_bytes())
    plan = json.loads((D / "t43-plan.json").read_bytes())
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["audit"](Path(folder), gate, plan) == report
        gate["records"]["22574377"]["holds"] = ["version_conflict"]
        with pytest.raises(ValueError, match="held response"):
            M["audit"](Path(folder), gate, plan)
