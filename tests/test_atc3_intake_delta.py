"""New searches may change article versions without advancing the graph."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_intake_delta.py"))
read = M["read"]


def test_quarantine_cross_batch_drift_and_reject_graph_changes():
    row = {"pmid": "1", "pairs": {"one": {"two": "lead"}}, "needed": 1}
    prior = {
        "scope": "reading_leads_only",
        "through": "a",
        "receipts": {"a": "old"},
        "previously_reviewed": [],
        "candidates": [row],
        "conflicts": {},
    }
    fresh = prior | {"receipts": {"b": "new"}}
    merge = M["combine"]
    versions = {"1": {"old": ["a"], "new": ["b"]}}
    joined = merge(prior, fresh, {"1"}, versions, versions)
    assert not joined["candidates"] and joined["conflicts"] == versions
    with pytest.raises(ValueError, match="same reviewed graph"):
        merge(prior, fresh | {"through": "b"}, {"1"}, versions, versions)
    with pytest.raises(ValueError, match="Unaccounted"):
        merge(prior | {"conflicts": versions}, fresh, {"1"}, {}, {})


def test_receipt_only_increment_matches_frozen_reading_queue():
    prior = D / "sweep-114-u84b.json"
    patch = D / "progress-114-u84b.json"
    current = read(D / "sweep-114-u93.json")
    delta = read(D / "u93-intake.json")
    assert delta["old_pages_reopened"] == 31 and delta["new_pmids"] == 1155
    assert not delta["credit"] and len(delta["new_candidates"]) == 6
    assert (
        M["sha"](D / "sweep-114-u93.json")
        == read(D / "u93-status.json")["sweep_sha256"]
    )
    if root := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(root)
        additions = [D / title for title in delta["added_receipts"]]
        assert M["extend"](prior, patch, cache, additions) == (current, delta)
        assert (
            M["T"]["sweep"](
                patch,
                cache,
                [D / title for title in current["receipts"]],
                split_reviewed=True,
                challenges=True,
            )
            == current
        )
