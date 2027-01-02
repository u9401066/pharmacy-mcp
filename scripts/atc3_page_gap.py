"""Reconcile one missing SDK detail against a summary and independent date slices."""

import argparse
import json
import re
import runpy
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_progress.py")))
sha, read = M["sha"], M["read"]


def by_pmid(page):
    items = page["items"]
    index = {r["pmid"]: r for r in items}
    if (
        page["warnings"]
        or len(index) != len(items)
        or not all(re.fullmatch("[1-9][0-9]*", k) for k in index)
    ):
        raise ValueError("Invalid, repeated or warned result")
    return index


def reconcile(parent, early, late, summary, late_retry, whole_retry):
    original, left, right, metadata, recovered, whole = map(
        by_pmid, (parent, early, late, summary, late_retry, whole_retry)
    )
    if (
        summary["q"] != late["q"]
        or len(metadata) != summary["total"]
        or summary["total"] != late["total"]
        or len(original) + 1 != parent["total"]
        or len(right) + 1 != late["total"]
        or not right.keys() < metadata.keys()
    ):
        raise ValueError("Expected one missing detail")
    (missing,) = metadata.keys() - right.keys()
    suffix = f" NOT {missing}[pmid]"

    def bounds(page):
        match = re.fullmatch(
            re.escape("(" + parent["q"] + ") AND (") + r"([0-9]{4}):([0-9]{4})\[dp\]\)",
            page["q"],
        )
        if not match:
            raise ValueError("Different query")
        return tuple(map(int, match.groups()))

    start, end = bounds(early)
    low, high = bounds(late)
    if (
        not start <= end == low - 1 < low <= high
        or late_retry["q"] != "(" + late["q"] + ")" + suffix
        or whole_retry["q"] != "(" + parent["q"] + ")" + suffix
    ):
        raise ValueError("Unrelated date or exclusion")
    if (
        missing in original
        or left.keys() & right.keys()
        or original != left | right
        or right != recovered
        or whole != original
        or any(
            len(page["items"]) != page["total"]
            for page in (early, late_retry, whole_retry)
        )
    ):
        raise ValueError("Missing, overlapping or changed details")
    return {
        "distinct_details": len(original),
        "year_counts": [len(left), len(right)],
        "summary_only": metadata[missing],
        "credit": False,
        "next_step": "依 PMID 查原始出版類型與正文，書目不授予交互作用證據。",
    }


def audit(
    parent_intake,
    parent_id,
    split_intake,
    receipts,
    early_id,
    late_id,
    retry_id,
    whole_id,
    summary,
    cache,
):
    rows = read(receipts)

    def capture(record):
        key = record["id"]
        if not re.fullmatch("[a-zA-Z0-9_-]+", key):
            raise ValueError("Invalid receipt ID")
        path = cache / "hits" / (key + ".json")
        if sha(path) != record["sha256"]:
            raise ValueError("Changed capture")
        data = read(path)
        if any(data[k] != record[k] for k in ("q", "total", "limit", "observed")):
            raise ValueError("Wrong capture")
        return data

    first = read(parent_intake)["excluded"][parent_id]
    split = read(split_intake)
    last = split["excluded"][late_id]
    if not first["reason"] == last["reason"] == "incomplete_page" or any(
        rows[k]["sha256"] != split["ready"][k] for k in (early_id, retry_id, whole_id)
    ):
        raise ValueError("Unbound gap")
    result = reconcile(
        capture(first),
        capture(rows[early_id]),
        capture(last),
        read(summary),
        capture(rows[retry_id]),
        capture(rows[whole_id]),
    )
    return {
        **result,
        "inputs": {
            f.name: sha(f) for f in (parent_intake, split_intake, receipts, summary)
        },
        "searches": [parent_id, early_id, late_id, retry_id, whole_id],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in (
        "parent_intake",
        "parent_id",
        "split_intake",
        "receipts",
        "early_id",
        "late_id",
        "retry_id",
        "whole_id",
        "summary",
        "cache",
    ):
        parser.add_argument(key, type=str if key.endswith("_id") else Path)
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2, ensure_ascii=False))
