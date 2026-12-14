"""Replay two observations and a bounded first-page transcription per TFDA PDF."""

import argparse
from pathlib import Path

from tw_formulation_followup import NAMES
from tw_formulation_scans import pinned
from tw_small_products import check_file

from pharmacy_mcp.domain.models.tw_formulation import (
    PDF_SERVINGS,
    DayNight,
    PdfBatch,
    PdfStop,
    PrintedFormula,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs

BASE = "8ffc52be2272a70f08db843f878ef7e3f34a74aa3d352f848d5156ff500b0a5f"
PROOF = "957ef221c1ee44dbc038b88993239d02674bf09c615d5db5a7799da850eb0b0a"
PDF_NAMES = {
    **NAMES,
    "phenylephrinehcl": "1212002310",
    "diphenhydraminehcl": "0400001610",
}


def amounts(items):
    result = {}
    for name, mg in items:
        code = PDF_NAMES.get(name.lower().replace(" ", ""))
        if not code or code in result:
            raise ValueError("Unknown or duplicate ingredient on PDF")
        result[code] = mg
    return result


def ledger(folder):
    report = pinned("tw-pdf-r11-v25.json", PROOF)
    # Verify the PubChem synonym record for the N-Acetyl-p-Aminophenol row.
    from tw_formulation_followup import ledger as verify_synonyms

    verify_synonyms(folder, "tw-profile/20")
    return report["permits"]


def evidence(folder, p, note):
    first, last = [
        check_file(folder / f"{key}-{p}.pdf", note[key]) for key in ("first", "latest")
    ]
    if not first.startswith(b"%PDF-") or first != last or note["page"] != 1:
        raise ValueError("Changed PDF or locator")
    common = dict(
        **note["latest"],
        url=note["url"],
        form=note["form"],
        rows_sha256=note["rows_sha256"],
        jurisdiction="TW",
        effective_on=None,
        review="unreviewed",
        method="agent_page_transcription",
        observation_sha256=rows_digest([note]),
    )
    if "reason" in note:
        columns = None
        if parts := note.get("columns_mg"):
            columns = DayNight(
                basis="tablet",
                scope="label_columns_only",
                day_mg=amounts(parts["day"]),
                night_mg=amounts(parts["night"]),
            )
        return PdfStop(
            **common,
            section="PDF p.1",
            reason=note["reason"],
            next_step=note["next_step"],
            difference=note.get("difference"),
            separate=columns,
        )
    printed = note["printed_permit"]
    heading, _, basis, _ = PDF_SERVINGS[printed]
    if note["heading"] != heading:
        raise ValueError("Changed serving")
    return PrintedFormula(
        **common,
        section="PDF p.1 成分",
        heading=heading,
        basis=basis,
        printed_permit=printed,
        mg_by_code=amounts(note["ingredients_mg"]),
        marks=note.get("marks"),
        scope="shared_active_composition" if "marks" in note else "single_serving",
    )


def verify_pdf(folder, batch):
    notes = ledger(folder)
    actual = {**batch.permits, **batch.stops}
    if actual.keys() != notes.keys():
        raise ValueError("Different PDF permits")
    for p, note in notes.items():
        if actual[p] != evidence(folder, p, note):
            raise ValueError("Different PDF evidence for " + p)
    print(len(batch.permits), "matching PDF formulas,", len(batch.stops), "stops")


def collect(r4, r11, folder):
    notes = ledger(folder)
    base = pinned("tw-profile-gaps-r4-v24.json", BASE)
    return reconcile(
        r4,
        r11,
        folder,
        notes,
        base,
        "20261214j-formulas",
        "tw-profile/25",
        PdfBatch,
        PdfStop,
        evidence,
    )


def reconcile(
    r4, r11, folder, notes, base, through, version, batch_type, stop_type, read_item
):
    old, digest = load_profiles(through)
    gaps = {g["permit"]: g["rows"] for g in base["gaps"] if g["mapping"] == "ambiguous"}
    snapshots = [profile_inputs(path, list(notes)) for path in (r4, r11)]
    exports = [records[0]["formula_exports"] for _, records in snapshots]
    if (
        digest != base["profile_sha256"]
        or snapshots[0][0]["snapshot"] != base["snapshot"]
        or exports != old.formulas.exports
        or not notes.keys() <= gaps.keys()
    ):
        raise ValueError("Changed profile or source")
    permits, stops = {}, {}
    for (p, note), *records in zip(
        notes.items(), *(records for _, records in snapshots), strict=True
    ):
        if gaps[p] != [e["row"] for e in records[0]["edges"] if e["source"] == 43]:
            raise ValueError("Changed baseline rows")
        item = read_item(folder, p, note)
        for record in records:
            before = old.resolve(record)
            if (
                record["permit"] != p
                or before["mapping"] != "ambiguous"
                or "page_stop" in before
                or item.conflict(record)
            ):
                raise ValueError(f"Review {p} before use")
        (stops if isinstance(item, stop_type) else permits)[p] = item
    batch = batch_type(
        version=version,
        base_sha256=digest,
        exports=exports,
        permits=permits,
        stops=stops,
    )
    updated = old.with_formulas(batch, digest)
    for _, records in snapshots:
        for record in records:
            p = record["permit"]
            result = updated.resolve(record)
            if p in stops:
                if (
                    result.get("formulation_stop") != stops[p].reason
                    or result["mechanisms"]
                    or result["interaction_queries"]
                ):
                    raise ValueError("Missing stop for " + p)
            elif result["mapping"] != "mapped":
                raise ValueError("Unverified formula for " + p)
    return batch


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("r4", "r11", "folder", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    batch = collect(args.r4, args.r11, args.folder)
    verify_pdf(args.folder, batch)
    with args.out.open("x") as f:
        f.write(batch.model_dump_json(indent=2) + "\n")
