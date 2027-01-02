import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_method_leads.py"))
D = ROOT / "docs/architecture/atc3"


def test_methods_search_never_asserts_a_study():
    doc = M["read"](D / "s75-methods.json")
    assert not doc["credit"] and not doc["clinical_transfer"]
    assert doc["records"]["34338413"] == {
        "action": "run_preflight",
        "receipts": {"s74-all-sglt": "PMC9292159"},
    }
    assert doc["records"]["30582774"]["action"] == "collect_pubmed"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        base = Path(folder)
        assert (
            M["join"](
                base,
                D / "sweep-114-s75b.json",
                [base / name for name in doc["queries"]],
            )
            == doc
        )


def test_reject_partial_or_duplicate_method_hit():
    hit = {"_source": "europe_pmc", "pmid": "42", "pmc_id": "PMC390"}
    raw = {
        "q": "METHODS:aspart",
        "limit": 2,
        "oa": True,
        "r": {"hit_count": 2, "results": [hit]},
    }
    with pytest.raises(ValueError):
        M["candidates"](raw)
    raw["r"]["results"].append({**hit, "pmid": "43"})
    with pytest.raises(ValueError):
        M["candidates"](raw)


def test_cross_query_identifier_conflict_is_held(tmp_path):
    import json

    sweep = tmp_path / "sweep.json"
    sweep.write_text(json.dumps({"receipts": {}, "through": "fixture"}))
    files = []
    for pid, pmc in [("10", "PMC1"), ("11", "PMC1"), ("11", "PMC2")]:
        path = tmp_path / f"{pid}-{pmc}.json"
        hit = {"_source": "europe_pmc", "pmid": pid, "pmc_id": pmc}
        path.write_text(
            json.dumps(
                {
                    "q": "METHODS:aspart",
                    "limit": 1,
                    "oa": True,
                    "r": {"hit_count": 1, "results": [hit]},
                }
            )
        )
        files.append(path)
    report = M["join"](tmp_path, sweep, files)
    assert set(report["records"]) == {"10", "11"}
    assert all(r["action"] == "hold_identity" for r in report["records"].values())


def test_preprint_without_either_id_is_a_named_exclusion():
    hit = {"_source": "europe_pmc", "pmid": "", "pmc_id": "", "_epmc_id": "PPR253"}
    raw = {
        "q": "METHODS:x",
        "limit": 2,
        "oa": True,
        "r": {"hit_count": 1, "results": [hit]},
    }
    excluded = {}
    assert M["candidates"](raw, excluded=excluded) == {}
    assert excluded == {"PPR253": "preprint_without_pmid_or_pmcid"}
    for key, value in (("pmid", "7"), ("_epmc_id", "PMC1")):
        raw["r"]["results"] = [{**hit, key: value}]
        with pytest.raises(ValueError):
            M["candidates"](raw, excluded={})


