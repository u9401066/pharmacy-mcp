"""Replay registration checks, reviewed study stops and searches."""

import hashlib
import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
S = runpy.run_path(str(ROOT / "scripts/atc3_trial_enrollment.py"))
DATA = S["DATA"]


def read(suffix):
    return json.loads((DATA / f"s49-{suffix}.json").read_bytes())


def test_registry_and_analysis_populations_are_separate():
    data = read("enrollment")
    assert not data["credit"] and not data["clinical_transfer"]
    a, b = (data["records"][p] for p in ("38906614", "23927461"))
    assert (a["registered"]["count"], a["reported"], a["analyzed"], a["status"]) == (
        36,
        32,
        30,
        "different_actual",
    )
    assert (b["registered"]["count"], b["reported"], b["analyzed"], b["status"]) == (
        40,
        80,
        None,
        "planned_only",
    )
    actual = {"count": 32, "type": "ACTUAL"}
    assert S["compare"](actual, 32, 30) == "same_total_only"
    for info, number in [
        (actual, 33),
        (actual, True),
        ({"count": 32, "type": "unknown"}, 30),
    ]:
        with pytest.raises(ValueError):
            S["compare"](info, 32, number)
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert S["screen"](Path(base), "s49", read("enrollment-plan")) == data


def test_reject_wrong_study_changed_arms_or_new_results():
    plan = read("enrollment-plan")[0]
    pid, nct = plan["pmid"], plan["nct"]
    article = {"pmid": pid, "abstract": nct}
    plan["abstract_sha256"] = hashlib.sha256(nct.encode()).hexdigest()
    trial = {
        "hasResults": False,
        "protocolSection": {
            "identificationModule": {"nctId": nct},
            "statusModule": {"lastUpdatePostDateStruct": {}},
            "referencesModule": {"references": [{"pmid": pid}]},
            "armsInterventionsModule": {
                "armGroups": [{"label": a} for a in reversed(plan["arms"])]
            },
            "designModule": {"enrollmentInfo": {"type": "ACTUAL", "count": 36}},
        },
    }
    check = S["reconcile"]
    assert check(plan, trial, article)["status"] == "different_actual"
    for change in (
        {"arms": plan["arms"][:2]},
        {"pmid": "1"},
        {"abstract_sha256": "0" * 64},
        {"nct": "NCT00000000"},
    ):
        with pytest.raises(ValueError):
            check(plan | change, trial, article)
    with pytest.raises(ValueError):
        check(plan, trial | {"hasResults": True}, article)


def test_s49_study_stops_and_search_replay():
    ledger = read("access")
    assert len(ledger["studies"]) == 17
    assert "NCT01624038" in ledger["studies"]["23927461"]["next_step"]
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        m = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        receipts = DATA / "s49-receipts.json"
        assert m["replay_intake"](
            Path(base) / "hits", read("intake"), read("receipts")
        ) == {
            "ready": 66,
            "excluded": 0,
            "replaced": 0,
            "zero_hits": 0,
            "prior_pmids": 10,
        }
        notes = [
            {"pmid": p, "basis": v["basis"], "next_step": v["next_step"]}
            for p, v in ledger["studies"].items()
        ]
        replay = m["study_access"](Path(base) / "review", receipts, "s49", notes)
        for report in (replay, ledger):
            for row in report["studies"].values():
                row.pop("observed")
        assert replay == ledger
