"""Rebuild the ATC3 ledger and reject false increases in coverage."""

import hashlib
import json
import os
import re
import runpy
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(REPO / "scripts/atc3_progress.py"))
ROOT = M["ROOT"]
READ = M["read"]


def test_evidence_counts_are_not_hit_counts_or_study_counts():
    study = {"relation": "primary_source", "design": "human_pk", "pmid": "1"}
    claim = {"pair": ["x", "y"], "studies": [study, study]}
    selected, held = M["pairs"](
        [
            claim,
            dict(claim, pair=["y", "x"]),
            dict(claim, pair=["x", "caffeine"]),
            dict(
                claim,
                pair=["x", "z"],
                studies=[
                    dict(study, design="in_vitro"),
                    dict(study, relation="case_signal"),
                ],
            ),
        ]
    )
    assert selected == {"X": {"y": ["1"]}, "Y": {"x": ["1"]}}
    assert not held
    selected, held = M["pairs"](
        [claim, dict(claim, pair=["y", "x"], signals=[{"kind": "discordant_results"}])]
    )
    assert not selected and held["X"]["y"] == ["1"]


def test_refuse_relaxation_stale_pages_or_silent_failures(tmp_path):
    for d in ("pub", "hits"):
        (tmp_path / d).mkdir()
    row = {"name": "X", "id": "x", "q": "x[ti]", "limit": 15, "engine": "sdk"}
    path = tmp_path / "hits/x.json"
    good = {
        "items": [],
        "q": "x[ti]",
        "limit": 15,
        "total": 0,
        "warnings": [],
        "observed": "2026-12-31",
    }
    for bad in (
        dict(good, q="y[ti]"),
        dict(good, total=10),
        dict(good, warnings=["unmatched phrase"]),
    ):
        path.write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            M["capture"]([row], tmp_path)
    meta = {
        "query_executed": True,
        "logical_query": "x[ti]",
        "physical_query": "x[ti]",
        "provider_mode": "auto_relax",
    }
    (tmp_path / "pub/x.json").write_text(
        json.dumps(
            {
                "search_status": {"state": "completed"},
                "source_metadata": {"pubmed": meta},
            }
        )
    )
    with pytest.raises(ValueError, match="Relaxed"):
        M["capture"]([dict(row, engine="unified_search")], tmp_path)


def test_rebuild_ledger_and_optional_local_mcp_receipts():
    ledger = READ(ROOT / "progress-114.json")
    receipts = {}
    for field, path in (("receipts", "screen-114.json"), ("follow", "follow-114.json")):
        file = ROOT / path
        assert ledger.pop(field + "_sha256") == M["sha"](file)
        rows = READ(file)
        receipts[field] = rows
        if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            assert M["capture"](M["plan"](rows), Path(cache)) == rows
    result = M["report"](receipts["receipts"], ledger["through"], receipts["follow"])
    assert ledger == result
    assert len(result["seats"]) == 459 and len(result["short_classes"]) == 59
    assert len(result["supplement"]) == 10
    assert result["counts"]["names"]["n"] == 436
    assert result["counts"]["seats"]["after"]["at_least_3"] == 16
    assert result["evidence"]["DIGOXIN"]["held"]["acarbose"] == ["12389338", "9702852"]
    assert result["seats"]["S01A-3"]["name"] == result["seats"]["J01F-3"]["name"]
    assert "check_product_version_route" in result["evidence"]["ERYTHROMYCIN"]["next"]


