"""Cross-check one volume exemplar per slot against TFDA tables. No clinical transfer."""

import argparse
import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1] / "docs/architecture/atc3"
LINK = re.compile(
    r"https://lmspiq\.fda\.gov\.tw/web/DRPIQ/DRPIQ1000Result\?licId=([0-9]{8})"
)
TABLES = (36, 39, 41, 43)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).upper().split())


def rows(path, n):
    with (
        ZipFile(path) as data,
        data.open(f"{n}_2.csv") as raw,
        TextIOWrapper(raw, encoding="utf-8-sig", newline="") as text,
    ):
        yield from csv.DictReader(text)


def match(nhi, registry, permit_info, titles):
    if len(nhi) != 1:
        return {"status": "ambiguous_nhi"}
    atc, form, link, title, english, ingredient = next(iter(nhi))
    record = {"atc": atc, "form": form}
    leads = sorted(titles.get((title, english), set())) if title and english else []
    locator = LINK.fullmatch(link)
    if not locator or locator[1] == "00000000":
        return dict(record, status="no_locator", bilingual_leads=leads)
    record["locator"] = locator[1]
    ids = registry.get(locator[1], set())
    if len(ids) != 1:
        return dict(
            record,
            status="permit_not_unique",
            candidates=sorted(ids),
            bilingual_leads=leads,
        )
    permit = next(iter(ids))
    info = permit_info[permit]
    record.update(
        permit=permit,
        **{k: sorted(v) for k, v in info.items() if k not in ("cn", "en")},
    )
    flags = []
    if not (title and title in info["cn"] or english and english in info["en"]):
        flags.append("title")
    if info["atcs"] != {atc}:
        flags.append("atc")
    if not form or info["forms"] != {form}:
        flags.append("form")
    names = info["ingredients"]
    if len(names) != 1 or not all(
        x
        and (
            ingredient == x
            or re.match(re.escape(x) + r" (?:[0-9]|\.[0-9])", ingredient)
        )
        for x in names
    ):
        flags.append("ingredient")
    if info["cancelled"]:
        flags.append("registry_status")
    record.update(status="review" if flags else "concordant_fields", flags=flags)
    return record


def build(master, raw):
    path = ROOT / "volume-114.json"
    volume = json.loads(path.read_bytes())
    if sha(master) != volume["source_hashes"]["23715"]:
        raise ValueError("Changed NHI master")
    targets = {
        x["example_code"]: x for g in volume["groups"].values() for x in g["top"]
    }
    if len(targets) != sum(len(g["top"]) for g in volume["groups"].values()):
        raise ValueError("Repeated exemplar")
    sources, results = resolve_codes(master, raw, targets)
    return {
        "volume_sha256": sha(path),
        "sources": sources,
        "counts": Counter(x["status"] for x in results.values()),
        "exemplars": results,
    }


def resolve_codes(master, raw, targets):
    """Apply the same locator, title and ingredient checks to all target codes."""
    nhi = defaultdict(set)
    ids = set()
    with master.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            code = r["藥品代號"].strip()
            if (
                code not in targets
                or int(r["有效起日"]) > 1141231
                or int(r["有效迄日"]) < 1140101
            ):
                continue
            atc = r["ATC代碼"].strip()
            name = norm(r["成分"])
            if atc not in targets[code]["atc"] or name != norm(
                targets[code]["example_ingredient"]
            ):
                raise ValueError("Exemplar differs from frozen ranking")
            url = r["藥品代碼超連結"].strip()
            if locator := LINK.fullmatch(url):
                ids.add(locator[1])
            nhi[code].add(
                (
                    atc,
                    norm(r["劑型"]),
                    url,
                    norm(r["藥品中文名稱"]),
                    norm(r["藥品英文名稱"]),
                    name,
                )
            )
    sought = {(x[3], x[4]) for data in nhi.values() for x in data}
    titles = defaultdict(set)
    registry = defaultdict(set)
    info = defaultdict(
        lambda: {
            k: set()
            for k in (
                "cn",
                "en",
                "forms",
                "ingredients",
                "atcs",
                "cancelled",
                "inserts",
                "modified",
            )
        }
    )
    sources = {}
    meta = {r["source"]: r for r in json.loads((raw / "retrieval.json").read_bytes())}
    for n in TABLES:
        table = raw / f"tfda-{n}.csv"
        sources[n] = dict(meta[n], sha256=sha(table))
        for r in rows(table, n):
            p = r["許可證字號"].strip()
            if n == 36:
                key_pair = norm(r["中文品名"]), norm(r["英文品名"])
                if key_pair in sought and p:
                    titles[key_pair].add(p)
                m = re.fullmatch(
                    "DH[AY][0S]([0-9]{8})[0-9]{2}", r["通關簽審文件編號"].strip()
                )
                if not m or m[1] not in ids or not p:
                    continue
                registry[m[1]].add(p)
                row = info[p]
                for key, field in (
                    ("cn", "中文品名"),
                    ("en", "英文品名"),
                    ("forms", "劑型"),
                    ("cancelled", "註銷狀態"),
                    ("modified", "異動日期"),
                ):
                    if v := norm(r[field]):
                        row[key].add(v)
            elif p in info:
                key, field = {
                    39: ("inserts", "仿單圖檔連結"),
                    41: ("atcs", "代碼"),
                    43: ("ingredients", "成分名稱"),
                }[n]
                value = r[field].strip()
                if value:
                    info[p][key].add(value if n == 39 else norm(value))
    results = {
        code: match(nhi[code], registry, info, titles) for code in sorted(targets)
    }
    return sources, results