def test_selected_new_pmids_check_actual_pmcid_and_count():
    import xml.etree.ElementTree as ET
    from copy import deepcopy

    read = M["read"]

    def get(name):
        return read(D / f"s76-{name}.json")

    report = get("methods")
    selection = get("selection")
    receipts = get("receipts")
    preflight = get("preflight")
    checked = get("reconcile")
    notes = get("review")
    for file, digest in notes["inputs"].items():
        assert M["sha"](D / file) == digest
    assert len(report["records"]) == 477
    assert sum(len(q.get("excluded", {})) for q in report["queries"].values()) == 4
    assert not notes["credit"] and not checked["credit"]
    assert len(checked["records"]) == 13
    assert checked["records"].keys() <= notes["records"].keys()
    plan = M["plan"](report, selection)
    assert len(plan) == 2
    for ids in (["25955245"] * 2, ["32488885"], ["12"], ["1 OR 2"]):
        with pytest.raises(ValueError):
            M["plan"](report, {"x": ids})
    bad = deepcopy(receipts)
    bad["s76-forms"]["pmids"][0] = "123"
    with pytest.raises(ValueError, match="Unexpected PubMed response"):
        M["reconcile"](D, report, selection, bad, preflight)
    if not (folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")):
        return
    cache = Path(folder)
    sweep = D / "sweep-114-s75b.json"
    assert M["join"](cache, sweep, [cache / f for f in report["queries"]]) == report
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    assert gate["replay"](cache, D / "s76-preflight.json") == preflight
    cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
    assert cli["replay_intake"](cache / "hits", get("intake"), receipts)["ready"] == 5
    assert M["reconcile"](cache, report, selection, receipts, preflight) == checked
    bad = deepcopy(report)
    bad["queries"]["s76epmc-dant.json"]["pmids"]["25955245"] = "PMC7"
    with pytest.raises(ValueError, match="Different article identity"):
        M["reconcile"](cache, bad, selection, receipts, preflight)
    for pid, row in notes["records"].items():
        if "file" in row:
            path = cache / "review" / row["file"]
            assert M["sha"](path) == row["xml_sha256"]
            assert (
                ET.parse(path).findtext(
                    ".//article-meta/article-id[@pub-id-type='pmid']"
                )
                == pid
            )
    xml = ET.parse(cache / "review/s76-PMC5139861.xml")
    levels = notes["unresolved"]["27957023"]
    abstract = " ".join("".join(xml.find(".//abstract").itertext()).split())
    body = " ".join("".join(xml.find(".//body").itertext()).split())
    assert f"{levels['abstract_zinc_mg_per_dose']} mg zinc, twice daily" in abstract
    assert f"{levels['methods_zinc_mg_daily']} mg of zinc per day" in body
    assert (
        "five subjects on chronic PPI" in body
        and "Six patients on chronic PPIs" in body
    )
    methods = runpy.run_path(str(ROOT / "scripts/atc3_methods.py"))
    files = [f["file"] for responses in notes["access"].values() for f in responses]
    assert methods["cached_responses"](cache / "review", files) == notes["access"]


def test_t26_method_search_preserves_the_full_selection():
    read = M["read"]
    report = read(D / "t26-methods.json")
    chosen = read(D / "t26-selection.json")
    gate = read(D / "t26-preflight.json")
    receipts = read(D / "t26-receipts.json")
    checked = read(D / "t26-selected.json")
    assert len(report["records"]) == 105 and len(checked["records"]) == 7
    assert (
        not checked["credit"] and checked["records"]["41814182"]["pmc"] == "PMC13094117"
    )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert (
            M["join"](
                cache,
                D / "sweep-114-t24b.json",
                [cache / name for name in report["queries"]],
            )
            == report
        )
        assert M["reconcile"](cache, report, chosen, receipts, gate) == checked


def test_t28_method_hits_reuse_exact_archived_sources_without_direct_credit():
    read = M["read"]
    report = read(D / "t28-methods.json")
    assert not report["credit"] and len(report["records"]) == 128
    assert sum(r["action"] == "run_preflight" for r in report["records"].values()) == 43
    gate = read(D / "t28-archive-preflight.json")
    for pid in ["38544922", "26585988", "28690911"]:
        row = gate["records"][pid]
        assert not row["holds"] and row["current"]
        assert set(row["current"]) <= report["records"][pid]["receipts"].keys()
    evidence = read(D / "progress-114-t28b.json")["evidence"]["DENOSUMAB"]
    assert evidence["after"] == {"midazolam": ["25505582"]}
    assert "28690911" in evidence["held"]["teriparatide"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert (
            M["join"](
                cache,
                D / "sweep-114-t26b.json",
                [cache / name for name in report["queries"]],
            )
            == report
        )


def test_method_pages_avoid_held_reused_and_colliding_ids():
    pages = M["novel_pages"]
    report = {
        "records": {
            "11": {"action": "collect_pubmed", "receipts": {}},
            "2": {"action": "collect_pubmed", "receipts": {}},
            "9": {"action": "hold_identity", "receipts": {}},
            "10": {"action": "verify_pmcid", "receipts": {"old-1": None}},
        }
    }
    assert pages(report, "batch") == {"batch-1": ["2", "11"]}
    for key in ("", "../name", "old"):
        with pytest.raises(ValueError):
            pages(report, key)
    assert pages({"records": {}}, "batch") == {}


def test_t29_batch_pages_bind_all_novel_articles_to_sdk_receipts():
    read = M["read"]
    report = read(D / "t28-methods.json")
    selection = M["novel_pages"](report, "t29-new")
    assert selection == read(D / "t29-selection.json")
    assert [len(v) for v in selection.values()] == [20, 20, 20, 20, 5]
    receipts = read(D / "t29-receipts.json")
    plan = M["capture_plan"](report, selection)
    for row in plan:
        assert row.items() <= receipts[row["name"]].items()
    gate = read(D / "t29-preflight.json")
    result = read(D / "t29-selected.json")
    assert not result["credit"] and not result["clinical_transfer"]
    assert result["records"].keys() == {
        k for k, v in report["records"].items() if v["action"] == "collect_pubmed"
    }
    assert all(row["action"] == "inspect_source" for row in result["records"].values())
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        progress = runpy.run_path(str(ROOT / "scripts/atc3_progress.py"))
        assert progress["capture"](plan, cache) == receipts
        assert M["reconcile"](cache, report, selection, receipts, gate) == result
        first = receipts["t29-new-1"]
        first["pmids"][0] = first["pmids"][1]
        with pytest.raises(ValueError, match="Unexpected PubMed response"):
            M["reconcile"](cache, report, selection, receipts, gate)


def test_t30_review_only_checks_article_version_and_table_rows(tmp_path):
    import hashlib

    article = b"""<article><front><article-meta><article-id pub-id-type="pmid">1</article-id>
    <article-id pub-id-type="pmcid">PMC2</article-id></article-meta></front>
    <body><p>study</p><table-wrap><label>T</label><table><tr><td>quantity</td></tr></table></table-wrap></body></article>"""
    folder = tmp_path / "review"
    folder.mkdir()
    (folder / "PMC2.xml").write_bytes(article)
    row = {"pmc": "PMC2", "receipt": "a", "action": "inspect_source", "holds": []}
    source = {"scope": "selected_methods_only", "records": {"1": row}}
    note = {
        "locations": {"body": [1], "T": [1]},
        "basis": "test",
        "limit": "test",
        "next_step": "test",
        "xml_sha256": hashlib.sha256(article).hexdigest(),
    }
    trace = M["trace_sources"]
    assert not trace(tmp_path, source, {"1": note})["credit"]
    for change in (
        {"locations": {"T": [2]}},
        {"locations": {"body": [0]}},
        {"locations": {"T": [1, 1]}},
        {"locations": {"missing": [1]}},
        {"xml_sha256": "changed"},
        {"limit": ""},
    ):
        with pytest.raises(ValueError):
            trace(tmp_path, source, {"1": note | change})
    with pytest.raises(ValueError, match="Wrong article"):
        trace(tmp_path, source | {"records": {"3": row}}, {"3": note})
    for count in (0, 1, 2):
        raw = b"<pmc-articleset>" + article * count + b"</pmc-articleset>"
        (folder / "PMC2.xml").write_bytes(raw)
        notes = {"1": note | {"xml_sha256": hashlib.sha256(raw).hexdigest()}}
        if count == 1:
            assert not trace(tmp_path, source, notes)["credit"]
        else:
            with pytest.raises(ValueError, match="exactly one"):
                trace(tmp_path, source, notes)
    row["holds"].append("conflict")
    with pytest.raises(ValueError, match="Unverified"):
        trace(tmp_path, source, {"1": note})
    read = M["read"]
    frozen = read(D / "t30-sources.json")
    assert not frozen["credit"] and not frozen["clinical_transfer"]
    assert set(frozen["records"]) == {"28807037", "36415239", "39391505", "41965525"}
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            trace(
                Path(cache), read(D / "t29-selected.json"), read(D / "t30-notes.json")
            )
            == frozen
        )


def test_method_dispositions_are_complete_distinct_and_cannot_override_holds():
    fn = M["screen_sources"]
    ids = {"1": ["changed"], "2": [], "3": []}
    checked = {
        "scope": "selected_methods_only",
        "records": {
            pid: {"receipt": "r", "holds": flags, "pmc": "PMC" + pid}
            for pid, flags in ids.items()
        },
    }
    gate = {
        "records": {
            pid: {
                "current": ["r"],
                "holds": flags,
                "abstract_sha256": None if pid == "2" else "x",
            }
            for pid, flags in ids.items()
        }
    }

    def run(ids):
        return fn(
            None,
            checked,
            gate,
            {
                "notes": {},
                "groups": {"review": {"pmids": ids, "basis": "x", "next_step": "y"}},
            },
        )

    assert run(["3"])["counts"] == {
        "hold": 1,
        "missing_abstract": 1,
        "abstract_screen": 1,
    }
    for invalid in ([], ["1"], ["2"], ["3", "3"], ["4"]):
        with pytest.raises(ValueError):
            run(invalid)
    with pytest.raises(ValueError, match="Missing disposition"):
        fn(None, checked, gate, {"notes": {}, "groups": {}})


def test_t32_all_articles_bound_to_their_verified_sources():
    read = M["read"]
    frozen = read(D / "t32-screen.json")
    plan = read(D / "t32-plan.json")
    checked = read(D / "t29-selected.json")
    assert not frozen["credit"] and not frozen["clinical_transfer"]
    assert frozen["counts"] == {"abstract_screen": 77, "fulltext_review": 8}
    assert frozen["records"].keys() == checked["records"].keys()
    for pid, note in read(D / "t30-sources.json")["records"].items():
        assert frozen["records"][pid]["review"] == note
    assert "Table 2.[3]" in frozen["records"]["43229610"]["review"]["text_sha256"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["screen_sources"](
                Path(cache), checked, read(D / "t29-preflight.json"), plan
            )
            == frozen
        )


def test_supplemental_pages_cannot_mask_an_unseen_study(tmp_path):
    import hashlib
    import json

    sweep = tmp_path / "sweep.json"
    sweep.write_text(json.dumps({"receipts": {}, "through": "fixture"}))
    page = tmp_path / "extra.json"
    hit = {
        "id": "a",
        "engine": "sdk",
        "pmids": ["1"],
        "sha256": hashlib.sha256(b'{"items":[]}').hexdigest(),
    }
    page.write_text(json.dumps({"a": hit}))
    (tmp_path / "hits").mkdir()
    (tmp_path / "hits" / "a.json").write_bytes(b'{"items":[]}')
    with pytest.raises(ValueError, match="Changed PMID order"):
        M["join"](tmp_path, sweep, [], additional=[page])
    with pytest.raises(ValueError, match="repeated receipt"):
        M["join"](tmp_path, sweep, [], additional=[page, page])


def test_t33_incremental_receipts_prevent_eight_repeated_lookups():
    read = M["read"]
    merged = read(D / "t33-methods.json")
    selected = read(D / "t33-selection.json")
    old = read(D / "t29-selected.json")["records"]
    assert merged["additional_receipts"] == {
        "t29-receipts.json": M["sha"](D / "t29-receipts.json")
    }
    assert len(merged["records"]) == 491
    assert M["novel_pages"](merged, "t33-new") == selected
    assert len(selected) == 21
    fresh = read(D / "t33-selected.json")
    assert len(fresh["records"]) == 418 and not fresh["credit"]
    assert not old.keys() & fresh["records"].keys()
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        files = [cache / name for name in merged["queries"]]
        sweep = D / "sweep-114-t28b.json"
        original = M["join"](cache, sweep, files)
        assert (
            sum(
                row["action"] == "collect_pubmed"
                for row in original["records"].values()
            )
            == 426
        )
        assert (
            M["join"](cache, sweep, files, additional=[D / "t29-receipts.json"])
            == merged
        )
        assert (
            M["reconcile"](
                cache,
                merged,
                selected,
                read(D / "t33-receipts.json"),
                read(D / "t33-preflight.json"),
            )
            == fresh
        )


def test_t37_replays_seven_searches_without_promoting_mentions():
    read = M["read"]
    merged = read(D / "t37-methods.json")
    selected = read(D / "t37-selection.json")
    assert len(merged["queries"]) == 7 and len(merged["records"]) == 190
    assert M["novel_pages"](merged, "t37-new") == selected
    fresh = read(D / "t37-selected.json")
    assert len(selected) == 8 and len(fresh["records"]) == 158
    assert not fresh["credit"] and not fresh["clinical_transfer"]
    assert sum(r["action"] == "hold" for r in fresh["records"].values()) == 1
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        files = [cache / name for name in merged["queries"]]
        assert M["join"](cache, D / "sweep-114-t35b.json", files) == merged
        assert (
            M["reconcile"](
                cache,
                merged,
                selected,
                read(D / "t37-receipts.json"),
                read(D / "t37-preflight.json"),
            )
            == fresh
        )
        notes = read(D / "t37-notes.json")
        assert M["trace_sources"](cache, fresh, notes) == read(D / "t37-sources.json")


@pytest.mark.parametrize(
    ("tag", "notes", "n", "pages"), [("t33", "t34", 405, 30), ("t37", "t37", 150, 10)]
)
def test_t38_pages_preserve_queries_without_requeueing_holds_or_reviews(
    tag, notes, n, pages
):
    read = M["read"]
    report = read(D / f"{tag}-methods.json")
    checked = read(D / f"{tag}-selected.json")
    gate = read(D / f"{tag}-preflight.json")
    retry = read(D / "t38-retry.json") if tag == "t37" else {}
    result = read(D / f"t38-{tag}.json")
    assert len(result["pages"]) == pages and not result["credit"]
    queue = [pid for page in result["pages"] for pid in page["pmids"]]
    assert len(queue) == len(set(queue)) == n
    assert all(0 < len(page["pmids"]) <= 20 for page in result["pages"])
    assert set(queue) == {
        pid
        for pid, row in result["records"].items()
        if row["action"] == "read_abstract"
    }
    for pid, row in result["records"].items():
        assert row["queries"] == sorted(
            key for key, q in report["queries"].items() if pid in q["pmids"]
        )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["reading_pages"](
                Path(folder),
                report,
                checked,
                gate,
                read(D / f"{notes}-notes.json"),
                retry,
            )
            == result
        )