def test_replay_accepted_abstracts_against_local_captures():
    if not (base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")):
        pytest.skip("Optional local PubMed Search MCP captures")
    folder = Path(base) / "pub"
    for tag in ("c10a", "glycemia"):
        receipt = READ(ROOT / f"{tag}-receipts.json")
        articles = {}
        for name, stamp in receipt["captures"].items():
            p = folder / f"{name}.json"
            assert M["sha"](p) == stamp["sha256"]
            item = READ(p)
            if item["tool"] == "fetch_article_details":
                articles.update({a["pmid"]: a for a in item["articles"]})
        promoted = set()
        for path in (REPO / "src/pharmacy_mcp/data/ddi_batches").glob(
            f"20261231-{tag}*.json"
        ):
            batch = READ(path)
            for decision in batch["decisions"]:
                hits = {
                    pmid
                    for k in decision["searches"]
                    for pmid in batch["searches"][k]["pmids"]
                }
                assert {f["pmid"] for f in decision["findings"]} <= hits
            for pmid, paper in batch["papers"].items():
                assert articles[pmid]["title"] == paper["title"]
                assert (
                    hashlib.sha256(articles[pmid]["abstract"].encode()).hexdigest()
                    == paper["abstract_sha256"]
                )
                promoted.add(pmid)
        assert promoted == articles.keys() - set(receipt["unpromoted"])


def test_pk_delta_replays_and_refuses_denominator_drift():
    path = ROOT / "progress-114.json"
    previous = READ(path)
    patch = READ(ROOT / "progress-114-pk2.json")
    assert patch.pop("prior_sha256") == M["sha"](path)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = previous[field]
    assert M["delta"](previous, current) == patch
    assert len(patch["reached_three"]) == 13 and not patch["lost_three"]
    assert patch["counts"]["seats"]["after"]["at_least_3"] == 29
    assert patch["counts"]["seats"]["field_match_and_3"] == 19
    reversed_patch = M["delta"](current, previous)
    assert reversed_patch["lost_three"] == patch["reached_three"]
    current["seats"]["A02B-3"]["example_code"] = "replaced"
    with pytest.raises(ValueError, match="Seat"):
        M["delta"](previous, current)
    current["seats"].pop("A02B-3")
    with pytest.raises(ValueError, match="Denominator"):
        M["delta"](previous, current)


@pytest.mark.parametrize(
    "tag,batches,count,n_papers",
    [
        ("pk", ("pk1", "pk2"), 14, 27),
        ("q3", ("q3", "q3b"), 46, 19),
        ("r1", ("r1", "r1b"), 45, 41),
        ("r2", ("r2",), 29, 26),
        ("r3", ("r3",), 5, 7),
        ("r4", ("r4",), 24, 30),
        ("r5", ("r5", "r5b"), 10, 34),
        ("r6", ("r6",), 8, 19),
        ("r7", ("r7", "r7b"), 16, 34),
        ("r7c", ("r7c",), 2, 4),
        ("r8", ("r8", "r8b"), 28, 65),
        ("r9", ("r9", "r9b"), 37, 49),
        ("r9c", ("r9c",), 1, 2),
        ("s10", ("s10", "s10b"), 23, 53),
        ("s11", ("s11", "s11b"), 63, 38),
        ("s11c", ("s11c",), 3, 2),
        ("s12", ("s12",), 39, 29),
        ("s13", ("s13", "s13b"), 47, 26),
        ("s14", ("s14", "s14b"), 65, 30),
        ("s15", ("s15", "s15b"), 64, 30),
        ("s16", ("s16", "s16b"), 59, 28),
        ("s17", ("s17", "s17b"), 57, 19),
        ("s18", ("s18", "s18b"), 51, 14),
        ("s19", ("s19", "s19b"), 61, 12),
        ("s20", ("s20", "s20b"), 50, 6),
        ("s21", ("s21", "s21b"), 30, 14),
        ("s22", ("s22", "s22b"), 26, 16),
        ("s23", ("s23", "s23b"), 44, 14),
        ("s24", ("s24", "s24b"), 29, 10),
        ("s25", ("s25", "s25b"), 41, 14),
        ("s26", ("s26", "s26b"), 47, 10),
        ("s27", ("s27", "s27b"), 46, 15),
        ("s28", ("s28", "s28b"), 50, 13),
        ("s29", ("s29", "s29b"), 37, 15),
        ("s30", ("s30", "s30b"), 33, 8),
        ("s31", ("s31", "s31b"), 33, 9),
        ("s32", ("s32", "s32b"), 40, 10),
        ("s33", ("s33", "s33b"), 45, 11),
        ("s34", ("s34", "s34b"), 78, 13),
        ("s35", ("s35b",), 22, 1),
        ("s36", ("s36", "s36b"), 41, 15),
        ("s37", ("s37", "s37b"), 30, 4),
        ("s38", ("s38", "s38b"), 25, 11),
        ("s39", ("s39", "s39b"), 40, 18),
        ("s41", ("s41b",), 33, 4),
        ("s42", ("s42b",), 53, 8),
        ("s43", ("s43b",), 49, 9),
        ("s44", ("s44b",), 40, 6),
        ("s45", ("s45b",), 18, 1),
        ("s46", ("s46b",), 20, 1),
        ("s47", ("s47b",), 41, 6),
        ("s48", ("s48b",), 48, 7),
        ("s49", ("s49b",), 66, 3),
        ("s50", ("s50b",), 66, 2),
        ("s51", ("s51b",), 48, 2),
        ("s52", ("s52b",), 26, 7),
        ("s53", ("s53b",), 60, 2),
        ("s54", ("s54b",), 16, 2),
        ("s55", ("s55b",), 14, 2),
        ("s57", ("s57b",), 15, 5),
        ("s60", ("s60b",), 25, 4),
        ("s62", ("s62b",), 15, 6),
        ("s66", ("s66a", "s66b"), 16, 4),
        ("s68", ("s68b",), 12, 1),
        ("s70", ("s70b",), 31, 1),
    ],
)
def test_batch_receipts_and_optional_abstract_replay(tag, batches, count, n_papers):
    logs = READ(ROOT / f"{tag}-receipts.json")
    receipts = {r["id"]: r for r in logs.values()}
    assert len(receipts) == count
    if tag == "pk":
        assert not receipts["pk-chlorzoxazone"]["pmids"]
    cache = os.getenv("PHARMACY_ATC3_CAPTURE_DIR")
    if cache:
        assert M["capture"](M["plan"](logs), Path(cache)) == logs
    papers = set()
    for num in batches:
        prefix = max(r["observed"] for r in receipts.values()).replace("-", "")
        batch = READ(REPO / f"src/pharmacy_mcp/data/ddi_batches/{prefix}-{num}.json")
        papers.update(batch["papers"])
        for key, search in batch["searches"].items():
            row = receipts[key]
            assert search["query"] == row["q"]
            assert all(
                search[k] == row[k] for k in ("pmids", "observed", "limit", "total")
            )
        for decision in batch["decisions"]:
            for study in decision["findings"]:
                pmid = study["pmid"]
                key = next(
                    k for k in decision["searches"] if pmid in receipts[k]["pmids"]
                )
                if cache:
                    items = READ(Path(cache) / "hits" / f"{key}.json")["items"]
                    item = next(a for a in items if a["pmid"] == pmid)
                    assert (
                        hashlib.sha256(item["abstract"].encode()).hexdigest()
                        == batch["papers"][pmid]["abstract_sha256"]
                    )
                    paper = batch["papers"][pmid]
                    if "xml_sha256" in paper:
                        assert (
                            M["sha"](Path(cache) / "review" / (paper["pmcid"] + ".xml"))
                            == paper["xml_sha256"]
                        )
    assert len(papers) == n_papers


def test_q3_fixed_cohort_counts_include_null_results_but_exclude_model():
    path = ROOT / "progress-114.json"
    previous = READ(path)
    patch = READ(ROOT / "progress-114-q3b.json")
    assert patch.pop("prior_sha256") == M["sha"](path)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = previous[field]
    assert M["delta"](previous, current) == patch
    assert current["counts"]["seats"]["after"] == {"at_least_1": 56, "at_least_3": 38}
    assert current["counts"]["seats"]["field_match_and_3"] == 27
    assert current["counts"]["supplement"]["after"]["at_least_3"] == 8
    assert current["evidence"]["ASPIRIN"]["after"]["celecoxib"] == ["12211219"]
    assert current["evidence"]["GABAPENTIN"]["after"]["omeprazole"] == ["22240839"]


def test_r1_replay_separates_supplement_and_withholds_disputes():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-r1b.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    cur = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for key in ("receipts_sha256", "follow_sha256"):
        cur[key] = prior[key]
    assert M["delta"](prior, cur) == patch
    assert cur["counts"]["seats"]["after"] == {"at_least_1": 70, "at_least_3": 52}
    assert cur["counts"]["supplement"]["after"]["at_least_3"] == 10
    for drug, partner in (("PHENYTOIN", "sucralfate"), ("METHOTREXATE", "aspirin")):
        ref = cur["evidence"][drug]
        assert partner not in ref["after"] and len(ref["held"][partner]) >= 2
    assert cur["seats"]["D06A-2"]["name"] == cur["seats"]["J01G-1"]["name"]


def test_r2_preserves_three_partner_threshold_and_repeated_names():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-r2.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    cur = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for key in ("receipts_sha256", "follow_sha256"):
        cur[key] = prior[key]
    assert M["delta"](prior, cur) == patch
    assert cur["counts"]["seats"]["after"] == {"at_least_1": 77, "at_least_3": 61}
    assert cur["counts"]["names"]["after"]["at_least_3"] == 57
    assert cur["counts"]["seats"]["field_match_and_3"] == 36
    assert (
        cur["seats"]["A01A-2"]["name"]
        == cur["seats"]["H02A-2"]["name"]
        == "DEXAMETHASONE"
    )
    assert cur["seats"]["N05C-1"]["identity"] == "permit_not_unique"


def test_r3_counts_two_lidocaine_seats_and_rejects_title_only_noscapine():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-r3.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    cur = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for key in ("receipts_sha256", "follow_sha256"):
        cur[key] = prior[key]
    assert M["delta"](prior, cur) == patch
    assert cur["counts"]["seats"]["after"] == {"at_least_1": 77, "at_least_3": 66}
    assert cur["counts"]["names"]["after"]["at_least_3"] == 61
    assert cur["counts"]["seats"]["field_match_and_3"] == 39
    assert (
        cur["seats"]["D04A-2"]["name"] == cur["seats"]["N01B-1"]["name"] == "LIDOCAINE"
    )
    assert set(cur["evidence"]["NOSCAPINE"]["after"]) == {"losartan", "omeprazole"}
    gap = READ(ROOT / "r3-noscapine-review.json")
    receipts = ROOT / "r3-receipts.json"
    assert gap["receipts_sha256"] == M["sha"](receipts)
    assert len(gap["withheld"]) == 3 and gap["next_step"]
    for pid, row in gap["withheld"].items():
        assert pid in READ(receipts)[gap["search"]]["pmids"]
        assert row["response"] == "access_notice"
        if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            path = Path(cache) / "review" / f"full-{pid}.json"
            assert M["sha"](path) == row["sha256"]
            assert READ(path)["content"].startswith(
                "Not available for public API users"
            )


def test_r4_replays_fixed_cohort_and_excludes_different_endpoints():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-r4.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    cur = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for key in ("receipts_sha256", "follow_sha256"):
        cur[key] = prior[key]
    assert M["delta"](prior, cur) == patch
    assert cur["counts"]["seats"]["after"] == {"at_least_1": 89, "at_least_3": 79}
    assert cur["counts"]["names"]["after"]["at_least_3"] == 72
    assert cur["counts"]["seats"]["field_match_and_3"] == 49
    assert "simvastatin" not in cur["evidence"]["AMLODIPINE"]["after"]
    assert (
        cur["seats"]["D11A-2"]["name"] == cur["seats"]["L04A-1"]["name"] == "TACROLIMUS"
    )
    receipts = READ(ROOT / "r4-receipts.json")
    old = READ(ROOT / "r2-receipts.json")
    assert len(receipts.keys() & old.keys()) == 6
    for key in receipts.keys() & old.keys():
        assert receipts[key] == old[key]


def test_r5b_replays_screened_receipts_and_excludes_conflicting_pairs():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-r5b.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    screen = READ(ROOT / "screen-114.json")
    cur = M["report"](screen, patch["through"], READ(ROOT / "follow-114.json"))
    for key in ("receipts_sha256", "follow_sha256"):
        cur[key] = prior[key]
    assert M["delta"](prior, cur) == patch
    assert cur["counts"]["seats"]["after"] == {"at_least_1": 103, "at_least_3": 92}
    assert cur["counts"]["names"]["after"]["at_least_3"] == 82
    assert cur["counts"]["seats"]["field_match_and_3"] == 57
    for name, receipt in READ(ROOT / "r5-receipts.json").items():
        assert screen[name] == receipt
    for name, partner, ids in [
        ("METRONIDAZOLE", "phenytoin", ["3360972", "3979002"]),
        ("BUMETANIDE", "metolazone", ["3981464", "4031114"]),
        ("BUMETANIDE", "probenecid", ["6641097", "7338575"]),
    ]:
        assert cur["evidence"][name]["held"][partner] == ids
        assert partner not in cur["evidence"][name]["after"]
    assert "magnesium hydroxide" not in cur["evidence"]["FLURBIPROFEN"]["after"]
    assert "fentanyl" not in cur["evidence"]["FLURBIPROFEN"]["after"]


def test_r6_direct_counts_preserve_the_cohort_and_exclude_comparator_drugs():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-r6.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    screen = READ(ROOT / "screen-114.json")
    current = M["report"](screen, patch["through"], READ(ROOT / "follow-114.json"))
    for key in ("receipts_sha256", "follow_sha256"):
        current[key] = prior[key]
    assert M["delta"](prior, current) == patch
    assert current["counts"]["seats"]["after"] == {"at_least_1": 112, "at_least_3": 100}
    assert current["counts"]["names"]["after"]["at_least_3"] == 89
    assert current["counts"]["seats"]["field_match_and_3"] == 64
    for name, receipt in READ(ROOT / "r6-receipts.json").items():
        assert screen[name] == receipt
    assert "amoxicillin" not in current["evidence"]["DICLOXACILLIN"]["after"]
    assert "metoclopramide" not in current["evidence"]["DOMPERIDONE"]["after"]
    assert "estradiol" not in current["evidence"]["DIENOGEST"]["after"]
    assert (
        current["seats"]["J01B-2"]["after"] == current["seats"]["S01A-2"]["after"] == 4
    )


def test_r7b_replay_excludes_conflicts_and_unmeasured_combinations():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-r7b.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for k in ("receipts_sha256", "follow_sha256"):
        current[k] = prior[k]
    assert M["delta"](prior, current) == patch
    assert current["counts"]["seats"]["after"] == {"at_least_1": 119, "at_least_3": 111}
    assert current["counts"]["names"]["after"]["at_least_3"] == 98
    assert current["counts"]["seats"]["field_match_and_3"] == 72
    evidence = current["evidence"]
    for name, partner, studies in [
        ("CHLORAMPHENICOL", "acetaminophen", ["2713219", "3789791", "4009329"]),
        ("DOCETAXEL", "ketoconazole", ["14584067", "17256132", "20430905"]),
    ]:
        assert evidence[name]["held"][partner] == studies
        assert partner not in evidence[name]["after"]
    assert evidence["SPIRONOLACTONE"]["after"]["digoxin"] == ["679595"]
    assert "magnesium hydroxide" not in evidence["RIOCIGUAT"]["after"]
    assert "amisulpride" not in evidence["PRAMIPEXOLE"]["after"]
    assert "chloramphenicol" not in evidence["ACETAMINOPHEN"]["after"]


def test_docetaxel_recheck_adds_studies_without_inflating_direct_counts():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    old = READ(ROOT / "progress-114-r7b.json")
    new = READ(ROOT / "progress-114-r7c.json")
    assert new.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), new["through"], READ(ROOT / "follow-114.json")
    )
    for k in ("receipts_sha256", "follow_sha256"):
        current[k] = prior[k]
    assert M["delta"](prior, current) == new
    assert old["counts"] == new["counts"]
    assert len(new["evidence"]["DOCETAXEL"]["held"]["ketoconazole"]) == 7
    assert "ketoconazole" not in new["evidence"]["DOCETAXEL"]["after"]


def test_r8_replay_holds_dose_and_case_signals_and_counts_each_partner_once():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-r8b.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = prior[field]
    assert M["delta"](prior, current) == patch
    seats = current["counts"]["seats"]
    assert seats["after"] == {"at_least_1": 135, "at_least_3": 128}
    assert seats["field_match_and_3"] == 85
    assert current["counts"]["names"]["after"]["at_least_3"] == 115
    evidence = current["evidence"]
    for name, partner, studies in [
        ("LEVOFLOXACIN", "warfarin", ["12243605", "8973996"]),
        ("LEVOFLOXACIN", "theophylline", ["11408986", "9378847"]),
        ("PROPAFENONE", "digoxin", ["2708548", "2911842", "3732716"]),
        ("FAMOTIDINE", "theophylline", ["3168576", "7657856", "8462230"]),
        ("DOXAZOSIN", "tadalafil", ["15540759", "17906163"]),
    ]:
        assert evidence[name]["held"][partner] == studies
        assert partner not in evidence[name]["after"]
    assert evidence["COLCHICINE"]["after"]["clarithromycin"] == ["21480191"]
    assert evidence["LEVETIRACETAM"]["after"]["valproate"] == ["15823510", "17651416"]
    assert len(evidence["SILODOSIN"]["after"]) == 2


def test_r9_replay_excludes_esters_surveillance_and_mixed_endpoints():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-r9b.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = prior[field]
    assert M["delta"](prior, current) == patch
    seats = current["counts"]["seats"]
    assert seats["after"] == {"at_least_1": 152, "at_least_3": 140}
    assert seats["field_match_and_3"] == 90
    assert current["counts"]["names"]["after"]["at_least_3"] == 126
    evidence = current["evidence"]
    assert not evidence["ESTRADIOL"]["after"]
    assert not evidence["VANCOMYCIN"]["after"]
    assert evidence["SULFAMETHOXAZOLE"]["after"] == {"fluconazole": ["8653996"]}
    assert len(evidence["PSEUDOEPHEDRINE HCL"]["after"]) == 2
    assert evidence["AMOXICILLIN"]["held"]["ranitidine"] == [
        "2610502",
        "35609024",
        "8540720",
    ]
    assert "ranitidine" not in evidence["AMOXICILLIN"]["after"]
    assert evidence["ISOSORBIDE MONONITRATE"]["after"]["sildenafil"] == ["10898408"]
    assert "sildenafil" not in evidence["ISOSORBIDE DINITRATE"]["after"]


