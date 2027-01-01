"""Count missing distinct terms without promoting literature searches to evidence."""

import os
import runpy
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parents[1] / "scripts"
G = runpy.run_path(str(SCRIPTS / "atc3_partner_gap.py"))
V = G["V"]
F = V["F"]
D = G["D"]
read = G["M"]["read"]
sha = G["M"]["sha"]
PATCH = D / "progress-114-s62b.json"
SWEEP = D / "sweep-114-s62b.json"
STATUS = D / "s62b-status.json"
FOCUS = D / "s64-focus.json"
VARIANTS = D / "s64-variants.json"
GAPS = D / "s64-gaps.json"


def test_frozen_inputs_and_missing_terms():
    gaps = read(GAPS)
    assert G["report"](PATCH, SWEEP, STATUS, FOCUS, VARIANTS) == gaps
    assert gaps["threshold"] == 414 and gaps["remaining"] == 172
    assert len(gaps["records"]) == 170
    assert gaps["literal_only"]["slots_requiring_new_terms_for_target"] == 75
    assert gaps["including_unverified_names"] == {
        "slots_by_missing_terms": {"0": 69, "1": 5, "2": 10, "3": 88},
        "slots_requiring_new_terms_for_target": 58,
        "additional_slot_partner_terms_for_target": 154,
    }
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base)
        f = read(FOCUS)
        extras = [D / k for k in f["extra"]]
        assert (
            F["focus"](
                PATCH, SWEEP, STATUS, cache, [D / k for k in f["notes"]], None, extras
            )
            == f
        )
        assert V["report"](PATCH, SWEEP, STATUS, cache, extras) == read(VARIANTS)


def test_duplicate_directions_and_versions_cannot_supply_another_partner():
    name = "TRAZODONE HYDROCHLORIDE"
    seats = {k: {"name": name, "after": 1} for k in ("A", "B")}
    evidence = {name: {"after": ["prior"], "held": {"held": "conflict"}}}
    pairs = {
        name: [
            "prior",
            "held",
            "trazodone",
            "trazodone hcl",
            "trazodone hydrochloride",
            "caffeine",
            "one",
        ]
    }
    q = {
        "candidates": [{"pmid": i, "pairs": pairs} for i in ("1", "2")]
        + [{"pmid": "3", "pairs": {name: ["excluded"]}}]
    }
    variants = {
        "reports": {
            i: {"names": {name: {"partners": [term]}}}
            for i, term in [("3", "blocked"), ("4", "one"), ("5", "two")]
        }
    }
    records = G["plan"](evidence, seats, q, variants, {"3"})
    assert records[name]["literal"] == {"one": ["1", "2"]}
    assert records[name]["verify_name"] == {"one": ["4"], "two": ["5"]}
    assert G["gap"](records, 1, False)["additional_slot_partner_terms_for_target"] == 1
    assert G["gap"](records, 2, True)["additional_slot_partner_terms_for_target"] == 0
    with pytest.raises(ValueError, match="denominator"):
        G["gap"](records, 3, True)
    seats["A"]["after"] = 2
    with pytest.raises(ValueError, match="mismatch"):
        G["plan"](evidence, seats, q, variants, {"3"})


def test_one_short_rechecks_and_dose_discrepancy():
    notes = read(D / "s64-rechecks.json")
    assert notes["credit"] is False and notes["clinical_transfer"] is False
    assert sha(GAPS) == notes["gaps_sha256"]
    expected = {
        seat
        for r in read(GAPS)["records"].values()
        if r["needed"] == 1
        for seat in r["seats"]
    }
    records = notes["records"]
    assert len(records) == 18 and len(expected) == 8
    assert expected == {row["seat"] for row in records.values()}
    assert all(
        row["source"]["abstract_sha256"]
        and row["next_step"]
        and row["basis"]
        and row["searches"]
        for row in records.values()
    )
    queue = read(SWEEP)
    assert not set(records).intersection(
        set(queue["conflicts"]) | set(read(STATUS)["pending"])
    )
    assert records["25345953"]["reason"] == "active_comparator"
    assert records["8721280"]["reason"] == "formulation_unresolved"
    comp = notes["comparison"]
    assert comp["pmid"] == "8721280"
    assert comp["taiwan"]["s62_labels_sha256"] == sha(D / "s62-labels.json")
    assert (
        sorted(row["response"][:3] for row in comp["sources"].values())
        == ["200"] * 4 + ["503"] * 2
    )
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base)
        runpy.run_path(str(SCRIPTS / "atc3_reading_batch.py"))["bind"](
            records, queue["receipts"], cache
        )
        files = [row["file"] for rows in notes["access"].values() for row in rows]
        assert (
            runpy.run_path(str(SCRIPTS / "atc3_methods.py"))["cached_responses"](
                cache / "review", files
            )
            == notes["access"]
        )
        for k, row in comp["sources"].items():
            assert read(cache / (k + ".log")) == {
                a: v for a, v in row.items() if a != "notes"
            }
            assert sha(cache / (k + ".raw")) == row["sha256"]


@pytest.mark.parametrize(
    ("tag", "base_tag", "remaining", "papers", "literal"),
    [
        ("t16", "t15b", 152, 160, 55),
        ("t18", "t17b", 151, 181, 55),
        ("t20", "t19b", 150, 182, 55),
        ("t23", "t22b", 147, 190, 54),
    ],
)
def test_slot_shortfall_uses_distinct_terms_without_granting_evidence(
    tag, base_tag, remaining, papers, literal
):
    paths = [
        D / name
        for name in (
            f"progress-114-{base_tag}.json",
            f"sweep-114-{base_tag}.json",
            f"{base_tag}-status.json",
            f"{tag}-focus.json",
            f"{tag}-variants.json",
        )
    ]
    snapshot = D / f"{tag}-gaps.json"
    gaps = G["report"](*paths)
    assert gaps == read(snapshot)
    assert (gaps["threshold"], gaps["remaining"]) == (414, remaining)
    assert gaps["literal_only"]["slots_requiring_new_terms_for_target"] == literal
    scenario = gaps["including_unverified_names"]
    assert scenario["slots_requiring_new_terms_for_target"] == 36
    assert scenario["additional_slot_partner_terms_for_target"] == 81
    recovered = read(D / f"{tag}-terms.json")
    assert recovered["gaps_sha256"] == sha(snapshot)
    assert recovered["seats"] == scenario["slots_by_missing_terms"]["3"] == 63
    assert recovered["seats_with_leads"] == 23 and recovered["pmids"] == papers
    assert not recovered["credit"] and not recovered["clinical_transfer"]
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base)
        focus = read(paths[3])
        extras = [D / k for k in focus["extra"]]
        assert (
            F["focus"](*paths[:3], cache, [D / k for k in focus["notes"]], None, extras)
            == focus
        )
        assert V["report"](*paths[:3], cache, extras) == read(paths[4])
        terms = runpy.run_path(str(SCRIPTS / "atc3_term_recovery.py"))
        assert terms["recover"](*paths, snapshot, cache, extras) == recovered
