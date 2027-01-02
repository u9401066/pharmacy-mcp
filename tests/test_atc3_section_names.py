"""A name disagreement prompts review. Only reviewed identity holds block intake."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
S = ROOT / "scripts"
M = runpy.run_path(str(S / "atc3_section_names.py"))
P = runpy.run_path(str(S / "atc3_preflight.py"))
read = M["read"]


def test_literal_names_and_section_boundaries():
    mapping = M["watchlist"]([["cetirizine", "levocetirizine"]])

    def compare(title, abstract):
        return M["compare"]({"title": title, "abstract": abstract}, mapping)

    assert not compare("Cetirizine versus levocetirizine", "Levocetirizine")
    assert not compare("Levocetirizine", "Levocetirizine")
    assert not compare("Cetirizine", None)
    assert not compare(
        "Cetirizine", "Methods: placebo. Results: both cetirizine and levocetirizine."
    )
    assert compare(
        "Cetirizine",
        "Cetirizine. <b>Method:</b>Levocetirizine. <b>Results:</b>Cetirizine.",
    ) == [{"title": "cetirizine", "section": "methods_1", "other": "levocetirizine"}]
    with pytest.raises(ValueError):
        M["watchlist"]([["a", "b"], ["b", "a"]])


def test_replay_name_hints_and_table_footnotes():
    result = read(D / "u68-names.json")
    assert result["counts"] == {
        "searches": 4120,
        "hits": 76966,
        "pmids": 46817,
        "pairs": 44,
        "flagged": 8,
    }
    assert not result["credit"] and not result["clinical_transfer"]
    review = read(D / "u68-review.json")
    assert result["records"].keys() == review["records"].keys()
    names = result["records"]["36926434"]["original"]["mentions"]
    assert names["title"] == names["body/sec[2]/p[5]"] == ["epinephrine"]
    assert (
        names["abstract"]
        == names["Table 1 foot"]
        == names["Table 2 foot"]
        == ["ephedrine"]
    )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["audit"](
                Path(folder),
                D / "sweep-114-u66b.json",
                D / "u66b-status.json",
                D / "u68-watch.json",
                D / "u68-xml.json",
            )
            == result
        )
        with pytest.raises(ValueError, match="Unbound original"):
            M["xml_names"](
                Path(folder) / "review/PMC10012019.xml",
                "29798120",
                "PMC10012019",
                {"ephedrine"},
            )


def test_only_reviewed_ambiguities_block_pack_even_without_preflight(tmp_path):
    cli = runpy.run_path(str(S / "ddi_update.py"))
    for pid in ["36926434", "29798120", "2021542"]:
        row = {"findings": [{"pmid": pid}]}
        with pytest.raises(ValueError, match="Unresolved intervention identity"):
            P["check_selection"]({}, row)
        review = tmp_path / "review.jsonl"
        review.write_text('{"findings":[{"pmid":"' + pid + '"}]}\n')
        output = tmp_path / "batch.json"
        with pytest.raises(ValueError, match="Unresolved intervention identity"):
            cli["pack"](tmp_path, review, output)
        assert not output.exists()
    for pid in ["10350343", "18412314", "2189595", "8208913", "8992677"]:
        P["check_name_holds"]({"findings": [{"pmid": pid}]})


def test_shared_scan_rejects_changed_ledger_before_visiting(tmp_path, monkeypatch):
    sweep = tmp_path / "sweep.json"
    status = tmp_path / "status.json"
    page = tmp_path / "page.json"
    page.write_text("{}")
    sweep.write_text('{"receipts":{"page.json":"changed"}}')
    status.write_text('{"sweep_sha256":"' + M["sha"](sweep) + '"}')
    monkeypatch.setitem(M["M"], "saved_scope_invalid", lambda *_: False)
    with pytest.raises(ValueError, match="Changed search ledger"):
        M["scan"](
            tmp_path, sweep, status, lambda *_: pytest.fail("read before verification")
        )
