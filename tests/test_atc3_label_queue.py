"""Freeze the unresolved denominator. A cross-reference is never DDI evidence."""

import json
import os
import runpy
from pathlib import Path

import pytest

M = runpy.run_path(str(Path(__file__).parents[1] / "scripts/atc3_label_queue.py"))
D = M["ROOT"]
read = M["T"]["read"]


def test_two_snapshots_and_literature_join():
    old, new, sweep, status = [
        D / f"{name}.json"
        for name in ("s59-labels", "s60-labels", "sweep-114-s60b", "s60b-status")
    ]
    q = read(D / "s60-label-queue.json")
    assert not q["credit"] and not q["clinical_transfer"]
    assert q["inputs"] == {f.name: M["T"]["sha"](f) for f in (old, new, sweep, status)}
    assert (
        q["delta"]
        == M["compare"](read(old), read(new))
        == {
            "from": "20270101-s57b",
            "removed": ["N04B-3"],
            "added": [],
            "changed": {"N06A-2": ["needed"]},
            "unchanged": 174,
        }
    )
    assert q["task_seats"]["read_abstract"] == 18
    assert len(q["schedule"]) == 175 and all(r["tasks"] for r in q["schedule"].values())
    assert (
        q["schedule"]["C01E-2"]["partners"]["phenytoin"]["22765768"]["name_match"]
        == "unqualified"
    )
    pids = [
        p
        for row in q["schedule"].values()
        for papers in row["partners"].values()
        for p in papers
    ]
    assert len(pids) == 152 and len(set(pids)) == 106
    assert set(pids).isdisjoint(
        read(status)["pending"].keys() | read(sweep)["conflicts"].keys()
    )
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        base = Path(cache)
        patch = D / "progress-114-s60b.json"
        for doc, version in ((old, D / "progress-114-s57b.json"), (new, patch)):
            assert M["L"]["report"](version, base / "s59labels") == read(doc)
        variants = M["V"]["report"](
            patch, sweep, status, base, [D / "s50index-receipts.json"]
        )
        assert M["build"](old, new, sweep, status, variants) == q


def test_do_not_drop_conflicts_or_let_a_partial_pilot_close_seats():
    old = read(D / "s59-labels.json")
    with pytest.raises(ValueError, match="complete"):
        M["compare"](old, read(D / "s58-labels.json"))
    with pytest.raises(ValueError, match="baseline"):
        M["compare"](old, {**old, "identity_sha256": "other"})
    candidate = {"searches": ["x"], "pairs": {"A": {"b": "read_title_pair"}}}
    sweep = {
        "conflicts": {"1": {}},
        "candidates": [{**candidate, "pmid": k} for k in ("1", "2", "3")],
    }
    v = {
        "reports": {
            k: {
                "names": {
                    "A": {"kind": "spelling", "partners": {"b": "read_title_pair"}}
                },
                "searches": ["y"],
            }
            for k in ("1", "2", "3")
        }
    }
    assert M["articles"](sweep, {"pending": {"2": {}}}, v) == {
        ("A", "b"): {"3": ["read_title_pair", "literal", ["x"]]}
    }
    wrong = {**old, "credit": True}
    with pytest.raises(ValueError):
        M["compare"](old, wrong)


def test_multi_file_review_and_changed_capture_remain_open():
    doc = read(D / "s60-labels.json")
    after = json.loads(json.dumps(doc))
    after["records"]["N06A-2"]["captures"][0]["sha256"] = "other"
    assert M["compare"](doc, after)["changed"] == {"N06A-2": ["captures"]}
    files = [
        {"status": "pdf_needs_review"},
        {"status": "html_section_7", "mentions": ["x", "z"]},
    ]
    index = {("a", "x"): {"99": ["retrieve_abstract", "unqualified", ["s"]]}}
    r = M["route"]({"A": {"name": "a", "captures": files}}, index)
    assert set(r["schedule"]["A"]["tasks"]) == {
        "check_pdf_permit_and_section",
        "retrieve_abstract",
        "verify_study_ingredient",
        "check_search_history",
    }
