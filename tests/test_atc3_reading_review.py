import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_reading_review.py"))
D = ROOT / "docs/architecture/atc3"
read = M["read"]


def test_archived_reviews_match_all_eligible_seats():
    q = read(D / "triage-114-s78b.json")
    a = read(D / "s80-archive-preflight.json")
    r = read(D / "s80-reading.json")
    assert M["selection"](q) == read(D / "s80-archive.json")
    assert len(r["records"]) == 22 and sum(r["counts"].values()) == 38
    assert (
        sum(len(next(iter(row.values()))["seats"]) for row in r["records"].values())
        == 23
    )
    notes = {
        n: {
            pid: {
                k: v
                for k, v in entry.items()
                if k not in {"search", "seats", "receipt_sha256"}
            }
            for pid, entry in rows.items()
        }
        for n, rows in r["records"].items()
    }
    assert M["review"](q, a, notes) == r
    assert M["delta"](r, q, a)["counts"] == {"unchanged": 38}
    assert r["records"]["NYSTATIN"]["21332566"]["reason"] == "conflicting_sources"
    assert r["records"]["DANTROLENE"]["28630284"]["reason"] == "nonclinical"
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["P"]["replay"](Path(cache), D / "s80-archive-preflight.json") == a
    notes["GRISEOFULVIN"]["9029748"]["partners"] = ["theophylline"]
    with pytest.raises(ValueError, match="stale"):
        M["review"](q, a, notes)


@pytest.mark.parametrize(
    "edit,action",
    [
        ("hold", "hold"),
        ("page", "reopen"),
        ("version", "reopen"),
        ("partner", "reopen"),
        ("missing", "new"),
        ("removed", "left_queue"),
    ],
)
def test_reopen_a_changed_candidate_without_adding_credit(edit, action):
    q = read(D / "triage-114-s78b.json")
    a = read(D / "s80-archive-preflight.json")
    r = read(D / "s80-reading.json")
    name = "BISACODYL"
    pid = "1981783"
    row = q["records"][name]
    if edit == "hold":
        a["records"][pid]["holds"] = ["prior_alert"]
    if edit == "page":
        a["current_sha256"][row["search"]] = "a" * 64
    if edit == "version":
        a["records"][pid]["abstract_sha256"] = "b" * 64
    if edit == "partner":
        row["candidates"]["another"] = {pid: "read_title_pair"}
    if edit == "missing":
        del r["records"][name]
    if edit == "removed":
        del q["records"][name]
    diff = M["delta"](r, q, a)
    assert diff["counts"] == {"unchanged": 37, action: 1}
    assert diff["changes"][0]["pmid"] == pid
    assert not diff["credit"] and not diff["clinical_transfer"]


