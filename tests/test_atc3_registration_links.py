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
