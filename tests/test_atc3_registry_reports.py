"""Trial reports can describe subsets, extensions or new denominators."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_registry_reports.py"))
read = M["read"]


def test_flow_counts_are_not_assumed_to_be_enrollment():
    group = {"id": "a", "title": "A"}
    entry = {"type": "STARTED", "achievements": [{"groupId": "a", "numSubjects": "9"}]}
    period = {"title": "Initial", "milestones": [entry]}
    flow = {"groups": [group], "periods": [period]}
    trial = {"hasResults": True, "resultsSection": {"participantFlowModule": flow}}
    assert M["started"](trial, {"count": 9})["state"] == "verify_enrollment_type"
    assert (
        M["started"](trial, {"type": "ACTUAL", "count": 10})["state"]
        == "check_difference"
    )
    with pytest.raises(ValueError, match="availability"):
        M["started"]({**trial, "hasResults": False}, {})
    entry["achievements"].append({"groupId": "a", "numSubjects": "1"})
    with pytest.raises(ValueError, match="counts"):
        M["started"](trial, {})


def test_nine_reviewed_registration_groups():
    path = D / "t11-registry-plan.json"
    doc = read(D / "t11-registry.json")
    rows = doc["records"]
    assert all(M["sha"](D / name) == digest for name, digest in doc["inputs"].items())
    assert not doc["credit"] and not doc["clinical_transfer"]
    assert (
        len(rows) == 9 and sum(len(item["references"]) for item in rows.values()) == 20
    )
    assert not any(row["not_listed"] for row in rows.values())
    assert {n: sorted(row["articles"]) for n, row in rows.items()} == read(
        D / "t09-links.json"
    )["review"]
    stage = rows["NCT02913482"]
    assert stage["registered"]["count"] == 62
    assert [g["participants"] for g in stage["flow"]["groups"].values()] == [4, 17, 41]
    assert rows["NCT02475681"]["flow"]["first_period_total"] == 535
    assert "type" not in rows["NCT01629550"]["registered"]
    assert rows["NCT01629550"]["flow"]["state"] == "no_posted_results"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["audit"](
                Path(folder),
                D / "t09all-receipts.json",
                D / "t09all-preflight.json",
                path,
            )
            == doc
        )


@pytest.mark.parametrize(
    ("tag", "total", "seats"),
    [
        ("t11", 306, [("M03A-2", 1), ("N06A-1", 2), ("N07A-2", 2)]),
        ("t19", 309, [("C02A-3", 3)]),
        ("t17", 308, [("L01D-3", 4)]),
        ("t15", 307, [("N01A-2", 7)]),
        ("t13", 307, [("A12C-1", 4), ("G03B-2", 1)]),
    ],
)
def test_clinical_reports_and_unverified_salts(tag, total, seats):
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    preflight = D / f"{tag}all-preflight.json"
    access = read(D / f"{tag}-access.json")
    assert access["receipts_sha256"] == M["sha"](D / f"{tag}all-receipts.json")
    archive = D / "t17-archive-preflight.json"
    gates = {"a": archive if tag == "t17" else preflight, "b": preflight}
    for suffix, source in gates.items():
        batch = f"{tag}{suffix}"
        packet = read(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{batch}.json")
        for row in packet["decisions"]:
            gate["check_selection"](read(source), row)
    result = read(D / f"progress-114-{tag}b.json")
    assert result["counts"]["seats"]["after"]["at_least_3"] == total
    for seat, count in seats:
        assert result["seats"][seat]["after"] == count
    missing = read(D / f"triage-114-{tag}b.json")["records"]["PENICILLAMINE D-"]
    assert missing["seats"] == ["M01C-1"] and missing["needed"] == 3
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        for path in set(gates.values()):
            gate["replay"](cache, path)
        for pid, row in access["studies"].items():
            assert (
                M["sha"](cache / "review" / f"{tag}-full-{pid}.json")
                == row["response_sha256"]
            )
        update = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        for suffix in ("a", "b"):
            packet = read(
                ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{tag}{suffix}.json"
            )
            for c in packet["conditions"]:
                if c["locator"] == "abstract":
                    assert (
                        read(gates[suffix])["records"][c["pmid"]]["abstract_sha256"]
                        == c["source_sha256"]
                    )
                    continue
                path = (
                    cache / "review" / (packet["papers"][c["pmid"]]["pmcid"] + ".xml")
                )
                assert (
                    update["xml_hash"](path, c["pmid"], c["locator"])
                    == c["source_sha256"]
                )
        product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
        product["extend_review"](
            read(D / f"product-114-{tag}b-review.json"), cache / "pklabels", f"{tag}b"
        )


def test_lyophilized_mitomycin_routes_require_the_product_and_indication():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    seat = "L01D-3"
    row = read(D / "product-114-t17b.json")["records"][seat]
    screen = read(D / "product-114-t17b-review.json")["route_screens"][seat]
    partners = {
        "antipyrine": ["2498398"],
        "futraful": ["3929692"],
        "glycylpressine": ["1907826"],
        "hyaluronidase": ["3083122"],
    }
    result = product["screen_routes"](row, "injection", partners, screen)
    assert not result["clinical_transfer"]
    assert result["studies"]["3083122"]["route_status_by_indication"] == {
        "bladder_instillation": "same_route",
        "general_administration": "different_route",
    }
    assert result["studies"]["1907826"]["status"] == "unknown"
    with pytest.raises(ValueError, match="mitomycin"):
        product["screen_routes"](
            {**row, "ingredient": "OTHER"}, "injection", partners, screen
        )
    with pytest.raises(ValueError, match="indication"):
        product["screen_routes"](
            row, "injection", partners, {**screen, "indication_routes": {}}
        )


def test_bisacodyl_rectal_challenge_does_not_transfer_to_enteric_tablet():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    source = D / "t21-archive-preflight.json"
    checked = read(source)
    notes = read(D / "t21-review.json")
    assert not notes["credit"] and not notes["clinical_transfer"]
    assert notes["preflight_sha256"] == M["sha"](source)
    assert len(notes["records"]) == 7
    for pid, item in notes["records"].items():
        record = checked["records"][pid]
        assert item["searches"] == record["current"]
        assert item["abstract_sha256"] == record["abstract_sha256"]
        assert item["basis"] and item["next_step"]
    batch = read(ROOT / "src/pharmacy_mcp/data/ddi_batches/20270101-t21b.json")
    for decision in batch["decisions"]:
        gate["check_selection"](checked, decision)
    for condition in batch["conditions"]:
        assert (
            condition["source_sha256"]
            == notes["records"][condition["pmid"]]["abstract_sha256"]
        )
    seat = "A06A-3"
    result = read(D / "progress-114-t21b.json")
    assert result["counts"]["seats"]["after"]["at_least_3"] == 310
    assert result["seats"][seat]["after"] == 3
    partners = result["evidence"]["BISACODYL"]["after"]
    assert partners == {
        "digoxin": ["1981783"],
        "misoprostol": ["2335275"],
        "loperamide": ["7766747"],
    }
    row = read(D / "product-114-t21b.json")["records"][seat]
    review = read(D / "product-114-t21b-review.json")
    screen = review["route_screens"][seat]
    routes = product["screen_routes"](row, "oral", partners, screen)["studies"]
    assert routes["2335275"]["status"] == "different_route"
    assert routes["7766747"]["status"] == "unknown"
    with pytest.raises(ValueError, match="original product"):
        product["screen_routes"](row, "rectal", partners, screen)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        gate["replay"](cache, source)
        methods = runpy.run_path(str(ROOT / "scripts/atc3_methods.py"))
        captures = {pid: r["captures"] for pid, r in notes["records"].items()}
        files = [item["file"] for group in captures.values() for item in group]
        assert methods["cached_responses"](cache / "review", files) == captures
        product["extend_review"](review, cache / "pklabels", "t21b")
