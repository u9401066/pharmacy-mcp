"""Keep decimal point conflicts open even when every carton agrees."""

import json
import os
import runpy
from pathlib import Path

import pytest

M = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/atc3_strength_history.py")
)
D = M["D"]


def test_history():
    report = json.loads((D / "s67-history.json").read_bytes())
    for name in ("s65-strength.json", "s67-pages.json"):
        assert report["inputs"][name] == M["sha"](D / name)
    assert report["status"] == "source_difference" and report["effective_date"] is None
    assert not any(
        report[k] for k in ("credit", "clinical_transfer", "allow_conversion")
    )
    docs = report["documents"]
    assert len({doc["url"] for doc in docs}) == len(docs) == 18
    assert [
        (d["section_1_1_mg_per_g"], d["table_description_mg_per_g"], d["table_amount"])
        for d in docs[:2]
    ] == [("120", "12.000000", None)] * 2
    assert [d["phosphate_mg_per_g"] for d in docs[2:]] == ["120"] + ["12.0"] * 15
    assert {float(d["base_equivalent_mg_per_g"]) for d in docs} == {10}
    assert [d["ocr_rejected"] for d in docs if "ocr_rejected" in d] == ["120", "120"]
    assert docs[7]["package_g"] == 6
    assert sum(d["kind"] == "label" for d in docs) == 14


def test_require_reviewed_bytes_and_unambiguous_units():
    with pytest.raises(ValueError, match="page review"):
        M["page_reading"](json.loads((D / "s67-pages.json").read_bytes()), "0" * 64)
    sample = (
        M["PERMIT"]
        + """ 1.1 有效成分及含量 Each gm Contains ： Clindamycin Phosphate 120 mg (eq.to Clindamycin Base 10 mg)
    EACH GM CONTAINS:
    <td data-label="成分代碼">0812000230</td><td data-label="成分名稱">CLINDAMYCIN PHOSPHATE</td>
    <td data-label="含量描述">12.000000</td><td data-label="含量"></td><td data-label="單位">MG</td>"""
    )
    assert M["electronic"](sample)["table_amount"] is None
    for wrong in [
        sample + sample,
        sample.replace("1.1", "1.2"),
        sample.replace("MG", "G"),
        sample.replace("含量描述", "含量"),
        sample.replace("0812000230", "999"),
    ]:
        with pytest.raises(ValueError, match="strength fields"):
            M["electronic"](wrong)


def test_replay_history():
    if not all(
        os.getenv(k) for k in ("PHARMACY_ATC3_CAPTURE_DIR", "PHARMACY_ATC3_TFDA")
    ):
        pytest.skip("Optional archived inserts and catalog")
    assert M["history"](
        Path(os.environ["PHARMACY_ATC3_CAPTURE_DIR"]),
        Path(os.environ["PHARMACY_ATC3_TFDA"]),
    ) == json.loads((D / "s67-history.json").read_bytes())
