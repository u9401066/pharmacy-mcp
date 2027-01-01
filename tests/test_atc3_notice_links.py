"""Keep alerts distinct from human interpretation of a translated title."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_notice_links.py"))
read = M["read"]


def test_t48_keep_all_alerts_and_notice_direction():
    report = read(D / "t48-links.json")
    rows = report["records"]
    status = D / "t46b-status.json"
    assert not report["credit"] and not report["clinical_transfer"]
    assert report["status_sha256"] == M["sha"](status)
    assert rows.keys() == read(status)["pending"].keys()
    assert report["counts"] == {"review_title": 8, "hold": 78}
    assert all(r["med_links_agree"] for r in rows.values())
    assert ["RetractionIn", "32189109"] in rows["29532287"]["pubmed_links"]
    assert ["RetractionOf", "29532287"] in rows["32189109"]["pubmed_links"]
    assert rows["9678430"]["action"] == "hold"
    assert rows["15481"]["flags"] == ["check_title"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["audit"](status, Path(folder) / report["file"]) == report


def test_new_corrections_and_changed_ids_cannot_enter_title_review(tmp_path):
    pid = "123"
    pub = {
        "PMID": pid,
        "Article": {
            "ArticleTitle": "Correction of X",
            "PublicationTypeList": ["Journal Article"],
        },
    }
    raw = {
        "record": {"MedlineCitation": pub},
        "id": {"Version": "1"},
        "relations": [],
        "medline": {},
    }
    old = {
        "page": {
            "title_sha256": M["digest"]("Correction of X"),
            "flags": ["check_title"],
        }
    }
    core = {"id": pid, "pmid": pid, "source": "MED", "title": "Correction of X"}

    def classify(row):
        return M["summarize"](pid, old, raw, row)["action"]

    assert classify(core) == "review_title"
    assert classify(core | {"title": "New version"}) == "hold"
    assert (
        classify(core | {"pubTypeList": {"pubType": ["Published Erratum"]}}) == "hold"
    )
    assert (
        classify(
            core
            | {
                "commentCorrectionList": {
                    "commentCorrection": [
                        {"id": "234", "type": "Erratum in", "source": "MED"}
                    ]
                }
            }
        )
        == "hold"
    )
    with pytest.raises(ValueError, match="PMID"):
        classify(core | {"id": "234"})
    status = tmp_path / "status.json"
    status.write_text(
        json.dumps(
            {
                "scope": "publication_status_review_only",
                "credit": False,
                "pending": {pid: old},
                "counts": {"flagged": 1},
            }
        )
    )
    capture = tmp_path / "raw.json"
    capture.write_text(
        json.dumps(
            {
                "engine": "pubmed-search-mcp 0.12.0",
                "status_sha256": M["sha"](status),
                "pubmed": {pid: raw},
                "europe_pmc": [core, core],
            }
        )
    )
    with pytest.raises(ValueError, match="repeated"):
        M["audit"](status, capture)
