"""Extending a search cannot silently replace the previous evidence."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_page_extension.py"))


def test_t22_replays_the_capped_pages_and_distinguishes_new_archive_ids():
    source = D / "sweep-114-t21b.json"
    frozen = M["read"](D / "t22-extension.json")
    assert not frozen["credit"] and not frozen["clinical_transfer"]
    assert frozen["sweep_sha256"] == M["sha"](source)
    assert len(frozen["reconciled"]) == 39 and not frozen["held"]
    assert (
        frozen["unique_additional_pmids"] == 1141
        and len(frozen["new_to_archive"]) == 641
    )
    receipts = M["read"](D / "t22-receipts.json")
    assert frozen["receipts"] == receipts
    assert M["plan"](M["archive"](source), frozen["parents"], "t22") == M["P"]["plan"](
        receipts
    )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert M["report"](source, frozen["parents"], "t22", cache) == frozen
        gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
        gate["replay"](cache, D / "t22-preflight.json")


@pytest.mark.parametrize(
    "problem", ["title", "replace", "short", "warning", "query", "old"]
)
def test_only_the_verified_page_can_advance(tmp_path, problem):
    hits = tmp_path / "hits"
    hits.mkdir()
    tasks = []
    for key in ("a", "b"):
        task = {"id": key, "name": key, "engine": "sdk", "limit": 1, "q": key}
        tasks.append(task)
        old = {
            "q": key,
            "limit": 1,
            "items": [{"pmid": "1", "title": "original", "abstract": "x"}],
            "total": 2,
            "observed": "2027-01-01",
            "warnings": [],
        }
        (hits / f"{key}.json").write_text(json.dumps(old))
        old["items"].append({"pmid": "2", "title": "new", "abstract": "y"})
        old["limit"] = 100
        (hits / f"new-{key}.json").write_text(json.dumps(old))
    pages = M["P"]["capture"](tasks, tmp_path)
    path = hits / ("a.json" if problem == "old" else "new-a.json")
    changed = M["read"](path)
    if problem == "replace":
        changed["items"][0]["pmid"] = "3"
    elif problem == "short":
        changed["items"].pop()
    elif problem == "warning":
        changed["warnings"] = ["term omitted"]
    elif problem == "query":
        changed["q"] = "different"
    else:
        changed["items"][0]["title"] = "other"
    path.write_text(json.dumps(changed))
    if problem in {"old", "query"}:
        with pytest.raises(ValueError):
            M["reconcile"](pages, ["a", "b"], "new", tmp_path)
        return
    report = M["reconcile"](pages, ["a", "b"], "new", tmp_path)
    assert set(report["held"]) == {"a"}
    assert set(report["receipts"]) == {"new-b"}
    assert report["new_to_archive"] == ["2"]
    assert report["held"]["a"]["sha256"] == M["sha"](path)


def test_extension_rejects_unbounded_queries_reuse_and_duplicate_work():
    row = {"engine": "sdk", "limit": 1, "total": 2, "pmids": ["1"], "q": "a"}
    for changes in [
        {"engine": "unified_search"},
        {"total": 101},
        {"total": 1},
        {"pmids": []},
    ]:
        with pytest.raises(ValueError):
            M["plan"]({"a": {**row, **changes}}, ["a"], "new")
    with pytest.raises(ValueError):
        M["plan"]({"a": row, "b": row}, ["a", "b"], "new")
    with pytest.raises(ValueError):
        M["plan"]({"a": row, "new-a": row}, ["a"], "new")
