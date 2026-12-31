"""Revisit unresolved NHI locators without promoting bilingual leads to identifiers."""

import argparse
import csv
import json
import re
import runpy
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

PRODUCT = runpy.run_path(str(Path(__file__).with_name("atc3_product_evidence.py")))
ID = PRODUCT["ATC"]["M"]
ROOT = PRODUCT["ROOT"]
read = PRODUCT["read"]
sha = PRODUCT["SHA"]
norm = ID["norm"]
# The R is part of the key. Six-digit links are not shorter forms of this key.
LINK = re.compile(
    r"https://lmspiq\.fda\.gov\.tw/web/DRPIQ/DRPIQ1000Result\?licId=([0-9]{8}|52R[0-9]{5})"
)
CUSTOMS = re.compile(r"DH[AY][0S]([0-9]{8}|52R[0-9]{5})[0-9]{2}")


def strength_matches(nhi, composition):
    if len(composition) != 1:
        return False
    name, amount, unit, basis = next(iter(composition))
    # Compare a per-mL strength only to a per-mL declaration.
    if unit not in {"MG", "kBq"}:
        return False
    if basis == "EACH ML CONTAINS:":
        unit += "/mL" if nhi.endswith("/mL") else "/ML"
    elif not re.fullmatch(
        r"(?:EACH (?:TABLET|TAB|CAPSULE|SUSTAINED RELEASE TABLET) CONTAINS ?:|PER UNIT DOSE)",
        basis,
    ):
        return False
    if not name or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", amount) or not unit:
        return False
    match = re.fullmatch(r"(.+) ([0-9]*\.[0-9]+|[0-9]+) " + re.escape(unit), nhi)
    return bool(
        match
        and norm(match[1]) == name
        and Decimal(amount) > 0
        and Decimal(match[2]) == Decimal(amount)
    )


def decision(locator, direct, titles, warnings):
    if len(direct) > 1 or len(titles) > 1 or (direct and titles and direct != titles):
        return "ambiguous", "查多個候選及直接識別碼衝突。"
    if not direct and not titles:
        return "no_match", "查健保特殊品項原件及主管機關之有效期間，不補碼或套用他品。"
    if warnings or (direct and (not locator or not titles)):
        return "field_review", "回查劑型、成分計量基準、品名及版本差異，禁止直接轉用。"
    if direct:
        return (
            "unique_customs",
            "核對仿單核准版次與使用途徑，不從品項身分外推研究適用性。",
        )
    return "title_lead", "請以主管機關的品項證號關聯補證，品名一致仍保留候選。"


