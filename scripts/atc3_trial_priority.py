"""Prioritize unread abstracts from a verified methods intake, without scoring pairs."""

import argparse
import hashlib
import json
import re
import runpy
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
M = runpy.run_path(str(HERE / "atc3_method_leads.py"))
G = runpy.run_path(str(HERE / "atc3_preflight.py"))
read, sha = M["read"], M["sha"]
# These markers are reading cues only. A paper can have multiple roles.
CUES = {
    "check_species": r"\b(?:cats?|dogs?|calves|pigs?|canine|feline|veterinary|mice|rats?)\b",
    "check_protocol": r"\b(?:study protocol|trial protocol|will (?:enroll?|include|recruit|randomi[sz]e))\b",
    "check_non_drug_role": r"\b(?:fusion protein|Fc (?:portion|fragment)|internal standard|calcium modulator|excipient|receiver operating characteristic|insecticidal nets?)\b",
    "compare_arms": r"\b(?:with (?:or|and) without|factorial|co[ -]?administ\w*|combination (?:versus|vs)|alone (?:and|or) in combination|pretreatment with|either alone|three[ -]arm|four[ -]arm)\b",
    "check_exposure": r"\b(?:pharmacokinetic\w*|bioavailability|Cmax|clearance|AUC\w*)\b",
}


def classify(item, tag):
    categories = []
    if tag == "protocol":
        categories.append("check_protocol")
    if tag == "veterinary":
        categories.append("check_species")
    markers = {}
    for role, pattern in CUES.items():
        for field in ("title", "abstract"):
            match = re.search(pattern, item.get(field) or "", re.I)
            if match:
                markers[role] = [field, match.start(), match.end()]
                break
    order = [k for k in CUES if k in markers or k in categories]
    return {"priority": order[0] if order else "read_remaining", "cues": markers}


def partition(articles, trials, reading, *, all_novel=False):
    expected = {pid for ids in trials["pages"].values() for pid in ids}
    if expected != articles.keys() or expected != reading["records"].keys():
        raise ValueError("Different trial selection")
    by_pid = {}
    for group, ids in trials["groups"].items():
        for pid in ids:
            if pid in by_pid:
                raise ValueError("Repeated publication type")
            by_pid[pid] = group
    groups = defaultdict(list)
    records = {}
    for pid in sorted(expected, key=int):
        row = reading["records"][pid]
        item = articles[pid]
        action = row["action"]
        if action != "read_abstract":
            groups[action].append(pid)
            continue
        if (
            row["holds"]
            or not item.get("abstract")
            or hashlib.sha256(item["abstract"].encode()).hexdigest()
            != row["abstract_sha256"]
        ):
            raise ValueError("Unverified abstract")
        tag = by_pid[pid]
        if all_novel and tag == "conflicting_types":
            groups["check_publication_types"].append(pid)
            continue
        if tag not in {"protocol", "veterinary", "check_population_and_arms"} and not (
            all_novel and tag == "other_or_missing"
        ):
            raise ValueError("Unknown trial metadata")
        mark = classify(item, tag)
        groups[mark["priority"]].append(pid)
        if mark["cues"]:
            records[pid] = mark["cues"]
    return {
        "scope": "abstract_reading_priority_only",
        "credit": False,
        "clinical_transfer": False,
        "counts": {k: len(v) for k, v in sorted(groups.items())},
        "groups": dict(groups),
        "first_mentions": records,
    }


def merge_reviews(paths):
    reviews = {}
    for path in paths:
        batch = read(path)
        if not batch or reviews.keys() & batch.keys():
            raise ValueError("Empty or overlapping review")
        reviews.update(batch)
    return reviews


