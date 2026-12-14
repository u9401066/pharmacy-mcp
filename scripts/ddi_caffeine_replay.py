"""Verify bounded PubMed captures and replay a Taiwan combination, comparison and stop."""

import argparse
import asyncio
import json
from hashlib import sha256
from pathlib import Path

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.config import settings
from pharmacy_mcp.domain.models.ddi import DDIFilters
from pharmacy_mcp.domain.models.ddi_batch import EvidenceBatch
from pharmacy_mcp.infrastructure.providers.ddi import load_graph
from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

CIP = "ciprofloxacin"
PRODUCT = "衛署藥輸字第025057號"
HELD = "衛署藥輸字第025415號"


def verify_capture(search, details):
    hits = {a["pmid"]: a for a in search["articles"]}
    articles = {a["pmid"]: a for a in details["articles"]}
    if (
        search["tool"] != "unified_search"
        or search["search_status"]["state"] != "completed"
        or search["search_status"]["failed_sources"]
        or details["tool"] != "fetch_article_details"
        or len(articles) != len(details["articles"])
        or len(hits) != len(search["articles"])
    ):
        raise ValueError("Invalid PubMed capture")
    for suffix in ("arms", "trials"):
        batch = EvidenceBatch.model_validate_json(
            read_batch(f"ddi_batches/20261214-xanthine-{suffix}.json")
        )
        record = batch.searches["cip-clearance"]
        if (
            list(hits) != record.pmids
            or search["analysis"]["original_query"] != record.query
        ):
            raise ValueError("Changed search")
        for pmid, paper in batch.papers.items():
            item = articles.get(pmid)
            if (
                not item
                or hits[pmid]["retrieval"]["tier"] != "exact"
                or item["title"] != hits[pmid]["title"]
                or paper.title != item["title"]
                or str(item["year"]) != paper.year
                or item["doi"] != paper.doi
                or (item.get("pmc_id") or None) != paper.pmcid
                or sha256(item["abstract"].encode()).hexdigest()
                != paper.abstract_sha256
            ):
                raise ValueError("Changed human study " + pmid)


async def replay():
    harness = PharmacyHarness()
    previous = load_graph("20261214-warfarin-trials")
    prior = previous.lookup("caffeine", DDIFilters(partner=CIP), 10)
    answer = await harness.query(
        PRODUCT, sources=["tw-profile"], context={"interactor": CIP}
    )
    data = answer.data["provider_results"]["tw-profile"]
    pages = {d["query"]: d["result"] for d in data["ddi"]}
    entry = pages["caffeine"]
    citations = {(s.uri, s.version) for s in answer.sources}
    expected = {"2729942", "3480885", "1319876", "12908854"}
    if (
        prior["resolution"] != "mechanism_only"
        or entry["resolution"] != "reported"
        or entry["research"].keys() != expected
        or len(pages) != 5
        or not any("人體藥動學限於" in x for x in answer.warnings)
        or any(
            (r["url"], r["abstract_sha256"]) not in citations
            for r in entry["research"].values()
        )
    ):
        raise ValueError("Changed caffeine evidence or route")
    blocked = await harness.query(
        HELD, sources=["tw-profile"], context={"interactor": CIP}
    )
    other = blocked.data["provider_results"]["tw-profile"]
    if (
        other["ddi"]
        or other["products"][0]["formulation_stop"] != "missing_sachet_panel"
    ):
        raise ValueError("Incomplete product should stop before DDI")
    result = await harness.query(
        CIP,
        sources=["ddi-evidence"],
        context={"system": "compare", "axis": "study", "partner": "ofloxacin"},
    )
    page = result.data["provider_results"]["ddi-evidence"]
    (row,) = page["comparisons"]
    if (
        row["pmid"] != "3480885"
        or row["measured_substance"] != "caffeine"
        or row["therapeutic_equivalence"] != "not_assessed"
        or not any("未觀察到明顯改變" in w for w in result.warnings)
        or not any(s.uri.endswith("/3480885/") for s in result.sources)
    ):
        raise ValueError("Wrong crossover evidence")
    return {
        "permit": PRODUCT,
        "interactor": CIP,
        "previous_ddi": previous.snapshot,
        "previous": prior["resolution"],
        "current_ddi": data["ddi_snapshot"],
        "profile_sha256": data["profile_sha256"],
        "snapshot": data["snapshot"],
        "resolutions": {k: v["resolution"] for k, v in pages.items()},
        "papers": {k: v["abstract_sha256"] for k, v in entry["research"].items()},
        "comparison": row,
        "stopped": {HELD: "missing_sachet_panel"},
        "product_effect": "not_established",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--captures", nargs=2, type=Path, metavar=("SEARCH", "DETAILS"))
    args = parser.parse_args()
    if args.captures:
        verify_capture(*(json.loads(p.read_bytes()) for p in args.captures))
    settings.tw_graph_path = str(args.database.resolve())
    receipt = asyncio.run(replay())
    with args.output.open("x") as f:
        print(json.dumps(receipt, ensure_ascii=False, sort_keys=True, indent=2), file=f)
