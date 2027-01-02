"""Bounded rechecks report coverage of search pages, not interaction claims."""

import os
import runpy
from pathlib import Path

import pytest

S = Path(__file__).resolve().parents[1] / "scripts"
D = S.parent / "docs/architecture/atc3"
M = runpy.run_path(str(S / "atc3_gap_recheck.py"))
read = M["read"]


def test_overlapping_or_substituted_pmids_cannot_close_a_truncated_page():
    pages = {
        "parent": {"total": 3, "pmids": ["1", "2"], "q": "abc"},
        "a": {"total": 1, "pmids": ["1"], "q": "abc AND 1990:1999[dp]"},
        "b": {"total": 2, "pmids": ["2", "3"], "q": "abc AND 2000:2009[dp]"},
    }
    windows = {"a": "1990:1999", "b": "2000:2009"}
    assert M["split_ids"](pages, "parent", windows) == {"1", "2", "3"}
    for ids in (["3", "4"], ["1", "3"], ["2"], ["2", "2"]):
        pages["b"]["pmids"] = ids
        with pytest.raises(ValueError):
            M["split_ids"](pages, "parent", windows)


def test_t69_one_short_queries_are_bound_to_all_frozen_gaps():
    r = read(D / "t69-recheck.json")
    assert not r["credit"] and not r["clinical_transfer"]
    assert (r["page_hits"], r["distinct"], r["new"]) == (445, 338, 44)
    assert len(r["additional_after_split"]["t69-dan"]) == 17
    assert "3574693" in r["additional_after_split"]["t69-dan"]
    assert len(r["records"]) == 11
    assert r["records"].keys() == read(D / "t67-one-short.json")["records"].keys()
    assert r["records"]["NC01796100"]["access"]["1497051"][0]["state"] == "unavailable"
    assert all(M["sha"](D / name) == digest for name, digest in r["inputs"].items())
    intake = read(D / "t69all-intake.json")
    assert (
        len(intake["excluded"]) == 4
        and intake["ready"] == read(D / "t69all-preflight.json")["current_sha256"]
    )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["report"](
                Path(folder),
                D / "t67-one-short.json",
                D / "t69all-receipts.json",
                D / "t69all-preflight.json",
                D / "t69-notes.json",
            )
            == r
        )


def test_each_new_study_needs_a_supported_disposition_for_each_code():
    gate = {
        "records": {
            "1": {"abstract_sha256": "x", "holds": []},
            "2": {"abstract_sha256": None, "holds": []},
            "3": {"abstract_sha256": None, "holds": ["version_conflict"]},
        }
    }

    def tasks():
        return {
            "a": {"read_sha256": {"1": "x"}, "new_pmids": ["1", "2", "3"]},
            "b": {"read_sha256": {"1": "x"}, "new_pmids": ["1"]},
        }

    def entry(code, pid, status):
        return {
            "code": code,
            "pmids": [pid],
            "status": status,
            "basis": "review",
            "next_step": "verify",
        }

    groups = {
        "first": entry("a", "1", "abstract_review"),
        "second": entry("a", "2", "retrieve_text"),
        "third": entry("a", "3", "hold"),
    }
    check = M["adjudicate_new"]
    with pytest.raises(ValueError, match="Missing new"):
        check(gate, tasks(), groups)
    groups["other"] = entry("b", "1", "abstract_review")
    assert check(gate, tasks(), groups)["new_code_pmids"] == 4
    for changed in (
        {"other": entry("a", "1", "abstract_review")},
        {"second": entry("a", "2", "abstract_review")},
        {"third": entry("a", "3", "retrieve_text")},
        {"first": entry("b", "3", "hold")},
    ):
        with pytest.raises(ValueError):
            check(gate, tasks(), groups | changed)


def test_t80_complete_mapping_includes_a_missing_abstract_and_an_empty_query():
    r = read(D / "t80-recheck.json")
    assert r["new"] == r["new_code_pmids"] == 22
    assert r["distinct"] == 231 and not r["credit"] and not r["clinical_transfer"]
    assert len(r["records"]) == 10
    assert r["records"]["BC09146100"]["decisions"]["29170253"] == "letter"
    assert "29170253" not in r["records"]["BC09146100"]["read_sha256"]
    assert r["decisions"]["letter"]["status"] == "retrieve_text"
    assert read(D / "t80-receipts.json")["t80-ri"]["total"] == 0
    intake = read(D / "t80-intake.json")
    assert len(intake["excluded"]) == 7 and all(
        row["replacement"] in intake["ready"] for row in intake["excluded"].values()
    )
    assert all(M["sha"](D / name) == digest for name, digest in r["inputs"].items())
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["report"](
                Path(folder),
                *(
                    D / f"t80-{tag}.json"
                    for tag in ["one-short", "receipts", "preflight", "notes"]
                ),
            )
            == r
        )


