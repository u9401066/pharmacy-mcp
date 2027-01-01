import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_reading_review.py"))
D = ROOT / "docs/architecture/atc3"
read = M["read"]


def test_archived_reviews_match_all_eligible_seats():
    q = read(D / "triage-114-s78b.json")
    a = read(D / "s80-archive-preflight.json")
    r = read(D / "s80-reading.json")
    assert M["selection"](q) == read(D / "s80-archive.json")
    assert len(r["records"]) == 22 and sum(r["counts"].values()) == 38
    assert (
        sum(len(next(iter(row.values()))["seats"]) for row in r["records"].values())
        == 23
    )
    notes = {
        n: {
            pid: {
                k: v
                for k, v in entry.items()
                if k not in {"search", "seats", "receipt_sha256"}
            }
            for pid, entry in rows.items()
        }
        for n, rows in r["records"].items()
    }
    assert M["review"](q, a, notes) == r
    assert M["delta"](r, q, a)["counts"] == {"unchanged": 38}
    assert r["records"]["NYSTATIN"]["21332566"]["reason"] == "conflicting_sources"
    assert r["records"]["DANTROLENE"]["28630284"]["reason"] == "nonclinical"
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["P"]["replay"](Path(cache), D / "s80-archive-preflight.json") == a
    notes["GRISEOFULVIN"]["9029748"]["partners"] = ["theophylline"]
    with pytest.raises(ValueError, match="stale"):
        M["review"](q, a, notes)


@pytest.mark.parametrize(
    "edit,action",
    [
        ("hold", "hold"),
        ("page", "reopen"),
        ("version", "reopen"),
        ("partner", "reopen"),
        ("missing", "new"),
        ("removed", "left_queue"),
    ],
)
def test_reopen_a_changed_candidate_without_adding_credit(edit, action):
    q = read(D / "triage-114-s78b.json")
    a = read(D / "s80-archive-preflight.json")
    r = read(D / "s80-reading.json")
    name = "BISACODYL"
    pid = "1981783"
    row = q["records"][name]
    if edit == "hold":
        a["records"][pid]["holds"] = ["prior_alert"]
    if edit == "page":
        a["current_sha256"][row["search"]] = "a" * 64
    if edit == "version":
        a["records"][pid]["abstract_sha256"] = "b" * 64
    if edit == "partner":
        row["candidates"]["another"] = {pid: "read_title_pair"}
    if edit == "missing":
        del r["records"][name]
    if edit == "removed":
        del q["records"][name]
    diff = M["delta"](r, q, a)
    assert diff["counts"] == {"unchanged": 37, action: 1}
    assert diff["changes"][0]["pmid"] == pid
    assert not diff["credit"] and not diff["clinical_transfer"]
