"""Claims ranking must preserve denominators, gaps and the measurement unit."""

import json
import os
import runpy
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_volume.py"))
SNAP = json.loads((M["ROOT"] / "volume-114.json").read_text(encoding="utf8"))


def claim():
    return {
        "費用年": "114",
        "申報起始年月": "11401",
        "申報結束年月": "11412",
        "藥品代碼": "ABCDEFGHIJ",
        "醫令量_合計": "1",
        M["QTY"]: "8.1",
    }


def test_claim_basis_and_wrong_period():
    r = claim()
    read = M["read_amounts"]
    assert read([r], "114") == {"ABCDEFGHIJ": Decimal("8.1")}
    for rows in (
        [],
        [r, r],
        [{**r, "申報結束年月": "11408"}],
        [{**r, M["QTY"]: "NaN"}],
    ):
        with pytest.raises(ValueError):
            read(rows, "114")


def test_one_code_once_and_never_guess_identity():
    def item(code, name, a="A01AA01"):
        return {
            "有效起日": "1100101",
            "有效迄日": "9991231",
            "ATC代碼": a,
            "單複方": "單方",
            "藥品代號": code,
            "成分": name,
        }

    rows = [
        item("a", "X 10 MG"),
        item("a", "X 10 MG"),
        item("b", "Y"),
        item("c", "X 20 MG", "A01AA02"),
        item("d", "U"),
        item("d", "V"),
        item("e", "A/B"),
        item("f", "Z", "C01AA01"),
    ]
    report = M["rank"](rows, dict.fromkeys("abcde", Decimal("2.1")), {}, "114", 1151214)
    assert report["products"] == {
        "ranked_pool": 3,
        "identity_review": 1,
        "ambiguous": 1,
    }
    assert [(x["name"], x["quantity"]) for x in report["groups"]["A01A"]["top"]] == [
        ("X", "4.2"),
        ("Y", "2.1"),
    ]
    assert report["groups"]["C01A"]["top"] == []


def test_frozen_denominators_and_optional_rebuild():
    g = SNAP["groups"]
    assert len(g) == 188 and sum(min(3, r["atc_count"]) for r in g.values()) == 501
    assert sum(SNAP["products"].values()) == 17733
    assert sum(map(Decimal, SNAP["quantity_by_status"].values())) == Decimal(
        "21596975537.5"
    )
    assert sum(len(r["top"]) for r in g.values()) == 459
    assert sum(len(r["top"]) == 3 for r in g.values()) == 129
    assert [r["name"] for r in g["C10A"]["top"]] == [
        "ROSUVASTATIN",
        "ATORVASTATIN",
        "PITAVASTATIN",
    ]
    assert not g["C09D"]["top"]
    assert M["sha"](M["NAMES"]) == SNAP["source_hashes"]["mapping"]
    if os.environ.get("PHARMACY_ATC3_MASTER") or os.environ.get("PHARMACY_ATC3_CLAIMS"):
        assert (
            M["build"](
                Path(os.environ["PHARMACY_ATC3_MASTER"]),
                Path(os.environ["PHARMACY_ATC3_CLAIMS"]),
            )
            == SNAP
        )
