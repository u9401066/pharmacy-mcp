"""Reconcile frozen, unreviewed page transcriptions. No OCR or guessed strengths."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from tw_formulation_variants import observation
from tw_gap_history import read_report

from pharmacy_mcp.domain.models.tw_formulation import (
    PageBatch,
    PageFormula,
    PageStop,
    page_basis,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_formulation import COMBINATION_NAMES
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs

AUDITS = Path(__file__).resolve().parents[1] / "docs/architecture/audits"
BASE = "71c1f9739da0537ef985725e4eee7754dbb3deec33f1156fcb4a7d7adbad337d"
PAGES = "d0643f34cb87512751137372f013a1ac835767c44b63666bedbfc12338c8fc08"


def pinned(name, digest):
    raw = read_report(AUDITS, name)
    if sha256(raw).hexdigest() != digest:
        raise ValueError("Changed evidence ledger")
    return json.loads(raw)


def ledger(folder):
    report = pinned("tw-scan-pages-r11-v18.json", PAGES)
    proof = report["synonym"]
    raw, meta = observation(folder / "3516.json")
    if meta["document_sha256"] != proof["document_sha256"]:
        raise ValueError("Changed PubChem response")
    (record,) = json.loads(raw)["InformationList"]["Information"]
    if record["CID"] != proof["cid"] or not set(proof["terms"]) <= set(
        record["Synonym"]
    ):
        raise ValueError("Unverified synonyms")
    return report["permits"]


def transcribe(permit, page):
    if "stop" in page:
        raise ValueError(page["stop"])
    heading = page["heading"]
    basis = page_basis(heading, page.get("title_form"))
    amounts = {}
    for part in page["components"]:
        name = part["name"].lower().replace(" ", "")
        code = COMBINATION_NAMES.get(name)
        # The two synonyms share CID 3516. Retain the specific TFDA code on these permits.
        if name == "glycerylguaiacolate" or (
            name == "guaiacolglycerylether" and permit == "衛署藥製字第012816號"
        ):
            code = "4800001430"
        if name == "ethoxybenzamide(ethenzamide)":
            code = "2808600900"
        if name == "caffeineanhydrous" and permit in {
            "衛署藥製字第035636號",
            "衛署藥製字第036509號",
        }:
            code = "2820009450"
        if not code or part["unit"] != "mg" or code in amounts:
            raise ValueError("Unknown, non-mg or repeated component")
        amounts[code] = part["amount"]
    return dict(
        url=page["url"],
        section="PDF p.1 成分",
        jurisdiction="TW",
        effective_on=None,
        heading=heading,
        printed_permit=page["printed_permit"],
        method="agent_page_transcription",
        review="unreviewed",
        observation_sha256=rows_digest([page]),
        basis=basis,
        mg_by_code=amounts,
        **page["latest"],
    )


def page_stop(page, form, rows_sha256):
    return PageStop(
        url=page["url"],
        section="PDF p.1",
        jurisdiction="TW",
        effective_on=None,
        review="unreviewed",
        reason=page["stop"],
        next_step=page["next_step"],
        form=form,
        rows_sha256=rows_sha256,
        **page["latest"],
    )


def verify_pages(folder, batch):
    pages = ledger(folder)
    if batch.permits.keys() != {p for p, page in pages.items() if "stop" not in page}:
        raise ValueError("Changed transcription set")
    if batch.stops.keys() != {p for p, page in pages.items() if "stop" in page}:
        raise ValueError("Changed page stops")
    for permit, page in pages.items():
        if (stop := batch.stops.get(permit)) and stop != page_stop(
            page, stop.form, stop.rows_sha256
        ):
            raise ValueError("Changed stop evidence")
        raw, meta = observation(folder / (permit + ".pdf"))
        if (
            not raw.startswith(b"%PDF-")
            or not meta["document_sha256"]
            == page["previous"]["document_sha256"]
            == page["latest"]["document_sha256"]
        ):
            raise ValueError(f"Changed original for {permit}")
        if item := batch.permits.get(permit):
            expected = PageFormula(
                **transcribe(permit, page), form=item.form, rows_sha256=item.rows_sha256
            )
            if item != expected or not item.valid_link(permit):
                raise ValueError(f"Changed page transcription for {permit}")
    print(
        len(pages),
        "original PDFs,",
        len(batch.permits),
        "unreviewed page transcriptions",
    )


def collect(prior, current, r4, r11):
    baseline = pinned("tw-profile-gaps-r4-v17.json", BASE)
    pages = ledger(current)
    gaps = {
        g["permit"]: g
        for g in baseline["gaps"]
        if g["stop_reasons"] == ["over_component_limit"]
    }
    old, digest = load_profiles("20261214e-formulas")
    snapshots = [profile_inputs(path, list(pages)) for path in (r4, r11)]
    exports = [data[0]["formula_exports"] for _, data in snapshots]
    if (
        len(pages) != 38
        or not pages.keys() <= gaps.keys()
        or digest != baseline["profile_sha256"]
        or snapshots[0][0]["snapshot"] != baseline["snapshot"]
        or exports != old.formulas.exports
    ):
        raise ValueError("Changed baseline or exports")
    permits = {}
    stops = {}
    for (permit, page), *records in zip(
        pages.items(), *(data for _, data in snapshots), strict=True
    ):
        previous, _ = observation(prior / (permit + ".pdf"))
        if sha256(previous).hexdigest() != page["previous"]["document_sha256"]:
            raise ValueError(f"Changed prior PDF for {permit}")
        for record in records:
            links = [
                e["attributes"]["insert_urls"]
                for e in record["edges"]
                if e["source"] == 39
            ]
            if (
                links != [[page["url"]]]
                or record["permit"] != permit
                or old.resolve(record)["mapping"] != "ambiguous"
            ):
                raise ValueError(f"Changed permit or link for {permit}")
        edges = records[0]["edges"]
        if [e["row"] for e in edges if e["source"] == 43] != gaps[permit]["rows"]:
            raise ValueError(f"Changed rows for {permit}")
        (form,) = [e["attributes"]["劑型"] for e in edges if e["source"] == 37]
        rows = [e["attributes"] for e in edges if e["source"] == 43]
        if "stop" in page:
            stop = page_stop(page, form, rows_digest(rows))
            if any(stop.conflict(record) for record in records):
                raise ValueError(f"Changed evidence for {permit}")
            stops[permit] = stop
            continue
        item = PageFormula(
            **transcribe(permit, page), form=form, rows_sha256=rows_digest(rows)
        )
        for record in records:
            if reason := item.conflict(record):
                raise ValueError(f"{permit} {reason}")
        permits[permit] = item
    batch = PageBatch(
        stops=stops,
        version="tw-profile/18",
        base_sha256=digest,
        exports=exports,
        permits=permits,
    )
    verify_pages(current, batch)
    return batch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prior", "current", "r4", "r11", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    batch = collect(args.prior, args.current, args.r4, args.r11)
    with args.out.open("x") as f:
        f.write(batch.model_dump_json(indent=2) + "\n")


if __name__ == "__main__":
    main()
