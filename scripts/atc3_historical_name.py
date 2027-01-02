"""Replay a historical ingredient spelling without reviving a cancelled product."""

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "docs/architecture/atc3"
SEAT = "A11H-3"
CODE = "N016796100"
PERMIT = "內衛藥製字第016796號"
INGREDIENT = "RIBOFLAVIN (=VIT B2)"
REGISTERED = "RIBOFLAVIN (VIT B2)"
ATC = "A11HA04"
PDF = "52eac7e9f0455292f88c48a2f25eb6261baf9c038a7a7331ec0369a9d4494956"
WHO = "https://atcddd.fhi.no/atc_ddd_index/?code=A11HA04"
PUG = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/"
PROPERTIES = "/property/MolecularFormula,InChIKey,IUPACName/JSON"


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def presentations(group, members, product):
    row = members["seats"][SEAT]
    if (
        group["name"] != INGREDIENT
        or group["example_code"] != CODE
        or group["example_ingredient"] != INGREDIENT + " 10 MG"
        or group["atc"] != [ATC]
        or group["products"] != 15
        or row["name"] != INGREDIENT
        or row["example_code"] != CODE
        or len(set(row["codes"])) != 15
        or CODE not in row["codes"]
        or row["codes"] != row["cancelled"]
        or product["permit"] != PERMIT
        or product["ingredients"] != [REGISTERED]
        or product["form"] != "錠劑"
        or product["cancelled"] != ["已註銷"]
        or product["atcs"] != [ATC]
        or product["atc"] != ATC
    ):
        raise ValueError("Changed historical representative")
    result = {}
    for code in row["codes"]:
        item = members["products"][code]
        if (
            item["ingredients"] != [REGISTERED]
            or item["form"] != "錠劑"
            or item["cancelled"] != ["已註銷"]
            or item["atcs"] != [ATC]
            or item["atc"] != ATC
            or item["source_ingredient"]
            not in (INGREDIENT + " 5 MG", INGREDIENT + " 10 MG")
            or (
                code == CODE
                and (
                    item["permit"] != PERMIT
                    or item["source_ingredient"] != group["example_ingredient"]
                )
            )
        ):
            raise ValueError(f"Unverified presentation {code}")
        result[code] = item["source_ingredient"]
    return result


def receipt(path, url):
    meta = read(path.with_suffix(".json"))
    if (
        meta["url"] != url
        or meta["source"] != url
        or str(meta["code"]) != "200"
        or meta["sha256"] != sha(path)
        or datetime.fromisoformat(meta["observed"]).tzinfo is None
    ):
        raise ValueError("Wrong historical capture")
    return meta


def replay(cache):
    volume, identity, members = [
        ROOT / f for f in ("volume-114.json", "identity-114.json", "t54-members.json")
    ]
    cohort = read(members)
    if any(cohort["inputs"][f.name] != sha(f) for f in [volume, identity]):
        raise ValueError("Mixed cohorts")
    product = read(identity)["exemplars"][CODE]
    codes = presentations(read(volume)["groups"]["A11H"]["top"][2], cohort, product)
    label = cache / "pklabels" / f"{SEAT}-1.raw"
    (url,) = product["inserts"]
    pdf = receipt(label, url)
    if pdf["sha256"] != PDF or not url.startswith("https://mcp.fda.gov.tw/insert/"):
        raise ValueError("Re-read the scanned page")
    atc = cache / "u23-atc.raw"
    who = receipt(atc, WHO)
    html = atc.read_text(encoding="latin-1")
    if html.count(
        '<tr><td>A11HA04&nbsp;</td><td><a href="./?code=A11HA04">riboflavin (vit B2)</a>'
    ) != 1 or not re.search(r"Last updated:\s*2026-12-23", html):
        raise ValueError("Changed ATC entry")
    chemistry = {}
    for tag, term in (
        ("rib", "riboflavin"),
        ("b2", "vitamin%20B2"),
        ("sod", "riboflavin%205-phosphate%20sodium"),
    ):
        path = cache / f"u23-{tag}.raw"
        meta = receipt(path, PUG + term + PROPERTIES)
        (compound,) = read(path)["PropertyTable"]["Properties"]
        chemistry[tag] = {**meta, "cid": compound["CID"], "key": compound["InChIKey"]}
    if (
        chemistry["rib"]["cid"] != 493570
        or chemistry["b2"]["cid"] != 493570
        or chemistry["rib"]["key"] != "AUNGANRZJHBGPY-SCRDCRAPSA-N"
        or chemistry["rib"]["key"] != chemistry["b2"]["key"]
        or chemistry["sod"]["cid"] != 60148431
        or chemistry["sod"]["key"] == chemistry["rib"]["key"]
    ):
        raise ValueError("Different chemical identity")
    return {
        "scope": "historical_spelling_only",
        "credit": False,
        "clinical_transfer": False,
        "inputs": {p.name: sha(p) for p in (volume, identity, members)},
        "seat": SEAT,
        "code": CODE,
        "term": INGREDIENT,
        "registered": REGISTERED,
        "target": "riboflavin",
        "atc": ATC,
        "who": {**who, "updated": "2026-12-23"},
        "tfda": {
            "jurisdiction": "TW",
            "permit": PERMIT,
            "cancelled": product["cancelled"],
            "modified": product["modified"],
            "capture": pdf,
            "page": 1,
            "method": "visual",
            "locator": "右上證號、英文品名、組成欄",
            "ingredient": "Riboflavin",
            "mg_per_tablet": 10,
            "limits": "掃描頁未列具名合用藥，無法判定仿單生效日期、批次或實際供應狀態。",
        },
        "codes": codes,
        "pubchem": chemistry,
        "unavailable": {
            "https://ods.od.nih.gov/factsheets/Riboflavin-HealthProfessional/": 403,
            PUG + "riboflavin%205-phosphate" + PROPERTIES: 404,
        },
        "next_step": "查註銷時間、給付申報期間及原始版本。不得將磷酸酯、鈉鹽或其他品項套入。",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    print(json.dumps(replay(parser.parse_args().cache), indent=2, ensure_ascii=False))
