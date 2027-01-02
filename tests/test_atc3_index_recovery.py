"""No identifier or scan flag stands in for a measured endpoint."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_index_recovery.py"))
read = M["read"]


def test_title_only_cohort_and_conflicting_doi():
    result = read(D / "u55-recovery.json")
    assert not result["credit"] and not result["clinical_transfer"]
    assert (result["directions"], result["pmids"]) == (263, 260)
    assert result["doi_counts"] == {
        "manual_review": 7,
        "metadata_match": 6,
        "missing": 154,
        "quarantine_doi": 1,
        "same": 92,
    }
    rows = result["records"]
    assert rows["6178244"]["doi_state"] == "quarantine_doi"
    assert rows["6178244"]["crossref"]["matches"] == {
        "first_page": True,
        "title": False,
        "year": False,
        "issn": False,
    }
    assert rows["4102924"]["check_metadata"] and not rows["4102924"]["europe_pmc_id"]
    assert sum("xml" in r for r in rows.values()) == 12
    assert sum(r.get("xml", {}).get("body_text", False) for r in rows.values()) == 2
    assert not any(r["abstract_present"] for r in rows.values())
    assert rows["25115"]["xml"]["scanned"] and not rows["25115"]["xml"]["body_text"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["audit"](
                D / "u54-roles.json", D / "u54-receipts.json", Path(folder), "u55"
            )
            == result
        )


def test_reject_partial_batch_or_other_article(tmp_path):
    raw = {
        "engine": "0.12.0",
        "q": "SRC:MED AND (EXT_ID:1)",
        "sha256": "a",
        "hits": {"results": [], "hit_count": 1},
    }
    with pytest.raises(ValueError, match="Incomplete"):
        M["check_batch"](raw, ["1"], "a")
    raw["hits"]["results"] = [{"id": "1", "source": "MED", "pmid": "2"}]
    with pytest.raises(ValueError, match="Incomplete"):
        M["check_batch"](raw, ["1"], "a")
    f = tmp_path / "bad.xml"
    f.write_text(
        '<article><front><article-meta><article-id pub-id-type="pmid">2</article-id><article-id pub-id-type="pmcid">PMC7</article-id></article-meta></front></article>'
    )
    with pytest.raises(ValueError, match="Wrong PMC"):
        M["xml_scope"](f, "1", "PMC7")
    with pytest.raises(ValueError, match="Wrong Crossref"):
        M["crosscheck"]({}, "10.1234/1", {"DOI": "10.1234/2"})


def test_cited_reports_are_deduplicated_before_follow_up():
    refs = read(D / "u55-references.json")
    assert not refs["credit"] and not refs["clinical_transfer"]
    pages = read(D / "u55-receipts.json")
    gate = D / "u55-preflight.json"
    hints = read(gate)["species_hints"]["1159627"]
    assert hints["animal_index"] and not hints["human_index"] and not hints["credit"]
    requested = set(pages["u55-ref"]["pmids"])
    rows = refs["records"]
    assert len(requested) == 25 and requested == {
        pid for v in rows.values() for pid in v["pmids"] if pid not in v["prior"]
    }
    assert "14263095" in rows["6160241"]["prior"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        prior = read(D / "sweep-114-u53b.json")["receipts"]
        previous = {p for f in prior for r in read(D / f).values() for p in r["pmids"]}
        previous.update(read(D / "u54-preflight.json")["records"])
        for pid, row in rows.items():
            f = cache / f"u55refs-{pid}.json"
            assert M["sha"](f) == row["sha256"]
            assert [r["pmid"] for r in read(f)["results"]] == row["pmids"]
            assert sorted(previous.intersection(row["pmids"])) == row["prior"]
        M["M"]["P"]["replay"](cache, gate)
        cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        assert (
            cli["replay_intake"](cache / "hits", read(D / "u55-intake.json"), pages)[
                "ready"
            ]
            == 1
        )


@pytest.mark.asyncio
async def test_resume_all_four_original_ranges_without_reordering(
    monkeypatch, tmp_path
):
    ids = sorted(str(i) for i in range(1, 261))
    original = {pid: {"pmc_id": ""} for pid in ids}
    roles = D / "u54-roles.json"

    async def capture(pids, digest, cache, prefix, *, original):
        assert pids == ids and list(original) == ids
        assert digest == M["sha"](roles) and cache == tmp_path and prefix == "u55"

    monkeypatch.setitem(
        M["fetch"].__globals__, "cohort", lambda *_: (dict.fromkeys(ids), original)
    )
    monkeypatch.setitem(M["fetch"].__globals__, "fetch_batches", capture)
    await M["fetch"](roles, D / "u54-receipts.json", tmp_path, "u55")