def test_u03_reuses_six_pages_without_counting_archived_pmids_as_new():
    r = read(D / "u03-recheck.json")
    assert (r["archived_pages"], r["archived_pmids"]) == (6, 80)
    assert (r["distinct"], r["page_hits"]) == (422, 522)
    assert r["new"] == r["new_code_pmids"] == 67
    assert not r["credit"] and not r["clinical_transfer"]
    assert len(r["records"]) == 11
    assert r["records"]["AC49339321"]["held"] == ["33478218"]
    assert r["records"]["AC49339321"]["new_pmids"] == []
    assert len(r["additional_after_split"]["u03-per"]) == 96
    assert len(r["decisions"]["missing"]["pmids"]) == 9
    assert all(M["sha"](D / name) == digest for name, digest in r["inputs"].items())
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["report"](
                Path(folder),
                *(
                    D / f"u03-{tag}.json"
                    for tag in ["one-short", "receipts", "preflight", "notes"]
                ),
            )
            == r
        )


def test_reject_shared_pmids_and_stale_archive_baselines(monkeypatch):
    old = read(D / "u03-archive-preflight.json")
    fresh = read(D / "u03-preflight.json")
    monkeypatch.setitem(M["G"], "replay", lambda *_: old)
    for change in (
        {"records": old["records"]},
        {"current_sha256": old["current_sha256"]},
        {"through": "20270102-t99b"},
    ):
        with pytest.raises(ValueError, match="disjoint"):
            M["attach_archive"](D, {**fresh, **change}, D / "archive.json")
    for key in ("u02b-status.json", "sweep-114-u02b.json"):
        with pytest.raises(ValueError, match="baseline"):
            M["attach_archive"](
                D,
                {**fresh, "inputs": {**fresh["inputs"], key: "different"}},
                D / "archive.json",
            )


def test_missing_source_fetched_once_and_not_credited(tmp_path):
    data = {
        "tool": "get_fulltext",
        "identifiers": {"requested": {"kind": "pmid", "value": "33"}, "pmid": "33"},
        "content": "Not available for public API users.",
        "fulltext_available": True,
        "status": "complete",
        "pdf_links": [{"type": "landing_page"}],
    }
    directory = tmp_path / "review"
    directory.mkdir()
    path = directory / "check-full-33.json"
    path.write_text(M["json"].dumps(data))
    review = {"through": "test", "inputs": {}, "records": {}, "decisions": {}}
    for key in ("A", "B"):
        review["records"][key] = {
            "decisions": {"33": key},
            "held": [],
            "read_sha256": {},
            "new_pmids": ["33"],
        }
        review["decisions"][key] = {
            "status": "retrieve_text",
            "pmids": ["33"],
            "code": key,
        }
    lookup = M["missing_sources"]
    result = lookup(tmp_path, review, "check")
    assert result["states"] == {"notice": 1} and result["code_pmids"] == 2
    assert result["records"]["33"]["codes"] == ["A", "B"]
    assert result["records"]["33"]["landing_page_only"]
    assert not result["credit"] and not result["clinical_transfer"]
    with pytest.raises(ValueError, match="capture tag"):
        lookup(tmp_path, review, "../check")
    data.update(
        status="partial",
        fulltext_available=False,
        content="",
        source_errors=[{"code": "timeout"}],
    )
    path.write_text(M["json"].dumps(data))
    assert (
        lookup(tmp_path, review, "check")["records"]["33"]["next_step"]
        == "retry_incomplete_sources"
    )
    data["identifiers"]["pmid"] = "34"
    path.write_text(M["json"].dumps(data))
    with pytest.raises(ValueError, match="Wrong study"):
        lookup(tmp_path, review, "check")
    review["records"]["B"]["held"] = ["33"]
    with pytest.raises(ValueError, match="Unexpected missing"):
        lookup(tmp_path, review, "check")


