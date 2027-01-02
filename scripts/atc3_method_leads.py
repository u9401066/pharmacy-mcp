"""Join cached Europe PMC methods hits to PubMed receipts for review only."""

import argparse
import hashlib
import json
import re
import runpy
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

T = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
read, sha = T["read"], T["sha"]


def candidates(raw, *, excluded=None):
    result = raw["r"]
    hits = result["results"]
    if (
        raw["oa"] is not True
        or "METHODS:" not in raw["q"]
        or not 0 < raw["limit"] <= 1000
        or not 0 <= result["hit_count"] == len(hits) <= raw["limit"]
    ):
        raise ValueError("Expected a complete open-access methods search")
    ids = {}
    for hit in hits:
        pid, pmc = hit["pmid"], hit["pmc_id"]
        if (
            excluded is not None
            and pid == pmc == ""
            and hit["_source"] == "europe_pmc"
            and re.fullmatch(r"PPR[1-9][0-9]*", hit.get("_epmc_id", ""))
        ):
            preprint = hit["_epmc_id"]
            if preprint in excluded:
                raise ValueError("Repeated preprint")
            excluded[preprint] = "preprint_without_pmid_or_pmcid"
            continue
        if (
            hit["_source"] != "europe_pmc"
            or not re.fullmatch(r"[1-9]\d*", pid or "")
            or not re.fullmatch(r"PMC[1-9]\d*", pmc or "")
            or pid in ids
            or pmc in ids.values()
        ):
            raise ValueError("Missing or ambiguous article identifier")
        ids[pid] = pmc
    return ids


def join(cache, sweep, files, *, additional=()):
    queries = {}
    target = set()
    for file in files:
        raw = read(file)
        excluded = {}
        ids = candidates(raw, excluded=excluded)
        if file.name in queries:
            raise ValueError("Repeated file")
        queries[file.name] = {
            "sha256": sha(file),
            "query": raw["q"],
            "open_access": True,
            "limit": raw["limit"],
            "pmids": ids,
        }
        if excluded:
            queries[file.name]["excluded"] = excluded
        target.update(ids)
    sources = defaultdict(dict)
    manifests = read(sweep)["receipts"]
    extras = {}
    for path in additional:
        if path.parent.resolve() != sweep.parent.resolve() or path.name in manifests:
            raise ValueError("Unexpected or repeated receipt")
        manifests[path.name] = extras[path.name] = sha(path)
    seen = set()
    for name, digest in manifests.items():
        path = sweep.parent / name
        if path.name != name or sha(path) != digest:
            raise ValueError("Changed receipt")
        for row in read(path).values():
            if name in extras and row["id"] in seen:
                raise ValueError("Repeated page identifier")
            seen.add(row["id"])
            if name not in extras and target.isdisjoint(row["pmids"]):
                continue
            for item in T["verified_articles"](row, cache):
                pid = item["pmid"]
                if pid in target:
                    sources[pid][row["id"]] = item.get("pmc_id")
    owners = defaultdict(set)
    for query in queries.values():
        for pid, pmc in query["pmids"].items():
            owners[pmc].add(pid)
    for pid, pages in sources.items():
        for pmc in pages.values():
            if pmc:
                owners[pmc].add(pid)
    rows = {}
    for pid in sorted(target):
        ids = {q["pmids"][pid] for q in queries.values() if pid in q["pmids"]}
        pages = sources[pid]
        known = ids | {v for v in pages.values() if v}
        action = (
            "hold_identity"
            if len(known) != 1 or any(len(owners[v]) != 1 for v in known)
            else "collect_pubmed"
            if not pages
            else "verify_pmcid"
            if not any(pages.values())
            else "run_preflight"
        )
        rows[pid] = {"action": action, "receipts": pages}
    return {
        "scope": "methods_search_only",
        "credit": False,
        "clinical_transfer": False,
        "through": read(sweep)["through"],
        "sweep_sha256": sha(sweep),
        **({"additional_receipts": extras} if extras else {}),
        "queries": queries,
        "records": rows,
    }


