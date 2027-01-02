"""An infusion marker is a reading aid, never evidence of joint treatment."""

import hashlib
import os
import runpy
from pathlib import Path

import pytest

S = Path(__file__).resolve().parents[1] / "scripts"
D = S.parent / "docs/architecture/atc3"
M = runpy.run_path(str(S / "atc3_challenges.py"))
read = M["read"]


def test_offsets_preserve_unicode_and_never_promote_a_quarantined_result():
    text = "Eight women received 0.5 µg by infusion.  Glucose uptake decreased."
    article = {"abstract": text}
    row = {
        "current": ["test"],
        "abstract_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "holds": [],
        "action": "read_other",
    }
    gate = {
        "scope": "preflight_only",
        "credit": False,
        "clinical_transfer": False,
        "through": "sample",
        "records": {"1": row, "2": {**row, "holds": ["version_conflict"]}},
    }
    articles = dict.fromkeys(gate["records"], article)
    result = M["select"](articles, gate)
    assert result["counts"] == {"held": 1, "read": 1}
    assert list(result["records"]) == ["1"]
    lead = result["records"]["1"]
    assert [text[a:b] for a, b in lead["challenge"] + lead["response"]] == [
        "infusion",
        "Glucose uptake decreased.",
    ]
    assert not result["credit"] and not result["clinical_transfer"]
    assert M["locate"]({**article, "publication_types": ["Case Reports"]}) is None
    assert M["locate"]({"abstract": "In patients insulin levels increased."}) is None
    article["abstract"] += "!"
    with pytest.raises(ValueError, match="Changed abstract"):
        M["select"](articles, gate)


def test_t59_review_and_methods_can_be_replayed_from_receipts():
    path = D / "t59-preflight.json"
    gate = read(path)
    review = read(D / "t59-challenges.json")
    source = D / "sweep-114-t55b.json"
    methods = read(D / "t57-methods.json")
    assert methods["sweep_sha256"] == M["sha"](source)
    assert len(methods["records"]) == 304
    assert review["preflight_sha256"] == M["sha"](path)
    assert all(M["sha"](D / k) == v for k, v in gate["inputs"].items())
    assert gate["current_sha256"] == read(D / "t59-intake.json")["ready"]
    assert review["counts"] == {
        "read": 113,
        "missing_abstract": 40,
        "outside_filter": 474,
    }
    assert sum(review["counts"].values()) == len(gate["records"]) == 627
    assert review["records"]["9851788"]["prior_action"] == "read_other"
    for pid, row in review["records"].items():
        assert row["abstract_sha256"] == gate["records"][pid]["abstract_sha256"]
        assert not gate["records"][pid]["holds"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert (
            M["report"](
                cache, source, D / "t55b-status.json", D / "t59-receipts.json", path
            )
            == review
        )
        join = runpy.run_path(str(S / "atc3_method_leads.py"))["join"]
        assert join(cache, source, [cache / k for k in methods["queries"]]) == methods


def test_t61_retracted_trial_and_failed_fulltext_stay_out():
    gate = read(D / "t61-preflight.json")
    leads = read(D / "t61-challenges.json")
    assert gate["records"]["12700295"]["holds"] == ["retracted"]
    assert "12700295" not in leads["records"]
    assert gate["current_sha256"] == read(D / "t61-intake.json")["ready"]
    assert all(M["sha"](D / k) == v for k, v in gate["inputs"].items())
    assert leads["counts"] == {
        "held": 1,
        "read": 12,
        "missing_abstract": 53,
        "outside_filter": 193,
    }
    folder = os.getenv("PHARMACY_ATC3_CAPTURE_DIR")
    if folder:
        assert (
            M["report"](
                Path(folder),
                D / "sweep-114-t60b.json",
                D / "t60b-status.json",
                D / "t61-receipts.json",
                D / "t61-preflight.json",
            )
            == leads
        )
    for tag in ("t59", "t61"):
        report = read(D / f"t61-{tag}-access.json")
        receipts = D / f"{tag}-receipts.json"
        assert report["receipts_sha256"] == M["sha"](receipts)
        studies = report["studies"]
        assert len(studies) == 4
        assert {x["access"] for x in studies.values()} == {"notice", "unavailable"}
        if folder:
            notes = [
                {"pmid": k, "basis": v["basis"], "next_step": v["next_step"]}
                for k, v in studies.items()
            ]
            access = runpy.run_path(str(S / "ddi_update.py"))["study_access"]
            assert (
                access(
                    Path(folder) / "review",
                    receipts,
                    tag,
                    notes,
                    also_tags=("t58",) if tag == "t59" else (),
                )
                == report
            )


def test_mixed_trial_retains_lab_flag_and_requires_manual_review():
    text = "In vitro results differed. Patients in a crossover trial received an AMP challenge. PC(20) increased."
    item = {"abstract": text, "publication_types": ["Randomized Controlled Trial"]}
    assert M["locate"](item) is None
    result = M["mixed_trial"](item)
    assert [text[a:b] for a, b in result["experiment"]] == ["In vitro"]
    assert not M["mixed_trial"]({**item, "publication_types": ["Journal Article"]})
    assert not M["mixed_trial"](
        {**item, "publication_types": ["Clinical Trial", "Retracted Publication"]}
    )
    assert not M["mixed_trial"]({**item, "abstract": text.replace("Patients", "Mice")})
    row = {
        "current": ["mixed"],
        "action": "check_species",
        "abstract_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "holds": ["correction"],
    }
    gate = {
        "scope": "preflight_only",
        "credit": False,
        "clinical_transfer": False,
        "through": "test",
        "records": {"9": row},
    }
    assert M["select"]({"9": item}, gate, mixed=True)["counts"] == {"held": 1}


def test_t65_human_challenge_survives_only_as_a_reading_lead():
    path = D / "t65all-preflight.json"
    gate = read(path)
    intake = read(D / "t65all-intake.json")
    review = read(D / "t65all-mixed.json")
    assert gate["current_sha256"] == intake["ready"]
    assert (
        len(intake["excluded"]) == 2
        and not intake["excluded"].keys() & intake["ready"].keys()
    )
    assert (
        review["scope"] == "verify_human_arm_only"
        and not review["credit"]
        and not review["clinical_transfer"]
    )
    assert review["preflight_sha256"] == M["sha"](path)
    assert review["counts"] == {
        "outside_filter": 207,
        "missing_abstract": 12,
        "read": 1,
    }
    assert review["records"]["12589354"]["prior_action"] == "check_species"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["report"](
                Path(folder),
                D / "sweep-114-t63b.json",
                D / "t63b-status.json",
                D / "t65all-receipts.json",
                path,
                mixed=True,
            )
            == review
        )


