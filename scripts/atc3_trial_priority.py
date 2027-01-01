"""Prioritize unread abstracts from a verified methods intake, without scoring pairs."""

import argparse
import hashlib
import json
import re
import runpy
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


def partition(articles, trials, reading):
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
        if tag not in {"protocol", "veterinary", "check_population_and_arms"}:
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


def report(
    cache, sweep, status, receipts, methods, prefix, notes, *, additional_notes=()
):
    inputs = (sweep, status, receipts, methods, notes, *additional_notes)
    if len({path.name for path in inputs}) != len(inputs):
        raise ValueError("Repeated source filename")
    reviewed = merge_reviews((notes, *additional_notes))
    source = read(methods)
    files = [cache / name for name in source["queries"] if Path(name).name == name]
    if source != M["join"](cache, sweep, files):
        raise ValueError("Changed method search")
    trials = M["trial_queue"](source, files, prefix)
    gate, articles = G["collect_with_articles"](cache, sweep, status, receipts)
    checked = M["reconcile"](cache, source, trials["pages"], read(receipts), gate)
    reading = M["reading_pages"](cache, source, checked, gate, reviewed, {})
    return {
        "inputs": {p.name: sha(p) for p in inputs},
        "through": source["through"],
        "prefix": prefix,
        **partition(articles, trials, reading),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "sweep", "status", "receipts", "methods", "notes"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--prefix", required=True)
    parser.add_argument(
        "--additional-notes",
        type=Path,
        action="append",
        default=[],
        help="Add a distinct verified XML review batch and skip those records",
    )
    print(json.dumps(report(**vars(parser.parse_args())), indent=2))
