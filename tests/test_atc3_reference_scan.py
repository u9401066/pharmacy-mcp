"""Recheck PMID reference types without equating a publication and a registry arm."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_reference_scan.py"))


def test_unrelated_or_truncated_search_cannot_document_absence():
    refs = M["references"]
    row = {
        "protocolSection": {
            "identificationModule": {"nctId": "NCT00000001"},
            "referencesModule": {
                "references": [
                    {"pmid": "10", "type": "BACKGROUND"},
                    {"pmid": "20", "type": "DERIVED"},
                ]
            },
        }
    }
    page = {"studies": [row], "totalCount": 1}
    links, review = refs(page, ["10", "30"])
    assert links == {"10": {"NCT00000001": ["BACKGROUND"]}, "30": {}} and review == {}
    with pytest.raises(ValueError, match="Unrelated"):
        refs(page, ["30"])
    with pytest.raises(ValueError, match="Incomplete"):
        refs({**page, "nextPageToken": "more"}, ["10"])
    with pytest.raises(ValueError, match="Ambiguous"):
        refs({"studies": [row, row], "totalCount": 2}, ["10"])
    for ids in ([], ["123", "123"], ["100 OR 200"]):
        with pytest.raises(ValueError):
            M["request_url"](ids)


def test_u31_reverse_references_and_comparator_discrepancy():
    manifest = D / "u31-manifest.json"
    doc = M["read"](manifest)
    result = M["read"](D / "u31-references.json")
    assert M["sha"](manifest) == result["manifest_sha256"]
    assert not result["credit"] and not result["clinical_transfer"]
    links = result["links"]
    assert len(links) == 32 and sum(not row for row in links.values()) == 27
    assert links["14715833"] == {"NCT00181168": ["BACKGROUND"]}
    assert "NCT00181168" not in result["reviews"]
    assert links["21929764"] == {"NCT00995839": ["DERIVED"]}
    assert len(result["reviews"]) == 4
    assert all(
        row["flow"]["state"] == "no_posted_results"
        for row in result["reviews"].values()
    )
    assert M["plan"]("20270102-u30b") == doc["selection"]
    assert M["plan"]("20270102-u30b", previous=manifest)["url"] is None
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert M["replay"](cache, manifest) == result
        trial = M["read"](cache / "review/u31-NCT00995839.raw")["protocolSection"]
        assert "terlipressin bolus" in trial["descriptionModule"]["detailedDescription"]
        assert (
            "terlipressin bolus administration"
            in result["reviews"]["NCT00995839"]["interventions"]
        )
        assert doc["history"]["response"].startswith("403 ")
        assert (
            M["sha"](cache / "review/u31-history-list.raw") == doc["history"]["sha256"]
        )
        raw = cache / "review/PMC3334762.xml"
        assert (
            M["sha"](raw)
            == M["read"](ROOT / "src/pharmacy_mcp/data/ddi_batches/20270102-u31b.json")[
                "papers"
            ]["21929764"]["xml_sha256"]
        )
        assert b"isotonic saline as placebo" in raw.read_bytes()


def test_reference_delta_reopens_changed_sources_without_losing_removed_ids():
    old = {"1": [{"partner": "a"}], "2": [{"partner": "b"}], "3": [{"partner": "c"}]}
    selection = {"targets": old, "url": M["request_url"](list(old))}
    updated = {"1": old["1"], "2": [{"partner": "d"}], "4": old["3"]}
    assert M["delta"](updated, {"selection": selection}) == {
        "recheck": ["2", "4"],
        "removed": ["3"],
        "unchanged": ["1"],
    }
    with pytest.raises(ValueError, match="prior"):
        M["delta"](updated, {"selection": {**selection, "url": "different"}})
