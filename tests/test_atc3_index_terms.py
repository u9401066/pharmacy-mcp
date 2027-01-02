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


def test_u12_frozen_archive_index_keeps_classes_and_publication_links():
    path = D / "u12-preflight.json"
    gate = read(path)
    report = read(D / "u12-index.json")
    assert report["archive"] and report["preflight_sha256"] == M["sha"](path)
    assert report["total"] == report["selected"] == 194
    assert set(M["select"](gate, archive=True)) == report["records"].keys()
    assert not report["credit"] and not report["clinical_transfer"]
    records = report["records"]
    assert {"name": "Hydantoins", "registry": "0"} in records["378580"][
        "substance_index"
    ]
    assert records["37662391"]["linked_pmids"] == ["38078905"]
    assert records["38078905"]["linked_pmids"] == ["37662391"]
    review = read(D / "u12-review.json")
    assert all(M["sha"](D / k) == v for k, v in review["inputs"].items())
    assert not review["credit"] and len(review["records"]) == 39
    assert {
        pid
        for pid, row in records.items()
        if row["action"] in {"read_kinetics", "recheck_source"}
    } <= review["records"].keys()
    gaps = read(D / "u12-one-short.json")
    assert len(gaps["records"]) == 11 and gaps["through"] == gate["through"]
    captures = {}
    for pid, row in review["records"].items():
        source = gate["records"][pid]
        assert row["abstract_sha256"] == source["abstract_sha256"]
        assert row["pages"] == source["current"] and not source["holds"]
        assert row["basis"] and row["next_step"]
        assert row["code"] in gaps["records"]
        if "access" in row:
            captures[pid] = [row["access"]]
    assert (
        len(captures) == 7
        and sum(v[0]["state"] == "notice" for v in captures.values()) == 5
    )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert (
            runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["replay"](
                cache, path
            )
            == gate
        )
        assert M["audit"](path, cache / "u12-index.json", archive=True) == report
        access = runpy.run_path(str(ROOT / "scripts/atc3_methods.py"))[
            "cached_responses"
        ]
        assert (
            access(cache / "review", [v[0]["file"] for v in captures.values()])
            == captures
        )


def test_archive_mode_cannot_bypass_holds_or_mix_captures(tmp_path):
    gate = read(D / "u12-preflight.json")
    assert "378580" not in M["select"](gate)
    gate["records"]["378580"]["holds"] = ["version_conflict"]
    gate["records"]["527635"]["title_matches"] = ["warning"]
    assert not {"378580", "527635"}.intersection(M["select"](gate, archive=True))
    gate["counts"]["new_searches"] = 1
    with pytest.raises(ValueError, match="frozen archive"):
        M["select"](gate, archive=True)
    path = D / "u12-preflight.json"
    fixture = tmp_path / "fresh.json"
    fixture.write_text(
        json.dumps(
            {
                "gate_sha256": M["sha"](path),
                "engine": M["ENGINE"],
                "records": read(path)["records"],
            }
        )
    )
    with pytest.raises(ValueError, match="Changed preflight"):
        M["audit"](path, fixture, archive=True)


def test_focused_index_replays_from_the_graph_without_reindexing_other_page_hits():
    focus = runpy.run_path(str(ROOT / "scripts/atc3_index_focus.py"))["focus"]
    queue = D / "u16-queue.json"
    plan = D / "u16-focus.json"
    path = D / "u16-preflight.json"
    archive = D / "u16-archive.json"
    prior = [D / f"{tag}-index.json" for tag in ("t50", "t53", "u12")]
    assert focus(D / "sweep-114-u15b.json", queue, prior) == (read(plan), read(archive))
    assert read(queue)["plan_sha256"] == M["sha"](D / "u16-plan.json")
    gate = read(path)
    assert gate["inputs"][archive.name] == M["sha"](archive)
    assert len(gate["current_sha256"]) == 99
    report = read(D / "u16-index.json")
    assert report["selected"] == 281 and report["total"] == 3024
    assert report["preflight_sha256"] == M["sha"](path)
    assert report["focus_sha256"] == M["sha"](plan)
    assert set(M["select"](gate, archive=True, focus=plan)) == report["records"].keys()
    assert all(
        not read(old)["records"].keys() & report["records"].keys() for old in prior
    )
    assert report["records"]["19242403"]["action"] == "read_kinetics"
    assert report["records"]["31695330"]["linked_pmids"] == ["31806934"]
    access = read(D / "u16-access.json")
    assert access["preflight_sha256"] == M["sha"](path)
    for pid, r in access["records"].items():
        assert r["capture"]["state"] == "notice"
        assert r["abstract_sha256"] == gate["records"][pid]["abstract_sha256"]
        assert r["pages"] == gate["records"][pid]["current"] and r["next_step"]
        assert report["records"][pid]["abstract_matches"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert (
            M["audit"](path, cache / "u16-index.json", archive=True, focus=plan)
            == report
        )
        assert (
            runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["replay"](
                cache, path
            )
            == gate
        )


def test_focus_never_weakens_archive_holds_or_accepts_a_different_selection(tmp_path):
    path = D / "u16-preflight.json"
    gate = read(path)
    plan = D / "u16-focus.json"
    with pytest.raises(ValueError):
        M["select"](gate, focus=plan)
    gate["records"]["19242403"]["holds"] = ["notice"]
    with pytest.raises(ValueError, match="withheld"):
        M["select"](gate, archive=True, focus=plan)
    for field, value in (
        ("clinical_transfer", True),
        ("credit", True),
        ("through", "old"),
        ("sweep_sha256", "0" * 64),
    ):
        altered = tmp_path / field
        altered.write_text(json.dumps({**read(plan), field: value}))
        with pytest.raises(ValueError, match="Unbound"):
            M["select"](read(path), archive=True, focus=altered)
    fake = tmp_path / "capture.json"
    fake.write_text(
        json.dumps(
            {
                "archive": True,
                "engine": M["ENGINE"],
                "gate_sha256": M["sha"](path),
                "records": read(D / "u16-index.json")["records"],
            }
        )
    )
    with pytest.raises(ValueError, match="Changed preflight"):
        M["audit"](path, fake, archive=True, focus=plan)