def novel_pages(report, prefix, *, batch_size=20):
    """Partition only previously unseen, unambiguous publications in PMID order."""
    if not re.fullmatch("[a-zA-Z0-9_-]{1,78}", prefix):
        raise ValueError("Invalid page prefix")
    records = report["records"]
    ids = sorted(
        (pid for pid, row in records.items() if row["action"] == "collect_pubmed"),
        key=int,
    )
    if type(batch_size) is not int or not 1 <= batch_size <= 100:
        raise ValueError("Expected a batch size between 1 and 100")
    pages = {}
    pending = []
    length = 0
    for pid in ids:
        width = len(pid) + len("[pmid]")
        if pending and (len(pending) == batch_size or length + 4 + width > 2048):
            pages[f"{prefix}-{len(pages) + 1}"] = pending
            pending, length = [], 0
        length += width + (4 if pending else 0)
        pending.append(pid)
    if pending:
        pages[f"{prefix}-{len(pages) + 1}"] = pending
    known = {name for row in records.values() for name in row["receipts"]}
    if known.intersection(pages):
        raise ValueError("Page name already used")
    if pages:
        plan(report, pages)
    return pages


def _verified_queries(report, files):
    inputs = {p.name: p for p in files}
    if len(inputs) != len(files) or inputs.keys() != report["queries"].keys():
        raise ValueError("Query file set changed")
    for name, query in sorted(report["queries"].items()):
        path = inputs[name]
        if sha(path) != query["sha256"]:
            raise ValueError("Changed query file")
        raw = read(path)
        if raw["q"] != query["query"] or candidates(raw, excluded={}) != query["pmids"]:
            raise ValueError("Changed search")
        yield raw


def trial_queue(report, files, prefix):
    """Batch records with trial tags, preserving protocols and conflicting metadata."""
    novel_pages(report, prefix)
    tags = defaultdict(set)
    for raw in _verified_queries(report, files):
        for hit in raw["r"]["results"]:
            pid = hit["pmid"]
            if pid and report["records"][pid]["action"] == "collect_pubmed":
                tags[pid].add((hit.get("pub_type") or "").strip().casefold())
    if tags.keys() != {
        pid
        for pid, row in report["records"].items()
        if row["action"] == "collect_pubmed"
    }:
        raise ValueError("Missing publication type source")
    groups = defaultdict(list)
    selected = []
    for pid in sorted(tags, key=int):
        values = tags[pid]
        if len(values) != 1:
            groups["conflicting_types"].append(pid)
            continue
        tag = next(iter(values))
        if not re.search(r"\b(?:clinical trial|randomized controlled trial)\b", tag):
            groups["other_or_missing"].append(pid)
            continue
        selected.append(pid)
        if "veterinary" in tag:
            groups["veterinary"].append(pid)
        elif "protocol" in tag:
            groups["protocol"].append(pid)
        else:
            groups["check_population_and_arms"].append(pid)
    pages = {
        f"{prefix}-{i // 20 + 1}": selected[i : i + 20]
        for i in range(0, len(selected), 20)
    }
    if pages:
        plan(report, pages)
    return {
        "scope": "trial_metadata_only",
        "through": report["through"],
        "sweep_sha256": report["sweep_sha256"],
        "sources": {k: v["sha256"] for k, v in sorted(report["queries"].items())},
        "credit": False,
        "clinical_transfer": False,
        "counts": {k: len(v) for k, v in sorted(groups.items())},
        "groups": dict(groups),
        "pages": pages,
    }


