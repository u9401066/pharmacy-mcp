"""No automatic promotions from snippets or conflicts."""

import json
import os
import runpy
from pathlib import Path

M = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/atc3_openaire.py")
)


def test_description_and_id_states():
    ids = [{"@classid": "doi", "$": "10.1/A"}, {"@classid": "pmid", "$": 14}]

    def state(text, pids):
        item = {"pid": pids, "description": {"$": text}}
        record = {"metadata": {"oaf:entity": {"oaf:result": item}}}
        return M["route"]([record], "14", "10.1/a")["state"]

    assert state("Read me", ids) == "review"
    assert state("Read me", ids[0]) == "verify_pmid"
    assert state("Read me", ids + ids) == "identifier_conflict"
    assert state("No abstract available", ids) == "placeholder"
    assert state("Only a fragment...", ids) == "truncated"
    assert state("", ids) == "metadata_only"
    assert M["route"]([{}, {}], "14", "10.1/a")["state"] == "ambiguous"


def test_replay_archived_descriptions():
    d = M["D"]
    sources = json.loads((d / "v02-sources.json").read_bytes())
    expected = json.loads((d / "v02-queue.json").read_bytes())
    assert expected["credit"] is False and sum(expected["states"].values()) == 42
    assert sources["notes"].keys() == {
        k for k, r in expected["rows"].items() if r["state"] != "metadata_only"
    }
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay"](Path(base), sources) == expected
