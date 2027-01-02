"""Exact product scope and distinct observed and estimated values."""

import os
import runpy
from copy import deepcopy
from decimal import Decimal
from functools import cache
from pathlib import Path

import pytest

from pharmacy_mcp.infrastructure.providers.ddi import load_graph

M = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/atc3_product_evidence.py")
)
INDEX = M["read"](M["INDEX"])
NOTES = M["read"](M["NOTES"])


@cache
def _static_products():
    # Immutable examples share one replay. Invalid codes and fresh reads still
    # exercise the public single-code entry point below.
    seats, _, _ = M["cohort"](M["LATEST"])
    return M["lookup_many"]([v["example_code"] for v in seats.values()])


def _frozen_product(code):
    return deepcopy(_static_products()[code])


def test_all_reviewed_pairs_are_bound_to_a_permit_and_original_study():
    records = M["checked"](INDEX, NOTES)
    graph = load_graph(M["PREFIX"])
    assert INDEX["snapshot"] == graph.snapshot
    direct = {
        (frozenset(c["pair"]), s["pmid"])
        for c in graph.reports["claims"]
        for s in c.get("studies", [])
        if s["relation"] in ("primary_source", "supporting_endpoint")
    }
    assert (
        len(records) == 29 and sum(bool(x["captures"]) for x in records.values()) == 27
    )
    count = 0
    for k, entry in records.items():
        review = NOTES["seats"][k]
        for partner, link in review["pairs"].items():
            assert (frozenset((entry["name"].lower(), partner)), link["pmid"]) in direct
            count += 1
    assert count == 37
    assert sum(len(r["pairs"]) >= 3 for r in NOTES["seats"].values()) == 8


def test_no_inheritance_from_oral_to_eye_or_unmapped_product():
    eye = _frozen_product("AC47370417")
    assert (
        eye["route"] == "ophthalmic"
        and not eye["pairs"]
        and not eye["clinical_transfer"]
    )
    assert _frozen_product("AC24789100")["route"] == "oral"
    assert _frozen_product("AC42770100")["permit"] is None
    for text in ("erythromycin", "AC47370417 ", "AC4737"):
        with pytest.raises(ValueError, match="exact NHI"):
            M["lookup"](text)
    changed = deepcopy(NOTES)
    changed["seats"]["S01A-3"]["pairs"] = {"losartan": {"pmid": "9542475"}}
    with pytest.raises(ValueError, match="Unresolved product"):
        M["checked"](INDEX, changed)
    changed = deepcopy(NOTES)
    changed["seats"]["C09C-3"]["pairs"]["fluconazole"]["pmid"] = "9542475"
    with pytest.raises(ValueError, match="Unbound"):
        M["checked"](INDEX, changed)
    assert M["terms"]("esomeprazole Rifampicin", ["omeprazole", "rifampin"]) == [
        "rifampin"
    ]


def test_digoxin_auc_discrepancy_retains_label_and_study():
    response = _frozen_product("BC26216100")
    link = response["pairs"]["digoxin"]
    assert (
        response["approved_label_version"] is None and not response["clinical_transfer"]
    )
    assert link["status"] == "source_difference" and link["pmid"] == "27350625"
    assert response["study_urls"]["digoxin"].endswith("/27350625/")
    auc = link["auc"]
    pct = 100 * (Decimal(str(auc["combination"])) / Decimal(str(auc["control"])) - 1)
    assert pct.quantize(Decimal("0.1")) == Decimal("15.6")
    assert auc["label_increase_percent"] == auc["paper_increase_percent"] == 27
    assert "15.6%" in link["limits"]
    assert len(_frozen_product("BC21914100")["pairs"]) == 3


def test_optional_replay_of_each_label_and_checked_section():
    if not (cache := os.getenv("PHARMACY_ATC3_PK_LABELS")):
        pytest.skip("Optional TFDA label receipts")
    assert M["capture"](Path(cache)) == INDEX


def test_extension_is_disjoint_and_does_not_promote_absence():
    new = M["read"](M["NEXT_INDEX"])
    notes = M["read"](M["NEXT_NOTES"])
    records = M["checked"](new, notes, "q3b")
    assert len(records) == 9 and not records.keys() & INDEX["records"].keys()
    assert sum(len(r["captures"]) for r in records.values()) == 8
    assert sum(len(r["pairs"]) for r in notes["seats"].values()) == 3
    assert (
        _frozen_product("A033686100")["sources"][0]["scope"] == "no_interaction_heading"
    )
    assert not _frozen_product("N013475100")["sources"]
    for code in ("AC222891G0", "AB38213100", "AC47116421"):
        result = _frozen_product(code)
        assert result["sources"][0]["scope"] == "no_information"
        assert not result["pairs"] and not result["clinical_transfer"]
    assert _frozen_product("AC47116421")["route"] == "otic"
    other = deepcopy(notes)
    other["seats"]["S02A-1"].update(
        route="oral", pairs=notes["seats"]["H03A-1"]["pairs"]
    )
    with pytest.raises(ValueError, match="Unresolved product"):
        M["checked"](new, other, "q3b")
    result = _frozen_product("BC25533100")
    assert result["pairs"]["rifampin"]["status"] == "different_conditions"
    assert result["pairs"]["ciprofloxacin"]["pmid"] == "23647409"
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "q3b") == new


def test_followups_cover_each_difference_and_preserve_pmid_scope():
    follow = M["read"](M["RECHECK"])
    graph = load_graph("20261231-q3b")
    assert graph.snapshot == follow["snapshot"]
    studies = {
        (frozenset(c["pair"]), s["pmid"])
        for c in graph.reports["claims"]
        for s in c.get("studies", [])
    }
    expected = {
        (k, p)
        for k, d in NOTES["seats"].items()
        for p, v in d["pairs"].items()
        if v["status"] == "source_difference"
    }
    assert len(expected) == 5 and expected == {
        (k, p) for k, items in follow["seats"].items() for p in items
    }
    for k, p in expected:
        entry = INDEX["records"][k]
        result = _frozen_product(entry["code"])
        check = result["source_followups"][p]
        assert (
            result["pairs"][p]["status"] == "source_difference"
            and check["status"] == "unresolved"
        )
        assert (
            result["snapshot"]
            == M["read"](M["locations"](M["LATEST"])[1])["snapshot"]
            != check["snapshot"]
        )
        assert all(
            (frozenset((entry["name"].lower(), p)), pid) in studies
            for pid in check["reviewed"]
        )
        if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            pmid = check["original"]
            path = Path(cache) / "review" / f"full-{pmid}.json"
            assert M["fulltext_receipt"](path, pmid) == check["fulltext_request"]
    altered = deepcopy(NOTES["seats"]["G04B-1"])
    altered["pairs"]["digoxin"]["pmid"] = "1"
    with pytest.raises(ValueError, match="Unbound follow-up"):
        M["followups"]("G04B-1", altered)


def test_successful_access_notice_is_not_fulltext(tmp_path):
    path = tmp_path / "notice.json"
    path.write_text(
        '{"tool":"get_fulltext","identifiers":{"pmid":"1"},"status":"complete","fulltext_available":true,"content":"Not available for public API users.","content_sections":[]}'
    )
    assert M["fulltext_receipt"](path, "1")["response"] == "access_notice"
    with pytest.raises(ValueError, match="Wrong full text"):
        M["fulltext_receipt"](path, "2")


def test_r1_replays_prior_captures_and_classifies_all_label_hits():
    _, idx, review = M["locations"]("r1b")
    index, notes = M["read"](idx), M["read"](review)
    records = M["checked"](index, notes, "r1b")
    assert index["snapshot"] == load_graph("20261231-r1b").snapshot
    assert (
        len(records) == 52 and sum(len(v["captures"]) for v in records.values()) == 47
    )
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 61
    assert sum(len(v["withheld"]) for v in notes["seats"].values()) == 48
    for old in (INDEX, M["read"](M["NEXT_INDEX"])):
        for k, v in old["records"].items():
            assert [c["sha256"] for c in records[k]["captures"]] == [
                c["sha256"] for c in v["captures"]
            ]
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "r1b") == index
    with pytest.raises(ValueError, match="Unknown product review"):
        M["locations"]("../other")
    for key, partner, reason in (
        ("B01A-1", "methotrexate", "Missing disputed study"),
        ("C02K-3", "sildenafil", "Missing candidate study"),
    ):
        changed = deepcopy(notes)
        changed["seats"][key]["withheld"][partner]["pmids"] = ["1"]
        with pytest.raises(ValueError, match=reason):
            M["checked"](index, changed, "r1b")
    changed = deepcopy(notes)
    stop = changed["seats"]["N02B-3"]["withheld"].pop("cimetidine")
    with pytest.raises(ValueError, match="Unclassified label hit"):
        M["checked"](index, changed, "r1b")
    stop["searches"] = ["r1-aspirin"]
    changed["seats"]["N02B-3"]["withheld"]["cimetidine"] = stop
    with pytest.raises(ValueError, match="Unbound search"):
        M["checked"](index, changed, "r1b")


def test_r1_product_lookup_separates_source_disagreement_and_missing_studies():
    aspirin = _frozen_product("AC373441G0")
    assert aspirin["pairs"]["digoxin"]["status"] == "source_difference"
    check = aspirin["source_followups"]["digoxin"]
    assert check["status"] == "unresolved" and "3204049" in check["excluded"]
    assert aspirin["withheld"]["methotrexate"]["pmids"] == ["1747136", "2273459"]
    assert set(aspirin["study_urls"]) == {"digoxin", "probenecid"}
    gab = _frozen_product("BC22823100")
    assert set(gab["pairs"]) == {"morphine"}
    assert set(gab["withheld"]) == {"cimetidine", "probenecid"}
    assert "前驅藥" in gab["withheld"]["cimetidine"]["reason"]
    assert _frozen_product("AC30466100")["sources"][0]["scope"] == "no_information"
    assert (
        _frozen_product("A032320100")["sources"][0]["scope"] == "no_interaction_heading"
    )
    assert _frozen_product("AC34124321")["route"] == "topical"
    assert not _frozen_product("AC08956212")["pairs"]
    assert len(_frozen_product("BC28235100")["pairs"]) == 4


def test_replay_manual_pending_checks_preserves_freeze_and_all_pmids():
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    document = M["read"](M["ADJUDICATION"])
    idx, d = M["adjudicate"](document, Path(cache) if cache else None)
    assert sum(len(c["pairs"]) for c in document["seats"].values()) == 38
    assert (
        sum(bool(c.get("ingredient_review")) for c in document["seats"].values()) == 7
    )
    assert sum(len(c["pairs"]) for c in d["seats"].values()) == 99
    assert sum(len(c["withheld"]) for c in d["seats"].values()) == 10
    assert sum(len(c["pairs"]) >= 3 for c in d["seats"].values()) == 16
    assert idx["records"]["J01M-1"]["identity"] == "review"
    cipro = _frozen_product("AC38747100")
    assert cipro["identity"] == "review" and not cipro["clinical_transfer"]
    assert "291 mg" in cipro["ingredient_review"]["basis"]
    assert set(cipro["pairs"]["theophylline"]["pmids"]) == {"3481439", "9114903"}
    digoxin = _frozen_product("BC09554100")
    assert digoxin["label_locator"] == "【藥物交互作用】"
    assert "80 mg" in digoxin["pairs"]["atorvastatin"]["limits"]
    assert "acarbose" in digoxin["withheld"]
    assert _frozen_product("AB46283100")["pairs"]["loperamide"]["pmid"] == "16758263"


def test_adjudication_rejects_cross_salt_scope_and_missing_endpoints():
    doc = M["read"](M["ADJUDICATION"])
    for key, change, reason in (
        (
            "C10A-3",
            {"ingredient_review": doc["seats"]["C10A-2"]["ingredient_review"]},
            "ingredient basis",
        ),
        ("C02K-3", {"route": "topical"}, "route"),
        ("B01A-2", {"section_sha256": "0" * 64}, "label section"),
        ("C01A-1", {"permit": None}, "product"),
    ):
        altered = deepcopy(doc)
        altered["seats"][key].update(change)
        with pytest.raises(ValueError, match=reason):
            M["adjudicate"](altered)
    other = deepcopy(doc)
    other["seats"]["J01M-1"]["pairs"]["theophylline"]["pmids"].pop()
    with pytest.raises(ValueError, match="Unbound comparison"):
        M["adjudicate"](other)
    section = M["pdf_interactions"](
        "digoxin【藥物交互作用】 diltiazem 【其他】quinidine"
    )
    assert section == "diltiazem"
    with pytest.raises(ValueError, match="PDF boundaries"):
        M["pdf_interactions"]("【藥物交互作用】 digoxin")


def test_r2_replays_distinct_partners_and_keeps_stops_separate():
    _, idx, path = M["locations"]("r2")
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    index, notes = M["extend_review"](M["read"](path), Path(cache) if cache else None)
    if cache:
        assert M["capture"](Path(cache), "r2") == M["read"](idx)
    assert index["snapshot"] == load_graph("20261231-r2").snapshot
    reviews = notes["seats"]
    assert (
        len(reviews) == 61
        and sum(len(row["captures"]) for row in index["records"].values()) == 55
    )
    assert sum(len(d["pairs"]) for d in reviews.values()) == 123
    assert sum(len(d["withheld"]) for d in reviews.values()) == 10
    assert sum(len(M["followups"](k, d, through="r2")) for k, d in reviews.items()) == 8
    for code in (
        "AC42271421",
        "AC10168100",
        "AC45923100",
        "AC316761G0",
        "AB033181G0",
        "BC215311G0",
    ):
        result = _frozen_product(code)
        assert (
            result["next_step"]
            and not result["pairs"]
            and not result["clinical_transfer"]
        )
    assert _frozen_product("AC42271421")["route"] == "topical"
    assert _frozen_product("BC215311G0")["route"] == "pending"
    assert _frozen_product("BC09554100")["pairs"]["metoclopramide"]["pmid"] == "6499354"


def test_r2_pk_sections_and_discrepancies_keep_their_own_scope():
    osimertinib = _frozen_product("BC26968100")
    assert (
        len(osimertinib["pairs"]) == 5
        and not osimertinib["sources"][0]["section_hits"]["7"]
    )
    assert all(link["locator"] == "11" for link in osimertinib["pairs"].values())
    assert "95.4 mg" in osimertinib["ingredient_review"]["basis"]
    for code, p, pmid, section in (
        ("BC25350100", "itraconazole", "27121674", "11"),
        ("BC22543100", "ketoconazole", "16390352", "7"),
    ):
        item = _frozen_product(code)
        check = item["source_followups"][p]
        assert check["original"] == pmid and check["status"] == "unresolved"
        assert check["fulltext_request"]["response"] == "access_notice"
        assert item["pairs"][p]["locator"] == section
        if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            assert (
                M["fulltext_receipt"](
                    Path(cache) / "review" / f"full-{pmid}.json", pmid
                )
                == check["fulltext_request"]
            )


