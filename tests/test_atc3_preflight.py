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


def test_case_index_is_a_prompt_to_read_not_a_trial_classification():
    hint = M["case_trial_hint"]
    assert hint({"publication_types": ["Clinical Trial"]}) is None
    assert (
        hint(
            {
                "publication_types": ["Case Reports"],
                "abstract": "Randomised trials are lacking.",
            }
        )
        == "text_only"
    )
    assert (
        hint({"publication_types": ["Case Reports", "Clinical Trial, Phase II"]})
        == "mixed_index"
    )
    assert hint({"publication_types": ["Case Reports"]}) is None


def test_participant_counts_join_on_id_and_stop_on_bad_denominators():
    counts = M["participant_counts"]
    rows = [{"groupId": "b", "value": "4"}, {"groupId": "a", "value": "1"}]
    denoms = [{"groupId": "a", "value": "3"}, {"groupId": "b", "value": "7"}]
    result = {
        "reportingStatus": "POSTED",
        "paramType": "COUNT_OF_PARTICIPANTS",
        "unitOfMeasure": "Participants",
        "timeFrame": "Day 8",
        "groups": [{"id": "a", "title": "A"}, {"id": "b", "title": "B"}],
        "denoms": [{"units": "Participants", "counts": denoms}],
        "classes": [{"categories": [{"measurements": rows}]}],
    }
    assert counts(result)["arms"]["b"] == {"name": "B", "events": 4, "n": 7}
    for bad in [
        denoms[:1],
        denoms + denoms[:1],
        [denoms[0], {"groupId": "b", "value": "3"}],
        [denoms[0], {"groupId": "c", "value": "5"}],
    ]:
        with pytest.raises(ValueError):
            counts({**result, "denoms": [{"units": "Participants", "counts": bad}]})
    for bad_ids in (["a", "a"], ["a", "c"]):
        with pytest.raises(ValueError):
            counts({**result, "analyses": [{"groupIds": bad_ids}]})
    with pytest.raises(ValueError):
        counts({**result, "classes": result["classes"] * 2})


