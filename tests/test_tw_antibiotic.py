"""Offline examples. Matching ingredients do not identify a product."""

import runpy
from pathlib import Path

import pytest

from pharmacy_mcp.domain.models.tw_graph import GraphFilters, check_composition

OPS = runpy.run_path(
    str(Path(__file__).parents[1] / "scripts/tw_antibiotic_handoff.py")
)


def test_decision_requires_active_exact_identity_and_minimal_ready_payload():
    known = {"amoxicillin", "clavulanate"}
    record = {
        "name": "amoxicillin/clavulanate",
        "active": True,
        "atc": "J01CR02",
        "sha256": "f" * 64,
    }
    payload = {
        "decision_status": "ready",
        "selected_drug_id": "demo",
        "selected_drug": "Amoxicillin/Clavulanate",
    }

    def handoff(row, decision):
        return OPS["handoff"]({"demo": row}, decision, known)

    got = handoff(record, payload)["lookup"]
    assert got == {
        "query": "J01CR02",
        "sources": ["tw-graph"],
        "context": {
            "scope": "listed",
            "system": "atc",
            "expected_ingredients": ["amoxicillin", "clavulanate"],
        },
        "limit": 10,
    }
    for change in [
        {"decision_status": "abstained"},
        {"decision_status": "simulated_ready"},
        {"selected_drug_id": "other"},
        {"selected_drug": "Amoxicillin"},
        {"patient_id": "excluded"},
    ]:
        with pytest.raises(ValueError):
            handoff(record, {**payload, **change})
    for change in [{"active": False}, {"atc": "J01CR"}, {"atc": "待確認"}]:
        with pytest.raises(ValueError):
            handoff({**record, **change}, payload)


def test_primary_atc_never_overrides_components_or_missing_quantity():
    a = "amoxicillin"
    b = "clavulanate"
    terms = {"1": ["AMOXICILLIN", a], "2": ["CLAVULANATE POTASSIUM", b]}

    def check(codes, expected, role="主", truncated=False, **changes):
        edges = [{"source": 41, "attributes": {"主或次項": role, "代碼": "J01CR02"}}]
        edges.extend(
            {
                "source": 43,
                "row": i,
                "attributes": {
                    "成分代碼": code,
                    "成分名稱": terms[code][0],
                    "含量": "1.00",
                    "含量單位": "MG",
                    "處方標示": "per tablet",
                    **changes,
                },
            }
            for i, code in enumerate(codes)
        )
        return check_composition(
            {"edges": edges, "edges_truncated": truncated}, "J01CR02", expected, terms
        )

    assert check("21", [a, b])["status"] == "ingredient_candidate"
    assert "different_composition" in check("12", [a])["reasons"]
    assert "not_unique_primary_atc" in check("12", [a, b], "次")["reasons"]
    assert "duplicate_ingredient" in check("1212", [a, b])["reasons"]
    assert "truncated" in check("12", [a, b], truncated=True)["reasons"]
    for fields in [
        {"含量": "0.0000"},
        {"處方標示": ""},
        {"成分代碼": "3"},
        {"成分名稱": "UNKNOWN"},
    ]:
        assert check("12", [a, b], **fields)["status"] == "stop"
    assert check("", [a])["status"] == "stop"


def test_reject_broad_or_duplicate_filters():
    for ctx in [
        {"system": "name", "scope": "listed"},
        {"system": "atc", "scope": "all"},
        {
            "system": "atc",
            "scope": "listed",
            "expected_ingredients": ["AmoXicillin", "amoxicillin"],
        },
    ]:
        with pytest.raises(ValueError):
            GraphFilters.model_validate(
                {"expected_ingredients": ["amoxicillin"], **ctx}
            )