def title_queue(report, files, prefix):
    """Order unseen records without using a search hit as exposure evidence."""
    novel_pages(report, prefix)
    titles = defaultdict(set)
    terms = defaultdict(set)
    for raw in _verified_queries(report, files):
        labels = re.findall(r'METHODS:(?:"([^"]+)"|([\w-]+))', raw["q"])
        for hit in raw["r"]["results"]:
            pid = hit["pmid"]
            if not pid or report["records"][pid]["action"] != "collect_pubmed":
                continue
            titles[pid].add(hit.get("title") or "")
            terms[pid].update(a or b for a, b in labels)
    expected = {
        pid
        for pid, row in report["records"].items()
        if row["action"] == "collect_pubmed"
    }
    if titles.keys() != expected:
        raise ValueError("Missing title source")
    groups = defaultdict(list)
    marks = {}
    for pid in sorted(titles, key=int):
        values = titles[pid]
        if len(values) != 1 or not next(iter(values)).strip():
            groups["check_title"].append(pid)
            continue
        title = next(iter(values))
        matches = [
            (m.start(), m.end())
            for label in sorted(terms[pid])
            for m in re.finditer(r"(?<!\w)" + re.escape(label) + r"(?!\w)", title, re.I)
        ]
        cue = re.search(
            r"\b(?:with(?: or| and)? without|plus|co[- ]?administ\w*|concomitant\w*|interactions?|combined|combination|pretreatment|add[- ]on|added to|adjunct\w*|potentiat\w*|influence|supplementation)\b",
            title,
            re.I,
        )
        caution = (
            T["EXPERIMENT"].search(title)
            or T["EXCLUDE"].search(title)
            or re.search(
                r"\b(?:cats?|veterinary|insecticid\w*|fipronil|canine|rhipicephalus|protocol|databases?)\b",
                title,
                re.I,
            )
        )
        bucket = (
            "check_design"
            if caution
            else "term_and_cue"
            if matches and cue
            else "term"
            if matches
            else "cue"
            if cue
            else "other"
        )
        groups[bucket].append(pid)
        if matches:
            marks[pid] = sorted([list(m) for m in set(matches)])
    pages = {}
    bands = {}
    for bucket in (
        "term_and_cue",
        "term",
        "cue",
        "other",
        "check_design",
        "check_title",
    ):
        ids = groups[bucket]
        for i in range(0, len(ids), 20):
            page = f"{prefix}-{len(pages) + 1}"
            bands[page] = bucket
            pages[page] = ids[i : i + 20]
    if pages:
        plan(report, pages)
    if any(
        set(pages).intersection(row["receipts"]) for row in report["records"].values()
    ):
        raise ValueError("Page name already used")
    return {
        "scope": "title_priority_only",
        "credit": False,
        "clinical_transfer": False,
        "through": report["through"],
        "sweep_sha256": report["sweep_sha256"],
        "sources": {k: v["sha256"] for k, v in sorted(report["queries"].items())},
        "counts": {k: len(v) for k, v in sorted(groups.items())},
        "term_offsets": marks,
        "bands": bands,
        "pages": pages,
    }


def combined_queue(report, files, prefix):
    """Reuse trial pages intact. Append only new title leads, never infer exposure."""
    trials = trial_queue(report, files, prefix + "-trial")
    titles = title_queue(report, files, prefix + "-title")
    pages = dict(trials["pages"])
    tagged = {p for ids in pages.values() for p in ids}
    flagged = {
        p
        for k, ids in titles["pages"].items()
        if titles["bands"][k] == "term_and_cue"
        for p in ids
    }
    disputed = set(trials["groups"].get("conflicting_types", []))
    fresh = sorted(flagged - tagged - disputed, key=int)
    for i in range(0, len(fresh), 20):
        pages[f"{prefix}-title-{i // 20 + 1}"] = fresh[i : i + 20]
    if pages:
        plan(report, pages)
    selected = tagged | set(fresh)
    return {
        "scope": "combined_metadata_only",
        "credit": False,
        "clinical_transfer": False,
        "through": trials["through"],
        "sweep_sha256": trials["sweep_sha256"],
        "sources": trials["sources"],
        "trial_counts": trials["counts"],
        "title_counts": titles["counts"],
        "trial_groups": {
            k: v for k, v in trials["groups"].items() if k != "other_or_missing"
        },
        "title_terms": {p: titles["term_offsets"][p] for p in sorted(flagged, key=int)},
        "overlap": sorted(flagged & tagged, key=int),
        "held_title_matches": sorted(flagged & disputed, key=int),
        "added": fresh,
        "deferred": sorted(
            (
                p
                for p, row in report["records"].items()
                if row["action"] == "collect_pubmed" and p not in selected
            ),
            key=int,
        ),
        "pages": pages,
    }


def capture_plan(report, selection):
    """Use a single plan with both ddi_update collect and atc3_progress capture."""
    return [dict(row, name=row["id"], engine="sdk") for row in plan(report, selection)]


