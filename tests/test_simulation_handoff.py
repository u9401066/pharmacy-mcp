"""Offline evidence and model boundaries. Optional peer reads never execute peer code."""

import csv
import hashlib
import json
import math
import os
import re
from pathlib import Path

import pytest

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.application.services.simulation import SimulationService

BOLUS_MODEL = "90cf3955f8201421f7249f11f4fbe0a07eb1a884d95d3268c39974e806de53cf"
ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.asyncio
async def test_observed_auc_does_not_need_a_simulator(monkeypatch):
    def unexpected(*_args, **_kwargs):
        pytest.fail("Evidence retrieval must work without a model")

    monkeypatch.setattr(SimulationService, "__init__", unexpected)
    harness = PharmacyHarness()
    report = await harness.query(
        "repaglinide", sources=["ddi-evidence"], context={"partner": "clopidogrel"}
    )
    claim = report.data["provider_results"]["ddi-evidence"]["claims"][0]
    assert claim["affected"] == "repaglinide"
    assert [v["auc_ratio"] for v in claim["observations"]] == [5.1, 3.9]
    assert any(s.uri.endswith("/24971633/") for s in report.sources)
    missing = await harness.query(
        "repaglinide", sources=["ddi-evidence"], context={"partner": "unknown"}
    )
    assert missing.status == "partial"
    assert missing.data["provider_results"]["ddi-evidence"]["resolution"] == "unknown"


@pytest.mark.parametrize("fm, ratio", [(0, 1), (0.5, 1.3333), (1, 2)])
def test_equal_inhibitor_and_ki_does_not_fix_total_auc(fm, ratio):
    result = SimulationService().simulate_cyp_reversible_inhibition(
        "synthetic substrate", "synthetic inhibitor", 10, fm, 1, 1
    )
    assert result["outputs"]["auc_ratio"] == ratio
    assert result["not_for_direct_clinical_decision"] is True


def test_single_bolus_reference():
    service = SimulationService()
    for hour, expected in [(0, 5), (1, 4.5242), (4, 3.3516), (8, 2.2466)]:
        result = service.simulate_concentration_time(
            dose=100, vd=20, ke=2 / 20, time=hour
        )
        assert result["outputs"]["concentration"] == expected
        assert result["output_units"]["concentration"] == "mg/L"


def peer_path(key):
    if not os.environ.get(key):
        pytest.skip(f"Optional peer read requires {key}")
    return Path(os.environ[key])


def check_contract(path, kind, support):
    local = json.loads((ROOT / "agent-contract.json").read_bytes())
    peer = json.loads(path.read_bytes())
    assert peer["schema_version"] == local["schema_version"]
    assert peer["handoff_fields"] == local["handoff_fields"]
    assert peer["provides"]["kind"] == kind
    assert support in peer["provides"]["supports"]
    assert local["provides"]["kind"] not in peer["optional_inputs"]
    assert kind not in local["optional_inputs"]
    return peer


def test_reviewed_lean_snapshot():
    root = peer_path("PHARMACY_LEAN_ROOT")
    check_contract(root / "agent-contract.json", "theorem", "formal_implication")
    for module, digest in {
        "CYPInhibition": "c27b435433b4b1490e33b9541adbf33386637a570cc8e8cb1c2cdeb2023138f4",
        "DDIQuantification": "349dce7e21c0b5f58bd8b08eb9b2c8fdff879ca83d7f07a6d57aca23cc82523d",
        "Convolution": "2edb3f4caf9eb155879de4001bd979b68ea67d9a6f524a87f90a417df55fcc8b",
    }.items():
        source = root / "lean" / f"{module}.lean"
        assert hashlib.sha256(source.read_bytes()).hexdigest() == digest
    assert BOLUS_MODEL in (root / "lean/Convolution.lean").read_text(encoding="utf-8")
    with (root / "docs/proofs.tsv").open(encoding="utf-8") as f:
        rows = {(r["module"], r["name"]): r for r in csv.DictReader(f, delimiter="\t")}
    for key in [
        ("CYPInhibition", "foldChange_at_Ki"),
        ("Convolution", "BolusExport.as_bolus"),
        ("Convolution", "BolusExport.solves_bolus"),
    ]:
        assert rows[key]["status"] == "checked"
        assert set(rows[key]["axioms"].split(",")) == {
            "Classical.choice",
            "Quot.sound",
            "propext",
        }
    assert rows["DDIQuantification", "competitive_at_Ki"]["status"] == "pending"


def test_optional_derivation_contract():
    check_contract(
        peer_path("PHARMACY_DERIVATION_CONTRACT"),
        "derivation",
        "structural_identifiability",
    )


def test_optional_simulation_contract():
    peer = check_contract(
        peer_path("PHARMACY_SIMULATION_CONTRACT"), "simulation", "numerical_behavior"
    )
    assert "theorem" in peer["optional_inputs"]
    assert set(peer["provides"]["required_fields"]) == {
        "protocol",
        "circuit_revision",
        "step",
        "precision",
        "observables",
        "error_budget",
    }


def test_optional_synthetic_bolus_replay():
    raw = peer_path("PHARMACY_BOLUS_REPLAY").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == os.environ["PHARMACY_BOLUS_SHA256"]
    case = json.loads(raw)
    assert case["scope"] == "synthetic"
    assert re.fullmatch("[0-9a-f]{40}", case["archive_commit"])
    assert re.fullmatch("[0-9a-f]{64}", case["archive_sha256"])
    assert case["model_sha256"] == BOLUS_MODEL
    assert case["columns"] == ["mg", "L", "L/h", "h", "mg/L"]
    assert case["rows"]
    service = SimulationService()
    for row in case["rows"]:
        assert all(type(v) in (int, float) and math.isfinite(v) for v in row)
        mass, volume, clearance, hour, external = row
        assert min(mass, volume, clearance) > 0 and hour >= 0 and external > 0
        actual = service.simulate_concentration_time(
            dose=mass, vd=volume, ke=clearance / volume, time=hour
        )
        # Four decimal places in Pharmacy plus an engineering allowance for FP32.
        assert actual["outputs"]["concentration"] == pytest.approx(
            external, abs=0.00006, rel=0
        )
