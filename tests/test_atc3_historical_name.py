"""Historical registration and clinical applicability stay separate."""

import os
import runpy
from pathlib import Path

import pytest

from pharmacy_mcp.domain.models.ddi import RIBOFLAVIN_NAME

M = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/atc3_historical_name.py")
)
D = M["ROOT"]
read = M["read"]


def test_replay_historical_riboflavin_does_not_reinstate_a_registration():
    file = D / "u23-name.json"
    record = read(file)
    assert M["sha"](file) == RIBOFLAVIN_NAME["source_sha256"]
    assert record["tfda"]["capture"]["sha256"] == RIBOFLAVIN_NAME["pdf_sha256"]
    assert not record["credit"] and not record["clinical_transfer"]
    assert len(record["codes"]) == 15 and len(set(record["codes"].values())) == 2
    for f, digest in record["inputs"].items():
        assert M["sha"](D / f) == digest
    graph = read(D / "progress-114-u23b.json")["evidence"][M["INGREDIENT"]]
    assert set(graph["after"]) == {"retinol", "folic acid", "triethanolamine myristate"}
    assert graph["held"] == {"retinyl palmitate": ["12495257"]}
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay"](Path(folder)) == record


@pytest.mark.parametrize("bad", ["derivative", "restored", "other_code", "strength"])
def test_do_not_ignore_historical_differences(bad):
    group = read(D / "volume-114.json")["groups"]["A11H"]["top"][2]
    cohort = read(D / "t54-members.json")
    product = read(D / "identity-114.json")["exemplars"][M["CODE"]]
    if bad == "derivative":
        cohort["products"]["A002759100"]["ingredients"] = [
            "RIBOFLAVIN PHOSPHATE SODIUM"
        ]
    elif bad == "restored":
        product["cancelled"] = []
    elif bad == "other_code":
        group["example_code"] = "A002759100"
    else:
        cohort["products"][M["CODE"]]["source_ingredient"] = M["INGREDIENT"] + " 5 MG"
    with pytest.raises(ValueError):
        M["presentations"](group, cohort, product)
