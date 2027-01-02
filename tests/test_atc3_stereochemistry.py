"""Check the literal stereochemical designation, never a guessed product match."""

import os
import runpy
from pathlib import Path

import pytest

from pharmacy_mcp.domain.models.ddi import D_PENICILLAMINE_NAME

M = runpy.run_path(str(Path(__file__).parents[1] / "scripts/atc3_stereochemistry.py"))
D = M["ROOT"]


def test_nhi_stereo_receipt_and_structural_controls():
    import json

    ledger = D / "u19-stereo.json"
    report = json.loads(ledger.read_bytes())
    assert M["sha"](ledger) == D_PENICILLAMINE_NAME["source_sha256"]
    assert not report["credit"] and not report["clinical_transfer"]
    assert report["members_sha256"] == M["sha"](D / "t54-members.json")
    assert report["volume_sha256"] == M["sha"](D / "volume-114.json")
    assert report["cancelled"] == ["BC17283100"]
    assert {k: v["cid"] for k, v in report["lookups"].items()} == {
        "D-penicillamine": 5852,
        "L-penicillamine": 92863,
        "DL-penicillamine": 4727,
        "Trolovol": 5852,
    }
    if (cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")) and (
        master := os.getenv("PHARMACY_ATC3_MASTER")
    ):
        assert M["report"](Path(master), Path(cache)) == report


def test_missing_or_opposite_isomer_cannot_support_a_reversed_spelling():
    row = {
        "有效起日": "1140101",
        "有效迄日": "1141231",
        "單複方": "單方",
        "ATC代碼": "M01CC01",
        "成分": "PENICILLAMINE D- 300 MG",
    }
    rows = [
        dict(row, 藥品代號=code, 藥品英文名稱=name)
        for code, name in [
            ("BC17283100", "METALCAPTASE 300"),
            ("X000210100", "TROLOVOL 300MG FILM-COATED TABLET"),
            (
                "X000268100",
                "METALCAPTASE 300MG(D-PENICILLAMINE 300MG) ENTERIC COATED TABLETS",
            ),
        ]
    ]
    assert set(M["presentations"](rows)) == M["CODES"]
    for change in [
        {"藥品英文名稱": "(L-PENICILLAMINE 300MG)"},
        {"成分": "PENICILLAMINE 300 MG"},
        {"有效起日": "1150101"},
    ]:
        with pytest.raises(ValueError):
            M["presentations"]([*rows[:2], rows[2] | change])
