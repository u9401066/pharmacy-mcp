"""Recheck declared ingredients without inferring purity or correcting units."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from tw_formulation_cough import check_products
from tw_formulation_followup import NAMES
from tw_formulation_html import parse_line, sections
from tw_formulation_scans import pinned
from tw_small_products import check_file

from pharmacy_mcp.domain.models.tw_facts import indication_text
from pharmacy_mcp.domain.models.tw_formulation import (
    DeclaredFormula,
    PreparationBatch,
    PreparationStop,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs

PROOF = "39153df36dd68f5151af3a8479c8d310f9e8ac6f7e36a00e18f29c3edd4f8cea"
PREVIOUS = "20261214q-formulas"
HEADINGS = {
    "內衛藥製字第001097號": (
        "有效成分及含量每一膠囊中含有：",
        "capsule",
        "8832000200",
        "E750O06Y6O",
    ),
    "衛署藥製字第041687號": (
        "有效成分及含量每錠中含有：【有效成分及含量】",
        "tablet",
        "8832000200",
        "E750O06Y6O",
    ),
    "衛部藥製字第061804號": (
        "有效成分及含量有效成分及含量(每錠)",
        "tablet",
        "8816000152",
        "PQ6CK8PD0R",
    ),
}


def compare_names(docs):
    for key, name, formula in [
        ("E750O06Y6O", "HESPERIDIN", "C28H34O15"),
        ("PQ6CK8PD0R", "Ascorbic Acid", "C6H8O6"),
    ]:
        record = docs[key]
        terms = {n["name"] for n in docs[key + "-names"] if not n["deprecated"]}
        if (
            record["approvalID"] != key
            or record["_name"] != name
            or name not in terms
            or record["status"] != "approved"
            or record["deprecated"]
            or record["structure"]["formula"] != formula
        ):
            raise ValueError("Changed substance record")
    keys = {}
    for item in docs["structures"]["PropertyTable"]["Properties"]:
        term = item["Title"].lower()
        if (
            docs[term]["IdentifierList"]["CID"] != [item["CID"]]
            or item["MolecularFormula"] != "C28H34O15"
        ):
            raise ValueError("Changed compound lookup")
        keys[str(item["CID"])] = item["InChIKey"]
    if set(keys) != {"10621", "53477767"} or len(set(keys.values())) != 2:
        raise ValueError("Expected two structure keys")
    return keys


def parse_ingredients(p, active):
    heading, basis, code, unii = HEADINGS[p]
    if not active.startswith(heading):
        raise ValueError("Missing exact unit heading")
    body = active[len(heading) :]
    if "061804" in p:
        for old, new in [
            ("Riboflavin(VitaminB2)", "Riboflavin"),
            ("CoatedAscorbicAcid(VitaminC)", "CoatedAscorbicAcid"),
        ]:
            if body.count(old) != 1:
                raise ValueError("Changed qualifier")
            body = body.replace(old, new)
    if "041687" in p:
        if not body.endswith("。"):
            raise ValueError("Missing formula boundary")
        items = []
        for part in body[:-1].split("、"):
            (one,) = parse_line(part)
            items.append(one)
    else:
        items = parse_line(body)
    aliases = {
        **NAMES,
        "calciumpantothenate": "8812300200",
        "hesperidin": "8832000200",
        "coatedascorbicacid": "8816000152",
    }
    amounts = {}
    for name, mg in items:
        matched = aliases.get(name.lower())
        if not matched or matched in amounts:
            raise ValueError("Unknown or repeated ingredient")
        amounts[matched] = mg
    return basis, code, unii, amounts


def label_pair(folder, p, note, prefix):
    html = note["section"] == "1.1"
    suffix = ".html" if html else ".pdf"
    first, last = [
        check_file(folder / f"{prefix}-{t}-{p}{suffix}", note[t])
        for t in ("first", "latest")
    ]
    common = dict(
        **note["first"],
        latest_sha256=note["latest"]["document_sha256"],
        latest_at=note["latest"]["observed_at"],
        observation_sha256=rows_digest([note]),
        url=note["url"],
        section=note["section"],
        jurisdiction="TW",
        effective_on=None,
        form=note["form"],
        rows_sha256=note["rows_sha256"],
        review="unreviewed",
        method="html_active_section" if html else "agent_page_transcription",
    )
    if html:
        for raw in (first, last):
            active, indication, table = sections(p, raw)
            if (
                table
                or sha256(active.encode()).hexdigest() != note["active_sha256"]
                or sha256(indication_text(indication).encode()).hexdigest()
                != note["indication_sha256"]
            ):
                raise ValueError("Changed label sections")
        return common, active
    if first != last or not first.startswith(b"%PDF-"):
        raise ValueError("Changed PDF")
    return common, None


def evidence(folder, p, note, refs, keys):
    common, active = label_pair(folder, p, note, "prep")
    if active is not None:
        basis, code, unii, amounts = parse_ingredients(p, active)
        return DeclaredFormula(
            **common,
            basis=basis,
            code=code,
            mg_by_code=amounts,
            reference_unii=unii,
            references={k: v for k, v in refs.items() if k.startswith(unii)},
        )
    if note["reason"] == "equivalent_mass":
        return None
    conflict = note["reason"] == "identity_conflict"
    return PreparationStop(
        **common,
        **{
            k: note[k]
            for k in (
                "reason",
                "code",
                "next_step",
                "printed_permit",
                "permit_page",
                "label_name",
                "label_basis",
                "label_amount",
                "label_unit",
            )
        },
        structure_keys=keys if conflict else {},
        references={k: v for k, v in refs.items() if conflict and v["version"] is None},
    )


def collect(folder):
    ledger = pinned("tw-preparations-r11-v33.json", PROOF)
    base = pinned("tw-profile-gaps-r4-v32.json", ledger["baseline_sha256"])
    cohort = {
        r["permit"]
        for r in base["gaps"]
        if len(r["missing_codes"]) == 1
        and r["missing_codes"][0]
        in {"8832000200", "5620000500", "8816000152", "8816000620"}
    }
    if cohort != ledger["permits"].keys():
        raise ValueError("Different preparation cohort")
    before, digest = load_profiles(PREVIOUS)
    refs = ledger["references"]
    keys = compare_names(
        {
            k: json.loads(check_file(folder / f"prep-{k}.json", v))
            for k, v in refs.items()
        }
    )
    permits = {}
    stops = {}
    for p, note in ledger["permits"].items():
        if "url" not in note:
            continue
        item = evidence(folder, p, note, refs, keys)
        if isinstance(item, DeclaredFormula):
            permits[p] = item
        elif item is not None:
            stops[p] = item
        else:
            prior = before.product_checks.permits[p]
            if (
                rows_digest([prior]) != note["prior_check_sha256"]
                or prior["latest"]["document_sha256"]
                != note["first"]["document_sha256"]
            ):
                raise ValueError("Changed mass equivalence observation")
    return (
        {
            "version": "tw-profile/33",
            "base_sha256": digest,
            "exports": before.formulas.exports,
            "permits": permits,
            "stops": stops,
        },
        base,
        ledger,
    )


def verify_preparations(folder, batch):
    if batch != PreparationBatch(**collect(folder)[0]):
        raise ValueError("Changed preparation evidence")
    print(
        len(batch.permits),
        "verified declarations,",
        len(batch.stops),
        "documented stops",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("r4", "r11", "folder", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    values, base, ledger = collect(args.folder)
    batch = PreparationBatch(**values)
    check_products(batch, base, args.r4, args.r11, PREVIOUS, "incomplete")
    retained = [
        p for p in ledger["permits"] if p not in batch.permits and p not in batch.stops
    ]
    for db in [args.r4, args.r11]:
        for r in profile_inputs(db, retained)[1]:
            note = ledger["permits"][r["permit"]]
            rows = [e["attributes"] for e in r["edges"] if e["source"] == 43]
            links = [
                u
                for e in r["edges"]
                if e["source"] == 39
                for u in e["attributes"]["insert_urls"]
            ]
            result = load_profiles(PREVIOUS)[0].resolve(r)
            expected = [note["url"]] if "url" in note else []
            if (
                rows_digest(rows) != note["rows_sha256"]
                or result["mapping"] != "incomplete"
                or r["edges_truncated"]
                or links != expected
                or (
                    result.get("formulation_stop") != "equivalent_mass"
                    if expected
                    else any(row["含量單位"] for row in rows)
                )
            ):
                raise ValueError("Changed retained stop")
    with args.out.open("x") as f:
        f.write(batch.model_dump_json(indent=2) + "\n")
