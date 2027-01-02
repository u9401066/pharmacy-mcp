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
