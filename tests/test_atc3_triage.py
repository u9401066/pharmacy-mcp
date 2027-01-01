"""Only index unverified reading leads. Never upgrade an endpoint."""

import json
import os
import runpy
from pathlib import Path

import pytest

M = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/atc3_triage.py"))
ROOT = M["ROOT"]


def test_frozen_queue_replays_all_missing_seats():
    report = M["read"](ROOT / "triage-114-r4.json")
    path = ROOT / "progress-114-r4.json"
    patch = M["read"](path)
    assert report["scope"] == "reading_leads_only"
    assert report["patch_sha256"] == M["sha"](path)
    assert report["snapshot"] == patch["snapshot"]
    base = M["read"](ROOT / "progress-114.json")
    seats = base["seats"] | patch["seats"]
    evidence = base["evidence"] | patch["evidence"]
    missing = {k for k, row in seats.items() if row["after"] < 3}
    records = report["records"]
    selected = [k for row in records.values() for k in row["seats"]]
    assert (
        set(selected) == missing
        and len(selected) == len(missing) == report["seats"] == 380
    )
    assert report["names"] == len(records) == 364
    assert sum(report["seats_by_action"].values()) == 380
    receipts = M["read"](ROOT / "screen-114.json") | M["read"](ROOT / "follow-114.json")
    for name, entry in records.items():
        source = receipts[name]
        assert entry["search"] == source["id"]
        assert entry["needed"] == 3 - len(evidence[name]["after"])
        assert all(seats[k]["name"] == name for k in entry["seats"])
        for partner, pmids in entry["candidates"].items():
            assert partner not in evidence[name]["after"] | evidence[name]["held"]
            assert pmids and pmids.keys() <= set(source["pmids"])
    assert "22189899" in records["MACITENTAN"]["candidates"]["rifampin"]
    assert "warfarin" not in records["NOSCAPINE"]["candidates"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](path, Path(cache)) == report


def test_partial_names_conflicts_and_snippets_never_create_full_abstract_leads():
    row = {"after": {"aspirin": []}, "held": {"digoxin": []}}
    pattern = M["matcher"](
        {"GABAPENTIN": row, "GABAPENTIN ENACARBIL": row, "RIFAMPIN": row}
    )

    def result(**data):
        return M["leads"]("gabapentin", row, data, pattern)

    assert result(title="Gabapentin enacarbil and rifampin", abstract="AUC") == {}
    assert (
        result(title="Gabapentin and aspirin", abstract="Effect on digoxin exposure")
        == {}
    )
    assert result(title="Gabapentin", abstract_snippet="rifampin AUC") == {}
    assert result(title="Gabapentin and rifampin", abstract_snippet="AUC") == {
        "rifampin": "retrieve_abstract"
    }
    for metadata in (
        {"publication_types": ["Case Reports"]},
        {"mesh_terms": ["Humans", "Microsomes, Liver"]},
        {"publication_types": ["Review"]},
    ):
        assert result(title="Gabapentin and rifampin", abstract="AUC", **metadata) == {}
    assert result(
        title="Gabapentin",
        abstract="Rifampin clearance",
        mesh_terms=["Animals", "Humans"],
        publication_types=["Clinical Trial, Phase I"],
    ) == {"rifampin": "read_abstract_pair"}


def test_wrong_receipt_and_pmid_are_rejected(tmp_path):
    (tmp_path / "hits").mkdir()
    file = tmp_path / "hits" / "id.json"
    file.write_text(json.dumps({"items": [{"pmid": "123"}]}))
    receipt = {"engine": "sdk", "id": "id", "pmids": ["321"], "sha256": M["sha"](file)}
    with pytest.raises(ValueError, match="PMID"):
        M["verified_articles"](receipt, tmp_path)
    file.write_text("{}")
    with pytest.raises(ValueError, match="capture"):
        M["verified_articles"](receipt, tmp_path)


def test_r5b_separate_reading_queue_does_not_promote_search_hits():
    prior = M["read"](ROOT / "triage-114-r4.json")
    new = M["read"](ROOT / "triage-114-r5b.json")
    patch = ROOT / "progress-114-r5b.json"
    assert new["patch_sha256"] == M["sha"](patch)
    assert new["names"] == 354 and new["seats"] == 367
    assert new["records"].keys() < prior["records"].keys()
    assert len(prior["records"].keys() - new["records"].keys()) == 10
    assert new["records"]["DEXTROSE"]["action"] == "retrieve_abstracts"
    assert (
        new["records"]["DEXTROSE"]["needed"] == prior["records"]["DEXTROSE"]["needed"]
    )
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == new


