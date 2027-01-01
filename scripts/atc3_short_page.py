"""Explain short PubMed detail pages. Never backfill a frozen page with summary rows."""

import argparse
import asyncio
import json
import os
import re
import runpy
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_progress.py")))
read, sha = M["read"], M["sha"]
SAFE = re.compile(r"[a-zA-Z0-9_-]{1,80}")


def inputs(path, cache, tag):
    if not SAFE.fullmatch(tag):
        raise ValueError("Invalid tag")
    seen = set()
    for source in read(path):
        key = source["id"]
        if not SAFE.fullmatch(key) or key in seen or source["engine"] != "sdk":
            raise ValueError("Invalid parent")
        seen.add(key)
        raw = cache / "hits" / (key + ".json")
        full = read(raw)
        if (
            source["reason"] != "incomplete_page"
            or source["sha256"] != sha(raw)
            or source["returned"] != len(full["items"])
            or any(full[k] != source[k] for k in ("q", "total", "warnings", "limit"))
            or full["warnings"]
            or not 0 < len(full["items"]) < min(full["total"], full["limit"])
        ):
            raise ValueError("Expected an unchanged short detail page")
        yield source, full, cache / f"{tag}-summary-{key}.json"


def ids(rows):
    names = [r["pmid"] for r in rows]
    if len(names) != len(set(names)) or not all(
        re.fullmatch(r"[1-9][0-9]{0,11}", x) for x in names
    ):
        raise ValueError("Invalid or duplicate PMID")
    return set(names)


def summary_ids(summary, key, query, limit):
    m = summary["metadata"]
    found = ids(summary["items"])
    if (
        summary["id"] != key
        or summary["q"] != query
        or summary["warnings"]
        or m["detail_level"] != "summary"
        or m["logical_query"] != query
        or m["physical_query"] != query
        or m["query_executed"] is not True
        or m["provider_sort"] != "relevance"
        or m["requested_limit"] != limit
        or m["materialized_count"] != len(found)
        or len(found) != min(limit, summary["total"])
    ):
        raise ValueError("Incomplete or different summary search")
    return found


def gap(source, full, summary):
    found = summary_ids(summary, source["id"], full["q"], full["limit"])
    old = ids(full["items"])
    if full["total"] != summary["total"] or not old < found:
        raise ValueError("Search drift or no isolated gap")
    return sorted(found - old)


def exclude(query, missing):
    return (
        "(" + query + ") NOT (" + " OR ".join(pid + "[pmid]" for pid in missing) + ")"
    )


def book_query(missing):
    return (
        "("
        + " OR ".join(pid + "[pmid]" for pid in sorted(missing))
        + ") AND booksdocs[filter]"
    )


def plan(path, cache, tag):
    result = []
    for source, full, file in inputs(path, cache, tag):
        missing = gap(source, full, read(file))
        name = f"{tag}-{source['id'].split('-', 1)[-1]}-listed"
        q = exclude(full["q"], missing)
        if (
            len(q) > 2048
            or not SAFE.fullmatch(name)
            or any(row["id"] == name for row in result)
        ):
            raise ValueError("Invalid or duplicate follow-up query")
        result.append(
            {"id": name, "name": name, "engine": "sdk", "q": q, "limit": full["limit"]}
        )
    return result


async def collect(path, cache, tag):
    if version("pubmed-search-mcp") != "0.12.0":
        raise ValueError("Review the SDK contract")
    from pubmed_search.api import PubMedSearchClient, PubMedSearchConfig

    cfg = PubMedSearchConfig(
        email=os.getenv("NCBI_EMAIL", PubMedSearchConfig().email),
        api_key=os.getenv("NCBI_API_KEY"),
    )
    async with PubMedSearchClient(cfg) as client:

        async def get(key, q, n, file):
            if not file.exists():
                page = await client.search_pubmed_page(
                    q, limit=n, detail_level="summary"
                )
                body = {
                    "id": key,
                    "observed": datetime.now(UTC).isoformat(),
                    "q": page.query,
                    "metadata": page.metadata,
                    "total": page.total,
                    "warnings": page.warnings,
                    "items": page.items,
                }
                summary_ids(body, key, q, n)
                with file.open("x") as fp:
                    json.dump(body, fp, ensure_ascii=False)
                await asyncio.sleep(1)
            return read(file)

        missing = set()
        for source, full, file in inputs(path, cache, tag):
            summary = await get(source["id"], full["q"], full["limit"], file)
            missing.update(gap(source, full, summary))
        if not missing or len(missing) > 100 or len(book_query(missing)) > 2048:
            raise ValueError("Expected a bounded nonempty list of missing IDs")
        await get(
            "books",
            book_query(missing),
            len(missing),
            cache / f"{tag}-summary-books.json",
        )


def compare(full, child, missing):
    old = {r["pmid"]: r for r in full["items"]}
    new = {r["pmid"]: r for r in child["items"]}
    if (
        child["total"] != full["total"] - len(missing)
        or new.keys() & set(missing)
        or not old.keys() <= new.keys()
        or any(
            old[pid].get(k) != new[pid].get(k)
            for pid in old
            for k in ("title", "abstract")
        )
    ):
        raise ValueError("Changed results after excluding summary-only records")
    return sorted(new.keys() - old.keys())


def report(path, cache, tag):
    queries = plan(path, cache, tag)
    receipts = M["capture"](queries, cache)
    parents = {}
    omitted = set()
    for (source, full, file), query in zip(
        inputs(path, cache, tag), queries, strict=True
    ):
        key = query["id"]
        summary = read(file)
        missing = gap(source, full, summary)
        omitted.update(missing)
        child = read(cache / "hits" / (key + ".json"))
        parents[source["id"]] = {
            "summary_sha256": sha(file),
            "observed": summary["observed"],
            "summary_only": missing,
            "retained": source["returned"],
            "new_pmids": compare(full, child, missing),
            "follow_up": key,
        }
    file = cache / f"{tag}-summary-books.json"
    books = read(file)
    matched = summary_ids(books, "books", book_query(omitted), len(omitted))
    if not matched <= omitted or books["total"] != len(matched):
        raise ValueError("Invalid book filter")
    return {
        "scope": "short_page_follow_up_only",
        "credit": False,
        "clinical_transfer": False,
        "input_sha256": sha(path),
        "parents": parents,
        "receipts": receipts,
        "book_filter": {
            "sha256": sha(file),
            "observed": books["observed"],
            "query": book_query(omitted),
            "matched": sorted(matched),
            "unresolved": sorted(omitted - matched),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("summaries", "plan", "report"))
    parser.add_argument("source", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("tag")
    args = parser.parse_args()
    params = args.source, args.cache, args.tag
    if args.action == "summaries":
        asyncio.run(collect(*params))
    else:
        print(
            json.dumps(
                (plan if args.action == "plan" else report)(*params),
                ensure_ascii=False,
                indent=2,
            )
        )
