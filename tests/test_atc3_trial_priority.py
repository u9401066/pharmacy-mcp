"""Keep trial metadata, reading decisions and source identity distinct."""

import os
import runpy
from pathlib import Path

import pytest

S = Path(__file__).resolve().parents[1] / "scripts"
D = S.parent / "docs/architecture/atc3"
M = runpy.run_path(str(S / "atc3_trial_priority.py"))
roles = runpy.run_path(str(S / "atc3_partner_roles.py"))
read = M["read"]


@pytest.mark.parametrize(
    "tag,title,abstract,priority",
    [
        ("protocol", "Crossover", "with and without treatment", "check_protocol"),
        ("veterinary", "Comparative study", "Clearance", "check_species"),
        (
            "check_population_and_arms",
            "Treatment in cats",
            "either alone",
            "check_species",
        ),
        (
            "check_population_and_arms",
            "AUC",
            "calcium modulator",
            "check_non_drug_role",
        ),
        (
            "check_population_and_arms",
            "Trial",
            "Three-arm comparison of drugs",
            "compare_arms",
        ),
    ],
)
def test_trial_cues_do_not_assign_exposures(tag, title, abstract, priority):
    item = {"title": title, "abstract": abstract}
    result = M["classify"](item, tag)
    assert result["priority"] == priority
    for field, start, end in result["cues"].values():
        assert item[field][start:end]


def test_trial_metadata_cannot_reopen_a_held_or_modified_abstract():
    trials = {"pages": {"p": ["42"]}, "groups": {"protocol": ["42"]}}
    row = {"action": "hold", "holds": ["retracted"], "abstract_sha256": "changed"}
    queue = {"records": {"42": row}}
    items = {"42": {"abstract": "with or without"}}
    assert M["partition"](items, trials, queue)["groups"] == {"hold": ["42"]}
    row["action"] = "read_abstract"
    for holds in (["retracted"], []):
        row["holds"] = holds
        with pytest.raises(ValueError, match="Unverified"):
            M["partition"](items, trials, queue)
    with pytest.raises(ValueError, match="Different trial"):
        M["partition"]({}, trials, queue)


def test_t75_partition_and_review_match_exact_studies():
    priority = D / "t75-priority.json"
    queue = read(priority)
    arms = read(D / "t75-arms.json")
    review = read(D / "t75-roles.json")
    assert not any(v["credit"] or v["clinical_transfer"] for v in (queue, arms, review))
    groups = queue["groups"]
    all_ids = [pid for ids in groups.values() for pid in ids]
    assert len(all_ids) == len(set(all_ids)) == 302
    assert groups["hold"] == ["34545997"]
    assert "24773179" in groups["check_species"]
    assert "19395457" in groups["check_non_drug_role"]
    assert review["records"]["19395457"]["role"] == "fusion_protein"
    assert arms["queue_sha256"] == M["sha"](priority)
    assignments = roles["assign"](set(groups["compare_arms"]), arms["groups"])
    assert assignments["36163020"] == "symptom_status" and len(assignments) == 9
    gate = read(D / "t73-preflight.json")
    assert arms["records"] == {
        pid: {"role": role, "abstract_sha256": gate["records"][pid]["abstract_sha256"]}
        for pid, role in assignments.items()
    }
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        sweep = D / "sweep-114-t71b.json"
        assert (
            M["report"](
                cache,
                sweep,
                D / "t71b-status.json",
                D / "t73-receipts.json",
                D / "t73-methods.json",
                "t73-trial",
                D / "t74-notes.json",
            )
            == queue
        )
        assert (
            roles["report"](
                cache, sweep, D / "sweep-114-t74b.json", D / "t74b-status.json", review
            )
            == review
        )


def test_t75_exposure_cues_distinguish_classifier_response_and_drug():
    priority = D / "t75-priority.json"
    ids = read(priority)["groups"]["check_exposure"]
    review = read(D / "t75-exposure.json")
    assert review["queue_sha256"] == M["sha"](priority)
    assert not review["credit"] and not review["clinical_transfer"]
    assigned = roles["assign"](set(ids), review["groups"])
    assert len(assigned) == 15
    assert assigned["40111362"] == "classifier_auc"
    assert assigned["41039299"] == "response_auc"
    assert assigned["22251436"] == "direct_pk"
    gate = read(D / "t73-preflight.json")
    assert review["records"] == {
        pid: {"role": role, "abstract_sha256": gate["records"][pid]["abstract_sha256"]}
        for pid, role in assigned.items()
    }


def test_t75_five_reopened_sources_match_arms_without_double_counting():
    notes = read(D / "t75-notes.json")
    sources = read(D / "t75-sources.json")
    old = read(D / "t74-notes.json")
    assert not old.keys() & notes.keys()
    assert len(notes) == 5 and notes.keys() == sources["records"].keys()
    assert "P=0.004" in notes["19549737"]["limit"]
    assert "低鹽組段另列 P=0.02" in notes["19549737"]["basis"]
    assert "Table 3[14]" in sources["records"]["19549737"]["text_sha256"]
    assert "BCRP" in notes["31621054"]["limit"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        checked = read(D / "t73-checked.json")
        assert M["M"]["trace_sources"](c, checked, notes) == sources
        pages = M["M"]["reading_pages"](
            c,
            read(D / "t73-methods.json"),
            checked,
            read(D / "t73-preflight.json"),
            old | notes,
            {},
        )
        assert pages["counts"] == {
            "fulltext_review": 14,
            "hold": 1,
            "read_abstract": 287,
        }


def test_repeated_review_cannot_overwrite_a_prior_decision():
    old = D / "t74-notes.json"
    with pytest.raises(ValueError, match="overlapping"):
        M["merge_reviews"]((old, old))
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        result = M["report"](
            Path(folder),
            D / "sweep-114-t71b.json",
            D / "t71b-status.json",
            D / "t73-receipts.json",
            D / "t73-methods.json",
            "t73-trial",
            old,
            additional_notes=[D / "t75-notes.json"],
        )
        assert result["counts"]["fulltext_review"] == 14
        assert result["counts"]["hold"] == 1
        assert result["counts"]["compare_arms"] == 6
        assert result["counts"]["check_exposure"] == 13
        assert "22251436" not in result["first_mentions"]
