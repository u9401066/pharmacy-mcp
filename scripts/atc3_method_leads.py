"""Join cached Europe PMC methods hits to PubMed receipts for review only."""

import argparse
import json
import re
import runpy
from collections import defaultdict
from pathlib import Path

T = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
read, sha = T["read"], T["sha"]


def candidates(raw):
    result = raw["r"]
    hits = result["results"]
    if (
        raw["oa"] is not True
        or "METHODS:" not in raw["q"]
        or not 0 < raw["limit"] <= 1000
        or not 0 <= result["hit_count"] == len(hits) <= raw["limit"]
    ):
        raise ValueError("Expected a complete open-access methods search")
    ids = {}
    for hit in hits:
        pid, pmc = hit["pmid"], hit["pmc_id"]
        if (
            hit["_source"] != "europe_pmc"
            or not re.fullmatch(r"[1-9]\d*", pid or "")
            or not re.fullmatch(r"PMC[1-9]\d*", pmc or "")
            or pid in ids
            or pmc in ids.values()
        ):
            raise ValueError("Missing or ambiguous article identifier")
        ids[pid] = pmc
    return ids


def join(cache, sweep, files):
    queries = {}
    target = set()
    for file in files:
        raw = read(file)
        ids = candidates(raw)
        if file.name in queries:
            raise ValueError("Repeated file")
        queries[file.name] = {
            "sha256": sha(file),
            "query": raw["q"],
            "open_access": True,
            "limit": raw["limit"],
            "pmids": ids,
        }
        target.update(ids)
    sources = defaultdict(dict)
    for name, digest in read(sweep)["receipts"].items():
        path = sweep.parent / name
        if path.name != name or sha(path) != digest:
            raise ValueError("Changed receipt")
        for row in read(path).values():
            if target.isdisjoint(row["pmids"]):
                continue
            for item in T["verified_articles"](row, cache):
                pid = item["pmid"]
                if pid in target:
                    sources[pid][row["id"]] = item.get("pmc_id")
    owners = defaultdict(set)
    for query in queries.values():
        for pid, pmc in query["pmids"].items():
            owners[pmc].add(pid)
    for pid, pages in sources.items():
        for pmc in pages.values():
            if pmc:
                owners[pmc].add(pid)
    rows = {}
    for pid in sorted(target):
        ids = {q["pmids"][pid] for q in queries.values() if pid in q["pmids"]}
        pages = sources[pid]
        known = ids | {v for v in pages.values() if v}
        action = (
            "hold_identity"
            if len(known) != 1 or any(len(owners[v]) != 1 for v in known)
            else "collect_pubmed"
            if not pages
            else "verify_pmcid"
            if not any(pages.values())
            else "run_preflight"
        )
        rows[pid] = {"action": action, "receipts": pages}
    return {
        "scope": "methods_search_only",
        "credit": False,
        "clinical_transfer": False,
        "through": read(sweep)["through"],
        "sweep_sha256": sha(sweep),
        "queries": queries,
        "records": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("sweep", type=Path)
    parser.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args()
    print(
        json.dumps(
            join(args.cache, args.sweep, args.files), ensure_ascii=False, indent=2
        )
    )
