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


def test_probe_terms_must_match_first_positive_clause_and_every_page():
    bind = M["probe_targets"]
    pages = {"a": {"id": "a", "q": "(salt[tiab] OR brand[tiab]) AND (response[tiab])"}}
    row = {"index_term": "Parent", "pages": ["a"], "terms": ["salt", "brand"]}
    assert bind(pages, [row]) == {"a": "Parent"}
    for case in [
        [],
        [row, row],
        [dict(row, terms=["salt"])],
        [dict(row, terms=["response"])],
        [dict(row, pages=["b"])],
        [dict(row, terms=["salt", "brand[tiab]"])],
        [dict(row, credit=True)],
    ]:
        with pytest.raises(ValueError):
            bind(pages, case)
    with pytest.raises(ValueError):
        bind({"a": {"id": "a", "q": "NOT " + pages["a"]["q"]}}, [row])


def test_probe_replay_retains_generic_index_and_control_uncertainty():
    result = read(D / "u65-roles.json")
    assert (
        result["index_terms_only"]
        and not result["clinical_transfer"]
        and not result["credit"]
    )
    assert (
        result["directions"] == result["pmids"] == sum(result["counts"].values()) == 83
    )
    groups = result["groups"]
    label = "Botulinum Toxins, Type A"
    assert groups["check_index_name"][label]["9100185"] == []
    assert groups["check_partner_role"][label]["16793901"] == []
    assert groups["check_spelling_or_role"][label]["27079589"] == ["Bupivacaine"]
    assert groups["check_target_role"]["Somatostatin"]["6134603"] == []
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        receipts = D / "u65-receipts.json"
        assert (
            M["audit"](
                receipts,
                D / "u65-preflight.json",
                D / "u65-index.json",
                c / "u65-medline.json",
                D / "u65-links.json",
                c / "u65-comments.json",
                c,
                targets=D / "u65-targets.json",
            )
            == result
        )
        cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        assert (
            cli["replay_intake"](
                c / "hits", read(D / "u65-intake.json"), read(receipts)
            )["ready"]
            == 9
        )
        batch = runpy.run_path(str(ROOT / "scripts/atc3_reading_batch.py"))
        review = read(D / "u64-review.json")
        assert (
            batch["batch"](
                D / "sweep-114-u56b.json",
                D / "sweep-114-u63b.json",
                D / "reading-changes-u63b.json",
                c,
                review["records"],
            )
            == review
        )
