"""A changed report reopens every affected direction without increasing coverage."""

import copy
import json
import os
import runpy
from pathlib import Path

import pytest

M = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/atc3_reading_batch.py")
)
DATA = M["DATA"]
PATHS = [
    DATA / name
    for name in (
        "sweep-114-s48b.json",
        "sweep-114-s49b.json",
        "reading-changes-s49b.json",
    )
]


def read():
    return json.loads((DATA / "s49-reading-review.json").read_bytes())


def test_s49_groups_directed_changes_and_keeps_the_missing_abstract():
    saved = read()
    assert not saved["credit"] and not saved["clinical_transfer"]
    assert saved["counts"] == {"pairs": 41, "reports": 22, "missing_abstract": 1}
    records = saved["records"]
    assert len(records["40790485"]["pairs"]) == 7
    assert len(records["25893307"]["pairs"]) == 2
    assert records["18762540"]["source"]["abstract_sha256"] is None
    prior, current, changes = PATHS
    rows = M["group"](
        prior, json.loads(current.read_bytes()), json.loads(changes.read_bytes())
    )
    assert {k: r["pairs"] for k, r in rows.items()} == {
        k: r["pairs"] for k, r in records.items()
    }
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["batch"](*PATHS, Path(folder), records) == saved


def test_reading_batch_rejects_omissions_or_reuse_across_versions():
    reviews = read()["records"]
    entries = {
        k: {f: v[f] for f in ("pairs", "searches", "source")}
        for k, v in reviews.items()
    }
    for key in ("pairs", "source", "next_step", "credit"):
        edited = copy.deepcopy(reviews)
        item = edited["25893307"]
        if key == "pairs":
            item["pairs"].pop()
        elif key == "source":
            item["source"]["title_sha256"] = "0" * 64
        elif key == "credit":
            item["credit"] = True
        else:
            item["next_step"] = ""
        with pytest.raises(ValueError):
            M["review"](copy.deepcopy(entries), edited)
    reviews.pop("18762540")
    with pytest.raises(ValueError):
        M["review"](entries, reviews)


def test_absent_receipt_or_removed_lead_cannot_enter_review(tmp_path):
    prior, current, changes = PATHS
    delta = json.loads(changes.read_bytes())
    removed = next(row for row in delta["changes"] if row["after"] is None)
    removed["after"] = removed["before"]
    with pytest.raises(ValueError):
        M["group"](prior, json.loads(current.read_bytes()), delta)
    with pytest.raises(ValueError):
        M["bind"]({"123": {"searches": ["unknown"]}}, {}, tmp_path)


def test_mismatched_version_and_publication_hold_never_reuse_the_note(monkeypatch):
    work = {
        "through": "example",
        "sweep_sha256": "a",
        "delta_sha256": "b",
        "counts": {},
        "records": {
            p: {
                "source": {"abstract_sha256": "abc" if p != "4" else None},
                "pairs": [{}],
            }
            for p in ("1", "2", "3", "4")
        },
    }

    def bind(records, _receipts, _cache):
        for pid, r in records.items():
            r["source"] = (
                {"abstract_sha256": "other"}
                if pid == "2"
                else work["records"][pid]["source"]
            )

    monkeypatch.setitem(M["crosscheck"].__globals__, "bind", bind)
    scan = {
        "receipt_files": ["id"],
        "scope": "publication_status_review_only",
        "pending": {"3": {}},
    }
    ledger = {
        "scope": "review_only",
        "receipts_sha256": "id",
        "studies": {pid: {"searches": ["capture"]} for pid in work["records"]},
    }
    monkeypatch.setitem(M["M"], "read", {"access": ledger, "status": scan}.__getitem__)
    monkeypatch.setitem(M["M"], "sha", lambda _: "id")
    args = (work, Path("receipts"), "access", "status", None)
    assert [r["action"] for r in M["crosscheck"](*args)["linked"].values()] == [
        "read_existing_note",
        "recheck_version",
        "publication_hold",
        "retrieve_abstract",
    ]
    scan["receipt_files"] = []
    with pytest.raises(ValueError):
        M["crosscheck"](*args)


def test_s52_links_only_versions_checked_in_both_batches():
    def read52(suffix):
        return json.loads((DATA / f"s52-{suffix}.json").read_bytes())

    cross = read52("crosscheck")
    assert cross["counts"] == {
        "reports": 104,
        "pairs": 226,
        "missing_abstract": 4,
        "linked": 5,
        "directions": 6,
    }
    assert not cross["credit"] and not cross["clinical_transfer"]
    assert set(cross["linked"]) == {
        "12586855",
        "12902916",
        "30542300",
        "31420703",
        "40624881",
    }
    for r in cross["linked"].values():
        assert r["source"] == r["previous_source"]
        assert r["action"] == "read_existing_note"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        work = M["batch"](
            PATHS[1],
            DATA / "sweep-114-s51b.json",
            DATA / "reading-changes-s51b.json",
            Path(folder),
        )
        assert (
            M["crosscheck"](
                work,
                *(DATA / f"s52-{k}.json" for k in ("receipts", "access", "status")),
                Path(folder),
            )
            == cross
        )


