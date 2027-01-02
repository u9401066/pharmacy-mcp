"""Incomplete search results and subscription pages are not negative evidence."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_jstage_index.py"))
URL = "https://api.jstage.jst.go.jp/searchapi/do?service=3&article=drug"


def feed(status, total):
    url = URL.replace("&", "&amp;")
    return f"""<feed><id>{url}</id><servicecd>3</servicecd>
    <result><status>{status}</status></result><startIndex>1</startIndex>
    <totalResults>{total}</totalResults><itemsPerPage>0</itemsPerPage></feed>""".encode()


def test_incomplete_or_error_pages_are_distinct_from_empty_results():
    page = M["page"]
    assert page(feed("0", 0), URL) == ({"total": 0}, [])
    assert page(feed("ERR_001", ""), URL) == ({"held": "ERR_001", "total": None}, [])
    assert page(feed("0", 9), URL) == ({"held": "incomplete_page", "total": 9}, [])
    with pytest.raises(ValueError, match="Changed"):
        page(feed("0", 0), URL + "2")
    with pytest.raises(ValueError, match="Unexpected"):
        page(b"<!DOCTYPE feed>" + feed("0", 0), URL)


def test_trace_jstage_batches_and_access_failures():
    manifest = json.loads((D / "u90-japan.json").read_bytes())
    index = json.loads((D / "u90-index.json").read_bytes())
    assert not index["credit"] and not index["clinical_transfer"]
    assert (
        len(index["queries"]),
        index["records"],
        index["distinct"],
        index["held"],
    ) == (34, 292, 242, 7)
    assert len(index["bindings"]) == 5
    assert manifest["review"]["fra"]["doi"] not in index["bindings"]
    priority = json.loads((D / "u89-delta.json").read_bytes())["needs_partners"]["1"]
    assert set(priority) <= {k.rsplit("-", 1)[0] for k in manifest["queries"]}
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["reconcile"](Path(base), manifest) == index
        manifest["sources"]["frapdf"].pop("excluded")
        with pytest.raises(ValueError, match="access"):
            M["reconcile"](Path(base), manifest)


def test_combined_issue_and_contiguous_pages():
    collect = M["collect_pages"]
    tail = URL + "&start=2"
    sources = {"first": {"url": URL}, "last": {"url": tail}}

    def part(start, article, total=2):
        url = URL if start == 1 else tail
        return f"""<feed><id>{url.replace("&", "&amp;")}</id><servicecd>3</servicecd>
        <result><status>0</status></result><startIndex>{start}</startIndex>
        <totalResults>{total}</totalResults><itemsPerPage>1</itemsPerPage>
        <entry><article_link><ja>https://www.jstage.jst.go.jp/article/jmi/54/1,2/54_1,2_{article}/_article</ja></article_link></entry></feed>""".encode()

    data = {"first": part(1, "65"), "last": part(2, "66")}
    assert collect("first", ["last"], sources, data.get)[0] == {"total": 2, "pages": 2}
    assert collect("first", [], sources, data.get)[0]["held"] == "incomplete_page"
    for bad in [part(2, "65"), part(2, "66", 3), part(3, "66"), part(2, "x,y")]:
        data["last"] = bad
        with pytest.raises(ValueError):
            collect("first", ["last"], sources, data.get)
    sources["last"]["url"] += "0"
    with pytest.raises(ValueError, match="Non-contiguous"):
        collect("first", ["last"], sources, data.get)


def test_japan_followup_has_no_automatic_credit():
    manifest = json.loads((D / "v05-japan.json").read_bytes())
    index = json.loads((D / "v05-index.json").read_bytes())
    assert len(index["queries"]) == 43
    assert index["queries"]["J01D-3-1"] == {"total": 127, "pages": 2}
    assert (index["records"], index["distinct"], index["held"]) == (799, 682, 3)
    assert (len(manifest["review"]), len(index["bindings"])) == (12, 11)
    assert all(r["reason"] and r["next_step"] for r in manifest["review"].values())
    assert not index["credit"] and not index["clinical_transfer"]
    earlier = json.loads((D / "u90-index.json").read_bytes())
    current, previous = index["hits"].keys(), earlier["hits"].keys()
    assert index["delta"] == {
        "prior_distinct": 242,
        "new_distinct": 681,
        "repeated": sorted(current & previous),
        "combined_distinct": 923,
    }
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        original = json.loads((D / "u90-japan.json").read_bytes())
        assert M["incremental"](Path(base), manifest, [original]) == index
