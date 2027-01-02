"""A registry hit is not exposure. Repeat searches without fabricating missing partners."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_intervention_scan.py"))
R = runpy.run_path(str(ROOT / "scripts/atc3_registry_reports.py"))
read = M["read"]


def test_only_literal_interventions_with_result_references_are_leads():
    item = {
        "identificationModule": {"nctId": "NCT00000001"},
        "armsInterventionsModule": {"interventions": [{"name": "deutetrabenazine"}]},
        "referencesModule": {"references": [{"pmid": "1", "type": "BACKGROUND"}]},
    }
    page = {"totalCount": 1, "studies": [{"protocolSection": item}]}
    extract = M["extract"]
    assert extract(page, "tetrabenazine")["expanded_only"] == ["NCT00000001"]
    item["armsInterventionsModule"]["interventions"][0]["otherNames"] = [
        "Tetrabenazine tablets"
    ]
    assert extract(page, "tetrabenazine")["missing_pmid"] == ["NCT00000001"]
    item["referencesModule"]["references"].append({"pmid": "2", "type": "DERIVED"})
    assert extract(page, "tetrabenazine")["links"] == {
        "NCT00000001": {"2": ["DERIVED"]}
    }
    with pytest.raises(ValueError, match="Truncated"):
        extract(page | {"nextPageToken": "p"}, "tetrabenazine")
    with pytest.raises(ValueError, match="repeated"):
        extract({"totalCount": 2, "studies": page["studies"] * 2}, "tetrabenazine")
    with pytest.raises(ValueError, match="literal"):
        M["request_url"]('x" OR "y')
    stable = ["a", "NCT00000001", ["DERIVED"]]
    changed = ["a", "NCT00000001", ["RESULT"]]
    assert M["changes"](
        {"1": [changed], "2": [stable], "4": [stable]},
        {"1": [stable], "2": [stable], "3": [stable]},
    ) == {"pmids": 3, "revisit": ["1", "4"], "removed": ["3"], "unchanged": 1}


def test_u34_replay_keeps_derived_references_separate_from_reviewed_arms():
    triage = D / "triage-114-u33b.json"
    selection = D / "u34-selection.json"
    scan = D / "u34-scan.json"
    receipt = D / "u34-receipts.json"
    report = read(scan)
    review = read(D / "u34-review.json")
    assert not report["credit"] and not review["clinical_transfer"]
    assert review["scan_sha256"] == M["sha"](scan) and review["receipts_sha256"] == M[
        "sha"
    ](receipt)
    assert len(report["pages"]) == 32 and report["delta"]["pmids"] == 715
    assert sum(p["total"] for p in report["pages"].values()) == 503
    for term, page in M["run"](triage, selection)["pages"].items():
        assert page.items() <= report["pages"][term].items()
    ids = set(read(receipt)["u34-result"]["pmids"])
    assert len(ids) == 22 and ids <= set(report["delta"]["revisit"])
    records = review["reviews"]
    assert len(records) == 7
    hold = records["NCT00322465"]["hold"]
    assert float(hold["estimate"]["value"]) < float(hold["estimate"]["lowerLimit"])
    for outcome in records["NCT02308124"]["outcomes"]:
        assert sum(row["denominator"] for row in outcome["groups"].values()) == 65
    for nct, row in records.items():
        assert row["pmid"] in ids and any(
            row["pmid"] in p["links"].get(nct, {}) for p in report["pages"].values()
        )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        assert M["run"](triage, selection, c) == report
        assert M["run"](triage, selection, c, scan)["delta"]["unchanged"] == 715
        assert (
            M["sha"](c / "hits/u34-result.json")
            == read(receipt)["u34-result"]["sha256"]
        )
        for nct, row in records.items():
            path, log, url = R["registry_capture"](c, "u34", nct, row["sha256"])
            assert log["observed"] == row["observed"] and url == row["url"]
            trial = read(path)
            protocol = trial["protocolSection"]
            assert protocol["identificationModule"]["nctId"] == nct
            assert protocol["designModule"]["enrollmentInfo"] == row["enrollment"]
            for out in row.get("outcomes", []):
                assert R["outcome_slice"](trial, out["selection"]) == out["groups"]
            if "hold" in row:
                measures = trial["resultsSection"]["outcomeMeasuresModule"][
                    "outcomeMeasures"
                ]
                (raw,) = [m for m in measures if m["title"] == hold["title"]]
                assert raw["unitOfMeasure"] == hold["unit"]
                gid = hold["denominator"]["groupId"]
                assert {"id": gid, "title": hold["group"]}.items() <= next(
                    g for g in raw["groups"] if g["id"] == gid
                ).items()
                assert hold["denominator"] in raw["denoms"][0]["counts"]
                assert (
                    hold["estimate"]["groupId"] == gid
                    and hold["estimate"]
                    in raw["classes"][0]["categories"][0]["measurements"]
                )


def test_posted_results_track_missing_pmids_and_expansion_independently():
    nct = "NCT12345678"
    section = {
        "identificationModule": {"nctId": nct},
        "statusModule": {"lastUpdatePostDateStruct": {"date": "2026-10-09"}},
        "armsInterventionsModule": {"interventions": [{"name": "AD504"}]},
    }
    study = {"hasResults": True, "protocolSection": section}
    data = {"studies": [study], "totalCount": 1}
    scan = M["extract"]
    row = scan(data, "trazodone", posted=True)
    assert row["expanded_only"] == [nct] and row["links"] == {}
    assert not row["posted"][nct]["linked"]
    section["referencesModule"] = {"references": [{"pmid": "42", "type": "DERIVED"}]}
    new = scan(data, "trazodone", posted=True)
    assert new["links"] == {} and new["posted"][nct]["linked"]
    delta = M["trial_changes"]({"t": new}, {"t": row})
    assert delta["changed"] == [nct] and not delta["without_result_pmid"]
    assert M["trial_changes"]({}, {"t": row})["removed"] == [nct]
    assert M["trial_changes"]({"a": row, "b": row}, {})["unique_trials"] == 1
    study["hasResults"] = False
    with pytest.raises(ValueError, match="posted"):
        scan(data, "trazodone", posted=True)


def test_u79_posted_trials_and_reference_pages_replay_without_credit():
    triage = D / "triage-114-u75b.json"
    scan = D / "u79-scan.json"
    selection = D / "u79-selection.json"
    report = read(scan)
    assert report["mode"] == "posted" and not report["credit"]
    assert {v["name"] for v in report["pages"].values()} == {
        name for name, v in read(triage)["records"].items() if v["needed"] == 1
    }
    delta = report["trial_delta"]
    assert delta["unique_trials"] == 478 and len(delta["without_result_pmid"]) == 305
    assert "NCT05071612" in report["pages"]["trazodone"]["expanded_only"]
    assert "NCT00945334" in report["pages"]["neomycin"]["missing_pmid"]
    review = read(D / "u79-review.json")
    assert review["scan_sha256"] == M["sha"](scan)
    assert {
        k
        for k, v in review["registrations"].items()
        if v["flow"]["state"] == "check_difference"
    } == {"NCT01638429", "NCT02458469"}
    queue = read(D / "u79-queue.json")
    assert queue["scan_sha256"] == M["sha"](scan)
    receipt = read(D / "u79-receipts.json")
    assert set(receipt["u79r-registry-1"]["pmids"]) == set(queue["queues"]["missing"])
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        assert M["run"](triage, selection, c) == report
        replay = M["run"](triage, selection, c, scan)["trial_delta"]
        assert not any(replay[k] for k in ("added", "removed", "changed"))
        with pytest.raises(ValueError, match="prior scan"):
            M["run"](triage, selection, c, D / "u34-scan.json")
        for nct, row in review["registrations"].items():
            path, log, url = R["registry_capture"](c, "u79", nct, row["sha256"])
            assert row["observed"] == log["observed"] and row["url"] == url
            observed = R["inspect_trial"](read(path), nct, row["references"])
            assert {k: row[k] for k in observed} == observed
            assert (
                row["last_update"]["date"]
                == report["pages"][row["term"]]["posted"][nct]["updated"]
            )
        for k, row in review["external"].items():
            assert M["sha"](c / f"u79-{k}.raw") == row["sha256"]
        gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
        assert gate["replay"](c, D / "u79-preflight.json")["counts"]["pmids"] == 123
