"""EU protocol fields do not establish formulation equivalence across countries."""

import os
import runpy
from copy import deepcopy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_eu_trials.py"))
read = M["read"]


def test_wrong_query_or_incomplete_results_cannot_establish_absence(monkeypatch):
    make = M["html"].fromstring
    empty = make(
        '<body><input id="query" value="x">Query did not match any clinical trials.</body>'
    )
    assert M["page_records"](empty, "x") == (0, {})
    with pytest.raises(ValueError, match="term"):
        M["page_records"](empty, "y")
    page = make(
        '<body><input id="query" value="x">2 result(s) found for: x.<table class="result"><tr><td><input name="enchx" value="2018-000133-12"><a href="/ctr-search/trial/2018-000133-12/CZ">CZ</a></td></tr></table></body>'
    )
    monkeypatch.setitem(M["scan"].__globals__, "capture", lambda *_args: (page, {}))
    with pytest.raises(ValueError, match="Truncated"):
        M["scan"](None, "u", "x")


def test_unmatched_identifiers_and_displaced_strengths_stop_replay():
    rows = [
        ["A.2", "2018-000133-12"],
        ["A.4.1", "039(1)PO16357"],
        ["D.IMP: 1"],
        ["D.3.10.3", "10"],
    ]
    for id_, study, match in [
        ("2016-002772-27", "039(1)PO16357", "identifier"),
        ("2018-000133-12", "039(B)PO16143", "identifier"),
        ("2018-000133-12", "039(1)PO16357", "ingredient"),
    ]:
        with pytest.raises(ValueError, match=match):
            M["protocol"](rows, id_, study)
    data = [
        ["EudraCT number", "2018-000133-12"],
        ["Results version number", "v1"],
        ["This version publication date", "22 Jun 2021"],
        ["Sponsor protocol code", "s"],
        ["US NCT number", "NCT03749642"],
        ["Worldwide total number of subjects", "240"],
        ["Subject analysis sets values", "Safety", "Analysis"],
        ["Number of subjects", "240", "236"],
    ]
    with pytest.raises(ValueError, match="NCT"):
        M["results"](data, "2018-000133-12", "NCT03202979", "s")
    with pytest.raises(ValueError, match="group counts"):
        M["results"](
            data[:-1] + [["Number of subjects", "241", "236"]],
            "2018-000133-12",
            "NCT03749642",
            "s",
        )


def test_u39_registry_protocols_and_results_stay_separate():
    path = D / "u39-selection.json"
    record = read(D / "u39-registrations.json")
    assert not record["credit"] and not record["clinical_transfer"]
    assert (
        M["hashlib"].sha256(path.read_bytes()).hexdigest() == record["selection_sha256"]
    )
    pages = record["searches"]
    assert len(pages) == 12 and len(pages["chlorambucil"]["pages"]) == 2
    assert len({c for row in pages.values() for c in row["trials"]}) == 152
    fdc = record["trials"]["2018-000133-12"]
    liquid = record["trials"]["2016-002772-27"]
    assert fdc["explicit_eudract"] and liquid["explicit_eudract"]
    assert fdc["matching_product_fields"] == [["CZ", "GB", "PL"]]
    assert liquid["matching_product_fields"] == [["CZ", "HU", "PL"]]
    combo = fdc["protocols"]["GB"]["products"]
    assert [[(i["inn"], i["strength"]) for i in p["active"]] for p in combo[:3]] == [
        [("Trazodone hydrochloride", t), ("Gabapentin", g)]
        for t, g in [("2.5", "25"), ("5", "50"), ("10", "100")]
    ]
    assert fdc["results"]["populations"] == {
        "m-ITT population": 236,
        "Safety population": 240,
        "PP population": 201,
    }
    assert liquid["results"]["posted_nct"] == "-"
    assert (
        liquid["results"]["populations"]["Intention-to treat (ITT) population"] == 141
    )
    assert liquid["protocols"]["CZ"]["products"][0]["active"][0]["unit"].startswith(
        "mg/ml"
    )
    altered = deepcopy(fdc["protocols"])
    altered["GB"]["products"][0]["active"][0]["strength"] = "5"
    assert M["product_groups"](altered) == [["CZ", "PL"], ["GB"]]
    felt = record["trials"]["2009-015988-13"]
    assert not felt["explicit_eudract"] and "populations" not in felt["results"]
    assert felt["matching_product_fields"] == [["DE"], ["ES", "FR"], ["IT"], ["PL"]]
    disputed = felt["protocols"]["PL"]["products"][5]
    assert "20mg" in disputed["D.3.1"] and disputed["active"][0]["strength"] == "10"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay"](Path(folder), path) == record


