"""Recover leads for old papers with empty abstracts. No automatic partner credit."""

import argparse
import json
import re
import runpy
from collections import Counter
from pathlib import Path
from urllib.parse import quote, urlencode

X = runpy.run_path(str(Path(__file__).with_name("atc3_crossref.py")))
read, sha = X["read"], X["sha"]


def pick(articles, terms, conflicts):
    match = re.compile(r"\b(?:" + "|".join(map(re.escape, terms)) + r")\b", re.I)
    cue = re.compile(
        "potenti|interaction|influence|antagon|attenuat|combina|concomitant|coadministr|together|inhibit|effect of .+ on |in combination",
        re.I,
    )
    exclude = re.compile(
        r"cell|in vitro|\brats?\b|mice|rabbit|\bdogs?\b|lymphocyte|receptors?|case report|guinea.pig|animal|bovine|enzyme|isolated|mouse|liver microsom|tissue|bacteri|review",
        re.I,
    )
    results = {}
    for pid, article in articles.items():
        title = article.get("title") or ""
        term = match.search(title)
        if (
            pid in conflicts
            or article.get("abstract")
            or not term
            or not cue.search(title)
            or exclude.search(title)
        ):
            continue
        doi = (article.get("doi") or "").casefold()
        results[pid] = {"term": term[0].casefold(), "doi": doi or None}
    return dict(sorted(results.items()))


def classify(article, work):
    if work["DOI"].casefold() != article["doi"].casefold():
        raise ValueError("Different DOI")
    if work.get("update-to"):
        return "check_notice"
    if not work.get("abstract"):
        return "no_deposit_abstract"
    if (
        work["type"] != "journal-article"
        or article["issn"] not in work.get("ISSN", [])
        or [X["title_key"](t) for t in work.get("title", [])]
        != [X["title_key"](article["title"])]
        or str(work["published"]["date-parts"][0][0]) != article["year"]
    ):
        return "inspect_metadata"
    return "inspect_abstract"


def bibliography(article):
    if not article.get("title") or not article.get("year"):
        raise ValueError("Missing title or year")
    key = " ".join(
        str(article.get(k) or "")
        for k in ("title", "journal", "year", "volume", "pages")
    )
    return "https://api.crossref.org/works?" + urlencode(
        {
            "query.bibliographic": key.strip(),
            "rows": 5,
            "select": "DOI,title,ISSN,published,volume,issue,page,author,abstract",
        }
    )


def replay(cache, manifest, *, plan=False, missing=False):
    sweep = X["T"]["ROOT"] / manifest["sweep"]
    if sha(sweep) != manifest["sweep_sha256"]:
        raise ValueError("Changed archive")
    frozen = read(sweep)
    X["EXT"]["archive"](sweep)
    paths = [sweep.parent / k for k in frozen["receipts"]]
    articles, _, conflicts, counts = X["T"]["pooled_articles"](paths, cache)
    if counts["pmids"] != frozen["counts"]["pmids"] or conflicts != frozen["conflicts"]:
        raise ValueError("Conflict or count drift")
    rows = pick(articles, manifest["terms"], conflicts)
    jobs = {}
    for pid, row in rows.items():
        if not row["doi"]:
            row["state"] = "resolve_bibliography"
        elif pid in manifest["deferred"]:
            row["state"] = "previous_review"
        else:
            jobs[pid] = "https://api.crossref.org/works/" + quote(
                articles[pid]["doi"], safe="/"
            )
    if missing:
        return {
            pid: bibliography(articles[pid])
            for pid, r in rows.items()
            if r.get("state") == "resolve_bibliography"
        }
    if plan:
        return jobs
    if set(jobs) != manifest["sources"].keys():
        raise ValueError("Incomplete job list")
    for pid, url in jobs.items():
        r = manifest["sources"][pid]
        if r["url"] != url or not re.fullmatch(r"[\w-]+\.raw", r["file"]):
            raise ValueError("Unmatched capture")
        path = cache / r["file"]
        if sha(path) != r["sha256"] or path.stat().st_size != r["bytes"]:
            raise ValueError("Source drift")
        rows[pid]["state"] = (
            classify(articles[pid], read(path)["message"])
            if r["http"] == 200
            else "retry"
        )
    return {
        "credit": False,
        "pmids": len(rows),
        "states": dict(sorted(Counter(r["state"] for r in rows.values()).items())),
        "rows": rows,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("manifest", type=Path)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--plan", action="store_true")
    group.add_argument("--missing", action="store_true")
    args = p.parse_args()
    print(
        json.dumps(
            replay(
                args.cache, read(args.manifest), plan=args.plan, missing=args.missing
            ),
            ensure_ascii=False,
            indent=2,
        )
    )
