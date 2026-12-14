"""Rebuild product-bound spelling links. Reject mismatched labels, forms and amounts."""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path

from tw_formulation_cough import check_manufacturers, check_products
from tw_formulation_followup import NAMES
from tw_formulation_html import sections
from tw_formulation_scans import pinned
from tw_small_products import check_file

from pharmacy_mcp.domain.models.tw_facts import indication_text
from pharmacy_mcp.domain.models.tw_formulation import (
    NAME_TERMS,
    PRODUCT_NAMES,
    LabelDifference,
    ProductNameBatch,
    ProductNameFormula,
    ProductNameSource,
    ProductNameStop,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

PROOF = "381e24218c79f56a886f8b8dcd3ae227521bcce88b6044320bea63711363f54f"
BASE = "93ccb6375f7397231c50130463b6033443947277abb38f8c702493b92c73305f"
HEADS = {
    "015919": ("有效成分及含量Eachmlcontains:", "Eachmlcontains", "mL"),
    "057943": (
        "有效成分及含量有效成分及含量：(EachCapsuleContains)",
        "EachCapsuleContains",
        "capsule",
    ),
    "033286": ("有效成分及含量每毫升含有有效成分及含量：", "每毫升含有", "mL"),
}


def parse_active(p, text):
    prefix, heading, basis = HEADS[p[-7:-1]]
    if not text.startswith(prefix):
        raise ValueError("Missing single unit")
    body = text[len(prefix) :]
    items = []
    while body:
        match = re.match(
            r"([a-zA-Z-]+(?:\(維他命B[12]\))?)[.…]{2,}([0-9]+(?:\.[0-9]+)?)mg", body
        )
        if not match:
            raise ValueError("Incomplete ingredient")
        items.append(match.groups())
        body = body[match.end() :]
    return heading, basis, items


def active_section(p, raw):
    if p == "衛署藥製字第015919號":
        # A second '>1.2</td>' is an amount in the registration table after the label.
        cell = 'data-label="含量">1.2</td>'.encode()
        if raw.count(cell) != 1 or raw.index(cell) < raw.index(b">1.2</td>"):
            raise ValueError("Ambiguous 1.2 heading")
        raw = raw.replace(cell, 'data-label="含量">1.2 </td>'.encode())
    return sections(p, raw)


def names(folder, ledger):
    result = {}
    for cid, proof in ledger.items():
        raw = check_file(folder / f"name-{cid}.json", proof)
        (record,) = json.loads(raw)["InformationList"]["Information"]
        terms = NAME_TERMS[cid][1:]
        if str(record["CID"]) != cid or not set(terms) <= set(record["Synonym"]):
            raise ValueError("Changed product name evidence")
        result[cid] = ProductNameSource(cid=cid, terms=terms, **proof)
    return result


def amounts(p, items):
    aliases = {
        **NAMES,
        "potassiumguaiacolsulfonate": "4800002800"
        if p == "衛署藥製字第033286號"
        else "4800001440",
        "ascorbicacid": "8816000102",
        "caffeinehydrate": "2820000460",
        "dextromethorphanhbr": "4800091010",
        "glycerylguaiacylether": "4800001420",
    }
    result = {}
    for name, mg in items:
        key = name.lower().replace(" ", "")
        code = aliases.get(key)
        if not code or code in result:
            raise ValueError("Unknown or duplicate ingredient")
        result[code] = mg
    return result


def evidence(folder, p, note, sources):
    (doc,) = note["documents"]
    html = doc["section"] == "1.1"
    suffix = ".html" if html else ".pdf"
    first, last = [
        check_file(folder / f"name-{t}-{p}{suffix}", doc[t])
        for t in ("first", "latest")
    ]
    if doc["first"]["observed_at"] >= doc["latest"]["observed_at"]:
        raise ValueError("Observation order")
    if html:
        for raw in (first, last):
            active, indication, table = active_section(p, raw)
            if (
                table
                or sha256(active.encode()).hexdigest() != doc["active_sha256"]
                or sha256(indication_text(indication).encode()).hexdigest()
                != doc["indication_sha256"]
            ):
                raise ValueError("Changed active or indication section")
    elif first != last or not first.startswith(b"%PDF-"):
        raise ValueError("Changed PDF")
    common = dict(
        **doc["first"],
        url=doc["url"],
        jurisdiction="TW",
        effective_on=None,
        review="unreviewed",
        method="html_active_section" if html else "agent_page_transcription",
        form=note["form"],
        rows_sha256=note["rows_sha256"],
        observation_sha256=rows_digest([note]),
    )
    if "reason" in note:
        difference = (
            LabelDifference(
                code="0400000810",
                basis="tablet",
                registered_name="CHLORPHENIRAMINE MALEATE",
                registered_mg="0.840000",
                label_name="Chlorpheniramine Maleate",
                label_mg="0.83",
            )
            if p == "衛署藥製字第039056號"
            else None
        )
        return ProductNameStop(
            **common,
            difference=difference,
            section=doc["section"],
            reason=note["reason"],
            next_step=note["next_step"],
        )
    if html:
        heading, basis, items = parse_active(p, active)
    else:
        heading = doc["heading"]
        basis = {"每粒含有": "capsule", "每ml中含有下列成分": "mL"}[heading]
        items = doc["ingredients_mg"]
    mg = amounts(p, items)
    (code,) = mg.keys() & PRODUCT_NAMES.keys()
    spelling, parent, cid = PRODUCT_NAMES[code]
    proofs = [sources[cid]]
    if code == "4800091010":
        proofs.append(sources["3516"])
    if html and any(
        raw.count(f'data-label="成分名稱">{spelling}</td>'.encode()) != 1
        for raw in (first, last)
    ):
        raise ValueError("Missing exact registration name")
    manufacturers = None
    if p == "衛署藥製字第015919號":
        manufacturers = check_manufacturers(
            folder,
            p,
            [
                (
                    "r4",
                    "5bf6ae1b72428cfeabf6fc321b9618616e52df92950ca9bece554a684cc69654",
                    "b7b8379751d4a0929b70c23594c40015657f0145ffdeae48c5d8b46ccf6e1437",
                ),
                (
                    "r11",
                    "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
                    "5ca6314914963bffc1fdebb5342cf8ad46fb3504a7d7083091c8fb9f56493e56",
                ),
            ],
            2,
            {"製造商名稱", "製造廠廠址", "製造廠國別"},
        )
    return ProductNameFormula(
        **common,
        code=code,
        registered=spelling,
        ingredient=parent,
        name_sources=proofs,
        manufacturer_rows=manufacturers,
        section="1.1" if html else "PDF p.1 成分",
        basis=basis,
        mg_by_code=mg,
        printed_permit=doc.get("printed_permit"),
        heading=heading,
        latest_at=doc["latest"]["observed_at"],
        latest_sha256=doc["latest"]["document_sha256"],
    )


def rebuild(folder):
    before, digest = load_profiles("20261214n-formulas")
    base = pinned("tw-profile-gaps-r4-v29.json", BASE)
    ledger = pinned("tw-product-names-r11-v30.json", PROOF)
    sources = names(folder, ledger["names"])
    notes = ledger["permits"]
    codes = set(PRODUCT_NAMES) | {"8810609300"}
    if digest != base["profile_sha256"] or notes.keys() != {
        g["permit"]
        for g in base["gaps"]
        if len(g["missing_codes"]) == 1 and g["missing_codes"][0] in codes
    }:
        raise ValueError("Different single-gap cohort")
    permits, stops = {}, {}
    for p, note in notes.items():
        item = evidence(folder, p, note, sources)
        (permits if isinstance(item, ProductNameFormula) else stops)[p] = item
    batch = ProductNameBatch(
        version="tw-profile/30",
        base_sha256=digest,
        exports=before.formulas.exports,
        permits=permits,
        stops=stops,
    )
    before.with_formulas(batch, digest)
    return batch


def verify_names(folder, batch):
    if batch != rebuild(folder):
        raise ValueError("Different product spelling evidence")
    print(
        len(batch.permits),
        "product-specific formulas,",
        len(batch.stops),
        "documented stops",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("r4", "r11", "folder", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    batch = rebuild(args.folder)
    check_products(
        batch,
        pinned("tw-profile-gaps-r4-v29.json", BASE),
        args.r4,
        args.r11,
        "20261214n-formulas",
        "incomplete",
    )
    with args.out.open("x") as f:
        f.write(batch.model_dump_json(indent=2) + "\n")
