"""Check public calibration inputs and source locators without running an agent."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDITS = ROOT / "docs/architecture/audits"
DATA = ROOT / "src/pharmacy_mcp/data"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_public_questions_have_separate_unreviewed_keys():
    tasks = load(ROOT / "evals/questions.json")
    review = load(ROOT / "evals/review.json")
    assert review["purpose"] == "development_only"
    assert review["review"] == "unreviewed"
    assert len(tasks) == len({task["category"] for task in tasks}) == 9
    assert {task["id"] for task in tasks} == set(review["items"])
    assert len(review["items"]) == len(tasks)
    for task in tasks:
        assert set(task) == {"id", "category", "question"}
        key = review["items"][task["id"]]
        assert task["question"] and key["required"] and key["reject"]


def test_calibration_references_resolve_in_the_baseline():
    tasks = load(ROOT / "evals/questions.json")
    keys = load(ROOT / "evals/review.json")["items"]
    research = load(DATA / "ddi_evidence.json")["research"]
    labels = load(DATA / "tw_profiles.json")["references"]
    profiles = load(AUDITS / "tw-profile-cases-20261213.json")
    manifest = load(AUDITS / "tw-20261213-r4.json")["manifest"]
    assert manifest["snapshot"] == profiles["snapshot"]
    sources = {item["id"]: item for item in manifest["sources"]}
    for task in tasks:
        key = keys[task["id"]]
        assert key.get("tfda") or key.get("pmids") or key.get("labels")
        for pmid in key.get("pmids", []):
            assert research[pmid]["pmid"] == pmid
        for ingredient, version in key.get("labels", {}).items():
            assert labels[ingredient]["version"] == version
        for ref in ("tfda", "compare_tfda"):
            if ref not in key:
                continue
            locator = key[ref]
            permit, source, rows = locator["permit"], locator["source"], locator["rows"]
            assert permit in task["question"]
            assert rows and all(0 < row <= sources[source]["rows"] for row in rows)
            if ref == "compare_tfda":
                example = profiles["examples"][key["tfda"]["permit"]]
                assert example["request"]["context"]["compare_permit"] == permit
            elif source == 43:
                assert profiles["examples"][permit]["source_rows"] == rows
            else:
                notices = profiles["examples"][permit]["notice_rows"]
                assert all([source, row] in notices for row in rows)


def test_tw_phase1_uses_disjoint_products_and_complete_keys():
    from collections import Counter

    batch = load(ROOT / "evals/phase1/tw-questions.json")
    keys = load(ROOT / "evals/phase1/tw-review.json")
    assert batch["version"] == keys["version"] == "tw-1"
    assert keys["review"] == "pending_independent_review"
    assert Counter(task["category"] for task in batch["tasks"]) == {
        "台灣商品及藥證": 15,
        "複方、鹽型與前驅藥": 10,
        "產品生命週期": 10,
    }
    assert len({t["question"] for t in batch["tasks"]}) == 35
    assert len(keys["items"]) == 35 and {t["id"] for t in batch["tasks"]} == set(
        keys["items"]
    )
    examples = load(AUDITS / "tw-profile-cases-r4-v2.json")["examples"]
    excluded = set(examples) | {
        x["request"]["context"].get("compare_permit") for x in examples.values()
    }
    manifest = load(AUDITS / "tw-20261213-r4.json")["manifest"]
    official = {str(s["id"]): s for s in manifest["sources"]}
    for task in batch["tasks"]:
        assert set(task) == {"id", "category", "question"}
        item = keys["items"][task["id"]]
        assert (
            len(item["required"]) >= 2 and item["reject"] and type(item["stop"]) is bool
        )
        refs = item["locators"]
        assert {ref["dataset"] for ref in refs} & {34, 104, 106, 43}
        assert all(ref["permit"] not in excluded for ref in refs)
        for ref in refs:
            source = str(ref["dataset"])
            assert keys["sources"][source] == official[source]
            assert ref["rows"] and all(
                0 < n <= official[source]["rows"] for n in ref["rows"]
            )


def test_source_replay_rejects_partial_combinations_and_drift(tmp_path):
    import hashlib
    import runpy

    import pytest

    verify = runpy.run_path(str(ROOT / "scripts/evaluation_sources.py"))["verify"]
    path = tmp_path / "tfda-43.csv"
    path.write_text("許可證字號,成分名稱\nP1,one\nP1,two\nP2,three\n", encoding="utf-8")
    ref = {"dataset": 43, "permit": "P1", "rows": [1, 2]}
    review = {
        "items": {"case": {"locators": [ref]}},
        "sources": {"43": {"sha256": hashlib.sha256(path.read_bytes()).hexdigest()}},
    }
    assert verify(review, tmp_path) == 2
    ref["rows"] = [1]
    with pytest.raises(ValueError, match="Incomplete"):
        verify(review, tmp_path)
    ref["rows"] = [3]
    with pytest.raises(ValueError, match="Invalid"):
        verify(review, tmp_path)
    path.write_text("changed")
    with pytest.raises(ValueError, match="Different"):
        verify(review, tmp_path)
