"""Direct DOI evidence may add a partner once, never by alias or by counting an arm."""

import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_journal_delta.py"))
D = M["D"]


def test_partner_deduplication_and_conflicting_sources():
    rows = json.loads(M["BATCH"].read_bytes())
    add = M["additional"]
    cef = next(r for r in rows if r["status"] == "direct")
    partner = "cefmenoxime"
    drug = "serrapeptase"
    assert add({}, {}, rows + [cef], drug) == {partner: [cef["doi"]]}
    assert not add({partner: ["1"]}, {}, rows, drug)
    assert not add({}, {partner: ["2"]}, rows, drug)
    assert not add({}, {}, rows + [cef | {"status": "held"}], drug)
    assert not add({}, {}, [cef | {"design": "case_report"}], drug)
    assert not add({}, {}, rows, "serrapeptase phosphate")
    with pytest.raises(ValueError, match="dispute"):
        add({"ampicillin": ["3"]}, {}, rows, drug)
    with pytest.raises(ValueError, match="Table 5"):
        M["table_check"]([r | {"status": "direct"} for r in rows])


def test_replay_verified_cohort_with_journal_increment():
    report = M["report"](D / "progress-114-u84b.json")
    assert report == json.loads((D / "u89-delta.json").read_bytes())
    assert (report["prior"], report["combined"]) == (320, 321)
    assert list(report["changes"]) == ["B06A-2"]
    assert [len(v) for v in report["needs_partners"].values()] == [13, 13, 112]
    assert not report["clinical_transfer"]


def test_publisher_increment_does_not_replace_prior_or_release_disputed_pair():
    report = M["report"](D / "progress-114-u84b.json", publisher=True)
    assert report == json.loads((D / "u95-delta.json").read_bytes())
    assert (report["combined"], report["missing_to_target"]) == (321, 93)
    changes = report["changes"]
    assert changes["P01A-2"]["added"] == {
        "rifampin": ["10.2165/00044011-200121110-00006"]
    }
    assert changes["J04A-3"]["added"] == {
        "tinidazole": ["10.2165/00044011-200121110-00006"]
    }
    assert [len(v) for v in report["needs_partners"].values()] == [13, 14, 111]


def test_stanozolol_reaches_three_once():
    report = M["report"](D / "progress-114-u84b.json", deposit=True)
    assert report == json.loads((D / "u98-delta.json").read_bytes())
    assert (report["combined"], report["missing_to_target"]) == (322, 92)
    assert report["changes"]["A14A-1"]["added"] == {
        "phenformin": ["10.1111/j.1365-2141.1972.tb05701.x"]
    }
    assert [len(v) for v in report["needs_partners"].values()] == [12, 14, 111]
    row = json.loads(M["BATCH"].with_name("ddi_deposit_20270102.json").read_bytes())[0]
    assert not M["additional"]({"phenformin": ["4555715"]}, {}, [row], "stanozolol")
    assert not M["additional"]({}, {"phenformin": ["4555715"]}, [row], "stanozolol")
