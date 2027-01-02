"""Archive reuse is separate from conflict resolution and clinical review."""

import os
import re
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_intervention_queue.py"))
read = M["read"]


def test_intervention_search_deduplicates_and_holds_metadata_and_conflicts():
    pages = {
        "x": {
            "needed": 3,
            "links": {
                "n": {
                    "1": ["RESULT"],
                    "2": ["DERIVED"],
                    "3": ["RESULT"],
                    "4": ["DERIVED"],
                }
            },
        },
        "y": {
            "needed": 1,
            "links": {"m": {"2": ["DERIVED"], "5": ["RESULT"], "6": ["RESULT"]}},
        },
    }
    queues, plan = M["partition"](
        pages,
        {"1": {"abstract": "known"}, "3": {}, "4": {"abstract": "different"}},
        {"4": {}},
        "sample",
        2,
    )
    assert queues == {
        "abstract": ["1"],
        "metadata_only": ["3"],
        "conflict": ["4"],
        "missing": ["6", "5", "2"],
    }
    assert [r["q"] for r in plan] == ["6[pmid] OR 5[pmid]", "2[pmid]"]
    assert [r["limit"] for r in plan] == [2, 1]
    pages["y"]["links"]["m"]["1"] = ["BACKGROUND"]
    with pytest.raises(ValueError, match="reference"):
        M["partition"](pages, {}, {}, "sample", 100)


def test_u36_registry_targets_reconciled_with_every_page():
    scan = D / "u34-scan.json"
    sweep = D / "sweep-114-u35b.json"
    q = read(D / "u36-queue.json")
    assert not q["credit"] and not q["clinical_transfer"]
    assert (q["scan_sha256"], q["sweep_sha256"]) == (M["sha"](scan), M["sha"](sweep))
    assert q["counts"] == {
        "abstract": 123,
        "missing": 592,
        "conflict": 0,
        "metadata_only": 0,
    }
    ids = [pid for pids in q["queues"].values() for pid in pids]
    assert len(ids) == len(set(ids)) == 715
    assert set(ids) == set(read(scan)["delta"]["revisit"])
    receipts = read(D / "u36-receipts.json")
    assert len(q["plan"]) == len(receipts) == 8
    fresh = []
    for page in q["plan"]:
        hit = receipts[page["id"]]
        assert page.items() <= hit.items()
        assert hit["total"] == len(hit["pmids"]) == page["limit"]
        assert set(hit["pmids"]) == set(re.findall(r"([0-9]+)\[pmid\]", page["q"]))
        fresh.extend(hit["pmids"])
    assert len(fresh) == len(set(fresh)) == 592 and set(fresh) == set(
        q["queues"]["missing"]
    )
    preflight = D / "u36-preflight.json"
    assert set(read(preflight)["records"]) == set(fresh)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert M["build"](scan, sweep, cache, q["tag"], q["size"]) == q
        cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        assert (
            cli["replay_intake"](cache / "hits", read(D / "u36-intake.json"), receipts)[
                "ready"
            ]
            == 8
        )
        pre = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
        assert pre["replay"](cache, preflight)["counts"]["repeated"] == 0
