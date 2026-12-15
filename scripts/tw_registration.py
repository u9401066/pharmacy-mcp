"""Rebuild registry-only observations for unresolved permits missing a TFDA 39 row."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from pharmacy_mcp.domain.models.tw_formulation import rows_digest
from pharmacy_mcp.infrastructure.storage.tw_graph import SOURCES, _csv_file


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(folder, n, expected):
    path = folder / f"tfda-{n}.csv"
    if sha(path) != expected:
        raise ValueError("Changed TFDA export")
    with _csv_file(path) as f:
        for i, row in enumerate(csv.DictReader(f, strict=True), 1):
            yield row["許可證字號"].strip(), i, row


def customs_key(value):
    match = re.fullmatch(r"DHY0([0-9]{8})[0-9]{2}", value)
    return match[1] if match else None


def trace(p, records, index):
    """Follow unique candidate keys only. Do not infer succession or chronology."""
    seen = {p}
    chain = []
    while True:
        key = records[p][1]["舊證字號"]
        if not key or key == "00000000":
            return chain, "placeholder" if key else "blank"
        if not re.fullmatch(r"[0-9]{8}", key):
            return chain, "invalid_key"
        choices = index.get(key, [])
        if len(choices) != 1:
            return chain, "ambiguous_key" if choices else "unmatched_key"
        candidate = choices[0]
        if candidate in seen:
            return chain, "self_reference" if candidate == p else "cycle"
        if candidate not in records:
            return chain, "multiple_rows"
        chain.append(candidate)
        seen.add(candidate)
        p = candidate


def comparison(new, old):
    def counts(rows):
        return Counter(r["成分代碼"] for _, r in rows)

    if not old or not new or any(not r["成分代碼"] for _, r in old + new):
        return {"status": "incomplete_codes"}
    a, b = counts(new), counts(old)
    return {
        "status": "same_codes" if a == b else "different_codes",
        "only_in_referencing_row": sorted((a - b).elements()),
        "only_in_candidate": sorted((b - a).elements()),
    }


def build(folder, dates, fixed):
    meta = json.loads(dates.read_bytes())
    keys = {s["id"]: s["csv_sha256"] for s in meta["exports"]}
    gaps = {g["permit"] for g in json.loads(fixed.read_bytes())["gaps"]}
    linked = {p for p, _, _ in read(folder, 39, keys[39])}
    cohort = sorted(gaps - linked)
    if not cohort:
        raise ValueError("No permits missing links")
    registry = defaultdict(list)
    index = defaultdict(set)
    for p, i, row in read(folder, 36, keys[36]):
        registry[p].append((i, row))
        if key := customs_key(row["通關簽審文件編號"]):
            index[key].add(p)
    unique = {p: v[0] for p, v in registry.items() if len(v) == 1}
    lookup = {k: sorted(v) for k, v in index.items()}
    traces = {p: trace(p, unique, lookup) for p in cohort}
    wanted = set(cohort).union(*(t[0] for t in traces.values()))
    ingredients = defaultdict(list)
    listed = defaultdict(list)
    for n, table in [(37, listed), (43, ingredients)]:
        for p, i, row in read(folder, n, keys[n]):
            if p in wanted:
                table[p].append((i, row))
    permits = {}
    for p in cohort:
        i, a = unique[p]
        ((j, b),) = listed[p]
        rows = ingredients[p]
        names = [v["成分名稱"] for _, v in rows]
        brief = a["主成分略述"].split(";;")
        current = b["主成分略述"].split(";;")
        if (
            not rows
            or not all(names)
            or not Counter(names) == Counter(brief) == Counter(current)
        ):
            raise ValueError(f"Different ingredient lists for {p}")
        if any(
            a[k] != b[k]
            for k in [
                "通關簽審文件編號",
                "舊證字號",
                "有效日期",
                "中文品名",
                "劑型",
                "發證日期",
                "申請商名稱",
                "製造商名稱",
            ]
        ):
            raise ValueError("Registration changed")
        edges = []
        for n, k, r in [
            (36, i, a),
            (37, j, b),
            *((43, line, data) for line, data in rows),
        ]:
            edges.append(
                {
                    "source": n,
                    "row": k,
                    "attributes": {
                        col: r[col].strip()
                        for col in SOURCES[n][2].split()
                        if col != "適應症"
                    },
                }
            )
        history = []
        last = p
        chain, stop = traces[p]
        for prior in chain:
            line, entry = unique[prior]
            history.append(
                {
                    "referenced_by": last,
                    "candidate": prior,
                    "tfda36_row": line,
                    "customs_document": entry["通關簽審文件編號"],
                    "old_key": entry["舊證字號"],
                    "title": entry["中文品名"],
                    "form": entry["劑型"],
                    "issued": entry["發證日期"],
                    "cancelled": entry["註銷日期"],
                    "reasons": entry["註銷理由"].split(";;")
                    if entry["註銷理由"]
                    else [],
                    "tfda39_present": prior in linked,
                    "tfda43_rows": [k for k, _ in ingredients[prior]],
                    "code_comparison": comparison(
                        ingredients[last], ingredients[prior]
                    ),
                }
            )
            last = prior
        permits[p] = {
            "binding": rows_digest(edges),
            "tfda36_row": i,
            "tfda37_row": j,
            "old_key": a["舊證字號"],
            "customs_document": a["通關簽審文件編號"],
            "registered_until": a["有效日期"],
            "issued": a["發證日期"],
            "same_name_order_36_37": brief == current,
            "ingredients": [
                {"tfda43_row": line, "name": r["成分名稱"], "code": r["成分代碼"]}
                for line, r in rows
            ],
            "candidate_history": history,
            "trace_stop": stop,
        }
    return {
        "schema": "tw-registration/1",
        "snapshot": meta["snapshot"],
        "cohort_file_sha256": sha(fixed),
        "dates_sha256": sha(dates),
        "permits": permits,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("folder", "dates", "fixed", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    result = build(args.folder, args.dates, args.fixed)
    with args.output.open("x", encoding="utf8") as f:
        print(json.dumps(result, ensure_ascii=False, indent=2), file=f)
