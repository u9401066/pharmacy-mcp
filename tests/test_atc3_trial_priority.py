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


def test_fulltext_nct_mentions_exclude_bibliography_and_reject_changed_sources(
    tmp_path,
):
    article = tmp_path / "review" / "PMC1.xml"
    article.parent.mkdir()
    article.write_text(
        "<article><body><p>NCT01234567 NCT012345678</p></body><back>NCT11111111</back></article>"
    )
    row = {
        "pmc": "PMC1",
        "action": "fulltext_review",
        "holds": [],
        "xml_sha256": M["sha"](article),
        "abstract_sha256": None,
    }

    def check(abstract=None):
        return M["registration_check"](
            tmp_path,
            {"records": {"1": row, "2": {"action": "hold"}}},
            {"1": {"abstract": abstract}},
        )

    result = check()
    assert set(result["records"]) == {"1"}
    assert result["records"]["1"]["mentions"]["jats_body"] == ["NCT01234567"]
    assert not result["shared_for_review"]
    with pytest.raises(ValueError, match="Changed registration abstract"):
        check("NCT01234567")
    article.write_text("<article/>")
    with pytest.raises(ValueError, match="Changed reviewed article"):
        check()


def test_t77_sisters_is_one_reading_lead_while_trap_ms_needs_a_review():
    result = read(D / "t77-priority.json")
    registration = result["registrations"]
    assert result["counts"] == {"fulltext_review": 10}
    assert registration["credit"] is registration["clinical_transfer"] is False
    assert registration["shared_for_review"] == {
        "NCT01032239": ["29326296", "30354975"]
    }
    trap = registration["records"]["40371642"]
    assert trap["mentions"]["pubmed"] == ["NCT03109288"]
    assert len(trap["mentions"]["jats_body"]) == 5
    assert trap["action"] == "check_multiple"
    assert registration["records"]["31078139"]["action"] == "no_literal_nct"
    notes = read(D / "t77-notes.json")
    assert "排除" in notes["42327813"]["basis"]
    assert "可" in notes["29326296"]["basis"]
    prior = read(D / "t77-prior.json")
    assert prior["registrations"]["records"]["31621054"]["action"] == "check_multiple"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        gates = read(D / "t77-checked.json")
        assert M["M"]["trace_sources"](c, gates, notes) == read(D / "t77-sources.json")
        assert M["M"]["reading_pages"](
            c,
            read(D / "t77-methods.json"),
            gates,
            read(D / "t77-preflight.json"),
            notes,
            {},
        ) == read(D / "t77-reading.json")
        for base, trial, note, extra, frozen in [
            ("t76b", "t77", "t77", [], result),
            ("t71b", "t73", "t74", [D / "t75-notes.json"], prior),
        ]:
            assert (
                M["report"](
                    c,
                    D / f"sweep-114-{base}.json",
                    D / f"{base}-status.json",
                    D / f"{trial}-receipts.json",
                    D / f"{trial}-methods.json",
                    f"{trial}-trial",
                    D / f"{note}-notes.json",
                    additional_notes=extra,
                    check_registrations=True,
                )
                == frozen
            )


def test_t86_untagged_four_arm_paper_reaches_review_and_cannot_be_counted_twice():
    before = read(D / "t86-before.json")
    after = read(D / "t86-after.json")
    final = read(D / "t86-screen.json")
    pid = "17479164"
    assert pid in before["publication_types"]["other_or_missing"]
    assert pid in before["groups"]["compare_arms"]
    assert pid in after["groups"]["fulltext_review"]
    assert pid not in after["first_mentions"]
    progress = final["abstract_progress"]
    assert not progress["credit"] and not progress["clinical_transfer"]
    assert len(progress["screened"]) == 71 and len(progress["pending"]) == 197
    states = [
        progress["screened"],
        progress["pending"],
        final["groups"]["fulltext_review"],
        final["groups"]["hold"],
    ]
    assert states[-1] == ["33732976"]
    assert len(set().union(*states)) == sum(map(len, states)) == 283
    assert "36542478" in states[-2]
    assert "32073221" in progress["screened"]
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        options = {
            "all_novel": True,
            "additional_receipt": [D / "t83-receipts.json"],
            "check_registrations": True,
        }
        args = (
            Path(base),
            D / "sweep-114-t82b.json",
            D / "t82b-status.json",
            D / "t84-receipts.json",
            D / "t86-methods.json",
            "t84",
            D / "t84-notes.json",
        )
        assert M["report"](*args, **options) == before
        options["additional_notes"] = [D / "t85-notes.json"]
        assert M["report"](*args, **options) == after
        options["abstract_notes"] = [D / "t86-notes.json"]
        assert M["report"](*args, **options) == read(D / "t86-progress.json")
        options["abstract_notes"].append(D / "t86-species.json")
        assert M["report"](*args, **options) == final


