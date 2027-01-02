"""Check PubMed relation types in both directions for a frozen citation index."""

import argparse
import asyncio
import json
import os
import re
import runpy
from collections import Counter
from datetime import date
from importlib.metadata import version
from pathlib import Path

INDEX = runpy.run_path(str(Path(__file__).with_name("atc3_index_terms.py")))
read, sha = INDEX["read"], INDEX["sha"]
INVERSE = {
    "CommentIn": "CommentOn",
    "ErratumIn": "ErratumFor",
    "UpdateIn": "UpdateOf",
    "ExpressionOfConcernIn": "ExpressionOfConcernFor",
    "RetractionIn": "RetractionOf",
}
INVERSE.update({b: a for a, b in INVERSE.items()})


def linked(raw):
    ids = sorted(
        {
            i
            for pid, row in raw["records"].items()
            for link in row["citation"].get("CommentsCorrectionsList", [])
            for i in (pid, link.get("PMID"))
            if i
        }
    )
    if not ids or not all(re.fullmatch("[1-9][0-9]{0,11}", i) for i in ids):
        raise ValueError("Invalid linked identifiers")
    return ids


async def fetch(path, output):
    from pubmed_search.api import PubMedSearchClient, PubMedSearchConfig

    engine = version("pubmed-search-mcp")
    if engine != "0.12.0" or output.exists():
        raise ValueError("Need pinned SDK and new file")
    digest = sha(path)
    ids = linked(json.loads(path.read_bytes()))
    cfg = PubMedSearchConfig(
        email=os.getenv("NCBI_EMAIL", PubMedSearchConfig().email),
        api_key=os.getenv("NCBI_API_KEY"),
    )
    records = {}
    async with PubMedSearchClient(cfg) as client:
        for i in range(0, len(ids), 80):
            batch = ids[i : i + 80]
            page = await client.searcher._fetch_articles(batch)
            for paper in page["PubmedArticle"]:
                record = paper["MedlineCitation"]
                pid = str(record["PMID"])
                if pid not in batch or pid in records:
                    raise ValueError("Wrong or duplicate article")
                records[pid] = {
                    "citation": record,
                    "version": record["PMID"].attributes["Version"],
                    "relations": [
                        relation.attributes["RefType"]
                        for relation in record.get("CommentsCorrectionsList", [])
                    ],
                }
    if set(ids) != records.keys() or digest != sha(path):
        raise ValueError("Incomplete or changed index")
    with output.open("x") as f:
        json.dump(
            {
                "sdk": engine,
                "observed": date.today().isoformat(),
                "index": digest,
                "records": records,
            },
            f,
            ensure_ascii=False,
        )


def relationships(records, selected):
    rows = {}
    for pid, item in records.items():
        citation = item["citation"]
        if citation["PMID"] != pid:
            raise ValueError("Wrong publication")
        refs = citation.get("CommentsCorrectionsList", [])
        links = []
        for kind, ref in zip(item["relations"], refs, strict=True):
            other = ref.get("PMID")
            if not other:
                state = "no_pmid"
            elif other not in records:
                state = "outside_batch"
            else:
                back = records[other]
                state = (
                    "reciprocal"
                    if any(
                        k == INVERSE.get(kind) and v.get("PMID") == pid
                        for k, v in zip(
                            back["relations"],
                            back["citation"].get("CommentsCorrectionsList", []),
                            strict=True,
                        )
                    )
                    else "unconfirmed"
                )
            links.append(
                {
                    "kind": kind,
                    "pmid": other,
                    "state": state,
                    "source": ref.get("RefSource"),
                }
            )
        hold = any(link["kind"] not in {"CommentOn", "CommentIn"} for link in links)
        rows[pid] = {
            "in_index": pid in selected,
            "version": item["version"],
            "links": links,
            "hold": hold,
        }
    return rows


def audit(gate, index, raw, path, *, focus=None):
    if INDEX["audit"](gate, raw, archive=focus is not None, focus=focus) != read(index):
        raise ValueError("Changed source index")
    original = read(raw)
    data = read(path)
    records = data["records"]
    if (
        data["sdk"] != "0.12.0"
        or data["index"] != sha(raw)
        or set(linked(original)) != records.keys()
        or any(
            original["records"][pid][k] != records[pid][k]
            for pid in records.keys() & original["records"].keys()
            for k in ("citation", "version")
        )
    ):
        raise ValueError("Incomplete or changed citations")
    rows = relationships(records, original["records"])
    links = [edge for row in rows.values() if row["in_index"] for edge in row["links"]]
    return {
        "scope": "index_links_only",
        "clinical_transfer": False,
        "credit": False,
        "inputs": {
            p.name: sha(p) for p in (gate, index, raw, path, focus) if p is not None
        },
        "observed": date.fromisoformat(data["observed"]).isoformat(),
        "sdk": data["sdk"],
        "types": dict(Counter(link["kind"] for link in links)),
        "states": dict(Counter(link["state"] for link in links)),
        "held": sorted(pid for pid, row in rows.items() if row["hold"]),
        "records": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("gate", "index", "raw", "links"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--focus", type=Path, help="Replay a focused archive index")
    args = parser.parse_args()
    if args.fetch:
        if INDEX["audit"](
            args.gate, args.raw, archive=args.focus is not None, focus=args.focus
        ) != read(args.index):
            parser.error("Index changed")
        asyncio.run(fetch(args.raw, args.links))
    print(
        json.dumps(
            audit(args.gate, args.index, args.raw, args.links, focus=args.focus),
            indent=2,
            ensure_ascii=False,
        )
    )
