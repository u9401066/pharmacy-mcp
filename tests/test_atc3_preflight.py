"""A repeat abstract may supply a reading lead, never a way past a notice."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
D = M["T"]["ROOT"]
read = M["read"]
PATH = D / "s70-preflight.json"


def test_seven_seats_are_accounted_for_without_closing_any():
    review = read(D / "s70-review.json")
    for name, digest in review["inputs"].items():
        assert M["sha"](D / name) == digest
    assert not review["credit"] and not review["clinical_transfer"]
    pending = read(D / "triage-114-s68b.json")["records"]
    seats = {s for r in pending.values() if r["needed"] == 1 for s in r["seats"]}
    assert len(seats) == 7
    assert seats == {r["seat"] for r in review["records"].values()}
    screen = read(PATH)
    assert screen["counts"]["historical_pages_read"] == 196
    assert screen["counts"]["pmids"] == 354
    for pid, row in review["records"].items():
        expected = screen["records"].get(pid)
        if pid == "7017122":
            expected = read(D / "s64-rechecks.json")["records"][pid]["source"]
        assert row["abstract_sha256"] == expected["abstract_sha256"]
        assert row["basis"] and row["next_step"]
    assert review["trial"]["registered"]["count"] == 188
    assert not review["trial"]["posted"] and review["trial"]["subgroup_effect"] is None


def test_quarantine_applies_to_notice_and_original():
    screen = read(PATH)
    original = screen["records"]["35845580"]
    assert original["title_matches"] == ["37387906"]
    assert "retracted" in original["holds"]
    assert "notice" in screen["records"]["37387906"]["holds"]
    assert M["title_key"]("Retracted: Blood glucose.") == "blood glucose"
    assert (
        M["title_key"]("Treatment withdrawal in diabetes")
        == "treatment withdrawal in diabetes"
    )
    for pid in ("35845580", "37387906", "20929990", "999999999"):
        with pytest.raises(ValueError, match="quarantined"):
            M["check_selection"](
                screen, {"searches": ["s70-as-notice"], "findings": [{"pmid": pid}]}
            )
    M["check_selection"](
        screen, {"searches": ["s70-as-fix"], "findings": [{"pmid": "20929990"}]}
    )


def test_screened_pack_and_captures(tmp_path):
    if not (base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")):
        pytest.skip("Optional archived PubMed and registry captures")
    cache = Path(base)
    report = M["replay"](cache, PATH)
    assert M["PUB"]["scan"](cache, [D / "s70-receipts.json"]) == read(
        D / "s70-status.json"
    )
    cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
    stats = cli["replay_intake"](
        cache / "hits", read(D / "s70-intake.json"), read(D / "s70-receipts.json")
    )
    assert (stats["ready"], stats["excluded"], stats["replaced"]) == (31, 4, 4)
    review = read(D / "s70-review.json")
    trial = review["trial"]
    path = cache / ("s70-" + trial["nct"] + ".raw")
    assert M["sha"](path) == trial["sha256"]
    protocol = read(path)["protocolSection"]
    assert protocol["identificationModule"]["nctId"] == trial["nct"]
    assert protocol["designModule"]["enrollmentInfo"] == trial["registered"]
    assert [
        a["label"] for a in protocol["armsInterventionsModule"]["armGroups"]
    ] == trial["arms"]
    assert "6 months" in protocol["eligibilityModule"]["eligibilityCriteria"]
    assert read(path)["hasResults"] is False
    files = [r["file"] for rows in review["access"].values() for r in rows]
    methods = runpy.run_path(str(ROOT / "scripts/atc3_methods.py"))
    assert methods["cached_responses"](cache / "review", files) == review["access"]
    cmd = tmp_path / "review.jsonl"
    cmd.write_text(
        json.dumps({"searches": ["s70-as-fix"], "findings": [{"pmid": "35845580"}]})
    )
    out = tmp_path / "20991231-test.json"
    with pytest.raises(ValueError, match="quarantined"):
        cli["pack"](cache / "hits", cmd, out, preflight=PATH)
    assert not out.exists()
    report["records"]["35845580"]["holds"] = []
    with pytest.raises(ValueError, match="quarantined"):
        M["check_selection"](report, read(cmd))
