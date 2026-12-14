"""Recheck registered aspirin aluminum independently of free aspirin and other salts."""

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
    ALUMINUM_CODES,
    ALUMINUM_LABELS,
    AluminumBatch,
    AluminumFormula,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

PROOF = "e9529e9c09a8c34876fd17b562fa5c3becfa31e3e6fa8db1bd639c5f998ec256"
PREVIOUS = "20261214p-formulas"


def verify_identity(documents):
    # The same synonym list contains both UNIIs. Compare the distinct
    # substance records and the full names, never the truncated second term.
    terms = {
        "ALUMINUM BIS(ACETYLSALICYLATE)",
        "ASPIRIN ALUMINUM",
        "ALUMINUM ASPIRIN",
        "ASPIRIN ALUMINIUM",
    }
    for key, name, formula in [
        ("E33TS05V6B", "ASPIRIN ALUMINUM", "2C9H7O4.Al.HO"),
        ("ED7L5F608H", "ALUMINUM ACETYLSALICYLATE", "3C9H7O4.Al"),
    ]:
        record = documents[key + "-record"]
        names = {i["name"] for i in documents[key + "-names"] if not i["deprecated"]}
        if (
            record["approvalID"] != key
            or record["deprecated"]
            or record["status"] != "approved"
            or record["_name"] != name
            or record["structure"]["formula"] != formula
            or name not in names
            or terms & names != (terms if key == "E33TS05V6B" else set())
        ):
            raise ValueError("Conflicting registry records")
    moieties = [
        r["relatedSubstance"]["approvalID"]
        for r in documents["E33TS05V6B-relationships"]
        if r["type"] == "ACTIVE MOIETY" and not r["deprecated"]
    ]
    (cid,) = documents["synonyms"]["InformationList"]["Information"]
    if (
        moieties != ["R16CO5Y76E"]
        or cid["CID"] != 3032790
        or not {"UNII-ED7L5F608H", "UNII-E33TS05V6B"} <= set(cid["Synonym"])
    ):
        raise ValueError("Changed relationship or conflict")


def read_section(p, raw, note):
    active, indication, table = sections(p, raw)
    head = "有效成分及含量每膠囊含："
    if (
        not active.startswith(head)
        or table
        or sha256(active.encode()).hexdigest() != note["active_sha256"]
        or sha256(indication_text(indication).encode()).hexdigest()
        != note["indication_sha256"]
    ):
        raise ValueError("Changed label sections")
    return "每膠囊含", parse_line(active[len(head) :])


def evidence(folder, p, note):
    html = note["section"] == "1.1"
    suffix = ".html" if html else ".pdf"
    first, last = [
        check_file(folder / f"unii-{t}-{p}{suffix}", note[t])
        for t in ("first", "latest")
    ]
    if html:
        heading, items = read_section(p, first, note)
        if (heading, items) != read_section(p, last, note):
            raise ValueError("Changed label")
    else:
        if first != last or not first.startswith(b"%PDF-"):
            raise ValueError("Changed PDF")
        heading, items = note["heading"], note["ingredients_mg"]
    _, _, basis, _, code, term = ALUMINUM_LABELS[p[-7:-1]]
    aliases = {
        **NAMES,
        term.lower().replace(" ", ""): code,
        "thiaminemononitrate(b1)": "8810101001",
        "riboflavin(b2)": "8810200400",
        "bromovalerylurea": "2824000300",
    }
    amounts = {}
    for name, mg in items:
        ingredient = aliases.get(name.lower().replace(" ", ""))
        if not ingredient or ingredient in amounts:
            raise ValueError("Repeated or unverified ingredient")
        amounts[ingredient] = mg
    return AluminumFormula(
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
        heading=heading,
        mg_by_code=amounts,
        basis=basis,
        code=code,
        label_name=term,
        printed_permit=note.get("printed_permit"),
        title_form=note.get("title_form"),
        prior_check_sha256=note.get("prior_check_sha256"),
    )


def rebuild(folder):
    ledger = pinned("tw-aspirin-aluminum-r11-v32.json", PROOF)
    base = pinned("tw-profile-gaps-r4-v31.json", ledger["baseline_sha256"])
    cohort = {
        r["permit"]
        for r in base["gaps"]
        if len(r["missing_codes"]) == 1 and r["missing_codes"][0] in ALUMINUM_CODES
    }
    if cohort != ledger["permits"].keys():
        raise ValueError("Different salt cohort")
    refs = ledger["references"]
    verify_identity(
        {
            k: json.loads(check_file(folder / f"unii-{k}.json", d))
            for k, d in refs.items()
        }
    )
    before, digest = load_profiles(PREVIOUS)
    batch = AluminumBatch(
        version="tw-profile/32",
        base_sha256=ledger["base_sha256"],
        exports=before.formulas.exports,
        permits={p: evidence(folder, p, n) for p, n in ledger["permits"].items()},
        references=refs,
    )
    before.with_formulas(batch, digest)
    return batch, base


def verify_aluminum(folder, batch):
    if batch != rebuild(folder)[0]:
        raise ValueError("Changed aluminum evidence")
    print(len(batch.permits), "aspirin aluminum products, two distinct GSRS records")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("r4", "r11", "folder", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    batch, base = rebuild(args.folder)
    check_products(batch, base, args.r4, args.r11, PREVIOUS, "incomplete")
    with args.out.open("x") as f:
        f.write(batch.model_dump_json(indent=2) + "\n")