def plan(report, selection):
    """Compile selected novel candidates to bounded PubMed Search MCP pages."""
    rows = []
    seen = set()
    for name, ids in selection.items():
        if (
            not re.fullmatch("[a-zA-Z0-9_-]{1,80}", name)
            or not isinstance(ids, list)
            or not 1 <= len(ids) <= 100
        ):
            raise ValueError("Invalid selection")
        for pid in ids:
            if (
                not re.fullmatch("[1-9][0-9]*", pid)
                or pid in seen
                or report["records"].get(pid, {}).get("action") != "collect_pubmed"
            ):
                raise ValueError("Repeated, unknown or held PMID")
            seen.add(pid)
        query = " OR ".join(pid + "[pmid]" for pid in ids)
        if len(query) > 2048:
            raise ValueError("PMID query exceeds 2048 characters")
        rows.append(
            {
                "id": name,
                "q": query,
                "limit": len(ids),
            }
        )
    if not rows:
        raise ValueError("No selection")
    return rows


def reconcile(cache, report, selection, receipts, preflight):
    """Fail closed if a valid-looking response substitutes a different study."""
    checks = {}
    # Receipt-only updates can advance the reading sweep without changing the graph.
    sweeps = [
        digest
        for name, digest in preflight["inputs"].items()
        if re.fullmatch(r"sweep-114-[a-z0-9]+\.json", name)
    ]
    if report["through"] != preflight["through"] or sweeps != [report["sweep_sha256"]]:
        raise ValueError("Changed history")
    if (
        not selection.keys() <= receipts.keys()
        or preflight["current_sha256"].keys() != receipts.keys()
    ):
        raise ValueError("Unexpected PubMed response pages")
    for page in plan(report, selection):
        key = page["id"]
        receipt = receipts[key]
        ids = selection[key]
        if (
            any(receipt[k] != v for k, v in page.items())
            or receipt["engine"] != "sdk"
            or len(receipt["pmids"]) != receipt["total"]
            or sorted(ids) != sorted(receipt["pmids"])
            or receipt["sha256"] != preflight["current_sha256"].get(key)
        ):
            raise ValueError("Unexpected PubMed response")
        for item in T["verified_articles"](receipt, cache):
            pid = item["pmid"]
            pmc = item.get("pmc_id")
            match = {
                q["pmids"][pid] for q in report["queries"].values() if pid in q["pmids"]
            }
            flags = preflight["records"][pid]
            if not pmc or match != {pmc} or key not in flags["current"]:
                raise ValueError("Different article identity")
            checks[pid] = {
                "pmc": pmc,
                "receipt": key,
                "holds": flags["holds"],
                "action": "hold" if flags["holds"] else "inspect_source",
            }
    return {
        "scope": "selected_methods_only",
        "credit": False,
        "clinical_transfer": False,
        "records": checks,
    }


def trace_archive(cache, sweep, report, preflight, notes):
    """Recheck selected historical pages without manufacturing new receipts."""
    if (
        preflight["through"] != report["through"]
        or preflight["inputs"].get(sweep.name) != report["sweep_sha256"]
        or sha(sweep) != report["sweep_sha256"]
        or preflight["counts"]["new_searches"]
    ):
        raise ValueError("Changed archive history")
    records = {}
    for pid, note in notes.items():
        key = note["receipt"]
        candidate = report["records"].get(pid, {})
        source = preflight["records"].get(pid, {})
        if (
            candidate.get("action") != "run_preflight"
            or not candidate["receipts"].get(key)
            or source.get("holds") != []
            or key not in source["current"]
            or not source["abstract_sha256"]
        ):
            raise ValueError("Unverified archived identity")
        records[pid] = {
            "pmc": candidate["receipts"][key],
            "receipt": key,
            "action": "inspect_source",
            "holds": [],
        }
    pending = {v["receipt"] for v in records.values()}
    for name, digest in read(sweep)["receipts"].items():
        path = sweep.parent / name
        if path.name != name or sha(path) != digest:
            raise ValueError("Changed archive manifest")
        for page in read(path).values():
            key = page["id"]
            if key not in pending:
                continue
            if page["sha256"] != preflight["current_sha256"].get(key):
                raise ValueError("Changed archive receipt")
            articles = {a["pmid"]: a for a in T["verified_articles"](page, cache)}
            for pid, entry in records.items():
                if key != entry["receipt"]:
                    continue
                item = articles.get(pid, {})
                if (
                    entry["pmc"] != item.get("pmc_id")
                    or hashlib.sha256((item.get("abstract") or "").encode()).hexdigest()
                    != preflight["records"][pid]["abstract_sha256"]
                ):
                    raise ValueError("Changed archived article")
            pending.remove(key)
    if pending:
        raise ValueError("Missing archived receipt")
    return trace_sources(
        cache, {"scope": "selected_methods_only", "records": records}, notes
    )


