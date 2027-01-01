"""Reopen capped PubMed queries that fit one larger SDK page. No clinical credit."""

import argparse
import json
import re
import runpy
from pathlib import Path

Y = runpy.run_path(str(Path(__file__).with_name("atc3_year_pages.py")))
P = Y["P"]
read, sha = P["read"], P["sha"]


def archive(source):
    sweep = read(source)
    if sweep["scope"] != "reading_leads_only":
        raise ValueError("Expected a frozen reading sweep")
    pages = {}
    for name, digest in sweep["receipts"].items():
        path = source.parent / name
        if path.name != name or sha(path) != digest:
            raise ValueError("Changed receipt file")
        for row in read(path).values():
            key = row["id"]
            # The same archived query may be filed under a substance or its search id.
            row = {**row, "name": key}
            if key in pages and pages[key] != row:
                raise ValueError(f"Conflicting search id {key}")
            pages[key] = row
    return pages


def plan(pages, parents, tag):
    tasks = []
    queries = set()
    if not parents or not re.fullmatch(r"[a-zA-Z0-9_-]+", tag):
        raise ValueError("Expected parents and a new batch id")
    for key in parents:
        code = f"{tag}-{key}"
        row = pages[key]
        if (
            not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", code)
            or code in pages
            or row["engine"] != "sdk"
            or not 0 < row["limit"] < row["total"] <= 100
            or len(row["pmids"]) != row["limit"]
            or row["q"] in queries
        ):
            raise ValueError(f"Not a distinct extendible page {key}")
        tasks.append(
            {"name": code, "id": code, "engine": "sdk", "q": row["q"], "limit": 100}
        )
        queries.add(row["q"])
    return tasks


def reconcile(pages, parents, tag, cache):
    tasks = plan(pages, parents, tag)
    known = {pid for row in pages.values() for pid in row["pmids"]}
    additions = set()
    receipts, details, held = {}, {}, {}
    for key, task in zip(parents, tasks, strict=True):
        old = pages[key]
        code = task["id"]
        if P["capture"](P["plan"]({key: old}), cache) != {old["name"]: old}:
            raise ValueError(f"Changed original page {key}")
        path = cache / "hits" / f"{code}.json"
        fresh = read(path)
        if (fresh["q"], fresh["limit"]) != (task["q"], task["limit"]):
            raise ValueError(f"Wrong replacement query {key}")
        try:
            extended = P["capture"]([task], cache)
            rows = {k: read(cache / "hits" / f"{k}.json")["items"] for k in (key, code)}
            change = Y["merge"](old, extended, rows)
        except ValueError as exc:
            held[key] = {
                "reason": str(exc),
                "sha256": sha(path),
                "returned": len(fresh["items"]),
                "total": fresh["total"],
                "warnings": fresh["warnings"],
                "next_step": "核實版本、缺筆與警告。超過一頁須分年重查，不採用本頁。",
            }
            continue
        receipts.update(extended)
        details[key] = {"id": code, "additional_pmids": change["additional_pmids"]}
        additions.update(change["additional_pmids"])
    return {
        "scope": "extended_pages_only",
        "credit": False,
        "clinical_transfer": False,
        "tag": tag,
        "parents": parents,
        "reconciled": details,
        "held": held,
        "receipts": receipts,
        "unique_additional_pmids": len(additions),
        "new_to_archive": sorted(additions - known),
    }


def report(source, parents, tag, cache):
    return {
        "sweep_sha256": sha(source),
        **reconcile(archive(source), parents, tag, cache),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sweep", type=Path)
    parser.add_argument("tag")
    parser.add_argument("parents", nargs="+")
    parser.add_argument("--cache", type=Path)
    parser.add_argument(
        "--receipts",
        action="store_true",
        help="Emit only reconciled pages for preflight",
    )
    args = parser.parse_args()
    if args.cache:
        result = report(args.sweep, args.parents, args.tag, args.cache)
        if args.receipts:
            result = result["receipts"]
    elif args.receipts:
        parser.error("--receipts requires --cache")
    else:
        result = plan(archive(args.sweep), args.parents, args.tag)
    print(json.dumps(result, ensure_ascii=False, indent=2))