def title_result(code, nhi, tfda):
    """Classify exact bilingual display differences. Never guess a letter or unit."""
    if len(nhi) != 2 or len(tfda) != 2 or not all([*nhi, *tfda]):
        return "hold"
    if (
        code == "BC26536100"
        and list(nhi)
        == ["奧欣明?膜衣錠10毫克", "OPSUMIT?(CM) FILM-COATED TABLETS 10 MG"]
        and list(tfda) == [s.replace("?", "®") for s in nhi]
    ):
        return "reviewed_mark"
    quotes = str.maketrans({"“": '"', "”": '"'})
    if all(
        a != b and a.translate(quotes) == b.translate(quotes) and "?" not in a
        for a, b in zip(nhi, tfda, strict=True)
    ):
        return "quotes"
    return "hold"


def title_audit(master, raw):
    """Revisit title flags without overwriting the frozen registry decision."""
    identity = ROOT / "identity-114.json"
    record = json.loads(identity.read_bytes())
    volume = ROOT / "volume-114.json"
    registry = raw / "tfda-36.csv"
    if (
        sha(volume) != record["volume_sha256"]
        or sha(master) != json.loads(volume.read_bytes())["source_hashes"]["23715"]
        or sha(registry) != record["sources"]["36"]["sha256"]
    ):
        raise ValueError("Changed title source")
    flagged = {
        code: r
        for code, r in record["exemplars"].items()
        if "title" in r.get("flags", [])
    }
    permits = {r["permit"] for r in flagged.values()}
    names = defaultdict(set)
    labels = defaultdict(set)
    with master.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            code = r["藥品代號"].strip()
            if (
                code in flagged
                and int(r["有效起日"]) <= 1141231
                and int(r["有效迄日"]) >= 1140101
            ):
                names[code].add(
                    (norm(r["藥品中文名稱"]), norm(r["藥品英文名稱"]), norm(r["成分"]))
                )
    for r in rows(registry, 36):
        permit = r["許可證字號"].strip()
        if permit in permits:
            labels[permit].add((norm(r["中文品名"]), norm(r["英文品名"])))
    results = {}
    for code, item in flagged.items():
        permit = item["permit"]
        if len(names[code]) != 1 or len(labels[permit]) != 1:
            raise ValueError("Ambiguous title")
        *nhi, ingredient = next(iter(names[code]))
        tfda = list(next(iter(labels[permit])))
        results[code] = {
            "permit": permit,
            "form": item["form"],
            "ingredient": ingredient,
            "nhi": nhi,
            "tfda": tfda,
            "status": title_result(code, nhi, tfda),
        }
    return {
        "identity_sha256": sha(identity),
        "counts": Counter(r["status"] for r in results.values()),
        "records": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("master", "tfda", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--titles", action="store_true")
    args = parser.parse_args()
    result = (title_audit if args.titles else build)(args.master, args.tfda)
    with args.output.open("x", encoding="utf8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(result["counts"])