def test_t86_stale_and_held_abstracts_cannot_be_marked_screened():
    pid = "32073221"
    note = read(D / "t86-species.json")[pid]
    reading = read(D / "t84-reading.json")
    for key in ("pmc", "abstract_sha256", "basis", "next_step"):
        with pytest.raises(ValueError):
            M["screen_progress"](reading, {pid: {**note, key: ""}})
    for bad in ("33732976", "36542478", "99999999"):
        with pytest.raises(ValueError, match="Not an open abstract"):
            M["screen_progress"](reading, {bad: note})
    path = D / "t86-notes.json"
    with pytest.raises(ValueError, match="overlapping"):
        M["merge_reviews"]([path, path])


def test_t87_screen_accounts_for_each_remaining_paper_without_credit():
    remaining = set(read(D / "t86-screen.json")["abstract_progress"]["pending"])
    full = read(D / "t87-sources.json")
    papers = set(full["records"])
    abstracts = read(D / "t87-notes.json")
    assert papers.isdisjoint(abstracts)
    assert papers | abstracts.keys() == remaining
    assert len(papers) == 7 and "41195213" in papers
    assert "Orgalutran" in full["records"]["36292058"]["limit"]
    assert not full["credit"] and not full["clinical_transfer"]
    final = read(D / "t87-screen.json")
    progress = final["abstract_progress"]
    assert not progress["pending"] and not progress["credit"]
    assert len(progress["screened"]) == 261
    assert len(final["groups"]["fulltext_review"]) == 21
    assert final["groups"]["hold"] == ["33732976"]
    assert set(progress["screened"]).isdisjoint(final["groups"]["fulltext_review"])
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["report"](
                Path(base),
                D / "sweep-114-t82b.json",
                D / "t82b-status.json",
                D / "t84-receipts.json",
                D / "t86-methods.json",
                "t84",
                D / "t84-notes.json",
                additional_notes=[D / "t85-notes.json", D / "t87-full.json"],
                additional_receipt=[D / "t83-receipts.json"],
                all_novel=True,
                check_registrations=True,
                abstract_notes=[
                    D / "t86-notes.json",
                    D / "t86-species.json",
                    D / "t87-notes.json",
                ],
            )
            == final
        )


def test_bulk_priority_records_only_traced_sources_as_reviewed():
    doc = read(D / "u44-priority.json")
    assert sum(doc["counts"].values()) == 1644
    assert doc["counts"]["fulltext_review"] == 15
    assert set(doc["groups"]["fulltext_review"]) == set(read(D / "u44-notes.json"))
    assert doc["counts"]["hold"] == 3
    assert not doc["credit"] and not doc["clinical_transfer"]
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["report"](
                Path(base),
                D / "sweep-114-u43b.json",
                D / "u43b-status.json",
                D / "u44-receipts.json",
                D / "u44-methods.json",
                "u44-bulk",
                D / "u44-notes.json",
                all_novel=True,
                batch_size=100,
                check_registrations=True,
            )
            == doc
        )


def test_pending_name_index_never_assigns_an_arm_or_uses_another_pages_query():
    source = {
        "queries": {
            "one": {
                "query": 'METHODS:"alpha" OR METHODS:"x+y" OR TITLE_ABS:"beta"',
                "pmids": ["1", "2", "3"],
            },
            "two": {"query": 'METHODS:"beta"', "pmids": ["3", "4"]},
        }
    }
    articles = {
        "1": {"title": "ALPHA", "abstract": "x+y and alpha"},
        "2": {"title": "alphas and beta", "abstract": "xxy"},
        "3": {"title": "Beta"},
    }
    index = M["name_index"](source, articles, {"1", "2", "3"})
    assert index["first_mentions"] == {
        "1": {"alpha": ["title", 0, 5], "x+y": ["abstract", 0, 3]},
        "3": {"beta": ["title", 0, 4]},
    }
    assert index["no_literal_match"] == ["2"]
    assert not index["credit"] and not index["clinical_transfer"]


