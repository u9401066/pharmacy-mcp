"""An exact synonym is insufficient for exposure, salt conversion or therapeutic substitution."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / "scripts"
M = runpy.run_path(str(S / "atc3_salt_identity.py"))
D = M["D"]
P = runpy.run_path(str(S / "atc3_preflight.py"))
read = P["read"]


def test_exclude_related_compounds_and_changed_name_lists():
    entry = {
        "approvalID": "IR84JPZ1RK",
        "deprecated": False,
        "status": "approved",
        "definitionLevel": "COMPLETE",
        "substanceClass": "chemical",
        "_name": M["US"],
        "uuid": "id",
        "version": "24",
        "structure": {"stereochemistry": "ABSOLUTE"},
        "_names": {
            "count": 2,
            "url": "https://gsrs.ncats.nih.gov/api/v1/substances(id)/names",
        },
    }
    names = [{"name": k, "deprecated": False} for k in (M["US"], M["ALT"])]
    synonyms = {
        "InformationList": {
            "Information": [{"CID": 5281072, "Synonym": [M["US"], M["ALT"]]}]
        }
    }
    salt = {
        "CID": 5281072,
        "InChIKey": "NOFOWWRHEPHDCY-DAUURJMHSA-N",
        "MolecularFormula": "C24H29N3O6",
    }
    compounds = {
        "us": salt,
        "uk": salt,
        "ref": {"CID": 1, "InChIKey": "A"},
        "free": {"CID": 2, "InChIKey": "B"},
    }

    def verify(values):
        return M["verify"]({"total": 1, "content": [entry]}, names, values, synonyms)

    assert verify(compounds)["cid"] == 5281072
    for field in ("ref", "free"):
        with pytest.raises(ValueError, match="identity mismatch"):
            verify({**compounds, field: salt})
    names[1]["deprecated"] = True
    with pytest.raises(ValueError, match="literal salt"):
        verify(compounds)


def test_unbound_rescue_remains_outside_fixed_coverage():
    patch = read(D / "progress-114-u71b.json")
    entry = patch["evidence"]["METHYLERGONOVINE MALEATE"]
    assert entry["after"] == {"estradiol 17beta": ["16412806"]}
    assert entry["held"]["nitroglycerin"] == ["107881"]
    assert entry["held"]["oxytocin"] == ["1033698", "26449959"]
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 345, "at_least_3": 320}
    assert patch["seats"]["G02A-2"]["after"] == 1
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert M["audit"](cache) == read(D / "u72-salt.json")
        for tag in ("u70", "u71"):
            P["replay"](cache, D / f"{tag}-preflight.json")
        access = read(D / "u71-access.json")
        assert (
            P["sha"](cache / "hits" / access["retry"]["original"])
            == access["retry"]["sha256"]
        )
        for r in access["sources"].values():
            assert P["sha"](cache / r["file"]) == r["sha256"]
        registry = read(cache / access["sources"]["nct"]["file"])["protocolSection"]
        link = access["records"]["39047141"]
        assert registry["identificationModule"]["nctId"] == link["id"]
        assert registry["designModule"]["enrollmentInfo"]["count"] == link["enrolled"]
        assert (
            registry["statusModule"]["lastUpdatePostDateStruct"]["date"]
            == link["updated"]
        )