def test_r6_queue_retains_partial_riociguat_review():
    patch = ROOT / "progress-114-r6.json"
    queue = M["read"](ROOT / "triage-114-r6.json")
    assert queue["patch_sha256"] == M["sha"](patch)
    assert queue["names"] == 347 and queue["seats"] == 359
    assert queue["records"]["RIOCIGUAT"]["needed"] == 1
    assert "CHLORAMPHENICOL" not in queue["records"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue


def test_r7b_replay_excludes_newly_reviewed_names():
    patch = ROOT / "progress-114-r7b.json"
    queue = M["read"](ROOT / "triage-114-r7b.json")
    assert queue["patch_sha256"] == M["sha"](patch)
    assert queue["names"] == 338 and queue["seats"] == 348
    assert "RIOCIGUAT" not in queue["records"]
    assert queue["records"]["PRAMIPEXOLE"]["needed"] == 1
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue


def test_recheck_leaves_all_pending_representatives_visible():
    queue = M["read"](ROOT / "triage-114-r7c.json")
    assert queue["records"] == M["read"](ROOT / "triage-114-r7b.json")["records"]
    patch = ROOT / "progress-114-r7c.json"
    assert queue["patch_sha256"] == M["sha"](patch)
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue


def test_r8_replay_preserves_incomplete_silodosin_review():
    patch = ROOT / "progress-114-r8b.json"
    queue = M["read"](ROOT / "triage-114-r8b.json")
    assert queue["patch_sha256"] == M["sha"](patch)
    assert queue["names"] == 321 and queue["seats"] == 331
    assert "LEVOFLOXACIN" not in queue["records"]
    assert queue["records"]["SILODOSIN"]["needed"] == 1
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue


def test_r9_ester_and_renal_association_still_need_direct_evidence():
    patch = ROOT / "progress-114-r9b.json"
    queue = M["read"](ROOT / "triage-114-r9b.json")
    assert queue["patch_sha256"] == M["sha"](patch)
    assert queue["names"] == 310 and queue["seats"] == 319
    for name in ("ESTRADIOL", "VANCOMYCIN"):
        assert queue["records"][name]["needed"] == 3
    assert queue["records"]["PSEUDOEPHEDRINE HCL"]["needed"] == 1
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue


def test_r9c_recheck_keeps_pending_slots_visible():
    patch = ROOT / "progress-114-r9c.json"
    queue = M["read"](ROOT / "triage-114-r9c.json")
    assert queue["records"] == M["read"](ROOT / "triage-114-r9b.json")["records"]
    assert queue["patch_sha256"] == M["sha"](patch)
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue


def test_s10_keeps_observational_and_disputed_evidence_out_of_threshold():
    patch = ROOT / "progress-114-s10b.json"
    queue = M["read"](ROOT / "triage-114-s10b.json")
    assert queue["patch_sha256"] == M["sha"](patch)
    assert queue["names"] == 302 and queue["seats"] == 311
    records = queue["records"]
    assert records["AZATHIOPRINE"]["needed"] == 3
    assert records["CYCLOPHOSPHAMIDE"]["needed"] == records["AMILORIDE"]["needed"] == 1
    assert "PACLITAXEL" not in records
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue


def test_s11_pending_last_partner_searches_cannot_promote_cell_or_case_data():
    patch = ROOT / "progress-114-s11b.json"
    queue = M["read"](ROOT / "triage-114-s11b.json")
    assert queue["patch_sha256"] == M["sha"](patch)
    assert queue["names"] == 293 and queue["seats"] == 302
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue
    paths = (ROOT / "progress-114-s10b.json", patch, ROOT / "s11-receipts.json")
    path = ROOT / "last-partner-s11b.json"
    notes = M["read"](path)
    remaining = M["last_partner"](*paths, notes)
    assert set(remaining) == {
        "CLOTRIMAZOLE",
        "PRAMIPEXOLE",
        "SILODOSIN",
        "NOSCAPINE",
        "PSEUDOEPHEDRINE HCL",
        "RISDIPLAM",
    }
    assert all(queue["records"][name]["needed"] == 1 for name in remaining)
    for name, key, value in (
        ("PRAMIPEXOLE", "added", ["cimetidine"]),
        ("CLOTRIMAZOLE", "searches", {"s11-clotrimazole-pair": []}),
        ("RISDIPLAM", "searches", {"s11-risdiplam": ["26360835"]}),
        ("AMILORIDE", "searches", {"s11-amiloride-pair": ["7249501"]}),
        ("NOSCAPINE", "next_step", " "),
    ):
        bad = M["read"](path)
        bad["records"][name][key] = value
        with pytest.raises(ValueError):
            M["last_partner"](*paths, bad)
    del notes["records"]["SILODOSIN"]
    with pytest.raises(ValueError, match="Incomplete"):
        M["last_partner"](*paths, notes)


def test_s11c_new_hold_does_not_change_pending_denominator():
    patch = ROOT / "progress-114-s11c.json"
    queue = M["read"](ROOT / "triage-114-s11c.json")
    assert queue["patch_sha256"] == M["sha"](patch)
    assert queue["records"] == M["read"](ROOT / "triage-114-s11b.json")["records"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue


def test_s12_replays_the_open_slots_after_salt_review():
    patch = ROOT / "progress-114-s12.json"
    queue = M["read"](ROOT / "triage-114-s12.json")
    assert queue["patch_sha256"] == M["sha"](patch)
    assert (queue["seats"], queue["names"]) == (298, 289)
    assert "OXYCODONE HCL" in queue["records"]
    assert "PSEUDOEPHEDRINE HCL" not in queue["records"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue


def test_s13_all_ten_shortfalls_include_prior_searches_but_no_unconfirmed_salt():
    patch = ROOT / "progress-114-s13b.json"
    queue = M["read"](ROOT / "triage-114-s13b.json")
    assert queue["patch_sha256"] == M["sha"](patch)
    assert (queue["seats"], queue["names"]) == (295, 286)
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue
    paths = (ROOT / "progress-114-s12.json", patch, ROOT / "s13-receipts.json")
    notes = M["read"](ROOT / "last-partner-s13b.json")
    remaining = M["last_partner"](*paths, notes)
    assert len(remaining) == 7 and "ATOMOXETINE (HYDROCHLORIDE)" in remaining
    assert notes["records"].keys() - remaining.keys() == {
        "OXYCODONE HCL",
        "PENTOXIFYLLINE",
        "SILYMARIN",
    }
    del notes["records"]["PENTOXIFYLLINE"]["searches"]["C04A-0"]
    with pytest.raises(ValueError, match="direct study"):
        M["last_partner"](*paths, notes)


def test_s14_unresolved_slots_replay_after_distinguishing_add_on_trials():
    patch = ROOT / "progress-114-s14b.json"
    queue = M["read"](ROOT / "triage-114-s14b.json")
    assert queue["patch_sha256"] == M["sha"](patch)
    assert (queue["seats"], queue["names"]) == (290, 281)
    assert "ADAPALENE" in queue["records"] and "CABERGOLINE" not in queue["records"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue


def test_s15_every_two_partner_name_rechecked_including_negative_searches():
    patch = ROOT / "progress-114-s15b.json"
    queue = M["read"](ROOT / "triage-114-s15b.json")
    assert queue["patch_sha256"] == M["sha"](patch)
    assert (queue["seats"], queue["names"]) == (284, 275)
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue
    paths = (ROOT / "progress-114-s14b.json", patch, ROOT / "s15-receipts.json")
    doc = M["read"](ROOT / "last-partner-s15b.json")
    remaining = M["last_partner"](*paths, doc)
    assert len(remaining) == 7 and doc["records"].keys() - remaining.keys() == {
        "BIMATOPROST",
        "MINOXIDIL",
    }
    doc["records"]["RISDIPLAM"]["searches"]["s15-risdiplam-focus"] = []
    with pytest.raises(ValueError, match="false zero"):
        M["last_partner"](*paths, doc)


def test_s16_recheck_all_eleven_names_and_keep_search_leads_separate():
    patch = ROOT / "progress-114-s16b.json"
    queue = M["read"](ROOT / "triage-114-s16b.json")
    assert queue["patch_sha256"] == M["sha"](patch)
    assert (queue["seats"], queue["names"]) == (277, 268)
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue
    paths = (ROOT / "progress-114-s15b.json", patch, ROOT / "s16-receipts.json")
    doc = M["read"](ROOT / "last-partner-s16b.json")
    remaining = M["last_partner"](*paths, doc)
    assert len(remaining) == 9 and doc["records"].keys() - remaining.keys() == {
        "TESTOSTERONE",
        "AZATHIOPRINE",
    }
    del doc["records"]["DUTASTERIDE"]
    with pytest.raises(ValueError, match="Incomplete"):
        M["last_partner"](*paths, doc)


def test_s17_recheck_all_eleven_names_and_keep_search_leads_separate():
    patch = ROOT / "progress-114-s17b.json"
    queue = M["read"](ROOT / "triage-114-s17b.json")
    assert queue["patch_sha256"] == M["sha"](patch)
    assert (queue["seats"], queue["names"]) == (271, 262)
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue
    paths = (ROOT / "progress-114-s16b.json", patch, ROOT / "s17-receipts.json")
    doc = M["read"](ROOT / "last-partner-s17b.json")
    remaining = M["last_partner"](*paths, doc)
    assert len(remaining) == 8 and doc["records"].keys() - remaining.keys() == {
        "DUTASTERIDE",
        "SULPIRIDE",
        "RIVASTIGMINE",
    }
    del doc["records"]["DUTASTERIDE"]
    with pytest.raises(ValueError, match="Incomplete"):
        M["last_partner"](*paths, doc)


def test_s18_recheck_all_ten_names_and_keep_search_leads_separate():
    patch = ROOT / "progress-114-s18b.json"
    queue = M["read"](ROOT / "triage-114-s18b.json")
    assert queue["patch_sha256"] == M["sha"](patch)
    assert (queue["seats"], queue["names"]) == (267, 258)
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue
    paths = (ROOT / "progress-114-s17b.json", patch, ROOT / "s18-receipts.json")
    doc = M["read"](ROOT / "last-partner-s18b.json")
    remaining = M["last_partner"](*paths, doc)
    assert len(remaining) == 10 and remaining.keys() == doc["records"].keys()
    doc["records"]["SILODOSIN"]["searches"] = {"s18-clotrimazole": []}
    with pytest.raises(ValueError, match="false zero"):
        M["last_partner"](*paths, doc)


def test_s19_recheck_eleven_names_and_leave_ten_open():
    patch = ROOT / "progress-114-s19b.json"
    queue = M["read"](ROOT / "triage-114-s19b.json")
    assert queue["patch_sha256"] == M["sha"](patch)
    assert (queue["seats"], queue["names"]) == (264, 256)
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["queue"](patch, Path(cache)) == queue
    paths = (ROOT / "progress-114-s18b.json", patch, ROOT / "s19-receipts.json")
    doc = M["read"](ROOT / "last-partner-s19b.json")
    remaining = M["last_partner"](*paths, doc)
    assert len(remaining) == 10 and doc["records"].keys() - remaining.keys() == {
        "SULFAMETHOXAZOLE"
    }
    doc["records"]["SULFAMETHOXAZOLE"]["added"] = ["rifabutin"]
    with pytest.raises(ValueError):
        M["last_partner"](*paths, doc)


def test_s20_pool_across_queries_without_promoting_mentions():
    patch = ROOT / "progress-114-s20b.json"
    report = M["read"](ROOT / "sweep-114-s20b.json")
    paths = [ROOT / file for file in report["receipts"]]
    assert report["patch_sha256"] == M["sha"](patch)
    assert report["scope"] == "reading_leads_only"
    assert report["counts"] == {
        "searches": 1337,
        "hits": 14142,
        "pmids": 11359,
        "version_conflicts": 223,
        "candidate_pmids": 709,
        "candidate_names": 98,
    }
    pmids = [c["pmid"] for c in report["candidates"]]
    assert len(set(pmids)) == len(pmids) and not set(pmids) & report["conflicts"].keys()
    assert all(M["sha"](p) == report["receipts"][p.name] for p in paths)
    triage = M["read"](ROOT / "triage-114-s20b.json")
    assert (triage["seats"], triage["names"]) == (261, 253)
    assert {n for c in report["candidates"] for n in c["pairs"]} <= triage[
        "records"
    ].keys()
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["sweep"](patch, Path(cache), list(reversed(paths))) == report
        assert M["queue"](patch, Path(cache)) == triage
    notes = M["read"](ROOT / "last-partner-s20b.json")
    remaining = M["last_partner"](
        ROOT / "progress-114-s19b.json", patch, ROOT / "s20-receipts.json", notes
    )
    assert len(remaining) == 8 and notes["records"].keys() - remaining.keys() == {
        "OXYTOCIN",
        "TAMSULOSIN HCL",
    }


def test_sweep_quarantines_changed_pmid_and_rejects_changed_search(tmp_path):
    (tmp_path / "hits").mkdir()
    receipts = {}
    for key, abstract in [("a", "alpha"), ("b", "beta")]:
        source = tmp_path / "hits" / (key + ".json")
        source.write_text(json.dumps({"items": [{"pmid": "1", "abstract": abstract}]}))
        receipts[key] = {
            "id": key,
            "name": key,
            "sha256": M["sha"](source),
            "pmids": ["1"],
            "engine": "sdk",
        }
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    first.write_text(json.dumps(receipts))
    second.write_text(json.dumps({"c": {**receipts["a"], "name": "alias"}}))
    _, _, conflicts, counts = M["pooled_articles"]([first, second], tmp_path)
    assert counts["searches"] == 2 and len(conflicts["1"]) == 2
    second.write_text(json.dumps({"c": {**receipts["a"], "sha256": "0" * 64}}))
    with pytest.raises(ValueError, match="Changed receipt"):
        M["pooled_articles"]([first, second], tmp_path)
    source.write_text("{}")
    with pytest.raises(ValueError, match="Changed PubMed capture"):
        M["pooled_articles"]([first], tmp_path)


def test_s21_reused_receipt_does_not_double_count_searches():
    patch = ROOT / "progress-114-s21b.json"
    sweep = M["read"](ROOT / "sweep-114-s21b.json")
    paths = [ROOT / file for file in sweep["receipts"]]
    assert sweep["counts"]["searches"] == 1366
    assert sweep["counts"]["version_conflicts"] == 223
    assert len(sweep["candidates"]) == 582
    queue = M["read"](ROOT / "triage-114-s21b.json")
    assert (queue["seats"], queue["names"]) == (257, 249)
    notes = M["read"](ROOT / "last-partner-s21b.json")
    remaining = M["last_partner"](
        ROOT / "progress-114-s20b.json", patch, ROOT / "s21-receipts.json", notes
    )
    assert remaining.keys() == notes["records"].keys() and len(remaining) == 8
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["sweep"](patch, Path(cache), paths) == sweep
        assert M["queue"](patch, Path(cache)) == queue


def test_s22_split_only_exact_pairs_without_losing_another_arm():
    text = "same"
    import hashlib

    indexed = {("111", ("a", "b")): hashlib.sha256(text.encode()).hexdigest()}
    pending, prior = M["split_pairs"](
        {"B": {"a": "read_title_pair", "c": "read_abstract_pair"}},
        "111",
        {"abstract": text},
        indexed,
    )
    assert pending == {"B": {"c": "read_abstract_pair"}}
    assert prior == {"B": {"a": "same_abstract"}}
    assert M["split_pairs"](
        {"A": {"b": "read_title_pair"}}, "111", {"abstract": "changed"}, indexed
    )[1] == {"A": {"b": "recheck_capture"}}
    patch = ROOT / "progress-114-s22b.json"
    report = M["read"](ROOT / "sweep-114-s22b.json")
    assert report["counts"]["candidate_pmids"] == 570
    assert len(report["previously_reviewed"]) == 10
    assert report["counts"]["version_conflicts"] == 223
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        paths = [ROOT / file for file in report["receipts"]]
        assert M["sweep"](patch, Path(cache), paths, split_reviewed=True) == report
        assert M["queue"](patch, Path(cache)) == M["read"](
            ROOT / "triage-114-s22b.json"
        )
    notes = M["read"](ROOT / "last-partner-s22b.json")
    remaining = M["last_partner"](
        ROOT / "progress-114-s21b.json", patch, ROOT / "s22-receipts.json", notes
    )
    assert len(remaining) == 10 and notes["records"].keys() - remaining.keys() == {
        "NEOMYCIN"
    }


def test_s23_follow_all_previous_last_partners_and_leave_gaps():
    patch = ROOT / "progress-114-s23b.json"
    sweep = M["read"](ROOT / "sweep-114-s23b.json")
    notes = M["read"](ROOT / "last-partner-s23b.json")
    left = M["last_partner"](
        ROOT / "progress-114-s22b.json", patch, ROOT / "s23-receipts.json", notes
    )
    assert left.keys() == notes["records"].keys() and len(left) == 11
    assert sweep["counts"]["candidate_pmids"] == 483
    assert len(sweep["previously_reviewed"]) == 8
    queue = M["read"](ROOT / "triage-114-s23b.json")
    assert (queue["seats"], queue["names"]) == (249, 242)
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / f for f in sweep["receipts"]]
        assert M["sweep"](patch, Path(cache), files, split_reviewed=True) == sweep
        assert M["queue"](patch, Path(cache)) == queue


def test_s24_keeps_all_eleven_unresolved_and_replays_the_increment():
    patch = ROOT / "progress-114-s24b.json"
    notes = M["read"](ROOT / "last-partner-s24b.json")
    left = M["last_partner"](
        ROOT / "progress-114-s23b.json", patch, ROOT / "s24-receipts.json", notes
    )
    assert len(left) == 11 and left.keys() == notes["records"].keys()
    queue = M["read"](ROOT / "triage-114-s24b.json")
    assert (queue["seats"], queue["names"]) == (246, 239)
    sweep = M["read"](ROOT / "sweep-114-s24b.json")
    assert sweep["counts"]["candidate_pmids"] == 491
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        paths = [ROOT / file for file in sweep["receipts"]]
        assert M["sweep"](patch, Path(cache), paths, split_reviewed=True) == sweep
        assert M["queue"](patch, Path(cache)) == queue


def test_s25_backlog_replays_without_promoting_the_new_add_on():
    patch = ROOT / "progress-114-s25b.json"
    notes = M["read"](ROOT / "last-partner-s25b.json")
    left = M["last_partner"](
        ROOT / "progress-114-s24b.json", patch, ROOT / "s25-receipts.json", notes
    )
    assert len(left) == 11 and left.keys() == notes["records"].keys()
    queue = M["read"](ROOT / "triage-114-s25b.json")
    assert (queue["seats"], queue["names"]) == (241, 234)
    assert queue["records"]["MONTELUKAST (SODIUM)"]["needed"] == 1
    sweep = M["read"](ROOT / "sweep-114-s25b.json")
    assert sweep["counts"]["candidate_pmids"] == 467
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert M["sweep"](patch, Path(cache), files, split_reviewed=True) == sweep
        assert M["queue"](patch, Path(cache)) == queue


def test_s26_backlog_preserves_the_missing_salt_confirmation():
    patch = ROOT / "progress-114-s26b.json"
    notes = M["read"](ROOT / "last-partner-s26b.json")
    left = M["last_partner"](
        ROOT / "progress-114-s25b.json", patch, ROOT / "s26-receipts.json", notes
    )
    assert len(left) == 12 and left.keys() == notes["records"].keys()
    queue = M["read"](ROOT / "triage-114-s26b.json")
    assert (queue["seats"], queue["names"]) == (235, 231)
    assert queue["records"]["MONTELUKAST (SODIUM)"]["needed"] == 1
    sweep = M["read"](ROOT / "sweep-114-s26b.json")
    assert sweep["counts"]["candidate_pmids"] == 485
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert M["sweep"](patch, Path(cache), files, split_reviewed=True) == sweep
        assert M["queue"](patch, Path(cache)) == queue


def test_bucketed_matcher_keeps_exact_names_and_punctuation():
    row = {"after": {}, "held": {}}
    pattern = M["matcher"](
        dict.fromkeys(
            (
                "montelukast",
                "montelukast (sodium)",
                "mometasone furoate",
                "adenosine",
                "adenosine monophosphate",
            ),
            row,
        )
    )
    assert pattern.findall(
        "montelukast (sodium), adenosine monophosphate. mometasone furoate-like xadenosine"
    ) == ["montelukast (sodium)", "adenosine monophosphate"]


def test_s27_last_partner_needs_the_direct_amp_challenge():
    patch = ROOT / "progress-114-s27b.json"
    notes = M["read"](ROOT / "last-partner-s27b.json")
    left = M["last_partner"](
        ROOT / "progress-114-s26b.json", patch, ROOT / "s27-receipts.json", notes
    )
    assert len(left) == 11 and left.keys() == notes["records"].keys() - {
        "MONTELUKAST (SODIUM)"
    }
    queue = M["read"](ROOT / "triage-114-s27b.json")
    assert (queue["seats"], queue["names"]) == (229, 225)
    assert "MONTELUKAST (SODIUM)" not in queue["records"]
    sweep = M["read"](ROOT / "sweep-114-s27b.json")
    assert sweep["counts"]["candidate_pmids"] == 502
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert M["sweep"](patch, Path(cache), files, split_reviewed=True) == sweep
        assert M["queue"](patch, Path(cache)) == queue


def test_s28_reusing_a_prior_search_keeps_all_remaining_gaps():
    patch = ROOT / "progress-114-s28b.json"
    notes = M["read"](ROOT / "last-partner-s28b.json")
    remaining = M["last_partner"](
        ROOT / "progress-114-s27b.json", patch, ROOT / "s28-receipts.json", notes
    )
    assert len(remaining) == 11 and remaining.keys() == notes["records"].keys()
    queue = M["read"](ROOT / "triage-114-s28b.json")
    assert (queue["seats"], queue["names"]) == (223, 221)
    sweep = M["read"](ROOT / "sweep-114-s28b.json")
    assert sweep["counts"]["candidate_pmids"] == 514
    assert sweep["counts"]["searches"] == 1647
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert M["sweep"](patch, Path(cache), files, split_reviewed=True) == sweep
        assert M["queue"](patch, Path(cache)) == queue


def test_s29_new_partners_need_attributable_comparisons():
    patch = ROOT / "progress-114-s29b.json"
    notes = M["read"](ROOT / "last-partner-s29b.json")
    remaining = M["last_partner"](
        ROOT / "progress-114-s28b.json", patch, ROOT / "s29-receipts.json", notes
    )
    assert len(remaining) == 9 and notes["records"].keys() - remaining.keys() == {
        "CALCIUM GLUCONATE",
        "MOSAPRIDE",
    }
    queue = M["read"](ROOT / "triage-114-s29b.json")
    assert (queue["seats"], queue["names"]) == (218, 216)
    sweep = M["read"](ROOT / "sweep-114-s29b.json")
    assert sweep["counts"]["candidate_pmids"] == 513
    assert sweep["counts"]["searches"] == 1684
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert M["sweep"](patch, Path(cache), files, split_reviewed=True) == sweep
        assert M["queue"](patch, Path(cache)) == queue


def test_s30_review_retains_all_nine_gaps():
    patch = ROOT / "progress-114-s30b.json"
    notes = M["read"](ROOT / "last-partner-s30b.json")
    remaining = M["last_partner"](
        ROOT / "progress-114-s29b.json", patch, ROOT / "s30-receipts.json", notes
    )
    assert len(remaining) == 9 and remaining.keys() == notes["records"].keys()
    queue = M["read"](ROOT / "triage-114-s30b.json")
    assert (queue["seats"], queue["names"]) == (215, 213)
    sweep = M["read"](ROOT / "sweep-114-s30b.json")
    assert sweep["counts"]["candidate_pmids"] == 521
    assert sweep["counts"]["searches"] == 1717
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert M["sweep"](patch, Path(cache), files, split_reviewed=True) == sweep
        assert M["queue"](patch, Path(cache)) == queue


def test_s31_review_retains_all_nine_gaps():
    patch = ROOT / "progress-114-s31b.json"
    notes = M["read"](ROOT / "last-partner-s31b.json")
    remaining = M["last_partner"](
        ROOT / "progress-114-s30b.json", patch, ROOT / "s31-receipts.json", notes
    )
    assert len(remaining) == 9 and remaining.keys() == notes["records"].keys()
    queue = M["read"](ROOT / "triage-114-s31b.json")
    assert (queue["seats"], queue["names"]) == (213, 211)
    sweep = M["read"](ROOT / "sweep-114-s31b.json")
    assert sweep["counts"]["candidate_pmids"] == 523
    assert sweep["counts"]["searches"] == 1749
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert M["sweep"](patch, Path(cache), files, split_reviewed=True) == sweep
        assert M["queue"](patch, Path(cache)) == queue


def test_s32_review_retains_all_nine_gaps():
    patch = ROOT / "progress-114-s32b.json"
    notes = M["read"](ROOT / "last-partner-s32b.json")
    remaining = M["last_partner"](
        ROOT / "progress-114-s31b.json", patch, ROOT / "s32-receipts.json", notes
    )
    assert len(remaining) == 9 and remaining.keys() == notes["records"].keys()
    queue = M["read"](ROOT / "triage-114-s32b.json")
    assert (queue["seats"], queue["names"]) == (212, 210)
    sweep = M["read"](ROOT / "sweep-114-s32b.json")
    assert sweep["counts"]["candidate_pmids"] == 556
    assert sweep["counts"]["searches"] == 1789
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert M["sweep"](patch, Path(cache), files, split_reviewed=True) == sweep
        assert M["queue"](patch, Path(cache)) == queue


def test_s33_review_adds_cefixime_and_retains_ten_gaps():
    patch = ROOT / "progress-114-s33b.json"
    notes = M["read"](ROOT / "last-partner-s33b.json")
    remaining = M["last_partner"](
        ROOT / "progress-114-s32b.json", patch, ROOT / "s33-receipts.json", notes
    )
    assert len(remaining) == 10 and remaining.keys() == notes["records"].keys() - {
        "CEFIXIME"
    }
    queue = M["read"](ROOT / "triage-114-s33b.json")
    assert (queue["seats"], queue["names"]) == (209, 207)
    sweep = M["read"](ROOT / "sweep-114-s33b.json")
    assert sweep["counts"]["candidate_pmids"] == 568
    assert sweep["counts"]["searches"] == 1832
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert M["sweep"](patch, Path(cache), files, split_reviewed=True) == sweep
        assert M["queue"](patch, Path(cache)) == queue


def test_s34_rechecks_all_eleven_without_promoting_a_candidate():
    patch = ROOT / "progress-114-s34b.json"
    notes = M["read"](ROOT / "last-partner-s34b.json")
    remaining = M["last_partner"](
        ROOT / "progress-114-s33b.json", patch, ROOT / "s34-receipts.json", notes
    )
    assert len(remaining) == 11 and remaining.keys() == notes["records"].keys()
    queue = M["read"](ROOT / "triage-114-s34b.json")
    assert (queue["seats"], queue["names"]) == (207, 205)
    sweep = M["read"](ROOT / "sweep-114-s34b.json")
    assert sweep["counts"]["candidate_pmids"] == 635
    assert sweep["counts"]["searches"] == 1909
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert M["sweep"](patch, Path(cache), files, split_reviewed=True) == sweep
        assert M["queue"](patch, Path(cache)) == queue


def test_challenge_leads_need_same_sentence_and_are_opt_in():
    row = {"after": {}, "held": {}}
    pattern = M["matcher"]({"histamine": row, "hydrocortisone": row})

    def find(text, enabled=True):
        article = {"abstract": text, "title": "Local activity"}
        return M["leads"]("hydrocortisone", row, article, pattern, challenges=enabled)

    text = "Hydrocortisone inhibited the response to histamine challenge."
    assert find(text) == {"histamine": "read_challenge_pair"}
    assert not find(text, False)
    assert not find("Hydrocortisone inhibited the response. Histamine challenge.")
    assert not find("Hydrocortisone and histamine challenge.")
    assert not find(text + " In vitro experiments.")


def test_s35_challenge_replay_preserves_unverified_pairs():
    patch = ROOT / "progress-114-s35b.json"
    notes = M["read"](ROOT / "last-partner-s35b.json")
    remaining = M["last_partner"](
        ROOT / "progress-114-s34b.json", patch, ROOT / "s35-receipts.json", notes
    )
    assert len(remaining) == 12
    assert notes["records"].keys() - remaining.keys() == {"CLOBETASOL PROPIONATE"}
    queue = M["read"](ROOT / "triage-114-s35b.json")
    assert (queue["seats"], queue["names"]) == (206, 204)
    sweep = M["read"](ROOT / "sweep-114-s35b.json")
    assert sweep["include_challenges"] and sweep["counts"]["candidate_pmids"] == 709
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == queue


def test_s36_challenge_replay_preserves_unverified_pairs():
    patch = ROOT / "progress-114-s36b.json"
    notes = M["read"](ROOT / "last-partner-s36b.json")
    remaining = M["last_partner"](
        ROOT / "progress-114-s35b.json", patch, ROOT / "s36-receipts.json", notes
    )
    assert len(remaining) == 12
    assert notes["records"].keys() == remaining.keys()
    queue = M["read"](ROOT / "triage-114-s36b.json")
    assert (queue["seats"], queue["names"]) == (205, 203)
    sweep = M["read"](ROOT / "sweep-114-s36b.json")
    assert sweep["include_challenges"] and sweep["counts"]["candidate_pmids"] == 736
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == queue


def test_s37_challenge_replay_preserves_unverified_pairs():
    patch = ROOT / "progress-114-s37b.json"
    notes = M["read"](ROOT / "last-partner-s37b.json")
    remaining = M["last_partner"](
        ROOT / "progress-114-s36b.json", patch, ROOT / "s37-receipts.json", notes
    )
    assert len(remaining) == 12
    assert notes["records"].keys() == remaining.keys()
    queue = M["read"](ROOT / "triage-114-s37b.json")
    assert (queue["seats"], queue["names"]) == (204, 202)
    sweep = M["read"](ROOT / "sweep-114-s37b.json")
    assert sweep["include_challenges"] and sweep["counts"]["candidate_pmids"] == 752
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == queue


def test_s38_replay_keeps_candidates_separate_from_coverage():
    patch = ROOT / "progress-114-s38b.json"
    queue = M["read"](ROOT / "triage-114-s38b.json")
    assert (queue["seats"], queue["names"]) == (203, 201)
    sweep = M["read"](ROOT / "sweep-114-s38b.json")
    assert sweep["counts"]["candidate_pmids"] == 771
    assert sweep["counts"]["version_conflicts"] == 225
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == queue


def test_reading_changes_compare_arms_and_reject_drift(tmp_path):
    previous = tmp_path / "earlier.json"
    first = {
        "scope": "reading_leads_only",
        "through": "first",
        "receipts": {"one": "digest"},
        "conflicts": {},
        "counts": {"candidate_pmids": 1},
        "candidates": [
            {
                "pmid": "7",
                "pairs": {
                    "A": {
                        "b": "read_title_pair",
                        "c": "read_abstract_pair",
                        "d": "read_title_pair",
                    }
                },
            }
        ],
    }
    previous.write_text(json.dumps(first))
    now = first | {
        "through": "next",
        "patch_sha256": "nextsha",
        "receipts": {"one": "digest", "two": "digest2"},
        "candidates": [
            {
                "pmid": "7",
                "pairs": {
                    "A": {
                        "b": "read_title_pair",
                        "c": "read_title_pair",
                        "e": "read_challenge_pair",
                    }
                },
            }
        ],
    }
    delta = M["reading_changes"](previous, now)
    assert delta["counts"] == {
        "added": 1,
        "removed": 1,
        "reclassified": 1,
        "unchanged": 1,
    }
    assert [r["partner"] for r in delta["changes"]] == ["c", "d", "e"]
    assert delta["scope"] == "reading_changes_only" and delta["sources_added"] == [
        "two"
    ]
    for bad in [
        {"receipts": {"one": "other"}},
        {"conflicts": {"7": {}}},
        {"include_challenges": True},
        {"candidates": []},
        {"previously_reviewed": []},
        {"candidates": now["candidates"] * 2},
    ]:
        with pytest.raises(ValueError):
            M["reading_changes"](previous, now | bad)


def test_s39_previous_sweep_and_delta_replay():
    patch = ROOT / "progress-114-s39b.json"
    queue = M["read"](ROOT / "triage-114-s39b.json")
    sweep = M["read"](ROOT / "sweep-114-s39b.json")
    changes = M["read"](ROOT / "reading-changes-s39b.json")
    assert M["reading_changes"](ROOT / "sweep-114-s38b.json", sweep) == changes
    assert changes["sources_added"] == ["s39-receipts.json"]
    pending = M["last_partner"](
        ROOT / "progress-114-s38b.json",
        patch,
        ROOT / "s39-receipts.json",
        M["read"](ROOT / "last-partner-s39b.json"),
    )
    assert len(pending) == 11 and "PRAMIPEXOLE" not in pending
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == queue


def test_s41_replay_reading_delta_with_replaced_queries():
    patch = ROOT / "progress-114-s41b.json"
    sweep = M["read"](ROOT / "sweep-114-s41b.json")
    changes = M["read"](ROOT / "reading-changes-s41b.json")
    assert M["reading_changes"](ROOT / "sweep-114-s39b.json", sweep) == changes
    assert changes["sources_added"] == ["s41-receipts.json"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == M["read"](
            ROOT / "triage-114-s41b.json"
        )


def test_s42_follow_ups_preserve_all_shortfalls():
    patch = ROOT / "progress-114-s42b.json"
    pending = M["last_partner"](
        ROOT / "progress-114-s41b.json",
        patch,
        ROOT / "s42-receipts.json",
        M["read"](ROOT / "last-partner-s42b.json"),
    )
    assert len(pending) == 12 and "GRISEOFULVIN" in pending
    sweep = M["read"](ROOT / "sweep-114-s42b.json")
    changes = M["read"](ROOT / "reading-changes-s42b.json")
    assert M["reading_changes"](ROOT / "sweep-114-s41b.json", sweep) == changes
    assert changes["sources_added"] == ["s42-receipts.json"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == M["read"](
            ROOT / "triage-114-s42b.json"
        )


def test_s43_reading_changes_are_replayable():
    patch = ROOT / "progress-114-s43b.json"
    sweep = M["read"](ROOT / "sweep-114-s43b.json")
    changes = M["read"](ROOT / "reading-changes-s43b.json")
    assert M["reading_changes"](ROOT / "sweep-114-s42b.json", sweep) == changes
    assert changes["sources_added"] == ["s43-receipts.json"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == M["read"](
            ROOT / "triage-114-s43b.json"
        )


def test_s44_reading_changes_are_replayable():
    patch = ROOT / "progress-114-s44b.json"
    sweep = M["read"](ROOT / "sweep-114-s44b.json")
    changes = M["read"](ROOT / "reading-changes-s44b.json")
    assert M["reading_changes"](ROOT / "sweep-114-s43b.json", sweep) == changes
    assert changes["sources_added"] == ["s44-receipts.json"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == M["read"](
            ROOT / "triage-114-s44b.json"
        )


def test_s45_reading_changes_are_replayable():
    patch = ROOT / "progress-114-s45b.json"
    sweep = M["read"](ROOT / "sweep-114-s45b.json")
    changes = M["read"](ROOT / "reading-changes-s45b.json")
    assert M["reading_changes"](ROOT / "sweep-114-s44b.json", sweep) == changes
    assert changes["sources_added"] == ["s45-receipts.json"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == M["read"](
            ROOT / "triage-114-s45b.json"
        )


def test_s46_reading_changes_are_replayable():
    patch = ROOT / "progress-114-s46b.json"
    sweep = M["read"](ROOT / "sweep-114-s46b.json")
    changes = M["read"](ROOT / "reading-changes-s46b.json")
    assert M["reading_changes"](ROOT / "sweep-114-s45b.json", sweep) == changes
    assert changes["sources_added"] == ["s46-receipts.json"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == M["read"](
            ROOT / "triage-114-s46b.json"
        )


def test_s47_reading_changes_are_replayable():
    patch = ROOT / "progress-114-s47b.json"
    sweep = M["read"](ROOT / "sweep-114-s47b.json")
    changes = M["read"](ROOT / "reading-changes-s47b.json")
    assert M["reading_changes"](ROOT / "sweep-114-s46b.json", sweep) == changes
    assert changes["sources_added"] == ["s47-receipts.json"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == M["read"](
            ROOT / "triage-114-s47b.json"
        )


def test_s48_reading_changes_are_replayable():
    patch = ROOT / "progress-114-s48b.json"
    sweep = M["read"](ROOT / "sweep-114-s48b.json")
    changes = M["read"](ROOT / "reading-changes-s48b.json")
    assert M["reading_changes"](ROOT / "sweep-114-s47b.json", sweep) == changes
    assert changes["sources_added"] == ["s48-receipts.json"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == M["read"](
            ROOT / "triage-114-s48b.json"
        )


def test_s49_reading_changes_are_replayable():
    patch = ROOT / "progress-114-s49b.json"
    sweep = M["read"](ROOT / "sweep-114-s49b.json")
    changes = M["read"](ROOT / "reading-changes-s49b.json")
    assert M["reading_changes"](ROOT / "sweep-114-s48b.json", sweep) == changes
    assert changes["sources_added"] == ["s49-receipts.json"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == M["read"](
            ROOT / "triage-114-s49b.json"
        )


def test_s51_reading_changes_are_replayable():
    patch = ROOT / "progress-114-s51b.json"
    sweep = M["read"](ROOT / "sweep-114-s51b.json")
    changes = M["read"](ROOT / "reading-changes-s51b.json")
    assert M["reading_changes"](ROOT / "sweep-114-s49b.json", sweep) == changes
    assert changes["sources_added"] == ["s50-receipts.json", "s51-receipts.json"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == M["read"](
            ROOT / "triage-114-s51b.json"
        )


def test_s52_reading_changes_are_replayable():
    patch = ROOT / "progress-114-s52b.json"
    sweep = M["read"](ROOT / "sweep-114-s52b.json")
    changes = M["read"](ROOT / "reading-changes-s52b.json")
    assert M["reading_changes"](ROOT / "sweep-114-s51b.json", sweep) == changes
    assert changes["sources_added"] == ["s52-receipts.json"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == M["read"](
            ROOT / "triage-114-s52b.json"
        )


def test_s53_reading_changes_are_replayable():
    patch = ROOT / "progress-114-s53b.json"
    sweep = M["read"](ROOT / "sweep-114-s53b.json")
    changes = M["read"](ROOT / "reading-changes-s53b.json")
    assert M["reading_changes"](ROOT / "sweep-114-s52b.json", sweep) == changes
    assert changes["sources_added"] == ["s53-receipts.json"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == M["read"](
            ROOT / "triage-114-s53b.json"
        )


def test_s54_reading_changes_are_replayable():
    patch = ROOT / "progress-114-s54b.json"
    sweep = M["read"](ROOT / "sweep-114-s54b.json")
    changes = M["read"](ROOT / "reading-changes-s54b.json")
    assert M["reading_changes"](ROOT / "sweep-114-s53b.json", sweep) == changes
    assert changes["sources_added"] == ["s54-receipts.json"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        files = [ROOT / file for file in sweep["receipts"]]
        assert (
            M["sweep"](patch, Path(cache), files, split_reviewed=True, challenges=True)
            == sweep
        )
        assert M["queue"](patch, Path(cache)) == M["read"](
            ROOT / "triage-114-s54b.json"
        )
