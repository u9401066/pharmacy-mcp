"""Join registry references to archived PubMed searches before requesting missing records."""

import argparse
import json
import re
import runpy
from pathlib import Path

T = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
read, sha = T["read"], T["sha"]


def partition(pages, articles, conflicts, tag, size):
    if not re.fullmatch("[a-z0-9]{1,24}", tag) or not 1 <= size <= 100:
        raise ValueError("Invalid batch tag or page size")
    priority = {}
    for page in pages.values():
        for refs in page["links"].values():
            for pid, kinds in refs.items():
                if (
                    not re.fullmatch("[1-9][0-9]{0,11}", pid)
                    or not kinds
                    or set(kinds) - {"RESULT", "DERIVED"}
                ):
                    raise ValueError("Unexpected registry reference")
                priority[pid] = min(
                    priority.get(pid, (4, True)),
                    (page["needed"], "RESULT" not in kinds),
                )
    queues = {"conflict": [], "abstract": [], "metadata_only": [], "missing": []}
    for pid in sorted(priority, key=lambda x: (*priority[x], -int(x))):
        if pid in conflicts:
            key = "conflict"
        elif pid not in articles:
            key = "missing"
        elif (articles[pid].get("abstract") or "").strip():
            key = "abstract"
        else:
            key = "metadata_only"
        queues[key].append(pid)
    plan = []
    for i in range(0, len(queues["missing"]), size):
        page = queues["missing"][i : i + size]
        name = f"{tag}-registry-{i // size + 1}"
        plan.append(
            {
                "id": name,
                "name": name,
                "engine": "sdk",
                "q": " OR ".join(f"{pid}[pmid]" for pid in page),
                "limit": len(page),
            }
        )
    return queues, plan


def build(scan, sweep, cache, tag, size):
    manifest = read(scan)
    archive = read(sweep)
    if (
        manifest["scope"] != "intervention_search_only"
        or manifest["credit"] is not False
        or manifest["clinical_transfer"] is not False
        or archive["scope"] != "reading_leads_only"
    ):
        raise ValueError("Expected a non-credit search")
    paths = []
    for name, digest in archive["receipts"].items():
        path = sweep.parent / name
        if path.name != name or sha(path) != digest:
            raise ValueError("Changed search receipt")
        paths.append(path)
    articles, _, conflicts, counts = T["pooled_articles"](paths, cache)
    if conflicts != archive["conflicts"] or any(
        archive["counts"][k] != v for k, v in counts.items()
    ):
        raise ValueError("Changed archive")
    queues, plan = partition(manifest["pages"], articles, conflicts, tag, size)
    if sum(map(len, queues.values())) != manifest["delta"]["pmids"]:
        raise ValueError("Different PMID population")
    return {
        "scope": "intervention_queue_only",
        "credit": False,
        "clinical_transfer": False,
        "scan_sha256": sha(scan),
        "sweep_sha256": sha(sweep),
        "through": archive["through"],
        "tag": tag,
        "size": size,
        "counts": {k: len(v) for k, v in queues.items()},
        "queues": queues,
        "plan": plan,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("scan", type=Path)
    cli.add_argument("sweep", type=Path)
    cli.add_argument("cache", type=Path)
    cli.add_argument("tag")
    cli.add_argument("--size", type=int, default=75)
    cli.add_argument("--plan-only", action="store_true")
    args = cli.parse_args()
    result = build(args.scan, args.sweep, args.cache, args.tag, args.size)
    print(json.dumps(result["plan"] if args.plan_only else result, indent=2))
