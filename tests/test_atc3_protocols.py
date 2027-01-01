import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_protocols.py"))


def read(name):
    return json.loads((M["DATA"] / f"s57-{name}.json").read_bytes())


def test_protocol_reconciliation():
    spec = read("protocols")
    report = read("replay")
    assert not report["credit"] and (not report["clinical_transfer"])
    assert len(report["abstract_sha256"]) == 8 and len(report["sources"]) == 11
    for code, row in spec["trials"].items():
        trial = report["trials"][code]
        if code == "NP28673":
            assert "hold" in row and "registry_pct_90ci" not in trial
        else:
            assert trial["registry_pct_90ci"] == {
                m: row["fda_pct_90ci"][m] for m in M["METRICS"]
            }
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay"](Path(cache)) == report


@pytest.mark.parametrize(
    "field", ["arms", "pk_n", "contrast", "estimate", "analyte", "interval", "endpoint"]
)
def test_refuse_wrong_trial_comparison(field):
    row = read("protocols")["trials"]["NP28990"]
    ids = ["OG000", "OG001"]
    analysis = {
        "groupIds": ids,
        "estimateComment": "percentages (Period 3/Period 1)",
        "paramType": "Geometric Least Square Mean Ratio",
        "ciPctValue": "90",
        "ciNumSides": "TWO_SIDED",
        "paramValue": "118",
        "ciLowerLimit": "102",
        "ciUpperLimit": "137",
    }
    outcome = {
        "title": "Cmax of Alectinib: Cohort B",
        "groups": [
            {"id": i, "title": t} for i, t in zip(ids, row["arms"], strict=True)
        ],
        "denoms": [
            {
                "units": "Participants",
                "counts": [{"groupId": i, "value": "16"} for i in ids],
            }
        ],
        "analyses": [analysis],
    }
    check = M["compare"]
    assert check(outcome, "parent_cmax", row) == [118, 102, 137]
    if field == "arms":
        row[field].reverse()
    elif field == "pk_n":
        row[field] = 17
    elif field == "contrast":
        row[field] = "Period 1/Period 3"
    elif field == "estimate":
        analysis["paramValue"] = "117"
    elif field == "interval":
        analysis["ciPctValue"] = "95"
    elif field == "endpoint":
        outcome["title"] = "AUC0-inf of Alectinib"
    else:
        outcome["title"] = "Cmax of RO5468924"
    with pytest.raises(ValueError, match="Protocol mismatch"):
        check(outcome, "parent_cmax", row)
