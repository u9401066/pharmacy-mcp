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