def test_r2_rejects_wrong_chapter_and_inherited_study():
    document = M["read"](M["locations"]("r2")[2])
    changed = deepcopy(document)
    case = changed["seats"]["L01E-3"]
    case["locator"] = "7"
    case["section_sha256"] = _frozen_product("BC26968100")["sources"][0][
        "section_sha256"
    ]["7"]
    for link in case["pairs"].values():
        link["locator"] = "7"
    with pytest.raises(ValueError, match="Unbound section"):
        M["extend_review"](changed)
    changed = deepcopy(document)
    changed["seats"]["M01A-1"]["pairs"]["lithium"]["pmid"] = "18034666"
    with pytest.raises(ValueError, match="Unbound section"):
        M["extend_review"](changed)
    changed = deepcopy(document)
    changed["seats"]["N05C-1"]["route"] = "oral"
    with pytest.raises(ValueError, match="Invalid stop"):
        M["extend_review"](changed)
    del document["seats"]["C01A-1"]
    with pytest.raises(ValueError, match="addition scope"):
        M["extend_review"](document)


def test_r3_product_delta_includes_changed_partners_and_failed_permit_checks():
    _, path, review = M["locations"]("r3")
    delta = M["read"](path)
    assert len(delta["records"]) == 6
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "r3") == delta
    index, notes = M["extend_review"](M["read"](review), batch="r3")
    assert len(index["records"]) == 66
    assert sum(len(row["captures"]) for row in index["records"].values()) == 62
    assert sum(len(row["pairs"]) for row in notes["seats"].values()) == 124
    assert sum(len(row["withheld"]) for row in notes["seats"].values()) == 11
    assert _frozen_product("BC23177100")["pairs"]["methotrexate"]["pmid"] == "10606360"
    assert _frozen_product("BC22726100")["withheld"]["aspirin"]["pmids"] == [
        "1747136",
        "2273459",
    ]
    for code, scope in (
        ("AC49320382", "pdf_no_text"),
        ("AC058131G0", "pdf_permit_unverified"),
        ("A038279238", "pdf_no_text"),
        ("AC367941G0", "html_section_7"),
    ):
        result = _frozen_product(code)
        assert not result["pairs"] and not result["clinical_transfer"]
        assert {item["scope"] for item in result["sources"]} == {scope}
    assert _frozen_product("AC49320382")["route"] == "topical"
    assert _frozen_product("A038279238")["route"] == "injection"
    bad = M["read"](review)
    bad["seats"]["L04A-2"]["withheld"]["aspirin"]["pmids"].pop()
    with pytest.raises(ValueError, match="unresolved study"):
        M["extend_review"](bad, batch="r3")
    bad = M["read"](review)
    bad["prior_sha256"] = "1" * 64
    with pytest.raises(ValueError, match="Stale extension"):
        M["extend_review"](bad, batch="r3")


def test_r4_product_review_chain_covers_all_new_names_and_failed_reads():
    _, path, review = M["locations"]("r4")
    delta = M["read"](path)
    assert len(delta["records"]) == 25
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "r4") == delta
    index, notes = M["extend_review"](M["read"](review), batch="r4")
    assert index["snapshot"] == load_graph("20261231-r4").snapshot
    assert (
        len(index["records"]) == 79
        and sum(len(row["captures"]) for row in index["records"].values()) == 74
    )
    rows = notes["seats"]
    assert sum(len(v["pairs"]) for v in rows.values()) == 153
    assert sum(len(v["withheld"]) for v in rows.values()) == 12
    assert sum(len(v["pairs"]) >= 3 for v in rows.values()) == 24
    assert (
        sum(
            sum(t["status"] != "source_difference" for t in v["pairs"].values()) >= 3
            for v in rows.values()
        )
        == 21
    )
    assert sum(len(M["followups"](k, v, through="r4")) for k, v in rows.items()) == 12
    assert _frozen_product("AC29833100")["sources"][0]["scope"] == "no_information"
    assert (
        _frozen_product("BC22049109")["sources"][0]["scope"] == "pdf_permit_unverified"
    )
    assert _frozen_product("AC44332229")["route"] == "pending"
    assert "5 毫克" in _frozen_product("BC21571100")["ingredient_review"]["basis"]


def test_r4_no_transplant_oral_extrapolation_to_ointment():
    topical = _frozen_product("BC23346329")
    assert topical["withheld"]["ketoconazole"]["status"] == "route_mismatch"
    assert not topical["study_urls"] and not topical["clinical_transfer"]
    oral = _frozen_product("BC22043100")
    assert oral["pairs"]["voriconazole"]["pmid"] == "31152598"
    assert "ketoconazole" not in oral["pairs"]
    review = M["read"](M["locations"]("r4")[2])
    for route, pmid in (("oral", "9246018"), ("topical", "31152598")):
        altered = deepcopy(review)
        row = altered["seats"]["D11A-2"]
        row["route"] = route
        row["withheld"]["ketoconazole"]["pmids"] = [pmid]
        with pytest.raises(ValueError, match="route mismatch"):
            M["extend_review"](altered, batch="r4")


def test_r4_discrepancies_bind_original_reports_and_fulltext_receipts():
    cache = os.getenv("PHARMACY_ATC3_CAPTURE_DIR")
    if cache:
        progress = runpy.run_path(
            str(Path(__file__).resolve().parents[1] / "scripts/atc3_progress.py")
        )
        logs = M["read"](M["ROOT"] / "r4-recheck-receipts.json")
        assert progress["capture"](progress["plan"](logs), Path(cache)) == logs
    for code, partner, pid in (
        ("BC27006100", "ketoconazole", "10945311"),
        ("BC23646100", "fentanyl", "17987285"),
        ("BC25427100", "theophylline", "22541837"),
        ("BC22509100", "metformin", "25219351"),
    ):
        item = _frozen_product(code)
        check = item["source_followups"][partner]
        assert item["pairs"][partner]["status"] == "source_difference"
        assert check["original"] == pid and check["status"] == "unresolved"
        if cache:
            assert (
                M["fulltext_receipt"](Path(cache) / "review" / f"full-{pid}.json", pid)
                == check["fulltext_request"]
            )
    assert "歷史" in check["limits"]
    with pytest.raises(ValueError, match="Missing source difference"):
        M["followups"]("N03A-3", item, through="r3")


def test_r5b_replay_and_no_inference_from_multiple_label_versions():
    _, path, review = M["locations"]("r5b")
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    if cache:
        assert M["capture"](Path(cache), "r5b") == M["read"](path)
    index, notes = M["extend_review"](
        M["read"](review), Path(cache) if cache else None, "r5b"
    )
    assert index["snapshot"] == load_graph("20261231-r5b").snapshot
    rows = list(notes["seats"].values())
    assert len(rows) == 92
    assert sum(len(r["captures"]) for r in index["records"].values()) == 90
    assert sum(len(r["pairs"]) for r in rows) == 159
    assert sum(len(r["withheld"]) for r in rows) == 15
    assert sum(len(r["pairs"]) >= 3 for r in rows) == 25
    assert (
        sum(
            sum(p["status"] != "source_difference" for p in r["pairs"].values()) >= 3
            for r in rows
        )
        == 22
    )
    melt = _frozen_product("BC25021100")
    assert not melt["study_urls"] and len(melt["sources"]) == 2
    assert melt["withheld"]["loperamide"]["status"] == "product_unverified"
    assert _frozen_product("NC00847500")["route"] == "vaginal"
    for code in ("AC26817255", "AC09587100"):
        assert _frozen_product(code)["withheld"]["phenytoin"]["pmids"] == [
            "3360972",
            "3979002",
        ]


def test_r5b_preserves_title_flags_and_distinguishes_sections():
    info = _frozen_product("BC26536100")
    assert info["identity"] == "review" and not info["clinical_transfer"]
    assert info["title_review"]["status"] == "reviewed_mark"
    assert {p: r["locator"] for p, r in info["pairs"].items()} == {
        "ketoconazole": "7",
        "rifampin": "7",
        "rosuvastatin": "11",
        "riociguat": "11",
        "sildenafil": "11",
    }
    assert _frozen_product("AC50254100")["title_review"]["status"] == "quotes"
    original = M["read"](M["locations"]("r5b")[2])
    for field in (
        "permit",
        "ingredient",
        "title_review.audit_sha256",
        "title_review.section_sha256",
        "title_review.administration_sha256",
        "pairs.sildenafil.locator",
        "pairs.sildenafil.section_sha256",
        "pairs.riociguat.pmid",
    ):
        changed = deepcopy(original)
        item = changed["seats"]["C02K-2"]
        *path, name = field.split(".")
        for key in path:
            item = item[key]
        item[name] = "7"
        with pytest.raises(ValueError):
            M["extend_review"](changed, batch="r5b")
    bad = deepcopy(original)
    bad["seats"]["H01B-1"]["withheld"]["loperamide"]["pmids"] = ["7228994"]
    with pytest.raises(ValueError, match="product stop"):
        M["extend_review"](bad, batch="r5b")


def test_r6_retains_cancelled_exemplar_and_separates_eye_and_systemic_exposure():
    _, index_path, notes_path = M["locations"]("r6")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "r6") == M["read"](index_path)
    index, notes = M["extend_review"](M["read"](notes_path), batch="r6")
    assert index["snapshot"] == load_graph("20261231-r6").snapshot
    rows = list(notes["seats"].values())
    assert (
        len(rows) == 100
        and sum(len(v["captures"]) for v in index["records"].values()) == 97
    )
    assert sum(len(v["pairs"]) for v in rows) == 164
    assert sum(len(v["pairs"]) >= 3 for v in rows) == 26
    assert (
        sum(
            sum(p["status"] != "source_difference" for p in v["pairs"].values()) >= 3
            for v in rows
        )
        == 23
    )
    capsule = _frozen_product("A024390100")
    assert capsule["registry_warnings"] == ["已註銷"] and not capsule["sources"]
    eye = _frozen_product("AC44483421")
    assert eye["route"] == "ophthalmic" and not eye["pairs"]
    assert not eye["clinical_transfer"] and not capsule["clinical_transfer"]
    assert not _frozen_product("AC39429345")["pairs"]
    assert (
        _frozen_product("A020455100")["sources"][0]["scope"] == "no_interaction_heading"
    )
    altered = M["read"](notes_path)
    altered["seats"]["M02A-3"]["route"] = "ophthalmic"
    with pytest.raises(ValueError, match="Invalid stop"):
        M["extend_review"](altered, batch="r6")


def test_r6_single_product_retains_combination_study_limits():
    result = _frozen_product("BC27029100")
    assert len(result["pairs"]) == 3 and not result["clinical_transfer"]
    for pair in result["pairs"].values():
        assert pair["status"] == "different_conditions"
        assert "複方" in pair["limits"] and pair["pmids"] == ["22445438"]
    assert "禁忌" in _frozen_product("AB46283100")["pairs"]["domperidone"]["limits"]
    assert "itraconazole" not in _frozen_product("AB339471G0")["pairs"]


def test_r7c_verified_sections_and_pdf_holds():
    _, path, review = M["locations"]("r7c")
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    if cache:
        assert M["capture"](Path(cache), "r7c") == M["read"](path)
    index, notes = M["extend_review"](
        M["read"](review), Path(cache) if cache else None, "r7c"
    )
    assert index["snapshot"] == load_graph("20261231-r7c").snapshot
    rows = list(notes["seats"].values())
    assert (
        len(rows) == 111
        and sum(len(v["captures"]) for v in index["records"].values()) == 110
    )
    assert sum(len(v["pairs"]) for v in rows) == 174
    assert sum(len(v["withheld"]) for v in rows) == 19
    assert sum(len(v["pairs"]) >= 3 for v in rows) == 27
    assert (
        sum(
            sum(p["status"] != "source_difference" for p in v["pairs"].values()) >= 3
            for v in rows
        )
        == 24
    )
    assert (
        _frozen_product("A023521100")["sources"][0]["scope"] == "no_interaction_heading"
    )
    assert (
        _frozen_product("AC415451G0")["withheld"]["digoxin"]["status"]
        == "multiple_versions"
    )
    assert _frozen_product("BC09554100")["pairs"]["spironolactone"]["pmids"] == [
        "679595"
    ]
    cancelled = _frozen_product("BC23518100")
    assert cancelled["registry_warnings"] == ["已註銷"] and not cancelled["pairs"]
    assert _frozen_product("BC225015FR")["route"] == "intrauterine"
    assert _frozen_product("AC35391321")["route"] == "topical"


def test_r7c_chinese_labels_do_not_split_the_antacid_or_merge_deaths():
    names = M["reviewed_terms"]
    partners = ["aspirin", "aluminum and magnesium hydroxide", "magnesium hydroxide"]
    assert (
        names(
            "衛部藥輸字第026414號", "乙醯水楊酸、阿斯匹靈、氫氧化鋁/氫氧化鎂", partners
        )
        == {}
    )
    r = _frozen_product("BB26414100")
    assert set(r["sources"][0]["reviewed_chinese"]) == set(partners[:2])
    assert partners[-1] not in r["pairs"] and not r["clinical_transfer"]
    assert r["pairs"]["midazolam"]["locator"] == "11"
    diff = r["source_followups"]["sildenafil"]
    assert diff["status"] == "unresolved" and diff["original"] == "25657022"
    assert diff["fulltext_request"]["response"] == "access_notice"
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["fulltext_receipt"](Path(cache) / "review/full-25657022.json", "25657022")
            == diff["fulltext_request"]
        )
    with pytest.raises(ValueError, match="Missing source difference"):
        M["followups"]("C02K-1", r, through="r6")


def test_r7c_injection_allows_distinct_verified_and_disputed_partners():
    result = _frozen_product("BC25289209")
    assert result["route"] == "injection" and not result["clinical_transfer"]
    _, previous = M["extend_review"](M["read"](M["locations"]("r7c")[2]), batch="r7c")
    assert set(previous["seats"]["L01C-3"]["pairs"]) == {"carboplatin", "prednisone"}
    assert set(result["study_urls"]) == {"carboplatin", "prednisone", "doxorubicin"}
    assert result["pairs"]["doxorubicin"]["status"] == "different_conditions"
    assert result["pairs"]["doxorubicin"]["locator"] == "11"
    held = result["withheld"]["ketoconazole"]
    assert len(held["pmids"]) == 7 and "15116057" in held["pmids"]
    assert held["status"] == "unresolved"
    original = M["read"](M["locations"]("r7c")[2])
    for field in (
        "route",
        "administration_sha256",
        "composition_sha256",
        "withheld.ketoconazole.pmids",
        "withheld.ketoconazole.section_sha256",
    ):
        case = deepcopy(original)
        row = case["seats"]["L01C-3"]
        *parents, key = field.split(".")
        for parent in parents:
            row = row[parent]
        row[key] = "oral"
        with pytest.raises(ValueError):
            M["extend_review"](case, batch="r7c")
    changed = deepcopy(original)
    changed["seats"]["C09A-1"]["withheld"]["aliskiren"]["status"] = "multiple_versions"
    with pytest.raises(ValueError, match="PDF stop"):
        M["extend_review"](changed, batch="r7c")


def test_later_dispute_cannot_inherit_a_previous_direct_product_link():
    verify = M["verify_current_links"]
    note = {"pairs": {"drug": {"pmid": "101"}}, "withheld": {}}
    later = {"after": {}, "held": {"drug": ["101", "202"]}}
    with pytest.raises(ValueError, match="Prior product link"):
        verify(note, later)
    note = {
        "pairs": {},
        "withheld": {"drug": {"pmids": ["101"], "status": "unresolved"}},
    }
    with pytest.raises(ValueError, match="Prior dispute"):
        verify(note, later)


