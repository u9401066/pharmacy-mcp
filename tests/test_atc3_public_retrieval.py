"""A successful web request or bibliographic match grants no clinical credit."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_public_retrieval.py"))
read = M["read"]


def test_disguised_or_partial_documents_stay_out():
    classify = M["classify"]
    assert classify(200, b"<html>Abstract</html>", "pdf") == "not_pdf"
    assert classify(200, b"%PDF-1.7", "pdf") == "incomplete_pdf"
    assert classify(403, b"%PDF-1.7\n%%EOF", "pdf") == "http_403"
    assert classify(200, b"%PDF-1.7\n%%EOF", "pdf") == "inspect_pdf"
    assert classify(0, None, "pdf") == "no_http_response"
    with pytest.raises(ValueError):
        classify(0, b"stale", "pdf")
    with pytest.raises(ValueError):
        classify(200, b'{"response":{}}', "crossref")


def test_title_search_cannot_select_a_duplicate_or_supply_an_absent_year():
    a = {
        "pmid": "1",
        "title": "Candidate",
        "doi": "",
        "volume": "58",
        "pages": "103-5",
        "year": "2016",
        "issn": "0377-9343",
        "authors_full": [{"last_name": "Andhale"}],
    }
    hit = {
        "title": ["Candidate."],
        "DOI": "10.1234/test",
        "volume": "58",
        "page": "103-105",
        "ISSN": ["0377-9343"],
        "author": [{"family": "Andhale"}],
    }

    def check(rows):
        return M["match"](a, {"message": {"items": rows}}, None)

    assert check([hit, hit]) == {"state": "no_unique_record", "hits": 2}
    assert check([hit])["state"] == "manual_review"
    assert not check([hit])["matches"]["year"]


def test_replay_eight_pages_and_preserve_publisher_differences():
    manifest = D / "u67-public.json"
    report = read(D / "u67-findings.json")
    assert not report["clinical_transfer"] and not report["credit"]
    assert report["pages"] == 8 and len(report["records"]) == 10
    assert report["manifest_sha256"] == M["sha"](manifest)
    assert (
        sum(report["counts"].values()) == 41 and "inspect_pdf" not in report["counts"]
    )
    rows = report["records"]
    assert rows["1843801"]["attempts"]["u67-bropdf.raw"] == "not_pdf"
    assert not rows["378580"]["bibliography"]["matches"]["issn"]
    assert rows["4670729"]["bibliography"]["state"] == "no_unique_record"
    candidate = rows["30182671"]["bibliography"]
    assert (
        candidate["state"] == "manual_review"
        and candidate["doi_source"] == "title_candidate"
    )
    assert (
        candidate["pubmed_year"] == "2016"
        and candidate["years"]["published-print"] == 2022
    )
    assert candidate["openaire"]["matches"] == {
        "doi": True,
        "pmid": True,
        "title": True,
    }
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["audit"](Path(folder), D / "u67-preflight.json", manifest) == report
