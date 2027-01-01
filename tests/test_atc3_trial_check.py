"""Trial crosswalks retain product uncertainty and paired denominators."""

import os
import runpy
from pathlib import Path

import pytest

M = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/atc3_trial_check.py")
)
FROZEN = M["M"]["read"](M["ROOT"] / "s54-trials.json")


def test_two_periods_and_product_candidates():
    studies = FROZEN["studies"]
    assert studies["24103254"]["decision"] == "hold"
    assert (
        studies["17353373"]["enrolled"] == 13 and studies["17353373"]["completed"] == 12
    )
    cbd = studies["36467779"]
    assert cbd["study_product_ndc"] is None and cbd["decision"] == "ingredient_only"
    assert [label["version"] for label in cbd["comparison"]["ahp"]] == [6, 7]
    assert (
        cbd["cmax"]["subjects"]
        == cbd["auc_inf"]["subjects"]
        == sum(cbd["completed"])
        == 12
    )


def test_do_not_infer_paired_design_from_count_or_reuse_a_ratio():
    m = {
        "type": "PRIMARY",
        "title": "Cmax",
        "paramType": "GEOMETRIC_MEAN",
        "dispersionType": "90% Confidence Interval",
        "denoms": [
            {"units": "Participants", "counts": [{"groupId": "OG000", "value": "24"}]}
        ],
        "populationDescription": "24 independent subjects",
    }
    with pytest.raises(ValueError, match="denominator"):
        M["primary"](m, "Cmax", [], "")
    with pytest.raises(ValueError, match="infinity"):
        M["primary"](m, "0-infinity", [], "")


def test_wrong_label_version():
    root = M["ET"].fromstring(
        f'<document><setId root="{M["SET"]}"/><versionNumber value="11"/></document>'
    )
    with pytest.raises(ValueError, match="identity"):
        M["historical_tablet"](root, 6)


@pytest.mark.skipif(
    not os.getenv("PHARMACY_ATC3_CAPTURE_DIR"), reason="local trial and label captures"
)
def test_verified_replay():
    assert M["reconcile"](Path(os.environ["PHARMACY_ATC3_CAPTURE_DIR"])) == FROZEN
