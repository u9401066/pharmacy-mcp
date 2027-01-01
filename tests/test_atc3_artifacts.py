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
