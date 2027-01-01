"""Never count a saved PubMed artifact as a separate study."""

import hashlib
import json
import os
import runpy
from pathlib import Path

import pytest

M = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/atc3_artifacts.py")
)
DATA = M["ROOT"]
LEDGER = DATA / "s56-artifacts.json"
FROZEN = M["read"](LEDGER)
STUDY = M["read"](DATA / "s56-formulation.json")


def test_hold_formulation_and_preserve_endpoint_denominators():
    assert FROZEN["previews"] == 28 and len(FROZEN["papers"]) == 27
    assert not STUDY["credit"] and not FROZEN["credit"]
    assert STUDY["access_sha256"] == M["sha"](LEDGER)
    assert len(STUDY["estimates"]) == 6
    inf = STUDY["estimates"][2]
    assert (
        inf["analyte"],
        inf["endpoint"],
        inf["combination_n"],
        inf["reference_n"],
    ) == ("hydroxychloroquine sulfate", "AUC0-inf", 5, 10)
    for item in STUDY["estimates"]:
        lower, upper = item["ci90_pct"]
        assert lower < 80 or upper > 125
        assert lower < item["ratio_pct"] < upper
        assert (
            abs(
                item["ratio_pct"]
                - 100 * item["combination_glsm"] / item["reference_glsm"]
            )
            < 0.2
        )


def test_truncated_changed_or_cross_paper_is_rejected():
    uid = "a" * 32
    complete = {
        "identifiers": {"pmid": "1"},
        "title": "Trial",
        "tool": "get_fulltext",
        "content": "Methods",
        "status": "complete",
        "fulltext_available": True,
    }
    raw = json.dumps(complete)
    artifact = {
        "tool": "get_fulltext",
        "primary_file": "fulltext.json",
        "artifact_id": uid,
        "size_bytes": len(raw),
    }
    inline = {**complete, "artifact": artifact, "content": M["MARKER"] + uid}
    file = {
        "name": "fulltext.json",
        "size_bytes": len(raw),
        "sha256": hashlib.sha256(raw.encode()).hexdigest(),
    }
    record = {
        "file": file,
        "content": raw,
        "artifact": artifact,
        "success": True,
        "offset": 0,
        "next_offset": None,
        "truncated": False,
    }
    assert M["verify"](inline, record) == complete
    for patch in (
        {"truncated": True},
        {"next_offset": 3},
        {"content": raw + " "},
        {"file": file | {"sha256": "b" * 64}},
    ):
        with pytest.raises(ValueError):
            M["verify"](inline, record | patch)
    with pytest.raises(ValueError, match="Changed report"):
        M["verify"](inline | {"identifiers": {"pmid": "2"}}, record)


@pytest.mark.skipif(
    not os.getenv("PHARMACY_ATC3_CAPTURE_DIR"),
    reason="local full-text session captures",
)
def test_replay_including_source_table():
    cache = Path(os.environ["PHARMACY_ATC3_CAPTURE_DIR"]) / "review"
    files = sorted(f for row in FROZEN["papers"].values() for f in row["previews"])
    result = M["index"](
        cache, DATA / "sweep-114-s55b.json", M["capture_plan"](cache, files)
    )
    assert M["replay"](result, FROZEN) == FROZEN
    inline = M["read"](cache / "s56-full-40456820.json")
    uid = M["identify"](inline)
    source = M["verify"](inline, M["read"](cache / ("s56-read-" + uid + ".json")))
    (line,) = [
        t
        for t in source["content"].splitlines()
        if t.startswith("Table 9Comparison of PK parameters.")
    ]
    assert hashlib.sha256(line.encode()).hexdigest() == STUDY["row_block_sha256"]
    for row in STUDY["estimates"]:
        values = [
            row[k]
            for k in (
                "combination_n",
                "combination_glsm",
                "reference_n",
                "reference_glsm",
                "ratio_pct",
            )
        ]
        assert "".join(map(str, values + row["ci90_pct"])) in line


def test_no_credit_for_incompatible_comparisons():
    report = M["read"](DATA / "s69-endpoints.json")
    for name, digest in report["inputs"].items():
        assert M["sha"](DATA / name) == digest
    assert report["credit"] is False and report["clinical_transfer"] is False
    studies = report["antibiotics"]["studies"]
    assert report["antibiotics"]["status"] == "unresolved"
    assert studies["27682068"]["reference"] == "expected_exposure"
    assert studies["27813241"]["doses_daily"] == 3
    assert report["source"]["27813241"]["access"] == "notice"
    assert report["source"]["27682068"]["access"] == "unavailable"
    new = studies["42708226"]
    assert sum(new["first_drug_n"].values()) == 10
    assert new["rifampicin"]["doses_daily"] == 2
    assert new["rifampicin"]["clearance"] == "no_significant_change"
    assert new["25_desacetyl_rifampicin"]["clearance"] == "decreased"
    assert new["fusidic_acid"]["reference"] == "day_1"
    lo, hi = new["fusidic_acid"]["steady_state"]["ci95"]
    assert lo < 1 < hi
    assert report["glargine"]["concurrent_glucose_lte_50_mg_dl"]["p"] is None
    assert report["glargine"]["exclude_after_rescue"]
    label = M["read"](DATA / "s62-labels.json")["records"]["D06A-1"]
    assert label["code"] == "AC49339321" and label["form"] == "乳膏劑"
    assert label["captures"][0]["status"] == "no_information"


@pytest.mark.skipif(
    not os.getenv("PHARMACY_ATC3_CAPTURE_DIR"), reason="local session captures"
)
def test_selected_recovery_and_original_lines():
    cache = Path(os.environ["PHARMACY_ATC3_CAPTURE_DIR"]) / "review"
    frozen = M["read"](DATA / "s69-artifacts.json")
    files = ["s68-full-21994424.json", "s69-full-42708226.json"]
    with pytest.raises(ValueError, match="Duplicate"):
        M["capture_plan"](cache, files * 2)
    with pytest.raises(ValueError, match="Unexpected"):
        M["capture_plan"](cache, ["../" + files[0]])
    sweep = DATA / "sweep-114-s68b.json"
    ledger = M["index"](cache, sweep, M["capture_plan"](cache, files))
    assert M["replay"](ledger, frozen) == frozen
    sources = M["read"](DATA / "s69-endpoints.json")["source"]
    pending = M["read"](DATA / "s68b-status.json")["pending"]
    queue = M["read"](sweep)
    for pid, row in sources.items():
        assert pid not in pending and pid not in queue["conflicts"]
        preview = cache / row["response"]
        assert M["sha"](preview) == row["response_sha256"]
        assert M["read"](preview)["identifiers"]["pmid"] == pid
        group = row["search"].split("-")[0] + "-receipts.json"
        assert M["sha"](DATA / group) == queue["receipts"][group]
        receipt = M["read"](DATA / group)[row["search"]]
        (article,) = [
            a
            for a in M["M"]["verified_articles"](receipt, cache.parent)
            if a["pmid"] == pid
        ]
        assert (
            hashlib.sha256(article["abstract"].encode()).hexdigest()
            == row["abstract_sha256"]
        )
        if row["access"] == "recovered":
            inline = M["read"](preview)
            uid = M["identify"](inline)
            lines = M["verify"](
                inline, M["read"](cache / ("s56-read-" + uid + ".json"))
            )["content"].splitlines()
            for i, digest in row["line_sha256"].items():
                assert hashlib.sha256(lines[int(i) - 1].encode()).hexdigest() == digest