def test_t38_holds_and_changed_pmcids_cannot_be_queued_as_timeouts(tmp_path):
    read = M["read"]
    args = (
        tmp_path,
        read(D / "t37-methods.json"),
        read(D / "t37-selected.json"),
        read(D / "t37-preflight.json"),
        {},
    )
    for pid, pmc in [("34707666", "PMC8545562"), ("31138247", "PMC1"), ("0", "PMC1")]:
        with pytest.raises(ValueError, match="retry"):
            M["reading_pages"](
                *args, {pid: {"pmc": pmc, "reason": "timeout", "next_step": "recheck"}}
            )
    result = M["reading_pages"](*args, read(D / "t38-retry.json"))
    assert result["records"]["34707666"]["action"] == "hold"
    assert result["records"]["31138247"]["action"] == "retry_xml"


def test_t39_archive_cannot_override_a_hold_or_claim_an_unrelated_receipt(tmp_path):
    read = M["read"]
    sweep = D / "sweep-114-t35b.json"
    report = read(D / "t37-methods.json")
    gate = read(D / "t37-archive-preflight.json")
    notes = read(D / "t39-archive-notes.json")
    pid = "35065599"
    gate["records"][pid]["holds"] = ["version_conflict"]
    with pytest.raises(ValueError, match="archived identity"):
        M["trace_archive"](tmp_path, sweep, report, gate, notes)
    gate["records"][pid]["holds"] = []
    notes[pid]["receipt"] = "t01-album"
    with pytest.raises(ValueError, match="archived identity"):
        M["trace_archive"](tmp_path, sweep, report, gate, notes)


