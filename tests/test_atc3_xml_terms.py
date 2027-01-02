"""Product mentions locate source passages. No automatic study attribution."""

import os
import runpy
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_xml_terms.py"))
D = M["GATE"]["T"]["ROOT"]
read = M["read"]
terms = M["METHODS"]["expressions"](["aspart", "lispro", "glulisine", "fiasp"])
ARTICLE = b"""<article><front><article-meta><article-id pub-id-type="pmid">17</article-id>
<article-id pub-id-type="pmcid">PMC89</article-id><abstract>aspart</abstract></article-meta></front>
<body><sec><title>2. Methods</title><p>lispro<table-wrap><caption><p>Fiasp</p></caption>
<table><tr><td>aspart</td></tr></table></table-wrap>glulisine</p></sec>
<sec><title>Results</title><p>aspartate</p></sec></body><back>Fiasp</back></article>"""


def test_table_nested_in_methods_does_not_assign_a_drug():
    assert M["locate"](ARTICLE, "17", "PMC89", terms) == {
        "methods/1/p/1": ["glulisine", "lispro"],
        "table/1": ["aspart", "fiasp"],
    }
    for xml in (
        ARTICLE.replace(b"PMC89", b"PMC90"),
        ARTICLE.replace(b">17<", b">19<"),
        ARTICLE.replace(b"<body>", b"<wrapper>").replace(b"</body>", b"</wrapper>"),
        ARTICLE.replace(
            b"<article-meta>",
            b'<article-meta><article-id pub-id-type="pmid">17</article-id>',
        ),
    ):
        with pytest.raises(ValueError):
            M["locate"](xml, "17", "PMC89", terms)


def test_s74_xml_screen_and_nonattribution():
    xml = read(D / "s74-xml.json")
    review = read(D / "s74-review.json")
    preflight = read(D / "s74-preflight.json")
    for obj in (xml, review, preflight):
        assert not obj["credit"] and not obj["clinical_transfer"]
        for name, digest in obj["inputs"].items():
            assert M["sha"](D / name) == digest
    assert xml["counts"] == {
        "seek_formulation": 4,
        "verify_population": 1,
        "inspect_methods": 1,
    }
    assert xml["records"]["40629004"]["locations"] == {
        "table/1": ["fiasp", "humalog", "novorapid"]
    }
    assert xml["records"]["32704555"]["locations"] == {"methods/2/p/5": ["actrapid"]}
    assert review["baseline_counts"] == {"Novorapid": 5, "Fiasp": 7, "Humalog": 1}
    assert not set(review["unavailable"]) & set(xml["records"])
    assert set(review["interpretations"]) == set(xml["records"])
    assert (
        set(review["unavailable"]) | set(xml["records"]) <= preflight["records"].keys()
    )


@pytest.mark.skipif(
    not os.getenv("PHARMACY_ATC3_CAPTURE_DIR"), reason="archived XML and PubMed pages"
)
def test_s74_replay_table_and_receipts():
    cache = Path(os.environ["PHARMACY_ATC3_CAPTURE_DIR"])
    cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
    stats = cli["replay_intake"](
        cache / "hits", read(D / "s74-intake.json"), read(D / "s74-receipts.json")
    )
    assert stats["ready"] == 7
    assert M["screen"](
        cache, D / "s74-preflight.json", D / "s74-xml-plan.json"
    ) == read(D / "s74-xml.json")
    review = read(D / "s74-review.json")
    (table,) = ET.parse(cache / "review/PMC12423202.xml").findall(
        ".//table-wrap[@id='Tab1']"
    )
    rows = [
        ["".join(c.itertext()).strip() for c in tr] for tr in table.findall(".//tr")
    ]
    for drug, count in review["baseline_counts"].items():
        (row,) = [r for r in rows if r[0] == drug]
        assert int(row[1].split()[0]) == count
    access = review["access"]
    files = [r["file"] for rows in access.values() for r in rows]
    assert M["METHODS"]["cached_responses"](cache / "review", files) == access


def test_article_set_requires_exactly_one_article_and_assay_is_only_a_cue():
    xml = ARTICLE.replace(
        b"lispro<table", b"lispro and a different internal standard<table"
    )
    markers = {}
    rows = M["locate"](
        b"<pmc-articleset>" + xml + b"</pmc-articleset>",
        "17",
        "PMC89",
        terms,
        markers=markers,
    )
    assert list(markers) == ["methods/1/p/1"]
    assert "check_assay" in markers["methods/1/p/1"]
    assert rows["methods/1/p/1"] == ["glulisine", "lispro"]
    with pytest.raises(ValueError, match="exactly one"):
        M["locate"](
            b"<pmc-articleset>" + xml + xml + b"</pmc-articleset>", "17", "PMC89", terms
        )


def test_u42_location_cues_leave_internal_standards_and_non_exposures_uncredited():
    x = read(D / "u42-locations.json")
    assert not x["credit"] and not x["clinical_transfer"]
    assert x["counts"] == {"inspect_methods": 43, "verify_population": 19}
    assert set(x["records"]) == set(read(D / "u42-checked.json")["records"])
    for name, digest in x["inputs"].items():
        assert M["sha"](D / name) == digest
    assert {
        pid
        for pid, v in x["records"].items()
        if any("check_assay" in flags for flags in v["passage_cues"].values())
    } == {"29749718", "22418828", "35610318", "33860411"}
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["screen"](Path(folder), D / "u42-preflight.json", D / "u42-xml-plan.json")
            == x
        )