def registration_check(cache, reading, articles):
    """Find shared NCT mentions in verified reviews, never pool outcomes."""
    groups = defaultdict(list)
    rows = {}
    for pid, row in sorted(reading["records"].items()):
        if row["action"] != "fulltext_review":
            continue
        pmc = row["pmc"]
        if row["holds"] or not re.fullmatch("PMC[1-9][0-9]*", pmc):
            raise ValueError("Invalid reviewed article")
        raw = (cache / "review" / (pmc + ".xml")).read_bytes()
        # reading_pages already verified XML identity and the reviewed passages.
        if hashlib.sha256(raw).hexdigest() != row["xml_sha256"]:
            raise ValueError("Changed reviewed article")
        root = ET.fromstring(raw)
        if root.tag == "pmc-articleset":
            (root,) = root.findall("article")
        abstract = articles[pid].get("abstract") or ""
        if (hashlib.sha256(abstract.encode()).hexdigest() if abstract else None) != row[
            "abstract_sha256"
        ]:
            raise ValueError("Changed registration abstract")
        texts = {
            "pubmed": [abstract],
            "jats_abstract": [
                " ".join(n.itertext())
                for n in root.findall("./front/article-meta/abstract")
            ],
            "jats_body": [" ".join(n.itertext()) for n in root.findall("./body")],
        }
        ids = {
            section: sorted(
                {
                    m.upper()
                    for text in chunks
                    for m in re.findall(r"\bNCT[0-9]{8}\b", text, re.I)
                }
            )
            for section, chunks in texts.items()
        }
        numbers = set().union(*ids.values())
        if len(numbers) == 1:
            groups[next(iter(numbers))].append(pid)
        rows[pid] = {
            "pmc": pmc,
            "xml_sha256": row["xml_sha256"],
            "mentions": ids,
            "action": "check_multiple"
            if len(numbers) > 1
            else "check_single"
            if numbers
            else "no_literal_nct",
        }
    return {
        "scope": "nct_mentions_only",
        "credit": False,
        "clinical_transfer": False,
        "shared_for_review": {k: v for k, v in sorted(groups.items()) if len(v) > 1},
        "records": rows,
    }


def screen_progress(reading, notes):
    """Keep abstract screening, verified full texts and pending work disjoint."""
    records = reading["records"]
    pending = {k for k, v in records.items() if v["action"] == "read_abstract"}
    for pid, note in notes.items():
        if pid not in pending or records[pid]["holds"]:
            raise ValueError("Not an open abstract")
        row = records[pid]
        if (
            not row["abstract_sha256"]
            or note["abstract_sha256"] != row["abstract_sha256"]
            or note["pmc"] != row["pmc"]
        ):
            raise ValueError("Changed abstract or PMCID")
        if not note["basis"].strip() or not note["next_step"].strip():
            raise ValueError("Missing screening rationale or follow-up")
    return {
        "scope": "abstract_screen_only",
        "credit": False,
        "clinical_transfer": False,
        "screened": sorted(notes, key=int),
        "pending": sorted(pending - notes.keys(), key=int),
    }


def name_index(source, articles, pending):
    """Index literal terms only within their own method query's PMID set."""
    terms = defaultdict(set)
    for query in source["queries"].values():
        names = re.findall(r'\bMETHODS:"([^"]+)"', query["query"])
        for pid in query["pmids"]:
            terms[pid].update(names)
    matches = {}
    others = []
    patterns = {}
    for pid in sorted(pending, key=int):
        hits = {}
        for name in sorted(terms[pid]):
            if name not in patterns:
                patterns[name] = re.compile(
                    r"(?<!\w)" + re.escape(name) + r"(?!\w)", re.I
                )
            for field in ("title", "abstract"):
                if m := patterns[name].search(articles[pid].get(field) or ""):
                    hits[name] = [field, m.start(), m.end()]
                    break
        if hits:
            matches[pid] = hits
        else:
            others.append(pid)
    return {
        "scope": "pending_reading_only",
        "credit": False,
        "clinical_transfer": False,
        "first_mentions": matches,
        "no_literal_match": others,
    }


def apply_screen(cache, checked, gate, pending, plan, receipt_digest):
    """Check a manually selected sub-batch against its exact receipt and open ledger."""
    if plan["receipts_sha256"] != receipt_digest:
        raise ValueError("Changed screening receipts")
    selected = set(plan["notes"])
    for group in plan["groups"].values():
        selected.update(group["pmids"])
    if not selected or not selected <= pending:
        raise ValueError("Not a pending selection")
    subset = {
        **checked,
        "records": {pid: checked["records"][pid] for pid in sorted(selected, key=int)},
    }
    return M["screen_sources"](cache, subset, gate, plan)


def pending_pages(reading, pending):
    """Keep original query/page boundaries when handing off unfinished reviews."""
    pages = []
    seen = set()
    for number, page in enumerate(reading["pages"], 1):
        if page["action"] != "read_abstract":
            continue
        remaining = {}
        for pid in page["pmids"]:
            if pid not in pending:
                continue
            item = reading["records"][pid]
            if (
                pid in seen
                or item["holds"]
                or item["action"] != "read_abstract"
                or page["query"] not in item["queries"]
            ):
                raise ValueError("Invalid pending assignment")
            seen.add(pid)
            remaining[pid] = item["pmc"]
        if remaining:
            pages.append(
                {"original_page": number, "query": page["query"], "studies": remaining}
            )
    if seen != pending:
        raise ValueError("Unassigned pending receipt")
    return pages


