"""Replay the exact NHI D-penicillamine spelling. Never assign a permit or a route."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1] / "docs/architecture/atc3"
PUBCHEM = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/"
CODES = {"BC17283100", "X000210100", "X000268100"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def presentations(rows):
    result = {}
    for row in rows:
        code = row["藥品代號"].strip()
        if code not in CODES:
            continue
        start, end = (int(row[k]) for k in ("有效起日", "有效迄日"))
        if start > 1141231 or end < 1140101:
            continue
        if (row["成分"].strip(), row["單複方"].strip(), row["ATC代碼"].strip()) != (
            "PENICILLAMINE D- 300 MG",
            "單方",
            "M01CC01",
        ):
            raise ValueError("Changed ingredient")
        item = result.setdefault(
            code, {"periods": [], "name": row["藥品英文名稱"].strip()}
        )
        if item["name"] != row["藥品英文名稱"].strip():
            raise ValueError("Ambiguous trade name")
        item["periods"].append([start, end])
    if (
        result.keys() != CODES
        or result["X000210100"]["name"] != "TROLOVOL 300MG FILM-COATED TABLET"
        or "(D-PENICILLAMINE 300MG)" not in result["X000268100"]["name"]
    ):
        raise ValueError("Missing literal NHI spelling witness")
    return result


def report(master, cache):
    volume = ROOT / "volume-114.json"
    members = ROOT / "t54-members.json"
    group = json.loads(members.read_bytes())["seats"]["M01C-1"]
    if (
        set(group["codes"]) != CODES
        or group["example_code"] != "X000210100"
        or group["name"] != "PENICILLAMINE D-"
        or json.loads(volume.read_bytes())["source_hashes"]["23715"] != sha(master)
    ):
        raise ValueError("Changed NHI baseline")
    with master.open(encoding="utf-8-sig", newline="") as stream:
        products = presentations(csv.DictReader(stream))
    lookups = {}
    for i, (term, cid) in enumerate(
        [
            ("D-penicillamine", 5852),
            ("L-penicillamine", 92863),
            ("Trolovol", 5852),
            ("DL-penicillamine", 4727),
        ],
        1,
    ):
        f = cache / f"u19-{i}.json"
        (hit,) = json.loads(f.read_bytes())["InformationList"]["Information"]
        if hit["CID"] != cid or term.casefold() not in {
            n.casefold() for n in hit["Synonym"]
        }:
            raise ValueError("Unbound stereoisomer")
        lookups[term] = {
            "url": PUBCHEM + "name/" + quote(term) + "/synonyms/JSON",
            "sha256": sha(f),
            "cid": cid,
        }
    props = cache / "u19-props.json"
    rows = json.loads(props.read_bytes())["PropertyTable"]["Properties"]
    if len(rows) != 3 or {r["CID"]: r["InChIKey"] for r in rows} != {
        5852: "VVNCNSJFMMFHPL-VKHMYHEASA-N",
        92863: "VVNCNSJFMMFHPL-GSVOUGTGSA-N",
        4727: "VVNCNSJFMMFHPL-UHFFFAOYSA-N",
    }:
        raise ValueError("Unexpected stereochemistry")
    return {
        "scope": "ingredient_spelling_only",
        "clinical_transfer": False,
        "credit": False,
        "observed": "2027-01-02",
        "nhi": "https://data.gov.tw/dataset/23715",
        "master_sha256": sha(master),
        "volume_sha256": sha(volume),
        "members_sha256": sha(members),
        "seat": "M01C-1",
        "term": group["name"],
        "target": "d-penicillamine",
        "source_ingredient": "PENICILLAMINE D- 300 MG",
        "representative": group["example_code"],
        "permit_status": "no_locator",
        "products": products,
        "cancelled": group["cancelled"],
        "lookups": lookups,
        "properties": {
            "url": PUBCHEM
            + "cid/4727,5852,92863/property/MolecularFormula,InChIKey,IUPACName/JSON",
            "sha256": sha(props),
            "rows": rows,
        },
        "limits": "PubChem 反序查詢 penicillamine D- 回傳 HTTP 404。同義詞集合混有其他構型，僅憑名稱不足。健保同碼兩欄明列 D 型，另以代表商品與結構核對。未取得代表碼藥證，不移用同席品項的藥證、劑型或產品適用性。",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("master", type=Path)
    parser.add_argument("cache", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.master, args.cache), ensure_ascii=False, indent=2))
