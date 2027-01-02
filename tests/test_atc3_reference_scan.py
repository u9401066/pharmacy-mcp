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


def test_gap_partition_keeps_all_study_drugs_and_skips_only_known_abstracts():
    def item(name, digest):
        return {"requested": name, "abstract_sha256": digest}

    rows = {"FOO": {"needed": 3}, "BAR": {"needed": 1}}
    inputs = {
        "3": [item("foo", "changed")],
        "4": [item("foo", "known")],
        "1": [item("foo", None)],
        "2": [item("foo", "a"), item("bar", "a")],
    }
    prior = {
        "selection": {
            "url": M["request_url"](["1", "3", "4"]),
            "targets": {"1": inputs["1"], "3": [item("foo", "old")], "4": inputs["4"]},
        }
    }
    reuse, pages = M["partition"](inputs, rows, [prior], 2)
    assert reuse == ["4"]
    assert [page["pmids"] for page in pages] == [["2", "3"], ["1"]]
    with pytest.raises(ValueError, match="page size"):
        M["partition"](inputs, rows, [], 0)


def test_registry_chronology_does_not_accept_result_tags_at_face_value():
    links = {
        "1": {"a": ["RESULT"], "b": ["DERIVED"], "c": ["BACKGROUND"]},
        "2": {"a": ["BACKGROUND"]},
    }
    r = M["chronology"](links, {"a": "2014-03", "b": ""}, {"1": "2004"})
    assert set(r) == {"1"} and r["1"]["multiple_registrations"]
    dates = r["1"]["registrations"]
    assert set(dates) == {"a", "b"}
    assert dates["a"]["action"] == "predates_start"
    assert dates["b"]["action"] == "missing_year"


def test_u32_gap_pages_reconcile_all_references_and_trial_versions():
    plan_path = D / "u32-pages.json"
    manifest = D / "u32-manifest.json"
    plan = M["read"](plan_path)
    prior = D / "u31-manifest.json"
    report = M["read"](D / "u32-references.json")
    assert (
        M["gap_plan"](D / "triage-114-u31b.json", D / "u32-terms.json", [prior], 50)
        == plan
    )
    assert len(plan["records"]) == 137 and len(plan["targets"]) == 197
    assert sum(len(r["seats"]) for r in plan["records"].values()) == 139
    assert all(row["pmids"] for row in plan["records"].values() if row["needed"] == 1)
    assert len(plan["reuse"]) == 29
    assert (
        len(report["links"]) == 168
        and sum(not v for v in report["links"].values()) == 142
    )
    assert len(report["reviews"]) == len(report["chronology"]) == 12
    assert report["chronology"]["33439748"]["multiple_registrations"]
    assert not report["credit"] and not report["clinical_transfer"]
    early = {
        p
        for p, r in report["chronology"].items()
        if any(x["action"] == "predates_start" for x in r["registrations"].values())
    }
    assert early == {"9849281", "14693597", "22778886"}
    old = M["completed_pages"](prior) + M["completed_pages"](manifest)
    assert M["partition"](plan["targets"], plan["records"], old, 50)[1] == []
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        assert M["gap_replay"](c, plan_path, manifest) == report
        warning = M["read"](manifest)["warning"]
        original = c / "hits/u32-epo.json"
        assert M["sha"](original) == warning["sha256"]
        assert warning["same_pmids"] and M["read"](original)["warnings"]
        assert [r["pmid"] for r in M["read"](original)["items"]] == [
            r["pmid"] for r in M["read"](c / "hits/u32-epo-r.json")["items"]
        ]


def test_u35_formulation_leads_are_available_only_from_reviewed_snapshot():
    prior = D / "u31-manifest.json"
    assert M["plan"]("20270102-u33b", previous=prior)["url"] is None
    latest = M["plan"]("20270102-u35b", previous=prior)
    assert set(latest["targets"]) == {
        "9467537",
        "27614145",
        "28794253",
        "29517695",
    }
    assert len(latest["delta"]["unchanged"]) == 32
    assert latest["targets"]["28794253"][0]["requested"] == "midodrine hcl"
