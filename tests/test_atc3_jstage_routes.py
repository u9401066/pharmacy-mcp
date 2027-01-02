"""An archive key can be wrong even when every page is intact."""

import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_jstage_routes.py"))


def test_all_receipts_route_independently_of_their_keys():
    recorded = json.loads((M["D"] / "v07-japan-routes.json").read_bytes())
    assert M["generate"]() == recorded
    assert not recorded["credit"] and not recorded["clinical_transfer"]
    assert len(recorded["routes"]) == 77
    assert len(set(recorded["routes"].values())) == 38
    assert recorded["corrected_request_ids"] == ["v05/A05A-1-0", "v05/A05A-1-1"]
    for key in recorded["corrected_request_ids"]:
        assert recorded["routes"][key] == "A05A-2"


def test_unknown_terms_and_ambiguous_exemplars_stop():
    row = {"name": "HYMECROMONE (=IMECROMONE)", "example_code": "AC55889100"}
    volume = {"groups": {"A05A": {"top": [row]}}}
    manifest = {
        "queries": ["A05A-1-0"],
        "sources": {"A05A-1-0": {"url": "https://example.org/?article=Hymecromone"}},
    }
    terms = {"Hymecromone": row}
    for invalid in [
        {},
        {"Hymecromone": {**row, "example_code": "wrong"}},
        {"Hymecromone": {**row, "name": "other"}},
    ]:
        with pytest.raises(ValueError):
            M["route"](volume, invalid, {"v05": manifest})
    volume["groups"]["A05A"]["top"].append(row)
    with pytest.raises(ValueError):
        M["route"](volume, terms, {"v05": manifest})