@pytest.mark.parametrize(
    "tag", ["s52", "s53", "s54", "s55", "s57", "s58", "s60", "s62", "s66"]
)
def test_batch_intake_and_access(tag):
    def read_batch(suffix):
        return json.loads((DATA / f"{tag}-{suffix}.json").read_bytes())

    ledger = read_batch("access")
    if tag == "s52":
        assert len(ledger["studies"]) == 18
        assert "序號" in ledger["studies"]["31420703"]["next_step"]
        assert read_batch("status")["counts"] == {
            "searches": 26,
            "pmids": 326,
            "flagged": 1,
        }
        expected = {
            "ready": 26,
            "excluded": 1,
            "replaced": 1,
            "prior_pmids": 2,
            "zero_hits": 1,
        }
    elif tag == "s53":
        assert len(ledger["studies"]) == 9
        assert "未公開" in ledger["studies"]["22790797"]["next_step"]
        assert read_batch("status")["counts"] == {
            "searches": 60,
            "pmids": 744,
            "flagged": 2,
        }
        assert set(read_batch("status")["pending"]) == {"32385711", "34888378"}
        expected = {
            "ready": 60,
            "excluded": 2,
            "replaced": 1,
            "prior_pmids": 6,
            "zero_hits": 4,
        }
    elif tag == "s66":
        assert len(ledger["studies"]) == 8
        assert read_batch("status")["counts"] == {
            "searches": 16,
            "pmids": 255,
            "flagged": 0,
        }
        assert "7.2%" in ledger["studies"]["21284283"]["basis"]
        expected = {
            "ready": 16,
            "excluded": 1,
            "replaced": 1,
            "prior_pmids": 2,
            "zero_hits": 0,
        }
    elif tag == "s62":
        assert len(ledger["studies"]) == 5
        assert read_batch("status")["counts"] == {
            "searches": 15,
            "pmids": 259,
            "flagged": 0,
        }
        assert "沿用" in ledger["studies"]["8045964"]["next_step"]
        expected = {
            "ready": 15,
            "excluded": 2,
            "replaced": 2,
            "prior_pmids": 3,
            "zero_hits": 0,
        }
    elif tag == "s60":
        assert len(ledger["studies"]) == 3
        assert "28" in ledger["studies"]["10030765"]["basis"]
        status = read_batch("status")
        assert status["counts"] == {"searches": 25, "pmids": 367, "flagged": 3}
        assert set(status["pending"]) == {"17250745", "30631289", "42529512"}
        expected = {
            "ready": 25,
            "excluded": 4,
            "replaced": 2,
            "prior_pmids": 3,
            "zero_hits": 0,
        }
    elif tag == "s58":
        assert len(ledger["studies"]) == 9
        assert "健康犬" in ledger["studies"]["22050700"]["basis"]
        status = read_batch("status")
        assert status["counts"] == {"searches": 23, "pmids": 466, "flagged": 2}
        assert set(status["pending"]) == {"32205204", "36034961"}
        assert all(
            "retracted" in row["flags"]
            for searches in status["pending"].values()
            for row in searches.values()
        )
        expected = {
            "ready": 23,
            "excluded": 0,
            "replaced": 0,
            "prior_pmids": 4,
            "zero_hits": 1,
        }
    elif tag == "s57":
        assert len(ledger["studies"]) == 7
        assert ledger["studies"]["27545757"]["access"] == "notice"
        assert read_batch("status")["counts"] == {
            "searches": 15,
            "pmids": 142,
            "flagged": 0,
        }
        expected = {
            "ready": 15,
            "excluded": 2,
            "replaced": 2,
            "prior_pmids": 3,
            "zero_hits": 0,
        }
    elif tag == "s55":
        assert len(ledger["studies"]) == 13
        assert ledger["studies"]["38478634"]["access"] == "preview"
        assert "62" in ledger["studies"]["18048461"]["basis"]
        assert read_batch("status")["counts"] == {
            "searches": 14,
            "pmids": 129,
            "flagged": 0,
        }
        expected = {
            "ready": 14,
            "excluded": 0,
            "replaced": 0,
            "prior_pmids": 2,
            "zero_hits": 0,
        }
    else:
        assert len(ledger["studies"]) == 12
        assert "分析標準品" in ledger["studies"]["36467779"]["basis"]
        assert ledger["studies"]["36467779"]["pmc"] == "PMC9710314"
        assert "P＝0.09" in ledger["studies"]["17353373"]["basis"]
        assert "小鼠" in ledger["studies"]["40321794"]["basis"]
        assert read_batch("status")["counts"] == {
            "searches": 16,
            "pmids": 209,
            "flagged": 0,
        }
        expected = {
            "ready": 16,
            "excluded": 3,
            "replaced": 2,
            "prior_pmids": 1,
            "zero_hits": 1,
        }
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        base = Path(cache)
        receipts = DATA / f"{tag}-receipts.json"
        scanner = runpy.run_path(
            str(
                Path(__file__).resolve().parents[1]
                / "scripts/atc3_publication_status.py"
            )
        )
        assert scanner["scan"](base, [receipts]) == read_batch("status")
        script = runpy.run_path(
            str(Path(__file__).resolve().parents[1] / "scripts/ddi_update.py")
        )
        assert (
            script["replay_intake"](
                base / "hits", read_batch("intake"), read_batch("receipts")
            )
            == expected
        )
        notes = [
            {"pmid": pid, **{k: v[k] for k in ("basis", "next_step", "pmc") if k in v}}
            for pid, v in ledger["studies"].items()
        ]
        replay = script["study_access"](base / "review", receipts, tag, notes)
        for report in (ledger, replay):
            for entry in report["studies"].values():
                entry.pop("observed")
                entry.pop("xml_observed", None)
        assert replay == ledger


