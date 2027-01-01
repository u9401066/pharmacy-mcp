"""The same PMID in multiple queries or drug directions needs one access attempt."""

import os
import runpy
from pathlib import Path

import pytest

S = Path(__file__).resolve().parents[1] / "scripts"
D = S.parent / "docs/architecture/atc3"
M = runpy.run_path(str(S / "atc3_missing_text.py"))
read = M["read"]


def test_different_pmc_ids_and_corrections_stop_retrieval():
    targets = {"1": {"pairs": {"A": {"b": "retrieve_abstract"}}, "searches": ["page"]}}
    row = {
        "current": ["page"],
        "action": "retrieve_abstract",
        "abstract_sha256": None,
        "holds": [],
    }
    gate = {
        "scope": "preflight_only",
        "credit": False,
        "clinical_transfer": False,
        "current_sha256": {"page": "hash"},
        "through": "test",
        "records": {"1": row},
    }
    captures = {
        "1": [{"pmc": "PMC1", "state": "notice"}, {"pmc": "PMC2", "state": "preview"}]
    }
    result = M["group"](targets, gate, captures)
    assert result["counts"] == {"check_identifiers": 1}
    row["holds"] = ["correction"]
    result = M["group"](targets, gate, {})
    assert result["counts"] == {"quarantine": 1}
    row["abstract_sha256"] = "now available"
    with pytest.raises(ValueError, match="Changed abstract"):
        M["group"](targets, gate, {})


def test_t64_cached_responses_and_compact_delta():
    sweep = D / "sweep-114-t63b.json"
    path = D / "t64-preflight.json"
    targets = M["cohort"](read(sweep))
    assert M["selection"](targets) == read(D / "t64-reuse.json")
    before = read(D / "t64-before.json")
    after = read(D / "t64-after.json")
    plan = read(D / "t64-requests.json")
    current = read(D / "t64-access.json")
    notes = read(D / "t64-notes.json")
    assert notes["preflight_sha256"] == M["sha"](path)
    assert notes["records"].keys() == plan["requests"].keys()
    assert all(d["basis"] and d["next_step"] for d in notes["records"].values())
    assert len(targets) == 67 and current["directions"] == 81
    assert len(before) == 50 and len(after) == 72 and len(plan["requests"]) == 22
    assert set(after) - set(before) == {
        f"t64-full-{pid}.json" for pid in plan["requests"]
    }
    assert not current["credit"] and not current["clinical_transfer"]
    assert all(
        current["records"][pid]["state"] == "seek_other_source"
        for pid in plan["requests"]
    )
    assert not notes["credit"] and not notes["clinical_transfer"]
    with pytest.raises(ValueError, match="Expected a sweep"):
        M["cohort"]({**read(sweep), "credit": True})
    assert current["records"]["28247221"]["state"] == "quarantine"
    assert current["records"]["35381679"]["state"] == "read_content"
    assert not M["R"]["missing_requests"](current)["requests"]
    assert current["records"]["5630743"]["captures"][0]["state"] == "notice"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        prior = M["report"](Path(folder), sweep, path, before)
        assert M["R"]["missing_requests"](prior) == plan
        assert M["report"](Path(folder), sweep, path, after) == current