def test_u04_nine_requests_return_no_usable_full_text():
    result = read(D / "u04-access.json")
    assert result["states"] == {"notice": 4, "unavailable": 5}
    assert result["code_pmids"] == 9
    assert set(result["records"]) == set(
        read(D / "u03-recheck.json")["decisions"]["missing"]["pmids"]
    )
    assert sum(r["retryable"] for r in result["records"].values()) == 3
    assert all(M["sha"](D / name) == sha for name, sha in result["inputs"].items())
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        review = M["report"](
            Path(folder),
            *(
                D / f"u03-{tag}.json"
                for tag in ["one-short", "receipts", "preflight", "notes"]
            ),
        )
        assert M["missing_sources"](Path(folder), review, "u04") == result


def test_pending_abstracts_remain_distinct_from_read_missing_and_held():
    gate = {
        "records": {
            "1": {"action": "read_other", "abstract_sha256": "abc", "holds": []}
        }
    }
    tasks = {k: {"new_pmids": ["1"], "read_sha256": {}} for k in ("a", "b")}
    decisions = {
        k: {
            "code": k,
            "pmids": ["1"],
            "basis": "pending",
            "next_step": "read",
            "status": "abstract_pending",
        }
        for k in tasks
    }
    check = M["adjudicate_new"]
    result = check(gate, tasks, decisions, allow_pending=True)
    assert result["new_code_pmids"] == 2 and result["pending_by_pmid"]["1"][
        "codes"
    ] == ["a", "b"]
    with pytest.raises(ValueError):
        check(gate, tasks, decisions)
    tasks["a"]["read_sha256"]["1"] = "abc"
    with pytest.raises(ValueError):
        check(gate, tasks, decisions, allow_pending=True)
    tasks["a"]["read_sha256"].clear()
    for change in ({"holds": ["version_conflict"]}, {"abstract_sha256": None}):
        with pytest.raises(ValueError):
            check(
                {"records": {"1": {**gate["records"]["1"], **change}}},
                tasks,
                decisions,
                allow_pending=True,
            )


def test_u05_two_partner_gaps_account_for_all_189_new_pmids():
    r = read(D / "u05-recheck.json")
    assert r["needed"] == 2 and r["distinct"] == 489 and r["new"] == 189
    assert len(r["records"]) == 11 and not r["credit"]
    pending = r["pending_by_pmid"]
    assert len(pending) == 152
    access = read(D / "u05-access.json")
    assert access["states"] == {"notice": 5, "unavailable": 7}
    assert not pending.keys() & access["records"].keys()
    assert r["records"]["AC45855100"]["access"]["30463816"][0]["state"] == "unavailable"
    done = {pid for row in r["records"].values() for pid in row["read_sha256"]}
    assert len(done) == 35 and not done & pending.keys()
    assert all(M["sha"](D / name) == sha for name, sha in r["inputs"].items())
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        args = [
            D / f"u05-{tag}.json"
            for tag in ["two-short", "receipts", "preflight", "notes"]
        ]
        assert M["report"](Path(folder), *args) == r
        assert M["missing_sources"](Path(folder), r, "u05") == access
        with pytest.raises(ValueError, match="partner queue"):
            M["report"](Path(folder), D / "u03-one-short.json", *args[1:])


def test_u09_advance_is_bound_to_pending_abstract_and_all_codes(tmp_path):
    import json

    original = read(D / "u05-recheck.json")
    first = D / "u09-readings.json"
    expected = read(D / "u09-delta.json")
    assert M["advance"](original, [first]) == expected
    assert len(expected["remaining_by_pmid"]) == 128 and not expected["credit"]
    assert len(original["pending_by_pmid"]) == 152
    assert len(expected["changes"][0]["reviewed"]) == 24
    assert "15864944" not in expected["remaining_by_pmid"]
    other = tmp_path / "second.json"

    def save(row):
        other.write_text(json.dumps({"inputs": original["inputs"], "readings": [row]}))

    example = read(first)["readings"][0]
    save(example)
    with pytest.raises(ValueError, match="duplicate"):
        M["advance"](original, [first, other])
    for bad in [
        {"codes": []},
        {"abstract_sha256": "0" * 64},
        {"basis": " "},
        {"next_step": None},
        {"pmid": "23541567"},
        {"pmid": "30463816"},
        {"credit": True},
    ]:
        save({**example, **bad})
        with pytest.raises(ValueError):
            M["advance"](original, [other])
    with pytest.raises(ValueError, match="different source"):
        M["advance"]({**original, "inputs": {}}, [first])


