"""Verify the v26 single-gap glycyrrhiza cohort without inferring constituents."""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path

from tw_formulation_followup import NAMES
from tw_formulation_html import sections
from tw_formulation_scans import pinned
from tw_small_products import check_file

from pharmacy_mcp.domain.models.tw_facts import indication_text
from pharmacy_mcp.domain.models.tw_formulation import (
    EXTRACT_CODE,
    EXTRACT_NAME,
    ExtractBatch,
    ExtractFormula,
    ExtractMulti,
    ExtractStop,
    LabelDifference,
    PriorOrder,
    ServingReference,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs

PROOF = "aaf47a57d32b1fb45e4dc851a356e21c626d85e1fdcd9c951490040193853f46"
BASE = "4bf9af8f7255044e4979441552caae821cf3a83888f7982e167d72a3c5c8a244"
HEADINGS = {
    "有效成分及含量有效成分及含量：(每mL中含有)": "(每mL中含有)",
    "有效成分及含量有效成分及含量：每ml中含有": "每ml中含有",
    "有效成分及含量有效成分及含量：每ml中含有下列成分：": "每ml中含有下列成分",
    "有效成分及含量每ml中含有下列成分：": "每ml中含有下列成分",
    "有效成分及含量有效成分及含量（EachmlContains）:": "EachmlContains",
}


def parse_active(text):
    prefix = max((h for h in HEADINGS if text.startswith(h)), key=len, default="")
    if not prefix:
        raise ValueError("Unknown extract basis")
    body = text[len(prefix) :]
    items = []
    while body:
        m = re.match(
            r"([A-Za-z]+(?:-[A-Za-z]+)*)(?:[.…]{2,}|-{2,})([0-9]+(?:\.[0-9]+)?)mg", body
        )
        if not m:
            raise ValueError("Incomplete ingredient or unit")
        items.append(m.groups())
        body = body[m.end() :]
    return HEADINGS[prefix], items


def amounts(p, items):
    aliases = {
        **NAMES,
        "glycyrrhizaextract": EXTRACT_CODE,
        "caffeinehydrate": "2820009460",
        "glycerylguaiacolate": "4800001420"
        if p == "衛署藥製字第012684號"
        else "4800001430",
    }
    result = {}
    for name, mg in items:
        code = aliases.get(name.lower().replace(" ", ""))
        if not code or code in result:
            raise ValueError("Unknown or duplicate ingredient")
        result[code] = mg
    if EXTRACT_CODE not in result:
        raise ValueError("Missing extract")
    return result


def ledger(folder):
    report = pinned("tw-extract-r11-v27.json", PROOF)
    raw = check_file(folder / "licorice.html", report["context"]).decode()
    if not all(
        term in raw
        for term in (
            "Glycyrrhiza glabra",
            "Glycyrrhiza uralensis",
            "Glycyrrhiza inflata",
            "deglycyrrhizinated licorice",
            "April 2025",
        )
    ):
        raise ValueError("Missing NCCIH context")
    raw = check_file(
        folder / "3516.json",
        {
            "document_sha256": "1529f2fad58e102b4b95594b9ad47f8b2eb4fd6e9b99fdd5f0b01a17babd799d"
        },
    )
    (record,) = json.loads(raw)["InformationList"]["Information"]
    if record["CID"] != 3516 or not {
        "guaifenesin",
        "Guaiacol glyceryl ether",
        "GLYCERYL GUAIACOLATE",
    } <= set(record["Synonym"]):
        raise ValueError("Missing synonym proof")
    return report


def evidence(folder, p, note, baseline_export):
    documents = note["documents"]
    refs = []
    for i, d in enumerate(documents):
        html = d["section"] == "1.1"
        name = (
            p + (f"-{i}" if len(documents) > 1 else "") + (".html" if html else ".pdf")
        )
        first, last = [
            check_file(folder / f"bot-{t}-{name}", d[t]) for t in ("first", "latest")
        ]
        if d["first"]["observed_at"] >= d["latest"]["observed_at"]:
            raise ValueError("Invalid observation order")
        if html:
            for raw in (first, last):
                active, indication, _ = sections(p, raw)
                if (
                    sha256(active.encode()).hexdigest() != d["active_sha256"]
                    or sha256(indication_text(indication).encode()).hexdigest()
                    != d["indication_sha256"]
                ):
                    raise ValueError("Changed TFDA section")
            if "reason" not in note:
                heading, items = parse_active(active)
        elif first != last or not first.startswith(b"%PDF-"):
            raise ValueError("Changed PDF")
        elif "reason" not in note:
            heading, items = d["heading"], d["ingredients_mg"]
            refs.append(
                ServingReference(
                    url=d["url"],
                    **d["first"],
                    observation_sha256=rows_digest([d]),
                    printed_permit=d["printed_permit"],
                    heading=heading,
                    variant=None,
                    mg_by_code=amounts(p, items),
                )
            )
    doc = documents[0]
    common = dict(
        **doc["first"],
        url=doc["url"],
        jurisdiction="TW",
        effective_on=None,
        review="unreviewed",
        form=note["form"],
        rows_sha256=note["rows_sha256"],
    )
    if len(documents) > 1:
        return ExtractMulti(
            **common,
            documents=refs,
            section="PDF p.1 成分",
            method="agent_page_transcription",
            basis="mL",
            marks=None,
            mg_by_code=refs[0].mg_by_code,
            scope="shared_active_composition",
        )
    observation = rows_digest([note])
    if "reason" in note:
        prior = (
            PriorOrder(export=baseline_export, digest=note["baseline_rows_sha256"])
            if "baseline_rows_sha256" in note
            else None
        )
        diff = (
            LabelDifference(
                code="0400000610",
                basis="mL",
                registered_name="CARBINOXAMINE MALEATE",
                registered_mg="0.120000",
                label_name="Chlorpheniramine Maleate",
                label_mg="0.12",
            )
            if note["reason"] == "ingredient_conflict"
            else None
        )
        return ExtractStop(
            **common,
            observation_sha256=observation,
            section=doc["section"],
            reason=note["reason"],
            next_step=note["next_step"],
            difference=diff,
            prior_order=prior,
        )
    return ExtractFormula(
        **common,
        observation_sha256=observation,
        section="1.1" if html else "PDF p.1 成分",
        basis="mL",
        method="html_active_section" if html else "agent_page_transcription",
        mg_by_code=amounts(p, items),
        marks=note.get("marks"),
        printed_permit=doc.get("printed_permit"),
        heading=heading,
        latest_at=doc["latest"]["observed_at"],
        latest_sha256=doc["latest"]["document_sha256"],
    )


def rebuild(folder):
    before, digest = load_profiles("20261214l-formulas")
    base = pinned("tw-profile-gaps-r4-v26.json", BASE)
    report = ledger(folder)
    notes = report["permits"]
    if digest != base["profile_sha256"] or notes.keys() != {
        g["permit"] for g in base["gaps"] if g["missing_codes"] == [EXTRACT_CODE]
    }:
        raise ValueError("Different baseline or single-gap cohort")
    permits, stops = {}, {}
    for p, note in notes.items():
        if note["documents"]:
            item = evidence(folder, p, note, base["source"]["sha256"])
            (stops if isinstance(item, ExtractStop) else permits)[p] = item
    batch = ExtractBatch(
        version="tw-profile/27",
        base_sha256=digest,
        exports=before.formulas.exports,
        context=report["context"],
        permits=permits,
        stops=stops,
    )
    before.with_formulas(batch, digest)
    return batch


def verify_extract(folder, batch):
    if batch != rebuild(folder):
        raise ValueError("Different extract batch")
    print(len(batch.permits), "extract formulas,", len(batch.stops), "documented stops")


def collect(folder, r4, r11):
    batch = rebuild(folder)
    notes = ledger(folder)["permits"]
    base = pinned("tw-profile-gaps-r4-v26.json", BASE)
    rows = {x["permit"]: x["rows"] for x in base["gaps"]}
    before, digest = load_profiles("20261214l-formulas")
    after = before.with_formulas(batch, digest)
    for i, path in enumerate((r4, r11)):
        info, records = profile_inputs(path, list(notes))
        if not i and info["snapshot"] != base["snapshot"]:
            raise ValueError("Different baseline")
        for p, r in zip(notes, records, strict=True):
            if (
                r["permit"] != p
                or r["formula_exports"] != batch.exports[i]
                or before.resolve(r)["mapping"] != "incomplete"
                or not i
                and rows[p] != [e["row"] for e in r["edges"] if e["source"] == 43]
            ):
                raise ValueError("Changed source or baseline for " + p)
            result = after.resolve(r)
            if p in batch.permits:
                if (
                    result["mapping"] != "mapped"
                    or EXTRACT_NAME not in result["materials"]
                    or EXTRACT_NAME in result["mechanisms"]
                    or any(
                        q["query"] == EXTRACT_NAME
                        for q in result["interaction_queries"]
                    )
                ):
                    raise ValueError(
                        f"Check formula for {p}: {result.get('formulation_stop')}"
                    )
            elif (
                result["mapping"] != "incomplete"
                or result["mechanisms"]
                or result["interaction_queries"]
                or (
                    p in batch.stops
                    and result.get("formulation_stop") != batch.stops[p].reason
                )
                or (
                    p not in batch.stops
                    and any(
                        e["attributes"]["insert_urls"]
                        for e in r["edges"]
                        if e["source"] == 39
                    )
                )
            ):
                raise ValueError(
                    f"Check stop for {p}: {result.get('formulation_stop')}"
                )
    return batch


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("r4", "r11", "folder", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    batch = collect(args.folder, args.r4, args.r11)
    verify_extract(args.folder, batch)
    with args.out.open("x") as f:
        f.write(batch.model_dump_json(indent=2) + "\n")
