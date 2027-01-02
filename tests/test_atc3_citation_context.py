"""A bibliography entry can point at the right article and the wrong claim."""

import hashlib
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
S = ROOT / "scripts"
M = runpy.run_path(str(S / "atc3_citation_context.py"))
read = M["read"]


def test_only_explicit_inline_pointers_locate_a_reference():
    raw = b"""<article><front><article-meta><article-id pub-id-type="pmid">1</article-id>
    <article-id pub-id-type="pmcid">PMC2</article-id></article-meta></front>
    <body><p>3 and 10.1234/test</p><p><xref ref-type="fig" rid="B3"/></p>
    <p><xref ref-type="bibr" rid="B30"/></p><p><xref ref-type="bibr" rid="B2 B3"/></p></body>
    <back><ref-list><ref id="B3"><pub-id pub-id-type="pmid">3</pub-id>
    <pub-id pub-id-type="doi">10.1234/test</pub-id></ref></ref-list></back></article>"""

    def locate(xml):
        return M["context"](xml, "1", "PMC2", "3", "10.1234/test")

    result = locate(raw)
    assert [r["paragraph"] for r in result["locations"]] == [4]
    assert not result["credit"] and not result["clinical_transfer"]
    assert locate(raw.replace(b"B2 B3", b"B2"))["next"] == "locate_inline_reference"
    with pytest.raises(ValueError, match="identity"):
        locate(raw.replace(b"10.1234/test", b"10.1234/other"))
    with pytest.raises(ValueError, match="Unbound"):
        locate(raw.replace(b"<body>", b'<body id="B3">'))


def test_failed_or_unrelated_citations_are_not_empty_pages(tmp_path):
    gate = read(D / "u46-preflight.json")
    page = tmp_path / "from-4906766.json"
    for text in (
        '{"error":"rate_limit"}',
        '[{"id":"4906766","source":"MED"}]',
        '[{"id":"55","source":"PMC"}]',
    ):
        page.write_text(text)
        with pytest.raises(ValueError):
            M["citation_batch"](tmp_path, gate, {"4906766": page.name}, [])


