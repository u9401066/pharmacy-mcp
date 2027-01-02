"""The same citation can span several trials. A text cue never credits an exposure."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_registry_links.py"))
read = M["read"]


def test_registry_text_does_not_equate_plus_with_a_second_drug():
    classify = M["classify_links"]
    ids = {"NCT00000001"}
    a = {"title": "Lower plus upper limb", "abstract": "nct00000001, NCT00000002."}
    assert classify(ids, a) == {
        "check": "overlap_only",
        "mentioned": ["NCT00000001", "NCT00000002"],
        "cues": ["joint"],
    }
    assert classify(ids, {**a, "abstract": "NCT00000002"})["check"] == "different_ids"
    assert (
        classify(ids, {**a, "abstract": "NCT000000010 ABCNCT00000001"})["check"]
        == "no_nct_in_text"
    )
    assert classify(ids, {"title": "NCT00000001"})["check"] == "need_abstract"


def test_u81_registry_transfer_is_blocked_and_versioned(tmp_path):
    f = D / "u81-links.json"
    report = read(f)
    assert not report["credit"] and not report["clinical_transfer"]
    assert report["counts"] == {
        "same_ids": 115,
        "overlap_only": 17,
        "no_nct_in_text": 57,
        "need_abstract": 2,
    }
    assert all(
        M["sha"](D / name) == digest for name, digest in report["inputs"].items()
    )
    rows = report["records"]
    assert (
        len(rows) == 191 and sum(len(r["references"]) > 1 for r in rows.values()) == 28
    )
    assert rows["31529136"]["cues"] == ["joint", "comparator"]
    assert (
        len(rows["37148485"]["references"]) == 4
        and len(rows["37148485"]["mentioned"]) == 5
    )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        args = [
            D / "u79-scan.json",
            D / "sweep-114-u75b.json",
            Path(folder),
            D / "u79-queue.json",
            D / "u79-receipts.json",
            D / "u79-preflight.json",
            D / "u75b-status.json",
        ]
        assert M["crosscheck"](*args) == report
        same = M["crosscheck"](*args, previous=f)
        assert same["revisit"] == same["removed"] == []
        fake = tmp_path / "wrong.json"
        fake.write_text("{}")
        with pytest.raises(ValueError, match="Mixed"):
            M["crosscheck"](*args[:4], fake, *args[5:])


def test_u81_all_exposure_cues_have_version_bound_reading_notes():
    links = D / "u81-links.json"
    notes = read(D / "u81-notes.json")
    assert not notes["credit"] and not notes["clinical_transfer"]
    assert notes["links_sha256"] == M["sha"](links)
    rows = read(links)["records"]
    flagged = {pid for pid, row in rows.items() if "exposure" in row["cues"]}
    assert len(flagged) == 7 and flagged <= notes["records"].keys()
    for pid, note in notes["records"].items():
        assert rows[pid]["versions"].keys() == {note["version"]}
        assert note["stop"] and note["next_step"] and note["locator"] == "abstract"


def test_u82_trace_abstract_gaps_and_separate_oral_prevention_from_an_individual_drug():
    import hashlib

    report = read(D / "u82-review.json")
    assert report["links_sha256"] == M["sha"](D / "u81-links.json")
    assert not report["credit"] and not report["clinical_transfer"]
    rows = read(D / "u81-links.json")["records"]
    poster = report["poster"]
    assert {pid for pid, row in rows.items() if row["check"] == "need_abstract"} == {
        "28140392",
        poster["pmid"],
    }
    assert rows[poster["pmid"]]["references"][poster["nct"]] == {
        "botulinum toxin type a": ["DERIVED"]
    }
    assert {poster["version"]} == rows[poster["pmid"]]["versions"].keys()
    assert poster["sources"]["poster"]["http"] == 402
    assert len(report["reviews"]) == 7
    detail = report["reviews"]["29404713"]["measurements"]
    assert detail["started_topiramate"] == 18 < detail["started_or_changed"] == 44
    assert detail["hit6_change_by_baseline_group"]["week108"] == {
        "with_oral": -6.1,
        "without_oral": -8,
        "p": "<0.001",
    }
    assert report["reviews"]["28140392"]["measurements"] == {"randomized": 450}
    base = os.getenv("PHARMACY_ATC3_CAPTURE_DIR")
    for pid, note in report["reviews"].items():
        assert note["stop"] and note["next_step"] and note["body_paragraphs"]
        assert rows[pid]["versions"].keys() == {note["version"]}
        if base:
            path = Path(base) / "review" / (note["pmc"] + ".xml")
            assert M["sha"](path) == note["source_sha256"]
            article = runpy.run_path(str(ROOT / "scripts/atc3_method_leads.py"))[
                "_article"
            ]
            ps = article(path.read_bytes(), pid, note["pmc"]).findall("./body//p")
            for index, digest in note["body_paragraphs"].items():
                text = " ".join(" ".join(ps[int(index) - 1].itertext()).split())
                assert hashlib.sha256(text.encode()).hexdigest() == digest
    if base:
        for key, meta in poster["sources"].items():
            path = Path(base) / f"u82-{key}.raw"
            assert (
                path.stat().st_size == meta["bytes"]
                and M["sha"](path) == meta["sha256"]
            )
        protocol = read(Path(base) / "u82-nct.raw")["protocolSection"]
        assert protocol["identificationModule"]["nctId"] == poster["nct"]
        (ref,) = protocol["referencesModule"]["references"]
        assert (
            ref["pmid"] == poster["pmid"]
            and ref["type"] == "DERIVED"
            and "No abstract available" in ref["citation"]
        )
        crossref = read(Path(base) / "u82-postercr.raw")["message"]
        assert (
            crossref["DOI"] == poster["doi"].lower()
            and crossref["page"] == poster["pages"]
        )
