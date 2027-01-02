"""Repeated identifiers are reusable only when the source still matches."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_reading_followup.py"))
read = M["read"]
FILES = [
    D / f"{k}.json"
    for k in [
        "u58-review",
        "u58-preflight",
        "u54-preflight",
        "u54-roles",
        "u55-recovery",
        "u54-links",
    ]
]


def test_changed_page_or_nonreciprocal_notice():
    review, gate, previous, _, recovered, links = map(read, FILES)
    args = (review, gate, previous, recovered, links, [])
    select = M["select"]
    assert "9613881" in select(*args)["reuse"]
    key = previous["records"]["9613881"]["current"][0]
    previous["current_sha256"][key] = "different"
    assert "9613881" in select(*args)["primary"]
    links["records"]["41902985"]["links"] = []
    with pytest.raises(ValueError, match="reciprocal"):
        select(*args)


def test_delta_originals_and_errata():
    plan = M["plan"](*FILES, ["20668444"])
    report = read(D / "u58-followup.json")
    assert all(report[k] == v for k, v in plan.items())
    assert len(plan["reuse"]) == 4 and len(report["details"]) == 15
    assert plan["links"]["23689788"] == [{"kind": "CommentOn", "pmid": "23312808"}]
    assert {"41484582", "41902985", "33542523", "26995708"} <= set(plan["held"])
    assert not report["credit"] and not report["clinical_transfer"]
    assert {
        p for p, r in report["details"].items() if r.get("xml", {}).get("body_text")
    } == {"41902985", "41484582", "23312808", "18640497"}
    access = read(D / "u58-access.json")
    assert len(access["records"]) == 12 and not access["credit"]
    batch = runpy.run_path(str(ROOT / "scripts/atc3_reading_batch.py"))
    prior = D / "sweep-114-u53b.json"
    current = D / "sweep-114-u56b.json"
    changes = D / "reading-changes-u56b.json"
    group = batch["group"](prior, read(current), read(changes))
    assert len(group) == 16 and sum(len(x["pairs"]) for x in group.values()) == 21
    assert batch["archive_pages"](group) == read(D / "u58-archive.json")
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        M["R"]["M"]["P"]["replay"](cache, FILES[1])
        review = read(FILES[0])
        assert (
            batch["batch"](prior, current, changes, cache, review["records"]) == review
        )
        assert M["verify"](plan, cache, "u58") == report
        for entry in access["records"]:
            assert M["sha"](cache / entry["file"]) == entry["sha256"]
        update = read(cache / "u58-corr4.raw")["message"]["update-to"]
        assert update[0]["DOI"] == report["details"]["33432225"]["doi"]


@pytest.mark.asyncio
async def test_collect_routes_and_reject_unsafe_plans(monkeypatch, tmp_path):
    seen = []

    async def record(ids, digest, cache, prefix, *, tag):
        assert cache == tmp_path and prefix == "u58"
        seen.append((tag, len(ids), digest))

    fetch_batches = M["R"]["fetch_batches"]
    for ids in [["1", "1"], ["a"], ["2", "1"]]:
        with pytest.raises(ValueError, match="Invalid batch"):
            await fetch_batches(ids, "abc", tmp_path, "u58")
    monkeypatch.setitem(M["R"], "fetch_batches", record)
    plan = M["plan"](*FILES, ["20668444"])
    await M["fetch"](plan, tmp_path, "u58")
    assert seen == [("ep", 8, M["sha"](FILES[1])), ("notice", 7, M["sha"](FILES[-1]))]
    with pytest.raises(ValueError, match="Unsafe"):
        await M["fetch"](plan, tmp_path, "../u58")