def test_s71_replay_keeps_directions_and_distinct_diagnoses():
    read = M["M"]["read"]
    sha = M["M"]["sha"]
    work = read(DATA / "s71-reading-review.json")
    claims = read(DATA / "s71-conflicts.json")
    for name, digest in claims["inputs"].items():
        assert sha(DATA / name) == digest
    assert claims["status"] == "unresolved" and claims["credit"] is False
    assert work["counts"] == {"reports": 14, "pairs": 17, "missing_abstract": 1}
    for pid in ["37898509", "38705943"]:
        assert len(work["records"][pid]["pairs"]) == 2
    a, b, c = claims["rows"]
    assert len({row["population"] for row in (a, b, c)}) == 3
    assert a["abstract_p"] == a["results_p"] == "=0.027" and a["table_2_p"] == ">0.05"
    assert b["abstract_mean"] == b["table_2_mean"] == 8.72 and b["results_mean"] == 8.27
    assert c["comparator"] == ["metronidazole", "clotrimazole"]
    assert a["conflict"] and b["conflict"] and not c["conflict"]
    access = read(DATA / "s71-access.json")
    assert access["studies"]["3074152"]["access"] == "unavailable"
    assert access["studies"][claims["pmid"]]["xml_sha256"] == claims["xml_sha256"]
    assert access["receipts_sha256"] == sha(DATA / "s70-receipts.json")


@pytest.mark.skipif(
    not os.getenv("PHARMACY_ATC3_CAPTURE_DIR"), reason="local text and XML captures"
)
def test_s71_compare_reported_values_with_original_table():
    import xml.etree.ElementTree as ET

    cache = Path(os.environ["PHARMACY_ATC3_CAPTURE_DIR"])
    read = M["M"]["read"]
    sha = M["M"]["sha"]
    work = read(DATA / "s71-reading-review.json")
    assert (
        M["batch"](
            DATA / "sweep-114-s68b.json",
            DATA / "sweep-114-s70b.json",
            DATA / "reading-changes-s70b.json",
            cache,
            work["records"],
        )
        == work
    )
    access = read(DATA / "s71-access.json")
    for pid, entry in access["studies"].items():
        assert (
            sha(cache / "review" / f"s70-full-{pid}.json") == entry["response_sha256"]
        )
        if "pmc" in entry:
            assert (
                sha(cache / "review" / (entry["pmc"] + ".xml")) == entry["xml_sha256"]
            )
    claims = read(DATA / "s71-conflicts.json")
    root = ET.parse(cache / "review" / (claims["pmc"] + ".xml"))
    assert (
        root.findtext("./front/article-meta/article-id[@pub-id-type='pmid']")
        == claims["pmid"]
    )
    abstract = " ".join("".join(p.itertext()) for p in root.findall(".//abstract//p"))
    body = ["".join(p.itertext()) for p in root.findall(".//body//p")]
    (result,) = [p for p in body if "According to Table 2, the mean satisfaction" in p]
    assert any("significance level was set at 0.05" in p for p in body)
    (table,) = root.findall(".//table-wrap[@id='T2']")
    header, _, *rows = [
        ["".join(c.itertext()) for c in row] for row in table.findall(".//tr")
    ]
    assert (
        "clotrimazole" in header[2]
        and "metronidazole" in header[3]
        and "Combination" in header[4]
    )
    for i, (row, source) in enumerate(zip(claims["rows"], rows, strict=True)):
        assert (
            source[0] == row["population"] and float(source[1]) == row["reference_mean"]
        )
        assert float(source[3 + i * 3]) == row["table_2_mean"]
        assert source[5 + i * 3] == row["table_2_p"]
        for label, paragraph in (("abstract", abstract), ("results", result)):
            assert str(row[label + "_mean"]) in paragraph
            assert "P" + row[label + "_p"] in paragraph


def test_assay_cues_identify_the_term_not_the_pair():
    roles = M["assay_roles"]
    pairs = [{"name": "TINIDAZOLE", "partner": "metronidazole"}]
    for body in (
        "Tinidazole is effective.",
        "Tinidazole (is effective)",
        "Antitinidazole as internal standard",
        "Other drug as internal standard",
        "",
    ):
        assert roles(body, pairs) == []
    body = "Metronidazole was used as an internal standard. Tinidazole was given."
    (hint,) = roles(body, pairs * 2)
    assert hint["term"] == "metronidazole"
    assert body[hint["start"] : hint["end"]] == body.split(".")[0]
    assert (
        len(roles("Tinidazole (I.S.) and internal standard (metronidazole)", pairs))
        == 2
    )


def test_s91_assay_roles_retain_all_pairs_and_sources():
    prior, current, changes, preflight, saved = [
        DATA / name
        for name in (
            "sweep-114-s88b.json",
            "sweep-114-s90b.json",
            "reading-changes-s90b.json",
            "s91-plan-preflight.json",
            "s91-assays.json",
        )
    ]
    report = M["M"]["read"](saved)
    assert report["counts"] == {
        "pairs": 88,
        "reports": 68,
        "missing_abstract": 4,
        "assay_reports": 5,
    }
    assert not report["credit"] and not report["clinical_transfer"]
    records = report["records"]
    assert {
        k: r["assay_hints"][0]["term"] for k, r in records.items() if r["assay_hints"]
    } == {
        "12227192": "metronidazole",
        "12602792": "tinidazole",
        "17520832": "diphenhydramine",
        "20166437": "tinidazole",
        "26577375": "tinidazole",
    }
    sources = M["M"]["read"](preflight)["records"]
    assert all(
        row["holds"] == sources[k]["holds"]
        and row["source"]["abstract_sha256"] == sources[k]["abstract_sha256"]
        for k, row in records.items()
    )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["batch"](prior, current, changes, Path(folder), assay_preflight=preflight)
            == report
        )
        with pytest.raises(ValueError, match="Unbound preflight"):
            M["batch"](
                prior,
                current,
                changes,
                Path(folder),
                assay_preflight=DATA / "s89-plan-preflight.json",
            )


