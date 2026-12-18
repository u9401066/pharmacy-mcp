"""Rebuild public TFDA appearance conflicts without image bytes or image features."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from pharmacy_mcp.domain.models.appearance import (
    aligned,
    public_url,
    single,
    visual_key,
)
from pharmacy_mcp.infrastructure.storage.appearance import ROWS, comparison
from pharmacy_mcp.infrastructure.storage.tw_graph import connect, metadata


def counts(groups):
    collisions = [v for v in groups.values() if len(v) > 1]
    return {
        "rows": sum(map(len, groups.values())),
        "marked": sum(len(v) for k, v in groups.items() if k[1]),
        "distinct": len(groups),
        "collision_groups": len(collisions),
        "collision_rows": sum(map(len, collisions)),
    }


def evidence(db, row, permit):
    record = {"row": row, "permit": permit, "tfda37": [], "tfda43": []}
    for src, n, b in db.execute(
        "SELECT source,row_no,body FROM edges WHERE permit=? AND source IN (37,43) ORDER BY source,row_no",
        (permit,),
    ):
        record[f"tfda{src}"].append(
            [n, json.loads(b).get("劑型" if src == 37 else "成分代碼")]
        )
    return record


def collect(db):
    info = metadata(db)
    sources = [s for s in info["sources"] if s["id"] in {37, 42, 43}]
    if sorted(s["id"] for s in sources) != [37, 42, 43] or any(
        "retained_from" in s for s in sources
    ):
        raise ValueError("Three complete local exports required.")
    before = defaultdict(list)
    after = defaultdict(list)
    excluded = defaultdict(list)
    recovered = []
    photos = {}
    for n, p, body in db.execute(ROWS):
        raw = json.loads(body)
        a = aligned(raw)
        if not a:
            fields = "|".join(sorted(k for k, v in raw.items() if ";" in v))
            excluded[fields].append(n)
            continue
        key = visual_key(a)
        if single(raw):
            before[key].append((n, p))
        else:
            recovered.append(n)
        after[key].append((n, p))
        if url := public_url(a):
            photos[n] = url
    groups = []
    selected = []
    for key, items in sorted(after.items()):
        if len(items) < 2:
            continue
        old = before.get(key, [])
        cohort = None
        if len(old) > 1 and key[1]:
            if key[0]:
                cohort = "two_marks"
            elif comparison(db, [p for _, p in old], ingredients=True)[
                "multiple_listed_forms"
            ]:
                cohort = "form_difference"
        group = {
            "key": key,
            "members": [evidence(db, n, p) for n, p in items],
            **comparison(db, [p for _, p in items], ingredients=True),
        }
        groups.append(group)
        if cohort:
            selected.append(
                {
                    "reason": cohort,
                    "members": [
                        {"row": n, "permit": p, "locator": photos.get(n)}
                        for n, p in old
                    ],
                }
            )
    payload = {
        "snapshot": info["snapshot"],
        "indexed_at": info["indexed_at"],
        "sources": sources,
        "before": counts(before),
        "after": counts(after),
        "recovered_rows": recovered,
        "unresolved_by_field": dict(excluded),
        "official_links": len(photos),
        "collisions_with_multiple_forms": sum(
            g["multiple_listed_forms"] for g in groups
        ),
        "collision_ingredient_codes": dict(
            Counter(g["ingredient_codes"] for g in groups)
        ),
        "photo_groups": selected,
    }
    return payload, groups


def write(graph: Path, output: Path):
    with closing(connect(graph)) as db:
        report, groups = collect(db)
    output.mkdir()
    data = "".join(
        json.dumps(g, ensure_ascii=False, separators=(",", ":")) + "\n" for g in groups
    ).encode()
    (output / "conflicts.jsonl").write_bytes(data)
    report["conflicts_sha256"] = hashlib.sha256(data).hexdigest()
    (output / "cohort.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        report["before"], report["after"], "photo groups", len(report["photo_groups"])
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graph", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    write(args.graph, args.output)
