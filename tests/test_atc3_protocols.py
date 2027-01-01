import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_protocols.py"))


def read(name):
    return json.loads((M["DATA"] / f"s57-{name}.json").read_bytes())


def test_protocol_reconciliation():
    spec = read("protocols")
    report = read("replay")
    assert not report["credit"] and (not report["clinical_transfer"])
    assert len(report["abstract_sha256"]) == 8 and len(report["sources"]) == 11
    for code, row in spec["trials"].items():
        trial = report["trials"][code]
        if code == "NP28673":
            assert "hold" in row and "registry_pct_90ci" not in trial
        else:
            assert trial["registry_pct_90ci"] == {
                m: row["fda_pct_90ci"][m] for m in M["METRICS"]
            }
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay"](Path(cache)) == report


@pytest.mark.parametrize(
    "field", ["arms", "pk_n", "contrast", "estimate", "analyte", "interval", "endpoint"]
)
def test_refuse_wrong_trial_comparison(field):
    row = read("protocols")["trials"]["NP28990"]
    ids = ["OG000", "OG001"]
    analysis = {
        "groupIds": ids,
        "estimateComment": "percentages (Period 3/Period 1)",
        "paramType": "Geometric Least Square Mean Ratio",
        "ciPctValue": "90",
        "ciNumSides": "TWO_SIDED",
        "paramValue": "118",
        "ciLowerLimit": "102",
        "ciUpperLimit": "137",
    }
    outcome = {
        "title": "Cmax of Alectinib: Cohort B",
        "groups": [
            {"id": i, "title": t} for i, t in zip(ids, row["arms"], strict=True)
        ],
        "denoms": [
            {
                "units": "Participants",
                "counts": [{"groupId": i, "value": "16"} for i in ids],
            }
        ],
        "analyses": [analysis],
    }
    check = M["compare"]
    assert check(outcome, "parent_cmax", row) == [118, 102, 137]
    if field == "arms":
        row[field].reverse()
    elif field == "pk_n":
        row[field] = 17
    elif field == "contrast":
        row[field] = "Period 1/Period 3"
    elif field == "estimate":
        analysis["paramValue"] = "117"
    elif field == "interval":
        analysis["ciPctValue"] = "95"
    elif field == "endpoint":
        outcome["title"] = "AUC0-inf of Alectinib"
    else:
        outcome["title"] = "Cmax of RO5468924"
    with pytest.raises(ValueError, match="Protocol mismatch"):
        check(outcome, "parent_cmax", row)


@pytest.mark.parametrize(
    "tag,prev,one,three,matched,papers",
    [("s57b", "s55b", 299, 283, 183, 1071), ("s60b", "s57b", 301, 284, 184, 1075)],
)
def test_protocol_receipts_and_sweep(tag, prev, one, three, matched, papers):
    DATA = M["DATA"]

    def read(path):
        return json.loads(path.read_bytes())

    patch = DATA / f"progress-114-{tag}.json"
    current = read(patch)
    assert current["counts"]["seats"]["after"] == {
        "at_least_1": one,
        "at_least_3": three,
    }
    assert current["counts"]["seats"]["field_match_and_3"] == matched
    triage = runpy.run_path(str(ROOT / "scripts/atc3_triage.py"))
    queue = read(DATA / f"sweep-114-{tag}.json")
    assert triage["reading_changes"](DATA / f"sweep-114-{prev}.json", queue) == read(
        DATA / f"reading-changes-{tag}.json"
    )
    status = read(DATA / f"{tag}-status.json")
    assert status["graph"] == {
        "total": papers,
        "seen": papers,
        "missing": [],
        "flagged": [],
    }
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert triage["queue"](patch, Path(cache)) == read(
            DATA / f"triage-114-{tag}.json"
        )
        files = [DATA / file for file in queue["receipts"]]
        assert (
            triage["sweep"](
                patch, Path(cache), files, split_reviewed=True, challenges=True
            )
            == queue
        )
        history = runpy.run_path(
            str(
                Path(__file__).resolve().parents[1]
                / "scripts/atc3_publication_status.py"
            )
        )["history"]
        assert (
            history(
                Path(cache),
                DATA / f"sweep-114-{tag}.json",
                [DATA / "s50index-receipts.json"],
            )
            == status
        )


def test_three_protocols_per_product():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    _, index, review = product["locations"]("s57b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert product["capture"](Path(cache), "s57b") == json.loads(index.read_bytes())
    _, notes = product["extend_review"](json.loads(review.read_bytes()), batch="s57b")
    for seat in ("L01E-2", "N02C-2", "N06A-3"):
        row = notes["seats"][seat]
        assert len(row["pairs"]) == 3
        assert all(
            t["status"] == "same_route" for t in row["route_screen"]["studies"].values()
        )
    assert "穩態" in notes["seats"]["N06A-3"]["pairs"]["paroxetine"]["limits"]


def test_requip_chinese_mention_needs_exact_section_and_permit():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    _, index, review = product["locations"]("s60b")
    doc = json.loads(index.read_bytes())
    item = doc["records"]["N04B-3"]
    (capture,) = item["captures"]
    assert capture["reviewed_chinese"] == {"levodopa": ["左多巴"]}
    assert product["reviewed_terms"](item["permit"], "左多巴", {"levodopa"}) == {}
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert product["capture"](Path(cache), "s60b") == doc
    _, notes = product["extend_review"](json.loads(review.read_bytes()), batch="s60b")
    pairs = notes["seats"]["N04B-3"]["pairs"]
    assert set(pairs) == {"levodopa", "digoxin", "theophylline"}
    assert "16%" in pairs["levodopa"]["limits"]