def test_archived_mixed_trials_verify_pages_without_second_pool(monkeypatch):
    gate = D / "t68-preflight.json"
    leads = read(D / "t68-mixed.json")
    review = read(D / "t68-review.json")
    assert not review["credit"] and not review["clinical_transfer"]
    assert review["mixed_sha256"] == M["sha"](D / "t68-mixed.json")
    assert leads["counts"] == {
        "outside_filter": 289,
        "read": 8,
        "held": 4,
        "missing_abstract": 6,
    }
    rows = review["records"]
    assert rows.keys() == leads["records"].keys()
    assert all(
        row["basis"]
        and row["next_step"]
        and row["abstract_sha256"] == leads["records"][pid]["abstract_sha256"]
        for pid, row in rows.items()
    )
    assert rows["38445365"]["role"] == "same_drug"
    assert rows["10848718"]["access"][0]["state"] == "unavailable"
    assert rows["19878101"]["access"][0]["state"] == "notice"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        methods = runpy.run_path(str(S / "atc3_methods.py"))
        files = {v["file"] for row in rows.values() for v in row["access"]}
        assert methods["cached_responses"](cache / "review", files) == {
            pid: r["access"] for pid, r in rows.items() if r["access"]
        }
        monkeypatch.delitem(M["G"]["T"], "pooled_articles")
        assert (
            M["report"](
                cache,
                D / "sweep-114-t66b.json",
                D / "t66b-status.json",
                D / "t68-reuse.json",
                gate,
                mixed=True,
            )
            == leads
        )


