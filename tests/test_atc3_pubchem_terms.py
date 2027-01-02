"""Candidate names aid search. Ambiguous compounds are never aliases."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_pubchem_terms.py"))
read = M["read"]


def test_unknown_not_retrieval_failure():
    names = M["synonyms"]
    with pytest.raises(ValueError, match="Unresolved"):
        names({"Fault": {"Code": "PUGREST.ServerBusy"}}, set())
    assert names(
        {"Fault": {"Code": "PUGREST.NotFound", "Message": "No CID found"}}, set()
    ) == ("no_cid", [], [])
    hits = [
        {"CID": 1, "Synonym": ["Narcotin", "noscapine", "Narcotin", "a b", "12-mg"]}
    ]
    raw = {"InformationList": {"Information": hits}}
    assert names(raw, {"noscapine"}) == ("search_only", [1], ["narcotin"])
    hits.append({"CID": 2, "Synonym": ["Narcotin"]})
    assert names(raw, set()) == ("multiple_cids", [1, 2], [])
    hits[1]["CID"] = 1
    with pytest.raises(ValueError, match="CID"):
        names(raw, set())


def test_replay_discovery():
    inputs = [
        D / "u61-selection.json",
        D / "triage-114-u56b.json",
        D / "sweep-114-u56b.json",
    ]
    records = read(D / "u61-terms.json")
    assert records["inputs"] == {f.name: M["sha"](f) for f in inputs}
    assert records["names"] == 87 and records["seats"] == 88 and records["words"] == 957
    assert len(records["not_selected"]) == 50
    assert records["counts"] == {"no_cid": 3, "multiple_cids": 6, "search_only": 78}
    assert not records["credit"] and not records["identity_transfer"]
    assert "elimite" in records["records"]["PERMETHRIN"]["terms"]
    assert records["records"]["NYSTATIN"]["terms"] == []
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["audit"](*inputs, Path(folder) / "u61", "2027-01-02") == records
