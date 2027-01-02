"""Reconcile capped SDK searches by PMID before retrieving any new abstracts."""

import argparse
import asyncio
import hashlib
import json
import os
import re
import runpy
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

SDK = "0.12.0"


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parents(receipts):
    selected = {}
    for row in read(receipts).values():
        if row["total"] <= len(row["pmids"]):
            continue
        key = row["id"]
        if (
            not re.fullmatch("[a-zA-Z0-9_-]{1,80}", key)
            or key in selected
            or row["engine"] != "sdk"
            or not 0 < row["limit"] == len(row["pmids"]) <= 100
            or row["total"] > 9999
            or len(set(row["pmids"])) != row["limit"]
        ):
            raise ValueError("Expected a capped SDK receipt of up to 9999 PMIDs")
        selected[key] = row
    if not selected:
        raise ValueError("No capped pages")
    return selected


async def fetch(receipts, directory):
    await fetch_indices(parents(receipts), directory)


async def fetch_indices(rows, directory):
    """Keep query diagnostics and IDs only. Do not persist history keys or credentials."""
    if version("pubmed-search-mcp") != SDK:
        raise ValueError("Check PubMed Search MCP version")
    from pubmed_search.api import PubMedSearchClient, PubMedSearchConfig

    cfg = PubMedSearchConfig(
        email=os.getenv("NCBI_EMAIL", PubMedSearchConfig().email),
        api_key=os.getenv("NCBI_API_KEY"),
    )
    directory.mkdir(exist_ok=True, parents=True)
    async with PubMedSearchClient(cfg) as client:
        for key, row in rows.items():
            path = directory / (key + ".json")
            if path.exists():
                if read(path)["parent"] != row["sha256"]:
                    raise ValueError("Use a new capture directory for a new version")
                continue
            result = await client.searcher.esearch_snapshot(
                row["q"], retmax=row["total"], use_history=False
            )
            value = {
                field: result[field]
                for field in (
                    "logical_query",
                    "physical_query",
                    "query_translation",
                    "count",
                    "pmids",
                    "provider_errors",
                    "provider_warnings",
                )
            }
            value.update(
                sdk=SDK,
                parent=row["sha256"],
                observed=datetime.now(UTC).isoformat(),
            )
            with path.open("x") as f:
                print(json.dumps(value, ensure_ascii=False, indent=2), file=f)
            print(key, value["count"], len(value["pmids"]), flush=True)
            await asyncio.sleep(0.7)


def validate(row, snapshot):
    ids = snapshot["pmids"]
    if (
        snapshot["parent"] != row["sha256"]
        or snapshot["sdk"] != SDK
        or datetime.fromisoformat(snapshot["observed"]).tzinfo is None
        or snapshot["physical_query"] != row["q"]
        or snapshot["logical_query"] != row["q"]
        or not snapshot["query_translation"]
    ):
        raise ValueError("Changed query or unbound capture")
    if any(snapshot["provider_errors"].values()) or any(
        snapshot["provider_warnings"].values()
    ):
        raise ValueError("Unresolved query diagnostics")
    if (
        snapshot["count"] != row["total"]
        or len(ids) != row["total"]
        or len(ids) != len(set(ids))
        or not all(re.fullmatch("[1-9][0-9]{0,11}", p) for p in ids)
        or not set(row["pmids"]) <= set(ids)
    ):
        raise ValueError("Changed population, repeated PMID or incomplete index")
    return sorted(set(ids) - set(row["pmids"]), key=int)


def plan(receipts, directory, sweep, tag):
    if not re.fullmatch("[a-z0-9]{1,24}", tag):
        raise ValueError("Expected a new batch tag")
    if read(sweep)["receipts"].get(receipts.name) != sha(receipts):
        raise ValueError("Unbound source file")
    ext = runpy.run_path(str(Path(__file__).with_name("atc3_page_extension.py")))
    pages = ext["archive"](sweep)
    known = {p for page in pages.values() for p in page["pmids"]}
    missing = set()
    results = {}
    held = {}
    for key, row in parents(receipts).items():
        path = directory / (key + ".json")
        if not path.exists():
            held[key] = {"reason": "Missing capture"}
            continue
        snap = read(path)
        try:
            rest = validate(row, snap)
        except ValueError as err:
            held[key] = {
                "reason": str(err),
                "sha256": sha(path),
                "count": snap["count"],
            }
            continue
        results[key] = {
            "sha256": sha(path),
            "observed": snap["observed"],
            "count": snap["count"],
            "translation_sha256": hashlib.sha256(
                snap["query_translation"].encode()
            ).hexdigest(),
            "additional": rest,
        }
        missing.update(rest)
    new = sorted(missing - known, key=int)
    jobs = []
    for i in range(0, len(new), 100):
        code = f"{tag}-index-{i // 100 + 1}"
        if code in pages:
            raise ValueError("Reused batch tag")
        part = new[i : i + 100]
        jobs.append(
            {
                "id": code,
                "name": code,
                "engine": "sdk",
                "q": " OR ".join(f"{p}[pmid]" for p in part),
                "limit": len(part),
            }
        )
    return {
        "scope": "capped_index_only",
        "credit": False,
        "clinical_transfer": False,
        "through": read(sweep)["through"],
        "source_sha256": sha(receipts),
        "sweep_sha256": sha(sweep),
        "tag": tag,
        "reconciled": results,
        "held": held,
        "unique_additional": len(missing),
        "already_archived": len(missing & known),
        "missing": new,
        "plan": jobs,
    }


def reconcile(report, cache):
    """Check exact membership and duplicate IDs on every detail page before preflight."""
    ext = runpy.run_path(str(Path(__file__).with_name("atc3_page_extension.py")))
    captured = ext["P"]["capture"](report["plan"], cache)
    ids = set()
    for job in report["plan"]:
        row = captured[job["id"]]
        expected = re.findall(r"([0-9]+)\[pmid\]", job["q"])
        if (
            sorted(expected) != sorted(row["pmids"])
            or row["total"] != len(expected)
            or ids.intersection(expected)
        ):
            raise ValueError("Different detail population")
        ids.update(expected)
    if sorted(ids, key=int) != report["missing"]:
        raise ValueError("Missing detail page")
    return captured


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("receipts", type=Path)
    cli.add_argument("directory", type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fetch", action="store_true")
    mode.add_argument("--sweep", type=Path)
    cli.add_argument("--tag")
    output = cli.add_mutually_exclusive_group()
    output.add_argument("--plan-only", action="store_true")
    output.add_argument("--capture", type=Path)
    args = cli.parse_args()
    if args.fetch:
        if args.tag or args.plan_only or args.capture:
            cli.error("Fetch only writes the local index")
        asyncio.run(fetch(args.receipts, args.directory))
    else:
        if not args.tag:
            cli.error("A new --tag is required for the detail plan")
        result = plan(args.receipts, args.directory, args.sweep, args.tag)
        if args.capture:
            result = reconcile(result, args.capture)
        elif args.plan_only:
            result = result["plan"]
        print(json.dumps(result, ensure_ascii=False, indent=2))
