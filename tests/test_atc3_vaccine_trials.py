"""A vaccine's primary comparison and overall denominator may both be wrong for an interaction."""

import os
import runpy
from pathlib import Path

import pytest

V = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/atc3_vaccine_trials.py")
)
DATA = V["ROOT"]
TRIALS = V["read"](DATA / "s55-trials.json")


def test_use_only_the_same_vaccine_and_time():
    hr = TRIALS["studies"]["38478634"]["review"]
    assert [
        hr["Day 14"]["gmt_iu_ml"][k]["n"]
        for k in ("Group 1 VRVg-2+HRIG", "Group 4 VRVg-2")
    ] == [213, 69]
    assert [
        hr["Day 28"]["gmt_iu_ml"][k]["n"]
        for k in ("Group 1 VRVg-2+HRIG", "Group 4 VRVg-2")
    ] == [239, 77]
    je = TRIALS["studies"]["24873986"]["review"]
    assert je["pp_gmc_iu_ml"]["JE+Rabies"]["n"] == 96
    assert je["mitt_percent_ge_0_5"]["JE+Rabies"]["n"] == 98
    assert je["gmc_ratio_plus_over_without"]["ciLowerLimit"] == "0.71"
    assert not TRIALS["clinical_transfer"]


def test_cannot_use_overall_denominator_or_substitute_another_arm():
    m = {
        "groups": [{"id": "A", "title": "G1"}],
        "populationDescription": "PPAS",
        "dispersionType": "95% Confidence Interval",
        "paramType": "NUMBER",
        "title": "Rabies",
        "classes": [{"title": "Day 28"}],
        "denoms": [
            {"units": "Participants", "counts": [{"groupId": "A", "value": "239"}]}
        ],
    }
    with pytest.raises(ValueError, match="arm"):
        V["result"](m, "Day 28", ["G1", "G4"], "PPAS", "NUMBER")
    with pytest.raises(KeyError, match="denoms"):
        V["result"](m, "Day 28", ["G1"], "PPAS", "NUMBER")


@pytest.mark.skipif(not os.getenv("PHARMACY_ATC3_CAPTURE_DIR"), reason="local captures")
def test_study_replay():
    assert V["reconcile"](Path(os.environ["PHARMACY_ATC3_CAPTURE_DIR"])) == TRIALS
