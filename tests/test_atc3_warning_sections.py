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


def test_t07_contraindication_precedes_missing_section_seven_information():
    read = S["PRODUCT"]["read"]
    plan = read(DATA / "t07-warning-plan.json")
    report = read(DATA / "t07-warnings.json")
    item = report["records"]["C01E-1"]
    assert item["additional_mentions"] == ["warfarin"]
    assert item["sections"]["4"]["mentions"] == ["warfarin"]
    assert (
        item["source"]["scope"] == "no_information"
        and not item["sections"]["7"]["mentions"]
    )
    assert not report["credit"] and not report["clinical_transfer"]
    if folder := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert S["screen"](Path(folder), plan, contraindications=True) == report
    html = '<input id="txtPdrNo" value="demo">' + "".join(
        f'<span class="title-name">{k} {title}</span><div class="toggle-inner"><p>目前尚無資訊。</p></div>'
        for k, title in S["HEADINGS"].items()
    )
    with pytest.raises(ValueError, match="section 4"):
        S["sections"](html.encode(), "demo", ["warfarin"], contraindications=True)


def test_t07_two_studies_are_one_new_partner_with_two_route_reviews():
    read = S["PRODUCT"]["read"]
    patch = read(DATA / "progress-114-t07b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 330, "at_least_3": 306}
    prior = read(DATA / "progress-114-t05b.json")
    assert set(patch["reached_three"]) == set(prior["reached_three"]) | {"C01E-1"}
    assert "C01E-1" not in prior["reached_three"]
    evidence = patch["evidence"]["UBIDECARENONE"]
    assert set(evidence["after"]["l-carnitine"]) == {"30157357", "41509099"}
    assert set(evidence["held"]) == {"warfarin", "fenofibrate"}
    review = read(DATA / "product-114-t07b-review.json")
    for seat in ("C01E-1", "A16A-1"):
        entries = review["route_screens"][seat]["studies"]
        assert entries["30157357"]["route"] == "oral"
        assert entries["41509099"]["route"] == "unknown"
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    preflight = DATA / "t07all-preflight.json"
    access = read(DATA / "t07-access.json")
    assert access["receipts_sha256"] == gate["sha"](DATA / "t07all-receipts.json")
    for tag in ("t07a", "t07b"):
        packet = read(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{tag}.json")
        for decision in packet["decisions"]:
            gate["check_selection"](read(preflight), decision)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        gate["replay"](cache, preflight)
        for pid, row in access["studies"].items():
            assert (
                gate["sha"](cache / "review" / f"t07-full-{pid}.json")
                == row["response_sha256"]
            )
        S["PRODUCT"]["extend_review"](review, cache / "pklabels", "t07b")
