"""Local PubMed discovery and append-only curation. Never auto-promote a hit."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import html
import importlib
import json
import math
import os
import re
import runpy
import xml.etree.ElementTree as ET
from collections import Counter
from copy import deepcopy
from datetime import date
from pathlib import Path
from typing import Any

ENGINE = "PubMed Search MCP 0.12.0 / PubMed"
ALIASES = {
    "aluminum and magnesium hydroxide": "(antacid[tiab] OR hydroxide[tiab])",
    "st. john's wort": """(hypericum[tiab] OR "john's wort"[tiab] OR hyperforin[tiab])""",
    "rifampin": "(rifampin[tiab] OR rifampicin[tiab])",
    "cyclosporine": "(cyclosporine[tiab] OR ciclosporin[tiab])",
    "heparin": "(heparin[tiab] OR unfractionated[tiab])",
}


def write(path: Path, data: Any) -> None:
    content = (
        json.dumps(data, ensure_ascii=False, indent=2, default=str, allow_nan=False)
        + "\n"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8") as out:
        out.write(content)


def audit(through: str | None = None) -> dict:
    from pharmacy_mcp.infrastructure.providers.ddi import load_graph

    graph = load_graph(through)
    records = {}
    for claim in graph.reports["claims"]:
        key = tuple(sorted(claim["pair"]))
        entry = records.setdefault(
            key,
            {
                "pair": key,
                "pmids": set(),
                "relations": set(),
                "signals": set(),
                "claims": 0,
            },
        )
        entry["claims"] += 1
        for study in claim.get("studies", []):
            entry["pmids"].add(study["pmid"])
            entry["relations"].add(study["relation"])
        for signal in claim.get("signals", []):
            entry["signals"].add(signal["kind"])
        if claim.get("trace"):
            entry["latest_search"] = claim["trace"][-1]
    for entry in records.values():
        for field in ("pmids", "relations", "signals"):
            entry[field] = sorted(entry[field])
    rows = [records[k] for k in sorted(records)]
    return {
        "snapshot": graph.snapshot,
        "observed": graph.reports["retrieved_on"],
        "pairs": len(rows),
        "claims": len(graph.reports["claims"]),
        "papers": len(graph.reports["research"]),
        "linked_pairs": sum(bool(r["pmids"]) for r in rows),
        "pairs_by_relation": Counter(k for r in rows for k in r["relations"]),
        "pairs_by_signal": Counter(k for r in rows for k in r["signals"]),
        "records": rows,
    }


def diff(before: dict, after: dict) -> dict:
    def index(data: dict) -> dict:
        records = {tuple(sorted(r["pair"])): r for r in data["records"]}
        if len(records) != len(data["records"]) or len(records) != data["pairs"]:
            raise ValueError("Invalid pair denominator")
        return records

    left, right = index(before), index(after)
    if not left.keys() <= right.keys():
        raise ValueError("Missing baseline pairs")
    for pair, r in left.items():
        previous = r.get("latest_search", {}).get("follow_up")
        current = right[pair].get("latest_search", {}).get("follow_up")
        if previous and (not current or previous["scope"] != current["scope"]):
            raise ValueError("Open question lost or reclassified without adjudication")
        if any(
            set(r[field]) - set(right[pair][field])
            for field in ("signals", "pmids", "relations")
        ):
            raise ValueError("Evidence lost from baseline")
    return {
        "from": before["snapshot"],
        "to": after["snapshot"],
        "fixed_pairs": len(left),
        "linked_before": sum(bool(r["pmids"]) for r in left.values()),
        "linked_after_on_baseline": sum(bool(right[k]["pmids"]) for k in left),
        "added_pairs": sorted(right.keys() - left.keys()),
        "added_pmids": sorted(
            {p for r in right.values() for p in r["pmids"]}
            - {p for r in left.values() for p in r["pmids"]}
        ),
        "unlinked": [k for k, r in right.items() if not r["pmids"]],
        "open": [
            {"pair": k, **r["latest_search"]["follow_up"]}
            for k, r in right.items()
            if r.get("latest_search", {}).get("follow_up")
        ],
        "signals": [k for k, r in right.items() if r["signals"]],
    }


def review_queue(through: str | None = None) -> dict:
    """Oldest search first within each scope. Hits are never scored as findings."""
    state = audit(through)
    pending = []
    for item in state["records"]:
        last = item.get("latest_search", {})
        if not (follow := last.get("follow_up")):
            continue
        pending.append(
            {
                "pair": item["pair"],
                **follow,
                "observed": last["observed"],
                "batch": last["batch"],
                "search_ids": last["searches"],
                "linked_pmids": item["pmids"],
                "excluded_or_uncertain_leads": last["lead_pmids"],
                "relations": item["relations"],
                "signals": item["signals"],
            }
        )
    pending.sort(key=lambda row: (row["scope"], row["observed"], row["pair"]))
    return {
        "snapshot": state["snapshot"],
        "pairs": state["pairs"],
        "counts": Counter(row["scope"] for row in pending),
        "pending": pending,
    }


def _follow_up_row(graph, item):
    """Pair queries supply later evidence outside the append-only PMID history."""
    from pharmacy_mcp.domain.models.ddi import DDIFilters

    a, b = item["pair"]
    page = graph.lookup(a, DDIFilters(partner=b), 50)
    other = graph.lookup(b, DDIFilters(partner=a), 50)
    if (
        any(
            p["snapshot"] != graph.snapshot
            or any(sorted(c["pair"]) != item["pair"] for c in p["claims"])
            for p in (page, other)
        )
        or page["truncated"]
        or other["truncated"]
        or len(page["open_questions"]) != 1
        or any(
            page[k] != other[k]
            for k in (
                "open_questions",
                "uncertainty",
                "regulatory_reviews",
                "case_reports",
                "pk_tables",
                "endpoint_scope",
            )
        )
        or any(
            sorted({s["pmid"] for c in p["claims"] for s in c.get("studies", [])})
            != item["linked_pmids"]
            for p in (page, other)
        )
    ):
        raise ValueError("Incomplete or asymmetric DDI follow-up")
    question = page["open_questions"][0]
    if (
        any(
            question[k] != item[k]
            for k in ("pair", "batch", "observed", "scope", "reason", "next_step")
        )
        or item["scope"] == "signal"
        and page["uncertainty"] != "unresolved"
    ):
        raise ValueError("Changed question or lost conflict")
    actions = []
    if bool(question.get("regulatory_update")) != bool(page["regulatory_reviews"]):
        raise ValueError("Missing regulatory follow-up")
    if update := question.get("regulatory_update"):
        (review,) = page["regulatory_reviews"]
        actions.append(
            {
                "source": "regulatory_review",
                **update,
                "url": review["url"],
                "sha256": review["document_sha256"],
                "trials": [
                    {"trial": t["trial_id"], "locator": t["locator"]}
                    for t in review["trials"]
                ],
            }
        )
    if update := question.get("scope_update"):
        evidence = page["endpoint_scope"]
        actions.append(
            {
                "source": "endpoint_scope",
                **update,
                "references": list(evidence["sources"].values()),
            }
        )
    for update, case in zip(
        question.get("case_updates", []), page["case_reports"], strict=True
    ):
        if update["doi"] != case["doi"]:
            raise ValueError("Unrelated case")
        actions.append({"source": "case_report", **update, "reference": case["pdf"]})
    if tables := page["pk_tables"]:
        for row in tables["rows"]:
            if (
                row["pmid"] not in item["linked_pmids"]
                or sorted([row["target"], row["coexposure"]]) != item["pair"]
            ):
                raise ValueError("Unrelated PK table")
            actions.append(
                {
                    "source": "pk_table",
                    "reference": tables["studies"][row["pmid"]]["source"],
                    **{
                        k: row[k]
                        for k in ("pmid", "locator", "remaining", "stop", "next_step")
                    },
                }
            )
    if not actions:
        actions.append(
            {
                "source": "search_history",
                "remaining": item["reason"],
                "next_step": item["next_step"],
            }
        )
    if any(
        not a["next_step"] or not (a.get("remaining") or a.get("stop")) for a in actions
    ):
        raise ValueError("Missing follow-up limits")
    return {
        "pair": item["pair"],
        "scope": item["scope"],
        "uncertainty": page["uncertainty"],
        "linked_pmids": item["linked_pmids"],
        "signals": item["signals"],
        "actions": actions,
    }


def follow_up(path: Path) -> dict:
    """Reject a stale queue, then annotate every pending pair without closing any."""
    from pharmacy_mcp.infrastructure.providers.ddi import load_graph

    raw = path.read_bytes()
    queue = json.loads(raw)
    if queue != json.loads(json.dumps(review_queue())):
        raise ValueError("Regenerate the DDI review queue")
    graph = load_graph()
    rows = [_follow_up_row(graph, item) for item in queue["pending"]]
    return {
        "queue_sha256": hashlib.sha256(raw).hexdigest(),
        "snapshot": graph.snapshot,
        "regulatory_sha256": graph.regulatory_sha256,
        "scope_sha256": graph.scope.sha256,
        "case_sha256": graph.case_sha256,
        "pk_sha256": graph.pk_sha256,
        "pairs": queue["pairs"],
        "counts": queue["counts"],
        "review": "pending_expert_review",
        "actions_by_source": Counter(
            action["source"] for row in rows for action in row["actions"]
        ),
        "pending": rows,
    }


def plan(
    scope: str, since: date | None, limit: int, extra: Path | None = None
) -> list[dict]:
    from pharmacy_mcp.infrastructure.providers.ddi import load_graph

    if not 1 <= limit <= 100 or (since and since > date.today()):
        raise ValueError("Invalid date or search limit")
    claims = load_graph().reports["claims"]
    pairs = {tuple(sorted(c["pair"])) for c in claims}
    if scope == "gaps":
        pairs -= {tuple(sorted(c["pair"])) for c in claims if c.get("studies")}
    if scope == "follow-up":
        pairs = {
            tuple(sorted(c["pair"]))
            for c in claims
            if c.get("trace") and c["trace"][-1].get("follow_up")
        }
    if scope == "signals":
        pairs = {tuple(sorted(c["pair"])) for c in claims if c.get("signals")}
    if extra:
        for row in json.loads(extra.read_text()):
            if (
                not isinstance(row, list)
                or len(row) != 2
                or not all(isinstance(d, str) and d.strip() for d in row)
            ):
                raise ValueError("Expected two public substance names")
            pair = tuple(sorted(d.casefold().strip() for d in row))
            if pair[0] == pair[1]:
                raise ValueError("Duplicate substance")
            pairs.add(pair)
    rows = []
    for pair in sorted(pairs):
        query = " AND ".join(ALIASES.get(d, d + "[tiab]") for d in pair)
        if since:
            query += f" AND {since:%Y/%m/%d}:{date.today():%Y/%m/%d}[edat]"
        code = hashlib.sha256(f"{query}|{limit}".encode()).hexdigest()[:20]
        rows.append({"id": code, "pair": pair, "q": query, "limit": limit})
    return rows


def search_file(cache: Path, code: str) -> Path:
    if not re.fullmatch("[a-zA-Z0-9_-]{1,80}", code):
        raise ValueError("Invalid search id")
    return cache / (code + ".json")


def excludes_human_index(query: str) -> bool:
    """Catch a flat all-animal exclusion on a required Humans MeSH term.

    PubMed expands Animals to descendants, including Humans. Only inspect
    simple terminal exclusions. A nested animal-only filter is different.
    """
    text = " ".join(query.casefold().split())
    field = r"\s*\[(?:mh|mesh|mesh terms)"
    human = r'"?humans?"?' + field + r"(?::noexp)?\]"
    animal = r'"?animals?"?' + field + r"\]"
    required = re.search(r"(?:^| and )" + human + r"(?= and | not )", text)
    if not required:
        return False
    negative = re.search(r" not (?:\(([^()]+)\)|(" + animal + r"))$", text)
    if not negative or negative.start() < required.end():
        return False
    # Do not generalize to alternative branches or nested human subqueries.
    prefix = text[: negative.start()]
    flat = re.sub(r"\([^()]*\)", "()", prefix)
    if " or " in flat or not re.search(r"(?:^| and )" + human + r"(?= and |$)", flat):
        return False
    return any(
        re.fullmatch(animal, part)
        for part in (negative.group(1) or negative.group(2)).split(" or ")
    )


def page_issue(page: dict) -> str | None:
    """Check the requested first page, not the total size of the literature."""
    limit = page["limit"]
    total = page["total"]
    if type(limit) is not int or not 1 <= limit <= 100 or not page["q"].strip():
        raise ValueError("Invalid search")
    if excludes_human_index(page["q"]):
        return "excludes_humans"
    if page["warnings"]:
        return "query_warning"
    if type(total) is not int or total < 0:
        return "unknown_total"
    ids = [str(item["pmid"]) for item in page["items"]]
    if len(ids) != min(limit, total):
        return "incomplete_page"
    if len(set(ids)) != len(ids) or any(
        not re.fullmatch("[1-9][0-9]{0,11}", pid) for pid in ids
    ):
        return "invalid_pmids"
    return None


def prior_studies(reports: dict, *, study_details: bool = False) -> dict:
    """Index every reviewed arm, including evidence withheld from coverage."""
    by_pmid = {}
    for claim in reports["claims"]:
        pair = tuple(sorted(claim["pair"]))
        signals = {s["kind"] for s in claim.get("signals", [])}
        for study in claim.get("studies", []):
            pid = study["pmid"]
            arms = by_pmid.setdefault(pid, {})
            arm = arms.setdefault(pair, {"signals": set(), "findings": []})
            arm["signals"].update(signals)
            if study_details:
                arm["findings"].append(
                    {
                        key: study[key]
                        for key in (
                            "design",
                            "relation",
                            "endpoint",
                            "direction",
                            "locator",
                        )
                        if key in study
                    }
                )
    return {
        pid: {
            "abstract_sha256": reports["research"][pid].get("abstract_sha256"),
            "arms": [
                {
                    "pair": list(pair),
                    "signals": sorted(arm["signals"]),
                    **({"findings": arm["findings"]} if study_details else {}),
                }
                for pair, arm in sorted(pairs.items())
            ],
        }
        for pid, pairs in by_pmid.items()
    }


def intake(
    rows: list[dict],
    cache: Path,
    replacements: list[tuple[str, str]],
    *,
    through: str | None = None,
    study_details: bool = False,
    receipts: dict | None = None,
    emit_receipts: dict | None = None,
) -> tuple[dict, list[dict]]:
    """Partition search captures before review. Never repair a query silently."""
    if study_details and not through:
        raise ValueError("Study details require a frozen --through batch")
    index = {}
    matches = {}
    if through is not None:
        from pharmacy_mcp.infrastructure.providers.ddi import load_graph

        graph = load_graph(through)
        index = prior_studies(graph.reports, study_details=study_details)
    if emit_receipts:
        raise ValueError("Need an empty receipt destination")
    captured = {}
    ready = {}
    excluded = {}
    plan = []
    for row in rows:
        code = row["id"]
        if code in ready or code in excluded:
            raise ValueError("Duplicate search id")
        path = search_file(cache, code)
        query = {k: row[k] for k in ("id", "q", "limit")}
        if not path.exists():
            excluded[code] = {**query, "reason": "missing_capture"}
            continue
        data = path.read_bytes()
        page = json.loads(data)
        if (row["q"], row["limit"]) != (page["q"], page["limit"]):
            raise ValueError("Different query in cache")
        digest = sha(data)
        if issue := page_issue(page):
            excluded[code] = {
                **query,
                "reason": issue,
                "sha256": digest,
                "observed": page["observed"],
                "warnings": page["warnings"],
                "returned": len(page["items"]),
                "total": page["total"],
            }
        else:
            # A PMID match is a reading aid. Keep every query and all other arms.
            for item in page["items"]:
                pid = str(item["pmid"])
                if pid not in index:
                    continue
                match = matches.setdefault(pid, {**index[pid], "captures": {}})
                abstract = item.get("abstract")
                observed = sha(abstract.encode()) if abstract else None
                match["captures"][code] = {
                    "abstract_sha256": observed,
                    "state": "missing_digest"
                    if not observed or not match["abstract_sha256"]
                    else "same_abstract"
                    if observed == match["abstract_sha256"]
                    else "recheck_capture",
                }
            ready[code] = digest
            plan.append({**query, "name": code, "engine": "sdk"})
            captured[code] = {
                **plan[-1],
                "observed": page["observed"],
                "sha256": digest,
                "total": page["total"],
                "pmids": [item["pmid"] for item in page["items"]],
            }
            if receipts is not None and receipts.get(code) != captured[code]:
                raise ValueError(f"Changed search receipt {code}")
    queries = {r["id"]: r["q"] for r in plan}
    for old, new in replacements:
        if (
            old not in excluded
            or new not in ready
            or "replacement" in excluded[old]
            or queries[new] == excluded[old]["q"]
        ):
            raise ValueError("Invalid search replacement")
        excluded[old]["replacement"] = new
    result = {"engine": ENGINE, "ready": ready, "excluded": excluded}
    if through is not None:
        result["prior_studies"] = {
            "through": through,
            "snapshot": graph.snapshot,
            "matches": matches,
        }
    if emit_receipts is not None:
        emit_receipts.update(captured)
    return result, plan


def replay_intake(cache: Path, report: dict, receipts: dict) -> dict:
    """Replay a committed SDK intake in one pass, including rejected searches."""
    excluded = report["excluded"]
    if receipts.keys() != report["ready"].keys() or any(
        row["id"] != key for rows in (receipts, excluded) for key, row in rows.items()
    ):
        raise ValueError("Search IDs differ from intake")
    prior = report.get("prior_studies", {})
    details = any(
        "findings" in arm
        for paper in prior.get("matches", {}).values()
        for arm in paper["arms"]
    )
    replacements = [
        (code, row["replacement"])
        for code, row in excluded.items()
        if "replacement" in row
    ]
    actual, _ = intake(
        [*receipts.values(), *excluded.values()],
        cache,
        replacements,
        through=prior.get("through"),
        study_details=details,
        receipts=receipts,
    )
    if actual != report:
        raise ValueError("Intake replay differs from frozen record")
    return {
        "ready": len(receipts),
        "zero_hits": sum(row["total"] == 0 for row in receipts.values()),
        "excluded": len(excluded),
        "replaced": len(replacements),
        "prior_pmids": len(prior.get("matches", {})),
    }


async def collect(rows: list[dict], cache: Path) -> None:
    from importlib.metadata import version

    # The SDK runs separately from pharmacy_mcp. Match Search.query before
    # spending requests on a plan whose original queries cannot be archived.
    for row in rows:
        if excludes_human_index(row["q"]):
            raise ValueError(f"Animals MeSH excludes Humans: {row['id']}")
        if not row["q"].strip() or len(row["q"]) > 2048 or not 1 <= row["limit"] <= 100:
            raise ValueError(f"Invalid search: {row['id']}")
    if version("pubmed-search-mcp") != "0.12.0":
        raise ValueError("Check SDK version before changing collection engine")
    sdk = importlib.import_module("pubmed_search.api")
    config = sdk.PubMedSearchConfig
    cfg = config(
        email=os.getenv("NCBI_EMAIL", config().email), api_key=os.getenv("NCBI_API_KEY")
    )
    failures = []
    async with sdk.PubMedSearchClient(cfg) as client:
        for row in rows:
            path = search_file(cache, row["id"])
            query, n = row["q"], row["limit"]
            if path.exists():
                hit = json.loads(path.read_text())
                if (hit["q"], hit["limit"]) != (query, n):
                    raise ValueError("Different query in cache")
                continue
            try:
                page = await client.search_pubmed_page(query, limit=n)
                if not page.items and (page.total != 0 or page.warnings):
                    raise ValueError("Ambiguous empty result")
                write(
                    path,
                    {
                        "q": query,
                        "limit": n,
                        "observed": date.today().isoformat(),
                        "items": page.items,
                        "total": page.total,
                        "warnings": page.warnings,
                    },
                )
                print(row["id"], len(page.items), page.total, page.warnings)
            except Exception as exc:
                failures.append((row["id"], type(exc).__name__))
            await asyncio.sleep(0.7)
    if failures:
        raise RuntimeError(f"Retry these searches: {failures}")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def study_access(
    cache: Path,
    receipts: Path,
    tag: str,
    notes: list[dict],
    *,
    also_tags: tuple[str, ...] = (),
) -> dict:
    """Bind human review notes to accepted searches and local get_fulltext responses.

    Only emit provenance. A successful response is not evidence of full text.
    """
    from datetime import UTC, datetime

    def stamp(path: Path) -> str:
        return datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat()

    tags = (tag, *also_tags)
    if (
        not notes
        or len(set(tags)) != len(tags)
        or any(not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", t) for t in tags)
    ):
        raise ValueError("Expected review tag and nonempty study notes")
    raw = receipts.read_bytes()
    by_pmid: dict[str, list[str]] = {}
    used = set()
    for key, row in json.loads(raw).items():
        matches = [t for t in tags if key.startswith(t + "-") and len(key) > len(t) + 1]
        if (
            row["id"] != key
            or len(matches) != 1
            or len(row["pmids"]) != len(set(row["pmids"]))
        ):
            raise ValueError("Mismatched study receipts")
        used.add(matches[0])
        for pid in row["pmids"]:
            by_pmid.setdefault(pid, []).append(key)
    if used != set(tags):
        raise ValueError("Missing receipt group")
    studies: dict[str, dict] = {}
    for note in notes:
        required = {"pmid", "basis", "next_step"}
        if set(note) not in (required, required | {"pmc"}) or any(
            not isinstance(v, str) or not v.strip() for v in note.values()
        ):
            raise ValueError("Expected PMID, basis and next step with optional PMCID")
        pid = note["pmid"]
        if (
            not re.fullmatch("[1-9][0-9]{0,11}", pid)
            or pid not in by_pmid
            or pid in studies
        ):
            raise ValueError("Invalid, duplicate or untraced PMID")
        path = cache / f"{tag}-full-{pid}.json"
        response = path.read_bytes()
        data = json.loads(response)
        ids = data.get("identifiers") or {}
        if (
            data.get("tool") != "get_fulltext"
            or ids.get("pmid") != pid
            or ids.get("requested") != {"kind": "pmid", "value": pid}
        ):
            raise ValueError("Mismatched get_fulltext response")
        text = (data.get("content") or "").strip()
        access = "unavailable"
        if "not available for public api users" in text.casefold():
            access = "notice"
        elif text and data.get("fulltext_available") is True:
            access = "preview"
        record = {
            "searches": by_pmid[pid],
            "basis": note["basis"],
            "next_step": note["next_step"],
            "response_sha256": sha(response),
            "observed": stamp(path),
            "access": access,
        }
        if pmc := note.get("pmc"):
            if not re.fullmatch("PMC[1-9][0-9]{0,11}", pmc) or ids.get("pmcid") != pmc:
                raise ValueError("Mismatched PMCID")
            xml_path = cache / f"{pmc}.xml"
            xml = xml_path.read_bytes()
            root = ET.fromstring(xml)
            meta = root.findall("./front/article-meta/article-id")

            def identifiers(kind, meta=meta):
                return [a.text for a in meta if a.get("pub-id-type") == kind]

            if (
                root.tag != "article"
                or identifiers("pmid") != [pid]
                or identifiers("pmcid") != [pmc]
                or not any(
                    "".join(p.itertext()).strip() for p in root.findall("./body//p")
                )
            ):
                raise ValueError("Unbound or empty article XML")
            record.update(xml_sha256=sha(xml), pmc=pmc, xml_observed=stamp(xml_path))
        studies[pid] = record
    return {
        "scope": "review_only",
        "receipts_sha256": sha(raw),
        **({"capture_tag": tag, "search_tags": list(tags)} if also_tags else {}),
        "studies": studies,
    }


def trial_visits(raw: bytes, nct: str, titles: list[str]) -> dict:
    """Keep visit-specific means or explicit missing endpoints. Never infer a comparison."""
    record = json.loads(raw)
    protocol = record["protocolSection"]
    if (
        not re.fullmatch(r"NCT[0-9]{8}", nct)
        or protocol["identificationModule"]["nctId"] != nct
        or record.get("hasResults") is not True
        or not titles
        or len(set(titles)) != len(titles)
    ):
        raise ValueError("Unbound registry request")
    posted = protocol["statusModule"]["lastUpdatePostDateStruct"]
    if posted["type"] != "ACTUAL":
        raise ValueError("Unverified registry date")
    rows = record["resultsSection"]["outcomeMeasuresModule"]["outcomeMeasures"]
    outcomes = {}
    for title in titles:
        (result,) = [x for x in rows if x["title"] == title]
        groups = {g["id"]: g["title"] for g in result["groups"]}
        if (
            result["reportingStatus"] != "POSTED"
            or len(groups) < 2
            or len(set(groups.values())) != len(result["groups"])
            or len(groups) != len(result["groups"])
            or not all(groups)
            or not all(groups.values())
        ):
            raise ValueError("Ambiguous trial arms")
        overall = participant_counts(result, groups)
        item = {
            "groups": groups,
            "participants": overall,
            "time_frame": result["timeFrame"],
        }
        outcomes[title] = item
        if not result.get("classes"):
            if (
                any(overall.values())
                or not result.get("populationDescription", "").strip()
            ):
                raise ValueError("Missing results without an explicit empty population")
            item.update(status="not_calculated", reason=result["populationDescription"])
            continue
        if (
            result.get("paramType") != "MEAN"
            or result.get("dispersionType") != "Standard Deviation"
            or not result.get("unitOfMeasure")
        ):
            raise ValueError("Expected means with standard deviations and units")
        visits = {}
        for visit in result["classes"]:
            label = visit["title"]
            counts = participant_counts(visit, groups)
            (category,) = visit["categories"]
            if not label.strip() or label in visits or category.get("title"):
                raise ValueError("Ambiguous visit")
            values = {}
            for cell in category["measurements"]:
                arm = cell["groupId"]
                if (
                    arm not in groups
                    or arm in values
                    or not 0 < counts[arm] <= overall[arm]
                ):
                    raise ValueError("Unbound trial denominator")
                mean, sd = float(cell["value"]), float(cell["spread"])
                if not math.isfinite(mean) or not math.isfinite(sd) or sd < 0:
                    raise ValueError("Invalid trial measurement")
                values[arm] = {"n": counts[arm], "mean": mean, "sd": sd}
            if values.keys() != groups.keys():
                raise ValueError("Missing trial arm")
            visits[label] = values
        item.update(status="descriptive", unit=result["unitOfMeasure"], visits=visits)
    return {
        "scope": "registry_descriptive_only",
        "nct": nct,
        "url": f"https://clinicaltrials.gov/api/v2/studies/{nct}",
        "sha256": sha(raw),
        "posted": date.fromisoformat(posted["date"]).isoformat(),
        "outcomes": outcomes,
    }


def participant_counts(obj, groups):
    (denominator,) = obj.get("denoms", [])
    cells = denominator["counts"]
    if denominator["units"] != "Participants" or any(
        not re.fullmatch(r"[0-9]+", x["value"]) for x in cells
    ):
        raise ValueError("Expected participant denominators")
    counts = {x["groupId"]: int(x["value"]) for x in cells}
    if len(counts) != len(cells) or counts.keys() != groups.keys():
        raise ValueError("Ambiguous participant denominators")
    return counts


def midazolam_table(raw: bytes) -> list[dict]:
    """Check PMC6783597 table 4 independently of the rounded abstract."""
    page = raw.decode()
    marker = 'id="bcp14040-tbl-0004"'
    if (
        page.count(marker) != 1
        or 'name="citation_pmid" content="31222796"' not in page
        or 'name="citation_doi" content="10.1111/bcp.14040"' not in page
    ):
        raise ValueError("Wrong midazolam study or table")
    section = page.split(marker)[1].split("</section>", 1)[0]
    text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", section)).split())
    if not all(
        piece in text
        for piece in (
            "Table 4.",
            "N = 12 12",
            "GMR of midazolam AUC obs",
            "0.003 mg midazolam vs 0.003 mg midazolam (+ 0.1 mg chlorzoxazone) 0.003 mg midazolam vs 0.003 mg midazolam (+ 500 mg chlorzoxazone)",
            "90% confidence interval",
            "without chlorzoxazone served as a control.",
        )
    ):
        raise ValueError("Changed trial denominator, control or formulation")
    match = re.search(
        r"GMR of midazolam AUC obs (\d+\.\d+) \[(\d+\.\d+)–(\d+\.\d+)\] (\d+\.\d+) \[(\d+\.\d+)–(\d+\.\d+)\] P ‐value (\.\d+) <(\.\d+)",
        text,
    )
    if not match:
        raise ValueError("Review AUC observations")
    a, b, c, d, e, f, p, q = match.groups()
    return [
        {
            "coadministered_mg": 0.1,
            "n": 12,
            "result": "no_apparent_change",
            "auc_obs_gmr": float(a),
            "ci90": [float(b), float(c)],
            "p_value": "0" + p,
        },
        {
            "coadministered_mg": 500,
            "n": 12,
            "result": "increase",
            "auc_obs_gmr": float(d),
            "ci90": [float(e), float(f)],
            "p_value": "<0" + q,
            "abstract_auc_fold": 2.0,
        },
    ]


def xml_hash(path: Path, pmid: str, locator: str) -> str:
    raw = path.read_bytes()
    root = ET.fromstring(raw)
    for article in root.iter("article"):
        if (
            article.findtext("./front/article-meta/article-id[@pub-id-type='pmid']")
            != pmid
        ):
            continue
        # Some outcomes are reported only in prose. Accept an exact, unique
        # section path with a nonempty direct paragraph, never a substring.
        if span := re.fullmatch(
            r"(?:RESULTS|Results) / p\[([1-9][0-9]*)(?:-([1-9][0-9]*))?\]", locator
        ):
            first = int(span[1])
            last = int(span[2] or span[1])
            direct = [
                section
                for section in article.findall("./body/sec")
                if section.findtext("title") == locator.split(" / ")[0]
            ]
            if len(direct) == 1:
                paragraphs = direct[0].findall("p")
                if first <= last <= len(paragraphs) and all(
                    "".join(p.itertext()).strip() for p in paragraphs[first - 1 : last]
                ):
                    return sha(raw)
            raise ValueError("Unknown or ambiguous direct results paragraphs")
        if match := re.fullmatch(
            r"((?:[1-9]\d*\. )?Results|RESULTS) / ([^/]+(?: / [^/]+)*) / p\[([1-9][0-9]*)(?:-([1-9][0-9]*))?\]",
            locator,
        ):
            parent, heading, number, end = match.groups()
            sections = [article.find("./body")]
            for name in [parent, *heading.split(" / ")]:
                sections = [
                    child
                    for section in sections
                    if section is not None
                    for child in section.findall("sec")
                    if child.findtext("title") == name
                ]
                if len(sections) != 1:
                    raise ValueError("Unknown or ambiguous results paragraph")
            if sections:
                paragraphs = sections[0].findall("p")
                first, last = int(number), int(end or number)
                if first <= last <= len(paragraphs) and all(
                    "".join(p.itertext()).strip() for p in paragraphs[first - 1 : last]
                ):
                    return sha(raw)
            raise ValueError("Unknown or ambiguous results paragraph")
        # JATS may move tables outside the body. Bind each requested label
        # to a single populated table in this article's own floats group.
        if locator.startswith("floats-group / "):
            labels = locator.removeprefix("floats-group / ").split(", ")
            tables = article.findall("./floats-group/table-wrap")
            if len(set(labels)) != len(labels):
                raise ValueError("Repeated floating table")
            for name in labels:
                matches = [table for table in tables if table.findtext("label") == name]
                if (
                    not re.fullmatch(r"Table [1-9][0-9]*", name)
                    or len(matches) != 1
                    or not any(
                        "".join(cell.itertext()).strip()
                        for cell in matches[0].findall("./table//td")
                    )
                ):
                    raise ValueError("Unknown or ambiguous floating table")
            return sha(raw)
        if span := re.fullmatch(
            r"(Table [1-9][0-9]*:) / tr\[([1-9][0-9]*)-([1-9][0-9]*)\]", locator
        ):
            tables = [
                t
                for t in article.findall("./body//table-wrap")
                if t.findtext("label", "").strip() == span[1]
            ]
            first, last = int(span[2]), int(span[3])
            rows = tables[0].findall(".//tr") if len(tables) == 1 else []
            if 1 <= first <= last <= len(rows) and all(
                "".join(row.itertext()).strip() for row in rows[first - 1 : last]
            ):
                return sha(raw)
            raise ValueError("Unknown or ambiguous table rows")
        for table in article.findall("./body//table-wrap"):
            label = table.findtext("label", "").strip().rstrip(".")
            if label and re.match(re.escape(label) + r"\b", locator, re.I):
                return sha(raw)
    raise ValueError(f"Unknown PMID or table {pmid} {locator}")


def verify_statin(path, context):
    response = json.loads(path.read_bytes())
    if not response["success"] or response["truncated"]:
        raise ValueError("Truncated statin report")
    article = json.loads(response["content"])
    body = article["content"]
    ids = article["identifiers"]
    if (
        not article["fulltext_available"]
        or ids["pmid"] != "37251310"
        or ids["pmcid"] != context["pmcid"]
        or ids["doi"] != "10.3389/fphar.2023.1165950"
        or sha(body.encode()) != context["content_sha256"]
    ):
        raise ValueError("Changed statin report")
    human = body.split(
        "Effects of VOR on ATO pharmacokinetics in clinical practice", 1
    )[1].split("Effects of VOR on ATO pharmacokinetics in rats", 1)[0]
    if not all(
        x in human
        for x in (
            "3.89-, 1.60-, 2.79-, 10.07-, and 16.89-fold",
            "0 h, 1 h, 2 h, 12 h, and 24 h",
            "74.34%, 33.53%, 55.72%, and 44.30%",
            "47.45%, 55.78%, 45.85%, and 41.62%",
        )
    ):
        raise ValueError("Check human time points and unaligned metabolites")


def verify_psychomotor(path, context):
    """MCP section text has a stable digest independent of session metadata."""
    page = json.loads(path.read_bytes())
    ids = page["identifiers"]
    body = page["content"]
    if (
        not page["fulltext_available"]
        or ids["pmid"] != "21840651"
        or ids["pmcid"] != "PMC3240720"
        or ids["doi"] != "10.1016/j.drugalcdep.2011.07.006"
        or sha(body.encode()) != context["content_sha256"]
        or not all(
            fragment in body
            for fragment in (
                "8 males and 7 females",
                "double-blind, randomized, placebo-controlled",
                "followed 60 min later by",
                "between 30 min after the third capsule",
                "300 min after the third capsule",
                "significant impairment was obtained on ART, the DSST, and the LRT",
                "30 and 60 min after carisoprodol had been ingested were not included",
            )
        )
    ):
        raise ValueError("Wrong psychomotor source or observation window")


def check_warning_receipts(decisions, receipts: Path | None) -> None:
    """Bind human-reviewed warnings to a single product and captured sections."""
    notes = [
        row.signal.taiwan_warning
        for row in decisions
        if row.signal and row.signal.taiwan_warning
    ]
    if not notes and receipts is None:
        return
    if not notes or receipts is None:
        raise ValueError("Expected both TFDA warning and receipt")
    log = json.loads(receipts.read_bytes())
    if (
        log["scope"] != "mentions_only"
        or log["credit"] is not False
        or log["clinical_transfer"] is not False
    ):
        raise ValueError("Expected TFDA screening records")
    for note in notes:
        drug, partner = note.pair
        matching = [
            v
            for v in log["records"].values()
            if v["code"] == note.code
            and v["permit"] == note.permit
            and v["name"].casefold() == drug
        ]
        if len(matching) != 1:
            raise ValueError("Unverified TFDA warning product")
        item = matching[0]
        source = item["source"]
        if (
            source["sha256"] != note.sha256
            or source["observed"] != note.observed
            or source["source"] != f"https://mcp.fda.gov.tw/exportpdf/{note.permit}"
            or any(
                item["sections"][k]["sha256"] != digest
                or partner not in item["sections"][k]["mentions"]
                for k, digest in note.section_sha256.items()
            )
        ):
            raise ValueError("Unverified TFDA warning section")


def pack(
    cache: Path,
    review: Path,
    output: Path,
    conditions: Path | None = None,
    warning_receipts: Path | None = None,
    preflight: Path | None = None,
    add_on_reviews: Path | None = None,
) -> None:
    from pharmacy_mcp.domain.models.ddi_batch import EvidenceBatch, apply_batch
    from pharmacy_mcp.infrastructure.providers.ddi import load_graph

    if output.exists():
        raise FileExistsError(output)
    decisions = [
        json.loads(line) for line in review.read_text().splitlines() if line.strip()
    ]
    gate = runpy.run_path(str(Path(__file__).with_name("atc3_preflight.py")))
    if preflight is None:
        for decision in decisions:
            gate["check_name_holds"](decision)
    else:
        report = gate["replay"](cache.parent, preflight)
        for decision in decisions:
            gate["check_selection"](report, decision)
        for code in {k for row in decisions for k in row["searches"]}:
            if (
                sha(search_file(cache, code).read_bytes())
                != report["current_sha256"][code]
            ):
                raise ValueError("Changed selected capture")
    searches = {}
    papers = {}
    results = {}
    for row in decisions:
        hits = {}
        for code in row["searches"]:
            if code not in results:
                raw = json.loads(search_file(cache, code).read_text())
                if issue := page_issue(raw):
                    raise ValueError(f"Review search {code}: {issue}")
                results[code] = {str(i["pmid"]): i for i in raw["items"]}
                searches[code] = {
                    "query": raw["q"],
                    "observed": raw["observed"],
                    "limit": raw["limit"],
                    "pmids": list(results[code]),
                    "total": raw["total"],
                    "warnings": raw["warnings"],
                }
            for pid, article in results[code].items():
                prior = hits.setdefault(pid, article)
                if prior is not article and any(
                    prior.get(k) != article.get(k)
                    for k in (
                        "abstract",
                        "title",
                        "publication_types",
                        "doi",
                        "pmc_id",
                        "year",
                    )
                ):
                    raise ValueError(f"Conflicting PubMed captures for {pid}")
        for f in row["findings"]:
            pmid = f["pmid"]
            item = hits[pmid]
            if re.search(
                r"\bcase reports?\b", str(item["publication_types"]), re.I
            ) and (
                f.get("design") != "case_report" or f.get("relation") != "case_signal"
            ):
                raise ValueError(f"Case report {pmid} requires a case signal")
            if not item["abstract"] or re.search(
                "review|retract|preprint|meta-analysis|expression of concern",
                str(item["publication_types"]),
                re.I,
            ):
                raise ValueError(f"Check primary article {pmid}")
            paper = {
                "pmid": pmid,
                "title": item["title"],
                "year": str(item["year"]),
                "doi": item.get("doi") or None,
                "abstract_sha256": sha(item["abstract"].encode()),
                "pmcid": item.get("pmc_id") or None,
            }
            previous = papers.setdefault(pmid, paper.copy())
            if any(previous[k] != v for k, v in paper.items()):
                raise ValueError(f"Conflicting metadata for {pmid}")
            if statin := f.get("statin_time_course"):
                verify_statin(cache.parent / "PMC10213937.json", statin)
            if context := f.get("psychomotor_context"):
                verify_psychomotor(cache.parent / "PMC3240720.json", context)
            if source_pdf := f.pop("publisher_pdf", None):
                if not re.fullmatch(r"[0-9]+", pmid):
                    raise ValueError("Invalid publisher PDF identifier")
                pdf = (cache.parent / "review" / f"{pmid}.pdf").read_bytes()
                if not pdf.startswith(b"%PDF") or sha(pdf) != source_pdf["sha256"]:
                    raise ValueError("Changed publisher PDF")
                papers[pmid]["publisher_pdf"] = source_pdf
            elif proof := f.get("silodosin_safety"):
                pdf = (cache.parent / "review" / "s46-38041752.pdf").read_bytes()
                if not pdf.startswith(b"%PDF") or sha(pdf) != proof["sha256"]:
                    raise ValueError("Changed publisher PDF")
            elif f.get("oral_auc_strata"):
                if (
                    pmid != "31222796"
                    or paper["pmcid"] != "PMC6783597"
                    or f["locator"] != "Table 4, AUCobs and abstract"
                    or "increased 2-fold" not in item["abstract"]
                ):
                    raise ValueError("Unverified midazolam source")
                body = (cache.parent / "PMC6783597.html").read_bytes()
                if f["oral_auc_strata"] != midazolam_table(body):
                    raise ValueError("AUC values differ from table 4")
                papers[pmid]["html_sha256"] = sha(body)
            elif doc := f.pop("pmc_file", None):
                if not re.fullmatch("PMC[0-9]+", doc) or doc != paper["pmcid"]:
                    raise ValueError("Wrong PMC file")
                papers[pmid]["xml_sha256"] = xml_hash(
                    cache.parent / (doc + ".xml"), pmid, f["locator"]
                )
            elif f.get("locator", "abstract") != "abstract":
                raise ValueError("Missing checked source file")
    batch = EvidenceBatch.model_validate(
        {
            "version": "ddi-batch/1",
            "batch_id": output.stem,
            "observed": max(s["observed"] for s in searches.values()),
            "engine": ENGINE,
            "searches": searches,
            "papers": papers,
            "decisions": decisions,
            "conditions": json.loads(conditions.read_text()) if conditions else [],
            "add_on_reviews": json.loads(add_on_reviews.read_text())
            if add_on_reviews
            else [],
        }
    )
    from pharmacy_mcp.domain.models.ddi import DDIGraph
    from pharmacy_mcp.infrastructure.storage.tw_profile_archive import ddi_batch_names

    if (
        output.suffix != ".json"
        or "ddi_batches/" + output.name <= ddi_batch_names()[-1]
    ):
        raise ValueError("Batch filename must sort after existing batches")
    graph = load_graph()
    # An exact claim takes precedence over a reviewed spelling at query time.
    # Reject shadowing here and let the curator verify the indexed ingredient.
    for decision in batch.decisions:
        for name in decision.pair:
            if alias := graph.reviewed_name(name.casefold()):
                target = alias.get("target") or alias["registered"]
                raise ValueError(f"Reviewed alias {name} would shadow {target}")
    check_warning_receipts(batch.decisions, warning_receipts)
    candidate = deepcopy(graph.reports)
    apply_batch(candidate, batch)
    DDIGraph.index_crossovers(candidate)
    write(output, batch.model_dump(mode="json", exclude_defaults=True))
    print(len(searches), "searches,", len(papers), "papers,", len(decisions), "pairs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    actions = sub.add_parser(
        "follow-up", help="Bind the current review queue to later sources"
    )
    actions.add_argument("queue", type=Path)
    actions.add_argument("output", type=Path)
    queue = sub.add_parser("review-queue")
    queue.add_argument("output", type=Path)
    queue.add_argument("--through")
    report = sub.add_parser("audit")
    report.add_argument("output", type=Path)
    report.add_argument("--through")
    delta = sub.add_parser("diff")
    for name in ("before", "after", "output"):
        delta.add_argument(name, type=Path)
    p = sub.add_parser("plan")
    p.add_argument("--add-pairs", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument(
        "--scope", choices=["gaps", "signals", "all", "follow-up"], default="gaps"
    )
    p.add_argument("--since", type=date.fromisoformat)
    p.add_argument("--limit", type=int, default=20)
    visits = sub.add_parser(
        "trial-visits",
        help="Extract descriptive means by arm and visit from a ClinicalTrials.gov v2 capture",
    )
    visits.add_argument("capture", type=Path)
    visits.add_argument("nct")
    visits.add_argument("output", type=Path)
    visits.add_argument("--title", action="append", required=True)
    c = sub.add_parser("collect")
    c.add_argument("plan", type=Path)
    c.add_argument("cache", type=Path)
    intake_parser = sub.add_parser(
        "intake", help="Partition SDK pages before preparing evidence"
    )
    intake_parser.add_argument(
        "--through", help="Flag known PMID arms and signals at this frozen graph batch"
    )
    intake_parser.add_argument(
        "--study-details",
        action="store_true",
        help="Include study designs and endpoints for each known arm (requires --through)",
    )
    intake_parser.add_argument("cache", type=Path)
    intake_parser.add_argument("output", type=Path)
    intake_parser.add_argument("plans", nargs="+", type=Path)
    intake_parser.add_argument(
        "--replace",
        action="append",
        nargs=2,
        default=[],
        metavar=("REJECTED_ID", "NEW_ID"),
    )
    intake_parser.add_argument(
        "--ready", type=Path, help="Write accepted queries as an ATC capture plan"
    )
    intake_parser.add_argument(
        "--receipts",
        type=Path,
        help="Write validated SDK receipts alongside intake without rereading the pages",
    )
    replay = sub.add_parser(
        "replay-intake",
        help="Compare local SDK captures to a frozen intake and its receipts offline",
    )
    replay.add_argument("cache", type=Path)
    replay.add_argument("report", type=Path)
    replay.add_argument("receipts", type=Path)
    access = sub.add_parser(
        "study-access",
        help="Index local PubMed Search MCP get_fulltext responses once per reviewed PMID",
    )
    access.add_argument("cache", type=Path)
    access.add_argument("receipts", type=Path)
    access.add_argument("notes", type=Path)
    access.add_argument("output", type=Path)
    access.add_argument("--tag", required=True)
    access.add_argument(
        "--also-tag",
        action="append",
        default=[],
        help="Additional search prefix in the same receipt ledger. Keep one get_fulltext capture per PMID under --tag.",
    )
    b = sub.add_parser("pack")
    b.add_argument("cache", type=Path)
    b.add_argument("review", type=Path)
    b.add_argument(
        "--conditions",
        type=Path,
        help="Reviewed study conditions bound to original source hashes",
    )
    b.add_argument(
        "--warning-receipts",
        type=Path,
        help="Frozen TFDA section scan for manually reviewed warnings",
    )
    b.add_argument(
        "--preflight",
        type=Path,
        help="Replay overlapping PubMed captures and reject unverified or held PMIDs",
    )
    b.add_argument(
        "--add-on-reviews",
        type=Path,
        help="Narrow a source-bound randomized trial to an add-on comparison",
    )
    b.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "review-queue":
        write(args.output, review_queue(args.through))
    elif args.command == "follow-up":
        write(args.output, follow_up(args.queue))
    elif args.command == "audit":
        write(args.output, audit(args.through))
    elif args.command == "diff":
        write(
            args.output,
            diff(
                json.loads(args.before.read_text()), json.loads(args.after.read_text())
            ),
        )
    elif args.command == "plan":
        write(args.output, plan(args.scope, args.since, args.limit, args.add_pairs))
    elif args.command == "intake":
        rows = [row for path in args.plans for row in json.loads(path.read_bytes())]
        if args.study_details and not args.through:
            parser.error("--study-details requires --through")
        outputs = [
            path.resolve()
            for path in (args.output, args.ready, args.receipts)
            if path is not None
        ]
        if len(set(outputs)) != len(outputs) or any(path.exists() for path in outputs):
            parser.error(
                "Need separate unused output paths for intake, --ready and --receipts"
            )
        capture_rows = {}
        report, accepted = intake(
            rows,
            args.cache,
            args.replace,
            through=args.through,
            study_details=args.study_details,
            emit_receipts=capture_rows,
        )
        if args.receipts:
            write(args.receipts, capture_rows)
        write(args.output, report)
        if args.ready:
            write(args.ready, accepted)
        print(len(accepted), "ready,", len(report["excluded"]), "excluded")
    elif args.command == "replay-intake":
        summary = replay_intake(
            args.cache,
            json.loads(args.report.read_bytes()),
            json.loads(args.receipts.read_bytes()),
        )
        print(json.dumps(summary))
    elif args.command == "study-access":
        report = study_access(
            args.cache,
            args.receipts,
            args.tag,
            json.loads(args.notes.read_bytes()),
            also_tags=tuple(args.also_tag),
        )
        write(args.output, report)
        print(
            json.dumps(
                {
                    "studies": len(report["studies"]),
                    "responses": Counter(
                        v["access"] for v in report["studies"].values()
                    ),
                    "xml": sum("xml_sha256" in v for v in report["studies"].values()),
                }
            )
        )
    elif args.command == "trial-visits":
        write(
            args.output, trial_visits(args.capture.read_bytes(), args.nct, args.title)
        )
    elif args.command == "collect":
        asyncio.run(collect(json.loads(args.plan.read_text()), args.cache))
    else:
        pack(
            args.cache,
            args.review,
            args.output,
            args.conditions,
            args.warning_receipts,
            args.preflight,
            args.add_on_reviews,
        )


if __name__ == "__main__":
    main()
