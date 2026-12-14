"""Reconcile notice names against the original CSV and the preceding local graph."""

import argparse
import csv
import json
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from pharmacy_mcp.domain.models.tw_graph import GraphFilters, normalize
from pharmacy_mcp.infrastructure.storage.tw_graph import (
    RECALL_SCHEMA,
    RECALL_SYSTEMS,
    SOURCES,
    connect,
    metadata,
    query_graph,
)


def notices(db):
    return {
        n: (p, json.loads(body))
        for n, p, body in db.execute(
            "SELECT row_no,permit,body FROM edges WHERE source=34"
        )
    }


def replay(before, after, source):
    raw = source.read_bytes()
    with closing(connect(before)) as old, closing(connect(after)) as new:
        left, right = metadata(old), metadata(new)
        (export,) = [s for s in right["sources"] if s["id"] == 34]
        if (
            left["sources"] != right["sources"]
            or left["facts"] != right["facts"]
            or sha256(raw).hexdigest() != export["sha256"]
            or "retained_from" in export
            or left.get("recall_names")
            or right.get("recall_names") != RECALL_SCHEMA
        ):
            raise ValueError("Expected same-source recall index upgrade")
        prior, current = notices(old), notices(new)
        permits = {row[0] for row in new.execute("SELECT id FROM permits")}
        lookup = set(
            new.execute(
                "SELECT system,value,permit FROM lookup WHERE system IN ('recall_product','recall_holder')"
            )
        )
    expected = set()
    titles, holders = defaultdict(set), defaultdict(set)
    linked = 0
    reader = csv.DictReader(
        raw.decode("utf-8-sig").splitlines(keepends=True), strict=True
    )
    count = 0
    for count, row in enumerate(reader, 1):
        p = row["許可證字號"].strip()
        attrs = {field: row[field].strip() for field in SOURCES[34][2].split()}
        previous = {k: v for k, v in attrs.items() if k != "產品"}
        if prior.get(count) != (p, previous) or current.get(count) != (p, attrs):
            raise ValueError(f"Notice drift at row {count}")
        if p:
            for system, field in RECALL_SYSTEMS.items():
                if value := normalize(attrs[field]):
                    expected.add((system, value, p))
        if p in permits:
            linked += 1
            if attrs["產品"]:
                titles[p].add(attrs["產品"])
            if attrs["許可證持有者"]:
                holders[p].add(attrs["許可證持有者"])
    if not count == len(prior) == len(current) == export["rows"] or lookup != expected:
        raise ValueError("Incomplete recall index")
    examples = []
    for term in ("諾得感冒維他命膠囊", "好安感冒維他命膠囊"):
        result = query_graph(after, term, GraphFilters(system="recall_product"), 10)
        (product,) = result["results"]
        (n,) = product["recall_match_rows"]
        p, attrs = current[n]
        if (
            p != product["permit"]
            or p != "衛署藥製字第027096號"
            or term not in attrs["產品"]
        ):
            raise ValueError("Check product/notice linkage")
        examples.append(
            {
                "permit": p,
                "row": n,
                **{
                    k: attrs[k]
                    for k in ("產品", "許可證持有者", "日期", "文號", "批號")
                },
            }
        )
    return {
        "jurisdiction": "TW",
        "effective_on": None,
        "review": "unreviewed",
        "scope": "notice_names_only",
        "source": export,
        "before": left["snapshot"],
        "after": right["snapshot"],
        "before_titles": sum(bool(a.get("產品")) for _, a in prior.values()),
        "after_titles": sum(bool(a["產品"]) for _, a in current.values()),
        "linked_rows": linked,
        "unlinked_rows": count - linked,
        "permits_with_title": len(titles),
        "different_titles": sum(len(v) > 1 for v in titles.values()),
        "different_holders": sum(len(v) > 1 for v in holders.values()),
        "examples": examples,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "after", "source", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    report = replay(args.before, args.after, args.source)
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write("\n")
