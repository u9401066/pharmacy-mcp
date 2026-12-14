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


def test_vial_requests_require_every_canonical_ingredient_and_integer_mg():
    options = {
        "system": "atc",
        "scope": "listed",
        "expected_ingredients": ["tazobactam", "piperacillin"],
    }
    for mg in [
        None,
        {},
        {"piperacillin": 2250},
        {"total": 2250},
        {"piperacillin": 2000, "tazobactam": 0},
        {"piperacillin": 2000, "tazobactam": True},
        {"piperacillin": 2000, "tazobactam": "250"},
        {"piperacillin": 2000, "tazobactam": 250.0},
    ]:
        with pytest.raises(ValueError):
            GraphFilters.model_validate({**options, "vial_mg": mg})
    with pytest.raises(ValueError):
        GraphFilters(system="atc", scope="listed", vial_mg={"piperacillin": 2000})
    context = GraphFilters.model_validate(
        {**options, "vial_mg": {"tazobactam": 250, "piperacillin": 2000}}
    )
    assert list(context.vial_mg) == ["piperacillin", "tazobactam"]


def test_vial_check_stops_on_conflict_including_other_strength():
    import hashlib
    import json
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_vials import VialCatalog

    permit = "衛署藥製字第000001號"
    url = "https://mcp.fda.gov.tw/exportpdf/" + permit
    terms = {"1": ["A", "aa"], "2": ["B", "bb"]}
    rows = [
        (
            i,
            {
                "成分代碼": code,
                "成分名稱": terms[code][0],
                "含量": amt,
                "含量單位": unit,
            },
        )
        for i, (code, amt, unit) in enumerate(
            [
                ("1", "2", "GM"),
                ("2", "250", "MG"),
                ("1", "4", "GM"),
                ("2", "0.5", "GM"),
            ],
            1,
        )
    ]
    digest = hashlib.sha256(
        json.dumps(
            rows, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()
    doc = {
        "url": url,
        "section": "1.1",
        "sha256": "1" * 64,
        "observed_at": "2026-01-01T00:00:00Z",
        "effective_on": None,
        "jurisdiction": "TW",
    }
    wanted = {"aa": 2000, "bb": 250}
    groups = [
        {"rows": {"aa": 1, "bb": 2}, "mg": wanted},
        {"rows": {"aa": 3, "bb": 4}, "mg": {"aa": 4000, "bb": 500}},
    ]
    source = {
        "atc": "J01CR05",
        "rows_sha256": digest,
        "document": doc,
        "groups": groups,
    }
    payload = {
        "schema_id": "tw-vials/1",
        "exports": dict.fromkeys(["39", "41", "43"], "2" * 64),
        "permits": {permit: source},
    }
    catalog = VialCatalog.model_validate(payload)
    links = {"source": 39, "attributes": {"insert_urls": [url]}}
    atc = {"source": 41, "attributes": {"主或次項": "主", "代碼": "J01CR05"}}
    record = {
        "permit": permit,
        "edges_truncated": False,
        "edges": [links, atc]
        + [{"source": 43, "row": n, "attributes": fields} for n, fields in rows],
    }

    def check(r):
        return catalog.check(r, "J01CR05", wanted, terms)

    assert check(record)["rows"] == {"aa": 1, "bb": 2}
    assert (
        catalog.check(record, "J01CR05", {"aa": 2000, "bb": 500}, terms)["status"]
        == "stop"
    )
    assert check({**record, "edges_truncated": True})["status"] == "stop"
    assert check({**record, "edges": record["edges"] + [atc]})["status"] == "stop"
    assert check({**record, "edges": record["edges"][1:]})["status"] == "stop"
    drift = deepcopy(record)
    drift["edges"][-1]["attributes"]["含量單位"] = "MG"
    assert check(drift)["status"] == "stop"
    groups[1]["mg"]["bb"] = 501
    catalog = VialCatalog.model_validate(payload)
    assert check(record)["reason"] == "vial_component_conflict"
    groups[1]["rows"]["bb"] = 2
    with pytest.raises(ValueError, match="Ambiguous"):
        VialCatalog.model_validate(payload)
