"""Replay slot lower bounds and group reading tasks without counting co-mentions."""

import os
import runpy
from pathlib import Path

import pytest

scripts = Path(__file__).parents[1] / "scripts"
g = runpy.run_path(str(scripts / "atc3_partner_gap.py"))
delta = runpy.run_path(str(scripts / "atc3_term_delta.py"))
d = g["D"]
read = g["M"]["read"]


def test_slot_count_and_paper_count_have_different_units():
    record = {
        "seats": ["A", "B"],
        "needed": 3,
        "literal": {"x": ["1", "1"], "y": ["1"]},
    }
    data = {
        "same": record,
        "other": {"seats": ["C"], "needed": 1, "literal": {"z": ["1"]}},
    }
    work = g["workload"](data, 2)
    assert (
        work["minimum_zero_slots"] == 1 and work["minimum_slot_partner_additions"] == 4
    )
    assert work["zero_slots_literal_mentions"] == 2
    assert work["zero_slots_distinct_pmids"] == 1
    assert work["zero_slots_multiple_partners"] == {"1": {"same": ["x", "y"]}}
    assert g["workload"](data, 0)["minimum_slot_partner_additions"] == 0
    with pytest.raises(ValueError, match="Duplicate"):
        g["workload"]({**data, "bad": record}, 2)
    with pytest.raises(ValueError, match="Impossible"):
        g["workload"](data, 4)


def test_u18_replay_term_recovery_and_frozen_workload():
    files = [
        d / f"{name}.json"
        for name in (
            "progress-114-u17b",
            "sweep-114-u17b",
            "u17b-status",
            "u18-focus",
            "u18-variants",
        )
    ]
    gaps = d / "u18-gaps.json"
    report = g["report"](*files, with_workload=True)
    assert (
        report == read(gaps)
        and not report["credit"]
        and not report["clinical_transfer"]
    )
    w = report["workload"]
    assert w["slots_by_deficit"] == {"1": 11, "2": 11, "3": 119}
    assert (
        w["slots_needed"],
        w["minimum_zero_slots"],
        w["minimum_slot_partner_additions"],
    ) == (96, 74, 255)
    assert len(w["zero_slots_multiple_partners"]) == 165
    assert (w["zero_slots_literal_mentions"], w["zero_slots_distinct_pmids"]) == (
        851,
        524,
    )
    assert set(w["zero_slots_multiple_partners"]["1781807"]["THIAMPHENICOL"]) == {
        "cefadroxil",
        "doxycycline",
        "erythromycin",
    }
    terms = d / "u18-terms.json"
    changes = delta["report"](d / "t23-terms.json", terms)
    assert changes == read(d / "u18-term-delta.json")
    assert changes["counts"] == {
        "unchanged": 188,
        "removed": 0,
        "new_to_recovery": 58,
        "verify_changed_leads": 2,
    }
    assert delta["select_pages"](changes) == read(d / "u18-archive.json")
    path = d / "u18-preflight.json"
    gate = read(path)
    assert gate["inputs"]["u18-archive.json"] == g["M"]["sha"](d / "u18-archive.json")
    for pid, candidate in changes["records"].items():
        item = gate["records"][pid]
        assert not item["holds"] and set(item["current"]).intersection(
            candidate["searches"]
        )
        assert item["abstract_sha256"] == candidate["source"]["abstract_sha256"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        pre = runpy.run_path(str(scripts / "atc3_preflight.py"))
        assert pre["replay"](cache, path) == gate
        recover = runpy.run_path(str(scripts / "atc3_term_recovery.py"))["recover"]
        assert recover(*files, gaps, cache, [d / "s50index-receipts.json"]) == read(
            terms
        )


def test_priority_abstracts_remain_bound_to_the_archive_and_do_not_score():
    path = d / "u18-preflight.json"
    gate = read(path)
    notes = read(d / "u18-access.json")
    assert notes["preflight_sha256"] == g["M"]["sha"](path)
    assert not notes["credit"] and not notes["clinical_transfer"]
    assert notes["records"].keys() == {
        pid
        for pid in read(d / "u18-term-delta.json")["records"]
        if gate["records"][pid]["action"] == "inspect_control_and_endpoint"
    }
    for pid, note in notes["records"].items():
        source = gate["records"][pid]
        assert note["abstract_sha256"] == source["abstract_sha256"]
        assert note["pages"] == source["current"] and note["next_step"]
    for pid in ["6367750", "18308741"]:
        assert notes["records"][pid]["capture"]["state"] == "notice"
