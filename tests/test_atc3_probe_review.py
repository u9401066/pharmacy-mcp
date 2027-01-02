"""Screened leads cannot silently change the graph or their cited abstract."""

import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_probe_review.py"))
D = ROOT / "docs/architecture/atc3"
read = M["read"]


def test_replay_unchanged_and_disputed_pairs():
    doc = read(D / "u27-screen.json")
    notes = {
        p: {k: v[k] for k in ("terms", "status", "abstract_sha256", "reason")}
        for p, v in doc["records"].items()
    }
    assert (
        M["report"](
            D / "u25-gaps.json",
            D / "u25-limits.json",
            D / "progress-114-u24b.json",
            D / "progress-114-u26b.json",
            notes,
        )
        == doc
    )
    assert not doc["credit"] and not doc["clinical_transfer"]
    assert doc["previous"] + doc["screened"] == 71
    assert sum(doc["counts"].values()) == 62
    existing = doc["records"]["19624547"]
    assert (
        existing["before"]
        == existing["after"]
        == [["botulinum toxin type a", "after", "histamine"]]
    )
    for pid in ("41128757", "42823542"):
        assert doc["records"][pid]["after"] == [["denosumab", "held", "teriparatide"]]
        assert not doc["records"][pid]["before"]
    assert doc["records"]["8827744"]["status"] == "rescue"
    assert doc["records"]["38602262"]["status"] == "history"


def test_require_bound_terms_and_unique_complete_set(tmp_path):
    abstract = "a" * 64
    queue = {
        "scope": "literal_probe_reading_only",
        "credit": False,
        "clinical_transfer": False,
        "records": {"1": {"mentions": {"a": []}, "abstract_sha256": abstract}},
        "gaps_through": "previous",
    }
    task = {
        "scope": "reading_only",
        "credit": False,
        "clinical_transfer": False,
        "intersection": [],
        "reviewed": {},
        "unreviewed": ["1"],
    }
    old = {"through": "previous", "evidence": {"A": {"held": {}, "after": {}}}}
    new = {"through": "updated", "evidence": {"A": {"held": {"b": ["1"]}, "after": {}}}}
    row = {
        "terms": ["a"],
        "abstract_sha256": abstract,
        "reason": "trial arms in dispute",
        "status": "held",
    }
    reconcile = M["reconcile"]
    result = reconcile(queue, task, old, new, {"1": row})
    assert result["counts"] == {"held": 1}
    for change in [
        {"terms": ["b"]},
        {"abstract_sha256": "b" * 64},
        {"status": "already"},
        {"status": "arms"},
        {"reason": " "},
        {"status": "accepted"},
    ]:
        with pytest.raises(ValueError):
            reconcile(queue, task, old, new, {"1": row | change})
    with pytest.raises(ValueError, match="Incomplete"):
        reconcile(queue, task, old, new, {})
    duplicate = tmp_path / "notes.json"
    duplicate.write_text('{"1":{},"1":{}}')
    with pytest.raises(ValueError, match="Repeated key"):
        read(duplicate)
