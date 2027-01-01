"""Reopening a transfer must not reopen an interaction decision."""

import hashlib
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
R = runpy.run_path(str(ROOT / "scripts/atc3_recovery.py"))
P = R["P"]
D = R["ROOT"]


def test_recovered_timeout_requires_same_version_and_links(tmp_path):
    old = {
        "receipt_sha256": "old",
        "code": "A",
        "permit": "B",
        "sources": ["one", "two"],
    }
    new = {
        "prior_receipt_sha256": "old",
        "code": "A",
        "permit": "B",
        "files": [{"source": "one"}, {"source": "two"}],
    }
    assert P["match_recovery"](old, new)
    assert not P["match_recovery"]({**old, "receipt_sha256": "later"}, new)
    for change in (
        {"permit": "C"},
        {"code": "D"},
        {"files": list(reversed(new["files"]))},
    ):
        with pytest.raises(ValueError):
            P["match_recovery"](old, {**new, **change})
    with pytest.raises(ValueError):
        R["require_later"]("2027-01-01T12:00:00+00:00", "2027-01-01T12:00:00+00:00")
    path = tmp_path / "cut.raw"
    path.write_bytes(b"%PDF-1.4\n ... ")
    with pytest.raises(ValueError):
        R["check_complete"](path)


def test_recovered_pages_do_not_count_as_study_matches():
    report = P["read"](D / "s77-recovery.json")
    plan = P["retry_plan"]("s76b")
    assert len(plan) == len(report["records"]) == 56
    assert sum(report["counts"].values()) == 61
    assert not report["clinical_transfer"] and not report["credit"]
    for key, row in report["records"].items():
        assert P["match_recovery"](plan[key], row)
    assert not P["follow_up_plan"]().keys() & plan.keys()
    paper = report["records"]["S01X-3"]["files"][0]
    assert paper["scope"] == "attachment_index"
    (pdf,) = paper["attachments_by_sha256"].values()
    assert len(pdf["copies"]) == 2 and pdf["scope"] == "pdf_permit_unverified"
    multi = report["records"]["A03B-2"]
    assert (
        multi["multiple_links"]
        and multi["files"][1]["failed"][0]["received_bytes"] == 4158134
    )
    readings = P["read"](D / "s77-reading.json")
    assert not readings["credit"] and not readings["clinical_transfer"]
    assert readings["recovery_sha256"] == P["SHA"](D / "s77-recovery.json")
    results = P["lookup_many"]([r["code"] for r in readings["records"].values()])
    for key, note in readings["records"].items():
        result = results[note["code"]]
        assert result["seat"] == key
        assert result["download_follow_up"]["reading"] == note
        assert not result["clinical_transfer"] and not result["pairs"]
        assert "retrieval_pending" not in result and "prior_timeout" in result
        assert result["route_screen"]["scope"] == "awaiting_route_review"
        if "pmid" in note:
            assert (
                note["partner"]
                in result["route_screen"]["studies"][note["pmid"]]["partners"]
            )
            assert (
                note["partner"] in result["sources"][0]["section_hits"][note["section"]]
            )
    assert results["N011122342"]["sources"][0]["scope"] == "no_interaction_heading"
    assert (
        results["AC27940100"]["download_follow_up"]["reading"]["scope"]
        == "different_route"
    )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        base = Path(folder)
        assert (
            R["capture"](base / "s76tw", base / "s77retry-fail.jsonl", "s76b") == report
        )
        for key, note in readings["records"].items():
            page = P["Page"]()
            page.feed((base / "s76tw" / f"{key}-1.raw").read_text(encoding="utf-8-sig"))
            page.close()
            text = " ".join(page.content[note["section"]])
            assert hashlib.sha256(text.encode()).hexdigest() == note["section_sha256"]


def test_pdf_with_trailing_html_is_quarantined(tmp_path):
    path = tmp_path / "mixed.raw"
    path.write_bytes(b"%PDF-1.4\n%%EOF\n<html>")
    assert R["check_complete"](path) == 7
    row = P["recovered_rows"]()["S01F-3"]
    result = P["lookup"](row["code"])
    assert not result["sources"]
    assert row["files"][0]["action"] == "quarantine_response"
    assert not row["files"][0]["capture"]["hits"]