def test_r8_replay_preserves_previous_pdf_and_counts_distinct_comparisons():
    _, path, review = M["locations"]("r8b")
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    if cache:
        assert M["capture"](Path(cache), "r8b") == M["read"](path)
    index, notes = M["extend_review"](
        M["read"](review), Path(cache) if cache else None, "r8b"
    )
    assert index["snapshot"] == load_graph("20261231-r8b").snapshot
    assert len(index["records"]) == 128
    assert sum(len(v["captures"]) for v in index["records"].values()) == 126
    rows = list(notes["seats"].values())
    assert sum(len(v["pairs"]) for v in rows) == 200
    assert sum(len(v["withheld"]) for v in rows) == 23
    assert sum(len(v["pairs"]) >= 3 for v in rows) == 30
    assert (
        sum(
            sum(p["status"] != "source_difference" for p in v["pairs"].values()) >= 3
            for v in rows
        )
        == 28
    )
    digoxin = notes["seats"]["C01A-1"]
    assert digoxin["pairs"]["spironolactone"]["pmid"] == "679595"
    assert "acarbose" in digoxin["withheld"]
    assert digoxin["withheld"]["propafenone"]["pmids"] == [
        "2708548",
        "2911842",
        "3732716",
    ]
    assert "propafenone" not in digoxin["pairs"]
    changed = M["read"](review)
    changed["seats"]["C01A-1"]["withheld"]["propafenone"]["section_sha256"] = "a" * 64
    with pytest.raises(ValueError, match="PDF dispute"):
        M["extend_review"](changed, batch="r8b")


def test_r8_no_inferred_name_or_reverse_order_or_transfer_of_missing_information():
    nebivolol = _frozen_product("BC26700100")
    assert set(nebivolol["pairs"]) == {"paroxetine", "ranitidine"}
    assert "cimetine" in nebivolol["next_step"]
    levo = _frozen_product("AB47516100")
    assert set(levo["withheld"]) == {"warfarin", "theophylline"}
    assert levo["pairs"]["sucralfate"]["status"] == "different_conditions"
    assert "順序相反" in levo["pairs"]["sucralfate"]["limits"]
    colchicine = _frozen_product("NC062711G0")
    assert colchicine["sources"][0]["scope"] == "no_information"
    assert not colchicine["pairs"] and not colchicine["clinical_transfer"]
    assert "禁止併用" in _frozen_product("AC44366100")["pairs"]["colchicine"]["limits"]
    assert _frozen_product("BC030771G0")["route"] == "pending"
    propafenone = _frozen_product("BC19918100")
    check = propafenone["source_followups"]["lidocaine"]
    assert check["status"] == "unresolved" and check["original"] == "8422740"
    assert check["fulltext_request"]["response"] == "access_notice"
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["fulltext_receipt"](Path(cache) / "review/full-8422740.json", "8422740")
            == check["fulltext_request"]
        )


def test_r8_pending_product_requires_composition_and_route_to_add_a_study():
    rifampin = _frozen_product("AC44061100")
    assert rifampin["route"] == "oral"
    assert "肝毒性" in rifampin["pairs"]["isoniazid"]["limits"]
    assert rifampin["identity"] == "review" and not rifampin["clinical_transfer"]
    original = M["read"](M["locations"]("r8b")[2])
    for field in ("section_sha256", "administration_sha256"):
        doc = deepcopy(original)
        doc["seats"]["J04A-3"]["ingredient_review"][field] = "0" * 64
        with pytest.raises(ValueError, match="ingredient basis"):
            M["extend_review"](doc, batch="r8b")


def test_r9c_replay_keeps_route_dispute_on_both_products():
    _, path, review = M["locations"]("r9c")
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    if cache:
        assert M["capture"](Path(cache), "r9c") == M["read"](path)
    index, notes = M["extend_review"](
        M["read"](review), Path(cache) if cache else None, "r9c"
    )
    assert index["snapshot"] == load_graph("20261231-r9c").snapshot
    assert len(index["records"]) == 140
    assert sum(len(v["captures"]) for v in index["records"].values()) == 137
    rows = list(notes["seats"].values())
    assert sum(len(v["pairs"]) for v in rows) == 209
    assert sum(len(v["withheld"]) for v in rows) == 25
    assert sum(len(v["pairs"]) >= 3 for v in rows) == 33
    assert (
        sum(
            sum(p["status"] != "source_difference" for p in v["pairs"].values()) >= 3
            for v in rows
        )
        == 31
    )
    for code, partner in (("BC19953100", "doxorubicin"), ("BC22712221", "verapamil")):
        item = _frozen_product(code)
        assert partner not in item["pairs"]
        assert item["withheld"][partner]["pmids"] == ["3026675", "7819028"]
        access = item["withheld_access"][partner]
        assert access["3026675"][0]["response"] == "access_notice"
        assert access["7819028"][0]["response"] == "references_only"
        if src := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            for pmid in access:
                receipt = M["fulltext_receipt"](
                    Path(src) / f"review/full-{pmid}.json", pmid
                )
                assert receipt.items() <= access[pmid][0].items()
    assert "colchicine" in _frozen_product("BC19953100")["pairs"]
    assert not _frozen_product("AB47516100")["withheld_access"]
    assert not M["withheld_access"]("unrelated", item)
    bad = M["read"](review)
    bad["seats"]["C08D-2"]["withheld"]["doxorubicin"]["section_sha256"] = "a" * 64
    with pytest.raises(ValueError, match="mixed review"):
        M["extend_review"](bad, batch="r9c")


def test_r9c_salt_and_formulation_must_be_reviewed_even_with_matching_dose():
    doc = M["read"](M["locations"]("r9c")[2])
    for key in ("L01D-1", "G04B-2"):
        bad = deepcopy(doc)
        del bad["seats"][key]["ingredient_review"]
        with pytest.raises(ValueError, match="injection|ingredient basis"):
            M["extend_review"](bad, batch="r9c")
    oxy = _frozen_product("AC49153100")
    assert (
        oxy["form"] == "緩釋錠" and "未核實" in oxy["pairs"]["itraconazole"]["limits"]
    )
    assert _frozen_product("BC22712221")["pairs"]["paclitaxel"]["pmid"] == "8874332"
    assert _frozen_product("BC22868238")["route"] == "pending"
    for code in ("AC455521G0", "AC47788100"):
        item = _frozen_product(code)
        assert item["route"] == "oral" and not item["pairs"]
        assert "長效注射" in item["next_step"]


def test_references_are_not_results_even_with_a_successful_fulltext_status(tmp_path):
    path = tmp_path / "refs.json"
    path.write_text(
        '{"tool":"get_fulltext","identifiers":{"pmid":"1"},"status":"complete","content":"citations","content_sections":[{"title":"Selected References","content":"citations"}]}'
    )
    assert M["fulltext_receipt"](path, "1")["response"] == "references_only"
    path.write_text(path.read_text().replace("Selected References", "Methods"))
    assert M["fulltext_receipt"](path, "1")["response"] == "preview_only"


def test_s10b_inherited_match_moves_to_dispute_only_with_bound_recheck():
    _, path, review = M["locations"]("s10b")
    doc = M["read"](review)
    assert len(M["read"](path)["records"]) == 23
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "s10b") == M["read"](path)
    ix, notes = M["extend_review"](doc, Path(cache) if cache else None, "s10b")
    assert ix["snapshot"] == load_graph("20261231-s10b").snapshot
    rows = notes["seats"]
    assert (
        len(rows) == 148
        and sum(len(v["captures"]) for v in ix["records"].values()) == 145
    )
    assert sum(len(v["pairs"]) for v in rows.values()) == 220
    assert sum(len(v["withheld"]) for v in rows.values()) == 26
    assert sum(len(v["pairs"]) >= 3 for v in rows.values()) == 33
    assert (
        sum(
            sum(p["status"] != "source_difference" for p in v["pairs"].values()) >= 3
            for v in rows.values()
        )
        == 30
    )
    assert sum(len(M["followups"](k, v, through="s10b")) for k, v in rows.items()) == 17
    partner = "cyclophosphamide"
    old = M["read"](M["locations"]("r9c")[2])["seats"]["A04A-3"]
    assert old["pairs"][partner]["pmid"] == "22245954"
    item = _frozen_product("BC23986100")
    assert partner not in item["study_urls"] and partner not in item["pairs"]
    assert item["withheld"][partner]["pmids"] == ["21415280", "22245954"]
    assert set(item["pairs"]) == {"dexamethasone", "methylprednisolone"}
    for pmid in item["withheld"][partner]["pmids"]:
        receipt = item["withheld_access"][partner][pmid][0]
        assert receipt["response"] == "unavailable"
        if src := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            assert (
                M["fulltext_receipt"](Path(src) / f"review/full-{pmid}.json", pmid)[
                    "sha256"
                ]
                == receipt["sha256"]
            )
    for field, value in (("pmids", ["22245954"]), ("section_sha256", "a" * 64)):
        bad = deepcopy(doc)
        bad["seats"]["A04A-3"]["withheld"][partner][field] = value
        with pytest.raises(ValueError, match="Unbound mixed review"):
            M["extend_review"](bad, batch="s10b")
    del doc["seats"]["A04A-3"]
    with pytest.raises(ValueError, match="Changed addition scope"):
        M["extend_review"](doc, batch="s10b")


def test_s10b_lyophilized_and_ingredient_review_are_product_specific():
    item = _frozen_product("KC009612B5")
    assert item["form"] == "凍晶注射劑" and item["route"] == "injection"
    assert item["pairs"]["paclitaxel"]["locator"] == "11"
    assert item["source_followups"]["capecitabine"]["original"] == "22116464"
    assert item["pairs"]["cisplatin"]["status"] == "direction_only"
    assert not item["clinical_transfer"]
    assert _frozen_product("AC43572414")["route"] == "inhaled"
    assert _frozen_product("AC00480209")["identity"] == "review"
    _, index, review = M["locations"]("s10b")
    document = M["read"](review)
    for seat, field in (
        ("C01C-3", "ingredient_review"),
        ("L01F-3", "composition_sha256"),
        ("L01F-3", "administration_sha256"),
    ):
        bad = deepcopy(document)
        del bad["seats"][seat][field]
        with pytest.raises(ValueError, match="Unverified injection"):
            M["extend_review"](bad, batch="s10b")
    for seat, partner in (
        ("L01F-3", "capecitabine"),
        ("L01X-3", "itraconazole"),
        ("J02A-2", "cyclophosphamide"),
    ):
        check = _frozen_product(M["read"](index)["records"][seat]["code"])[
            "source_followups"
        ][partner]
        assert check["status"] == "unresolved"
        if src := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            pmid = check["original"]
            assert (
                M["fulltext_receipt"](Path(src) / f"review/full-{pmid}.json", pmid)
                == check["fulltext_request"]
            )


def test_s11c_replay_protects_nasal_route_and_two_distinct_section_hits():
    _, path, review = M["locations"]("s11c")
    doc = M["read"](review)
    assert len(M["read"](path)["records"]) == 22
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "s11c") == M["read"](path)
    index, notes = M["extend_review"](doc, Path(cache) if cache else None, "s11c")
    assert index["snapshot"] == load_graph("20261231-s11c").snapshot
    assert sum(len(r["captures"]) for r in index["records"].values()) == 156
    seats = notes["seats"]
    assert len(seats) == 157 and sum(len(v["pairs"]) for v in seats.values()) == 225
    assert sum(len(v["withheld"]) for v in seats.values()) == 31
    assert sum(len(v["pairs"]) >= 3 for v in seats.values()) == 34
    assert (
        sum(
            sum(p["status"] != "source_difference" for p in v["pairs"].values()) >= 3
            for v in seats.values()
        )
        == 30
    )
    assert (
        sum(len(M["followups"](k, v, through="s11c")) for k, v in seats.items()) == 18
    )
    item = _frozen_product("BC248774FK")
    assert item["route"] == "intranasal" and not item["clinical_transfer"]
    assert not item["study_urls"] and not item["pairs"]
    assert {k: v["locator"] for k, v in item["withheld"].items()} == {
        "ketoconazole": "7",
        "vilanterol": "11",
    }
    for field, value in (
        ("locator", "7"),
        ("section_sha256", "a" * 64),
        ("administration_sha256", "b" * 64),
        ("composition_sha256", "c" * 64),
        ("pmids", ["23116485"]),
    ):
        bad = deepcopy(doc)
        bad["seats"]["R01A-1"]["withheld"]["vilanterol"][field] = value
        with pytest.raises(ValueError, match="Unbound nasal label"):
            M["extend_review"](bad, batch="s11c")
    doc["seats"]["R01A-1"]["route"] = "inhaled"
    with pytest.raises(ValueError, match="Invalid stop"):
        M["extend_review"](doc, batch="s11c")


def test_s11c_retains_disputes_and_separates_kinetic_comparators():
    ace = _frozen_product("AC425841G0")
    assert "amiloride" not in ace["pairs"]
    assert ace["withheld"]["amiloride"]["pmids"] == ["2824540", "2831788"]
    receipt = ace["withheld_access"]["amiloride"]["2824540"][0]
    assert receipt["response"] == "access_notice"
    chemo = _frozen_product("BC12601100")
    assert "aprepitant" not in chemo["study_urls"]
    assert set(chemo["withheld_access"]["aprepitant"]) == {"21415280", "22245954"}
    check = chemo["source_followups"]["busulfan"]
    assert (
        check["original"] == "23583825"
        and check["fulltext_request"]["response"] == "preview_only"
    )
    if src := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["fulltext_receipt"](Path(src) / "review/full-23583825.json", "23583825")
            == check["fulltext_request"]
        )
        assert (
            M["fulltext_receipt"](Path(src) / "review/full-2824540.json", "2824540")[
                "sha256"
            ]
            == receipt["sha256"]
        )
    assert (
        _frozen_product("B0215491CC")["sources"][0]["scope"] == "no_interaction_heading"
    )


def test_s12_direction_and_day_are_preserved_without_relaxing_salt_checks():
    _, path, review = M["locations"]("s12")
    doc = M["read"](review)
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    if cache:
        assert M["capture"](Path(cache), "s12") == M["read"](path)
    index, notes = M["extend_review"](doc, Path(cache) if cache else None, "s12")
    assert index["snapshot"] == load_graph("20261231-s12").snapshot
    seats = notes["seats"]
    assert len(seats) == 161
    assert sum(len(r["captures"]) for r in index["records"].values()) == 160
    assert sum(len(v["pairs"]) for v in seats.values()) == 231
    assert sum(len(M["followups"](k, v, through="s12")) for k, v in seats.items()) == 19
    assert (
        sum(
            sum(p["status"] != "source_difference" for p in v["pairs"].values()) >= 3
            for v in seats.values()
        )
        == 31
    )
    row = _frozen_product("AC46989100")
    link = row["source_followups"]["cimetidine"]
    assert link["original"] == "9839762" and link["status"] == "unresolved"
    assert row["identity"] == "review" and not row["clinical_transfer"]
    if src := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["fulltext_receipt"](Path(src) / "review/full-9839762.json", "9839762")
            == link["fulltext_request"]
        )
    assert _frozen_product("AC43632100")["route"] == "pending"
    assert _frozen_product("AC169321G0")["sources"][0]["scope"] == "no_information"
    bad = deepcopy(doc)
    bad["seats"]["N06D-2"]["ingredient_review"]["registered"] = ["DONEPEZIL"]
    with pytest.raises(ValueError, match="ingredient basis"):
        M["extend_review"](bad, batch="s12")


