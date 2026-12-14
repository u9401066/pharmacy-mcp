"""Replay combinations that gained all remaining ingredient codes in v19 or v21."""

import argparse
import json
import re
from pathlib import Path

from tw_formulation_scans import pinned
from tw_small_products import check_file, extract

from pharmacy_mcp.domain.models.tw_formulation import (
    FormulationBatch,
    ReconciledFormula,
    SaltFormula,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_formulation import COMBINATION_NAMES
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs
from pharmacy_mcp.infrastructure.storage.tw_label_html import section_two

BASE = "c72a368f63657599c63d7b4f92fdeb9ce0cafdb5c1b484fb123f7f7b376403c6"
PRIOR = "f301d7fc839c592541cb3c34eebce129c45eefa0e71b323eb34a929f34683bda"
PROOF = "fe54957866cf51990bcf0283c6419a104a38c0cf2593f2311de260d9802aea4a"
NAMES = {
    "noscapinehydrochloride": "4800002410",
    "noscapinehcl": "4800002410",
    "dextromethorphanhcl": "4800001020",
    **COMBINATION_NAMES,
    "taurine": "9200000900",
    "ammoniumchloride": "4004000200",
    "quininesulfate": "0820000630",
    "n-acetyl-p-aminophenol": "2808000100",
    "guaiacolglycerinether": "4800001420",
    "nicotinamide": "8810000300",
    "vitaminb1": "8810100500",
    "vitaminb2": "8810200400",
}
HEADS = {
    "衛署藥製字第011850號": ("有效成分及含量每毫升(mL)含有：", "mL"),
    "衛署藥製字第041495號": ("有效成分及含量每粒含有效成分及含量：", "capsule"),
    "內衛藥製字第015313號": ("有效成分及含量Eachcapcontains：", "capsule"),
    "衛署藥製字第029847號": ("有效成分及含量Eachmlcontains：", "mL"),
}


def section_items(permit, text):
    header, basis = HEADS[permit]
    if not text.startswith(header):
        raise ValueError("Missing serving")
    items = []
    body = text[len(header) :]
    if permit == "衛署藥製字第011850號":
        if not body.endswith("。"):
            raise ValueError("Unverified active section")
        for part in body[:-1].split("、"):
            match = re.fullmatch(r"([A-Za-z-]+)([0-9]+(?:\.[0-9]+)?)毫克\(mg\)", part)
            if not match:
                raise ValueError("Unverified active section")
            items.append(match.groups())
        return basis, items
    while body:
        m = re.match(r"([A-Za-z0-9-]+)(?:…{2,}|\.{2,})([0-9]+(?:\.[0-9]+)?)mg", body)
        if not m:
            raise ValueError("Unverified active section")
        items.append((m[1], m[2]))
        body = body[m.end() :]
    return basis, items


def amounts(items):
    result = {}
    for name, amount in items:
        code = NAMES.get(name.lower().replace(" ", ""))
        if not code or code in result:
            raise ValueError("Unknown or duplicate ingredient")
        result[code] = amount
    return result


SALT_PROOF = "ad9b673bf5d611f80fece8d97a88e60711a6f4907bfba9814bd1acd22e997b9b"
SALT_PRIOR = "a7cfa8b9237c8248c037230ef2324de2e9293f7346c8cc230c3b93f163c7ab77"
SALT_BASE = "0896077fb6d8a5039cd7923e4b6cdfbe6a98141b67cecf3e353f39c8166788c4"
PAGES = {
    "衛署藥製字第001535號": (
        1,
        "Each capsule contains:",
        "衛署藥製字第01535號",
        "capsule",
    ),
    "衛署藥製字第004561號": (
        1,
        "每錠中含有效成份如下",
        "衛署藥製字第004561號",
        "tablet",
    ),
    "衛署藥製字第039814號": (
        1,
        "有效成分及含量：每粒含",
        "衛署藥製字第 GMP G-5257 039814 號",
        "capsule",
    ),
    "衛署藥製字第015112號": (1, "每1ml中含有", "衛署藥製字第15112號", "mL"),
    "衛署藥製字第030564號": (
        2,
        "每2膠囊中含有",
        "衛署藥製字第030564號",
        "two_capsules",
    ),
}


def ledger(folder, version):
    if version == "tw-profile/22":
        return pinned("tw-combinations-r11-v22.json", SALT_PROOF)["permits"]
    if version != "tw-profile/20":
        raise ValueError("Unknown follow-up")
    report = pinned("tw-combinations-r11-v20.json", PROOF)
    for proof in report["synonyms"]:
        payload = check_file(folder / (str(proof["cid"]) + ".json"), proof)
        (entry,) = json.loads(payload)["InformationList"]["Information"]
        if entry["CID"] != proof["cid"] or not {
            proof["term"],
            proof["canonical"],
        } <= set(entry["Synonym"]):
            raise ValueError("Missing synonym")
    return report["permits"]


def reconcile(folder, permit, note):
    if not note["links"]:
        if note.get("stop") != "no_link":
            raise ValueError("Unverified link")
        return None
    if len(note["links"]) > 1:
        if len(note["links"]) != len(note["documents"]) or not note.get("stop"):
            raise ValueError("Unverified versions")
        for i, proof in enumerate(note["documents"]):
            check_file(folder / f"{permit}-{i}.pdf", proof)
        return None
    html = "indexed" in note
    name = permit + (".html" if html else ".pdf")
    files = [
        check_file(folder / (key + "-" + name), note[key])
        for key in ["first", "latest"]
    ]
    if html:
        doc = note["indexed"]
        files.append(check_file(folder / name, doc))
        texts = {extract(permit, raw) for raw in files}
        indications = {section_two(raw, permit) for raw in files}
        if len(texts) != 1 or len(indications) != 1 or not all(indications):
            raise ValueError("Changed section")
        if note.get("stop"):
            return None
        basis, items = section_items(permit, texts.pop())
        section = "1.1"
    else:
        doc = note["latest"]
        if files[0] != files[1] or not files[0].startswith(b"%PDF-"):
            raise ValueError("Changed PDF")
        if note.get("stop"):
            return None
        page = note["transcription"]
        if (
            permit not in PAGES
            or (page["page"], page["heading"], page["printed_permit"])
            != PAGES[permit][:3]
        ):
            raise ValueError("Unverified page or basis")
        basis = PAGES[permit][3]
        items = page["ingredients_mg"]
        section = f"PDF p.{page['page']} 成分"
    return dict(
        **doc,
        section=section,
        url=note["links"][0],
        jurisdiction="TW",
        effective_on=None,
        method="html_section" if html else "agent_page_transcription",
        review="unreviewed",
        observation_sha256=rows_digest([note]),
        basis=basis,
        mg_by_code=amounts(items),
    )


def product(version, values, form, digest):
    if version == "tw-profile/22":
        (salt,) = values["mg_by_code"].keys() & {"4800002410", "4800001020"}
        return SaltFormula(**values, form=form, rows_sha256=digest, salt_code=salt)
    return ReconciledFormula(**values, form=form, rows_sha256=digest)


def verify_followup(folder, batch):
    pages = ledger(folder, batch.version)
    if batch.permits.keys() != {p for p, n in pages.items() if "stop" not in n}:
        raise ValueError("Changed permit set")
    for p, note in pages.items():
        if values := reconcile(folder, p, note):
            item = batch.permits[p]
            if product(batch.version, values, item.form, item.rows_sha256) != item:
                raise ValueError("Different composition")
    print(len(pages), "combinations,", len(batch.permits), "complete matching formulas")


def collect(r4, r11, folder, version):
    if version == "tw-profile/22":
        old, digest = load_profiles("20261214l")
        prior = pinned("tw-profile-gaps-r4-v20.json", SALT_PRIOR)
        baseline = pinned("tw-profile-gaps-r4-v21.json", SALT_BASE)
    else:
        old, digest = load_profiles("20261214k")
        prior = pinned("tw-profile-gaps-r4-v18.json", PRIOR)
        baseline = pinned("tw-profile-gaps-r4-v19.json", BASE)
    incomplete = {g["permit"] for g in prior["gaps"] if g["mapping"] == "incomplete"}
    cases = {
        g["permit"]: g
        for g in baseline["gaps"]
        if g["mapping"] == "ambiguous" and g["permit"] in incomplete
    }
    pages = ledger(folder, version)
    snapshots = [profile_inputs(path, list(cases)) for path in (r4, r11)]
    exports = [data[0]["formula_exports"] for _, data in snapshots]
    if (
        cases.keys() != pages.keys()
        or baseline["profile_sha256"] != digest
        or snapshots[0][0]["snapshot"] != baseline["snapshot"]
        or exports != old.formulas.exports
    ):
        raise ValueError("Changed baseline")
    out = {}
    for (p, gap), *records in zip(
        cases.items(), *(data for _, data in snapshots), strict=True
    ):
        note = pages[p]
        for record in records:
            if (
                record["permit"] != p
                or old.resolve(record)["mapping"] != "ambiguous"
                or [
                    u
                    for e in record["edges"]
                    if e["source"] == 39
                    for u in e["attributes"]["insert_urls"]
                ]
                != note["links"]
            ):
                raise ValueError("Different product")
        edges = records[0]["edges"]
        if [e["row"] for e in edges if e["source"] == 43] != gap["rows"]:
            raise ValueError("Different baseline rows")
        if values := reconcile(folder, p, note):
            (form,) = [e["attributes"]["劑型"] for e in edges if e["source"] == 37]
            rows = [e["attributes"] for e in edges if e["source"] == 43]
            item = product(version, values, form, rows_digest(rows))
            for record in records:
                if reason := item.conflict(record):
                    raise ValueError(f"{p} {reason}")
            out[p] = item
    batch = FormulationBatch(
        version=version, base_sha256=digest, exports=exports, permits=out
    )
    updated = old.with_formulas(batch, digest)
    if any(
        (updated.resolve(r)["mapping"] == "mapped") != (r["permit"] in out)
        for _, data in snapshots
        for r in data
    ):
        raise ValueError("Unverified promotion")
    return batch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", choices=["20", "22"], default="20")
    for name in ("r4", "r11", "folder", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    batch = collect(args.r4, args.r11, args.folder, "tw-profile/" + args.version)
    verify_followup(args.folder, batch)
    with args.out.open("x") as f:
        f.write(batch.model_dump_json(indent=2) + "\n")


if __name__ == "__main__":
    main()
