"""Replay trial registrations, including the reused CLL11 control group."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_shared_controls.py"))
read = M["read"]


def test_cll11_stages_and_single_complement_analysis():
    report = read(D / "u66-controls.json")
    rows = report["reports"]
    assert (
        M["reconcile"](rows)
        == report["cll11"]
        == {
            "enrolled": 787,
            "safety_run_in": 6,
            "randomized": 781,
            "stage_one": 589,
            "shared_controls": 118,
            "additional_randomized": 192,
            "pool": False,
        }
    )
    assert not report["credit"] and not report["clinical_transfer"]
    manifest = D / "u66-trials.json"
    batch = read(ROOT / "src/pharmacy_mcp/data/ddi_batches/20270102-u66b.json")
    for d in batch["decisions"]:
        f = d["findings"][0]
        reg = f["pfs_registry"]
        nct = reg["nct"]
        row = rows[nct]
        assert f["pmid"] == row["pmid"] and d["pair"] == [row["add_on"], "chlorambucil"]
        assert read(manifest)[nct]["sha256"] == reg["sha256"]
        assert (
            reg["time_frame"] == row["time_frame"]
            and reg["hazard_ratio"] == row["analysis"]["paramValue"]
        )
        arms = {v["arm"].split()[0].lower(): v for v in row["arms"].values()}
        for prefix, name in zip(("add_on", "control"), d["pair"], strict=True):
            assert reg[prefix + "_months"] == arms[name]["value"]
            assert reg[prefix + "_n"] == arms[name]["denominator"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder) / "review"
        assert M["audit"](cache, manifest) == report
        trial = read(cache / "u66-NCT01010061.json")
        trial["resultsSection"]["outcomeMeasuresModule"]["outcomeMeasures"][0][
            "denoms"
        ][0]["counts"][0]["value"] = "787"
        with pytest.raises(ValueError, match="analysis arms"):
            M["extract"](trial, "NCT01010061")


def test_duplicate_controls_and_recounted_stage_two_stop():
    for nct, field in [("NCT01998880", "value"), ("NCT02053610", "denominator")]:
        rows = json.loads((D / "u66-controls.json").read_bytes())["reports"]
        rows[nct]["arms"]["OG001"][field] = 0
        with pytest.raises(ValueError):
            M["reconcile"](rows)
