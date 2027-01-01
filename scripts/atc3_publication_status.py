"""Flag PubMed status metadata before reading. Never clear an earlier warning."""

import argparse
import hashlib
import json
import re
import runpy
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
TYPES = {
    "retracted publication": "retracted",
    "retraction of publication": "notice",
    "retraction notice": "notice",
    "expression of concern": "concern",
    "published erratum": "correction",
}
PREFIX = re.compile(
    r"^\s*\[?(?:retracted|withdrawn|retraction(?: note)?|expression of concern|erratum|corrigendum|correction)\s*(?:\]|:| to\b| for\b| of\b)",
    re.I,
)


def flags(item):
    tags = {
        TYPES[v.strip().casefold()]
        for v in (item.get("publication_types") or [])
        if v.strip().casefold() in TYPES
    }
    if not tags and PREFIX.search(item.get("title") or ""):
        tags.add("check_title")
    return sorted(tags)


def scan(cache, receipts, *, research=None):
    records = {}
    seen = {}
    for path in receipts:
        for receipt in M["read"](path).values():
            key = receipt["id"]
            if key in seen:
                if receipt != {**seen[key], "name": receipt["name"]}:
                    raise ValueError("Changed receipt ID")
                continue
            seen[key] = receipt
            for item in M["verified_articles"](receipt, cache):
                observations = records.setdefault(item["pmid"], {})
                if key in observations:
                    raise ValueError("Repeated publication within a receipt")
                observations[key] = {
                    "flags": flags(item),
                    "doi": item.get("doi"),
                    "title_sha256": hashlib.sha256(
                        (item.get("title") or "").encode()
                    ).hexdigest(),
                    "receipt_sha256": receipt["sha256"],
                    "observed": receipt["observed"],
                }
    pending = {
        pid: rows
        for pid, rows in records.items()
        if any(row["flags"] for row in rows.values())
    }
    report = {
        "scope": "publication_status_review_only",
        "credit": False,
        "clinical_transfer": False,
        "receipt_files": [M["sha"](path) for path in receipts],
        "counts": {
            "searches": len(seen),
            "pmids": len(records),
            "flagged": len(pending),
        },
        "pending": pending,
    }

    if research is not None:
        report["graph"] = {
            "total": len(research),
            "seen": len(research.keys() & records.keys()),
            "missing": sorted(research.keys() - records.keys()),
            "flagged": sorted(research.keys() & pending.keys()),
        }
    return report


def history(cache, prior, extra):
    from pharmacy_mcp.infrastructure.providers.ddi import load_graph

    queue = M["read"](prior)
    if queue["scope"] != "reading_leads_only":
        raise ValueError("Expected a frozen reading queue")
    files = []
    for filename, digest in queue["receipts"].items():
        path = prior.parent / filename
        if filename != path.name or M["sha"](path) != digest:
            raise ValueError("Changed sweep receipt")
        files.append(path)
    graph = load_graph(queue["through"])
    if graph.snapshot != queue["snapshot"]:
        raise ValueError("Changed graph")
    report = scan(cache, files + extra, research=graph.reports["research"])
    report.update(through=queue["through"], sweep_sha256=M["sha"](prior))
    return report


def missing_plan(report, tag):
    if not re.fullmatch(r"s[0-9]+", tag):
        raise ValueError("Invalid tag")
    graph = report["graph"]
    ids = graph["missing"]
    if (
        len(set(ids)) != len(ids)
        or graph["total"] != graph["seen"] + len(ids)
        or not all(re.fullmatch(r"[1-9][0-9]{0,11}", pid) for pid in ids)
    ):
        raise ValueError("Invalid graph gap list")
    return [
        {
            "id": f"{tag}-index-{i // 20 + 1}",
            "q": " OR ".join(p + "[pmid]" for p in ids[i : i + 20]),
            "limit": len(ids[i : i + 20]),
        }
        for i in range(0, len(ids), 20)
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("receipts", nargs="+", type=Path)
    parser.add_argument("--sweep", type=Path)
    parser.add_argument("--plan-missing", metavar="TAG")
    args = parser.parse_args()
    report = (
        history(args.cache, args.sweep, args.receipts)
        if args.sweep
        else scan(args.cache, args.receipts)
    )
    if args.plan_missing:
        if not args.sweep:
            parser.error("--plan-missing requires --sweep")
        report = missing_plan(report, args.plan_missing)
    print(json.dumps(report, indent=2, ensure_ascii=False))