def test_s93_standard_abbreviation_requires_prior_expansion():
    roles = M["assay_roles"]
    pairs = [{"name": "prednisolone", "partner": "betamethasone dipropionate"}]
    intro = "Using another drug as internal standard (IS), "
    for body in (
        "prednisolone as IS",
        intro + "prednisolone as is",
        "prednisolone as IS. " + intro,
        "Other outcome (IS), prednisolone as IS",
    ):
        assert not roles(body, pairs)
    body = intro + "prednisolone as IS."
    (cue,) = roles(body, pairs)
    assert body[cue["start"] : cue["end"]] == "prednisolone as IS"
    prior, current, changes, preflight, saved = [
        DATA / n
        for n in (
            "sweep-114-s90b.json",
            "sweep-114-s92b.json",
            "reading-changes-s92b.json",
            "s93-plan-preflight.json",
            "s93-assays.json",
        )
    ]
    batch = json.loads(saved.read_bytes())
    assert not batch["credit"] and not batch["clinical_transfer"]
    assert batch["counts"] == {
        "pairs": 143,
        "reports": 89,
        "missing_abstract": 1,
        "assay_reports": 4,
    }
    row = batch["records"]["27695531"]
    assert row["assay_hints"][0]["term"] == "prednisolone" and len(row["pairs"]) == 2
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["batch"](prior, current, changes, Path(folder), assay_preflight=preflight)
            == batch
        )


def test_quarantine_suppresses_hints_but_keeps_source_validation():
    fn = M["bind_assay_source"]
    row = {
        "searches": ["matched"],
        "source": {"abstract_sha256": "a"},
        "assay_hints": [{"term": "x"}],
        "mention_hints": [{"role": "tracer"}],
    }
    source = {
        "current": ["matched"],
        "holds": ["prior_alert"],
        "action": "quarantine",
        "abstract_sha256": None,
    }
    for variant in [
        {"action": "read_other"},
        {"holds": []},
        {"current": ["unrelated"]},
        {"abstract_sha256": "a"},
        {"holds": [], "action": "read_other", "abstract_sha256": "b"},
    ]:
        with pytest.raises(ValueError):
            fn(copy.deepcopy(row), {**source, **variant})
    fn(row, source)
    assert row["holds"] == ["prior_alert"]
    assert not row["mention_hints"]
    assert not row["assay_hints"] and row["source"]["abstract_sha256"] is None


def test_s95_quarantine_does_not_abort_the_remaining_reports():
    report = M["M"]["read"](DATA / "s95-assays.json")
    assert report["counts"] == {
        "reports": 15,
        "pairs": 17,
        "missing_abstract": 4,
        "publication_holds": 1,
        "assay_reports": 0,
    }
    held = report["records"]["15322325"]
    assert held["holds"] == ["check_title", "prior_alert"]
    assert held["source"]["abstract_sha256"] is None and held["pairs"]
    assert len(report["records"]["17178427"]["pairs"]) == 2
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["batch"](
                DATA / "sweep-114-s92b.json",
                DATA / "sweep-114-s94b.json",
                DATA / "reading-changes-s94b.json",
                Path(folder),
                assay_preflight=DATA / "s95-plan-preflight.json",
            )
            == report
        )


def test_s97_merges_multiple_leads_with_shared_abstract():
    report = M["M"]["read"](DATA / "s97-assays.json")
    assert report["counts"] == {
        "reports": 40,
        "pairs": 51,
        "missing_abstract": 2,
        "assay_reports": 0,
    }
    assert len(report["records"]["9513907"]["pairs"]) == 2
    assert report["records"]["13425383"]["source"]["abstract_sha256"] is None
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["batch"](
                DATA / "sweep-114-s94b.json",
                DATA / "sweep-114-s96b.json",
                DATA / "reading-changes-s96b.json",
                Path(folder),
                assay_preflight=DATA / "s97-plan-preflight.json",
            )
            == report
        )


def test_s99_only_flags_new_partners_from_existing_captures():
    read = M["M"]["read"]
    batch = read(DATA / "s99-assays.json")
    old = DATA / "sweep-114-s96b.json"
    current = DATA / "sweep-114-s98b.json"
    changes = DATA / "reading-changes-s98b.json"
    patches = [DATA / f"progress-114-{batch_id}.json" for batch_id in ("s96b", "s98b")]
    expected = read(DATA / "s99-vocabulary.json")
    assert expected["credit"] is False
    assert expected["new_terms"] == ["antipyrine", "phosphatidylcholine"]
    assert set(expected["records"]) == {
        "10584978",
        "11910567",
        "31408460",
        "43552",
        "6489432",
    }
    assert expected["records"]["10584978"]["additional_pages"] == ["s98-fus"]
    assert not expected["records"]["43552"]["additional_pages"]
    assert batch["counts"]["pairs"] == 68 and batch["counts"]["reports"] == 61
    assert (
        M["vocabulary_delta"](old, read(current), batch["records"], patches) == expected
    )
    with pytest.raises(ValueError, match="Progress"):
        M["partner_vocabulary"](read(current), patches[0])
    with pytest.raises(ValueError, match="verified assay"):
        M["batch"](old, current, changes, None, progress=patches)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["batch"](
            old,
            current,
            changes,
            Path(folder),
            assay_preflight=DATA / "s99-plan-preflight.json",
            progress=patches,
        ) == {**batch, "vocabulary_delta": expected}