def report(
    cache,
    sweep,
    status,
    receipts,
    methods,
    prefix,
    notes,
    *,
    additional_notes=(),
    check_registrations=False,
    index_names=False,
    emit_pending_pages=False,
    screen_plan=(),
    all_novel=False,
    batch_size=20,
    additional_receipt=(),
    abstract_notes=(),
):
    if batch_size != 20 and not all_novel:
        raise ValueError("Custom page size requires all novel records")
    inputs = (
        sweep,
        status,
        receipts,
        methods,
        notes,
        *additional_notes,
        *additional_receipt,
        *abstract_notes,
        *screen_plan,
    )
    if len({path.name for path in inputs}) != len(inputs):
        raise ValueError("Repeated source filename")
    reviewed = merge_reviews((notes, *additional_notes))
    source = read(methods)
    files = [cache / name for name in source["queries"] if Path(name).name == name]
    if source != M["join"](cache, sweep, files, additional=additional_receipt):
        raise ValueError("Changed method search")
    trials = M["trial_queue"](source, files, prefix)
    metadata = {}
    if all_novel:
        # A journal-article tag may hide a factorial trial. Retain the tags,
        # but route the complete selection through the same receipt checks.
        pages = M["novel_pages"](source, prefix, batch_size=batch_size)
        metadata = {
            "selection": "all_novel",
            **({"batch_size": batch_size} if batch_size != 20 else {}),
            "publication_types": trials["groups"],
        }
        trials = {**trials, "pages": pages}
    gate, articles = G["collect_with_articles"](cache, sweep, status, receipts)
    checked = M["reconcile"](cache, source, trials["pages"], read(receipts), gate)
    reading = M["reading_pages"](cache, source, checked, gate, reviewed, {})
    priorities = partition(articles, trials, reading, all_novel=all_novel)
    if abstract_notes or index_names or screen_plan or emit_pending_pages:
        progress = screen_progress(reading, merge_reviews(abstract_notes))
        if abstract_notes:
            metadata["abstract_progress"] = progress
        pending = set(progress["pending"])
        if screen_plan:
            batches = {}
            for path in screen_plan:
                result = apply_screen(
                    cache, checked, gate, pending, read(path), sha(receipts)
                )
                batches[path.name] = result
                pending.difference_update(result["records"])
            metadata["screen_batches"] = batches
            metadata["remaining_pmids"] = sorted(pending, key=int)
        if emit_pending_pages:
            metadata["pending_pages"] = pending_pages(reading, pending)
        if index_names:
            metadata["method_names"] = name_index(source, articles, pending)
    return {
        "inputs": {p.name: sha(p) for p in inputs},
        "through": source["through"],
        "prefix": prefix,
        **metadata,
        **priorities,
        **(
            {"registrations": registration_check(cache, reading, articles)}
            if check_registrations
            else {}
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "sweep", "status", "receipts", "methods", "notes"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--prefix", required=True)
    parser.add_argument(
        "--emit-pending-pages",
        action="store_true",
        help="Keep only open PMID/PMCID pairs under their original numbered reading pages.",
    )
    parser.add_argument(
        "--screen-plan",
        type=Path,
        action="append",
        default=[],
        help="Apply a disjoint manual review of pending abstracts and XML to the original reading queue. Use remaining_pmids for the next batch.",
    )
    parser.add_argument(
        "--index-names",
        action="store_true",
        help="Locate literal METHODS terms in pending titles and abstracts. Retain unmatched reports.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=20,
        help="Match --all-novel collection page size",
    )
    parser.add_argument(
        "--abstract-notes",
        type=Path,
        action="append",
        default=[],
        help="Validate incremental abstract decisions and report remaining PMIDs separately",
    )
    parser.add_argument(
        "--all-novel",
        action="store_true",
        help="Screen every new PMID including reports without a trial tag",
    )
    parser.add_argument(
        "--additional-receipt",
        type=Path,
        action="append",
        default=[],
        help="Exclude already captured pages since the last sweep",
    )
    parser.add_argument(
        "--check-registrations",
        action="store_true",
        help="Compare NCT mentions across PubMed and reviewed JATS abstracts and body text",
    )
    parser.add_argument(
        "--additional-notes",
        type=Path,
        action="append",
        default=[],
        help="Add a distinct verified XML review batch and skip those records",
    )
    print(json.dumps(report(**vars(parser.parse_args())), indent=2))
