"""Replay the Taiwan warning scan without making evidence from a word match."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
S = runpy.run_path(str(ROOT / "scripts/atc3_warning_sections.py"))
DATA = S["ROOT"]


def test_cross_section_mentions_are_not_claims():
    data = S["PRODUCT"]["read"](DATA / "s48-warnings.json")
    assert data["scope"] == "mentions_only"
    assert not data["clinical_transfer"] and not data["credit"]
    rows = data["records"]
    item = rows["L01X-1"]
    hits = ["didanosine", "stavudine"]
    assert item["additional_mentions"] == hits
    assert item["code"] == "BC23135100" and item["permit"] == "衛署藥輸字第023135號"
    for i in ("5", "8", "7", "11"):
        assert item["sections"][i]["mentions"] == (hits if i in ("5", "8") else [])
    assert rows["B02A-1"]["sections"]["7"]["mentions"] == ["thrombin"]
    assert not rows["B02A-1"]["additional_mentions"]
    assert rows["D06A-1"]["source"]["scope"] == "no_information"
    if folder := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        plan = json.loads((DATA / "s48-warning-plan.json").read_bytes())
        assert S["screen"](Path(folder), plan) == data


def test_ambiguous_or_missing_heading_and_wrong_permit_stop():
    fake = '<input id="txtPdrNo" value="demo">'
    parts = [
        f'<span class="title-name">{k} {title}</span><div class="toggle-inner"><p>prodidanosine didanosines</p></div>'
        for k, title in S["HEADINGS"].items()
    ]

    def read(html):
        return S["sections"](html.encode(), "demo", ["didanosine"])

    html = fake + "".join(parts)
    assert not any(r["mentions"] for r in read(html).values())
    for altered in [
        html.replace("demo", "wrong"),
        html + parts[0],
        fake + "".join(parts[1:]),
        html.replace("交互作用", "藥品名稱"),
    ]:
        with pytest.raises(ValueError):
            read(altered)


def test_s48_reviewed_sources_and_explicit_stops():
    ledger = json.loads((DATA / "s48-access.json").read_bytes())
    assert {"11316999", "15905731"} <= ledger["studies"].keys()
    assert len(ledger["studies"]) == 17
    assert "Pabrinex" in ledger["studies"]["35484175"]["next_step"]
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        m = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        receipts = DATA / "s48-receipts.json"
        assert m["replay_intake"](
            Path(base) / "hits",
            json.loads((DATA / "s48-intake.json").read_bytes()),
            json.loads(receipts.read_bytes()),
        ) == {
            "ready": 48,
            "excluded": 0,
            "replaced": 0,
            "zero_hits": 1,
            "prior_pmids": 6,
        }
        notes = [
            {"pmid": p, "basis": v["basis"], "next_step": v["next_step"]}
            for p, v in ledger["studies"].items()
        ]
        replay = m["study_access"](Path(base) / "review", receipts, "s48", notes)
        for report in (replay, ledger):
            for row in report["studies"].values():
                row.pop("observed")
        assert replay == ledger
