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


def test_oversized_queries_reconcile_per_parent_and_keep_year_overlap():
    source = D / "sweep-114-t24b.json"
    frozen = M["read"](D / "t25-windows.json")
    assert not frozen["credit"] and not frozen["clinical_transfer"]
    assert frozen["sweep_sha256"] == M["sha"](source)
    groups = M["windows"](M["archive"](source), frozen["boundaries"], "t25")
    tasks = [job for jobs in groups.values() for job in jobs]
    assert len(groups) == 15 and len(tasks) == 50 and not frozen["held"]
    assert M["P"]["plan"](frozen["receipts"]) == tasks
    assert M["read"](D / "t25-receipts.json") == frozen["receipts"]
    assert frozen["unique_additional_pmids"] == 1309
    assert len(frozen["new_to_archive"]) == 722
    assert sum(len(r["overlap"]) for r in frozen["reconciled"].values()) == 19
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert M["window_report"](source, frozen["boundaries"], "t25", cache) == frozen
        gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
        gate["replay"](cache, D / "t25-preflight.json")


@pytest.mark.parametrize(
    "fault", ["missing", "capped", "changed", "wrong_window", "different_query"]
)
def test_bad_window_stops_only_its_query_and_cannot_claim_other_pages(tmp_path, fault):
    hits = tmp_path / "hits"
    hits.mkdir()

    def save(key, q, ids, total):
        row = {
            "q": q,
            "limit": 100,
            "items": [
                {"pmid": str(i), "title": str(i), "abstract": "text"} for i in ids
            ],
            "total": total,
            "observed": "2027-01-01",
            "warnings": [],
        }
        (hits / (key + ".json")).write_text(json.dumps(row))

    old = []
    for key in ("a", "b"):
        save(key, key, range(1, 101), 101)
        old.append({"id": key, "name": key, "q": key, "limit": 100, "engine": "sdk"})
    pages = M["P"]["capture"](old, tmp_path)
    inputs = tmp_path / "input.json"
    inputs.write_text(json.dumps(pages))
    sweep = tmp_path / "sweep.json"
    sweep.write_text(
        json.dumps(
            {"scope": "reading_leads_only", "receipts": {inputs.name: M["sha"](inputs)}}
        )
    )
    dates = {"a": [1900, 2000, 2028], "b": [1900, 2000, 2028]}
    for name, jobs in M["windows"](pages, dates, "batch").items():
        left, right = jobs
        save(left["id"], left["q"], range(1, 61), 60)
        if name == "a" and fault == "missing":
            continue
        save(right["id"], right["q"], range(60, 102), 42)
    path = hits / "batch-a-1.json"
    if path.exists():
        row = M["read"](path)
        if fault == "capped":
            save("batch-a-1", row["q"], range(60, 160), 101)
        else:
            if fault == "changed":
                row["items"][0]["title"] = "another version"
            elif fault == "wrong_window":
                row["items"][1]["pmid"] = "304"
            else:
                row["q"] = "wrong"
            path.write_text(json.dumps(row))
    if fault == "different_query":
        with pytest.raises(ValueError, match="Wrong date"):
            M["window_report"](sweep, dates, "batch", tmp_path)
        return
    result = M["window_report"](sweep, dates, "batch", tmp_path)
    assert set(result["held"]) == {"a"}
    assert set(result["receipts"]) == {"batch-b-0", "batch-b-1"}
    assert result["new_to_archive"] == ["101"]
    assert result["held"]["a"]["missing"] == (
        ["batch-a-1"] if fault == "missing" else []
    )
    assert not result["credit"]


def test_t56_complete_two_capped_searches_preserving_regimen_order():
    source = D / "sweep-114-t55b.json"
    windows = M["read"](D / "t56-windows.json")
    gate = D / "t56-preflight.json"
    report = M["read"](gate)
    rows = report["records"]
    notes = M["read"](D / "t56-notes.json")
    assert (
        M["sha"](gate) == notes["preflight_sha256"]
        and not notes["credit"]
        and not notes["clinical_transfer"]
    )
    assert windows["receipts"] == M["read"](D / "t56-receipts.json")
    assert windows["sweep_sha256"] == M["sha"](source)
    assert not windows["held"] and sorted(
        r["unique"] for r in windows["reconciled"].values()
    ) == [105, 109]
    assert (
        set(windows["new_to_archive"])
        == set(notes["records"])
        == {k for k, v in rows.items() if not v["previous"]}
    )
    assert len(notes["records"]) == 14
    for pid, r in notes["records"].items():
        assert not rows[pid]["holds"] and rows[pid]["current"] == r["searches"]
        assert rows[pid]["abstract_sha256"] == r["abstract_sha256"] and r["next_step"]
    assert notes["records"]["3818026"]["abstract_sha256"] is None
    assert {k for k, v in rows.items() if v["holds"]} == {"22138653", "39653981"}
    arms = notes["records"]["18612156"]["grade_3_or_higher"]
    assert arms["capecitabine_first"] == {"events": 5, "denominator": 18}
    assert arms["capecitabine_after_fu_lv"] == {"events": 11, "denominator": 14}
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert (
            M["window_report"](source, windows["boundaries"], "t56", cache) == windows
        )
        assert (
            runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["replay"](
                cache, gate
            )
            == report
        )
