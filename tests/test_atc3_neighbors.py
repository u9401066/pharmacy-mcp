"""Citation and similarity searches route papers, never increase coverage."""

import hashlib
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_neighbors.py"))
read = M["read"]


def test_seed_and_page_integrity():
    sample = "📖 **Articles Citing PMID 17** (1 found)\n\nFound 1 results:\n\n1. **Title**\n   PMID: 29 | DOI: 10.0/x\n"
    assert M["identifiers"](sample, "citing", "17", 50) == ["29"]
    for bad in [
        sample.replace("17", "19"),
        sample.replace("29", "17"),
        sample.replace("1. **", "2. **"),
        sample + "   PMID: 31\n",
        sample.replace("1 found", "2 found"),
        "no response",
    ]:
        with pytest.raises(ValueError):
            M["identifiers"](bad, "citing", "17", 50)
    with pytest.raises(ValueError):
        M["identifiers"](sample, "related", "17", 50)
    with pytest.raises(ValueError):
        M["pages"](["123 OR 456"], "test")
    plan = M["pages"](["17", "19", "19"], "test")
    page = plan[0]
    receipts = {page["id"]: {**page, "pmids": ["19", "17"], "total": 2}}
    assert M["reconcile"](plan, receipts) == {"17", "19"}
    for ids in [["19", "38"], ["17", "17"], ["19"]]:
        receipts[page["id"]]["pmids"] = ids
        with pytest.raises(ValueError, match="Different article"):
            M["reconcile"](plan, receipts)


def test_discovery_replay_with_frozen_searches():
    frozen = read(D / "u21-neighbors.json")
    receipts = read(D / "u21-receipts.json")
    gate = D / "u21-preflight.json"
    assert frozen["counts"] == {
        "seeds": 11,
        "pages": 22,
        "hits": 695,
        "unique": 686,
        "archived": 133,
        "pending": 553,
    }
    assert frozen["archived_conflicts"] == ["10801241"]
    assert frozen["captures"]["u21-citing-11230611.txt"]["seats"] == {
        "P03A-1": ["held"]
    }
    assert not frozen["credit"] and not frozen["clinical_transfer"]
    fresh = M["reconcile"](frozen["plan"], receipts)
    assert len(fresh) == 553 and fresh == read(gate)["records"].keys()
    assert not fresh.intersection(frozen["archived_conflicts"])
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        seeds = {r["seed"] for r in frozen["captures"].values()}
        assert (
            M["inventory"](
                D / "sweep-114-u19b.json",
                D / "progress-114-u19b.json",
                seeds,
                cache,
                "u21",
            )
            == frozen
        )
        replay = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["replay"]
        assert replay(cache, gate) == read(gate)
        intake = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))["replay_intake"]
        assert (
            intake(cache / "hits", read(D / "u21-intake.json"), receipts)["prior_pmids"]
            == 2
        )


def test_reviewed_seeds_are_bound_to_parent_articles_not_new_credits():
    limits = read(D / "u21-limits.json")
    assert not limits["credit"] and not limits["clinical_transfer"]
    for name, digest in limits["inputs"].items():
        assert M["sha"](D / name) == digest
    captures = read(D / "u21-neighbors.json")["captures"]
    gate = read(D / "u21-preflight.json")["records"]
    assert limits["seeds"].keys() == {entry["seed"] for entry in captures.values()}
    for seed, row in limits["seeds"].items():
        pages = [entry for entry in captures.values() if entry["seed"] == seed]
        fresh = {pid for page in pages for pid in page["pmids"] if pid in gate}
        assert row["fresh"] == len(fresh)
        assert row["reason"] and row["next_step"]
        assert set(row["mentions"]) <= fresh and row["selected"].keys() <= fresh
        for pid in row.get("title_only", {}):
            assert pid in fresh and gate[pid]["action"] == "retrieve_abstract"
            assert not gate[pid]["abstract_sha256"] and pid not in row["selected"]
        for pid, digest in row["selected"].items():
            assert (
                digest
                and digest == gate[pid]["abstract_sha256"]
                and not gate[pid]["holds"]
            )
    changes = read(D / "reading-changes-u21b.json")["changes"]
    assert {row["pmid"] for row in changes} == {"38040488"}
    assert "換藥" in limits["seeds"]["34347881"]["reason"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        receipts = read(D / "u21-receipts.json")
        articles = {
            p["pmid"]: p
            for r in receipts.values()
            for p in M["M"]["verified_articles"](r, cache)
        }
        for seed, row in limits["seeds"].items():
            for pid, digest in row.get("title_only", {}).items():
                assert (
                    hashlib.sha256(articles[pid]["title"].encode()).hexdigest()
                    == digest
                )
            ids = {
                p
                for entry in captures.values()
                if entry["seed"] == seed
                for p in entry["pmids"]
                if p in articles
            }
            assert row["mentions"] == sorted(
                pid
                for pid in ids
                if row["substring"]
                in (
                    articles[pid]["title"] + " " + (articles[pid]["abstract"] or "")
                ).casefold()
            )
        methods = runpy.run_path(str(ROOT / "scripts/atc3_methods.py"))
        files = [r["file"] for group in limits["access"].values() for r in group]
        assert methods["cached_responses"](cache / "review", files) == limits["access"]