def _article(raw, pid, pmc):
    root = ET.fromstring(raw)
    if root.tag == "pmc-articleset":
        articles = root.findall("./article")
        if len(articles) != 1:
            raise ValueError("Expected exactly one PMC article")
        root = articles[0]
    if root.tag != "article":
        raise ValueError("Unexpected PMC document")
    for kind, value in (("pmid", pid), ("pmcid", pmc)):
        nodes = root.findall(f"./front/article-meta/article-id[@pub-id-type='{kind}']")
        if len(nodes) != 1 or nodes[0].text != value:
            raise ValueError("Wrong article")
    return root


def cached_selection(cache, report, prefix):
    """Use a locally captured full text only to prioritize new PubMed receipts."""
    pages = novel_pages(report, prefix)
    matches = defaultdict(set)
    for query in report["queries"].values():
        for pid, pmc in query["pmids"].items():
            matches[pid].add(pmc)
    ready = {}
    for ids in pages.values():
        for pid in ids:
            if len(matches[pid]) != 1:
                raise ValueError("Ambiguous PMC identity")
            pmc = next(iter(matches[pid]))
            if not re.fullmatch(r"PMC[1-9][0-9]*", pmc):
                raise ValueError("Invalid PMCID")
            path = cache / "review" / (pmc + ".xml")
            if not path.is_file():
                continue
            root = _article(path.read_bytes(), pid, pmc)
            if not any(
                "".join(n.itertext()).strip() for n in root.findall("./body//p")
            ):
                raise ValueError("Missing full text")
            ready[pid] = report["records"][pid]
    return novel_pages({**report, "records": ready}, prefix)


# Reading cues only. Differences may reflect distinct arms, estimands or rounding.
_MEDIAN = re.compile(
    r"\bmedian\s+(time to (?:disease )?progression|(?:progression[- ]free|overall) survival(?: time)?)"
    r"(?: for all patients)? (?:was|of) (\d+(?:\.\d+)?)(?: \(range \d+(?:\.\d+)?\s*[-–]\s*\d+(?:\.\d+)?\))? (days?|weeks?|months?|years?)\b",
    re.I,
)
_RATE = re.compile(
    r"(?<![\w.+−-])(\d+(?:\.\d+)?)\s*%\s*\(95\s*%\s*CI\s*[:,]?\s*"
    r"(\d+(?:\.\d+)?)\s*(%?)\s*(?:–|-|to)\s*(\d+(?:\.\d+)?)\s*(%?)\s*\)",
    re.I,
)


def numeric_cues(passages):
    """Locate reported values. No unit imputation or selection of a preferred source."""
    medians = defaultdict(list)
    flags = []
    for locator, text in passages.items():
        for m in _MEDIAN.finditer(text):
            label, value, unit = m.groups()
            endpoint = (
                label.lower()
                .replace("disease ", "")
                .removesuffix(" time")
                .replace("-", " ")
            )
            medians[endpoint, unit.lower().rstrip("s")].append(
                {"location": locator, "span": list(m.span()), "value": value}
            )
        for m in _RATE.finditer(text):
            value, lo, left, hi, right = m.groups()
            point, lower, upper = map(Decimal, (value, lo, hi))
            if left and not right:
                reason = "check_units"
            elif lower > upper:
                reason = "reversed_bounds"
            elif not right and upper <= 1:
                # Both fractions and unmarked percentage points are possible.
                reason = "check_scale" if not lower <= point / 100 <= upper else None
            elif not lower <= point <= upper:
                reason = "check_interval"
            else:
                continue
            if reason:
                flags.append(
                    {
                        "reason": reason,
                        "location": locator,
                        "span": list(m.span()),
                        "percent": value,
                        "lower": lo + left,
                        "upper": hi + right,
                    }
                )
    for (endpoint, unit), items in sorted(medians.items()):
        abstract = {
            Decimal(i["value"]) for i in items if i["location"].startswith("abstract[")
        }
        body = {
            Decimal(i["value"])
            for i in items
            if not i["location"].startswith("abstract[")
        }
        if abstract and body and abstract != body:
            flags.append(
                {
                    "reason": "check_medians",
                    "endpoint": endpoint,
                    "unit": unit,
                    "items": items,
                }
            )
    return flags


