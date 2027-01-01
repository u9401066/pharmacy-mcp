"""Group archived abstract leads for review without accepting any clinical claim."""

import argparse
import json
import runpy
from collections import Counter
from pathlib import Path

P = runpy.run_path(str(Path(__file__).with_name("atc3_preflight.py")))
read, sha = P["read"], P["sha"]
REASONS = {
    "direct_review",
    "observational",
    "different_arm",
    "background",
    "not_exposure",
    "nonclinical",
    "confounded",
    "conflicting_sources",
    "sequential",
    "no_control",
}


def groups(queue):
    if (
        queue["scope"] != "reading_leads_only"
        or queue.get("credit")
        or queue.get("clinical_transfer")
    ):
        raise ValueError("Expected uncredited triage")
    rows = {}
    for name, row in queue["records"].items():
        if row["action"] != "read_abstracts":
            continue
        for partner, hits in row["candidates"].items():
            for pid, kind in hits.items():
                if kind == "retrieve_abstract":
                    continue
                if kind not in {"read_title_pair", "read_abstract_pair"}:
                    raise ValueError("Unexpected lead type")
                group = rows.setdefault(name, {}).setdefault(
                    pid,
                    {"seats": row["seats"], "search": row["search"], "partners": []},
                )
                group["partners"].append(partner)
                group["partners"].sort()
    return rows


def selection(queue):
    return {
        "reuse_searches": sorted(
            {r["search"] for papers in groups(queue).values() for r in papers.values()}
        )
    }


def review(queue, preflight, notes):
    if (
        preflight["scope"] != "preflight_only"
        or preflight["credit"]
        or preflight["clinical_transfer"]
        or preflight["through"] != queue["through"]
        or set(preflight["current_sha256"]) != set(selection(queue)["reuse_searches"])
    ):
        raise ValueError("Expected matching archived pages")
    rows = groups(queue)
    if notes.keys() != rows.keys():
        raise ValueError("Missing or extra ingredient")
    counts = Counter()
    for name, papers in rows.items():
        if notes[name].keys() != papers.keys():
            raise ValueError("Missing or extra paper")
        for pid, row in papers.items():
            src = preflight["records"][pid]
            if (
                src["holds"]
                or not src["abstract_sha256"]
                or row["search"] not in src["current"]
            ):
                raise ValueError("Quarantined or missing abstract")
            note = notes[name][pid]
            if (
                set(note)
                != {"abstract_sha256", "partners", "reason", "basis", "next_step"}
                or note["reason"] not in REASONS
                or note["abstract_sha256"] != src["abstract_sha256"]
                or note["partners"] != row["partners"]
                or not note["basis"].strip()
                or not note["next_step"].strip()
            ):
                raise ValueError("Invalid or stale review")
            row.update(note, receipt_sha256=preflight["current_sha256"][row["search"]])
            counts[row["reason"]] += 1
    return {
        "scope": "reading_review_only",
        "credit": False,
        "clinical_transfer": False,
        "through": queue["through"],
        "counts": dict(sorted(counts.items())),
        "records": rows,
    }


def delta(previous, queue, preflight):
    """Reuse only in the same ingredient, arm set, seat, page and abstract context."""
    if (
        previous["scope"] != "reading_review_only"
        or previous["credit"]
        or previous["clinical_transfer"]
    ):
        raise ValueError("Invalid review")
    if (
        preflight["through"] != queue["through"]
        or preflight["scope"] != "preflight_only"
        or preflight["credit"]
        or preflight["clinical_transfer"]
    ):
        raise ValueError("Mixed triage and preflight")
    changes = []
    counts = Counter()
    current = groups(queue)
    for name, papers in current.items():
        for pid, row in papers.items():
            old = previous["records"].get(name, {}).get(pid)
            source = preflight["records"].get(pid)
            if (
                not source
                or source["holds"]
                or not source["abstract_sha256"]
                or row["search"] not in source["current"]
            ):
                state = "hold"
            elif not old:
                state = "new"
            elif (
                old["receipt_sha256"] != preflight["current_sha256"].get(row["search"])
                or old["abstract_sha256"] != source["abstract_sha256"]
                or any(old[key] != v for key, v in row.items())
            ):
                state = "reopen"
            else:
                state = "unchanged"
            counts[state] += 1
            if state != "unchanged":
                changes.append(dict(name=name, pmid=pid, action=state, **row))
    for name, papers in previous["records"].items():
        for pid in papers.keys() - current.get(name, {}).keys():
            counts["left_queue"] += 1
            changes.append({"name": name, "pmid": pid, "action": "left_queue"})
    return {
        "scope": "reading_delta_only",
        "credit": False,
        "clinical_transfer": False,
        "through": queue["through"],
        "counts": dict(sorted(counts.items())),
        "changes": sorted(changes, key=lambda r: (r["name"], r["pmid"])),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("queue", type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--preflight", type=Path)
    parser.add_argument("--previous", type=Path)
    args = parser.parse_args()
    q = read(args.queue)
    if args.previous:
        if not args.cache or not args.preflight:
            parser.error("comparison requires --cache and --preflight")
        result = delta(read(args.previous), q, P["replay"](args.cache, args.preflight))
        result["inputs"] = {
            p.name: sha(p) for p in (args.queue, args.preflight, args.previous)
        }
    else:
        result = selection(q)
    print(json.dumps(result, ensure_ascii=False, indent=2))
