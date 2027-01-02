"""Recover short SDK responses by identity. Never promote a partially returned page."""

import argparse
import asyncio
import json
import re
import runpy
from pathlib import Path

CAPPED = runpy.run_path(str(Path(__file__).with_name("atc3_capped_index.py")))
P = runpy.run_path(str(Path(__file__).with_name("atc3_progress.py")))
read, sha = P["read"], P["sha"]


def partial_pages(plan, cache):
    selected = {}
    for job in plan:
        key = job["id"]
        if (
            not re.fullmatch("[a-zA-Z0-9_-]{1,75}", key)
            or key in selected
            or job["engine"] != "sdk"
        ):
            raise ValueError("Expected unique SDK query IDs")
        f = cache / "hits" / (key + ".json")
        raw = read(f)
        ids = [i["pmid"] for i in raw["items"]]
        if (
            raw["warnings"]
            or not 0 < len(ids) < raw["total"] <= job["limit"] <= 100
            or raw["limit"] != job["limit"]
            or raw["q"] != job["q"]
            or len(set(ids)) != len(ids)
        ):
            raise ValueError("Not a clean short page")
        selected[key] = {
            **job,
            "sha256": sha(f),
            "observed": raw["observed"],
            "total": raw["total"],
            "pmids": ids,
        }
    return selected


def recovery(parent, snapshot):
    missing = CAPPED["validate"](parent, snapshot)
    if not missing:
        raise ValueError("No missing ID")
    exclusion = " OR ".join(f"{pid}[pmid]" for pid in missing)
    if len(missing) > 1:
        exclusion = "(" + exclusion + ")"
    name = parent["id"] + "-rest"
    query = f"({parent['q']}) NOT {exclusion}"
    if len(query) > 2048:
        raise ValueError("Split the original query before retrying")
    return missing, {
        "id": name,
        "name": name,
        "engine": "sdk",
        "q": query,
        "limit": parent["limit"],
    }


def audit(parents, directory, cache, verify):
    ids = set()
    rows = {}
    plan = []
    for key, parent in parents.items():
        f = directory / (key + ".json")
        snapshot = read(f)
        missing, job = recovery(parent, snapshot)
        ids.update(missing)
        plan.append(job)
        rows[key] = {
            "parent": parent,
            "snapshot_sha256": sha(f),
            "observed": snapshot["observed"],
            "missing": missing,
            "replacement": job["id"],
        }
    detail = []
    ordered = sorted(ids, key=int)
    for offset in range(0, len(ordered), 100):
        part = ordered[offset : offset + 100]
        detail.append(" OR ".join(f"{pid}[pmid]" for pid in part))
    if verify:
        receipts = P["capture"](plan, cache)
        for row in rows.values():
            result = receipts[row["replacement"]]
            if result["total"] != len(row["parent"]["pmids"]) or set(
                result["pmids"]
            ) != set(row["parent"]["pmids"]):
                raise ValueError("Replacement changed membership")
            row["replacement_sha256"] = result["sha256"]
    return {
        "scope": "partial_response_excluded",
        "credit": False,
        "clinical_transfer": False,
        "verified_remainders": verify,
        "rows": rows,
        "unique_missing": ordered,
        "detail_queries": detail,
        "replacements": plan,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("directory", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fetch", action="store_true")
    mode.add_argument("--plan-only", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    parents = partial_pages(read(args.plan), args.cache)
    if args.fetch:
        asyncio.run(CAPPED["fetch_indices"](parents, args.directory))
    else:
        result = audit(parents, args.directory, args.cache, args.verify)
        print(
            json.dumps(
                result["replacements"] if args.plan_only else result,
                ensure_ascii=False,
                indent=2,
            )
        )
