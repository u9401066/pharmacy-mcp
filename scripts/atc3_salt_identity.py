"""Check two literal maleate names against NCATS GSRS, PubChem and the frozen NHI exemplar."""

import argparse
import hashlib
import json
from pathlib import Path

D = Path(__file__).resolve().parents[1] / "docs/architecture/atc3"
US = "methylergonovine maleate"
ALT = "methylergometrine maleate"


def verify(substances, names, compounds, synonyms):
    if substances["total"] != 1 or len(substances["content"]) != 1:
        raise ValueError("Ambiguous GSRS record")
    entry = substances["content"][0]
    authority = entry["_names"]
    if (
        entry["approvalID"] != "IR84JPZ1RK"
        or entry["deprecated"]
        or entry["status"] != "approved"
        or entry["definitionLevel"] != "COMPLETE"
        or entry["substanceClass"] != "chemical"
        or entry["_name"].lower() != US
        or entry["structure"]["stereochemistry"] != "ABSOLUTE"
        or authority["count"] != len(names)
        or authority["url"]
        != f"https://gsrs.ncats.nih.gov/api/v1/substances({entry['uuid']})/names"
    ):
        raise ValueError("Changed GSRS identity")
    (record,) = synonyms["InformationList"]["Information"]
    if not {US, ALT} <= {
        n["name"].lower() for n in names if not n["deprecated"]
    } or not {US, ALT} <= {n.lower() for n in record["Synonym"]}:
        raise ValueError("Missing literal salt names")
    salt = compounds["us"]
    if (
        salt != compounds["uk"]
        or salt["CID"] != record["CID"]
        or salt["CID"] != 5281072
        or salt["InChIKey"] != "NOFOWWRHEPHDCY-DAUURJMHSA-N"
        or any(
            len({compounds[k][field] for k in ("us", "free", "ref")}) != 3
            for field in ("CID", "InChIKey")
        )
    ):
        raise ValueError("Salt, parent or stereochemical identity mismatch")
    return {
        "unii": entry["approvalID"],
        "gsrs_version": entry["version"],
        "gsrs_id": entry["uuid"],
        "cid": salt["CID"],
        "inchi_key": salt["InChIKey"],
        "formula": salt["MolecularFormula"],
    }


def audit(cache):
    manifest = json.loads((D / "u72-access.json").read_bytes())
    data = {}
    for name, info in manifest["sources"].items():
        path = cache / info["file"]
        if (
            path.parent != cache
            or hashlib.sha256(path.read_bytes()).hexdigest() != info["sha256"]
        ):
            raise ValueError("Changed identity response")
        if info["http"] == 200:
            data[name] = json.loads(path.read_bytes())
    if (
        data["gsrs"]["content"][0]["_names"]["url"]
        != manifest["sources"]["names"]["url"]
    ):
        raise ValueError("Unlinked GSRS names")
    compounds = {}
    for key in ("us", "uk", "ref", "free"):
        (compounds[key],) = data[key]["PropertyTable"]["Properties"]
    result = verify(data["gsrs"], data["names"], compounds, data["salt"])
    volume = D / "volume-114.json"
    identity = D / "identity-114.json"
    exemplar = json.loads(volume.read_bytes())["groups"]["G02A"]["top"][1]
    cohort = json.loads(identity.read_bytes())
    product = cohort["exemplars"][exemplar["example_code"]]
    if (
        cohort["volume_sha256"] != hashlib.sha256(volume.read_bytes()).hexdigest()
        or exemplar["name"] != US.upper()
        or exemplar["example_code"] != "AC21893209"
        or product["status"] != "concordant_fields"
        or product["cancelled"]
        or product["ingredients"] != [US.upper()]
        or product["atcs"] != ["G02AB01"]
        or product["form"] != "注射劑"
    ):
        raise ValueError("Unverified NHI exemplar")
    return {
        "scope": "exact_salt_identity_only",
        "credit": False,
        "clinical_transfer": False,
        "observed": manifest["observed"],
        "identity_sha256": hashlib.sha256(identity.read_bytes()).hexdigest(),
        "access_sha256": hashlib.sha256(
            (D / "u72-access.json").read_bytes()
        ).hexdigest(),
        "seat": "G02A-2",
        "code": exemplar["example_code"],
        "permit": product["permit"],
        "term": US,
        "target": ALT,
        **result,
        "excluded_cids": {
            "methylergonovine": compounds["free"]["CID"],
            "ergonovine maleate": compounds["ref"]["CID"],
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    print(json.dumps(audit(parser.parse_args().cache), ensure_ascii=False, indent=2))
