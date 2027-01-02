"""Do not conflate the two 1972 stanozolol articles with near-identical titles."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_abstract_bridge.py"))


def test_matching_title_insufficient_for_missing_abstract():
    row = {
        "pmid": "1",
        "issn": "0007-1048",
        "title": "Double-blind trial.",
        "authors_full": [{"last_name": "Davidson"}],
        "volume": "22",
        "issue": "5",
        "year": "1972",
        "pages": "543-59",
    }
    work = {
        "DOI": "10.1/a",
        "type": "journal-article",
        "title": ["Double Blind Trial"],
        "ISSN": ["0007-1048"],
        "author": [{"family": "Davidson"}],
        "abstract": "Test",
        "page": "543-559",
        "published": {"date-parts": [[1972]]},
        "volume": "22",
        "issue": "5",
        "container-title": ["Test"],
    }
    ids = {"pmid": "https://pubmed.ncbi.nlm.nih.gov/1", "doi": "https://doi.org/10.1/a"}
    pids = [{"@classid": "doi", "$": "10.1/a"}, {"@classid": "pmid", "$": 1}]
    assert M["bind"](row, work, ids, pids)["pages"] == "543-559"
    for patch in [
        {"issn": "0021-9746"},
        {"pages": "639"},
        {"authors_full": []},
        {"pmid": "2"},
        {"abstract": "differs"},
        {"doi": "10.1/b"},
    ]:
        with pytest.raises(ValueError):
            M["bind"](row | patch, work, ids, pids)
    with pytest.raises(ValueError):
        M["bind"](row, work, ids, pids + pids)


def test_replay_stanozolol_when_sources_available():
    if not (cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")):
        pytest.skip("Local source archive needed")
    sources = json.loads((D / "u97-sources.json").read_bytes())
    assert M["replay"](Path(cache), sources) == json.loads(
        (D / "u97-bindings.json").read_bytes()
    )