def test_t39_reused_and_recovered_sources_have_no_direct_credit():
    read = M["read"]
    archive = read(D / "t39-archive-sources.json")
    assert len(archive["records"]) == 5 and not archive["credit"]
    retry = read(D / "t38-retry.json")["31138247"]
    assert (
        read(D / "t39-t37-sources.json")["records"]["31138247"]["pmc"] == retry["pmc"]
    )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert (
            M["trace_archive"](
                cache,
                D / "sweep-114-t35b.json",
                read(D / "t37-methods.json"),
                read(D / "t37-archive-preflight.json"),
                read(D / "t39-archive-notes.json"),
            )
            == archive
        )
        for tag in ("t33", "t37"):
            assert M["trace_sources"](
                cache,
                read(D / f"{tag}-selected.json"),
                read(D / f"t39-{tag}-notes.json"),
            ) == read(D / f"t39-{tag}-sources.json")


def test_t40_dosimetry_discrepancy_and_selected_page_replay():
    read = M["read"]
    merged = read(D / "t40-methods.json")
    assert len(merged["records"]) == 1092
    assert (
        sum(v["action"] == "collect_pubmed" for v in merged["records"].values()) == 964
    )
    picked = read(D / "t40-selection.json")
    assert len(M["plan"](merged, picked)) == 1
    gate = read(D / "t40-preflight.json")
    selected = read(D / "t40-selected.json")
    screen = read(D / "t40-screen.json")
    assert screen["counts"] == {"fulltext_review": 2, "abstract_screen": 18}
    assert screen["records"]["25191114"]["group"] == "different_time_window"
    assert screen["records"]["41668709"]["group"] == "switch"
    batch = read(ROOT / "src/pharmacy_mcp/data/ddi_batches/20270101-t40b.json")
    runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["check_selection"](
        gate, batch["decisions"][0]
    )
    (condition,) = batch["conditions"]
    source = screen["records"]["40182185"]["review"]
    assert condition["source_sha256"] == source["xml_sha256"]
    progress = read(D / "progress-114-t40b.json")
    assert progress["counts"]["seats"]["after"]["at_least_3"] == 313
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert (
            M["join"](
                cache, D / "sweep-114-t37b.json", [cache / k for k in merged["queries"]]
            )
            == merged
        )
        assert (
            M["reconcile"](cache, merged, picked, read(D / "t40-receipts.json"), gate)
            == selected
        )
        assert (
            M["screen_sources"](cache, selected, gate, read(D / "t40-plan.json"))
            == screen
        )
        update = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        assert (
            update["xml_hash"](
                cache / "review/PMC11965782.xml", "40182185", condition["locator"]
            )
            == condition["source_sha256"]
        )


