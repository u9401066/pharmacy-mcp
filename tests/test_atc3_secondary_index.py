"""Keep repeated endpoints, publication links and clinical credit separate."""

import os
import runpy
from pathlib import Path

import pytest

from pharmacy_mcp.application.harness import PharmacyHarness

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_secondary_index.py"))
L = runpy.run_path(str(ROOT / "scripts/atc3_index_links.py"))
read, sha = M["read"], M["sha"]


def test_secondary_index_only_targets_partial_seats():
    data = {
        "a": {"after": {"x": ["1"], "y": ["1"]}},
        "b": {"after": {}},
        "c": {"after": {"x": ["2"], "y": ["3"], "z": ["4"]}},
    }
    refs = M["anchors"](data, {"a": ["a2", "a1"], "b": ["b"], "c": ["c"]})
    assert refs == {"1": {"a": {"seats": ["a1", "a2"], "partners": ["x", "y"]}}}
    pages = [{"id": "large", "pmids": ["1", "3"]}, {"id": "short", "pmids": ["1"]}]
    assert M["pages"](refs, pages) == {"reuse_searches": ["short"]}
    with pytest.raises(ValueError, match="Missing study"):
        M["pages"](refs, [])
    with pytest.raises(ValueError, match="Conflicting"):
        M["pages"](refs, [*pages, {"id": "large", "pmids": ["1"]}])
    gate = {"records": {"1": {"holds": ["version_conflict"]}}}
    assert M["focus"](refs, gate)["disposition"] == {"1": "held"}


def test_replay_secondary_index_and_reciprocal_notice(tmp_path):
    plan = read(D / "u52-focus.json")
    refs = plan["anchors"]
    assert len(refs) == 39
    assert (
        len(
            {s for byname in refs.values() for v in byname.values() for s in v["seats"]}
        )
        == 24
    )
    assert refs["19121573"]["BENZONATATE"]["partners"] == ["capsaicin", "guaifenesin"]
    index = read(D / "u52-index.json")
    assert index["records"].keys() == refs.keys()
    assert index["records"]["950089"]["action"] == "check_species"
    assert "Xylose" in index["records"]["950089"]["substances"]
    links = read(D / "u52-links.json")
    assert links["states"] == {"reciprocal": 7}
    assert links["types"] == {"CommentIn": 6, "ErratumIn": 1}
    assert links["held"] == ["28355112", "28679103"]
    assert not {"11114313", "19624547", "28355112"} & M["P"]["linked_holds"]()
    assert "28679103" in M["P"]["linked_holds"]()
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        paths = [tmp_path / f"u52-{s}.json" for s in ("pages", "preflight", "focus")]
        M["prepare"](
            cache,
            D / "progress-114-u51b.json",
            D / "sweep-114-u51b.json",
            D / "u51b-status.json",
            *paths,
        )
        assert all(sha(p) == sha(D / p.name) for p in paths)
        args = (
            paths[1],
            D / "u52-index.json",
            cache / "u52-medline.json",
            cache / "u52-comments.json",
        )
        assert L["audit"](*args, focus=paths[2]) == links
        with pytest.raises(ValueError):
            L["audit"](*args)
        review = read(D / "u52-correction.json")
        assert sha(cache / "u52-article.raw") == review["source_sha256"]
        assert sha(cache / "u52-crossref.raw") == review["crossref_sha256"]
        cross = read(cache / "u52-crossref.raw")["message"]
        assert cross["DOI"] == review["notice_doi"].lower()
        assert cross["update-to"][0]["DOI"] == review["doi"].lower()
        assert cross["update-to"][0]["type"] == "correction"


@pytest.mark.asyncio
async def test_ielsg19_correction_is_a_source_not_an_extra_trial():
    review = read(D / "u52-correction.json")
    h = PharmacyHarness()
    for q, p in [("rituximab", "chlorambucil"), ("chlorambucil", "rituximab")]:
        result = await h.query(q, intent="interaction", context={"partner": p})
        assert result.status == "partial"
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == {"28355112", "23295789", "37801707", "24401022"}
        assert any(
            "勘誤 PMID 28679103" in w and "151 更正為 152" in w for w in result.warnings
        )
        assert any(
            s.version == review["source_sha256"] and str(s.uri) == review["url"]
            for s in result.sources
        )
        (study,) = [s for s in page["claims"][0]["studies"] if s["pmid"] == "28355112"]
        assert (
            study["measurements"]["final_sample"]
            == review["randomized"]["corrected"]
            == 454
        )
