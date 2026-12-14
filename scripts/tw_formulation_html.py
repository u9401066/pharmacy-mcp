"""Replay the v22 unresolved single-link HTML cohort against two TFDA exports."""

import argparse
import re
from html import unescape
from pathlib import Path

from tw_formulation_scans import pinned
from tw_small_products import check_file, extract

from pharmacy_mcp.domain.models.tw_formulation import (
    DayNight,
    HtmlBatch,
    HtmlFormula,
    HtmlStop,
    HtmlVariants,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_formulation import COMBINATION_NAMES
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs
from pharmacy_mcp.infrastructure.storage.tw_label_html import _Anchors, section_two

BASE = "70cd0d74f25fc3657597eb7218fa41a514524b7d0ccf26b26821b2b520547c8d"
# Intersection of the ambiguous single-HTML permits with tw-profile-cases-r11-v22.
REPLAYED = {
    "衛署藥製字第013908號",
    "衛署藥製字第015287號",
    "衛署藥製字第029862號",
    "衛署藥製字第033160號",
    "衛署藥製字第033257號",
    "衛署藥製字第041479號",
    "衛署藥製字第041828號",
    "衛署藥製字第043792號",
    "衛署藥製字第047047號",
    "衛署藥製字第047481號",
    "衛署藥製字第048683號",
    "衛署藥製字第049170號",
    "衛署藥製字第049630號",
    "衛署藥製字第052586號",
}
LEDGER = "6a108b3470d1ecb24313b759534abdbcdc54970d4e117ac5016db6f7d0b6e3dc"
HEADS = {
    "032044": ("mL", "有效成分及含量有效成分及含量（EachmlContains）:"),
    "033902": ("capsule", "有效成分及含量每粒膠囊中含(Eachcapsulecontains):"),
    "036441": ("mL", "有效成分及含量每mL中含有："),
    "038478": ("tablet", "有效成分及含量EachtabletContains：有效成分及含量"),
    "040348": ("capsule", "有效成分及含量有效成分及含量：每一粒膠囊含："),
    "046753": ("mL", "有效成分及含量每ml含有：有效成分及含量："),
    "057156": ("mL", "有效成分及含量Eachmlcontains:有效成分及含量："),
    "061472": ("pack", "每包中含有"),
}
TABLES = {
    "023984": ["有效成分", "1日量(3粒)中", "1粒量中", "說明"],
    "038478": ["有效成分", "含量"],
    "040348": ["主成分名", "含量(mg)"],
    "048683": ["每一錠含有", "日錠", "夜錠"],
    "055055": ["每一錠含有：", "日錠", "夜錠"],
}
UNNUMBERED = {"017299", "032026", "047807", "061472"}
NAMES = {
    **COMBINATION_NAMES,
    "phenylephrinehcl": "1212002310",
    "diphenhydraminehydrochloride": "0400001610",
    "diphenhydraminehcl": "0400001610",
}
NUMBER = r"[0-9]+(?:\.[0-9]+)?"


def visible(markup):
    return "".join(unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def columns(k, html, active):
    section = html.split(">1.1</td>")[1].split(">1.2</td>")[0]
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", section, re.S)
    if (
        len([t for t in tables if visible(t)]) != 1
        or not visible(tables[0])
        or re.search(r"\b(?:colspan|rowspan)\s*=", tables[0], re.I)
    ):
        raise ValueError("Missing or merged cells")
    rows = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", tables[0], re.S):
        cells = [
            visible(v) for _, v in re.findall(r"<(td|th)\b[^>]*>(.*?)</\1>", row, re.S)
        ]
        if (
            len(cells) != len(TABLES[k])
            or not all(cells[:3] if k == "023984" else cells)
            or "".join(cells) != visible(row)
        ):
            raise ValueError("Incomplete table row")
        rows.append(cells)
    if (
        not rows
        or rows[0] != TABLES[k]
        or active
        != HEADS.get(k, ("", "有效成分及含量"))[1]
        + "".join(v for row in rows for v in row)
    ):
        raise ValueError("Unverified table heading or extra text")
    return rows[1:]


def sections(p, raw):
    k = p[-7:-1]
    html = raw.decode("utf-8-sig")
    if k not in UNNUMBERED:
        active = extract(p, raw)
        indications = section_two(raw, p)
        if not indications:
            raise ValueError("Missing indication section")
        return active, indications, columns(k, html, active) if k in TABLES else []
    anchors = _Anchors()
    anchors.feed(html)
    anchors.close()
    marker = ">有效成分及含量</td>"
    if anchors.permits != [p] or html.count(marker) != 1 or ">1.1</td>" in html:
        raise ValueError("Unverified unnumbered section")
    body, sep, tail = html.split(marker)[1].partition(
        '<span class="title-name"> 用途(適應症)</span>'
    )
    indications, end, _ = tail.partition(
        '<span class="title-name" style="color:red;"> 使用上注意事項</span>'
    )
    if (
        not sep
        or not end
        or not visible(indications)
        or re.search(r"<(?:script|iframe|object|svg|style)\b", body, re.I)
    ):
        raise ValueError("Unverified section boundary")
    if bool(re.search(r"<img\b", body, re.I)) != (k == "032026"):
        raise ValueError("Changed image evidence")
    return visible(body), visible(indications), []


def parse_line(body):
    items = []
    while body:
        match = re.match(
            r"([A-Za-z]+(?:-[A-Za-z]+)*)(?:\.+|…+\.*|-{2,})?(" + NUMBER + r")mg", body
        )
        if not match:
            raise ValueError("Unverified name, amount or unit")
        items.append(match.groups())
        body = body[match.end() :]
    if not items:
        raise ValueError("Empty active section")
    return items


def amounts(k, items):
    result = {}
    for name, amount in items:
        key = name.lower()
        code = NAMES.get(key)
        # These two permits register CAFFEINE (ANHYDROUS), distinct from
        # both the hydrated and unspecified forms.
        if key == "caffeineanhydrous" and k in ("033902", "036441"):
            code = "2820009450"
        if not code or code in result or not re.fullmatch(NUMBER, amount):
            raise ValueError("Unknown or duplicate component")
        result[code] = amount
    return result


def parse_formula(k, active, table):
    basis, head = HEADS[k]
    if not active.startswith(head):
        raise ValueError("Unverified serving")
    body = active[len(head) :]
    if k in TABLES:
        items = [
            (name, value.removesuffix("mg") if k == "038478" else value)
            for name, value in table
        ]
        if k == "038478" and not all(v.endswith("mg") for _, v in table):
            raise ValueError("Missing table unit")
    elif k == "046753":
        items = []
        for part in body.split("，"):
            m = re.fullmatch(r"([A-Za-z-]+)\((" + NUMBER + r")mg\)", part)
            if not m:
                raise ValueError("Unverified parenthesized amount")
            items.append(m.groups())
    else:
        if k == "061472":
            body, excipients = body.split("其他成分(賦形劑)")
            if not excipients:
                raise ValueError("Missing excipient boundary")
        items = parse_line(body)
    return basis, amounts(k, items)


def day_night(k, active, table):
    if k in ("055055", "048683"):
        if k == "048683":
            if [r for r in table if r[1] == "－"] != [
                ["DiphenhydramineHCl", "－", "25mg"]
            ]:
                raise ValueError("Unexpected absent day component")
            table = [[term, "-" if d == "－" else d, n] for term, d, n in table]
        day = amounts(
            k, [(name, d.removesuffix("mg")) for name, d, _ in table if d != "-"]
        )
        night = amounts(k, [(name, n.removesuffix("mg")) for name, _, n in table])
        if any(
            (d != "-" and not d.endswith("mg")) or not n.endswith("mg")
            for _, d, n in table
        ):
            raise ValueError("Missing column unit")
        basis = "tablet"
    elif k == "047807":
        head = "每包(5公克)中含有："
        if not active.startswith("日間型" + head):
            raise ValueError("Missing day pack")
        groups = active.removeprefix("日間型" + head).split("夜間型" + head)
        day, night = [
            amounts(k, parse_line(part.split("其他成分(賦形劑)：")[0]))
            for part in groups
            if part.count("其他成分(賦形劑)：") == 1
        ]
        if len(groups) != 2:
            raise ValueError("Unexpected pack")
        basis = "pack_5g"
    else:
        raise ValueError("Unexpected separate preparations")
    return DayNight(basis=basis, scope="label_columns_only", day_mg=day, night_mg=night)


def evidence(folder, p, note):
    k = p[-7:-1]
    docs = [
        sections(p, check_file(folder / f"{tag}-{p}.html", note[tag]))
        for tag in ("prior", "first", "latest")
    ]
    if any(doc != docs[0] for doc in docs[1:]):
        raise ValueError("Changed label sections")
    active, _, table = docs[0]
    common = dict(
        **note["prior"],
        url=note["url"],
        section="有效成分及含量" if k in UNNUMBERED else "1.1",
        form=note["form"],
        rows_sha256=note["rows_sha256"],
        jurisdiction="TW",
        effective_on=None,
        review="unreviewed",
        observation_sha256=rows_digest([note]),
    )
    if "reason" in note:
        separate = (
            day_night(k, active, table) if note["reason"] == "day_night" else None
        )
        return HtmlStop(
            **common,
            prior_order=note.get("prior_order"),
            reason=note["reason"],
            next_step=note["next_step"],
            separate=separate,
        )
    basis, mg = parse_formula(k, active, table)
    common.update(
        basis=basis,
        mg_by_code=mg,
        method="html_table" if table else "html_active_section",
    )
    if "marks" in note:
        return HtmlVariants(
            **common, scope="shared_active_composition", marks=note["marks"]
        )
    return HtmlFormula(**common)


def ledger():
    return pinned("tw-html-r11-v23.json", LEDGER)["permits"]


def verify_html(folder, batch):
    notes = ledger()
    actual = {**batch.permits, **batch.stops}
    if actual.keys() != notes.keys():
        raise ValueError("Changed HTML cohort")
    for p, note in notes.items():
        if actual[p] != evidence(folder, p, note):
            raise ValueError("Changed HTML evidence for " + p)
    print(len(batch.permits), "verified HTML formulas,", len(batch.stops), "stops")


def collect(r4, r11, folder):
    book, digest = load_profiles("20261214h-formulas")
    baseline = pinned("tw-profile-gaps-r4-v22.json", BASE)
    cases = {
        g["permit"]: g["rows"]
        for g in baseline["gaps"]
        if g["mapping"] == "ambiguous" and g["permit"] not in REPLAYED
    }
    snapshots = [profile_inputs(path, list(cases)) for path in (r4, r11)]
    exports = [records[0]["formula_exports"] for _, records in snapshots]
    if (
        digest != baseline["profile_sha256"]
        or snapshots[0][0]["snapshot"] != baseline["snapshot"]
        or exports != book.formulas.exports
    ):
        raise ValueError("Changed baseline")
    notes = ledger()
    permits, stops = {}, {}
    for p, *records in zip(cases, *(records for _, records in snapshots), strict=True):
        url = "https://mcp.fda.gov.tw/exportpdf/" + p
        links = [
            [e["attributes"]["insert_urls"] for e in r["edges"] if e["source"] == 39]
            for r in records
        ]
        if links[0] != links[1] or any(r["permit"] != p for r in records):
            raise ValueError("Different permit or links")
        if links[0] != [[url]]:
            continue
        item = evidence(folder, p, notes[p])
        if isinstance(item, HtmlStop) and item.prior_order:
            values = [
                sorted(
                    tuple(sorted(e["attributes"].items()))
                    for e in r["edges"]
                    if e["source"] == 43
                )
                for r in records
            ]
            if values[0] != values[1] or item.prior_order.export != exports[0]["43"]:
                raise ValueError("Not a pure row reordering")
        if cases[p] != [e["row"] for e in records[0]["edges"] if e["source"] == 43]:
            raise ValueError("Changed baseline rows")
        for record in records:
            if book.resolve(record)["mapping"] != "ambiguous" or item.conflict(record):
                raise ValueError(f"Recheck {p}: {item.conflict(record)}")
        (stops if isinstance(item, HtmlStop) else permits)[p] = item
    batch = HtmlBatch(
        version="tw-profile/23",
        base_sha256=digest,
        exports=exports,
        permits=permits,
        stops=stops,
    )
    verify_html(folder, batch)
    updated = book.with_formulas(batch, digest)
    for _, records in snapshots:
        for r in records:
            if r["permit"] not in notes:
                continue
            result = updated.resolve(r)
            if (result["mapping"] == "mapped") != (r["permit"] in permits) or (
                "page_stop" in result
            ) != (r["permit"] in stops):
                raise ValueError("Unexpected promotion or missing stop")
    return batch


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("r4", "r11", "folder", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    batch = collect(args.r4, args.r11, args.folder)
    with args.out.open("x") as f:
        f.write(batch.model_dump_json(indent=2) + "\n")
