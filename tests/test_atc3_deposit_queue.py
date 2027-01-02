"""Treat missing abstracts and disagreements as reading work, never automatic evidence."""

import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_deposit_queue.py"))


def test_empty_abstract_focus_and_conflict_quarantine():
    a = {"title": "Interaction with iron", "doi": "10.1/A", "issn": "1", "year": "1972"}
    articles = {
        "1": a,
        "2": a | {"title": "Interaction with iron in rats"},
        "3": a | {"abstract": "data"},
        "4": a,
        "5": a | {"title": "Interaction with ironing"},
    }
    assert M["pick"](articles, ["iron"], {"4"}) == {
        "1": {"term": "iron", "doi": "10.1/a"}
    }
    work = {
        "DOI": "10.1/a",
        "title": [a["title"]],
        "type": "journal-article",
        "ISSN": ["1"],
        "published": {"date-parts": [[1972]]},
        "abstract": "Deposited abstract",
    }
    assert M["classify"](a, work) == "inspect_abstract"
    assert M["classify"](a, work | {"update-to": [{}]}) == "check_notice"
    assert M["classify"](a, work | {"abstract": ""}) == "no_deposit_abstract"
    assert M["classify"](a, work | {"ISSN": ["2"]}) == "inspect_metadata"
    with pytest.raises(ValueError):
        M["classify"](a, work | {"DOI": "10.1/b"})


def test_frozen_jobs_have_dispositions():
    manifest = json.loads((D / "u99-sources.json").read_bytes())
    result = json.loads((D / "u99-queue.json").read_bytes())
    assert (
        result["credit"] is False
        and sum(result["states"].values()) == len(result["rows"]) == 91
    )
    assert len(manifest["sources"]) == 42
    assert {pid for pid, r in result["rows"].items() if r["doi"]} == set(
        manifest["sources"]
    ) | set(manifest["deferred"])


def test_bibliographic_search_does_not_guess_a_doi():
    from urllib.parse import parse_qs, urlsplit

    url = M["bibliography"](
        {
            "title": "A & B",
            "year": "1972",
            "journal": "Journal",
            "volume": "22",
            "pages": "543-59",
        }
    )
    assert parse_qs(urlsplit(url).query)["query.bibliographic"] == [
        "A & B Journal 1972 22 543-59"
    ]
    with pytest.raises(ValueError):
        M["bibliography"]({"title": "A & B"})
