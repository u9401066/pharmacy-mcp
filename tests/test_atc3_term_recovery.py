"""Keep recovered search terms separate from verified identities and strengths."""

import csv
import html
import os
import re
import runpy
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parents[1] / "scripts"
T = runpy.run_path(str(SCRIPTS / "atc3_term_recovery.py"))
D, read, sha = T["D"], T["read"], T["sha"]
GAPS = D / "s64-gaps.json"
TERMS = D / "s65-terms.json"


def test_replay_terms():
    report = read(TERMS)
    assert report["gaps_sha256"] == sha(GAPS)
    assert report["identity_sha256"] == sha(D / "identity-114.json")
    assert not report["credit"] and not report["clinical_transfer"]
    assert report["seats"] == 88 and report["seats_with_terms"] == 45
    assert report["seats_with_leads"] == len(report["priority"]) == 22
    assert report["pmids"] == len(report["reports"]) == 208
    assert {
        seat: len(r["check_arm"])
        for seat, r in report["priority"].items()
        if r["check_arm"]
    } == {"D07A-2": 52, "D10A-1": 31}
    assert "19439881" in report["priority"]["D10A-1"]["check_arm"]
    assert "22395582" in report["priority"]["D10A-1"]["check_name"]
    assert report["reports"]["22395582"]["names"]["CLINDAMYCIN (PHOSPHATE)"][
        "ambiguous"
    ]
    seen = set()
    for r in report["index"].values():
        seen.update(r["pmids"])
        for seat in r["seats"]:
            if not r["pmids"]:
                assert seat not in report["priority"]
                continue
            team = report["priority"][seat]
            assert (
                sorted(
                    team["check_arm"] + team["check_name"] + team["retrieve_abstract"]
                )
                == r["pmids"]
            )
    assert seen == report["reports"].keys()
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            T["recover"](
                D / "progress-114-s62b.json",
                D / "sweep-114-s62b.json",
                D / "s62b-status.json",
                D / "s64-focus.json",
                D / "s64-variants.json",
                GAPS,
                Path(base),
                [D / "s50index-receipts.json"],
            )
            == report
        )


def test_generic_terms_and_retractions_are_not_more_partners():
    term = T["expressions"]
    assert term("X", {"name": "X", "q": '"antivenom"[ti] AND humans[mh]'}) == []
    with pytest.raises(ValueError, match="Unrelated"):
        term("X", {"name": "other"})
    with pytest.raises(ValueError, match="expression"):
        term("X", {"name": "X", "q": 'one[ti] OR "a"[ti]'})
    name = "BETAMETHASONE (DIPROPIONATE)"
    articles = {
        i: {
            "title": "Betamethasone and betamethasone dipropionate and B",
            "abstract": "Exposure comparison",
        }
        for i in ["1", "2", "3"]
    }
    articles["2"]["publication_types"] = ["Retracted Publication"]
    evidence = dict.fromkeys(
        [name, "B", "BETAMETHASONE DIPROPIONATE"], {"after": {}, "held": {}}
    )
    result = T["collect"](
        {name: ["betamethasone"]}, evidence, articles, {"1": {"sha": ["search"]}}, {"3"}
    )
    assert set(result) == {"1"}
    assert result["1"]["names"][name]["partners"] == {"b": "read_title_pair"}


def test_stop_on_conflicting_phosphate_strength():
    record = read(D / "s65-strength.json")
    assert not record["clinical_transfer"] and not record["credit"]
    for file, digest in record["inputs"].items():
        assert sha(D / file) == digest
    rows = record["records"]
    assert {
        k for k, r in read(TERMS)["priority"].items() if r["check_arm"]
    } == rows.keys()
    gel = rows["D10A-1"]
    assert (
        gel["status"] == "source_difference" and gel["tfda43"][0]["含量"] == "12.000000"
    )
    assert gel["insert"]["mg_per_g"] == {
        "clindamycin_phosphate": "120",
        "clindamycin_base_equivalent": "10",
    }
    assert len(rows["D07A-2"]["tfda43"]) == 4
    for seat, r in rows.items():
        assert r["allow_conversion"] is False
        label = read(D / "s62-labels.json")["records"][seat]
        assert r["permit"] == label["permit"] and r["code"] == label["code"]
        assert r["insert"]["section_1_sha256"] == label["captures"][0]["sections"]["1"]
        if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            raw = Path(base) / "s59labels" / (seat + "-1.raw")
            assert sha(raw) == r["insert"]["sha256"]
            text = " ".join(
                html.unescape(re.sub("<[^>]+>", " ", raw.read_text())).split()
            )
            assert (
                "Clindamycin Phosphate 120 mg (eq.to Clindamycin Base 10 mg)" in text
                if seat == "D10A-1"
                else re.search(
                    r"dipropionate equivalent to Betamethasone\.+0\.5mg", text
                )
            )
    if tfda := os.getenv("PHARMACY_ATC3_TFDA"):
        table = Path(tfda) / "tfda-43.csv"
        assert sha(table) == read(D / "identity-114.json")["sources"]["43"]["sha256"]
        by_permit = {r["permit"]: [] for r in rows.values()}
        for item in runpy.run_path(str(SCRIPTS / "atc3_identity.py"))["rows"](
            table, 43
        ):
            if item["許可證字號"] in by_permit:
                by_permit[item["許可證字號"]].append(
                    {k: item[k] for k in gel["tfda43"][0]}
                )
        assert by_permit == {r["permit"]: r["tfda43"] for r in rows.values()}
    if master := os.getenv("PHARMACY_ATC3_MASTER"):
        assert (
            sha(Path(master)) == read(D / "volume-114.json")["source_hashes"]["23715"]
        )
        expected = {r["code"]: r["nhi"] for r in rows.values()}
        frame = record["frame_date"]
        with Path(master).open(encoding="utf-8-sig") as f:
            for item in csv.DictReader(f):
                code = item["藥品代號"]
                if code in expected and int(item["有效起日"]) <= frame <= int(
                    item["有效迄日"]
                ):
                    assert {k: item[k] for k in gel["nhi"]} == expected.pop(code)
        assert not expected
