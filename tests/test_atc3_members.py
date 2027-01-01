"""The highest-volume item remains frozen even when its registration was cancelled."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_members.py"))
D = M["D"]


def test_all_incomplete_members_and_ranked_codes_are_preserved():
    report = json.loads((D / "t54-members.json").read_bytes())
    for name, digest in report["inputs"].items():
        assert M["sha"](D / name) == digest
    assert not report["credit"] and not report["clinical_transfer"]
    assert len(report["products"]) == 1346 and len(report["seats"]) == 145
    seats = report["seats"]
    assert (
        sum(
            bool(v["cancelled"]) and v["cancelled"] == v["codes"]
            for v in seats.values()
        )
        == 8
    )
    assert sum(len(v["registered_spellings"]) > 1 for v in seats.values()) == 34
    assert set(seats["R05D-2"]["registered_spellings"]) == {
        "NOSCAPINE",
        "NOSCAPINE HCL",
    }
    b2 = seats["A11H-3"]
    assert b2["example_code"] == "N016796100"
    assert len(b2["codes"]) == 15 and b2["codes"] == b2["cancelled"]
    if raw := os.getenv("PHARMACY_ATC3_TFDA"):
        assert (
            M["report"](
                Path(os.environ["PHARMACY_ATC3_MASTER"]),
                Path(os.environ["PHARMACY_ATC3_CLAIMS"]),
                Path(raw),
                D / "triage-114-t52b.json",
            )
            == report
        )


def test_missing_and_duplicated_codes_stop_the_member_audit():
    queue = {"seats": 1, "names": 1, "records": {"x": {"seats": ["A11H-1"]}}}
    volume = {
        "groups": {"A11H": {"top": [{"name": "x", "example_code": "1", "products": 2}]}}
    }
    row = ("1", "A11HA04", "x", "10")
    for rows in [[row], [row, row], [("2", *row[1:]), ("3", *row[1:])]]:
        with pytest.raises(ValueError):
            M["prepare"](queue, volume, {"A11H-1": rows})


def test_t54_access_notices_are_not_full_text():
    report = json.loads((D / "t54-access.json").read_bytes())
    studies = report["studies"]
    assert sum(s["access"] == "notice" for s in studies.values()) == 6
    assert sum(s["access"] == "unavailable" for s in studies.values()) == 2
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        notes = [
            {"pmid": pid, "basis": r["basis"], "next_step": r["next_step"]}
            for pid, r in studies.items()
        ]
        replay = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))["study_access"]
        assert (
            replay(Path(folder) / "review", D / "t53-receipts.json", "t53", notes)
            == report
        )
