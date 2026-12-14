"""Replay a bounded PubMed screen. Never transfer PK values between factor Xa inhibitors."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from pharmacy_mcp.domain.models.ddi import DDIFilters
from pharmacy_mcp.infrastructure.providers.ddi import load_graph

AUDIT = (
    Path(__file__).resolve().parents[1]
    / "docs/architecture/audits/ddi-20261214-hypericum.json"
)
PIN = "aa451e34b817292613888b5830a46bf05bc206f949ac88c5135407be48eaf32e"


def load_screen():
    raw = AUDIT.read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("Changed frozen Hypericum screen")
    return json.loads(raw)


def search_delta(prior, live):
    status = live["search_status"]
    hits = live["articles"]
    if (
        live["tool"] != "unified_search"
        or status["state"] != "completed"
        or status["failed_sources"]
        or live["source_metadata"]["pubmed"]["logical_query"]
        != prior["query"].replace("’", "'")
        or live["broadening"]["requested_limit"] != prior["limit"]
        or any(a["source"] != "pubmed" for a in hits)
        or len({a["pmid"] for a in hits}) != len(hits)
    ):
        raise ValueError("Incomparable PubMed search")
    current = [[a["pmid"], a["retrieval"]["tier"]] for a in hits]
    before = dict(prior["ranks"])
    after = dict(current)
    return {
        "changed": prior["ranks"] != current,
        "new": sorted(after.keys() - before.keys()),
        "missing_from_window": sorted(before.keys() - after.keys()),
        "tier_changed": sorted(
            k for k in before.keys() & after.keys() if before[k] != after[k]
        ),
    }


def capture(folder, row):
    # Only filenames from the pinned audit are read.
    raw = (folder / row["source"]["filename"]).read_bytes()
    if sha256(raw).hexdigest() != row["source"]["sha256"]:
        raise ValueError("Changed PubMed response")
    return json.loads(raw)


def replay(screen, folder=None):
    exact = set()
    all_pmids = set()
    for search in screen["searches"]:
        if folder and search_delta(search, capture(folder, search))["changed"]:
            raise ValueError("Changed search window")
        all_pmids.update(dict(search["ranks"]))
        exact.update(k for k, t in search["ranks"] if t == "exact")
    papers = screen["papers"]
    if folder:
        for row in screen["details"]:
            data = capture(folder, row)
            if (
                data["tool"] != "fetch_article_details"
                or [a["pmid"] for a in data["articles"]] != row["pmids"]
            ):
                raise ValueError("Changed PMID list")
            for a in data["articles"]:
                p = papers[a["pmid"]]
                if sha256(a["abstract"].encode()).hexdigest() != p[
                    "abstract_sha256"
                ] or any(
                    a[field] != p[field]
                    for field in ("title", "doi", "year", "publication_types")
                ):
                    raise ValueError("Changed PubMed article")
    graph = load_graph()
    herb = "st. john's wort"
    api, riva = (
        graph.lookup(drug, DDIFilters(partner=herb), 10)
        for drug in ("apixaban", "rivaroxaban")
    )
    (row,) = api["endpoint_scope"]["rows"]
    if (
        load_graph("20261214-z08-psychomotor").snapshot != screen["graph_snapshot"]
        or api["endpoint_scope"]["sha256"] != screen["scope_sha256"]
        or row["claim"] != screen["claim"]
        or row["pair"] != screen["pair"]
        or row["basis"] != "class_warning"
        or api["research"]
        or not api["open_questions"]
        or screen["decision"] != "keep_open"
        or screen["direct_primary_pmids"]
        or any(r["victim"] != "rivaroxaban" for r in screen["context_only"])
        or riva["research"]["32959922"]["abstract_sha256"]
        != papers["32959922"]["abstract_sha256"]
        or set(papers) != exact | {"29411879", "30739325"}
        or not papers.keys() <= all_pmids
        or (len(all_pmids), len(exact), len(papers))
        != (screen["unique_pmids"], screen["exact_unique"], screen["screened"])
    ):
        raise ValueError("Changed research scope or denominator")
    return {
        "unique": len(all_pmids),
        "exact": len(exact),
        "screened": len(papers),
        "checked_captures": folder is not None,
        "decision": screen["decision"],
        "next_step": row["next_step"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--captures",
        type=Path,
        help="Check the original three searches and two detail responses",
    )
    parser.add_argument(
        "--compare",
        type=Path,
        help="Compare a new directory of three searches to the frozen windows",
    )
    args = parser.parse_args()
    screen = load_screen()
    result = replay(screen, args.captures)
    if args.compare:
        result["search_delta"] = [
            search_delta(
                s, json.loads((args.compare / s["source"]["filename"]).read_bytes())
            )
            for s in screen["searches"]
        ]
    print(json.dumps(result, ensure_ascii=False, indent=2))
