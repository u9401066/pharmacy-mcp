"""Screen DOI batches against archived search pages without merging papers or grading evidence."""

import argparse
import html
import json
import re
import runpy
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).parent
EXT = runpy.run_path(str(HERE / "atc3_page_extension.py"))
T = runpy.run_path(str(HERE / "atc3_triage.py"))
read, sha = T["read"], T["sha"]


def title_key(text):
    plain = html.unescape(re.sub("<[^>]*>", "", text or ""))
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", plain).casefold()))


def hits(article):
    return (article.get("doi") or "").strip().casefold(), title_key(
        article.get("title")
    )


def index(articles):
    dois, titles, versions = defaultdict(set), defaultdict(set), defaultdict(set)
    for article in articles:
        pid = article["pmid"]
        doi, title = hits(article)
        if doi:
            dois[doi].add(pid)
        if title:
            titles[title].add(pid)
        versions[pid].add((doi, title))
    return dois, titles, versions


def route(doi, titles, lookup, conflicts):
    by_doi, by_title, versions = lookup
    exact = by_doi.get(doi, set())
    similar = set().union(*(by_title.get(t, set()) for t in titles if t))
    found = exact | similar
    if (
        len(titles) != 1
        or not all(titles)
        or len(found) > 1
        or found.intersection(conflicts)
        or any(
            len(versions[p]) != 1 or any(d and d != doi for d, t in versions[p])
            for p in found
        )
        or (exact and exact != similar)
    ):
        action = "check_versions"
    elif exact:
        action = "same_doi_and_title"
    elif similar:
        action = "verify_title_only"
    else:
        action = "no_match"
    return {"route": action, "pmids": sorted(found)}


def batch(manifest, cache):
    works = defaultdict(set)
    counts = {}
    for key, source in manifest["sources"].items():
        if "term" not in source:
            continue
        url = urlsplit(source["url"])
        params = parse_qs(url.query)
        if (
            url.scheme != "https"
            or url.netloc != "api.crossref.org"
            or url.path != "/works"
            or params.get("query.title")
            != [source["term"] + " interaction pharmacokinetics"]
            or source["http"] != 200
            or not re.fullmatch(r"[\w-]+\.raw", source["file"])
        ):
            raise ValueError("Unusable Crossref source")
        path = cache / source["file"]
        if path.stat().st_size != source["bytes"] or sha(path) != source["sha256"]:
            raise ValueError("Crossref capture drift")
        response = read(path)
        rows = response["message"]["items"]
        if (
            response["status"] != "ok"
            or response["message-type"] != "work-list"
            or len(rows) != int(params["rows"][0])
        ):
            raise ValueError("Incomplete Crossref page")
        counts[key] = len(rows)
        for item in rows:
            doi = item["DOI"].strip().casefold()
            if not doi.startswith("10.") or "/" not in doi:
                raise ValueError("Missing DOI")
            works[doi].add(title_key((item.get("title") or [""])[0]))
    if not works or manifest["review"].keys() - works.keys():
        raise ValueError("Unmatched review")
    return works, counts


def reconcile(works, lookup, conflicts, journals):
    routes = {}
    for doi, titles in sorted(works.items()):
        row = route(doi, titles, lookup, conflicts)
        if doi in journals:
            if row["route"] == "no_match":
                row["route"] = "prior_journal"
            elif row["route"] != "same_doi_and_title" or row["pmids"] != [
                journals[doi]
            ]:
                row["route"] = "check_versions"
        routes[doi] = row
    return routes


def replay(sweep, path, cache):
    manifest = read(path)
    works, counts = batch(manifest, cache)
    pages = EXT["archive"](sweep)
    frozen = read(sweep)
    lookup = index(a for r in pages.values() for a in T["verified_articles"](r, cache))
    if (
        len(lookup[2]) != frozen["counts"]["pmids"]
        or len(pages) != frozen["counts"]["searches"]
    ):
        raise ValueError("Unmatched archive")
    data = HERE.parent / "src/pharmacy_mcp/data"
    supplements = [
        data / ("ddi_" + key + "_20270102.json")
        for key in ("jstage", "publisher", "overlap")
    ]
    journals = {}
    for file in supplements:
        for group in read(file):
            for row in [group] if "doi" in group else group["observations"]:
                key = row["doi"].casefold()
                if key in journals:
                    raise ValueError("Duplicate journal DOI")
                journals[key] = row.get("registered_pmid")
    routes = reconcile(works, lookup, frozen["conflicts"], journals)
    return {
        "scope": "reading_only",
        "credit": False,
        "inputs": {p.name: sha(p) for p in [sweep, path, *supplements]},
        "pages": len(counts),
        "rows": sum(counts.values()),
        "unique_dois": len(routes),
        "pmids": len(lookup[2]),
        "routes": dict(
            sorted(Counter(row["route"] for row in routes.values()).items())
        ),
        "reviewed": {doi: routes[doi] for doi in manifest["review"]},
        "check_versions": {
            doi: r["pmids"]
            for doi, r in routes.items()
            if r["route"] == "check_versions"
        },
    }, routes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sweep", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    summary, details = replay(args.sweep, args.manifest, args.cache)
    print(
        json.dumps(details if args.details else summary, ensure_ascii=False, indent=2)
    )
