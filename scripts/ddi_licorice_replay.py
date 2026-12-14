"""Keep trial formulations separate from Taiwan products with unspecified extract composition."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from pharmacy_mcp.domain.models.ddi import DDIFilters
from pharmacy_mcp.domain.models.ddi_batch import LOW_GA_EXTRACT, EvidenceBatch
from pharmacy_mcp.infrastructure.providers.ddi import load_graph
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs
from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

BATCH = "20261214-z09-licorice"
CODE = "9200004401"


def verify_sources(folder, batch):
    page = json.loads((folder / "lit-0.json").read_bytes())
    details = json.loads((folder / "more-0.json").read_bytes())
    search = batch.searches["licorice"]
    (attempt,) = (
        r for r in page["source_metadata"]["pubmed"]["attempts"] if r["query_executed"]
    )
    if (
        page["tool"] != "unified_search"
        or page["search_status"]["state"] != "completed"
        or page["search_status"]["failed_sources"]
        or page["broadening"]["applied"]
        or attempt["logical_query"] != search.query
        or attempt["total_available"] != search.total
        or attempt["allocated_limit"] != search.limit
        or [a["pmid"] for a in page["articles"]] != search.pmids
        or any(
            r["retrieval"]["tier"] != "exact" or r["source"] != "pubmed"
            for r in page["articles"]
        )
        or details["tool"] != "fetch_article_details"
    ):
        raise ValueError("Changed licorice search")
    articles = {a["pmid"]: a for a in details["articles"]}
    if (
        len(articles) != len(details["articles"])
        or list(articles) != details["pmids_requested"]
    ):
        raise ValueError("Missing or repeated details")
    for key, paper in batch.papers.items():
        article = articles[key]
        if (
            article["title"] != paper.title
            or str(article["year"]) != paper.year
            or article["doi"] != paper.doi
            or (article["pmc_id"] or None) != paper.pmcid
            or sha256(article["abstract"].encode()).hexdigest() != paper.abstract_sha256
        ):
            raise ValueError("Changed abstract " + key)


def replay(db, gaps, folder):
    raw = read_batch(f"ddi_batches/{BATCH}.json")
    batch = EvidenceBatch.model_validate_json(raw)
    if folder:
        verify_sources(folder, batch)
    graph = load_graph(BATCH)
    selected = {}
    for decision in batch.decisions:
        a, b = decision.pair
        (f,) = decision.findings
        for q, partner in ((a, b), (b, a)):
            page = graph.lookup(q, DDIFilters(partner=partner), 10)
            if list(page["research"]) != [f.pmid] or page["claims"][0]["studies"][0][
                "kinetic_arm"
            ] != f.kinetic_arm.model_dump(mode="json", exclude_none=True):
                raise ValueError("Changed trial context")
        selected[b] = f.pmid
    if len(selected) != 6 or len(set(selected.values())) != 3:
        raise ValueError("Changed probe or paper count")
    for partner in ("glycyrrhiza extract", LOW_GA_EXTRACT, "glycyrrhizic acid"):
        if graph.lookup("midazolam", DDIFilters(partner=partner), 10)["claims"]:
            raise ValueError("Misassigned study")
    book, digest = load_profiles("20261214bk")
    baseline = json.loads(gaps.read_bytes())
    held = [r["permit"] for r in baseline["gaps"] if CODE in r["missing_codes"]]
    if len(set(held)) != 19 or len(held) != 19 or baseline["profile_sha256"] != digest:
        raise ValueError("Changed Taiwan baseline")
    examples = {"衛署藥製字第011195號": "6", "衛署藥製字第012684號": "0.21"}
    info, records = profile_inputs(db, [*held, *examples])
    stopped = {}
    for record in records:
        p = record["permit"]
        result = book.resolve(record)
        if p in examples:
            material = result["materials"]["glycyrrhiza extract"]
            if (
                material["extract_mg"] != examples[p]
                or material["basis"] != "mL"
                or material["ddi_status"] != "not_assessed"
                or any(
                    material[k] is not None
                    for k in (
                        "glycyrrhizin_mg",
                        "species",
                        "molecular_identity",
                        "extraction_ratio",
                    )
                )
                or any(
                    q["query"]
                    in (
                        LOW_GA_EXTRACT,
                        "glycyrrhizin",
                        "glycyrrhizic acid",
                        "glycyrrhiza extract",
                    )
                    for q in result["interaction_queries"]
                )
            ):
                raise ValueError("Unsupported molecular assignment")
        else:
            rows = [
                c["row"]
                for c in result["components"]
                if c["raw"]["成分代碼"] == CODE
                and c["mapping_status"] == "uncurated_code"
            ]
            if (
                not rows
                or result["mapping"] != "incomplete"
                or result["mechanisms"]
                or result["interaction_queries"]
            ):
                raise ValueError("Lost product stop " + p)
            stopped[p] = rows
    return {
        "batch_sha256": sha256(raw).hexdigest(),
        "ddi_snapshot": graph.snapshot,
        "profile_sha256": digest,
        "snapshot": info["snapshot"],
        "pairs_by_probe": selected,
        "registered_extract_mg_per_ml": examples,
        "product_ddi": "not_assessed",
        "held_rows": stopped,
        "held_count": sum(map(len, stopped.values())),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path)
    parser.add_argument("gaps", type=Path)
    parser.add_argument("--captures", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            replay(args.db, args.gaps, args.captures), ensure_ascii=False, indent=2
        )
    )
