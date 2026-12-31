"""Exemplar corroboration is neither normalization nor route verification."""

import json
import os
import runpy
from pathlib import Path

M = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/atc3_identity.py")
)
ROOT = M["ROOT"]


def test_unique_locator_and_single_material_required():
    match = M["match"]
    url = "https://lmspiq.fda.gov.tw/web/DRPIQ/DRPIQ1000Result?licId=01000001"
    entry = ("A10BA02", "錠劑", url, "甲", "B", "X HCL 10 MG")
    registry = {"01000001": {"p"}}
    row = {
        "cn": {"甲"},
        "en": set(),
        "forms": {"錠劑"},
        "ingredients": {"X HCL"},
        "atcs": {"A10BA02"},
        "cancelled": set(),
    }
    info = {"p": row}
    assert match({entry}, registry, info, {})["status"] == "concordant_fields"
    for wrong in ({"X"}, {"X HCL", "Y"}, set()):
        assert match({entry}, registry, {"p": dict(row, ingredients=wrong)}, {})[
            "flags"
        ] == ["ingredient"]
    for ids in ({}, {"01000001": {"p", "q"}}):
        r = match({entry}, ids, info, {("甲", "B"): {"p"}})
        assert "permit" not in r and r["bilingual_leads"] == ["p"]
    assert match(set(), registry, info, {})["status"] == "ambiguous_nhi"
    assert match({entry}, registry, {"p": dict(row, cancelled={"已註銷"})}, {})[
        "flags"
    ] == ["registry_status"]


def test_identity_snapshot_and_optional_full_replay():
    expected = json.loads((ROOT / "identity-114.json").read_bytes())
    assert expected["volume_sha256"] == M["sha"](ROOT / "volume-114.json")
    examples = expected["exemplars"]
    assert len(examples) == 459
    assert sum("permit" in r for r in examples.values()) == 440
    assert sum(bool(r.get("inserts")) for r in examples.values()) == 428
    assert examples["AC470861G0"]["flags"] == ["ingredient"]
    if raw := os.getenv("PHARMACY_ATC3_TFDA"):
        current = M["build"](Path(os.environ["PHARMACY_ATC3_MASTER"]), Path(raw))
        assert json.loads(json.dumps(current)) == expected


def test_bilingual_titles_allow_only_observed_display_differences():
    audit = json.loads((ROOT / "title-114-r5b.json").read_bytes())
    assert audit["counts"] == {"quotes": 5, "hold": 3, "reviewed_mark": 1}
    records = audit["records"]
    result = M["title_result"]
    for code, row in records.items():
        assert result(code, row["nhi"], row["tfda"]) == row["status"]
    assert {code for code, r in records.items() if r["status"] == "hold"} == {
        "AB318961G0",
        "AC324951G0",
        "BC25021100",
    }
    mark = records["BC26536100"]
    assert result("other", mark["nhi"], mark["tfda"]) == "hold"
    assert (
        result("BC26536100", mark["nhi"], [s.replace("10", "20") for s in mark["tfda"]])
        == "hold"
    )
    assert (
        result("BC26536100", mark["nhi"], [s.replace("®", "A") for s in mark["tfda"]])
        == "hold"
    )
    if raw := os.getenv("PHARMACY_ATC3_TFDA"):
        assert (
            M["title_audit"](Path(os.environ["PHARMACY_ATC3_MASTER"]), Path(raw))
            == audit
        )
