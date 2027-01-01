"""Reconcile NLM notice relationships without erasing historic alerts."""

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


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def ids_for(status):
    data = read(status)
    ids = list(data["pending"])
    if (
        data["scope"] != "publication_status_review_only"
        or data["credit"]
        or not ids
        or len(ids) != data["counts"]["flagged"]
        or not all(re.fullmatch("[1-9][0-9]*", pid) for pid in ids)
    ):
        raise ValueError("Invalid publication queue")
    return ids


async def fetch(status, path):
    """Use the pinned SDK before normalization, which discards notice links."""
    from pubmed_search.api import PubMedSearchClient, PubMedSearchConfig
    from pubmed_search.infrastructure.sources.europe_pmc import EuropePMCClient

    if version("pubmed-search-mcp") != "0.12.0" or path.exists():
        raise ValueError("Check SDK version and use a new output file")

    class Core(EuropePMCClient):
        def _normalize_article(self, article):
            return article

    config = PubMedSearchConfig(
        email=os.getenv("NCBI_EMAIL", PubMedSearchConfig().email),
        api_key=os.getenv("NCBI_API_KEY"),
    )
    ids = ids_for(status)
    result = {
        "engine": "pubmed-search-mcp 0.12.0",
        "status_sha256": sha(status),
        "observed": date.today().isoformat(),
        "pubmed": {},
        "europe_pmc": [],
    }
    async with PubMedSearchClient(config) as client:
        epmc = Core(email=config.email)
        for start in range(0, len(ids), 90):
            batch = ids[start : start + 90]
            raw = await client.searcher._fetch_articles(batch)
            for article in raw["PubmedArticle"]:
                m = article["MedlineCitation"]
                pid = str(m["PMID"])
                if pid not in batch or pid in result["pubmed"]:
                    raise ValueError("Wrong or repeated PubMed result")
                result["pubmed"][pid] = {
                    "record": article,
                    "medline": m.attributes,
                    "id": m["PMID"].attributes,
                    "types": [
                        v.attributes for v in m["Article"]["PublicationTypeList"]
                    ],
                    "relations": [
                        v.attributes for v in m.get("CommentsCorrectionsList", [])
                    ],
                }
            hits = await epmc.search(
                "SRC:MED AND (EXT_ID:" + " OR EXT_ID:".join(batch) + ")",
                result_type="core",
                limit=100,
            )
            if hits["hit_count"] != len(batch) or {
                row["id"] for row in hits["results"]
            } != set(batch):
                raise ValueError("Incomplete Europe PMC batch")
            result["europe_pmc"].extend(hits["results"])
    if set(ids) != result["pubmed"].keys():
        raise ValueError("Incomplete PubMed batch")
    with path.open("x", encoding="utf8") as out:
        json.dump(result, out, ensure_ascii=False)


def summarize(pid, old, record, core):
    citation = record["record"]["MedlineCitation"]
    if (
        citation["PMID"] != pid
        or core["source"] != "MED"
        or core["id"] != pid
        or core["pmid"] != pid
    ):
        raise ValueError("Unmatched PMID")
    article = citation["Article"]
    links = []
    for meta, link in zip(
        record["relations"], citation.get("CommentsCorrectionsList", []), strict=True
    ):
        links.append([meta["RefType"], link.get("PMID")])
    secondary = [
        [link["type"], link.get("id"), link.get("source")]
        for link in core.get("commentCorrectionList", {}).get("commentCorrection", [])
    ]

    def normalize(links):
        return Counter(
            (kind.lower().replace(" ", ""), target) for kind, target in links
        )

    agreement = normalize(links) == normalize(
        [(kind, target) for kind, target, source in secondary if source == "MED"]
    )
    title = digest(article.get("ArticleTitle", ""))
    same = {row["title_sha256"] for row in old.values()} == {title} and digest(
        core.get("title", "")
    ) == title
    flags = sorted({flag for row in old.values() for flag in row["flags"]})
    abstract = article.get("Abstract", {}).get("AbstractText", [])
    types = article["PublicationTypeList"] + core.get("pubTypeList", {}).get(
        "pubType", []
    )
    suspect = any(
        re.search(r"retract|erratum|correction|concern|withdraw", kind, re.I)
        for kind in types
    )
    return {
        "flags": flags,
        "version": record["id"]["Version"],
        "index": record["medline"],
        "publication_types": article["PublicationTypeList"],
        "epmc_types": core.get("pubTypeList", {}).get("pubType", []),
        "revised": core.get("dateOfRevision"),
        "title_sha256": title,
        "title_agrees": same,
        "vernacular_sha256": digest(article["VernacularTitle"])
        if article.get("VernacularTitle")
        else None,
        "same_abstract_sha256": digest(abstract[0])
        if len(abstract) == 1
        and abstract[0]
        and abstract[0] == core.get("abstractText")
        else None,
        "pubmed_links": links,
        "epmc_links": secondary,
        "med_links_agree": agreement,
        "action": "review_title"
        if flags == ["check_title"]
        and same
        and not suspect
        and not links
        and not secondary
        else "hold",
    }


def audit(status, path):
    raw = read(path)
    if (
        raw["engine"] != "pubmed-search-mcp 0.12.0"
        or sha(status) != raw["status_sha256"]
    ):
        raise ValueError("Wrong capture baseline")
    ids = ids_for(status)
    pending = read(status)["pending"]
    core = {r["id"]: r for r in raw["europe_pmc"]}
    if not (
        len(raw["europe_pmc"]) == len(ids)
        and core.keys() == set(ids) == raw["pubmed"].keys()
    ):
        raise ValueError("Missing or repeated publication")
    rows = {
        pid: summarize(pid, pending[pid], raw["pubmed"][pid], core[pid]) for pid in ids
    }
    return {
        "scope": "notice_links_only",
        "credit": False,
        "clinical_transfer": False,
        "engine": raw["engine"],
        "status_sha256": sha(status),
        "file": path.name,
        "sha256": sha(path),
        "observed": date.fromisoformat(raw["observed"]).isoformat(),
        "counts": dict(Counter(r["action"] for r in rows.values())),
        "pubmed_relations": dict(
            Counter(k for r in rows.values() for k, _ in r["pubmed_links"])
        ),
        "records": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("status", type=Path)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    if args.fetch:
        asyncio.run(fetch(args.status, args.capture))
    print(json.dumps(audit(args.status, args.capture), indent=2, ensure_ascii=False))
