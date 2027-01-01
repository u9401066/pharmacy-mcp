"""Recover indexed co-substances in new PubMed hits, without asserting exposure."""

import argparse
import asyncio
import hashlib
import json
import os
import re
from collections import Counter
from datetime import date
from importlib.metadata import version
from pathlib import Path

ENGINE = "pubmed-search-mcp 0.12.0"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def select(gate):
    if gate["scope"] != "preflight_only" or gate["credit"] or gate["clinical_transfer"]:
        raise ValueError("Expected preflight")
    ids = []
    for pid, r in gate["records"].items():
        if not re.fullmatch("[1-9][0-9]*", pid) or not r["current"]:
            raise ValueError("Invalid receipt")
        if not (
            r["previous"]
            or r["holds"]
            or r["title_matches"]
            or r["action"] == "quarantine"
        ):
            ids.append(pid)
    return sorted(ids)


async def fetch(gate, path):
    from pubmed_search.api import PubMedSearchClient, PubMedSearchConfig

    if version("pubmed-search-mcp") != "0.12.0" or path.exists():
        raise ValueError("Require pinned SDK and fresh capture path")
    ids = select(read(gate))
    config = PubMedSearchConfig(
        email=os.getenv("NCBI_EMAIL", PubMedSearchConfig().email),
        api_key=os.getenv("NCBI_API_KEY"),
    )
    records = {}
    async with PubMedSearchClient(config) as client:
        for start in range(0, len(ids), 90):
            batch = ids[start : start + 90]
            raw = await client.searcher._fetch_articles(batch)
            for article in raw["PubmedArticle"]:
                m = article["MedlineCitation"]
                pid = str(m["PMID"])
                if pid not in batch or pid in records:
                    raise ValueError("Unexpected or duplicate identifier")
                records[pid] = {
                    "citation": m,
                    "version": m["PMID"].attributes["Version"],
                }
    if set(records) != set(ids):
        raise ValueError("Incomplete citations")
    with path.open("x") as out:
        json.dump(
            {
                "engine": ENGINE,
                "observed": date.today().isoformat(),
                "gate_sha256": sha(gate),
                "records": records,
            },
            out,
            ensure_ascii=False,
        )


def summarize(pid, capture, row):
    m = capture["citation"]
    if m["PMID"] != pid:
        raise ValueError("Identifier mismatch")
    article = m["Article"]
    abstract = article.get("Abstract", {}).get("AbstractText", [])

    def digest(text):
        return hashlib.sha256(text.encode()).hexdigest() if text else None

    mesh = {
        r["DescriptorName"]: sorted(r.get("QualifierName", []))
        for r in m.get("MeshHeadingList", [])
    }
    drugs = sorted({r["NameOfSubstance"] for r in m.get("ChemicalList", [])})
    qualified = {drug: mesh[drug] for drug in drugs if mesh.get(drug)}
    ver = article.get("VernacularTitle", "")
    same_text = digest(" ".join(abstract)) == row["abstract_sha256"]
    if m.get("CommentsCorrectionsList") or not same_text:
        action = "recheck_source"
    elif not row["abstract_sha256"]:
        action = "seek_original"
    elif "Humans" not in mesh or "Animals" in mesh or row["action"] == "check_species":
        action = "check_species"
    elif len(drugs) >= 2 and any(
        "pharmacokinetics" in q or "blood" in q for q in qualified.values()
    ):
        action = "read_kinetics"
    else:
        action = "read_other"
    return {
        "action": action,
        "version": capture["version"],
        "vernacular_sha256": digest(ver),
        "substances": drugs,
        "qualifiers": qualified,
        "abstract_matches": same_text,
        "linked_records": len(m.get("CommentsCorrectionsList", [])),
    }


def audit(gate, path):
    pre = read(gate)
    ids = select(pre)
    data = read(path)
    if (
        data["engine"] != ENGINE
        or data["gate_sha256"] != sha(gate)
        or set(ids) != data["records"].keys()
    ):
        raise ValueError("Changed preflight or incomplete index")
    rows = {
        pid: summarize(pid, data["records"][pid], pre["records"][pid]) for pid in ids
    }
    return {
        "scope": "indexed_leads_only",
        "credit": False,
        "clinical_transfer": False,
        "preflight_sha256": sha(gate),
        "capture_sha256": sha(path),
        "observed": data["observed"],
        "total": len(pre["records"]),
        "selected": len(rows),
        "actions": dict(sorted(Counter(r["action"] for r in rows.values()).items())),
        "records": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gate", type=Path)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    if args.fetch:
        asyncio.run(fetch(args.gate, args.capture))
    print(json.dumps(audit(args.gate, args.capture), indent=2, ensure_ascii=False))
