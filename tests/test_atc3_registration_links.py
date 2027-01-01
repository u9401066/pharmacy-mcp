"""No deduplication of subjects from registration text alone."""

import hashlib
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_registration_links.py"))
D = ROOT / "docs/architecture/atc3"
read = M["read"]


def test_ambiguous_and_unverified_ids_are_never_paired():
    texts = [
        "NCT00000001 NCT00000001",
        "NCT00000001 NCT00000002",
        "NCT00000001",
        "NCT000000010 xNCT00000002",
    ]
    pages = {"s": [{"pmid": str(i), "abstract": s} for i, s in enumerate(texts)]}
    gate = {
        "scope": "preflight_only",
        "credit": False,
        "clinical_transfer": False,
        "through": "sample",
        "records": {
            str(i): {
                "current": ["s"],
                "holds": ["retracted"] if i == 2 else [],
                "abstract_sha256": hashlib.sha256(s.encode()).hexdigest(),
            }
            for i, s in enumerate(texts)
        },
    }
    grouped = M["group"](pages, gate)
    assert grouped["review"] == {} and grouped["search"] == {"NCT00000001": "0"}
    assert grouped["skipped"] == {"multiple_registrations": ["1"], "hold": ["2"]}
    with pytest.raises(ValueError, match="Incomplete"):
        M["group"]({}, gate)
    pages["s"][0]["abstract"] = "changed"
    with pytest.raises(ValueError, match="abstract"):
        M["group"](pages, gate)


def test_registry_and_two_reports_share_only_one_enrollment():
    pages = D / "t09all-receipts.json"
    gate = D / "t09all-preflight.json"
    links = read(D / "t09-links.json")
    plan = read(D / "t09-link-plan.json")
    registered = read(D / "t09-registered.json")
    access = read(D / "t09-access.json")
    assert (
        links["inputs"]
        == registered["inputs"]
        == {p.name: M["sha"](p) for p in (pages, gate)}
    )
    assert not any(
        o[k] for o in [links, registered] for k in ("credit", "clinical_transfer")
    )
    assert len(links["review"]) == 9 and len(links["search"]) == 25
    assert "29804469" in links["skipped"]["hold"]
    assert links["review"][plan["nct"]] == [plan["protocol"], plan["result"]]
    assert registered["registered"] == {"type": "ACTUAL", "count": 181}
    assert registered["analyzed"] == 132
    assert registered["enrollment_check"] == "same_total_only"
    assert all(registered[key] == value for key, value in plan.items())
    assert access["receipts_sha256"] == M["sha"](pages)
    assert access["studies"]["8524578"]["access"] == "unavailable"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert M["links"](cache, pages, gate) == links
        assert M["reconcile"](cache, pages, gate, plan) == registered
        with pytest.raises(ValueError, match="arm totals"):
            M["reconcile"](cache, pages, gate, {**plan, "reported": 182})
        with pytest.raises(ValueError, match="intervention"):
            M["reconcile"](cache, pages, gate, {**plan, "interventions": {}})
        for pid, row in access["studies"].items():
            assert (
                M["sha"](cache / "review" / f"t09-full-{pid}.json")
                == row["response_sha256"]
            )
        runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["replay"](cache, gate)


def test_trial_endpoints_use_original_results_and_do_not_credit_add_on():
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    plan = read(D / "t09-registered.json")
    packets = ROOT / "src/pharmacy_mcp/data/ddi_batches"
    preflight = read(D / "t09all-preflight.json")
    for tag in ("t09a", "t09b"):
        packet = read(packets / f"20270101-{tag}.json")
        for decision in packet["decisions"]:
            gate["check_selection"](preflight, decision)
    trial = read(packets / "20270101-t09a.json")
    study = trial["decisions"][0]["findings"][0]
    assert study["pmid"] == plan["result"]
    assert study["measurements"]["primary_n"] == plan["analyzed"]
    assert study["measurements"]["randomized"] == plan["reported"]
    condition = trial["conditions"][0]
    assert condition["locator"] == "Results / p[1-5]"
    triage = read(D / "triage-114-t09b.json")
    assert triage["records"]["ZINC GLUCONATE"]["needed"] == 1
    patch = read(D / "progress-114-t09b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 330, "at_least_3": 306}
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        update = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        assert (
            update["xml_hash"](
                Path(folder) / "review/PMC10407567.xml",
                study["pmid"],
                condition["locator"],
            )
            == condition["source_sha256"]
        )
        product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
        product["extend_review"](
            read(D / "product-114-t09b-review.json"), Path(folder) / "pklabels", "t09b"
        )


def test_paired_ids_are_leads_only_and_conflicting_registrations_stop():
    paired = M["paired_registration"]
    eu = "EudraCT 2014-002300-24"
    assert paired(eu + "; ISRCT number, N14174793") == ("2014-002300-24", "14174793")
    assert paired(
        "EudraCT number: 2014-002,300-24 and International Standard RCT Number: 14,174,793"
    ) == ("2014-002300-24", "14174793")
    assert not paired(eu + "; 14174793")
    assert not paired(eu + "; ISRCTN 14174793,123")
    assert not paired(eu + "; ISRCTN 14174793 NCT00000001")
    texts = [
        eu + " ISRCTN 14174793",
        eu + " ISRCTN 14174794",
        eu + " ISRCTN 14174793 ISRCTN 14174794",
    ]
    page = [{"pmid": str(i), "abstract": s} for i, s in enumerate(texts)]
    gate = {
        "scope": "preflight_only",
        "credit": False,
        "clinical_transfer": False,
        "through": "sample",
        "records": {
            row["pmid"]: {
                "current": ["test"],
                "holds": [],
                "abstract_sha256": hashlib.sha256(row["abstract"].encode()).hexdigest(),
            }
            for row in page
        },
    }
    result = M["group"]({"test": page}, gate, paired=True)
    assert not result["review"] and not result["search"]
    assert result["skipped"] == {
        "discordant_ids": ["0", "1"],
        "check_registrations": ["2"],
    }


def test_attire_feasibility_protocol_and_subgroup_do_not_add_participants():
    lead = read(D / "t24-registrations.json")
    assert not lead["credit"] and not lead["clinical_transfer"]
    assert lead["review"] == {
        "EudraCT 2014-002300-24 / ISRCTN 14174793": [
            "26810999",
            "30344180",
            "33657293",
            "40609902",
        ]
    }
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["links"](
                Path(folder),
                D / "t24-receipts.json",
                D / "t24-preflight.json",
                paired=True,
            )
            == lead
        )
