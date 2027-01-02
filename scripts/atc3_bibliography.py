"""Audit bibliographic searches for missing DOIs, preserving competing matches."""

import argparse
import json
import re
import runpy
from collections import Counter
from pathlib import Path

Q = runpy.run_path(str(Path(__file__).with_name("atc3_deposit_queue.py")))
X = Q["X"]
read, sha, normalize = X["read"], X["sha"], X["title_key"]


def fields(article, row):
    def same(a, b):
        return bool(a and b and a == b)

    pages = (article.get("pages") or "").split("-")
    if len(pages) == 2 and pages[1].isdecimal() and len(pages[1]) < len(pages[0]):
        pages[1] = pages[0][: -len(pages[1])] + pages[1]
    title = normalize(article.get("title"))
    authors = [normalize(a.get("last_name")) for a in article.get("authors_full") or []]
    byline = [normalize(a.get("family")) for a in row.get("author") or []]
    date = row.get("published", {}).get("date-parts", [[]])[0]
    return {
        "title": bool(
            title and [normalize(t) for t in row.get("title", [])] == [title]
        ),
        "year": same(article.get("year"), str(date[0]) if date else ""),
        "issn": bool(article.get("issn") and article["issn"] in row.get("ISSN", [])),
        "first_page": same(pages[0], (row.get("page") or "").split("-")[0]),
        "pages": same("-".join(pages), row.get("page")),
        "volume": same(article.get("volume"), row.get("volume")),
        "authors": same(authors, byline) and all(authors),
    }


def screen(article, rows):
    leads = []
    for rank, row in enumerate(rows, 1):
        match = fields(article, row)
        if match["title"] or sum(match[k] for k in ("year", "issn", "first_page")) >= 2:
            leads.append(
                {
                    "rank": rank,
                    "doi": row["DOI"],
                    "unmatched": [k for k, v in match.items() if not v],
                    "has_abstract": bool(row.get("abstract")),
                }
            )
    state = "no_candidate"
    if len(leads) > 1:
        state = "ambiguous"
    elif leads:
        state = "manual_check" if leads[0]["unmatched"] else "verify_identifiers"
    return {"state": state, "hits": len(rows), "leads": leads}


def replay(cache, manifest):
    folder = X["T"]["ROOT"]
    for name, digest in manifest["inputs"].items():
        if Path(name).name != name or sha(folder / name) != digest:
            raise ValueError("Input drift")
    prior = read(folder / "u99-queue.json")
    wanted = {
        p for p, r in prior["rows"].items() if r["state"] == "resolve_bibliography"
    }
    if manifest["sources"].keys() != wanted:
        raise ValueError("Missing or extra source")
    sweep = folder / "sweep-114-u93.json"
    if wanted.intersection(read(sweep)["conflicts"]):
        raise ValueError("Quarantined citation")
    pages = X["EXT"]["archive"](sweep)
    articles = {}
    for page in pages.values():
        if wanted.isdisjoint(page["pmids"]):
            continue
        for article in X["T"]["verified_articles"](page, cache):
            pid = article["pmid"]
            if pid not in wanted:
                continue
            a = articles.setdefault(pid, article)
            if article.get("doi") or any(
                article.get(k) != a.get(k)
                for k in (
                    "title",
                    "authors_full",
                    "year",
                    "issn",
                    "journal",
                    "volume",
                    "pages",
                )
            ):
                raise ValueError("Changed citation")
    report = {}
    for pid, source in manifest["sources"].items():
        article = articles[pid]
        if source["url"] != Q["bibliography"](article) or not re.fullmatch(
            r"[\w-]+\.raw", source["file"]
        ):
            raise ValueError("Mismatched citation query")
        path = cache / source["file"]
        if sha(path) != source["sha256"] or path.stat().st_size != source["bytes"]:
            raise ValueError("Capture drift")
        if source["http"] != 200:
            report[pid] = {"state": "retry", "hits": 0, "leads": []}
            continue
        data = read(path)
        if data["status"] != "ok" or data["message-type"] != "work-list":
            raise ValueError("Invalid work list")
        report[pid] = screen(article, data["message"]["items"])
    return {
        "credit": False,
        "pmids": len(wanted),
        "hits": sum(r["hits"] for r in report.values()),
        "states": dict(sorted(Counter(r["state"] for r in report.values()).items())),
        "rows": report,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            replay(args.cache, read(args.manifest)), ensure_ascii=False, indent=2
        )
    )
