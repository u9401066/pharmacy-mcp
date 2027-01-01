import os
import runpy
from pathlib import Path

import pytest

S = Path(__file__).resolve().parents[1] / "scripts"
A = runpy.run_path(str(S / "atc3_control_arms.py"))
M = A["M"]
D = M["ROOT"]
read = M["read"]
sha = M["sha"]


def test_arm_index_is_uncredited_and_reproducible():
    report = read(D / "s83-arms.json")
    assert (
        report["scope"] == "arm_reading_only"
        and report["credit"] is False
        and report["clinical_transfer"] is False
    )
    assert report["counts"] == {
        "papers": 192,
        "names": 49,
        "by_context": {"already_curated": 3, "new_context": 150, "prior_lead": 45},
    }
    assert report["papers"]["39972371"]["names"]["ESTAZOLAM"]["existing_leads"] == []
    assert report["papers"]["31801388"]["names"]["PREDNISOLONE ACETATE"]["needed"] == 3
    for filename, digest in report["inputs"].items():
        assert sha(D / filename) == digest
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            A["report"](
                D / "progress-114-s82b.json",
                D / "sweep-114-s82b.json",
                D / "s82b-status.json",
                Path(folder),
                [D / "s50index-receipts.json"],
            )
            == report
        )


@pytest.mark.parametrize(
    "change",
    ["version", "type", "salt", "empty", "no_joint", "no_control", "complete", "prior"],
)
def test_cues_cannot_resolve_identity_or_promote_a_pair(change):
    name = "ESCITALOPRAM (AS OXALATE)"
    text = "Randomized trial comparing escitalopram oxalate alone or combined with another treatment."
    article = {"abstract": text, "publication_types": ["Journal Article"]}
    evidence = {name: {"after": {}, "held": {}}}
    omit = set()
    prior = {}
    if change == "version":
        omit.add("1")
    if change == "type":
        article["publication_types"] = ["Case Reports", "Randomized Controlled Trial"]
    if change == "salt":
        article["abstract"] = text.replace(" oxalate", "")
    if change == "empty":
        article["abstract"] = ""
    if change == "no_joint":
        article["abstract"] = text.replace("combined", "compared")
    if change == "no_control":
        article["abstract"] = text.replace("alone", "")
    if change == "complete":
        evidence[name]["after"] = {"a": [], "b": [], "c": []}
    if change == "prior":
        prior["1", name] = {"another": "read_title_pair"}
    rows = A["select"](
        evidence,
        {name: ["N06A-2"]},
        {"1": article},
        {"1": {"hash": ["page"]}},
        omit,
        prior,
        {},
    )
    if change == "prior":
        assert rows["1"]["names"][name]["existing_leads"] == ["another"]
    else:
        assert not rows


def test_nine_targets_and_captures():
    result = read(D / "s83-nine.json")
    assert result["credit"] is False and result["clinical_transfer"] is False
    for filename, digest in result["inputs"].items():
        assert sha(D / filename) == digest
    before = read(D / "triage-114-s80b.json")["records"]
    after = read(D / "triage-114-s82b.json")["records"]
    assert set(result["records"]) == {n for n, r in before.items() if r["needed"] == 2}
    arms = read(D / "s83-arms.json")["papers"]
    source = read(D / "s82-preflight.json")["records"]
    recovered = read(D / "s83-artifacts.json")
    captures = {}
    for name, row in result["records"].items():
        assert row["seats"] == before[name]["seats"] and row["before"] == 2
        assert row["after"] == after.get(name, {}).get("needed", 0)
        assert row["basis"] and row["next_step"]
        for pid, record in row["papers"].items():
            assert record["searches"] == source[pid]["current"]
            assert (
                record["abstract_sha256"] == source[pid]["abstract_sha256"]
                and not source[pid]["holds"]
            )
            assert record["arm_candidate"] == (pid in arms)
            assert record["artifact_recovered"] == (pid in recovered["papers"])
            if record["captures"]:
                captures[pid] = record["captures"]
    held = result["exception"]
    captures[held["pmid"]] = held["captures"]
    assert held["abstract_sha256"] == source[held["pmid"]]["abstract_sha256"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder) / "review"
        methods = runpy.run_path(str(S / "atc3_methods.py"))
        assert (
            methods["cached_responses"](
                cache, [r["file"] for rows in captures.values() for r in rows]
            )
            == captures
        )
        a = runpy.run_path(str(S / "atc3_artifacts.py"))
        plan = a["capture_plan"](
            cache, [f for r in recovered["papers"].values() for f in r["previews"]]
        )
        a["replay"](a["index"](cache, D / "sweep-114-s82b.json", plan), recovered)


