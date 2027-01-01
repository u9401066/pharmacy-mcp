"""Recheck screened articles against later PubMed receipts without adding evidence."""

import argparse
import json
import runpy
from pathlib import Path

B = runpy.run_path(str(Path(__file__).with_name("atc3_reading_batch.py")))
T = B["M"]
D = B["DATA"]
read, sha = T["read"], T["sha"]


def partition(terms, groups):
    expected = {pid for row in terms["priority"].values() for pid in row["check_arm"]}
    decisions = {}
    for key, row in groups.items():
        if (
            not row["pmids"]
            or row["action"] not in {"review_endpoint", "keep_separate", "seek_methods"}
            or not row["basis"].strip()
            or not row["next_step"].strip()
        ):
            raise ValueError("Incomplete abstract screen")
        for pid in row["pmids"]:
            if (
                pid in decisions
                or pid not in expected
                or not terms["reports"][pid]["source"]["abstract_sha256"]
            ):
                raise ValueError("Duplicate or unrelated abstract")
            decisions[pid] = (key, row["action"])
    if decisions.keys() != expected:
        raise ValueError("Missing abstract decision")
    return decisions


def classify(terms, decisions, sources, blocked):
    actions = {}
    for pid, (_, action) in sorted(decisions.items()):
        if pid in blocked:
            action = "quarantine"
        elif pid not in sources:
            action = "outside_batch"
        elif terms["reports"][pid]["source"] != sources[pid]["source"]:
            action = "review_version"
        actions.setdefault(action, []).append(pid)
    return dict(sorted(actions.items()))


def report(terms, notes, receipts, status, cache):
    q, n, r, s = map(read, (terms, notes, receipts, status))
    if (
        n["terms_sha256"] != sha(terms)
        or s["receipt_files"] != [sha(receipts)]
        or (q["scope"], n["scope"], s["scope"])
        != (
            "query_terms_only",
            "abstract_screen_only",
            "publication_status_review_only",
        )
        or any(
            obj["credit"] is not False or obj["clinical_transfer"] is not False
            for obj in (q, n, s)
        )
    ):
        raise ValueError("Mixed receipts")
    reviews = partition(q, n["groups"])
    pub = runpy.run_path(str(Path(__file__).with_name("atc3_publication_status.py")))
    if pub["scan"](cache, [receipts]) != s:
        raise ValueError("Changed publication warnings")
    articles, sources, conflicts, _ = T["pooled_articles"]([receipts], cache)
    hits = {}
    for pid in sorted((set(articles) & reviews.keys()) - set(conflicts)):
        item = articles[pid]
        abstract = item.get("abstract") or ""
        (searches,) = sources[pid].values()
        hits[pid] = {
            "searches": sorted(searches),
            "source": {
                "title_sha256": B["digest"](item["title"]),
                "abstract_sha256": B["digest"](abstract) if abstract else None,
            },
        }
    actions = classify(q, reviews, hits, set(conflicts) | set(s["pending"]))
    return {
        "scope": "repeat_screen_only",
        "credit": False,
        "clinical_transfer": False,
        "inputs": {v.name: sha(v) for v in (terms, notes, receipts, status)},
        "assessed": len(reviews),
        "actions": actions,
        "conflicts": conflicts,
        "matches": hits,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("terms", "notes", "receipts", "status", "cache"):
        parser.add_argument(key, type=Path)
    print(json.dumps(report(**vars(parser.parse_args())), ensure_ascii=False, indent=2))
