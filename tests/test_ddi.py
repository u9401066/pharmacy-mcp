"""Guard the distinction between mechanism roles, reports and original evidence."""

import hashlib
import json
import os
import runpy
from pathlib import Path

import pytest

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.domain.models.ddi import DDIFilters
from pharmacy_mcp.domain.models.ddi_batch import EvidenceBatch
from pharmacy_mcp.domain.models.ddi_trials import TrialReviews
from pharmacy_mcp.infrastructure.providers.ddi import load_graph
from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/ddi_update.py"


def lookup(q, limit=10, **ctx):
    return load_graph().lookup(q, DDIFilters(**ctx), limit)


def test_frozen_table_and_reference_integrity():
    graph = load_graph()
    table = graph.table
    assert len(table["edges"]) == 418
    assert len({r["drug"] for r in table["edges"]}) == 244
    assert len({r["pathway"] for r in table["edges"]}) == 17
    for edge in table["edges"]:
        assert edge["role"] in {"substrate", "inducer", "inhibitor"}
        assert all(str(i) in table["notes"] for i in edge["notes"])
        assert 1 <= edge["row"] <= table["rows"]
    base = json.loads(read_batch("ddi_evidence.json"))
    assert len(base["claims"]) == 86
    assert len({frozenset(c["pair"]) for c in base["claims"]}) == 75
    reports = graph.reports
    assert len({c["id"] for c in reports["claims"]}) == len(reports["claims"]) >= 118
    assert len({frozenset(c["pair"]) for c in reports["claims"]}) >= 107
    for claim in reports["claims"]:
        assert len(set(claim["pair"])) == 2
        assert all(d == d.casefold() for d in claim["pair"])
        if claim["label"]:
            assert claim["sections"] and reports["labels"][claim["label"]]["version"]
        else:
            assert any(s["relation"] == "primary_source" for s in claim["studies"])
        for study in claim.get("studies", []):
            meta = reports["research"][study["pmid"]]
            assert (
                meta["checked"] in {"abstract", "fulltext_section"}
                and meta["pmid"] == study["pmid"]
            )
            assert not meta.get("doi") or meta["doi"].startswith("10.")


def test_role_context_footnotes_and_metabolites():
    assert not lookup("bupropion", role="substrate")["roles"]
    assert lookup("selexipag")["roles"][0]["entity"] == "ACT-333679"
    assert lookup("warfarin", role="substrate")["roles"][0]["entity"] == "S-warfarin"
    assert lookup("rifampin", role="inhibitor")["role_source"]["notes"] == {
        "13": "限單次給藥。"
    }
    data = lookup("ketoconazole", partner="midazolam")
    assert data["resolution"] == "mechanism_only" and not data["claims"]
    assert data["paths"] == lookup("midazolam", partner="ketoconazole")["paths"]
    assert data["paths"][0]["modulator"]["pathway"] == "CYP3A"
    assert lookup("midazolam", partner="triazolam")["resolution"] == "unknown"
    assert lookup("CYP3A4", system="pathway", role="inhibitor")["roles"] == []


def test_study_links_preserve_surrogates_modeling_and_outcomes():
    data = lookup("omeprazole", partner="clopidogrel")
    assert set(data["research"]) == {"20925534", "18206732"}
    assert [s["relation"] for s in data["claims"][0]["studies"]] == [
        "supporting_endpoint",
        "different_endpoint",
    ]
    data = lookup("24971633", system="pmid")
    assert {s["design"] for s in data["claims"][0]["studies"]} == {
        "human_pk",
        "in_vitro",
        "PBPK",
    }
    assert data["claims"][0]["research_status"] == "abstract_checked"
    assert (
        lookup("conivaptan", partner="digoxin")["claims"][0]["research_status"]
        == "not_linked"
    )
    assert {
        c["direction"] for c in lookup("rifampin", partner="clopidogrel")["claims"]
    } == {"increased"}
    assert (
        lookup("rifampin", partner="apixaban")["claims"][0]["direction"] == "decreased"
    )
    assert lookup("diltiazem", partner="apixaban")["labels"] == {}
    assert len(lookup("25377242", system="pmid")["claims"]) == 2
    data["claims"][0]["studies"].clear()
    assert lookup("24971633", system="pmid")["claims"][0]["studies"]


def test_pathway_paging_is_bounded_and_scoped():
    page = lookup("CYP3A", system="pathway", role="inhibitor", limit=2)
    assert page["truncated"] and len(page["roles"]) == 2
    next_page = lookup(
        "CYP3A", system="pathway", role="inhibitor", limit=2, cursor=page["next_cursor"]
    )
    assert page["roles"] != next_page["roles"]
    with pytest.raises(ValueError):
        lookup("CYP3A", system="pathway", role="substrate", cursor=page["next_cursor"])
    assert len(lookup("digoxin", partner="captopril")["claims"]) == 2


@pytest.mark.asyncio
async def test_harness_citations_and_failures():
    harness = PharmacyHarness()
    source = ["ddi-evidence"]
    report = await harness.query(
        "repaglinide", sources=source, context={"partner": "clopidogrel"}
    )
    assert len(report.sources) == 3
    assert any(s.uri.endswith("/24971633/") for s in report.sources)
    hypothesis = await harness.query(
        "ketoconazole", sources=source, context={"partner": "midazolam"}
    )
    assert hypothesis.status == "partial"
    for ctx in [
        {"partner": None},
        {"partner": "a"},
        {"system": "pmid", "partner": "b"},
        {"role": "bogus"},
        {"drug": "x"},
    ]:
        assert (await harness.query("a", sources=source, context=ctx)).status == "error"


def test_trace_all_70_and_exclude_unverified_leads():
    batch = EvidenceBatch.model_validate_json(
        read_batch("ddi_batches/20261213-p0.json")
    )
    base = json.loads(read_batch("ddi_evidence.json"))["claims"]
    missing = {frozenset(c["pair"]) for c in base} - {
        frozenset(c["pair"]) for c in base if c.get("studies")
    }
    assert {frozenset(d.pair) for d in batch.decisions if not d.new} == missing
    assert len(missing) == 70
    assert sum(d.new for d in batch.decisions) == 32
    assert sum(bool(d.gap) for d in batch.decisions) == 8
    assert len(batch.papers) == 79 and len(batch.searches) == 151
    assert sum(len(d.findings) for d in batch.decisions) == 113
    data = lookup("apixaban", partner="heparin")
    assert "38803134" in data["research"] and "22398784" not in data["research"]
    assert data["claims"][0]["studies"][0]["relation"] == "different_endpoint"
    assert data["claims"][0]["trace"][1]["follow_up"]["scope"] == "endpoint"
    assert data["claims"][0]["trace"][0]["lead_pmids"] == ["22398784"]
    assert "22398784" in lookup("apixaban", partner="enoxaparin")["research"]
    assert {
        f["relation"]
        for f in lookup("warfarin", partner="clopidogrel")["claims"][0]["studies"]
    } == {"association", "different_endpoint"}
    assert (
        lookup("34273071", system="pmid", limit=1)["claims"][0]["research_status"]
        == "section_checked"
    )


@pytest.mark.asyncio
async def test_signal_keeps_context_and_uncertainty():
    result = await PharmacyHarness().query(
        "captopril", sources=["ddi-evidence"], context={"partner": "digoxin"}
    )
    assert result.status == "partial"
    data = result.data["provider_results"]["ddi-evidence"]
    assert data["uncertainty"] == "unresolved"
    assert {"11471775", "1711623", "2562844"} <= set(data["research"])
    claim = data["claims"][0]
    assert claim["research_scope"] == "pair"
    assert {s["direction"] for s in claim["studies"]} == {
        "increased",
        "no_significant_change",
    }
    assert "heart_failure_severity" in claim["signals"][0]["variables"]
    assert (
        len(
            {
                frozenset(c["pair"])
                for c in lookup("discordant_results", system="signal")["claims"]
            }
        )
        >= 3
    )
    study = lookup("source_discrepancy", system="signal")["claims"][0]["studies"][0]
    assert "auc_ratio" not in study["measurements"]
    with pytest.raises(ValueError):
        lookup("unconfirmed", system="signal")


def test_comparison_roles_and_study_endpoints_are_separate():
    data = lookup("midazolam", system="compare", partner="triazolam")
    assert (
        data["resolution"] == "comparison_only"
        and not data["paths"]
        and not data["claims"]
    )
    assert data["comparisons"][0]["basis"] == "same_role" and data["role_source"]
    assert (
        lookup("rifampin", system="compare", partner="ketoconazole", axis="role")[
            "comparisons"
        ][0]["basis"]
        == "opposite_modulation"
    )
    assert (
        lookup("ketoconazole", system="compare", partner="midazolam")["resolution"]
        == "unknown"
    )
    data = lookup("apixaban", system="compare", partner="rivaroxaban", axis="study")
    row = next(c for c in data["comparisons"] if c["coexposure"] == "fluconazole")
    assert row["pmid"] in data["research"] and not data["role_source"]
    paired = lookup("apixaban", partner="ketoconazole")
    assert {"25377242", "34273071"} <= paired["research"].keys()
    assert any(
        d["coexposure"] == "ketoconazole"
        and d["anchor"]["finding"]["measurements"]["auc_ratio"] == 1.64
        for d in data["comparisons"]
    )
    assert row["anchor"]["finding"]["direction"] == "no_significant_change"
    assert row["candidate"]["finding"]["measurements"]["auc_ratio"] == 1.27
    page = lookup("edoxaban", system="compare", limit=1)
    assert page["uncertainty"] == "unresolved" and page["truncated"]
    with pytest.raises(ValueError):
        lookup("edoxaban", system="compare", axis="role", cursor=page["next_cursor"])
    with pytest.raises(ValueError):
        lookup("midazolam", axis="study")


def test_local_pack_and_reject_unlinked_evidence(tmp_path):
    script = runpy.run_path(str(SCRIPT))
    assert len(script["plan"]("all", None, 10)) >= 107
    assert len(script["plan"]("signals", None, 10)) >= 6
    summary = script["audit"]()
    assert summary["pairs"] - summary["linked_pairs"] == len(
        script["plan"]("gaps", None, 10)
    )
    assert summary["linked_pairs"] >= 99
    path = tmp_path / "extra.json"
    path.write_text('[["alpha", "beta"],["beta", "alpha"]]')
    assert len(script["plan"]("all", None, 10, path)) == summary["pairs"] + 1
    batch = json.loads(read_batch("ddi_batches/20261213-p0.json"))
    first = batch["decisions"][0]
    first["findings"][0]["pmid"] = "999999999"
    review = tmp_path / "review.jsonl"
    review.write_text(json.dumps(first))
    out = tmp_path / "20991231-test.json"
    search = {
        "q": "example",
        "limit": 10,
        "observed": "2026-12-14",
        "warnings": [],
        "total": 1,
        "items": [
            {
                "pmid": "999999999",
                "abstract": "private synthetic text",
                "title": "example",
                "year": 2026,
                "publication_types": ["Review"],
            }
        ],
    }
    (tmp_path / "1.json").write_text(json.dumps(search))
    with pytest.raises(ValueError, match="primary article"):
        script["pack"](tmp_path, review, out)
    search["items"][0]["publication_types"] = ["Clinical Trial"]
    (tmp_path / "1.json").write_text(json.dumps(search))
    with pytest.raises(ValueError, match="sort after"):
        script["pack"](tmp_path, review, tmp_path / "20261214-test.json")
    assert not (tmp_path / "20261214-test.json").exists()
    for pair in (["mesalamine", "nifuroxazide"], ["nifuroxazide", "mesalamine"]):
        synthetic = first | {
            "pair": pair,
            "new": True,
            "findings": [first["findings"][0] | {"relation": "primary_source"}],
        }
        review.write_text(json.dumps(synthetic))
        with pytest.raises(
            ValueError, match="Reviewed alias mesalamine would shadow mesalazine"
        ):
            script["pack"](tmp_path, review, out)
        assert not out.exists()
    review.write_text(json.dumps(first))
    script["pack"](tmp_path, review, out)
    assert "private synthetic text" not in out.read_text()
    with pytest.raises(FileExistsError):
        script["pack"](tmp_path, review, out)
    payload = json.loads(out.read_text())
    payload["searches"]["1"]["pmids"] = []
    with pytest.raises(ValueError, match="retrieved article"):
        EvidenceBatch.model_validate(payload)
    with pytest.raises(ValueError):
        script["search_file"](tmp_path, "../bad")


def test_incremental_recheck_does_not_erase_original_uncertainties():
    cli = runpy.run_path(str(SCRIPT))
    before = cli["audit"]("20261213-study")
    after = cli["audit"]("20261213-update")
    delta = cli["diff"](before, after)
    saved = json.loads(
        (
            SCRIPT.parents[1] / "docs/architecture/audits/ddi-20261213-update.json"
        ).read_text()
    )
    assert json.loads(json.dumps(delta)) == saved
    assert len(delta["added_pairs"]) == 5 and len(delta["added_pmids"]) == 7
    assert len(delta["open"]) == 14 and len(delta["unlinked"]) == 7
    assert len(cli["plan"]("follow-up", None, 10)) >= 14
    with pytest.raises(ValueError, match="Missing baseline"):
        cli["diff"](after, before)
    with pytest.raises(ValueError, match="Unknown batch"):
        cli["audit"]("bogus")


@pytest.mark.asyncio
async def test_follow_up_scope_is_explicit_in_either_direction():
    batch = EvidenceBatch.model_validate_json(
        read_batch("ddi_batches/20261214-recheck.json")
    )
    rechecked = {tuple(sorted(d.pair)) for d in batch.decisions}
    snapshot = json.loads(
        (
            SCRIPT.parents[1] / "docs/architecture/audits/ddi-20261214-revisit.json"
        ).read_text()
    )
    assert sum(d["scope"] == "endpoint" for d in snapshot["open"]) == 8
    updated = EvidenceBatch.model_validate_json(
        read_batch("ddi_batches/20261214-z02-ufh.json")
    )
    (change,) = updated.decisions
    azole_batch = EvidenceBatch.model_validate_json(
        read_batch("ddi_batches/20261215-azole-statin.json")
    )
    refreshed = {tuple(sorted(d.pair)): d for d in azole_batch.decisions if d.follow_up}
    assert len(refreshed) == 7
    for item in snapshot["open"]:
        first, second = item["pair"]
        expected_batch = (
            batch.batch_id if (first, second) in rechecked else "20261214-revisit"
        )
        if tuple(item["pair"]) == change.pair:
            assert change.follow_up and change.follow_up.scope == item["scope"]
            item = {**item, **change.follow_up.model_dump()}
            expected_batch = updated.batch_id
        if latest := refreshed.get((first, second)):
            assert latest.follow_up.scope == item["scope"] == "endpoint"
            assert not latest.findings
            item = {**item, **latest.follow_up.model_dump()}
            expected_batch = azole_batch.batch_id
        for left, right in [(first, second), (second, first)]:
            page = lookup(left, partner=right, limit=1)
            assert len(page["open_questions"]) == 1
            question = page["open_questions"][0]
            assert {k: question[k] for k in item} == item
            assert question["batch"] == expected_batch
            if page["truncated"]:
                assert lookup(left, partner=right, limit=1, cursor=page["next_cursor"])[
                    "open_questions"
                ] == [question]
    result = await PharmacyHarness().query(
        "apixaban", sources=["ddi-evidence"], context={"partner": "heparin"}
    )
    assert result.status == "partial"
    data = result.data["provider_results"]["ddi-evidence"]
    assert data["uncertainty"] == "not_assessed"
    assert data["open_questions"][0]["scope"] == "endpoint"
    assert "38803134" in data["research"]
    assert not lookup("apixaban", partner="enoxaparin")["open_questions"]


def test_recheck_preserves_study_scope_and_separates_leads():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.ddi_batch import apply_batch

    cli = runpy.run_path(str(SCRIPT))
    before = cli["audit"]("20261213-update")
    after = cli["audit"]("20261214-recheck")
    delta = cli["diff"](before, after)
    saved = json.loads(
        (
            SCRIPT.parents[1] / "docs/architecture/audits/ddi-20261214-recheck.json"
        ).read_text()
    )
    assert json.loads(json.dumps(delta)) == saved
    assert delta["added_pmids"] == ["9296239"]
    q = cli["review_queue"]("20261214-recheck")
    assert q["counts"] == {"endpoint": 8, "signal": 6}
    item = next(x for x in q["pending"] if x["pair"] == ("apixaban", "heparin"))
    assert (
        "42261490" in item["excluded_or_uncertain_leads"]
        and "42261490" not in item["linked_pmids"]
    )
    result = lookup("clarithromycin", partner="digoxin")
    assert result["uncertainty"] == "unresolved"
    assert {
        s["relation"]
        for c in result["claims"]
        for s in c["studies"]
        if s["pmid"] == "9296239"
    } == {"case_signal"}
    # A follow-up can neither silently disappear nor be replaced by another scope.
    next(x for x in after["records"] if x["pair"] == item["pair"])["latest_search"].pop(
        "follow_up"
    )
    with pytest.raises(ValueError, match="Open question"):
        cli["diff"](before, after)
    batch = EvidenceBatch.model_validate_json(
        read_batch("ddi_batches/20261214-recheck.json")
    )
    batch.decisions[0].follow_up = None
    with pytest.raises(ValueError, match="Open question"):
        apply_batch(deepcopy(load_graph("20261213-update").reports), batch)


def test_phase4_evidence_adds_context_not_endpoint_closure():
    cli = runpy.run_path(str(SCRIPT))
    baseline = cli["audit"]("20261214-recheck")
    latest = cli["audit"]("20261214-revisit")
    diff = cli["diff"](baseline, latest)
    assert diff["linked_before"] == diff["linked_after_on_baseline"] == 105
    assert len(diff["added_pmids"]) == 6
    pending = cli["review_queue"]("20261214-revisit")
    assert pending["counts"] == {"endpoint": 8, "signal": 6}
    assert sum(x["batch"] == "20261214-revisit" for x in pending["pending"]) == 11
    statin = lookup("warfarin", partner="rosuvastatin")
    assert "22149769" in statin["research"] and statin["uncertainty"] == "unresolved"
    other = lookup("simvastatin", partner="voriconazole")
    assert "26502771" not in other["research"]
    assert other["open_questions"][0]["scope"] == "endpoint"


@pytest.mark.asyncio
async def test_review_does_not_replace_the_label_or_pmids():
    import os

    from pharmacy_mcp.domain.models.ddi_regulatory import RegulatoryEvidence

    replay = runpy.run_path(str(SCRIPT.with_name("ddi_regulatory_replay.py")))["replay"]
    directory = os.environ.get("PHARMACY_VERIFY_REVIEW_DIR")
    await replay(Path(directory) if directory else None)
    page = lookup("digoxin", partner="conivaptan", limit=1)
    second = lookup(
        "digoxin", partner="conivaptan", limit=1, cursor=page["next_cursor"]
    )
    assert second["regulatory_reviews"] == page["regulatory_reviews"]
    first, steady = page["regulatory_reviews"][0]["trials"]
    assert first["contrasts"][0]["scale"] == "ratio"
    peak, auc, trough = steady["contrasts"][0]["measurements"]
    assert auc["concordant_auc_claim"] == "649f9be5e18c0e16" and auc["estimate"] == 143
    assert not peak["concordant_auc_claim"] and not trough["concordant_auc_claim"]
    assert not page["research"] and page["claims"][0]["research_status"] == "not_linked"
    assert not lookup("ranolazine", partner="simvastatin")["regulatory_reviews"]
    assert not lookup("simvastatin", partner="voriconazole")["regulatory_reviews"]
    assert not load_graph("20261214-revisit").regulatory
    graph = load_graph("20261214-revisit", with_layers=True)
    obj = RegulatoryEvidence.model_validate_json(read_batch("ddi_regulatory.json"))
    with pytest.raises(ValueError, match="snapshot"):
        obj.bind("0" * 64, graph.reports["claims"])
    obj.reviews[0].trials[1].contrasts[0].measurements[
        1
    ].concordant_auc_claim = "03fd4cb3ad6e5b69"
    with pytest.raises(ValueError, match="AUC"):
        obj.bind(graph.snapshot, graph.reports["claims"])
    raw = json.loads(read_batch("ddi_regulatory.json"))
    raw["reviews"][1]["trials"][0]["contrasts"][0]["measurements"][0]["ci90"] = [2, 1]
    with pytest.raises(ValueError, match="interval"):
        RegulatoryEvidence.model_validate(raw)


def test_regulatory_increment_preserves_estimands_and_conflicts():
    from hashlib import sha256

    from pharmacy_mcp.domain.models.ddi_regulatory import (
        RegulatoryAddition,
        RegulatoryEvidence,
    )

    g = load_graph("20261214-revisit", with_layers=True)
    raw = read_batch("ddi_regulatory.json")
    digest = sha256(raw).hexdigest()
    before = RegulatoryEvidence.model_validate_json(raw).bind(
        g.snapshot, g.reports["claims"]
    )
    addition = RegulatoryAddition.model_validate_json(
        read_batch("ddi_regulatory_20261214.json")
    )
    assert len(before) == 3 and len(g.regulatory) == 4
    assert sum(len(r["trials"]) for r in g.regulatory.values()) == 6
    assert ("digoxin", "rabeprazole") not in before
    ran = lookup("digoxin", partner="ranolazine")["regulatory_reviews"][0]
    old, new = ran["trials"]
    assert old == before[("digoxin", "ranolazine")]["trials"][0]
    assert new["trial_id"] == "CVT 3011"
    first, last = new["contrasts"]
    assert first["scale"] == last["scale"] == "percent_of_reference"
    assert [m["estimate"] for m in last["measurements"]] == [145.5, 159.5]
    page = lookup("digoxin", partner="rabeprazole", limit=1)
    report = page["regulatory_reviews"][0]
    assert page["uncertainty"] == "unresolved" and not page["research"]
    assert report["dose_conflict"]["status"] == "unresolved"
    assert page["open_questions"][0]["regulatory_update"]["stop"] == "do_not_infer_dose"
    trial = report["trials"][0]
    arm = trial["contrasts"][0]
    assert arm["scale"] == "increase_percent" and arm["n"] == 9
    assert trial["period_results"]["placebo_n"] == 7
    assert trial["period_results"]["rows"][0]["placebo"]["change"] == [-1.3, 2.1]
    assert arm["measurements"][0]["concordant_auc_claim"] == "9d7a607d5654cdf9"
    assert arm["measurements"][1]["concordant_auc_claim"] is None
    assert lookup("rabeprazole", partner="digoxin", limit=1)["regulatory_reviews"] == [
        report
    ]
    with pytest.raises(ValueError, match="baseline"):
        addition.extend(before, "0" * 64, g.snapshot, g.reports["claims"])
    with pytest.raises(ValueError, match="coverage"):
        addition.extend(g.regulatory, digest, g.snapshot, g.reports["claims"])
    for path, key, value in [
        (["dose_conflict"], "label_value", "0.25"),
        (["dose_conflict", "dailymed"], "url", "https://example.org"),
        (["period_results", "rows", 0], "unit", "ng/mL"),
        (["evidence", "reviews", 1], "url", ran["url"]),
        (
            ["evidence", "reviews", 1, "trials", 0, "contrasts", 0],
            "scale",
            "percent_of_reference",
        ),
        (
            ["evidence", "reviews", 1, "trials", 0, "contrasts", 0, "measurements", 1],
            "concordant_auc_claim",
            "01273c3c513259ca",
        ),
    ]:
        data = addition.model_dump(mode="json")
        node = data
        for part in path:
            node = node[part]
        node[key] = value
        with pytest.raises(ValueError):
            RegulatoryAddition.model_validate(data).extend(
                before, digest, g.snapshot, g.reports["claims"]
            )
    report_file = (
        SCRIPT.parents[1] / "docs/architecture/audits/ddi-20261214-human-pk.json"
    )
    ops = runpy.run_path(str(SCRIPT.with_name("ddi_regulatory_replay.py")))
    assert json.loads(json.dumps(ops["coverage"](g))) == json.loads(
        report_file.read_bytes()
    )


def test_pk_table_capture_and_open_cohort():
    import os

    from pharmacy_mcp.domain.models.ddi_pk import PKTables

    ops = runpy.run_path(str(SCRIPT.with_name("ddi_pk_tables.py")))
    raw = read_batch("ddi_pk_tables.json")
    graph = load_graph("20261214-revisit", with_layers=True)
    if root := os.environ.get("PHARMACY_VERIFY_PK_DIR"):
        assert ops["encode"](ops["rebuild"](Path(root))) == raw
    report = ops["coverage"](graph)
    assert (
        ops["encode"](report)
        == (
            SCRIPT.parents[1] / "docs/architecture/audits/ddi-20261214-pk-tables.json"
        ).read_bytes()
    )
    assert (
        report["signals_open"],
        report["signals_with_table_after"],
        report["endpoint_rows"],
    ) == (6, 2, 76)
    with pytest.raises(ValueError, match="baseline"):
        PKTables(raw, "0" * 64, graph.reports)
    with pytest.raises(ValueError, match="Changed"):
        PKTables(raw.replace(b'"n": 3,', b'"n": 12,'), graph.snapshot, graph.reports)
    assert lookup("digoxin", partner="erythromycin")["pk_tables"] is None
    assert load_graph("20261214-revisit").pk_tables is None


def test_pk_tables_do_not_spread_across_pmid_or_comparison():
    first = lookup("34273071", system="pmid", limit=1)
    (row,) = first["pk_tables"]["rows"]
    assert {row["target"], row["coexposure"]} == set(first["claims"][0]["pair"])
    assert len(lookup("34273071", system="pmid", limit=50)["pk_tables"]["rows"]) == 18
    assert set(first["pk_tables"]["sources"]) == {row["publisher_table"]}
    for i in range(6):
        comparison = lookup(
            "edoxaban", system="compare", partner="apixaban", axis="study", limit=6
        )
        c = comparison["comparisons"][i]
        rows = [
            r
            for r in comparison["pk_tables"]["rows"]
            if r["coexposure"] == c["coexposure"]
        ]
        assert {r["target"] for r in rows} == {"edoxaban", "apixaban"}
    page = lookup("apixaban", partner="voriconazole")
    auc, peak, *_ = page["pk_tables"]["rows"][0]["endpoints"]
    assert auc["significant_vs_baseline"] and not peak["significant_vs_baseline"]
    assert "aws.pdf" not in page["pk_tables"]["sources"]
    assert lookup("edoxaban", partner="isavuconazole")["uncertainty"] != "unresolved"


@pytest.mark.asyncio
async def test_pk_disputed_text_is_not_an_estimate():
    h = PharmacyHarness()
    answer = await h.query(
        "itraconazole", sources=["ddi-evidence"], context={"partner": "edoxaban"}
    )
    page = answer.data["provider_results"]["ddi-evidence"]
    assert answer.status == "partial" and page["uncertainty"] == "unresolved"
    (row,) = page["pk_tables"]["rows"]
    assert row["locator"] == "Table 2" and row["publisher_table"] == "Tab3.html"
    assert row["discrepancy"]["disputed_text_only"] == {
        "auc_inf_fold": 1.52,
        "cmax_fold": 1.59,
    }
    assert not page["claims"][0]["studies"][0]["measurements"]
    auc, peak, *_ = row["endpoints"]
    assert (auc["control"]["geometric_mean"], auc["exposed"]["geometric_mean"]) == (
        51.7,
        96.0,
    )
    assert peak["exposed"]["ci95"] == [235, 315]
    assert any(s.uri.endswith("/tables/3") for s in answer.sources)
    assert any("禁採" in w for w in answer.warnings)
    row["endpoints"].clear()
    assert lookup("edoxaban", partner="itraconazole")["pk_tables"]["rows"][0][
        "endpoints"
    ]


def test_inr_exposures_do_not_erase_the_frozen_supplements_or_imply_product_effect():
    from pharmacy_mcp.application.tw_profile import _study_scope

    old = load_graph("20261214-revisit", with_layers=True)
    new = load_graph()
    assert old.snapshot != new.snapshot
    assert old.pk_tables.rows == new.pk_tables.rows
    from copy import deepcopy

    expected = deepcopy(old.regulatory)
    aciphex = expected[("digoxin", "rabeprazole")]
    history = json.loads(read_batch("ddi_aciphex.json"))
    aciphex["dose_conflict"]["history"] = history
    aciphex["next_step"] = history["next_step"]
    assert expected == new.regulatory
    assert (
        old.lookup("acetaminophen", DDIFilters(partner="warfarin"), 10)["resolution"]
        == "unknown"
    )
    with pytest.raises(ValueError, match="reviewed DDI prefix"):
        load_graph("20261213-update", with_layers=True)
    page = lookup("warfarin", partner="acetaminophen")
    assert page["resolution"] == "reported" and not page["pk_tables"]
    assert set(page["research"]) == {"21191575", "15752384", "17145598", "17461702"}
    studies = {s["pmid"]: s for s in page["claims"][0]["studies"]}
    assert studies["17461702"]["exposure"]["planned_days"] == 28
    assert studies["15752384"]["measurements"]["mean_max_inr_change"] == 1.04
    assert studies["17145598"]["measurements"]["mean_peak_inr"] == 3.45
    assert studies["21191575"]["exposure"]["daily_mg"] == [2000, 3000]
    product = {
        "components": [
            {"ingredient": "acetaminophen", "raw": {"成分代碼": "2808000100"}}
        ],
        "package_review": {
            "basis": "six_tablets_per_day",
            "mg_by_code": {"2808000100": "900"},
        },
    }
    scope = _study_scope(product, "acetaminophen", page)
    assert (
        scope["same_daily_amount"] is False
        and scope["product_effect"] == "not_established"
    )
    product["package_review"]["mg_by_code"]["2808000100"] = "2000"
    assert (
        _study_scope(product, "acetaminophen", page)["product_effect"]
        == "not_established"
    )
    product["package_review"]["basis"] = "tablet"
    assert _study_scope(product, "acetaminophen", page)["label_daily_mg"] is None
    assert _study_scope(product, "warfarin", page) is None
    assert (
        _study_scope(product, "acetaminophen", lookup("warfarin", partner="caffeine"))
        is None
    )
    payload = json.loads(read_batch("ddi_batches/20261214-warfarin-inr.json"))
    finding = payload["decisions"][0]["findings"][0]
    finding["exposure"]["substance"] = "other"
    with pytest.raises(ValueError, match="Exposure"):
        EvidenceBatch.model_validate(payload)


def test_inr_study_capture_requires_complete_abstract():
    from hashlib import sha256

    ops = runpy.run_path(str(SCRIPT.with_name("ddi_inr_replay.py")))
    papers = {
        pmid: {
            "year": "2005",
            "title": pmid,
            "abstract_sha256": sha256(b"full").hexdigest(),
        }
        for pmid in ops["PMIDS"]
    }
    search = {
        "tool": "unified_search",
        "search_status": {"state": "completed", "failed_sources": []},
        "articles": [
            {"pmid": p, "title": p, "retrieval": {"tier": "exact"}} for p in papers
        ],
    }
    details = {
        "tool": "fetch_article_details",
        "articles": [
            {
                "pmid": p,
                "title": p,
                "year": 2005,
                "doi": "",
                "abstract": "full",
                "publication_types": ["Randomized Controlled Trial"],
            }
            for p in papers
        ],
    }
    ops["verify_capture"](search, details, papers)
    details["articles"][0]["abstract"] = "snippet"
    with pytest.raises(ValueError, match="Changed study"):
        ops["verify_capture"](search, details, papers)


def test_doi_index_retains_pair_context_and_scopes_publication():
    import os

    doi = "10.18773/austprescr.2012.040"
    result = lookup(doi.upper(), system="doi")
    (signal,) = result["case_reports"]
    assert result["doi_match"] == {"doi": doi, "case_dois": [doi], "pmids": []}
    assert not result["research"] and not result["claims"][0].get("studies")
    assert result["claims"][0]["research_status"] == "case_report_only"
    assert signal["exposure_ratio"] is signal["incidence"] is signal["pmid"] is None
    assert (
        signal["causality"] == "suspected"
        and signal["mechanism_status"] == "proposed_only"
    )
    pair = lookup("simvastatin", partner="voriconazole", limit=1)
    page = lookup(
        "simvastatin", partner="voriconazole", limit=1, cursor=pair["next_cursor"]
    )
    assert page["case_reports"] == pair["case_reports"] == [signal]
    assert (
        page["open_questions"][0]["case_updates"][0]["remaining"] == signal["remaining"]
    )
    assert not lookup("simvastatin", partner="itraconazole")["case_reports"]
    assert not lookup("voriconazole", system="compare")["case_reports"]
    assert lookup(doi + "0", system="doi")["resolution"] == "unknown"
    for invalid in ("10.1/abc", "https://doi.org/" + doi, doi + " other"):
        with pytest.raises(ValueError):
            lookup(invalid, system="doi")
    with pytest.raises(ValueError):
        lookup(doi, system="doi", role="inhibitor")
    study = lookup("10.1007/s00228-010-0975-2", system="doi")
    assert len(study["research"]) == 4 and study["doi_match"]["pmids"] == ["21191575"]
    assert not study["case_reports"]
    assert not load_graph("20261214-warfarin-trials").cases
    if directory := os.environ.get("PHARMACY_VERIFY_CASE_DIR"):
        ops = runpy.run_path(str(SCRIPT.with_name("ddi_case_replay.py")))
        ops["verify_capture"](Path(directory), signal)


def test_published_signal_rejects_duplicate_or_unsupported_evidence():
    from pharmacy_mcp.domain.models.ddi_case import CaseReports

    graph = load_graph("20261214-warfarin-trials")
    raw = read_batch("ddi_case_reports.json")
    batch = CaseReports.model_validate_json(raw)
    with pytest.raises(ValueError):
        batch.bind("0" * 64, graph.reports)
    for field, value in [
        ("pair", ["voriconazole", "atorvastatin"]),
        ("n", True),
        ("incidence", 1),
        ("exposure_ratio", 2),
        ("causality", "established"),
        ("pmid", "26502771"),
        ("mechanism_status", "confirmed"),
        ("claim_id", "other"),
    ]:
        payload = json.loads(raw)
        payload["reports"][0][field] = value
        with pytest.raises(ValueError):
            CaseReports.model_validate(payload).bind(graph.snapshot, graph.reports)
    batch.reports.append(batch.reports[0])
    with pytest.raises(ValueError):
        batch.bind(graph.snapshot, graph.reports)


def test_caffeine_probe_arms_compare_within_protocol_only():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.ddi import DDIGraph
    from pharmacy_mcp.infrastructure.providers.ddi import kinetic_warnings

    old = load_graph("20261214-warfarin-trials")
    assert (
        old.lookup("caffeine", DDIFilters(partner="ciprofloxacin"), 10)["resolution"]
        == "mechanism_only"
    )
    data = lookup("caffeine", partner="ciprofloxacin")
    assert data["resolution"] == "reported"
    assert data["research"].keys() == {"2729942", "1319876", "12908854", "3480885"}
    assert data["claims"] == lookup("ciprofloxacin", partner="caffeine")["claims"]
    assert data["paths"][0]["modulator"]["pathway"] == "CYP1A2"
    studies = {s["pmid"]: s for s in data["claims"][0]["studies"]}
    assert studies["2729942"]["measurements"]["auc_with_ug_h_mL"] == 25.9
    assert studies["12908854"]["kinetic_arm"]["observation"] == "stratified"
    assert lookup("10.1093/jac/20.5.729", system="doi")["counts"]["claims"] == 3
    context = {"system": "compare", "axis": "study"}
    for partner, pid, endpoint in [
        ("ofloxacin", "3480885", "caffeine total body clearance"),
        ("enoxacin", "3480885", "caffeine total body clearance"),
        ("temafloxacin", "1319876", "caffeine AUC"),
    ]:
        comparison = lookup("ciprofloxacin", partner=partner, **context)
        assert comparison["resolution"] == "comparison_only"
        (row,) = comparison["comparisons"]
        assert row["pmid"] == pid and row["endpoint"] == endpoint
        assert row["coexposure"] == row["measured_substance"] == "caffeine"
        assert row["therapeutic_equivalence"] == "not_assessed"
        assert set(comparison["research"]) == {pid}
        observed = row["candidate"]["finding"]
        if partner == "enoxacin":
            assert observed["measurements"]["clearance_decrease_percent"] == 78
        else:
            assert (
                observed["direction"] == "undetermined" and not observed["measurements"]
            )
            assert any("未觀察到明顯改變" in w for w in kinetic_warnings(comparison))
    assert not lookup("ofloxacin", partner="temafloxacin", **context)["comparisons"]
    assert not lookup("caffeine", partner="ciprofloxacin", **context)["comparisons"]
    payload = json.loads(read_batch("ddi_batches/20261214-xanthine-arms.json"))
    payload["decisions"][0]["pair"].reverse()
    with pytest.raises(ValueError, match="kinetic arm"):
        EvidenceBatch.model_validate(payload)
    traces = deepcopy(load_graph().reports["traces"])
    arm = traces["caffeine", "ofloxacin"]["findings"][0]["kinetic_arm"]
    arm["participants"] = 11
    with pytest.raises(ValueError, match="Inconsistent crossover"):
        DDIGraph.index_crossovers({"traces": traces})
    del traces["caffeine", "ofloxacin"]
    with pytest.raises(ValueError, match="Missing reciprocal"):
        DDIGraph.index_crossovers({"traces": traces})


def test_caffeine_append_preserves_prior_questions_and_fixed_denominator():
    cli = runpy.run_path(str(SCRIPT))
    before = cli["audit"]("20261214-warfarin-trials")
    after = cli["audit"]("20261214-xanthine-trials")
    delta = cli["diff"](before, after)
    assert delta["fixed_pairs"] == 113
    assert delta["linked_before"] == delta["linked_after_on_baseline"] == 106
    assert (after["pairs"], after["linked_pairs"], after["papers"]) == (117, 110, 106)
    assert len(delta["added_pairs"]) == 4 and len(delta["added_pmids"]) == 4
    assert len(delta["open"]) == 14 and len(delta["unlinked"]) == 7
    assert (
        cli["review_queue"]("20261214-warfarin-trials")["pending"]
        == cli["review_queue"]("20261214-xanthine-trials")["pending"]
    )


def test_class_warning_cannot_supply_another_drugs_measurements():
    for a, b, kind in [
        ("simvastatin", "boceprevir", "historical_contraindication"),
        ("apixaban", "st. john's wort", "class_warning"),
    ]:
        page = lookup(a, partner=b)
        (row,) = page["endpoint_scope"]["rows"]
        assert row["basis"] == kind and "pmid" not in row
        assert (
            not page["research"]
            and page["claims"][0]["research_status"] == "not_linked"
        )
        assert page["open_questions"][0]["scope_update"]["stop"] == row["stop"]
        assert "article" not in page["endpoint_scope"]["sources"]
        assert not load_graph("20261214-xanthine-trials").lookup(
            a, DDIFilters(partner=b), 10
        )["endpoint_scope"]
    assert not lookup("apixaban", partner="phenytoin")["endpoint_scope"]
    (row,) = lookup("apixaban", partner="rifampin")["endpoint_scope"]["rows"]
    assert row["label_approximate_decrease_percent"]["mean_auc"] == 54


def test_table_denominators_follow_endpoint_and_page():
    first = lookup("23529734", limit=1, system="pmid")
    second = lookup("23529734", limit=1, system="pmid", cursor=first["next_cursor"])
    seen = set()
    for page in (first, second):
        (row,) = page["endpoint_scope"]["rows"]
        assert page["claims"][0]["pair"] == row["pair"]
        seen.add(row["table"])
        if row["table"] == 5:
            assert [row[k]["n_alone"] for k in ("auc_inf", "cmax")] == [6, 10]
            assert [row[k]["n_with"] for k in ("auc_inf", "cmax")] == [7, 9]
        else:
            assert row["auc_inf"]["gmr"] == 2.32 and row["cmax"]["gmr"] == 2.66
    assert seen == {2, 5}
    from pharmacy_mcp.domain.models.ddi_scope import EndpointScope

    raw = read_batch("ddi_scope.json")
    with pytest.raises(ValueError, match="Changed endpoint"):
        EndpointScope(raw + b" ", [])
    with pytest.raises(ValueError, match="Endpoint claim"):
        EndpointScope(
            raw, [{"id": "8af56e912f029434", "pair": ["boceprevir", "pravastatin"]}]
        )


def test_follow_up_preserves_frozen_questions_and_adds_only_matched_evidence(tmp_path):
    from hashlib import sha256

    cli = runpy.run_path(str(SCRIPT))
    path = SCRIPT.parents[1] / "docs/architecture/audits/ddi-20270102-u84b-queue.json"
    result = cli["follow_up"](path)
    prior = json.loads(path.read_bytes())
    assert result["pairs"] == 1505 and result["counts"] == {
        "endpoint": 11,
        "signal": 114,
    }
    assert result["queue_sha256"] == sha256(path.read_bytes()).hexdigest()
    assert result["actions_by_source"] == {
        "regulatory_review": 4,
        "case_report": 1,
        "endpoint_scope": 2,
        "pk_table": 2,
        "search_history": 116,
    }
    for row, old in zip(result["pending"], prior["pending"], strict=True):
        assert all(
            row[k] == old[k] for k in ("pair", "scope", "signals", "linked_pmids")
        )
        if old["scope"] == "signal":
            assert row["uncertainty"] == "unresolved"
    actions = {tuple(row["pair"]): row["actions"][0] for row in result["pending"]}
    assert ("nystatin", "warfarin") in actions
    assert "濃度矩陣" in actions["chlorambucil", "cladribine"]["next_step"]
    assert (
        "年齡描述相反" in actions["radioiodine i-131", "thyrotropin alfa"]["remaining"]
    )
    assert ("cisatracurium", "dexamethasone") in actions
    assert actions["conivaptan", "digoxin"]["nda"] == "NDA021697"
    assert "048" in actions["conivaptan", "digoxin"]["next_step"]
    assert "禁採" in actions["edoxaban", "itraconazole"]["stop"]
    assert "分母" in actions["simvastatin", "voriconazole"]["remaining"]
    stale = tmp_path / "stale.json"
    prior["pending"][1] = prior["pending"][0]
    stale.write_text(json.dumps(prior))
    with pytest.raises(ValueError, match="review queue"):
        cli["follow_up"](stale)


def test_follow_up_refuses_a_one_sided_loss_of_a_stop():
    cli = runpy.run_path(str(SCRIPT))
    graph = load_graph()
    item = next(x for x in cli["review_queue"]()["pending"] if "edoxaban" in x["pair"])

    class Asymmetric:
        snapshot = graph.snapshot

        def lookup(self, name, filters, limit):
            page = graph.lookup(name, filters, limit)
            if name == "edoxaban":
                page["pk_tables"]["rows"][0]["stop"] = ""
            return page

    with pytest.raises(ValueError, match="asymmetric"):
        cli["_follow_up_row"](Asymmetric(), item)


def test_ablation_bleeding_definitions_and_ufh_assays_stay_separate():
    cli = runpy.run_path(str(SCRIPT))
    before = cli["audit"]("20261214-xanthine-trials")
    after = cli["audit"]("20261214-z01-ablation")
    saved = SCRIPT.parents[1] / "docs/architecture/audits/ddi-20261214-ablation.json"
    delta = cli["diff"](before, after)
    assert json.loads(json.dumps(delta)) == json.loads(saved.read_bytes())
    assert (before["papers"], after["papers"]) == (106, 109)
    assert delta["fixed_pairs"] == 117 and delta["added_pairs"] == []
    assert delta["linked_before"] == delta["linked_after_on_baseline"] == 110
    assert len(delta["unlinked"]) == 7 and len(delta["open"]) == 14
    pair = load_graph("20261214-z01-ablation").lookup(
        "heparin", DDIFilters(partner="apixaban"), 10
    )
    assert set(pair["research"]) == {"38803134", "29579168", "31104262", "28735423"}
    assert pair["research"]["29579168"]["checked"] == "fulltext_section"
    assert lookup("10.1093/eurheartj/ehy176", system="doi")["doi_match"]["pmids"] == [
        "29579168"
    ]
    (claim,) = pair["claims"]
    assert claim["direction"] == "increased"
    assert pair["open_questions"][0]["scope"] == "endpoint"
    studies = {s["pmid"]: s for s in claim["studies"]}
    trial = studies["29579168"]
    assert trial["locator"].startswith("Table 3")
    assert trial["design"] == "randomized_trial" and trial["direction"] == "reported"
    assert trial["measurements"] == {
        "apixaban_n": 318,
        "vka_n": 315,
        "apixaban_barc_2_5": 20,
        "vka_barc_2_5": 25,
        "apixaban_isth_major": 10,
        "vka_isth_major": 14,
    }
    assert studies["31104262"]["measurements"] == {
        "apixaban_n": 157,
        "warfarin_n": 102,
        "apixaban_major_bleeds": 1,
        "warfarin_major_bleeds": 2,
    }
    pd = studies["28735423"]
    assert pd["relation"] == "different_endpoint" and pd["direction"] == "mixed"
    assert pd["measurements"] == {"apixaban_n": 17, "rivaroxaban_n": 73}


def test_ablation_table_stops_on_source_or_denominator_drift():
    replay = runpy.run_path(str(SCRIPT.with_name("ddi_ablation_replay.py")))
    with pytest.raises(ValueError, match="Changed source"):
        replay["verify"](b"<article/>")
    # Synthetic table, with composite numerators distinct from each bleeding row.
    rows = [
        ["", "All patients", "Apixaban", "VKA"],
        [
            "Patients with primary endpoint: composite of all-cause death, stroke or major bleeding",
            "4/20 (20%)",
            "3/10 (30%)",
            "1/10 (10%)",
        ],
        ["Major bleeding (BARC 2–5)", "3 (15%)", "2 (20%)", "1 (10%)"],
        ["ISTH major bleeding", "1 (5%)", "1 (10%)", "0 (0%)"],
    ]
    extract = replay["counts"]
    assert extract(rows) == {
        "apixaban_n": 10,
        "vka_n": 10,
        "apixaban_barc_2_5": 2,
        "vka_barc_2_5": 1,
        "apixaban_isth_major": 1,
        "vka_isth_major": 0,
    }
    for invalid in (
        rows[:-1],
        [*rows, rows[-1]],
        [rows[0][::-1], *rows[1:]],
        [*rows[:-1], [rows[-1][0], "2 (10%)", *rows[-1][2:]]],
    ):
        with pytest.raises(ValueError):
            extract(invalid)


def test_label_chronology_is_bound_to_the_us_review_and_never_resolves_dose(
    monkeypatch,
):
    from collections import Counter

    from pharmacy_mcp.infrastructure.providers import ddi

    page = lookup("digoxin", partner="rabeprazole")
    (review,) = page["regulatory_reviews"]
    conflict = review["dose_conflict"]
    history = conflict["history"]
    assert history["same_trial"] is None and conflict["stop"] == "do_not_infer_dose"
    assert len(history["without_label"]) == 13 and history["nda"] == review["nda"]
    rows = history["labels"]
    assert Counter(r["statement"] for r in rows) == {
        "pk_only": 11,
        "pk_only_scan": 1,
        "patient_info": 1,
        "label_value": 7,
    }
    assert [r["approved"] for r in rows] == sorted(r["approved"] for r in rows)
    assert [(r["submission"], r["page"], r["statement"]) for r in rows[12:14]] == [
        ("SUPPL-35", 5, "pk_only"),
        ("SUPPL-33", 19, "label_value"),
    ]
    assert rows[-1]["approved"] == "2023-07-18"
    letters = [r["approval_letter"] for r in rows if "approval_letter" in r]
    assert [r["effective_on"] for r in letters] == ["2014-12-19", "2016-04-04"]
    assert all(r["digoxin_dose_explained"] is False for r in letters)
    assert len({r["sha256"] for r in rows}) == 20
    previous = load_graph("20261214-revisit", with_layers=True)
    prior = previous.regulatory[("digoxin", "rabeprazole")]
    assert prior["trials"] == review["trials"]
    assert prior["dose_conflict"] == {
        k: v for k, v in conflict.items() if k != "history"
    }
    assert previous.regulatory_sha256 != page["regulatory_sha256"]
    monkeypatch.setattr(
        ddi,
        "read_batch",
        lambda name: read_batch(name) + (b" " if name == "ddi_aciphex.json" else b""),
    )
    with pytest.raises(ValueError, match="Changed US label history"):
        ddi.load_graph.__wrapped__()


def test_label_replay_rejects_reversed_endpoints_changed_sources_and_repeated_text(
    tmp_path,
):
    ops = runpy.run_path(str(SCRIPT.with_name("ddi_label_history.py")))
    text = "AUC and Cmax for digoxin of 19% and 29%, respectively."
    assert ops["classify"](["", text]) == (2, "pk_only")
    for pages in (
        [text, text],
        [text + " " + text],
        [text.replace("19% and 29%", "29% and 19%")],
        [text.replace("digoxin", "another")],
    ):
        with pytest.raises(ValueError, match="PK statement"):
            ops["classify"](pages)
    for tag in ("first", "again"):
        (tmp_path / tag).mkdir()
        (tmp_path / tag / "index.json").write_text(tag)
    with pytest.raises(ValueError, match="Changed source"):
        ops["paired"](tmp_path, "index.json")


def test_ufh_events_stay_with_their_exposure_window_and_denominator():
    cli = runpy.run_path(str(SCRIPT))
    before = cli["audit"]("20261214-z01-ablation")
    after = cli["audit"]("20261214-z02-ufh")
    delta = cli["diff"](before, after)
    path = SCRIPT.parents[1] / "docs/architecture/audits/ddi-20261214-ufh.json"
    assert json.loads(json.dumps(delta)) == json.loads(path.read_bytes())
    assert (before["papers"], after["papers"]) == (109, 111)
    assert delta["fixed_pairs"] == 117
    assert delta["linked_before"] == delta["linked_after_on_baseline"] == 110
    assert len(delta["open"]) == 14 and len(delta["unlinked"]) == 7
    for a, b in (("apixaban", "heparin"), ("heparin", "apixaban")):
        page = lookup(a, partner=b)
        assert page["open_questions"][0]["scope"] == "endpoint"
        assert not set(page["research"]) & {"29021846", "31624510", "34196416"}
        (claim,) = page["claims"]
        studies = {s["pmid"]: s for s in claim["studies"]}
        for pmid in delta["added_pmids"]:
            assert page["research"][pmid]["checked"] == "fulltext_section"
            assert studies[pmid]["direction"] == "reported"
            assert studies[pmid]["relation"] == "supporting_endpoint"
        assert studies["36983237"]["measurements"] == {
            "cohort_n": 40,
            "apixaban_n": 20,
            "apixaban_postprocedure_soft_palate_bleeds": 1,
        }
        assert studies["32528566"]["measurements"] == {
            "matched_uninterrupted_n": 136,
            "matched_uninterrupted_major_bleeds": 2,
            "matched_uninterrupted_apixaban_n": 41,
            "matched_uninterrupted_apixaban_major_bleeds": 1,
            "follow_up_days": 30,
        }


def test_ufh_raw_replay_rejects_source_drift_and_mixed_arms(tmp_path):
    replay = runpy.run_path(str(SCRIPT.with_name("ddi_ufh_replay.py")))
    (tmp_path / "PMC10054854.xml").write_bytes(b"<changed/>")
    with pytest.raises(ValueError, match="Changed source"):
        replay["verify"](tmp_path)
    rows = [
        ["Cohort (n = 8)"],
        ["Apixaban", "3 (37.5)"],
        ["Rivaroxaban", "4 (50)"],
        ["Dabigatran", "1 (12.5)"],
    ]
    assert replay["cohort_counts"](rows) == {"cohort_n": 8, "apixaban_n": 3}
    rows[1][1] = "8 (100)"
    with pytest.raises(ValueError, match="DOAC arms"):
        replay["cohort_counts"](rows)
    header = ["", "Before propensity score matching", "After propensity score matching"]
    arms = [
        "Group 1 (n = 10)",
        "Group 2 (n = 12)",
        "P value",
        "Group 1 (n = 8)",
        "Group 2 (n = 8)",
        "P value",
    ]
    patients = "After propensity score matching, 16 patients were selected for comparison (Group 1: n = 8 [rivaroxaban: n = 3, apixaban: n = 4, edoxaban: n = 1]"
    assert replay["matched_counts"]([header, arms], patients) == {
        "matched_uninterrupted_n": 8,
        "matched_uninterrupted_apixaban_n": 4,
    }
    arms[3] = arms[0]
    with pytest.raises(ValueError, match="matched arms"):
        replay["matched_counts"]([header, arms], patients)


def test_noscapine_probe_ratios_are_two_pairs_in_one_cohort():
    cli = runpy.run_path(str(SCRIPT))
    before = cli["audit"]("20261214-z02-ufh")
    after = cli["audit"]("20261214-z03-probes")
    delta = cli["diff"](before, after)
    saved = SCRIPT.parents[1] / "docs/architecture/audits/ddi-20261214-probes.json"
    assert json.loads(json.dumps(delta)) == json.loads(saved.read_bytes())
    assert (after["pairs"], after["linked_pairs"], after["papers"]) == (119, 112, 112)
    assert delta["fixed_pairs"] == 117 and delta["linked_after_on_baseline"] == 110
    assert delta["added_pmids"] == ["20668444"]
    assert len(delta["unlinked"]) == 7 and len(delta["open"]) == 14
    for partner, pathway, metric, value in (
        ("losartan", "CYP2C9", "urinary_losartan_to_E3174_ratio_fold", 4.9),
        (
            "omeprazole",
            "CYP2C19",
            "plasma_omeprazole_to_5_hydroxyomeprazole_ratio_fold",
            3.6,
        ),
    ):
        for a, b in [("noscapine", partner), (partner, "noscapine")]:
            page = lookup(a, partner=b)
            (claim,) = page["claims"]
            assert (
                claim["affected"] == partner and claim["coadministered"] == "noscapine"
            )
            assert claim["pathways"] == [pathway]
            (study,) = claim["studies"]
            assert study["pmid"] == "20668444"
            assert study["measurements"] == {"participants": 12, metric: value}


@pytest.mark.asyncio
async def test_registry_signal_separates_publication_from_quantitative_pair():
    pair = lookup("warfarin", partner="noscapine")
    signal, norway = pair["registry_signals"]
    assert norway["reports_by_year"] == {"2008": 1, "2009": 3}
    assert norway["reports"] == 4 and norway["reporting_ratio"] is None
    assert not norway["discrepancy"] and norway["reported_events"] is None
    assert lookup("19282895", system="pmid")["registry_signals"] == [norway]
    assert lookup(norway["doi"], system="doi")["registry_signals"] == [norway]
    assert (
        pair["resolution"] == "case_signal_only" and pair["uncertainty"] == "unresolved"
    )
    assert not pair["claims"] and not pair["research"] and not pair["case_reports"]
    assert not signal["incidence"] and not signal["exposure_ratio"]
    assert signal["reports"] == 8 and signal["follow_up_reported"] == 4
    assert signal["discrepancy"]["table"]["days"] == 5
    assert signal["discrepancy"]["narrative"]["days"] == 6
    assert lookup("17875192", system="pmid")["registry_signals"] == [signal]
    results = []
    seen = set()
    page = lookup("source_discrepancy", system="signal", limit=3)
    while True:
        results.extend(page["registry_signals"])
        cursor = page["next_cursor"]
        if not cursor:
            break
        assert cursor not in seen
        seen.add(cursor)
        page = lookup("source_discrepancy", system="signal", limit=3, cursor=cursor)
    assert seen and results == [signal]
    assert not lookup("noscapine", partner="losartan")["registry_signals"]
    assert not lookup("noscapine", role="inhibitor")["registry_signals"]
    old = load_graph("20261214-z03-probes").lookup(
        "warfarin", DDIFilters(partner="noscapine"), 10
    )
    assert old["resolution"] == "unknown" and not old["registry_signals"]
    reply = await PharmacyHarness().query(
        signal["doi"].upper(), sources=["ddi-evidence"], context={"system": "doi"}
    )
    result = reply.data["provider_results"]["ddi-evidence"]
    assert reply.status == "partial" and signal["stop"] in reply.warnings
    assert (
        result["doi_match"]["registry_pmids"] == ["17875192"]
        and not result["doi_match"]["pmids"]
    )
    assert any(
        s.uri == signal["html"]["url"] and s.version == signal["html"]["sha256"]
        for s in reply.sources
    )
    page = lookup("noscapine", limit=1)
    pages = []
    while True:
        pages.extend(page["registry_signals"])
        if not page["next_cursor"]:
            break
        page = lookup("noscapine", limit=1, cursor=page["next_cursor"])
    assert pages == [signal, norway]


def test_registry_rejects_false_precision_and_double_counting():
    from pharmacy_mcp.domain.models.ddi_case import RegistrySignal

    (signal,) = lookup("17875192", system="pmid")["registry_signals"]
    diff = signal["discrepancy"]
    for update in (
        {"reports": 9},
        {"follow_up_reported": 9},
        {"incidence": 1 / 8},
        {"exposure_ratio": 11.9},
        {"discrepancy": {**diff, "table": diff["narrative"]}},
        {"pmcid": "PMC123"},
    ):
        with pytest.raises(ValueError):
            RegistrySignal.model_validate({**signal, **update})


@pytest.mark.asyncio
async def test_oral_probe_keeps_table_separate_from_abstract_and_single_timepoint():
    from pharmacy_mcp.domain.models.ddi_batch import Finding

    cli = runpy.run_path(str(SCRIPT))
    baseline = cli["audit"]("20261214-z03-probes")
    current = cli["audit"]("20261214-z05-cocktail")
    delta = cli["diff"](baseline, current)
    path = SCRIPT.parents[1] / "docs/architecture/audits/ddi-20261214-kinetics.json"
    assert json.loads(json.dumps(delta)) == json.loads(path.read_bytes())
    assert (
        delta["fixed_pairs"] == 119
        and delta["linked_before"] == delta["linked_after_on_baseline"] == 112
    )
    assert (current["pairs"], current["linked_pairs"], current["papers"]) == (
        123,
        116,
        117,
    )
    assert len(delta["unlinked"]) == 7 and len(delta["open"]) == 15
    reply = await PharmacyHarness().query(
        "midazolam", sources=["ddi-evidence"], context={"partner": "chlorzoxazone"}
    )
    assert reply.status == "partial"
    page = reply.data["provider_results"]["ddi-evidence"]
    assert (
        page["uncertainty"] == "unresolved"
        and page["open_questions"][0]["scope"] == "signal"
    )
    paper = page["research"]["31222796"]
    assert paper["checked"] == "fulltext_section"
    assert any(
        s.uri == paper["url"] and s.version == paper["html_sha256"]
        for s in reply.sources
    )
    table, cocktail = page["claims"][0]["studies"]
    assert cocktail["pmid"] == "11736864" and "oral_auc_strata" not in cocktail
    low, high = table["oral_auc_strata"]
    assert low["auc_obs_gmr"] == 0.97 and low["ci90"] == [0.77, 1.21]
    assert high["auc_obs_gmr"] == 2.5 and high["abstract_auc_fold"] == 2
    assert low["n"] == high["n"] == table["kinetic_arm"]["participants"] == 12
    for rows in (
        [low, low],
        [high, low],
        [low, {**high, "n": 13}],
        [low, {**high, "ci90": [0.77, 1.21]}],
    ):
        with pytest.raises(ValueError):
            Finding.model_validate({**table, "oral_auc_strata": rows})
    with pytest.raises(ValueError, match="Wrong midazolam"):
        cli["midazolam_table"](b"Table 4. N = 12 12")
    (claim,) = lookup("chlorzoxazone", partner="aspirin")["claims"]
    assert claim["direction"] == "undetermined"
    assert claim["studies"][0]["measurements"]["oral_clearance_p"] == 0.24
    (claim,) = lookup("chlorzoxazone", partner="disulfiram")["claims"]
    assert claim["studies"][0]["measurements"]["clearance_percent_of_control"] == 15
    (claim,) = lookup("thiamine", partner="trimethoprim")["claims"]
    assert claim["studies"][0]["measurements"] == {"auc_p": 0.031}


@pytest.mark.asyncio
async def test_tramadol_metabolite_does_not_determine_pain_response():
    cli = runpy.run_path(str(SCRIPT))
    old = cli["audit"]("20261214-z05-cocktail")
    new = cli["audit"]("20261214-z06-tramadol")
    delta = cli["diff"](old, new)
    audit = SCRIPT.parents[1] / "docs/architecture/audits/ddi-20261214-tramadol.json"
    assert json.loads(json.dumps(delta)) == json.loads(audit.read_bytes())
    assert delta["fixed_pairs"] == 123
    assert delta["linked_before"] == delta["linked_after_on_baseline"] == 116
    assert (new["pairs"], new["linked_pairs"], new["papers"]) == (125, 118, 119)
    assert len(delta["unlinked"]) == 7 and len(delta["open"]) == 15
    harness = PharmacyHarness()
    for partner, pmid in (("paroxetine", "15903129"), ("escitalopram", "19710642")):
        reply = await harness.query(
            "tramadol", sources=["ddi-evidence"], context={"partner": partner}
        )
        result = reply.data["provider_results"]["ddi-evidence"]
        assert set(result["research"]) == {pmid}
        (claim,) = result["claims"]
        assert claim["affected"] == "tramadol" and claim["coadministered"] == partner
        (study,) = claim["studies"]
        assert study["design"] == "human_pk_pd" and study["direction"] == "mixed"
        values = study["measurements"]
        if pmid == "15903129":
            assert values["plus_tramadol_auc_change_percent"] == 37
            assert values["plus_M1_auc_change_percent"] == -67
            assert values["cold_pressor_pain_p"] == 0.036
        else:
            assert values["plus_M1_auc_inf_p"] == 0.0027
            assert values["cold_pressor_auec_1_12h_p"] == 0.71


@pytest.mark.asyncio
async def test_formulation_experiments_cannot_share_exposure_estimates():
    from pharmacy_mcp.domain.models.ddi_batch import Finding

    cli = runpy.run_path(str(SCRIPT))
    old = cli["audit"]("20261214-z06-tramadol")
    new = cli["audit"]("20261214-z07-formulation")
    delta = cli["diff"](old, new)
    audit = SCRIPT.parents[1] / "docs/architecture/audits/ddi-20261214-formulation.json"
    assert json.loads(json.dumps(delta)) == json.loads(audit.read_bytes())
    assert (delta["fixed_pairs"], delta["linked_after_on_baseline"]) == (125, 118)
    assert (new["pairs"], new["linked_pairs"], new["papers"]) == (127, 120, 121)
    assert len(delta["unlinked"]) == 7 and len(delta["open"]) == 15
    h = PharmacyHarness()
    answer = await h.query(
        "glyburide",
        sources=["ddi-evidence"],
        context={"partner": "magnesium hydroxide"},
    )
    assert any("非微粒化" in w for w in answer.warnings)
    finding = answer.data["provider_results"]["ddi-evidence"]["claims"][0]["studies"][0]
    first, second = finding["formulation_arms"]
    assert first["participants"] == 7 and first.get("total_auc_fold") is None
    assert (
        second["participants"] == 6
        and second["auc_0_3h_fold"] == 5
        and second["total_auc_fold"] == 3
    )
    raw = json.loads(read_batch("ddi_batches/20261214-z07-formulation.json"))[
        "decisions"
    ][0]["findings"][0]
    micro, standard = raw["formulation_arms"]
    for arms in (
        [standard, micro],
        [dict(micro, total_auc_fold=3), standard],
        [micro, dict(standard, participants=13)],
        None,
    ):
        with pytest.raises(ValueError):
            Finding.model_validate({**raw, "formulation_arms": arms})
    renal = await h.query(
        "probenecid", sources=["ddi-evidence"], context={"partner": "dyphylline"}
    )
    study = renal.data["provider_results"]["ddi-evidence"]["claims"][0]["studies"][0]
    assert (
        study["kinetic_arm"]["participants"] == 12
        and study["measurements"]["total_clearance_exposed_ml_kg_h"] == 95
    )


@pytest.mark.asyncio
async def test_joint_response_is_not_a_victim_drug_or_interaction_coefficient():
    cli = runpy.run_path(str(SCRIPT))
    before = cli["audit"]("20261214-z07-formulation")
    after = cli["audit"]("20261214-z08-psychomotor")
    delta = cli["diff"](before, after)
    assert json.loads(json.dumps(delta)) == json.loads(
        (
            SCRIPT.parents[1] / "docs/architecture/audits/ddi-20261214-psychomotor.json"
        ).read_bytes()
    )
    assert (delta["fixed_pairs"], delta["linked_after_on_baseline"]) == (127, 120)
    assert (after["pairs"], after["linked_pairs"], after["papers"]) == (128, 121, 122)
    assert len(delta["unlinked"]) == 7 and len(delta["open"]) == 15
    response = await PharmacyHarness().query(
        "oxycodone", sources=["ddi-evidence"], context={"partner": "carisoprodol"}
    )
    (claim,) = response.data["provider_results"]["ddi-evidence"]["claims"]
    assert claim["joint_response"] and "affected" not in claim
    (study,) = claim["studies"]
    assert study["pmid"] == "21840651"
    window = study["psychomotor_context"]
    assert window["window_after_second_minutes"] == [30, 300]
    assert window["excluded_early_minutes_after_first"] == [30, 60]
    assert window.get("interaction_coefficient") is None
    assert any(s.version == window["content_sha256"] for s in response.sources)
    assert any("協同係數" in w or "協同作用" in w for w in response.warnings)
    assert lookup("21840651", system="pmid")["claims"] == [claim]
    assert not lookup("carisoprodol", partner="ethanol")["claims"]
    raw = read_batch("ddi_batches/20261214-z08-psychomotor.json")
    for key, value in [
        ("healthy_volunteers", 120),
        ("interval_minutes", 0),
        ("comparator", "carisoprodol"),
        ("interaction_coefficient", 1),
        ("window_after_second_minutes", [0, 300]),
    ]:
        batch = json.loads(raw)
        batch["decisions"][0]["findings"][0]["psychomotor_context"][key] = value
        with pytest.raises(ValueError):
            EvidenceBatch.model_validate(batch)
    batch = json.loads(raw)
    batch["decisions"][0]["pair"][1] = "ethanol"
    with pytest.raises(ValueError, match="psychomotor"):
        EvidenceBatch.model_validate(batch)


def test_hypericum_screen_separates_label_and_measured_victim():
    op = runpy.run_path(str(SCRIPT.with_name("ddi_hypericum_replay.py")))
    screen = op["load_screen"]()
    assert op["replay"](screen)["decision"] == "keep_open"
    screen["context_only"][0]["victim"] = "apixaban"
    with pytest.raises(ValueError, match="research scope"):
        op["replay"](screen)

    baseline = {
        "query": "hypericum",
        "limit": 2,
        "ranks": [["1", "exact"], ["2", "broad"]],
    }
    sample = {
        "tool": "unified_search",
        "search_status": {"state": "completed", "failed_sources": []},
        "source_metadata": {"pubmed": {"logical_query": "hypericum"}},
        "broadening": {"requested_limit": 2},
        "articles": [
            {"source": "pubmed", "pmid": k, "retrieval": {"tier": "exact"}}
            for k in ("2", "3")
        ],
    }
    assert op["search_delta"](baseline, sample) == {
        "changed": True,
        "new": ["3"],
        "missing_from_window": ["1"],
        "tier_changed": ["2"],
    }
    sample["search_status"]["failed_sources"] = ["pubmed"]
    with pytest.raises(ValueError, match="Incomparable"):
        op["search_delta"](baseline, sample)


def test_licorice_extract_is_not_the_isolated_constituent():
    from pharmacy_mcp.domain.models.ddi_batch import LOW_GA_EXTRACT

    cli = runpy.run_path(str(SCRIPT))
    before = cli["audit"]("20261214-z08-psychomotor")
    after = cli["audit"]("20261214-z09-licorice")
    assert (after["pairs"], after["linked_pairs"], after["papers"]) == (134, 127, 125)
    assert json.loads(json.dumps(cli["diff"](before, after))) == json.loads(
        (
            SCRIPT.parents[1] / "docs/architecture/audits/ddi-20261214-licorice.json"
        ).read_bytes()
    )
    for probe in ("caffeine", "alprazolam", "dextromethorphan", "tolbutamide"):
        page = lookup(probe, partner=LOW_GA_EXTRACT)
        assert list(page["research"]) == ["36328482"]
        (study,) = page["claims"][0]["studies"]
        assert study["kinetic_arm"]["participants"] == 14
        assert study["kinetic_arm"]["observation"] == "no_apparent_change"
        assert not study.get("measurements")
    for name in ("glycyrrhiza extract", "glycyrrhizic acid", LOW_GA_EXTRACT):
        assert not lookup("midazolam", partner=name)["claims"]
    m = lookup("glycyrrhizin", partner="midazolam")["claims"][0]["studies"][0]
    assert m["measurements"]["cmax_ci90_high"] == 1.01
    assert m["kinetic_arm"]["participants"] == 16
    o = lookup("omeprazole", partner="glycyrrhizin")["claims"][0]["studies"][0]
    assert o["kinetic_arm"]["participants"] == 18 and not o.get("measurements")
    raw = read_batch("ddi_batches/20261214-z09-licorice.json")
    for idx in (0, 4, 5):
        obj = json.loads(raw)
        f = obj["decisions"][idx]["findings"][0]
        f["measurements"] = {"auc_ratio": 1.0}
        with pytest.raises(ValueError, match="glycyrrhiz"):
            EvidenceBatch.model_validate(obj)
    obj = json.loads(raw)
    row = obj["decisions"][0]
    row["pair"][0] = row["findings"][0]["kinetic_arm"]["coadministered"] = (
        "glycyrrhiza extract"
    )
    with pytest.raises(ValueError, match="extract"):
        EvidenceBatch.model_validate(obj)


def test_statins_are_separate_trials_and_human_timepoints_are_not_rat_auc():
    cli = runpy.run_path(str(SCRIPT))
    before = cli["audit"]("20261214-z09-licorice")
    after = cli["audit"]("20261215-azole-statin")
    assert (after["pairs"], after["linked_pairs"], after["papers"]) == (138, 131, 128)
    delta = cli["diff"](before, after)
    assert (delta["fixed_pairs"], delta["linked_after_on_baseline"]) == (134, 127)
    assert json.loads(json.dumps(delta)) == json.loads(
        (
            SCRIPT.parents[1]
            / "docs/architecture/audits/ddi-20261215-azole-statin.json"
        ).read_bytes()
    )
    for name in ("fluvastatin", "pravastatin", "rosuvastatin"):
        data = lookup(name, partner="fluconazole")
        (f,) = data["claims"][0]["studies"]
        assert not f["kinetic_arm"]["compare_with"]
        if name == "fluvastatin":
            assert f["measurements"]["auc_increase_percent"] == 84
        elif name == "pravastatin":
            assert not f.get("measurements") and f["direction"] == "undetermined"
        else:
            assert f["measurements"]["individual_auc_ratio_max"] == 2.23
            assert f["measurements"]["auc_ci90_high"] == 1.341
    data = lookup("atorvastatin", partner="voriconazole")
    f = data["claims"][0]["studies"][0]
    assert data["research"]["37251310"]["checked"] == "fulltext_section"
    course = f["statin_time_course"]
    assert f["locator"] == course["sections"] and course["participants"] == 3
    assert course["human_auc_ratio"] is None and course["reported_fold"][-1] == 16.89
    assert not lookup("simvastatin", partner="voriconazole")["research"]
    raw = read_batch("ddi_batches/20261215-azole-statin.json")
    for i, change in (
        (-1, {"measurements": {"auc_ratio": 3.28}}),
        (-1, {"statin_time_course": None}),
        (-3, {"measurements": {"auc_ratio": 1}}),
        (-2, {"endpoint": "rosuvastatin AUC0-infinity"}),
    ):
        bad = json.loads(raw)
        bad["decisions"][i]["findings"][0].update(change)
        with pytest.raises(ValueError):
            EvidenceBatch.model_validate(bad)
    bad = json.loads(raw)
    bad["decisions"][-1]["findings"][0]["statin_time_course"]["reported_fold"][1] = (
        16.89
    )
    with pytest.raises(ValueError, match="time points"):
        EvidenceBatch.model_validate(bad)


def test_human_statin_table_is_independent_of_reported_percentages():
    from pharmacy_mcp.domain.models.ddi_pk import StatinTable

    result = lookup("37251310", system="pmid")
    assert result["uncertainty"] == "unresolved"
    (study,) = result["claims"][0]["studies"]
    table = study["statin_table"]
    assert table["participants"] == 3 and table["table_unit"] is None
    assert table["caption_pretreatment_days"] == {"figure2": 3, "table1": 6}
    assert study["statin_time_course"]["human_auc_ratio"] is None
    for name in ("2-hydroxy-atorvastatin", "4-hydroxy-atorvastatin"):
        assert len(table["reported_decrease_percent_unassigned"][name]) == 4
        assert [r["hour"] for r in table["rows"]] == [0, 1, 2, 12, 24]
        for row in table["rows"]:
            cell = row[name]
            assert (
                float(cell["combination"].split()[0])
                > float(cell["atorvastatin_alone"].split()[0])
            ) == (row["hour"] == 0)
    table["rows"][0]["atorvastatin"]["combination"] = "changed"
    reverse = lookup("voriconazole", partner="atorvastatin")
    assert (
        reverse["claims"][0]["studies"][0]["statin_table"]["rows"][0]["atorvastatin"][
            "combination"
        ]
        == "10.502 + 2.104"
    )
    prefix = load_graph("20261215-azole-statin")
    historical = prefix.lookup("atorvastatin", DDIFilters(partner="voriconazole"), 10)
    assert "statin_table" not in historical["claims"][0]["studies"][0]
    assert (
        "statin_table"
        not in lookup("rosuvastatin", partner="fluconazole")["claims"][0]["studies"][0]
    )
    raw = read_batch("ddi_statin_table_20261215.json")
    batch = read_batch("ddi_batches/20261215-azole-statin.json")
    with pytest.raises(ValueError, match="Changed statin table"):
        StatinTable(raw.replace(b"10.502", b"11.502"), batch, prefix.reports)
    with pytest.raises(ValueError, match="Wrong statin source"):
        StatinTable(raw, batch + b" ", prefix.reports)


@pytest.mark.asyncio
async def test_atc3_c10a_original_studies_and_conditions():
    harness = PharmacyHarness()
    for drug, partner in (("pitavastatin", "rifampin"), ("rifampin", "pitavastatin")):
        result = await harness.query(
            drug, sources=["ddi-evidence"], context={"partner": partner}
        )
        claim = result.data["provider_results"]["ddi-evidence"]["claims"][0]
        assert claim["affected"] == "pitavastatin"
        finding = claim["studies"][0]
        assert finding["measurements"]["auc_0_48h_increase_percent"] == 573.5
        assert "單次" in finding["observation"]
        assert any(s.uri.endswith("/23831870/") for s in result.sources)
    for name, direction in [
        ("rosuvastatin", "decreased"),
        ("atorvastatin", "increased"),
    ]:
        claim = lookup(name, partner="erythromycin")["claims"][0]
        assert claim["direction"] == direction
        assert claim["affected"] == name
    efv = lookup("pitavastatin", partner="efavirenz")["claims"][0]
    assert efv["direction"] == "no_significant_change"
    assert efv["studies"][0]["measurements"]["auc_0_tau_ratio"] == 0.89
    assert not lookup("pitavastatin", partner="ritonavir")["claims"]


def test_atc3_glycemia_conflict_is_bidirectional_and_keeps_measured_endpoints():
    for name, partner in (("acarbose", "digoxin"), ("digoxin", "acarbose")):
        page = lookup(name, partner=partner)
        assert page["uncertainty"] == "unresolved"
        assert page["open_questions"][0]["scope"] == "signal"
        (claim,) = page["claims"]
        assert claim["affected"] == "digoxin"
        assert claim["signals"][0]["kind"] == "discordant_results"
        assert [
            (s["pmid"], s["direction"], s["measurements"]["spacing_min"])
            for s in claim["studies"]
        ] == [("9702852", "decreased", 30), ("12389338", "increased", 60)]
        assert "模擬" in claim["studies"][1]["observation"]
    for drug, direction in [("fluconazole", "increased"), ("fluvoxamine", "mixed")]:
        claim = lookup("glimepiride", partner=drug)["claims"][0]
        assert claim["direction"] == direction
        assert claim["studies"][0]["pmid"] == "11309547"
    trial = lookup("metformin", partner="pyrimethamine")["claims"][0]["studies"][0]
    assert trial["measurements"]["microdose_renal_clearance_decrease_percent"] == 23
    assert trial["measurements"]["mg250_renal_clearance_decrease_percent"] == 35
    assert "microdose_auc_percent_of_control" not in trial["measurements"]


@pytest.mark.asyncio
async def test_pk_agent_separates_route_and_metabolite_from_parent():
    harness = PharmacyHarness()
    for name, partner in (("losartan", "fluconazole"), ("fluconazole", "losartan")):
        response = await harness.query(
            name, sources=["ddi-evidence"], context={"partner": partner}
        )
        page = response.data["provider_results"]["ddi-evidence"]
        (claim,) = page["claims"]
        assert claim["affected"] == "losartan"
        one, steady = claim["studies"]
        assert (
            one["pmid"] == "9551703"
            and one["measurements"]["metabolite_auc_percent_of_control"] == 47
        )
        assert steady["relation"] == "different_regimen"
        assert steady["measurements"]["parent_auc_increase_percent"] == 66
        assert steady["measurements"]["metabolite_auc_decrease_percent"] == 43
        for PMID in ("9551703", "9357393"):
            assert any(s.uri.endswith("/" + PMID + "/") for s in response.sources)
    trial = lookup("clarithromycin", partner="midazolam")["claims"][0]["studies"][0]
    assert trial["measurements"]["iv_auc_ratio"] == 3.2
    assert trial["measurements"]["oral_auc_ratio"] == 8.0
    assert (
        lookup("tramadol", partner="terbinafine")["claims"][0]["direction"] == "mixed"
    )
    metric = lookup("verapamil", partner="metformin")["claims"][0]["studies"][0]
    assert "OGTT" in metric["endpoint"] and "AUC" not in metric["endpoint"]


def test_pk_distinct_partners_and_multi_exposure_exclusion():
    for drug, pct in [("cimetidine", 25), ("ciprofloxacin", 32)]:
        claim = lookup("theophylline", partner=drug)["claims"][0]
        study = next(s for s in claim["studies"] if s["pmid"] == "9114903")
        assert study["measurements"]["clearance_decrease_percent"] == pct
        assert "41%" in study["observation"]
    assert not lookup("cimetidine", partner="ciprofloxacin")["claims"]
    assert not lookup("verapamil", partner="dabigatran")["claims"]
    prodrug = lookup("verapamil", partner="dabigatran etexilate")["claims"][0][
        "studies"
    ][0]
    assert prodrug["measurements"]["er_auc_increase_percent"] == 71
    assert prodrug["measurements"]["ir_prior_1h_auc_increase_percent"] == 143


def test_q3_endpoints_exposure_arms_and_table_ratios():
    def records(a, b):
        return {r["pmid"]: r for r in lookup(a, partner=b)["claims"][0]["studies"]}

    for a, ratio in (("itraconazole", 3.8), ("gemfibrozil", 2.2)):
        record = records(a, "loperamide")["16758263"]
        assert record["measurements"]["aucinf_ratio"] == ratio and ratio != 12.6
    aspirin = records("aspirin", "celecoxib")
    assert aspirin["26456703"]["relation"] == "supporting_mechanism"
    assert aspirin["16952493"]["direction"] == "no_significant_change"
    thyroid = records("rifampin", "levothyroxine")
    assert thyroid["23647409"]["measurements"]["auc6_increase_pct"] == 25
    assert thyroid["28081173"]["relation"] == "different_endpoint"
    levels = records("ticagrelor", "rosuvastatin")["43189242"]["measurements"]
    assert levels["aucinf_10mg_ratio"] == 2.26 and levels["aucinf_20mg_ratio"] == 2.35
    assert (
        records("fostamatinib", "rosuvastatin")["26748647"]["measurements"][
            "aucinf_ratio"
        ]
        == 1.956
    )


def test_signal_and_its_first_question_can_be_added_atomically():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.ddi_batch import apply_batch

    batch = EvidenceBatch.model_validate_json(
        read_batch("ddi_batches/20261231-r1b.json")
    )
    reports = load_graph("20261231-r1").reports
    malformed = batch.model_copy(deep=True)
    malformed.decisions[0].signal = None
    with pytest.raises(ValueError, match="No supported signal"):
        apply_batch(deepcopy(reports), malformed)
    for a, b, ids in (
        ("aspirin", "methotrexate", {"1747136", "2273459"}),
        ("phenytoin", "sucralfate", {"3840029", "3755676", "2489199"}),
    ):
        for left, right in ((a, b), (b, a)):
            page = lookup(left, partner=right)
            assert page["uncertainty"] == "unresolved"
            assert page["open_questions"][0]["scope"] == "signal"
            assert {s["pmid"] for s in page["claims"][0]["studies"]} == ids


def test_r1_keeps_prodrug_timing_and_metabolite_specific_observations():
    assert not lookup("gabapentin", partner="cimetidine")["claims"]
    prodrug = lookup("gabapentin enacarbil", partner="cimetidine")["claims"][0]
    assert prodrug["affected"] == "gabapentin enacarbil"
    assert prodrug["studies"][0]["measurements"]["gabapentin_auc_increase_pct"] == 24
    zinc = lookup("cephalexin", partner="zinc sulfate")["claims"][0]["studies"][0]
    assert zinc["measurements"]["zinc_first_auc_decrease_pct"] == 18.12
    assert zinc["measurements"]["simultaneous_auc_decrease_pct"] == 27.4
    assert "鋅後服" in zinc["observation"]
    ven = lookup("terbinafine", partner="venlafaxine")["claims"][0]
    assert ven["direction"] == "mixed"
    obs = ven["studies"][0]["measurements"]
    assert (
        obs["parent_auc_pct_control"] == 490 and obs["metabolite_auc_pct_control"] == 57
    )
    first = lookup("rifampin", partner="bosentan")["claims"][0]["studies"][0][
        "measurements"
    ]
    assert (
        first["initial_trough_ratio"] == 5
        and first["steady_exposure_reduction_pct"] == 58
    )


def test_r2_dosage_forms_windows_and_relative_effect_bounds():
    def evidence(a, b):
        return lookup(a, partner=b)["claims"][0]["studies"][0]

    dig = evidence("digoxin", "metoclopramide")
    assert dig["direction"] == "mixed"
    assert dig["measurements"]["tablet_combined_auc24_ng_h_ml"] == 9.38
    assert dig["measurements"]["capsule_combined_auc24_ng_h_ml"] == 13.45
    methyl = evidence("methylprednisolone", "diltiazem")["measurements"]
    assert methyl["aucinf_ratio"] == 2.6 and methyl["auc12_23_ratio"] == 28.2
    triaz = evidence("ritonavir", "triazolam")["measurements"]
    assert triaz["clearance_pct_control_strict_upper_bound"] == 4
    assert "clearance_pct_control" not in triaz
    assert (
        evidence("ritonavir", "zolpidem")["measurements"]["clearance_pct_control"] == 78
    )
    assert evidence("osimertinib", "rifampin")["measurements"]["auc_ratio"] == 0.22
    assert not lookup("lidocaine", partner="erythromycin")["claims"]


def test_r3_separates_timing_clearance_and_negative_study_limits():
    def study(a, b):
        return lookup(a, partner=b)["claims"][0]["studies"][0]

    exposure = study("roxadustat", "calcium acetate")["measurements"]
    assert (
        exposure["aucinf_decrease_pct"] == 46
        and exposure["one_hour_before_aucinf_decrease_pct"] == 31
    )
    assert exposure["after_aucinf_decrease_max_pct"] == 18
    assert (
        study("propranolol", "lidocaine")["measurements"]["combined_clearance_ml_min"]
        == 866
    )
    assert (
        study("nadolol", "lidocaine")["measurements"]["combined_clearance_ml_min"]
        == 850
    )
    assert study("methotrexate", "celecoxib")["direction"] == "no_significant_change"
    assert study("chlorzoxazone", "chlormethiazole")["measurements"]["n_control"] == 5
    assert not lookup("noscapine", partner="warfarin")["claims"]


def test_r4_formulation_metabolite_and_dosing_time_are_not_interchangeable():
    def study(a, b):
        return lookup(a, partner=b)["claims"][0]["studies"][0]

    tac = study("tacrolimus", "voriconazole")["measurements"]
    assert tac["prolonged_auc_ratio"] == 2.62 and tac["immediate_auc_ratio"] == 6.02
    assert study("warfarin", "enzalutamide")["endpoint"] == "S-warfarin AUCinf"
    assert (
        study("gemfibrozil", "enzalutamide")["measurements"]["composite_aucinf_ratio"]
        == 2.2
    )
    t = study("budesonide", "ketoconazole")["measurements"]
    assert (
        t["simultaneous_auc0_24_ratio"] == 6.5 and t["prior_12h_auc0_24_ratio"] == 3.8
    )
    assert study("febuxostat", "theophylline")["direction"] == "mixed"
    assert "ng/mL" in study("digoxin", "amlodipine")["observation"]
    assert not lookup("budesonide", partner="fluconazole")["claims"]
    assert not lookup("tamoxifen", partner="quinidine")["claims"]


def test_r5_scopes_parent_drug_exposure_and_nonadditive_diuresis():
    def measures(a, b):
        return lookup(a, partner=b)["claims"][0]["studies"][0]["measurements"]

    mac = measures("macitentan", "ketoconazole")
    assert (
        mac["parent_auc_ratio_approx"] == 2
        and mac["act132577_exposure_decrease_pct_approx"] == 26
    )
    bum = measures("bumetanide", "dapagliflozin")
    assert bum["initial_combined_na_increment_mmol_day"] == 80
    assert bum["after_dapagliflozin_na_increment_mmol_day"] == 101
    assert bum["after_bumetanide_na_increment_mmol_day"] == 64
    assert measures("ritonavir", "mebendazole")["long_auc0_24_pct_baseline"] == 43
    assert "cmax" not in str(measures("amikacin", "lidocaine"))
    for a, b in (
        ("metronidazole", "phenytoin"),
        ("bumetanide", "metolazone"),
        ("probenecid", "bumetanide"),
    ):
        result = lookup(a, partner=b)
        assert result["uncertainty"] == "unresolved"
        assert len(result["claims"][0]["studies"]) == 2


def test_r6_separates_early_auc_from_total_and_comparator_from_exposure():
    def study(a, b):
        return lookup(a, partner=b)["claims"][0]["studies"][0]

    early = study("magnesium hydroxide", "glipizide")
    assert early["measurements"]["auc0_30min_increase_pct"] == 180
    assert "總 AUC 及峰值未變" in early["observation"]
    assert (
        study("magnesium hydroxide", "tolbutamide")["measurements"]["auc0_1h_ratio"]
        == 5
    )
    assert (
        study("magnesium hydroxide", "chlorpropamide")["direction"]
        == "no_significant_change"
    )
    assert study("dicloxacillin", "dabigatran")["direction"] == "undetermined"
    assert not lookup("dicloxacillin", partner="amoxicillin")["claims"]
    assert study("dienogest", "rifampin")["measurements"]["auc0_24_ratio"] == 0.17
    assert study("dienogest", "ketoconazole")["measurements"]["auc0_24_ratio"] == 2.86
    assert study("chloramphenicol", "phenytoin")["direction"] == "increased"
    assert study("chloramphenicol", "phenobarbital")["direction"] == "decreased"


def test_r7b_clinical_endpoints_are_not_assays_or_simulations():
    def studies(a, b):
        return {s["pmid"]: s for s in lookup(a, partner=b)["claims"][0]["studies"]}

    combination = studies("riociguat", "sildenafil")["25657022"]
    assert combination["direction"] == "mixed" and "禁忌" in combination["observation"]
    assert combination["measurements"]["extension_deaths"] == 3
    assert "未歸因" in combination["observation"]
    assert (
        studies("magnesium oxide", "levodopa")["30382297"]["measurements"][
            "auc0_12_decrease_pct"
        ]
        == 35.3
    )
    assert (
        studies("magnesium oxide", "carbidopa")["30382297"]["measurements"][
            "auc0_12_decrease_pct"
        ]
        == 80.9
    )
    dig = studies("digoxin", "spironolactone")
    assert dig["11861441"]["relation"] == "supporting_mechanism"
    assert dig["1606994"]["relation"] == "different_endpoint"
    assert dig["679595"]["relation"] == "supporting_endpoint"
    for a, b in (("docetaxel", "ketoconazole"), ("chloramphenicol", "acetaminophen")):
        assert lookup(a, partner=b)["uncertainty"] == "unresolved"
        assert len(studies(a, b)) == (7 if a == "docetaxel" else 3)


def test_r8_exposure_threshold_and_renal_risk_have_different_denominators():
    claim = lookup("colchicine", partner="clarithromycin")["claims"][0]
    studies = {s["pmid"]: s for s in claim["studies"]}
    pk = studies["21480191"]
    cohort = studies["16007523"]
    assert pk["measurements"]["reported_threshold_pct"] == 125
    assert "下界" in pk["observation"]
    assert cohort["relation"] == "association"
    assert cohort["measurements"]["renal_rr"] == 9.1
    assert cohort["measurements"]["overlap_n"] == 88
    assert "組內" in cohort["observation"]


def test_r9_prodrug_and_metabolite_effects_are_not_interchangeable():
    def study(a, b, pmid):
        return next(
            s for s in lookup(a, partner=b)["claims"][0]["studies"] if s["pmid"] == pmid
        )

    result = study("olmesartan medoxomil", "colesevelam", "24019110")
    assert result["measurements"]["olmesartan_exposure_drop_pct"] == 39
    assert result["measurements"]["prodrug_lead_hours"] == 4
    assert "相反順序" in result["observation"]
    cy = study("cyclophosphamide", "aprepitant", "22245954")
    assert cy["direction"] == "mixed"
    assert cy["measurements"]["parent_auc_ratio"] == 1.23
    assert cy["measurements"]["active_auc_ratio"] == 0.98
    infusion = study("paclitaxel", "doxorubicin", "8874332")
    lipid = study("paclitaxel", "doxorubicin", "14749894")
    assert "順序" in infusion["observation"]
    assert lipid["relation"] == "different_regimen" and "脂質體" in lipid["observation"]


@pytest.mark.asyncio
async def test_add_on_trial_is_visible_but_does_not_assign_an_affected_drug():
    for a, b in [("adapalene", "lymecycline"), ("lymecycline", "adapalene")]:
        response = await PharmacyHarness().query(
            a, sources=["ddi-evidence"], context={"partner": b}
        )
        data = response.data["provider_results"]["ddi-evidence"]
        assert data["resolution"] == "add_on_only" and response.status == "partial"
        assert any("randomized_add_on" in w for w in response.warnings)
        (claim,) = data["claims"]
        assert (
            claim["joint_response"]
            and "affected" not in claim
            and "coadministered" not in claim
        )
        assert claim["studies"][0]["pmid"] == "12963898"
    raw = json.loads(read_batch("ddi_batches/20261231-s14.json"))
    study = next(
        d["findings"][0]
        for d in raw["decisions"]
        if d["findings"][0]["design"] == "randomized_add_on"
    )
    study["pathways"] = ["CYP3A4"]
    with pytest.raises(ValueError, match="add-on outcome"):
        EvidenceBatch.model_validate(raw)
    assert lookup("flumazenil", partner="flunitrazepam")["resolution"] == "reported"


@pytest.mark.parametrize(
    ("design", "relation"),
    [
        ("human_pk", "primary_source"),
        ("case_report", "primary_source"),
        ("human_pk", "case_signal"),
    ],
)
def test_pack_cannot_promote_indexed_case_reports(tmp_path, design, relation):
    raw = {
        "q": "x",
        "limit": 15,
        "observed": "2026-12-31",
        "items": [
            {
                "pmid": "1",
                "abstract": "Case series",
                "publication_types": ["Case Reports"],
            }
        ],
        "total": 1,
        "warnings": [],
    }
    (tmp_path / "x.json").write_text(json.dumps(raw))
    review = tmp_path / "review.jsonl"
    review.write_text(
        json.dumps(
            {
                "searches": ["x"],
                "findings": [{"pmid": "1", "relation": relation, "design": design}],
            }
        )
    )
    with pytest.raises(ValueError, match="requires a case signal"):
        runpy.run_path(str(SCRIPT))["pack"](tmp_path, review, tmp_path / "output.json")


@pytest.mark.asyncio
async def test_cetuximab_reviewed_name_is_scoped_and_cannot_form_a_self_pair():
    from pharmacy_mcp.domain.models.ddi import CETUXIMAB_NAME

    h = PharmacyHarness()
    for q, partner, field in [
        ("Cetuximab", "cisplatin", "query"),
        ("irinotecan", "cetuximab", "partner"),
    ]:
        answer = await h.query(
            q, sources=["ddi-evidence"], context={"partner": partner}
        )
        data = answer.data["provider_results"]["ddi-evidence"]
        assert data["name_match"] == {
            **CETUXIMAB_NAME,
            "fields": [field],
            "clinical_transfer": False,
        }
        assert data["claims"] and not data["name_match"]["clinical_transfer"]
        assert any(
            s.version == CETUXIMAB_NAME["section_sha256"] for s in answer.sources
        )
        if field == "partner":
            assert set(data["research"]) == {"16051481", "16619542", "20651393"}
            assert any("PMC6875703" in s.uri for s in answer.sources)
    with pytest.raises(ValueError, match="Invalid partner"):
        lookup("cetuximab", partner=CETUXIMAB_NAME["registered"])
    assert "name_match" not in lookup("cetuximab biosimilar")
    assert "name_match" not in lookup(CETUXIMAB_NAME["registered"])
    assert lookup("cetuximab", system="compare", partner="cisplatin")["name_match"][
        "fields"
    ] == ["query"]
    graph = load_graph.__wrapped__("20261231-s17b")
    graph.reports["research"]["31788317"]["xml_sha256"] = "0" * 64
    assert "name_match" not in graph.lookup("cetuximab", DDIFilters(), 10)


@pytest.mark.asyncio
async def test_reviewed_ingredient_aliases_require_the_bound_paper_and_reject_self():
    from pharmacy_mcp.domain.models.ddi import NHI_STUDY_NAMES

    h = PharmacyHarness()
    for entry, partner in zip(
        NHI_STUDY_NAMES, ["digoxin", "metronidazole", "levothyroxine"], strict=True
    ):
        answer = await h.query(
            partner, intent="interaction", context={"partner": entry["term"].upper()}
        )
        data = answer.data["provider_results"]["ddi-evidence"]
        assert data["claims"] and data["name_match"] == {
            **entry,
            "fields": ["partner"],
            "clinical_transfer": False,
        }
        assert any(src.version == entry["section_sha256"] for src in answer.sources)
        assert lookup(entry["registered"], partner=partner)["claims"] == data["claims"]
        assert "name_match" not in load_graph("20261231-s17b").lookup(
            entry["term"], DDIFilters(), 10
        )
        with pytest.raises(ValueError, match="Invalid partner"):
            lookup(entry["term"], partner=entry["target"])
    with pytest.raises(ValueError, match="Invalid partner"):
        lookup("mesalamine", partner="mesalazine")
    for q in [
        "mesalazine sodium",
        "ascorbic acid (unverified)",
        "sulfasalazine 500 mg",
    ]:
        assert "name_match" not in lookup(q)
    graph = load_graph.__wrapped__("20261231-s18b")
    graph.reports["research"]["7589058"]["abstract_sha256"] = "0" * 64
    assert graph.reviewed_name("ascorbic acid (=vit c)") is None
    both = lookup("mesalamine", partner="ascorbic acid (=vit c)")
    assert both["name_match"]["fields"] == ["query"]
    assert both["partner_name_match"]["fields"] == ["partner"] and not both["claims"]


def test_study_conditions_bind_source_endpoint_and_review_version():
    from pharmacy_mcp.infrastructure.providers.ddi import kinetic_warnings

    pair = ("fluconazole", "sulfamethoxazole")
    prior = load_graph("20261231-s18b")
    assert "study_condition" not in prior.reports["traces"][pair]["findings"][0]
    page = lookup(pair[1], partner=pair[0])
    conditions = {s["pmid"]: s["study_condition"] for s in page["claims"][0]["studies"]}
    assert conditions["8653996"]["measured_entity"] == "parent_and_metabolite"
    assert "documented_background" not in conditions["8653996"]
    assert conditions["15470330"]["measured_entity"] == "metabolite"
    assert conditions["15470330"]["documented_background"] == ["trimethoprim"]
    assert not conditions["15470330"]["clinical_transfer"]
    assert "羥胺" in kinetic_warnings(page)[0]
    assert "急救" in kinetic_warnings(lookup("glucagon", partner="metoprolol"))[0]
    batch = EvidenceBatch.model_validate_json(
        read_batch("ddi_batches/20261231-s19b.json")
    )
    assert len(batch.conditions) == 10
    first = batch.conditions[0]
    for change in (
        {"source_sha256": "0" * 64},
        {"endpoint": "other"},
        {"pair": ["rifabutin", pair[1]]},
        {"pmid": "15470330"},
        {"locator": "Table 5"},
    ):
        with pytest.raises(ValueError, match="matching source"):
            type(first).model_validate(first.model_dump() | change).attach(
                prior.reports, batch.batch_id
            )
    for change in (
        {"index_drug": "other"},
        {"documented_background": [pair[0]]},
        {"metabolite": None},
        {"clinical_transfer": True},
    ):
        with pytest.raises(ValueError):
            type(first).model_validate(first.model_dump() | change)
    with pytest.raises(ValueError, match="unannotated"):
        first.attach(load_graph().reports, batch.batch_id)


def test_s20_reciprocal_study_and_withheld_article_are_not_merged():
    from pharmacy_mcp.infrastructure.providers.ddi import kinetic_warnings

    for drug, partner in [
        ("imatinib mesylate", "simvastatin"),
        ("simvastatin", "imatinib mesylate"),
    ]:
        page = lookup(drug, partner=partner)
        assert page["uncertainty"] == "unresolved"
        assert len(page["open_questions"]) == 1
        studies = page["claims"][0]["studies"]
        assert {s["pmid"] for s in studies} == {"14612892"}
        assert {s["locator"] for s in studies} == {
            "abstract",
            "Table 2 and Discussion",
            "Table 3",
        }
        assert "羥酸" in kinetic_warnings(page)[0]
    t = lookup("tamsulosin hcl", partner="mirabegron")
    values = t["claims"][0]["studies"][0]["measurements"]
    assert (
        values["tamsulosin_auc_ratio"] == 1.61
        and values["mirabegron_auc_ratio"] == 0.84
    )
    assert "膠囊" in kinetic_warnings(t)[0]
    assert "引產" in kinetic_warnings(lookup("oxytocin", partner="calcium chloride"))[0]


def test_s21_cycles_and_challenge_endpoints_cannot_establish_safety():
    from pharmacy_mcp.infrastructure.providers.ddi import kinetic_warnings

    for a, b in [("temozolomide", "oxcarbazepine"), ("oxcarbazepine", "temozolomide")]:
        page = lookup(a, partner=b)
        study = page["claims"][0]["studies"][0]
        assert study["study_condition"]["measured_entity"] == "metabolite"
        assert "MHD" in kinetic_warnings(page)[0]
        assert study["measurements"]["comparisons_t7"] == 5
    assert "抗膽鹼" in kinetic_warnings(lookup("progesterone", partner="estradiol"))[0]
    page = lookup("acetylcysteine", partner="nitroglycerin")
    assert page["uncertainty"] == "unresolved"
    assert any(
        s["pmid"] == "3127076" and s["relation"] == "different_endpoint"
        for c in page["claims"]
        for s in c["studies"]
    )


def test_s22_direct_comparison_and_contradictory_source_orders():
    from pharmacy_mcp.infrastructure.providers.ddi import kinetic_warnings

    for a, b in [("omeprazole", "mosapride"), ("calcium gluconate", "verapamil")]:
        page = lookup(a, partner=b)
        assert page["uncertainty"] == "unresolved" and kinetic_warnings(page)
    page = lookup("mosapride", partner="rabeprazole")
    combined = next(
        s
        for c in page["claims"]
        for s in c["studies"]
        if s["locator"].startswith("Results /")
    )
    assert combined["measurements"]["direct_p"] == 0.116
    study = lookup("midazolam", partner="denosumab")["claims"][0]["studies"][0]
    assert study["locator"] == "Table 2 and Table 3"
    assert study["measurements"]["cmax_ratio"] == 1.04
    assert (
        "高血鉀" in kinetic_warnings(lookup("eplerenone", partner="dapagliflozin"))[0]
    )


def test_s22_prose_requires_exact_unique_locator(tmp_path):
    import hashlib

    source = tmp_path / "source.xml"
    xml_hash = runpy.run_path(str(SCRIPT))["xml_hash"]
    section = "<sec><title>Average pH</title><p>Example <italic>P</italic> value</p><p> </p></sec>"
    template = '<article><front><article-meta><article-id pub-id-type="pmid">12345</article-id></article-meta></front><body><sec><title>Results</title>{}</sec></body></article>'
    locator = "Results / Average pH / p[1]"
    source.write_text(template.format(section))
    assert (
        xml_hash(source, "12345", locator)
        == hashlib.sha256(source.read_bytes()).hexdigest()
    )
    for pid, where in [
        ("12346", locator),
        ("12345", locator.replace("pH", "p")),
        ("12345", locator.replace("1", "2")),
        ("12345", locator.replace("1", "3")),
    ]:
        with pytest.raises(ValueError):
            xml_hash(source, pid, where)
    source.write_text(template.format(section * 2))
    with pytest.raises(ValueError, match="ambiguous"):
        xml_hash(source, "12345", locator)


def test_intake_and_pack_stop_on_warnings_partial_and_duplicate_pmids(tmp_path):
    cli = runpy.run_path(str(SCRIPT))
    query = {"id": "x", "q": "example", "limit": 2}
    original = {
        **query,
        "total": 1,
        "items": [{"pmid": "1"}],
        "warnings": [],
        "observed": "2027-01-01",
    }
    review = tmp_path / "review.jsonl"
    review.write_text(json.dumps({"searches": ["x"], "findings": []}))
    for change, reason in [
        ({"warnings": ["unsupported field"]}, "query_warning"),
        ({"total": 2}, "incomplete_page"),
        ({"total": None}, "unknown_total"),
        ({"total": 2, "items": [{"pmid": "1"}] * 2}, "invalid_pmids"),
    ]:
        (tmp_path / "x.json").write_text(json.dumps(original | change))
        report, accepted = cli["intake"]([query], tmp_path, [])
        assert not accepted and report["excluded"]["x"]["reason"] == reason
        with pytest.raises(ValueError, match=reason):
            cli["pack"](tmp_path, review, tmp_path / "no.json")
    with pytest.raises(ValueError, match="Duplicate search"):
        cli["intake"]([query, query], tmp_path, [])
    with pytest.raises(ValueError, match="replacement"):
        cli["intake"]([query], tmp_path, [("x", "x")])
    (tmp_path / "x.json").write_text(json.dumps(original))
    (tmp_path / "y.json").write_text(
        json.dumps(original | {"items": [{"pmid": "1", "abstract": "changed"}]})
    )
    review.write_text(json.dumps({"searches": ["x", "y"], "findings": [{"pmid": "1"}]}))
    with pytest.raises(ValueError, match="Conflicting PubMed"):
        cli["pack"](tmp_path, review, tmp_path / "no.json")
    assert not (tmp_path / "no.json").exists()


def test_s23_separate_shared_cohorts_from_independent_experiments():
    from pharmacy_mcp.infrastructure.providers.ddi import kinetic_warnings

    for partner, n in [("propranolol", 9), ("epinephrine", 5)]:
        page = lookup("potassium chloride", partner=partner)
        study = page["claims"][0]["studies"][0]
        assert study["pmid"] == "6101508" and study["measurements"]["n"] == n
        assert "緩釋" in kinetic_warnings(page)[0]
    for drug, units in [("human insulin", 240), ("insulin lispro", 300)]:
        page = lookup(drug, partner="recombinant human hyaluronidase")
        study = page["claims"][0]["studies"][0]
        assert study["measurements"]["rhuph20_units"] == units
        assert "26" in kinetic_warnings(page)[0]
    assert (
        "主觀疼痛" in kinetic_warnings(lookup("palonosetron", partner="rocuronium"))[0]
    )
    assert "前臂" in kinetic_warnings(lookup("miconazole", partner="nicorandil"))[0]


def test_intake_preserves_other_arms_and_changed_or_missing_abstracts(tmp_path):
    cli = runpy.run_path(str(SCRIPT))
    queries = []
    for code, abstract, warnings in [
        ("changed", "changed", []),
        ("missing", None, []),
        ("excluded", "other", ["bad field"]),
    ]:
        query = {"id": code, "q": code, "limit": 1}
        queries.append(query)
        (tmp_path / f"{code}.json").write_text(
            json.dumps(
                {
                    **query,
                    "total": 1,
                    "warnings": warnings,
                    "observed": "2027-01-01",
                    "items": [{"pmid": "6101508", "abstract": abstract}],
                }
            )
        )
    report, accepted = cli["intake"](queries, tmp_path, [], through="20270101-s23b")
    match = report["prior_studies"]["matches"]["6101508"]
    assert len(match["arms"]) == 2
    assert {k: r["state"] for k, r in match["captures"].items()} == {
        "changed": "recheck_capture",
        "missing": "missing_digest",
    }
    assert [r["id"] for r in accepted] == ["changed", "missing"]
    assert report["excluded"]["excluded"]["reason"] == "query_warning"
    assert "prior_studies" not in cli["intake"](queries, tmp_path, [])[0]


@pytest.mark.asyncio
async def test_s25_salt_spelling_needs_a_bound_paper_and_is_not_a_tfda_claim():
    h = PharmacyHarness()
    for q, partner, field in [
        ("Montelukast sodium", "mannitol", "query"),
        ("mannitol", "montelukast sodium", "partner"),
    ]:
        result = await h.query(q, intent="interaction", context={"partner": partner})
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == {"11371412"}
        link = page["name_match"]
        assert link["fields"] == [field] and link["basis"] == "study_spelling"
        assert not link["clinical_transfer"]
        assert any(s.uri.endswith("/15776131/") for s in result.sources)
        assert not any("fda.gov.tw" in s.uri for s in result.sources)
        assert any("沒有兩者合用臂" in w for w in result.warnings)
    for text in ("montelukast", "montelukast potassium", "montelukast sodium 10 mg"):
        assert lookup(text, partner="mannitol")["resolution"] == "unknown"
    with pytest.raises(ValueError, match="Invalid partner"):
        lookup("montelukast sodium", partner="montelukast (sodium)")
    assert (
        lookup("montelukast sodium", partner="loratadine")["resolution"]
        == "add_on_only"
    )
    g = load_graph.__wrapped__("20270101-s25b")
    g.reports["research"]["15776131"]["abstract_sha256"] = "0" * 64
    assert g.reviewed_name("montelukast sodium") is None
    assert load_graph("20270101-s24b").reviewed_name("montelukast sodium") is None


def test_s25_experimental_endpoints_and_routes_remain_separate():
    from pharmacy_mcp.infrastructure.providers.ddi import kinetic_warnings

    for q, partner, warning in [
        ("terbutaline sulfate", "magnesium sulfate", "吸入用液劑"),
        ("phenylephrine hcl", "prazosin", "點眼液"),
        ("clonidine hcl", "carbachol", "汗腺"),
        ("pyridoxine", "chlorpromazine", "分日"),
        ("mannitol", "nedocromil sodium", "注射製劑"),
    ]:
        assert any(warning in w for w in kinetic_warnings(lookup(q, partner=partner)))


@pytest.mark.asyncio
async def test_s26_local_exposures_do_not_imply_systemic_interactions():
    h = PharmacyHarness()
    for drug, partner, expected, warning in [
        ("sodium chloride", "furosemide", {"8497817"}, "一般補液"),
        (
            "adenosine monophosphate",
            "mometasone furoate",
            {"17002709", "10808170"},
            "皮膚外用",
        ),
        ("indacaterol acetate", "mometasone furoate", {"26845343"}, "1.26"),
        ("alprostadil", "lidocaine", {"7771004"}, "海綿體內"),
        ("alprostadil", "prazosin", {"9554347"}, "給藥次數"),
    ]:
        result = await h.query(drug, intent="interaction", context={"partner": partner})
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == expected
        assert any(warning in w for w in result.warnings)
    assert lookup("sodium chloride", partner="mannitol")["resolution"] == "unknown"


def test_intake_study_details_require_snapshot_and_do_not_merge_distinct_endpoints(
    tmp_path,
):
    cli = runpy.run_path(str(SCRIPT))
    with pytest.raises(ValueError, match="through"):
        cli["intake"]([], tmp_path, [], study_details=True)
    studies = [
        {
            "pmid": "1",
            "design": "human_pk",
            "endpoint": "AUC",
            "relation": "primary_source",
            "direction": "increased",
        },
        {
            "pmid": "1",
            "design": "human_pd",
            "endpoint": "response",
            "relation": "different_endpoint",
            "direction": "mixed",
        },
    ]
    reports = {
        "claims": [
            {
                "pair": ["b", "a"],
                "signals": [{"kind": "unresolved"}],
                "studies": studies,
            }
        ],
        "research": {"1": {}},
    }
    prior = cli["prior_studies"](reports)
    assert prior["1"]["arms"] == [{"pair": ["a", "b"], "signals": ["unresolved"]}]
    arm = cli["prior_studies"](reports, study_details=True)["1"]["arms"][0]
    assert [s["endpoint"] for s in arm["findings"]] == ["AUC", "response"]
    assert arm["signals"] == ["unresolved"] and "findings" not in prior["1"]["arms"][0]


@pytest.mark.asyncio
async def test_s27_separate_units_timepoints_and_controls():
    h = PharmacyHarness()
    for drug, partner, pmids, warning in [
        ("montelukast sodium", "adenosine monophosphate", {"14650101"}, "PC20 未變"),
        ("remoxipride", "biperiden", {"7870930"}, "P=0.04"),
        ("indapamide", "angiotensin ii", {"6869204"}, "ng/kg"),
        ("estrogen conjugated", "acetylcholine", {"9335408", "9352971"}, "心血管事件"),
        ("clomiphene citrate", "estradiol", {"2209876"}, "三組整體檢定"),
        ("cyproterone acetate", "insulin", {"2998129", "204140"}, "兩週與六個月"),
    ]:
        result = await h.query(drug, intent="interaction", context={"partner": partner})
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == pmids
        assert any(warning in w for w in result.warnings)
    assert lookup("biperiden", partner="rivastigmine")["resolution"] == "unknown"
    assert lookup("montelukast sodium", partner="adenosine")["resolution"] == "unknown"


@pytest.mark.asyncio
async def test_s28_exact_registry_spelling_is_not_a_label():
    from pharmacy_mcp.domain.models.ddi import CALCITRIOL_NAME

    h = PharmacyHarness()
    for field, name in [
        ("query", CALCITRIOL_NAME["term"]),
        ("partner", CALCITRIOL_NAME["registered"]),
    ]:
        q, p = (
            (name, "sevelamer carbonate")
            if field == "query"
            else ("sevelamer carbonate", name)
        )
        result = await h.query(q, intent="interaction", context={"partner": p})
        page = result.data["provider_results"]["ddi-evidence"]
        link = page["name_match"]
        assert link["basis"] == "registry_spelling" and link["fields"] == [field]
        assert not link["clinical_transfer"] and set(page["research"]) == {"20921291"}
        assert any(
            s.version == CALCITRIOL_NAME["identity_sha256"] for s in result.sources
        )
        assert any(s.uri.endswith("/3131152/") for s in result.sources)
        assert not any("exportpdf" in s.uri for s in result.sources)
        assert any("軟膏" in w for w in result.warnings)
    for combo in (CALCITRIOL_NAME["registered"] + ", aspirin", "aspirin，warfarin"):
        rejected = await h.query(
            combo, intent="interaction", context={"partner": "sevelamer carbonate"}
        )
        assert rejected.errors[0].code == "invalid_lookup"
        assert not rejected.data["providers_queried"]
    assert load_graph("20270101-s27b").reviewed_name(CALCITRIOL_NAME["term"]) is None
    g = load_graph.__wrapped__("20270101-s28b")
    g.reports["research"]["3131152"]["title"] = "unrelated"
    assert g.reviewed_name(CALCITRIOL_NAME["term"]) is None
    for name in (
        "calcitriol (other)",
        "calcitriol 1 mcg",
        "calcitriol (=dihydroxycholecalciferol)",
    ):
        assert lookup(name, partner="sevelamer carbonate")["resolution"] == "unknown"


@pytest.mark.asyncio
async def test_s28_study_forms_and_routes_remain_distinct():
    h = PharmacyHarness()
    for q, p, ids, warning in [
        ("doxepin hydrochloride", "capsaicin", {"10848721"}, "起效較快"),
        ("salmon calcitonin", "pentagastrin", {"7457018", "569355"}, "胃泌素"),
        ("calcitriol", "salmon calcitonin", {"3150956", "2855317"}, "泌乳素"),
        ("triamcinolone acetonide", "methacholine", {"11136260", "15236886"}, "鼻噴"),
        ("triamcinolone acetonide", "doxepin hydrochloride", {"10426891"}, "僅九人"),
    ]:
        result = await h.query(q, intent="interaction", context={"partner": p})
        assert set(result.data["provider_results"]["ddi-evidence"]["research"]) == ids
        assert any(warning in w for w in result.warnings)
    assert lookup("doxepin", partner="capsaicin")["resolution"] == "unknown"
    assert lookup("triamcinolone", partner="methacholine")["resolution"] == "unknown"


@pytest.mark.asyncio
async def test_s29_binding_state_challenge_order_and_form_limits():
    from pharmacy_mcp.domain.models.ddi import REGISTRY_NAMES

    h = PharmacyHarness()
    links = [link for start, link, _ in REGISTRY_NAMES if start == "20270101-s29"]
    assert len(links) == 3
    for link in links:
        partner, pmids, warning = {
            "sodium cromoglycate": ("histamine", {"1576060", "6421918"}, "預處理順序"),
            "cyanocobalamin": ("omeprazole", {"8273984", "8853757"}, "蛋白結合型"),
            "danazol": ("carbamazepine", {"3107168", "3824425"}, "可能重疊"),
        }[link["target"]]
        for q, p in [(link["term"], partner), (partner, link["registered"])]:
            result = await h.query(q, intent="interaction", context={"partner": p})
            page = result.data["provider_results"]["ddi-evidence"]
            assert not page["name_match"]["clinical_transfer"]
            assert set(page["research"]) == pmids
            assert any(warning in w for w in result.warnings)
            assert not any("軟膏" in w for w in result.warnings)
        assert load_graph("20270101-s28b").reviewed_name(link["term"]) is None
    assert lookup("vitamin b12", partner="omeprazole")["resolution"] == "unknown"
    assert lookup("cromolyn", partner="histamine")["resolution"] == "unknown"


def test_replay_intake_rejects_receipt_drift_and_recovered_missing_pages(tmp_path):
    cli = runpy.run_path(str(SCRIPT))
    old = {"id": "old", "q": "older", "limit": 2}
    new = {"id": "new", "q": "newer", "limit": 2}
    page = {
        "q": "newer",
        "limit": 2,
        "total": 1,
        "observed": "2027-01-01",
        "warnings": [],
        "items": [{"pmid": "31"}],
    }
    (tmp_path / "new.json").write_text(json.dumps(page))
    report, plan = cli["intake"]([old, new], tmp_path, [("old", "new")])
    row = dict(
        plan[0],
        observed=page["observed"],
        total=1,
        pmids=["31"],
        sha256=report["ready"]["new"],
    )
    receipts = {"new": row}
    replay = cli["replay_intake"]
    assert replay(tmp_path, report, receipts) == {
        "ready": 1,
        "excluded": 1,
        "zero_hits": 0,
        "replaced": 1,
        "prior_pmids": 0,
    }
    for change in [
        {"pmids": ["32"]},
        {"observed": "2027-01-02"},
        {"total": 2},
        {"sha256": "0" * 64},
    ]:
        with pytest.raises(ValueError, match="receipt"):
            replay(tmp_path, report, {"new": row | change})
    with pytest.raises(ValueError, match="IDs"):
        replay(tmp_path, report, {})
    (tmp_path / "old.json").write_text(json.dumps(page | {"q": "older"}))
    with pytest.raises(ValueError):
        replay(tmp_path, report, receipts)


@pytest.mark.asyncio
async def test_s30_pituitary_challenges_and_disease_confounding():
    h = PharmacyHarness()
    for q, p, pmids, warning in [
        ("raloxifene hydrochloride", "dexamethasone", {"12737677"}, "基礎濃度"),
        (
            "flunarizine",
            "thyrotropin-releasing hormone",
            {"3133923", "3139830"},
            "基礎泌乳素",
        ),
        (
            "flunarizine",
            "gonadotropin-releasing hormone",
            {"3133923", "3113975"},
            "鹽型",
        ),
        ("carbimazole", "theophylline", {"6488685"}, "無法單獨歸因"),
        ("carbimazole", "thyrotropin-releasing hormone", {"413302"}, "T4"),
    ]:
        result = await h.query(q, intent="interaction", context={"partner": p})
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == pmids
        assert any(warning in w for w in result.warnings)
    assert lookup("flunarizine", partner="insulin")["resolution"] == "unknown"
    assert lookup("carbimazole", partner="iopanoic acid")["resolution"] == "unknown"


@pytest.mark.asyncio
async def test_s31_probe_number_and_renal_arms_remain_separate():
    h = PharmacyHarness()
    for q, p, pmids, warning in [
        ("pyridostigmine bromide", "pirenzepine", {"8310710"}, "個別合用效應"),
        ("ranitidine", "pyridostigmine bromide", {"8310710"}, "個別合用效應"),
        (
            "pyridostigmine bromide",
            "growth hormone-releasing hormone",
            {"3093909", "1680365", "3020850"},
            "刺激次數",
        ),
        ("hyoscine butylbromide", "glucagon", {"22270141"}, "腸蠕動"),
        ("hyoscine butylbromide", "esmolol", {"16296368"}, "心率"),
    ]:
        result = await h.query(q, intent="interaction", context={"partner": p})
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == pmids
        assert any(warning in w for w in result.warnings)
        if pmids == {"8310710"}:
            study = page["claims"][0]["studies"][0]
            assert study["measurements"]["patient_n"] == (
                9 if p == "pirenzepine" else 10
            )
            assert study["direction"] == (
                "decreased" if p == "pirenzepine" else "no_significant_change"
            )
    assert lookup("hyoscine", partner="esmolol")["resolution"] == "unknown"
    assert (
        lookup("hyoscine butylbromide", partner="fentanyl")["resolution"] == "unknown"
    )


@pytest.mark.asyncio
async def test_s32_endpoints_keep_study_route_and_formulation_limits():
    h = PharmacyHarness()
    for q, p, pmids, warning in [
        (
            "insulin glargine",
            "insulin lispro",
            {"22564116", "20150302"},
            "不可據此混合注射",
        ),
        ("insulin glargine", "exenatide", {"21138825", "29473704"}, "基礎胰島素劑量"),
        ("chlorpheniramine maleate", "methacholine", {"6354023"}, "149804"),
        ("histamine", "chlorpheniramine maleate", {"6179976", "6354023"}, "鼻阻力"),
        ("clobetasol propionate", "histamine", {"11156588", "8884147"}, "風團"),
        ("clobetasol propionate", "ketoconazole", {"21707573"}, "交替"),
    ]:
        result = await h.query(q, intent="interaction", context={"partner": p})
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == pmids
        assert any(warning in w for w in result.warnings)
        if p in {"exenatide", "ketoconazole"}:
            assert page["resolution"] == "add_on_only"
            assert all(
                c.get("joint_response") and "affected" not in c for c in page["claims"]
            )
        if "6354023" in pmids:
            study = next(
                x for x in page["claims"][0]["studies"] if x["pmid"] == "6354023"
            )
            assert study["measurements"]["pc20_fold"] == (
                1.85 if p == "methacholine" else 14.2
            )
    assert lookup("clobetasol", partner="codeine")["resolution"] == "unknown"
    assert (
        lookup("chlorpheniramine maleate", partner="phenylpropanolamine hcl")[
            "resolution"
        ]
        == "unknown"
    )


def test_s33_xml_direct_range_must_be_unique_and_complete(tmp_path):
    import hashlib

    xml_hash = runpy.run_path(str(SCRIPT))["xml_hash"]
    source = tmp_path / "source.xml"
    section = "<sec><title>RESULTS</title><p>one</p><p><bold>two</bold></p><p>three</p><p> </p></sec>"
    template = '<article><front><article-meta><article-id pub-id-type="pmid">12345</article-id></article-meta></front><body>{}</body></article>'
    source.write_text(template.format(section))
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    assert xml_hash(source, "12345", "RESULTS / p[2-3]") == digest
    assert xml_hash(source, "12345", "RESULTS / p[1]") == digest
    for locator in [
        "RESULTS / p[0]",
        "RESULTS / p[1-4]",
        "RESULTS / p[3-2]",
        "RESULTS / p[5]",
        "RESULT / p[1]",
    ]:
        with pytest.raises(ValueError):
            xml_hash(source, "12345", locator)
    source.write_text(template.format(section * 2))
    with pytest.raises(ValueError, match="ambiguous"):
        xml_hash(source, "12345", "RESULTS / p[1]")


@pytest.mark.asyncio
async def test_s33_trial_boundaries_and_early_late_aspart_exposure():
    h = PharmacyHarness()
    for q, p, pmids, warning in [
        ("cefixime", "irinotecan", {"16446328"}, "等劑量"),
        ("leuprorelin acetate", "chlormadinone acetate", {"11019371"}, "12556096"),
        ("leuprorelin acetate", "estriol", {"10685331"}, "陰道製劑"),
        ("estriol", "phenylpropanolamine", {"2227611", "6541387"}, "栓劑"),
        ("estriol", "ethinylestradiol", {"2972159"}, "desogestrel"),
        ("estriol", "glatiramer acetate", {"26621682"}, "信賴區間"),
        ("insulin aspart", "recombinant human hyaluronidase", {"23043164"}, "首小時"),
        ("insulin detemir", "insulin aspart", {"20504899"}, "混合注射"),
    ]:
        result = await h.query(q, intent="interaction", context={"partner": p})
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == pmids
        assert any(warning in w for w in result.warnings)
        if p == "glatiramer acetate":
            assert page["resolution"] == "add_on_only"
        elif q == "insulin aspart":
            study = page["claims"][0]["studies"][0]
            assert (
                study["direction"] == "mixed" and study["locator"] == "RESULTS / p[2-3]"
            )
            v = study["measurements"]
            assert (v["first_hour_pct"], v["beyond_two_hours_pct"], v["total_pct"]) == (
                266,
                41,
                101,
            )
    assert lookup("leuprolide acetate", partner="flutamide")["resolution"] == "unknown"
    assert lookup("estriol", partner="desogestrel")["resolution"] == "unknown"


@pytest.mark.asyncio
async def test_s34_diluents_and_tracers_never_authorize_a_presentation():
    h = PharmacyHarness()
    name = "pancreatin (pancreas powder)"
    assert load_graph("20270101-s33b").reviewed_name(name) is None
    for q, p, pmids, warning in [
        (name, "omeprazole", {"1984743", "8174440"}, "交互項"),
        ("cimetidine", name, {"3849459", "20572"}, "腸溶"),
        ("ferrous iron", "pancreatin", {"407393"}, "示蹤"),
        ("lidocaine", "dextrose", {"32122834"}, "溶媒"),
        ("dextrose", "2-chloroprocaine", {"14693594"}, "溶媒"),
        ("torsemide", "hydrochlorothiazide", {"19229529"}, "15592327"),
        ("trichlormethiazide", "calcitriol", {"8338977"}, "截斷"),
    ]:
        result = await h.query(q, intent="interaction", context={"partner": p})
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == pmids
        assert any(warning in w for w in result.warnings)
        if name in (q, p):
            assert page["name_match"]["clinical_transfer"] is False
    assert lookup("glucose monohydrate", partner="lidocaine")["resolution"] == "unknown"
    assert lookup("pancreatin", partner="cyanocobalamin")["resolution"] == "unknown"
    assert lookup("torsemide", partner="butizid")["resolution"] == "unknown"


@pytest.mark.asyncio
async def test_review_tables_keep_direction_pages_and_evidence_separate():
    h = PharmacyHarness()
    response = await h.query(
        "ketoconazole", intent="interaction", context={"partner": "silodosin"}
    )
    page = response.data["provider_results"]["ddi-evidence"]
    assert response.status == "partial" and len(response.sources) == 1
    assert page["counts"]["trial_reviews"] == 2
    assert page["resolution"] == "regulatory_only"
    assert not page["research"] and not page["claims"]
    first = lookup("silodosin", limit=1, partner="ketoconazole")
    second = lookup(
        "silodosin", limit=1, partner="ketoconazole", cursor=first["next_cursor"]
    )
    assert first["trial_reviews"] + second["trial_reviews"] == page["trial_reviews"]
    assert not second["next_cursor"]
    assert [t["measurements"][1]["estimate"] for t in page["trial_reviews"]] == [
        3.18,
        2.91,
    ]
    assert all(
        t["affected"] == "silodosin"
        and not t["clinical_transfer"]
        and t["pmid"] is None
        for t in page["trial_reviews"]
    )
    assert "trial_reviews" not in lookup("silodosin", role="substrate")
    assert "trial_reviews" not in lookup("12412820", system="pmid")
    assert "trial_reviews" not in lookup(
        "silodosin", partner="ketoconazole", system="compare"
    )
    assert "trial_reviews" not in load_graph("20270101-s34b").lookup(
        "silodosin", DDIFilters(), 10
    )
    assert lookup("silodosin", limit=1)["uncertainty"] == "unresolved"
    row = lookup("digoxin", partner="silodosin")["trial_reviews"][0]
    assert row["affected"] == "digoxin"
    assert {v["value"] for v in row["conflict"]["values"]} == {6, 8}
    summary = lookup("cimetidine", partner="pramipexole")["trial_reviews"][0]
    assert summary["kind"] == "review_summary" and summary["trial_id"] is None
    assert summary["measurements"][0]["scale"] == "increase_percent"
    assert not lookup("selegiline", partner="pramipexole")["trial_reviews"][0][
        "measurements"
    ]
    partner = "paroxetine hydrochloride"
    assert "trial_reviews" not in lookup("atomoxetine", partner=partner)
    response = await h.query(
        "atomoxetine (hydrochloride)",
        intent="interaction",
        context={"partner": partner},
    )
    assert any("給藥日" in warning for warning in response.warnings)
    page = response.data["provider_results"]["ddi-evidence"]
    assert page["uncertainty"] == "unresolved"
    row = page["trial_reviews"][0]
    assert row["n"] == 14 and row["measurements"][1]["ci90"] == [5.57, 7.58]
    check = row["publication_check"]
    assert (
        check["candidate_pmid"] == "12412820" and check["review"] != check["abstract"]
    )


def test_fda_trial_rejects_misattribution_and_incomplete_differences():
    raw = read_batch("ddi_regulatory_20270101.json")
    for case in range(7):
        data = json.loads(raw)
        rows = data["observations"]
        pdf = data["documents"]["NDA022206"]["pdf"]
        if case == 0:
            pdf["url"] = pdf["url"].replace("022206", "021411")
        elif case == 1:
            pdf["sha256"] = "abc"
        elif case == 2:
            rows.append(rows[0])
        elif case == 3:
            rows[1]["measurements"][0]["ci90"] = [1, 2]
        elif case == 4:
            rows[2]["conflict"]["values"][1]["value"] = 6
        elif case == 5:
            rows[0]["nda"] = "NDA021411"
        else:
            rows[-1]["publication_check"]["abstract"] = "12–16"
        with pytest.raises(ValueError):
            TrialReviews.model_validate(data).index()


def test_trial_source_chain():
    reviews = TrialReviews.model_validate_json(
        read_batch("ddi_regulatory_20270101.json")
    )
    assert len(reviews.index()) == 6
    if not (base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")):
        return
    root = Path(base) / "agency35"
    for nda, doc in reviews.documents.items():
        filename = doc.pdf.url.rsplit("/", 1)[1]
        application = root / (nda + ".json")
        index = root / (nda[3:] + "-toc.html")
        for path, receipt in (
            (application, doc.application),
            (index, doc.index),
            (root / (nda[3:] + "-" + filename), doc.pdf),
        ):
            raw = path.read_bytes()
            assert (
                len(raw) == receipt.bytes
                and hashlib.sha256(raw).hexdigest() == receipt.sha256
            )
        (record,) = json.loads(application.read_bytes())["results"]
        assert (
            record["application_number"] == nda
            and record["products"][0]["brand_name"] == doc.brand
        )
        (original,) = [
            s
            for s in record["submissions"]
            if s["submission_type"] == "ORIG" and s["submission_status"] == "AP"
        ]
        assert original["submission_status_date"] == doc.approved.strftime("%Y%m%d")
        assert doc.index.url in {
            r["url"].replace("http://", "https://")
            for r in original["application_docs"]
            if r["type"] == "Review"
        }
        assert filename.encode() in index.read_bytes()
    check = reviews.observations[-1].publication_check
    capture = json.loads((Path(base) / "hits/s35-atom-parox-recheck.json").read_bytes())
    (article,) = [a for a in capture["items"] if a["pmid"] == check.candidate_pmid]
    assert (
        hashlib.sha256(article["abstract"].encode()).hexdigest()
        == check.abstract_sha256
    )


@pytest.mark.asyncio
async def test_s35_same_skin_probe_different_arms():
    h = PharmacyHarness()
    probe = "methyl nicotinate"
    r = await h.query(probe, sources=["ddi-evidence"])
    data = r.data["provider_results"]["ddi-evidence"]
    assert any("封包" in w for w in r.warnings)
    assert set(data["research"]) == {"2364573"}
    assert len(data["claims"]) == 5
    for claim in data["claims"]:
        (study,) = claim["studies"]
        assert study["study_condition"]["index_drug"] == probe
        assert study["measurements"]["study_n"] == 16
    s = lookup("clobetasol propionate", partner=probe)["claims"][0]["studies"][0]
    assert s["direction"] == "mixed"
    assert (s["measurements"]["early_min"], s["measurements"]["late_h"]) == (30, 44)
    for name in ["clobetasol", "ibuprofen"]:
        assert lookup(name, partner=probe)["resolution"] == "unknown"


@pytest.mark.asyncio
async def test_hcg_challenges_and_distinct_ingredient_evidence():
    h = PharmacyHarness()
    g = "gonadotropin chorionic"
    for partner, pmids in [
        ("testolactone", {"3923019", "3922804"}),
        ("sulpiride", {"6643949", "3182393", "956353", "7074975"}),
        ("bromocriptine", {"1899397", "7074975"}),
    ]:
        r = await h.query(partner, intent="interaction", context={"partner": g})
        page = r.data["provider_results"]["ddi-evidence"]
        assert r.status == "partial" and page["uncertainty"] == "unresolved"
        assert set(page["research"]) == pmids
        assert any("激發" in w for w in r.warnings)
    assert set(lookup(g, partner="metformin")["research"]) == {"10611182", "11726572"}
    assert not lookup(g, partner="bromocriptine (mesylate)")["research"]
    for name, co, expected, word in [
        (
            "human albumin",
            "furosemide",
            {"11511790", "9987087", "19142668", "42413681"},
            "排鈉",
        ),
        ("human albumin", "terlipressin", {"40609902"}, "事後次群"),
        ("tacrolimus", "human albumin", {"18089356"}, "不能判定等效"),
        ("atomoxetine", "yohimbine", {"22311903"}, "急性升壓"),
        (g, "clomiphene citrate", {"4079381"}, "組內"),
    ]:
        r = await h.query(name, intent="interaction", context={"partner": co})
        assert set(r.data["provider_results"]["ddi-evidence"]["research"]) == expected
        assert any(word in w for w in r.warnings)


@pytest.mark.asyncio
async def test_trial_alias_does_not_identify_the_dispensed_drug():
    record = json.loads(
        (SCRIPT.parents[1] / "docs/architecture/atc3/s36-access.json").read_text()
    )
    assert not record["salt_transfer"] and not record["clinical_transfer"]
    assert record["status"] == "unresolved"
    co = "pyridostigmine bromide"
    r = await PharmacyHarness().query(
        "atomoxetine", intent="interaction", context={"partner": co}
    )
    page = r.data["provider_results"]["ddi-evidence"]
    assert r.status == "partial" and set(page["research"]) == {"30571543"}
    assert not lookup("atomoxetine (hydrochloride)", partner=co)["research"]
    assert any("NCT00223691" in w for w in r.warnings)
    assert {(record[k]["url"], record[k]["sha256"]) for k in ("registry", "label")} <= {
        (str(s.uri), s.version) for s in r.sources
    }
    doc = read_batch(record["application"]["source"])
    assert hashlib.sha256(doc).hexdigest() == record["application"]["source_sha256"]
    assert (
        json.loads(doc)["documents"]["NDA021411"]["application"]["sha256"]
        == record["application"]["sha256"]
    )


@pytest.mark.asyncio
async def test_l_carnitine_bound_spelling_and_endpoint_limits():
    h = PharmacyHarness()
    for partner, pmids, warning in (
        ("insulin", {"17047160"}, "血漿總肉鹼"),
        ("valproate", {"9258962", "8232957"}, "脂肪酸氧化"),
        ("levothyroxine", {"11502782"}, "抑制 TSH"),
    ):
        r = await h.query(
            "carnitine l-", intent="interaction", context={"partner": partner}
        )
        page = r.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == pmids
        assert page["counts"]["claims"] == 1
        assert any(warning in w for w in r.warnings)
        assert any("藥證成分" in w for w in r.warnings)
    assert not lookup("carnitine l-", partner="insulin aspart")["research"]
    for name in ("acetyl-l-carnitine", "carnitine", "propionyl-l-carnitine"):
        assert not lookup(name, partner="insulin")["research"]


def test_intake_receipts_are_exact_and_not_published_on_failure(tmp_path):
    cli = runpy.run_path(str(SCRIPT))
    row = {"id": "a", "q": "one", "limit": 2}
    page = {
        "q": "one",
        "limit": 2,
        "total": 1,
        "observed": "2027-01-01",
        "warnings": [],
        "items": [{"pmid": "9"}],
    }
    (tmp_path / "a.json").write_text(json.dumps(page))
    dest = {}
    with pytest.raises(ValueError, match="Duplicate"):
        cli["intake"]([row, row], tmp_path, [], emit_receipts=dest)
    assert dest == {}
    report, plan = cli["intake"](
        [row, row | {"id": "missing"}], tmp_path, [], emit_receipts=dest
    )
    assert dest == {
        "a": plan[0]
        | {
            "observed": "2027-01-01",
            "total": 1,
            "pmids": ["9"],
            "sha256": report["ready"]["a"],
        }
    }
    assert cli["replay_intake"](tmp_path, report, dest)["excluded"] == 1
    with pytest.raises(ValueError, match="empty"):
        cli["intake"]([row], tmp_path, [], emit_receipts=dest)


def test_numbered_results_require_an_exact_parent_and_one_paragraph(tmp_path):
    digest = runpy.run_path(str(SCRIPT))["xml_hash"]
    path = tmp_path / "article.xml"
    section = "<sec><title>3.2. Effect</title><p>First</p><p>Second</p></sec>"
    template = '<article><front><article-meta><article-id pub-id-type="pmid">11</article-id></article-meta></front><body><sec><title>3. Results</title>{}</sec></body></article>'
    path.write_text(template.format(section))
    locator = "3. Results / 3.2. Effect / p[2]"
    assert digest(path, "11", locator) == hashlib.sha256(path.read_bytes()).hexdigest()
    for bad in (
        locator[3:],
        locator.replace("3.2.", "3.1."),
        locator.replace("[2]", "[3]"),
    ):
        with pytest.raises(ValueError):
            digest(path, "11", bad)
    with pytest.raises(ValueError):
        digest(path, "12", locator)
    path.write_text(template.format(section * 2))
    with pytest.raises(ValueError):
        digest(path, "11", locator)


@pytest.mark.asyncio
async def test_antigen_reports_hold_conflicts_and_do_not_split_combinations():
    doc = json.loads(
        (SCRIPT.parents[1] / "docs/architecture/atc3/s38-access.json").read_text()
    )
    first, second = doc["registries"]
    h = PharmacyHarness()
    rabies = "inactivated rabies virus"
    tt = "tetanus toxoid"
    for query, partner, ids, sources, reason, held in [
        (tt, "abatacept", {"17425783", "23962535"}, [], "組別加總", True),
        (tt, "fingolimod", {"25636714"}, [], "跨 1", False),
        (rabies, "doxycycline", {"31743394"}, [first, doc["label"]], "次要終點", True),
        ("chloroquine", rabies, {"31743394"}, [first, doc["label"]], "次要終點", True),
        (
            rabies,
            "japanese encephalitis vaccine",
            {"26005163", "26994987"},
            [second],
            "共用受試者",
            False,
        ),
    ]:
        result = await h.query(
            query, intent="interaction", context={"partner": partner}
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert (page["uncertainty"] == "unresolved") == held
        assert (result.status == "partial") == held
        assert set(page["research"]) == ids
        assert any(reason in warning for warning in result.warnings)
        assert {(s["url"], s["sha256"]) for s in sources} <= {
            (str(s.uri), s.version) for s in result.sources
        }
    for partner in ["atovaquone", "proguanil"]:
        assert not lookup(rabies, partner=partner)["research"]
    for drug in ["polaprezinc", "ferrous sulfate", "sodium ferric gluconate complex"]:
        response = await h.query(
            "epoetin alfa", intent="interaction", context={"partner": drug}
        )
        assert response.status == "partial"
        assert (
            response.data["provider_results"]["ddi-evidence"]["resolution"]
            == "add_on_only"
        )
    assert not lookup("epoetin alfa", partner="zinc gluconate")["research"]


@pytest.mark.asyncio
async def test_s39_pge2_name_evidence_is_scoped_and_route_limited():
    h = PharmacyHarness()
    source = json.loads(
        (SCRIPT.parents[1] / "docs/architecture/atc3/s39-access.json").read_text()
    )["label"]
    for drug, partner, pmids, held in [
        ("PGE2", "salbutamol", {"7135277"}, False),
        ("propranolol", "prostaglandin E2", {"7135277", "7332739"}, False),
        ("dinoprostone", "methacholine", {"1948791", "6753224", "9872814"}, True),
        ("histamine", "PGE2", {"6753224", "925375"}, False),
        ("prostaglandin E2", "lysine acetylsalicylate", {"8564100", "8564099"}, True),
    ]:
        result = await h.query(drug, intent="interaction", context={"partner": partner})
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == pmids
        assert (page["uncertainty"] == "unresolved") == held
        assert any("陰道錠" in w for w in result.warnings)
        assert (source["url"], source["sha256"]) in {
            (str(s.uri), s.version) for s in result.sources
        }
    preview = json.loads(
        (SCRIPT.parents[1] / "docs/architecture/atc3/s39-access.json").read_text()
    )["pramipexole"]
    result = await h.query(
        "pramipexole",
        intent="interaction",
        context={"partner": "cocaine hydrochloride"},
    )
    assert any("事後" in w and "動物" in w for w in result.warnings)
    assert (preview["url"], preview["sha256"]) in {
        (str(s.uri), s.version) for s in result.sources
    }
    assert not lookup("PGE2", partner="aspirin")["research"]
    assert not lookup("prostaglandin E1", partner="salbutamol")["research"]


@pytest.mark.asyncio
async def test_s39_levamisole_preserves_antigens_arms_and_contrasts():
    h = PharmacyHarness()
    for partner, pmids, warn in [
        ("tetanus toxoid", {"24341659"}, "月別分母"),
        ("diphtheria toxoid", {"863523"}, "白喉抗原"),
        ("dinitrochlorobenzene", {"6985836", "7051958"}, "皮膚激發物"),
        ("albendazole", {"15324466"}, "歷史單用"),
        ("ivermectin", {"15324466"}, "歷史單用"),
    ]:
        r = await h.query(
            "levamisole", intent="interaction", context={"partner": partner}
        )
        assert set(r.data["provider_results"]["ddi-evidence"]["research"]) == pmids
        assert any(warn in w for w in r.warnings)
    page = lookup("levamisole", partner="hepatitis b vaccine")
    assert page["uncertainty"] == "unresolved"
    assert set(page["research"]) == {"28732435", "21876312", "12072104", "18518938"}


def test_trial_visits_use_arm_ids_and_reject_ambiguous_denominators():
    extract = runpy.run_path(str(SCRIPT))["trial_visits"]
    groups = [{"id": g, "title": g.upper()} for g in "ab"]

    def denom(a, b):
        return [
            {
                "units": "Participants",
                "counts": [
                    {"groupId": g, "value": str(n)}
                    for g, n in zip("ab", (a, b), strict=True)
                ],
            }
        ]

    values = [{"groupId": g, "value": "1.0", "spread": "0.2"} for g in "ba"]
    visit = {
        "title": "Week 2",
        "denoms": denom(2, 3),
        "categories": [{"measurements": values}],
    }
    outcome = {
        "title": "Trough",
        "groups": groups,
        "reportingStatus": "POSTED",
        "denoms": denom(5, 5),
        "classes": [visit],
        "timeFrame": "2 weeks",
        "paramType": "MEAN",
        "dispersionType": "Standard Deviation",
        "unitOfMeasure": "ng/mL",
    }

    def run(row):
        trial = {
            "hasResults": True,
            "protocolSection": {
                "identificationModule": {"nctId": "NCT12345678"},
                "statusModule": {
                    "lastUpdatePostDateStruct": {"type": "ACTUAL", "date": "2025-01-01"}
                },
            },
            "resultsSection": {"outcomeMeasuresModule": {"outcomeMeasures": [row]}},
        }
        return extract(json.dumps(trial).encode(), "NCT12345678", ["Trough"])[
            "outcomes"
        ]["Trough"]

    result = run(outcome)["visits"]["Week 2"]
    assert result["a"]["n"] == 2 and result["b"]["n"] == 3
    for change in (
        {"classes": [visit, visit]},
        {"classes": []},
        {"paramType": "MEDIAN"},
        {"groups": groups * 2},
        {"denoms": denom(1, 5)},
        {"classes": [dict(visit, denoms=[])]},
        {"classes": [dict(visit, categories=[{"measurements": values[1:]}])]},
    ):
        with pytest.raises(ValueError):
            run(outcome | change)


@pytest.mark.asyncio
async def test_s41_trial_arms_prodrug_and_historical_comparison():
    root = SCRIPT.parents[1] / "docs/architecture/atc3"
    visits = json.loads((root / "s41-visits.json").read_bytes())
    levels, ratio = visits["outcomes"].values()
    assert [levels["visits"]["Week 12"][k]["n"] for k in ("OG000", "OG001")] == [12, 11]
    assert levels["visits"]["Week 24"]["OG000"] == {"mean": 0.411, "sd": 0.143, "n": 13}
    assert ratio["status"] == "not_calculated" and not any(
        ratio["participants"].values()
    )
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        raw = (Path(base) / "s41-NCT03577171.json").read_bytes()
        assert (
            runpy.run_path(str(SCRIPT))["trial_visits"](
                raw, visits["nct"], list(visits["outcomes"])
            )
            == visits
        )
    h = PharmacyHarness()
    for drug, partner, pid, warning in [
        ("vebicorvir", "entecavir", "35697332", "未計算谷峰比"),
        ("entecavir", "hydronidone", "36477590", "外推"),
        ("entecavir", "bepirovirsen", "39950613", "歷史對照"),
        ("entecavir", "adefovir", "17675455", "前驅藥"),
        ("griseofulvin", "liraglutide", "26426736", "37%"),
    ]:
        r = await h.query(drug, intent="interaction", context={"partner": partner})
        assert set(r.data["provider_results"]["ddi-evidence"]["research"]) == {pid}
        assert any(warning in w for w in r.warnings)
        if pid == "35697332":
            assert (visits["url"], visits["sha256"]) in {
                (str(s.uri), s.version) for s in r.sources
            }
    assert not lookup("entecavir", partner="adefovir dipivoxil")["research"]
    assert not lookup("griseofulvin", partner="semaglutide")["research"]


@pytest.mark.asyncio
async def test_s42_measurement_timing_and_combination_boundaries():
    h = PharmacyHarness()
    access = json.loads(
        (SCRIPT.parents[1] / "docs/architecture/atc3/s42-access.json").read_bytes()
    )["studies"]
    for drug, partner, pmid, warn in [
        ("ranibizumab", "acetazolamide", "25081290", "主要終點"),
        ("ranibizumab", "brinzolamide", "27905340", "注射程序"),
        ("brimonidine and timolol", "ranibizumab", "20408074", "固定複方"),
        ("oxaliplatin", "riluzole", "32607598", "試驗計畫"),
        ("riluzole", "sorafenib", "37036756", "歷史資料"),
        ("riluzole", "fluvoxamine", "29045303", "非隨機合用"),
    ]:
        r = await h.query(drug, intent="interaction", context={"partner": partner})
        assert set(r.data["provider_results"]["ddi-evidence"]["research"]) == {pmid}
        assert any(warn in w for w in r.warnings)
        if pmid in ("29045303", "37036756"):
            key = "response_sha256" if pmid == "29045303" else "xml_sha256"
            assert access[pmid][key] in {s.version for s in r.sources}
    for single in ("brimonidine", "timolol", "apraclonidine"):
        assert not lookup("ranibizumab", partner=single)["research"]
    assert not lookup("riluzole", partner="ciprofloxacin")["research"]


@pytest.mark.asyncio
async def test_s43_ingredient_only_names_and_distinct_arms():
    h = PharmacyHarness()
    for drug, partner, pmid, warn in [
        ("oxybuprocaine", "fluorescein", "2318583", "鹽型"),
        ("fluorescein", "oxybuprocaine", "2318583", "鹽型"),
        ("calcipotriol", "betamethasone dipropionate", "27306589", "紅度"),
        ("calcipotriol", "betamethasone 17-valerate", "9892908", "共用"),
        ("clobetasone 17-butyrate", "calcipotriol", "9892908", "共用"),
        ("tazarotene", "norethindrone and ethinylestradiol", "15244497", "口服"),
        ("tazarotene", "halobetasol propionate", "30909333", "事後分析"),
    ]:
        r = await h.query(drug, intent="interaction", context={"partner": partner})
        page = r.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == (
            {pmid, "12444337"} if pmid == "27306589" else {pmid}
        )
        assert any(warn in w for w in r.warnings)
        if pmid == "2318583":
            assert not page["name_match"]["clinical_transfer"]
            assert any(s.uri.endswith("/10672874/") for s in r.sources)
        if pmid == "27306589":
            ledger = json.loads(
                (
                    SCRIPT.parents[1] / "docs/architecture/atc3/s43-access.json"
                ).read_bytes()
            )
            assert ledger["studies"][pmid]["xml_sha256"] in {
                s.version for s in r.sources
            }
    for name, partner in [
        ("fluorescein", "oxybuprocaine hydrochloride"),
        ("calcipotriol", "betamethasone"),
        ("tazarotene", "norethindrone"),
        ("tazarotene", "ethinylestradiol"),
    ]:
        assert lookup(name, partner=partner)["resolution"] == "unknown"
    graph = load_graph.__wrapped__("20270101-s43b")
    graph.reports["research"]["10672874"]["abstract_sha256"] = "0" * 64
    assert graph.reviewed_name("oxybuprocaine") is None


@pytest.mark.asyncio
async def test_pair_order_does_not_override_the_study_endpoint():
    h = PharmacyHarness()
    for name, partner, pid, drug in [
        ("calcipotriol", "hydrocortisone", "20732849", "calcipotriol"),
        ("hydrocortisone", "calcipotriol", "20732849", "calcipotriol"),
        ("liraglutide", "griseofulvin", "26426736", "griseofulvin"),
        ("riluzole", "fluvoxamine", "29045303", "riluzole"),
        ("ranibizumab", "acetazolamide", "25081290", "ranibizumab"),
    ]:
        r = await h.query(name, intent="interaction", context={"partner": partner})
        page = r.data["provider_results"]["ddi-evidence"]
        (claim,) = page["claims"]
        assert claim["role_scope"] == "endpoint_only"
        assert not {"affected", "coadministered"}.intersection(claim)
        assert claim["studies"][0]["study_condition"]["index_drug"] == drug
        assert any("方向僅指研究終點" in w for w in r.warnings)
        assert lookup(pid, system="pmid")["claims"][0]["role_scope"] == "endpoint_only"
    original = next(c for c in load_graph().reports["claims"] if c["id"] == claim["id"])
    assert original["affected"] == "acetazolamide"
    exact = lookup("phenylephrine", partner="benoxinate")["claims"][0]
    assert exact["affected"] == "phenylephrine" and "role_scope" not in exact
    assert lookup("adapalene", partner="lymecycline")["claims"][0]["joint_response"]


@pytest.mark.asyncio
async def test_s44_insert_stop_and_concurrent_use_boundaries():
    h = PharmacyHarness()
    for drug, partner in [
        ("acitretin", "methotrexate"),
        ("methotrexate", "acitretin"),
        ("acitretin", "tetracycline"),
        ("tetracyclines", "acitretin"),
        ("acitretin", "vitamin a"),
        ("acitretin", "retinoids"),
    ]:
        r = await h.query(drug, intent="interaction", context={"partner": partner})
        page = r.data["provider_results"]["ddi-evidence"]
        (stop,) = page["label_stops"]
        assert "禁忌" in r.warnings[0] and r.status == "partial"
        assert stop["status"] == "contraindicated" and not stop["clinical_transfer"]
        assert set(stop["pair"]) == {drug, partner}
        assert stop["source_sha256"] in {x.version for x in r.sources}
        if "methotrexate" in stop["pair"]:
            assert set(page["research"]) == {"18273721"}
            assert page["claims"][0]["role_scope"] == "endpoint_only"
        else:
            assert page["resolution"] == "regulatory_only" and not page["research"]
    assert "label_stops" not in load_graph("20270101-s43b").lookup(
        "acitretin", DDIFilters(partner="tetracycline"), 10
    )
    assert "label_stops" not in lookup("methotrexate", partner="etretinate")
    assert "label_stops" not in lookup("acitretin", partner="gemfibrozil")
    assert len(lookup("acitretin", limit=1)["label_stops"]) == 4
    assert (
        lookup("18273721", system="pmid")["label_stops"][0]["permit"]
        == "衛署藥輸字第022118號"
    )
    assert not lookup("adapalene", partner="clindamycin")["research"]
    for drug, partner, warning in [
        ("adapalene", "clindamycin phosphate", "離體大鼠"),
        ("adapalene", "benzoyl peroxide", "早晚分用"),
        ("nadifloxacin", "adapalene", "乳膏基劑"),
        ("acitretin", "ethanol", "問卷"),
        ("acitretin", "gemfibrozil", "交叉試驗"),
    ]:
        r = await h.query(drug, intent="interaction", context={"partner": partner})
        assert any(warning in w for w in r.warnings)


@pytest.mark.asyncio
async def test_s45_brand_and_dose_evidence_is_confined_to_the_trial():
    doc = json.loads(
        (
            Path(__file__).resolve().parents[1]
            / "docs/architecture/atc3/s45-identity.json"
        ).read_text()
    )
    h = PharmacyHarness()
    a = "atomoxetine (hydrochloride)"
    b = "dextroamphetamine"
    for drug, partner in ((a, b), (b, a)):
        r = await h.query(drug, intent="interaction", context={"partner": partner})
        assert set(r.data["provider_results"]["ddi-evidence"]["research"]) == {
            doc["pmid"]
        }
        assert len(r.sources) == 3
        assert {doc["preview_sha256"], doc["label"]["sha256"]} <= {
            s.version for s in r.sources
        }
        assert any(
            all(item["value"] in w for item in doc["discrepancies"]) and "不明" in w
            for w in r.warnings
        )
    for drug, partner in (("atomoxetine", b), (a, "amphetamine")):
        assert not lookup(drug, partner=partner)["research"]
    r = await h.query(a, intent="interaction", context={"partner": "midazolam"})
    assert any("未指明指標及方向" in w for w in r.warnings)
    assert len(r.sources) == 1 and all("Strattera" not in w for w in r.warnings)


@pytest.mark.asyncio
async def test_s46_parallel_arms_bind_comparison_to_its_own_denominator():
    h = PharmacyHarness()
    source = json.loads(
        (SCRIPT.parents[1] / "docs/architecture/atc3/s46-table.json").read_text()
    )
    for drug, partner in [("mirabegron", "silodosin"), ("silodosin", "mirabegron")]:
        r = await h.query(drug, intent="interaction", context={"partner": partner})
        data = r.data["provider_results"]["ddi-evidence"]
        (c,) = data["claims"]
        assert c["joint_response"] and "affected" not in c and "coadministered" not in c
        assert c["research_status"] == "section_checked"
        assert set(data["research"]) == {"38041752"}
        table = c["studies"][0]["silodosin_safety"]
        for field in (
            "arms",
            "reported_p",
            "locators",
            "unresolved",
            "next_step",
            "population",
            "license",
            "citation",
            "changes",
        ):
            assert source[field] == table[field]
        assert table["reported_p"]["orthostatic_hypotension_all"]["A-C"] is None
        assert table["sha256"] == source["source"]["sha256"]
        assert table["sha256"] in {s.version for s in r.sources}
        assert any("不能推定等效" in w for w in r.warnings)
    for drug in ("sildenafil", "tadalafil"):
        r = await h.query(drug, intent="interaction", context={"partner": "silodosin"})
        assert any("24 人" in w and "22 人" in w and "次數" in w for w in r.warnings)
        assert any("058393" in s.title for s in r.sources)
    assert not lookup("silodosin", partner="digoxin")["research"]
    assert "38041752" not in lookup("tamsulosin hcl", partner="mirabegron")["research"]


def test_s46_rejects_denominator_swaps_and_unbound_safety_table():
    raw = read_batch("ddi_batches/20270101-s46b.json")
    for key in ("p", "male", "lost", "role", "wrong_drug", "omit"):
        batch = json.loads(raw)
        decision = batch["decisions"][0]
        finding = decision["findings"][0]
        table = finding["silodosin_safety"]
        if key == "p":
            table["reported_p"]["anejaculation_male"]["A-C"] = 0.001
        elif key in ("male", "lost"):
            table["arms"]["C"][key] = 35
        elif key == "wrong_drug":
            decision["pair"] = ["tamsulosin", "mirabegron"]
        elif key == "role":
            finding["direction"] = "increased"
        else:
            del finding["silodosin_safety"]
        with pytest.raises(ValueError):
            EvidenceBatch.model_validate(batch)


def test_s47_preserves_salt_background_and_comparator():
    atr = "atracurium besylate"
    salt = "neostigmine methylsulfate"
    assert set(lookup(atr, partner="neostigmine")["research"]) == {"6305381"}
    assert lookup(atr, partner=salt)["resolution"] == "unknown"
    for partner in ("atropine", "glycopyrrolate"):
        d = lookup(partner, partner=salt)
        assert set(d["research"]) == {"484693"}
        item = d["claims"][0]["studies"][0]
        assert item["direction"] == "decreased"
        assert item["study_condition"]["index_drug"] == partner
        assert not item["study_condition"]["clinical_transfer"]
    cis = lookup("cisatracurium besylate", partner="isoflurane")["claims"][0][
        "studies"
    ][0]
    assert cis["direction"] == "reported"
    assert cis["study_condition"]["documented_background"] == [
        "succinylcholine",
        "nitrous oxide",
    ]
    assert (
        lookup("fluorometholone", partner="latanoprost")["resolution"] == "add_on_only"
    )


@pytest.mark.asyncio
async def test_s48_hydroxyurea_warning_is_pair_bound_even_for_shared_pmid():
    h = PharmacyHarness()
    hu, ddi = "hydroxyurea", "didanosine"
    ledger = json.loads(
        (SCRIPT.parents[1] / "docs/architecture/atc3/s48-warnings.json").read_bytes()
    )
    source = ledger["records"]["L01X-1"]["source"]
    for a, b in [(hu, ddi), (ddi, hu), (hu, "zidovudine"), (hu, "stavudine")]:
        result = await h.query(a, intent="interaction", context={"partner": b})
        data = result.data["provider_results"]["ddi-evidence"]
        refs = [s for s in result.sources if s.version == source["sha256"]]
        warning = [w for w in result.warnings if "HYDREA" in w]
        if ddi not in (a, b):
            assert not refs and not warning
            if b == "zidovudine":
                assert set(data["research"]) == {"11322264"}
            else:
                assert data["resolution"] == "unknown"
            continue
        assert result.status == "partial" and data["uncertainty"] == "unresolved"
        assert len(refs) == len(warning) == 1 and "胰臟炎" in warning[0]
        assert "023135" in refs[0].title
        claim = data["claims"][0]
        assert set(claim["signals"][0]["contexts"]) == {"11316999", "15905731"}
        assert data["open_questions"][0]["scope"] == "signal"
        studies = {s["pmid"]: s for s in claim["studies"]}
        assert set(studies) == {
            "18184078",
            "11322264",
            "11316999",
            "15905731",
            "10716503",
        }
        assert studies["11316999"]["measurements"]["dual_adjusted_rr"] == 8.56
        assert studies["10716503"]["measurements"]["triple_adjusted_rr"] == 7.8
        assert studies["15905731"]["direction"] == "no_significant_change"


def test_s48_rejects_unbound_warning_receipts():
    raw = read_batch("ddi_batches/20270101-s48b.json")
    check = runpy.run_path(str(SCRIPT))["check_warning_receipts"]
    ledger = SCRIPT.parents[1] / "docs/architecture/atc3/s48-warnings.json"
    valid = EvidenceBatch.model_validate_json(raw)
    check(valid.decisions, ledger)
    with pytest.raises(ValueError):
        check(valid.decisions, None)
    for field, value in [
        ("code", "AC00000000"),
        ("observed", "2027-01-02T00:00:00Z"),
        ("sha256", "0" * 64),
        ("section_sha256", {"5": "0" * 64}),
        ("clinical_transfer", True),
        ("pair", ["hydroxyurea", "stavudine"]),
    ]:
        doc = json.loads(raw)
        signal = next(r["signal"] for r in doc["decisions"] if r.get("signal"))
        signal["taiwan_warning"][field] = value
        with pytest.raises(ValueError):
            check(EvidenceBatch.model_validate(doc).decisions, ledger)


def test_s48_aspirin_add_on_and_factorial_endpoints_stay_separate():
    data = lookup("aspirin", partner="tranexamic acid")
    assert data["resolution"] == "reported"
    studies = {s["pmid"]: s for s in data["claims"][0]["studies"]}
    assert studies["12651635"]["design"] == "randomized_add_on"
    assert studies["30459103"]["measurements"]["interaction_p"] == 0.073
    assert set(lookup("tranexamic acid", partner="rivaroxaban")["research"]) == {
        "29106076"
    }


@pytest.mark.asyncio
async def test_s49_separate_arb_arms_and_no_transfer_between_reversal_groups():
    h = PharmacyHarness()
    for partner in ("irbesartan", "losartan"):
        response = await h.query(
            partner, intent="interaction", context={"partner": "torsemide"}
        )
        page = response.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == {"18399713"}
        assert any("15592327" in s.title for s in response.sources)
        study = page["claims"][0]["studies"][0]
        measures = study["measurements"]
        assert measures["group_n"] == 12 and measures["total_patients"] == 24
        if partner == "irbesartan":
            assert (
                measures["auc_per_dose_increase_pct"] == 13
                and measures["auc_p"] == 0.002
            )
        else:
            assert "auc_per_dose_increase_pct" not in measures
    tx = "tranexamic acid"
    result = await h.query("rivaroxaban", intent="interaction", context={"partner": tx})
    assert not any("15592327" in s.title for s in result.sources)
    assert any("超治療劑量" in w for w in result.warnings)
    assert set(result.data["provider_results"]["ddi-evidence"]["research"]) == {
        "29106076"
    }
    assert (
        lookup(tx, partner="desmopressin")["claims"][0]["studies"][0]["design"]
        == "randomized_add_on"
    )
    assert lookup(tx, partner="4F-PCC")["resolution"] == "unknown"


@pytest.mark.asyncio
async def test_s51_disputed_osmolarity_cannot_confirm_a_different_report():
    h = PharmacyHarness()
    t = "trichlormethiazide"
    for q, p in [(t, "tolvaptan"), ("tolvaptan", t)]:
        r = await h.query(q, intent="interaction", context={"partner": p})
        data = r.data["provider_results"]["ddi-evidence"]
        assert r.status == "partial" and data["uncertainty"] == "unresolved"
        assert data["open_questions"][0]["scope"] == "signal"
        assert set(data["research"]) == {"34480075"}
        obs = data["claims"][0]["studies"][0]["measurements"]
        assert (
            obs["combined_osm_sd_table"] == 27.4 and obs["combined_osm_sd_text"] == 38.1
        )
    pressure = lookup(t, partner="lisinopril")
    assert set(pressure["research"]) == {"9486936"} and not pressure["open_questions"]
    serum = pressure["claims"][0]["studies"][0]
    assert serum["measurements"]["monotherapy_n"] == 360
    assert "未列血鉀變化量" in serum["observation"]
    anticoag = lookup("warfarin", partner="teicoplanin")
    assert set(anticoag["research"]) == {"28674307"}
    assert "9407741" in anticoag["open_questions"][0]["reason"]
    assert anticoag["open_questions"][0]["scope"] == "endpoint"
    historical = load_graph("20270101-s51b").lookup(
        "teicoplanin", DDIFilters(partner="vancomycin"), 10
    )
    assert historical["resolution"] == "unknown"


def test_s50_three_doses_do_not_triple_the_population_or_import_retraction():
    data = lookup("betahistine", partner="selegiline")
    assert set(data["research"]) == {"37920833"}
    item = data["claims"][0]["studies"][0]
    values = item["measurements"]
    assert values["participants"] == 15 and "撤稿" in item["observation"]
    rows = json.loads(
        (SCRIPT.parents[1] / "docs/architecture/atc3/s51-tables.json").read_bytes()
    )["auc"]["rows"]
    for dose in (24, 48, 96):
        for tag, suffix in [("combined", " + S"), ("alone", "")]:
            assert values[f"{tag}_{dose}mg_auc"] == float(
                rows["Mean"][f"B{dose}{suffix}"]
            )
    assert lookup("betahistine", partner="clozapine")["resolution"] == "unknown"
    assert set(lookup("betahistine", partner="olanzapine")["research"]) == {"26839321"}


@pytest.mark.asyncio
async def test_s52_matched_controls_retain_study_roles_in_both_directions():
    h = PharmacyHarness()
    for pid, partner, dose, other in (
        ("31420703", "betahistine", 25, 8),
        ("3495259", "domperidone", 40, 30),
        ("21401214", "dimenhydrinate", 20, 40),
    ):
        for a, b in (("cinnarizine", partner), (partner, "cinnarizine")):
            r = await h.query(a, intent="interaction", context={"partner": b})
            (claim,) = r.data["provider_results"]["ddi-evidence"]["claims"]
            assert r.status == "partial" and any("等量單藥" in w for w in r.warnings)
            assert (
                claim["joint_response"]
                and not {"affected", "coadministered"} & claim.keys()
            )
            (study,) = claim["studies"]
            assert study["pmid"] == pid
            assert study["matched_monotherapy_mg"] == {
                "cinnarizine": dose,
                partner: other,
            }
    for field, value in [
        ("matched_monotherapy_mg", None),
        ("matched_monotherapy_mg", {"betahistine": 8}),
        ("matched_monotherapy_mg", {"betahistine": 8, "cinnarizine": 40}),
        ("pathways", ["CYP3A4"]),
        ("design", "human_pd"),
    ]:
        raw = json.loads(read_batch("ddi_batches/20270101-s52b.json"))
        finding = next(
            f
            for d in raw["decisions"]
            for f in d["findings"]
            if f["pmid"] == "31420703"
        )
        finding[field] = value
        with pytest.raises(ValueError):
            EvidenceBatch.model_validate(raw)


def test_s53_historical_clearances_keep_their_denominators_and_routes():
    for partner, pid, measurement, value in [
        ("irinotecan", "30657223", "clearance_l_h_m2", 11.1),
        ("fluorouracil", "30657223", "steady_state_clearance_l_h_m2", 72.6),
        ("docetaxel", "22790797", "clearance_l_h_m2", 24.3),
    ]:
        for a, b in (("aflibercept", partner), (partner, "aflibercept")):
            page = lookup(a, partner=b)
            assert set(page["research"]) == {pid}
            (claim,) = page["claims"]
            assert (
                claim["affected"] == partner
                and claim["coadministered"] == "aflibercept"
            )
            (study,) = claim["studies"]
            assert study["direction"] == "reported" and "眼內" in study["observation"]
            m = study["measurements"]
            assert m[measurement] == value
            if pid == "30657223":
                assert m["aflibercept_n"] == 62 and m[partner + "_n"] == 10
    for partner in ("cisplatin", "warfarin"):
        assert lookup("aflibercept", partner=partner)["resolution"] == "unknown"


@pytest.mark.asyncio
async def test_s53_agent_warns_on_nonconcurrent_iv_evidence_in_both_directions():
    h = PharmacyHarness()
    for a, b in [("aflibercept", "irinotecan"), ("docetaxel", "aflibercept")]:
        r = await h.query(a, intent="interaction", context={"partner": b})
        assert r.status == "partial"
        assert any("玻璃體內" in w for w in r.warnings)
        study = r.data["provider_results"]["ddi-evidence"]["claims"][0]["studies"][0]
        c = study["study_condition"]["historical_comparison"]
        assert not c["concurrent_control"] and c["route"] == "intravenous"
    for field, value in [
        ("drug", "cisplatin"),
        ("concurrent_control", True),
        ("references", []),
    ]:
        doc = json.loads(read_batch("ddi_batches/20270101-s53b.json"))
        doc["conditions"][0]["historical_comparison"][field] = value
        with pytest.raises(ValueError):
            EvidenceBatch.model_validate(doc)


@pytest.mark.asyncio
async def test_rabies_results_use_separate_study_populations():
    ledger = json.loads(
        (SCRIPT.parents[1] / "docs/architecture/atc3/s55-trials.json").read_text()
    )
    h = PharmacyHarness()
    for pid, partner, key, phrase in [
        ("38478634", "human rabies immunoglobulin", "s38-hrig", "213 對 69"),
        ("24873986", "menacwy-crm vaccine", "s55-NCT01466387", "99 對 98"),
    ]:
        source = ledger["sources"][key]
        for query, other in (
            ("inactivated rabies virus", partner),
            (partner, "inactivated rabies virus"),
        ):
            result = await h.query(
                query, intent="interaction", context={"partner": other}
            )
            page = result.data["provider_results"]["ddi-evidence"]
            assert set(page["research"]) == {pid}
            assert any(phrase in w for w in result.warnings)
            assert any(
                str(s.uri) == source["request"] and s.version == source["sha256"]
                for s in result.sources
            )
            assert not any("NCT02564471" in w for w in result.warnings)


@pytest.mark.asyncio
async def test_s57_protocols_are_directional_even_on_reverse_lookup():
    root = SCRIPT.parents[1] / "docs/architecture/atc3"
    records = json.loads((root / "product-114-s57b.json").read_bytes())["records"]
    logs = json.loads((root / "s57-replay.json").read_bytes())["sources"]
    h = PharmacyHarness()
    a = "alectinib hcl"
    b = "rizatriptan (benzoate)"
    x = "duloxetine( hydrochloride)"
    for seat, drug, partner, pid, target, trial in [
        ("L01E-2", a, "posaconazole", "27545757", a, "NP28990"),
        ("L01E-2", a, "rifampin", "27545757", a, "NP29042"),
        ("L01E-2", a, "esomeprazole", "27545320", a, "NP28991"),
        ("N02C-2", b, "propranolol", "11453892", b, None),
        ("N02C-2", b, "metoprolol", "11453892", b, None),
        ("N02C-2", b, "nadolol", "11453892", b, None),
        ("N06A-3", x, "desipramine", "12621382", "desipramine", None),
        ("N06A-3", x, "paroxetine", "12621382", x, None),
        ("N06A-3", x, "fluvoxamine", "18307373", x, None),
    ]:
        for q, other in [(drug, partner), (partner, drug)]:
            result = await h.query(q, intent="interaction", context={"partner": other})
            page = result.data["provider_results"]["ddi-evidence"]
            assert set(page["research"]) == {pid}
            (claim,) = page["claims"]
            (study,) = claim["studies"]
            condition = study["study_condition"]
            assert claim["affected"] == condition["index_drug"] == target
            assert claim["coadministered"] == ({drug, partner} - {target}).pop()
            assert condition["clinical_transfer"] is False
            hashes = {s.version for s in result.sources}
            assert records[seat]["captures"][0]["sha256"] in hashes
            assert any(s.title.startswith("FDA ·") for s in result.sources)
            assert {
                t
                for t, r in logs.items()
                if t.startswith("NP") and r["sha256"] in hashes
            } == ({trial} if trial else set())
            if trial:
                assert condition["metabolite"] == "M4"
                assert condition["measured_entity"] == "parent_and_metabolite"
            if partner in ("nadolol", "metoprolol"):
                assert claim["direction"] == "no_significant_change"
            if partner == "paroxetine":
                assert any("未達穩態" in w for w in result.warnings)
    for drug, partner in [
        (a, "midazolam"),
        (b, "moclobemide"),
        (b, "paroxetine"),
        (x, "warfarin"),
        (x, "theophylline"),
    ]:
        page = lookup(drug, partner=partner)
        assert not page["claims"]


@pytest.mark.asyncio
async def test_reviewed_protocol_spellings_require_the_exact_pair_and_snapshot():
    from pharmacy_mcp.domain.models.ddi import PROTOCOL_NAMES

    records = json.loads(
        (
            SCRIPT.parents[1] / "docs/architecture/atc3/product-114-s57b.json"
        ).read_bytes()
    )["records"]
    h = PharmacyHarness()
    for seat, drug, partner in [
        ("L01E-2", "alectinib hcl", "rifampin"),
        ("N02C-2", "rizatriptan (benzoate)", "nadolol"),
        ("N06A-3", "duloxetine( hydrochloride)", "desipramine"),
    ]:
        record = records[seat]
        section = record["captures"][0]["section_sha256"]["1"]
        expected = lookup(drug, partner=partner)
        for alias in PROTOCOL_NAMES[drug]["terms"]:
            for q, other, field in [
                (alias, partner, "query"),
                (partner, alias, "partner"),
            ]:
                result = await h.query(
                    q, intent="interaction", context={"partner": other}
                )
                page = result.data["provider_results"]["ddi-evidence"]
                link = page["name_match"]
                assert link["fields"] == [field] and link["term"] == alias
                assert (
                    link["basis"] == "reviewed_pair"
                    and link["clinical_transfer"] is False
                )
                assert link["target"] == drug and link["permit"] == record["permit"]
                assert link["section_sha256"] == section
                assert link["pmid"] in page["research"]
                assert page["claims"] == expected["claims"]
                assert any("僅此研究配對" in w for w in result.warnings)
                assert any(
                    s.version == record["captures"][0]["sha256"] for s in result.sources
                )
    for q, partner in [
        ("alectinib", "midazolam"),
        ("rizatriptan", "paroxetine"),
        ("duloxetine", "warfarin"),
        ("duloxetine sulfate", "desipramine"),
        ("duloxetin", "paroxetine"),
        ("rizatriptan 5 mg", "nadolol"),
    ]:
        assert "name_match" not in lookup(q, partner=partner)
    assert "name_match" not in lookup(
        "duloxetine", system="compare", partner="paroxetine"
    )
    assert lookup("duloxetine")["roles"] and "name_match" not in lookup("duloxetine")
    prior = load_graph("20270101-s55b")
    for partner in ("desipramine", "paroxetine", "fluvoxamine"):
        old = prior.lookup("duloxetine", DDIFilters(partner=partner), 10)
        assert "name_match" not in old
        new = lookup("duloxetine", partner=partner)
        assert new["paths"] == old["paths"] and new["claims"]


@pytest.mark.asyncio
async def test_requip_and_ritonavir_aliases_preserve_observed_endpoints():
    doc = json.loads(
        (SCRIPT.parents[1] / "docs/architecture/atc3/s60-protocols.json").read_bytes()
    )
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        for name, meta in doc["sources"].items():
            path = Path(base) / name
            raw = path.with_suffix(".raw").read_bytes()
            assert json.loads(path.with_suffix(".log").read_bytes()) == meta
            assert hashlib.sha256(raw).hexdigest() == meta["sha256"] and raw.startswith(
                b"%PDF"
            )
    h = PharmacyHarness()
    for name, partner, pid, affected, warning in [
        ("ropinirole", "levodopa", "10030765", "levodopa", "20%"),
        ("ropinirole hcl", "digoxin", "10190658", "digoxin", "谷值比"),
        (
            "ropinirole",
            "theophylline",
            "10424323",
            "ropinirole hydrochloride",
            "反向探針",
        ),
        ("escitalopram", "ritonavir", "12809966", "escitalopram (as oxalate)", "Vz/F"),
    ]:
        source = doc["sources"][
            "s57-lexapro021-323" if pid == "12809966" else "s58-requip-pdf"
        ]
        for query, other in [(name, partner), (partner, name)]:
            result = await h.query(
                query, intent="interaction", context={"partner": other}
            )
            page = result.data["provider_results"]["ddi-evidence"]
            assert set(page["research"]) == {pid}
            assert page["name_match"]["clinical_transfer"] is False
            (claim,) = page["claims"]
            (study,) = claim["studies"]
            assert (
                claim["affected"] == study["study_condition"]["index_drug"] == affected
            )
            assert any(warning in w for w in result.warnings)
            assert any(
                s.version == source["sha256"] and str(s.uri) == source["request"]
                for s in result.sources
            )
            if pid == "10030765":
                assert study["study_condition"]["documented_background"] == [
                    "carbidopa"
                ]
                assert study["measurements"]["levodopa_cmax_increase_pct"] == 16
            elif pid == "12809966":
                assert study["study_condition"]["metabolite"] == "S-DCT"
    for other in ("carbidopa", "domperidone", "ciprofloxacin"):
        assert not lookup("ropinirole", partner=other)["claims"]
    assert "name_match" not in lookup("escitalopram", partner="cimetidine")
    assert "name_match" not in lookup("citalopram", partner="ritonavir")


@pytest.mark.asyncio
async def test_s62_pairs_never_transfer_unqualified_studies():
    root = SCRIPT.parents[1] / "docs/architecture/atc3"
    protocols = json.loads((root / "s62-protocols.json").read_bytes())
    labels = json.loads((root / "product-114-s62b.json").read_bytes())["records"]
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        for name, meta in protocols["sources"].items():
            path = Path(base) / name
            raw = path.with_suffix(".raw").read_bytes()
            assert json.loads(path.with_suffix(".log").read_bytes()) == meta
            assert hashlib.sha256(raw).hexdigest() == meta["sha256"] and raw.startswith(
                b"%PDF"
            )
    h = PharmacyHarness()
    arms = protocols["papers"]["24461109"]["arms"]
    for name, partner, pid, seat in [
        ("bromocriptine", "erythromycin", "2357864", "G02C-3"),
        ("bromocriptine", "caffeine", "2357864", "G02C-3"),
        ("bromocriptine mesylate", "metoclopramide", "1814735", "G02C-3"),
        ("bromocriptine (mesylate)", "octreotide", "8045964", "G02C-3"),
        ("epirubicin hydrochloride", "paclitaxel", "10561171", "L01D-2"),
        ("epirubicin", "docetaxel", "10561171", "L01D-2"),
        ("epirubicin", "cimetidine", "9543613", "L01D-2"),
        ("pasireotide", "verapamil", "24788408", "H01C-3"),
        *(("pasireotide", a, "24461109", "H01C-3") for a in arms),
    ]:
        for q, other in ((name, partner), (partner, name)):
            result = await h.query(q, intent="interaction", context={"partner": other})
            page = result.data["provider_results"]["ddi-evidence"]
            assert set(page["research"]) == {pid}
            assert page["name_match"]["clinical_transfer"] is False
            (claim,) = page["claims"]
            (study,) = claim["studies"]
            condition = study["study_condition"]
            assert condition["index_drug"] == claim["affected"]
            assert not condition["clinical_transfer"]
            digests = {s.version for s in result.sources}
            assert labels[seat]["captures"][0]["sha256"] in digests
            if pid != "24788408":
                assert (
                    protocols["sources"][protocols["papers"][pid]["source"]]["sha256"]
                    in digests
                )
            if pid == "24461109":
                assert (
                    study["measurements"]["glucose_effect_attenuation_pct"]
                    == arms[partner]["abstract_attenuation_pct"]
                )
                assert (
                    f"{arms[partner]['glucose_ratio_ci90'][0]:.2f}"
                    in condition["limits"]
                )
                assert any("共用" in w for w in result.warnings)
    for partner in ("biperiden", "domperidone"):
        assert "name_match" not in lookup("bromocriptine (mesylate)", partner=partner)
    assert not lookup("pasireotide", partner="cyclosporine")["claims"]

    for q, partner in (("epirubicin", "paclitaxel"), ("paclitaxel", "epirubicin")):
        result = await h.query(q, intent="interaction", context={"partner": partner})
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == {"12123338"} and "name_match" not in page
        assert any(
            "10561171" in warning and "epirubicin hcl" in warning
            for warning in result.warnings
        )
        assert page["claims"][0]["studies"][0]["measurements"]["n_per_arm"] == 6
    assert (
        lookup("epirubicin hcl", partner="paclitaxel")["claims"][0]["studies"][0][
            "measurements"
        ]["shared_control_n"]
        == 4
    )


@pytest.mark.asyncio
async def test_s66_topical_endpoints_do_not_clear_the_local_strength_conflict():
    base = SCRIPT.parents[1] / "docs/architecture/atc3"
    item = json.loads((base / "s65-strength.json").read_bytes())["records"]["D10A-1"]
    table = json.loads((base / "identity-114.json").read_bytes())["sources"]["43"]
    harness = PharmacyHarness()
    drug = "clindamycin (phosphate)"
    for primary, partner, papers in [
        (drug, "adapalene", {"17921613"}),
        (drug, "tretinoin", {"6219964", "9883434"}),
        (drug, "benzoyl peroxide", {"12182256"}),
        ("betamethasone (dipropionate)", "calcipotriol", {"27306589", "12444337"}),
    ]:
        assert load_graph("20270101-s62b").reviewed_name(primary) is None
        for a, b in [(primary, partner), (partner, primary)]:
            result = await harness.query(
                a, intent="interaction", context={"partner": b}
            )
            page = result.data["provider_results"]["ddi-evidence"]
            assert set(page["research"]) == papers
            assert page["name_match"]["clinical_transfer"] is False
            if primary != drug:
                assert "strength_conflicts" not in page
                continue
            assert any("磷酸酯 12 mg" in w for w in result.warnings)
            assert {table["sha256"], item["insert"]["sha256"]} <= {
                s.version for s in result.sources
            }
            (conflict,) = page["strength_conflicts"]
            assert conflict["code"] == item["code"]
            assert conflict["tfda43_mg_per_g"] == float(item["tfda43"][0]["含量"])
            assert conflict["insert_mg_per_g"] == int(
                item["insert"]["mg_per_g"]["clindamycin_phosphate"]
            )
            assert conflict["insert_clindamycin_base_equivalent_mg_per_g"] == 10
            history = conflict["history"]
            docs = json.loads((base / "s67-history.json").read_bytes())["documents"]
            assert history["effective_date"] is None
            assert history["status"] == "source_difference"
            for i in (2, 3, 7):
                doc = docs[i]
                assert history[doc["kind"] + "_pdf_phosphate_mg_per_g"][
                    doc["artwork"]
                ] == float(doc["phosphate_mg_per_g"])
                assert (doc["url"], doc["sha256"], doc["observed"]) in {
                    (str(source.uri), source.version, source.retrieved_at)
                    for source in result.sources
                }
            assert (
                not conflict["allow_conversion"] and not conflict["clinical_transfer"]
            )
            if partner == "benzoyl peroxide":
                (finding,) = page["claims"][0]["studies"]
                assert finding["measurements"]["randomized_n"] == 79
                assert finding["measurements"]["itt_n"] == 70
    for other in ("clindamycin", "clindamycin hcl", "clindamycin (phosphate) 1%"):
        result = await harness.query(
            other, intent="interaction", context={"partner": "benzoyl peroxide"}
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert "12182256" not in page["research"] and "strength_conflicts" not in page


@pytest.mark.asyncio
async def test_wakix_trial_directions_do_not_establish_a_publication_or_dose():
    pit = "pitolisant hydrochloride"
    for partner in (
        "paroxetine",
        "rifampin",
        "itraconazole",
        "midazolam",
        "bupropion",
        "sodium oxybate",
        "modafinil",
    ):
        response = await PharmacyHarness().query(
            partner, intent="interaction", context={"partner": pit}
        )
        assert response.status == "partial"
        page = response.data["provider_results"]["ddi-evidence"]
        assert page["resolution"] == "regulatory_only"
        assert not page["research"] and not page["claims"]
        rows = page["trial_reviews"]
        assert rows == lookup(pit, partner=partner)["trial_reviews"]
        assert all(r["pmid"] is None and not r["clinical_transfer"] for r in rows)
        assert len(response.sources) == 1
        conflict = partner in {"midazolam", "bupropion", "sodium oxybate"}
        assert (page["uncertainty"] == "unresolved") == conflict
        assert any("給藥量有衝突" in w for w in response.warnings) == conflict
        assert not any("安慰劑組人數" in w for w in response.warnings)
        if partner in {"sodium oxybate", "modafinil"}:
            assert [(r["coadministered"], r["affected"]) for r in rows] == [
                (partner, pit),
                (pit, partner),
            ]
            first = lookup(pit, partner=partner, limit=1)
            second = lookup(pit, partner=partner, limit=1, cursor=first["next_cursor"])
            assert first["trial_reviews"] + second["trial_reviews"] == rows
        else:
            (row,) = rows
            assert row["affected"] == (
                partner if partner in {"midazolam", "bupropion"} else pit
            )
    mid = lookup(pit, partner="midazolam")["trial_reviews"][0]
    assert mid["n"] == 19 and mid["measurements"][2]["ci90"] == [0.7412, 0.9362]
    assert [v["value"] for v in mid["conflict"]["values"]] == [17.8, 40]
    assert mid["measurements"][1]["endpoint"] == "AUC0-t"
    assert (
        lookup(pit, partner="rifampin")["trial_reviews"][0]["measurements"][1][
            "estimate"
        ]
        == 48
    )
    par = lookup(pit, partner="paroxetine")["trial_reviews"][0]
    assert par["measurements"][1]["estimate"] == 2.2
    assert par["arm_means"][1]["combined"] == 802
    assert not lookup(pit, partner="itraconazole")["trial_reviews"][0]["measurements"]
    assert "trial_reviews" not in lookup("pitolisant", partner="paroxetine")
    assert "trial_reviews" not in lookup(pit, role="substrate")
    assert "trial_reviews" not in load_graph("20270101-s70b").lookup(
        pit, DDIFilters(), 10
    )


def test_wakix_rejects_wrong_scale_unit_or_unbound_conflict():
    raw = read_batch("ddi_regulatory_20270101_wakix.json")
    for i in range(5):
        data = json.loads(raw)
        rows = data["observations"]
        if i == 0:
            rows[1]["measurements"][0]["scale"] = "increase_percent"
        elif i == 1:
            rows[0]["arm_means"][0]["unit"] = "ng·h/mL"
        elif i == 2:
            rows[3]["conflict"]["drug"] = "paroxetine"
        elif i == 3:
            rows[3]["conflict"]["values"][0]["pdf_page"] = 9
        else:
            rows.append(rows[-1])
        with pytest.raises(ValueError):
            TrialReviews.model_validate(data).index()


def test_wakix_nda_orig1_and_publication_replay():
    raw = read_batch("ddi_regulatory_20270101_wakix.json")
    reviews = TrialReviews.model_validate_json(raw)
    assert len(reviews.index()) == 7 and len(reviews.observations) == 9
    d = SCRIPT.parents[1] / "docs/architecture/atc3"
    ledger = json.loads((d / "s72-literature.json").read_bytes())
    assert ledger["credit"] is False
    assert ledger["trial_sha256"] == hashlib.sha256(raw).hexdigest()
    assert (
        ledger["baseline_sha256"]
        == hashlib.sha256((d / "s57-receipts.json").read_bytes()).hexdigest()
    )
    assert set(ledger["unlinked"]) == {
        p for receipt in ledger["receipts"].values() for p in receipt["pmids"]
    }
    if not (base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")):
        return
    root = Path(base)
    doc = reviews.documents["NDA211150"]
    for suffix, receipt in [
        ("", doc.application),
        ("5", doc.index),
        ("5211150Orig1s000ClinPharmR", doc.pdf),
    ]:
        payload = (root / ("s57-wakix" + suffix + ".raw")).read_bytes()
        assert (
            len(payload) == receipt.bytes
            and hashlib.sha256(payload).hexdigest() == receipt.sha256
        )
    (app,) = json.loads((root / "s57-wakix.raw").read_bytes())["results"]
    assert app["application_number"] == "NDA211150"
    assert (
        app["products"][0]["active_ingredients"][0]["name"]
        == "PITOLISANT HYDROCHLORIDE"
    )
    (first,) = [
        s
        for s in app["submissions"]
        if s["submission_type"] == "ORIG"
        and s["submission_number"] == "1"
        and s["submission_status"] == "AP"
    ]
    assert first["submission_status_date"] == doc.approved.strftime("%Y%m%d")
    assert doc.index.url in {
        a["url"].replace("http://", "https://") for a in first["application_docs"]
    }
    assert doc.pdf.url.split("/")[-1] in (root / "s57-wakix5.raw").read_text()
    capture = runpy.run_path(str(SCRIPT.with_name("atc3_progress.py")))["capture"]
    assert capture(list(ledger["receipts"].values()), root) == ledger["receipts"]
    excluded = ledger["excluded"]
    page = (root / "hits" / (excluded["id"] + ".json")).read_bytes()
    assert hashlib.sha256(page).hexdigest() == excluded["sha256"]
    assert json.loads(page)["warnings"] == excluded["warnings"] and excluded["warnings"]
    assert excluded["replacement"] in ledger["receipts"]


@pytest.mark.asyncio
async def test_unverified_trial_formulations_and_conflicting_doses():
    h = PharmacyHarness()
    response = await h.query(
        "magnesium sulfate", intent="interaction", context={"partner": "cisatracurium"}
    )
    data = response.data["provider_results"]["ddi-evidence"]
    assert response.status == "partial" and data["uncertainty"] == "unresolved"
    assert any("十倍" in w for w in response.warnings)
    (claim,) = data["claims"]
    assert len(claim["signals"]) == 2
    assert all(
        signal["kind"] == "source_discrepancy" and signal["status"] == "unresolved"
        for signal in claim["signals"]
    )
    older = next(s for s in claim["studies"] if s["pmid"] == "22778886")
    assert older["measurements"]["onset_median_seconds"] == 101.5
    assert (
        "22778886"
        not in lookup("cisatracurium besylate", partner="magnesium sulfate")["research"]
    )
    for partner, pid in [
        ("omeprazole", "16988209"),
        ("lansoprazole", "16988209"),
        ("phenytoin", "22765768"),
        ("carbamazepine", "21366652"),
    ]:
        result = await h.query(
            "ivabradine", intent="interaction", context={"partner": partner}
        )
        assert any("鹽型" in w for w in result.warnings)
        page = result.data["provider_results"]["ddi-evidence"]
        assert pid in page["research"]
        assert page["claims"] == lookup(partner, partner="ivabradine")["claims"]
        assert (
            pid in lookup("ivabradine hydrochloride", partner=partner)["research"]
        ) == (pid == "16988209")
        assert page["claims"][0]["affected"] == "ivabradine"
        assert not page["claims"][0]["studies"][0]["study_condition"][
            "clinical_transfer"
        ]


def test_isobole_is_joint_and_distinct_from_sequential_maintenance():
    for partner in ("atracurium", "rocuronium", "vecuronium", "mivacurium"):
        (row,) = lookup(partner, partner="cisatracurium")["claims"]
        assert (
            row["joint_response"]
            and "affected" not in row
            and "coadministered" not in row
        )
        first, *rest = row["studies"]
        assert first["isobole"] == (
            "additive" if partner == "atracurium" else "synergistic"
        )
        assert first["measurements"]["trial_n"] == 180
        if partner == "rocuronium":
            other, combined = rest
            assert combined["pmid"] == "29517695" and "isobole" not in combined
            assert combined["relation"] == "different_regimen"
            assert "isobole" not in other and other["relation"] == "different_regimen"
            assert other["measurements"]["total_n"] == 60
        else:
            assert not rest
    raw = json.loads(read_batch("ddi_batches/20270101-s73a.json"))
    decision = next(d for d in raw["decisions"] if "atracurium" in d["pair"])
    decision["findings"][0]["isobole"] = "synergistic"
    with pytest.raises(ValueError, match="isobolographic"):
        EvidenceBatch.model_validate(raw)


@pytest.mark.asyncio
async def test_clamp_and_spinal_injury_exclude_nonparticipants():
    h = PharmacyHarness()
    for partner, drug, pid in [
        ("dapagliflozin", "insulin aspart", "34338413"),
        ("metoclopramide", "dantrolene", "8932545"),
    ]:
        result = await h.query(drug, intent="interaction", context={"partner": partner})
        page = result.data["provider_results"]["ddi-evidence"]
        assert pid in page["research"]
        assert page["claims"] == lookup(partner, partner=drug)["claims"]
        (claim,) = page["claims"]
        assert claim["affected"] == drug
        (study,) = claim["studies"]
        assert not study["study_condition"]["clinical_transfer"]
        assert study["direction"] == "mixed"
        values = study["measurements"]
        if pid == "34338413":
            assert values["paired_clamps_n"] == 14 and values["completed_n"] == 15
            assert values["hypo_gir_p"] == 0.022 and values["symptom_p"] == 0.31
            assert any("鉗夾" in warning for warning in result.warnings)
        else:
            assert (
                values["spinal_injury_n"] == 13
                and values["auc_median_increase_pct"] == 57
            )


@pytest.mark.asyncio
async def test_gh_clamp_discrepancy_does_not_merge_unconfirmed_formulations():
    h = PharmacyHarness()
    for left, right, kind, warning in [
        ("human insulin", "somatropin", "source_discrepancy", "高胰島素"),
        ("acipimox", "growth hormone", "discordant_results", "脂解"),
    ]:
        reply = await h.query(left, intent="interaction", context={"partner": right})
        page = reply.data["provider_results"]["ddi-evidence"]
        assert page["uncertainty"] == "unresolved" and reply.status == "partial"
        assert any(warning in x for x in reply.warnings)
        assert page["claims"] == lookup(right, partner=left)["claims"]
        (claim,) = page["claims"]
        assert claim["signals"][0]["kind"] == kind
        studies = {x["pmid"]: x for x in claim["studies"]}
        assert all(
            not item["study_condition"]["clinical_transfer"]
            for item in studies.values()
        )
        if right == "somatropin":
            assert set(studies) == {"23781325"}
            assert studies["23781325"]["measurements"]["m_mg_kg_min"] == 4.1
        else:
            assert set(studies) == {
                "32945898",
                "32084431",
                "17132823",
                "11574412",
                "15191347",
                "19567515",
            }
            assert studies["32945898"]["measurements"]["excluded_visits"] == 3
            assert studies["11574412"]["measurements"]["combined_vs_acipimox_p"] == 0.19
    assert "32945898" not in lookup("somatropin", partner="acipimox")["research"]


@pytest.mark.asyncio
async def test_component_controls_report_joint_response_without_matched_doses():
    harness = PharmacyHarness()
    for left, right, pmid, basis in (
        ("griseofulvin", "clotrimazole", "688767", "not_verified"),
        ("tazarotene", "betamethasone dipropionate", "32346959", "not_verified"),
        ("acitretin", "etanercept", "27455955", "different_schedule"),
        ("etanercept", "acitretin", "27455955", "different_schedule"),
        ("cyclosporine", "acitretin", "41080965", "variable_dose"),
        ("erythromycin", "azelaic acid", "20394495", "different_strength"),
        ("clotrimazole", "griseofulvin", "688767", "not_verified"),
        ("ursodeoxycholic acid", "chenodeoxycholic acid", "7076116", "redistributed"),
    ):
        result = await harness.query(
            left, intent="interaction", context={"partner": right}
        )
        assert result.status == "partial" and any(
            "成分劑量可能不同" in w for w in result.warnings
        )
        (claim,) = result.data["provider_results"]["ddi-evidence"]["claims"]
        assert (
            claim["joint_response"]
            and not {"affected", "coadministered"} & claim.keys()
        )
        (study,) = claim["studies"]
        assert study["pmid"] == pmid
        controls = study["component_controls"]
        assert controls["dose_basis"] == basis and set(controls["monotherapy"]) == {
            left,
            right,
        }
        assert not study.get("matched_monotherapy_mg")
    assert lookup("griseofulvin", partner="prednisolone")["resolution"] == "add_on_only"
    for drug, partner in (
        ("acitretin", "calcipotriol"),
        ("botulinum toxin type a", "lidocaine"),
        ("bupivacaine", "botulinum toxin type a"),
    ):
        assert lookup(drug, partner=partner)["resolution"] == "add_on_only"


@pytest.mark.parametrize("error", ["missing", "wrong", "assumed", "pathway", "design"])
def test_component_controls_require_both_components_and_no_inferred_mechanism(error):
    raw = json.loads(read_batch("ddi_batches/20270101-s80a.json"))
    finding = next(
        f for d in raw["decisions"] for f in d["findings"] if f["pmid"] == "688767"
    )
    controls = finding["component_controls"]
    if error == "missing":
        del controls["monotherapy"]["griseofulvin"]
    if error == "wrong":
        controls["monotherapy"]["another"] = controls["monotherapy"].pop("clotrimazole")
    if error == "assumed":
        controls["dose_basis"] = "matched"
    if error == "pathway":
        finding["pathways"] = ["CYP3A4"]
    if error == "design":
        finding["design"] = "randomized_add_on"
    with pytest.raises(ValueError):
        EvidenceBatch.model_validate(raw)


@pytest.mark.asyncio
async def test_s84_different_responder_totals_stop_in_both_directions():
    h = PharmacyHarness()
    a, b = "ketorolac tromethamine", "prednisolone acetate"
    for name, other in ((a, b), (b, a)):
        reply = await h.query(name, intent="interaction", context={"partner": other})
        data = reply.data["provider_results"]["ddi-evidence"]
        assert reply.status == "partial" and data["uncertainty"] == "unresolved"
        (claim,) = data["claims"]
        assert (
            claim["joint_response"]
            and claim["signals"][0]["kind"] == "source_discrepancy"
        )
        values = claim["studies"][0]["measurements"]
        assert values["reported_responders"] == 16
        assert (
            sum(
                values[k + "_responders"]
                for k in ("combination", "ketorolac", "prednisolone")
            )
            == 18
        )
    assert lookup("chlorambucil", partner="theophylline")["resolution"] == "add_on_only"
    assert lookup("estazolam", partner="remimazolam")["claims"][0]["joint_response"]


@pytest.mark.asyncio
async def test_fenoterol_hbr_studies_do_not_transfer_to_unspecified_fenoterol():
    harness = PharmacyHarness()
    for left, right in (
        ("fenoterol hbr", "ipratropium bromide"),
        ("ipratropium bromide", "fenoterol hydrobromide"),
    ):
        result = await harness.query(
            left, intent="interaction", context={"partner": right}
        )
        assert result.status == "partial"
        assert any("乾粉裝置" in w and "基線" in w for w in result.warnings)
        (claim,) = result.data["provider_results"]["ddi-evidence"]["claims"]
        assert claim["joint_response"]
        rows = {s["pmid"]: s for s in claim["studies"]}
        assert rows.keys() == {"1530836", "2879458", "2974463"}
        assert (
            rows["1530836"]["component_controls"]["dose_basis"] == "different_strength"
        )
    assert (
        "2105675" in lookup("fenoterol hbr", partner="sodium cromoglycate")["research"]
    )
    assert (
        "2105675" not in lookup("fenoterol", partner="sodium cromoglycate")["research"]
    )


def test_s88_preserves_trial_denominators_and_separate_monotherapy_cohorts():
    for drug, partner in (
        ("fludarabine", "chlorambucil"),
        ("chlorambucil", "fludarabine"),
    ):
        (claim,) = lookup(drug, partner=partner)["claims"]
        assert claim["joint_response"] and not claim.get("affected")
        studies = {s["pmid"]: s for s in claim["studies"]}
        assert studies["11114313"]["measurements"]["randomized"] == 509
        infection = studies["11504743"]["measurements"]
        assert (
            infection["enrolled"],
            infection["with_data"],
            infection["episodes"],
        ) == (554, 518, 1107)
    (eye,) = lookup("pilocarpine hcl", partner="metipranolol hcl")["claims"]
    assert eye["type"] == "human_pd"
    assert eye["studies"][0]["measurements"]["crossover_n"] == 19
    (sepsis,) = lookup("thiamine", partner="ascorbic acid")["claims"]
    values = sepsis["studies"][0]["measurements"]
    assert (
        values["eligible"] - values["deaths"] - values["damaged_samples"]
        == values["analyzed"]
        == 86
    )


@pytest.mark.parametrize(
    "error",
    ["bounds", "null", "endpoint", "significance", "direction", "signal", "follow_up"],
)
def test_s90_unresolved_ratios_cannot_be_promoted(error):
    raw = json.loads(read_batch("ddi_batches/20270101-s90b.json"))
    decision = next(d for d in raw["decisions"] if "norfloxacin" in d["pair"])
    finding = decision["findings"][0]
    values = finding["ratio_intervals"]
    if error == "bounds":
        values["auc"]["lower"] = 1.5
    elif error == "null":
        values["cmax"]["includes_unity"] = False
    elif error == "endpoint":
        del values["cmax"]
    elif error == "significance":
        values["auc"]["claimed_significant"] = False
    elif error == "direction":
        finding["direction"] = "increased"
    else:
        del decision[error]
    with pytest.raises(ValueError, match="ratio"):
        EvidenceBatch.model_validate(raw)


@pytest.mark.asyncio
async def test_s90_agent_surfaces_interval_discrepancy_and_joint_controls():
    harness = PharmacyHarness()
    for name, partner in (("tinidazole", "norfloxacin"), ("norfloxacin", "tinidazole")):
        reply = await harness.query(
            name, intent="interaction", context={"partner": partner}
        )
        data = reply.data["provider_results"]["ddi-evidence"]
        assert reply.status == "partial" and data["uncertainty"] == "unresolved"
        (claim,) = data["claims"]
        assert claim["signals"][0]["kind"] == "source_discrepancy"
        (study,) = claim["studies"]
        assert study["direction"] == "reported" and study["pmid"] == "29552066"
        assert all(
            r["includes_unity"] and r["claimed_significant"]
            for r in study["ratio_intervals"].values()
        )
    assert lookup("permethrin", partner="fusidic acid")["resolution"] == "add_on_only"
    assert lookup("permethrin", partner="ivermectin")["claims"][0]["joint_response"]


def test_s92_abstract_precision_and_phenylpropanolamine_arms():
    (study,) = lookup("tenapanor", partner="cefadroxil")["claims"][0]["studies"]
    values = study["ratio_intervals"]
    assert values["cmax"]["upper"] == 1.03 and values["cmax"]["includes_unity"]
    assert (
        not values["auc"]["includes_unity"] and not values["auc"]["claimed_significant"]
    )
    assert study["direction"] == "reported"
    for drug in ("pseudoephedrine hcl", "phenylpropanolamine hcl"):
        report = lookup("linezolid", partner=drug)
        assert set(report["research"]) == {"11361053"}
        assert report["claims"][0]["affected"] == drug
    pair = lookup("phenylpropanolamine hcl", partner="oxybutynin chloride")
    assert pair["claims"][0]["joint_response"]
    assert (
        lookup("hydralazine hcl", partner="lidocaine with epinephrine")["resolution"]
        == "add_on_only"
    )


@pytest.mark.asyncio
async def test_s94_comparator_and_specimen_differences_are_bidirectional():
    harness = PharmacyHarness()
    for left, right, pmids in [
        ("hydralazine", "propranolol", {"7379440", "6743474", "6849740", "359890"}),
        ("bromhexine", "erythromycin", {"4066084", "6981522", "7049878"}),
    ]:
        for drug, partner in ((left, right), (right, left)):
            reply = await harness.query(
                drug, intent="interaction", context={"partner": partner}
            )
            data = reply.data["provider_results"]["ddi-evidence"]
            assert reply.status == "partial" and data["uncertainty"] == "unresolved"
            assert set(data["research"]) == pmids
            assert {s["kind"] for c in data["claims"] for s in c["signals"]} == {
                "context_difference"
            }
    assert lookup("furosemide", partner="thiamine")["resolution"] == "add_on_only"
    for drug in ("molsidomine", "nifedipine"):
        assert set(lookup("methylergometrine", partner=drug)["research"]) == {"2035442"}
    assert lookup("prazosin", partner="nifedipine")["claims"][0]["joint_response"]


@pytest.mark.asyncio
async def test_s96_distinct_outcomes_share_a_trial_and_preserve_prior_coding():
    for term, partner in [
        ("azelaic acid", "clindamycin"),
        ("clindamycin", "azelaic acid"),
    ]:
        result = await PharmacyHarness().query(
            term, intent="interaction", context={"partner": partner}
        )
        data = result.data["provider_results"]["ddi-evidence"]
        assert result.status == "partial" and data["resolution"] == "reported"
        assert set(data["research"]) == {"21612319"}
        (claim,) = data["claims"]
        assert claim["shared_control_pmid"] == "21612319" and claim["joint_response"]
        assert "affected" not in claim and "coadministered" not in claim
        old, new = claim["studies"]
        assert old["design"] == "randomized_add_on" and "severity" in old["endpoint"]
        assert (
            new["relation"] == "supporting_endpoint"
            and "total lesion count" in new["endpoint"]
        )
        assert set(new["component_controls"]["monotherapy"]) == {term, partner}
        assert any("不重複計算" in w for w in result.warnings)
    assert (
        lookup("azelaic acid", partner="glycolic acid")["resolution"] == "add_on_only"
    )
    (finding,) = lookup("thiamine", partner="vitamin e")["claims"][0]["studies"]
    assert finding["pmid"] == "7318177" and finding["direction"] == "reported"
    assert finding["study_condition"]["index_drug"] == "vitamin e"


@pytest.mark.asyncio
async def test_s98_limits_and_component_arms_in_both_directions():
    harness = PharmacyHarness()
    for partner, pid, message in [
        ("pentoxifylline", "3899033", "兩個單方"),
        ("l-carnitine", "26248695", "劑量校正"),
        ("phosphatidylcholine", "3528889", "交叉試驗"),
    ]:
        for left, right in (("piracetam", partner), (partner, "piracetam")):
            reply = await harness.query(
                left, intent="interaction", context={"partner": right}
            )
            result = reply.data["provider_results"]["ddi-evidence"]
            assert reply.status == "partial" and any(
                message in w for w in reply.warnings
            )
            (claim,) = result["claims"]
            assert claim["joint_response"] and "affected" not in claim
            (study,) = claim["studies"]
            assert (
                study["pmid"] == pid
                and not study["study_condition"]["clinical_transfer"]
            )
            if pid == "26248695":
                assert study["ratio_intervals"]["auc"]["estimate"] == 1.0255
                assert study["ratio_intervals"]["cmax"]["estimate"] == 0.8849
    assert (
        lookup("methyltestosterone", partner="estradiol")["resolution"] == "add_on_only"
    )
    conflict = lookup("venlafaxine", partner="methyltestosterone")
    assert conflict["uncertainty"] == "unresolved"
    assert conflict["claims"][0]["signals"][0]["kind"] == "source_discrepancy"


@pytest.mark.parametrize(
    "change", ["strength", "percent", "causal", "remove", "switch", "identity"]
)
def test_s98_does_not_mix_dose_and_formulation(change):
    packet = json.loads(read_batch("ddi_batches/20270101-s98b.json"))
    decisions = {r["findings"][0]["pmid"]: r for r in packet["decisions"]}
    pk = decisions["26248695"]["findings"][0]
    pd = decisions["3528889"]["findings"][0]
    if change == "strength":
        pk["measurements"]["reference_piracetam_mg_per_tablet"] = 1200
    elif change == "percent":
        pk["ratio_intervals"]["auc"].update(estimate=102.55, lower=100.62, upper=104.51)
    elif change == "causal":
        pd["direction"] = "increased"
    elif change == "remove":
        pk.pop("comparison_basis")
    elif change == "switch":
        pd["comparison_basis"] = "dose_normalized_formulations"
    else:
        decisions["3528889"]["pair"][0] = "lecithin"
    with pytest.raises(ValueError):
        EvidenceBatch.model_validate(packet)


def test_s99b_probe_is_distinct_from_hypnotic_and_control_arm():
    (probe,) = lookup("estazolam", partner="antipyrine")["claims"][0]["studies"]
    assert probe["pmid"] == "43552" and probe["direction"] == "no_significant_change"
    assert (
        not probe.get("measurements")
        and probe["study_condition"]["index_drug"] == "antipyrine"
    )
    (duration,) = lookup("antipyrine", partner="fusidic acid")["claims"][0]["studies"]
    assert duration["direction"] == "mixed" and duration["pmid"] == "10584978"
    assert duration["measurements"]["cl_after_ml_min"] == 51
    assert duration["measurements"]["half_life_after_h"] == 9.4
    adjunct = lookup("teicoplanin", partner="vancomycin")
    assert adjunct["resolution"] == "add_on_only"
    assert set(adjunct["research"]) == {"35004986"}


@pytest.mark.asyncio
async def test_batched_search_keeps_original_query_and_rejects_overflow_before_sdk(
    tmp_path,
):
    packet = json.loads(read_batch("ddi_batches/20270101-t01b.json"))
    query = packet["searches"]["t01-antother"]
    assert len(query["query"]) == 914
    assert (
        EvidenceBatch.model_validate(packet).searches["t01-antother"].query
        == query["query"]
    )
    query["query"] = "x" * 2049
    with pytest.raises(ValueError):
        EvidenceBatch.model_validate(packet)
    plan = [
        {"id": "first", "q": "antipyrine", "limit": 1},
        {"id": "overflow", "q": query["query"], "limit": 1},
    ]
    with pytest.raises(ValueError, match="overflow"):
        await runpy.run_path(str(SCRIPT))["collect"](plan, tmp_path)
    assert not list(tmp_path.iterdir())


@pytest.mark.asyncio
async def test_t01_detection_limit_never_creates_causality_or_an_exposure_ratio():
    harness = PharmacyHarness()
    a, b = "ambroxol hydrochloride", "peginterferon alfa-2b"
    for left, right in ((a, b), (b, a)):
        answer = await harness.query(
            left, intent="interaction", context={"partner": right}
        )
        assert answer.status == "partial" and any(
            "低於偵測限" in w for w in answer.warnings
        )
        (claim,) = answer.data["provider_results"]["ddi-evidence"]["claims"]
        assert claim["joint_response"] and "affected" not in claim
        (study,) = claim["studies"]
        assert study["pmid"] == "40355915" and not study.get("ratio_intervals")
        assert not study["study_condition"]["clinical_transfer"]
    packet = json.loads(read_batch("ddi_batches/20270101-t01b.json"))
    finding = next(
        f for d in packet["decisions"] for f in d["findings"] if f["pmid"] == "40355915"
    )
    finding.pop("comparison_basis")
    with pytest.raises(ValueError):
        EvidenceBatch.model_validate(packet)
    for drug, direction in (
        ("doxorubicin", "no_significant_change"),
        ("mitomycin c", "increased"),
    ):
        (study,) = lookup(drug, partner="antipyrine")["claims"][0]["studies"]
        assert study["pmid"] == "2498398" and study["direction"] == direction


@pytest.mark.asyncio
async def test_t03_taiwan_iron_names_preserve_analytes_formulations_and_denominators():
    ipc = "iron (hydroxide polymaltose complex)"
    pic = "iron (polysaccharide complex)"
    mmf = "mycophenolate mofetil"
    harness = PharmacyHarness()
    for q, partner in [(ipc, "tetracycline"), ("tetracycline", ipc)]:
        reply = await harness.query(
            q, intent="interaction", context={"partner": partner}
        )
        assert reply.status == "partial"
        page = reply.data["provider_results"]["ddi-evidence"]
        assert not page["name_match"]["clinical_transfer"]
        assert any("B03AB05" in w for w in reply.warnings)
        (claim,) = page["claims"]
        assert claim["role_scope"] == "endpoint_only" and "affected" not in claim
        assert {
            s["pmid"]: s["study_condition"]["index_drug"] for s in claim["studies"]
        } == {
            "17691587": "iron(iii) hydroxide polymaltose complex",
            "17691588": "tetracycline",
        }
    assert set(lookup(ipc, partner="aluminum hydroxide")["research"]) == {"17691589"}
    assert not lookup(pic, partner="aluminum hydroxide")["claims"]
    assert not lookup(ipc, partner=mmf)["claims"]
    for name, control, delayed in [
        (pic, 43.8, 53.41),
        ("slow-release ferrous sulfate", 39.66, 32.84),
    ]:
        (s,) = lookup(mmf, partner=name)["claims"][0]["studies"]
        assert s["pmid"] == "17723081" and s["measurements"]["study_total"] == 12
        assert s["study_condition"]["metabolite"] == "mycophenolic acid"
        assert (
            s["measurements"]["control"] == control
            and s["measurements"]["delayed"] == delayed
        )
    assert not load_graph("20270102-u41b").lookup(
        "ferrous sulfate", DDIFilters(partner=mmf), 10
    )["claims"]
    assert "17723081" not in lookup("ferrous sulfate", partner=mmf)["research"]


def test_t03_salt_requires_an_exact_reviewed_source_and_conflicts_remain_open():
    graph = load_graph.__wrapped__("20270101-t03b")
    name = "trihexyphenidyl hcl"
    assert graph.reviewed_name(name)["target"] == "trihexyphenidyl hydrochloride"
    assert not graph.reviewed_name("trihexyphenidyl")
    assert not load_graph("20270101-t01b").reviewed_name(name)
    graph.reports["research"]["7352851"]["abstract_sha256"] = "0" * 64
    assert not graph.reviewed_name(name)
    for drug, other in [("nystatin", "warfarin"), ("warfarin", "nystatin")]:
        page = lookup(drug, partner=other)
        assert page["uncertainty"] == "unresolved"
        (claim,) = page["claims"]
        assert claim["signals"][0]["kind"] == "discordant_results"
        findings = {s["pmid"]: s["measurements"] for s in claim["studies"]}
        assert findings["21332566"]["nystatin_n"] == 8
        assert findings["27901310"]["n"] == 30
        assert findings["33176127"]["ci95_lower"] == -0.10
    for drug, other in [
        ("epoetin alfa", "lenalidomide"),
        ("darbepoetin alfa", "iron sucrose"),
    ]:
        assert lookup(drug, partner=other)["resolution"] == "add_on_only"


def test_t05_trial_plus_case_requires_two_distinct_sources_and_a_bound_signal():
    raw = json.loads(read_batch("ddi_batches/20270101-t05a.json"))
    decision = raw["decisions"][0]
    assert EvidenceBatch.model_validate(raw).decisions[0].is_trial_with_case()
    trial, case = decision["findings"]
    for change in [
        {"findings": [case, trial]},
        {"findings": [trial, {**case, "pmid": trial["pmid"]}]},
        {"findings": [{**trial, "design": "observational"}, case]},
        {"findings": [trial, {**case, "pathways": ["CYP3A4"]}]},
        {"signal": None},
        {"follow_up": None},
        {"signal": {**decision["signal"], "contexts": {trial["pmid"]: "缺病例"}}},
    ]:
        with pytest.raises(ValueError, match="requires its own original study"):
            EvidenceBatch.model_validate(
                {**raw, "decisions": [{**decision, **change}, *raw["decisions"][1:]]}
            )


@pytest.mark.asyncio
async def test_t05_coq10_keeps_case_and_trial_context_separate_in_both_directions():
    harness = PharmacyHarness()
    for drug, partner in [("ubidecarenone", "warfarin"), ("warfarin", "coq10")]:
        reply = await harness.query(
            drug, intent="interaction", context={"partner": partner}
        )
        page = reply.data["provider_results"]["ddi-evidence"]
        assert reply.status == "partial" and page["uncertainty"] == "unresolved"
        assert any("ubiquinol" in w for w in reply.warnings)
        assert any("INR" in w for w in reply.warnings)
        (claim,) = page["claims"]
        assert set(claim["signals"][0]["contexts"]) == {"12772396", "9621803"}
        by_id = {s["pmid"]: s for s in claim["studies"]}
        assert by_id["9621803"]["relation"] == "case_signal"
        assert by_id["12772396"]["measurements"]["weekly_mg"] == 36.5
        if partner == "coq10":
            assert any("41261512" in s.title for s in reply.sources)
    assert not lookup("ubiquinol", partner="warfarin")["claims"]
    assert not lookup("dimethicone", partner="phenytoin sodium")["claims"]
    assert not lookup("diosmectite", partner="diazepam")["claims"]
    assert not lookup("human insulin", partner="coq10")["claims"]
    assert (
        lookup("methylcobalamin", partner="duloxetine")["resolution"] == "add_on_only"
    )
    page = lookup("coq10", partner="fenofibrate")
    assert page["uncertainty"] == "unresolved"
    context = page["claims"][0]["signals"][0]["contexts"]["18487480"]
    assert "±0.09" in context and "±0.9" in context
    assert lookup("coq10", partner="simvastatin")["resolution"] == "add_on_only"
    graph = load_graph.__wrapped__("20270101-t05b")
    assert graph.reviewed_name("coq10")["target"] == "coenzyme q10"
    graph.reports["research"]["9621803"]["abstract_sha256"] = "0" * 64
    assert not graph.reviewed_name("coq10")


@pytest.mark.asyncio
async def test_t07_warfarin_stop_is_specific_to_one_taiwan_product():
    harness = PharmacyHarness()
    ledger = json.loads(
        (SCRIPT.parents[1] / "docs/architecture/atc3/t07-warnings.json").read_bytes()
    )
    item = ledger["records"]["C01E-1"]
    for drug, partner in [
        ("ubidecarenone", "warfarin"),
        ("warfarin", "coq10"),
        ("coenzyme q10", "warfarin"),
    ]:
        reply = await harness.query(
            drug, intent="interaction", context={"partner": partner}
        )
        page = reply.data["provider_results"]["ddi-evidence"]
        assert reply.status == "partial" and page["uncertainty"] == "unresolved"
        (stop,) = page["label_stops"]
        assert stop["permit"] == item["permit"] and stop["code"] == "AC40042100"
        assert stop["sections"] == ["4"] and not stop["clinical_transfer"]
        assert stop["section_sha256"] == {
            k: item["sections"][k]["sha256"] for k in ("4", "7")
        }
        assert (
            stop["status"] == "contraindicated"
            and stop["approved_label_version"] is None
        )
        assert any("第 4 節禁忌" in w and "不宜使用" in w for w in reply.warnings)
        assert any(
            s.version == item["source"]["sha256"] and "040042" in s.title
            for s in reply.sources
        )
    assert "label_stops" not in load_graph("20270101-t05b").lookup(
        "coq10", DDIFilters(partner="warfarin"), 10
    )
    assert "label_stops" not in lookup("warfarin", partner="nystatin")
    assert "label_stops" not in lookup("coq10", partner="apixaban")
    assert lookup("12772396", system="pmid")["label_stops"][0]["code"] == "AC40042100"
    for name, other in [("ubidecarenone", "l-carnitine"), ("l-carnitine", "coq10")]:
        result = lookup(name, partner=other)
        assert "label_stops" not in result
        (claim,) = result["claims"]
        assert claim["joint_response"] and "affected" not in claim
        studies = {s["pmid"]: s["measurements"] for s in claim["studies"]}
        assert studies["30157357"]["randomized"] == 262
        assert studies["41509099"]["completed"] == 174


@pytest.mark.asyncio
async def test_zinc_factorial_main_effects_are_not_an_interaction_estimate():
    harness = PharmacyHarness()
    for drug, partner in [
        ("zinc gluconate", "vitamin d3"),
        ("vitamin d3", "zinc gluconate"),
    ]:
        reply = await harness.query(
            drug, intent="interaction", context={"partner": partner}
        )
        page = reply.data["provider_results"]["ddi-evidence"]
        (claim,) = page["claims"]
        assert claim["joint_response"] and "affected" not in claim
        (result,) = claim["studies"]
        assert result["pmid"] == "37560461"
        assert "主效應" in result["observation"]
        condition = result["study_condition"]
        assert "NCT04641195" in condition["population"]
        assert (
            "元素量待核" in condition["limits"] and not condition["clinical_transfer"]
        )
        stats = result["measurements"]
        assert stats["randomized"] == 181 and stats["primary_n"] == 132
        assert stats["symptomatic_at_baseline"] == 133 and stats["endline_n"] == 156
        assert any("不得據此推定協同" in w for w in reply.warnings)
    assert (
        lookup("zinc gluconate", partner="ferrous sulfate")["resolution"]
        == "add_on_only"
    )
    assert not lookup("zinc sulfate", partner="vitamin d3")["claims"]


@pytest.mark.asyncio
async def test_unverified_salts_offer_reading_only_without_resolving_the_pair():
    h = PharmacyHarness()
    for salt, partner, pid in [
        ("cisatracurium besylate", "ephedrine", "25097735"),
        ("cisatracurium besylate", "ketamine", "23115682"),
        ("cisatracurium besylate", "esketamine", "40295922"),
        ("cisatracurium besylate", "remifentanil", "22977750"),
        ("cisatracurium besylate", "propofol", "24573971"),
        ("levocetirizine dihydrochloride", "ciclesonide", "25729623"),
        ("cisatracurium besylate", "nitrous oxide", "20718983"),
        ("cisatracurium besylate", "dexamethasone", "28367286"),
        ("pilocarpine hcl", "dapiprazole", "7557512"),
        ("pilocarpine hcl", "uf-021", "8109466"),
        ("trazodone hydrochloride", "viloxazine", "40360261"),
    ]:
        for left, right in [(salt, partner), (partner, salt)]:
            reply = await h.query(
                left, intent="interaction", context={"partner": right}
            )
            data = reply.data["provider_results"]["ddi-evidence"]
            assert reply.status == "partial" and data["resolution"] == "unknown"
            assert (
                not data["claims"] and not data["research"] and "name_match" not in data
            )
            lead = data["formulation_lead"]
            assert lead["requested"] == salt and lead["partner"] == partner
            assert lead["pmid"] == pid and not lead["clinical_transfer"]
            assert lead["source_disputed"] == (
                pid in {"28367286", "25097735", "40295922", "22977750", "25729623"}
            )
            assert lead["add_on_only"] == (pid == "40360261")
            if lead["source_disputed"]:
                expected = {
                    "28367286": "30/28/22",
                    "25097735": "70 秒",
                    "40295922": "四個均值",
                    "22977750": "μg/kg",
                    "25729623": "安全性分析",
                }[pid]
                assert any(expected in w and pid in w for w in reply.warnings)
            else:
                assert not lead["source_discrepancies"]
            assert any(pid in source.title for source in reply.sources)
            assert any("指定鹽型" in w for w in reply.warnings)
    assert "formulation_lead" not in lookup("pilocarpine hcl", partner="fentanyl")
    assert "formulation_lead" not in lookup("pilocarpine hcl", partner="phenylephrine")
    assert "formulation_lead" not in lookup(
        "pilocarpine sulfate", partner="dapiprazole"
    )
    assert "formulation_lead" not in lookup("pilocarpine hcl")
    assert "formulation_lead" not in load_graph("20270101-t09b").lookup(
        "pilocarpine hcl", DDIFilters(partner="dapiprazole"), 10
    )
    unresolved = lookup("cisatracurium", partner="dexamethasone")
    assert unresolved["uncertainty"] == "unresolved"
    assert "30/28/22" in unresolved["claims"][0]["signals"][0]["contexts"]["28367286"]
    assert lookup("trazodone", partner="viloxazine")["resolution"] == "add_on_only"


@pytest.mark.asyncio
async def test_t13_zinc_challenge_distinguishes_binders_and_shared_cohort():
    h = PharmacyHarness()
    for partner, calcium, direction in [
        ("calcium acetate", 750, "decreased"),
        ("calcium carbonate", 800, "no_significant_change"),
    ]:
        for left, right in [("zinc gluconate", partner), (partner, "zinc gluconate")]:
            reply = await h.query(
                left, intent="interaction", context={"partner": right}
            )
            page = reply.data["provider_results"]["ddi-evidence"]
            (claim,) = page["claims"]
            (study,) = claim["studies"]
            assert study["pmid"] == "1739083" and study["direction"] == direction
            assert study["measurements"]["elemental_calcium_mg"] == calcium
            assert study["measurements"]["window_h"] == 2
            condition = study["study_condition"]
            assert condition["index_drug"] == "zinc gluconate"
            assert (
                "共用研究" in condition["limits"] and not condition["clinical_transfer"]
            )
        assert not lookup("zinc sulfate", partner=partner)["claims"]
    assert not lookup("d-penicillamine", partner="ferrous sulfate")["claims"]
    assert not lookup("penicillamine", partner="probenecid")["claims"]


@pytest.mark.asyncio
async def test_mitomycin_local_exposure_and_uncertain_context_are_bidirectional():
    h = PharmacyHarness()
    for left, right in (
        ("mitomycin c", "sodium bicarbonate"),
        ("sodium bicarbonate", "mitomycin c"),
    ):
        reply = await h.query(left, intent="interaction", context={"partner": right})
        data = reply.data["provider_results"]["ddi-evidence"]
        assert data["uncertainty"] == "unresolved"
        (claim,) = data["claims"]
        (result,) = claim["studies"]
        assert result["pmid"] == "29221191"
        assert result["direction"] == "no_significant_change"
        assert result["measurements"]["p_active"] == 0.6057
        assert result["measurements"]["p_degraded_to_active"] == 0.0005
        assert not result["study_condition"]["clinical_transfer"]
        assert "6.50" in claim["signals"][0]["contexts"]["29221191"]
    assert lookup("mitomycin c", partner="triamcinolone")["uncertainty"] == "unresolved"
    result = lookup("mitomycin c", partner="hyaluronidase")["claims"][0]["studies"][0]
    assert result["pmid"] == "3083122" and result["measurements"]["with_enzyme"] == 10
    assert lookup("diosmectite", partner="mesalazine")["resolution"] == "add_on_only"
    assert not lookup("disodium clodronate (tetrahydrate)", partner="lidocaine")[
        "claims"
    ]
    assert (
        lookup("riboflavin", partner="folic acid")["claims"][0]["studies"][0]["pmid"]
        == "16391577"
    )


def test_add_on_comparison_requires_distinct_bound_studies_and_complete_signal():
    packet = json.loads(read_batch("ddi_batches/20270101-t19a.json"))
    decision = next(d for d in packet["decisions"] if "sorafenib" in d["pair"])
    first, second, third = decision["findings"]
    signal = decision["signal"]
    for change in [
        {"findings": [first, second, third, first]},
        {"findings": [first, second, {**third, "design": "human_pd"}]},
        {"signal": {**signal, "contexts": {first["pmid"]: "甲", second["pmid"]: "乙"}}},
        {"signal": {**signal, "kind": "source_discrepancy"}},
        {"follow_up": None},
    ]:
        with pytest.raises(ValueError, match="requires its own original study"):
            EvidenceBatch.model_validate(
                {**packet, "decisions": [{**decision, **change}]}
            )
    with pytest.raises(ValueError, match="requires its own original study"):
        EvidenceBatch.model_validate(
            {
                **packet,
                "conditions": [
                    c for c in packet["conditions"] if c["pmid"] != third["pmid"]
                ],
            }
        )


@pytest.mark.asyncio
async def test_reserpine_challenges_and_unresolved_add_on_contexts():
    h = PharmacyHarness()
    for left, right in [("reserpine", "propranolol"), ("propranolol", "reserpine")]:
        reply = await h.query(left, intent="interaction", context={"partner": right})
        (claim,) = reply.data["provider_results"]["ddi-evidence"]["claims"]
        (study,) = claim["studies"]
        assert study["pmid"] == "1264468" and not study["measurements"]
        assert study["study_condition"]["index_drug"] == "reserpine"
        assert not study["study_condition"]["clinical_transfer"]
    challenge = lookup("metyrapone", partner="reserpine")["claims"][0]["studies"][0]
    assert challenge["measurements"]["short_term_n"] == 36
    assert challenge["measurements"]["after_mg_per_three_days_m2"] == 45.9
    for drug, partner in [("urea", "sorafenib"), ("sorafenib", "urea")]:
        result = lookup(drug, partner=partner)
        assert result["uncertainty"] == "unresolved"
        (claim,) = result["claims"]
        assert {s["pmid"] for s in claim["studies"]} == {
            "25667293",
            "33039810",
            "34910380",
        }
        assert claim["signals"][0]["kind"] == "context_difference"
        assert all(s["design"] == "randomized_add_on" for s in claim["studies"])
        assert "affected" not in claim
    scalp = lookup("urea", partner="methyl aminolevulinate")
    assert scalp["uncertainty"] == "unresolved"
    assert len(scalp["claims"][0]["studies"]) == 2
    assert lookup("urea", partner="capecitabine")["uncertainty"] == "unresolved"
    pk = lookup("sunitinib", partner="urea")["claims"][0]["studies"][0]
    assert pk["study_condition"]["metabolite"] == "N-desethyl sunitinib"


@pytest.mark.asyncio
async def test_bisacodyl_keeps_phase_controls_and_distinct_challenge_denominators():
    h = PharmacyHarness()
    for partner in ("loperamide", "misoprostol"):
        for left, right in (("bisacodyl", partner), (partner, "bisacodyl")):
            reply = await h.query(
                left, intent="interaction", context={"partner": right}
            )
            (claim,) = reply.data["provider_results"]["ddi-evidence"]["claims"]
            (study,) = claim["studies"]
            values = study["measurements"]
            assert study["direction"] == "reported"
            assert not study["study_condition"]["clinical_transfer"]
            if partner == "loperamide":
                assert values["percent_of_control_without_loperamide"] == 23
                assert values["percent_of_control_with_loperamide"] == 31
            else:
                assert values["parallel_n"] == 30 and values["subset_n"] == 4
                assert "灌腸" in study["observation"]
    assert not lookup("bisacodyl", partner="hyoscine")["claims"]


def test_floating_tables_require_exact_unique_populated_labels(tmp_path):
    xml_hash = runpy.run_path(str(SCRIPT))["xml_hash"]
    source = tmp_path / "study.xml"
    label = "floats-group / Table 4"
    table = "<table-wrap><label>Table 4</label><table><tr><td>8</td></tr></table></table-wrap>"

    def article(tables):
        source.write_text(
            "<article><front><article-meta><article-id pub-id-type='pmid'>12345</article-id></article-meta></front><floats-group>"
            + tables
            + "</floats-group></article>"
        )

    article(table)
    assert (
        xml_hash(source, "12345", label)
        == hashlib.sha256(source.read_bytes()).hexdigest()
    )
    for pid, locator in [
        ("12346", label),
        ("12345", label + ", Table 4"),
        ("12345", label + ", Table 5"),
        ("12345", label + "0"),
    ]:
        with pytest.raises(ValueError):
            xml_hash(source, pid, locator)
    for tables in (table + table, table.replace(">8<", "> <")):
        article(tables)
        with pytest.raises(ValueError):
            xml_hash(source, "12345", label)


@pytest.mark.asyncio
async def test_ophthalmic_study_and_four_arm_formula_keep_separate_endpoints():
    h = PharmacyHarness()
    for partner, direction in [
        ("pilocarpine hcl", "reported"),
        ("homatropine hydrobromide", "decreased"),
    ]:
        for left, right in (("urea", partner), (partner, "urea")):
            reply = await h.query(
                left, intent="interaction", context={"partner": right}
            )
            (claim,) = reply.data["provider_results"]["ddi-evidence"]["claims"]
            (study,) = claim["studies"]
            assert study["pmid"] == "6689446" and study["direction"] == direction
            assert study["study_condition"]["index_drug"] == partner
            assert not study["study_condition"]["clinical_transfer"]
            assert "乳膏" in study["study_condition"]["limits"]
    assert not lookup("trazodone hydrochloride", partner="l-tryptophan")["claims"]
    data = lookup("otilonium bromide", partner="samryungbaekchul-san")
    assert data["uncertainty"] == "unresolved"
    (trial,) = data["claims"][0]["studies"]
    assert trial["pmid"] == "31569833"
    assert trial["measurements"]["itt_n"] == 75
    assert trial["measurements"]["week_eight_primary_p"] == 0.867
    assert trial["measurements"]["week_twelve_secondary_pain_p"] == 0.030
    assert not lookup("otilonium bromide", partner="ginseng")["claims"]


@pytest.mark.asyncio
async def test_t26_agent_queries_keep_trial_discrepancies():
    harness = PharmacyHarness()
    for drug, partner, pmids, cue in [
        ("human albumin", "phenylephrine", {"41814182"}, "5% 白蛋白"),
        ("fusidic acid", "diltiazem", {"43150982"}, "首次提交"),
        ("rifampin", "fusidic acid", {"27682068", "27813241", "42708226"}, "預期暴露"),
    ]:
        result = await harness.query(
            drug, intent="interaction", context={"partner": partner}
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert result.status == "partial" and page["uncertainty"] == "unresolved"
        assert set(page["research"]) == pmids
        assert any(cue in msg for msg in result.warnings)


@pytest.mark.asyncio
async def test_denosumab_study_designs_stay_separate():
    harness = PharmacyHarness()
    for partner, pmid in [
        ("romosozumab", "38544922"),
        ("methotrexate", "26585988"),
        ("teriparatide", "28690911"),
    ]:
        result = await harness.query(
            "denosumab", intent="interaction", context={"partner": partner}
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert result.status == "partial" and pmid in page["research"]
        claim = next(
            c for c in page["claims"] if any(f["pmid"] == pmid for f in c["studies"])
        )
        if partner == "teriparatide":
            assert {"25933031", "27250971", "23683600"} <= page["research"].keys()
            assert page["uncertainty"] == "unresolved"
            assert {s["kind"] for s in claim["signals"]} == {
                "source_discrepancy",
                "context_difference",
            }
            continue
        assert claim["joint_response"] and "affected" not in claim
        if partner == "methotrexate":
            assert page["resolution"] == "add_on_only"
        else:
            assert claim["studies"][0]["design"] == "observational"
            assert any("觀察性三組" in msg for msg in result.warnings)


def test_observational_controls_need_bound_conditions_and_no_dose_assumption():
    for key in ("conditions", "dose_basis"):
        doc = json.loads(read_batch("ddi_batches/20270101-t28ab.json"))
        if key == "conditions":
            doc[key] = []
        else:
            doc["decisions"][0]["findings"][0]["component_controls"][key] = (
                "redistributed"
            )
        with pytest.raises(ValueError):
            EvidenceBatch.model_validate(doc)


@pytest.mark.asyncio
async def test_t35_titrated_doses_and_observational_scores_cannot_become_exposure_ratios():
    harness = PharmacyHarness()
    for drug, partner, pmid, warning in [
        ("norepinephrine", "selepressin", "28807037", "52 人給藥"),
        ("norepinephrine (as bitartrate)", "ephedrine", "41965525", "65 mmHg"),
        ("celecoxib", "escitalopram (as oxalate)", "43229610", "−3.24"),
    ]:
        for query, other in ((drug, partner), (partner, drug)):
            result = await harness.query(
                query, intent="interaction", context={"partner": other}
            )
            page = result.data["provider_results"]["ddi-evidence"]
            assert result.status == "partial" and any(
                warning in w for w in result.warnings
            )
            assert set(page["research"]) == {pmid}
            (claim,) = page["claims"]
            (study,) = claim["studies"]
            assert study["study_condition"]["measured_entity"] == "physiologic_response"
            if pmid == "28807037":
                assert study["measurements"]["intermediate_adjusted_mcg_kg"] == 249
                assert study["measurements"]["placebo_adjusted_mcg_kg"] == 761
            else:
                assert page["uncertainty"] == "unresolved"
                assert claim["joint_response"] and "affected" not in claim
                assert study["direction"] == "reported"
    assert not lookup("norepinephrine (as bitartrate)", partner="selepressin")["claims"]


@pytest.mark.parametrize("batch", ["t35ab", "t35b", "t41b"])
def test_requires_limited_comparisons_and_keeps_distinct_endpoints(batch):
    for change in ("direction", "design", "conditions", "comparison_basis", "signal"):
        raw = json.loads(read_batch(f"ddi_batches/20270101-{batch}.json"))
        d = raw["decisions"][0]
        item = d["findings"][0]
        if change == "signal":
            del d["signal"]
        elif change == "conditions":
            raw["conditions"] = []
        elif change == "direction":
            item["direction"] = "increased"
        elif change == "design":
            item["design"] = "human_pk"
        else:
            del item["comparison_basis"]
        with pytest.raises(ValueError):
            EvidenceBatch.model_validate(raw)


@pytest.mark.asyncio
async def test_t37_albumin_infusion_is_one_combination_with_unequal_denominators():
    harness = PharmacyHarness()
    a, b = "human albumin", "piperacillin and tazobactam"
    for drug, partner in [(a, b), (b, a)]:
        result = await harness.query(
            drug, intent="interaction", context={"partner": partner}
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert result.status == "partial" and any(
            "7 人與 4 人" in w and "25%" in w for w in result.warnings
        )
        assert set(page["research"]) == {"38069908"}
        (claim,) = page["claims"]
        (study,) = claim["studies"]
        assert study["direction"] == "no_significant_change"
        assert study["study_condition"]["index_drug"] == b
        m = study["measurements"]
        assert (m["day1_n"], m["day2_n"]) == (7, 4)
        assert m["free_pip_before_mg_h_l"] < m["free_pip_after_mg_h_l"]
    for split in ("piperacillin", "tazobactam", "esomeprazole"):
        assert not lookup(a, partner=split)["claims"]


@pytest.mark.asyncio
async def test_t40_terminal_dosimetry_keeps_age_discrepancy_and_repeated_treatments():
    harness = PharmacyHarness()
    a, b = "thyrotropin alfa", "radioiodine i-131"
    for query, partner in [(a, b), (b, a)]:
        result = await harness.query(
            query, intent="interaction", context={"partner": partner}
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert result.status == "partial" and page["uncertainty"] == "unresolved"
        assert set(page["research"]) == {"40182185", "30740336"}
        assert any("69 對 49.13" in w and "紅骨髓" in w for w in result.warnings)
        (claim,) = page["claims"]
        studies = {s["pmid"]: s for s in claim["studies"]}
        assert set(studies) == {"40182185", "30740336"}
        external = studies["30740336"]
        assert (
            external["direction"] == "decreased"
            and external["relation"] == "different_endpoint"
        )
        assert external["measurements"]["rhtsh_200cm_h"] == 13.1
        assert any("測距" in w for w in result.warnings)
        study = studies["40182185"]
        assert study["direction"] == "increased"
        assert study["design"] == "observational"
        assert study["study_condition"]["index_drug"] == b
        m = study["measurements"]
        assert (
            m["patients"] == 51
            and m["treatments"]
            == m["rhtsh_treatments"] + m["withdrawal_treatments"]
            == 55
        )
        assert m["whole_body_p"] == 0.014 and m["marrow_subgroup_p"] == 0.078
    assert not lookup("thyrotropin-releasing hormone", partner=b)["claims"]


@pytest.mark.asyncio
async def test_t41_different_denominators_cannot_be_merged():
    harness = PharmacyHarness()
    a, b = "hydroxychloroquine sulfate", "azithromycin"
    for query, partner in [(a, b), (b, a)]:
        result = await harness.query(
            query, intent="interaction", context={"partner": partner}
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert result.status == "partial" and page["uncertainty"] == "unresolved"
        assert any("141" in w and "143" in w for w in result.warnings)
        (claim,) = page["claims"]
        assert claim["joint_response"] and "affected" not in claim
        (study,) = claim["studies"]
        m = study["measurements"]
        assert (m["methods_azithromycin_n"], m["table_combination_n"]) == (141, 143)
        assert (m["combination_events"], m["monotherapy_events"]) == (35, 3)
    for query, partner in [
        ("dantrolene", "succinylcholine"),
        ("succinylcholine", "dantrolene"),
    ]:
        result = await harness.query(
            query, intent="interaction", context={"partner": partner}
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == {"4073445", "4051157"}
        assert any("20 分鐘" in w and "30 分鐘" in w for w in result.warnings)
        assert "4051157" in {
            s["pmid"]
            for c in page["claims"]
            for s in c["studies"]
            if s["measurements"].get("minutes") == 20
        }


@pytest.mark.asyncio
async def test_t42_capsaicin_primary_pain_does_not_inherit_secondary_area_change():
    harness = PharmacyHarness()
    for query, partner in (("ivabradine", "capsaicin"), ("capsaicin", "ivabradine")):
        result = await harness.query(
            query, intent="interaction", context={"partner": partner}
        )
        assert result.status == "partial" and any(
            "自發痛" in w for w in result.warnings
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == {"36241872"}
        (claim,) = page["claims"]
        primary, secondary = claim["studies"]
        assert primary["measurements"]["active_mm"] == 33.5
        assert primary["direction"] == "no_significant_change"
        assert (
            secondary["direction"] == "decreased"
            and secondary["measurements"]["active_cm2"] == 24.5
        )
        assert primary["pmid"] == secondary["pmid"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("drug", "partner", "pid", "key", "number", "warning"),
    [
        (
            "d-penicillamine",
            "copper-64 chloride",
            "38088886",
            "post_15h",
            12.17,
            "示蹤",
        ),
        (
            "trientine tetrahydrochloride",
            "copper-64 chloride",
            "38088886",
            "post_15h",
            6.19,
            "示蹤",
        ),
        (
            "nifuroxazide",
            "mesalamine",
            "40620467",
            "reported_response_p",
            0.037,
            "卡方",
        ),
        ("esketamine", "midazolam", "36183860", "active_n", 28, "四人"),
    ],
)
async def test_t46_research_only_conditions_in_both_query_directions(
    drug, partner, pid, key, number, warning
):
    harness = PharmacyHarness()
    for left, right in [(drug, partner), (partner, drug)]:
        result = await harness.query(
            left, intent="interaction", context={"partner": right}
        )
        assert result.status == "partial" and any(warning in w for w in result.warnings)
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == {pid}
        (claim,) = page["claims"]
        (study,) = claim["studies"]
        assert study["measurements"][key] == number
        if pid != "38088886":
            assert study["design"] == "randomized_add_on"
        if pid != "36183860":
            assert claim["signals"]


@pytest.mark.asyncio
async def test_t49_preserves_title_warning_and_route_limit_both_ways():
    harness = PharmacyHarness()
    for drug, partner in [
        ("nicergoline", "metaraminol"),
        ("metaraminol", "nicergoline"),
    ]:
        result = await harness.query(
            drug, intent="interaction", context={"partner": partner}
        )
        assert result.status == "partial"
        assert any("題名" in w and "糖衣錠" in w for w in result.warnings)
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == {"15481"}
        (claim,) = page["claims"]
        (study,) = claim["studies"]
        assert study["measurements"] == {"patients": 7, "nicergoline_iv_mg": 10}


@pytest.mark.asyncio
async def test_t51_parent_and_metabolite_scope_without_salt_transfer():
    harness = PharmacyHarness()
    for drug, partner in [("haloperidol", "trazodone"), ("trazodone", "haloperidol")]:
        result = await harness.query(
            drug, intent="interaction", context={"partner": partner}
        )
        assert result.status == "partial" and any("m-CPP" in w for w in result.warnings)
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == {"9029745"}
        (claim,) = page["claims"]
        parent, metabolite = claim["studies"]
        assert parent["direction"] == "no_significant_change"
        assert metabolite["direction"] == "increased"
        assert [r["measurements"]["after_ng_ml"] for r in (parent, metabolite)] == [
            856,
            92,
        ]
    assert (
        "9029745"
        not in lookup("trazodone hydrochloride", partner="haloperidol")["research"]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("salt", "key", "value"),
    [
        ("zinc acetate", "once_table_post_sd", 10.3),
        ("zinc gluconate", "tid_table_pre_sd", 4.4),
    ],
)
async def test_t51_distinct_tracer_arms_both_hold_reporting_discrepancies(
    salt, key, value
):
    harness = PharmacyHarness()
    tracer = "copper-64 chloride"
    for left, right in [(salt, tracer), (tracer, salt)]:
        result = await harness.query(
            left, intent="interaction", context={"partner": right}
        )
        assert result.status == "partial" and any(
            "十三小時" in w for w in result.warnings
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == {"36038585"}
        (claim,) = page["claims"]
        (study,) = claim["studies"]
        assert claim["signals"] and study["measurements"][key] == value
        assert study["measurements"]["analyzed"] == 37
        if salt == "zinc acetate":
            assert study["measurements"]["once_post"] == 17.8
            assert study["measurements"]["once_abstract_post"] == 17.4
        else:
            assert study["measurements"]["once_upper95"] == 116
    assert (
        "36038585" not in lookup("zinc (acetate dihydrate)", partner=tracer)["research"]
    )


@pytest.mark.asyncio
async def test_t52_hydrate_labels_never_inherit_unqualified_zinc_evidence():
    h = PharmacyHarness()
    d = SCRIPT.parents[1] / "docs/architecture/atc3"
    refs = json.loads((d / "t52-sources.json").read_bytes())
    for n, digest in refs["inputs"].items():
        assert hashlib.sha256((d / n).read_bytes()).hexdigest() == digest
    eu = refs["authority"]["fr"]
    tw = json.loads((d / "t52-tw.json").read_bytes())["records"]["A16A-2"]
    assert tw["sections"]["7"]["mentions"] == ["trientine", "維生素c"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert (
            hashlib.sha256((cache / eu["file"]).read_bytes()).hexdigest()
            == eu["sha256"]
        )
        screen = runpy.run_path(str(SCRIPT.with_name("atc3_warning_sections.py")))[
            "screen"
        ]
        assert (
            screen(cache / "s59labels", {"A16A-2": tw["terms"]})["records"]["A16A-2"]
            == tw
        )
        for pid, receipt in refs["access"].items():
            response = cache / "review" / receipt["file"]
            assert (
                hashlib.sha256(response.read_bytes()).hexdigest() == receipt["sha256"]
            )
            data = json.loads(response.read_bytes())
            assert data["identifiers"]["pmid"] == pid
            assert (
                not data["content"]
                or data["content"] == "Not available for public API users."
            )
    for z in ("zinc (acetate dihydrate)", "zinc acetate dihydrate"):
        for drug in ("ascorbic acid", "trientine"):
            for left, right in ((z, drug), (drug, z)):
                r = await h.query(
                    left, intent="interaction", context={"partner": right}
                )
                page = r.data["provider_results"]["ddi-evidence"]
                (stop,) = page["label_stops"]
                assert (
                    stop["status"] == "insufficient_evidence"
                    and not stop["clinical_transfer"]
                )
                assert stop["section_sha256"]["7"] == tw["sections"]["7"]["sha256"]
                assert r.status == "partial" and page["resolution"] == "regulatory_only"
                assert not page["research"] and not page["claims"]
                assert {tw["source"]["sha256"], eu["sha256"]} <= {
                    s.version for s in r.sources
                }
                assert any("尿銅" in w for w in r.warnings) == (drug == "trientine")
    assert "label_stops" not in lookup(
        "zinc acetate dihydrate", partner="penicillamine"
    )
    assert "label_stops" not in lookup("zinc sulfate", partner="trientine")
    assert "label_stops" not in load_graph("20270101-t51b").lookup(
        "zinc acetate dihydrate", DDIFilters(partner="trientine"), 10
    )
    for partner in ("ascorbic acid", "trientine", "penicillamine"):
        for a, b in (("zinc", partner), (partner, "zinc")):
            r = await h.query(a, intent="interaction", context={"partner": b})
            page = r.data["provider_results"]["ddi-evidence"]
            assert r.status == "partial" and set(page["research"]) == {"8440814"}
            assert "label_stops" not in page
            assert page["claims"][0]["studies"][0]["direction"] == "undetermined"
            assert any("未核鋅鹽" in w for w in r.warnings)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("left", "right", "pid", "metric", "value", "warning"),
    [
        ("penicillamine", "chloroquine", "2664169", "increase_pct", 34, "對映體"),
        ("penicillamine", "indomethacin", "2664169", "increase_pct", 26, "對映體"),
        ("prazosin", "verapamil", "6499353", "combined_4h_mmhg", 89, "站姿"),
        ("prazosin", "ethanol", "10777036", "during_dbp", -17.8, "舒張壓"),
        ("riboflavin", "triethanolamine myristate", "9098843", "lead_min", 30, "時序"),
        ("gemcitabine", "oxaliplatin", "17075318", "peak_p", 0.28, "mg/m"),
        ("gemcitabine", "bortezomib", "19383850", "change_pct", -82.2, "總磷酸化物"),
        ("fluorouracil", "gemcitabine", "12855261", None, None, "folinic acid"),
        ("fluorouracil", "leucovorin", "10483607", "patients", 16, "口服錠"),
    ],
)
async def test_t55_original_measurements_and_limits_both_ways(
    left, right, pid, metric, value, warning
):
    h = PharmacyHarness()
    for query, partner in ((left, right), (right, left)):
        r = await h.query(query, intent="interaction", context={"partner": partner})
        page = r.data["provider_results"]["ddi-evidence"]
        assert r.status == "partial" and any(warning in w for w in r.warnings)
        (study,) = (
            s for claim in page["claims"] for s in claim["studies"] if s["pmid"] == pid
        )
        if metric:
            assert study["measurements"][metric] == value
        else:
            assert not study.get("measurements") and study["direction"] == "increased"
        if pid in ("10483607", "6499353"):
            item = "L01B-2" if pid == "10483607" else "C08D-2"
            source = json.loads(
                (
                    SCRIPT.parents[1] / "docs/architecture/atc3/product-114-t55b.json"
                ).read_bytes()
            )["records"][item]["captures"][0]
            assert source["sha256"] in {s.version for s in r.sources}
        if pid == "6499353":
            assert any("40%" in w for w in r.warnings)
            assert 40 not in study["measurements"].values()
        if pid == "10483607":
            assert study["relation"] == "different_regimen"


def test_t55_no_unverified_transfer_to_salts_enantiomer_or_registration():
    for drug, partner, pid in [
        ("prazosin (hcl)", "verapamil", "6499353"),
        ("d-penicillamine", "chloroquine", "2664169"),
        ("gemcitabine hydrochloride", "bortezomib", "19383850"),
        ("riboflavin phosphate sodium", "triethanolamine myristate", "9098843"),
    ]:
        assert pid not in lookup(drug, partner=partner)["research"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("left", "right", "pid", "key", "value", "warning"),
    [
        ("methyltestosterone", "insulin", "9851788", "euglycemic_n", 7, "七人"),
        ("stanozolol", "calcium", "3333017", "infusion_min", 10, "另一組"),
        ("methscopolamine", "arginine", "1988776", "men", 6, "內源性"),
        (
            "methscopolamine bromide",
            "insulin",
            "659621",
            "insulin_test_n",
            12,
            "變異數",
        ),
        ("methscopolamine bromide", "insulin", "3391341", "n", 8, "對照夜"),
        ("scopolamine", "physostigmine", "3018822", "challenge_n", 15, "前處理"),
        ("methscopolamine", "physostigmine", "323025", "n", 14, "兩天"),
    ],
)
async def test_t60_challenge_and_dose_denominators(
    left, right, pid, key, value, warning
):
    harness = PharmacyHarness()
    for a, b in ((left, right), (right, left)):
        result = await harness.query(a, intent="interaction", context={"partner": b})
        page = result.data["provider_results"]["ddi-evidence"]
        assert result.status == "partial" and any(
            warning in msg for msg in result.warnings
        )
        (study,) = (s for c in page["claims"] for s in c["studies"] if s["pmid"] == pid)
        assert study["measurements"][key] == value
        if pid == "659621":
            assert study["direction"] == "mixed"
        elif pid == "3391341":
            assert study["relation"] == "different_regimen"
        elif pid == "323025":
            assert page["resolution"] == "add_on_only"
            assert "affected" not in page["claims"][0]
        elif pid == "3333017":
            assert study["direction"] == "reported"


def test_t60_no_salt_or_endogenous_hormone_transfer():
    assert "1988776" not in lookup("methscopolamine", partner="insulin")["research"]
    for term in ("methscopolamine", "methscopolamine methylsulfate"):
        assert not {"659621", "3391341"}.intersection(
            lookup(term, partner="insulin")["research"]
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("left", "right", "pid", "cue"),
    [
        ("tolvaptan", "rosuvastatin", "33742787", "DM-4013"),
        ("calcium carbonate", "levothyroxine", "11716045", "鈣量"),
        ("calcium", "denosumab", "37959369", "維生素 D"),
    ],
)
async def test_t63_verified_exposures_and_stopping_conditions(left, right, pid, cue):
    harness = PharmacyHarness()
    for a, b in ((left, right), (right, left)):
        result = await harness.query(a, intent="interaction", context={"partner": b})
        page = result.data["provider_results"]["ddi-evidence"]
        assert result.status == "partial" and any(cue in msg for msg in result.warnings)
        claim, finding = next(
            (c, f) for c in page["claims"] for f in c["studies"] if f["pmid"] == pid
        )
        m = finding["measurements"]
        if pid == "33742787":
            assert page["uncertainty"] == "unresolved"
            assert claim["affected"] == "rosuvastatin"
            assert m["auc_t_ratio"] == 1.691 and m["paired_n"] == 14
            assert m["auc_inf_n"] == 6 and m["auc_inf_ratio"] == 1.281
            assert "DM-4103" in claim["signals"][0]["contexts"][pid]
        elif pid == "11716045":
            assert finding["relation"] == "different_regimen"
            assert m["with_peak_min"] == 240 and m["alone_peak_min"] == 120
        else:
            assert claim["joint_response"] and "affected" not in claim
            assert m["per_group_n"] * 3 == m["n"] == 189
            assert finding["design"] == "observational"


def test_t63_salts_disease_terms_and_column_names_are_not_partners():
    for a, b, pid in [
        ("thyroid", "calcium", "11716045"),
        ("plasma protein", "tolvaptan", "33742787"),
        ("teicoplanin", "leucovorin calcium", "19269903"),
    ]:
        assert pid not in lookup(a, partner=b)["research"]


def test_t63_taiwan_label_agreement_does_not_resolve_the_metabolite():
    folder = SCRIPT.parents[1] / "docs/architecture/atc3"
    review = json.loads((folder / "product-114-t63b-review.json").read_bytes())[
        "seats"
    ]["C03X-1"]
    assert review["code"] == "BC27342100" and review["locator"] == "7"
    held = review["withheld"]["rosuvastatin"]
    assert held["status"] == "unresolved" and held["pmids"] == ["33742787"]
    assert held["section_sha256"] == review["section_sha256"]
    finding = lookup("tolvaptan", partner="rosuvastatin")["claims"][0]["studies"][0]
    for key in ("cmax_ratio", "auc_t_ratio"):
        ratio = finding["measurements"][key]
        assert f"{round((ratio - 1) * 100)}%" in held["reason"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("a", "b", "pid", "cue", "key", "value"),
    [
        *[
            (drug, "adenosine monophosphate", "12589354", "PC20", "pc20_mg_ml", pc)
            for drug, pc in [
                ("levocetirizine dihydrochloride", 163),
                ("desloratadine", 189),
                ("fexofenadine hydrochloride", 176),
            ]
        ],
        ("dexchlorpheniramine maleate", "histamine", "2972549", "安慰劑", "dose_mg", 6),
        ("cetirizine dihydrochloride", "histamine", "2972549", "安慰劑", "dose_mg", 10),
        ("gatifloxacin", "povidone-iodine", "19501409", "培養陽性", "patients", 129),
        ("moxifloxacin", "povidone-iodine", "19969216", "兩組術前", "completed", 464),
        ("lidocaine", "povidone-iodine", "37642415", "注射次數", "injections", 102908),
    ],
)
async def test_t66_arms_and_denominators_in_both_orders(a, b, pid, cue, key, value):
    harness = PharmacyHarness()
    for left, right in [(a, b), (b, a)]:
        result = await harness.query(
            left, intent="interaction", context={"partner": right}
        )
        assert result.status == "partial" and any(cue in msg for msg in result.warnings)
        page = result.data["provider_results"]["ddi-evidence"]
        study = next(
            v for c in page["claims"] for v in c["studies"] if v["pmid"] == pid
        )
        m = study["measurements"]
        assert m[key] == value
        if pid == "12589354":
            assert m["shared_n"] == 16 and m["placebo_pc20_mg_ml"] == 86
        if pid == "37642415":
            assert study["design"] == "observational"
            assert (
                m["gel_first_injections"] + m["pvi_first_injections"] == m["injections"]
            )
        if pid in ("19501409", "19969216"):
            assert study["design"] == "randomized_add_on"


def test_t66_separate_comparator_arms_do_not_imply_joint_use():
    for a, b, pid in [
        ("levocetirizine dihydrochloride", "desloratadine", "12589354"),
        ("cetirizine dihydrochloride", "dexchlorpheniramine maleate", "2972549"),
        ("levocetirizine", "adenosine monophosphate", "12589354"),
    ]:
        assert pid not in lookup(a, partner=b)["research"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "a,b,pid,cue,key,value,direction",
    [
        (
            "hydroxychloroquine",
            "metoprolol",
            "10848718",
            "探針",
            "auc_increase_pct",
            65,
            "increased",
        ),
        (
            "hydroxychloroquine",
            "dextromethorphan",
            "10848718",
            "表型轉換",
            "phenotype_switch_n",
            1,
            "no_significant_change",
        ),
        ("albumin", "naproxen", "19878101", "游離比例", "albumin_pct", 20, "increased"),
        (
            "lidocaine",
            "cisatracurium besylate",
            "40415064",
            "肌鬆深度",
            "p",
            0.345,
            "no_significant_change",
        ),
        (
            "dexmedetomidine",
            "cisatracurium besylate",
            "37732030",
            "按需追加",
            "dexmedetomidine_arm_mg",
            29.8,
            "decreased",
        ),
        (
            "methyltestosterone",
            "esterified estrogens",
            "1497051",
            "三臂整體",
            "completed",
            16,
            "no_significant_change",
        ),
    ],
)
async def test_t71_probes_doses_and_three_arm_comparison(
    a, b, pid, cue, key, value, direction
):
    harness = PharmacyHarness()
    for left, right in ((a, b), (b, a)):
        result = await harness.query(
            left, intent="interaction", context={"partner": right}
        )
        assert result.status == "partial" and any(cue in msg for msg in result.warnings)
        page = result.data["provider_results"]["ddi-evidence"]
        study = next(
            v for c in page["claims"] for v in c["studies"] if v["pmid"] == pid
        )
        assert study["measurements"][key] == value
        assert study["direction"] == direction
        if b == "cisatracurium besylate":
            assert study["design"] == "randomized_add_on"
        if pid == "1497051":
            assert study["measurements"]["arms"] == 3
            assert "p" not in study["measurements"]


def test_t71_do_not_transfer_active_control_salt_or_formulation():
    for a, b, pid in [
        ("hydroxychloroquine sulfate", "metoprolol", "10848718"),
        ("human albumin", "naproxen", "19878101"),
        ("methyltestosterone", "conjugated estrogens", "1497051"),
        ("methyltestosterone", "esterified estrogens", "11449079"),
    ]:
        assert pid not in lookup(a, partner=b)["research"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "a,b,pid,cue",
    [
        ("ivabradine", "phenylephrine", "26764413", "負荷時心率"),
        ("ivabradine", "sodium nitroprusside", "26764413", "負荷時心率"),
        ("betamethasone sodium phosphate", "colchicine", "37789351", "正文分母"),
        ("tak-071", "donepezil", "34240455", "八人"),
    ],
)
async def test_t74_endpoints_and_withheld_denominators(a, b, pid, cue):
    harness = PharmacyHarness()
    for left, right in ((a, b), (b, a)):
        result = await harness.query(
            left, intent="interaction", context={"partner": right}
        )
        assert result.status == "partial" and any(cue in msg for msg in result.warnings)
        page = result.data["provider_results"]["ddi-evidence"]
        claim, finding = next(
            (c, f) for c in page["claims"] for f in c["studies"] if f["pmid"] == pid
        )
        m = finding["measurements"]
        if pid == "37789351":
            assert page["uncertainty"] == "unresolved"
            assert "74" in claim["signals"][0]["contexts"][pid]
            assert (
                m["completed"] == m["rinse_n"] + m["colchicine_n"] + m["both_n"] == 86
            )
            assert "p" not in m
        elif pid == "34240455":
            assert m["cohort_3mg_auc_tau_upper90"] == 1.260
            assert (
                m["table_n_per_cohort"]
                == m["active_per_cohort"] + m["placebo_per_cohort"]
            )
        elif b == "phenylephrine":
            assert m["hr_p_lt"] == 0.002 and m["sbp_p"] == 0.073
        else:
            assert m["sbp_p"] == 0.158 and "hr_bpm" not in m


def test_t74_unverified_salt_and_excipient_are_not_study_partners():
    for a, b, pid in [
        ("ivabradine hydrochloride", "phenylephrine", "26764413"),
        ("betamethasone dipropionate", "colchicine", "37789351"),
        ("donepezil hcl", "tak-071", "34240455"),
        ("hypromellose", "donepezil", "34240455"),
    ]:
        assert pid not in lookup(a, partner=b)["research"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "a,b,pid,cue",
    [
        ("methotrexate", "maraviroc", "22251436", "四小時"),
        ("methotrexate", "vidofludimus", "31621054", "背景劑量"),
        ("sodium chloride", "telmisartan", "19549737", "低鹽層"),
        ("testosterone", "vitamin d3", "38552276", "人時"),
    ],
)
async def test_t76_arms_ratios_and_subgroup_stop_in_either_direction(a, b, pid, cue):
    harness = PharmacyHarness()
    for left, right in ((a, b), (b, a)):
        result = await harness.query(
            left, intent="interaction", context={"partner": right}
        )
        assert result.status == "partial" and any(cue in msg for msg in result.warnings)
        page = result.data["provider_results"]["ddi-evidence"]
        claim, finding = next(
            (c, f) for c in page["claims"] for f in c["studies"] if f["pmid"] == pid
        )
        m = finding["measurements"]
        if pid == "19549737":
            assert page["uncertainty"] == "unresolved"
            assert m["low_diet_abstract_p"] == m["overall_p"] == 0.004
            assert m["low_diet_body_p"] == 0.02
            assert "LDD" in claim["signals"][0]["contexts"][pid]
        elif pid == "22251436":
            assert m["pk_assigned_n"] == 16 and m["auc_window_h"] == 4
            assert [m["low_auc_ratio"], m["high_auc_ratio"]] == [0.96, 1.18]
            assert claim["affected"] == "methotrexate"
        elif pid == "31621054":
            assert finding["design"] == "observational" and m["trough_p"] == 0.023
            assert not finding.get("pathways")
        else:
            assert m["fallers"] == 37 and m["falls"] == 72
            assert m["combination_vs_placebo_irr"] == 1.01
            assert "interaction_p" not in m


def test_t76_fixed_sequence_and_formulation_do_not_create_extra_partners():
    for a, b, pid in [
        ("sodium chloride", "hydrochlorothiazide", "19549737"),
        ("maraviroc", "vidofludimus", "22251436"),
        ("testosterone cypionate", "vitamin d3", "38552276"),
    ]:
        assert pid not in lookup(a, partner=b)["research"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "partner,pmids,direction",
    [
        ("desipramine", {"8703648", "10510145"}, "increased"),
        ("nadolol", {"9517371"}, "no_significant_change"),
        ("venlafaxine", {"10510145"}, "increased"),
        ("paroxetine", {"10510145"}, "no_significant_change"),
    ],
)
async def test_t78_local_response_is_bound_to_the_salt_and_arm(
    partner, pmids, direction
):
    harness = PharmacyHarness()
    salt = "norepinephrine (as bitartrate)"
    for left, right in [(salt, partner), (partner, salt)]:
        result = await harness.query(
            left, intent="interaction", context={"partner": right}
        )
        assert result.status == "partial" and any(
            "手背局部" in s for s in result.warnings
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == pmids
        for claim in page["claims"]:
            assert claim["affected"] == salt
            for finding in claim["studies"]:
                assert finding["direction"] == direction
                if partner == "venlafaxine":
                    assert finding["measurements"]["dose_mg"] == 150
                if partner == "nadolol":
                    assert finding["measurements"]["ci95_low"] < 0
    assert not pmids.intersection(lookup("norepinephrine", partner=partner)["research"])


def test_t78_salt_lookup_keeps_the_hydrate_and_stereoisomer_distinct():
    folder = SCRIPT.parents[1] / "docs/architecture/atc3"
    record = json.loads((folder / "t78-salt.json").read_bytes())
    for key, filename in [
        ("preflight", "t78-preflight"),
        ("product", "product-114-t78b"),
    ]:
        assert (
            record[key + "_sha256"]
            == hashlib.sha256((folder / (filename + ".json")).read_bytes()).hexdigest()
        )
    gate = json.loads((folder / "t78-preflight.json").read_bytes())["records"]
    assert gate["9241098"]["holds"] == ["version_conflict"]
    assert set(record["studies"]) == {"8703648", "10510145", "9517371"}
    ids = record["lookups"]
    assert ids[record["study_literal"]]["CID"] == 25127519
    assert ids["norepinephrine bitartrate"]["scope"] == "hydrate_reference_only"
    assert (
        ids["norepinephrine hydrogen tartrate"]["scope"]
        == "exclude_opposite_stereochemistry"
    )
    assert not record["clinical_transfer"]
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base)
        articles = {
            i["pmid"]: i["abstract"]
            for i in json.loads((cache / "hits/t78-acid.json").read_bytes())["items"]
        }
        for pid, row in record["studies"].items():
            a, b = row["abstract_range"]
            assert articles[pid][a:b].lower() == record["study_literal"]
            assert (
                hashlib.sha256(articles[pid].encode()).hexdigest()
                == gate[pid]["abstract_sha256"]
            )
        props = cache / "t78props.json"
        assert (
            hashlib.sha256(props.read_bytes()).hexdigest()
            == record["properties"]["sha256"]
        )
        for q, source in ids.items():
            blob = (cache / ("t78-" + q.replace(" ", "-") + ".json")).read_bytes()
            assert hashlib.sha256(blob).hexdigest() == source["sha256"]
            (item,) = json.loads(blob)["InformationList"]["Information"]
            assert item["CID"] == source["CID"] and set(source["names"]) <= set(
                item["Synonym"]
            )
            assert {
                k: source[k] for k in ("CID", "IUPACName", "InChI", "MolecularFormula")
            } in json.loads(props.read_bytes())["PropertyTable"]["Properties"]


@pytest.mark.asyncio
async def test_t82_growth_velocity_preserves_populations_and_early_stop():
    harness = PharmacyHarness()
    for left, right in [("somatropin", "leuprorelin"), ("leuprorelin", "somatropin")]:
        result = await harness.query(
            left, intent="interaction", context={"partner": right}
        )
        assert result.status == "partial"
        assert any("近成人身高不能正式比較" in s for s in result.warnings)
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == {"29669803"}
        (claim,) = page["claims"]
        assert page["resolution"] == "add_on_only"
        assert (
            claim["joint_response"]
            and "affected" not in claim
            and "coadministered" not in claim
        )
        (finding,) = claim["studies"]
        assert finding["direction"] == "reported"
        assert finding["design"] == "randomized_add_on"
        assert finding["design_review"]["previous_direction"] == "decreased"
        values = finding["measurements"]
        assert (values["combination_cm_per_year"], values["alone_cm_per_year"]) == (
            4.9,
            7.8,
        )
        assert (values["randomized_combination"], values["randomized_alone"]) == (
            45,
            44,
        )
        assert values["auxology_population"] == 88
        assert (values["safety_combination"], values["safety_alone"]) == (46, 45)
    for partner in ("triptorelin", "testosterone undecanoate", "leuprorelin acetate"):
        assert "29669803" not in lookup("somatropin", partner=partner)["research"]


def test_t84_preserves_the_old_snapshot_and_checks_review_scope():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.ddi_batch import AddOnReview

    pair = ("leuprorelin", "somatropin")
    old = load_graph("20270101-t82b").reports
    (claim,) = [c for c in old["claims"] if tuple(c["pair"]) == pair]
    assert claim["affected"] == "somatropin"
    assert claim["studies"][0]["design"] == "randomized_trial"
    folder = SCRIPT.parents[1] / "docs/architecture/atc3"
    (raw,) = json.loads((folder / "t84-add-on.json").read_bytes())
    review = AddOnReview.model_validate(raw)
    record = deepcopy(
        {
            "claims": [claim],
            "traces": {pair: old["traces"][pair]},
            "research": {"29669803": old["research"]["29669803"]},
        }
    )
    for key, value in [
        ("source_sha256", "0" * 64),
        ("locator", "abstract"),
        ("original_batch", "20270101-t81b"),
        ("pair", pair[::-1]),
    ]:
        with pytest.raises(ValueError, match="add-on review"):
            review.model_copy(update={key: value}).apply(record, "20270101-t84b")
    review.apply(record, "20270101-t84b")
    with pytest.raises(ValueError, match="add-on review"):
        review.apply(record, "20270101-t85b")
    assert claim["affected"] == "somatropin"


@pytest.mark.asyncio
async def test_t84_platelet_specific_outcome_is_not_a_clinical_aspirin_effect():
    harness = PharmacyHarness()
    for a, b in [("aspirin", "darbepoetin alfa"), ("darbepoetin alfa", "aspirin")]:
        result = await harness.query(a, intent="interaction", context={"partner": b})
        assert result.status == "partial"
        assert any("AA 誘發聚集" in warning for warning in result.warnings)
        page = result.data["provider_results"]["ddi-evidence"]
        assert page["uncertainty"] == "unresolved"
        (claim,) = page["claims"]
        assert claim["signals"][0]["kind"] == "source_discrepancy"
        assert "affected" not in claim
        (study,) = claim["studies"]
        assert study["direction"] == "reported"
        values = study["measurements"]
        assert (
            values["esa_visit_n"],
            values["combined_visit_n"],
            values["washout_visit_n"],
        ) == (23, 20, 15)
        assert (
            values["esa_aa_u"],
            values["combined_aa_u"],
            values["washout_aa_u"],
        ) == (118, 29, 118)


def test_t84_colon_table_locator_requires_unique_rows(tmp_path):
    verify = runpy.run_path(str(SCRIPT))["xml_hash"]
    path = tmp_path / "study.xml"
    table = "<table-wrap><label>Table 2:</label><table><tr><td>AA</td></tr></table></table-wrap>"
    template = '<article><front><article-meta><article-id pub-id-type="pmid">99</article-id></article-meta></front><body>{}</body></article>'
    path.write_text(template.format(table))
    assert (
        verify(path, "99", "Table 2: / tr[1-1]")
        == hashlib.sha256(path.read_bytes()).hexdigest()
    )
    for content, end in [(table, 2), (table * 2, 1), (table.replace("AA", ""), 1)]:
        path.write_text(template.format(content))
        with pytest.raises(ValueError, match="table rows"):
            verify(path, "99", f"Table 2: / tr[1-{end}]")


@pytest.mark.asyncio
async def test_t85_factorial_comparison_does_not_pool_washout_results():
    harness = PharmacyHarness()
    for left, right in [("pioglitazone", "somatropin"), ("somatropin", "pioglitazone")]:
        result = await harness.query(
            left, intent="interaction", context={"partner": right}
        )
        assert result.status == "partial" and any(
            "雙安慰劑" in w for w in result.warnings
        )
        page = result.data["provider_results"]["ddi-evidence"]
        (claim,) = page["claims"]
        assert claim["joint_response"] and "affected" not in claim
        (finding,) = claim["studies"]
        assert finding["pmid"] == "17479164" and finding["direction"] == "reported"
        assert set(finding["component_controls"]["monotherapy"]) == {left, right}
        units = finding["measurements"]
        assert (units["randomized_n"], units["treated_n"], units["analysis_n"]) == (
            81,
            76,
            62,
        )
        assert (
            units["combination_difference_cm2"],
            units["combined_reduction_pct"],
        ) == (-31.4, 16.6)
        assert not any("glucose" in k or "sspg" in k for k in units)
    assert "17479164" not in lookup("somatropin", partner="octreotide")["research"]


def test_t85_source_uses_exact_products_and_nested_locator(tmp_path):
    root = SCRIPT.parents[1] / "docs/architecture/atc3"
    evidence = json.loads((root / "t85-identity.json").read_bytes())
    assert evidence["us"]["nutroBLA"]["product"]["brand_name"] == "NUTROPIN AQ"
    assert (
        evidence["us"]["nutroBLA"]["product"]["active_ingredients"][0]["name"]
        == "SOMATROPIN"
    )
    assert evidence["us"]["actosFDA"]["product"]["active_ingredients"] == [
        {"name": "PIOGLITAZONE HYDROCHLORIDE", "strength": "EQ 30MG BASE"}
    ]
    study = lookup("somatropin", partner="pioglitazone")["claims"][0]["studies"][0]
    assert evidence["source_sha256"] == study["study_condition"]["source_sha256"]
    check = runpy.run_path(str(SCRIPT))["xml_hash"]
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            check(Path(base) / "review/PMC1865086.xml", "17479164", study["locator"])
            == evidence["source_sha256"]
        )
        for key, record in evidence["us"].items():
            raw = (Path(base) / f"t85-{key}.raw").read_bytes()
            assert hashlib.sha256(raw).hexdigest() == record["sha256"]
            (entry,) = json.loads(raw)["results"]
            assert entry["application_number"] == record["application_number"]
            assert record["product"] in entry["products"]
    src = tmp_path / "nested.xml"
    section = "<sec><title>Outcomes</title><sec><title>VAT</title><p>10</p></sec></sec>"
    template = '<article><front><article-meta><article-id pub-id-type="pmid">1</article-id></article-meta></front><body><sec><title>RESULTS</title>{}</sec></body></article>'
    for data in (
        section * 2,
        section.replace("VAT", "SSPG"),
        section.replace("Outcomes", "Other"),
    ):
        src.write_text(template.format(data))
        with pytest.raises(ValueError, match="ambiguous results"):
            check(src, "1", "RESULTS / Outcomes / VAT / p[1]")


@pytest.mark.asyncio
async def test_t88_two_separate_escitalopram_protocols_bind_only_the_reviewed_pairs():
    data = SCRIPT.parents[1] / "docs/architecture/atc3"
    notes = json.loads((data / "t88-protocols.json").read_bytes())
    product = json.loads((data / "product-114-t88b.json").read_bytes())["records"][
        "N06A-2"
    ]
    label = product["captures"][0]
    assert label["section_hits"]["7"] == sorted(notes["trials"])
    h = PharmacyHarness()
    salt = "escitalopram (as oxalate)"
    for other, trial in notes["trials"].items():
        assert not load_graph("20270101-t85b").protocol_name(salt, other)
        for q, p in [(salt, other), (other, "escitalopram oxalate")]:
            result = await h.query(q, intent="interaction", context={"partner": p})
            page = result.data["provider_results"]["ddi-evidence"]
            match = page["name_match"]
            assert match["target"] == "escitalopram" and not match["clinical_transfer"]
            assert match["section_sha256"] == label["section_sha256"]["1"]
            assert match["abstract_sha256"] == notes["abstract_sha256"]
            (claim,) = page["claims"]
            (study,) = claim["studies"]
            assert claim["affected"] == "escitalopram" and study["pmid"] == "16120067"
            condition = study["study_condition"]
            assert trial["reference"] in condition["population"]
            assert "90% CI" in condition["limits"] and "95% CI" in condition["limits"]
            x = study["measurements"]
            assert trial["article_auc_ci95"] == [
                x["auc_ratio"],
                x["auc_ratio_ci95_low"],
                x["auc_ratio_ci95_high"],
            ]
            assert trial["pmda_auc_ci90"][0] == x["auc_ratio"]
            assert trial["pmda_auc_ci90"] != trial["article_auc_ci95"]
            assert any("三藥" in warning for warning in result.warnings)
            for source in (notes["review"], notes["label"], label):
                url = source.get("request") or source["url"]
                assert any(
                    s.version == source["sha256"] and str(s.uri) == url
                    for s in result.sources
                )
    for other in ("celecoxib", "ritonavir", "esomeprazole", "metoprolol"):
        assert "name_match" not in lookup(salt, partner=other)
    assert "name_match" not in lookup("citalopram", partner="omeprazole")
    assert "name_match" not in lookup("escitalopram oxalate", partner="celecoxib")


def test_t88_challenge_is_not_a_new_salt_or_a_unique_combination_effect():
    pair = lookup("levocetirizine", partner="montelukast")
    (claim,) = pair["claims"]
    assert claim["joint_response"] and "affected" not in claim
    study = next(s for s in claim["studies"] if s["pmid"] == "24281730")
    assert (
        study["pmid"] == "24281730"
        and study["measurements"]["combination_mean"] == 2.75
    )
    assert study["component_controls"]["dose_basis"] == "not_verified"
    assert (
        "24281730"
        not in lookup("levocetirizine dihydrochloride", partner="montelukast")[
            "research"
        ]
    )
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        notes = json.loads(
            (
                SCRIPT.parents[1] / "docs/architecture/atc3/t88-protocols.json"
            ).read_bytes()
        )
        path = Path(base)
        for tag, key in (("esR", "review"), ("esL", "label")):
            assert (
                hashlib.sha256((path / f"t88-{tag}.raw").read_bytes()).hexdigest()
                == notes[key]["sha256"]
            )
        for receipt in notes["access"].values():
            xml = path / "review" / (receipt["pmc"] + ".xml")
            assert hashlib.sha256(xml.read_bytes()).hexdigest() == receipt["sha256"]
        assert (
            runpy.run_path(str(SCRIPT))["xml_hash"](
                path / "review/PMC3921455.xml", "24281730", study["locator"]
            )
            == notes["access"]["24281730"]["sha256"]
        )


@pytest.mark.asyncio
async def test_t89_two_histamine_challenges_give_one_partner_not_two():
    data = SCRIPT.parents[1] / "docs/architecture/atc3"
    protocols = json.loads((data / "t89-protocols.json").read_bytes())
    drug = "levocetirizine dihydrochloride"
    entries = json.loads((data / "progress-114-t89b.json").read_bytes())["evidence"][
        drug.upper()
    ]
    assert entries["after"] == {
        "adenosine monophosphate": ["12589354"],
        "histamine": ["11167352", "11284803"],
    }
    h = PharmacyHarness()
    for q, other in [(drug, "histamine"), ("histamine", drug)]:
        result = await h.query(q, intent="interaction", context={"partner": other})
        page = result.data["provider_results"]["ddi-evidence"]
        (claim,) = page["claims"]
        assert claim["affected"] == "histamine" and claim["coadministered"] == drug
        by_id = {s["pmid"]: s for s in claim["studies"]}
        assert set(by_id) == {"11167352", "11284803"}
        assert any("試驗刺激" in w for w in result.warnings)
        for capture in protocols["sources"].values():
            assert any(
                str(s.uri) == capture["request"] and s.version == capture["sha256"]
                for s in result.sources
            )
        for code, row in protocols["trials"].items():
            s = by_id[row["pmid"]]
            condition = s["study_condition"]
            assert condition["source_sha256"] == row["abstract_sha256"]
            assert (
                code in condition["population"] and not condition["clinical_transfer"]
            )
            assert (
                s["measurements"]["reported_n"]
                == row["completed"]
                == row["enrolled"] - row["discontinued"]
            )
            assert s["direction"] == "decreased"
        assert by_id["11167352"]["measurements"]["wheal_max_inhibition_pct"] == 83.8
        assert by_id["11284803"]["measurements"]["active_threshold_mg_ml"] == 32
        assert "2.5 mg" in by_id["11284803"]["study_condition"]["limits"]
    for other in ("cetirizine", "dextrocetirizine", "montelukast"):
        assert not lookup(drug, partner=other)["claims"]


@pytest.mark.asyncio
async def test_t91_pair_review_keeps_endpoints_and_rejects_other_products():
    harness = PharmacyHarness()
    salt = "ivabradine hydrochloride"
    prior = load_graph("20270101-t89b")
    assert prior.formulation_lead(salt, "capsaicin")["status"] == "salt_unverified"
    label = json.loads(
        (
            SCRIPT.parents[1] / "docs/architecture/atc3/product-114-t91b.json"
        ).read_bytes()
    )["records"]["C01E-2"]["captures"][0]
    for partner in ("omeprazole", "lansoprazole", "capsaicin"):
        assert not prior.protocol_name(salt, partner)
        pain = partner == "capsaicin"
        for q, p in [(salt, partner), (partner, salt)]:
            result = await harness.query(
                q, intent="interaction", context={"partner": p}
            )
            page = result.data["provider_results"]["ddi-evidence"]
            assert page["name_match"]["section_sha256"] == label["section_sha256"]["1"]
            assert (
                not page["name_match"]["clinical_transfer"]
                and "formulation_lead" not in page
            )
            assert set(page["research"]) == {"36241872" if pain else "16988209"}
            (claim,) = page["claims"]
            assert len(claim["studies"]) == (2 if pain else 1)
            for study in claim["studies"]:
                condition = study["study_condition"]
                review = condition["formulation_review"]
                assert review["trial"] == ("UMIN000023022" if pain else "PKH-16257-009")
                assert review["partner"] == partner and not review["clinical_transfer"]
                assert "鹽型" in review["prior_limits"]
                assert condition["limits"] in result.warnings
                for source in review["sources"]:
                    assert (
                        sum(s.version == source["sha256"] for s in result.sources) == 1
                    )
            assert any("EMA" in s.title for s in result.sources) == pain
            assert any("PMDA" in s.title for s in result.sources) != pain
    for other in (
        "phenylephrine",
        "sodium nitroprusside",
        "carbamazepine",
        "phenytoin",
    ):
        assert "name_match" not in lookup(salt, partner=other)


def test_t91_review_rejects_source_drift_partial_or_repeated_endpoints():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.ddi_batch import apply_batch

    batch = EvidenceBatch.model_validate_json(
        read_batch("ddi_batches/20270102-t91b.json")
    )
    prior = load_graph("20270101-t89b").reports
    for key in ("locator", "source", "missing", "duplicate", "signal"):
        copy = batch.model_copy(deep=True)
        r = copy.protocol_reviews[-1]
        reports = deepcopy(prior)
        if key == "locator":
            r.endpoints[1].locator = "abstract"
        elif key == "source":
            r.source_sha256 = "0" * 64
        elif key == "missing":
            r.endpoints.pop()
        elif key == "duplicate":
            r.endpoints[1] = r.endpoints[0]
        else:
            reports["traces"]["capsaicin", "ivabradine"]["signals"].append({})
        with pytest.raises(ValueError, match="formulation"):
            apply_batch(reports, copy)


@pytest.mark.asyncio
async def test_t95_joint_tolerability_and_route_association_have_different_support():
    harness = PharmacyHarness()
    frozen = SCRIPT.parents[1] / "docs/architecture/atc3/progress-114-t95b.json"
    evidence = json.loads(frozen.read_bytes())["evidence"]
    assert evidence["TEICOPLANIN"]["after"] == {"netilmicin": ["2971498"]}
    for partner, pmid, limit in [
        ("netilmicin", "2971498", "未檢出耳毒性不能推定安全"),
        ("posaconazole", "43132324", "人體游離暴露未明"),
    ]:
        for q, p in [("teicoplanin", partner), (partner, "teicoplanin")]:
            result = await harness.query(
                q, intent="interaction", context={"partner": p}
            )
            page = result.data["provider_results"]["ddi-evidence"]
            assert set(page["research"]) == {pmid}
            assert any(limit in w for w in result.warnings)
            (claim,) = page["claims"]
            (study,) = claim["studies"]
            assert not study["study_condition"]["clinical_transfer"]
            if partner == "netilmicin":
                assert claim["joint_response"] and "affected" not in claim
                assert study["measurements"]["days"] == 7
            else:
                assert study["design"] == "observational"


@pytest.mark.asyncio
async def test_t97_cream_and_unverified_salts_remain_distinct():
    harness = PharmacyHarness()
    assert not load_graph("20270102-t95b").reviewed_name("butenafine hcl")
    for q, p in [("butenafine hcl", "urea"), ("urea", "butenafine hcl")]:
        reply = await harness.query(q, intent="interaction", context={"partner": p})
        page = reply.data["provider_results"]["ddi-evidence"]
        assert page["name_match"]["target"] == "butenafine hydrochloride"
        assert not page["name_match"]["clinical_transfer"]
        (claim,) = page["claims"]
        assert claim["affected"] == "butenafine hydrochloride"
        assert claim["studies"][0]["measurements"]["combined_approx_ng_mg"] == 70
        assert any("健康組" in w for w in reply.warnings)
    assert not lookup("butenafine", partner="urea")["claims"]
    for salt, other, pid in [
        ("guanethidine sulfate", "epinephrine", "352088"),
        ("vinorelbine tartrate", "cisplatin", "1336784"),
        ("lercanidipine hydrochloride", "fluvastatin", "19033449"),
        ("lercanidipine hydrochloride", "carvedilol", "31353479"),
        ("emedastine (as difumarate)", "ethanol", "11949773"),
        ("phenylpropanolamine hcl (=dl-norephedrine hcl)", "selegiline", "17554106"),
    ]:
        for q, p in [(salt, other), (other, salt)]:
            page = lookup(q, partner=p)
            lead = page["formulation_lead"]
            assert lead["pmid"] == pid and not lead["clinical_transfer"]
            assert not page["claims"] and not page["research"]
            study = lookup(lead["study_drug"], partner=other)
            assert set(study["research"]) == {pid}
            assert study["research"][pid]["abstract_sha256"] == lead["abstract_sha256"]


@pytest.mark.asyncio
async def test_t99_same_dose_controls_use_original_complete_period_population():
    h = PharmacyHarness()
    original = "17581601"
    salt = "lercanidipine hydrochloride"
    name = "lercanidipine"
    partner = "enalapril"
    for q, p in [(name, partner), (partner, name)]:
        result = await h.query(q, intent="interaction", context={"partner": p})
        page = result.data["provider_results"]["ddi-evidence"]
        assert set(page["research"]) == {original, "26630216", "24906174", "16331117"}
        (claim,) = page["claims"]
        assert claim["joint_response"] and "affected" not in claim
        study = next(x for x in claim["studies"] if x["pmid"] == original)
        assert study["matched_monotherapy_mg"] == {name: 10, partner: 20}
        m = study["measurements"]
        assert (m["randomized_n"], m["complete_abpm_n"]) == (75, 62)
        assert [
            m[key + "_sbp_mmhg"] for key in ["placebo", name, partner, "combined"]
        ] == [144, 137, 133, 127]
        assert not study["study_condition"]["clinical_transfer"]
        assert any("66 人" in w for w in result.warnings)
        assert any("2009-015988-13" in w for w in result.warnings)
    for drug, pid in [
        (partner, original),
        ("fluvastatin", "19033449"),
        ("carvedilol", "31353479"),
    ]:
        lead = lookup(salt, partner=drug)
        assert lead["formulation_lead"]["pmid"] == pid and not lead["claims"]
    raw = json.loads(read_batch("ddi_batches/20270102-t99b.json"))
    raw["decisions"][0]["findings"][0]["matched_monotherapy_mg"][name] = 20
    with pytest.raises(ValueError, match="matched monotherapy"):
        EvidenceBatch.model_validate(raw)


@pytest.mark.asyncio
async def test_u02_distinguish_titrated_requirement_from_flow_and_tracer_from_product():
    h = PharmacyHarness()
    for name, baseline, after in [
        ("terlipressin", 0.57, 0.16),
        ("arginine vasopressin", 0.40, 0.23),
    ]:
        result = await h.query(
            "norepinephrine", intent="interaction", context={"partner": name}
        )
        page = result.data["provider_results"]["ddi-evidence"]
        (claim,) = page["claims"]
        assert claim["affected"] == "norepinephrine" and claim["coadministered"] == name
        study, flow = claim["studies"]
        assert page["uncertainty"] == "unresolved"
        assert any("NCT00995839" in w and "安慰劑" in w for w in result.warnings)
        assert flow["relation"] == "different_endpoint"
        assert flow["pmid"] == study["pmid"] == "21929764"
        assert not flow["study_condition"]["clinical_transfer"]
        m = study["measurements"]
        assert (m["baseline_median_mcg_kg_min"], m["at_6h_median_mcg_kg_min"]) == (
            baseline,
            after,
        )
        assert any("微循環" in w for w in result.warnings)
    for tracer, original, supporting in [
        ("iodine-123", "16317054", "11232037"),
        ("fludeoxyglucose f 18", "14715833", "11976802"),
    ]:
        name = "recombinant human thyrotropin"
        for q, p in [(name, tracer), (tracer, name)]:
            page = lookup(q, partner=p)
            assert set(page["research"]) == {original, supporting}
            (claim,) = page["claims"]
            assert claim["affected"] == tracer
            assert all(
                not s["study_condition"]["clinical_transfer"] for s in claim["studies"]
            )
        result = await h.query(
            "thyrotropin alfa", intent="interaction", context={"partner": tracer}
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert not page["claims"]
        lead = page["formulation_lead"]
        assert lead["status"] == "product_unverified" and lead["pmid"] == original
        assert any("未核實指定製劑" in w for w in result.warnings)
    for salt in ("terlipressin acetate", "terlipressin-acetate (=glypressin)"):
        page = lookup(salt, partner="norepinephrine")
        assert (
            not page["claims"]
            and page["formulation_lead"]["status"] == "salt_unverified"
            and page["formulation_lead"]["source_disputed"]
        )


@pytest.mark.asyncio
async def test_u06_hormone_comparisons_separate_formulations_routes_and_study_arms():
    h = PharmacyHarness()
    for partner, pid in [
        ("testosterone", "21239519"),
        ("testosterone enanthate", "15827107"),
        ("oxandrolone", "7350294"),
    ]:
        name = "growth hormone"
        for q, p in [(partner, name), (name, partner)]:
            response = await h.query(q, intent="interaction", context={"partner": p})
            page = response.data["provider_results"]["ddi-evidence"]
            assert set(page["research"]) == {pid}
            (claim,) = page["claims"]
            assert claim["joint_response"] and "affected" not in claim
            (study,) = claim["studies"]
            assert set(study["component_controls"]["monotherapy"]) == {name, partner}
            assert not study["study_condition"]["clinical_transfer"]
            if pid == "21239519":
                assert any("肌注 cypionate" in w for w in response.warnings)
            if pid == "15827107":
                assert study["measurements"]["versus_gh_p"] == 0.07
                assert "不同研究" in study["study_condition"]["limits"]
        unresolved = lookup("somatropin", partner=partner)
        assert not unresolved["claims"]
        assert unresolved["formulation_lead"]["pmid"] == pid
        assert unresolved["formulation_lead"]["status"] == "product_unverified"
    result = lookup("methionyl human growth hormone", partner="oxandrolone")
    assert set(result["research"]) == {"3537249"}
    m = result["claims"][0]["studies"][0]["measurements"]
    assert (m["randomized_n"], m["at_least_one_year_n"]) == (70, 67)
    assert (
        m["untreated_cm_year"],
        m["met_gh_cm_year"],
        m["ox_cm_year"],
        m["joint_cm_year"],
    ) == (3.8, 6.6, 7.9, 9.8)


@pytest.mark.asyncio
async def test_u08_hormone_steroid_pairs_distinguish_calculated_free_and_total_cortisol():
    h = PharmacyHarness()
    for partner, pid in [
        ("hydrocortisone", "8796136"),
        ("cortisone acetate", "14616886"),
        ("prednisolone", "9440482"),
    ]:
        for q, p in [(partner, "growth hormone"), ("growth hormone", partner)]:
            response = await h.query(q, intent="interaction", context={"partner": p})
            page = response.data["provider_results"]["ddi-evidence"]
            assert set(page["research"]) == {pid}
            (claim,) = page["claims"]
            (study,) = claim["studies"]
            scope = study["study_condition"]
            assert not scope["clinical_transfer"]
            assert any("GH 製劑未核" in w for w in response.warnings)
            values = study["measurements"]
            if partner == "hydrocortisone":
                assert scope["measured_entity"] == "parent"
                assert values["on_peak_nmol_l"] < values["off_peak_nmol_l"]
                assert (
                    values["on_calculated_free_nmol_l"],
                    values["off_calculated_free_nmol_l"],
                ) == (2.87, 2.90)
                assert "未見顯著差異" in study["observation"]
            elif partner == "cortisone acetate":
                assert (
                    scope["measured_entity"] == "metabolite"
                    and scope["metabolite"] == "cortisol"
                )
                assert (
                    values["n"],
                    values["mean_cortisol_change_pct"],
                    values["other_arm_hydrocortisone_change_pct"],
                ) == (10, -18.7, -10.9)
            else:
                assert claim["joint_response"] and "affected" not in claim
                assert "P +/- .05" in scope["limits"]
                assert values["joint_ree_kcal_24h"] == 2068
        lead = lookup("somatropin", partner=partner)
        assert (
            not lead["claims"]
            and lead["formulation_lead"]["status"] == "product_unverified"
        )
        assert lead["formulation_lead"]["pmid"] == pid


@pytest.mark.asyncio
async def test_u13_acipimox_queries_retain_registered_outcome_priority_and_gh_uncertainty():
    source = json.loads(
        (SCRIPT.parents[1] / "docs/architecture/atc3/u13-report.json").read_text()
    )["records"]["32945898"]
    h = PharmacyHarness()
    for q, p in [("growth hormone", "acipimox"), ("acipimox", "growth hormone")]:
        response = await h.query(q, intent="interaction", context={"partner": p})
        page = response.data["provider_results"]["ddi-evidence"]
        assert page["uncertainty"] == "unresolved"
        assert (
            page["research"]["32945898"]["abstract_sha256"] == source["abstract_sha256"]
        )
        assert any(
            "NCT02782208" in w and "次要" in w and "GIR AUC" in w
            for w in response.warnings
        )
        assert any(
            str(s.uri) == source["url"] and s.version == source["registry_sha256"]
            for s in response.sources
        )
    response = await h.query(
        "growth hormone", intent="interaction", context={"partner": "prednisolone"}
    )
    assert not any("NCT02782208" in w for w in response.warnings)
    candidate = lookup("somatropin", partner="acipimox")
    assert not candidate["claims"] and not candidate["research"]
    assert candidate["formulation_lead"]["source_disputed"]
    assert candidate["formulation_lead"]["status"] == "product_unverified"


def test_mechanistic_followup_does_not_upgrade_add_on_or_hide_controlled_evidence():
    from pharmacy_mcp.domain.models.ddi import add_on_only

    base = {"design": "randomized_add_on"}
    secondary = {"design": "human_mechanistic", "relation": "different_endpoint"}
    assert add_on_only({"studies": [base, secondary]})
    for other in [
        {"design": "human_pk"},
        {**secondary, "relation": "primary_source"},
        {**secondary, "component_controls": {"combination": "reported"}},
    ]:
        assert not add_on_only({"studies": [base, other]})
    assert not add_on_only({"studies": [secondary]})
    assert not add_on_only({})


@pytest.mark.asyncio
async def test_u14_neomycin_comparators_and_unconfirmed_sulfate_do_not_merge():
    h = PharmacyHarness()
    for partner, pid in [("niacin", "6388897"), ("cholestyramine", "387820")]:
        for q, p in [("neomycin", partner), (partner, "neomycin")]:
            reply = await h.query(q, intent="interaction", context={"partner": p})
            page = reply.data["provider_results"]["ddi-evidence"]
            (claim,) = page["claims"]
            findings = {s["pmid"]: s for s in claim["studies"]}
            assert any("重疊" in w for w in reply.warnings)
            if partner == "niacin":
                assert page["resolution"] == "add_on_only" and "affected" not in claim
                assert set(findings) == {"6388897", "2935163"}
                values = findings["6388897"]["measurements"]
                assert (
                    values["enrolled_n"],
                    values["unable_to_continue_niacin_n"],
                    values["combined_n"],
                ) == (25, 11, 14)
                assert (
                    values["vs_neomycin_ldl_pct"] == -25
                    and values["vs_diet_ldl_pct"] == -45
                )
                assert findings["2935163"]["measurements"]["combined_lpa_pct"] == -45
            else:
                assert set(findings) == {"387820", "7134802", "3887883"}
                assert any(
                    "2583" in w and "2602" in w and "差 19 mg/日" in w
                    for w in reply.warnings
                )
                assert findings["387820"]["measurements"] == {
                    "single_drop_pct": 25,
                    "overall_drop_pct": 38,
                }
                assert (
                    findings["3887883"]["measurements"]["additional_total_mg_dl"] == -20
                )
                assert any("HDL" in w and "LDL" in w for w in reply.warnings)
        lead = lookup("neomycin (sulfate)", partner=partner)
        assert not lead["claims"] and not lead["research"]
        assert (
            lead["formulation_lead"]["pmid"] == pid
            and lead["formulation_lead"]["status"] == "salt_unverified"
        )
    reply = await h.query(
        "somatropin", intent="interaction", context={"partner": "acipimox"}
    )
    assert any("終點或條件" in w for w in reply.warnings)
    assert not any("分組人數" in w for w in reply.warnings)


def test_u14_replay_abstract_limitations_and_no_full_text_credit():
    d = SCRIPT.parents[1] / "docs/architecture/atc3"
    notes = json.loads((d / "u14-access.json").read_text())
    path = d / "u13-preflight.json"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == notes["preflight_sha256"]
    assert not notes["credit"] and not notes["clinical_transfer"]
    gate = json.loads(path.read_text())["records"]
    captures = {}
    for pid, row in notes["records"].items():
        assert row["pages"] == gate[pid]["current"] and not gate[pid]["holds"]
        assert row["abstract_sha256"] == gate[pid]["abstract_sha256"]
        if "capture" in row:
            captures[pid] = [row["capture"]]
    assert len(captures) == 7 and all(
        v[0]["state"] != "preview" for v in captures.values()
    )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        root = Path(folder) / "review"
        replay = runpy.run_path(str(SCRIPT.with_name("atc3_methods.py")))[
            "cached_responses"
        ]
        assert replay(root, [v[0]["file"] for v in captures.values()]) == captures
        data = (root / "u13-PMC2846959.xml").read_bytes()
        assert (
            hashlib.sha256(data).hexdigest()
            == notes["records"]["19567515"]["xml_sha256"]
        )
        assert b"<body" not in data


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("left", "right", "pid", "basis", "warning"),
    [
        ("stanozolol", "cyclosporine", "23624757", "population_pk_covariate", "共變項"),
        ("chlorambucil", "cladribine", "8120555", "historical_pk_control", "歷史對照"),
    ],
)
async def test_indirect_pk_keeps_comparator_limits_and_never_adds_a_partner(
    left, right, pid, basis, warning
):
    harness = PharmacyHarness()
    for q, p in ((left, right), (right, left)):
        reply = await harness.query(q, intent="interaction", context={"partner": p})
        assert any(warning in w for w in reply.warnings)
        (claim,) = reply.data["provider_results"]["ddi-evidence"]["claims"]
        assert claim["joint_response"] and "affected" not in claim
        studies = {s["pmid"]: s for s in claim["studies"]}
        study = studies[pid]
        assert study["design"] == "observational" and study["comparison_basis"] == basis
        assert study["study_condition"]["index_drug"] == right
        assert not study["study_condition"]["clinical_transfer"]
        assert not study.get("ratio_intervals")
        if pid == "23624757":
            assert study["measurements"]["overall_cl_f_l_h_kg"] == 0.45
            assert studies["38074827"]["relation"] == "association"
        else:
            assert claim["signals"]
            assert studies["8946937"]["measurements"]["synergistic_n"] == 10
            assert all(
                studies[k]["relation"] == "supporting_mechanism"
                for k in ("8946937", "9793266", "10194131")
            )
        selected, held = runpy.run_path(str(SCRIPT.with_name("atc3_progress.py")))[
            "pairs"
        ]([claim])
        assert not selected and bool(held) == (pid == "8120555")
    for mutation in ("design", "comparison_basis", "index_drug"):
        packet = json.loads(read_batch("ddi_batches/20270102-u15a.json"))
        finding = next(
            f for d in packet["decisions"] for f in d["findings"] if f["pmid"] == pid
        )
        if mutation == "design":
            finding["design"] = "human_pk"
        elif mutation == "index_drug":
            next(c for c in packet["conditions"] if c["pmid"] == pid)["index_drug"] = (
                left
            )
        else:
            finding.pop("comparison_basis")
        with pytest.raises(ValueError):
            EvidenceBatch.model_validate(packet)


@pytest.mark.asyncio
async def test_u17_trazodone_pk_salt_and_study_denominators_are_not_interchangeable():
    harness = PharmacyHarness()
    for q, p in (("trazodone", "gabapentin"), ("gabapentin", "trazodone")):
        answer = await harness.query(q, intent="interaction", context={"partner": p})
        page = answer.data["provider_results"]["ddi-evidence"]
        (claim,) = page["claims"]
        assert claim["signals"] and any(
            "236" in w and "240" in w and "2018-000133-12" in w for w in answer.warnings
        )
        papers = {s["pmid"]: s for s in claim["studies"]}
        assert papers["33040841"]["measurements"]["completed_n"] == 29
        assert papers["38914876"]["measurements"]["week8_low_p"] == 0.1539
        a, b = (q, p) if q == "trazodone" else (p, q)
        salt = a + " hydrochloride"
        left, right = (salt, b) if a == q else (b, salt)
        addon = await harness.query(
            left, intent="interaction", context={"partner": right}
        )
        result = addon.data["provider_results"]["ddi-evidence"]
        assert result["resolution"] == "add_on_only"
        assert set(result["research"]) == {"32936427"}
        assert any(
            "141" in w and "142" in w and "2016-002772-27" in w for w in addon.warnings
        )
    for drug, direction in (
        ("trazodone", "increased"),
        ("zolpidem", "no_significant_change"),
    ):
        for q, p in ((drug, "clarithromycin"), ("clarithromycin", drug)):
            (claim,) = lookup(q, partner=p)["claims"]
            (study,) = claim["studies"]
            assert study["pmid"] == "19242403" and study["direction"] == direction
            assert study["measurements"]["n"] == 10
    lead = lookup("trazodone hydrochloride", partner="clarithromycin")
    assert not lead["claims"] and lead["formulation_lead"]["pmid"] == "19242403"


def test_u17_registry_reports_retain_actual_enrolment_and_article_analysis_sets():
    from xml.etree import ElementTree

    data = SCRIPT.parents[1] / "docs/architecture/atc3"
    notes = json.loads((data / "u17-sources.json").read_bytes())
    gate = data / "u17-preflight.json"
    assert notes["preflight_sha256"] == hashlib.sha256(gate.read_bytes()).hexdigest()
    records = json.loads(gate.read_bytes())["records"]
    assert not notes["credit"] and not notes["clinical_transfer"]
    for pid, info in notes["records"].items():
        assert info["abstract_sha256"] == records[pid]["abstract_sha256"]
        assert info["trial"]["registered"]["count"] == sum(info["safety"])
        assert info["trial"]["references"][pid] == ["DERIVED"]
        assert (
            info["discrepancy"]
            == (pid == "38914876")
            == (info["abstract_analysis_n"] != sum(info["analysis"]))
        )
    assert all(records[pid]["action"] == "quarantine" for pid in notes["linked"])
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        review = Path(folder) / "review"
        module = runpy.run_path(str(SCRIPT.with_name("atc3_registry_reports.py")))
        for f in [
            *notes["queries"].values(),
            *notes["records"].values(),
            *notes["linked"].values(),
        ]:
            assert module["sha"](review / f["file"]) == f["sha256"]
        trials = json.loads(
            (review / notes["queries"]["gabapentin"]["file"]).read_bytes()
        )
        for pid, info in notes["records"].items():
            (trial,) = [
                s
                for s in trials["studies"]
                if s["protocolSection"]["identificationModule"]["nctId"] == info["nct"]
            ]
            assert module["inspect_trial"](trial, info["nct"], [pid]) == info["trial"]
            if pid == "32936427":
                active = trial["protocolSection"]["armsInterventionsModule"][
                    "interventions"
                ][:2]
                assert all(
                    "trazodone hydrochloride 6%" in a["description"] for a in active
                )
            xml = ElementTree.parse(review / info["file"])
            para = xml.findall(".//body//p")[info["body_paragraph_zero_based"]]
            assert str(sum(info["analysis"])) in "".join(para.itertext())


@pytest.mark.asyncio
async def test_inverted_stereochemical_name_is_specific_to_d_penicillamine():
    h = PharmacyHarness()
    for partner, pid in (
        ("zinc", "795022"),
        ("hydroxychloroquine", "6367750"),
        ("probenecid", "6481720"),
    ):
        for q, p in (("PENICILLAMINE D-", partner), (partner, "PENICILLAMINE D-")):
            answer = await h.query(q, intent="interaction", context={"partner": p})
            page = answer.data["provider_results"]["ddi-evidence"]
            link = page["name_match"]
            assert (
                link["target"] == "d-penicillamine"
                and link["clinical_transfer"] is False
            )
            assert answer.status == "partial" and any(
                "X000210100" in w for w in answer.warnings
            )
            assert any(s.version == link["source_sha256"] for s in answer.sources)
            assert set(page["research"]) == {pid}
            (claim,) = page["claims"]
            if pid != "6481720":
                assert claim["joint_response"] and "affected" not in claim
                (finding,) = claim["studies"]
                assert set(finding["component_controls"]["monotherapy"]) == {
                    partner,
                    "d-penicillamine",
                }
                assert finding["direction"] == "reported"
    for form in [
        "penicillamine",
        "penicillamine l-",
        "l-penicillamine",
        "dl-penicillamine",
        "penicillamine d",
        "trolovol",
    ]:
        page = lookup(form, partner="zinc")
        assert "795022" not in page["research"] and not page.get("name_match")
    assert not lookup("penicillamine d-", partner="hydroxychloroquine sulfate")[
        "claims"
    ]
    assert not lookup("penicillamine d-", partner="zinc sulfate")["claims"]
    assert load_graph("20270102-u17b").reviewed_name("penicillamine d-") is None


@pytest.mark.asyncio
async def test_neighbor_trials_keep_measurement_direction_and_secondary_population():
    harness = PharmacyHarness()
    for a, b, pid, metric, value in (
        ("cilostazol", "metoclopramide", "31702486", "auc_inf_increase_percent", 27),
        ("butorphanol", "metoclopramide", "9505990", "nasal_butorphanol_mg", 1),
        ("ritonavir", "cetirizine", "15889300", "auc_increase_percent", 42),
        ("rituximab", "chlorambucil", "37801707", "analysis_n", 401),
    ):
        for q, p in [(a, b), (b, a)]:
            result = await harness.query(
                q, intent="interaction", context={"partner": p}
            )
            page = result.data["provider_results"]["ddi-evidence"]
            (claim,) = page["claims"]
            papers = {s["pmid"]: s for s in claim["studies"]}
            study = papers[pid]
            assert study["measurements"][metric] == value
            assert study["study_condition"]["index_drug"] == b
            if pid == "37801707":
                assert set(papers) == {"23295789", "28355112", "37801707", "24401022"}
                assert study["relation"] == "different_endpoint"
                assert "28355112" in study["study_condition"]["limits"]
    for left, right in [
        ("levocetirizine dihydrochloride", "ritonavir"),
        ("dantrolene", "cilostazol"),
    ]:
        result = await harness.query(
            left, intent="interaction", context={"partner": right}
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert not page.get("claims")


@pytest.mark.asyncio
async def test_historical_name_preserves_cancellation_tracer_and_disputed_arm():
    harness = PharmacyHarness()
    for spelling in ("riboflavin (=vit b2)", "RIBOFLAVIN (VIT B2)"):
        for q, p in [(spelling, "folic acid"), ("folic acid", spelling)]:
            result = await harness.query(
                q, intent="interaction", context={"partner": p}
            )
            page = result.data["provider_results"]["ddi-evidence"]
            assert result.status == "partial" and "16391577" in page["research"]
            link = page["name_match"]
            assert not link["clinical_transfer"] and link["cancelled"] == ["已註銷"]
            assert {link["pdf_sha256"], link["source_sha256"]} <= {
                s.version for s in result.sources
            }
            assert any("已註銷" in w for w in result.warnings)
    for partner, pid, key in [
        ("iron-58", "1590670", "示蹤物"),
        ("retinyl palmitate", "12495257", "FR"),
    ]:
        result = await harness.query(
            "riboflavin (=vit b2)", intent="interaction", context={"partner": partner}
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert pid in page["research"] and any(key in w for w in result.warnings)
        if pid == "12495257":
            assert page["uncertainty"] == "unresolved"
    term = "riboflavin (=vit b2)"
    partner = "triethanolamine myristate"
    for prior in ("20270101-t55b", "20270102-u21b"):
        graph = load_graph(prior)
        assert graph.reviewed_name(term) is None
        assert (
            "9098843"
            not in graph.lookup(term, DDIFilters(partner=partner), 10)["research"]
        )
    current = lookup(term, partner=partner)
    assert "9098843" in current["research"]
    assert current["name_match"]["clinical_transfer"] is False
    current["name_match"]["cancelled"].clear()
    assert lookup(term, partner=partner)["name_match"]["cancelled"] == ["已註銷"]
    for other in ("riboflavin sodium phosphate", "vit b2", "riboflavin (=vit b6)"):
        assert load_graph().reviewed_name(other) is None


@pytest.mark.asyncio
async def test_u24_challenge_partners_and_conflicts_are_direction_independent():
    data = SCRIPT.parents[1] / "docs/architecture/atc3"
    drug = "botulinum toxin type a"
    entry = json.loads((data / "progress-114-u24b.json").read_bytes())["evidence"][
        drug.upper()
    ]
    assert entry["after"] == {"acetylcholine": ["19538183"], "histamine": ["19624547"]}
    assert set(entry["held"]["capsaicin"]) == {
        "14557564",
        "16677761",
        "17194546",
        "17481662",
        "19004549",
        "24851237",
        "28440002",
    }
    gate = json.loads((data / "u24-preflight.json").read_bytes())["records"]
    h = PharmacyHarness()
    for partner, ids in (entry["after"] | entry["held"]).items():
        for q, other in [(drug, partner), (partner, drug)]:
            result = await h.query(q, intent="interaction", context={"partner": other})
            page = result.data["provider_results"]["ddi-evidence"]
            (claim,) = page["claims"]
            assert (claim["coadministered"], claim["affected"]) == (drug, partner)
            assert any("試驗刺激" in w for w in result.warnings)
            studies = {s["pmid"]: s for s in claim["studies"]}
            assert sorted(studies) == sorted(ids)
            for pid, study in studies.items():
                condition = study["study_condition"]
                assert condition["clinical_transfer"] is False
                assert condition["source_sha256"] == gate[pid]["abstract_sha256"]
            if partner == "capsaicin":
                assert page["uncertainty"] == "unresolved"
                assert any("熱痛閾值" in w for w in result.warnings)
                assert claim["signals"][0]["kind"] == "discordant_results"
                assert studies["16677761"]["direction"] == "decreased"
                assert studies["28440002"]["direction"] == "no_significant_change"


@pytest.mark.asyncio
async def test_u26_bone_formation_is_not_a_resolution_of_ctx_or_hip_uncertainty():
    root = SCRIPT.parents[1]
    batch = json.loads(read_batch("ddi_batches/20270102-u26b.json"))
    entry = json.loads(
        (root / "docs/architecture/atc3/progress-114-u26b.json").read_bytes()
    )["evidence"]["DENOSUMAB"]
    expected = {"25933031", "27250971", "23683600", "28690911", "41128757", "42823542"}
    assert set(entry["held"]["teriparatide"]) == expected
    assert "teriparatide" not in entry["after"]
    harness = PharmacyHarness()
    for name, partner in [("denosumab", "teriparatide"), ("teriparatide", "denosumab")]:
        result = await harness.query(
            name, intent="interaction", context={"partner": partner}
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert page["uncertainty"] == "unresolved" and result.status == "partial"
        assert all(any(k in w for w in result.warnings) for k in ("骨內膜", "全髖"))
        studies = {s["pmid"]: s for claim in page["claims"] for s in claim["studies"]}
        assert set(studies) == expected | {"26144908", "26964731"}
        signals = [s for claim in page["claims"] for s in claim["signals"]]
        assert any("41128757" in s["contexts"] for s in signals)
        assert any("28690911" in s["contexts"] for s in signals)
        assert any(s["kind"] == "context_difference" for s in signals)
        trial = studies["41128757"]
        m = trial["measurements"]
        assert (
            m["randomized_n"] == 34
            and m["biopsy_attempts"] == 27
            and m["evaluable_biopsies"] == 26
        )
        assert (
            m["endocortical_lower"] < 0 < m["endocortical_upper"]
            and m["endocortical_p_below"] == 0.001
        )
        assert m["between_group_p"] == 0.106
        cohort = studies["42823542"]
        assert (
            cohort["design"] == "observational"
            and cohort["measurements"]["hip_later_pct"] == -5.1
        )
        assert cohort["measurements"]["hip_early_lower"] < 0
        for s, key in [(trial, "xml_sha256"), (cohort, "abstract_sha256")]:
            condition = s["study_condition"]
            assert condition["source_sha256"] == batch["papers"][s["pmid"]][key]
            assert condition["clinical_transfer"] is False
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            runpy.run_path(str(SCRIPT))["xml_hash"](
                Path(base) / "PMC13202730.xml", "41128757", trial["locator"]
            )
            == batch["papers"]["41128757"]["xml_sha256"]
        )


@pytest.mark.asyncio
async def test_u28_limited_comparisons_have_no_assigned_causal_direction():
    h = PharmacyHarness()
    doc = json.loads(read_batch("ddi_batches/20270102-u28b.json"))
    expected = {
        "17905018": "醫師裁量",
        "30768493": "105%",
        "40672632": "觀察性加藥",
        "1981126": "時間效應",
        "9453690": "34 人",
    }
    assert set(doc["papers"]) == expected.keys()
    for row in doc["decisions"]:
        pid = row["findings"][0]["pmid"]
        left, right = row["pair"]
        for name, partner in [(left, right), (right, left)]:
            result = await h.query(
                name, intent="interaction", context={"partner": partner}
            )
            page = result.data["provider_results"]["ddi-evidence"]
            (claim,) = page["claims"]
            assert claim["joint_response"] and "affected" not in claim
            assert any(expected[pid] in w for w in result.warnings)
            (study,) = claim["studies"]
            assert study["pmid"] == pid and study["direction"] == "reported"
            assert not study["study_condition"]["clinical_transfer"]
            if pid == "30768493":
                m = study["measurements"]
                assert (
                    sum(m[f"untreated_{k}_pct"] for k in ("good", "moderate", "poor"))
                    == 105
                )
                assert page["uncertainty"] == "unresolved"


def test_u28_neither_discretionary_rescue_nor_combination_vs_none_is_direct():
    doc = json.loads(read_batch("ddi_batches/20270102-u28b.json"))
    pairs = runpy.run_path(str(SCRIPT.with_name("atc3_progress.py")))["pairs"]
    for row in doc["decisions"]:
        finding = row["findings"][0]
        if finding.get("comparison_basis"):
            test = json.loads(json.dumps(doc))
            target = next(d for d in test["decisions"] if d["pair"] == row["pair"])
            del target["findings"][0]["comparison_basis"]
            with pytest.raises(ValueError):
                EvidenceBatch.model_validate(test)
        credited, _ = pairs([{"pair": row["pair"], "studies": [finding]}])
        assert not credited
    target = next(d for d in doc["decisions"] if d["findings"][0]["pmid"] == "30768493")
    del target["signal"]
    del target["follow_up"]
    with pytest.raises(ValueError, match="source discrepancy"):
        EvidenceBatch.model_validate(doc)


def test_u28_retrieval_notices_are_not_full_text():
    d = SCRIPT.parents[1] / "docs/architecture/atc3"
    report = json.loads((d / "u28-access.json").read_bytes())
    assert len(report["fulltext"]) == 12 and not report["credit"]
    assert report["pmc"]["body_paragraphs"] == 0
    assert set(report["warnings"]) == {
        "u28-urinary",
        "u28-bladder",
        "u28-emesis",
        "u28-motility",
    }
    assert all(v["same_pmids"] for v in report["warnings"].values())
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        root = Path(folder)
        for pid, meta in report["fulltext"].items():
            raw = (root / "review" / f"u28-full-{pid}.json").read_bytes()
            assert hashlib.sha256(raw).hexdigest() == meta["sha256"]
            data = json.loads(raw)
            assert data["identifiers"]["pmid"] == pid
            assert data["content"] in (None, "", "Not available for public API users.")
            assert meta["state"] == ("notice" if data["content"] else "unavailable")
        for name, record in report["warnings"].items():
            old, new = [
                (root / "hits" / (key + ".json")).read_bytes()
                for key in (name, record["retry"])
            ]
            assert hashlib.sha256(old).hexdigest() == record["sha256"]
            assert hashlib.sha256(new).hexdigest() == record["retry_sha256"]
            assert sorted(i["pmid"] for i in json.loads(old)["items"]) == sorted(
                i["pmid"] for i in json.loads(new)["items"]
            )


def test_u28_added_leads_partition_by_pmid_and_remain_uncredited():
    d = SCRIPT.parents[1] / "docs/architecture/atc3"
    report = json.loads((d / "u28-leads.json").read_bytes())
    assert not report["credit"] and not report["clinical_transfer"]
    assert all(
        hashlib.sha256((d / k).read_bytes()).hexdigest() == sha
        for k, sha in report["inputs"].items()
    )
    changes = json.loads((d / "reading-changes-u28b.json").read_bytes())["changes"]
    gate = json.loads((d / "u28-preflight.json").read_bytes())["records"]
    observed = []
    for pid, row in report["records"].items():
        assert gate[pid]["abstract_sha256"] == row["abstract_sha256"]
        assert row["status"] in {"model", "assay", "nonclinical"}
        observed.extend((pid, *arm) for arm in row["arms"])
    assert len(observed) == 8 and len(report["records"]) == 5
    assert sorted(observed) == sorted(
        (v["pmid"], v["name"], v["partner"]) for v in changes if v["after"]
    )


@pytest.mark.asyncio
async def test_u30_imatinib_conflicting_units_are_not_a_comparative_effect():
    h = PharmacyHarness()
    for name, partner in (
        ("imatinib mesylate", "chlorambucil"),
        ("chlorambucil", "imatinib mesylate"),
    ):
        result = await h.query(name, intent="interaction", context={"partner": partner})
        page = result.data["provider_results"]["ddi-evidence"]
        assert page["uncertainty"] == "unresolved"
        (claim,) = page["claims"]
        assert claim["joint_response"] and "affected" not in claim
        (study,) = claim["studies"]
        assert (
            study["design"] == "single_arm_trial" and study["direction"] == "reported"
        )
        assert study["measurements"]["participants"] == 11
        assert not study["study_condition"]["clinical_transfer"]
        assert any("mg/m²" in w and "mg/m³" in w for w in result.warnings)
        assert any("單臂合用" in w for w in result.warnings)


def test_u30_uncontrolled_combination_cannot_become_direct():
    raw = read_batch("ddi_batches/20270102-u30b.json")
    pairs = runpy.run_path(str(SCRIPT.with_name("atc3_progress.py")))["pairs"]
    row = json.loads(raw)["decisions"][0]
    credited, _ = pairs([{"pair": row["pair"], "studies": row["findings"]}])
    assert not credited
    for change in (
        {"design": "human_pd"},
        {"comparison_basis": None},
        {"design": "human_pd", "comparison_basis": None},
        {"direction": "increased"},
    ):
        doc = json.loads(raw)
        doc["decisions"][0]["findings"][0].update(change)
        with pytest.raises(ValueError):
            EvidenceBatch.model_validate(doc)
    doc = json.loads(raw)
    del doc["decisions"][0]["signal"]
    del doc["decisions"][0]["follow_up"]
    with pytest.raises(ValueError, match="source discrepancy"):
        EvidenceBatch.model_validate(doc)


def test_u30_registration_is_a_candidate_not_a_published_result():
    d = SCRIPT.parents[1] / "docs/architecture/atc3"
    r = json.loads((d / "u30-registry.json").read_bytes())
    assert not r["matched"] and not r["credit"] and not r["clinical_transfer"]
    assert r["trial"]["registered"]["count"] == 13 and r["abstract_n"] == 11
    assert r["trial"]["references"] == {"21120481": [], "14712290": ["BACKGROUND"]}
    assert r["trial"]["flow"]["state"] == "no_posted_results"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        reg = runpy.run_path(str(SCRIPT.with_name("atc3_registry_reports.py")))
        src = c / "review" / r["file"]
        assert reg["sha"](src) == r["sha256"]
        data = reg["read"](src)
        trials = {
            t["protocolSection"]["identificationModule"]["nctId"]: t
            for t in data["studies"]
        }
        assert sorted(trials) == r["returned"] and len(trials) == data["totalCount"]
        trial = trials[r["candidate"]]
        assert (
            reg["inspect_trial"](trial, r["candidate"], list(r["abstract_sha256"]))
            == r["trial"]
        )
        section = trial["protocolSection"]
        assert section["designModule"]["designInfo"]["interventionModel"] == r["model"]
        assert section["statusModule"]["whyStopped"] == r["stopped"]
        assert (
            r["registry_unit"]
            in section["armsInterventionsModule"]["interventions"][0]["description"]
        )
        notice = c / "review" / r["fulltext"]["file"]
        assert reg["sha"](notice) == r["fulltext"]["sha256"]
        assert reg["read"](notice)["content"] == "Not available for public API users."
        hits = reg["read"](c / "hits/u30-title.json")["items"]
        for pid, digest in r["abstract_sha256"].items():
            abstract = next(i["abstract"] for i in hits if i["pmid"] == pid)
            assert hashlib.sha256(abstract.encode()).hexdigest() == digest
            if pid == "21120481":
                assert r["candidate"] not in abstract and all(
                    u in abstract for u in r["published_units"]
                )
        page = runpy.run_path(str(SCRIPT.with_name("atc3_short_page.py")))
        assert page["report"](d / "u30-incomplete.json", c, "u30") == reg["read"](
            d / "u30-short.json"
        )


def test_u30_priority_studies_and_discrepancies_stay_separate():
    d = SCRIPT.parents[1] / "docs/architecture/atc3"
    progress = json.loads((d / "progress-114-u30b.json").read_bytes())
    prior = json.loads((d / "progress-114-u28b.json").read_bytes())
    assert progress["counts"]["seats"]["n"] == 459
    assert progress["counts"] == prior["counts"]
    evidence = progress["evidence"]
    for name, expected in {
        "IMATINIB MESYLATE": {
            "acetaminophen": ["21219400"],
            "ketoconazole": ["15138710"],
            "rifampin": ["14605865"],
        },
        "TAMSULOSIN HCL": {
            "finasteride": ["25465944"],
            "mirabegron": ["24755125"],
            "paroxetine": ["21496064"],
        },
        "OXYTOCIN": {
            "calcium chloride": ["25935422"],
            "dexmedetomidine": ["35524415"],
            "ergometrine maleate": ["18333937"],
            "phenylephrine": ["19741494"],
        },
    }.items():
        assert evidence[name]["after"] == expected
        assert expected.keys().isdisjoint(evidence[name]["held"])
    assert evidence["IMATINIB MESYLATE"]["held"] == {
        "chlorambucil": ["21120481"],
        "simvastatin": ["14612892"],
    }
    assert evidence["CHLORAMBUCIL"]["held"]["imatinib mesylate"] == ["21120481"]
    assert evidence["OXYTOCIN"]["held"] == {
        "dinoprostone": ["11810086", "17506788", "19384121"],
        "methylergonovine maleate": ["1033698", "26449959"],
    }


@pytest.mark.asyncio
async def test_u33_registry_disagreements_reach_agent_without_salt_transfer():
    h = PharmacyHarness()
    for left, right, pid, key, value, warning in [
        ("cisatracurium", "lidocaine", "33773580", "active_min", 104, "三組 48 人"),
        (
            "magnesium sulfate",
            "cisatracurium",
            "33773580",
            "active_min",
            119,
            "四組 64 人",
        ),
        ("rocuronium", "cisatracurium", "29517695", "onset_s_s", 230.7, "230.1"),
        (
            "epoetin alfa",
            "lenalidomide",
            "33439748",
            "duration_combination_months",
            23.8,
            "E1912",
        ),
        ("teriparatide", "denosumab", "26144908", "modified_itt", 77, "20 μg"),
        (
            "denosumab",
            "teriparatide",
            "26964731",
            "tibial_thickness_change_pct",
            8.1,
            "骨微結構",
        ),
        ("rituximab", "chlorambucil", "23295789", "efs_combined_pct", 68, "早期兩臂"),
    ]:
        reply = await h.query(left, intent="interaction", context={"partner": right})
        page = reply.data["provider_results"]["ddi-evidence"]
        assert any(warning in w for w in reply.warnings)
        studies = [
            s for claim in page["claims"] for s in claim["studies"] if s["pmid"] == pid
        ]
        assert any(s["measurements"].get(key) == value for s in studies)
        if pid not in {"26964731", "23295789"}:
            assert reply.status == "partial" and page["uncertainty"] == "unresolved"
            assert any(
                pid in sig["contexts"] for c in page["claims"] for sig in c["signals"]
            )
    for partner in ("lidocaine", "magnesium sulfate", "rocuronium"):
        assert not {"33773580", "29517695"}.intersection(
            lookup("cisatracurium besylate", partner=partner)["research"]
        )


@pytest.mark.asyncio
async def test_u35_midodrine_results_do_not_establish_hydrochloride_exposure():
    h = PharmacyHarness()
    for partner, pid, n, warning in [
        ("pyridostigmine", "28794253", 87, "65 人"),
        ("tolvaptan", "27614145", 50, "各 15 人"),
    ]:
        result = await h.query(
            "midodrine", intent="interaction", context={"partner": partner}
        )
        page = result.data["provider_results"]["ddi-evidence"]
        assert any(warning in w for w in result.warnings)
        (claim,) = page["claims"]
        (study,) = claim["studies"]
        assert study["pmid"] == pid and study["measurements"]["randomized_n"] == n
        assert not study["study_condition"]["clinical_transfer"]
        assert page["claims"] == lookup(partner, partner="midodrine")["claims"]
    for salt, partner, pid, disputed in [
        ("midodrine hcl", "octreotide", "9467537", False),
        ("midodrine hcl", "tolvaptan", "27614145", False),
        ("midodrine hcl", "pyridostigmine", "28794253", False),
        ("cisatracurium besylate", "rocuronium", "29517695", True),
    ]:
        for a, b in [(salt, partner), (partner, salt)]:
            result = await h.query(a, intent="interaction", context={"partner": b})
            page = result.data["provider_results"]["ddi-evidence"]
            assert not page["claims"] and not page["research"]
            lead = page["formulation_lead"]
            assert lead["status"] == "salt_unverified" and lead["pmid"] == pid
            assert not lead["clinical_transfer"] and lead["source_disputed"] == disputed
    existing = lookup("cisatracurium besylate", partner="lidocaine")
    assert set(existing["research"]) == {"40415064"}
    assert (
        existing["resolution"] == "add_on_only" and "formulation_lead" not in existing
    )


@pytest.mark.asyncio
async def test_u37_endpoint_polarity_and_different_salts_remain_separate():
    h = PharmacyHarness()
    for drug, partner, pid, key, value, warning in [
        (
            "oxytocin",
            "methylergonovine",
            "35852267",
            "satisfactory_combined_pct",
            80,
            "不滿意",
        ),
        ("prazosin (hcl)", "oxymetazoline", "20203244", "day14_change", 7.9, "逆序"),
        (
            "enalapril",
            "lercanidipine",
            "26630216",
            "combined_sbp_as_printed",
            11.6,
            "居家收縮壓",
        ),
        ("valsartan", "lercanidipine", "26164786", "randomized_n", 497, "449 人"),
        (
            "hydralazine",
            "isosorbide dinitrate",
            "28219917",
            "randomized_n",
            44,
            "13、14、15",
        ),
    ]:
        response = await h.query(
            drug, intent="interaction", context={"partner": partner}
        )
        page = response.data["provider_results"]["ddi-evidence"]
        assert any(warning in w for w in response.warnings)
        (claim,) = page["claims"]
        study = next(s for s in claim["studies"] if s["pmid"] == pid)
        assert study["measurements"][key] == value
        if pid == "28219917":
            assert any("7、5、10" in w and "7、9、11" in w for w in response.warnings)
            assert page["resolution"] == "add_on_only"
        else:
            assert page["uncertainty"] == "unresolved" and response.status == "partial"
            assert any(pid in signal["contexts"] for signal in claim["signals"])
    d = SCRIPT.parents[1] / "docs/architecture/atc3"
    current = json.loads((d / "progress-114-u37b.json").read_bytes())
    prior = json.loads((d / "progress-114-u35b.json").read_bytes())
    for name in ("IMATINIB MESYLATE", "TAMSULOSIN HCL", "OXYTOCIN"):
        assert current["evidence"][name]["after"] == prior["evidence"][name]["after"]
    held = current["evidence"]["OXYTOCIN"]["held"]
    assert held["methylergonovine"] == ["35852267"]
    assert held["methylergonovine maleate"] == ["1033698", "26449959"]
    assert (
        "35852267"
        not in lookup("oxytocin", partner="methylergonovine maleate")["research"]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("drug", "other", "add_on", "comparison", "conflict", "key", "value", "limit"),
    [
        (
            "levocetirizine",
            "montelukast",
            "39622689",
            "23972320",
            "23972320",
            "day_congestion_p",
            0.0341,
            "0.0905、0.1113",
        ),
        (
            "lercanidipine",
            "enalapril",
            "16331117",
            "24906174",
            "26630216",
            "lercanidipine_arm_n",
            69,
            "不可回填",
        ),
    ],
)
async def test_u41_distinct_endpoints_keep_prior_controls_and_limits(
    drug, other, add_on, comparison, conflict, key, value, limit
):
    h = PharmacyHarness()
    for q, p in ((drug, other), (other, drug)):
        response = await h.query(q, intent="interaction", context={"partner": p})
        page = response.data["provider_results"]["ddi-evidence"]
        (claim,) = page["claims"]
        assert claim["joint_response"] and "affected" not in claim
        assert page["uncertainty"] == "unresolved" and response.status == "partial"
        assert any(conflict in s["contexts"] for s in claim["signals"])
        assert any(limit in w for w in response.warnings)
        studies = {s["pmid"]: s for s in claim["studies"]}
        added = studies[add_on]
        assert added["design"] == "randomized_add_on"
        assert added["measurements"][key] == value
        assert studies[comparison]["relation"] == "different_endpoint"
        assert not added["study_condition"]["clinical_transfer"]
    salt = drug + (" dihydrochloride" if drug == "levocetirizine" else " hydrochloride")
    assert not {add_on, comparison} & lookup(salt, partner=other)["research"].keys()


@pytest.mark.asyncio
async def test_u43_iron_release_form_does_not_transfer_timing_or_metabolite_exposure():
    harness = PharmacyHarness()
    drug = "mycophenolate mofetil"
    salt = "ferrous sulfate"
    for q, p in ((drug, salt), (salt, drug)):
        response = await harness.query(q, intent="interaction", context={"partner": p})
        page = response.data["provider_results"]["ddi-evidence"]
        assert response.status == "partial"
        assert any("不合併估計" in warning for warning in response.warnings)
        assert set(page["research"]) == {"15168391"}
        (study,) = page["claims"][0]["studies"]
        condition = study["study_condition"]
        assert condition["metabolite"] == "mycophenolic acid"
        assert condition["index_drug"] == drug and not condition["clinical_transfer"]
        assert [
            study["measurements"][k]
            for k in (
                "n",
                "control_a",
                "control_b",
                "concurrent",
                "delayed",
                "delay_hours",
            )
        ] == [10, 89.5, 87.6, 91.9, 96, 4]
    for partner in (
        "slow-release ferrous sulfate",
        "iron (polysaccharide complex)",
        "iron (hydroxide polymaltose complex)",
    ):
        assert "15168391" not in lookup(drug, partner=partner)["research"]
    d = SCRIPT.parents[1] / "docs/architecture/atc3"
    before = json.loads((d / "progress-114-u41b.json").read_bytes())
    after = json.loads((d / "progress-114-u43b.json").read_bytes())
    assert before["counts"] == after["counts"]
    for name, count in [
        ("IMATINIB MESYLATE", 3),
        ("TAMSULOSIN HCL", 3),
        ("OXYTOCIN", 4),
    ]:
        values = after["evidence"][name]["after"]
        assert len(values) == count and values == before["evidence"][name]["after"]


@pytest.mark.asyncio
async def test_u45_add_on_and_selection_bias_with_conflicting_sources_never_close_seats():
    harness = PharmacyHarness()
    d = SCRIPT.parents[1] / "docs/architecture/atc3"
    notes = json.loads((d / "u44-notes.json").read_bytes())
    for drug, partner, pid, key, value, warning in (
        ("ketamine", "oxytocin", "37223287", "abstract_k_mean_units", 34.61, "36.61"),
        (
            "stanozolol",
            "recombinant human thrombopoietin",
            "34778037",
            "abstract_n",
            35,
            "退出 5 人",
        ),
        (
            "growth hormone",
            "dehydroepiandrosterone",
            "29445356",
            "between_gh_groups_p",
            0.181,
            "0.000",
        ),
    ):
        assert warning in str(notes[pid])
        for q, p in ((drug, partner), (partner, drug)):
            response = await harness.query(
                q, intent="interaction", context={"partner": p}
            )
            assert response.status == "partial"
            assert any(warning in w for w in response.warnings)
            page = response.data["provider_results"]["ddi-evidence"]
            assert set(page["research"]) == {pid}
            (claim,) = page["claims"]
            assert claim["signals"]
            (study,) = claim["studies"]
            assert study["measurements"][key] == value
            assert not study["study_condition"]["clinical_transfer"]
    before, after = [
        json.loads((d / f"progress-114-{tag}.json").read_bytes())
        for tag in ("u43b", "u45b")
    ]
    assert before["counts"] == after["counts"]


@pytest.mark.asyncio
async def test_u49_three_comparisons_share_one_partially_crossed_cough_challenge():
    d = SCRIPT.parents[1] / "docs/architecture/atc3"
    harness = PharmacyHarness()
    for a, b in (
        ("benzonatate", "guaifenesin"),
        ("guaifenesin", "capsaicin"),
        ("benzonatate", "capsaicin"),
    ):
        for q, p in ((a, b), (b, a)):
            response = await harness.query(
                q, intent="interaction", context={"partner": p}
            )
            assert response.status == "partial"
            assert any("辣椒素是試驗刺激物" in w for w in response.warnings)
            data = response.data["provider_results"]["ddi-evidence"]
            assert set(data["research"]) == {"19121573"}
            (claim,) = data["claims"]
            (study,) = claim["studies"]
            assert not study["study_condition"]["clinical_transfer"]
            values = study["measurements"]
            assert [
                values[k]
                for k in (
                    "participants",
                    "conditions",
                    "conditions_per_subject",
                    "cough_threshold",
                )
            ] == [30, 4, 3, 5]
            if b == "guaifenesin":
                assert claim["joint_response"] and "affected" not in claim
                assert set(study["component_controls"]["monotherapy"]) == {a, b}
                assert values["vs_benzonatate_p_upper_exclusive"] == 0.001
                assert values["vs_guaifenesin_p"] == 0.008
            elif a == "guaifenesin":
                assert values["vs_placebo_p"] == 0.01
            else:
                assert "vs_placebo_p" not in values
                assert "P=NS" in study["observation"]
    ledger = json.loads((d / "progress-114-u49b.json").read_bytes())
    assert ledger["evidence"]["BENZONATATE"]["after"] == {
        "guaifenesin": ["19121573"],
        "capsaicin": ["19121573"],
    }
    assert ledger["counts"]["seats"]["after"] == {"at_least_1": 344, "at_least_3": 320}
    seat = ledger["seats"]["R05D-3"]
    assert seat["after"] == 2 and seat["example_code"] == "AC58202100"
    product = json.loads((d / "identity-114.json").read_bytes())["exemplars"][
        seat["example_code"]
    ]
    assert product["ingredients"] == ["BENZONATATE"] and product["form"] == "軟膠囊劑"
    assert len(product["inserts"][0].split(";")) == 3
    assert not lookup("benzonatate", partner="dextromethorphan")["claims"]


@pytest.mark.asyncio
async def test_u51_sugar_probes_preserve_salt_duration_and_disputed_denominators():
    harness = PharmacyHarness()
    for drug, probe, pid, warning in (
        ("neomycin (sulfate)", "d-xylose", "950089", "不能借用 digoxin"),
        ("neomycin", "d-xylose", "7809530", "總數 38"),
        ("neomycin", "lactose", "7809530", "總數 38"),
        ("neomycin", "lactulose", "7809530", "總數 38"),
    ):
        for q, p in ((drug, probe), (probe, drug)):
            response = await harness.query(
                q, intent="interaction", context={"partner": p}
            )
            assert response.status == "partial"
            assert any(warning in w for w in response.warnings)
            data = response.data["provider_results"]["ddi-evidence"]
            assert set(data["research"]) == (
                {pid, "7054022"} if probe == "lactulose" else {pid}
            )
            (claim,) = data["claims"]
            (study,) = [s for s in claim["studies"] if s["pmid"] == pid]
            assert study["study_condition"]["clinical_transfer"] is False
            m = study["measurements"]
            if pid == "950089":
                assert not m and study["design"] == "human_mechanistic"
            elif probe == "d-xylose":
                assert [
                    m[k]
                    for k in (
                        "plasma_before_mg_dl",
                        "plasma_after_mg_dl",
                        "urinary_before_g",
                        "urinary_after_g",
                    )
                ] == [19, 9, 4.9, 2.6]
            elif probe == "lactose":
                assert m["glucose_rise_before_mg_dl"] == 38.8
            else:
                assert (
                    m == {"treatment_days": 10}
                    and study["relation"] == "different_endpoint"
                )
    d = SCRIPT.parents[1] / "docs/architecture/atc3"
    before, after = [
        json.loads((d / f"progress-114-{tag}.json").read_bytes())
        for tag in ("u49b", "u51b")
    ]
    assert after["counts"] == before["counts"]
    assert after["seats"]["J01G-3"]["after"] == 2
    assert not lookup("neomycin (sulfate)", partner="lactulose")["claims"]


@pytest.mark.asyncio
async def test_u53_distinguish_measured_probe_enantiomer_and_combination():
    h = PharmacyHarness()
    for a, b, pid, warning in [
        ("fusidic acid", "levomethadone", "10584978", "只有第三例"),
        (
            "teicoplanin",
            "piperacillin and tazobactam",
            "38763761",
            "不能排除風險或分拆複方",
        ),
        (
            "sodium bicarbonate",
            "dl-methadone hydrochloride",
            "6286317",
            "兩種主動前處理",
        ),
    ]:
        for q, p in [(a, b), (b, a)]:
            reply = await h.query(q, intent="interaction", context={"partner": p})
            assert reply.status == "partial" and any(
                warning in w for w in reply.warnings
            )
            data = reply.data["provider_results"]["ddi-evidence"]
            (claim,) = data["claims"]
            studies = {s["pmid"]: s for s in claim["studies"]}
            s = studies[pid]
            assert not s["study_condition"]["clinical_transfer"]
            m = s["measurements"]
            if pid == "10584978":
                assert data["uncertainty"] == "unresolved"
                assert studies["2016843"]["relation"] == "case_signal"
                assert studies["2016843"]["measurements"]["antipyrine_after_h"] == 8.6
                assert m["trial_n"] == 30 and "clearance" not in m
            elif pid == "38763761":
                assert s["design"] == "observational"
                assert (
                    m["without_before_n"] + m["with_before_n"] == m["included"] == 176
                )
                assert m["matched_ci95_low"] < 1 < m["matched_ci95_high"]
            else:
                assert [
                    m[k]
                    for k in ("acidic_beta_half_life_h", "alkaline_beta_half_life_h")
                ] == [19.5, 42.1]
    d = SCRIPT.parents[1] / "docs/architecture/atc3"
    ledger = json.loads((d / "progress-114-u53b.json").read_bytes())
    assert ledger["counts"]["seats"]["after"] == {"at_least_1": 344, "at_least_3": 320}
    assert ledger["seats"]["D06A-1"]["after"] == 2
    assert ledger["evidence"]["FUSIDIC ACID"]["held"]["levomethadone"] == [
        "10584978",
        "2016843",
    ]
    for q, p in (
        ("teicoplanin", "piperacillin"),
        ("fusidic acid", "dl-methadone hydrochloride"),
        ("sodium bicarbonate", "levomethadone"),
    ):
        assert not lookup(q, partner=p)["claims"]


@pytest.mark.asyncio
async def test_u56_separate_endocrine_endpoints_and_treatment_backgrounds():
    h = PharmacyHarness()
    pmids = set()
    for drug, partner, pid, warning in [
        *(
            (name, "desipramine", "3031717", "不同終點")
            for name in (
                "prazosin",
                "propranolol",
                "phentolamine",
                "yohimbine",
                "methysergide",
            )
        ),
        ("prazosin", "phenylephrine", "1671008", "自主神經阻斷前後"),
        ("trazodone", "methadone", "21798674", "未核實鹽型"),
        ("propranolol", "prazosin", "705227", "加藥順序相反"),
    ]:
        for q, p in [(drug, partner), (partner, drug)]:
            reply = await h.query(q, intent="interaction", context={"partner": p})
            assert reply.status == "partial" and any(
                warning in w for w in reply.warnings
            )
            data = reply.data["provider_results"]["ddi-evidence"]
            (claim,) = data["claims"]
            studies = {s["pmid"]: s for s in claim["studies"]}
            s = studies[pid]
            pmids.add(pid)
            assert not s["study_condition"]["clinical_transfer"]
            m = s["measurements"]
            if partner == "desipramine":
                gh = studies["3031716"]
                pmids.add(gh["pmid"])
                assert (
                    "growth hormone" in gh["endpoint"] and "prolactin" in s["endpoint"]
                )
                if drug == "propranolol":
                    assert (
                        gh["measurements"]["dmi_25_p_lt"] == 0.05
                        and "dmi_50_p_lt" not in gh["measurements"]
                    )
                if drug in {"phentolamine", "yohimbine"}:
                    assert (
                        gh["direction"] == "decreased"
                        and s["direction"] == "no_significant_change"
                    )
            elif pid == "1671008":
                assert m["between_backgrounds_p"] == 0.465
            elif pid == "21798674":
                assert (
                    s["design"] == "randomized_add_on"
                    and m["enrolled_n"] == 137
                    and m["psg_month_one_n"] == 121
                )
            else:
                pmids.add("3560617")
                assert m["n"] == 15 and studies["3560617"]["measurements"] == {
                    "study_n": 42
                }
    d = SCRIPT.parents[1] / "docs/architecture/atc3"
    assert sorted(pmids) == json.loads((d / "u56-arms.json").read_bytes())["extract"]
    for name, partner in [
        ("trazodone hydrochloride", "methadone"),
        ("prazosin hydrochloride", "desipramine"),
    ]:
        assert not lookup(name, partner=partner)["claims"]


@pytest.mark.asyncio
async def test_historical_search_terms_preserve_control_and_source():
    h = PharmacyHarness()
    for a, b, pid, warning in [
        ("acetylcysteine", "diphylline", "40761046", "隨機選取"),
        ("betamethasone", "acyclovir", "1486070", "癒合分母"),
        ("hydralazine", "propranolol", "359890", "血流動力終點"),
    ]:
        for q, p in [(a, b), (b, a)]:
            reply = await h.query(q, intent="interaction", context={"partner": p})
            assert reply.status == "partial" and any(
                warning in w for w in reply.warnings
            )
            data = reply.data["provider_results"]["ddi-evidence"]
            (claim,) = data["claims"]
            study = next(s for s in claim["studies"] if s["pmid"] == pid)
            cond = study["study_condition"]
            assert not cond["clinical_transfer"]
            m = study["measurements"]
            if pid == "359890":
                assert study["relation"] == "different_endpoint" and m["total_n"] == 44
                continue
            assert claim["joint_response"] and "affected" not in claim
            if pid == "1486070":
                assert m["randomized_n"] == 30 and m["control_n"] + m["add_on_n"] == 28
                continue
            paper = data["research"][pid]
            pdf = paper["publisher_pdf"]
            assert pdf["sha256"] == cond["source_sha256"] != paper["abstract_sha256"]
            assert any(
                s.version == pdf["sha256"] and str(s.uri) == pdf["url"]
                for s in reply.sources
            )
            assert m["cured_p"] == 0.035 and m["effective_p"] == 0.292
            assert study["comparison_basis"] == "observational_add_on"
    for q, p in [
        ("dyphylline", "acetylcysteine"),
        ("betamethasone sodium phosphate", "acyclovir"),
    ]:
        assert not lookup(q, partner=p)["claims"]


def test_publisher_table_cannot_be_reassigned_or_promoted():
    raw = read_batch("ddi_batches/20270102-u63b.json")
    for change in ("source", "digest", "comparison", "value", "pair"):
        batch = json.loads(raw)
        paper = batch["papers"]["40761046"]
        decision = batch["decisions"][0]
        finding = decision["findings"][0]
        if change == "source":
            paper["publisher_pdf"]["url"] = "https://example.org/study.pdf"
        elif change == "digest":
            batch["conditions"][0]["source_sha256"] = paper["abstract_sha256"]
        elif change == "value":
            finding["measurements"]["effective_p"] = 0.035
        elif change == "pair":
            decision["pair"][1] = "dyphylline"
        else:
            del finding["comparison_basis"]
            finding["design"] = "randomized_add_on"
        with pytest.raises(ValueError):
            EvidenceBatch.model_validate(batch)


@pytest.mark.asyncio
async def test_cll_registrations_do_not_replace_published_results():
    h = PharmacyHarness()
    for drug, pid, nct, published, registered in [
        ("obinutuzumab", "24401022", "NCT01010061", 26.7, "31.1"),
        ("rituximab", "24401022", "NCT01998880", 16.3, "16.5"),
        ("ofatumumab", "25882396", "NCT00748189", 22.4, "22.4"),
    ]:
        for q, p in [(drug, "chlorambucil"), ("chlorambucil", drug)]:
            reply = await h.query(q, intent="interaction", context={"partner": p})
            data = reply.data["provider_results"]["ddi-evidence"]
            (claim,) = data["claims"]
            study = next(s for s in claim["studies"] if s["pmid"] == pid)
            assert (
                study["design"] == "randomized_add_on"
                and not study["study_condition"]["clinical_transfer"]
            )
            assert study["measurements"]["combination_median_months"] == published
            reg = study["pfs_registry"]
            assert (
                reg["nct"] == nct
                and reg["add_on_months"] == registered
                and not reg["pool"]
            )
            assert any(
                s.version == reg["sha256"] and str(s.uri).endswith(nct)
                for s in reply.sources
            )
            if drug != "rituximab":
                assert data["resolution"] == "add_on_only" and claim["joint_response"]
            if pid == "24401022":
                assert reg["control_n"] == 118 and {
                    nct,
                    reg["shared_control_with"],
                } == {"NCT01010061", "NCT01998880"}
                assert any("共用 118" in w for w in reply.warnings)
            else:
                assert (
                    reg["p_value"] == "<0.001"
                    and study["measurements"]["p_lt"] == 0.0001
                )
    assert not lookup("rituximab", partner="obinutuzumab")["claims"]


def test_shared_control_or_pfs_drift_requires_new_review():
    raw = read_batch("ddi_batches/20270102-u66b.json")
    for key, value in (
        ("pool", True),
        ("control_n", 236),
        ("add_on_months", "26.7"),
        ("shared_control_with", None),
    ):
        packet = json.loads(raw)
        packet["decisions"][0]["findings"][0]["pfs_registry"][key] = value
        with pytest.raises(ValueError):
            EvidenceBatch.model_validate(packet)


@pytest.mark.asyncio
async def test_maleate_name_match_is_pair_bound_and_separate_from_rescue():
    harness = PharmacyHarness()
    salt = "methylergonovine maleate"
    old = load_graph("20270102-u66b")
    for partner, pmid in (
        ("estradiol 17beta", "16412806"),
        ("nitroglycerin", "107881"),
    ):
        assert old.protocol_name(salt, partner) is None
        for q, p in [(salt, partner), (partner, salt)]:
            result = await harness.query(
                q, intent="interaction", context={"partner": p}
            )
            page = result.data["provider_results"]["ddi-evidence"]
            match = page["name_match"]
            assert match["basis"] == "same_salt" and match["unii"] == "IR84JPZ1RK"
            assert not match["clinical_transfer"] and set(page["research"]) == {pmid}
            assert any(s.version == match["source_sha256"] for s in result.sources)
            assert any("不能外推至產科" in w for w in result.warnings)
            assert any("實際救援人數" in w for w in result.warnings) == (
                pmid == "107881"
            )
    for partner in ("tiapamil", "nifedipine", "molsidomine", "diltiazem"):
        page = lookup(salt, partner=partner)
        assert page["formulation_lead"]["status"] == "salt_unverified"
        assert not page["claims"] and "name_match" not in page
    for other in (
        "methylergonovine",
        "ergonovine maleate",
        "ergometrine maleate",
        "methergine",
    ):
        assert not lookup(other, partner="estradiol 17beta")["claims"]
    assert "name_match" not in lookup(salt, partner="oxytocin")
    assert lookup(salt, partner="oxytocin")["claims"][0]["signals"]


@pytest.mark.asyncio
async def test_order_and_denominator_discrepancies_survive_agent_queries():
    harness = PharmacyHarness()
    for a, b, ids in [
        ("acetylcholine", "ergonovine", {"25974266", "10952150", "38396350"}),
        ("digoxin", "sodium iodide i-123", {"39047141"}),
        ("methylergometrine", "tiapamil", {"3885699"}),
    ]:
        for q, p in [(a, b), (b, a)]:
            result = await harness.query(
                q, intent="interaction", context={"partner": p}
            )
            data = result.data["provider_results"]["ddi-evidence"]
            (claim,) = data["claims"]
            assert set(data["research"]) == ids
            measurements = {s["pmid"]: s["measurements"] for s in claim["studies"]}
            if "3885699" in ids:
                assert measurements["3885699"]["rescue_classified_negative"] == 1
            else:
                assert claim["signals"][0]["kind"] == "source_discrepancy"
                if "25974266" in ids:
                    assert measurements["25974266"]["eligible"] == 240
                    assert measurements["38396350"]["shock"] == 3
                else:
                    assert measurements["39047141"]["evaluable"] == 7
                    assert measurements["39047141"]["reinduction"] == 0


@pytest.mark.asyncio
async def test_ritodrine_keeps_maternal_neonatal_and_threshold_evidence_separate():
    harness = PharmacyHarness()
    for a, b, ids, warning in [
        ("ritodrine hcl", "magnesium sulfate", {"3541613", "2222631"}, "母體代謝"),
        ("ritodrine", "magnesium sulfate", {"32385354"}, "新生兒觀察"),
        (
            "ritodrine hcl",
            "betamethasone",
            {"23533796", "26510662", "7095243"},
            "不是酮酸中毒",
        ),
        ("ritodrine hcl", "verapamil", {"18679011"}, "三種治療"),
    ]:
        for q, p in [(a, b), (b, a)]:
            reply = await harness.query(q, intent="interaction", context={"partner": p})
            page = reply.data["provider_results"]["ddi-evidence"]
            assert set(page["research"]) == ids
            assert any(warning in msg for msg in reply.warnings)
            (row,) = page["claims"]
            studies = {s["pmid"]: s for s in row["studies"]}
            if "23533796" in ids:
                assert row["signals"][0]["kind"] == "source_discrepancy"
                assert studies["23533796"]["measurements"]["with_above_or_equal"] == 34
                assert studies["7095243"]["relation"] == "case_signal"
            if "3541613" in ids:
                assert studies["3541613"]["design"] == "randomized_trial"
                assert studies["2222631"]["measurements"]["interrupted"] == 61
    for partner, pid in (("indomethacin", "400862"), ("hydrocortisone", "6846409")):
        page = lookup("ritodrine hcl", partner=partner)
        assert page["formulation_lead"]["pmid"] == pid
        assert not page["claims"] and not page["formulation_lead"]["clinical_transfer"]
    assert not lookup("ritodrine hcl", partner="potassium chloride")["claims"]


@pytest.mark.asyncio
async def test_posted_arms_require_exact_pair_without_clinical_credit():
    raw = read_batch("ddi_posted.json")
    harness = PharmacyHarness()
    for row in json.loads(raw):
        assert row["credit"] is False and row["clinical_transfer"] is False
        a, b = row["pair"]
        for q, other in [(a, b), (b, a)]:
            result = await harness.query(
                q, intent="interaction", context={"partner": other}
            )
            data = result.data["provider_results"]["ddi-evidence"]
            assert result.status == "partial" and data["uncertainty"] == "unresolved"
            assert data["posted_result"] == row
            assert data["posted_sha256"] == hashlib.sha256(raw).hexdigest()
            assert not data["claims"] and not data["registry_signals"]
            assert any(row["limitations"] in w for w in result.warnings)
            assert {s["sha256"] for s in row["sources"]} <= {
                s.version for s in result.sources
            }
        assert "posted_result" not in lookup(a)
        assert "posted_result" not in lookup(a, partner=b, system="compare")
    for q, p in [
        ("neomycin (sulfate)", "rifaximin"),
        ("atomoxetine", "trazodone hydrochloride"),
        ("erlotinib", "sodium fusidate"),
    ]:
        assert "posted_result" not in lookup(q, partner=p)


def test_posted_group_integrity_and_replay():
    m = runpy.run_path(str(SCRIPT.with_name("atc3_posted_results.py")))
    rows = json.loads(read_batch("ddi_posted.json"))
    ad, fus, neo = rows
    combined, alone = ad["outcomes"]
    assert combined["arms"]["AD504 Combined Dose Arms"]["n"] == 76
    assert combined["arms"]["Placebo"] != alone["arms"]["Placebo"]
    tests = fus["outcomes"][0]["analyses"]
    assert len(tests) == 3 and all(
        len(t["groups"]) == 1 and "61%" in t["pValueComment"] for t in tests
    )
    assert (
        neo["enrolled"] == 37
        and sum(a["n"] for a in neo["outcomes"][0]["arms"].values()) == 31
    )
    assert neo["outcomes"][0]["time"] == "1 year"
    with pytest.raises(ValueError, match="duplicate"):
        m["by_id"]([{"id": "OG000"}] * 2, "id")
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert m["build"](Path(base)) == rows


@pytest.mark.asyncio
async def test_enzyme_spelling_holds_cancellation_and_distinguishes_analgesic_background():
    harness = PharmacyHarness()
    for name in (
        "SERRAPEPTASE (=SERRATIOPEPTIDASE)",
        "serratiopeptidase",
        "Serrapeptase (Serratiopeptidase)",
    ):
        for p, pid in [
            ("cefotiam", "3525882"),
            ("sulbenicillin", "853579"),
            ("acetaminophen", "18272344"),
        ]:
            for q, other in [(name, p), (p, name)]:
                result = await harness.query(
                    q, intent="interaction", context={"partner": other}
                )
                data = result.data["provider_results"]["ddi-evidence"]
                match = data["name_match"]
                assert (
                    match["cancelled"] == ["已註銷"] and not match["clinical_transfer"]
                )
                assert {match["source_sha256"], match["pdf_sha256"]} <= {
                    s.version for s in result.sources
                }
                assert result.status == "partial" and any(
                    "AC39719100" in w and "已註銷" in w for w in result.warnings
                )
                assert set(data["research"]) == {pid}
                study = data["claims"][0]["studies"][0]
                if pid == "3525882":
                    assert study["measurements"]["combination_pct"] == 44.2
                elif pid == "853579":
                    assert (
                        study["direction"] == "undetermined"
                        and study["measurements"]["total"] == 8
                    )
                else:
                    assert data["resolution"] == "add_on_only"
    assert load_graph("20270102-u75b").reviewed_name("serratiopeptidase") is None
    assert not lookup("serrapeptase", partner="warfarin")["claims"]
    assert "1425205" in lookup("seaprose", partner="erythromycin")["research"]
    assert not lookup("seaprose s", partner="erythromycin")["claims"]


@pytest.mark.asyncio
async def test_jstage_direct_doi_held_and_prodrug_stay_separate():
    harness = PharmacyHarness()
    raw = read_batch("ddi_jstage_20270102.json")
    bindings = json.loads(
        (SCRIPT.parents[1] / "docs/architecture/atc3/u87-bindings.json").read_bytes()
    )
    for row in json.loads(raw):
        doi = row["doi"]
        assert all(row[k] == v for k, v in bindings[doi].items())
        a, b = row["pair"]
        for q, ctx in [
            (a, {"partner": b}),
            (b, {"partner": "serratiopeptidase"}),
            (doi, {"system": "doi"}),
        ]:
            result = (
                await harness.query(q, sources=["ddi-evidence"], context=ctx)
                if "system" in ctx
                else await harness.query(q, intent="interaction", context=ctx)
            )
            data = result.data["provider_results"]["ddi-evidence"]
            assert result.status == "partial" and data["uncertainty"] == "unresolved"
            assert data["journal_sha256"] == hashlib.sha256(raw).hexdigest()
            assert row["pdf_sha256"] in {s.version for s in result.sources}
            if row["registered_pmid"] is None:
                assert data["journal_studies"] == [row] and not data["research"]
                assert data["resolution"] == "journal_only"
            else:
                assert list(data["research"]) == ["3525882"]
                assert data["claims"][0]["studies"][0]["journal_review"] == row
    assert not lookup("serrapeptase", partner="cefotiam hexetil").get("journal_studies")
    assert not lookup("ampicillin", partner="serrapeptase", system="compare").get(
        "journal_studies"
    )
    assert (
        lookup("serrapeptase", partner="ampicillin")["journal_studies"][0]["status"]
        == "held"
    )
    assert (
        lookup("serrapeptase", partner="cefmenoxime")["journal_studies"][0]["status"]
        == "direct"
    )


def test_journal_subgroup_projection_and_pagination_preserve_frozen_abstract():
    old = load_graph("20270102-u84b").lookup("3525882", DDIFilters(system="pmid"), 1)
    assert old["claims"][0]["studies"][0]["measurements"]["alone_n"] == 17
    assert "journal_sha256" not in old
    current = lookup("3525882", system="pmid")
    study = current["claims"][0]["studies"][0]
    m = study["measurements"]
    assert (m["alone_n"], m["combination_n"], m["p"]) == (6, 10, 0.0397)
    assert (m["enrolled_alone_n"], m["enrolled_combination_n"]) == (17, 18)
    assert (
        study["journal_review"]["observations"][2]["direction"]
        == "no_significant_difference"
    )
    assert current["research"]["3525882"]["checked"] == "fulltext_section"
    seen = []
    page = lookup("serrapeptase", limit=1)
    while True:
        seen.extend(r["doi"] for r in page["journal_studies"])
        if not page["truncated"]:
            break
        page = lookup("serrapeptase", limit=1, cursor=page["next_cursor"])
    assert len(set(seen)) == len(seen) == 3


@pytest.mark.asyncio
async def test_report_overlap_is_one_review_not_two_independent_trials():
    raw = read_batch("ddi_overlap_20270102.json")
    group = json.loads(raw)[0]
    a, b = group["pair"]
    x, y = group["observations"]
    harness = PharmacyHarness()
    for q, ctx in [
        (a, {"partner": b}),
        (b, {"partner": a}),
        (x["doi"], {"system": "doi"}),
        (y["doi"].upper(), {"system": "doi"}),
    ]:
        result = await harness.query(q, sources=["ddi-evidence"], context=ctx)
        data = result.data["provider_results"]["ddi-evidence"]
        assert result.status == "partial" and data["uncertainty"] == "unresolved"
        assert data["overlap_sha256"] == hashlib.sha256(raw).hexdigest()
        assert len(data["journal_studies"]) == 1
        r = data["journal_studies"][0]
        assert r["observations"] == [x, y]
        assert (
            not r["credit"]
            and r["pooled_n"] is None
            and r["independent_trials"] is None
        )
        assert r["denominator_audit"] == {
            "arms_total": 279,
            "itt": 274,
            "per_protocol": 248,
            "completed": 263,
            "withdrawn": 16,
            "conflict": True,
        }
        assert {x["pdf_sha256"], y["pdf_sha256"]} <= {s.version for s in result.sources}
        assert any("273" in w and "279" in w for w in result.warnings)
        if "system" in ctx:
            assert data["doi_match"]["journal_dois"] == [q.lower()]
            assert not data["research"]
    assert not lookup("levocetirizine dihydrochloride", partner=b).get(
        "journal_studies"
    )
    assert not lookup(a, partner="ciclesonide").get("journal_studies")
    assert (
        not load_graph("20270102-u84b")
        .lookup(a, DDIFilters(partner=b), 10)
        .get("journal_studies")
    )


def test_overlapping_reports_require_matching_arms_sources_and_no_credit():
    from pharmacy_mcp.domain.models.ddi_journal import overlap_review

    group = json.loads(read_batch("ddi_overlap_20270102.json"))[0]
    a, b = group["observations"]
    with pytest.raises(ValueError, match="pair"):
        overlap_review(group | {"pooled_n": 548})
    for update in (
        {"overall_p": 0.04},
        {"arm_n": [90, 92, 92]},
        {"completed": [87, 87, 88]},
        {"doi": a["doi"]},
    ):
        with pytest.raises(ValueError):
            overlap_review(group | {"observations": [a, b | update]})
    sources = json.loads(
        (SCRIPT.parents[1] / "docs/architecture/atc3/u92-sources.json").read_bytes()
    )["sources"]
    for r in [a, b]:
        (name,) = [
            name
            for name, row in sources.items()
            if row["url"] == r["url"] and row["sha256"] == r["pdf_sha256"]
        ]
        if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            raw = (Path(base) / name).read_bytes()
            assert raw.startswith(b"%PDF-") and raw.rstrip().endswith(b"%%EOF")
            assert hashlib.sha256(raw).hexdigest() == r["pdf_sha256"]


@pytest.mark.asyncio
async def test_publisher_abstract_preserves_windows_direction_and_stop():
    raw = read_batch("ddi_publisher_20270102.json")
    row = json.loads(raw)[0]
    harness = PharmacyHarness()
    for q, ctx in [
        ("tinidazole", {"partner": "rifampin"}),
        ("rifampin", {"partner": "tinidazole"}),
        (row["doi"], {"system": "doi"}),
    ]:
        result = await harness.query(q, sources=["ddi-evidence"], context=ctx)
        data = result.data["provider_results"]["ddi-evidence"]
        assert result.status == "partial" and data["uncertainty"] == "unresolved"
        assert data["journal_studies"] == [row] and data["resolution"] == "journal_only"
        assert not data["research"] and "journal_sha256" not in data
        assert data["publisher_sha256"] == hashlib.sha256(raw).hexdigest()
        assert row["abstract_sha256"] in {s.version for s in result.sources}
    assert row["affected"] == "tinidazole" and row["pretreatment"] == "rifampin"
    assert row["registered_pmid"] is None and not row["clinical_transfer"]
    short, long, half, clearance, *rest = row["observations"]
    assert [
        round(100 * (v["after_pretreatment"] / v["alone"] - 1), 1)
        for v in [short, long, half, clearance]
    ] == [-18.3, -22.8, -18.0, 29.7]
    assert all(v["direction"] == "no_significant_difference" for v in rest)
    assert not lookup("tinidazole", partner="norfloxacin").get("publisher_sha256")
    old = load_graph("20270102-u84b").lookup(
        "tinidazole", DDIFilters(partner="rifampin"), 1
    )
    assert not old.get("journal_studies")


@pytest.mark.asyncio
async def test_deposit_resolves_both_ids_without_promoting_the_near_title():
    raw = read_batch("ddi_deposit_20270102.json")
    row = json.loads(raw)[0]
    harness = PharmacyHarness()
    for q, ctx in [
        ("stanozolol", {"partner": "phenformin"}),
        ("phenformin", {"partner": "stanozolol"}),
        (row["doi"], {"system": "doi"}),
        ("4555715", {"system": "pmid"}),
    ]:
        result = await harness.query(q, sources=["ddi-evidence"], context=ctx)
        data = result.data["provider_results"]["ddi-evidence"]
        assert result.status == "partial" and data["uncertainty"] == "unresolved"
        assert data["journal_studies"] == [row] and not data["claims"]
        assert data["deposit_sha256"] == hashlib.sha256(raw).hexdigest()
        assert row["abstract_sha256"] in {s.version for s in result.sources}
        if ctx.get("system") == "doi":
            assert data["doi_match"]["pmids"] == ["4555715"]
    assert row["enrolled_n"] == 34 and row["clinical_transfer"] is False
    direct = row["observations"][0]
    assert direct["direction"] == "no_significant_difference"
    assert direct["effect"] is None and direct["p"] is None
    assert not lookup("4560843", system="pmid").get("journal_studies")
    assert (
        not load_graph("20270102-u84b")
        .lookup("4555715", DDIFilters(system="pmid"), 1)
        .get("journal_studies")
    )


@pytest.mark.asyncio
async def test_class_totals_do_not_create_exposed_drug_pairs():
    raw = read_batch("ddi_exposure_20270102.json")
    (row,) = json.loads(raw)
    d = SCRIPT.parents[1] / "docs/architecture/atc3"
    expected = json.loads((d / "v04-exposure.json").read_bytes())
    assert all(row[k] == v for k, v in expected.items())
    trace = json.loads((d / "v04-trace.json").read_bytes())["records"][row["pmid"]]
    registry = json.loads((d / "v04-registry.json").read_bytes())
    versions = {trace["xml_sha256"], registry["sha256"]}
    harness = PharmacyHarness()
    for q, other in [
        ("bromhexine hcl", "arbidol hydrochloride"),
        ("hydroxychloroquine sulfate", "bromhexine hydrochloride"),
    ]:
        result = await harness.query(
            q, intent="interaction", context={"partner": other}
        )
        data = result.data["provider_results"]["ddi-evidence"]
        assert result.status == "partial" and data["uncertainty"] == "unresolved"
        assert (
            data["exposure_review"] == row
            and data["exposure_sha256"] == hashlib.sha256(raw).hexdigest()
        )
        assert not data["claims"] and not data.get("posted_result")
        assert versions <= {s.version for s in result.sources}
        assert any(row["reason"] in w for w in result.warnings)
    for a, b in [
        ("bromhexine", "hydroxychloroquine sulfate"),
        ("hydroxychloroquine sulfate", "arbidol hydrochloride"),
        ("bromhexine hcl", "hydroxychloroquine"),
    ]:
        assert "exposure_review" not in lookup(a, partner=b)
    assert "exposure_review" not in lookup(
        "bromhexine hcl", partner="arbidol hydrochloride", system="compare"
    )
    assert "exposure_review" not in load_graph("20270102-u84b").lookup(
        "bromhexine hcl", DDIFilters(partner="arbidol hydrochloride"), 1
    )
