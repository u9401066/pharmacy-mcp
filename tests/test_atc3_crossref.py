"""A title, PMID version or prior journal alone must never become a new partner."""

import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_crossref.py"))


def test_join_without_overwriting_ambiguity():
    article = {"pmid": "1", "doi": "10.1/A", "title": "One <i>drug</i>."}
    lookup = M["index"]([article])
    key = "10.1/a"
    matches = {key: {"one drug"}}
    merge = M["reconcile"]
    assert merge(matches, lookup, {}, {})[key]["route"] == "same_doi_and_title"
    for rows, conflicts, prior in [
        ([article], {"1": []}, {}),
        ([article], {}, {key: None}),
        ([article, article | {"pmid": "2"}], {}, {}),
        ([article, article | {"doi": None}], {}, {}),
        ([article | {"doi": "10.1/B"}], {}, {}),
        ([article | {"title": "Two drugs"}], {}, {}),
    ]:
        assert (
            merge(matches, M["index"](rows), conflicts, prior)[key]["route"]
            == "check_versions"
        )
    assert (
        merge(matches, M["index"]([article | {"doi": None}]), {}, {})[key]["route"]
        == "verify_title_only"
    )
    assert (
        merge(matches, M["index"]([]), {}, {key: None})[key]["route"] == "prior_journal"
    )
    assert (
        merge({key: {"one drug", "erratum"}}, lookup, {}, {})[key]["route"]
        == "check_versions"
    )


def test_frozen_routing_and_capture_drift(tmp_path):
    sources = json.loads((D / "u96-sources.json").read_bytes())
    report = json.loads((D / "u96-crossref.json").read_bytes())
    assert report["credit"] is False
    assert sum(report["routes"].values()) == report["unique_dois"] == 2297
    assert set(report["reviewed"]) == set(sources["review"])
    assert (
        report["reviewed"]["10.2165/00044011-200121110-00006"]["route"]
        == "prior_journal"
    )
    assert report["reviewed"]["10.5694/j.1326-5377.1978.tb141938.x"] == {
        "route": "verify_title_only",
        "pmids": ["351355"],
    }
    source = next(iter(sources["sources"].values()))
    (tmp_path / source["file"]).write_bytes(b"{}")
    with pytest.raises(ValueError, match="drift"):
        M["batch"](sources, tmp_path)
    source["http"] = 429
    with pytest.raises(ValueError, match="Unusable"):
        M["batch"](sources, tmp_path)