def candidates(master, raw):
    identity = ROOT / "identity-114.json"
    frozen = read(identity)
    volume = ROOT / "volume-114.json"
    if (
        sha(volume) != frozen["volume_sha256"]
        or sha(master) != read(volume)["source_hashes"]["23715"]
        or any(
            sha(raw / f"tfda-{n}.csv") != v["sha256"]
            for n, v in frozen["sources"].items()
        )
    ):
        raise ValueError("Changed authority source")
    gaps = {
        k: v
        for k, v in frozen["exemplars"].items()
        if v["status"] in ("no_locator", "permit_not_unique")
    }
    source = defaultdict(set)
    with master.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            code = r["藥品代號"].strip()
            if (
                code in gaps
                and int(r["有效起日"]) <= 1141231
                and int(r["有效迄日"]) >= 1140101
            ):
                source[code].add(
                    (
                        r["藥品代碼超連結"].strip(),
                        norm(r["藥品中文名稱"]),
                        norm(r["藥品英文名稱"]),
                        r["成分"].strip(),
                    )
                )
    if source.keys() != gaps.keys() or any(len(v) != 1 for v in source.values()):
        raise ValueError("Changed NHI gap cohort")
    inputs = {k: next(iter(v)) for k, v in source.items()}
    locators = {
        k: m[1] if (m := LINK.fullmatch(row[0])) else None for k, row in inputs.items()
    }
    cn = {r[1] for r in inputs.values() if r[1]}
    mapping = defaultdict(set)
    names = defaultdict(set)
    wanted = set()
    for r in ID["rows"](raw / "tfda-36.csv", 36):
        p = r["許可證字號"].strip()
        title = norm(r["中文品名"]), norm(r["英文品名"])
        key = CUSTOMS.fullmatch(r["通關簽審文件編號"].strip())
        if not p:
            continue
        if key and key[1] in locators.values():
            mapping[key[1]].add(p)
        elif title[0] not in cn:
            continue
        if all(title):
            names[title].add(p)
        wanted.add(p)
    # Collect every row attached to each candidate permit, including conflicting
    # names that did not participate in the original candidate selection.
    info = defaultdict(lambda: defaultdict(set))
    for r in ID["rows"](raw / "tfda-36.csv", 36):
        p = r["許可證字號"].strip()
        if p not in wanted:
            continue
        row = info[p]
        row["names"].add((norm(r["中文品名"]), norm(r["英文品名"])))
        row["forms"].add(norm(r["劑型"]))
        row["modified"].add(r["異動日期"].strip())
        row["customs"].add(r["通關簽審文件編號"].strip())
        if r["註銷狀態"].strip():
            row["cancelled"].add(norm(r["註銷狀態"]))
    for n in (39, 41, 43):
        for r in ID["rows"](raw / f"tfda-{n}.csv", n):
            p = r["許可證字號"].strip()
            if p not in info:
                continue
            if n == 39:
                info[p]["urls"].add(r["仿單圖檔連結"].strip())
            elif n == 41:
                info[p]["atcs"].add(norm(r["代碼"]))
            else:
                info[p]["composition"].add(
                    (
                        norm(r["成分名稱"]),
                        r["含量"].strip(),
                        r["含量單位"].strip(),
                        norm(r["處方標示"]),
                    )
                )
    results = {}
    for code, (link, ch, en, ingredient) in sorted(inputs.items()):
        gap = gaps[code]
        locator = locators[code]
        direct = mapping.get(locator, set())
        titles = names.get((ch, en), set()) if ch and en else set()
        if sorted(titles) != gap["bilingual_leads"]:
            raise ValueError("Changed bilingual leads")
        # Preserve packaging wording as an unresolved difference, never strip
        # suffixes from arbitrary drug names.
        warnings = []
        if (
            code == "BC211401G0"
            and not titles
            and not direct
            and (ch, en) == ("贊安諾錠0.5毫克", "XANAX TABLETS 0.5MG(鋁箔/膠箔)")
        ):
            titles = names.get((ch, "XANAX TABLETS 0.5MG"), set())
            warnings.append("packaging_text")
        ids = direct | titles
        candidate = {}
        if len(ids) == 1:
            p = next(iter(ids))
            row = info[p]
            if row["names"] != {(ch, en)} and "packaging_text" not in warnings:
                warnings.append("name")
            if any(
                x and (not (m := CUSTOMS.fullmatch(x)) or m[1] != locator)
                for x in row["customs"]
            ):
                warnings.append("customs_mismatch")
            if row["cancelled"]:
                warnings.append("cancelled")
            if row["forms"] != {gap["form"]}:
                warnings.append("form")
            if row["atcs"] != {gap["atc"]}:
                warnings.append("atc")
            if not strength_matches(ingredient, row["composition"]):
                warnings.append("strength_or_material")
            if row["urls"] != {"https://mcp.fda.gov.tw/exportpdf/" + p}:
                warnings.append("label_link")
            candidate = {
                "permit": p,
                "fields": {
                    k: sorted(list(x) if isinstance(x, tuple) else x for x in v)
                    for k, v in row.items()
                },
            }
        state, step = decision(locator, direct, titles, warnings)
        if state == "no_match" and not locator:
            step = (
                "六位來源碼未核實，追查健保專案給付或輸入公告，不能以同成分藥證補碼。"
            )
        elif "packaging_text" in warnings:
            step = "TFDA 英文品名不含健保的鋁箔／膠箔註記，待核對包裝版本及正式代碼。"
        elif "strength_or_material" in warnings:
            step = "確認鹽重、活性基劑量、分母單位及核准處方，勿自動換算。"

        results[code] = {
            "source_status": gap["status"],
            "link": link,
            "locator": locator,
            "direct": sorted(direct),
            "titles": sorted(titles),
            "nhi_names": [ch, en],
            "ingredient": ingredient,
            "atc": gap["atc"],
            "form": gap["form"],
            "warnings": warnings,
            "candidate": candidate,
            "status": state,
            "next_step": step,
        }
    return {
        "identity_sha256": sha(identity),
        "counts": Counter(r["status"] for r in results.values()),
        "records": results,
    }


def capture(report, cache, through):
    patch = PRODUCT["locations"](through)[0]
    seats, studies, snapshot = PRODUCT["cohort"](through)
    seat_by_code = {v["example_code"]: v for v in seats.values()}
    records = {}
    for code, row in report["records"].items():
        candidate = row["candidate"]
        if not candidate or "label_link" in row["warnings"]:
            continue
        source = candidate["fields"]["urls"][0]
        permit = candidate["permit"]
        if source != "https://mcp.fda.gov.tw/exportpdf/" + permit:
            raise ValueError("Unexpected label source")
        name = seat_by_code[code]["name"]
        evidence = studies[name]
        after, held = evidence["after"], evidence["held"]
        item = PRODUCT["extract"](
            cache / f"{code}-1.raw",
            permit,
            source,
            after.keys() | held.keys(),
            include_pk=True,
            record_stops=True,
        )
        records[code] = {
            "name": name,
            "candidate_permit": permit,
            "status": row["status"],
            "label": item,
            "mentions": {
                p: {"pmids": (held | after)[p], "disputed": p in held}
                for p in item["hits"]
            },
        }
    return {
        "through": through,
        "patch_sha256": sha(patch),
        "snapshot": snapshot,
        "records": records,
    }


def build(master, raw, cache, through):
    audit = candidates(master, raw)
    return {
        "scope": "registry_follow_up",
        "clinical_transfer": False,
        **audit,
        "labels": capture(audit, cache, through),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("master", "tfda", "cache", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--through", choices=PRODUCT["BATCHES"], required=True)
    args = parser.parse_args()
    report = build(args.master, args.tfda, args.cache, args.through)
    with args.output.open("x", encoding="utf8") as stream:
        print(json.dumps(report, ensure_ascii=False, indent=2), file=stream)
    print(report["counts"])
