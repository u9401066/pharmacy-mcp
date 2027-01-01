"""MeSH indexing is a reading lead, even with a human heading and a registry number."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_index_terms.py"))
read = M["read"]


def test_t50_batched_index_and_manual_screen():
    path = D / "t50-preflight.json"
    gate = read(path)
    report = read(D / "t50-index.json")
    assert report["preflight_sha256"] == M["sha"](path)
    assert not report["credit"] and not report["clinical_transfer"]
    assert set(M["select"](gate)) == report["records"].keys()
    assert (report["total"], report["selected"]) == (313, 159)
    assert gate["records"]["37042928"]["holds"] == ["version_conflict"]
    assert "37042928" not in report["records"]
    assert len(read(D / "t50-receipts.json")) == 17
    for row in read(D / "t50-retries.json").values():
        assert (
            row["follow_up"] in gate["current_sha256"]
            and row["id"] not in gate["current_sha256"]
        )
    notes = read(D / "t50-notes.json")
    targets = {
        pid for pid, r in report["records"].items() if r["action"] == "read_kinetics"
    }
    assert targets == notes["records"].keys() and len(targets) == 6
    assert all(r["next"] and r["reason"] for r in notes["records"].values())
    assert report["records"]["376211"]["action"] == "seek_original"
    assert "Trazodone" in report["records"]["9029745"]["substances"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["audit"](path, Path(folder) / "t50-index.json") == report
        assert (
            runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["replay"](
                Path(folder), path
            )
            == gate
        )


def test_index_excludes_repeats_and_cannot_rescue_an_alert():
    gate = read(D / "t50-preflight.json")
    row = gate["records"]["9029745"]
    for change in (
        {"holds": ["version_conflict"]},
        {"title_matches": ["8"]},
        {"previous": ["old"]},
        {"action": "quarantine"},
    ):
        assert "9029745" not in M["select"](
            {**gate, "records": {"9029745": {**row, **change}}}
        )
    citation = {
        "PMID": "9029745",
        "Article": {"Abstract": {"AbstractText": ["changed"]}},
    }
    capture = {"version": "1", "citation": citation}
    assert M["summarize"]("9029745", capture, row)["action"] == "recheck_source"
    with pytest.raises(ValueError):
        M["summarize"]("123", capture, row)
    citation["CommentsCorrectionsList"] = [{}]
    assert (
        M["summarize"](
            "9029745",
            capture,
            {
                "abstract_sha256": M["hashlib"].sha256(b"changed").hexdigest(),
                "action": "read_other",
            },
        )["action"]
        == "recheck_source"
    )


def test_index_requires_complete_set(tmp_path):
    path = D / "t50-preflight.json"
    f = tmp_path / "fixture.json"
    f.write_text(
        json.dumps(
            {"engine": M["ENGINE"], "gate_sha256": M["sha"](path), "records": {}}
        )
    )
    with pytest.raises(ValueError):
        M["audit"](path, f)


@pytest.mark.asyncio
async def test_species_filter_catches_silent_false_zeros_before_sdk_or_archive(
    tmp_path,
):
    cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
    invalid = "prazosin[nm] AND Humans[MeSH Terms] NOT (review[pt] OR Animals[mh])"
    query = {"q": invalid, "id": "human", "name": "human", "engine": "sdk", "limit": 1}
    with pytest.raises(ValueError, match="excludes Humans"):
        await cli["collect"]([query], tmp_path)
    page = {
        "q": invalid,
        "limit": 1,
        "total": 0,
        "observed": "2027-01-01",
        "items": [],
        "warnings": [],
    }
    assert cli["page_issue"](page) == "excludes_humans"
    (tmp_path / "hits").mkdir()
    (tmp_path / "hits" / "human.json").write_text(json.dumps(page))
    with pytest.raises(ValueError, match="Review search"):
        runpy.run_path(str(ROOT / "scripts/atc3_progress.py"))["capture"](
            [query], tmp_path
        )
    assert cli["excludes_human_index"]('"Humans"[MH] NOT "Animals"[Mesh]')
    for term in (
        "Humans[mh] NOT Animals[mh:noexp]",
        "Humans[mh] NOT (Animals[mh] NOT Humans[mh])",
        "humans[tiab] NOT animals[mh]",
        "humans[mh] AND drug[ti] OR cells[ti] NOT animals[mh]",
        "rat[mh] NOT humans[mh]",
    ):
        assert cli["page_issue"]({**page, "q": term}) is None


def test_t53_recovered_queries_remain_distinct_from_initial_failures():
    receipts = read(D / "t53-receipts.json")
    intake = read(D / "t53-intake.json")
    gate = read(D / "t53-preflight.json")
    report = read(D / "t53-index.json")
    assert {v["replacement"] for v in intake["excluded"].values()} == receipts.keys()
    assert (
        sum(v["reason"] == "excludes_humans" for v in intake["excluded"].values()) == 44
    )
    assert (
        len(receipts) == 47 and sum(bool(r["pmids"]) for r in receipts.values()) == 38
    )
    assert report["preflight_sha256"] == M["sha"](D / "t53-preflight.json")
    assert set(M["select"](gate)) == report["records"].keys()
    assert gate["records"]["21118175"]["holds"] == ["version_conflict"]
    assert report["selected"] == 250 and report["actions"]["read_kinetics"] == 82
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        assert cli["replay_intake"](cache / "hits", intake, receipts)["replaced"] == 47
        assert (
            runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["replay"](
                cache, D / "t53-preflight.json"
            )
            == gate
        )
        assert M["audit"](D / "t53-preflight.json", cache / "t53-index.json") == report
