"""Do not silently attach a different publication, abstract or revision."""

import hashlib
import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_publisher.py"))


def test_publisher_article_match_and_mismatch():
    doi = "10.2165/00044011-200121110-00006"
    row = json.loads((D / "u94-bindings.json").read_bytes())[doi]
    fields = {
        "citation_doi": doi,
        "citation_title": "Example",
        "citation_volume": "21",
        "citation_firstpage": "783",
        "citation_lastpage": "787",
        "citation_publication_date": "2001/11",
        "citation_journal_title": row["journal"],
        "dc.description": "test &amp; control",
    }
    tags = "".join(f'<meta name="{k}" content="{v}">' for k, v in fields.items())
    tags += "".join(f'<meta name="dc.creator" content="{v}">' for v in row["authors"])
    metadata = {
        "DOI": doi,
        "type": "journal-article",
        "title": ["Example"],
        "page": "783-787",
        "published": {"date-parts": [[2001]]},
        "container-title": [row["journal"]],
        "volume": "21",
        "author": [{"family": a} for a in row["authors"]],
    }
    result = M["bind"](doi, metadata, tags.encode())
    assert result == row | {
        "abstract_sha256": hashlib.sha256(b"test & control").hexdigest()
    }
    for patch in (
        {"page": "782-787"},
        {"update-to": [{}]},
        {"author": []},
        {"title": ["Other"]},
    ):
        with pytest.raises(ValueError, match="Unmatched"):
            M["bind"](doi, metadata | patch, tags.encode())
    with pytest.raises(ValueError, match="Duplicate"):
        M["bind"](doi, metadata, (tags + tags).encode())


def test_stop_on_lost_provenance(tmp_path):
    manifest = json.loads((D / "u94-sources.json").read_bytes())
    with pytest.raises(ValueError, match="Capture drift"):
        (tmp_path / "u95-rt.raw").write_bytes(b"{}")
        M["replay"](tmp_path, manifest)
    manifest["sources"]["rt"]["http"] = 429
    with pytest.raises(ValueError, match="Wrong capture"):
        M["replay"](tmp_path, manifest)
