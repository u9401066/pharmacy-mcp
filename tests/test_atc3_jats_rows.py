"""Table review must preserve differing values and reject uncertain alignment."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_jats_rows.py"))
DATA = M["DATA"]


def read(suffix):
    return json.loads((DATA / f"s51-{suffix}.json").read_bytes())


def test_disputed_sd_and_p_comparator_are_not_silently_merged():
    tables = read("tables")
    assert not tables["credit"] and not tables["clinical_transfer"]
    urine = tables["urine"]
    assert urine["disputed_fields"] == ["sd", "p"]
    assert urine["versions"] == {
        "abstract": {"sd": "38.1", "p": "=0.001"},
        "results": {"sd": "38.1", "p": "<0.001"},
        "table": {"sd": "27.4", "p": "<0.001"},
    }
    assert urine["xml_sha256"] == read("access")["studies"]["34480075"]["xml_sha256"]
    auc = tables["auc"]["rows"]
    assert auc["Mean"]["B48"] == "0.6406" and auc["Mean"]["B48 + S"] == "53.28"
    assert set(auc["Number of values"].values()) == {"15"}
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["audit"](Path(cache)) == tables


def test_table_requires_unique_identity_heading_columns_and_row():
    row = "<tr><td>Value</td><td>2</td></tr>"
    wrap = f"<table-wrap><label>Table 2</label><table><thead><tr><th>Index</th><th>Arm</th></tr></thead><tbody>{row}</tbody></table></table-wrap>"
    xml = f"""<article><front><article-meta><article-id pub-id-type="pmid">123</article-id><article-id pub-id-type="pmcid">PMC1</article-id></article-meta></front><body>{wrap}</body></article>"""

    def grab(s):
        return M["extract"](
            s.encode(), "123", "PMC1", "Table 2", ["Index", "Arm"], ["Value"]
        )

    assert grab(xml) == {"Value": {"Arm": "2"}}
    for old, new in [
        ("123", "456"),
        ("PMC1", "PMC2"),
        (wrap, wrap * 2),
        (row, row * 2),
        ("Arm", "Index"),
        ("Value", "Other"),
        ("<td>2", '<td colspan="2">2'),
    ]:
        with pytest.raises(ValueError):
            grab(xml.replace(old, new))


def test_s51_intake_and_access():
    ledger = read("access")
    assert len(ledger["studies"]) == 15
    assert "ACE" in ledger["studies"]["16109080"]["next_step"]
    assert read("status")["counts"] == {"searches": 48, "pmids": 772, "flagged": 0}
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        base = Path(cache)
        receipts = DATA / "s51-receipts.json"
        scanner = runpy.run_path(str(ROOT / "scripts/atc3_publication_status.py"))
        assert scanner["scan"](base, [receipts]) == read("status")
        script = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        assert script["replay_intake"](
            base / "hits", read("intake"), read("receipts")
        ) == {
            "ready": 48,
            "excluded": 4,
            "replaced": 0,
            "prior_pmids": 11,
            "zero_hits": 0,
        }
        notes = [
            {"pmid": pid, **{k: v[k] for k in ("basis", "next_step", "pmc") if k in v}}
            for pid, v in ledger["studies"].items()
        ]
        replay = script["study_access"](base / "review", receipts, "s51", notes)
        for report in (ledger, replay):
            for entry in report["studies"].values():
                entry.pop("observed")
                entry.pop("xml_observed", None)
        assert replay == ledger
