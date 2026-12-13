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
