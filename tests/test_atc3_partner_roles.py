"""Two nominee directions can share one article and one decision."""

import os
import runpy
from pathlib import Path

import pytest

S = Path(__file__).resolve().parents[1] / "scripts"
D = S.parent / "docs/architecture/atc3"
M = runpy.run_path(str(S / "atc3_partner_roles.py"))


def test_no_unreviewed_or_duplicate_articles():
    roles = {
        "measurement": {
            "pmids": ["1"],
            "basis": "calcium level",
            "next_step": "check treatment",
        }
    }
    with pytest.raises(ValueError, match="Incomplete"):
        M["assign"]({"1", "2"}, roles)
    with pytest.raises(ValueError, match="Duplicate"):
        M["assign"]({"1"}, {**roles, "exposure": roles["measurement"]})


def test_t62_calcium_reading_does_not_create_drug_pairs():
    review = M["read"](D / "t62-roles.json")
    assert all(M["sha"](D / f) == digest for f, digest in review["inputs"].items())
    assert not review["credit"] and not review["clinical_transfer"]
    assert review["directions"] == 55
    assert len(review["records"]) == 54
    assert M["assign"](set(review["records"]), review["groups"]) == {
        k: v["role"] for k, v in review["records"].items()
    }
    assert review["records"]["19269903"]["names"] == [
        "LEUCOVORIN CALCIUM",
        "TEICOPLANIN",
    ]
    assert review["records"]["33742787"]["role"] == "probe_salt"
    assert review["records"]["11716045"]["role"] == "different_substance"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["report"](
                Path(folder),
                D / "sweep-114-t55b.json",
                D / "sweep-114-t60b.json",
                D / "t60b-status.json",
                review,
            )
            == review
        )
        assert M["read"](D / "t62-preflight.json") == runpy.run_path(
            str(S / "atc3_preflight.py")
        )["collect"](
            Path(folder),
            D / "sweep-114-t60b.json",
            D / "t60b-status.json",
            D / "t62-reuse.json",
        )


def test_t62_distinguishes_patients_from_women_and_keeps_metabolite_warning():
    table = M["read"](D / "t62-tables.json")
    path = D / "t62-preflight.json"
    assert table["preflight_sha256"] == M["sha"](path)
    rows = table["studies"]
    assert sum(rows["41444308"]["measurements"]["arm_n"]) == 344
    assert "328" in rows["41444308"]["basis"]
    assert sum(rows["37959369"]["measurements"]["arm_n"]) == 189
    assert rows["33742787"]["measurements"]["auc_inf_n"] == 12
    assert all(x in rows["33742787"]["basis"] for x in ("4013", "4103"))
    verify = runpy.run_path(str(S / "ddi_update.py"))["xml_hash"]
    for pid, item in rows.items():
        assert not M["read"](path)["records"][pid]["holds"]
        if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            xml = Path(folder) / "review" / (item["pmc"] + ".xml")
            assert verify(xml, pid, item["locator"]) == item["sha256"]