def test_incoming_references_and_discrepant_citation_context():
    audit = read(D / "u47-access.json")
    assert not audit["credit"] and not audit["clinical_transfer"]
    for name, digest in audit["inputs"].items():
        assert M["sha"](D / name) == digest
    gate = read(D / "u46-preflight.json")
    expected = audit["references"]
    assert expected["archived"] == ["2506371"]
    receipts = read(D / "u47-receipts.json")
    row = receipts["u47-cited"]
    assert row["q"] == " OR ".join(pid + "[pmid]" for pid in expected["collect"])
    assert (
        len(expected["collect"]) == 15
        and sorted(row["pmids"], key=int) == expected["collect"]
    )
    assert audit["context"]["locations"][0]["paragraph"] == 28
    assert audit["context"]["ordinal"] == 73
    ep = audit["europe_pmc"]
    assert set(ep["missing"]) == {
        p
        for p, r in gate["records"].items()
        if not r["previous"] and r["action"] == "retrieve_abstract"
    }
    assert len(ep["missing"]) == 52 and len(audit["doi_candidates"]) == 4
    if not (folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")):
        return
    c = Path(folder)
    cli = runpy.run_path(str(S / "ddi_update.py"))
    assert (
        cli["replay_intake"](c / "hits", read(D / "u47-intake.json"), receipts)["ready"]
        == 1
    )
    runpy.run_path(str(S / "atc3_preflight.py"))["replay"](c, D / "u47-preflight.json")
    history = runpy.run_path(str(S / "atc3_page_extension.py"))["archive"](
        D / "sweep-114-u45b.json"
    )
    known = {p for r in history.values() for p in r["pmids"]}
    assert (
        M["citation_batch"](
            c, gate, {pid: o["file"] for pid, o in expected["sources"].items()}, known
        )
        == expected
    )

    def check(data):
        path = c / data["file"]
        assert M["sha"](path) == data["sha256"]
        return path

    for item in audit["citation_attempts"].values():
        check(item)
    for pid, item in audit["openalex"].items():
        article = read(check(item))
        assert article["pmid"] == pid and article["_openalex_id"] == item["id"]
    papers = read(check(ep))
    sources = {r["id"]: r for r in papers["results"]}
    assert len(sources) == papers["hit_count"] == 56
    assert set(sources) == set(ep["missing"] + ep["additional"])
    assert all(not sources[pid].get("abstractText") for pid in ep["missing"])
    for pid, item in audit["doi_candidates"].items():
        check(item["http_receipt"])
        cr = read(check(item))
        assert cr["DOI"] == sources[pid]["doi"] == item["doi"]
        assert cr["published-print"]["date-parts"][0][0] == item["year"]
        assert cr["page"] == item["crossref_pages"]
        if item["abstract_sha256"]:
            assert (
                hashlib.sha256(cr["abstract"].encode()).hexdigest()
                == item["abstract_sha256"]
            )
    reviews = audit["reviews"]
    page = check(reviews["31413095"]["publisher"]).read_text()
    assert 'name="citation_doi" content="10.3324/haematol.2019.223743"' in page
    for pid, pmc in (("31413095", "PMC7109731"), ("16437447", "PMC6999802")):
        raw = check(reviews[pid]["xml"]).read_bytes()
        assert M["Q"]["M"]["_article"](raw, pid, pmc).find("./body") is None
    xml = (c / "review/PMC9147304.xml").read_bytes()
    assert (
        M["context"](
            xml, "35628700", "PMC9147304", "29798120", sources["29798120"]["doi"]
        )
        == audit["context"]
    )


def test_u50_publisher_animal_abstract_and_login_page_are_not_human_evidence():
    audit = read(D / "u50-access.json")
    assert not audit["credit"] and not audit["clinical_transfer"]
    for name, digest in audit["inputs"].items():
        assert M["sha"](D / name) == digest
    cites = audit["references"]
    assert len(cites["collect"]) == 37 and len(cites["archived"]) == 7
    receipts = read(D / "u50-receipts.json")
    assert sorted(receipts["u50-cited"]["pmids"], key=int) == cites["collect"]
    if not (folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")):
        return
    c = Path(folder)
    cli = runpy.run_path(str(S / "ddi_update.py"))
    assert (
        cli["replay_intake"](c / "hits", read(D / "u50-intake.json"), receipts)["ready"]
        == 1
    )
    history = runpy.run_path(str(S / "atc3_page_extension.py"))["archive"](
        D / "sweep-114-u49b.json"
    )
    known = {p for r in history.values() for p in r["pmids"]}
    gate = read(D / "u48-preflight.json")
    assert (
        M["citation_batch"](
            c, gate, {pid: o["file"] for pid, o in cites["sources"].items()}, known
        )
        == cites
    )

    def check(data):
        path = c / data["file"]
        assert M["sha"](path) == data["sha256"]
        return path

    ep = audit["europe_pmc"]
    assert set(ep["missing"]) == {
        p
        for p, r in gate["records"].items()
        if not r["previous"] and r["action"] == "retrieve_abstract"
    }
    records = read(check(ep))
    sources = {a["id"]: a for a in records["results"]}
    assert len(sources) == records["hit_count"] == 87 and len(ep["missing"]) == 84
    assert set(sources) == set(ep["missing"] + ep["additional"])
    assert all(not sources[p].get("abstractText") for p in ep["missing"])
    review = audit["reviews"]
    for pid, pmc in (("13629069", "PMC1992693"), ("3567779", "PMC1492164")):
        check(review[pid]["publisher"])
        raw = check(review[pid]["xml"]).read_bytes()
        assert M["Q"]["M"]["_article"](raw, pid, pmc).find("./body") is None
    html = check(review["13629069"]["pdf_attempt"]).read_bytes()
    assert not html.startswith(b"%PDF-") and b"Log in through your institution" in html
    entry = review["13928673"]
    meta = read(check(entry["crossref"]))
    assert meta["DOI"].lower() == sources["13928673"]["doi"].lower() == entry["doi"]
    publisher = check(entry["publisher"]).read_text()
    assert "studied in dogs and cats" in publisher
    assert 'citation_firstpage" content="427"' in publisher
    assert 'citation_lastpage" content="439"' in publisher