def trace_sources(cache, checked, notes, *, numbers=False):
    """Bind non-credit review notes to exact XML paragraphs and numbered rows."""
    if checked.get("scope") != "selected_methods_only" or not notes:
        raise ValueError("Expected reconciled publications and notes")
    records = {}
    for pid, note in sorted(notes.items()):
        row = checked["records"].get(pid)
        if not row or row["holds"] or row["action"] != "inspect_source":
            raise ValueError("Unverified study")
        pmc = row["pmc"]
        if not re.fullmatch(r"PMC[1-9][0-9]*", pmc):
            raise ValueError("Invalid PMCID")
        raw = (cache / "review" / (pmc + ".xml")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != note["xml_sha256"]:
            raise ValueError("Changed full text")
        root = _article(raw, pid, pmc)
        if (
            not all(note[k].strip() for k in ("basis", "limit", "next_step"))
            or not note["locations"]
        ):
            raise ValueError("Incomplete review")
        passages = {}
        for label, indexes in note["locations"].items():
            if label == "body":
                nodes = root.findall("./body//p")
            else:
                # In some JATS exports tables are siblings of the article body.
                floating = label.startswith("floats-group / ")
                path = "./floats-group/table-wrap" if floating else "./body//table-wrap"
                name = label.removeprefix("floats-group / ")
                tables = [
                    t
                    for t in root.findall(path)
                    if name and t.findtext("label", "").strip() == name
                ]
                if len(tables) != 1:
                    raise ValueError("Missing or ambiguous table")
                nodes = tables[0].findall(".//tr")
            if not indexes or len(set(indexes)) != len(indexes):
                raise ValueError("Empty or repeated location")
            for i in indexes:
                if type(i) is not int or not 1 <= i <= len(nodes):
                    raise ValueError("Invalid location")
                text = " ".join(" ".join(nodes[i - 1].itertext()).split())
                if not text:
                    raise ValueError("Empty text")
                passages[f"{label}[{i}]"] = text
        if numbers:
            for i, node in enumerate(root.findall("./front/article-meta/abstract"), 1):
                passages[f"abstract[{i}]"] = " ".join(" ".join(node.itertext()).split())
        records[pid] = {
            **note,
            "pmc": pmc,
            "receipt": row["receipt"],
            "text_sha256": {
                key: hashlib.sha256(value.encode()).hexdigest()
                for key, value in passages.items()
            },
            **({"numeric_cues": numeric_cues(passages)} if numbers else {}),
        }
    return {
        "scope": "numeric_review_only" if numbers else "fulltext_review_only",
        "credit": False,
        "clinical_transfer": False,
        "records": records,
    }


def screen_sources(cache, checked, preflight, plan):
    """Require a disposition for every reconciled article, including holds."""
    if checked.get("scope") != "selected_methods_only" or not checked["records"]:
        raise ValueError("Expected reconciled publications")
    traces = (
        trace_sources(cache, checked, plan["notes"])
        if plan["notes"]
        else {"records": {}}
    )
    rows = {}
    for pid, row in checked["records"].items():
        source = preflight["records"][pid]
        if row["receipt"] not in source["current"] or row["holds"] != source["holds"]:
            raise ValueError("Changed selection")
        rows[pid] = {
            "receipt": row["receipt"],
            "pmc": row["pmc"],
            "abstract_sha256": source["abstract_sha256"],
        }
        if row["holds"]:
            rows[pid].update(state="hold", holds=row["holds"])
        elif pid in traces["records"]:
            rows[pid].update(state="fulltext_review", review=traces["records"][pid])
        elif not source["abstract_sha256"]:
            rows[pid].update(state="missing_abstract")
    categories = {}
    for group, review in plan["groups"].items():
        if (
            not group.strip()
            or not review["pmids"]
            or not review["basis"].strip()
            or not review["next_step"].strip()
        ):
            raise ValueError("Incomplete disposition")
        for pid in review["pmids"]:
            if pid not in rows or "state" in rows[pid]:
                raise ValueError("Unknown or previously assigned report")
            rows[pid].update(state="abstract_screen", group=group)
        categories[group] = {
            "basis": review["basis"],
            "next_step": review["next_step"],
            "count": len(review["pmids"]),
        }
    if not all("state" in row for row in rows.values()):
        raise ValueError("Missing disposition")
    return {
        "scope": "methods_screen_only",
        "credit": False,
        "clinical_transfer": False,
        "counts": dict(Counter(r["state"] for r in rows.values())),
        "categories": categories,
        "records": rows,
    }


def reading_pages(cache, report, checked, preflight, notes, retry):
    """Partition a reconciled selection without calling an unfinished record reviewed."""
    if checked["scope"] != "selected_methods_only" or not checked["records"]:
        raise ValueError("Expected reconciled publications")
    reviewed = trace_sources(cache, checked, notes)["records"] if notes else {}
    groups = defaultdict(list)
    records = {}
    origins = defaultdict(list)
    for key, query in report["queries"].items():
        for pid, pmc in query["pmids"].items():
            if pid in checked["records"]:
                if checked["records"][pid]["pmc"] != pmc:
                    raise ValueError("Changed article")
                origins[pid].append(key)
    if not retry.keys() <= checked["records"].keys():
        raise ValueError("Unknown retry")
    for pid, item in sorted(checked["records"].items()):
        source = preflight["records"][pid]
        if (
            not origins[pid]
            or item["holds"] != source["holds"]
            or item["receipt"] not in source["current"]
        ):
            raise ValueError("Changed selection")
        entry = {
            **item,
            "queries": sorted(origins[pid]),
            "abstract_sha256": source["abstract_sha256"],
        }
        records[pid] = entry
        if pid in retry:
            if (
                pid in reviewed
                or item["holds"]
                or retry[pid].get("pmc") != item["pmc"]
                or not retry[pid].get("reason", "").strip()
                or not retry[pid].get("next_step", "").strip()
            ):
                raise ValueError("Invalid retry")
            entry.update(action="retry_xml", failure=retry[pid])
        elif pid in reviewed:
            entry.update(
                action="fulltext_review", xml_sha256=reviewed[pid]["xml_sha256"]
            )
        elif not item["holds"]:
            action = (
                "read_abstract" if entry["abstract_sha256"] else "retrieve_abstract"
            )
            entry.update(action=action)
            groups[(action, entry["queries"][0])].append(pid)
    pages = [
        {"action": action, "query": key, "pmids": ids[i : i + 20]}
        for (action, key), ids in sorted(groups.items())
        for i in range(0, len(ids), 20)
    ]
    return {
        "scope": "methods_reading_queue",
        "credit": False,
        "clinical_transfer": False,
        "counts": dict(Counter(row["action"] for row in records.values())),
        "pages": pages,
        "records": records,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("sweep", type=Path)
    parser.add_argument("files", type=Path, nargs="+")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--selection", type=Path)
    source.add_argument(
        "--cached-prefix",
        help="Plan only unseen PMIDs with a matching full text in the local review cache",
    )
    source.add_argument(
        "--novel-prefix",
        help="Emit a deterministic selection of unseen PMIDs in groups of up to 20",
    )
    parser.add_argument(
        "--capture-plan",
        action="store_true",
        help="Emit the SDK plan for both collection and receipt capture",
    )
    parser.add_argument(
        "--numbers",
        action="store_true",
        help="Flag selected JATS intervals and median differences for manual review",
    )
    parser.add_argument("--receipts", type=Path)
    parser.add_argument("--preflight", type=Path)
    parser.add_argument(
        "--source-notes",
        type=Path,
        help="Bind reviewed locations in the reconciled XML articles",
    )
    parser.add_argument(
        "--screen-plan",
        type=Path,
        help="Reconcile full text and abstract dispositions against the complete selected batch",
    )
    parser.add_argument(
        "--additional-receipt",
        action="append",
        type=Path,
        default=[],
        help="Include captured pages after the frozen sweep for identity checks only",
    )
    parser.add_argument(
        "--reading-pages",
        action="store_true",
        help="Queue remaining articles by query with separate review, hold and retry states",
    )
    parser.add_argument(
        "--retry-notes", type=Path, help="Document XML failures by PMID and PMCID"
    )
    source.add_argument(
        "--archive-preflight",
        type=Path,
        help="Verify source notes directly against reused PubMed pages in the frozen sweep",
    )
    source.add_argument(
        "--title-prefix",
        help="Group unseen titles by literal methods terms and screening cues, without credit",
    )
    source.add_argument(
        "--trial-prefix",
        help="Batch unseen trial-tagged publications and flag protocols and veterinary records",
    )
    source.add_argument(
        "--combined-prefix",
        help="Reuse trial-tagged pages, then add unseen literal title and coexposure cues",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        help="PMIDs per --novel-prefix page, 1-100 (default 20)",
    )
    args = parser.parse_args()
    if args.batch_size is not None and args.novel_prefix is None:
        parser.error("--batch-size needs --novel-prefix")
    if args.archive_preflight and (
        not args.source_notes
        or args.receipts
        or args.preflight
        or args.additional_receipt
    ):
        parser.error(
            "Archive replay requires source notes and only historical receipts"
        )
    if args.retry_notes and not args.reading_pages:
        parser.error("Retry notes require --reading-pages")
    if args.numbers and (
        not args.source_notes
        or args.reading_pages
        or args.archive_preflight
        or args.screen_plan
    ):
        parser.error("--numbers requires reconciled --source-notes only")
    if args.reading_pages and (
        args.screen_plan or not (args.selection and args.receipts and args.preflight)
    ):
        parser.error("Reading pages require reconciliation without a completed screen")
    if args.screen_plan and (
        args.source_notes or not (args.selection and args.receipts and args.preflight)
    ):
        parser.error(
            "Screen plan requires reconciliation without a separate notes file"
        )
    if args.source_notes and not (
        args.archive_preflight or (args.selection and args.receipts and args.preflight)
    ):
        parser.error("Source notes require reconciliation")
    if args.capture_plan and (not args.selection or args.receipts or args.preflight):
        parser.error("--capture-plan needs a selection without reconciliation options")
    result = join(
        args.cache, args.sweep, args.files, additional=args.additional_receipt
    )
    if args.archive_preflight:
        result = trace_archive(
            args.cache,
            args.sweep,
            result,
            read(args.archive_preflight),
            read(args.source_notes),
        )
    elif args.receipts or args.preflight:
        if not (args.receipts and args.preflight and args.selection):
            parser.error("Reconciliation needs selection, receipts and preflight")
        report = result
        result = reconcile(
            args.cache,
            result,
            read(args.selection),
            read(args.receipts),
            read(args.preflight),
        )
        if args.screen_plan:
            result = screen_sources(
                args.cache, result, read(args.preflight), read(args.screen_plan)
            )
        if args.reading_pages:
            result = reading_pages(
                args.cache,
                report,
                result,
                read(args.preflight),
                read(args.source_notes) if args.source_notes else {},
                read(args.retry_notes) if args.retry_notes else {},
            )
        elif args.source_notes:
            result = trace_sources(
                args.cache, result, read(args.source_notes), numbers=args.numbers
            )
    elif args.cached_prefix is not None:
        result = cached_selection(args.cache, result, args.cached_prefix)
    elif args.combined_prefix is not None:
        result = combined_queue(result, args.files, args.combined_prefix)
    elif args.trial_prefix is not None:
        result = trial_queue(result, args.files, args.trial_prefix)
    elif args.title_prefix is not None:
        result = title_queue(result, args.files, args.title_prefix)
    elif args.novel_prefix is not None:
        result = novel_pages(
            result,
            args.novel_prefix,
            batch_size=20 if args.batch_size is None else args.batch_size,
        )
    elif args.selection:
        planner = capture_plan if args.capture_plan else plan
        result = planner(result, read(args.selection))
    print(json.dumps(result, ensure_ascii=False, indent=2))
