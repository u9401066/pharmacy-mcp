"""Study numbers locate reports. They do not certify a drug identity or effect."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_trial_mentions.py"))
read = M["read"]


def test_registration_boundaries_and_nonstandard_spellings():
    find = M["mentions"]
    assert not find(
        "ISRCTN7853311 XISRCTN78533119 DRKS000177601 NL72562.041.200 per 1000"
    )
    assert find("ISRCTN 00001111. ChiCTR-IPR-17010970") == [
        ("candidate", "ISRCTN 00001111"),
        ("candidate", "ChiCTR-IPR-17010970"),
    ]
    assert find("ANZCTRN12617001603303 toetsingonline.nl-NL72562.041.20") == [
        ("unverified", "ANZCTRN12617001603303"),
        ("unverified", "NL72562.041.20"),
    ]


def test_no_imputation_across_sections_or_captures(tmp_path, monkeypatch):
    snap = {"through": "v", "snapshot": "a", "patch_sha256": "p"}
    path = tmp_path / "scope.json"
    path.write_text(
        json.dumps(
            dict(snap, records={"NOSCAPINE": {"seats": ["R05D-2"], "needed": 1}})
        )
    )

    def scan(_cache, _sweep, _status, visit):
        visit("a", {"pmid": "1", "title": "Noscapine"})
        visit("b", {"pmid": "1", "title": "Other", "abstract": "ISRCTN12345678"})
        visit("c", {"pmid": "2", "title": "Noscapine ISRCTN", "abstract": "12345678"})
        return dict(snap, conflicts=[]), {"pending": []}, {}

    monkeypatch.setitem(M["S"], "scan", scan)
    assert not M["audit"](tmp_path, path, path, path)["records"]
    snap["snapshot"] = "b"
    with pytest.raises(ValueError, match="Mixed seat"):
        M["audit"](tmp_path, path, path, path)


def test_trial_mentions_and_recovery():
    path = D / "u69-mentions.json"
    idx = read(path)
    review = read(D / "u69-review.json")
    assert not idx["credit"] and not review["credit"]
    assert review["mentions_sha256"] == M["sha"](path)
    assert idx["counts"]["seats"] == 13
    assert len(idx["records"]) == 37
    assert len(review["review_and_next"]) == 40
    assert set(review["review_and_next"]) == set().union(*idx["records"].values())
    assert set(idx["records"]["ISRCTN78533119"]) == {"18947418", "20515600"}
    assert set(idx["records"]["NL72562.041.20"]) == {"37095427", "40028690"}
    assert not idx["targets"]["BENZONATATE"]["linked"]
    drks = review["drks"]
    assert drks["pmid"] in idx["records"][drks["id"]]
    assert drks["target"] == 96 and drks["actual"] == 48
    assert len(review["retrieval"]) == 48
    assert {i["doi"].upper() for i in review["retrieval"] if "doi" in i} == {
        "10.1186/" + k for k in idx["records"] if k.startswith("ISRCTN")
    }
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["audit"](
                Path(folder),
                D / "sweep-114-u66b.json",
                D / "u66b-status.json",
                D / "triage-114-u66b.json",
            )
            == idx
        )
        for r in review["retrieval"]:
            file = Path(folder) / r["file"]
            assert M["sha"](file) == r["sha256"]
            if "doi" in r:
                assert read(file)["message"]["DOI"] == r["doi"]
            if r["key"] == drks["id"]:
                assert all(
                    str(drks[k]) in file.read_text()
                    for k in ("id", "eu", "registered", "updated")
                )
