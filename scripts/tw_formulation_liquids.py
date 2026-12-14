"""Recheck single-insert liquids with one or two missing ingredient codes."""

import argparse
import json
import re
from pathlib import Path

from tw_formulation_cough import check_products
from tw_formulation_followup import NAMES
from tw_formulation_html import parse_line
from tw_formulation_preparations import label_pair
from tw_formulation_scans import pinned
from tw_small_products import check_file

from pharmacy_mcp.domain.models.tw_formulation import (
    EXTRACT_CODE,
    LiquidBatch,
    LiquidFormula,
    LiquidStop,
    PortionBatch,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs

PROOF = "fe1f61f01f34f76c504013cfb2e61ad20a4c08520e069357f8875e82938d4745"
PREVIOUS = "20261214t-formulas"
HEADS = {
    "008544": ("每100cc中含有", "Glycyrrhiza Extract", EXTRACT_CODE),
    "003809": ("有效成分及含量EachmLcontains:", "Glycyrrhiza Extract", "9200004405"),
    "010743": (
        "有效成分及含量每ml含有：有效成分及含量：",
        "Ext. Glycyrrhiza",
        "9200004405",
    ),
    "033287": ("有效成分及含量每毫升含有", "Glycyrrhiza Ext.", EXTRACT_CODE),
}
NAMES_BY_UNII = {
    "52V8BVV7FX": (
        "METHOXYPHENAMINE HYDROCHLORIDE",
        "METHOXYPHENAMINE HCL",
        "C11H17NO.ClH",
    ),
    "9T65I06326": ("Caffeine monohydrate", "CAFFEINE HYDRATE", "C8H10N4O2.H2O"),
    "Z0CG3115FG": (
        "DEXTROMETHORPHAN HYDROBROMIDE ANHYDROUS",
        "DEXTROMETHORPHAN HYDROBROMIDE ANHYDROUS",
        "C18H25NO.BrH",
    ),
}


def references(folder, ledger):
    docs = {
        k: json.loads(check_file(folder / f"liquid-{k}.json", meta))
        for k, meta in ledger["references"].items()
    }
    for key, (name, synonym, formula) in NAMES_BY_UNII.items():
        record = docs[key]
        names = {v["name"] for v in docs[key + "-names"] if not v["deprecated"]}
        if (
            record["approvalID"] != key
            or record["_name"] != name
            or {name, synonym} - names
            or record["structure"]["formula"] != formula
            or record["status"] != "approved"
            or record["deprecated"]
            or record["version"] != ledger["references"][key]["version"]
            or record["_names"]["url"] != ledger["references"][key + "-names"]["url"]
        ):
            raise ValueError("Changed GSRS reference")
    if not check_file(folder / "liquid-jp.pdf", ledger["nomenclature"]).startswith(
        b"%PDF-"
    ):
        raise ValueError("Expected JP XVIII")


def amounts(k, active, note):
    heading, label, extract = HEADS[k]
    if active is None:
        if k != "008544" or note["heading"] != heading:
            raise ValueError("Unverified volume")
        items = [(name.replace(" ", ""), mg) for name, mg in note["printed_mg"].items()]
    else:
        if not active.startswith(heading):
            raise ValueError("Changed liquid heading")
        body = active[len(heading) :]
        if k == "010743":
            if not body.endswith("。"):
                raise ValueError("Incomplete panel")
            items = []
            for part in body[:-1].split(","):
                m = re.fullmatch(r"([A-Za-z.-]+)\(([0-9]+(?:\.[0-9]+)?)mg\)", part)
                if not m:
                    raise ValueError("Unrecognized term or unit")
                items.append(m.groups())
        else:
            items = parse_line(
                body.replace("GlycyrrhizaExt.", "GlycyrrhizaExt")
                if k == "033287"
                else body
            )
    aliases = {
        **NAMES,
        "methoxyphenaminehcl": "1212001710",
        "dihydroxypropyltheophylline": "8600000800" if k == "008544" else "8600100403",
        "guaiacolglycerinether": "4800001470" if k == "003809" else "4800001420",
        "caffeinehydrate": "2820000460",
        label.replace(" ", "").lower().rstrip("."): extract,
    }
    result = {}
    for name, mg in items:
        code = aliases.get(name.lower())
        if not code or code in result:
            raise ValueError("Unknown or duplicate component")
        result[code] = mg
    if extract not in result or k == "010743" and result != note["box_mg"]:
        raise ValueError("Missing or conflicting label")
    return result


def collect(folder):
    ledger = pinned("tw-liquids-r11-v36.json", PROOF)
    base = pinned("tw-profile-gaps-r4-v35.json", ledger["baseline_sha256"])
    before, digest = load_profiles(PREVIOUS)
    if digest != ledger["base_sha256"] or digest != base["profile_sha256"]:
        raise ValueError("Different previous profile")
    references(folder, ledger)
    permits = {}
    stops = {}
    for p, note in ledger["permits"].items():
        k = p[-7:-1]
        common, active = label_pair(folder, p, note, "liquid")
        for i, box in enumerate(note["boxes"]):
            if not check_file(folder / f"liquid-box-{k}-{i}.pdf", box).startswith(
                b"%PDF-"
            ):
                raise ValueError("Changed packaging")
        unii = (
            "52V8BVV7FX"
            if k in {"008544", "014467", "003486", "003809", "033580", "058952"}
            else "9T65I06326"
            if k == "033287"
            else "Z0CG3115FG"
            if k == "011170"
            else None
        )
        common.update(
            boxes=note["boxes"],
            product_hashes=note["product_hashes"],
            printed_permit=note.get("printed_permit"),
            references={
                key: ref
                for key, ref in ledger["references"].items()
                if unii and key.startswith(unii)
            },
        )
        if "reason" in note:
            if active and any(
                label.replace(" ", "") not in active
                for _, label in note["differences"].values()
            ):
                raise ValueError("Changed discrepancy")
            stops[p] = LiquidStop(
                **common,
                box_mg_by_code=note.get("box_mg_by_code"),
                **{key: note[key] for key in ("reason", "differences", "next_step")},
            )
        else:
            heading, label, _ = HEADS[k]
            permits[p] = LiquidFormula(
                **common,
                basis="100mL" if k == "008544" else "mL",
                marks=note.get("marks"),
                heading=heading,
                extract_label=label,
                nomenclature=ledger["nomenclature"],
                mg_by_code=amounts(k, active, note),
            )
    return {
        "version": "tw-profile/36",
        "base_sha256": digest,
        "exports": before.formulas.exports,
        "permits": permits,
        "stops": stops,
    }, base


def verify_liquids(folder, batch):
    if batch != LiquidBatch(**collect(folder)[0]):
        raise ValueError("Changed liquid evidence")
    print(len(batch.permits), "verified liquids,", len(batch.stops), "documented stops")


def cohort(db, base):
    before, _ = load_profiles(PREVIOUS)
    prior = {p for b in before.combinations for p in getattr(b, "stops", {})}
    prior.update(
        p
        for b in before.combinations
        if isinstance(b, PortionBatch)
        for p in b.portions
    )
    eligible = [
        r["permit"]
        for r in base["gaps"]
        if r["permit"] not in prior
        and len(r["missing_codes"]) <= 2
        and {EXTRACT_CODE, "9200004405", "9200004601"}.intersection(r["missing_codes"])
    ]
    return {
        r["permit"]
        for r in profile_inputs(db, eligible)[1]
        if sum(
            len(e["attributes"]["insert_urls"]) for e in r["edges"] if e["source"] == 39
        )
        == 1
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("r4", "r11", "folder", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    values, base = collect(args.folder)
    batch = LiquidBatch(**values)
    for db in (args.r4, args.r11):
        if cohort(db, base) != batch.permits.keys() | batch.stops.keys():
            raise ValueError("Changed extract cohort")
    check_products(batch, base, args.r4, args.r11, PREVIOUS, "incomplete")
    with args.out.open("x") as f:
        f.write(batch.model_dump_json(indent=2) + "\n")