def test_old_page_does_not_clear_a_hold_or_reopen_unchanged_partners():
    row = M["M"]["read"](DATA / "s99-assays.json")["records"]["43552"]
    fn = M["rediscovered"]
    pages = set(row["searches"])
    terms = {"antipyrine"}
    assert not fn({"1": row}, terms, {"new"})
    assert not fn({"1": row}, {"other"}, pages)
    for change, action in [
        ({"holds": ["prior_alert"]}, "hold"),
        ({"source": {"abstract_sha256": None}}, "retrieve_abstract"),
        ({"assay_hints": [{}]}, "verify_assay_role"),
    ]:
        assert fn({"1": {**row, **change}}, terms, pages)["1"]["action"] == action
    row["pairs"][0]["before"] = "read_title_pair"
    assert not fn({"1": row}, terms, pages)


def test_t02_explicit_viability_markers_never_discard_a_lead():
    def role(text, pairs):
        return M["assay_roles"](text, pairs, viability_markers=True)

    pair = [{"name": "HUMAN ALBUMIN", "partner": "antipyrine"}]
    text = "antipyrine, a marker to validate the cotyledon's viability"
    assert not M["assay_roles"](text, pair)
    with pytest.raises(ValueError, match="verified assay"):
        M["batch"](None, None, None, None, viability_markers=True)
    assert role(text, pair) == [{"term": "antipyrine", "start": 0, "end": len(text)}]
    assert not role("antipyrine, a marker of hepatic function", pair)
    assert not role(
        "pseudoantipyrine, a marker to validate the cotyledon's viability", pair
    )
    read = M["M"]["read"]
    expected = read(DATA / "t02-assays.json")
    assert expected["counts"] == {
        "reports": 51,
        "pairs": 103,
        "missing_abstract": 1,
        "assay_reports": 2,
    }
    assert not expected["credit"]
    flagged = {
        pid: row for pid, row in expected["records"].items() if row["assay_hints"]
    }
    assert set(flagged) == {"32796211", "34151361"}
    for row in flagged.values():
        assert row["assay_hints"][0]["term"] == "antipyrine"
        assert row["pairs"][0]["name"] == "HUMAN ALBUMIN"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["batch"](
                DATA / "sweep-114-s99b.json",
                DATA / "sweep-114-t01b.json",
                DATA / "reading-changes-t01b.json",
                Path(folder),
                assay_preflight=DATA / "t02-plan-preflight.json",
                viability_markers=True,
                progress=[
                    DATA / f"progress-114-{tag}.json" for tag in ("s99b", "t01b")
                ],
            )
            == expected
        )


def test_t06_alias_review_preserves_other_arms_and_quarantine():
    records = {
        "1": {
            "pairs": [{"name": "A", "partner": p} for p in ("B", "B HCl", "B2")],
            "holds": ["prior_alert"],
        }
    }
    review = M["partition_aliases"](records, {"A": {"target": "b", "pmid": "2"}})
    assert [p["partner"] for p in review["check_formulation"]] == ["B"]
    assert [p["partner"] for p in review["other_leads"]] == ["B HCl", "B2"]
    assert review["check_formulation"][0]["holds"] == ["prior_alert"]
    assert not review["clinical_transfer"] and not review["credit"]
    assert len(records["1"]["pairs"]) == 3
    with pytest.raises(ValueError, match="verified progress"):
        M["batch"](None, None, None, None, split_aliases=True)


def test_t06_replay_both_alias_rows_and_all_other_directions():
    read = M["M"]["read"]
    batch = read(DATA / "t06-assays.json")
    review = batch["alias_review"]
    assert len(review["other_leads"]) == 13
    assert [p["pmid"] for p in review["check_formulation"]] == ["19281730", "42278649"]
    assert {p["source_pmid"] for p in review["check_formulation"]} == {"9621803"}
    assert batch["counts"]["pairs"] == 15


def test_standard_concentration_requires_explicit_units_and_one_named_role():
    pairs = [{"name": "TINIDAZOLE", "partner": "metronidazole"}]
    roles = M["assay_roles"]
    text = "internal standard (tinidazole, 2 ng/mL)"
    assert roles(text, pairs) == [{"term": "tinidazole", "start": 0, "end": len(text)}]
    for other in ["metronidazole", "2 mg per day", "2 mg/mL plus another drug"]:
        assert not roles(f"internal standard (tinidazole, {other})", pairs)
    assert not roles("tinidazole, 2 ng/mL", pairs)
    batch = M["M"]["read"](DATA / "t10-assays.json")
    assert batch["counts"]["assay_reports"] == 1
    assert batch["records"]["39582498"]["assay_hints"] == [
        {"term": "tinidazole", "start": 632, "end": 671}
    ]
    assert not batch["credit"] and not batch["clinical_transfer"]


