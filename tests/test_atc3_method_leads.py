import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_method_leads.py"))
D = ROOT / "docs/architecture/atc3"


def test_methods_search_never_asserts_a_study():
    doc = M["read"](D / "s75-methods.json")
    assert not doc["credit"] and not doc["clinical_transfer"]
    assert doc["records"]["34338413"] == {
        "action": "run_preflight",
        "receipts": {"s74-all-sglt": "PMC9292159"},
    }
    assert doc["records"]["30582774"]["action"] == "collect_pubmed"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        base = Path(folder)
        assert (
            M["join"](
                base,
                D / "sweep-114-s75b.json",
                [base / name for name in doc["queries"]],
            )
            == doc
        )


def test_reject_partial_or_duplicate_method_hit():
    hit = {"_source": "europe_pmc", "pmid": "42", "pmc_id": "PMC390"}
    raw = {
        "q": "METHODS:aspart",
        "limit": 2,
        "oa": True,
        "r": {"hit_count": 2, "results": [hit]},
    }
    with pytest.raises(ValueError):
        M["candidates"](raw)
    raw["r"]["results"].append({**hit, "pmid": "43"})
    with pytest.raises(ValueError):
        M["candidates"](raw)


def test_cross_query_identifier_conflict_is_held(tmp_path):
    import json

    sweep = tmp_path / "sweep.json"
    sweep.write_text(json.dumps({"receipts": {}, "through": "fixture"}))
    files = []
    for pid, pmc in [("10", "PMC1"), ("11", "PMC1"), ("11", "PMC2")]:
        path = tmp_path / f"{pid}-{pmc}.json"
        hit = {"_source": "europe_pmc", "pmid": pid, "pmc_id": pmc}
        path.write_text(
            json.dumps(
                {
                    "q": "METHODS:aspart",
                    "limit": 1,
                    "oa": True,
                    "r": {"hit_count": 1, "results": [hit]},
                }
            )
        )
        files.append(path)
    report = M["join"](tmp_path, sweep, files)
    assert set(report["records"]) == {"10", "11"}
    assert all(r["action"] == "hold_identity" for r in report["records"].values())