def test_s94_case_trial_review_and_registry_results():
    path = D / "s94-preflight.json"
    screen = read(path)
    report = read(D / "s94-review.json")
    assert report["preflight_sha256"] == M["sha"](path)
    assert not (report["credit"] or report["clinical_transfer"])
    assert screen["counts"]["pmids"] == 1411 and screen["counts"]["repeated"] == 464
    hints = screen["case_trial_hints"]
    assert {p: r["reason"] for p, r in hints.items()} == {
        "16921410": "text_only",
        "40787531": "text_only",
        "42961161": "text_only",
        "39606177": "mixed_index",
    }
    assert all(
        not row["credit"] and row["holds"] == screen["records"][pid]["holds"]
        for pid, row in hints.items()
    )
    assert set(report["records"]) == set(report["access"]) | set(hints)
    assert all(v["next_step"] and v["basis"] for v in report["records"].values())
    trial = report["registry"]["NCT03885011"]
    assert (
        trial["registered"]["count"] == 166 and sum(trial["paper_pp"].values()) == 160
    )
    assert [sum(v["n"] for v in o["arms"].values()) for o in trial["outcomes"]] == [
        157,
        156,
    ]
    day15 = trial["outcomes"][1]
    assert [(r["events"], r["n"]) for r in day15["arms"].values()] == [
        (22, 51),
        (23, 49),
        (9, 56),
    ]
    assert [r["groupIds"] for r in day15["comparisons"]] == [
        ["OG000", "OG002"],
        ["OG001", "OG002"],
    ]
    if not (base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")):
        return
    cache = Path(base)
    assert M["replay"](cache, path) == screen
    methods = runpy.run_path(str(ROOT / "scripts/atc3_methods.py"))
    files = [r["file"] for rows in report["access"].values() for r in rows]
    assert methods["cached_responses"](cache / "review", files) == report["access"]
    for nct, entry in report["registry"].items():
        source = cache / f"s94-{nct}.raw"
        assert M["sha"](source) == entry["sha256"]
        data = read(source)
        p = data["protocolSection"]
        assert p["identificationModule"]["nctId"] == nct
        assert p["designModule"]["enrollmentInfo"] == entry["registered"]
        assert (
            p["designModule"]["designInfo"]["allocation"]
            == entry["allocation"]
            == "RANDOMIZED"
        )
        assert [r["label"] for r in p["armsInterventionsModule"]["armGroups"]] == entry[
            "arms"
        ]
        if "outcomes" in entry:
            assert [
                M["participant_counts"](o)
                for o in data["resultsSection"]["outcomeMeasuresModule"][
                    "outcomeMeasures"
                ]
                if o["type"] == "PRIMARY"
            ] == entry["outcomes"]
        pid = entry["pmid"]
        artifact = report["artifacts"][pid]
        f = cache / "review" / artifact["file"]
        assert M["sha"](f) == artifact["sha256"]
        blob = read(f)
        assert blob["success"] and not blob["truncated"]
        body = json.loads(blob["content"])
        assert body["identifiers"]["pmid"] == pid
        assert body["identifiers"]["pmcid"] == artifact["pmc"]
        assert nct in body["content"] and len(body["content"]) == artifact["characters"]


def test_cases_against_separate_trials_require_human_index_and_whole_words():
    match = M["case_comparisons"]
    papers = {
        "1": {
            "publication_types": ["Case Reports"],
            "mesh_terms": ["Humans", "Drug Interactions", "Warfarin", "Ubiquinone"],
            "abstract": "warfarin",
        },
        "2": {
            "publication_types": ["Randomized Controlled Trial"],
            "mesh_terms": ["Humans", "Warfarin", "Ubiquinone"],
            "abstract": "WARFARIN.",
        },
    }
    rows = {pid: {"abstract_sha256": "hash", "holds": []} for pid in papers}
    (pair,) = match(papers, rows)
    assert pair["case"] == "1" and pair["trial"] == "2"
    assert pair["shared_literals"] == ["warfarin"]
    assert not pair["credit"] and not pair["clinical_transfer"]
    for change in [
        {"abstract": "warfarinoid"},
        {"mesh_terms": ["Humans", "Warfarin"]},
        {"mesh_terms": ["Animals", "Warfarin", "Ubiquinone"]},
        {"publication_types": ["Case Reports", "Clinical Trial"]},
    ]:
        assert not match({**papers, "2": {**papers["2"], **change}}, rows)
    for pid in papers:
        for change in [{"abstract_sha256": None}, {"holds": ["check_title"]}]:
            assert not match(papers, {**rows, pid: {**rows[pid], **change}})


def test_t05_shared_terms_do_not_establish_administration_or_resolve_conflicts():
    preflight = D / "t05all-preflight.json"
    report = read(preflight)
    access = read(D / "t05-access.json")
    receipts = D / "t05all-receipts.json"
    assert (
        access["receipts_sha256"]
        == report["inputs"][receipts.name]
        == M["sha"](receipts)
    )
    assert report["counts"]["pmids"] == 1274 and report["actions"]["quarantine"] == 4
    pairs = report["case_comparisons"]
    assert len(pairs) == 21 and not report["credit"] and not report["clinical_transfer"]
    assert all(not p["credit"] and not p["clinical_transfer"] for p in pairs)
    assert sum(p["case"] == "19778232" for p in pairs) == 19
    assert {(p["case"], p["trial"]) for p in pairs if p["case"] != "19778232"} == {
        ("9621803", "12772396"),
        ("26968599", "19366850"),
    }
    rows = access["studies"]
    assert len(rows) == 9 and rows["3899678"]["access"] == "notice"
    assert all(num in rows["18487480"]["basis"] for num in ("±0.09", "±0.9"))
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert M["replay"](cache, preflight) == report
        for pid, row in rows.items():
            path = cache / "review" / f"t05-full-{pid}.json"
            assert M["sha"](path) == row["response_sha256"]
        body = read(cache / "review" / "t05-full-18487480.json")["content"]
        assert "−3.4 ± 0.9 mmHg" in body
        article = next(
            i
            for i in read(cache / "hits" / "t05-coqa.json")["items"]
            if i["pmid"] == "18487480"
        )
        assert "-3.4 +/- 0.09 mmHg" in article["abstract"]


def test_t05b_source_spelling_and_conditions_are_not_extra_partners():
    preflight = D / "t05all-preflight.json"
    gate = read(preflight)
    for tag in ("t05a", "t05b"):
        batch = read(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{tag}.json")
        for decision in batch["decisions"]:
            M["check_selection"](gate, decision)
    change = read(D / "progress-114-t05b.json")
    assert change["counts"]["seats"]["after"] == {"at_least_1": 330, "at_least_3": 305}
    evidence = change["evidence"]["UBIDECARENONE"]
    assert evidence["after"] == {"doxorubicin": ["41261512"], "insulin": ["10220205"]}
    assert set(evidence["held"]) == {"warfarin", "fenofibrate"}
    match = evidence["name_match"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        hits = Path(folder) / "hits"
        for source, term, pid, digest in [
            (
                "t05-war",
                match["abstract_term"],
                match["pmid"],
                match["abstract_sha256"],
            ),
            (
                "t05-coqa",
                match["synonym"],
                match["synonym_pmid"],
                match["synonym_sha256"],
            ),
        ]:
            row = next(
                r for r in read(hits / (source + ".json"))["items"] if r["pmid"] == pid
            )
            assert term in row["abstract"].casefold()
            assert gate["records"][pid]["abstract_sha256"] == digest


def test_t49_therapeutic_correction_is_scoped_and_not_a_notice_bypass():
    path = D / "t49-preflight.json"
    gate = read(path)
    item = gate["records"]["15481"]
    assert item["action"] == "quarantine"
    assert item["holds"] == ["check_title", "prior_alert"]
    assert not gate["title_review"]["clinical_transfer"]
    (decision,) = read(ROOT / "src/pharmacy_mcp/data/ddi_batches/20270101-t49b.json")[
        "decisions"
    ]
    M["check_selection"](gate, decision)
    for change in (
        {"pair": ["nicergoline", "adrenaline"]},
        {"searches": []},
        {"findings": [{**decision["findings"][0], "endpoint": "bleeding"}]},
    ):
        with pytest.raises(ValueError):
            M["check_selection"](gate, {**decision, **change})
    for change in ("omitted", "hold", "forged"):
        altered = read(path)
        if change == "omitted":
            del altered["title_review"]
        elif change == "hold":
            altered["records"]["15481"]["holds"].append("retracted")
        else:
            altered["title_review"]["basis"] = "forged"
        with pytest.raises(ValueError):
            M["check_selection"](altered, decision)
    assert read(D / "progress-114-t49b.json")["counts"]["seats"]["after"] == {
        "at_least_1": 332,
        "at_least_3": 314,
    }
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay"](Path(folder), path) == gate


def test_t93_two_one_short_seats_separate_periods_from_combinations():
    report = read(D / "t93-screen.json")
    gate = read(D / "t93-preflight.json")
    assert report["through"] == gate["through"] == "20270102-t91b"
    assert not report["credit"] and not report["clinical_transfer"]
    for name, digest in report["inputs"].items():
        assert M["sha"](D / name) == digest
    ids = [p for g in report["groups"].values() for p in g["pmids"]]
    assert sorted(ids) == sorted(gate["records"]) and len(ids) == 66
    assert len(report["new_pmids"]) == 21
    assert report["new_pmids"] == sorted(
        pid for pid, row in gate["records"].items() if not row["previous"]
    )
    assert sorted(report["groups"]["missing"]["pmids"]) == sorted(
        pid for pid, row in gate["records"].items() if not row["abstract_sha256"]
    )
    challenge = report["challenge"]
    assert challenge["salt"] is None and not challenge["credit"]
    assert (
        challenge["abstract_sha256"]
        == gate["records"][challenge["pmid"]]["abstract_sha256"]
    )
    assert not challenge["pointwise_significant"]
    assert challenge["auc_significance_vs_placebo"] == {
        "levocetirizine": "not_significant",
        "rupatadine": "p<0.05",
    }
    progress = read(D / "progress-114-t91b.json")["evidence"]
    assert len(progress["LEVOCETIRIZINE DIHYDROCHLORIDE"]["after"]) == 2
    assert set(progress["FUSIDIC ACID"]["held"]) == {"diltiazem", "rifampin"}
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base)
        assert M["replay"](cache, D / "t93-preflight.json") == gate
        cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        stats = cli["replay_intake"](
            cache / "hits", read(D / "t93-intake.json"), read(D / "t93-receipts.json")
        )
        assert stats["ready"] == 4 and stats["excluded"] == 0
        replay = runpy.run_path(str(ROOT / "scripts/atc3_protocol_replay.py"))
        rows = replay["body"](
            cache, challenge["pmid"], challenge, challenge["xml_sha256"], {}
        )
        terms = {
            8: ["Twenty subjects", "10 HV", "10 SAR"],
            10: ["10 mg", "20 mg", "15 days"],
            11: ["20, 40, and 80", "4% ethanol"],
            13: ["30 to 240 minutes"],
            16: ["23%", "73%", "non-statistically significant"],
            19: ["no differences"],
        }
        assert sorted(terms) == challenge["body_paragraphs"]
        for i, anchors in terms.items():
            replay["locate"](rows[str(i)], anchors)


def test_arm_hints_only_prioritize_verified_other_reading():
    text = "Volunteers received agents alone or in combination."
    article = {"title": "Study", "abstract": text}
    digest = M["hashlib"].sha256(text.encode()).hexdigest()
    row = {"holds": [], "action": "read_other", "abstract_sha256": digest}
    hints = M["arm_hints"]
    assert hints({"1": article}, {"1": row}) == {
        "1": {
            "field": "abstract",
            "cue": [27, 32],
            "joint": [36, 50],
            "reason": "single_and_joint",
            "credit": False,
        }
    }
    for change in (
        {"holds": ["version_conflict"]},
        {"action": "check_species"},
        {"abstract_sha256": None},
        {"action": "quarantine"},
    ):
        assert not hints({"1": article}, {"1": {**row, **change}})
    for change in (
        {"abstract": text + "!"},
        {"abstract": ""},
        {"mesh_terms": ["Animals", "Humans"]},
        {"publication_types": ["Review"]},
        {"publication_types": ["Case Reports"]},
    ):
        assert not hints({"1": {**article, **change}}, {"1": row})


def test_t96_locates_tolerability_study_without_upgrading_weak_controls():
    path = D / "t96-preflight.json"
    report = read(path)
    original = read(D / "t95-preflight.json")
    assert report["counts"]["new_searches"] == 0
    assert report["counts"]["reused_searches"] == 8
    assert report["records"] == original["records"]
    assert len(report["arm_hints"]) == 10
    assert report["arm_hints"]["2971498"]["field"] == "title"
    assert report["arm_hints"]["10759665"]["reason"] == "multiple_arms"
    for pid, hint in report["arm_hints"].items():
        assert not hint["credit"] and report["records"][pid]["action"] == "read_other"
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay"](Path(base), path) == report


def test_species_mentions_route_mixed_populations_without_clinical_inference():
    text = "Patients received agents alone or in combination after piglet studies."
    row = {
        "action": "read_other",
        "holds": [],
        "abstract_sha256": M["hashlib"].sha256(text.encode()).hexdigest(),
    }
    article = {"title": "Dog studies", "abstract": text, "mesh_terms": ["Humans"]}
    hints = M["species_hints"]
    mixed = hints({"1": article}, {"1": row})["1"]
    assert mixed["human_index"] and not mixed["animal_index"] and not mixed["credit"]
    assert mixed["mentions"]["title"] == [0, 3]
    assert text[slice(*mixed["mentions"]["abstract"])] == "piglet"
    for change in (
        {"holds": ["conflict"]},
        {"action": "quarantine"},
        {"abstract_sha256": None},
    ):
        assert not hints({"1": article}, {"1": {**row, **change}})
    for abstract in ("Subjects in a trial", "Participants in a category"):
        current = {
            **row,
            "abstract_sha256": M["hashlib"].sha256(abstract.encode()).hexdigest(),
        }
        assert not hints({"1": {"abstract": abstract}}, {"1": current})
        indexed = hints(
            {"1": {"abstract": abstract, "mesh_terms": ["Animals", "Humans"]}},
            {"1": current},
        )["1"]
        assert (
            indexed["human_index"]
            and indexed["animal_index"]
            and not indexed["mentions"]
        )


def test_u02_screen_preserves_version_conflict_and_deduplicates_hits():
    path = D / "u02-preflight.json"
    screen = read(path)
    assert screen["counts"]["pmids"] == 184
    assert screen["counts"]["repeated"] == 103
    assert screen["records"]["33478218"]["holds"] == ["version_conflict"]
    assert (
        "33478218" not in screen["species_hints"]
        and "33478218" not in screen["arm_hints"]
    )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay"](Path(folder), path) == screen


def test_experiment_context_preserves_animal_and_laboratory_warnings():
    import hashlib

    texts = [
        "in vitro fertilization",
        "<i>in vitro</i> fertilisation",
        "in vitro fertilization in mice",
        "in vitro fertilization and in vitro assays",
    ]
    papers = {str(i): {"title": "", "abstract": t} for i, t in enumerate(texts)}
    rows = {
        k: {
            "action": "check_species",
            "holds": [],
            "abstract_sha256": hashlib.sha256(a["abstract"].encode()).hexdigest(),
        }
        for k, a in papers.items()
    }
    hints = M["experiment_context"](papers, rows)
    assert hints["groups"] == {
        "check_fertility_context": ["0", "1"],
        "check_species": ["2"],
        "check_experimental_context": ["3"],
    }
    assert not hints["credit"] and not hints["clinical_transfer"]
    papers["0"]["abstract"] = "another version"
    with pytest.raises(ValueError, match="Changed experiment"):
        M["experiment_context"](papers, rows)


def test_u44_species_hints_never_clear_a_hold():
    pre = read(D / "u44-preflight.json")
    ids = pre["experiment_context"]["groups"]["check_fertility_context"]
    assert ids == ["28993395", "29445356", "37174760", "38283030"]
    assert all(pre["records"][p]["action"] == "check_species" for p in ids)
    assert {p for p, r in pre["records"].items() if r["holds"]} == {
        "23508064",
        "28565829",
        "32886690",
    }
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        for tag in ("u44", "u44id"):
            M["replay"](Path(folder), D / f"{tag}-preflight.json")


def test_review_hints_keep_original_holds_and_avoid_infix_keywords():
    papers = {
        "1": {
            "title": "Review: cough challenge",
            "publication_types": ["Journal Article"],
        },
        "2": {"title": "Retrospective review of patient charts"},
        "3": {"publication_types": ["Comparative Study", "Review"]},
        "4": {"publication_types": ["Systematic Review"]},
    }
    rows = {key: {"action": "read_other", "holds": []} for key in papers}
    rows["4"]["holds"].append("version_conflict")
    hints = M["review_hints"](papers, rows)
    assert hints.keys() == {"1", "3"}
    assert hints["1"]["title_prefix"] and not hints["1"]["types"]
    assert hints["3"]["types"] == ["Review"]
    assert all(not v["credit"] and not v["clinical_transfer"] for v in hints.values())
    assert rows["4"]["holds"] == ["version_conflict"]


def test_u50_review_hints_resolve_all_four_control_cues_to_reading_only():
    doc = read(D / "u50-preflight.json")
    assert len(doc["review_hints"]) == 24
    controls = {
        pid
        for pid, row in doc["records"].items()
        if row["action"] == "inspect_control_and_endpoint"
    }
    assert len(controls) == 4 and controls <= doc["review_hints"].keys()
    assert doc["review_hints"]["23146824"]["title_prefix"]
    assert "33430841" not in doc["review_hints"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        M["replay"](Path(folder), D / "u50-preflight.json")
