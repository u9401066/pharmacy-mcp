"""Only the same report version and same candidate roles can skip another read."""

import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_term_delta.py"))


def test_t16_term_changes_reopen_old_report_for_new_partner():
    delta = M["report"](D / "s65-terms.json", D / "t16-terms.json")
    assert delta == json.loads((D / "t16-term-delta.json").read_bytes())
    assert delta["counts"] == {
        "new_to_recovery": 96,
        "verify_changed_leads": 1,
        "removed": 144,
        "unchanged": 63,
    }
    row = delta["records"]["17309451"]
    assert row["action"] == "verify_changed_leads"
    zinc = "ZINC (ACETATE DIHYDRATE)"
    assert row["after"][zinc]["partners"].keys() - row["before"][zinc][
        "partners"
    ].keys() == {"clindamycin"}
    assert not delta["credit"] and not delta["clinical_transfer"]


def test_changed_page_alone_does_not_reopen_but_changed_abstract_does():
    a, b = [json.loads((D / "t16-terms.json").read_bytes()) for _ in range(2)]
    record = b["reports"]["1962651"]
    record["searches"].append("another-search")
    assert not M["compare"](a, b)["records"]
    record["source"]["abstract_sha256"] = "a" * 64
    assert M["compare"](a, b)["records"]["1962651"]["action"] == "verify_source_change"
    b["identity_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="identity"):
        M["compare"](a, b)
    b["credit"] = True
    with pytest.raises(ValueError, match="uncredited"):
        M["compare"](a, b)
