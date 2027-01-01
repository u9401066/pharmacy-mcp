"""Reopen capped PubMed queries using larger pages or verified date windows. No clinical credit."""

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


def windows(pages, boundaries, tag):
    """Build one queue while keeping each original query indivisible at review."""
    tasks = {}
    queries = set()
    if not isinstance(boundaries, dict) or not boundaries:
        raise ValueError("Expected a nonempty date plan")
    for key, years in boundaries.items():
        row = pages[key]
        if (
            not isinstance(years, list)
            or any(type(n) is not int for n in years)
            or row["q"] in queries
            or row["total"] <= 100
        ):
            raise ValueError(f"Invalid or repeated oversized query {key}")
        queries.add(row["q"])
        jobs = Y["plan"](row, f"{tag}-{key}-", years)
        if any(job["id"] in pages for job in jobs):
            raise ValueError("Date plan would reuse an archived page")
        tasks[key] = jobs
    return tasks


def window_report(source, boundaries, tag, cache):
    pages = archive(source)
    tasks = windows(pages, boundaries, tag)
    known = {pid for page in pages.values() for pid in page["pmids"]}
    additions = set()
    receipts, details, held = {}, {}, {}
    for key, jobs in tasks.items():
        original = pages[key]
        if P["capture"](P["plan"]({key: original}), cache) != {key: original}:
            raise ValueError(f"Changed original page {key}")
        paths = {job["id"]: cache / "hits" / (job["id"] + ".json") for job in jobs}
        missing = [name for name, path in paths.items() if not path.is_file()]
        attempts = {}
        for job in jobs:
            code = job["id"]
            if code in missing:
                continue
            hit = read(paths[code])
            if (hit["q"], hit["limit"]) != (job["q"], job["limit"]):
                raise ValueError(f"Wrong date window {code}")
            attempts[code] = {
                "returned": len(hit["items"]),
                "total": hit["total"],
                "warnings": hit["warnings"],
                "sha256": sha(paths[code]),
            }
        try:
            if missing:
                raise ValueError("Missing date windows")
            extended = P["capture"](jobs, cache)
            rows = {
                k: read(cache / "hits" / (k + ".json"))["items"]
                for k in [key, *extended]
            }
            change = Y["merge"](original, extended, rows)
        except ValueError as exc:
            held[key] = {
                "reason": str(exc),
                "missing": missing,
                "attempts": attempts,
                "next_step": "補取缺頁，拆分截頁並核對版本。原查詢完整重播後再納入。",
            }
            continue
        details[key] = {"pages": list(extended), **change}
        receipts.update(extended)
        additions.update(change["additional_pmids"])
    return {
        "scope": "date_window_batch_only",
        "credit": False,
        "clinical_transfer": False,
        "sweep_sha256": sha(source),
        "tag": tag,
        "boundaries": boundaries,
        "reconciled": details,
        "held": held,
        "receipts": receipts,
        "unique_additional_pmids": len(additions),
        "new_to_archive": sorted(additions - known),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sweep", type=Path)
    parser.add_argument("tag")
    parser.add_argument("parents", nargs="*")
    parser.add_argument(
        "--windows",
        type=Path,
        help="JSON mapping of oversized query IDs to publication year boundaries",
    )
    parser.add_argument("--cache", type=Path)
    parser.add_argument(
        "--receipts",
        action="store_true",
        help="Emit only reconciled pages for preflight",
    )
    args = parser.parse_args()
    if bool(args.windows) == bool(args.parents):
        parser.error("Specify parent IDs or --windows")
    if args.cache:
        result = (
            window_report(args.sweep, read(args.windows), args.tag, args.cache)
            if args.windows
            else report(args.sweep, args.parents, args.tag, args.cache)
        )
        if args.receipts:
            result = result["receipts"]
    elif args.receipts:
        parser.error("--receipts requires --cache")
    elif args.windows:
        groups = windows(archive(args.sweep), read(args.windows), args.tag)
        result = [job for jobs in groups.values() for job in jobs]
    else:
        result = plan(archive(args.sweep), args.parents, args.tag)
    print(json.dumps(result, ensure_ascii=False, indent=2))
