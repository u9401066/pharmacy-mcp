"""Retain printed percentages separately, including when denominator checks fail."""

import os
import runpy
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_cohort_rows.py"))


def test_preserve_printed_precision_and_do_not_silently_fix_an_arm():
    cell = M["check_cell"]
    assert cell("1 (12.50%)", 8)["crude_pct"] == "12.50"
    assert cell("11 (14.3%)", 80) == {
        "count": 11,
        "header_n": 80,
        "printed_pct": "14.3",
        "crude_pct": "13.8",
        "matches_header": False,
    }
    for text, n in [
        ("71 (100%)", 70),
        ("70 (101%)", 70),
        ("3 (4%)", 0),
        ("—", 4),
        ("1 (50%)", True),
    ]:
        with pytest.raises(ValueError):
            cell(text, n)


def test_misaligned_arms_and_missing_cells_stop_before_arithmetic():
    xml = """<table><thead><tr><th rowspan="2">Outcome</th><th colspan="3">All</th></tr>
    <tr><th>A (n = 10)</th><th>B (n = 10)</th><th>p-value</th></tr></thead>
    <tbody><tr><td>AE</td><td>4 (40%)</td><td>5 (50%)</td><td>0.2</td></tr></tbody></table>"""

    def extract(raw):
        return M["grouped_counts"](ET.fromstring(raw), ["All"], ["A", "B"], ["AE"])

    assert extract(xml)["AE"]["All"]["A"]["matches_header"]
    for bad in [
        xml.replace("A (n", "B (n"),
        xml.replace("All", "Matched"),
        xml.replace('colspan="3"', 'colspan="2"'),
        xml.replace("<td>0.2</td>", ""),
        xml.replace(">AE<", ">AE events<"),
    ]:
        with pytest.raises(ValueError):
            extract(bad)


def test_t81_matched_cohort_distinguishes_affected_children_from_event_totals():
    result = M["read"](D / "t81-sources.json")
    assert not result["credit"] and not result["clinical_transfer"]
    assert set(result["records"]) == {"29188591", "41219692"}
    item = result["records"]["41219692"]
    assert len(item["review_cells"]) == 8
    assert {row[0] for row in item["review_cells"]} == {
        "Recurrence rate‡",
        "Any adverse event§",
    }
    ae = item["table_5_header_check"]["Any adverse event§"]["Matched cohort"]
    assert ae["Monotherapy"]["count"] == 4
    assert ae["Combination"]["count"] == 9
    assert item["table_6_events"]["Combination (n = 70)"] == "18"
    assert "Table 6[16]" in item["text_sha256"]
    gate = D / "t80-preflight.json"
    notes = D / "t81-notes.json"
    assert result["preflight_sha256"] == M["sha"](gate)
    assert result["notes_sha256"] == M["sha"](notes)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["review"](Path(folder), gate, notes) == result