def test_r9c_discards_a_previously_direct_pair_after_the_route_recheck():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    old = READ(ROOT / "progress-114-r9b.json")
    new = READ(ROOT / "progress-114-r9c.json")
    assert new.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), new["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = prior[field]
    assert M["delta"](prior, current) == new
    assert old["counts"] == new["counts"]
    for name, partner in (("VERAPAMIL", "doxorubicin"), ("DOXORUBICIN", "verapamil")):
        assert old["evidence"][name]["after"][partner] == ["7819028"]
        assert partner not in current["evidence"][name]["after"]
        assert current["evidence"][name]["held"][partner] == ["3026675", "7819028"]


def test_s10_preserves_study_comparators_and_holds_inconsistent_pairs():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-s10b.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = prior[field]
    assert M["delta"](prior, current) == patch
    seats = current["counts"]["seats"]
    assert seats["n"] == 459 and seats["field_match_and_3"] == 96
    assert seats["after"] == {"at_least_1": 172, "at_least_3": 148}
    evidence = current["evidence"]
    for name, partner, pmids in (
        ("PACLITAXEL", "gemcitabine", ["10561275", "12721761"]),
        ("CYCLOPHOSPHAMIDE", "aprepitant", ["21415280", "22245954"]),
        ("AMILORIDE", "lithium", ["3138131", "3690979"]),
    ):
        assert evidence[name]["held"][partner] == pmids
        assert partner not in evidence[name]["after"]
    assert "clopidogrel" not in evidence["PACLITAXEL"]["after"]
    assert evidence["TENOFOVIR ALAFENAMIDE"]["after"] == {"rifampin": ["30815689"]}
    assert evidence["AZATHIOPRINE"]["after"] == {}
    assert evidence["CLINDAMYCIN"]["after"]["rifampin"] == ["33915288", "37302771"]
    assert "rifampin" not in evidence["CLINDAMYCIN (PHOSPHATE)"]["after"]


def test_s11_partner_threshold_uses_direct_studies_and_withholds_regimen_differences():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-s11b.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = prior[field]
    assert M["delta"](prior, current) == patch
    seats = current["counts"]["seats"]
    assert seats["n"] == 459 and seats["field_match_and_3"] == 103
    assert seats["after"] == {"at_least_1": 180, "at_least_3": 157}
    evidence = current["evidence"]
    for name, partner, pmids in (
        ("FOLIC ACID", "phenytoin", ["6659012", "7860949"]),
        ("FLUOROURACIL", "oxaliplatin", ["11935216", "15229463"]),
    ):
        assert partner not in evidence[name]["after"]
        assert evidence[name]["held"][partner] == pmids
    assert "warfarin" not in evidence["TORSEMIDE"]["after"]
    assert "rifabutin" not in evidence["TENOFOVIR ALAFENAMIDE"]["after"]
    assert evidence["FOLIC ACID"]["after"]["lamotrigine"] == ["26687300"]
    assert evidence["CYCLOPHOSPHAMIDE"]["after"]["ciprofloxacin"] == ["16104876"]


def test_s11c_labels_trigger_bidirectional_hold_with_different_background_diuretics():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-s11c.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = prior[field]
    assert M["delta"](prior, current) == patch
    old = READ(ROOT / "progress-114-s11b.json")
    assert old["counts"] == patch["counts"]
    for name, partner in (("AMILORIDE", "enalapril"), ("ENALAPRIL", "amiloride")):
        assert old["evidence"][name]["after"][partner] == ["2824540"]
        assert partner not in current["evidence"][name]["after"]
        assert current["evidence"][name]["held"][partner] == ["2824540", "2831788"]
    assert READ(ROOT / "s11c-receipts.json")["s11-route-nasal"]["total"] == 0


def test_s12_direct_salt_studies_exclude_model_estimates_and_herbal_partners():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-s12.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = prior[field]
    assert M["delta"](prior, current) == patch
    seats = current["counts"]["seats"]
    assert seats["n"] == 459 and seats["field_match_and_3"] == 106
    assert seats["after"] == {"at_least_1": 195, "at_least_3": 161}
    e = current["evidence"]
    assert e["PSEUDOEPHEDRINE HCL"]["after"]["linezolid"] == ["11361053"]
    assert "indomethacin" not in e["VANCOMYCIN"]["after"]
    assert set(e["OXYCODONE HCL"]["after"]) == {"ritonavir", "morphine sulphate"}
    assert "caffeine" not in e["MEXILETINE HCL"]["after"]
    assert "digoxin" not in e["NEOMYCIN"]["after"]
    assert e["NEOMYCIN (SULFATE)"]["after"]["digoxin"] == ["950089"]
    assert "minoxidil" not in e["CLONIDINE HCL"]["after"]


def test_s13_short_responses_are_not_accepted_as_negatives_or_replacements():
    rows = READ(ROOT / "s13-partial.json")
    receipts = READ(ROOT / "s13-receipts.json")
    cache = os.getenv("PHARMACY_ATC3_CAPTURE_DIR")
    M["verify_partial"](rows, receipts, Path(cache) if cache else None)
    assert {r["returned"] for r in rows} == {10, 19}
    assert receipts["s13-alendronate-absorption"]["total"] == 0
    for changed in (
        {"returned": 20},
        {"replacement": "s13-donepezil"},
        {"id": "s13-oxycodone"},
        {"id": "../invalid"},
    ):
        with pytest.raises(ValueError, match="Invalid partial"):
            M["verify_partial"]([rows[0] | changed], receipts)


def test_s13_different_administration_and_intake_are_not_direct_coverage():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-s13b.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = prior[field]
    assert M["delta"](prior, current) == patch
    seats = current["counts"]["seats"]
    assert seats["n"] == 459 and seats["field_match_and_3"] == 107
    assert seats["after"] == {"at_least_1": 200, "at_least_3": 164}
    e = current["evidence"]
    assert e["OXYCODONE HCL"]["after"]["rifampin"] == ["19417618"]
    for name, partner, pmids in (
        ("BENZBROMARONE", "allopurinol", ["3780828", "7094977"]),
        ("TORSEMIDE", "indomethacin", ["2703968", "3536531"]),
        ("ACETYLCYSTEINE", "nitroglycerin", ["2127226", "2511910", "8277075"]),
        ("ACETYLCYSTEINE", "isosorbide dinitrate", ["1714011", "1728443", "8205670"]),
    ):
        assert partner not in e[name]["after"]
        assert e[name]["held"][partner] == pmids


def test_s14_combined_symptom_results_and_disputed_ctx_do_not_promote_pairs():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-s14b.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = prior[field]
    assert M["delta"](prior, current) == patch
    seats = current["counts"]["seats"]
    assert seats["n"] == 459 and seats["field_match_and_3"] == 111
    assert seats["after"] == {"at_least_1": 204, "at_least_3": 169}
    e = current["evidence"]
    assert not e["ADAPALENE"]["after"]
    assert set(e["MOSAPRIDE"]["after"]) == {"erythromycin"}
    assert e["TERIPARATIDE"]["held"]["denosumab"] == [
        "23683600",
        "25933031",
        "27250971",
    ]
    assert len(e["FLUNITRAZEPAM"]["after"]) == 3
    assert len(e["FLUNITRAZEPAM"]["after"]["flumazenil"]) == 2
    assert "warfarin" not in e["CEFIXIME"]["after"]


def test_s15_add_on_and_mechanistic_results_do_not_promote_pairs():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-s15b.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = prior[field]
    assert M["delta"](prior, current) == patch
    seats = current["counts"]["seats"]
    assert seats["n"] == 459 and seats["field_match_and_3"] == 116
    assert seats["after"] == {"at_least_1": 212, "at_least_3": 175}
    e = current["evidence"]
    assert "rasagiline" not in e["PRAMIPEXOLE"]["after"]
    assert not {"neostigmine", "edrophonium"}.intersection(e["ATROPINE"]["after"])
    assert e["MINOXIDIL"]["after"]["tretinoin"] == ["2328551"]
    receipts = READ(ROOT / "s15-receipts.json")
    assert len(receipts) == 64
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["capture"](M["plan"](receipts), Path(cache)) == receipts
        row = M["abstract"](receipts, Path(cache), "s15-isotretinoin", "15116059")
        assert "9% decrease" in row["abstract"] and "11% decrease" in row["abstract"]


def test_abstract_preserves_inequalities_and_requires_the_original_capture(tmp_path):
    (tmp_path / "hits").mkdir()
    path = tmp_path / "hits/x.json"
    body = "p <.04, 9% decrease and P >.05"
    row = {"name": "X", "id": "x", "q": "x[ti]", "limit": 15, "engine": "sdk"}
    raw = {
        "q": row["q"],
        "limit": 15,
        "observed": "2026-12-31",
        "items": [{"pmid": "1", "abstract": body}],
        "warnings": [],
        "total": 1,
    }
    path.write_text(json.dumps(raw))
    receipts = M["capture"]([row], tmp_path)
    assert M["abstract"](receipts, tmp_path, "x", "1")["abstract"] == body
    path.write_text(json.dumps(raw).replace("9%", "19%"))
    with pytest.raises(ValueError, match="replay"):
        M["abstract"](receipts, tmp_path, "x", "1")


def test_s16_observations_add_on_and_probe_results_do_not_promote_pairs():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-s16b.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = prior[field]
    assert M["delta"](prior, current) == patch
    seats = current["counts"]["seats"]
    assert seats["n"] == 459 and seats["field_match_and_3"] == 121
    assert seats["after"] == {"at_least_1": 218, "at_least_3": 182}
    e = current["evidence"]
    assert set(e["VANCOMYCIN"]["after"]) == {
        "diphenhydramine",
        "hydroxyzine",
        "ranitidine",
    }
    assert set(e["METHOXSALEN"]["after"]) == {"theophylline", "coumarin", "nicotine"}
    assert "sildenafil" not in e["TESTOSTERONE"]["after"]
    assert "co-trimoxazole" in e["AZATHIOPRINE"]["after"]
    assert "allopurinol" not in e["AZATHIOPRINE"]["after"]
    assert e["IVERMECTIN"]["after"]["praziquantel"] == ["16271272"]


def test_s17_direct_pairs_exclude_the_clearance_model_and_unverified_salt():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-s17b.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = prior[field]
    assert M["delta"](prior, current) == patch
    seats = current["counts"]["seats"]
    assert seats["n"] == 459 and seats["field_match_and_3"] == 126
    assert seats["after"] == {"at_least_1": 221, "at_least_3": 188}
    e = current["evidence"]
    assert set(e["BEVACIZUMAB"]["after"]) == {"irinotecan", "capecitabine", "pazopanib"}
    assert "ketoconazole" not in e["TAMSULOSIN HCL"]["after"]
    assert e["GINKGO BILOBA EXTRACT"]["after"]["warfarin"] == ["22097347"]
    assert e["CETUXIMAB, CHIMERIC ANTIBODY"]["after"]["irinotecan"] == ["16051481"]


def test_s18_keep_baseline_and_exclude_case_and_conflicting_time_courses():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-s18b.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = prior[field]
    assert M["delta"](prior, current) == patch
    seats = current["counts"]["seats"]
    assert seats["n"] == 459 and seats["field_match_and_3"] == 127
    assert seats["after"] == {"at_least_1": 225, "at_least_3": 192}
    e = current["evidence"]
    assert "allopurinol" not in e["BENZBROMARONE"]["after"]
    assert e["BENZBROMARONE"]["held"]["allopurinol"] == ["3780828", "7094977"]
    assert len(e["CLOTRIMAZOLE"]["after"]) == 2
    for seat in ("A07E-1", "A07E-2", "A11G-1"):
        name = current["seats"][seat]["name"]
        assert e[name]["name_match"]["seat"] == seat and not e[name]["before"]
    assert current["counts"]["names"]["after"]["at_least_3"] == 178


def test_s18_replay_fulltext_attempts_and_distinct_xml_tables():
    import xml.etree.ElementTree as ET

    p = ROOT / "s18-receipts.json"
    log = READ(ROOT / "s18-access.json")
    assert M["sha"](p) == log["receipts_sha256"]
    receipts = READ(p)
    batch = READ(REPO / "src/pharmacy_mcp/data/ddi_batches/20261231-s18.json")
    for pid, detail in {**log["papers"], **log["xml"]}.items():
        assert pid in receipts[detail["search"]]["pmids"]
        if "tables" in detail:
            assert detail["xml_sha256"] == batch["papers"][pid]["xml_sha256"]
        else:
            assert detail["limits"] and detail["next_step"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        root = Path(cache) / "review"
        for pid, detail in log["papers"].items():
            assert (
                M["sha"](root / f"full-{pid}.json")
                == detail["fulltext_request"]["sha256"]
            )
        doc = ET.parse(root / "PMC4029757.xml")
        tables = {v.findtext("label"): v for v in doc.findall("./body//table-wrap")}
        rows = [
            x["findings"][0]
            for x in batch["decisions"]
            if x["findings"][0]["pmid"] == "24868146"
        ]
        assert len(rows) == 4
        for row in rows:
            table = tables[row["locator"]]
            text = " ".join(table.itertext())
            data = row["measurements"]
            for metric in ("cmax", "auc"):
                point, lo, hi = (data[metric + "_" + k] for k in ("ratio", "lo", "hi"))
                ratios = re.findall(r"(\d+\.\d+) \((\d+\.\d+), (\d+\.\d+)\)", text)
                assert (point, lo, hi) in [tuple(map(float, v)) for v in ratios]


def test_s19_preserve_seats_and_exclude_supplemental_observations():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-s19b.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = prior[field]
    assert M["delta"](prior, current) == patch
    seats = current["counts"]["seats"]
    assert seats["n"] == 459 and seats["field_match_and_3"] == 129
    assert seats["after"] == {"at_least_1": 230, "at_least_3": 195}
    e = current["evidence"]
    assert e["GLUCAGON"]["after"] == {
        "propranolol": ["3019152"],
        "esmolol": ["33103603"],
        "metoprolol": ["11079278"],
    }
    smx = e["SULFAMETHOXAZOLE"]["after"]
    assert len(smx) == 5 and smx["rifabutin"] == smx["clarithromycin"] == ["15470330"]
    assert current["counts"]["names"]["after"]["at_least_3"] == 180
    assert current["counts"]["supplement"]["after"]["at_least_3"] == 10


def test_s19_salt_requests_leave_unverified_formulations_open():
    log = READ(ROOT / "s19-access.json")["papers"]
    assert len(log) == 13
    assert {p for p, d in log.items() if d["result"] == "xml"} == {
        "29171020",
        "29870591",
    }
    for pid, d in log.items():
        assert d["limits"] and d["next_step"]
        if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            source = Path(cache) / "hits" / (d["search"] + ".json")
            assert M["sha"](source) == d["search_sha256"]
            assert any(
                i["pmid"] == pid and i["pmc_id"] == d["pmcid"]
                for i in READ(source)["items"]
            )
            if d["result"] == "xml":
                assert (
                    M["sha"](Path(cache) / "review" / (d["pmcid"] + ".xml"))
                    == d["xml_sha256"]
                )


def test_s20_hold_simvastatin_and_replay_two_original_tables():
    import xml.etree.ElementTree as ET

    patch = READ(ROOT / "progress-114-s20b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 231, "at_least_3": 198}
    assert patch["counts"]["seats"]["field_match_and_3"] == 131
    e = patch["evidence"]
    im = e["IMATINIB MESYLATE"]
    assert set(im["after"]) == {"acetaminophen", "ketoconazole", "rifampin"}
    assert im["held"] == {"simvastatin": ["14612892"]}
    assert e["TAMSULOSIN HCL"]["after"]["mirabegron"] == ["24755125"]
    assert e["OXYTOCIN"]["after"]["calcium chloride"] == ["25935422"]
    receipt = ROOT / "s20-receipts.json"
    log = READ(ROOT / "s20-access.json")
    assert M["sha"](receipt) == log["receipts_sha256"]
    for pid, row in log["unavailable"].items():
        assert (
            pid in READ(receipt)[row["search"]]["pmids"]
            and row["reason"]
            and row["next_step"]
        )
    batch = READ(REPO / "src/pharmacy_mcp/data/ddi_batches/20261231-s20b.json")
    digest = batch["papers"]["14612892"]["xml_sha256"]
    assert digest == log["papers"]["14612892"]["xml_sha256"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        path = Path(cache) / "review/PMC2394453.xml"
        assert M["sha"](path) == digest
        root = ET.parse(path)
        for number, study in enumerate(batch["decisions"][0]["findings"], 2):
            table = root.find(f".//table-wrap[@id='tbl{number}']")
            assert table is not None and study["locator"].startswith(
                table.findtext("label")
            )
            values = study["measurements"]
            for key in [
                "cmax_with_ng_ml",
                "cmax_alone_ng_ml",
                "auc_inf_with_ng_h_ml",
                "auc_inf_alone_ng_h_ml",
            ]:
                assert str(values[key]) + "±" in "".join(table.itertext())


def test_s21_replay_ingredient_delta_and_separate_registration_matches():
    base = ROOT / "progress-114.json"
    prior = READ(base)
    patch = READ(ROOT / "progress-114-s21b.json")
    assert patch.pop("prior_sha256") == M["sha"](base)
    current = M["report"](
        READ(ROOT / "screen-114.json"), patch["through"], READ(ROOT / "follow-114.json")
    )
    for field in ("receipts_sha256", "follow_sha256"):
        current[field] = prior[field]
    assert M["delta"](prior, current) == patch
    counts = current["counts"]
    assert counts["seats"]["after"] == {"at_least_1": 232, "at_least_3": 202}
    assert counts["seats"]["field_match_and_3"] == 134
    assert counts["names"]["after"]["at_least_3"] == 187
    assert counts["supplement"]["after"]["at_least_3"] == 10
    assert current["evidence"]["PROGESTERONE"]["after"]["triazolam"] == ["7714225"]


def test_s22_conflicts_not_counted_as_third_partners():
    patch = READ(ROOT / "progress-114-s22b.json")
    seats = patch["counts"]["seats"]
    assert seats["after"] == {"at_least_1": 238, "at_least_3": 204}
    assert seats["field_match_and_3"] == 136
    assert patch["counts"]["names"]["after"]["at_least_3"] == 189
    assert patch["counts"]["supplement"]["after"]["at_least_3"] == 10
    evidence = patch["evidence"]
    for drug, partner in [
        ("MOSAPRIDE", "omeprazole"),
        ("CALCIUM GLUCONATE", "verapamil"),
    ]:
        assert partner in evidence[drug]["held"] and len(evidence[drug]["after"]) == 2
    assert evidence["NEOMYCIN"]["after"]["metronidazole"] == ["115830"]
    assert set(evidence["EPLERENONE"]["after"]) == {
        "ramipril",
        "dapagliflozin",
        "cinacalcet",
    }


def test_s23_intake_separates_warning_from_valid_zero_and_replays_all_accepted():
    report = READ(ROOT / "s23-intake.json")
    receipts = READ(ROOT / "s23-receipts.json")
    assert {k: r["sha256"] for k, r in receipts.items()} == report["ready"]
    assert len(report["excluded"]) == 1
    issue = report["excluded"]["s23-tiotropium-rescue"]
    assert issue["reason"] == "query_warning" and issue["returned"] == 2
    assert len(receipts[issue["replacement"]]["pmids"]) == 15
    assert sum(r["total"] == 0 for r in receipts.values()) == 2
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        replay, accepted = cli["intake"](
            [*receipts.values(), issue],
            Path(cache) / "hits",
            [(issue["id"], issue["replacement"])],
        )
        assert replay == report
        assert M["capture"](accepted, Path(cache)) == receipts
    patch = READ(ROOT / "progress-114-s23b.json")
    counts = patch["counts"]
    assert counts["seats"]["after"] == {"at_least_1": 241, "at_least_3": 210}
    assert counts["seats"]["field_match_and_3"] == 141
    assert counts["names"]["after"]["at_least_3"] == 194
    assert counts["supplement"]["after"]["at_least_3"] == 10
    nico = patch["evidence"]["NICORANDIL"]["after"]
    assert len(nico) == 3 and all(v == ["15772515"] for v in nico.values())


def test_s24_triage_does_not_promote_or_drop_disputed_pairs():
    report = READ(ROOT / "s24-intake.json")
    receipts = READ(ROOT / "s24-receipts.json")
    prior = report["prior_studies"]
    assert prior["through"] == "20270101-s23b"
    assert prior["snapshot"] == READ(ROOT / "progress-114-s23b.json")["snapshot"]
    assert len(prior["matches"]) == 13
    assert (
        sum(any(a["signals"] for a in r["arms"]) for r in prior["matches"].values())
        == 9
    )
    assert prior["matches"]["3662276"]["arms"] == [
        {"pair": ["calcium gluconate", "verapamil"], "signals": ["context_difference"]}
    ]
    assert report["ready"] == {k: v["sha256"] for k, v in receipts.items()}
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        replay, plan = cli["intake"](
            list(receipts.values()), Path(cache) / "hits", [], through=prior["through"]
        )
        assert replay == report
        assert M["capture"](plan, Path(cache)) == receipts
    patch = READ(ROOT / "progress-114-s24b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 242, "at_least_3": 213}
    assert patch["counts"]["seats"]["field_match_and_3"] == 144
    assert patch["counts"]["names"]["after"]["at_least_3"] == 197
    assert patch["counts"]["supplement"]["after"]["at_least_3"] == 10
    for name, partner, pmid in [
        ("CALCIUM GLUCONATE", "verapamil", "6642762"),
        ("ACETYLCYSTEINE", "nitroglycerin", "9676716"),
    ]:
        entry = patch["evidence"][name]
        assert pmid in entry["held"][partner] and partner not in entry["after"]


def test_s25_two_challenges_and_one_add_on_do_not_reach_the_threshold():
    report = READ(ROOT / "s25-intake.json")
    receipts = READ(ROOT / "s25-receipts.json")
    prior = report["prior_studies"]
    assert prior["through"] == "20270101-s24b" and len(prior["matches"]) == 12
    assert prior["matches"]["7094972"]["arms"][0]["pair"] == [
        "d-thyroxine",
        "neomycin (sulfate)",
    ]
    assert report["ready"] == {k: r["sha256"] for k, r in receipts.items()}
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        replay, plan = cli["intake"](
            list(receipts.values()), Path(cache) / "hits", [], through=prior["through"]
        )
        assert replay == report
        assert M["capture"](plan, Path(cache)) == receipts
    patch = READ(ROOT / "progress-114-s25b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 245, "at_least_3": 218}
    assert patch["counts"]["seats"]["field_match_and_3"] == 146
    assert patch["counts"]["names"]["after"]["at_least_3"] == 202
    assert patch["counts"]["supplement"]["after"]["at_least_3"] == 10
    assert patch["evidence"]["MONTELUKAST (SODIUM)"]["after"] == {
        "mannitol": ["11371412"],
        "methacholine chloride": ["15776131"],
    }


def test_s26_replays_with_distinct_ingredients_and_repeated_routes():
    report = READ(ROOT / "s26-intake.json")
    receipts = READ(ROOT / "s26-receipts.json")
    prior = report["prior_studies"]
    assert prior["through"] == "20270101-s25b" and len(prior["matches"]) == 6
    assert report["ready"] == {k: r["sha256"] for k, r in receipts.items()}
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        replay, plan = cli["intake"](
            list(receipts.values()), Path(cache) / "hits", [], through=prior["through"]
        )
        assert replay == report
        assert M["capture"](plan, Path(cache)) == receipts
    patch = READ(ROOT / "progress-114-s26b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 251, "at_least_3": 224}
    assert patch["counts"]["seats"]["field_match_and_3"] == 148
    assert patch["counts"]["names"]["after"]["at_least_3"] == 205
    assert patch["counts"]["supplement"]["after"]["at_least_3"] == 10
    assert patch["evidence"]["MOMETASONE FUROATE"]["after"][
        "adenosine monophosphate"
    ] == ["17002709"]
    assert set(patch["evidence"]["SODIUM CHLORIDE"]["after"]) == {
        "furosemide",
        "salbutamol",
        "nedocromil sodium",
    }


def test_s27_review_details_separate_add_on_and_direct_challenge():
    report = READ(ROOT / "s27-intake.json")
    receipts = READ(ROOT / "s27-receipts.json")
    prior = report["prior_studies"]
    matches = prior["matches"]
    assert prior["through"] == "20270101-s26b" and len(matches) == 7
    assert report["ready"] == {k: r["sha256"] for k, r in receipts.items()}
    issue = report["excluded"]["s27-zinc-pk"]
    assert issue["reason"] == "query_warning" and issue["replacement"] == "s27-zinc-pk2"
    assert issue["id"] not in receipts and issue["replacement"] in receipts
    assert sum(not r["pmids"] for r in receipts.values()) == 6
    assert len(matches["11371412"]["arms"]) == 2
    assert (
        matches["10979060"]["arms"][0]["findings"][0]["design"] == "randomized_add_on"
    )
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        replay, plan = cli["intake"](
            [*receipts.values(), issue],
            Path(cache) / "hits",
            [(issue["id"], issue["replacement"])],
            through=prior["through"],
            study_details=True,
        )
        assert replay == report
        assert M["capture"](plan, Path(cache)) == receipts
    patch = READ(ROOT / "progress-114-s27b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 255, "at_least_3": 230}
    assert patch["counts"]["seats"]["field_match_and_3"] == 152
    assert patch["counts"]["names"]["after"]["at_least_3"] == 211
    assert patch["counts"]["supplement"]["after"]["at_least_3"] == 10
    assert patch["evidence"]["MONTELUKAST (SODIUM)"]["after"] == {
        "adenosine monophosphate": ["14650101"],
        "mannitol": ["11371412"],
        "methacholine chloride": ["15776131"],
    }


def test_s28_reuse_and_replacements_do_not_duplicate_binders():
    report = READ(ROOT / "s28-intake.json")
    receipts = READ(ROOT / "s28-receipts.json")
    prior = report["prior_studies"]
    assert prior["through"] == "20270101-s27b" and len(prior["matches"]) == 5
    assert len(prior["matches"]["20921291"]["arms"]) == 2
    assert report["ready"] == {k: r["sha256"] for k, r in receipts.items()}
    issues = report["excluded"]
    assert set(issues) == {"s28-triamcinolone-lidocaine", "s28-calcitriol-load"}
    assert all(
        i["reason"] == "query_warning" and i["replacement"] in receipts
        for i in issues.values()
    )
    assert sum(not r["pmids"] for r in receipts.values()) == 4
    old = "s26-triamcinolone-challenge"
    assert receipts[old] == READ(ROOT / "s26-receipts.json")[old]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        replay, plan = cli["intake"](
            [*receipts.values(), *issues.values()],
            Path(cache) / "hits",
            [(i["id"], i["replacement"]) for i in issues.values()],
            through=prior["through"],
            study_details=True,
        )
        assert replay == report
        assert M["capture"](plan, Path(cache)) == receipts
    patch = READ(ROOT / "progress-114-s28b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 261, "at_least_3": 236}
    assert patch["counts"]["seats"]["field_match_and_3"] == 154
    assert patch["counts"]["names"]["after"]["at_least_3"] == 215
    assert patch["counts"]["supplement"]["after"]["at_least_3"] == 10
    name = patch["seats"]["A11C-1"]["name"]
    assert name == patch["seats"]["D05A-2"]["name"]
    assert patch["evidence"][name]["after"] == {
        "calcitonin salmon": ["3150956"],
        "lanthanum carbonate": ["20921291"],
        "sevelamer carbonate": ["20921291"],
        "thyrotropin-releasing hormone": ["3131152"],
    }


def test_calcitriol_name_requires_both_unchanged_exemplars():
    from pharmacy_mcp.domain.models.ddi import CALCITRIOL_EXEMPLARS, CALCITRIOL_NAME
    from pharmacy_mcp.infrastructure.providers.ddi import load_graph

    graph = load_graph("20270101-s28b")
    groups = READ(ROOT / "volume-114.json")["groups"]
    ident = READ(ROOT / "identity-114.json")
    for code, changes in [
        ("AC40864100", {"permit": "wrong"}),
        ("BC23403343", {"cancelled": ["cancelled"]}),
        ("BC23403343", {"form": "軟膠囊劑"}),
        ("AC40864100", {"ingredients": ["CALCITRIOL", "OTHER"]}),
    ]:
        products = ident["exemplars"]
        changed = {"exemplars": products | {code: products[code] | changes}}
        after = {"CALCITRIOL": {"sevelamer carbonate": ["20921291"]}}
        with pytest.raises(ValueError, match="calcitriol exemplar"):
            M["align_registration"](
                graph, groups, changed, after, {}, CALCITRIOL_NAME, CALCITRIOL_EXEMPLARS
            )
        assert list(after) == ["CALCITRIOL"]


def test_s29_new_comparisons_and_prior_study_arms():
    report = READ(ROOT / "s29-intake.json")
    receipts = READ(ROOT / "s29-receipts.json")
    prior = report["prior_studies"]
    assert prior["through"] == "20270101-s28b" and len(prior["matches"]) == 14
    assert len(prior["matches"]["20080287"]["arms"]) == 2
    assert not report["excluded"] and len(receipts) == 37
    assert report["ready"] == {k: r["sha256"] for k, r in receipts.items()}
    assert sum(not r["pmids"] for r in receipts.values()) == 3
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        replay, plan = cli["intake"](
            list(receipts.values()),
            Path(cache) / "hits",
            [],
            through=prior["through"],
            study_details=True,
        )
        assert replay == report
        assert M["capture"](plan, Path(cache)) == receipts
    patch = READ(ROOT / "progress-114-s29b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 264, "at_least_3": 241}
    assert patch["counts"]["seats"]["field_match_and_3"] == 154
    assert patch["counts"]["names"]["after"]["at_least_3"] == 220
    assert patch["counts"]["supplement"]["after"]["at_least_3"] == 10
    for name, partner, held in [
        ("MOSAPRIDE", "morphine", "omeprazole"),
        ("CALCIUM GLUCONATE", "succinylcholine", "verapamil"),
    ]:
        row = patch["evidence"][name]
        assert (
            partner in row["after"] and held in row["held"] and held not in row["after"]
        )
    entry = patch["evidence"][patch["seats"]["S01G-1"]["name"]]
    assert entry["after"]["mannitol"] == ["20528598"]
    assert entry["after"]["histamine"] == ["1576060"]
    entry = patch["evidence"][patch["seats"]["G03X-2"]["name"]]
    assert entry["after"]["carbamazepine"] == ["3107168"]


def test_s30_omit_ignored_clause_and_keep_missing_captures():
    report = READ(ROOT / "s30-intake.json")
    receipts = READ(ROOT / "s30-receipts.json")
    prior = report["prior_studies"]
    assert prior["through"] == "20270101-s29b" and len(prior["matches"]) == 10
    assert report["ready"] == {k: r["sha256"] for k, r in receipts.items()}
    excluded = report["excluded"]
    assert len(excluded) == 17
    assert sum(row["reason"] == "missing_capture" for row in excluded.values()) == 3
    for row in excluded.values():
        assert row["reason"] in ("missing_capture", "query_warning")
        assert (
            row["q"].replace("before[tiab] OR ", "")
            == receipts[row["replacement"]]["q"]
        )
    assert sum(not r["pmids"] for r in receipts.values()) == 3
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        assert cli["replay_intake"](Path(cache) / "hits", report, receipts) == {
            "ready": 33,
            "zero_hits": 3,
            "excluded": 17,
            "replaced": 17,
            "prior_pmids": 10,
        }
    patch = READ(ROOT / "progress-114-s30b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 266, "at_least_3": 244}
    assert patch["counts"]["seats"]["field_match_and_3"] == 156
    assert patch["counts"]["names"]["after"]["at_least_3"] == 223
    assert patch["counts"]["supplement"]["after"]["at_least_3"] == 10
    row = patch["evidence"]["RALOXIFENE HYDROCHLORIDE"]["after"]
    assert row["dexamethasone"] == row["corticotropin-releasing factor"] == ["12737677"]
    assert "insulin" not in patch["evidence"]["FLUNARIZINE"]["after"]


def test_s31_shared_renal_study_has_two_arms_and_only_one_publication():
    report = READ(ROOT / "s31-intake.json")
    receipts = READ(ROOT / "s31-receipts.json")
    prior = report["prior_studies"]
    assert prior["through"] == "20270101-s30b" and len(prior["matches"]) == 4
    assert report["ready"] == {k: r["sha256"] for k, r in receipts.items()}
    previous = READ(ROOT / "s30-receipts.json")
    assert receipts["s30-hyoscine-response"] == previous["s30-hyoscine-response"]
    assert sum(not r["pmids"] for r in receipts.values()) == 4
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        assert cli["replay_intake"](Path(cache) / "hits", report, receipts) == {
            "ready": 33,
            "zero_hits": 4,
            "excluded": 0,
            "replaced": 0,
            "prior_pmids": 4,
        }
    patch = READ(ROOT / "progress-114-s31b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 268, "at_least_3": 246}
    assert patch["counts"]["seats"]["field_match_and_3"] == 157
    assert patch["counts"]["names"]["after"]["at_least_3"] == 225
    assert patch["counts"]["supplement"]["after"]["at_least_3"] == 10
    row = patch["evidence"]["PYRIDOSTIGMINE BROMIDE"]["after"]
    assert row["pirenzepine"] == row["ranitidine"] == ["8310710"]
    assert row["growth hormone-releasing hormone"] == ["3093909"]
    assert len(row) == 4
    assert "fentanyl" not in patch["evidence"]["HYOSCINE BUTYLBROMIDE"]["after"]


def test_s32_histamine_challenges_distinguish_partners_and_arms():
    report = READ(ROOT / "s32-intake.json")
    receipts = READ(ROOT / "s32-receipts.json")
    assert report["prior_studies"]["through"] == "20270101-s31b"
    assert report["ready"] == {k: r["sha256"] for k, r in receipts.items()}
    assert "s32-clobetasol-comb" not in receipts
    assert "s32-clobetasol-regimen" in receipts
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        assert cli["replay_intake"](Path(cache) / "hits", report, receipts) == {
            "ready": 40,
            "zero_hits": 10,
            "excluded": 1,
            "replaced": 1,
            "prior_pmids": 4,
        }
    patch = READ(ROOT / "progress-114-s32b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 270, "at_least_3": 247}
    assert patch["counts"]["seats"]["field_match_and_3"] == 157
    assert patch["counts"]["names"]["after"]["at_least_3"] == 226
    assert patch["counts"]["supplement"]["after"]["at_least_3"] == 10
    for name, partner in [
        ("INSULIN GLARGINE", "exenatide"),
        ("CLOBETASOL PROPIONATE", "ketoconazole"),
    ]:
        partners = patch["evidence"][name]["after"]
        assert len(partners) == 2 and partner not in partners
    row = patch["evidence"]["CHLORPHENIRAMINE MALEATE"]["after"]
    assert row["methacholine"] == ["6354023"]
    assert row["histamine"] == row["ranitidine hydrochloride"] == ["6179976"]
    assert "phenylpropanolamine" in row and len(row) == 4


def test_s33_names_and_add_on_only_are_not_additional_partners():
    report = READ(ROOT / "s33-intake.json")
    receipts = READ(ROOT / "s33-receipts.json")
    prior = READ(ROOT / "s32-receipts.json")
    doc = READ(ROOT / "s33-ingredient.json")
    assert doc["scope"] == "name_only" and doc["clinical_transfer"] is False
    assert doc["receipt_sha256"] == receipts[doc["receipt"]]["sha256"]
    assert set(doc["sources"]) == {"12556096", "16393460"}
    assert set(doc["applies_to_pmids"]) == {"11019371", "10685331"}
    assert set(doc["sources"]) <= set(receipts[doc["receipt"]]["pmids"])
    for rid in ["s32-aspart-hyal", "s32-aspart-delivery"]:
        assert receipts[rid] == prior[rid]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        assert cli["replay_intake"](Path(cache) / "hits", report, receipts) == {
            "ready": 45,
            "zero_hits": 1,
            "excluded": 0,
            "replaced": 0,
            "prior_pmids": 13,
        }
        items = READ(Path(cache) / "hits" / (doc["receipt"] + ".json"))["items"]
        for pid, row in doc["sources"].items():
            abstract = next(a["abstract"] for a in items if a["pmid"] == pid)
            assert (
                hashlib.sha256(abstract.encode()).hexdigest() == row["abstract_sha256"]
            )
            assert (
                doc["term"] in abstract.lower()
                and doc["as_reported"] in abstract.lower()
            )
    patch = READ(ROOT / "progress-114-s33b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 273, "at_least_3": 250}
    assert patch["counts"]["seats"]["field_match_and_3"] == 160
    assert patch["counts"]["names"]["after"]["at_least_3"] == 229
    assert patch["counts"]["supplement"]["after"]["at_least_3"] == 10
    assert patch["evidence"]["CEFIXIME"]["after"]["irinotecan"] == ["16446328"]
    estriol = patch["evidence"]["ESTRIOL"]["after"]
    assert set(estriol) == {
        "leuprorelin acetate",
        "ethinylestradiol",
        "phenylpropanolamine",
    }
    hormone = patch["evidence"]["LEUPRORELIN ACETATE"]["after"]
    assert (
        hormone["diethylstilbestrol diphosphate"]
        == hormone["chlormadinone acetate"]
        == ["11019371"]
    )
    assert "danazol" not in hormone
    assert len(patch["evidence"]["INSULIN ASPART"]["after"]) == 2


def test_s34_tracer_and_cellular_endpoints_do_not_imply_a_third_drug():
    receipts = READ(ROOT / "s34-receipts.json")
    report = READ(ROOT / "s34-intake.json")
    access = READ(ROOT / "s34-access.json")
    assert access["clinical_transfer"] is False
    assert (
        receipts["s29-torsemide"] == READ(ROOT / "s29-receipts.json")["s29-torsemide"]
    )
    for pid, record in access["records"].items():
        receipt = receipts[record["receipt"]]
        assert record["receipt_sha256"] == receipt["sha256"] and pid in receipt["pmids"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        assert cli["replay_intake"](Path(cache) / "hits", report, receipts) == {
            "ready": 78,
            "zero_hits": 5,
            "excluded": 2,
            "replaced": 2,
            "prior_pmids": 20,
        }
        for pid, row in access["records"].items():
            items = READ(Path(cache) / "hits" / (row["receipt"] + ".json"))["items"]
            article = next(a for a in items if a["pmid"] == pid)
            assert (
                hashlib.sha256(article["abstract"].encode()).hexdigest()
                == row["abstract_sha256"]
            )
            if pid == "15592327":
                assert "torsemide (INN, torasemide)" in article["abstract"]
            if pid == "8338977":
                assert "Calcitriol" in article["mesh_terms"]
    patch = READ(ROOT / "progress-114-s34b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 275, "at_least_3": 252}
    assert patch["counts"]["seats"]["field_match_and_3"] == 161
    assert patch["counts"]["names"]["after"]["at_least_3"] == 231
    assert patch["counts"]["supplement"]["after"]["at_least_3"] == 10
    pancreatin = patch["evidence"]["PANCREATIN (PANCREAS POWDER)"]["after"]
    assert set(pancreatin) == {"cimetidine", "omeprazole", "ferrous iron"}
    assert set(patch["evidence"]["DEXTROSE"]["after"]) == {
        "lidocaine",
        "ropivacaine",
        "2-chloroprocaine",
        "tetracaine",
    }
    assert "indomethacin" in patch["evidence"]["TORSEMIDE"]["held"]
    assert "butizid" not in patch["evidence"]["TORSEMIDE"]["after"]
    assert "amiloride" not in patch["evidence"]["TRICHLORMETHIAZIDE"]["after"]


def test_s35_only_the_first_skin_probe_changes_the_threshold():
    patch = READ(ROOT / "progress-114-s35b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 275, "at_least_3": 253}
    assert patch["counts"]["seats"]["field_match_and_3"] == 161
    assert patch["counts"]["names"]["after"]["at_least_3"] == 232
    assert set(patch["evidence"]["CLOBETASOL PROPIONATE"]["after"]) == {
        "histamine",
        "codeine",
        "methyl nicotinate",
    }
    assert "indomethacin" in patch["evidence"]["TORSEMIDE"]["held"]
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        assert cli["replay_intake"](
            Path(cache) / "hits",
            READ(ROOT / "s35-intake.json"),
            READ(ROOT / "s35-receipts.json"),
        ) == {
            "ready": 22,
            "zero_hits": 0,
            "excluded": 4,
            "replaced": 4,
            "prior_pmids": 14,
        }


def test_s36_hormone_stimulation_does_not_count_discrepancies():
    patch = READ(ROOT / "progress-114-s36b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 277, "at_least_3": 254}
    assert patch["counts"]["seats"]["field_match_and_3"] == 161
    assert patch["counts"]["names"]["after"]["at_least_3"] == 233
    hcg = patch["evidence"]["GONADOTROPIN CHORIONIC"]
    assert hcg["after"].keys() == {
        "aspirin",
        "clomiphene citrate",
        "metformin",
        "tamoxifen",
    }
    assert hcg["held"].keys() == {"sulpiride", "bromocriptine", "testolactone"}
    record = READ(ROOT / "s36-access.json")
    receipts = READ(ROOT / "s36-receipts.json")
    source = receipts[record["search"]]
    assert (
        record["pmid"] in source["pmids"]
        and source["sha256"] == record["search_sha256"]
    )
    assert (
        M["sha"](ROOT / record["methods"]["source"])
        == record["methods"]["source_sha256"]
    )
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base)
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        assert cli["replay_intake"](
            cache / "hits", READ(ROOT / "s36-intake.json"), receipts
        ) == {
            "ready": 41,
            "zero_hits": 0,
            "excluded": 2,
            "replaced": 2,
            "prior_pmids": 7,
        }
        for key, name in [
            ("methods", "review/full-30571543.json"),
            ("registry", "s36-NCT00223691.json"),
            ("label", "s36-021411s046lbl.pdf"),
            ("application", "agency35/NDA021411.json"),
        ]:
            assert M["sha"](cache / name) == record[key]["sha256"]
        methods = (cache / "review/full-30571543.json").read_text()
        assert "NCT00223691" in methods and "pyridostigmine bromide 60 mg" in methods
        trial = READ(cache / "s36-NCT00223691.json")["protocolSection"]
        assert (
            trial["identificationModule"]["nctId"] == record["registry"]["registration"]
        )
        assert any(
            a["name"] == "Atomoxetine" and "Strattera" in a.get("otherNames", [])
            for a in trial["armsInterventionsModule"]["interventions"]
        )
        nda = READ(cache / "agency35/NDA021411.json")["results"][0]
        assert any(
            p["product_number"] == "003"
            and p["brand_name"] == "STRATTERA"
            and p["active_ingredients"][0]["name"]
            == record["application"]["ingredient"]
            and p["active_ingredients"][0]["strength"].startswith("EQ 18MG BASE")
            for p in nda["products"]
        )


def test_s37_carnitine_replay_counts_partners_not_endpoints():
    patch = READ(ROOT / "progress-114-s37b.json")
    counts = patch["counts"]
    assert counts["seats"]["after"] == {"at_least_1": 278, "at_least_3": 255}
    assert counts["seats"]["field_match_and_3"] == 161
    assert counts["names"]["after"]["at_least_3"] == 234
    assert patch["evidence"]["CARNITINE L-"]["after"] == {
        "insulin": ["17047160"],
        "valproate": ["9258962"],
        "levothyroxine": ["11502782"],
    }
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        assert cli["replay_intake"](
            Path(base) / "hits",
            READ(ROOT / "s37-intake.json"),
            READ(ROOT / "s37-receipts.json"),
        ) == {
            "ready": 30,
            "zero_hits": 0,
            "excluded": 1,
            "replaced": 1,
            "prior_pmids": 14,
        }


def test_s38_specific_antigen_endpoints_and_trial_provenance():
    patch = READ(ROOT / "progress-114-s38b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 280, "at_least_3": 256}
    assert patch["counts"]["seats"]["field_match_and_3"] == 162
    assert patch["counts"]["names"]["after"]["at_least_3"] == 235
    tt = patch["evidence"]["TETANUS TOXOID"]
    assert tt["after"].keys() == {
        "dupilumab",
        "tocilizumab",
        "ocrelizumab",
        "fingolimod",
    }
    assert tt["held"].keys() == {"abatacept"}
    rabies = patch["evidence"]["INACTIVATED RABIES VIRUS"]
    assert rabies["held"].keys() == {"doxycycline", "chloroquine"}
    assert rabies["after"] == {"japanese encephalitis vaccine": ["26005163"]}
    baseline = READ(ROOT / "progress-114.json")
    assert not baseline["evidence"]["EPOETIN ALFA"]["after"]
    assert "EPOETIN ALFA" not in patch["evidence"] and "B03X-3" not in patch["seats"]
    doc = READ(ROOT / "s38-access.json")
    assert not doc["clinical_transfer"]
    first, second = doc["registries"]
    assert second["randomized"] == 661
    assert first["outcomes"][3]["values"] == ["2.3", "4.96", "5.18", "6.87"]
    assert first["outcomes"][3]["n"] == [20, 23, 23, 25]
    assert first["status"] == "unresolved_timing"
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base)
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        assert cli["replay_intake"](
            cache / "hits",
            READ(ROOT / "s38-intake.json"),
            READ(ROOT / "s38-receipts.json"),
        ) == {
            "ready": 25,
            "excluded": 1,
            "replaced": 1,
            "prior_pmids": 0,
            "zero_hits": 0,
        }
        for row, file in [
            (first, "s38-NCT02564471.json"),
            (second, "s38-rabipur.raw"),
            (doc["label"], "s38-84b7a672-eeb1-4527-84ac-68196b156be2.raw"),
            (doc["followup"]["38478634"], "s38-hrig.raw"),
        ]:
            assert M["sha"](cache / file) == row["sha256"]
        for req in doc["requests"]:
            assert (
                M["sha"](cache / "review" / f"s38-full-{req['pmid']}.json")
                == req["sha256"]
            )
        for item, indices, path in [
            (first, [0, 1, 2, 3], "s38-NCT02564471.json"),
            (second, [2], "s38-rabipur.raw"),
        ]:
            outcomes = READ(cache / path)["resultsSection"]["outcomeMeasuresModule"][
                "outcomeMeasures"
            ]
            for i, obs in zip(indices, item["outcomes"], strict=True):
                raw = outcomes[i]
                assert obs["groups"] == [g["title"] for g in raw["groups"]]
                assert obs["values"] == [
                    v["value"]
                    for v in raw["classes"][0]["categories"][0]["measurements"]
                ]
                assert obs["n"] == [int(v["value"]) for v in raw["denoms"][0]["counts"]]


def test_s39_does_not_score_historical_controls_or_disputed_comparisons():
    patch = READ(ROOT / "progress-114-s39b.json")
    pge = patch["evidence"]["DINOPROSTONE"]
    assert pge["after"].keys() == {"histamine", "propranolol", "salbutamol"}
    assert pge["held"].keys() == {"methacholine", "lysine acetylsalicylate"}
    leva = patch["evidence"]["LEVAMISOLE"]
    assert leva["after"].keys() == {
        "diphtheria toxoid",
        "tetanus toxoid",
        "dinitrochlorobenzene",
    }
    assert leva["held"].keys() == {"hepatitis b vaccine"}
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 282, "at_least_3": 259}
    source = READ(ROOT / "s39-access.json")
    assert not source["clinical_transfer"] and source["label"]["scope"] == "name_only"
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base)
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        assert cli["replay_intake"](
            cache / "hits",
            READ(ROOT / "s39-intake.json"),
            READ(ROOT / "s39-receipts.json"),
        ) == {
            "ready": 40,
            "excluded": 7,
            "replaced": 7,
            "zero_hits": 1,
            "prior_pmids": 13,
        }
        label = source["label"]
        assert M["sha"](cache / f"s39-{label['set_id']}.raw") == label["sha256"]
        for request in [*source["requests"], source["pramipexole"]]:
            batch = (
                "s40"
                if request["pmid"] in ("7198477", "2609140", "26239766")
                else "s39"
            )
            assert (
                M["sha"](cache / "review" / f"{batch}-full-{request['pmid']}.json")
                == request["sha256"]
            )


def test_s41_only_direct_entecavir_endpoints_score():
    patch = READ(ROOT / "progress-114-s41b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 282, "at_least_3": 260}
    assert patch["evidence"]["ENTECAVIR"]["after"].keys() == {
        "adefovir",
        "vebicorvir",
        "hydronidone",
    }
    assert len(patch["evidence"]["GRISEOFULVIN"]["after"]) == 2
    access = READ(ROOT / "s41-access.json")
    receipts = READ(ROOT / "s41-receipts.json")
    assert M["sha"](ROOT / "s41-receipts.json") == access["receipts_sha256"]
    assert M["sha"](ROOT / "s41-visits.json") == access["registry"]["visits_sha256"]
    for pid, r in access["studies"].items():
        assert r["next_step"] and all(
            pid in receipts[key]["pmids"] for key in r["searches"]
        )
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base)
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        assert cli["replay_intake"](
            cache / "hits", READ(ROOT / "s41-intake.json"), receipts
        ) == {
            "ready": 33,
            "excluded": 2,
            "replaced": 2,
            "zero_hits": 0,
            "prior_pmids": 13,
        }
        for pid, r in access["studies"].items():
            if "response_sha256" in r:
                assert (
                    M["sha"](cache / "review" / f"s41-full-{pid}.json")
                    == r["response_sha256"]
                )


def test_s42_separate_protocols_cohorts_and_observations():
    patch = READ(ROOT / "progress-114-s42b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 284, "at_least_3": 262}
    assert patch["evidence"]["RILUZOLE"]["after"] == {
        "levodopa": ["16758479"],
        "apomorphine": ["15090933"],
        "oxaliplatin": ["32607598"],
    }
    assert patch["evidence"]["RANIBIZUMAB"]["after"] == {
        "acetazolamide": ["25081290"],
        "brimonidine and timolol": ["20408074"],
        "brinzolamide": ["27905340"],
    }
    access = READ(ROOT / "s42-access.json")
    receipts = READ(ROOT / "s42-receipts.json")
    assert M["sha"](ROOT / "s42-receipts.json") == access["receipts_sha256"]
    assert {"31182448", "22832030", "23161177"} <= access["studies"].keys()
    for pid, r in access["studies"].items():
        assert (
            r["next_step"]
            and r["searches"]
            and all(pid in receipts[key]["pmids"] for key in r["searches"])
        )
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base)
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        assert cli["replay_intake"](
            cache / "hits", READ(ROOT / "s42-intake.json"), receipts
        ) == {
            "ready": 53,
            "excluded": 2,
            "replaced": 2,
            "zero_hits": 1,
            "prior_pmids": 21,
        }
        for pid, r in access["studies"].items():
            if "response_sha256" in r:
                assert (
                    M["sha"](cache / "review" / f"s42-full-{pid}.json")
                    == r["response_sha256"]
                )
            if "xml_sha256" in r:
                assert (
                    M["sha"](cache / "review" / (r["pmc"] + ".xml")) == r["xml_sha256"]
                )


def test_s43_shared_controls_and_fulltext_provenance():
    patch = READ(ROOT / "progress-114-s43b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 287, "at_least_3": 265}
    arms = patch["evidence"]["CALCIPOTRIOL"]["after"]
    assert len(arms) == 4 and len({p for refs in arms.values() for p in refs}) == 3
    assert (
        arms["clobetasone 17-butyrate"]
        == arms["betamethasone 17-valerate"]
        == ["9892908"]
    )
    assert len(patch["evidence"]["TAZAROTENE"]["after"]) == 3
    assert len(patch["evidence"]["BENOXINATE"]["after"]) == 3
    access = READ(ROOT / "s43-access.json")
    receipts = READ(ROOT / "s43-receipts.json")
    assert M["sha"](ROOT / "s43-receipts.json") == access["receipts_sha256"]
    assert {"10672874", "12920367", "27306589"} <= access["studies"].keys()
    for pid, r in access["studies"].items():
        assert (
            r["next_step"]
            and r["searches"]
            and all(pid in receipts[key]["pmids"] for key in r["searches"])
        )
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base)
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        assert cli["replay_intake"](
            cache / "hits", READ(ROOT / "s43-intake.json"), receipts
        ) == {
            "ready": 49,
            "excluded": 2,
            "replaced": 2,
            "zero_hits": 2,
            "prior_pmids": 0,
        }
        for pid, r in access["studies"].items():
            if "response_sha256" in r:
                assert (
                    M["sha"](cache / "review" / f"s43-full-{pid}.json")
                    == r["response_sha256"]
                )
            if "xml_sha256" in r:
                assert (
                    M["sha"](cache / "review" / (r["pmc"] + ".xml")) == r["xml_sha256"]
                )


def test_s44_tolerability_and_observational_boundaries():
    doc = READ(ROOT / "progress-114-s44b.json")
    assert doc["counts"]["seats"]["after"] == {"at_least_1": 289, "at_least_3": 266}
    assert doc["evidence"]["ACITRETIN"]["after"] == {"gemfibrozil": ["8615057"]}
    assert doc["evidence"]["ADAPALENE"]["after"] == {
        "clindamycin phosphate": ["17921613"],
        "benzoyl peroxide": ["19466959"],
        "nadifloxacin": ["23724808"],
    }
    assert (
        set(
            READ(REPO / "src/pharmacy_mcp/data/ddi_batches/20270101-s44b.json")[
                "papers"
            ]
        )
        <= READ(ROOT / "s44-access.json")["studies"].keys()
    )


def test_s45_one_new_partner_two_additional_provenance_records():
    doc = READ(ROOT / "progress-114-s45b.json")
    assert doc["counts"]["seats"]["after"] == {"at_least_1": 289, "at_least_3": 267}
    assert doc["counts"]["seats"]["field_match_and_3"] == 170
    identity = READ(ROOT / "s45-identity.json")
    batch = READ(REPO / "src/pharmacy_mcp/data/ddi_batches/20270101-s45b.json")
    paper = batch["papers"][identity["pmid"]]
    assert all(paper[k] == identity[k] for k in ("pmcid", "doi"))
    assert identity["prescription_lot"] is None and not identity["clinical_transfer"]
    assert len(identity["discrepancies"]) == 2
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        for filename, digest in [
            ("s45-full-20014909.json", identity["preview_sha256"]),
            ("s45-021411s029s030lbl.pdf", identity["label"]["sha256"]),
        ]:
            assert (
                hashlib.sha256(
                    (Path(cache) / "review" / filename).read_bytes()
                ).hexdigest()
                == digest
            )


def test_s46_shared_trial_adds_only_one_new_qualifying_seat():
    doc = READ(ROOT / "progress-114-s46b.json")
    assert doc["counts"]["seats"]["after"] == {"at_least_1": 289, "at_least_3": 268}
    assert doc["counts"]["seats"]["field_match_and_3"] == 171
    assert doc["counts"]["names"]["after"]["at_least_3"] == 247
    assert doc["counts"]["supplement"]["after"]["at_least_3"] == 10


def test_s47_shared_report_does_not_double_count_trials_or_add_on():
    doc = READ(ROOT / "progress-114-s47b.json")
    assert doc["counts"]["seats"]["after"] == {"at_least_1": 291, "at_least_3": 270}
    assert doc["counts"]["seats"]["field_match_and_3"] == 173
    assert doc["counts"]["names"]["after"]["at_least_3"] == 249
    assert doc["counts"]["supplement"]["after"]["at_least_3"] == 10
    batch = READ(REPO / "src/pharmacy_mcp/data/ddi_batches/20270101-s47b.json")
    assert len(batch["papers"]) == 6 and len(batch["decisions"]) == 7
    assert set(batch["papers"]) <= READ(ROOT / "s47-access.json")["studies"].keys()
    assert "28640990" not in batch["papers"]


def test_s48_conflicted_third_partner_stays_out():
    doc = READ(ROOT / "progress-114-s48b.json")
    assert doc["counts"]["seats"]["after"] == {"at_least_1": 293, "at_least_3": 270}
    assert doc["counts"]["seats"]["field_match_and_3"] == 173
    assert doc["counts"]["supplement"]["after"]["at_least_3"] == 10
    batch = READ(REPO / "src/pharmacy_mcp/data/ddi_batches/20270101-s48b.json")
    assert len(batch["papers"]) == 7 and len(batch["decisions"]) == 5
    assert set(batch["papers"]) <= READ(ROOT / "s48-access.json")["studies"].keys()


def test_s49_shared_report_and_separate_add_on():
    doc = READ(ROOT / "progress-114-s49b.json")
    assert doc["counts"]["seats"]["after"] == {"at_least_1": 293, "at_least_3": 272}
    assert doc["counts"]["seats"]["field_match_and_3"] == 175
    assert doc["counts"]["names"]["after"]["at_least_3"] == 251
    assert doc["counts"]["supplement"]["after"]["at_least_3"] == 10
    batch = READ(REPO / "src/pharmacy_mcp/data/ddi_batches/20270101-s49b.json")
    assert len(batch["papers"]) == 3 and len(batch["decisions"]) == 4
    assert set(batch["papers"]) <= READ(ROOT / "s49-access.json")["studies"].keys()
    assert set(doc["evidence"]["TRANEXAMIC ACID"]["after"]) == {
        "aspirin",
        "clopidogrel",
        "rivaroxaban",
    }
    assert "indomethacin" in doc["evidence"]["TORSEMIDE"]["held"]


def test_s51_multiple_reports_are_counted_independently_of_disputed_signals():
    patch = READ(ROOT / "progress-114-s51b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 294, "at_least_3": 273}
    assert patch["counts"]["seats"]["field_match_and_3"] == 176
    assert patch["counts"]["names"]["after"]["at_least_3"] == 252
    assert patch["counts"]["supplement"]["after"]["at_least_3"] == 10
    tri = patch["evidence"]["TRICHLORMETHIAZIDE"]
    assert tri["held"]["tolvaptan"] == ["34480075"]
    assert tri["after"]["lisinopril"] == ["9486936"]
    assert len(tri["after"]) == 3
    assert set(patch["evidence"]["BETAHISTINE"]["after"]) == {
        "selegiline",
        "olanzapine",
    }
    tables = READ(ROOT / "s51-tables.json")
    for batch, kind in (("s50", "auc"), ("s51", "urine")):
        record = tables[kind]
        data = READ(REPO / f"src/pharmacy_mcp/data/ddi_batches/20270101-{batch}b.json")
        assert (
            set(data["papers"]) <= READ(ROOT / f"{batch}-access.json")["studies"].keys()
        )
        src = data["papers"][record["pmid"]]
        assert all(src[key] == record[key] for key in ("xml_sha256", "abstract_sha256"))
    status = READ(ROOT / "s51b-status.json")
    assert status["graph"] == {
        "total": 1053,
        "seen": 1053,
        "missing": [],
        "flagged": [],
    }
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        history = runpy.run_path(str(REPO / "scripts/atc3_publication_status.py"))[
            "history"
        ]
        assert (
            history(
                Path(cache),
                ROOT / "sweep-114-s51b.json",
                [ROOT / "s50index-receipts.json"],
            )
            == status
        )


def test_s52_direct_studies_do_not_release_disputes_or_count_each_arm():
    patch = READ(ROOT / "progress-114-s52b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 295, "at_least_3": 277}
    assert patch["counts"]["seats"]["field_match_and_3"] == 180
    assert patch["counts"]["names"]["after"]["at_least_3"] == 256
    assert patch["counts"]["supplement"]["after"]["at_least_3"] == 10
    hu = patch["evidence"]["HYDROXYUREA"]
    assert "didanosine" in hu["held"] and "didanosine" not in hu["after"]
    assert hu["after"]["arginine"] == ["12902916"]
    assert patch["evidence"]["BETAHISTINE"]["after"]["cinnarizine"] == ["31420703"]
    assert len(patch["evidence"]["CINNARIZINE"]["after"]) == 4
    assert len(patch["evidence"]["MEGESTROL ACETATE"]["after"]) == 3
    data = READ(REPO / "src/pharmacy_mcp/data/ddi_batches/20270101-s52b.json")
    assert set(data["papers"]) <= READ(ROOT / "s52-access.json")["studies"].keys()
    status = READ(ROOT / "s52b-status.json")
    assert status["graph"] == {
        "total": 1060,
        "seen": 1060,
        "missing": [],
        "flagged": [],
    }
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        history = runpy.run_path(str(REPO / "scripts/atc3_publication_status.py"))[
            "history"
        ]
        assert (
            history(
                Path(cache),
                ROOT / "sweep-114-s52b.json",
                [ROOT / "s50index-receipts.json"],
            )
            == status
        )


def test_s53_iv_chemotherapy_arms_share_a_report_but_not_analytes():
    patch = READ(ROOT / "progress-114-s53b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 296, "at_least_3": 278}
    assert patch["counts"]["names"]["after"]["at_least_3"] == 257
    assert patch["counts"]["supplement"]["after"]["at_least_3"] == 10
    assert patch["evidence"]["AFLIBERCEPT"]["after"] == {
        "docetaxel": ["22790797"],
        "irinotecan": ["30657223"],
        "fluorouracil": ["30657223"],
    }
    data = READ(REPO / "src/pharmacy_mcp/data/ddi_batches/20270101-s53b.json")
    access = READ(ROOT / "s53-access.json")["studies"]
    for pid, row in data["papers"].items():
        assert row["xml_sha256"] == access[pid]["xml_sha256"]
    status = READ(ROOT / "s53b-status.json")
    assert status["graph"] == {
        "total": 1062,
        "seen": 1062,
        "missing": [],
        "flagged": [],
    }
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        history = runpy.run_path(str(REPO / "scripts/atc3_publication_status.py"))[
            "history"
        ]
        assert (
            history(
                Path(cache),
                ROOT / "sweep-114-s53b.json",
                [ROOT / "s50index-receipts.json"],
            )
            == status
        )


def test_s54_trial_records_never_credit_the_mdma_alias():
    patch = READ(ROOT / "progress-114-s54b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 296, "at_least_3": 279}
    assert patch["counts"]["seats"]["field_match_and_3"] == 181
    assert patch["evidence"]["METHYLPHENIDATE HCL"]["after"] == {
        "guanfacine": ["23519656"],
        "levodopa": ["17353373"],
        "cannabidiol": ["36467779"],
    }
    studies = READ(ROOT / "s54-trials.json")["studies"]
    data = READ(REPO / "src/pharmacy_mcp/data/ddi_batches/20270101-s54b.json")
    assert set(data["papers"]) == {
        pid for pid, r in studies.items() if r["decision"] != "hold"
    }
    for row in data["decisions"]:
        (finding,) = row["findings"]
        m = finding["measurements"]
        if finding["pmid"] == "17353373":
            assert m["completed"] == 12 and m["on_time_tapping_p"] == 0.09
        else:
            assert finding["direction"] == "reported" and m["subjects"] == 12
            for k in ["auc_inf", "cmax"]:
                assert (
                    m[k + "_ci90_upper"]
                    == float(studies["36467779"][k]["ci90"][1])
                    > 1.25
                )
    status = READ(ROOT / "s54b-status.json")
    assert status["graph"] == {
        "total": 1064,
        "seen": 1064,
        "missing": [],
        "flagged": [],
    }
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        history = runpy.run_path(str(REPO / "scripts/atc3_publication_status.py"))[
            "history"
        ]
        assert (
            history(
                Path(cache),
                ROOT / "sweep-114-s54b.json",
                [ROOT / "s50index-receipts.json"],
            )
            == status
        )


def test_repeated_studies_survive_seat_completion():
    replay = runpy.run_path(str(REPO / "scripts/atc3_recheck_delta.py"))
    report = READ(ROOT / "s68-recheck.json")
    assert report["counts"] == {
        "searches": 12,
        "hits": 266,
        "pmids": 257,
        "version_conflicts": 0,
        "repeated": 159,
        "new": 98,
    }
    assert report["credit"] is False and report["clinical_transfer"] is False
    item = report["records"]["21994424"]
    assert item["previous"] == ["s32-glargine-adj"] and item["current"] == [
        "s68-gl-acute"
    ]
    assert item["action"] == "inspect_control_and_endpoint"
    assert report["records"]["30120865"]["action"] == "quarantine"
    assert report["records"]["641749"]["action"] == "check_species"
    assert (
        replay["action"]({"title": "placebo", "abstract": "hypoglycemia"}, True)
        == "quarantine"
    )
    graph = READ(REPO / "src/pharmacy_mcp/data/ddi_batches/20270101-s68b.json")
    assert item["abstract_sha256"] == graph["papers"]["21994424"]["abstract_sha256"]
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(base)
        assert (
            replay["report"](
                ROOT / "sweep-114-s66b.json",
                ROOT / "sweep-114-s68b.json",
                ROOT / "s68b-status.json",
                cache,
            )
            == report
        )
        cli = runpy.run_path(str(REPO / "scripts/ddi_update.py"))
        receipts = ROOT / "s68-receipts.json"
        assert (
            cli["replay_intake"](
                cache / "hits", READ(ROOT / "s68-intake.json"), READ(receipts)
            )["ready"]
            == 12
        )
        access = READ(ROOT / "s68-access.json")
        notes = [
            {"pmid": pid, "basis": row["basis"], "next_step": row["next_step"]}
            for pid, row in access["studies"].items()
        ]
        assert cli["study_access"](cache / "review", receipts, "s68", notes) == access


def test_aspart_read_by_table_header_instead_of_column_index():
    import xml.etree.ElementTree as ET

    if not (cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")):
        pytest.skip("Local article XML")
    xml = Path(cache) / "review/PMC3005476.xml"
    batch = READ(REPO / "src/pharmacy_mcp/data/ddi_batches/20270101-s70b.json")
    assert M["sha"](xml) == batch["papers"]["20929990"]["xml_sha256"]
    root = ET.parse(xml)

    def values(label, field):
        (table,) = [
            t
            for t in root.findall("./body//table-wrap")
            if t.findtext("label") == label
        ]
        header, *rows = [
            ["".join(c.itertext()) for c in tr] for tr in table.findall(".//tr")
        ]
        assert len(set(header)) == len(header)
        (row,) = [r for r in rows if r[0] == field]
        return dict(zip(header[1:], row[1:], strict=True))

    baseline = values("Table 1", "n")
    dose = values("Table 2", "Insulin dose (IU)")
    episodes = values("Table 2", "Hypoglycemia [Any (%)]")
    assert baseline["NPH total"] == "183" and baseline["ASP total"] == "188"
    for row in batch["decisions"]:
        (partner,) = set(row["pair"]) - {"insulin aspart"}
        (study,) = row["findings"]
        assert study["design"] == "randomized_add_on" and not study["pathways"]
        m = study["measurements"]
        for name, key in ((partner, "add_on"), ("placebo", "shared_control")):
            arm = "ASP + " + name
            assert m[key + "_baseline_n"] == int(baseline[arm])
            assert [m[key + "_insulin_mean_iu"], m[key + "_insulin_sd_iu"]] == [
                float(v) for v in dose[arm].split(" ± ")
            ]
            assert (
                episodes[arm]
                == f"{m[key + '_any_hypoglycemia_n']:g} ({m[key + '_any_hypoglycemia_pct']:g})"
            )
