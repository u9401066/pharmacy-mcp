"""Do not admit a flagged paper, or call a comment a correction."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_index_links.py"))
P = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
read = M["read"]


def test_relations_cross_check_and_replay():
    x = read(D / "u22-links.json")
    assert x["states"] == {"reciprocal": 51, "no_pmid": 10}
    assert len(x["records"]) == 96 and len(x["held"]) == 29
    assert not x["credit"] and not x["clinical_transfer"]
    assert P["linked_holds"]() == set(x["held"]) | {"28679103"} | set(
        read(D / "u54-links.json")["held"]
    )
    for pid, target, kind in [
        ("27529073", "42231610", "ExpressionOfConcernIn"),
        ("11731678", "11230611", "CommentOn"),
        ("37801707", "38300612", "CommentIn"),
    ]:
        edge = x["records"][pid]["links"][0]
        assert (
            edge["kind"] == kind
            and edge["pmid"] == target
            and edge["state"] == "reciprocal"
        )
    assert not x["records"]["11230611"]["hold"]
    assert x["records"]["11230611"]["links"][0]["state"] == "no_pmid"
    gate = read(D / "u21-preflight.json")

    def select(pid):
        P["check_selection"](
            gate,
            {"searches": gate["records"][pid]["current"], "findings": [{"pmid": pid}]},
        )

    for pid in ("27529073", "20233197"):
        with pytest.raises(ValueError, match="Unresolved publication notice"):
            select(pid)
    select("37801707")
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert (
            M["audit"](
                D / "u21-preflight.json",
                D / "u22-index.json",
                cache / "u22raw.json",
                cache / "u22links.json",
            )
            == x
        )


def test_incorrect_reverse_direction_is_not_a_confirmation():
    def entry(pid, other, kind):
        return {
            "citation": {"PMID": pid, "CommentsCorrectionsList": [{"PMID": other}]},
            "version": "1",
            "relations": [kind],
        }

    raw = {"11": entry("11", "12", "ErratumIn"), "12": entry("12", "11", "CommentOn")}
    first = M["relationships"](raw, {"11"})["11"]
    assert first["hold"] and first["links"][0]["state"] == "unconfirmed"
    raw["12"]["relations"] = []
    with pytest.raises(ValueError):
        M["relationships"](raw, {"11"})


def test_title_only_selection_and_recovery():
    x = read(D / "u22-followup.json")
    for f, digest in x["inputs"].items():
        assert M["sha"](D / f) == digest
    assert not x["clinical_transfer"] and not x["credit"]
    gate = read(D / "u21-preflight.json")["records"]
    missing = {pid for pid, item in gate.items() if not item["abstract_sha256"]}
    assert len(x["records"]) == 11 and len(x["unrequested"]) == 37
    assert len(missing) == 48 and missing == set(x["unrequested"]) | x["records"].keys()
    groups = {pid: note["captures"] for pid, note in x["records"].items()}
    assert all(note["reason"] and note["next_step"] for note in x["records"].values())
    assert groups["11731678"][0]["state"] == "notice"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        methods = runpy.run_path(str(ROOT / "scripts/atc3_methods.py"))
        files = [r["file"] for group in groups.values() for r in group]
        assert methods["cached_responses"](Path(folder) / "review", files) == groups
