"""Bibliographic agreement is a reason to read, never to promote."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_bibliography.py"))


def test_year_page_overlap_and_duplicate_titles_do_not_merge():
    article = {
        "title": "Double-blind trial.",
        "year": "1972",
        "issn": "0007-1048",
        "volume": "22",
        "pages": "543-59",
        "authors_full": [{"last_name": "Davidson"}],
    }
    row = {
        "DOI": "10.1/a",
        "title": ["Double Blind Trial"],
        "published": {"date-parts": [[1972]]},
        "ISSN": ["0007-1048"],
        "volume": "22",
        "page": "543-559",
        "author": [{"family": "Davidson"}],
    }
    screen = M["screen"]
    assert screen(article, [row])["state"] == "verify_identifiers"
    different = row | {"title": ["AUTHOR INDEX"], "ISSN": [], "author": []}
    result = screen(article, [different])
    assert result["state"] == "manual_check"
    assert result["leads"][0]["unmatched"] == ["title", "issn", "authors"]
    assert screen(article, [row, row | {"DOI": "10.2/b"}])["state"] == "ambiguous"
    assert screen(article, [different | {"page": "15"}])["state"] == "no_candidate"
    assert (
        screen(article | {"authors_full": []}, [row | {"author": []}])["state"]
        == "manual_check"
    )


def test_missing_doi_replay():
    manifest = json.loads((D / "v01-sources.json").read_bytes())
    result = json.loads((D / "v01-queue.json").read_bytes())
    assert result["pmids"] == sum(result["states"].values()) == 47
    assert not result["credit"]
    with pytest.raises(ValueError, match="Missing or extra source"):
        M["replay"](Path("."), manifest | {"sources": {}})
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay"](Path(base), manifest) == result
