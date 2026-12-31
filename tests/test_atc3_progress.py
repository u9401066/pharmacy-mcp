"""Rebuild the ATC3 ledger and reject false increases in coverage."""

import hashlib
import json
import os
import runpy
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(REPO / "scripts/atc3_progress.py"))
ROOT = M["ROOT"]
READ = M["read"]


def test_evidence_counts_are_not_hit_counts_or_study_counts():
    study = {"relation": "primary_source", "design": "human_pk", "pmid": "1"}
    claim = {"pair": ["x", "y"], "studies": [study, study]}
    selected, held = M["pairs"](
        [
            claim,
            dict(claim, pair=["y", "x"]),
            dict(claim, pair=["x", "caffeine"]),
            dict(
                claim,
                pair=["x", "z"],
                studies=[
                    dict(study, design="in_vitro"),
                    dict(study, relation="case_signal"),
                ],
            ),
        ]
    )
    assert selected == {"X": {"y": ["1"]}, "Y": {"x": ["1"]}}
    assert not held
    selected, held = M["pairs"](
        [claim, dict(claim, pair=["y", "x"], signals=[{"kind": "discordant_results"}])]
    )
    assert not selected and held["X"]["y"] == ["1"]


def test_refuse_relaxation_stale_pages_or_silent_failures(tmp_path):
    for d in ("pub", "hits"):
        (tmp_path / d).mkdir()
    row = {"name": "X", "id": "x", "q": "x[ti]", "limit": 15, "engine": "sdk"}
    path = tmp_path / "hits/x.json"
    good = {
        "items": [],
        "q": "x[ti]",
        "limit": 15,
        "total": 0,
        "warnings": [],
        "observed": "2026-12-31",
    }
    for bad in (
        dict(good, q="y[ti]"),
        dict(good, total=10),
        dict(good, warnings=["unmatched phrase"]),
    ):
        path.write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            M["capture"]([row], tmp_path)
    meta = {
        "query_executed": True,
        "logical_query": "x[ti]",
        "physical_query": "x[ti]",
        "provider_mode": "auto_relax",
    }
    (tmp_path / "pub/x.json").write_text(
        json.dumps(
            {
                "search_status": {"state": "completed"},
                "source_metadata": {"pubmed": meta},
            }
        )
    )
    with pytest.raises(ValueError, match="Relaxed"):
        M["capture"]([dict(row, engine="unified_search")], tmp_path)


def test_rebuild_ledger_and_optional_local_mcp_receipts():
    ledger = READ(ROOT / "progress-114.json")
    receipts = {}
    for field, path in (("receipts", "screen-114.json"), ("follow", "follow-114.json")):
        file = ROOT / path
        assert ledger.pop(field + "_sha256") == M["sha"](file)
        rows = READ(file)
        receipts[field] = rows
        if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            assert M["capture"](M["plan"](rows), Path(cache)) == rows
    result = M["report"](receipts["receipts"], ledger["through"], receipts["follow"])
    assert ledger == result
    assert len(result["seats"]) == 459 and len(result["short_classes"]) == 59
    assert len(result["supplement"]) == 10
    assert result["counts"]["names"]["n"] == 436
    assert result["counts"]["seats"]["after"]["at_least_3"] == 16
    assert result["evidence"]["DIGOXIN"]["held"]["acarbose"] == ["12389338", "9702852"]
    assert result["seats"]["S01A-3"]["name"] == result["seats"]["J01F-3"]["name"]
    assert "check_product_version_route" in result["evidence"]["ERYTHROMYCIN"]["next"]


def test_replay_accepted_abstracts_against_local_captures():
    if not (base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")):
        pytest.skip("Optional local PubMed Search MCP captures")
    folder = Path(base) / "pub"
    for tag in ("c10a", "glycemia"):
        receipt = READ(ROOT / f"{tag}-receipts.json")
        articles = {}
        for name, stamp in receipt["captures"].items():
            p = folder / f"{name}.json"
            assert M["sha"](p) == stamp["sha256"]
            item = READ(p)
            if item["tool"] == "fetch_article_details":
                articles.update({a["pmid"]: a for a in item["articles"]})
        promoted = set()
        for path in (REPO / "src/pharmacy_mcp/data/ddi_batches").glob(
            f"20261231-{tag}*.json"
        ):
            batch = READ(path)
            for decision in batch["decisions"]:
                hits = {
                    pmid
                    for k in decision["searches"]
                    for pmid in batch["searches"][k]["pmids"]
                }
                assert {f["pmid"] for f in decision["findings"]} <= hits
            for pmid, paper in batch["papers"].items():
                assert articles[pmid]["title"] == paper["title"]
                assert (
                    hashlib.sha256(articles[pmid]["abstract"].encode()).hexdigest()
                    == paper["abstract_sha256"]
                )
                promoted.add(pmid)
        assert promoted == articles.keys() - set(receipt["unpromoted"])
