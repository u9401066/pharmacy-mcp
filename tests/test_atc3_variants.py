"""New reading paths must not transfer salts or score co-mentions."""

import os
import runpy
from pathlib import Path

import pytest

V = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/atc3_variants.py")
)
DATA = V["ROOT"]
FROZEN = V["M"]["read"](DATA / "s54-variants.json")


def test_queries_keep_salts_and_exclude_esters_and_substrings():
    words = V["words"]
    assert words("TRAZODONE HYDROCHLORIDE") == {
        "trazodone": "unqualified",
        "trazodone hcl": "spelling",
    }
    assert words("NEOMYCIN (SULFATE)")["neomycin sulphate"] == "spelling"
    assert words("DULOXETINE( HYDROCHLORIDE)")["duloxetine hydrochloride"] == "spelling"
    assert not words("CLINDAMYCIN (PHOSPHATE)") and not words("MULTIPLE SALTS HCL")
    n = "PILOCARPINE HCL"
    a = {
        "1": {"abstract": "xpilocarpine plus fentanyl AUC"},
        "2": {"abstract": "pilocarpine plus fentanyl AUC"},
        "3": {
            "abstract": "pilocarpine plus fentanyl AUC",
            "publication_types": ["Retracted Publication"],
        },
        "4": {"abstract": "pilocarpine HCl plus fentanyl AUC"},
    }
    evidence = {k: {"after": {}, "held": {}} for k in [n, "FENTANYL"]}
    sources = {"2": {"hash": ["hit"]}}
    for omit, prior in [({"2"}, {}), (set(), {("2", n): ["fentanyl"]})]:
        assert not V["screen"](evidence, [n], a, sources, omit, prior)
    out = V["screen"](evidence, [n], a, sources, set(), {})
    assert list(out) == ["2"] and out["2"]["names"][n]["kind"] == "unqualified"
    assert evidence[n] == {"after": {}, "held": {}}


def test_review_only_and_no_duplicate_credit():
    assert not FROZEN["credit"] and not FROZEN["clinical_transfer"]
    assert FROZEN["counts"] == {"reports": 363, "names": 32, "new_seats_with_leads": 25}
    rows = FROZEN["reports"]
    assert rows["10604827"]["action"] == "check_assay_role"
    assert rows["16968576"]["action"] == "check_formulation"
    assert rows["26706627"]["names"]["PILOCARPINE HCL"]["kind"] == "spelling"
    change = V["diff"](
        FROZEN,
        {**FROZEN, "reports": {k: v for k, v in rows.items() if k != "26706627"}},
    )
    assert not change["added"] and not change["changed"]
    assert change["removed"] == [("26706627", "PILOCARPINE HCL", "fentanyl")]


@pytest.mark.skipif(
    not os.getenv("PHARMACY_ATC3_CAPTURE_DIR"), reason="local search captures"
)
def test_replay_screen():
    assert (
        V["report"](
            DATA / "progress-114-s54b.json",
            DATA / "sweep-114-s54b.json",
            DATA / "s54b-status.json",
            Path(os.environ["PHARMACY_ATC3_CAPTURE_DIR"]),
            [DATA / "s50index-receipts.json"],
        )
        == FROZEN
    )