def test_s12_access_notice_never_substitutes_for_article_text():
    folder = M["ROOT"]
    receipt = folder / "s12-receipts.json"
    logs = M["read"](folder / "s12-access.json")
    assert logs["receipts_sha256"] == M["SHA"](receipt)
    assert set(logs["papers"]) == {"11361053", "12796075"}
    for pid, item in logs["papers"].items():
        assert pid in M["read"](receipt)[item["search"]]["pmids"]
        assert item["fulltext_request"]["response"] == "access_notice"
        if src := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            assert (
                M["fulltext_receipt"](Path(src) / f"review/full-{pid}.json", pid)
                == item["fulltext_request"]
            )


def test_s13_new_discrepancy_keeps_the_original_and_requires_a_unique_permit():
    _, path, review = M["locations"]("s13b")
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    if cache:
        assert M["capture"](Path(cache), "s13b") == M["read"](path)
    index, notes = M["extend_review"](
        M["read"](review), Path(cache) if cache else None, "s13b"
    )
    assert index["snapshot"] == load_graph("20261231-s13b").snapshot
    seats = notes["seats"]
    assert len(seats) == 164 and sum(len(v["pairs"]) for v in seats.values()) == 232
    assert sum(len(r["captures"]) for r in index["records"].values()) == 162
    assert (
        sum(len(M["followups"](k, v, through="s13b")) for k, v in seats.items()) == 20
    )
    row = _frozen_product("AC46989100")
    assert {k: v["original"] for k, v in row["source_followups"].items()} == {
        "cimetidine": "9839762",
        "ketoconazole": "9839763",
    }
    if src := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["fulltext_receipt"](Path(src) / "review/full-9839763.json", "9839763")
            == row["source_followups"]["ketoconazole"]["fulltext_request"]
        )
    pending = _frozen_product("BC26421100")
    assert pending["route"] == "pending" and pending["permit"] is None
    assert not pending["study_urls"] and not pending["clinical_transfer"]


def test_s14_formulation_footnotes_cannot_replace_a_partner_comparison():
    _, path, review = M["locations"]("s14b")
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    if cache:
        assert M["capture"](Path(cache), "s14b") == M["read"](path)
    doc = M["read"](review)
    index, notes = M["extend_review"](doc, Path(cache) if cache else None, "s14b")
    assert index["snapshot"] == load_graph("20261231-s14b").snapshot
    assert len(notes["seats"]) == 169
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 236
    assert sum(len(v["captures"]) for v in index["records"].values()) == 166
    row = _frozen_product("BC27086100")
    assert set(row["study_urls"]) == {"cobicistat", "rifampin"}
    assert row["withheld"]["rilpivirine"]["status"] == "background_regimen"
    assert row["pairs"]["cobicistat"]["locator"] == "11"
    assert not row["clinical_transfer"]
    for change in [
        {"section_sha256": "0" * 64},
        {"pmids": ["30815689"]},
        {"locator": "7"},
    ]:
        bad = deepcopy(doc)
        bad["seats"]["J05A-1"]["withheld"]["rilpivirine"].update(change)
        with pytest.raises(ValueError, match="background regimen"):
            M["extend_review"](bad, batch="s14b")


def test_s14_preview_only_and_access_notices_have_separate_receipts():
    root = M["ROOT"]
    log = M["read"](root / "s14-access.json")
    assert log["papers"]["31561580"]["fulltext_request"]["response"] == "preview_only"
    for pmid, r in log["papers"].items():
        tag = r["search"].split("-")[0]
        path = root / f"{tag}-receipts.json"
        assert log["receipts_sha256"][tag] == M["SHA"](path)
        assert pmid in M["read"](path)[r["search"]]["pmids"]
        assert r["next_step"] and r["limits"]
        if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            p = Path(cache) / "review" / f"full-{pmid}.json"
            assert M["fulltext_receipt"](p, pmid) == r["fulltext_request"]
            if pmid == "31561580":
                v = r["measurements"]
                assert all(
                    f"{v[f'inr_{when}_mean']} ± {v[f'inr_{when}_sd']}"
                    in M["read"](p)["content"]
                    for when in ("before", "after")
                )