def test_s81_reading_delta_and_all_new_pairs():
    queue = D / "triage-114-s80b.json"
    prev = D / "s80-reading.json"
    archived = D / "s81-archive-preflight.json"
    q = read(queue)
    delta = read(D / "s81-delta.json")
    assert M["selection"](q) == read(D / "s81-archive.json")
    assert delta.pop("inputs") == {p.name: M["sha"](p) for p in (queue, prev, archived)}
    assert M["delta"](read(prev), q, read(archived)) == delta
    assert delta["counts"] == {"left_queue": 5, "unchanged": 33}

    changes = D / "reading-changes-s80b.json"
    preflight = D / "s81-follow-preflight.json"
    notes = D / "s81-notes.json"
    screen = read(D / "s81-screen.json")
    rows = read(notes)
    captures = {pid: r["captures"] for pid, r in rows.items() if r["captures"]}
    assert screen["counts"] == {
        "added_pairs": 11,
        "papers": 17,
        "one_short": 7,
        "states": {"hold": 1, "missing_abstract": 2, "reviewed": 14},
    }
    assert not screen["credit"] and not screen["clinical_transfer"]
    assert captures["1657803"][0]["state"] == "notice"
    assert captures["23123375"][0]["pmc"] == "PMC4150693"
    assert screen["records"]["15481"]["holds"] == ["check_title", "prior_alert"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["P"]["replay"](Path(cache), archived) == read(archived)
        assert (
            M["replay_follow_up"](Path(cache), changes, queue, preflight, notes)
            == screen
        )
    assert screen.pop("inputs") == {
        p.name: M["sha"](p) for p in (changes, queue, preflight, notes)
    }
    assert M["follow_up"](read(changes), q, read(preflight), rows, captures) == screen


@pytest.mark.parametrize(
    "edit", ["drop", "arm", "target", "hold", "version", "notice", "credit", "patch"]
)
def test_reject_stale_or_promoted_follow_up(edit):
    q = read(D / "triage-114-s80b.json")
    changes = read(D / "reading-changes-s80b.json")
    source = read(D / "s81-follow-preflight.json")
    notes = read(D / "s81-notes.json")
    captures = {
        pid: r["captures"]
        for pid, r in read(D / "s81-notes.json").items()
        if r["captures"]
    }
    if edit == "drop":
        del notes["10840422"]
    if edit == "arm":
        notes["1657803"]["leads"].pop()
    if edit == "target":
        notes["7901438"]["target"] = None
    if edit == "hold":
        notes["15481"]["state"] = "reviewed"
    if edit == "version":
        source["records"]["32981029"]["abstract_sha256"] = "a" * 64
    if edit == "notice":
        notes["1657803"]["captures"][0]["state"] = "preview"
    if edit == "credit":
        notes["30809820"]["credit"] = True
    if edit == "patch":
        changes["patch_sha256"] = "a" * 64
    with pytest.raises(ValueError):
        M["follow_up"](changes, q, source, notes, captures)


def test_s85_five_archived_pages_cover_all_new_arms_and_replay_follow_up():
    old = D / "sweep-114-s82b.json"
    sweep = read(D / "sweep-114-s84b.json")
    plan = M["changed_pages"](old, sweep)
    assert plan == read(D / "s85-plan.json")
    assert len(plan["reuse_searches"]) == 5
    changes = D / "reading-changes-s84b.json"
    added = {r["pmid"] for r in read(changes)["changes"] if r["after"]}
    assert len(added) == 7
    batch = D / "s85-plan-preflight.json"
    follow = D / "s85-follow-preflight.json"
    notes = D / "s85-notes.json"
    queue = D / "triage-114-s84b.json"
    screen = read(D / "s85-screen.json")
    assert screen["counts"] == {
        "added_pairs": 8,
        "papers": 15,
        "one_short": 8,
        "states": {"hold": 1, "missing_abstract": 1, "reviewed": 13},
    }
    assert screen["credit"] is False and screen["clinical_transfer"] is False
    assert set(read(batch)["current_sha256"]) == set(plan["reuse_searches"])
    for pid in added:
        record = read(batch)["records"][pid]
        assert record["current"] and not record["holds"]
        assert record["abstract_sha256"] == screen["records"][pid]["abstract_sha256"]
    warning = screen["records"]["21120481"]
    assert "mg/m²" in warning["basis"] and "mg/m³" in warning["basis"]
    assert warning["captures"][0]["state"] == "notice"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        M["P"]["replay"](Path(folder), batch)
        assert (
            M["replay_follow_up"](Path(folder), changes, queue, follow, notes) == screen
        )
    rows = read(notes)
    assert screen.pop("inputs") == {
        p.name: M["sha"](p) for p in (changes, queue, follow, notes)
    }
    captures = {pid: r["captures"] for pid, r in rows.items() if r["captures"]}
    assert (
        M["follow_up"](read(changes), read(queue), read(follow), rows, captures)
        == screen
    )
    for row in sweep["candidates"]:
        if row["pmid"] == "21120481":
            row["searches"] = []
    with pytest.raises(ValueError, match="Missing archived"):
        M["changed_pages"](old, sweep)


def test_s87_all_new_pairs_retain_missing_abstract_and_suspect_units():
    sweep = read(D / "sweep-114-s86b.json")
    plan = M["changed_pages"](D / "sweep-114-s84b.json", sweep)
    assert plan == read(D / "s87-plan.json")
    changes = D / "reading-changes-s86b.json"
    batch = D / "s87-plan-preflight.json"
    follow = D / "s87-follow-preflight.json"
    notes = D / "s87-notes.json"
    queue = D / "triage-114-s86b.json"
    screen = read(D / "s87-screen.json")
    assert screen["counts"] == {
        "added_pairs": 21,
        "papers": 29,
        "one_short": 9,
        "states": {"hold": 1, "missing_abstract": 2, "reviewed": 26},
    }
    assert not screen["credit"] and not screen["clinical_transfer"]
    assert set(read(batch)["current_sha256"]) == set(plan["reuse_searches"])
    assert set(read(follow)["current_sha256"]) == set(
        read(D / "s87-follow.json")["reuse_searches"]
    )
    rows = read(notes)
    assert rows["822985"]["state"] == "missing_abstract"
    assert "1–2 g/day" in rows["19060462"]["basis"]
    assert rows["19060462"]["captures"][0]["state"] == "notice"
    assert rows["36204393"]["captures"][0]["state"] == "preview"
    assert rows["9040452"]["leads"][0][1] == "nitrendipine"
    assert "獨立對照" in rows["9040452"]["basis"]
    for pid in {r["pmid"] for r in read(changes)["changes"]}:
        assert (
            read(batch)["records"][pid]["abstract_sha256"]
            == rows[pid]["abstract_sha256"]
        )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        M["P"]["replay"](Path(folder), batch)
        assert (
            M["replay_follow_up"](Path(folder), changes, queue, follow, notes) == screen
        )
    assert screen.pop("inputs") == {
        p.name: M["sha"](p) for p in (changes, queue, follow, notes)
    }
    captures = {pid: r["captures"] for pid, r in rows.items() if r["captures"]}
    assert (
        M["follow_up"](read(changes), read(queue), read(follow), rows, captures)
        == screen
    )


def test_s89_rechecks_changed_leads_and_keeps_ci_problem_visible():
    old = D / "sweep-114-s86b.json"
    sweep = read(D / "sweep-114-s88b.json")
    plan = read(D / "s89-plan.json")
    assert M["changed_pages"](old, sweep) == plan
    assert len(plan["reuse_searches"]) == 15
    batch = D / "s89-plan-preflight.json"
    changes = D / "reading-changes-s88b.json"
    q = D / "triage-114-s88b.json"
    follow = D / "s89-follow-preflight.json"
    notes = D / "s89-notes.json"
    screen = read(D / "s89-screen.json")
    rows = read(notes)
    assert screen["counts"] == {
        "added_pairs": 57,
        "one_short": 11,
        "papers": 67,
        "states": {"hold": 3, "missing_abstract": 1, "reviewed": 63},
    }
    assert set(read(batch)["current_sha256"]) == set(plan["reuse_searches"])
    assert set(read(follow)["current_sha256"]) == set(
        read(D / "s89-follow.json")["reuse_searches"]
    )
    new = {v["pmid"] for v in read(changes)["changes"] if v["after"]}
    assert len(new) == 43
    for pid in new:
        assert (
            read(batch)["records"][pid]["abstract_sha256"]
            == rows[pid]["abstract_sha256"]
        )
    assert "0.941–1.522" in rows["29552066"]["basis"]
    assert rows["29552066"]["captures"][0]["state"] == "preview"
    assert rows["11230611"]["captures"][0]["state"] == "unavailable"
    assert all(rows[p]["state"] == "hold" for p in ("15465502", "19718394"))
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        M["P"]["replay"](Path(folder), batch)
        assert M["replay_follow_up"](Path(folder), changes, q, follow, notes) == screen
    assert screen.pop("inputs") == {
        p.name: M["sha"](p) for p in (changes, q, follow, notes)
    }
    captures = {pid: r["captures"] for pid, r in rows.items() if r["captures"]}
    assert (
        M["follow_up"](read(changes), read(q), read(follow), rows, captures) == screen
    )


def test_carry_is_only_a_reading_hint_and_reopens_changed_sources():
    prior = D / "s87-screen.json"
    changes = D / "reading-changes-s88b.json"
    queue = D / "triage-114-s88b.json"
    preflight = D / "s89-follow-preflight.json"
    report = read(D / "s89-carry.json")
    assert report.pop("inputs") == {
        p.name: M["sha"](p) for p in (prior, changes, queue, preflight)
    }
    old, delta, q, source = map(read, (prior, changes, queue, preflight))

    def carry():
        return M["carry_candidates"](old, delta, q, source)

    assert carry() == report
    assert not report["credit"] and not report["clinical_transfer"]
    assert len(report["verify_notes"]) == 7
    assert report["revisit_targets"] == [
        "CHLORAMBUCIL",
        "NICERGOLINE",
        "NOSCAPINE",
        "THIAMINE",
    ]
    rows = read(D / "s89-notes.json")
    for pid in report["verify_notes"]:
        assert {**rows[pid], "holds": []} == old["records"][pid]
    pid = "11054327"
    source["records"][pid]["holds"] = ["prior_alert"]
    assert pid not in carry()["verify_notes"]
    source = read(preflight)
    source["records"][pid]["abstract_sha256"] = "0" * 64
    assert pid not in carry()["verify_notes"]
    source = read(preflight)
    source["current_sha256"]["s84-pa-ket"] = "0" * 64
    assert pid not in carry()["verify_notes"]
    source = read(preflight)
    delta["changes"].append({"name": "PREDNISOLONE ACETATE", "pmid": "1"})
    assert pid not in carry()["verify_notes"]
    old["through"] = "other"
    with pytest.raises(ValueError, match="Mixed carry"):
        carry()


def test_s91_preserves_missing_reports_and_rechecks_two_recovery_times():
    q = D / "triage-114-s90b.json"
    changes = D / "reading-changes-s90b.json"
    follow = D / "s91-follow-preflight.json"
    notes = D / "s91-notes.json"
    previous = D / "s89-screen.json"
    assert M["changed_pages"](
        D / "sweep-114-s88b.json", read(D / "sweep-114-s90b.json")
    ) == read(D / "s91-plan.json")
    report = read(D / "s91-screen.json")
    carry = read(D / "s91-carry.json")
    assert len(carry["verify_notes"]) == 4 and len(carry["revisit_targets"]) == 8
    assert carry.pop("inputs") == {
        p.name: M["sha"](p) for p in (previous, changes, q, follow)
    }
    assert (
        M["carry_candidates"](read(previous), read(changes), read(q), read(follow))
        == carry
    )
    assert report["counts"] == {
        "added_pairs": 88,
        "papers": 86,
        "one_short": 12,
        "states": {"reviewed": 75, "hold": 6, "missing_abstract": 5},
    }
    rows = report["records"]
    assert rows["1142626"]["state"] == "missing_abstract"
    assert rows["24624274"]["captures"][0]["pmc"] == "PMC3948443"
    assert all(t in rows["24624274"]["basis"] for t in ("55 分鐘", "22 分 30 秒"))
    assert all("retracted" in rows[k]["holds"] for k in ("36034961", "36628511"))
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay_follow_up"](Path(folder), changes, q, follow, notes) == report
    assert report.pop("inputs") == {
        p.name: M["sha"](p) for p in (changes, q, follow, notes)
    }
    captures = {k: r["captures"] for k, r in rows.items() if r["captures"]}
    assert (
        M["follow_up"](read(changes), read(q), read(follow), read(notes), captures)
        == report
    )


def test_s93_assay_terms_and_correspondence_do_not_resolve_studies():
    changes, q, follow, notes, previous = [
        D / n
        for n in (
            "reading-changes-s92b.json",
            "triage-114-s92b.json",
            "s93-follow-preflight.json",
            "s93-notes.json",
            "s91-screen.json",
        )
    ]
    report = read(D / "s93-screen.json")
    assert report["counts"] == {
        "added_pairs": 143,
        "one_short": 12,
        "papers": 103,
        "states": {"reviewed": 99, "hold": 2, "missing_abstract": 2},
    }
    assert M["changed_pages"](
        D / "sweep-114-s90b.json", read(D / "sweep-114-s92b.json")
    ) == read(D / "s93-plan.json")
    carry = read(D / "s93-carry.json")
    assert carry.pop("inputs") == {
        p.name: M["sha"](p) for p in (previous, changes, q, follow)
    }
    assert (
        M["carry_candidates"](read(previous), read(changes), read(q), read(follow))
        == carry
    )
    rows = report["records"]
    assert rows["39611895"]["state"] == "missing_abstract"
    assert rows["39611895"]["captures"][0]["pmc"] == "PMC11996118"
    assert "retracted" in rows["30740297"]["holds"]
    assert all(v in rows["15823768"]["basis"] for v in ("5.5", "4.8"))
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay_follow_up"](Path(folder), changes, q, follow, notes) == report
    assert report.pop("inputs") == {
        p.name: M["sha"](p) for p in (changes, q, follow, notes)
    }
    captures = {k: r["captures"] for k, r in rows.items() if r["captures"]}
    assert (
        M["follow_up"](read(changes), read(q), read(follow), read(notes), captures)
        == report
    )


def test_s95_retains_a_title_hold_and_a_removed_lead():
    changes, q, follow, notes, previous = [
        D / n
        for n in (
            "reading-changes-s94b.json",
            "triage-114-s94b.json",
            "s95-follow-preflight.json",
            "s95-notes.json",
            "s93-screen.json",
        )
    ]
    report = read(D / "s95-screen.json")
    assert report["counts"] == {
        "added_pairs": 17,
        "one_short": 12,
        "papers": 28,
        "states": {"reviewed": 21, "hold": 2, "missing_abstract": 5},
    }
    assert M["changed_pages"](
        D / "sweep-114-s92b.json", read(D / "sweep-114-s94b.json")
    ) == read(D / "s95-plan.json")
    carry = read(D / "s95-carry.json")
    assert carry.pop("inputs") == {
        p.name: M["sha"](p) for p in (previous, changes, q, follow)
    }
    assert (
        M["carry_candidates"](read(previous), read(changes), read(q), read(follow))
        == carry
    )
    rows = report["records"]
    assert rows["15322325"]["state"] == "hold"
    assert rows["15322325"]["abstract_sha256"] is None
    assert not rows["7733128"]["leads"]
    assert "7733128" in carry["changed_pmids"]
    assert len(rows["39830519"]["leads"]) == 2
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay_follow_up"](Path(folder), changes, q, follow, notes) == report
    assert report.pop("inputs") == {
        p.name: M["sha"](p) for p in (changes, q, follow, notes)
    }
    captures = {k: r["captures"] for k, r in rows.items() if r["captures"]}
    assert (
        M["follow_up"](read(changes), read(q), read(follow), read(notes), captures)
        == report
    )


def test_s97_replays_notices_and_keeps_conflicting_results():
    changes, q, follow, notes, previous = [
        D / n
        for n in (
            "reading-changes-s96b.json",
            "triage-114-s96b.json",
            "s97-follow-preflight.json",
            "s97-notes.json",
            "s95-screen.json",
        )
    ]
    report = read(D / "s97-screen.json")
    assert report["counts"] == {
        "added_pairs": 51,
        "one_short": 10,
        "papers": 50,
        "states": {"reviewed": 46, "hold": 1, "missing_abstract": 3},
    }
    assert M["changed_pages"](
        D / "sweep-114-s94b.json", read(D / "sweep-114-s96b.json")
    ) == read(D / "s97-plan.json")
    carry = read(D / "s97-carry.json")
    assert carry.pop("inputs") == {
        p.name: M["sha"](p) for p in (previous, changes, q, follow)
    }
    assert (
        M["carry_candidates"](read(previous), read(changes), read(q), read(follow))
        == carry
    )
    rows = report["records"]
    assert rows["15481"]["state"] == "hold"
    assert rows["13425383"]["captures"][0]["state"] == "unavailable"
    assert rows["34930660"]["captures"][0]["state"] == "notice"
    assert "方向矛盾" in rows["34930660"]["basis"]
    assert len(carry["verify_notes"]) == 6
    assert len(carry["revisit_targets"]) == 4
    assert report["credit"] is False
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay_follow_up"](Path(folder), changes, q, follow, notes) == report
    assert report.pop("inputs") == {
        p.name: M["sha"](p) for p in (changes, q, follow, notes)
    }
    captures = {k: r["captures"] for k, r in rows.items() if r["captures"]}
    assert (
        M["follow_up"](read(changes), read(q), read(follow), read(notes), captures)
        == report
    )


def test_s99_reopened_probe_and_review_stops():
    changes, q, follow, notes, previous = [
        D / n
        for n in (
            "reading-changes-s98b.json",
            "triage-114-s98b.json",
            "s99-follow-preflight.json",
            "s99-notes.json",
            "s97-screen.json",
        )
    ]
    report = read(D / "s99-screen.json")
    assert report["counts"] == {
        "added_pairs": 68,
        "one_short": 10,
        "papers": 71,
        "states": {"reviewed": 69, "hold": 1, "missing_abstract": 1},
    }
    assert M["changed_pages"](
        D / "sweep-114-s96b.json", read(D / "sweep-114-s98b.json")
    ) == read(D / "s99-plan.json")
    carry = read(D / "s99-carry.json")
    assert carry.pop("inputs") == {
        p.name: M["sha"](p) for p in (previous, changes, q, follow)
    }
    assert (
        M["carry_candidates"](read(previous), read(changes), read(q), read(follow))
        == carry
    )
    rows = report["records"]
    assert rows["15481"]["state"] == "hold"
    assert rows["10584978"]["captures"][0]["state"] == "unavailable"
    assert rows["43552"]["captures"][0]["state"] == "notice"
    assert "標記" in rows["31408460"]["basis"]
    assert len(carry["verify_notes"]) == 6
    assert len(carry["revisit_targets"]) == 4
    assert report["credit"] is False
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay_follow_up"](Path(folder), changes, q, follow, notes) == report
    assert report.pop("inputs") == {
        p.name: M["sha"](p) for p in (changes, q, follow, notes)
    }
    captures = {k: r["captures"] for k, r in rows.items() if r["captures"]}
    assert (
        M["follow_up"](read(changes), read(q), read(follow), read(notes), captures)
        == report
    )


def test_t02_skip_batch_without_skipping_review_of_changed_rows():
    triage = runpy.run_path(str(ROOT / "scripts/atc3_triage.py"))
    window = D / "t02-window.json"
    previous = D / "s99-screen.json"
    follow = D / "t02-follow-preflight.json"
    q = D / "triage-114-t01b.json"
    recent = D / "reading-changes-t01b.json"
    current = read(D / "sweep-114-t01b.json")
    assert M["changed_pages"](D / "sweep-114-s99b.json", current) == read(
        D / "t02-plan.json"
    )
    prior = D / "sweep-114-s98b.json"
    assert triage["reading_changes"](prior, current) == read(window)
    assert M["follow_pages"](prior, current, read(previous), read(q)) == read(
        D / "t02-follow.json"
    )
    with pytest.raises(ValueError, match="source versions"):
        M["follow_pages"](D / "sweep-114-s99b.json", current, read(previous), read(q))
    with pytest.raises(ValueError, match="Mixed carry"):
        M["carry_candidates"](read(previous), read(recent), read(q), read(follow))
    carry = read(D / "t02-carry.json")
    assert carry.pop("inputs") == {
        p.name: M["sha"](p) for p in (previous, window, q, follow)
    }
    assert (
        M["carry_candidates"](read(previous), read(window), read(q), read(follow))
        == carry
    )
    assert len(carry["verify_notes"]) == 4 and len(carry["revisit_targets"]) == 6
    notes = D / "t02-notes.json"
    report = read(D / "t02-screen.json")
    assert not report["credit"] and not report["clinical_transfer"]
    assert report["counts"] == {
        "added_pairs": 103,
        "one_short": 10,
        "papers": 60,
        "states": {"hold": 1, "missing_abstract": 2, "reviewed": 57},
    }
    assert report["records"]["15481"]["state"] == "hold"
    assert report["records"]["14050968"]["state"] == "missing_abstract"
    assert "橫紋肌溶解" in report["records"]["21918658"]["basis"]
    assert "區室" in report["records"]["15256242"]["next_step"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay_follow_up"](Path(folder), recent, q, follow, notes) == report
    assert report.pop("inputs") == {
        p.name: M["sha"](p) for p in (recent, q, follow, notes)
    }
    captures = {
        pid: r["captures"] for pid, r in report["records"].items() if r["captures"]
    }
    assert (
        M["follow_up"](read(recent), read(q), read(follow), read(notes), captures)
        == report
    )


def test_t04_include_new_one_short_target_from_locked_history():
    previous = D / "t02-screen.json"
    prior = D / "sweep-114-t01b.json"
    current = D / "sweep-114-t03b.json"
    queue = D / "triage-114-t03b.json"
    changes = D / "reading-changes-t03b.json"
    preflight = D / "t04-follow-preflight.json"
    notes = D / "t04-notes.json"
    args = prior, read(current), read(previous), read(queue)
    assert M["changed_pages"](prior, args[1]) == read(D / "t04-plan.json")
    assert "t03-iron" not in M["follow_pages"](*args)["reuse_searches"]
    assert M["follow_pages"](*args, extra_pages=["t03-iron"]) == read(
        D / "t04-follow.json"
    )
    with pytest.raises(ValueError, match="Unknown supplemental"):
        M["follow_pages"](*args, extra_pages=["not-received"])
    with pytest.raises(ValueError, match="Repeated supplemental"):
        M["follow_pages"](*args, extra_pages=["t03-iron"] * 2)
    carry = read(D / "t04-carry.json")
    assert carry.pop("inputs") == {
        p.name: M["sha"](p) for p in (previous, changes, queue, preflight)
    }
    assert (
        M["carry_candidates"](
            read(previous), read(changes), read(queue), read(preflight)
        )
        == carry
    )
    result = read(D / "t04-screen.json")
    assert result["counts"] == {
        "added_pairs": 29,
        "one_short": 11,
        "papers": 31,
        "states": {"hold": 1, "missing_abstract": 1, "reviewed": 29},
    }
    assert not result["credit"] and not result["clinical_transfer"]
    assert "IPC" in result["records"]["17691589"]["basis"]
    assert "透析清除" in result["records"]["1962651"]["basis"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        batch = runpy.run_path(str(ROOT / "scripts/atc3_reading_batch.py"))
        assert batch["batch"](
            prior,
            current,
            changes,
            Path(folder),
            assay_preflight=D / "t04-plan-preflight.json",
            viability_markers=True,
            progress=[D / f"progress-114-{tag}.json" for tag in ("t01b", "t03b")],
        ) == read(D / "t04-assays.json")
        assert (
            M["replay_follow_up"](Path(folder), changes, queue, preflight, notes)
            == result
        )
    assert result.pop("inputs") == {
        p.name: M["sha"](p) for p in (changes, queue, preflight, notes)
    }
    captures = {
        pid: r["captures"] for pid, r in result["records"].items() if r["captures"]
    }
    assert (
        M["follow_up"](
            read(changes), read(queue), read(preflight), read(notes), captures
        )
        == result
    )


def test_missing_requests_deduplicate_directions_and_preserve_prior_attempts():
    screen = read(D / "t14-screen.json")
    plan = M["missing_requests"](screen)
    assert plan == read(D / "t14-requests.json")
    assert len(plan["requests"]) == 11
    assert len(plan["prior_attempts"]["30809820"]) == 2
    assert "30809820" not in plan["requests"] and "15481" not in plan["requests"]
    assert len(screen["records"]["14048552"]["leads"]) == 4
    access = read(D / "t14-recovery.json")
    assert access["receipts_sha256"] == M["sha"](D / "t13all-receipts.json")
    assert access["studies"].keys() == plan["requests"].keys()
    assert access["studies"]["14048552"]["access"] == "notice"
    assert access["studies"]["35381679"]["pmc"] == "PMC8980652"
    for pid, job in plan["requests"].items():
        assert job["arguments"]["source"] == {"kind": "pmid", "value": pid}
        assert job["arguments"]["allow_browser_session"] is False
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder) / "review"
        update = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        notes = [
            {
                "pmid": pid,
                **{k: v for k, v in r.items() if k in {"basis", "next_step", "pmc"}},
            }
            for pid, r in access["studies"].items()
        ]
        replay = update["study_access"](cache, D / "t13all-receipts.json", "t13", notes)
        for record in (access, replay):
            for study in record["studies"].values():
                study.pop("observed")
                study.pop("xml_observed", None)
        assert replay == access
    screen["records"]["14048552"]["holds"] = ["check_version"]
    with pytest.raises(ValueError, match="Invalid missing"):
        M["missing_requests"](screen)
