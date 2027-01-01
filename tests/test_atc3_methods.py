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


def test_shared_text_flags_do_not_remove_records_or_reveal_text():
    text = " ".join(f"term{i}" for i in range(64))
    refs = {
        "1": {text},
        "2": {text.upper()},
        "3": {text},
        "4": {"too short"},
        "5": {text, "other"},
        "6": {"abc " * 90},
        "7": {text.replace("term", "unrelated")},
        "8": {text},
    }
    entries = {k: {"action": "seek_original"} for k in refs}
    entries["3"]["action"] = "check_identifiers"
    entries["8"]["action"] = "check_versions"
    result = M["overlap_review"](refs, entries)
    assert result["flags"] == [{"pmids": ["1", "2"], "intersection": 60, "union": 60}]
    assert result["excluded"] == {"ambiguous": 3, "short_or_missing": 2}
    assert result["compared_pmids"] == 3
    assert "term0" not in str(result) and len(entries) == 8


def test_s46_replay_does_not_auto_merge_or_promote_candidate_studies():
    guide = ROOT / "sweep-114-s45b.json"
    plan = ROOT / "methods-s46-plan.json"
    report = M["read"](ROOT / "methods-s46.json")
    assert report["sweep_sha256"] == M["sha"](guide) and report["plan_sha256"] == M[
        "sha"
    ](plan)
    assert report["scope"] == "reading_leads_only" and not report["clinical_transfer"]
    assert (
        len(M["read"](plan)) == 11
        and report["distinct_pmids"] == len(report["records"]) == 595
    )
    overlap = report["overlap"]
    assert overlap["compared_pmids"] == 582
    assert overlap["excluded"] == {"short_or_missing": 13}
    assert [flag["pmids"] for flag in overlap["flags"]] == [
        ["21109344", "23342615"],
        ["3725002", "6487494"],
    ]
    assert all(
        pid in report["records"] for flag in overlap["flags"] for pid in flag["pmids"]
    )
    access = M["read"](ROOT / "s46-access.json")
    receipts = ROOT / "s46-receipts.json"
    assert access["receipts_sha256"] == M["sha"](receipts)
    assert access["studies"]["38041752"]["access"] == "preview"
    assert access["studies"]["7054022"]["access"] == "notice"
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        base = Path(cache)
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        assert cli["replay_intake"](
            base / "hits", M["read"](ROOT / "s46-intake.json"), M["read"](receipts)
        ) == {
            "ready": 20,
            "excluded": 0,
            "replaced": 0,
            "zero_hits": 1,
            "prior_pmids": 7,
        }
        for pid, item in access["studies"].items():
            assert (
                M["sha"](base / "review" / f"s46-full-{pid}.json")
                == item["response_sha256"]
            )
        files = {
            f["file"] for row in report["records"].values() for f in row["captures"]
        }
        assert M["report"](guide, plan, base, files, overlap=True) == report


def test_s46_distinguishes_randomized_analyzed_and_male_denominators():
    table = M["read"](ROOT / "s46-table.json")
    source = table["source"]
    access = M["read"](ROOT / "s46-access.json")["studies"][source["pmid"]]
    assert table["scope"] == "table_review_only" and not table["clinical_transfer"]
    assert table["preview_sha256"] == access["response_sha256"]
    arms = table["arms"]
    assert sum(row["randomized_fig1"] for row in arms.values()) == 110
    assert all(
        row["randomized_fig1"] - row["lost"] == row["analyzed"] == 35
        for row in arms.values()
    )
    assert [(arms[k]["anejaculation_male"], arms[k]["male"]) for k in "ABC"] == [
        (17, 23),
        (4, 22),
        (21, 25),
    ]
    assert table["reported_p"]["anejaculation_male"] == {
        "A-B": 0.04,
        "A-C": 0.435,
        "B-C": 0.001,
    }
    assert table["reported_p"]["orthostatic_hypotension_all"]["A-C"] is None
    assert table["unresolved"] and table["next_step"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        folder = Path(cache) / "review"
        assert M["sha"](folder / "s46-38041752.pdf") == source["sha256"]
        preview = M["read"](folder / "s46-full-38041752.json")
        assert preview["identifiers"]["doi"] == source["doi"]
        assert any(link["url"] == source["url"] for link in preview["pdf_links"])


def test_s46_insert_leads_are_separate_from_scored_product_reviews():
    data = M["read"](ROOT / "s46-screening.json")
    plan = ROOT / "methods-s46-plan.json"
    identities = ROOT / "identity-114.json"
    assert data["scope"] == "reading_leads_only" and not data["clinical_transfer"]
    assert data["identity_sha256"] == M["sha"](identities)
    assert data["plan_sha256"] == M["sha"](plan)
    targets = M["read"](plan)
    assert {v["name"] for v in data["records"].values()} == targets.keys()
    assert len(data["records"]) == 11
    products = M["read"](identities)["exemplars"]
    script = runpy.run_path(str(REPO / "scripts/atc3_product_evidence.py"))
    for k, item in data["records"].items():
        row = products[item["code"]]
        assert all(row[f] == item[f] for f in ("permit", "form", "flags"))
        assert set(targets[item["name"]]["partners"]) <= set(item["terms"])
        links = script["ATC"]["links"](row["inserts"])
        assert [v["source"] for v in item["sources"]] == list(links)
        if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
            for i, v in enumerate(item["sources"], 1):
                assert (
                    script["extract"](
                        Path(cache) / f"{k}-{i}.raw",
                        row["permit"],
                        v["source"],
                        set(item["terms"]),
                        include_pk=True,
                        record_stops=True,
                    )
                    == v
                )
    assert data["records"]["D01B-2"]["sources"][0]["scope"] == "pdf_no_text"
    assert data["records"]["G01A-2"]["form"] == "陰道錠"
