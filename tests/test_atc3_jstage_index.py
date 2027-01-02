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
