"""Trace citing articles back to inline JATS pointers without inferring clinical agreement."""

import argparse
import hashlib
import json
import re
import runpy
from collections import defaultdict
from pathlib import Path

Q = runpy.run_path(str(Path(__file__).with_name("atc3_citation_queue.py")))
read, sha = Q["read"], Q["sha"]


def context(raw, source, pmc, target, doi):
    root = Q["M"]["_article"](raw, source, pmc)
    refs = root.findall("./back//ref-list/ref")
    matches = []
    for n, ref in enumerate(refs, 1):
        record = Q["reference"](ref, source)
        if target in record["pmids"] or doi.lower() in record["dois"]:
            if record != {
                "pmids": [target],
                "dois": [doi.lower()],
                "state": "check_receipts",
            }:
                raise ValueError("Different citation identity")
            matches.append((n, ref.get("id")))
    if len(matches) != 1:
        raise ValueError("Expected one matching reference")
    ordinal, key = matches[0]
    if not key or sum(node.get("id") == key for node in root.iter()) != 1:
        raise ValueError("Unbound bibliography id")
    locations = []
    for idx, p in enumerate(root.findall("./body//p"), 1):
        links = [
            x.get("rid", "").split()
            for x in p.iter("xref")
            if x.get("ref-type") == "bibr"
        ]
        if any(key in link for link in links):
            locations.append(
                {
                    "paragraph": idx,
                    "links": links,
                    "sha256": hashlib.sha256(
                        "".join(p.itertext()).encode()
                    ).hexdigest(),
                }
            )
    return {
        "scope": "citation_context_only",
        "credit": False,
        "clinical_transfer": False,
        "source": source,
        "pmc": pmc,
        "target": target,
        "doi": doi.lower(),
        "ordinal": ordinal,
        "id": key,
        "xml_sha256": hashlib.sha256(raw).hexdigest(),
        "locations": locations,
        "next": "inspect_citation_context" if locations else "locate_inline_reference",
    }


def citation_batch(cache, preflight, files, known):
    if (
        preflight["scope"] != "preflight_only"
        or preflight["credit"]
        or preflight["clinical_transfer"]
        or not files
    ):
        raise ValueError("Expected preflight and selected sources")
    sources = {}
    by_pmid = defaultdict(list)
    for key, name in sorted(files.items()):
        if (
            Path(name).name != name
            or not re.fullmatch("[a-zA-Z0-9_-]+-" + re.escape(key) + r"\.json", name)
            or key not in preflight["records"]
            or not re.fullmatch("[1-9][0-9]*", key)
            or preflight["records"][key]["holds"]
        ):
            raise ValueError("Unknown or held source")
        path = cache / name
        items = read(path)
        if not isinstance(items, list):
            raise ValueError("Failed citation request")
        ids = []
        for row in items:
            pid = row["id"]
            if (
                row["source"] != "MED"
                or not re.fullmatch("[1-9][0-9]*", pid)
                or pid == key
                or pid in ids
            ):
                raise ValueError("Check citation identifier")
            ids.append(pid)
            by_pmid[pid].append(key)
        sources[key] = {"file": name, "sha256": sha(path), "citing_pmids": ids}
    prior = set(known) | preflight["records"].keys()
    return {
        "scope": "incoming_citations_only",
        "credit": False,
        "clinical_transfer": False,
        "sources": sources,
        "cites": dict(sorted(by_pmid.items())),
        "archived": sorted(by_pmid.keys() & prior, key=int),
        "collect": sorted(by_pmid.keys() - prior, key=int),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xml", type=Path)
    for key in ("source", "pmc", "target", "doi"):
        parser.add_argument(key)
    args = parser.parse_args()
    print(
        json.dumps(
            context(
                args.xml.read_bytes(), args.source, args.pmc, args.target, args.doi
            ),
            indent=2,
        )
    )