def test_advance_two_batches_preserves_shared_codes(tmp_path):
    import json

    report = {
        "through": "snapshot",
        "inputs": {},
        "pending_by_pmid": {
            pid: {"abstract_sha256": pid * 64, "codes": ["a", "b"]}
            for pid in ("1", "2")
        },
    }
    files = []
    for pid, row in report["pending_by_pmid"].items():
        path = tmp_path / f"{pid}.json"
        path.write_text(
            json.dumps(
                {
                    "inputs": {},
                    "readings": [
                        {
                            "pmid": pid,
                            "basis": "reviewed",
                            "next_step": "follow up",
                            **row,
                        }
                    ],
                }
            )
        )
        files.append(path)
    result = M["advance"](report, files)
    assert [change["after"] for change in result["changes"]] == [1, 0]
    assert not result["remaining_by_pmid"] and not result["clinical_transfer"]
    report["pending_by_pmid"]["2"]["codes"] = ["a"]
    with pytest.raises(ValueError, match="incomplete"):
        M["advance"](report, files)


def test_u10_pending_abstracts_exhausted_without_clearing_missing_or_crediting_pairs():
    source = read(D / "u05-recheck.json")
    readings = [
        D / f"{tag}.json"
        for tag in ("u09-readings", "u10-receptors", "u10-exposure", "u10-comparators")
    ]
    result = M["advance"](source, readings)
    assert result == read(D / "u10-delta.json")
    assert not result["remaining_by_pmid"] and not result["credit"]
    assert [change["after"] for change in result["changes"]] == [128, 78, 38, 0]
    reviewed = {pid for change in result["changes"] for pid in change["reviewed"]}
    missing = read(D / "u05-access.json")["records"]
    assert reviewed == set(source["pending_by_pmid"])
    assert len(missing) == 12 and not reviewed.intersection(missing)
    notes = {row["pmid"]: row for file in readings for row in read(file)["readings"]}
    assert "序貫" in notes["35114759"]["basis"]
    assert "單臂" in notes["41031569"]["basis"]
    assert "物種" in notes["825907"]["basis"]


def test_transient_retry_keeps_original_and_stops_on_notice(tmp_path):
    directory = tmp_path / "review"
    directory.mkdir()
    first = {
        "capture_tag": "one",
        "through": "frozen",
        "inputs": {},
        "records": {
            "33": {
                "codes": ["A", "B"],
                "capture": {"state": "unavailable"},
                "next_step": "retry_incomplete_sources",
            },
            "34": {
                "codes": ["A"],
                "capture": {"state": "notice"},
                "next_step": "seek_authorized_copy",
            },
        },
    }
    data = {
        "tool": "get_fulltext",
        "identifiers": {"requested": {"kind": "pmid", "value": "33"}, "pmid": "33"},
        "status": "partial",
        "source_errors": [{"code": "rate_limited"}],
    }
    (directory / "two-full-33.json").write_text(M["json"].dumps(data))
    data.update(content="Not available for public API users.", fulltext_available=True)
    (directory / "three-full-33.json").write_text(M["json"].dumps(data))
    retry = M["retry_access"]
    latest = retry(tmp_path, first, ["two", "three"])
    assert latest["latest_states"] == {"notice": 2} and not latest["credit"]
    assert latest["retries"][0]["records"]["33"]["source_error_codes"] == [
        "rate_limited"
    ]
    assert latest["retries"][0]["code_pmids"] == 2
    assert latest["retries"][1]["records"]["33"]["codes"] == ["A", "B"]
    assert first["records"]["33"]["capture"]["state"] == "unavailable"
    assert latest["next_by_pmid"]["33"] == "seek_authorized_copy"
    for tags in [["one"], ["../two"], ["two", "two"], ["two", "three", "four"]]:
        with pytest.raises(ValueError):
            retry(tmp_path, first, tags)


@pytest.mark.parametrize(
    ("source", "label", "count"), [("u04", "one", 3), ("u05", "two", 4)]
)
def test_u11_retry_only_transient_sources(source, label, count):
    first = read(D / f"{source}-access.json")
    result = read(D / f"u11-{label}.json")
    assert result["original"] == first and not result["clinical_transfer"]
    (new,) = result["retries"]
    assert len(new["records"]) == count
    assert set(new["records"]) == {
        pid
        for pid, row in first["records"].items()
        if row["next_step"] == "retry_incomplete_sources"
    }
    assert sum(result["latest_states"].values()) == len(first["records"])
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["retry_access"](Path(folder), first, ["u11"]) == result
