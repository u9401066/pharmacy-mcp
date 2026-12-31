import json
import os
import runpy
from pathlib import Path

import pytest

M = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/atc3_inserts.py"))
ROOT = M["ROOT"]
PATH = ROOT / "insert-review-114.json"


def test_attachment_split_and_wrong_heading_stop():
    url = "https://mcp.fda.gov.tw/exportpdf/"
    assert M["links"]([url + "a;" + url + "b", url + "a"]) == [url + "a", url + "b"]
    with pytest.raises(ValueError):
        M["links"]([url + "a;https://example.org/x"])
    page = '<input id="txtPdrNo" value="A"><span class="title-name">7 儲存方式</span><div class="toggle-inner"><p>test</p></div>'
    assert M["section"](page.encode(), "A") == {"section": "unverified"}
    with pytest.raises(ValueError):
        M["section"](page.encode(), "B")


def test_all_zero_hits_have_dispositions_and_no_transfer():
    report = M["read"](PATH)
    decisions = M["read"](ROOT / "insert-decisions-114.json")
    assert decisions["source_sha256"] == M["SHA"](PATH)
    items = report["zero_follow_up"]
    assert len(items) == 17 and items.keys() == decisions["records"].keys()
    for key, row in decisions["records"].items():
        assert row["permit"] == items[key]["permit"] and row["next_step"]
        assert not row["clinical_transfer"]
        if row["partners"]:
            assert items[key]["captures"][0]["section"] == "7"
    assert items["H01A-2"]["lead_only"]
    assert len(items["R05D-3"]["captures"]) == 3
    assert report["flags"]["B022091448"]["billed_and_inclusive"] == ["0", "6"]
    assert report["price_sensitivity"]["seats"] == 440
    assert (
        sum(r["rank_changed"] for r in report["price_sensitivity"]["changes"].values())
        == 19
    )
    assert len(report["expanded"]) == 19
    assert decisions["records"]["S01L-2"]["disposition"] == "not_studied"


def test_optional_replay_of_label_receipts():
    keys = ("MASTER", "CLAIMS", "TFDA", "CAPTURE_DIR")
    locations = [os.getenv("PHARMACY_ATC3_" + name) for name in keys]
    if not all(locations):
        pytest.skip("Optional source files")
    result = M["build"](*(Path(x) for x in locations))
    assert json.loads(json.dumps(result)) == M["read"](PATH)