def test_t41_floating_tables_and_abstracts_stay_bound_to_their_page():
    read = M["read"]
    gate = read(D / "t41-preflight.json")
    sources = read(D / "t41-sources.json")
    pre = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    for tag, pid in (("a", "4051157"), ("b", "33688374")):
        packet = read(
            ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-t41{tag}.json"
        )
        pre["check_selection"](gate, packet["decisions"][0])
        assert (
            packet["papers"][pid]["abstract_sha256"]
            == gate["records"][pid]["abstract_sha256"]
        )
    assert (
        packet["papers"]["33688374"]["xml_sha256"]
        == sources["records"]["33688374"]["xml_sha256"]
    )
    assert "floats-group / Table 4[4]" in sources["records"]["33688374"]["text_sha256"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        selected = read(D / "t40-selected.json")
        notes = read(D / "t41-notes.json")
        assert M["trace_sources"](cache, selected, notes) == sources
        notes["33688374"]["locations"] = {"Table 4": [4]}
        with pytest.raises(ValueError, match="ambiguous table"):
            M["trace_sources"](cache, selected, notes)


def test_t42_recovered_endpoints_are_bound_to_distinct_xml_locations():
    read = M["read"]
    gate = read(D / "t42-preflight.json")
    pre = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    locators = set()
    for tag, source in [("a", "archive"), ("ab", "t33"), ("b", "t33")]:
        batch = read(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-t42{tag}.json")
        pre["check_selection"](gate, batch["decisions"][0])
        (condition,) = batch["conditions"]
        pid = condition["pmid"]
        review = read(D / f"t42-{source}-sources.json")["records"][pid]
        assert review["xml_sha256"] == condition["source_sha256"]
        locators.add(condition["locator"])
        if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            cache = Path(folder)
            update = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
            assert (
                update["xml_hash"](
                    cache / "review" / (review["pmc"] + ".xml"),
                    pid,
                    condition["locator"],
                )
                == review["xml_sha256"]
            )
    assert len(locators) == 3
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        sweep = D / "sweep-114-t41b.json"
        report = M["join"](
            cache, sweep, [cache / n for n in read(D / "t40-methods.json")["queries"]]
        )
        assert M["trace_archive"](
            cache, sweep, report, gate, read(D / "t42-archive-notes.json")
        ) == read(D / "t42-archive-sources.json")
        assert M["trace_sources"](
            cache, read(D / "t33-selected.json"), read(D / "t42-t33-notes.json")
        ) == read(D / "t42-t33-sources.json")


def test_title_priority_deduplicates_without_discarding_ambiguous_hits(tmp_path):
    import json

    files = []
    for i, title in enumerate(["drug with or without therapy", "other version"]):
        path = tmp_path / f"{i}.json"
        hits = [
            {"pmid": str(n), "pmc_id": f"PMC{n}", "_source": "europe_pmc", "title": t}
            for n, t in enumerate(
                [title, "Drug combined with therapy", "Drugged", "Drug in rats", ""], 1
            )
        ]
        path.write_text(
            json.dumps(
                {
                    "q": 'METHODS:"drug"',
                    "oa": True,
                    "limit": 5,
                    "r": {"results": hits, "hit_count": len(hits)},
                }
            )
        )
        files.append(path)
    sweep = tmp_path / "sweep.json"
    sweep.write_text('{"through":"version","receipts":{}}')
    report = M["join"](tmp_path, sweep, files)
    queue = M["title_queue"](report, files, "page")
    assert not queue["credit"] and not queue["clinical_transfer"]
    assert queue["term_offsets"] == {"2": [[0, 4]], "4": [[0, 4]]}
    assert queue["pages"] == {
        "page-1": ["2"],
        "page-2": ["3"],
        "page-3": ["4"],
        "page-4": ["1", "5"],
    }
    assert queue["bands"]["page-4"] == "check_title"
    assert M["title_queue"](report, files[::-1], "page") == queue
    report["records"]["2"]["action"] = "hold_identity"
    assert "2" not in M["title_queue"](report, files, "page")["term_offsets"]
    report["records"]["2"]["receipts"] = {"page-2": None}
    with pytest.raises(ValueError, match="already used"):
        M["title_queue"](report, files, "page")
    files[0].write_text("{}")
    with pytest.raises(ValueError, match="Changed query"):
        M["title_queue"](report, files, "new")


def test_t45_unseen_title_pages_and_receipts():
    read = M["read"]
    report = read(D / "t45-methods.json")
    queue = read(D / "t45-queue.json")
    ids = [pid for group in queue["pages"].values() for pid in group]
    assert len(ids) == len(set(ids)) == 1047
    assert set(ids) == {
        k for k, v in report["records"].items() if v["action"] == "collect_pubmed"
    }
    assert len(report["records"]) == 1243
    assert len(M["capture_plan"](report, queue["pages"])) == len(queue["pages"])
    picked = read(D / "t45-selection.json")
    selected = read(D / "t45-selected.json")
    assert set(queue["pages"]["t45-new-1"]) <= set(selected["records"]) <= set(ids)
    assert len(selected["records"]) == 20
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        files = [cache / n for n in report["queries"]]
        assert M["join"](cache, D / "sweep-114-t42b.json", files) == report
        assert M["title_queue"](report, files, "t45-new") == queue
        assert (
            M["reconcile"](
                cache,
                report,
                picked,
                read(D / "t45-receipts.json"),
                read(D / "t45-preflight.json"),
            )
            == selected
        )
        assert M["screen_sources"](
            cache, selected, read(D / "t45-preflight.json"), read(D / "t45-plan.json")
        ) == read(D / "t45-screen.json")


def test_t46_tracer_and_add_on_trials_replay_distinct_arms():
    read = M["read"]
    source = read(D / "t46-archive-sources.json")["records"]["38088886"]
    pre = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    for tag, gate in [("a", "t46"), ("b", "t45")]:
        batch = read(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-t46{tag}.json")
        for decision in batch["decisions"]:
            pre["check_selection"](read(D / f"{gate}-preflight.json"), decision)
        for condition in batch["conditions"]:
            row = (
                source
                if tag == "a"
                else read(D / "t45-screen.json")["records"][condition["pmid"]]["review"]
            )
            assert row["xml_sha256"] == condition["source_sha256"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert (
            M["trace_archive"](
                cache,
                D / "sweep-114-t42b.json",
                read(D / "t45-methods.json"),
                read(D / "t46-preflight.json"),
                read(D / "t46-archive-notes.json"),
            )["records"]["38088886"]
            == source
        )


def test_t70_blinded_comparators_and_background_medications():
    read = M["read"]
    research = read(D / "t70-methods.json")
    sweep = D / "sweep-114-t66b.json"
    assert research["sweep_sha256"] == M["sha"](sweep)
    assert len(research["records"]) == 176
    assert (
        sum(r["action"] == "collect_pubmed" for r in research["records"].values())
        == 119
    )
    checked = read(D / "t70-checked.json")
    new = read(D / "t70-sources.json")
    old = read(D / "t70-archive-sources.json")
    assert len(new["records"]) == 13 and len(old["records"]) == 5
    assert new["records"].keys() == checked["records"].keys()
    assert not new["records"].keys() & old["records"].keys()
    assert all(
        not r["credit"] and not r["clinical_transfer"] for r in (new, old, checked)
    )
    assert "安慰劑" in old["records"]["40229541"]["limit"]
    assert "Table 2[3]" in new["records"]["35568822"]["text_sha256"]
    assert "Table 3[5]" in new["records"]["35568822"]["text_sha256"]
    assert "Table VII[3]" in new["records"]["37732030"]["text_sha256"]
    fisher = runpy.run_path(str(ROOT / "scripts/atc3_response_audit.py"))["fisher"]
    assert fisher(8, 50, 17, 50) == pytest.approx(0.063422, abs=1e-6)
    assert fisher(8, 50, 20, 50) == pytest.approx(0.013482, abs=1e-6)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        assert (
            M["join"](c, sweep, [c / name for name in research["queries"]]) == research
        )
        assert (
            M["reconcile"](
                c,
                research,
                read(D / "t70-selection.json"),
                read(D / "t70-receipts.json"),
                read(D / "t70-receipts-preflight.json"),
            )
            == checked
        )
        assert M["trace_sources"](c, checked, read(D / "t70-notes.json")) == new
        assert (
            M["trace_archive"](
                c,
                sweep,
                research,
                read(D / "t70-archive-preflight.json"),
                read(D / "t70-old-notes.json"),
            )
            == old
        )


def test_trial_metadata_deduplicates_and_separates_protocols_and_conflicts(tmp_path):
    import json

    files = []
    for i, kind in enumerate(("clinical trial", "journal article")):
        types = [
            kind,
            "Clinical Trial Protocol",
            "randomized controlled trial, veterinary",
            "preclinical trial",
            "clinical trial, phase iii",
            None,
        ]
        hits = [
            {
                "pmid": str(j),
                "pmc_id": f"PMC{j}",
                "_source": "europe_pmc",
                "pub_type": value,
                "title": "test plus control",
            }
            for j, value in enumerate(types, 1)
        ]
        path = tmp_path / f"{i}.json"
        path.write_text(
            json.dumps(
                {
                    "q": "METHODS:test",
                    "oa": True,
                    "limit": len(hits),
                    "r": {"results": hits, "hit_count": len(hits)},
                }
            )
        )
        files.append(path)
    sweep = tmp_path / "sweep.json"
    sweep.write_text('{"through":"test","receipts":{}}')
    report = M["join"](tmp_path, sweep, files)
    q = M["trial_queue"](report, files, "t")
    assert q["groups"] == {
        "conflicting_types": ["1"],
        "protocol": ["2"],
        "veterinary": ["3"],
        "other_or_missing": ["4", "6"],
        "check_population_and_arms": ["5"],
    }
    assert q["pages"] == {"t-1": ["2", "3", "5"]}
    combined = M["combined_queue"](report, files, "t")
    assert combined["held_title_matches"] == ["1"]
    assert combined["pages"] == {"t-trial-1": ["2", "3", "5"], "t-title-1": ["4", "6"]}
    assert combined["deferred"] == ["1"]
    assert not q["credit"] and (not q["clinical_transfer"])
    files[0].write_text("{}")
    with pytest.raises(ValueError, match="Changed query file"):
        M["trial_queue"](report, files, "t")


def test_t73_trial_pages_and_retraction_replay():
    read = M["read"]
    sweep = D / "sweep-114-t71b.json"
    report = read(D / "t73-methods.json")
    trials = read(D / "t73-trials.json")
    pages = read(D / "t73-selection.json")
    checked = read(D / "t73-checked.json")
    assert trials["pages"] == pages and len(pages) == 16
    assert not any(
        x["credit"] or x["clinical_transfer"] for x in (trials, report, checked)
    )
    assert trials["counts"] == {
        "check_population_and_arms": 276,
        "other_or_missing": 1185,
        "protocol": 21,
        "veterinary": 5,
    }
    assert len(report["records"]) == 1739 and len(checked["records"]) == 302
    assert checked["records"]["34545997"]["action"] == "hold"
    assert checked["records"]["34545997"]["holds"] == ["retracted"]
    assert {pid for ids in pages.values() for pid in ids} == checked["records"].keys()
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        files = [c / name for name in report["queries"]]
        assert M["join"](c, sweep, files) == report
        assert M["trial_queue"](report, files, "t73-trial") == trials
        assert (
            M["reconcile"](
                c,
                report,
                pages,
                read(D / "t73-receipts.json"),
                read(D / "t73-preflight.json"),
            )
            == checked
        )


def test_t74_xml_review_and_unread_records_replay():
    read = M["read"]
    report = read(D / "t73-methods.json")
    checked = read(D / "t73-checked.json")
    pages = read(D / "t74-reading.json")
    new = read(D / "t74-sources.json")
    old = read(D / "t74-archive-sources.json")
    assert pages["counts"] == {"fulltext_review": 9, "read_abstract": 292, "hold": 1}
    assert pages["records"]["34545997"]["action"] == "hold"
    assert "Table 2[5]" in new["records"]["37789351"]["text_sha256"]
    assert "Table 1[22]" in new["records"]["26764413"]["text_sha256"]
    assert "TABLE 4[8]" in new["records"]["34240455"]["text_sha256"]
    assert set(old["records"]) == {"27536443"}
    assert "27536443" not in checked["records"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        notes = read(D / "t74-notes.json")
        assert M["trace_sources"](c, checked, notes) == new
        assert (
            M["reading_pages"](
                c, report, checked, read(D / "t73-preflight.json"), notes, {}
            )
            == pages
        )
        assert (
            M["trace_archive"](
                c,
                D / "sweep-114-t71b.json",
                report,
                read(D / "t74-archive-preflight.json"),
                read(D / "t74-old-notes.json"),
            )
            == old
        )


def test_cached_pages_require_a_single_matching_full_text(tmp_path):
    folder = tmp_path / "review"
    folder.mkdir()
    records = {
        str(i): {"action": "collect_pubmed", "receipts": {}} for i in range(1, 24)
    }
    records["23"]["action"] = "run_preflight"
    report = {
        "records": records,
        "queries": {"search": {"pmids": {i: "PMC" + i for i in records}}},
    }
    pick = M["cached_selection"]
    assert pick(tmp_path, report, "page") == {}
    for i in range(2, 23):
        (folder / f"PMC{i}.xml").write_text(
            f'<article><front><article-meta><article-id pub-id-type="pmid">{i}</article-id><article-id pub-id-type="pmcid">PMC{i}</article-id></article-meta></front><body><p>Results</p></body></article>'
        )
    first = folder / "PMC2.xml"
    (folder / "PMC23.xml").write_bytes(first.read_bytes())
    assert pick(tmp_path, report, "page") == {
        "page-1": [str(i) for i in range(2, 22)],
        "page-2": ["22"],
    }
    raw = first.read_text()
    for invalid in (
        raw.replace(">2<", ">3<"),
        raw.replace("PMC2", "PMC3"),
        raw.replace("Results", ""),
        "<pmc-articleset>" + raw * 2 + "</pmc-articleset>",
    ):
        first.write_text(invalid)
        with pytest.raises(ValueError):
            pick(tmp_path, report, "page")


def test_t98_sources_keep_rescue_options_retractions_and_distinct_study_populations():
    read = M["read"]
    report = read(D / "t98-methods.json")
    trials = read(D / "t98-queue.json")
    selection = read(D / "t98-selection.json")
    checked = read(D / "t98-checked.json")
    notes = read(D / "t98-notes.json")
    sources = read(D / "t98-sources.json")
    pages = read(D / "t98-reading.json")
    assert len(report["records"]) == 742
    assert selection == {**trials["pages"], "t98-ler": ["30213981"]}
    assert pages["counts"] == {"fulltext_review": 8, "hold": 2, "read_abstract": 13}
    for pid in ("27567670", "37308871"):
        assert pages["records"][pid]["holds"] == ["retracted"]
        with pytest.raises(ValueError, match="Unverified study"):
            M["trace_sources"](D, checked, {pid: notes["36837424"]})
    assert not sources["credit"] and not pages["clinical_transfer"]
    assert "ergometrine" in notes["35287618"]["basis"]
    assert set(sources["records"]["30213981"]["text_sha256"]) == {
        f"body[{i}]" for i in (2, 10, 26, 28, 29)
    }
    ref = read(D / "t98ref-review.json")
    assert (
        not ref["credit"] and ref["records"]["17581601"]["state"] == "abstract_screen"
    )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        files = [c / name for name in report["queries"]]
        sweep = D / "sweep-114-t97b.json"
        assert M["join"](c, sweep, files) == report
        assert M["trial_queue"](report, files, "t98-trial") == trials
        gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["replay"]
        pre = gate(c, D / "t98-preflight.json")
        assert (
            M["reconcile"](c, report, selection, read(D / "t98-receipts.json"), pre)
            == checked
        )
        assert M["trace_sources"](c, checked, notes) == sources
        assert M["reading_pages"](c, report, checked, pre, notes, {}) == pages
        citations = runpy.run_path(str(ROOT / "scripts/atc3_citation_queue.py"))
        queue = citations["queue"](
            c,
            sweep,
            D / "t98-sources.json",
            D / "t98-refs.json",
            [D / "t98-receipts.json"],
        )
        assert queue == read(D / "t98-citations.json")
        review = gate(c, D / "t98ref-preflight.json")
        matches = citations["reconcile"](
            c, queue, read(D / "t98-pages.json"), D / "t98ref-receipts.json", review
        )
        assert matches == read(D / "t98ref-checked.json")
        assert (
            citations["screen"](
                c, queue, matches, review, pre, read(D / "t98ref-plan.json")
            )
            == ref
        )


def test_u01_species_hints_keep_background_and_switches_out_of_evidence():
    read = M["read"]
    report = read(D / "u01-methods.json")
    trials = read(D / "u01-queue.json")
    selection = read(D / "u01-selection.json")
    checked = read(D / "u01-checked.json")
    notes = read(D / "u01-notes.json")
    sources = read(D / "u01-sources.json")
    pages = read(D / "u01-reading.json")
    assert len(report["records"]) == 178
    assert pages["counts"] == {"fulltext_review": 10, "read_abstract": 41}
    assert not sources["credit"] and not pages["clinical_transfer"]
    archive = read(D / "u01-archive-sources.json")
    assert (
        not archive["credit"]
        and "5/66" in read(D / "u01-archive-notes.json")["41121365"]["limit"]
    )
    pre = read(D / "u01-preflight.json")
    assert len(pre["species_hints"]) == 10
    assert {"25794276", "39023205"} <= pre["species_hints"].keys()
    assert pre["records"]["25794276"]["action"] == "read_other"
    assert not pre["species_hints"].keys() & pre["arm_hints"].keys()
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        files = [c / name for name in report["queries"]]
        sweep = D / "sweep-114-t99b.json"
        assert M["join"](c, sweep, files) == report
        assert M["trial_queue"](report, files, "u01-trial") == trials
        gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["replay"]
        pre = gate(c, D / "u01-preflight.json")
        assert (
            M["reconcile"](c, report, selection, read(D / "u01-receipts.json"), pre)
            == checked
        )
        assert M["trace_sources"](c, checked, notes) == sources
        assert M["reading_pages"](c, report, checked, pre, notes, {}) == pages
        old = gate(c, D / "u01-archive-preflight.json")
        assert (
            M["trace_archive"](
                c, sweep, report, old, read(D / "u01-archive-notes.json")
            )
            == archive
        )


def test_numeric_cues_separate_units_endpoints_and_missing_context():
    cues = M["numeric_cues"]
    sample = {
        "abstract[1]": "Median time to progression was 5 months. Median time to progression was 7 months.",
        "body[1]": "Median time to disease progression was 7 months. Median time to progression was 5.0 months.",
        "body[2]": "Median time to progression was 14 days. Median overall survival was 12 months.",
        "body[3]": "50% (95% CI 0.3–0.7). 50% (95% CI 40%-60%). 23% (90% CI 29–62).",
    }
    assert not cues(sample)
    assert not cues({"body[1]": sample["body[1]"]})
    flags = cues({"body[1]": "12% (95% CI: 5–10%). 21% (95% CI 0.7–0.3)"})
    assert [f["reason"] for f in flags] == ["check_interval", "reversed_bounds"]


def test_u29_numeric_review_replays_five_verified_full_texts():
    def read(tag):
        return M["read"](D / f"u29-{tag}.json")

    numbers = read("numbers")
    report = read("methods")
    records = numbers["records"]
    assert numbers["scope"] == "numeric_review_only"
    assert not numbers["credit"] and not numbers["clinical_transfer"]
    assert len(report["records"]) == 258
    assert read("trials")["pages"] == read("selection")
    assert len(records) == 5 and read("reading")["counts"] == {"fulltext_review": 5}
    assert [pid for pid, row in records.items() if row["numeric_cues"]] == ["16721369"]
    scale, medians = records["16721369"]["numeric_cues"]
    assert scale["reason"] == "check_scale" and scale["location"] == "body[14]"
    assert medians["reason"] == "check_medians"
    assert [i["value"] for i in medians["items"]] == ["4.2", "5.1"]
    assert "Table 3[3]" in records["40081971"]["text_sha256"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        files = [c / name for name in report["queries"]]
        assert M["join"](c, D / "sweep-114-u28b.json", files) == report
        assert M["trial_queue"](report, files, "u29-trial") == read("trials")
        checked = M["reconcile"](
            c, report, read("selection"), read("receipts"), read("preflight")
        )
        assert checked == read("checked")
        notes = read("notes")
        assert M["trace_sources"](c, checked, notes) == read("sources")
        assert M["reading_pages"](
            c, report, checked, read("preflight"), notes, {}
        ) == read("reading")
        assert M["trace_sources"](c, checked, notes, numbers=True) == numbers
        notes["16721369"]["xml_sha256"] = "0" * 64
        with pytest.raises(ValueError, match="Changed full text"):
            M["trace_sources"](c, checked, notes, numbers=True)


def test_u42_preserve_trial_pages_then_append_new_title_matches():
    def read(tag):
        return M["read"](D / f"u42-{tag}.json")

    queue = read("queue")
    selection = read("selection")
    assert queue["pages"] == selection
    assert not queue["credit"] and not queue["clinical_transfer"]
    ids = [p for row in selection.values() for p in row]
    assert len(ids) == len(set(ids)) == 62
    assert queue["overlap"] == ["37861479"]
    assert queue["added"] == selection["u42-title-1"] and len(queue["added"]) == 4
    assert "40195960" in queue["added"]
    assert len(queue["deferred"]) == 1644 and not set(queue["deferred"]) & set(ids)
    report = read("methods")
    assert {
        p for p, row in report["records"].items() if row["action"] == "collect_pubmed"
    } == set(ids + queue["deferred"])
    assert report["records"]["31889141"]["action"] == "verify_pmcid"
    assert read("reading")["counts"] == {"read_abstract": 49, "fulltext_review": 13}
    assert set(read("sources")["records"]) == set(read("notes"))
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        files = [cache / name for name in report["queries"]]
        assert M["join"](cache, D / "sweep-114-u41b.json", files) == report
        assert M["combined_queue"](report, files[::-1], "u42") == queue
        pre = read("preflight")
        checked = M["reconcile"](cache, report, selection, read("receipts"), pre)
        assert checked == read("checked")
        assert M["trace_sources"](cache, checked, read("notes")) == read("sources")
        assert M["reading_pages"](
            cache, report, checked, pre, read("notes"), {}
        ) == read("reading")


def test_u43_finish_remaining_passages_without_promoting_iron_conflicts():
    def read(tag):
        return M["read"](D / f"{tag}.json")

    extra = read("u43-notes")
    prior = read("u42-notes")
    groups = read("u43-groups")
    ids = [pid for group in groups["groups"].values() for pid in group]
    assert not prior.keys() & extra.keys()
    assert len(ids) == len(extra) == 49 and set(ids) == extra.keys()
    assert groups["groups"]["identity"] == ["19500381"]
    assert read("u43-reading")["counts"] == {"fulltext_review": 62}
    assert not groups["credit"] and not groups["clinical_transfer"]
    iron = read("u43-iron")
    assert not iron["credit"] and not iron["clinical_transfer"]
    assert iron["warning"]["same_pmids"]
    assert all(r[0]["state"] == "notice" for r in iron["access"].values())
    assert len(iron["unresolved"]["pmids"]) == 5
    for pid, row in iron["records"].items():
        assert (
            row["abstract_sha256"]
            == read(row["source"] + "-preflight")["records"][pid]["abstract_sha256"]
        )
        assert row["next_step"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        checked = read("u42-checked")
        assert M["trace_sources"](cache, checked, extra) == read("u43-sources")
        assert M["reading_pages"](
            cache,
            read("u42-methods"),
            checked,
            read("u42-preflight"),
            prior | extra,
            {},
        ) == read("u43-reading")
        gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
        cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        for name, n in [("u43", 2), ("u43mmf", 1)]:
            gate["replay"](cache, D / f"{name}-preflight.json")
            assert (
                cli["replay_intake"](
                    cache / "hits", read(name + "-intake"), read(name + "-receipts")
                )["ready"]
                == n
            )
        methods = runpy.run_path(str(ROOT / "scripts/atc3_methods.py"))
        assert (
            methods["cached_responses"](
                cache / "review", [r[0]["file"] for r in iron["access"].values()]
            )
            == iron["access"]
        )
        assert M["sha"](cache / "hits/u43-iron.json") == iron["warning"]["sha256"]
        xml = cache / "review/PMC1885162.xml"
        assert M["sha"](xml) == iron["metadata_only"]["PMC1885162"]["sha256"]
        assert (
            M["_article"](xml.read_bytes(), "16995871", "PMC1885162").find("body")
            is None
        )


def test_bulk_limits_apply_to_both_pagination_and_handwritten_plans():
    rows = {
        str(10**11 + n): {"action": "collect_pubmed", "receipts": {}}
        for n in range(101)
    }
    report = {"records": rows}
    for size in (0, 101, True):
        with pytest.raises(ValueError, match="batch size"):
            M["novel_pages"](report, "pages", batch_size=size)
    pages = M["novel_pages"](report, "pages", batch_size=100)
    assert len(pages) == 2 and len(pages["pages-1"]) < 100
    assert all(len(row["q"]) <= 2048 for row in M["plan"](report, pages))
    with pytest.raises(ValueError, match="2048"):
        M["plan"](report, {"page": list(rows)[:100]})
    with pytest.raises(ValueError, match="Repeated"):
        M["plan"](report, pages | {"again": list(rows)[:1]})


def test_u44_full_deferred_set_and_id_conflict():
    read = M["read"]
    methods = read(D / "u44-methods.json")
    pages = M["novel_pages"](methods, "u44-bulk", batch_size=100)
    assert len(pages) == 17 and len(M["novel_pages"](methods, "u44-bulk")) == 83
    assert [pid for page in pages.values() for pid in page] == read(
        D / "u42-queue.json"
    )["deferred"]
    receipts = read(D / "u44-receipts.json")
    for row in M["capture_plan"](methods, pages):
        assert receipts[row["id"]] == receipts[row["id"]] | row
    pre = read(D / "u44-preflight.json")
    with pytest.raises(ValueError, match="Unexpected PubMed"):
        M["reconcile"](D, methods, pages, receipts | {"unexpected": {}}, pre)
    record = read(D / "u44-id.json")
    pid = record["pmid"]
    assert not record["credit"] and not record["clinical_transfer"]
    assert methods["records"][pid]["action"] == "verify_pmcid"
    assert read(D / "u44id-preflight.json")["records"][pid]["holds"] == [record["hold"]]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        import hashlib

        cache = Path(folder)
        assert (
            M["join"](
                cache,
                D / "sweep-114-u43b.json",
                [cache / n for n in methods["queries"]],
            )
            == methods
        )
        checked = M["reconcile"](cache, methods, pages, receipts, pre)
        assert len(checked["records"]) == 1644
        assert M["trace_sources"](cache, checked, read(D / "u44-notes.json")) == read(
            D / "u44-sources.json"
        )
        old = read(D / "screen-114.json")["FEBUXOSTAT"]
        fresh = read(D / "u44id-receipts.json")
        cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        assert (
            cli["replay_intake"](cache / "hits", read(D / "u44id-intake.json"), fresh)[
                "ready"
            ]
            == 1
        )
        assert old["id"] == record["prior"]
        before, after = [
            next(
                a
                for a in M["T"]["verified_articles"](receipt, cache)
                if a["pmid"] == pid
            )
            for receipt in (old, fresh[record["current"]])
        ]
        assert (
            before["title"] == after["title"]
            and before["doi"] == after["doi"] == record["doi"]
        )
        assert (
            not before.get("pmc_id")
            and len(before.get("abstract") or "")
            == record["prior_abstract_length"]
            == 0
        )
        assert len(after["abstract"]) == record["current_abstract_length"] == 1449
        assert (
            hashlib.sha256(after["abstract"].encode()).hexdigest()
            == record["abstract_sha256"]
        )
        pmc = record["pmcid"]
        xml = cache / "review" / (pmc + ".xml")
        assert after["pmc_id"] == pmc and M["sha"](xml) == record["xml_sha256"]
        M["_article"](xml.read_bytes(), pid, pmc)


def test_v03_methods_against_receipt_only_history():
    def read_v03(suffix):
        return M["read"](D / f"v03-{suffix}.json")

    report = read_v03("methods")
    selection = read_v03("selection")
    receipts = read_v03("receipts")
    pre = read_v03("preflight")
    expected = read_v03("checked")
    assert len(expected["records"]) == 99 and not expected["credit"]
    assert report["through"] == "20270102-u84b"
    assert report["sweep_sha256"] == pre["inputs"]["sweep-114-u93.json"]
    for patch in [
        {"through": "20270102-u93"},
        {"inputs": pre["inputs"] | {"sweep-114-u93.json": "another"}},
        {"inputs": pre["inputs"] | {"sweep-114-u84b.json": report["sweep_sha256"]}},
    ]:
        with pytest.raises(ValueError, match="Changed history"):
            M["reconcile"](D, report, selection, receipts, pre | patch)
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(base)
        files = [c / k for k in report["queries"]]
        assert M["join"](c, D / "sweep-114-u93.json", files) == report
        assert M["trial_queue"](report, files, "v03-trial") == read_v03("trials")
        assert M["reconcile"](c, report, selection, receipts, pre) == expected
        inc = runpy.run_path(str(ROOT / "scripts/atc3_intake_delta.py"))
        assert inc["extend"](
            D / "sweep-114-u93.json",
            D / "progress-114-u84b.json",
            c,
            [D / "v03-receipts.json"],
        ) == (M["read"](D / "sweep-114-v03.json"), read_v03("intake"))
    assert M["sha"](D / "sweep-114-v03.json") == read_v03("status")["sweep_sha256"]
