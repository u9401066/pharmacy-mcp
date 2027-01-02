"""Recover indexed co-substances in PubMed hits, without asserting exposure."""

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


def select(gate, *, archive=False, focus=None):
    if gate["scope"] != "preflight_only" or gate["credit"] or gate["clinical_transfer"]:
        raise ValueError("Expected preflight")
    if archive:
        counts = gate["counts"]
        if (
            counts.get("new_searches") != 0
            or not counts.get("reused_searches")
            or counts["reused_searches"] != len(gate["current_sha256"])
            or any(
                not set(row["current"]) <= gate["current_sha256"].keys()
                for row in gate["records"].values()
            )
            or counts["repeated"] != len(gate["records"])
            or counts["pmids"] != len(gate["records"])
        ):
            raise ValueError("Expected only frozen archive pages")
    ids = []
    for pid, r in gate["records"].items():
        if not re.fullmatch("[1-9][0-9]*", pid) or not r["current"]:
            raise ValueError("Invalid receipt")
        if not (
            (r["previous"] and not archive)
            or r["holds"]
            or r["title_matches"]
            or r["action"] == "quarantine"
        ):
            ids.append(pid)
    if focus is not None:
        plan = read(focus)
        disposition = plan["disposition"]
        wanted = {p for p, v in disposition.items() if v == "preflight"}
        if (
            not archive
            or plan["scope"] != "index_focus_only"
            or plan["credit"] is not False
            or plan["clinical_transfer"] is not False
            or plan["through"] != gate["through"]
            or plan["sweep_sha256"] not in gate["inputs"].values()
            or dict(Counter(disposition.values())) != plan["counts"]
            or not wanted
            or not wanted.issubset(ids)
        ):
            raise ValueError("Unbound or withheld focus records")
        return sorted(wanted)
    return sorted(ids)


async def fetch(gate, path, *, archive=False, focus=None):
    from pubmed_search.api import PubMedSearchClient, PubMedSearchConfig

    if version("pubmed-search-mcp") != "0.12.0" or path.exists():
        raise ValueError("Require pinned SDK and fresh capture path")
    ids = select(read(gate), archive=archive, focus=focus)
    source = sha(gate)
    subset = sha(focus) if focus else None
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
    if sha(gate) != source or (focus and sha(focus) != subset):
        raise ValueError("Index inputs changed during retrieval")
    with path.open("x") as out:
        json.dump(
            {
                "engine": ENGINE,
                **({"archive": True} if archive else {}),
                "observed": date.today().isoformat(),
                "gate_sha256": source,
                **({"focus_sha256": subset} if focus else {}),
                "records": records,
            },
            out,
            ensure_ascii=False,
        )


def summarize(pid, capture, row, *, archive=False):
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
        **(
            {
                "substance_index": [
                    {
                        "name": v["NameOfSubstance"],
                        "registry": v.get("RegistryNumber") or None,
                    }
                    for v in m.get("ChemicalList", [])
                ],
                "linked_pmids": sorted(
                    {
                        v["PMID"]
                        for v in m.get("CommentsCorrectionsList", [])
                        if v.get("PMID")
                    }
                ),
            }
            if archive
            else {}
        ),
        "qualifiers": qualified,
        "abstract_matches": same_text,
        "linked_records": len(m.get("CommentsCorrectionsList", [])),
    }


def audit(gate, path, *, archive=False, focus=None):
    pre = read(gate)
    ids = select(pre, archive=archive, focus=focus)
    data = read(path)
    if (
        data["engine"] != ENGINE
        or data.get("archive", False) is not archive
        or data["gate_sha256"] != sha(gate)
        or data.get("focus_sha256") != (sha(focus) if focus else None)
        or set(ids) != data["records"].keys()
    ):
        raise ValueError("Changed preflight or incomplete index")
    rows = {
        pid: summarize(pid, data["records"][pid], pre["records"][pid], archive=archive)
        for pid in ids
    }
    return {
        "scope": "indexed_leads_only",
        **({"archive": True} if archive else {}),
        "credit": False,
        "clinical_transfer": False,
        "preflight_sha256": sha(gate),
        **({"focus_sha256": sha(focus)} if focus else {}),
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
    parser.add_argument(
        "--archive",
        action="store_true",
        help="Include previously seen PMIDs only on a pure archived preflight. No exposure credit.",
    )
    parser.add_argument(
        "--focus",
        type=Path,
        help="Select only cleared PMIDs from an archive focus report",
    )
    args = parser.parse_args()
    if args.fetch:
        asyncio.run(
            fetch(args.gate, args.capture, archive=args.archive, focus=args.focus)
        )
    print(
        json.dumps(
            audit(args.gate, args.capture, archive=args.archive, focus=args.focus),
            indent=2,
            ensure_ascii=False,
        )
    )
