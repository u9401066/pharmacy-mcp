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


def test_u38_grouped_table_rejects_changed_span_and_extra_sections():
    root = M["ET"].fromstring(
        '<article><body><table-wrap id="x"><table><tr><td colspan="2">A</td></tr></table></table-wrap></body></article>'
    )
    block = M["table_block"]
    assert block(root, "x", 0, [[(1, 2)]]) == [["A"]]
    with pytest.raises(ValueError, match="layout"):
        block(root, "x", 0, [[(1, 1)]])
    with pytest.raises(ValueError, match="sections"):
        block(root, "x", 0, [[(1, 2)]], sections=2, section=1)
    with pytest.raises(ValueError, match="block"):
        block(root, "x", 1, [[(1, 2)]])


def test_u38_followup_denominators_and_home_vs_office_columns():
    frozen = M["M"]["read"](DATA / "u38-tables.json")
    assert not frozen["clinical_transfer"] and not frozen["credit"]
    home = frozen["records"]["24906174"]
    assert home["scope"] == "Home BP (N = 854)"
    assert home["sbp"][-4:] == ["−11.2*", "−10.6*", "−9.6*", "−13.2*"]
    hf = frozen["records"]["28219917"]
    assert hf["prose_n"] == {"3": [9, 9, 12], "6": [7, 9, 11]}
    assert [g["headers"][2] for g in hf["groups"].values()] == [
        "Final (n=7)",
        "Final (n=5)",
        "Final (n=10)",
    ]
    warning = M["M"]["read"](DATA / "u38-warning.json")
    receipts = M["M"]["read"](DATA / "u38-receipts.json")
    assert warning["warnings"] and warning["returned"] == ["20203244"]
    assert set(receipts[warning["retry"]]["pmids"]) == {"20203244", "22289724"}
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        assert M["grouped_endpoints"](c) == frozen
        path = c / "hits" / (warning["original"] + ".json")
        assert M["M"]["sha"](path) == warning["sha256"]
        assert M["M"]["read"](path)["warnings"] == warning["warnings"]
        pre = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
        assert pre["replay"](c, DATA / "u38-preflight.json")["counts"]["pmids"] == 8
