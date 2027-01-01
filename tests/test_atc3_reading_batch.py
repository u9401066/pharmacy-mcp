"""A changed report reopens every affected direction without increasing coverage."""

import copy
import json
import os
import runpy
from pathlib import Path

import pytest

M = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/atc3_reading_batch.py")
)
DATA = M["DATA"]
PATHS = [
    DATA / name
    for name in (
        "sweep-114-s48b.json",
        "sweep-114-s49b.json",
        "reading-changes-s49b.json",
    )
]


def read():
    return json.loads((DATA / "s49-reading-review.json").read_bytes())


def test_s49_groups_directed_changes_and_keeps_the_missing_abstract():
    saved = read()
    assert not saved["credit"] and not saved["clinical_transfer"]
    assert saved["counts"] == {"pairs": 41, "reports": 22, "missing_abstract": 1}
    records = saved["records"]
    assert len(records["40790485"]["pairs"]) == 7
    assert len(records["25893307"]["pairs"]) == 2
    assert records["18762540"]["source"]["abstract_sha256"] is None
    prior, current, changes = PATHS
    rows = M["group"](
        prior, json.loads(current.read_bytes()), json.loads(changes.read_bytes())
    )
    assert {k: r["pairs"] for k, r in rows.items()} == {
        k: r["pairs"] for k, r in records.items()
    }
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["batch"](*PATHS, Path(folder), records) == saved


def test_reading_batch_rejects_omissions_or_reuse_across_versions():
    reviews = read()["records"]
    entries = {
        k: {f: v[f] for f in ("pairs", "searches", "source")}
        for k, v in reviews.items()
    }
    for key in ("pairs", "source", "next_step", "credit"):
        edited = copy.deepcopy(reviews)
        item = edited["25893307"]
        if key == "pairs":
            item["pairs"].pop()
        elif key == "source":
            item["source"]["title_sha256"] = "0" * 64
        elif key == "credit":
            item["credit"] = True
        else:
            item["next_step"] = ""
        with pytest.raises(ValueError):
            M["review"](copy.deepcopy(entries), edited)
    reviews.pop("18762540")
    with pytest.raises(ValueError):
        M["review"](entries, reviews)


def test_absent_receipt_or_removed_lead_cannot_enter_review(tmp_path):
    prior, current, changes = PATHS
    delta = json.loads(changes.read_bytes())
    removed = next(row for row in delta["changes"] if row["after"] is None)
    removed["after"] = removed["before"]
    with pytest.raises(ValueError):
        M["group"](prior, json.loads(current.read_bytes()), delta)
    with pytest.raises(ValueError):
        M["bind"]({"123": {"searches": ["unknown"]}}, {}, tmp_path)
