"""Query both directions of the three priority drugs on each evidence update."""

import json
import runpy
from pathlib import Path

import pytest

from pharmacy_mcp.application.harness import PharmacyHarness

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_progress.py"))

# Fixed observations, independent of the graph being exercised.
EXPECTED = {
    "imatinib mesylate": {
        "acetaminophen": "21219400",
        "ketoconazole": "15138710",
        "rifampin": "14605865",
    },
    "tamsulosin hcl": {
        "finasteride": "25465944",
        "mirabegron": "24755125",
        "paroxetine": "21496064",
    },
    "oxytocin": {
        "calcium chloride": "25935422",
        "dexmedetomidine": "35524415",
        "phenylephrine": "19741494",
    },
}


@pytest.mark.asyncio
async def test_priority_drugs_match_frozen_research_and_keep_dispute():
    latest = M["AFTER"].split("-", 1)[1]

    def load(tag):
        return json.loads((M["ROOT"] / f"progress-114{tag}.json").read_bytes())[
            "evidence"
        ]

    evidence = load("") | load("-" + latest)
    harness = PharmacyHarness()
    for drug, partners in EXPECTED.items():
        row = evidence[drug.upper()]
        for partner, pid in partners.items():
            assert pid in row["after"][partner]
        checks = partners.copy()
        if drug == "imatinib mesylate":
            checks["simvastatin"] = "14612892"
            assert "simvastatin" not in row["after"]
            assert "14612892" in row["held"]["simvastatin"]
        for partner, pid in checks.items():
            previous = None
            for q, p in ((drug, partner), (partner, drug)):
                answer = await harness.query(
                    q, intent="interaction", context={"partner": p}
                )
                page = answer.data["provider_results"]["ddi-evidence"]
                assert pid in page["research"]
                assert any(pid in str(s.uri) for s in answer.sources)
                if partner == "simvastatin":
                    assert (
                        page["uncertainty"] == "unresolved" and page["open_questions"]
                    )
                if previous is not None:
                    assert page["claims"] == previous
                previous = page["claims"]


@pytest.mark.asyncio
async def test_glargine_add_on_is_not_evidence_for_other_insulins():
    harness = PharmacyHarness()
    for q, p in (
        ("insulin glargine", "mk-0941"),
        ("mk-0941", "insulin glargine"),
        ("insulin aspart", "mk-0941"),
    ):
        answer = await harness.query(q, intent="interaction", context={"partner": p})
        page = answer.data["provider_results"]["ddi-evidence"]
        if q == "insulin aspart":
            assert "21994424" not in page["research"]
            continue
        assert set(page["research"]) == {"21994424"}
        (study,) = page["claims"][0]["studies"]
        assert study["measurements"]["randomized_n"] == 587
        assert study["direction"] == "increased"
        assert "metformin" in study["study_condition"]["population"]
        assert "不推定協同" in study["study_condition"]["limits"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "partner,mean,n,pct", [("metformin", 61.2, 36, 82), ("rosiglitazone", 53.6, 39, 85)]
)
async def test_aspart_factorial_trial_retains_shared_control(partner, mean, n, pct):
    harness = PharmacyHarness()
    for a, b in (("insulin aspart", partner), (partner, "insulin aspart")):
        answer = await harness.query(a, intent="interaction", context={"partner": b})
        page = answer.data["provider_results"]["ddi-evidence"]
        assert answer.status == "partial" and page["resolution"] == "add_on_only"
        assert set(page["research"]) == {"20929990"}
        (claim,) = page["claims"]
        assert claim["joint_response"] and "affected" not in claim
        (study,) = claim["studies"]
        assert study["direction"] == "reported"
        assert "共用" in study["study_condition"]["limits"]
        m = study["measurements"]
        assert (
            m["add_on_insulin_mean_iu"],
            m["add_on_any_hypoglycemia_n"],
            m["add_on_any_hypoglycemia_pct"],
        ) == (mean, n, pct)
        assert (
            m["shared_control_insulin_mean_iu"],
            m["shared_control_any_hypoglycemia_n"],
            m["shared_control_any_hypoglycemia_pct"],
        ) == (89.6, 43, 91)
