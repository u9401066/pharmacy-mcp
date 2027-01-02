"""Retain parent queries and reject partial captures at any depth."""

import hashlib
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_trial_windows.py"))
read = M["read"]


def test_nested_boundaries_require_all_children_and_the_original_range():
    pages = read(D / "u46-receipts.json")
    config = read(D / "u46-splits.json")
    del config["u46win-chlor4"]
    with pytest.raises(ValueError, match="Subdivide capped"):
        M["partitions"](pages, config)
    config = read(D / "u46-splits.json")
    child = "u46sub-chlor1"
    with pytest.raises(ValueError, match="Missing, reused or changed"):
        M["partitions"]({k: v for k, v in pages.items() if k != child}, config)
    config["u46win-chlor4"]["years"][-1] = 2099
    pages[child]["q"] = pages[child]["q"].replace("2014:2099", "2014:2098")
    with pytest.raises(ValueError, match="Incomplete nested"):
        M["partitions"](pages, config)


def test_cross_year_overlap_and_single_cohort_counts():
    result = read(D / "u46-windows.json")
    assert not result["credit"] and not result["clinical_transfer"]
    for name, digest in result["inputs"].items():
        assert M["sha"](D / name) == digest
    assert result["counts"] == {
        "pages": 35,
        "root_queries": 24,
        "leaf_pages": 32,
        "unique": 1125,
        "additional_after_split": 381,
        "new": 408,
        "new_after_split": 189,
    }
    assert result["branches"]["u46-chlor"]["unique"] == 349
    assert result["branches"]["u46win-chlor4"]["unique"] == 119
    perm = result["branches"]["u46-perm"]
    assert perm["hits"] == 242 and perm["unique"] == 241
    assert set(perm["overlap"]) == {"27982546"}
    assert set(result["holds"]) == {"12700295", "25955245", "34337032"}
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        receipts = D / "u46-receipts.json"
        gate = D / "u46-preflight.json"
        cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        assert (
            cli["replay_intake"](
                c / "hits", read(D / "u46-intake.json"), read(receipts)
            )["ready"]
            == 35
        )
        runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["replay"](c, gate)
        assert M["audit"](receipts, D / "u46-splits.json", gate, c) == result


def test_review_covers_new_comparison_cues_without_inventing_pairs():
    report = read(D / "u46-notes.json")
    notes = report["records"]
    assert len(notes) == 51 and not report["credit"] and not report["clinical_transfer"]
    gate = read(D / "u46-preflight.json")["records"]
    targets = {
        p
        for p, r in gate.items()
        if not r["previous"] and r["action"] == "inspect_control_and_endpoint"
    }
    assert len(targets) == 39 and targets <= notes.keys()
    assert notes["8722937"]["reason"] == "separate_arms"
    assert notes["2506371"]["reason"] == "exposure_not_resolved"
    assert notes["4906766"]["locator"] == "title"
    assert notes["29798120"]["reason"] == "exposure_not_resolved"
    for pid, note in notes.items():
        assert note["receipts"] == gate[pid]["current"]
        assert not gate[pid]["previous"] and not gate[pid]["holds"]
        assert note["basis"] and note["next_step"]
        if note["locator"] == "abstract":
            assert note["source_sha256"] == gate[pid]["abstract_sha256"]
        else:
            assert (
                note["locator"] == "title"
                and gate[pid]["action"] == "retrieve_abstract"
            )
            if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
                for page in note["receipts"]:
                    rows = read(Path(folder) / "hits" / (page + ".json"))["items"]
                    text = next(r["title"] for r in rows if r["pmid"] == pid)
                    assert (
                        hashlib.sha256(text.encode()).hexdigest()
                        == note["source_sha256"]
                    )


def test_u48_cough_response_is_a_single_article_even_with_four_search_routes():
    receipts = D / "u48-receipts.json"
    gate = D / "u48-preflight.json"
    doc = read(D / "u48-windows.json")
    assert doc["branches"]["u48-tin"]["unique"] == 177
    assert doc["counts"]["new"] == 482
    item = read(gate)
    assert len(item["records"]["19121573"]["current"]) == 4
    assert item["arm_hints"]["19121573"]["reason"] == "single_and_joint"
    assert not item["arm_hints"]["19121573"]["credit"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        info = cli["replay_intake"](
            c / "hits", read(D / "u48-intake.json"), read(receipts)
        )
        assert info["ready"] == 25 and info["replaced"] == 2
        runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["replay"](c, gate)
        assert M["audit"](receipts, D / "u48-splits.json", gate, c) == doc


def test_three_benzonatate_artworks_do_not_verify_effective_date_or_study_product():
    doc = read(D / "u49-attachment.json")
    assert (
        not doc["credit"]
        and not doc["clinical_transfer"]
        and doc["effective_date"] is None
    )
    for name, digest in doc["inputs"].items():
        assert M["sha"](D / name) == digest
    key = doc["seat"]
    first = read(D / "insert-review-114.json")["zero_follow_up"][key]
    second = read(D / "s59-labels.json")["records"][key]
    assert first["permit"] == second["permit"] == doc["permit"]
    assert doc["code"] == first["example_code"] == second["code"]
    assert len({a["sha256"] for a in doc["attachments"]}) == 3
    for a, b, art in zip(
        first["captures"], second["captures"], doc["attachments"], strict=True
    ):
        assert art["observed"] == [a["observed"], b["observed"]]
        for field in ("sha256", "source"):
            assert a[field] == b[field] == art[field]
        if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            for source in ("labels", "s59labels"):
                assert (
                    M["sha"](Path(folder) / source / f"{key}-{art['index']}.raw")
                    == art["sha256"]
                )


def test_u53_recover_case_by_index_without_promoting_warned_queries():
    receipts = D / "u53-receipts.json"
    gate = D / "u53-preflight.json"
    doc = read(D / "u53-windows.json")
    index = read(receipts)
    assert doc["branches"]["u53-teitr"]["unique"] == 141
    assert doc["counts"]["additional_after_split"] == 41
    assert doc["holds"]["33478218"] == ["version_conflict"]
    assert (
        "2016843" in index["u53-fmesh"]["pmids"]
        and "2016843" not in index["u53-fus"]["pmids"]
    )
    intake = read(D / "u53-intake.json")
    assert index.keys().isdisjoint(intake["excluded"])
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        info = cli["replay_intake"](c / "hits", intake, index)
        assert info["ready"] == 18 and info["replaced"] == 5
        runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["replay"](c, gate)
        assert M["audit"](receipts, D / "u53-splits.json", gate, c) == doc
        hit = next(
            i
            for i in read(c / "hits/u53-fmesh.json")["items"]
            if i["pmid"] == "2016843"
        )
        assert "fucidic acid" in hit["abstract"] and "Fusidic Acid" in hit["mesh_terms"]
        assert "Case Reports" in hit["publication_types"]
