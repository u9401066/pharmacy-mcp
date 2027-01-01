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


def test_stage_keeps_chloroquine_and_doxycycline_on_hold():
    read = V["read"]
    patch = DATA / "progress-114-s55b.json"
    current = read(patch)
    assert current["counts"]["seats"]["after"] == {"at_least_1": 296, "at_least_3": 280}
    assert current["counts"]["seats"]["field_match_and_3"] == 182
    vaccine = current["evidence"]["INACTIVATED RABIES VIRUS"]
    assert vaccine["held"] == {"chloroquine": ["31743394"], "doxycycline": ["31743394"]}
    assert vaccine["after"] == {
        "human rabies immunoglobulin": ["38478634"],
        "japanese encephalitis vaccine": ["26005163"],
        "menacwy-crm vaccine": ["24873986"],
    }
    triage = V["M"]
    queue = read(DATA / "sweep-114-s55b.json")
    assert triage["reading_changes"](DATA / "sweep-114-s54b.json", queue) == read(
        DATA / "reading-changes-s55b.json"
    )
    status = read(DATA / "s55b-status.json")
    assert status["graph"] == {
        "total": 1066,
        "seen": 1066,
        "missing": [],
        "flagged": [],
    }
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert triage["queue"](patch, Path(cache)) == read(
            DATA / "triage-114-s55b.json"
        )
        files = [DATA / file for file in queue["receipts"]]
        assert (
            triage["sweep"](
                patch, Path(cache), files, split_reviewed=True, challenges=True
            )
            == queue
        )
        history = runpy.run_path(
            str(
                Path(__file__).resolve().parents[1]
                / "scripts/atc3_publication_status.py"
            )
        )["history"]
        assert (
            history(
                Path(cache),
                DATA / "sweep-114-s55b.json",
                [DATA / "s50index-receipts.json"],
            )
            == status
        )


def test_tfda_route_and_generic_immunoglobulin_are_not_a_formulation_match():
    product = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/atc3_product_evidence.py")
    )
    delta, index, review = product["locations"]("s55b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert product["capture"](Path(cache), "s55b") == V["read"](index)
    row = product["lookup"]("KC00969214")
    assert not row["pairs"] and not row["clinical_transfer"]
    assert "Verorab" in row["next_step"]
    screen = row["route_screen"]
    assert set(screen["product_routes"]) == {"intramuscular", "intradermal"}
    assert screen["studies"]["38478634"]["status"] == "same_route"
    assert screen["studies"]["24873986"]["status"] == "unknown"
    raw = V["read"](review)["route_screens"]["J07B-1"]
    entry = V["read"](index)["records"]["J07B-1"]
    after = V["read"](delta)["evidence"]["INACTIVATED RABIES VIRUS"]["after"]
    for change in (
        {"injection_routes": ["intramuscular"]},
        {"administration_sha256": "0" * 64},
    ):
        with pytest.raises(ValueError):
            product["screen_routes"](entry, "injection", after, raw | change)