@pytest.mark.parametrize(
    ("start", "end", "previous_screen", "screen", "extra", "pairs", "short", "papers"),
    [
        ("t03b", "t05b", "t04", "t06", ["t05-war"], 15, 12, 22),
        ("t05b", "t07b", "t06", "t08", [], 3, 11, 14),
        ("t07b", "t09b", "t08", "t10", ["t09-nct"], 44, 12, 36),
        ("t09b", "t11b", "t10", "t12", [], 53, 12, 53),
        ("t11b", "t13b", "t12", "t14", [], 31, 11, 36),
        ("t13b", "t15b", "t14", "t16", [], 32, 11, 35),
        ("t15b", "t17b", "t16", "t18", [], 38, 11, 37),
        ("t17b", "t19b", "t18", "t20", [], 129, 11, 92),
        ("t19b", "t22b", "t20", "t23", [], 45, 10, 38),
        ("t22b", "t26b", "t23", "t27", [], 58, 11, 48),
        ("t26b", "t35b", "t27", "t36", [], 6, 11, 17),
        ("t35b", "t42b", "t36", "t44", [], 4, 10, 13),
    ],
)
def test_incremental_batch_and_follow_up(
    start, end, previous_screen, screen, extra, pairs, short, papers
):
    read = M["M"]["read"]
    batch = read(DATA / f"{screen}-assays.json")
    assert batch["counts"]["pairs"] == pairs
    follow = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/atc3_reading_review.py")
    )
    prior = DATA / f"sweep-114-{start}.json"
    current = DATA / f"sweep-114-{end}.json"
    changes = DATA / (
        f"{screen}-changes.json"
        if screen in {"t23", "t27", "t36", "t44"}
        else f"reading-changes-{end}.json"
    )
    triage = DATA / f"triage-114-{end}.json"
    previous = DATA / f"{previous_screen}-screen.json"
    gate = DATA / f"{screen}-follow-preflight.json"
    assert follow["follow_pages"](
        prior, read(current), read(previous), read(triage), extra_pages=extra
    ) == read(DATA / f"{screen}-follow.json")
    assert follow["changed_pages"](prior, read(current)) == read(
        DATA / f"{screen}-plan.json"
    )
    carry = read(DATA / f"{screen}-carry.json")
    assert carry.pop("inputs") == {
        p.name: follow["sha"](p) for p in (previous, changes, triage, gate)
    }
    assert (
        follow["carry_candidates"](
            read(previous), read(changes), read(triage), read(gate)
        )
        == carry
    )
    result = read(DATA / f"{screen}-screen.json")
    assert (
        result["counts"]["one_short"] == short and result["counts"]["papers"] == papers
    )
    assert result["records"]["15481"]["state"] == "hold"
    if screen in {"t23", "t27", "t36", "t44"}:
        draft = follow["draft_notes"](
            read(previous), read(changes), read(triage), read(gate)
        )
        reviewed = read(DATA / f"{screen}-notes.json")
        if screen == "t27":
            # New one-short target. Reviewers explicitly select its source.
            tracer = draft["3353875"]
            assert tracer["target"] is None
            assert tracer["leads"][0][:2] == ["HUMAN ALBUMIN", "terbutaline"]
            tracer["target"] = "HUMAN ALBUMIN"
            assert batch["counts"]["reports_with_mention_hints"] == 5
            assert batch["records"]["3353875"]["mention_hints"][0]["role"] == "tracer"
        assert draft.keys() == reviewed.keys()
        for pid, row in draft.items():
            assert all(
                row[k] == reviewed[pid][k]
                for k in ("target", "leads", "pages", "abstract_sha256")
            )
            assert reviewed[pid]["state"] != "pending_review"
        assert result["counts"]["states"] == {
            "hold": 1,
            "missing_abstract": {"t23": 3, "t27": 7, "t36": 1, "t44": 1}[screen],
            "reviewed": {"t23": 34, "t27": 40, "t36": 15, "t44": 11}[screen],
        }
        assert not result["credit"] and not result["clinical_transfer"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["batch"](
                prior,
                current,
                changes,
                Path(folder),
                assay_preflight=DATA / f"{screen}-plan-preflight.json",
                progress=[DATA / f"progress-114-{tag}.json" for tag in (start, end)],
                viability_markers=True,
                split_aliases=True,
                flag_salt_overlap=screen
                in {"t12", "t14", "t16", "t18", "t20", "t23", "t27", "t36", "t44"},
                flag_context=screen in {"t27", "t36", "t44"},
                flag_mentions=screen
                in {"t14", "t16", "t18", "t20", "t23", "t27", "t36", "t44"},
            )
            == batch
        )
        assert (
            follow["replay_follow_up"](
                Path(folder), changes, triage, gate, DATA / f"{screen}-notes.json"
            )
            == result
        )


def test_possible_salt_overlap_is_not_a_verified_alias_or_a_second_drug():
    flag = M["salt_overlap"]
    assert flag("CISATRACURIUM BESYLATE", "cisatracurium")
    assert flag("pilocarpine", "pilocarpine HCl")
    assert flag("escitalopram (as oxalate)", "escitalopram")
    assert not flag("pilocarpine hcl", "pilocarpine sulfate")
    assert not flag("sodium chloride", "sodium")
    assert not flag("cisatracurium besylate", "atracurium")
    assert not flag("a/b", "a/b hcl")
    with pytest.raises(ValueError, match="alias review"):
        M["batch"](None, None, None, None, flag_salt_overlap=True)
    batch = M["M"]["read"](DATA / "t12-assays.json")
    review = batch["alias_review"]
    assert not review["credit"] and not review["clinical_transfer"]
    assert not review["check_formulation"]
    leads = review["check_salt_overlap"]
    assert len(leads) == 7 and len(review["other_leads"]) == 46
    assert all(
        p["name"] == "CISATRACURIUM BESYLATE" and p["partner"] == "cisatracurium"
        for p in leads
    )
    assert sum(len(r["pairs"]) for r in batch["records"].values()) == 53
    row = {"name": "pilocarpine", "partner": "pilocarpine HCl"}
    records = {"1": {"pairs": [row], "holds": ["alert"]}}
    assert M["partition_aliases"](records, {}, flag_salt_overlap=True)[
        "check_salt_overlap"
    ][0]["holds"] == ["alert"]


def test_twelve_preserves_missing_abstracts_despite_full_text_requests():
    doc = M["M"]["read"](DATA / "t12-screen.json")
    missing = {
        pid: item
        for pid, item in doc["records"].items()
        if item["state"] == "missing_abstract"
    }
    assert {
        pid: [cap["state"] for cap in item["captures"]] for pid, item in missing.items()
    } == {
        "30809820": ["notice", "notice"],
        "498163": ["notice"],
        "498164": ["notice"],
        "6658243": ["unavailable"],
    }
    assert all(item["abstract_sha256"] is None for item in missing.values())