def test_s15_check_routes_of_the_representative_and_bind_all_eligible_studies():
    _, path, review = M["locations"]("s15b")
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    if cache:
        assert M["capture"](Path(cache), "s15b") == M["read"](path)
    doc = M["read"](review)
    index, notes = M["extend_review"](doc, Path(cache) if cache else None, "s15b")
    assert index["snapshot"] == load_graph("20261231-s15b").snapshot
    assert len(notes["seats"]) == 175
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 238
    assert sum(len(v["captures"]) for v in index["records"].values()) == 172
    screens = [
        v["route_screen"] for v in notes["seats"].values() if "route_screen" in v
    ]
    assert len(screens) == 6 and sum(len(v["studies"]) for v in screens) == 20
    row = _frozen_product("BC14967100")
    assert set(row["source_followups"]) == {"ethinyl estradiol", "norethindrone"}
    assert row["route_screen"]["studies"]["32325076"]["status"] == "unknown"
    assert not row["clinical_transfer"]
    atropine = _frozen_product("AC47473421")["route_screen"]
    assert atropine["scope"] == "route_only" and all(
        v["status"] == "different_route" for v in atropine["studies"].values()
    )
    assert (
        _frozen_product("BC07538100")["route_screen"]["studies"]["2328551"]["status"]
        == "different_route"
    )
    bad = deepcopy(doc)
    del bad["route_screens"]["C02D-2"]["studies"]["2328551"]
    with pytest.raises(ValueError, match="Incomplete route"):
        M["extend_review"](bad, batch="s15b")
    bad = deepcopy(doc)
    bad["route_screens"]["S01F-2"]["source_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="original product"):
        M["extend_review"](bad, batch="s15b")


def test_s15_access_limits_do_not_turn_a_case_series_into_a_trial():
    path = M["ROOT"] / "s15-receipts.json"
    log = M["read"](M["ROOT"] / "s15-access.json")
    assert log["receipts_sha256"] == M["SHA"](path)
    assert "Case Reports" in log["papers"]["18657132"]["limits"]
    assert log["papers"]["32325076"]["fulltext_request"]["response"] == "preview_only"
    for pmid, r in log["papers"].items():
        assert pmid in M["read"](path)[r["search"]]["pmids"]
        assert r["next_step"] and r["limits"]
        if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            p = Path(cache) / "review" / f"full-{pmid}.json"
            assert M["fulltext_receipt"](p, pmid) == r["fulltext_request"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        row = _frozen_product("BC14967100")
        assert all(
            v["fulltext_request"]
            == M["fulltext_receipt"](
                Path(cache) / "review/full-15116059.json", "15116059"
            )
            for v in row["source_followups"].values()
        )


def test_registry_text_audit_keeps_all_seats_and_stops_on_esters_and_mixtures():
    report = M["name_audit"]()
    assert report == M["read"](M["ROOT"] / "name-audit-114.json")
    assert report["slots"] == 459 and report["counts"] == {
        "literal_match": 277,
        "different_text": 160,
        "no_registered_name": 19,
        "multiple_registered_names": 3,
    }
    assert len(report["review"]) == 222
    assert (
        sum(r["identity"] == "concordant_fields" for r in report["review"].values())
        == 44
    )
    assert report["review"]["G03C-1"]["registered_names"] == ["ESTRADIOL VALERATE"]
    assert not any(r["clinical_transfer"] for r in report["review"].values())
    r = M["compare_names"](
        {"example_code": "X", "name": "A"},
        {"status": "review", "ingredients": ["A", "B"]},
    )
    assert r["status"] == "multiple_registered_names"


def test_s16_injectable_ester_cannot_borrow_oral_or_transdermal_results():
    _, path, review = M["locations"]("s16b")
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    if cache:
        assert M["capture"](Path(cache), "s16b") == M["read"](path)
    doc = M["read"](review)
    index, notes = M["extend_review"](doc, Path(cache) if cache else None, "s16b")
    assert index["snapshot"] == load_graph("20261231-s16b").snapshot
    assert len(notes["seats"]) == 182
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 241
    assert sum(len(v["captures"]) for v in index["records"].values()) == 181
    row = _frozen_product("AC13985209")
    assert row["identity"] == "concordant_fields"
    assert (
        row["name_screen"]["status"] == "different_text"
        and not row["clinical_transfer"]
    )
    assert row["route_screen"]["product_route"] == "intramuscular"
    assert all(
        s["status"] == "different_route"
        for s in row["route_screen"]["studies"].values()
    )
    assert (
        _frozen_product("AC439911G0")["route_screen"]["studies"]["33915288"]["status"]
        == "mixed_routes"
    )
    bad = deepcopy(doc)
    del bad["route_screens"]["D05B-2"]["source_sha256s"][1]
    with pytest.raises(ValueError, match="original product"):
        M["extend_review"](bad, batch="s16b")
    bad = deepcopy(doc)
    bad["route_screens"]["G03B-1"]["administration_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="injection route"):
        M["extend_review"](bad, batch="s16b")


def test_s16_preserve_the_combined_antibiotic_and_conflicting_confidence_bounds():
    row = _frozen_product("BC09147100")
    assert row["sources"][0]["reviewed_combination"] == {
        "co-trimoxazole": "trimethoprim/sulfamethoxazole"
    }
    assert set(row["pairs"]) == {"infliximab", "mesalazine", "co-trimoxazole"}
    dispute = row["source_followups"]["co-trimoxazole"]
    assert dispute["status"] == "unresolved" and dispute["original"] == "4609544"
    assert not row["clinical_transfer"]
    path = M["ROOT"] / "s16-receipts.json"
    log = M["read"](M["ROOT"] / "s16-access.json")
    assert log["receipts_sha256"] == M["SHA"](path)
    study = log["papers"]["41667130"]
    assert study["intervals"] == {
        "abstract": [2.35, -5.71],
        "results_preview": [2.35, 5.71],
    }
    assert study["fulltext_request"]["response"] == "preview_only"
    for pmid, r in {**log["papers"], "4609544": dispute}.items():
        assert pmid in M["read"](path)[r["search"]]["pmids"]
        assert r["next_step"] and r["limits"]
        if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            p = Path(cache) / "review" / f"full-{pmid}.json"
            assert M["fulltext_receipt"](p, pmid) == r["fulltext_request"]
            if pmid == "41667130":
                assert "2.35–5.71" in M["read"](p)["content"]
                hit = M["read"](Path(cache) / "hits/s16-dutasteride.json")
                assert any(
                    a["pmid"] == pmid and "2.35 to -5.71" in a["abstract"]
                    for a in hit["items"]
                )


def test_s17_antibody_identity_and_ginkgo_synonym_bind_to_specific_inserts():
    from pharmacy_mcp.domain.models.ddi import CETUXIMAB_NAME as name

    _, path, review = M["locations"]("s17b")
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    if cache:
        assert M["capture"](Path(cache), "s17b") == M["read"](path)
    doc = M["read"](review)
    index, notes = M["extend_review"](doc, Path(cache) if cache else None, "s17b")
    graph = load_graph("20261231-s17b")
    assert index["snapshot"] == graph.snapshot
    assert (
        len(notes["seats"]) == 188
        and sum(len(v["pairs"]) for v in notes["seats"].values()) == 249
    )
    assert sum(len(v["captures"]) for v in index["records"].values()) == 187
    row = index["records"]["L01F-2"]
    assert row["name"].lower() == name["registered"]
    assert (row["permit"], row["code"]) == (name["permit"], name["code"])
    assert (
        row["captures"][0]["section_sha256"][name["section"]] == name["section_sha256"]
    )
    assert graph.reports["research"][name["pmid"]]["xml_sha256"] == name["xml_sha256"]
    assert _frozen_product("AC406991G0")["sources"][0]["reviewed_synonym"] == {
        "aspirin": "acetylsalicylic acid"
    }
    assert all(
        v["status"] == "different_route"
        for v in notes["seats"]["N05A-2"]["route_screen"]["studies"].values()
    )
    bad = deepcopy(doc)
    del bad["route_screens"]["L01F-2"]["studies"]["31788317"]
    with pytest.raises(ValueError, match="Incomplete route"):
        M["extend_review"](bad, batch="s17b")
    bad = deepcopy(doc)
    bad["seats"]["L01F-2"]["composition_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="Unverified injection"):
        M["extend_review"](bad, batch="s17b")


def test_s17_reviewed_sources_replay_table_means_without_replacing_text():
    import xml.etree.ElementTree as ET

    path = M["ROOT"] / "s17-receipts.json"
    log = M["read"](M["ROOT"] / "s17-access.json")
    assert log["receipts_sha256"] == M["SHA"](path)
    receipts = M["read"](path)
    excluded = log["excluded"]
    assert excluded["id"] not in receipts and excluded["replacement"] in receipts
    papers = log["papers"]
    assert len(papers) == 14
    for pid, rec in papers.items():
        assert pid in receipts[rec["search"]]["pmids"]
        assert rec["limits"] and rec["next_step"]
    means = papers["27225130"]["cycle_3_4_nm"]
    assert means["reported"]["Abi"] == [191.2, 372.4] and means["n"] == 16
    assert means["table_mean"]["Abi"] == [191.490625, 372.97625]
    if root := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(root)
        hit = cache / "hits" / (excluded["id"] + ".json")
        assert (
            M["SHA"](hit) == excluded["sha256"]
            and M["read"](hit)["warnings"] == excluded["warnings"]
        )
        for pid, rec in papers.items():
            assert (
                M["fulltext_receipt"](cache / "review" / f"full-{pid}.json", pid)
                == rec["fulltext_request"]
            )
            if "pmcid" in rec:
                assert (
                    M["SHA"](cache / "review" / (rec["pmcid"] + ".xml"))
                    == rec["xml_sha256"]
                )
        hits = M["read"](cache / "hits/s17-cetuximab.json")["items"]
        for pid in ["31788317", "27630318", "16051481"]:
            assert (
                "Cetuximab" in next(i for i in hits if i["pmid"] == pid)["mesh_terms"]
            )
        table = ET.parse(cache / "review/PMC5111629.xml").find(
            ".//table-wrap[@id='T3']"
        )
        assert table is not None and table.findtext("label") == "Extended Data Table 3"
        rows = table.findall(".//tr")
        for i, drug in enumerate(["Abi", "D4A", "alpha"]):
            for j in range(2):
                cells = [v.text for v in rows[1 + 3 * i + j].findall("td")]
                assert cells[-17] == f"cycle {3 + j}"
                assert sum(map(Decimal, cells[-16:])) / 16 == Decimal(
                    str(means["table_mean"][drug][j])
                )


def test_s18_aliases_require_composition_and_all_three_injection_routes():
    _, path, review = M["locations"]("s18b")
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    if cache:
        assert M["capture"](Path(cache), "s18b") == M["read"](path)
    doc = M["read"](review)
    index, notes = M["extend_review"](doc, Path(cache) if cache else None, "s18b")
    assert index["snapshot"] == load_graph("20261231-s18b").snapshot
    assert len(notes["seats"]) == 192
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 252
    assert sum(len(v["captures"]) for v in index["records"].values()) == 191
    for seat in ["A07E-1", "A07E-2", "A11G-1"]:
        row = index["records"][seat]
        link = notes["seats"][seat]["name_match"]
        assert link["section_sha256"] == row["captures"][0]["section_sha256"]["1"]
        assert not link["clinical_transfer"]
    mesalazine = _frozen_product("BC24962112")
    assert mesalazine["form"] == "顆粒劑" and set(mesalazine["pairs"]) == {
        "azathioprine",
        "mercaptopurine",
    }
    assert len(mesalazine["route_screen"]["studies"]["24868146"]["partners"]) == 4
    screen = _frozen_product("NC06513212")["route_screen"]
    assert set(screen["product_routes"]) == {
        "subcutaneous",
        "intramuscular",
        "intravenous",
    }
    assert screen["studies"]["24601693"]["status"] == "different_route"
    assert screen["studies"]["7589058"]["status"] == "unknown"
    bad = deepcopy(doc)
    injection = bad["route_screens"]["A11G-1"]
    del injection["injection_routes"]
    injection["injection_route"] = "intravenous"
    with pytest.raises(ValueError, match="Unbound injection"):
        M["extend_review"](bad, batch="s18b")
    bad = deepcopy(doc)
    bad["seats"]["A07E-2"]["ingredient_review"]["registered"] = ["MESALAZINE"]
    with pytest.raises(ValueError, match="Unverified ingredient"):
        M["extend_review"](bad, batch="s18b")


def test_s19_glucagon_routes_are_indication_specific():
    _, path, review = M["locations"]("s19b")
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    if cache:
        assert M["capture"](Path(cache), "s19b") == M["read"](path)
    doc = M["read"](review)
    index, notes = M["extend_review"](doc, Path(cache) if cache else None, "s19b")
    assert index["snapshot"] == load_graph("20261231-s19b").snapshot
    assert len(notes["seats"]) == 195
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 253
    assert sum(len(v["captures"]) for v in index["records"].values()) == 194
    screen = _frozen_product("KC00735209")["route_screen"]
    assert not screen["clinical_transfer"]
    assert screen["studies"]["3019152"]["status"] == "unknown"
    for pid in ["11079278", "33103603"]:
        study = screen["studies"][pid]
        assert study["status"] == "depends_on_indication"
        assert study["route_status_by_indication"] == {
            "severe_hypoglycemia": "different_route",
            "diagnostic_gastrointestinal_motility": "same_route",
        }
    bad = deepcopy(doc)
    bad["route_screens"]["H04A-1"]["indication_routes"]["severe_hypoglycemia"].append(
        "intravenous"
    )
    with pytest.raises(ValueError, match="indication-specific"):
        M["extend_review"](bad, batch="s19b")
    for seat, status in [("J01E-2", "same_route"), ("S01A-1", "different_route")]:
        row = notes["seats"][seat]
        assert not row["pairs"]
        studies = row["route_screen"]["studies"]
        assert studies["24868146"]["status"] == status
        assert studies["15470330"]["status"] == "unknown"


def test_s20_separate_visual_inspection_from_approved_label_and_product_claims():
    _, path, review = M["locations"]("s20b")
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    if cache:
        assert M["capture"](Path(cache), "s20b") == M["read"](path)
    doc = M["read"](review)
    index, notes = M["extend_review"](doc, Path(cache) if cache else None, "s20b")
    assert index["snapshot"] == load_graph("20261231-s20b").snapshot
    assert len(notes["seats"]) == 198
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 257
    assert sum(len(v["captures"]) for v in index["records"].values()) == 198
    product = _frozen_product("BC24027100")
    assert product["source_followups"].keys() == {"acetaminophen", "rifampin"}
    for follow in product["source_followups"].values():
        assert (
            follow["status"] == "unresolved"
            and follow["fulltext_request"]["response"] == "access_notice"
        )
        if directory := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            pid = follow["original"]
            assert (
                M["fulltext_receipt"](
                    Path(directory) / "review" / f"full-{pid}.json", pid
                )
                == follow["fulltext_request"]
            )
    assert product["pairs"]["acetaminophen"]["status"] == "source_difference"
    assert product["pairs"]["rifampin"]["status"] == "source_difference"
    assert product["withheld"]["simvastatin"]["pmids"] == ["14612892"]
    assert (
        product["withheld_access"]["simvastatin"]["14612892"][0]["pmcid"]
        == "PMC2394453"
    )
    assert product["route_screen"]["studies"]["21219400"]["status"] == "unknown"
    assert (
        notes["seats"]["G04C-1"]["pairs"]["paroxetine"]["status"]
        == "different_conditions"
    )
    ox = _frozen_product("AC33873229")
    assert (
        ox["approved_label_version"] is None
        and not ox["clinical_transfer"]
        and not ox["pairs"]
    )
    assert len(ox["route_screen"]["visual_pages"]) == 2
    assert ox["route_screen"]["studies"]["19741494"]["status"] == "unknown"
    row = index["records"]["H01B-2"]
    partners = {
        "calcium chloride": ["25935422"],
        "phenylephrine": ["19741494"],
        "dexmedetomidine": ["35524415"],
    }
    for field in ["visual_pages", "source_sha256s"]:
        screen = deepcopy(doc["route_screens"]["H01B-2"])
        screen[field].pop()
        with pytest.raises(ValueError):
            M["screen_routes"](row, "injection", partners, screen)


def test_s21_failed_download_is_bound_to_one_attempt_and_cannot_match_route():
    _, path, review = M["locations"]("s21b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "s21b") == M["read"](path)
    doc = M["read"](review)
    index, notes = M["extend_review"](doc, batch="s21b")
    assert len(notes["seats"]) == 202
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 257
    assert sum(len(v["captures"]) for v in index["records"].values()) == 199
    queue = M["retry_plan"]("s21b")
    assert queue.keys() == {"G03D-2", "J01A-2", "L01A-3"}
    for key, row in queue.items():
        view = notes["seats"][key]
        assert not view["pairs"] and row["next_step"]
        assert view["route_screen"]["scope"] == "retrieval_pending"
        assert {s["status"] for s in view["route_screen"]["studies"].values()} == {
            "unknown"
        }
    info = _frozen_product("AC56316100")
    assert info["sources"] and not info["clinical_transfer"]
    assert info["prior_timeout"]["exit_code"] == 28
    assert info["approved_label_version"] is None
    assert not notes["seats"]["G03C-1"]["pairs"]
    bad = deepcopy(doc)
    bad["route_screens"]["J01A-2"]["attempt_sha256"] = queue["L01A-3"]["receipt_sha256"]
    with pytest.raises(ValueError, match="pending route"):
        M["extend_review"](bad, batch="s21b")
    bad = deepcopy(doc)
    bad["seats"]["G03D-2"]["route"] = "oral"
    with pytest.raises(ValueError, match="pending insert"):
        M["extend_review"](bad, batch="s21b")


def test_s22_retry_is_append_only_and_unranked_attempts_cannot_create_matches():
    _, path, review = M["locations"]("s22b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "s22b") == M["read"](path)
    index, notes = M["extend_review"](M["read"](review), batch="s22b")
    assert len(notes["seats"]) == 204
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 257
    assert sum(len(v["captures"]) for v in index["records"].values()) == 200
    queue = M["retry_plan"]("s22b")
    assert queue.keys() == {"G03D-2", "J01A-2", "L01A-3", "D06A-3"}
    history = notes["seats"]["L01A-3"]["attempt_history"]
    assert len(history) == 2 and history[-1]["observed"] == queue["L01A-3"]["observed"]
    assert not notes["seats"]["C03D-2"]["pairs"]
    assert not index["records"]["D06A-3"]["captures"]
    for digest, attempt in [
        (history[0]["receipt_sha256"], history[1]),
        (history[1]["receipt_sha256"], history[0]),
        (history[1]["receipt_sha256"], queue["G03D-2"]),
    ]:
        with pytest.raises(ValueError, match="Broken retry chain"):
            M["append_attempts"](notes, index["records"], {"L01A-3": (digest, attempt)})
    for pid, row in M["read"](M["ROOT"] / "s22-access.json")["papers"].items():
        source = M["ROOT"] / row["source"]
        assert (
            M["SHA"](source) == row["source_sha256"]
            and row["next_step"]
            and row["limits"]
        )
        if pid == "32006590":
            assert M["read"](source)["papers"][pid]["search"] == row["search"]
        else:
            assert pid in M["read"](source)[row["search"]]["pmids"]
        if directory := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            assert row["fulltext_request"] == M["fulltext_receipt"](
                Path(directory) / f"review/full-{pid}.json", pid
            )


def test_s23_distinct_exemplars_do_not_inherit_research_routes():
    _, path, review = M["locations"]("s23b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "s23b") == M["read"](path)
    ix, notes = M["extend_review"](M["read"](review), batch="s23b")
    assert len(notes["seats"]) == 210
    assert sum(len(r["captures"]) for r in ix["records"].values()) == 200
    assert sum(len(r["pairs"]) for r in notes["seats"].values()) == 257
    assert len(M["retry_plan"]("s23b")) == 10
    for key, pid, route in [
        ("A12B-1", "6101508", "intravenous"),
        ("B05X-3", "6101508", "intravenous"),
        ("R03B-3", "25956072", "inhaled"),
        ("C01D-1", "15772515", "intraarterial"),
    ]:
        row = notes["seats"][key]
        assert not row["pairs"] and row["route"] == "pending"
        study = row["route_screen"]["studies"][pid]
        assert (study["route"], study["status"]) == (route, "unknown")
    assert ix["records"]["A12B-1"]["form"] != ix["records"]["B05X-3"]["form"]


def test_s24_pending_insert_reused_for_changed_study_without_another_attempt():
    _, path, review = M["locations"]("s24b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "s24b") == M["read"](path)
    ix, notes = M["extend_review"](M["read"](review), batch="s24b")
    assert len(notes["seats"]) == 213
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 258
    assert len(M["retry_plan"]("s24b")) == 13
    original = M["read"](M["locations"]("s23b")[1])["records"]["C01D-1"]
    assert ix["records"]["C01D-1"] == original
    assert "attempt_history" not in notes["seats"]["C01D-1"]
    study = notes["seats"]["C01D-1"]["route_screen"]["studies"]["9676716"]
    assert (study["route"], study["status"]) == ("intracoronary", "unknown")
    assert notes["seats"]["H03A-1"]["pairs"]["propylthiouracil"]["pmid"] == "805160"
    screen = deepcopy(M["read"](review)["route_screens"]["C01D-1"])
    screen["attempt_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="pending route"):
        M["screen_routes"](original, "pending", {}, screen)


def test_timeout_export_rejects_duplicate_and_unexpected_fields(tmp_path):
    import json

    ledger = M["read"](M["ROOT"] / "insert-retry-s25b.json")
    row = ledger["attempts"]["S01F-3"].copy()
    row.pop("receipt_sha256")
    row.pop("reason")
    row["error"] = "curl: (28) Operation timed out after 30000 milliseconds"
    path = tmp_path / "attempts.jsonl"
    path.write_text(json.dumps(row) + "\n")
    valid = M["timeout_attempts"](path)
    assert "error" not in valid["S01F-3"]
    for raw in [
        "",
        json.dumps(row) + "\n" + json.dumps(row),
        json.dumps(row | {"error": "unrelated failure"}),
        json.dumps(row | {"debug": "not public"}),
    ]:
        path.write_text(raw)
        with pytest.raises(ValueError, match="timeout"):
            M["timeout_attempts"](path)
    seats = M["cohort"]("s25b")[0]
    for change in [
        {"code": "incorrect"},
        {"bytes": 1},
        {"bytes": False},
        {"exit_code": 0},
        {"observed": "2027-01-01"},
    ]:
        with pytest.raises(ValueError, match="Unbound"):
            M["validate_attempts"]({"S01F-3": valid["S01F-3"] | change}, seats)


def test_s25_timeout_ledger_replay_and_route_limits():
    _, index, review = M["locations"]("s25b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        for batch in ("s22b", "s25b"):
            raw = Path(cache).parent / f"{batch[:-1]}retry-fail.jsonl"
            if raw.exists():
                assert M["timeout_ledger"](raw, batch) == M["read"](
                    M["ROOT"] / f"insert-retry-{batch}.json"
                )
        assert M["capture"](Path(cache), "s25b") == M["read"](index)
    ix, notes = M["extend_review"](M["read"](review), batch="s25b")
    assert len(notes["seats"]) == 218 and len(M["retry_plan"]("s25b")) == 18
    assert sum(len(v["captures"]) for v in ix["records"].values()) == 200
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 258
    assert "R03D-2" not in ix["records"]
    for key, pmid, route in [
        ("B05B-3", "11371412", "inhaled"),
        ("S01F-3", "39815060", "intravenous"),
        ("R03A-1", "8131528", "subcutaneous"),
    ]:
        case = notes["seats"][key]
        study = case["route_screen"]["studies"][pmid]
        assert not case["pairs"] and (study["route"], study["status"]) == (
            route,
            "unknown",
        )


def test_s26_all_insert_versions_must_timeout_independently():
    attempts = M["read"](M["ROOT"] / "insert-retry-s26b.json")["attempts"]
    group = attempts["B05X-1"]
    rows = group["receipts"]
    seats = M["cohort"]("s26b")[0]
    assert len(rows) == len(set(group["sources"])) == 3
    assert M["group_timeouts"](rows[::-1]) == group
    with pytest.raises(ValueError, match="Duplicate timeout"):
        M["group_timeouts"]([rows[0], rows[0]])
    for changed in [
        M["group_timeouts"](rows[:2]),
        rows[0] | {"source": ";".join(group["sources"])},
        M["group_timeouts"]([rows[0] | {"bytes": 1}, *rows[1:]]),
        M["group_timeouts"]([rows[0] | {"permit": "unrelated"}, *rows[1:]]),
        group | {"receipt_sha256": "0" * 64},
    ]:
        with pytest.raises(ValueError, match="Unbound"):
            M["validate_attempts"]({"B05X-1": changed}, seats)


def test_s26_pending_routes_and_receipts_replay():
    _, index, review = M["locations"]("s26b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        raw = Path(cache).parent / "s26retry-fail.jsonl"
        if raw.exists():
            assert M["timeout_ledger"](raw, "s26b") == M["read"](
                M["ROOT"] / "insert-retry-s26b.json"
            )
        assert M["capture"](Path(cache), "s26b") == M["read"](index)
    ix, notes = M["extend_review"](M["read"](review), batch="s26b")
    plan = M["retry_plan"]("s26b")
    assert len(notes["seats"]) == 224 and len(plan) == 24
    assert len(plan["B05X-1"]["receipts"]) == 3
    assert sum(len(v["captures"]) for v in ix["records"].values()) == 200
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 258
    for key, pmid, route in [
        ("B05X-1", "8497817", "inhaled"),
        ("R01A-2", "17002709", "intranasal"),
        ("C01E-3", "9554347", "intraurethral"),
        ("C01E-3", "7771004", "intracavernosal"),
    ]:
        case = notes["seats"][key]
        study = case["route_screen"]["studies"][pmid]
        assert not case["pairs"] and (study["route"], study["status"]) == (
            route,
            "unknown",
        )


def test_s27_pending_routes_and_receipts_replay():
    _, index, review = M["locations"]("s27b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        raw = Path(cache).parent / "s27retry-fail.jsonl"
        if raw.exists():
            assert M["timeout_ledger"](raw, "s27b") == M["read"](
                M["ROOT"] / "insert-retry-s27b.json"
            )
        assert M["capture"](Path(cache), "s27b") == M["read"](index)
    ix, notes = M["extend_review"](M["read"](review), batch="s27b")
    plan = M["retry_plan"]("s27b")
    assert len(notes["seats"]) == 230 and len(plan) == 30
    assert len(plan["B05X-1"]["receipts"]) == 3
    assert sum(len(v["captures"]) for v in ix["records"].values()) == 200
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 258
    first = M["read"](M["ROOT"] / "insert-retry-s25b.json")["attempts"]["R03D-2"]
    assert first["receipt_sha256"] != plan["R03D-2"]["receipt_sha256"]
    assert first["observed"] < plan["R03D-2"]["observed"]
    assert (
        notes["seats"]["G03C-1"]["route_screen"]["studies"]["2209876"]["route"]
        == "oral"
    )
    for key, pmid, route in [
        ("R03D-2", "14650101", "oral"),
        ("G03C-2", "9352971", "intravenous"),
        ("G03C-2", "2209876", "unknown"),
        ("G03H-1", "2998129", "unknown"),
    ]:
        case = notes["seats"][key]
        study = case["route_screen"]["studies"][pmid]
        assert not case["pairs"] and (study["route"], study["status"]) == (
            route,
            "unknown",
        )


def test_s28_registry_links_do_not_imply_insert_or_product_applicability():
    _, index, review = M["locations"]("s28b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        raw = Path(cache).parent / "s28retry-fail.jsonl"
        if raw.exists():
            assert M["timeout_ledger"](raw, "s28b") == M["read"](
                M["ROOT"] / "insert-retry-s28b.json"
            )
        assert M["capture"](Path(cache), "s28b") == M["read"](index)
    ix, notes = M["extend_review"](M["read"](review), batch="s28b")
    plan = M["retry_plan"]("s28b")
    assert len(notes["seats"]) == 236 and len(plan) == 36
    assert len(plan["D04A-1"]["receipts"]) == 3
    assert sum(len(v["captures"]) for v in ix["records"].values()) == 200
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 258
    for k in ("A11C-1", "D05A-2"):
        case = notes["seats"][k]
        assert not case["name_match"]["clinical_transfer"] and not case["pairs"]
        assert case["name_match"]["basis"] == "registry_spelling"
        assert not ix["records"][k]["captures"]
        study = case["route_screen"]["studies"]["20921291"]
        assert (study["route"], study["status"]) == ("oral", "unknown")
    assert (
        notes["seats"]["R01A-3"]["route_screen"]["studies"]["9500747"]["route"]
        == "intranasal"
    )


def test_s29_registry_links_do_not_imply_insert_or_product_applicability():
    _, index, review = M["locations"]("s29b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        raw = Path(cache).parent / "s29retry-fail.jsonl"
        if raw.exists():
            assert M["timeout_ledger"](raw, "s29b") == M["read"](
                M["ROOT"] / "insert-retry-s29b.json"
            )
        assert M["capture"](Path(cache), "s29b") == M["read"](index)
    ix, notes = M["extend_review"](M["read"](review), batch="s29b")
    plan = M["retry_plan"]("s29b")
    assert len(notes["seats"]) == 241 and len(plan) == 41
    assert sum(len(v["captures"]) for v in ix["records"].values()) == 200
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 258
    for k, pid, route in [
        ("S01G-1", "1576060", "inhaled"),
        ("S01X-3", "38901951", "oral"),
        ("G03X-2", "3107168", "unknown"),
    ]:
        case = notes["seats"][k]
        assert not case["name_match"]["clinical_transfer"] and not case["pairs"]
        assert case["name_match"]["basis"] == "registry_spelling"
        assert not ix["records"][k]["captures"]
        study = case["route_screen"]["studies"][pid]
        assert (study["route"], study["status"]) == (route, "unknown")


def test_s30_pending_routes_require_fresh_insert():
    _, index, review = M["locations"]("s30b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        raw = Path(cache).parent / "s30retry-fail.jsonl"
        if raw.exists():
            assert M["timeout_ledger"](raw, "s30b") == M["read"](
                M["ROOT"] / "insert-retry-s30b.json"
            )
        assert M["capture"](Path(cache), "s30b") == M["read"](index)
    ix, notes = M["extend_review"](M["read"](review), batch="s30b")
    plan = M["retry_plan"]("s30b")
    assert len(notes["seats"]) == 244 and len(plan) == 44
    assert sum(len(v["captures"]) for v in ix["records"].values()) == 200
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 258
    for k, pid, route in [
        ("H03B-3", "6488685", "unknown"),
        ("G03X-1", "12370106", "oral"),
        ("N07C-2", "3139830", "oral"),
    ]:
        case = notes["seats"][k]
        assert not case["pairs"] and not ix["records"][k]["captures"]
        study = case["route_screen"]["studies"][pid]
        assert (study["route"], study["status"]) == (route, "unknown")


def test_s31_pending_routes_require_fresh_insert():
    _, index, review = M["locations"]("s31b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        raw = Path(cache).parent / "s31retry-fail.jsonl"
        if raw.exists():
            assert M["timeout_ledger"](raw, "s31b") == M["read"](
                M["ROOT"] / "insert-retry-s31b.json"
            )
        assert M["capture"](Path(cache), "s31b") == M["read"](index)
    ix, notes = M["extend_review"](M["read"](review), batch="s31b")
    plan = M["retry_plan"]("s31b")
    assert len(notes["seats"]) == 246 and len(plan) == 46
    assert sum(len(v["captures"]) for v in ix["records"].values()) == 200
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 258
    assert len(plan["A03B-2"]["receipts"]) == 2
    for k, pid, route in [
        ("N07A-3", "8310710", "oral"),
        ("A03B-2", "6464523", "oral_and_intravenous"),
        ("A03B-2", "22270141", "intramuscular"),
    ]:
        case = notes["seats"][k]
        assert not case["pairs"] and not ix["records"][k]["captures"]
        study = case["route_screen"]["studies"][pid]
        assert (study["route"], study["status"]) == (route, "unknown")
    glucagon = notes["seats"]["H04A-1"]["route_screen"]["studies"]["22270141"]
    assert glucagon["route"] == "intravenous"
    assert glucagon["status"] == "depends_on_indication"
    assert glucagon["route_status_by_indication"] == {
        "severe_hypoglycemia": "different_route",
        "diagnostic_gastrointestinal_motility": "same_route",
    }


def test_s32_pending_routes_require_fresh_insert():
    _, index, review = M["locations"]("s32b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        raw = Path(cache).parent / "s32retry-fail.jsonl"
        if raw.exists():
            assert M["timeout_ledger"](raw, "s32b") == M["read"](
                M["ROOT"] / "insert-retry-s32b.json"
            )
        assert M["capture"](Path(cache), "s32b") == M["read"](index)
    ix, notes = M["extend_review"](M["read"](review), batch="s32b")
    plan = M["retry_plan"]("s32b")
    assert len(notes["seats"]) == 247 and len(plan) == 46
    assert sum(len(v["captures"]) for v in ix["records"].values()) == 200
    assert sum(len(v["pairs"]) for v in notes["seats"].values()) == 258
    ledger = M["read"](M["ROOT"] / "insert-retry-s32b.json")
    assert set(ledger["candidates"]) == {"D07A-1", "A10A-3"}
    assert not set(ledger["candidates"]).intersection(plan)
    key = "D04A-3"
    row = ix["records"][key]
    case = notes["seats"][key]
    assert key not in plan and not case["pairs"] and not row["captures"]
    screen = case["route_screen"]
    assert (
        screen["scope"] == "missing_insert_link"
        and screen["clinical_transfer"] is False
    )
    assert screen["studies"]["6179976"]["route"] == "intranasal"
    assert all(s["status"] == "unknown" for s in screen["studies"].values())
    raw = M["read"](review)["route_screens"][key]
    partners = M["cohort"]("s32b")[1][row["name"]]["after"]
    for changed, receipt in [
        (row, dict(raw, identity_sha256="0" * 64)),
        (dict(row, permit=""), raw),
        (dict(row, captures=[{"sha256": "x"}]), raw),
        (dict(row, retrieval_pending={"receipt_sha256": "x"}), raw),
    ]:
        with pytest.raises(ValueError, match="Unbound missing insert"):
            M["screen_routes"](changed, "unavailable", partners, receipt)


def test_batch_lookup_replays_once_and_does_not_hide_missing_links(monkeypatch):
    codes = ["N004564321", "AC56316100", "BC21914100"]
    snapshots = []
    original = M["extend_review"]

    def record(*args, **kwargs):
        if kwargs.get("batch") == M["LATEST"]:
            snapshots.append(kwargs["batch"])
        return original(*args, **kwargs)

    monkeypatch.setitem(M["lookup_many"].__globals__, "extend_review", record)
    rows = M["lookup_many"]([*codes, codes[0]])
    assert snapshots == [M["LATEST"]]
    assert list(rows) == codes
    assert rows[codes[0]]["registry_warnings"] == ["已註銷"]
    assert "retrieval_pending" not in rows[codes[0]]
    assert rows[codes[1]]["route_screen"]["scope"] == "awaiting_route_review"
    assert rows[codes[2]]["sources"]
    assert all(row["clinical_transfer"] is False for row in rows.values())
    assert rows[codes[0]] == M["lookup"](codes[0])
    with pytest.raises(ValueError, match="one exact"):
        M["lookup_many"]([codes[0], "N00456432"])
    with pytest.raises(ValueError, match="at least one"):
        M["lookup_many"]([])


def test_s33_candidate_timeouts_remain_outside_the_review():
    _, index, review = M["locations"]("s33b")
    ledger = M["read"](M["ROOT"] / "insert-retry-s33b.json")
    assert set(ledger["candidates"]) == {"A11C-2", "M05B-1"}
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        raw = Path(cache).parent / "s33retry-fail.jsonl"
        if raw.exists():
            assert M["timeout_ledger"](raw, "s33b") == ledger
        assert M["capture"](Path(cache), "s33b") == M["read"](index)
    ix, notes = M["extend_review"](M["read"](review), batch="s33b")
    assert len(notes["seats"]) == 250
    assert sum(len(x["captures"]) for x in ix["records"].values()) == 201
    assert not notes["seats"]["J01D-2"]["pairs"]
    assert "warfarin" in notes["seats"]["J01D-2"]["next_step"]
    assert (
        notes["seats"]["J01D-2"]["route_screen"]["studies"]["16446328"]["status"]
        == "unknown"
    )
    for seat, pid in [("G03C-3", "10685331"), ("L02A-3", "11019371")]:
        route = notes["seats"][seat]["route_screen"]
        assert route["scope"] == "retrieval_pending"
        assert route["studies"][pid]["status"] == "unknown"


def test_s34_route_unknown_when_diluent_study_lacks_product_link():
    _, index, review = M["locations"]("s34b")
    ledger = M["read"](M["ROOT"] / "insert-retry-s34b.json")
    assert set(ledger["candidates"]) == {"C03C-3", "C03A-1", "L01X-1", "P02C-2"}
    access = M["read"](M["ROOT"] / "s34-access.json")["records"]
    assert access["8338977"]["fulltext"]["response"] == "access_notice"
    assert access["7967362"]["fulltext"]["response"] == "unavailable"
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        raw = Path(cache).parent / "s34retry-fail.jsonl"
        if raw.exists():
            assert M["timeout_ledger"](raw, "s34b") == ledger
        assert M["capture"](Path(cache), "s34b") == M["read"](index)
        for pid, row in access.items():
            path = Path(cache).parent / "review" / f"full-{pid}.json"
            if "fulltext" in row and path.exists():
                assert M["fulltext_receipt"](path, pid) == row["fulltext"]
    ix, notes = M["extend_review"](M["read"](review), batch="s34b")
    assert len(notes["seats"]) == 252
    assert sum(len(x["captures"]) for x in ix["records"].values()) == 201
    for seat, pid, route in [
        ("B05B-1", "27343781", "perineural"),
        ("B05B-1", "8182872", "intrathecal"),
        ("A09A-1", "1984743", "unknown"),
        ("D05A-2", "8338977", "unknown"),
    ]:
        item = notes["seats"][seat]["route_screen"]["studies"][pid]
        assert item["route"] == route and item["status"] == "unknown"


def test_study_delta_retains_all_products_without_reusing_previous_validation(
    monkeypatch,
):
    delta = M["study_delta"]("s34b")
    assert delta["prior"] == "s33b" and not delta["clinical_transfer"]
    assert len(delta["changes"]) == 14
    (lidocaine,) = [arm for arm in delta["changes"] if arm["name"] == "LIDOCAINE"]
    assert lidocaine["products"] == {"D04A-2": "AC49320382", "N01B-1": "A038279238"}
    assert lidocaine["before"] is None and lidocaine["after"] == "counted"
    assert not {"7215391", "18184078"} & {arm["pmid"] for arm in delta["changes"]}
    with pytest.raises(ValueError, match="Ambiguous"):
        M["_arm_states"]({"after": {"a": ["1"]}, "held": {"a": ["1"]}})
    original = M["read"]
    index = M["locations"]("s33b")[1]

    def stale(path):
        data = original(path)
        if path == index:
            data["patch_sha256"] = "0" * 64
        return data

    monkeypatch.setitem(M["study_delta"].__globals__, "read", stale)
    with pytest.raises(ValueError, match="Stale product"):
        M["study_delta"]("s34b")


def test_s35_skin_blood_flow_is_not_an_oral_product_study():
    _, index, review = M["locations"]("s35b")
    ledger = M["read"](M["ROOT"] / "insert-retry-s35b.json")
    assert ledger["candidates"] == ["N06B-3"]
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        raw = Path(cache).parent / "s35retry-fail.jsonl"
        if raw.exists():
            assert M["timeout_ledger"](raw, "s35b") == ledger
        assert M["capture"](Path(cache), "s35b") == M["read"](index)
    ix, notes = M["extend_review"](M["read"](review), batch="s35b")
    assert len(notes["seats"]) == 253
    assert sum(len(x["captures"]) for x in ix["records"].values()) == 201
    for seat, status in (("D07A-1", "unknown"), ("M01A-1", "different_route")):
        row = notes["seats"][seat]["route_screen"]["studies"]["2364573"]
        assert row["route"] == "cutaneous" and row["status"] == status


def test_s36_cancelled_ingredient_and_missing_label_do_not_establish_a_product():
    _, index, review = M["locations"]("s36b")
    ledger = M["read"](M["ROOT"] / "insert-retry-s36b.json")
    assert ledger["candidates"] == ["B05A-1"]
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        raw = Path(cache).parent / "s36retry-fail.jsonl"
        if raw.exists():
            assert M["timeout_ledger"](raw, "s36b") == ledger
        assert M["capture"](Path(cache), "s36b") == M["read"](index)
    ix, notes = M["extend_review"](M["read"](review), batch="s36b")
    assert len(notes["seats"]) == 254
    assert sum(len(x["captures"]) for x in ix["records"].values()) == 201
    assert M["read"](M["ROOT"] / "identity-114.json")["exemplars"]["B015458221"][
        "cancelled"
    ] == ["已註銷"]
    for key, pid, route in [
        ("G03G-2", "10611182", "intramuscular"),
        ("G03G-2", "2595319", "unknown"),
        ("G03G-1", "4079381", "oral"),
        ("N07A-3", "30571543", "oral"),
    ]:
        item = notes["seats"][key]["route_screen"]["studies"][pid]
        assert item["route"] == route and item["status"] == "unknown"


def test_s37_product_cannot_borrow_iv_or_other_oral_studies():
    _, index, review = M["locations"]("s37b")
    ledger = M["read"](M["ROOT"] / "insert-retry-s37b.json")
    assert ledger["attempts"].keys() == {"A16A-1"}
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        raw = Path(cache).parent / "s37retry-fail.jsonl"
        if raw.exists():
            assert M["timeout_ledger"](raw, "s37b") == ledger
        assert M["capture"](Path(cache), "s37b") == M["read"](index)
    ix, notes = M["extend_review"](M["read"](review), batch="s37b")
    assert len(notes["seats"]) == 255
    assert ix["records"]["A16A-1"]["code"] == "VC00006100"
    seat = notes["seats"]["A16A-1"]
    assert not seat["pairs"] and seat["route"] == "pending"
    assert seat["route_screen"]["studies"]["17047160"]["route"] == "intravenous"


def test_s37_access_details_preserve_historical_preview_receipts(tmp_path):
    import json

    path = tmp_path / "response.json"
    msg = "The Full Text of this article is available as a PDF (82.2 KB)."
    body = {
        "tool": "get_fulltext",
        "identifiers": {"pmid": "1"},
        "status": "complete",
        "fulltext_available": True,
        "content": "### Full Text\n\n" + msg,
        "content_sections": [{"title": "Full Text", "content": msg}],
    }
    path.write_text(json.dumps(body))
    receipt = M["fulltext_receipt"]
    assert receipt(path, "1")["response"] == "preview_only"
    assert receipt(path, "1", detail=True)["response"] == "pdf_pointer_only"
    body["content"] += "\nFindings follow"
    path.write_text(json.dumps(body))
    assert receipt(path, "1", detail=True)["response"] == "preview_only"
    body.update(content="", section_selection={"status": "not_found"})
    path.write_text(json.dumps(body))
    assert receipt(path, "1", detail=True)["response"] == "section_not_found"
    with pytest.raises(ValueError, match="Wrong full text"):
        receipt(path, "2", detail=True)
    doc = M["read"](M["ROOT"] / "s37-access.json")
    assert not doc["clinical_transfer"]
    assert [r["response"] for r in doc["requests"]] == [
        "access_notice",
        "section_not_found",
        "pdf_pointer_only",
    ]
    assert {r["response"] for r in doc["pdf_attempts"]} == {"html_only"}
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base) / "review"
        for row in doc["requests"]:
            pid = row["pmid"]
            r = receipt(cache / f"s37-{row['request']}-{pid}.json", pid, detail=True)
            assert r.items() <= row.items()
        for prefix, row in zip(("s37-", "s37-pmc-"), doc["pdf_attempts"], strict=True):
            raw = cache / (prefix + "11511790.pdf")
            assert M["SHA"](raw) == row[
                "sha256"
            ] and raw.read_bytes().lstrip().lower().startswith(
                (b"<!doctype html", b"<html")
            )


def test_s38_antigen_route_is_not_the_immunomodulator_route():
    _, index, review = M["locations"]("s38b")
    ledger = M["read"](M["ROOT"] / "insert-retry-s38b.json")
    assert ledger["candidates"] == ["B03X-3", "J07B-1", "L03A-1"]
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        raw = Path(cache).parent / "s38retry-fail.jsonl"
        if raw.exists():
            assert M["timeout_ledger"](raw, "s38b") == ledger
        assert M["capture"](Path(cache), "s38b") == M["read"](index)
    ix, notes = M["extend_review"](M["read"](review), batch="s38b")
    assert len(notes["seats"]) == 256
    assert ix["records"]["J07A-1"]["code"] == "KC01218206"
    seat = notes["seats"]["J07A-1"]
    assert not seat["pairs"] and seat["route"] == "pending"
    assert seat["route_screen"]["studies"]["24448345"]["route"] == "unknown"


def test_s39_skin_and_airway_data_do_not_transfer_to_registered_products():
    _, index, review = M["locations"]("s39b")
    ledger = M["read"](M["ROOT"] / "insert-retry-s39b.json")
    assert ledger["attempts"].keys() == {"G02A-3", "P02C-2"}
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        raw = Path(cache).parent / "s39retry-fail.jsonl"
        if raw.exists():
            assert M["timeout_ledger"](raw, "s39b") == ledger
        assert M["capture"](Path(cache), "s39b") == M["read"](index)
    ix, notes = M["extend_review"](M["read"](review), batch="s39b")
    case = ix["records"]["N04B-1"]
    assert case["captures"][0]["reviewed_chinese"] == {"levodopa": ["左多巴"]}
    assert not M["reviewed_terms"](case["permit"], "左多巴", ["levodopa"])
    assert notes["seats"]["N04B-1"]["pairs"]["levodopa"]["status"] == "direction_only"
    for key in ("G02A-3", "P02C-2"):
        assert not ix["records"][key]["captures"]
        assert notes["seats"][key]["route"] == "pending"
    assert (
        notes["seats"]["G02A-3"]["route_screen"]["studies"]["6753224"]["route"]
        == "inhaled"
    )
    assert (
        notes["seats"]["J07A-1"]["route_screen"]["studies"]["24341659"]["route"]
        == "intramuscular"
    )


def test_s41_prodrug_hit_requires_product_and_trial_formulation():
    _, index, review = M["locations"]("s41b")
    doc = M["read"](review)
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "s41b") == M["read"](index)
    _, notes = M["extend_review"](doc, batch="s41b")
    seat = notes["seats"]["J05A-2"]
    assert not seat["pairs"]
    assert seat["withheld"]["adefovir"]["status"] == "prodrug_unverified"
    assert seat["route_screen"]["studies"]["35697332"]["status"] == "same_route"
    assert seat["route_screen"]["studies"]["17675455"]["route"] == "unknown"
    bad = deepcopy(doc)
    bad["seats"]["J05A-2"]["withheld"]["adefovir"]["label_term"] = "adefovir"
    with pytest.raises(ValueError, match="Unbound prodrug"):
        M["extend_review"](bad, batch="s41b")


def test_s42_intravitreal_route_is_bound_to_section_three():
    _, index, review = M["locations"]("s42b")
    doc = M["read"](review)
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "s42b") == M["read"](index)
    ix, notes = M["extend_review"](doc, batch="s42b")
    eye = notes["seats"]["S01L-3"]
    assert not eye["pairs"]
    screen = eye["route_screen"]
    assert screen["product_route"] == "intravitreal"
    assert screen["scope"] == "route_only"
    assert all(x["status"] == "same_route" for x in screen["studies"].values())
    assert (
        notes["seats"]["N07X-1"]["route_screen"]["studies"]["15090933"]["status"]
        == "unknown"
    )
    target = doc["route_screens"]["S01L-3"]
    row = ix["records"]["S01L-3"]
    partners = M["read"](M["locations"]("s42b")[0])["evidence"]["RANIBIZUMAB"]["after"]
    for changes in (
        {"injection_routes": ["intravenous"]},
        {"administration_sha256": "a" * 64},
        {"injection_route": "intramuscular"},
    ):
        with pytest.raises(ValueError):
            M["screen_routes"](row, "injection", partners, target | changes)
    wrong = deepcopy(target)
    wrong["studies"]["27905340"]["route"] = "ophthalmic"
    result = M["screen_routes"](row, "injection", partners, wrong)
    assert result["studies"]["27905340"]["status"] == "different_route"


def test_s43_skin_route_requires_reviewed_product_and_no_oral_transfer():
    patch, index, review = M["locations"]("s43b")
    doc = M["read"](review)
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "s43b") == M["read"](index)
    ix, notes = M["extend_review"](doc, batch="s43b")
    for seat in ("D05A-1", "D05A-3", "S01H-1"):
        case = notes["seats"][seat]
        assert not case["pairs"] and case["route_screen"]["scope"] == "route_only"
    arms = notes["seats"]["D05A-1"]["route_screen"]["studies"]["9892908"]
    assert len(arms["partners"]) == 2
    screen = notes["seats"]["D05A-3"]["route_screen"]
    assert screen["product_route"] == "cutaneous"
    assert screen["studies"]["15244497"]["status"] == "different_route"
    assert screen["studies"]["30909333"]["status"] == "same_route"
    row = ix["records"]["D05A-3"]
    original = doc["route_screens"]["D05A-3"]
    partners = M["read"](patch)["evidence"]["TAZAROTENE"]["after"]
    for changes in ({"form": "軟膏劑"}, {"permit": "衛署藥輸字第020230號"}):
        with pytest.raises(ValueError, match="Unreviewed skin"):
            M["screen_routes"](row | changes, "topical", partners, original)
    with pytest.raises(ValueError, match="Unreviewed skin"):
        M["screen_routes"](
            row | {"captures": [{"sha256": "0" * 64}]},
            "topical",
            partners,
            original | {"source_sha256s": ["0" * 64]},
        )


def test_s44_separate_ingredient_timing_and_gel_identity():
    _, index, review = M["locations"]("s44b")
    doc = M["read"](review)
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "s44b") == M["read"](index)
        path = Path(cache) / "D05B-1-1.raw"
        receipt = M["extract"](
            path,
            "衛署藥輸字第022118號",
            "https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第022118號",
            ["methotrexate", "tetracycline"],
        )
        from pharmacy_mcp.domain.models.ddi import ACITRETIN_TW

        assert receipt["sha256"] == ACITRETIN_TW["source_sha256"]
        assert receipt["observed"] == ACITRETIN_TW["observed"]
        assert set(receipt["hits"]) == {"methotrexate", "tetracycline"}
        page = M["Page"]()
        page.feed(path.read_text(encoding="utf-8-sig"))
        page.close()
        assert page.sections["4"] == "禁忌"
        assert all(
            term in " ".join(page.content["4"])
            for term in ["tetracyclines", "methotrexate", "維生素A", "retinoids"]
        )
    ix, notes = M["extend_review"](doc, batch="s44b")
    name = "D10A-2"
    item = notes["seats"][name]
    assert set(item["pairs"]) == {"benzoyl peroxide", "clindamycin phosphate"}
    assert {v["status"] for v in item["pairs"].values()} == {"different_conditions"}
    assert set(item["route_screen"]["studies"]) == {"23724808", "17921613", "19466959"}
    row = ix["records"][name]
    identity = M["read"](M["ROOT"] / "identity-114.json")["exemplars"][row["code"]]
    for field in ("composition_sha256", "administration_sha256"):
        with pytest.raises(ValueError, match="Unverified skin gel"):
            M["validate_case"](
                name, row, doc["seats"][name] | {field: "a" * 64}, identity, None
            )
    with pytest.raises(ValueError, match="Unverified skin gel"):
        M["validate_case"](
            name, row, doc["seats"][name], identity | {"cancelled": True}, None
        )


def test_s45_two_legible_inserts_still_require_product_review():
    _, index, review = M["locations"]("s45b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "s45b") == M["read"](index)
    doc = M["read"](review)
    ix, notes = M["extend_review"](doc, batch="s45b")
    k = "N06B-3"
    case = notes["seats"][k]
    assert not case["pairs"] and set(case["withheld"]) == {"midazolam", "desipramine"}
    assert all(
        stop["status"] == "product_unverified" for stop in case["withheld"].values()
    )
    assert all(
        item["status"] == "unknown" for item in case["route_screen"]["studies"].values()
    )
    row = ix["records"][k]
    screen = doc["route_screens"][k]
    hashes = screen["source_sha256s"]
    assert len(set(hashes)) == 2
    for altered in (hashes[::-1], hashes[:1]):
        with pytest.raises(ValueError):
            M["screen_routes"](
                row,
                "oral",
                {
                    "midazolam": ["14610241"],
                    "desipramine": ["14610241"],
                    "dextroamphetamine": ["20014909"],
                },
                screen | {"source_sha256s": altered},
            )


def test_s46_preserves_unresolved_silodosin_denominators():
    _, index, _ = M["locations"]("s46b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "s46b") == M["read"](index)
    item = _frozen_product("AC58393100")
    assert not item["clinical_transfer"]
    assert set(item["source_followups"]) == {"sildenafil", "tadalafil"}
    for follow in item["source_followups"].values():
        assert follow["status"] == "unresolved"
        assert follow["original"] == "20080287"
        assert all(word in follow["limits"] for word in ["24 名", "22 名", "53 次"])
        if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            assert follow["fulltext_request"] == M["fulltext_receipt"](
                Path(base) / "review/s46-full-20080287.json", "20080287"
            )
    assert {v["name"] for v in M["study_delta"]("s46b")["changes"]} == {
        "SILODOSIN",
        "MIRABEGRON",
    }


def test_s47_iv_is_not_ophthalmic_even_for_mydriasis():
    _, index, review = M["locations"]("s47b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "s47b") == M["read"](index)
    neo = _frozen_product("AC29343429")
    assert not neo["pairs"] and not neo["clinical_transfer"]
    studies = neo["route_screen"]["studies"]
    assert studies["484693"]["status"] == "different_route"
    assert studies["484693"]["partners"] == ["atropine", "glycopyrrolate"]
    assert studies["2537588"]["status"] == "unknown"
    assert not _frozen_product("AC42879214")["pairs"]
    assert "FLUOROMETHOLONE" not in {
        v["name"] for v in M["study_delta"]("s47b")["changes"]
    }
    missing = M["read"](review)
    del missing["route_screens"]["S01E-3"]["studies"]["484693"]
    with pytest.raises(ValueError, match="Incomplete route"):
        M["extend_review"](missing, batch="s47b")


def test_s48_gastric_instillation_is_not_an_oral_capsule():
    _, index, _ = M["locations"]("s48b")
    if folder := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(folder), "s48b") == M["read"](index)
    asa = _frozen_product("AC373441G0")["route_screen"]["studies"]
    assert asa["922417"]["status"] == "different_route"
    assert asa["547103"]["status"] == "same_route"
    assert asa["30459103"]["status"] == "unknown"
    clop = _frozen_product("BC22932100")["route_screen"]["studies"]
    assert clop["23426385"]["status"] == "same_route"
    assert clop["24315907"]["status"] == "unknown"
    changes = M["study_delta"]("s48b")["changes"]
    assert {i["pmid"] for i in changes if i["after"] == "held"} == {
        "11322264",
        "11316999",
        "10716503",
        "15905731",
        "18184078",
    }


def test_s49_torsemide_arms_and_tranexamic_acid_routes():
    _, index, _ = M["locations"]("s49b")
    if folder := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(folder), "s49b") == M["read"](index)
    loop = _frozen_product("AC49816100")
    assert not loop["clinical_transfer"]
    assert loop["withheld"]["indomethacin"]["status"] == "unresolved"
    assert loop["pairs"]["losartan"]["status"] == "different_conditions"
    arb = loop["route_screen"]["studies"]["18399713"]
    assert arb["partners"] == ["irbesartan", "losartan"] and arb["status"] == "unknown"
    capsule = _frozen_product("NC15392100")
    assert not capsule["pairs"] and capsule["route"] == "oral"
    studies = capsule["route_screen"]["studies"]
    assert studies["29106076"]["status"] == "different_route"
    assert studies["30459103"]["status"] == "unknown"
    assert "11882828" not in studies


def test_s51_product_route_and_no_transfer_of_class_warning():
    _, index, _ = M["locations"]("s51b")
    if folder := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(folder), "s51b") == M["read"](index)
    data = _frozen_product("AC460281G0")
    assert data["seat"] == "C03A-1" and not data["clinical_transfer"]
    assert not data["pairs"] and "ACE" in data["next_step"]
    studies = data["route_screen"]["studies"]
    assert studies["4032271"]["status"] == "same_route"
    assert studies["8338977"]["status"] == studies["9486936"]["status"] == "unknown"
    assert "34480075" not in studies
    changes = M["study_delta"]("s51b")["changes"]
    assert {
        i["name"] for i in changes if i["after"] == "held" and i["pmid"] == "34480075"
    } == {"TRICHLORMETHIAZIDE", "TOLVAPTAN"}


def test_s52_dose_form_and_challenge_routes_stay_separate():
    _, index, _ = M["locations"]("s52b")
    if folder := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(folder), "s52b") == M["read"](index)
    data = _frozen_product("AB016731G0")
    assert not data["pairs"] and not data["clinical_transfer"]
    studies = data["route_screen"]["studies"]
    assert studies["3236940"]["status"] == "same_route"
    assert studies["31420703"]["status"] == "unknown"
    delta = M["study_delta"]("s52b")
    assert len(delta["changes"]) == 10
    assert {r["name"] for r in delta["changes"] if r["pmid"] == "3495259"} == {
        "CINNARIZINE",
        "DOMPERIDONE",
    }


def test_s53_intravitreal_product_cannot_inherit_iv_cancer_studies():
    delta, index, review = M["locations"]("s53b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "s53b") == M["read"](index)
    data = _frozen_product("KC00936248")
    assert not data["pairs"] and not data["clinical_transfer"]
    assert "25930164" in data["next_step"]
    screen = data["route_screen"]
    assert screen["product_route"] == "intravitreal"
    assert screen["studies"]["30657223"]["partners"] == ["fluorouracil", "irinotecan"]
    assert {item["status"] for item in screen["studies"].values()} == {
        "different_route"
    }
    params = M["read"](review)["route_screens"]["S01L-1"]
    product = M["read"](index)["records"]["S01L-1"]
    partners = M["read"](delta)["evidence"]["AFLIBERCEPT"]["after"]
    for change in (
        {"injection_routes": ["intravenous"]},
        {"administration_sha256": "a" * 64},
    ):
        with pytest.raises(ValueError):
            M["screen_routes"](product, "injection", partners, params | change)


def test_unresolved_exemplar_never_inherits_a_study_route():
    delta, index, review = M["locations"]("s54b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert M["capture"](Path(cache), "s54b") == M["read"](index)
    item = _frozen_product("BC27080100")
    assert not item["pairs"] and not item["clinical_transfer"]
    assert not item["sources"] and item["permit"] is None
    assert item["route_screen"]["scope"] == "identity_unresolved"
    assert {s["status"] for s in item["route_screen"]["studies"].values()} == {
        "unknown"
    }
    screen = M["read"](review)["route_screens"]["N06B-2"]
    product = M["read"](index)["records"]["N06B-2"]
    partners = M["read"](delta)["evidence"]["METHYLPHENIDATE HCL"]["after"]
    for change in (
        {"identity": "concordant_fields"},
        {"permit": "衛部藥輸字第027080號"},
        {"form": "注射劑"},
    ):
        with pytest.raises(ValueError):
            M["screen_routes"](
                product | change, "identity_unresolved", partners, screen
            )
    with pytest.raises(ValueError):
        M["screen_routes"](product, "oral", partners, screen)


def test_every_ranked_code_has_a_review_or_an_explicit_name_level_gap():
    seats, studies, snapshot = M["cohort"](M["LATEST"])
    codes = [row["example_code"] for row in seats.values()]
    results = _static_products()
    assert set(results) == set(codes)
    assert len(results) == len(seats) == 459
    for key, seat in seats.items():
        result = results[seat["example_code"]]
        assert result["clinical_transfer"] is False
        if seat["after"] >= 3:
            assert "ranked_gap" not in result
            study = studies[seat["name"]]
            direct = result["ranked_evidence"]
            assert direct["seat"] == key and direct["snapshot"] == snapshot
            assert direct["clinical_transfer"] is False
            assert direct["direct_by_name"] == study["after"]
            if study["held"]:
                assert result["ranked_holds"] == {
                    "held_by_name": study["held"],
                    "next": study["next"],
                    "credit": False,
                    "clinical_transfer": False,
                }
            else:
                assert "ranked_holds" not in result
            continue
        assert "ranked_holds" not in result
        assert "ranked_evidence" not in result
        gap = result["ranked_gap"]
        assert gap["seat"] == key and gap["snapshot"] == snapshot
        assert gap["partners_needed"] == 3 - seat["after"]
        assert gap["clinical_transfer"] is False
        assert gap["direct_by_name"] == studies[seat["name"]]["after"]
        assert gap["held_by_name"] == studies[seat["name"]]["held"]
        if result.get("evidence_scope") == "ranked_name_only":
            assert result["approved_label_version"] is None
            assert not any(
                result.get(k) for k in ("permit", "pairs", "sources", "study_urls")
            )
    lev = results["BC23792100"]["ranked_gap"]
    assert lev["identity"]["status"] == "different_text"
    assert lev["direct_by_name"]["adenosine monophosphate"] == ["12589354"]
    assert results["A027040100"]["ranked_gap"]["identity"]["status"] == "literal_match"
    den = results["KC00918209"]["ranked_gap"]
    assert (
        "teriparatide" in den["held_by_name"]
        and "teriparatide" not in den["direct_by_name"]
    )


def test_ranked_gaps_reject_inconsistent_counts_and_disputed_credits():
    seat = {"after": 1, "identity": "review"}
    for direct, held in [({}, {}), ({"a": []}, {}), ({"a": ["1"]}, {"a": ["2"]})]:
        with pytest.raises(ValueError, match="Inconsistent ranked"):
            M["_ranked_gap"](
                "s",
                seat,
                {"after": direct, "held": held},
                {"status": "review"},
                "frozen",
            )


def test_t67_gap_export_exact_set_and_held_pairs(monkeypatch):
    export = M["ranked_gaps"]
    first = export("t66b", 1)
    assert first == M["read"](M["ROOT"] / "t67-one-short.json")
    assert not first["credit"] and not first["clinical_transfer"]
    assert set(first["records"]["AC49339321"]["held_by_name"]) == {
        "diltiazem",
        "rifampin",
    }
    groups = [set(export("t66b", count)["records"]) for count in (1, 2, 3)]
    assert list(map(len, groups)) == [11, 10, 124] and len(set.union(*groups)) == 145

    def changed(path):
        report = M["read"](path)
        if path.name == "triage-114-t66b.json":
            report["records"]["STANOZOLOL"]["needed"] = 2
        return report

    monkeypatch.setitem(export.__globals__, "read", changed)
    with pytest.raises(ValueError, match="Changed reading priority"):
        export("t66b", 1)


def test_methyltestosterone_retains_dispute_after_third_partner():
    row = _frozen_product("NC01796100")
    assert row["ranked_holds"]["held_by_name"]["venlafaxine"] == ["16645534"]
    assert "venlafaxine" not in row["pairs"]
    assert "16645534" not in row["route_screen"]["studies"]
    combined = row["route_screen"]["studies"]["1497051"]
    assert combined["partners"] == ["esterified estrogens"]
    assert combined["status"] == "unknown"
    assert row["clinical_transfer"] is False


def test_ranked_evidence_reject_overlap_missing_papers_and_wrong_threshold():
    direct = {"a": ["1"], "b": ["2"], "c": ["3"]}
    for count, held in [(3, {"a": ["4"]}), (3, {"d": []}), (2, {"d": ["5"]})]:
        with pytest.raises(ValueError, match="Inconsistent ranked"):
            M["_ranked_evidence"](
                "slot", {"after": count}, {"after": direct, "held": held}, "hash", {}
            )


def test_t71_remaining_one_short_replays_without_methyltestosterone():
    frozen = M["read"](M["ROOT"] / "t72-one-short.json")
    assert M["ranked_gaps"]("t71b", 1) == frozen
    assert len(frozen["records"]) == 10 and "NC01796100" not in frozen["records"]


def test_pending_routes_distinguish_arms_and_preserve_each_code():
    direct = {"a": ["1", "2"], "b": ["1"], "c": ["3", "4"]}
    screens = {
        "1": {"partners": ["a"], "route": "oral", "status": "different_route"},
        "2": {"partners": ["a"], "route": "unknown", "status": "unknown"},
        "3": {"partners": ["c"], "route": "oral", "status": "unknown"},
    }
    row = M["_ranked_evidence"](
        "slot",
        {"after": 3},
        {"after": direct, "held": {"d": ["5"]}},
        "hash",
        {"route_screen": {"studies": screens}},
    )
    queue = M["pending_routes"]({code: {"ranked_evidence": row} for code in ("x", "y")})
    assert queue["pending_arms"] == 8 and queue["paper_count"] == 4
    assert set(queue["papers"]["1"]) == {"x", "y"}
    assert row["pending_routes"] == {
        "1": {"b": "arm_not_screened"},
        "2": {"a": "study_route_unknown"},
        "3": {"c": "product_comparison_pending"},
        "4": {"c": "arm_not_screened"},
    }


def test_ranked_evidence_keeps_methotrexate_studies_separate_from_holds():
    products = _static_products()
    mtx = products["BC22726100"]["ranked_evidence"]
    assert mtx["direct_by_name"]["maraviroc"] == ["22251436"]
    assert "aspirin" not in mtx["direct_by_name"]
    assert "38552276" not in products["AC13985209"]["ranked_evidence"]["pending_routes"]
    queue = M["pending_routes"](products)
    assert (
        queue["reviewed_codes"]
        == sum("ranked_evidence" in row for row in products.values())
        == 320
    )
    assert queue["clinical_transfer"] is False


def test_t78_local_venous_challenges_are_not_systemic_label_matches():
    row = _frozen_product("AC59737219")
    assert row["pairs"] == {} and row["clinical_transfer"] is False
    assert row["ranked_holds"]["held_by_name"] == {"ephedrine": ["41965525"]}
    evidence = row["ranked_evidence"]["direct_by_name"]
    assert len(evidence) == 4 and evidence["desipramine"] == ["10510145", "8703648"]
    assert "一個結晶水" in row["next_step"]
    assert all("手背" in r["basis"] for r in row["route_screen"]["studies"].values())


def test_t91_ingredient_challenge_never_becomes_a_taiwan_insert_claim():
    row = _frozen_product("BC26097100")
    assert row["permit"] == "衛部藥輸字第026097號" and not row["clinical_transfer"]
    assert row["ranked_evidence"]["direct_by_name"] == {
        "capsaicin": ["36241872"],
        "omeprazole": ["16988209"],
        "lansoprazole": ["16988209"],
    }
    assert set(row["pairs"]) == {"omeprazole", "lansoprazole"}
    assert all(x["status"] == "direction_only" for x in row["pairs"].values())
    assert row["route_screen"]["studies"]["36241872"]["route"] == "oral"


def test_t97_ophthalmic_trial_cannot_be_promoted_to_injection_evidence():
    epi = _frozen_product("AC00480209")
    assert set(epi["pairs"]) == {"propranolol"}
    hold = epi["withheld"]["guanethidine"]
    assert hold["status"] == "route_mismatch" and hold["study_route"] == "ophthalmic"
    graph = load_graph("20270102-t97b")
    assert (
        hold["abstract_sha256"]
        == graph.reports["research"]["352088"]["abstract_sha256"]
    )
    _, idx, doc = M["locations"]("t97b")
    row = M["read"](idx)["records"]["C01C-3"]
    note = M["read"](doc)["seats"]["C01C-3"]
    verify = M["verify_eye_trial_stop"]
    for edit in (
        {"study_route": "injection"},
        {"abstract_sha256": ""},
        {"pmids": ["1842159"]},
    ):
        altered = deepcopy(note)
        altered["withheld"]["guanethidine"].update(edit)
        with pytest.raises(ValueError, match="ophthalmic"):
            verify(row, altered, epi["ranked_evidence"]["direct_by_name"])
    with pytest.raises(ValueError, match="ophthalmic"):
        verify(row, {**note, "withheld": {}}, epi["ranked_evidence"]["direct_by_name"])
    cream = _frozen_product("A020892343")
    assert "20%" in cream["route_screen"]["studies"]["11714064"]["basis"]
    assert not cream["pairs"]
    gap = _frozen_product("AC44012329")["ranked_gap"]
    assert (
        gap["direct_by_name"] == {"urea": ["11714064"]} and gap["partners_needed"] == 2
    )


def test_u06_testosterone_has_two_routes_neither_matches_the_representative_injection():
    _, index, review = M["locations"]("u06b")
    product = M["read"](index)["records"]["G03B-1"]
    screen = M["read"](review)["route_screens"]["G03B-1"]
    partners = {
        "growth hormone": ["21239519"],
        "anastrozole": ["11397860"],
        "vitamin d3": ["38552276"],
        "finasteride": ["16400081"],
        "dutasteride": ["16400081"],
    }
    routes = M["screen_routes"](product, "injection", partners, screen)
    assert routes["product_route"] == "intramuscular"
    study = routes["studies"]["21239519"]
    assert (
        study["route"] == "oral_and_transdermal"
        and study["status"] == "different_route"
    )
    for route in ("oral", "transdermal", "intramuscular", "unknown"):
        changed = deepcopy(screen)
        changed["studies"]["21239519"]["route"] = route
        with pytest.raises(ValueError, match="both testosterone routes"):
            M["screen_routes"](product, "injection", partners, changed)


def test_trolovol_has_name_only_evidence_and_no_borrowed_permit():
    item = _frozen_product("X000210100")
    assert not item["clinical_transfer"] and not item["permit"] and not item["pairs"]
    assert item["route_screen"]["scope"] == "identity_unresolved"
    assert item["ranked_evidence"]["direct_by_name"] == {
        "probenecid": ["6481720"],
        "zinc": ["795022"],
        "hydroxychloroquine": ["6367750"],
    }
    assert set(item["ranked_evidence"]["pending_routes"]) == {
        "795022",
        "6367750",
        "6481720",
    }
    assert not item.get("sources")


def test_cancelled_tablet_has_research_but_no_approved_comparison():
    row = _frozen_product("N016796100")
    assert row["registry_warnings"] == ["已註銷"]
    assert not row["clinical_transfer"] and not row["pairs"]
    assert row["name_match"]["basis"] == "historical_insert"
    assert len(row["ranked_evidence"]["direct_by_name"]) == 3
    assert row["ranked_holds"]["held_by_name"] == {"retinyl palmitate": ["12495257"]}