def test_arm_delta_reopens_changed_context_without_inventing_treatment_pairs():
    from copy import deepcopy

    rows = read(D / "s87-arms.json")["papers"]
    pid = "9040452"
    current = {pid: rows[pid]}
    prior = deepcopy(current)
    item = prior[pid]["names"]["RESERPINE"]
    item["needed"] = 1
    prior[pid]["searches"] = ["another"]
    assert not A["arm_delta"](prior, current, {})["changed"]
    item["existing_leads"] = []
    articles = {pid: {"abstract": "Combination compared with its single components."}}
    assert A["arm_delta"](prior, current, articles)["changed"][pid] == {
        "names": ["RESERPINE"],
        "action": "check_components",
        "verify_comparator": True,
    }
    articles[pid]["abstract"] += " No observed CATS outcomes were analyzed."
    assert A["arm_delta"](prior, current, articles)["counts"] == {"check_simulation": 1}
    assert A["arm_delta"](current, {}, {})["removed"] == [pid]


def test_s87_simulation_and_comparator_cues_replay():
    record = read(D / "s87-arms.json")
    assert record["credit"] is False and record["clinical_transfer"] is False
    assert record["counts"]["papers"] == 282
    delta = record["delta"]
    assert delta["counts"] == {
        "check_components": 8,
        "check_simulation": 1,
        "inspect_arms": 88,
    }
    assert delta["changed"]["42534727"]["action"] == "check_simulation"
    assert delta["changed"]["9040452"]["verify_comparator"]
    for filename, digest in record["inputs"].items():
        assert sha(D / filename) == digest
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            A["report"](
                D / "progress-114-s86b.json",
                D / "sweep-114-s86b.json",
                D / "s86b-status.json",
                Path(folder),
                [D / "s50index-receipts.json"],
                D / "s83-arms.json",
            )
            == record
        )


def test_listed_treatments_require_trial_context_and_reopen_a_changed_cue():
    name = "AZELAIC ACID"
    body = "Agents including azelaic acid were assigned to one of these treatments: A, B, and combination of them."
    articles = {"1": {"abstract": body}}
    args = (
        {name: {"after": {}}},
        {name: ["D10A-3"]},
        articles,
        {"1": {"hash": ["page"]}},
        set(),
        {},
        {},
    )
    assert not A["select"](*args, listed=True)
    articles["1"]["publication_types"] = ["Randomized Controlled Trial"]
    assert not A["select"](*args)
    current = A["select"](*args, listed=True)
    assert current["1"]["cues"] == ["listed_combination"]
    prior = {"1": {**current["1"], "cues": ["multiple_arms"]}}
    assert A["arm_delta"](prior, current, articles)["counts"] == {"check_components": 1}
    args[4].add("1")
    assert not A["select"](*args, listed=True)


def test_s97_listed_combination_reading_delta():
    record = read(D / "s97-arms.json")
    assert record["credit"] is False and record["clinical_transfer"] is False
    assert record["listed_combinations"] is True
    assert record["counts"]["papers"] == 449
    assert record["delta"]["counts"] == {"check_components": 21, "inspect_arms": 217}
    assert record["delta"]["changed"]["3899033"]["action"] == "check_components"
    assert record["papers"]["24074291"]["cues"] == ["listed_combination"]
    for filename, digest in record["inputs"].items():
        assert sha(D / filename) == digest
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            A["report"](
                D / "progress-114-s96b.json",
                D / "sweep-114-s96b.json",
                D / "s96b-status.json",
                Path(folder),
                [D / "s50index-receipts.json"],
                D / "s87-arms.json",
                listed=True,
            )
            == record
        )