def test_mentions_locate_roles_without_deciding_exposure():
    find = M["mention_roles"]
    pairs = [{"name": "SULFADIAZINE", "partner": "dopamine"}]
    title = "β study of dopamine receptors and SILVER SULFADIAZINE"
    text = "Dopamine was also given."
    hits = find({"title": title, "abstract": text}, pairs)
    assert [(h["role"], h["field"], title[h["start"] : h["end"]]) for h in hits] == [
        ("receptor", "title", "dopamine receptors"),
        ("silver_salt", "title", "SILVER SULFADIAZINE"),
    ]
    assert not find(
        {"title": "levodopamine receptor and sulfadiazine silverware"}, pairs
    )
    assert not find({"abstract": "Plasma protein binding of dopamine"}, pairs)
    with pytest.raises(ValueError, match="verified assay sources"):
        M["batch"](None, None, None, None, flag_mentions=True)
    batch = M["M"]["read"](DATA / "t14-assays.json")
    assert batch["counts"]["reports_with_mention_hints"] == 3
    assert batch["counts"]["pairs"] == 31
    assert not batch["credit"] and not batch["clinical_transfer"]
    assert len(batch["records"]["1425889"]["pairs"]) == 2
    assert batch["records"]["1425889"]["mention_hints"][0]["role"] == "binding_assay"
    assert batch["records"]["1871327"]["mention_hints"][0]["role"] == "receptor"


def test_prior_missing_source_attempts_are_not_resubmitted():
    follow = runpy.run_path(str(DATA.parents[2] / "scripts/atc3_reading_review.py"))
    screen = follow["read"](DATA / "t16-screen.json")
    plan = follow["missing_requests"](screen)
    assert not plan["requests"]
    assert set(plan["prior_attempts"]) == {"13666023", "14351853", "30809820"}
    assert screen["records"]["13666023"]["captures"][0]["state"] == "notice"
    assert screen["records"]["14351853"]["captures"][0]["state"] == "unavailable"


def test_draft_notes_bind_every_new_lead_but_cannot_count_as_review():
    follow = runpy.run_path(str(DATA.parents[2] / "scripts/atc3_reading_review.py"))
    read = follow["read"]
    previous = read(DATA / "t18-screen.json")
    changes = read(DATA / "reading-changes-t19b.json")
    queue = read(DATA / "triage-114-t19b.json")
    gate = read(DATA / "t20-follow-preflight.json")
    draft = follow["draft_notes"](previous, changes, queue, gate)
    actual = read(DATA / "t20-notes.json")
    assert draft.keys() == actual.keys()
    for pid, row in draft.items():
        for key in ("target", "leads", "abstract_sha256", "pages"):
            assert row[key] == actual[pid][key]
        assert not row["basis"] and not row["next_step"]
        assert row["state"] != "reviewed"
    assert draft["28247221"]["state"] == "hold"
    assert draft["3792595"]["state"] == "missing_abstract"
    assert draft["17184455"]["captures"]
    with pytest.raises(ValueError, match="Stale follow-up"):
        follow["follow_up"](changes, queue, gate, draft, {})
    gate["records"]["17184455"]["abstract_sha256"] = "a" * 64
    assert not follow["draft_notes"](previous, changes, queue, gate)["17184455"][
        "captures"
    ]
    gate["records"]["17184455"]["current"] = []
    with pytest.raises(ValueError, match="Missing search"):
        follow["draft_notes"](previous, changes, queue, gate)


def test_context_offsets_are_local_to_each_mention():
    pairs = [{"name": "HUMAN ALBUMIN", "partner": "thyroid"}]
    article = {
        "title": "Thyroid surgery",
        "abstract": "Formulated without human albumin. Infuse human albumin. Binding to human albumin and 99mTc-labeled human albumin.",
    }
    assert not M["mention_roles"](article, pairs)
    hints = M["mention_roles"](article, pairs, flag_context=True)
    assert {h["role"]: article[h["field"]][h["start"] : h["end"]] for h in hints} == {
        "anatomy": "Thyroid surgery",
        "formulation_without": "Formulated without human albumin",
        "protein_binding": "Binding to human albumin",
        "tracer": "99mTc-labeled human albumin",
    }
    assert not M["mention_roles"](
        {"title": "Thyroid tablets plus human albumin infusion"},
        pairs,
        flag_context=True,
    )
    with pytest.raises(ValueError, match="require mention offsets"):
        M["batch"](None, None, None, None, flag_context=True)


def test_protocol_mentions_do_not_prove_exposure():
    frozen = M["M"]["read"](DATA / "t36-assays.json")
    assert frozen["counts"]["reports"] == 6
    assert {
        k: r["mention_hints"][0]["role"]
        for k, r in frozen["records"].items()
        if r["mention_hints"]
    } == {
        "37873516": "excluded_history",
        "38205220": "common_background",
        "43106968": "planned_rescue",
    }
    terms = [{"name": "Medicine", "partner": "treatment"}]

    def hints(s):
        return M["mention_roles"]({"abstract": s}, terms, flag_context=True)

    assert (
        hints("History of use of alpha/treatment/beta will be excluded.")[0]["term"]
        == "treatment"
    )
    assert not hints("History of use of alpha/pretreatment/beta will be excluded.")
    assert not hints("History of use of treatment will be assessed.")
    assert not hints("Patients received treatment.")
    assert not hints("Predefined criteria for rescue therapy using treatments.")


