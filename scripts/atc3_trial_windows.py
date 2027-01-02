"""Reconcile nested PubMed date windows within one preflight, before clinical review."""

import argparse
import json
import runpy
from collections import Counter
from pathlib import Path

Y = runpy.run_path(str(Path(__file__).with_name("atc3_year_pages.py")))
P, read, sha = Y["P"], Y["read"], Y["sha"]


def partitions(pages, splits):
    """Require a disjoint set of children and exact queries at every level."""
    if not splits or not splits.keys() <= pages.keys():
        raise ValueError("Unknown parent")
    branches, bounds = {}, {}
    for key, options in splits.items():
        years = options["years"]
        if not isinstance(years, list) or any(type(n) is not int for n in years):
            raise ValueError("Expected integer date boundaries")
        jobs = Y["plan"](pages[key], options["tag"], years)
        branches[key] = []
        for idx, job in enumerate(jobs):
            child = job["id"]
            if (
                child in bounds
                or child not in pages
                or pages[child] | job != pages[child]
            ):
                raise ValueError(f"Missing, reused or changed date window {child}")
            bounds[child] = years[idx : idx + 2]
            branches[key].append(child)
    for key, page in pages.items():
        if page["total"] > page["limit"] and key not in branches:
            raise ValueError(f"Subdivide capped page {key}")
        if key in branches and key in bounds:
            years = splits[key]["years"]
            if bounds[key] != [years[0], years[-1]]:
                raise ValueError(f"Incomplete nested range {key}")
    return branches, sorted(pages.keys() - bounds.keys())


def audit(receipts, config, preflight, cache):
    pages = read(receipts)
    gate = read(preflight)
    if any(
        r["engine"] != "sdk" or r["id"] != k or r["name"] != k for k, r in pages.items()
    ):
        raise ValueError("Expected named SDK pages")
    if (
        gate["scope"] != "preflight_only"
        or gate["credit"]
        or gate["clinical_transfer"]
        or gate["inputs"].get(receipts.name) != sha(receipts)
        or gate["current_sha256"] != {k: r["sha256"] for k, r in pages.items()}
        or P["capture"](P["plan"](pages), cache) != pages
    ):
        raise ValueError("Changed preflight or receipts")
    branches, roots = partitions(pages, read(config))
    rows = {k: read(cache / "hits" / (k + ".json"))["items"] for k in pages}
    reports = {}

    def expand(key):
        if key not in branches:
            return [key]
        leaves = [leaf for k in branches[key] for leaf in expand(k)]
        reports[key] = {
            "leaves": leaves,
            **Y["merge"](pages[key], {k: pages[k] for k in leaves}, rows),
        }
        return leaves

    leaves = [leaf for root in roots for leaf in expand(root)]
    ids = {p for k in leaves for p in pages[k]["pmids"]}
    if ids != gate["records"].keys():
        raise ValueError("Unreconciled preflight")
    original = {p for k in roots for p in pages[k]["pmids"]}
    novel = {pid for pid, r in gate["records"].items() if not r["previous"]}
    return {
        "scope": "trial_window_reconciliation_only",
        "credit": False,
        "clinical_transfer": False,
        "inputs": {path.name: sha(path) for path in (receipts, config, preflight)},
        "roots": roots,
        "branches": reports,
        "counts": {
            "pages": len(pages),
            "root_queries": len(roots),
            "leaf_pages": len(leaves),
            "unique": len(ids),
            "additional_after_split": len(ids - original),
            "new": len(novel),
            "new_after_split": len(novel - original),
        },
        "new_actions": dict(
            sorted(Counter(gate["records"][p]["action"] for p in novel).items())
        ),
        "holds": {p: r["holds"] for p, r in gate["records"].items() if r["holds"]},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("receipts", "config", "preflight", "cache"):
        parser.add_argument(arg, type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2, ensure_ascii=False))
