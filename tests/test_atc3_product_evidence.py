"""Exact product scope and distinct observed and estimated values."""

import os
import runpy
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

import pytest

from pharmacy_mcp.infrastructure.providers.ddi import load_graph

M = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/atc3_product_evidence.py")
)
INDEX = M["read"](M["INDEX"])
NOTES = M["read"](M["NOTES"])


def test_all_reviewed_pairs_are_bound_to_a_permit_and_original_study():
    records = M["checked"](INDEX, NOTES)
    graph = load_graph(M["PREFIX"])
    assert INDEX["snapshot"] == graph.snapshot
    direct = {
        (frozenset(c["pair"]), s["pmid"])
        for c in graph.reports["claims"]
        for s in c.get("studies", [])
        if s["relation"] in ("primary_source", "supporting_endpoint")
    }
    assert (
        len(records) == 29 and sum(bool(x["captures"]) for x in records.values()) == 27
    )
    count = 0
    for k, entry in records.items():
        review = NOTES["seats"][k]
        for partner, link in review["pairs"].items():
            assert (frozenset((entry["name"].lower(), partner)), link["pmid"]) in direct
            count += 1
    assert count == 37
    assert sum(len(r["pairs"]) >= 3 for r in NOTES["seats"].values()) == 8


def test_no_inheritance_from_oral_to_eye_or_unmapped_product():
    eye = M["lookup"]("AC47370417")
    assert (
        eye["route"] == "ophthalmic"
        and not eye["pairs"]
        and not eye["clinical_transfer"]
    )
    assert M["lookup"]("AC24789100")["route"] == "oral"
    assert M["lookup"]("AC42770100")["permit"] is None
    for text in ("erythromycin", "AC47370417 ", "AC4737"):
        with pytest.raises(ValueError, match="exact NHI"):
            M["lookup"](text)
    changed = deepcopy(NOTES)
    changed["seats"]["S01A-3"]["pairs"] = {"losartan": {"pmid": "9542475"}}
    with pytest.raises(ValueError, match="Unresolved product"):
        M["checked"](INDEX, changed)
    changed = deepcopy(NOTES)
    changed["seats"]["C09C-3"]["pairs"]["fluconazole"]["pmid"] = "9542475"
    with pytest.raises(ValueError, match="Unbound"):
        M["checked"](INDEX, changed)
    assert M["terms"]("esomeprazole Rifampicin", ["omeprazole", "rifampin"]) == [
        "rifampin"
    ]


def test_digoxin_auc_discrepancy_retains_label_and_study():
    response = M["lookup"]("BC26216100")
    link = response["pairs"]["digoxin"]
    assert (
        response["approved_label_version"] is None and not response["clinical_transfer"]
    )
    assert link["status"] == "source_difference" and link["pmid"] == "27350625"
    assert response["study_urls"]["digoxin"].endswith("/27350625/")
    auc = link["auc"]
    pct = 100 * (Decimal(str(auc["combination"])) / Decimal(str(auc["control"])) - 1)
    assert pct.quantize(Decimal("0.1")) == Decimal("15.6")
    assert auc["label_increase_percent"] == auc["paper_increase_percent"] == 27
    assert "15.6%" in link["limits"]
    assert len(M["lookup"]("BC21914100")["pairs"]) == 3


def test_optional_replay_of_each_label_and_checked_section():
    if not (cache := os.getenv("PHARMACY_ATC3_PK_LABELS")):
        pytest.skip("Optional TFDA label receipts")
    assert M["capture"](Path(cache)) == INDEX