def test_u74_all_remaining_methods_are_reconciled_once():
    out = read(D / "u74-priority.json")
    completed = read(D / "u74-sources.json")["records"]
    names = out["method_names"]
    sets = [
        set(completed),
        set(names["first_mentions"]),
        set(names["no_literal_match"]),
    ]
    assert [len(group) for group in sets] == [10, 91, 771]
    pages = read(D / "u74-selection.json")
    assert [len(page) for page in pages.values()] == [100] * 8 + [72]
    remaining = {
        k
        for k, v in read(D / "u70-methods.json")["records"].items()
        if v["action"] == "collect_pubmed"
    } - set().union(*read(D / "u70-selection.json").values())
    assert len(remaining) == 872
    assert remaining == set().union(*sets) == set().union(*pages.values())
    assert "floats-group / Table 1[4]" in completed["23533796"]["text_sha256"]
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base)
        assert (
            M["report"](
                cache,
                D / "sweep-114-u71b.json",
                D / "u71b-status.json",
                D / "u74-receipts.json",
                D / "u74-methods.json",
                "u74-method",
                D / "u74-notes.json",
                all_novel=True,
                batch_size=100,
                index_names=True,
                check_registrations=True,
            )
            == out
        )
        assert M["M"]["trace_sources"](
            cache, read(D / "u74-checked.json"), read(D / "u74-notes.json")
        ) == read(D / "u74-sources.json")


def test_manual_batch_rejects_stale_or_processed_studies(tmp_path):
    fn = M["apply_screen"]
    plan = {
        "receipts_sha256": "old",
        "notes": {},
        "groups": {
            "switch": {"pmids": ["1"], "basis": "switch", "next_step": "verify"}
        },
    }
    with pytest.raises(ValueError, match="Changed screening receipts"):
        fn(tmp_path, {}, {}, {"1"}, plan, "new")
    for pending in (set(), {"2"}):
        with pytest.raises(ValueError, match="Not a pending selection"):
            fn(tmp_path, {}, {}, pending, plan, "old")
    checked = {
        "scope": "selected_methods_only",
        "records": {"1": {"receipt": "r", "holds": [], "pmc": "PMC1"}},
    }
    gate = {"records": {"1": {"current": ["r"], "holds": [], "abstract_sha256": "h"}}}
    plan["groups"]["switch"]["pmids"].append("1")
    with pytest.raises(ValueError, match="previously assigned"):
        fn(tmp_path, checked, gate, {"1"}, plan, "old")


def test_u76_delta_has_source_locations_and_preserves_unmatched_abstracts():
    before = read(D / "u74-priority.json")["method_names"]
    out = read(D / "u76-priority.json")
    screened = out["screen_batches"]["u76-plan.json"]
    assert not screened["credit"] and not screened["clinical_transfer"]
    assert screened["counts"] == {"fulltext_review": 10, "abstract_screen": 81}
    assert screened["records"].keys() == before["first_mentions"].keys()
    assert out["remaining_pmids"] == before["no_literal_match"]
    assert not out["method_names"]["first_mentions"]
    changes = read(D / "reading-changes-u75b.json")["changes"]
    assert len(changes) == 4
    for change in changes:
        item = screened["records"][change["pmid"]]
        assert item["state"] == "fulltext_review"
        assert item["review"]["text_sha256"]
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["report"](
                Path(base),
                D / "sweep-114-u71b.json",
                D / "u71b-status.json",
                D / "u74-receipts.json",
                D / "u74-methods.json",
                "u74-method",
                D / "u74-notes.json",
                all_novel=True,
                batch_size=100,
                index_names=True,
                check_registrations=True,
                screen_plan=[D / "u76-plan.json"],
            )
            == out
        )


def test_pending_pages_reject_duplicate_missing_and_held_receipts():
    row = {"action": "read_abstract", "holds": [], "pmc": "PMC2", "queries": ["name"]}
    page = {"action": "read_abstract", "pmids": ["2"], "query": "name"}
    fn = M["pending_pages"]
    for pages in ([], [page, page], [dict(page, query="other")]):
        with pytest.raises(ValueError, match="pending"):
            fn({"records": {"2": row}, "pages": pages}, {"2"})
    row["holds"] = ["version_conflict"]
    with pytest.raises(ValueError, match="pending"):
        fn({"records": {"2": row}, "pages": [page]}, {"2"})