def test_screen_retains_nested_criteria_without_imputing_exposure():
    code = "2014-003727-22"

    def parse(key, value):
        root = M[
            "html"
        ].fromstring(f"""<table><tr><td>{M["ENTRY"]}</td><td>date</td></tr>
        <tr><td>A.2</td><td>{code}</td></tr><tr><td>A.1</td><td>site</td></tr>
        <tr><td>{key}</td><td>label</td><td><table><tr><td>{value}</td></tr></table></td></tr></table>""")
        return M["screen_fields"](root, code, "neomycin")["match"]

    assert parse("E.4", "Neomycin sulfate") == "exclusion_only"
    assert parse("E.3", "neomycin") == "eligibility_only"
    assert parse("D.3.8", "NeomycinLike") == "no_literal_match"
    assert parse("D.3.8", "NEOMYCIN SULFATE") == "inn"


def test_u40_screen_and_correction_remain_uncredited():
    result = read(D / "u40-screen.json")
    audit = read(D / "u40-audit.json")
    assert all(not r["credit"] and not r["clinical_transfer"] for r in (audit, result))
    records = result["records"]
    assert len(records) == sum(result["counts"].values()) == 152
    assert result["counts"]["eligibility_only"] == 29
    assert sum("capture" in v for v in records.values()) == 147
    assert result["counts"]["inn"] == 84
    assert records["2017-003670-14"]["registry_ids_raw"] == ["NCT00000000"]
    assert records["2014-003727-22"]["registry_ids_raw"] == ["NCT02472600"]
    pre = read(D / "u40-preflight.json")
    assert pre["counts"]["pmids"] == 73 and pre["counts"]["repeated"] == 48
    assert "correction" in pre["records"]["26230682"]["holds"]
    assert "check_related_notice" in pre["records"]["25955245"]["holds"]
    for code, v in audit["leads"].items():
        assert records[code]["capture"] and v["reason"] and v["next"]
        assert set(v["pmids"]) <= pre["records"].keys()
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert M["screen"](cache, D / "u39-selection.json") == result
        for path, digest in audit["sha256"].items():
            assert (
                M["hashlib"].sha256((cache / path).read_bytes()).hexdigest() == digest
            )
        replay = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["replay"]
        assert replay(cache, D / "u40-preflight.json") == pre
        intake = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))["replay_intake"]
        assert (
            intake(
                cache / "hits",
                read(D / "u40-intake.json"),
                read(D / "u40-receipts.json"),
            )["ready"]
            == 9
        )


def test_u42_pooled_total_cannot_confirm_a_single_registry_enrollment():
    report = read(D / "u42-iron-registrations.json")
    trial = report["trials"]["2022-000894-16"]
    assert trial["explicit_eudract"] and trial["nct"] == "NCT05456932"
    product = trial["protocols"]["NL"]["products"][0]
    assert product["D.2.1.1.1"] == "Feraccru"
    assert product["active"][0]["inn"] == "FERRIC MALTOL"
    pool = read(D / "u42-iron-pool.json")
    assert not pool["credit"] and not pool["clinical_transfer"]
    assert pool["hold"]["reason"] and pool["hold"]["next_step"]
    total = pool["pooled"]
    assert (
        total["enrolled"]
        == total["iv"] + total["ferrous_fumarate"] + total["ferric_maltol"]
        == 90
    )
    assert total["ferric_maltol"] == 13 and total["lost_or_withdrew"] == 15
    assert len(pool["trials"]) == 2
    assert all("42261111" in item["derived_pmids"] for item in pool["trials"].values())
    assert pool["trials"][trial["nct"]]["enrollment"] == {
        "count": 90,
        "type": "ESTIMATED",
    }
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert M["replay"](cache, D / "u42-iron-selection.json") == report
        pre = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["replay"](
            cache, D / "u42iron-preflight.json"
        )
        for nct, receipt in pool["trials"].items():
            raw, meta = M["capture"](
                cache,
                "u42-" + nct,
                "https://clinicaltrials.gov/api/v2/studies/" + nct,
                "application/json",
            )
            r = raw["protocolSection"]
            assert (
                meta == receipt["capture"] and r["identificationModule"]["nctId"] == nct
            )
            assert (
                r["identificationModule"]["orgStudyIdInfo"]["id"]
                == receipt["sponsor_code"]
            )
            assert r["statusModule"]["lastUpdatePostDateStruct"] == receipt["updated"]
            assert r["designModule"]["enrollmentInfo"] == receipt["enrollment"]
            assert [
                a["label"] for a in r["armsInterventionsModule"]["armGroups"]
            ] == receipt["arms"]
            assert [
                a["pmid"]
                for a in r["referencesModule"]["references"]
                if a["type"] == "DERIVED"
            ] == receipt["derived_pmids"]
        article = runpy.run_path(str(ROOT / "scripts/atc3_method_leads.py"))["_article"]
        for pid, record in pool["articles"].items():
            pmc = record["pmc"]
            xml = (cache / "review" / (pmc + ".xml")).read_bytes()
            assert M["hashlib"].sha256(xml).hexdigest() == record["xml_sha256"]
            assert pre["records"][pid]["abstract_sha256"] == record["abstract_sha256"]
            body = article(xml, pid, pmc).findall("./body//p")
            for k, digest in record["paragraph_sha256"].items():
                passage = " ".join(" ".join(body[int(k) - 1].itertext()).split())
                assert M["hashlib"].sha256(passage.encode()).hexdigest() == digest
