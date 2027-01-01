"""Freeze a Taiwan claims-volume cohort. Never infer identities from ATC alone."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "docs/architecture/atc3"
NAMES = ROOT / "names-114.tsv"
ATC = re.compile("[ABCDGHJLMNPRSV][0-9]{2}[A-Z]{2}[0-9]{2}")
STRENGTH = re.compile(
    r" (?=[\d.]+ (?:MG|GM|G|ML|MCG|U|IU|MEQ|%|UG|UNIT|L|MCI|MU|MMOL|KIU|MIU|MBQ|CC|KG|VIAL|TAB|DOSE|ACTUATION)(?![A-Z]))"
)
QTY = "含包裹支付的醫令量_合計"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_names(path):
    mapping = {}
    with path.open(encoding="utf8", newline="") as f:
        for atc, name, target in csv.reader(f, delimiter="\t"):
            if (atc, name) in mapping or not target or not ATC.fullmatch(atc):
                raise ValueError("Invalid crosswalk")
            mapping[atc, name] = target
    return mapping


def read_amounts(rows, year):
    amounts = {}
    for row in rows:
        if (row["費用年"], row["申報起始年月"], row["申報結束年月"]) != (
            year,
            year + "01",
            year + "12",
        ):
            raise ValueError("Incomplete or wrong claims year")
        code = row["藥品代碼"].strip()
        if not re.fullmatch("[0-9A-Z]{10}", code) or code in amounts:
            raise ValueError("Duplicate or invalid NHI code")
        raw = row[QTY]
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", raw):
            raise ValueError("Invalid amount")
        amounts[code] = Decimal(raw)
    if not amounts:
        raise ValueError("Empty claims")
    return amounts


def rank(items, amounts, aliases, year, frame_date, *, members=None):
    frame = defaultdict(set)
    lookup = defaultdict(set)
    for item in items:
        a = item["ATC代碼"].strip()
        k = item["單複方"].strip()
        start, end = int(item["有效起日"]), int(item["有效迄日"])
        if start <= frame_date <= end and k == "單方" and ATC.fullmatch(a):
            frame[a[:4]].add(a)
        code = item["藥品代號"].strip()
        if (
            code in amounts
            and start <= int(year + "1231")
            and end >= int(year + "0101")
        ):
            raw = item["成分"].strip().upper()
            lookup[code].add((a, k, raw))
    if not frame:
        raise ValueError("Empty ATC frame")
    counts = Counter()
    totals = Counter()
    by_name = defaultdict(Counter)
    refs = defaultdict(list)
    for code, amount in sorted(amounts.items()):
        matches = lookup[code]
        if len(matches) != 1:
            reason = "ambiguous" if matches else "unmapped"
        else:
            a, k, raw = next(iter(matches))
            g = a[:4]
            term = STRENGTH.split(raw, maxsplit=1)[0].strip()
            name = aliases.get((a, term), term)
            if k != "單方":
                reason = "not_single"
            elif g not in frame or a not in frame[g]:
                reason = "outside_frame"
            elif (
                not name
                or "/" in name
                or ("+" in name and name != "SENNOSIDE A+B(CALCIUM)")
            ):
                reason = "identity_review"
            elif not amount:
                reason = "zero"
            else:
                reason = "ranked_pool"
                by_name[g][name] += amount
                refs[g, name].append((code, a, raw, str(amount)))
        counts[reason] += 1
        totals[reason] += amount
    groups = {}
    for g, atcs in sorted(frame.items()):
        ordered = sorted(by_name[g].items(), key=lambda p: (-p[1], p[0]))
        chosen = []
        for name, n in ordered[:3]:
            rows = refs[g, name]
            if members is not None:
                members[f"{g}-{len(chosen) + 1}"] = rows
            exemplar = max(rows, key=lambda x: Decimal(x[-1]))
            chosen.append(
                {
                    "name": name,
                    "quantity": str(n),
                    "atc": sorted({r[1] for r in rows}),
                    "products": len(rows),
                    "example_code": exemplar[0],
                    "example_ingredient": exemplar[2],
                    "members_sha256": hashlib.sha256(
                        json.dumps(
                            rows, ensure_ascii=False, separators=(",", ":")
                        ).encode()
                    ).hexdigest(),
                }
            )
        groups[g] = {
            "atc_count": len(atcs),
            "candidate_count": len(ordered),
            "top": chosen,
            "tie_at_cutoff": len(ordered) > 3 and ordered[2][1] == ordered[3][1],
        }
    return {
        "products": dict(sorted(counts.items())),
        "quantity_by_status": {k: str(totals[k]) for k in sorted(totals)},
        "groups": groups,
    }


def build(master, claims, year="114", frame_date=1151214, *, members=None):
    with claims.open(encoding="utf-8-sig", newline="") as f:
        amounts = read_amounts(csv.DictReader(f), year)
    with master.open(encoding="utf-8-sig", newline="") as f:
        report = rank(
            csv.DictReader(f),
            amounts,
            read_names(NAMES),
            year,
            frame_date,
            members=members,
        )
    return dict(
        year=year,
        frame_date=frame_date,
        metric=QTY,
        source_hashes={
            "23715": sha(master),
            "22131": sha(claims),
            "mapping": sha(NAMES),
        },
        total=str(sum(amounts.values())),
        **report,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("master", type=Path)
    p.add_argument("claims", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--year", default="114")
    p.add_argument("--frame-date", type=int, default=1151214)
    args = p.parse_args()
    obj = build(args.master, args.claims, args.year, args.frame_date)
    with args.output.open("x", encoding="utf8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
