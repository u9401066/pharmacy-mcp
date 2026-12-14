"""Reconcile product-specific declarations and preserve unresolved label terms."""

import argparse
import json
from pathlib import Path

from tw_formulation_cough import check_products
from tw_formulation_followup import NAMES
from tw_formulation_html import parse_line
from tw_formulation_preparations import label_pair
from tw_formulation_scans import pinned
from tw_small_products import check_file

from pharmacy_mcp.domain.models.tw_formulation import (
    DECLARATIONS,
    DeclarationStop,
    DeclaredFormula,
    PreparationBatch,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs

PROOF = "ff2b1abe08e837bf557ea8ea913b1e155534900906640fc409c417321d070fb9"
PREVIOUS = "20261214r-formulas"
SUBSTANCES = {
    "4800003250": ("S3V868548T", "Terpin hydrate", "C10H20O2.H2O"),
    "8810102510": ("T3557LWB27", "FURSULTIAMINE HYDROCHLORIDE", "C17H26N4O3S2.ClH"),
    "8810181700": ("M572600E5P", "THIAMINE HYDROCHLORIDE", "C12H17N4OS.Cl.ClH"),
    "4800003310": ("IPZ5GQ4MX4", "TIPEPIDINE CITRATE", "C15H17NS2.C6H8O7"),
}
HEADINGS = {
    "衛署藥製字第016588號": (
        "有效成分及含量有效成分及含量：有效成分每錠中含有",
        "tablet",
        "4800003250",
    ),
    "衛署藥輸字第025270號": (
        "有效成分及含量每顆膠囊中含有下列成分：",
        "capsule",
        "8810102510",
    ),
}


def substance_names(folder, refs):
    docs = {
        k: json.loads(check_file(folder / f"decl-{k}.json", v)) for k, v in refs.items()
    }
    for key, name, formula in SUBSTANCES.values():
        record = docs[key]
        terms = {n["name"] for n in docs[key + "-names"] if not n["deprecated"]}
        if (
            record["approvalID"] != key
            or record["_name"] != name
            or name not in terms
            or record["status"] != "approved"
            or record["deprecated"]
            or record["structure"]["formula"] != formula
            or record["version"] != refs[key]["version"]
            or record["_names"]["url"] != refs[key + "-names"]["url"]
            or key == "M572600E5P"
            and "THIAMINE HCL" not in terms
            or {"BIOTAMINE", "ASTRAZAN"} & {t.upper() for t in terms}
        ):
            raise ValueError("Changed registry identity or alias evidence")


def parse_declaration(p, active):
    header, basis, code = HEADINGS[p]
    if not active.startswith(header):
        raise ValueError("Changed unit basis")
    aliases = {
        **NAMES,
        "vitaminc": "8816000100",
        "phenylephrinehcl": "1212002310",
        DECLARATIONS[code][1].replace(" ", ""): code,
    }
    amounts = {}
    for name, amount in parse_line(active[len(header) :]):
        matched = aliases.get(name.lower())
        if not matched or matched in amounts:
            raise ValueError("Unverified or repeated ingredient")
        amounts[matched] = amount
    if code not in amounts:
        raise ValueError("Missing declaration")
    return basis, amounts


def collect(folder):
    ledger = pinned("tw-declarations-r11-v34.json", PROOF)
    base = pinned("tw-profile-gaps-r4-v33.json", ledger["baseline_sha256"])
    cohort = {
        r["permit"]: r["missing_codes"][0]
        for r in base["gaps"]
        if len(r["missing_codes"]) == 1 and r["missing_codes"][0] in SUBSTANCES
    }
    before, digest = load_profiles(PREVIOUS)
    if (
        cohort != {p: v["code"] for p, v in ledger["permits"].items()}
        or digest != ledger["base_sha256"]
        or digest != base["profile_sha256"]
    ):
        raise ValueError("Changed declaration cohort")
    substance_names(folder, ledger["references"])
    permits = {}
    stops = {}
    for p, note in ledger["permits"].items():
        common, active = label_pair(folder, p, note, "decl")
        key = SUBSTANCES[note["code"]][0]
        if key != note["unii"]:
            raise ValueError("Different reference substance")
        refs = {k: v for k, v in ledger["references"].items() if k.startswith(key)}
        if p in HEADINGS:
            basis, amounts = parse_declaration(p, active)
            code = HEADINGS[p][2]
            if note["code"] != code or note["registered"] != DECLARATIONS[code][0]:
                raise ValueError("Different registered declaration")
            permits[p] = DeclaredFormula(
                **common,
                basis=basis,
                mg_by_code=amounts,
                code=code,
                reference_unii=key,
                references=refs,
            )
            continue
        if active is not None:
            amount = note["label_amount"]
            expected = "ThiamineHydrochloride" + (
                "------7.0mg" if amount == "7" else "(8mg)"
            )
            if active.count(expected) != 1 or "biotamine" in active.lower():
                raise ValueError("Changed alias evidence")
        if "prior_check_sha256" in note:
            prior = before.product_checks.permits[p]
            if (
                prior["stop"] != "alias"
                or rows_digest([prior]) != note["prior_check_sha256"]
                or prior["indexed"] != note["first"]
            ):
                raise ValueError("Changed retained alias stop")
            continue
        box = note.get("box")
        if box and not check_file(folder / f"decl-box-{p[-7:-1]}.pdf", box).startswith(
            b"%PDF-"
        ):
            raise ValueError("Changed package document")
        stops[p] = DeclarationStop(
            **common,
            references=refs,
            box=box,
            **{
                k: note[k]
                for k in (
                    "reason",
                    "product_hashes",
                    "code",
                    "registered",
                    "label_name",
                    "label_basis",
                    "label_amount",
                    "label_unit",
                    "printed_permit",
                    "differences",
                    "next_step",
                )
            },
        )
    return (
        {
            "version": "tw-profile/34",
            "base_sha256": digest,
            "exports": before.formulas.exports,
            "permits": permits,
            "stops": stops,
        },
        base,
        ledger,
    )


def verify_declarations(folder, batch):
    if batch != PreparationBatch(**collect(folder)[0]):
        raise ValueError("Changed declarations")
    print(
        len(batch.permits),
        "declarations,",
        len(batch.stops),
        "new stops, one retained alias stop",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("r4", "r11", "folder", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    values, base, ledger = collect(args.folder)
    batch = PreparationBatch(**values)
    check_products(batch, base, args.r4, args.r11, PREVIOUS, "incomplete")
    previous = load_profiles(PREVIOUS)[0]
    for db in [args.r4, args.r11]:
        for record in profile_inputs(db, list(ledger["permits"]))[1]:
            p = record["permit"]
            note = ledger["permits"][p]
            rows = [e["attributes"] for e in record["edges"] if e["source"] == 43]
            if (
                rows_digest(rows) != note["rows_sha256"]
                or (
                    "prior_check_sha256" in note
                    and previous.resolve(record).get("formulation_stop") != "alias"
                )
                or (
                    note.get("reason") == "ingredient_name_conflict"
                    and [
                        (r["成分名稱"], r["含量"], r["含量單位"])
                        for r in rows
                        if r["成分代碼"] == "4800002800"
                    ]
                    != [(note["differences"]["4800002800"][0], "4.000000", "MG")]
                )
            ):
                raise ValueError("Changed ingredient evidence")
    with args.out.open("x") as f:
        f.write(batch.model_dump_json(indent=2) + "\n")
