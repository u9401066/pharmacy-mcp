"""The priority list must never create coverage or discard a low-priority lead."""

import json
import os
import runpy
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(REPO / "scripts/atc3_reading_focus.py"))
DATA = M["ROOT"]


def read(name):
    return json.loads((DATA / name).read_bytes())


def test_shortfall_is_per_direction_and_keeps_names_without_leads():
    evidence = {
        n: {"after": {k: [] for k in partners}}
        for n, partners in (("a", "xy"), ("b", "z"), ("c", "xy"))
    }
    seats = {n: [n + "1"] for n in evidence}
    candidates = [
        {
            "pmid": "1",
            "pairs": {"a": {"b": "read"}, "b": {"a": "read"}},
            "searches": ["r"],
        }
    ]
    result = M["plan"](
        evidence, seats, candidates, {"1": {"abstract": "unrelated"}}, {}, {}, 1
    )
    assert result["counts"] == {
        "reports": 1,
        "names": 2,
        "directions": 1,
        "by_action": {"other": 1},
    }
    assert result["reports"]["1"]["focus"] == ["a"]
    assert result["names"]["c"]["pmids"] == []
    with pytest.raises(ValueError):
        M["plan"](evidence, seats, candidates * 2, {"1": {}}, {}, {}, 1)


def test_publication_or_missing_abstract_overrides_word_matches():
    item = {"title": "PK study", "abstract": "Clearance with and without drug"}
    action = M["action"]
    assert action(item, False, []) == "control_and_exposure"
    assert (
        action({"abstract": "Prazosin was the internal standard"}, False, [])
        == "check_assay_role"
    )
    assert action(item, False, ["review"]) == "check_existing_note"
    assert action(item, True, ["review"]) == "publication_hold"
    assert (
        action({"publication_types": ["Retracted Publication"]}, False, [])
        == "publication_hold"
    )
    assert (
        action({"title": "with and without drug"}, False, ["review"])
        == "retrieve_abstract"
    )


def test_s53_focus_and_stops_are_bound_to_archived_versions():
    saved = read("s53-focus.json")
    assert not saved["credit"] and not saved["clinical_transfer"]
    assert saved["gap"] == {
        "seats": 459,
        "covered": 278,
        "threshold": 414,
        "still_needed": 136,
        "by_shortfall": {
            "1": {"slots": 8, "no_candidate": 1},
            "2": {"slots": 10, "no_candidate": 2},
            "3": {"slots": 163, "no_candidate": 113},
        },
        "no_candidate": 116,
        "minimum_new_seat_leads": 71,
    }
    assert saved["unique_pmids"] == 861 and len(saved["shared_pmids"]) == 17
    first, second, third = (saved["groups"][str(i)] for i in (1, 2, 3))
    assert [len(g["names"]) for g in (first, second, third)] == [8, 10, 161]
    assert [g["counts"]["directions"] for g in (first, second, third)] == [
        555,
        167,
        787,
    ]
    assert third["reports"]["15322325"]["action"] == "publication_hold"
    assert (
        len(set(first["reports"]) | set(second["reports"]) | set(third["reports"]))
        == 861
    )
    assert first["counts"] == {
        "names": 8,
        "directions": 555,
        "reports": 321,
        "by_action": {
            "check_existing_note": 9,
            "retrieve_abstract": 5,
            "control": 4,
            "control_and_exposure": 8,
            "check_assay_role": 2,
            "exposure": 137,
            "other": 156,
        },
    }
    assert not first["names"]["NEOMYCIN (SULFATE)"]["pmids"]
    for pid in ("15899371", "24291719"):
        assert first["reports"][pid]["action"] == "check_assay_role"
    assert sum(first["counts"]["by_action"].values()) == len(first["reports"])
    linked = read("s53-reading-access.json")
    batch = read("s53-reading-review.json")
    assert batch["counts"] == {"pairs": 61, "reports": 41, "missing_abstract": 5}
    assert (
        len(linked["studies"]) == 8
        and linked["studies"]["29159123"]["pmc"] == "PMC5680437"
    )
    for pid, r in batch["records"].items():
        if not r["source"]["abstract_sha256"]:
            assert linked["studies"][pid]["access"] in {"notice", "unavailable"}
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        sweep = DATA / "sweep-114-s53b.json"
        assert (
            M["focus"](
                DATA / "progress-114-s53b.json",
                sweep,
                DATA / "s53b-status.json",
                cache,
                [DATA / n for n in saved["notes"]],
                None,
                [DATA / n for n in saved["extra"]],
            )
            == saved
        )
        helpers = runpy.run_path(str(REPO / "scripts/atc3_reading_batch.py"))
        assert (
            helpers["batch"](
                DATA / "sweep-114-s52b.json",
                sweep,
                DATA / "reading-changes-s53b.json",
                cache,
                batch["records"],
            )
            == batch
        )
        notes = [
            {"pmid": pid, **{k: r[k] for k in ("basis", "next_step", "pmc") if k in r}}
            for pid, r in linked["studies"].items()
        ]
        tool = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        replay = tool["study_access"](
            cache / "review", DATA / "s53-receipts.json", "s53", notes
        )
        for ledger in (replay, linked):
            for row in ledger["studies"].values():
                row.pop("observed")
                row.pop("xml_observed", None)
        assert replay == linked


def test_s93_candidate_ceiling_counts_slots_not_reports():
    saved = read("s93-focus.json")
    assert not saved["credit"] and not saved["clinical_transfer"]
    assert saved["gap"] == {
        "seats": 459,
        "covered": 300,
        "threshold": 414,
        "still_needed": 114,
        "by_shortfall": {
            "1": {"slots": 12, "no_candidate": 2},
            "2": {"slots": 10, "no_candidate": 1},
            "3": {"slots": 137, "no_candidate": 85},
        },
        "no_candidate": 88,
        "minimum_new_seat_leads": 43,
    }
    groups = list(saved["groups"].values())
    assert (
        len(set().union(*(g["reports"] for g in groups)))
        == saved["unique_pmids"]
        == 782
    )
    empty = {
        s
        for g in groups
        for n in g["names"].values()
        if not n["pmids"]
        for s in n["seats"]
    }
    assert len(empty) == 88 and 414 - (459 - len(empty)) == 43
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["focus"](
                DATA / "progress-114-s92b.json",
                DATA / "sweep-114-s92b.json",
                DATA / "s92b-status.json",
                Path(folder),
                [],
                None,
                [DATA / "s50index-receipts.json"],
            )
            == saved
        )
