"""Open metadata, a successful HTTP response and verified formulation are distinct."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_repository_access.py"))
read = M["read"]


def test_conflicting_identifier_cannot_be_collapsed_into_doi_match():
    paper = {"title": "Drug A", "pmid": "123", "doi": "10.1000/x"}
    record = {
        "title": {"$": "Drug A"},
        "pid": [{"@classid": "doi", "$": "10.1000/X"}, {"@classid": "pmid", "$": 123}],
        "bestaccessright": {"@classid": "OPEN"},
    }
    response = {
        "response": {
            "header": {"total": {"$": 1}},
            "results": {
                "result": [{"metadata": {"oaf:entity": {"oaf:result": record}}}]
            },
        }
    }
    assert M["compare"](paper, response)["state"] == "metadata_match"
    record["pid"].append({"@classid": "pmid", "$": "456"})
    assert M["compare"](paper, response)["state"] == "manual_review"
    record["pid"] = record["pid"][0]
    assert not M["compare"](paper, response)["matches"]["pmid"]
    response["response"]["header"]["total"]["$"] = 2
    with pytest.raises(ValueError, match="one DOI"):
        M["compare"](paper, response)
    with pytest.raises(ValueError, match="DOI"):
        M["lookup"]("https://example.com")


def test_replay_three_open_markers_without_salting_the_pairs():
    plan = D / "u60-plan.json"
    meta = read(D / "u60-meta.json")
    visits = read(D / "u60-access.json")
    assert meta["plan_sha256"] == M["sha"](plan)
    assert meta["counts"] == {"metadata_match": 9, "manual_review": 1}
    assert meta["access"]["OPEN"] == 3
    assert not meta["credit"] and not visits["clinical_transfer"]
    assert meta["records"]["9467537"]["matches"] == {
        "doi": True,
        "pmid": False,
        "title": False,
    }
    assert len(visits["records"]) == 19
    assert all(
        r["state"] == "subscription_preview"
        for r in visits["records"]
        if r["http"] == 200
    )
    assert {r["pmid"] for r in visits["records"]} == set(meta["records"])
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert M["audit"](plan, cache / "u60meta") == meta
        for r in [*visits["records"], visits["crossref"]]:
            if r.get("state") == "no_response":
                assert r["http"] is None and "sha256" not in r
            else:
                assert M["sha"](cache / r["file"]) == r["sha256"]
        x = read(cache / visits["crossref"]["file"])["message"]
        (paper,) = [
            i
            for i in read(cache / "hits/s94-mid3.json")["items"]
            if i["pmid"] == "9467537"
        ]
        assert x["DOI"].lower() == paper["doi"].lower()
        assert x["volume"] == paper["volume"] and x["issue"] == paper["issue"]
        assert x["page"].split("-")[0] == paper["pages"].split("-")[0]
        assert str(x["published-print"]["date-parts"][0][0]) == paper["year"]
        assert paper["issn"] in x["ISSN"]
        assert [a["family"] for a in x["author"]] == [
            a.split()[0] for a in paper["authors"]
        ]
        assert M["title"](x["title"][0]) == M["title"](paper["title"]) + "1"
