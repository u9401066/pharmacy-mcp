"""Check OpenAIRE descriptions separately from abstracts and study evidence."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import quote

D = Path(__file__).resolve().parents[1] / "docs/architecture/atc3"


def many(x):
    return x if isinstance(x, list) else [x] if x else []


def route(records, pid, doi):
    if len(records) != 1:
        return {"state": "ambiguous" if records else "absent"}
    item = records[0]["metadata"]["oaf:entity"]["oaf:result"]
    ids = many(item.get("pid"))
    dois = [r["$"].casefold() for r in ids if r["@classid"] == "doi"]
    pmids = [str(r["$"]) for r in ids if r["@classid"] == "pmid"]
    if dois != [doi.casefold()] or (pmids and pmids != [pid]):
        return {"state": "identifier_conflict"}
    values = [
        r["$"].strip() for r in many(item.get("description")) if r.get("$", "").strip()
    ]
    if not values:
        state = "metadata_only"
    elif len(values) != 1:
        state = "multiple_descriptions"
    elif values[0].casefold().strip(".") in {
        "no abstract available",
        "no abstract",
        "n/a",
    }:
        state = "placeholder"
    elif values[0].endswith(("...", "…")):
        state = "truncated"
    else:
        state = "review" if pmids else "verify_pmid"
    return {
        "state": state,
        "matched_pmid": bool(pmids),
        "description_sha256": [hashlib.sha256(v.encode()).hexdigest() for v in values],
    }


def replay(cache, manifest):
    raw = (D / "u99-queue.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["queue_sha256"]:
        raise ValueError("Changed queue")
    pending = {
        pid: r["doi"]
        for pid, r in json.loads(raw)["rows"].items()
        if r["state"] == "no_deposit_abstract"
    }
    if pending.keys() != manifest["sources"].keys():
        raise ValueError("Missing or extra record")
    rows = {}
    for pid, doi in pending.items():
        source = manifest["sources"][pid]
        if source["url"] != "https://api.openaire.eu/search/publications?doi=" + quote(
            doi, safe="/"
        ) + "&format=json" or not re.fullmatch(r"[\w-]+\.raw", source["file"]):
            raise ValueError("Unexpected request")
        data = (cache / source["file"]).read_bytes()
        if (
            hashlib.sha256(data).hexdigest() != source["sha256"]
            or len(data) != source["bytes"]
        ):
            raise ValueError("Source drift")
        if source["http"] != 200:
            rows[pid] = {"state": "retry"}
            continue
        result = json.loads(data)["response"]
        records = many((result["results"] or {}).get("result"))
        if int(result["header"]["total"]["$"]) != len(records):
            raise ValueError("Incomplete response")
        rows[pid] = route(records, pid, doi)
    return {
        "credit": False,
        "pmids": len(rows),
        "states": dict(sorted(Counter(r["state"] for r in rows.values()).items())),
        "rows": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(replay(args.cache, json.loads(args.manifest.read_bytes())), indent=2)
    )
