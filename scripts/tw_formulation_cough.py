"""Replay all v27 single-code gaps for the four v28 cough medicine codes."""

import argparse
import csv
import re
from hashlib import sha256
from pathlib import Path

from tw_formulation_followup import NAMES
from tw_formulation_html import sections
from tw_formulation_scans import pinned
from tw_small_products import check_file

from pharmacy_mcp.domain.models.tw_facts import indication_text
from pharmacy_mcp.domain.models.tw_formulation import (
    ALUMINUM_NAME,
    DECLARATIONS,
    AluminumBatch,
    CoughBatch,
    CoughFormula,
    CoughStop,
    LiquidBatch,
    MultiStop,
    PdfReference,
    PreparationBatch,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import _csv_file, profile_inputs

PROOF = "da012523808465b2e7909ac465ae8169daa2377627272509ada1665d03054b28"
BASE = "a8b4282d895fa3fe4caa4be457767e1f9c4080a3d90f8af72b3d966264ce194b"
PRIOR = "ffffd1ba96cd21322007a45ce746dbd372fc56f78e0dd8b2b8b545b8129316af"
HEADINGS = {
    "031124": (
        "有效成分及含量有效成分及含量：每ml中含有下列成分：",
        "每ml中含有下列成分",
        "mL",
    ),
    "041792": ("有效成分及含量每顆膠囊含以下成分：", "每顆膠囊含以下成分", "capsule"),
    "038117": ("有效成分及含量有效成分及含量(每膠囊含)：", "每膠囊含", "capsule"),
    "037947": (
        "有效成分及含量【劑型、含量】每粒膠囊含有：主成分：",
        "每粒膠囊含有",
        "capsule",
    ),
}
CODES = {
    "pentoxyverinecitrate": "4800000520",
    "carbetapentanecitrate": "4800000510",
    "tipepidinehibenzate": "4800003320",
    "bromhexinehydrochloride": "4800000310",
}


def parse_active(p, active, table):
    if p == "衛署藥輸字第023984號":
        # columns() has checked the header, row widths and all text in section 1.1.
        items = []
        for term, three, one, _ in table:
            if not all(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?mg", v) for v in (three, one)):
                raise ValueError("Missing amount or unit")
            items.append((term, one[:-2]))
        return "1粒量中", "capsule", items
    prefix, heading, basis = HEADINGS[p[-7:-1]]
    if table or not active.startswith(prefix):
        raise ValueError("Unexpected heading")
    items = []
    tail = active[len(prefix) :]
    while tail:
        match = re.match(r"([A-Za-z-]+)[.…]*([0-9]+(?:\.[0-9]+)?)mg", tail)
        if not match:
            raise ValueError("Unparsed ingredient")
        items.append(match.groups())
        tail = tail[match.end() :]
    return heading, basis, items


def amounts(p, items):
    aliases = {
        **NAMES,
        **CODES,
        "phenylephrinehcl": "1212002310",
        "anhydrouscaffeine": "2820000450",
    }
    if p == "衛署藥製字第038117號":
        aliases["caffeineanhydrous"] = "2820009450"
    result = {}
    for term, mg in items:
        code = aliases.get(term.lower().replace(" ", ""))
        if not code or code in result:
            raise ValueError("Unknown or repeated ingredient")
        result[code] = mg
    return result


def manufacturer_rows(folder, p):
    if p != "衛部藥輸字第026488號":
        return None
    # Full linked edges are pinned separately because the older graph projects fewer fields.
    versions = [
        (
            "r4",
            "5bf6ae1b72428cfeabf6fc321b9618616e52df92950ca9bece554a684cc69654",
            "0e1f20bdb47c6e3992f5b79d412d87435e9b6520d058539b6b38bd1dd4017174",
        ),
        (
            "r11",
            "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "e3a980e7e93ea387bd5f758146cda844ac9c5bced53465a0fc483f86e9ea1f39",
        ),
    ]
    return check_manufacturers(folder, p, versions, 3, {"製造商名稱", "製造廠廠址"})


def check_manufacturers(folder, p, versions, count, varying):
    for key, digest, _ in versions:
        path = folder / f"cough-{key}-37.csv"
        if path.is_symlink() or sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Changed TFDA 37")
        with _csv_file(path) as stream:
            rows = [
                r for r in csv.DictReader(stream, strict=True) if r["許可證字號"] == p
            ]
        if (
            len(rows) != count
            or len({r["製造商名稱"] for r in rows}) != count
            or {k for k in rows[0] if len({r[k] for r in rows}) > 1} != varying
        ):
            raise ValueError("Different registered products")
    return {digest: edges for _, digest, edges in versions}


def evidence(folder, p, note):
    docs = note["documents"]
    refs = []
    for i, d in enumerate(docs):
        html = d["section"] == "1.1"
        suffix = (f"-{i}" if len(docs) > 1 else "") + (".html" if html else ".pdf")
        first, last = [
            check_file(folder / f"cough-{t}-{p}{suffix}", d[t])
            for t in ("first", "latest")
        ]
        if d["first"]["observed_at"] >= d["latest"]["observed_at"]:
            raise ValueError("Invalid observation order")
        if html:
            for raw in (first, last):
                active, indication, table = sections(p, raw)
                if (
                    sha256(active.encode()).hexdigest() != d["active_sha256"]
                    or sha256(indication_text(indication).encode()).hexdigest()
                    != d["indication_sha256"]
                ):
                    raise ValueError("Changed label section")
                heading, basis, items = parse_active(p, active, table)
                method = "html_table" if table else "html_active_section"
        else:
            if first != last or not first.startswith(b"%PDF-"):
                raise ValueError("Changed PDF")
            refs.append(
                PdfReference(
                    url=d["url"], **d["first"], observation_sha256=rows_digest([d])
                )
            )
            method = "agent_page_transcription"
            if "reason" not in note:
                heading, basis, items = d["heading"], "tablet", d["ingredients_mg"]
    doc = docs[0]
    common = dict(
        **doc["first"],
        url=doc["url"],
        jurisdiction="TW",
        effective_on=None,
        review="unreviewed",
        method=method,
        form=note["form"],
        rows_sha256=note["rows_sha256"],
    )
    if "reason" in note:
        common.update(
            section="PDF p.1", reason=note["reason"], next_step=note["next_step"]
        )
        if len(docs) > 1:
            return MultiStop(**common, documents=refs)
        return CoughStop(**common, observation_sha256=rows_digest([note]))
    if len(docs) != 1:
        raise ValueError("Multiple product documents")
    return CoughFormula(
        **common,
        manufacturer_rows=manufacturer_rows(folder, p),
        observation_sha256=rows_digest([note]),
        section="1.1" if html else "PDF p.1 成分",
        basis=basis,
        mg_by_code=amounts(p, items),
        printed_permit=doc.get("printed_permit"),
        heading=heading,
        latest_at=doc["latest"]["observed_at"],
        latest_sha256=doc["latest"]["document_sha256"],
    )


def rebuild(folder):
    before, digest = load_profiles("20261214m")
    base = pinned("tw-profile-gaps-r4-v28.json", BASE)
    prior = pinned("tw-profile-gaps-r4-v27.json", PRIOR)
    notes = pinned("tw-cough-r11-v29.json", PROOF)["permits"]
    if digest != base["profile_sha256"] or notes.keys() != {
        g["permit"]
        for g in prior["gaps"]
        if len(g["missing_codes"]) == 1 and g["missing_codes"][0] in CODES.values()
    }:
        raise ValueError("Different single-gap cohort")
    permits, stops = {}, {}
    for p, note in notes.items():
        item = evidence(folder, p, note)
        (permits if isinstance(item, CoughFormula) else stops)[p] = item
    batch = CoughBatch(
        version="tw-profile/29",
        base_sha256=digest,
        exports=before.formulas.exports,
        permits=permits,
        stops=stops,
    )
    before.with_formulas(batch, digest)
    return batch


def verify_cough(folder, batch):
    if batch != rebuild(folder):
        raise ValueError("Different cough formula evidence")
    print(len(batch.permits), "cough formulas,", len(batch.stops), "documented stops")


def collect(folder, r4, r11):
    batch = rebuild(folder)
    base = pinned("tw-profile-gaps-r4-v28.json", BASE)
    return check_products(batch, base, r4, r11, "20261214m", "ambiguous")


def check_products(batch, base, r4, r11, previous, mapping):
    rows = {x["permit"]: x["rows"] for x in base["gaps"]}
    before, digest = load_profiles(previous)
    after = before.with_formulas(batch, digest)
    cohort = [*batch.permits, *getattr(batch, "stops", {})]
    for i, path in enumerate((r4, r11)):
        info, records = profile_inputs(path, cohort)
        if not i and info["snapshot"] != base["snapshot"]:
            raise ValueError("Different baseline")
        for p, r in zip(cohort, records, strict=True):
            if (
                r["permit"] != p
                or r["formula_exports"] != batch.exports[i]
                or before.resolve(r)["mapping"] != mapping
                or not i
                and rows[p] != [e["row"] for e in r["edges"] if e["source"] == 43]
            ):
                raise ValueError("Changed source or baseline for " + p)
            result = after.resolve(r)
            if p in batch.permits:
                if set(result.get("materials", {})) != (
                    {ALUMINUM_NAME}
                    if isinstance(batch, AluminumBatch)
                    else {DECLARATIONS[batch.permits[p].code][1]}
                    if isinstance(batch, PreparationBatch)
                    else set(batch.permits[p].materials())
                    if isinstance(batch, LiquidBatch)
                    else set()
                ):
                    raise ValueError("Unexpected material identity")
                if result["mapping"] != "mapped" or len(result["mechanisms"]) + len(
                    result.get("materials", {})
                ) != len(batch.permits[p].mg_by_code):
                    raise ValueError(
                        f"Check formula for {p}: {result.get('formulation_stop')}"
                    )
            elif (
                result["mapping"] != mapping
                or result["mechanisms"]
                or result["interaction_queries"]
                or result.get("formulation_stop") != batch.stops[p].reason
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
    with args.out.open("x") as f:
        f.write(batch.model_dump_json(indent=2) + "\n")