def test_t44_switches_keep_both_names_but_do_not_assume_overlap():
    pairs = [
        {"name": "A", "partner": "B"},
        {"name": "B", "partner": "A"},
        {"name": "C", "partner": "D"},
    ]

    def hints(text):
        return M["mention_roles"]({"title": text}, pairs, flag_context=True)

    text = "Switched from A to B, followed by treatment."
    rows = hints(text)
    assert [(r["term"], r["role"]) for r in rows] == [
        ("a", "switch_from"),
        ("b", "switch_to"),
    ]
    assert all(
        text[row["start"] : row["end"]] == "Switched from A to B" for row in rows
    )
    assert not hints("Switched from A to C")
    assert not hints("Switched from A to B-complex")
    assert not hints("A and B were given together")
    assert not M["mention_roles"]({"title": text}, pairs)
    rows = M["M"]["read"](DATA / "t44-assays.json")["records"]
    assert {h["role"] for h in rows["41668709"]["mention_hints"]} == {
        "switch_from",
        "switch_to",
    }
    assert rows["28662033"]["mention_hints"][0]["role"] == "disease"
    assert rows["38069908"]["mention_hints"][0]["role"] == "binding_assay"


def test_changed_report_selection_is_stable_and_keeps_every_source():
    rows = {
        "1": {"searches": ["a", "b"]},
        "2": {"searches": ["b"]},
        "3": {"searches": ["c", "d"]},
    }
    original = copy.deepcopy(rows)
    assert M["archive_pages"](rows) == {"reuse_searches": ["b", "c"]}
    assert rows == original
    for bad in ({}, {"1": {"searches": []}}, {"1": {"searches": ["a", "a"]}}):
        with pytest.raises(ValueError):
            M["archive_pages"](bad)


def test_t100_salt_overlaps_and_alternative_arms_stay_in_the_reading_queue():
    read = M["M"]["read"]
    prior = DATA / "sweep-114-t91b.json"
    current = DATA / "sweep-114-t99b.json"
    change = DATA / "t100-changes.json"
    rows = M["group"](prior, read(current), read(change))
    selection = read(DATA / "t100-archive.json")
    assert (
        M["archive_pages"](rows) == selection and len(selection["reuse_searches"]) == 6
    )
    screen = read(DATA / "t100-screen.json")
    review = read(DATA / "t100-review.json")
    assert len(rows) == 7 and screen["counts"]["pairs"] == 14
    assert not screen["arm_hints"] and not review["credit"]
    assert {i["pmid"] for i in screen["alias_review"]["check_salt_overlap"]} == {
        "1104667",
        "36929845",
        "41766283",
    }
    assert len(review["records"]["37144212"]["pairs"]) == 7
    assert len(review["records"]["41766283"]["searches"]) == 2
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        args = (prior, current, change, Path(folder))
        assert M["batch"](*args, review["records"]) == review
        assert (
            M["batch"](
                *args,
                assay_preflight=DATA / "t100-preflight.json",
                progress=[
                    DATA / "progress-114-t91b.json",
                    DATA / "progress-114-t99b.json",
                ],
                viability_markers=True,
                split_aliases=True,
                flag_salt_overlap=True,
                flag_mentions=True,
                flag_context=True,
            )
            == screen
        )


def test_hormone_mentions_do_not_identify_a_product_or_delete_a_pair():
    article = {
        "title": "Growth hormone and somatropin",
        "abstract": "Thyroid function tests, thyroid hormone levels, thyroid-binding globulin, thyroid hormone therapy",
    }
    pairs = [
        {"name": "THYROID", "partner": "growth hormone"},
        {"name": "Growth hormone", "partner": "SOMATROPIN"},
    ]
    roles = M["mention_roles"]
    assert not roles(article, pairs)
    hints = roles(article, pairs, flag_hormones=True)
    assert {h["role"]: article[h["field"]][h["start"] : h["end"]] for h in hints} == {
        "check_hormone_identity": "Growth hormone",
        "thyroid_function": "Thyroid function tests",
        "thyroid_binding": "thyroid-binding globulin",
        "thyroid_measurement": "thyroid hormone levels",
        "thyroid_replacement": "thyroid hormone therapy",
    }
    assert not roles(
        {
            "title": article["title"],
            "abstract": "hypothyroid function or thyroid extract",
        },
        pairs[:1],
        flag_hormones=True,
    )


def test_u07_replay_keeps_hormone_mentions_for_review():
    read = M["M"]["read"]
    prior = DATA / "sweep-114-u02b.json"
    current = DATA / "sweep-114-u06b.json"
    change = DATA / "reading-changes-u06b.json"
    rows = M["group"](prior, read(current), read(change))
    selection = read(DATA / "u07-archive.json")
    assert (
        M["archive_pages"](rows) == selection and len(selection["reuse_searches"]) == 19
    )
    screen = read(DATA / "u07-screen.json")
    review = read(DATA / "u07-review.json")
    assert len(rows) == 61 and screen["counts"]["pairs"] == 77
    assert screen["counts"]["missing_abstract"] == 4
    assert screen["counts"]["reports_with_mention_hints"] == 43
    assert (
        sum(
            any(h["role"] == "check_hormone_identity" for h in rec["mention_hints"])
            for rec in screen["records"].values()
        )
        == 32
    )
    assert not review["credit"] and all(
        r["stop"] and r["next_step"] for r in review["records"].values()
    )
    with pytest.raises(ValueError, match="Hormone hints"):
        M["batch"](prior, current, change, DATA, flag_hormones=True)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        args = (prior, current, change, Path(folder))
        assert M["batch"](*args, review["records"]) == review
        assert (
            M["batch"](
                *args,
                assay_preflight=DATA / "u07-preflight.json",
                progress=[
                    DATA / "progress-114-u02b.json",
                    DATA / "progress-114-u06b.json",
                ],
                viability_markers=True,
                split_aliases=True,
                flag_salt_overlap=True,
                flag_mentions=True,
                flag_context=True,
                flag_hormones=True,
            )
            == screen
        )
