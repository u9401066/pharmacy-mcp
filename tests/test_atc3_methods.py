"""Do not turn candidate names, cached text or conflicting IDs into evidence."""

import json
import os
import runpy
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(REPO / "scripts/atc3_methods.py"))
ROOT = REPO / "docs/architecture/atc3"


def test_literal_cooccurrence_and_cached_notices(tmp_path):
    cache = tmp_path / "hits"
    cache.mkdir()

    def receipt(code, pmc):
        path = cache / (code + ".json")
        article = {
            "pmid": "17",
            "title": "X (salt) and y",
            "abstract": "text not to export",
            "pmc_id": pmc,
        }
        path.write_text(json.dumps({"items": [article]}))
        return {
            "name": "X",
            "id": code,
            "engine": "sdk",
            "pmids": ["17"],
            "sha256": M["sha"](path),
        }

    a, b = receipt("a", "PMC100"), receipt("b", "PMC100")
    plan = {"X": {"search": ["x (salt)"], "partners": ["y"]}}

    def select(receipts, prior=None, conflicts=None):
        return M["select"](plan, receipts, tmp_path, conflicts or {}, prior or {})["17"]

    result = select([a, b])
    assert result["action"] == "seek_pmc" and result["searches"] == ["a", "b"]
    assert result["leads"] == {"X": ["y"]} and "text not to export" not in str(result)
    assert select([b, receipt("c", "PMC101")])["action"] == "check_identifiers"
    assert select([a], conflicts={"17": {}})["action"] == "check_versions"
    assert not M["select"](
        {"X": {"search": ["salted"], "partners": ["y"]}}, [a], tmp_path, {}, {}
    )
    file = tmp_path / "s-full-17.json"

    def cached(body, identifier="17"):
        file.write_text(
            json.dumps(
                {
                    "tool": "get_fulltext",
                    "identifiers": {
                        "requested": {"kind": "pmid", "value": identifier},
                        "pmid": "17",
                        "pmcid": "PMC100",
                    },
                    "fulltext_available": True,
                    "content": body,
                }
            )
        )
        return M["cached_responses"](tmp_path, [file.name])

    assert (
        select([a], cached("Not available for public API users."))["action"]
        == "check_access"
    )
    assert select([a], cached("methods preview"))["action"] == "read_cached_preview"
    assert (
        select([a], cached("methods preview"), {"17": {}})["action"] == "check_versions"
    )
    with pytest.raises(ValueError, match="Wrong study"):
        cached("text", "18")
    with pytest.raises(ValueError, match="capture name"):
        M["cached_responses"](tmp_path, ["../s-full-17.json"])
    (cache / "a.json").write_text("{}")
    with pytest.raises(ValueError, match="Changed PubMed capture"):
        select([a])


def test_s45_offline_method_sources():
    guide = ROOT / "sweep-114-s44b.json"
    plan = ROOT / "methods-s45-plan.json"
    frozen = M["read"](ROOT / "methods-s45.json")
    assert not frozen["clinical_transfer"] and frozen["scope"] == "reading_leads_only"
    assert frozen["plan_sha256"] == M["sha"](plan) and frozen["sweep_sha256"] == M[
        "sha"
    ](guide)
    assert (frozen["search_mentions"], frozen["distinct_pmids"]) == (86, 47)
    assert frozen["records"]["20014909"]["action"] == "read_cached_preview"
    assert frozen["records"]["20014909"]["searches"] == ["N06B-2"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = {f["file"] for r in frozen["records"].values() for f in r["captures"]}
        assert M["report"](guide, plan, Path(cache), files) == frozen


def test_methods_identity_keeps_product_and_dose_limits():
    ledger = M["read"](ROOT / "s45-identity.json")
    access = M["read"](ROOT / "s45-access.json")
    receipts = ROOT / "s45-receipts.json"
    assert ledger["scope"] == "identity_review_only" and not ledger["clinical_transfer"]
    assert access["receipts_sha256"] == M["sha"](receipts)
    assert ledger["preview_sha256"] == access["studies"]["20014909"]["response_sha256"]
    assert {r["value"] for r in ledger["discrepancies"]} == {"20 mg", "20 mg/70 kg"}
    assert len(ledger["xml_attempts"]) == 7
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        base = Path(cache)
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        assert cli["replay_intake"](
            base / "hits", M["read"](ROOT / "s45-intake.json"), M["read"](receipts)
        ) == {
            "ready": 18,
            "excluded": 0,
            "replaced": 0,
            "zero_hits": 2,
            "prior_pmids": 7,
        }
        for pid, item in access["studies"].items():
            assert (
                M["sha"](base / "review" / f"s45-full-{pid}.json")
                == item["response_sha256"]
            )
        preview = M["read"](base / "review" / "s45-full-20014909.json")
        assert preview["identifiers"]["doi"] == ledger["doi"]
        assert preview["identifiers"]["pmcid"] == ledger["pmcid"]
        assert all(
            t in preview["content"]
            for t in (
                "Strattera",
                "Eli Lilly",
                "40 mg/day",
                "20 mg/70 kg",
                "20 mg dose",
            )
        )
        label = ledger["label"]
        index = base / "agency35" / "NDA021411.json"
        assert M["sha"](index) == label["index_sha256"]
        docs = [
            doc
            for row in M["read"](index)["results"][0]["submissions"]
            for doc in row.get("application_docs", [])
        ]
        assert any(
            d["type"] == "Label"
            and d["url"].replace("http://", "https://") == label["url"]
            for d in docs
        )
        assert (
            M["sha"](base / "review" / "s45-021411s029s030lbl.pdf") == label["sha256"]
        )
