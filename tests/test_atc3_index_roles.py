"""Publication and substance identity are separate, neither verifies exposure."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_index_roles.py"))
read = M["read"]


def test_exact_index_and_abstract_can_only_request_arm_review():
    row = {
        "substances": ["A", "B"],
        "abstract_matches": True,
        "linked_records": 0,
        "qualifiers": {"A": ["pharmacokinetics"], "B": ["pharmacology"]},
        "action": "read_kinetics",
    }
    article = {"abstract": "A versus B", "publication_types": ["Journal Article"]}
    registry = {"A": "1", "B": "2"}
    classify = M["classify"]
    assert classify("a", row, article, registry, False) == ("inspect_arms", ["B"])
    assert (
        classify("a", row, dict(article, abstract="A versus BB"), registry, False)[0]
        == "check_spelling_or_role"
    )
    assert (
        classify("a", row, dict(article, abstract=""), registry, False)[0]
        == "retrieve_original"
    )
    assert classify("a", row, article, registry, True) == ("hold_notice", [])
    assert (
        classify("a", dict(row, linked_records=1), article, registry, False)[0]
        == "review_version_or_link"
    )
    assert (
        classify("a", row, article, dict(registry, B="1"), False)[0]
        == "check_partner_role"
    )
    assert (
        classify("a", row, article, dict(registry, A="0"), False)[0]
        == "check_target_role"
    )
    assert classify("a sulfate", row, article, registry, False)[0] == "check_index_name"
    row["qualifiers"]["A"].append("analogs & derivatives")
    assert classify("a", row, article, registry, False) == ("check_derivative", [])


def test_replay_index_roles_and_nested_windows():
    result = read(D / "u54-roles.json")
    assert not result["credit"] and not result["clinical_transfer"]
    assert (
        result["pmids"] == 1053
        and sum(result["counts"].values()) == result["directions"] == 1060
    )
    groups = result["groups"]
    assert groups["check_derivative"]["Bromhexine"]["2807621"] == []
    assert "18155054" in groups["inspect_arms"]["Neomycin"]
    assert "4670729" in groups["retrieve_original"]["Stanozolol"]
    links = read(D / "u54-links.json")
    assert links["states"] == {"reciprocal": 55, "no_pmid": 3}
    assert set(links["held"]) <= M["P"]["linked_holds"]()
    gate = D / "u54-preflight.json"
    for pid in ("11303303", "41484582"):
        report = read(gate)
        with pytest.raises(ValueError, match="Unresolved publication notice"):
            M["P"]["check_selection"](
                report,
                {
                    "searches": report["records"][pid]["current"],
                    "findings": [{"pmid": pid}],
                },
            )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        receipts = D / "u54-receipts.json"
        assert (
            M["audit"](
                receipts,
                gate,
                D / "u54-index.json",
                c / "u54-medline.json",
                D / "u54-links.json",
                c / "u54-comments.json",
                c,
            )
            == result
        )
        windows = runpy.run_path(str(ROOT / "scripts/atc3_trial_windows.py"))
        assert windows["audit"](receipts, D / "u54-splits.json", gate, c) == read(
            D / "u54-windows.json"
        )
        cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        assert (
            cli["replay_intake"](
                c / "hits", read(D / "u54-intake.json"), read(receipts)
            )["ready"]
            == 49
        )
