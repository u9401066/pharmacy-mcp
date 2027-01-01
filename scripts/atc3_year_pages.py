"""Partition a capped query by publication date, retaining cross-year duplicates for review."""

import argparse
import hashlib
import json
import re
import runpy
from collections import defaultdict
from pathlib import Path

P = runpy.run_path(str(Path(__file__).with_name("atc3_progress.py")))
read, sha = P["read"], P["sha"]


def plan(parent, tag, years):
    """Boundaries are inclusive starts plus a final exclusive stop."""
    if (
        len(years) < 3
        or years != sorted(set(years))
        or not all(1000 <= n <= 9999 for n in years)
        or not re.fullmatch("[a-zA-Z0-9_-]{1,70}", tag)
        or parent["engine"] != "sdk"
        or parent["total"] <= parent["limit"]
        or len(parent["pmids"]) != parent["limit"]
    ):
        raise ValueError("Expected capped SDK receipt and ordered year boundaries")
    pages = []
    for i, (start, end) in enumerate(zip(years[:-1], years[1:], strict=True)):
        code = tag + str(i)
        query = f"({parent['q']}) AND ({start}:{end - 1}[dp])"
        if len(query) > 2048:
            raise ValueError("Query too long")
        pages.append(
            {"id": code, "name": code, "engine": "sdk", "q": query, "limit": 100}
        )
    return pages


def merge(parent, pages, rows):
    versions = {}
    locations = defaultdict(list)

    def record(key, item):
        pid = item["pmid"]
        digest = hashlib.sha256(
            json.dumps([item["title"], item["abstract"]], ensure_ascii=False).encode()
        ).hexdigest()
        if versions.setdefault(pid, digest) != digest:
            raise ValueError(f"Changed paper {pid}")
        if key != parent["id"]:
            locations[pid].append(key)

    for item in rows[parent["id"]]:
        record(parent["id"], item)
    for code, page in pages.items():
        if code == parent["id"] or len(page["pmids"]) != page["total"]:
            raise ValueError(f"Subdivide capped page {code}")
        for item in rows[code]:
            record(code, item)
    if (
        len(locations) != parent["total"]
        or not set(parent["pmids"]) <= locations.keys()
    ):
        raise ValueError("Unreconciled date windows")
    return {
        "hits": sum(len(v) for v in locations.values()),
        "unique": len(locations),
        "additional_pmids": sorted(locations.keys() - set(parent["pmids"])),
        "overlap": {
            pid: {"pages": keys, "version_sha256": versions[pid]}
            for pid, keys in sorted(locations.items())
            if len(keys) > 1
        },
    }


def report(source, key, tag, years, cache):
    parent = read(source)["receipts"][key]
    tasks = plan(parent, tag, years)
    old = P["capture"](P["plan"]({key: parent}), cache)
    if old != {key: parent}:
        raise ValueError("Changed original page")
    pages = P["capture"](tasks, cache)
    rows = {
        code: read(cache / "hits" / (code + ".json"))["items"] for code in [key, *pages]
    }
    return {
        "scope": "date_window_reconciliation_only",
        "credit": False,
        "clinical_transfer": False,
        "source_sha256": sha(source),
        "parent": key,
        "boundaries": years,
        "receipts": pages,
        **merge(parent, pages, rows),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("key")
    parser.add_argument("tag")
    parser.add_argument("years", type=int, nargs="+")
    parser.add_argument(
        "--cache",
        type=Path,
        help="Reconcile existing captures instead of emitting a plan",
    )
    args = parser.parse_args()
    if args.cache:
        result = report(args.source, args.key, args.tag, args.years, args.cache)
    else:
        result = plan(read(args.source)["receipts"][args.key], args.tag, args.years)
    print(json.dumps(result, indent=2, ensure_ascii=False))
