"""An abstract screen cannot survive changes to the selected arms or sources."""

import os
import runpy
from collections import Counter
from pathlib import Path

import pytest

A = runpy.run_path(str(Path(__file__).parents[1] / "scripts/atc3_arm_review.py"))
D = A["D"]
R = A["read"]
FILES = [
    D / f
    for f in ("s65-terms.json", "s66-arms.json", "s66-receipts.json", "s66-status.json")
]


def test_no_double_count_or_inherited_review():
    terms, notes, _, _ = map(R, FILES)
    assert notes["terms_sha256"] == A["sha"](FILES[0])
    groups = notes["groups"]
    review = A["partition"](terms, groups)
    assert Counter(v for _, v in review.values()) == {
        "review_endpoint": 4,
        "keep_separate": 57,
        "seek_methods": 22,
    }
    with pytest.raises(ValueError, match="Duplicate"):
        A["partition"](terms, {**groups, "copy": groups["resistance"]})
    with pytest.raises(ValueError, match="Missing"):
        A["partition"](terms, {k: v for k, v in groups.items() if k != "resistance"})
    flagged = "6219964"
    changed = "12182256"
    subset = {p: review[p] for p in (flagged, changed)}
    assert A["classify"](
        terms, subset, {changed: {"source": {"abstract_sha256": "changed"}}}, {flagged}
    ) == {"review_version": [changed], "quarantine": [flagged]}


def test_replay_abstract_and_title():
    replay = R(D / "s66-replay.json")
    assert replay["inputs"] == {p.name: A["sha"](p) for p in FILES}
    assert replay["credit"] is False and replay["clinical_transfer"] is False
    assert len(replay["matches"]) == 56 and replay["assessed"] == 83
    assert {k: len(v) for k, v in replay["actions"].items()} == {
        "keep_separate": 39,
        "outside_batch": 27,
        "review_endpoint": 4,
        "seek_methods": 13,
    }
    assert set(replay["actions"]["review_endpoint"]) == {
        "6219964",
        "9883434",
        "12182256",
        "12444337",
    }
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert A["report"](*FILES, Path(cache)) == replay
