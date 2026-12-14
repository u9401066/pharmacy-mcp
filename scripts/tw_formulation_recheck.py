"""Replay previously ambiguous permit examples against two label observations."""

import argparse
from hashlib import sha256
from pathlib import Path

from tw_formulation_cough import check_products
from tw_formulation_followup import NAMES
from tw_formulation_html import day_night, parse_line, sections
from tw_formulation_scans import pinned
from tw_small_products import check_file, extract

from pharmacy_mcp.domain.models.tw_facts import indication_text
from pharmacy_mcp.domain.models.tw_formulation import (
    ObservedBatch,
    ObservedStop,
    ServingFormula,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

PROOF = "5af44bc572a71455fb78c2434ba56283472c9e19d313801383a369967a44eb01"
PREVIOUS = "20261214o-formulas"


def read_html(p, raw, note):
    if p == "衛署藥製字第052586號":
        # Non-numbered indication. No inference from it or from the "HC1" token.
        active = extract(p, raw)
        if note.get("reason") != "spelling" or "ThiamineHC1" not in active:
            raise ValueError("Expected unresolved B1 spelling")
        table = []
    else:
        active, indication, table = sections(p, raw)
        if (
            sha256(indication_text(indication).encode()).hexdigest()
            != note["indication_sha256"]
        ):
            raise ValueError("Changed indications")
    if sha256(active.encode()).hexdigest() != note["active_sha256"]:
        raise ValueError("Changed active section")
    return active, table


def capsule(p, active):
    prefix = "有效成分及含量有效成分及含量：每膠囊中含：Acetaminophen(asAcetaminophenpellets)"
    if p != "衛署藥製字第047047號" or not active.startswith(prefix):
        raise ValueError("Missing capsule heading or pellet qualifier")
    return "每膠囊中含", parse_line("Acetaminophen" + active[len(prefix) :])


def quantities(p, items):
    amounts = {}
    for name, mg in items:
        key = name.lower().replace(" ", "")
        code = NAMES.get(key)
        if p == "衛署藥製字第016501號" and key == "glycerylguaiacolate":
            code = "4800001430"
        if not code or code in amounts:
            raise ValueError("Unidentified or repeated component")
        amounts[code] = mg
    return amounts


def evidence(folder, p, note):
    html = note["section"] == "1.1"
    suffix = ".html" if html else ".pdf"
    first, last = [
        check_file(folder / f"replay-{t}-{p}{suffix}", note[t])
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
    separate = None
    if html:
        active, table = read_html(p, first, note)
        if (active, table) != read_html(p, last, note):
            raise ValueError("Changed columns")
        if note.get("reason") == "day_night":
            separate = day_night(p[-7:-1], active, table)
    elif first != last or not first.startswith(b"%PDF-"):
        raise ValueError("Changed PDF")
    if "reason" in note:
        return ObservedStop(
            **common,
            reason=note["reason"],
            next_step=note["next_step"],
            separate=separate,
        )
    if html:
        heading, items = capsule(p, active)
    else:
        heading, items = note["heading"], note["ingredients_mg"]
    return ServingFormula(
        **common,
        heading=heading,
        mg_by_code=quantities(p, items),
        basis="5mL" if heading == "Each (5ml) contains" else "capsule",
        printed_permit=note.get("printed_permit"),
        permit_page=note.get("permit_page"),
    )


def rebuild(folder):
    ledger = pinned("tw-replayed-labels-r11-v31.json", PROOF)
    before, digest = load_profiles(PREVIOUS)
    permits = {}
    stops = {}
    for p, note in ledger["permits"].items():
        item = evidence(folder, p, note)
        if isinstance(item, ServingFormula):
            permits[p] = item
        else:
            stops[p] = item
    batch = ObservedBatch(
        version="tw-profile/31",
        base_sha256=ledger["base_sha256"],
        exports=before.formulas.exports,
        permits=permits,
        stops=stops,
    )
    before.with_formulas(batch, digest)
    return batch


def verify_recheck(folder, batch):
    if batch != rebuild(folder):
        raise ValueError("Changed label recheck")
    print(
        len(batch.permits), "verified servings,", len(batch.stops), "documented stops"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("r4", "r11", "folder", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    ledger = pinned("tw-replayed-labels-r11-v31.json", PROOF)
    base = pinned("tw-profile-gaps-r4-v30.json", ledger["baseline_sha256"])
    batch = check_products(
        rebuild(args.folder), base, args.r4, args.r11, PREVIOUS, "ambiguous"
    )
    with args.out.open("x") as f:
        f.write(batch.model_dump_json(indent=2) + "\n")
