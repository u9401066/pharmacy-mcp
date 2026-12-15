"""Synthetic captures and frozen receipt integrity, no network."""

import hashlib
import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = runpy.run_path(str(ROOT / "scripts/tw_source_dates.py"))
HEADER = (
    '<?xml version="1.0" encoding="utf-8" ?><?Information 最後更新日期="2026/12/09" ?>'
)
ROW = "<rows><含量/><含量單位><![CDATA[MG]]></含量單位></rows>"
ITEM = {"含量": None, "含量單位": "MG"}


def test_null_and_repeat(tmp_path):
    path = tmp_path / "43.csv"
    path.write_text("含量,含量單位\n,MG\n,MG\n")
    xml = HEADER + "<dataList>" + ROW * 2 + "</dataList>"
    compare = TOOLS["compare"]
    assert compare(path, xml, [ITEM, ITEM]) == ("2026-12-09", 2, 2, 0)
    for bad in [
        xml.replace(ROW, "", 1),
        xml.replace("MG", "mg", 1),
        xml.replace("12/09", "02/30"),
        xml.replace("<dataList>", "<!DOCTYPE x><dataList>"),
        xml.replace("含量/", "含量單位/"),
    ]:
        with pytest.raises(ValueError):
            compare(path, bad)
    for items in [[ITEM, {**ITEM, "含量": "0"}], [ITEM, ITEM, ITEM]]:
        with pytest.raises(ValueError):
            compare(path, xml, items)
    with pytest.raises(ValueError):
        TOOLS["supplement"](path, {"sha256": "changed"})


def test_snapshot_selection():
    root = ROOT / "docs/architecture/audits"
    selection = (root / "tw-20261215-selection.json").read_bytes()
    receipt = json.loads(selection)
    dates = json.loads((root / "tw-20261215-source-dates.json").read_bytes())
    assert dates["selection_sha256"] == hashlib.sha256(selection).hexdigest()
    assert dates["snapshot"] == receipt["previous_snapshot"]
    assert [r["id"] for r in dates["exports"]] == list(TOOLS["SOURCES"])
    for entry, source in zip(dates["exports"], receipt["sources"], strict=True):
        assert entry["id"] == source["source"]
        assert (
            entry["csv_sha256"]
            == source["selected_sha256"]
            == source["received_sha256"]
        )
        assert entry["csv_retrieved_at"] == source["retrieved_at"]
    ingredients = next(e for e in dates["exports"] if e["id"] == 43)
    assert (
        ingredients["rows"],
        ingredients["json_null_amounts"],
        ingredients["empty_units"],
    ) == (126078, 17061, 3792)
