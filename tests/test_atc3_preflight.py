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


def test_reuse_rejects_unknown_duplicate_or_previously_held_sources(tmp_path):
    sweep = D / "sweep-114-s70b.json"
    status = D / "s70b-status.json"
    pick = tmp_path / "selection.json"
    for ids in ([], ["unused-id"], ["s55-ivr-1"] * 2, "s55-ivr-1"):
        pick.write_text(json.dumps({"reuse_searches": ids}))
        with pytest.raises(ValueError, match="selection|archived|repeated"):
            M["collect"](tmp_path, sweep, status, pick)
    # A hand-edited receipt is not an archived-search selector.
    pick.write_text(json.dumps({"x": {"id": "s55-ivr-1", "pmids": []}}))
    with pytest.raises(ValueError, match="Previously used"):
        M["collect"](tmp_path, sweep, status, pick)
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        pick.write_text(json.dumps({"reuse_searches": ["s70-as-fix", "s70-as-notice"]}))
        gate = M["collect"](Path(base), sweep, status, pick)
        for pid in ("35845580", "37387906"):
            assert "prior_alert" in gate["records"][pid]["holds"]
            assert gate["records"][pid]["abstract_sha256"] is None


def test_s73_replay_does_not_transfer_group_values_or_assign_a_trial_product():
    gate = read(D / "s73-preflight.json")
    review = read(D / "s73-ivabradine.json")
    for file, digest in {**gate["inputs"], **review["inputs"]}.items():
        assert M["sha"](D / file) == digest
    assert gate["counts"] == {
        "new_searches": 0,
        "reused_searches": 5,
        "historical_searches": 2802,
        "historical_pages_read": 25,
        "pmids": 79,
        "repeated": 79,
    }
    assert (
        review["status"] == "unresolved"
        and not review["credit"]
        and not review["clinical_transfer"]
    )
    assert review["sources"]["toc"]["http"] == 404
    pairs = {r["partner"]: r for r in review["comparisons"]}
    assert pairs["josamycin"]["us_parent_auc_inf_ratio"] is None
    assert pairs["ketoconazole"]["us_parent_auc_inf_ratio"] == 7.7
    assert pairs["diltiazem"]["us_parent_cmax_ratio"] == 2.5
    assert review["ema_group_ranges"]["moderate"]["parent_cmax"] == [1.9, 2.4]
    for pid, item in review["publication_links"].items():
        assert item["abstract_sha256"] == gate["records"][pid]["abstract_sha256"]
        assert item["extended_access"]["state"] in {"notice", "unavailable"}
    if not (base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")):
        return
    cache = Path(base)
    assert M["replay"](cache, D / "s73-preflight.json") == gate
    for src in review["sources"].values():
        path = cache / src["file"]
        assert M["sha"](path) == src["sha256"]
        if (
            src["file"].endswith(".raw")
            and src["http"] == 200
            and src["locator"].startswith("PDF")
        ):
            assert path.read_bytes().startswith(b"%PDF")
    methods = runpy.run_path(str(ROOT / "scripts/atc3_methods.py"))
    saved = {k: [v["extended_access"]] for k, v in review["publication_links"].items()}
    assert (
        methods["cached_responses"](
            cache / "review", [r[0]["file"] for r in saved.values()]
        )
        == saved
    )
