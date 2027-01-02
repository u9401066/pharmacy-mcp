"""Check missing PubMed abstracts against an exact publisher deposit, offline."""

import argparse
import hashlib
import json
import re
import runpy
from pathlib import Path

X = runpy.run_path(str(Path(__file__).with_name("atc3_crossref.py")))
read, sha = X["read"], X["sha"]


def bind(row, work, ids, pids):
    doi = work["DOI"].lower()
    pmid = row["pmid"]
    page = work["page"]
    pages = row["pages"].split("-")
    if len(pages) == 2 and len(pages[1]) < len(pages[0]):
        pages[1] = pages[0][: -len(pages[1])] + pages[1]
    authors = [a["family"] for a in work["author"]]
    date = work["published"]["date-parts"][0]
    if (
        work.get("update-to")
        or work["type"] != "journal-article"
        or not work.get("abstract")
        or row.get("abstract")
        or (row.get("doi") or doi).casefold() != doi
        or not row["issn"]
        or row["issn"] not in work["ISSN"]
        or not authors
        or authors != [a["last_name"] for a in row["authors_full"]]
        or not row["title"]
        or [X["title_key"](row["title"])] != [X["title_key"](t) for t in work["title"]]
        or row["volume"] != work["volume"]
        or row["issue"] != work["issue"]
        or "-".join(pages) != page
        or str(date[0]) != row["year"]
        or ids["doi"] != "https://doi.org/" + doi
        or ids["pmid"] != "https://pubmed.ncbi.nlm.nih.gov/" + pmid
        or [str(p["$"]) for p in pids if p["@classid"] == "pmid"] != [pmid]
        or [p["$"] for p in pids if p["@classid"] == "doi"] != [doi]
    ):
        raise ValueError("Bibliographic mismatch or competing abstract")
    return {
        "doi": doi,
        "registered_pmid": pmid,
        "journal": work["container-title"][0],
        "year": date[0],
        "volume": work["volume"],
        "issue": work["issue"],
        "pages": page,
        "authors": authors,
        "source_level": "crossref_deposited_abstract",
        "url": "https://api.crossref.org/works/" + doi,
        "abstract_sha256": hashlib.sha256(work["abstract"].encode()).hexdigest(),
    }


def replay(cache, manifest):
    def raw(key):
        source = manifest["sources"][key]
        if source["http"] != 200 or not re.fullmatch(r"[\w-]+\.raw", source["file"]):
            raise ValueError("Invalid receipt")
        p = cache / source["file"]
        if sha(p) != source["sha256"] or p.stat().st_size != source["bytes"]:
            raise ValueError("Source drift")
        return read(p)

    pages = X["EXT"]["archive"](X["T"]["ROOT"] / manifest["sweep"])
    records = []
    for key in manifest["searches"]:
        rows = X["T"]["verified_articles"](pages[key], cache)
        records.append({a["pmid"]: a for a in rows})
    result = {}
    for pid, keys in manifest["articles"].items():
        cr, ax, oa = keys
        work = raw(cr)["message"]
        (ref,) = raw(oa)["response"]["results"]["result"]
        pids = ref["metadata"]["oaf:entity"]["oaf:result"]["pid"]
        matches = [bind(r[pid], work, raw(ax)["ids"], pids) for r in records]
        row = matches[0]
        if (
            any(x != row for x in matches)
            or row["url"] != manifest["sources"][cr]["url"]
            or row["doi"] in result
        ):
            raise ValueError("Unmatched sources")
        result[row["doi"]] = row
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            replay(args.cache, read(args.manifest)), indent=2, ensure_ascii=False
        )
    )