def test_u77_reattaches_only_unread_records_to_original_pages():
    previous = read(D / "u76-priority.json")
    out = read(D / "u77-priority.json")
    original = read(D / "u74-reading.json")
    done = out["screen_batches"]["u77-plan.json"]
    assert done["counts"] == {"fulltext_review": 25, "abstract_screen": 33}
    assert (
        out["screen_batches"]["u76-plan.json"]
        == previous["screen_batches"]["u76-plan.json"]
    )
    assert done["records"].keys() == set(previous["remaining_pmids"]) & set(
        previous["groups"]["compare_arms"] + previous["groups"]["check_exposure"]
    )
    assert "Table 3.[3]" in done["records"]["33134417"]["review"]["text_sha256"]
    assert "Table 1.[21]" in done["records"]["29090085"]["review"]["text_sha256"]
    pending = []
    for page in out["pending_pages"]:
        origin = original["pages"][page["original_page"] - 1]
        assert page["query"] == origin["query"]
        assert page["studies"].keys() <= set(origin["pmids"])
        for pid, pmc in page["studies"].items():
            assert original["records"][pid]["pmc"] == pmc
            pending.append(pid)
    assert len(pending) == len(set(pending)) == 713
    assert (
        set(pending)
        == set(out["remaining_pmids"])
        == set(previous["remaining_pmids"]) - done["records"].keys()
    )
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["report"](
                Path(base),
                D / "sweep-114-u71b.json",
                D / "u71b-status.json",
                D / "u74-receipts.json",
                D / "u74-methods.json",
                "u74-method",
                D / "u74-notes.json",
                all_novel=True,
                batch_size=100,
                index_names=True,
                emit_pending_pages=True,
                check_registrations=True,
                screen_plan=[D / "u76-plan.json", D / "u77-plan.json"],
            )
            == out
        )


def test_u78_oxytocin_tone_is_not_an_observed_rescue_count():
    out = read(D / "u78-priority.json")
    previous = read(D / "u77-priority.json")
    rows = out["screen_batches"]["u78-plan.json"]["records"]
    assert len(rows) == 25 and all(
        row["state"] == "fulltext_review" for row in rows.values()
    )
    assert len(out["remaining_pmids"]) == 688
    assert set(previous["remaining_pmids"]) - rows.keys() == set(out["remaining_pmids"])
    entry = read(D / "u78-oxytocin.json")
    record = rows[entry["pmid"]]
    assert record["abstract_sha256"] == entry["abstract_sha256"]
    assert record["review"]["xml_sha256"] == entry["xml_sha256"]
    assert (
        entry["rescue"]["by_arm"] is None and not entry["rescue"]["inference_allowed"]
    )
    assert not entry["credit"] and not entry["clinical_transfer"]
    assert entry["status"] == "unresolved"
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base)
        assert (
            M["report"](
                cache,
                D / "sweep-114-u71b.json",
                D / "u71b-status.json",
                D / "u74-receipts.json",
                D / "u74-methods.json",
                "u74-method",
                D / "u74-notes.json",
                all_novel=True,
                batch_size=100,
                index_names=True,
                emit_pending_pages=True,
                check_registrations=True,
                screen_plan=[D / f"u{x}-plan.json" for x in (76, 77, 78)],
            )
            == out
        )
        raw = (cache / "review" / (entry["pmc"] + ".xml")).read_bytes()
        xml = M["M"]["_article"](raw, entry["pmid"], entry["pmc"])
        tables = {
            t.findtext("label"): t.findall(".//tr")
            for t in xml.findall("./body//table-wrap")
        }

        def cells(table, i):
            return [
                " ".join("".join(e.itertext()).split()) for e in tables[table][i - 1]
            ]

        assert cells("Table 1", 1)[1:4] == ["Group " + k for k in entry["arm_order"]]
        assert [int(s) for s in cells("Table 1", 10)[1:4]] == entry[
            "adequate_tone_2_min"
        ]
        loss = entry["blood_loss_ml"]
        assert [float(s.split("±")[0]) for s in cells("Table 1", 11)[1:4]] == loss[
            "table_1"
        ]
        prose = " ".join(xml.findall("./body//p")[6].itertext())
        assert all(str(n) in prose for n in loss["body_7"])
        assert loss["table_1"][1] != loss["body_7"][1] and loss["conflict"] == ["B"]
        nausea = entry["nausea"]
        assert cells("Table 2", 2)[0] == "Nausea"
        assert [int(cells("Table 2", i)[1]) for i in (3, 4, 5)] == nausea["table_2"]
        assert sum(nausea["table_2"]) == nausea["body_7_total"] == 15
        assert nausea["table_2"][2] == 5 and nausea["conflict"] == ["C"]
        assert "absent side effects" in " ".join(
            xml.find("./front/article-meta/abstract").itertext()
        )
