"""Published margins can flag a mismatch without identifying coadministration."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_arm_margins.py"))
D = ROOT / "docs/architecture/atc3"


def test_no_individual_inference_even_when_overlap_is_forced():
    bounds = M["overlap"]
    assert bounds(18, 5, 15) == {
        "minimum": 2,
        "maximum": 5,
        "concurrent_use": "unknown",
    }
    assert bounds(6, 6, 1) == {"minimum": 1, "maximum": 1, "concurrent_use": "unknown"}
    assert bounds(20, 3, 9)["minimum"] == 0
    for values in [(0, 0, 0), (3, 4, 1), (4, -1, 1), (3, True, 2), (4, 2.1, 2)]:
        with pytest.raises(ValueError):
            bounds(*values)


def test_headings_must_be_literal_and_unambiguous():
    tables = {"A": ["Control (n=18)", "Time (min)"], "B": ["Controls (N = 19)"]}
    assert not M["compare_headers"](tables)
    tables["C"] = ["Control (N=19)"]
    assert M["compare_headers"](tables) == {"Control": {"A": 18, "C": 19}}
    tables["C"].append("Control (n=20)")
    with pytest.raises(ValueError, match="heading"):
        M["compare_headers"](tables)


def test_replay_method_dispositions_and_margins():
    read = M["read"]
    source = read(D / "u73-screen.json")
    result = read(D / "u73-margins.json")
    assert M["M"]["sha"](D / "u73-screen.json") == result["review_sha256"]
    assert source["counts"] == {"abstract_screen": 26, "fulltext_review": 15}
    assert set(source["records"]) == set(read(D / "u70-checked.json")["records"])
    assert (
        not source["credit"]
        and not result["credit"]
        and not result["clinical_transfer"]
    )
    assert set(result["different_headers"]) == {"32062671", "43144193"}
    assert result["different_headers"]["32062671"]["Observation group"] == {
        "1. Table 1": 55,
        "3. Table 3": 41,
    }
    assert result["margins"]["same_cohort_only"] == M["overlap"](18, 5, 15)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder) / "u70"
        assert M["audit"](cache, D) == result
        plan = read(D / "u73-plan.json")
        plan["groups"].pop("vehicle")
        with pytest.raises(ValueError, match="Missing disposition"):
            M["M"]["screen_sources"](
                cache,
                read(D / "u70-checked.json"),
                read(D / "u70-preflight.json"),
                plan,
            )
