"""Check TFDA link cardinality, historical conflicts and specific section receipts."""

import argparse
import csv
import hashlib
import json
import runpy
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from urllib.parse import unquote

from pharmacy_mcp.infrastructure.storage.tw_label_html import _Anchors

M = runpy.run_path(str(Path(__file__).with_name("atc3_identity.py")))
ROOT = M["ROOT"]
SHA = M["sha"]
LEAD = "衛署罕菌疫輸字第000003號"


def links(fields):
    urls = sorted(
        {x.strip() for field in fields for x in field.split(";") if x.strip()}
    )
    if not all(
        x.startswith("https://mcp.fda.gov.tw/") and x.count("https://") == 1
        for x in urls
    ):
        raise ValueError("Unexpected TFDA URL")
    return urls


class Interaction(_Anchors):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        if not self.stopped and self.section == "7" and self.inner and data.strip():
            self.parts.append(data.strip())
        super().handle_data(data)


def section(body, permit):
    page = Interaction()
    page.feed(body.decode("utf-8-sig"))
    page.close()
    if page.permits != [permit] or page.inner:
        raise ValueError("Ambiguous permit or section")
    if page.sections.get("7") != "交互作用":
        return {"section": "unverified"}
    if not page.parts:
        raise ValueError("Empty section")
    return {
        "section": "7",
        "section_sha256": hashlib.sha256(" ".join(page.parts).encode()).hexdigest(),
    }


def read(path):
    return json.loads(path.read_bytes())


def build(master, claims, raw, cache):
    identity = read(ROOT / "identity-114.json")
    progress = read(ROOT / "progress-114.json")
    examples = identity["exemplars"]
    sources = read(ROOT / "volume-114.json")["source_hashes"]
    if SHA(master) != sources["23715"] or SHA(claims) != sources["22131"]:
        raise ValueError("Wrong NHI vintage")
    for n in (36, 39):
        if SHA(raw / f"tfda-{n}.csv") != identity["sources"][str(n)]["sha256"]:
            raise ValueError("Wrong TFDA vintage")
    prices = defaultdict(set)
    missing_price = set()
    with master.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            code = row["藥品代號"].strip()
            if int(row["有效起日"]) <= 1141231 and int(row["有效迄日"]) >= 1140101:
                if row["支付價"].strip() in ("-", ""):
                    missing_price.add(code)
                else:
                    prices[code].add(Decimal(row["支付價"]))
    with claims.open(encoding="utf-8-sig", newline="") as f:
        units = {
            r["藥品代碼"]: [r["醫令量_合計"], r["含包裹支付的醫令量_合計"]]
            for r in csv.DictReader(f)
        }
    vol = runpy.run_path(str(Path(__file__).with_name("atc3_volume.py")))
    if SHA(vol["NAMES"]) != sources["mapping"]:
        raise ValueError("Changed name mapping")
    paid = {
        k: Decimal(values[1])
        for k, values in units.items()
        if k not in missing_price and prices[k] and min(prices[k]) > 0
    }
    with master.open(encoding="utf-8-sig", newline="") as f:
        rerank = vol["rank"](
            csv.DictReader(f), paid, vol["read_names"](vol["NAMES"]), "114", 1151214
        )
    prior = read(ROOT / "volume-114.json")["groups"]
    changes = {}
    for group, record in rerank["groups"].items():
        old = prior[group]["top"]
        current = record["top"]
        if old != current:
            changes[group] = {
                "before": [x["name"] for x in old],
                "after": current,
                "rank_changed": [x["name"] for x in old]
                != [x["name"] for x in current],
            }
    sensitivity = {
        "missing_price_codes": len(missing_price.intersection(units)),
        "included_codes": len(paid),
        "all_groups": len(prior),
        "seats": sum(len(g["top"]) for g in rerank["groups"].values()),
        "changes": changes,
    }
    cancelled = defaultdict(set)
    candidates = set()
    for row in M["rows"](raw / "tfda-36.csv", 36):
        permit = row["許可證字號"].strip()
        if row["註銷狀態"].strip():
            cancelled[permit].add((row["註銷日期"], row["註銷理由"]))
        if (
            row["主成分略述"].strip().upper() == "THYROTROPIN ALFA"
            and "THYROGEN" in row["英文品名"].upper()
        ):
            candidates.add(permit)
    if LEAD not in candidates:
        raise ValueError("Missing secondary lead")
    secondary = links(
        [
            r["仿單圖檔連結"]
            for r in M["rows"](raw / "tfda-39.csv", 39)
            if r["許可證字號"] == LEAD
        ]
    )
    expanded = {}
    risks = {}
    for code, record in examples.items():
        urls = links(record.get("inserts", []))
        if len(urls) > 1:
            expanded[code] = urls
        events = cancelled.get(record.get("permit"), set())
        zero = code not in missing_price and prices[code] == {Decimal(0)}
        multi = len(record.get("ingredients", [])) > 1
        if events or zero or multi:
            risks[code] = {
                "zero_price_only": zero,
                "multiple_ingredients": multi,
                "cancellation": sorted(events),
                "billed_and_inclusive": units[code],
            }
    zero_names = {
        k for k, v in read(ROOT / "follow-114.json").items() if not v["pmids"]
    }
    result = {}
    for key, seat in progress["seats"].items():
        if seat["name"] not in zero_names:
            continue
        code = seat["example_code"]
        rec = examples[code]
        lead = key == "H01A-2"
        permit = LEAD if lead else rec["permit"]
        expected = secondary if lead else links(rec["inserts"])
        captures = []
        for i in range(len(expected)):
            tag = key + (f"-{i + 1}" if len(expected) > 1 or lead else "")
            path = cache / "labels" / tag
            receipt = read(path.with_suffix(".json"))
            body = path.with_suffix(".raw").read_bytes()
            if (
                receipt["code"] != "200"
                or receipt["source"] not in expected
                or hashlib.sha256(body).hexdigest() != receipt["sha256"]
            ):
                raise ValueError("Wrong receipt")
            if body.startswith(b"%PDF"):
                if unquote(receipt["url"]) != receipt["source"]:
                    raise ValueError("PDF redirect")
                mark = {"section": "pdf_unverified"}
            else:
                if (
                    unquote(receipt["url"])
                    != f"https://mcp.fda.gov.tw/im_detail_1/{permit}?export=opendata"
                ):
                    raise ValueError("Unexpected detail page")
                mark = section(body, permit)
            captures.append({**receipt, **mark})
        if sorted(x["source"] for x in captures) != expected:
            raise ValueError("Missing attachment")
        result[key] = {
            "name": seat["name"],
            "example_code": code,
            "permit": permit,
            "lead_only": lead,
            "captures": captures,
        }
    for key, term in (("A02A-2", "aldioxa"), ("M03B-3", "phenprobamate")):
        file = cache / "hits" / f"{term}-label.json"
        search = read(file)
        if search["warnings"] or len(search["items"]) != min(
            search["limit"], search["total"]
        ):
            raise ValueError("Invalid PubMed response")
        result[key]["targeted"] = {
            **{k: search[k] for k in ("q", "observed", "limit", "total")},
            "sha256": SHA(file),
            "pmids": [a["pmid"] for a in search["items"]],
        }
    return {
        "identity_sha256": SHA(ROOT / "identity-114.json"),
        "progress_sha256": SHA(ROOT / "progress-114.json"),
        "price_sensitivity": sensitivity,
        "expanded": expanded,
        "flags": risks,
        "zero_follow_up": result,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("master", "claims", "raw", "cache", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    data = build(args.master, args.claims, args.raw, args.cache)
    with args.output.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
