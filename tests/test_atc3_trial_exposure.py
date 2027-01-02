"""A protocol option and a drug class total are not per-drug exposures."""

import os
import runpy
from pathlib import Path

import pytest

M = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/atc3_trial_exposure.py")
)
D = M["D"]


def test_protocol_changes_stop_inference():
    drug = {
        "name": "Arbidol Hydrochloride Granules",
        "armGroupLabels": ["Group A", "Group B"],
        "description": "recommended but not enforced",
    }
    protocol = {
        "identificationModule": {"nctId": "NCT04273763"},
        "armsInterventionsModule": {"interventions": [drug]},
        "designModule": {"enrollmentInfo": {"type": "ACTUAL", "count": 18}},
        "statusModule": {
            "lastUpdatePostDateStruct": {"date": "2020-05-01"},
            "overallStatus": "UNKNOWN",
        },
    }
    record = {"protocolSection": protocol, "hasResults": False}
    result = M["exposure"](record, [12, 6], [12, 6], [10, 4])
    assert result == M["read"](D / "v04-exposure.json")
    assert (
        not result["credit"]
        and result["arbidol"] is None
        and result["hydroxychloroquine_sulfate"] is None
    )
    with pytest.raises(ValueError):
        M["exposure"](record, [12, 6], [12, 6], [10, 7])
    with pytest.raises(ValueError):
        M["exposure"](record | {"hasResults": True}, [12, 6], [12, 6], [10, 4])
    drug["description"] = "mandatory"
    with pytest.raises(ValueError):
        M["exposure"](record, [12, 6], [12, 6], [10, 4])


def test_all_prioritized_sources_have_locators():
    notes = M["read"](D / "v04-notes.json")
    trace = M["read"](D / "v04-trace.json")
    assert len(notes) == len(trace["records"]) == 35
    assert not trace["credit"] and all(
        r["text_sha256"] for r in trace["records"].values()
    )
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay"](Path(base)) == M["read"](D / "v04-exposure.json")
