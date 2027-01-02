"""Cross-check repository metadata against frozen trial IDs. Never follow returned links."""

import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import date
from html import unescape
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

BATCHES = Path(__file__).resolve().parents[1] / "src/pharmacy_mcp/data/ddi_batches"


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def read(f):
    return json.loads(f.read_bytes())


def many(value):
    return value if isinstance(value, list) else [value]


def title(text):
    return re.sub(r"[\W_]+", "", re.sub("<[^>]+>", "", unescape(text)).casefold())


def compare(paper, response):
    results = response["response"]
    if results["header"]["total"]["$"] != 1 or len(results["results"]["result"]) != 1:
        raise ValueError("Expected one DOI record")
    data = results["results"]["result"][0]["metadata"]["oaf:entity"]["oaf:result"]

    def ids(field):
        return {
            str(item["$"]).casefold()
            for item in many(data["pid"])
            if item["@classid"] == field
        }

    matches = {
        "doi": ids("doi") == {paper["doi"].casefold()},
        "pmid": ids("pmid") == {paper["pmid"]},
        "title": bool(title(paper["title"]))
        and any(title(r["$"]) == title(paper["title"]) for r in many(data["title"])),
    }
    links = {
        v["url"]["$"]
        for item in many(data.get("children", {}).get("instance", []))
        for v in many(item.get("webresource", []))
        if v.get("url", {}).get("$")
    }
    return {
        "matches": matches,
        "state": "metadata_match" if all(matches.values()) else "manual_review",
        "reported_access": data["bestaccessright"]["@classid"],
        "link_count": len(links),
    }


def lookup(doi):
    if not re.fullmatch(r"10\.\d{4,9}/\S+", doi, re.I):
        raise ValueError("Invalid DOI")
    return (
        "https://api.openaire.eu/search/publications?doi="
        + quote(doi, safe="")
        + "&format=json"
    )


def audit(plan, cache, fetch=False):
    work = read(plan)
    records = {}
    for target in work:
        pid, batch = target["pmid"], target["batch"]
        if (
            pid in records
            or not re.fullmatch("[1-9][0-9]*", pid)
            or not re.fullmatch("[0-9]{8}-[a-z0-9_-]+", batch)
        ):
            raise ValueError("Duplicate or unsafe record")
        source = BATCHES / (batch + ".json")
        paper = read(source)["papers"][pid]
        if paper["pmid"] != pid or sha(source) != target["batch_sha256"]:
            raise ValueError("Changed frozen paper")
        url = lookup(paper["doi"])
        file = cache / (pid + ".json")
        if not file.exists() and fetch:
            # Only the fixed metadata service is queried. Publication pages require review.
            with urlopen(url, timeout=25) as result:
                raw = result.read(4000001)
            if len(raw) > 4000000:
                raise ValueError("Oversized metadata")
            compare(paper, json.loads(raw))
            cache.mkdir(exist_ok=True, parents=True)
            with file.open("xb") as out:
                out.write(raw)
        result = compare(paper, read(file))
        records[pid] = {**result, "doi": paper["doi"], "url": url, "sha256": sha(file)}
    return {
        "scope": "repository_metadata_only",
        "credit": False,
        "clinical_transfer": False,
        "plan_sha256": sha(plan),
        "counts": dict(Counter(r["state"] for r in records.values())),
        "access": dict(Counter(r["reported_access"] for r in records.values())),
        "records": records,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path)
    p.add_argument("cache", type=Path)
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    result = audit(**vars(args))
    if args.fetch:
        result["run_date"] = date.today().isoformat()
    print(json.dumps(result, indent=2, ensure_ascii=False))