def test_literal_probe_mentions_do_not_assert_exposure_or_override_holds():
    abstract = "Six subjects received β-X (A+) vs placebo. Histamine levels decreased. Antihistamine use was recorded."
    digest = hashlib.sha256(abstract.encode()).hexdigest()
    row = {
        "abstract_sha256": digest,
        "current": ["one", "two"],
        "holds": [],
        "action": "read_other",
    }
    gate = {
        "scope": "preflight_only",
        "through": "sample",
        "credit": False,
        "clinical_transfer": False,
        "records": {"1": row, "2": {**row, "holds": ["notice"]}, "3": row},
    }
    articles = {
        "1": {"abstract": abstract},
        "2": {"abstract": abstract},
        "3": {"abstract": abstract, "publication_types": ["Review"]},
    }
    result = M["select"](articles, gate, probes=["β-X (A+)", "histamine", "insulin"])
    assert result["counts"] == {"read": 1, "held": 1, "outside_filter": 1}
    assert not result["credit"] and not result["clinical_transfer"]
    assert result["by_term"] == {"β-x (a+)": ["1"], "histamine": ["1"], "insulin": []}
    matches = result["records"]["1"]["mentions"]
    assert [abstract[i:j] for spans in matches.values() for i, j in spans] == [
        "β-X (A+)",
        "Histamine",
    ]
    for names in ([" "], [".*"], ["Histamine", " histamine "]):
        with pytest.raises(ValueError, match="distinct"):
            M["select"](articles, gate, probes=names)
    with pytest.raises(ValueError, match="one reading mode"):
        M["select"](articles, gate, mixed=True, probes=["histamine"])


def test_u25_probe_and_gap_lists_replay_independently_of_evidence():
    probes = read(D / "u25-probes.json")
    archive = read(D / "u25-gaps.json")
    triage = D / "triage-114-u24b.json"
    assert archive["gaps_sha256"] == M["sha"](triage)
    assert archive["gaps_through"] == read(triage)["through"] != archive["through"]
    assert set(archive["by_term"]) == {name.lower() for name in read(triage)["records"]}
    assert (
        len(set(archive["records"]) - read(D / "t59-challenges.json")["records"].keys())
        == 71
    )
    for output, n, names in [(probes, 19, 22), (archive, 110, 112)]:
        assert not output["credit"] and not output["clinical_transfer"]
        assert len(output["records"]) == n
        assert sum(len(v) for v in output["by_term"].values()) == names
        assert {pid for ids in output["by_term"].values() for pid in ids} == output[
            "records"
        ].keys()
    assert probes["records"]["17481662"]["check_species"]
    assert "24851237" in probes["by_term"]["glutamate"]
    assert probes["by_term"]["histamine"] == ["19624547"]
    assert (
        probes["by_term"]["capsaicin"]
        == read(D / "progress-114-u24b.json")["evidence"]["BOTULINUM TOXIN TYPE A"][
            "held"
        ]["capsaicin"]
    )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        for output, old, batch, kw in [
            (probes, "u23b", "u24", {"probes": list(probes["by_term"])}),
            (archive, "t55b", "t59", {"gaps": triage}),
        ]:
            assert (
                M["report"](
                    Path(folder),
                    D / f"sweep-114-{old}.json",
                    D / f"{old}-status.json",
                    D / f"{batch}-receipts.json",
                    D / f"{batch}-preflight.json",
                    **kw,
                )
                == output
            )


def test_u25_notes_partition_the_difference_without_replacing_old_leads():
    notes = read(D / "u25-limits.json")
    assert not notes["credit"] and not notes["clinical_transfer"]
    assert all(M["sha"](D / p) == digest for p, digest in notes["inputs"].items())
    old = read(D / "t59-challenges.json")["records"]
    queue = read(D / "u25-gaps.json")["records"]
    assert notes["intersection"] == sorted(old.keys() & queue.keys())
    assert notes["previous_only"] == sorted(old.keys() - queue.keys())
    assert len(notes["reviewed"]) == 9
    assert len(notes["unreviewed"]) == 62
    assert notes["unreviewed"] == sorted(
        queue.keys() - old.keys() - notes["reviewed"].keys()
    )
    for pid, item in notes["reviewed"].items():
        assert pid not in old and item["next_step"] and item["reason"]
        assert item["terms"] == sorted(queue[pid]["mentions"])
        assert item["abstract_sha256"] == queue[pid]["abstract_sha256"]
