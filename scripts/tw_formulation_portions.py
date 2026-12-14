"""Rebuild per-pack evidence and timed columns without pooling registration rows."""

import argparse
from hashlib import sha256
from pathlib import Path

from tw_formulation_cough import check_products
from tw_formulation_followup import NAMES
from tw_formulation_html import parse_line, sections, visible
from tw_formulation_scans import pinned
from tw_small_products import check_file

from pharmacy_mcp.domain.models.tw_facts import indication_text
from pharmacy_mcp.domain.models.tw_formulation import (
    PackFormula,
    PortionBatch,
    TimedLabel,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs

PROOF = "3c0f895f90919992a22f2fdeb6aa652ac82acce1977a1475ab5cf8b4fba04cdc"
PREVIOUS = "20261214s-formulas"
PACK = "衛署藥製字第057190號"


def pack_amounts(active, html):
    heading = "有效成分及含量每包含："
    if (
        not active.startswith(heading)
        or html.count("5公克") != 2
        or html.count("6包裝6~200包鋁箔袋盒裝(每包5公克)。7儲存方式") != 1
        or html.count("包裝6-200包(每包5公克)鋁箔袋盒裝") != 1
    ):
        raise ValueError("Unverified pack weight")
    aliases = {**NAMES, "ascorbicacid": "8816000102"}
    result = {}
    for term, amount in parse_line(active[len(heading) :]):
        code = aliases.get(term.lower())
        if not code or code in result:
            raise ValueError("Unverified active term")
        result[code] = amount
    return result


def verify_documents(folder, p, note):
    for i, doc in enumerate(note["documents"]):
        pdf = doc["section"] == "PDF p.1"
        key = (
            p
            + (f"-{i}" if len(note["documents"]) > 1 else "")
            + (".pdf" if pdf else ".html")
        )
        first, last = [
            check_file(folder / f"unit-{which}-{key}", doc[which])
            for which in ("first", "latest")
        ]
        if pdf:
            if first != last or not first.startswith(b"%PDF-"):
                raise ValueError("Changed document")
            continue
        if doc["url"] != "https://mcp.fda.gov.tw/exportpdf/" + p:
            raise ValueError("Wrong permit")
        for raw in (first, last):
            active, ind, _ = sections(p, raw)
            if (
                sha256(active.encode()).hexdigest() != doc["active_sha256"]
                or sha256(indication_text(ind).encode()).hexdigest()
                != doc["indication_sha256"]
            ):
                raise ValueError("Changed active or indication section")
            if (
                p == PACK
                and pack_amounts(active, visible(raw.decode("utf-8-sig")))
                != note["box_mg"]
            ):
                raise ValueError("Inconsistent per-pack declaration")


def collect(folder):
    ledger = pinned("tw-portions-r11-v35.json", PROOF)
    base = pinned("tw-profile-gaps-r4-v34.json", ledger["baseline_sha256"])
    before, digest = load_profiles(PREVIOUS)
    if digest != ledger["base_sha256"] or digest != base["profile_sha256"]:
        raise ValueError("Changed prior evidence")
    prior = {
        p: s for b in before.combinations for p, s in getattr(b, "stops", {}).items()
    }
    portions = {}
    for p, note in ledger["permits"].items():
        verify_documents(folder, p, note)
        if note["prior_sha256"]:
            stop = prior[p]
            if (
                rows_digest([stop.model_dump(mode="json")]) != note["prior_sha256"]
                or stop.document_sha256
                != note["documents"][0]["first"]["document_sha256"]
            ):
                raise ValueError("Changed prior stop")
            if p != PACK and (
                stop.reason != "day_night"
                or any(
                    getattr(stop.separate, k) != note[k]
                    for k in ("day_mg", "night_mg", "basis")
                )
            ):
                raise ValueError("Changed day/night columns")
        if p != PACK:
            portions[p] = TimedLabel(**note)
    pack = ledger["permits"][PACK]
    (doc,) = pack["documents"]
    if not check_file(folder / "unit-box-057190.pdf", pack["box"]).startswith(b"%PDF-"):
        raise ValueError("Expected packaging")
    item = PackFormula(
        **doc["first"],
        latest_at=doc["latest"]["observed_at"],
        latest_sha256=doc["latest"]["document_sha256"],
        url=doc["url"],
        section=doc["section"],
        basis="pack",
        registered_basis="g",
        pack_g=pack["box_pack_g"],
        box=pack["box"],
        mg_by_code=pack["box_mg"],
        form=pack["form"],
        rows_sha256=pack["rows_sha256"],
        prior_sha256=pack["prior_sha256"],
        observation_sha256=rows_digest([pack]),
        jurisdiction="TW",
        effective_on=None,
        method="html_active_section",
        review="unreviewed",
        code="8816000102",
        registered="ASCORBIC ACID",
        ingredient="ascorbic acid",
    )
    return {
        "version": "tw-profile/35",
        "base_sha256": digest,
        "exports": before.formulas.exports,
        "permits": {PACK: item},
        "portions": portions,
    }, base


def verify_portions(folder, batch):
    if batch != PortionBatch(**collect(folder)[0]):
        raise ValueError("Changed portion evidence")
    print(
        "One 5 g pack,",
        len(batch.portions),
        "day/night products,",
        sum(bool(t.marks) for t in batch.portions.values()),
        "selectable",
    )


def reconcile(batch, base, db):
    before, digest = load_profiles(PREVIOUS)
    after = before.with_formulas(batch, digest)
    gaps = [x["permit"] for x in base["gaps"]]
    _, records = profile_inputs(db, gaps)
    cohort = {
        r["permit"]
        for r in records
        if any(
            e["source"] == 37 and "日夜" in e["attributes"]["中文品名"]
            for e in r["edges"]
        )
    }
    if cohort != batch.portions.keys():
        raise ValueError("Day/night cohort drift")
    for r in records:
        p = r["permit"]
        if p not in cohort:
            continue
        timed = batch.portions[p]
        whole = after.resolve(r)
        if (
            whole.get("timed_label", {}).get("selectable") != bool(timed.marks)
            or whole["mapping"] != before.resolve(r)["mapping"]
            or whole["mechanisms"]
            or whole["interaction_queries"]
        ):
            raise ValueError("Unexpected permit-wide mapping for " + p)
        for part in ("day", "night"):
            selected = after.resolve(r, part)
            if not timed.marks:
                if selected != whole:
                    raise ValueError("Unsupported column query")
                continue
            amounts = getattr(timed, part + "_mg")
            if (
                selected.get("portion") != part
                or selected["mapping"] != "mapped"
                or {c["raw"]["成分代碼"] for c in selected["components"]}
                != amounts.keys()
                or len(selected["mechanisms"]) != len(amounts)
            ):
                raise ValueError("Wrong column for " + p)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("r4", "r11", "folder", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    values, base = collect(args.folder)
    batch = PortionBatch(**values)
    check_products(batch, base, args.r4, args.r11, PREVIOUS, "incomplete")
    for db in (args.r4, args.r11):
        reconcile(batch, base, db)
    with args.out.open("x") as f:
        f.write(batch.model_dump_json(indent=2) + "\n")
