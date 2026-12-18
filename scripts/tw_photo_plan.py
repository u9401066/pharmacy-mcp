"""Reproduce the r12 image backlog and paired Taiwanese tablet cases without downloads."""

import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal, InvalidOperation
from pathlib import Path

from pharmacy_mcp.domain.models.appearance import (
    INVARIANT_FIELDS,
    aligned,
    link_list,
    listed_appearance,
    visual_key,
)
from pharmacy_mcp.infrastructure.storage.appearance import ROWS
from pharmacy_mcp.infrastructure.storage.photo_archive import Batch
from pharmacy_mcp.infrastructure.storage.tw_graph import connect, metadata

AUDITS = Path(__file__).resolve().parents[1] / "docs/architecture/audits"
PREVIOUS = AUDITS / "tw-visual-20261218"


def title_strength(name):
    """Only a single literal mg expression. Do not infer strengths from salt conversions."""
    text = "".join(unicodedata.normalize("NFKC", name).lower().split())
    hits = re.findall(r"[0-9]+(?:\.[0-9]+)?(?:毫克|mg)", text)
    if len(hits) != 1 or any(c in text for c in "/+%"):
        return None
    return text.replace(hits[0], ""), Decimal(hits[0][:-2])


def candidates(db, permit):
    labels = defaultdict(list)
    formulas = []
    for source, row, body in db.execute(
        "SELECT source,row_no,body FROM edges WHERE permit=? AND source IN (37,43) ORDER BY source,row_no",
        (permit,),
    ):
        fields = json.loads(body)
        if source == 37:
            labels[
                tuple(fields.get(k, "") for k in ("中文品名", "劑型", "申請商名稱"))
            ].append(row)
        else:
            formulas.append((row, fields))
    if len(labels) != 1:
        return None
    (label, form, holder), rows = labels.popitem()
    if not label or "錠" not in form:
        return None
    return {"name": label, "form": form, "holder": holder, "tfda37": rows}, formulas


def strength_key(label, formulas):
    if len(formulas) != 1 or not label["holder"]:
        return None
    row, fields = formulas[0]
    code = fields.get("成分代碼")
    if not code or fields.get("含量單位") != "MG":
        return None
    stated = title_strength(label["name"])
    try:
        amount = Decimal(fields.get("含量", ""))
    except (InvalidOperation, TypeError):
        return None
    if not stated or not amount.is_finite() or amount <= 0 or stated[1] != amount:
        return None
    label.update(tfda43=row, ingredient_code=code, listed_mg=str(amount))
    return (code, label["holder"], label["form"], stated[0]), amount


def plan(graph):
    with closing(connect(graph)) as db:
        info = metadata(db)
        previous = [
            Batch.model_validate_json(p.read_bytes())
            for p in (AUDITS / "tw-appearance-20261218.json", PREVIOUS / "batch.json")
        ]
        if any(b.snapshot != info["snapshot"] for b in previous):
            raise ValueError("Require the original graph for this frozen selection.")
        old = {(r.row, r.locator) for b in previous for r in b.records}
        quarantine = {
            r["row"]
            for r in json.loads((PREVIOUS / "status.json").read_bytes())["excluded"]
        }
        baseline = set()
        recovered = defaultdict(list)
        multi = []
        by_strength = defaultdict(dict)
        future = []
        unresolved = []
        eligible = set()
        counts = Counter()
        groups = Counter()
        for n, p, b in db.execute(ROWS):
            counts["listed"] += 1
            raw = json.loads(b)
            before = aligned(raw)
            a = listed_appearance(raw)
            if a is None:
                changes = {
                    k: raw[k]
                    for k in INVARIANT_FIELDS
                    if len(set(raw[k].split(";;;"))) > 1
                }
                unresolved.append(
                    {
                        "row": n,
                        "fields": changes,
                        "next": "verify_variant_mapping_in_source",
                    }
                )
                continue
            urls = link_list(a)
            groups[visual_key(a)] += 1
            marked = bool(a["標註一"] or a["標註二"])
            counts["marked"] += marked
            counts["rows_with_links"] += bool(urls)
            counts["multiple_links"] += len(urls) > 1
            counts["listed_colors"] += ";;;" in a["顏色"]
            if before is not None:
                baseline.update((n, u) for u in urls)
            else:
                fields = "|".join(sorted(k for k, v in raw.items() if ";" in v))
                recovered[fields].append(n)
            entries = []
            for i, url in enumerate(urls):
                eligible.add((n, url))
                if (n, url) in old:
                    continue
                item = {"row": n, "permit": p, "part": i, "locator": url}
                future.append(item)
                entries.append(item)
            if not entries or not marked:
                continue
            details = candidates(db, p)
            if not details:
                continue
            label, formulas = details
            if before is None:
                if len(entries) == 2 and all(
                    ";" not in v for k, v in raw.items() if k != "外觀圖檔連結"
                ):
                    multi.append(
                        {
                            "kind": "same_permit",
                            "members": [dict(x, **label) for x in entries],
                        }
                    )
            elif key := strength_key(label, formulas):
                family, mg = key
                by_strength[family].setdefault(mg, dict(entries[0], **label))
    if not old <= baseline:
        raise ValueError("Unexpected previous reference.")
    pairs = []
    held = []
    for variants in by_strength.values():
        if len(variants) < 2:
            continue
        items = [variants[t] for t in sorted(variants)[:2]]
        if any(x["row"] in quarantine for x in items):
            held.append([x["row"] for x in items])
            continue
        pairs.append({"kind": "different_mg", "members": items})
    cases = pairs + multi
    priority = [
        {k: x[k] for k in ("row", "permit", "part", "locator")}
        for g in cases
        for x in g["members"]
    ]
    selected = {(x["row"], x["locator"]) for x in priority}
    queue = priority + [
        x
        for x in future
        if (x["row"], x["locator"]) not in selected and x["row"] not in quarantine
    ]
    if len({x["locator"] for x in queue}) != len(queue):
        raise ValueError("Duplicate URL in queue.")
    report = {
        "snapshot": info["snapshot"],
        "indexed_at": info["indexed_at"],
        "sources": [r for r in info["sources"] if r["id"] in (37, 42, 43)],
        "counts": {
            **counts,
            "base_links": len(baseline),
            "base_indexed": len(old),
            "base_missing": len(baseline - old),
            "eligible_rows": sum(groups.values()),
            "eligible_links": len(eligible),
            "appearance_groups": len(groups),
            "collisions": sum(n > 1 for n in groups.values()),
            "queued": len(queue),
            "dose_pairs": len(pairs),
            "same_permit_pairs": len(multi),
        },
        "recovered_by_field": dict(recovered),
        "unresolved": unresolved,
        "quarantined_rows": sorted(quarantine),
        "held_pairs": held,
    }
    return report, cases, queue


def save(graph, output):
    report, cases, queue = plan(graph)
    output.mkdir()
    for file, rows in (("cases", cases), ("queue", queue)):
        data = "".join(
            json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
            for row in rows
        ).encode()
        report[file + "_sha256"] = hashlib.sha256(data).hexdigest()
        (output / (file + ".jsonl")).write_bytes(data)
    (output / "plan.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(report["counts"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graph", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.graph, args.output)
