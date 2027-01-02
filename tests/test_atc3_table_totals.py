"""Printed totals and sums have different provenance. Neither replaces the other."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_table_totals.py"))
R = runpy.run_path(str(ROOT / "scripts/atc3_index_recovery.py"))
read = R["read"]


def test_rounding_is_a_bound_not_a_correction():
    compare = M["compare"]
    assert compare([1, 1], 3)["state"] == "within_rounding_bound"
    assert compare([1, 1, 1], 5)["state"] == "within_rounding_bound"
    assert compare([1, 1], 4)["state"] == "unresolved"
    for bad in ([1], [1, True], [1, 2.5]):
        with pytest.raises(ValueError):
            compare(bad, 3)
    raw = read(D / "u59-table.json")
    for key, wrong in [
        ("unit", "mg/L"),
        ("measure", "median"),
        ("rows", raw["rows"] * 2),
    ]:
        with pytest.raises(ValueError):
            M["audit"](dict(raw, **{key: wrong}))


def test_preserve_table_three_and_record_failed_xml_retrieval():
    table = D / "u59-table.json"
    raw = read(table)
    result = M["report"](table)
    assert result == read(D / "u59-result.json")
    assert not result["credit"] and not result["clinical_transfer"]
    assert raw["subjects_in_study"] == 17 and raw["subjects_in_table"] == 9
    assert raw["salt"] == "unverified"
    assert raw["screen_sha256"] == R["sha"](D / "u12-review.json")
    assert raw["rows"][2]["total"] == 2583 and raw["rows"][2]["total_se"] == 307
    assert [r["state"] for r in result["rows"].values()] == [
        "matches",
        "matches",
        "unresolved",
    ]
    assert result["rows"]["combination"] == {
        "component_sum": 2602,
        "sum_minus_reported": 19,
        "rounding_bound": 1.5,
        "state": "unresolved",
    }
    assert len(raw["xml_checks"]) == 4 and not any(
        x["xml"]["body_text"] for x in raw["xml_checks"].values()
    )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        for page in raw["public_sources"]:
            assert R["sha"](c / page["file"]) == page["sha256"]
        for pid, entry in raw["xml_checks"].items():
            path = c / "review" / entry["xml"]["file"]
            assert R["xml_scope"](path, pid, entry["pmc"]) == entry["xml"]
        pdf = c / "u59-jciasset.raw"
        assert (
            pdf.read_bytes().startswith(b"%PDF-") and R["sha"](pdf) == raw["pdf_sha256"]
        )
        (article,) = [
            v
            for v in read(c / "hits/t11-neo.json")["items"]
            if v["pmid"] == raw["pmid"]
        ]
        work = read(c / "u59-jciwork.raw")["message"]
        assert raw["doi"].lower() == article["doi"].lower() == work["DOI"].lower()
        assert R["title_key"](article["title"]) == R["title_key"](work["title"][0])
        assert work["page"] == "1485-1493"
