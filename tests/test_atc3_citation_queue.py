"""Never transfer findings to an article merely because it was cited."""

import os
import runpy
from pathlib import Path
from xml.etree import ElementTree

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_citation_queue.py"))
D = ROOT / "docs/architecture/atc3"
read = M["read"]


def test_reference_links_cannot_be_guessed_from_prose():
    def parse(content):
        ref = ElementTree.fromstring(
            f'<ref xmlns:xlink="http://www.w3.org/1999/xlink">{content}</ref>'
        )
        return M["reference"](ref, "123")

    published = '<pub-id pub-id-type="pmid">10</pub-id>'
    link = '<ext-link ext-link-type="pmid" xlink:href="10"/>'
    assert parse(published) == parse(link) == parse(published + link)
    assert (
        parse('PMID: 8 <ext-link ext-link-type="google-scholar" xlink:href="pmid=8"/>')[
            "state"
        ]
        == "no_pmid"
    )
    assert parse(link.replace('10"', '123"'))["state"] == "hold_identity"
    mismatch = parse(published + link.replace('10"', '11"'))
    merged = M["merge"]({"1/1": mismatch, "2/1": parse(link)}, {})
    assert all(row["action"] == "hold_identity" for row in merged.values())
    assert parse(link.replace('10"', '01"'))["state"] == "hold_identity"


def test_doi_conflict_stops_both_articles_even_when_one_is_archived():
    def record(pid):
        return {"pmids": [pid], "dois": ["10.1000/abc"], "state": "check_receipts"}

    q = M["merge"]({"a": record("1"), "b": record("2")}, {"1": {"page": "10.1000/xyz"}})
    assert [v["action"] for v in q.values()] == ["hold_identity", "hold_identity"]
    assert M["compare_doi"](["10.1000/abc"], "10.1000/ABC") == "same"
    assert M["compare_doi"]([], None) == "unconfirmed"
    assert M["compare_doi"](["10.1000/abc"], "10.1000/xyz") == "conflict"


def test_citation_positions_require_a_bound_article(tmp_path):
    review = {
        "scope": "fulltext_review_only",
        "records": {"10": {"pmc": "PMC1", "xml_sha256": "bad"}},
    }
    (tmp_path / "review").mkdir()
    (tmp_path / "review/PMC1.xml").write_text("<article/>")
    with pytest.raises(ValueError, match="Changed"):
        M["cited"](tmp_path, review, {"10": [1]})
    with pytest.raises(ValueError, match="selected"):
        M["cited"](tmp_path, review, {"10": [1, 1]})


def test_t34_replay_distinct_sources_bibliography_and_pubmed_results():
    report = read(D / "t34-citations.json")
    assert not report["credit"] and len(report["references"]) == 27
    assert len(report["records"]) == 24
    assert report["references"]["17551496/1"]["state"] == "no_pmid"
    assert report["records"]["12721761"]["action"] == "run_preflight"
    assert len(report["records"]["32839355"]["references"]) == 2
    selection = read(D / "t34-selection.json")
    assert selection == M["M"]["novel_pages"](report, "t34-ref")
    checked = read(D / "t34-checked.json")
    assert len(checked["records"]) == 19 and not checked["clinical_transfer"]
    assert [pid for pid, r in checked["records"].items() if r["action"] == "hold"] == [
        "18974579"
    ]
    for name, hash_value in report["inputs"].items():
        assert M["sha"](D / name) == hash_value
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert M["M"]["trace_sources"](
            cache, read(D / "t33-selected.json"), read(D / "t34-notes.json")
        ) == read(D / "t34-sources.json")
        assert (
            M["queue"](
                cache,
                D / "sweep-114-t28b.json",
                D / "t34-sources.json",
                D / "t34-refs.json",
                [D / "t29-receipts.json", D / "t33-receipts.json"],
            )
            == report
        )
        receipts = D / "t34-receipts.json"
        gate = read(D / "t34-preflight.json")
        assert M["reconcile"](cache, report, selection, receipts, gate) == checked
        gate["current_sha256"]["t34-ref-1"] = "changed"
        with pytest.raises(ValueError, match="Unexpected"):
            M["reconcile"](cache, report, selection, receipts, gate)


def test_t47_citation_review_binds_both_generations_and_preserves_disagreement():
    report = read(D / "t47-citations.json")
    derived = read(D / "t47-sources.json")
    origins = {
        pid: row["review"]
        for pid, row in read(D / "t45-screen.json")["records"].items()
        if "review" in row
    }
    assert (
        derived["records"] == origins | read(D / "t46-archive-sources.json")["records"]
    )
    for name, digest in report["inputs"].items():
        assert M["sha"](D / name) == digest
    checked = read(D / "t47-checked.json")
    gate = read(D / "t47-receipts-preflight.json")
    archive = read(D / "t47-archive-preflight.json")
    notes = read(D / "t47-notes.json")
    screen = read(D / "t47-screen.json")
    assert set(screen["records"]) == set(report["records"]) == set(notes)
    assert not screen["credit"] and not screen["clinical_transfer"]
    assert screen["records"]["27710241"]["state"] == "retry_fulltext"
    zinc = screen["records"]["36038585"]
    assert zinc["discrepancy"]["state"] == "unresolved"
    assert zinc["discrepancy"]["abstract"]["mean"] == 17.4
    assert zinc["discrepancy"]["Table 2[6]"]["mean"] == 17.8
    assert "Table 2[6]" in zinc["text_sha256"]
    for bad, reason in [
        ({}, "Incomplete"),
        (notes | {"27519492": notes["29568940"]}, "unverified"),
    ]:
        with pytest.raises(ValueError, match=reason):
            M["screen"](Path("."), report, checked, gate, archive, bad)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert (
            M["queue"](
                cache,
                D / "sweep-114-t46b.json",
                D / "t47-sources.json",
                D / "t47-refs.json",
                [],
            )
            == report
        )
        assert (
            M["reconcile"](
                cache,
                report,
                read(D / "t47-selection.json"),
                D / "t47-receipts.json",
                gate,
            )
            == checked
        )
        assert M["screen"](cache, report, checked, gate, archive, notes) == screen
        notes["27710241"]["failure_sha256"] = "0" * 64
        with pytest.raises(ValueError, match="retrieval record"):
            M["screen"](cache, report, checked, gate, archive, notes)
