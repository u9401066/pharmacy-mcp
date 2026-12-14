"""Replay a Taiwanese product and verify the four PubMed Search MCP abstracts locally."""

import argparse
import asyncio
import json
from hashlib import sha256
from pathlib import Path

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.config import settings
from pharmacy_mcp.domain.models.ddi import DDIFilters
from pharmacy_mcp.infrastructure.providers.ddi import load_graph

PMIDS = {"21191575", "15752384", "17145598", "17461702"}
PERMIT = "衛部藥輸字第027129號"


def verify_capture(search, details, papers):
    hits = {a["pmid"]: a for a in search["articles"]}
    articles = {a["pmid"]: a for a in details["articles"]}
    if (
        search["tool"] != "unified_search"
        or search["search_status"]["state"] != "completed"
        or search["search_status"]["failed_sources"]
        or details["tool"] != "fetch_article_details"
        or len(articles) != len(details["articles"])
        or articles.keys() != papers.keys()
        or articles.keys() != PMIDS
    ):
        raise ValueError("Wrong search or detail capture")
    for pmid, article in articles.items():
        paper = papers[pmid]
        if (
            pmid not in hits
            or hits[pmid]["retrieval"]["tier"] != "exact"
            or hits[pmid]["title"] != article["title"]
            or paper["title"] != article["title"]
            or str(article["year"]) != paper["year"]
            or (article["doi"] or None) != paper.get("doi")
            or "Randomized Controlled Trial" not in article["publication_types"]
            or sha256(article["abstract"].encode()).hexdigest()
            != paper["abstract_sha256"]
        ):
            raise ValueError("Changed study " + pmid)


async def replay():
    previous = load_graph("20261214-revisit")
    prior = previous.lookup("acetaminophen", DDIFilters(partner="warfarin"), 10)
    response = await PharmacyHarness().query(
        PERMIT, sources=["tw-profile"], context={"interactor": "warfarin"}
    )
    data = response.data["provider_results"]["tw-profile"]
    pages = {p["query"]: p for p in data["ddi"]}
    entry = pages["acetaminophen"]
    result = entry["result"]
    citations = {(s.uri, s.version) for s in response.sources}
    scope = entry["study_scope"]
    if (
        prior["resolution"] != "unknown"
        or result["resolution"] != "reported"
        or result["research"].keys() != PMIDS
        or scope["study_daily_mg"].keys() != PMIDS
        or any(
            (r["url"], r["abstract_sha256"]) not in citations
            for r in result["research"].values()
        )
        or scope["label_daily_mg"] != "900"
        or scope["same_daily_amount"] is not False
        or scope["product_effect"] != "not_established"
        or not any("標示一日量與所列研究各組用量不同" in s for s in response.warnings)
        or len(pages) != 7
        or "bezoar bovis" in pages
    ):
        raise ValueError("Changed product applicability or evidence")
    return {
        "permit": PERMIT,
        "partner": "warfarin",
        "previous_ddi": previous.snapshot,
        "previous_acetaminophen": prior["resolution"],
        "current_ddi": data["ddi_snapshot"],
        "profile_sha256": data["profile_sha256"],
        "snapshot": data["snapshot"],
        "basis": data["products"][0]["package_review"]["basis"],
        "resolutions": {q: v["result"]["resolution"] for q, v in pages.items()},
        "scope": scope,
        "papers": {pid: r["abstract_sha256"] for pid, r in result["research"].items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--captures", nargs=2, type=Path, metavar=("SEARCH", "DETAILS"))
    args = parser.parse_args()
    settings.tw_graph_path = str(args.database.resolve())
    if args.captures:
        papers = load_graph().reports["research"]
        verify_capture(
            *(json.loads(path.read_bytes()) for path in args.captures),
            {p: papers[p] for p in PMIDS},
        )
    receipt = asyncio.run(replay())
    with args.output.open("x") as out:
        json.dump(receipt, out, sort_keys=True, ensure_ascii=False, indent=2)
        out.write("\n")
