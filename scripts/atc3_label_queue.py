"""Join TFDA leads to published reading queues. No clinical inference or DDI credit."""

import argparse
import json
import re
import runpy
from collections import Counter, defaultdict
from pathlib import Path

L = runpy.run_path(str(Path(__file__).with_name("atc3_label_leads.py")))
T, V, ROOT = L["T"], L["V"], L["ROOT"]

ACTIONS = {
    "pdf_needs_review": "check_pdf_permit_and_section",
    "no_information": "seek_independent_study",
    "check_sections": "locate_interaction_section",
    "check_permit": "verify_permit",
    "check_redirect": "verify_redirect",
    "retry": "retry_capture",
}


def compare(old, new):
    for doc in (old, new):
        if (
            doc["scope"] != "section_7_reading_only"
            or doc["credit"] is not False
            or doc["clinical_transfer"] is not False
            or not doc["remaining"] == doc["selected"] == len(doc["records"])
        ):
            raise ValueError("Expected complete research-only queue")
    if old["identity_sha256"] != new["identity_sha256"]:
        raise ValueError("Changed product baseline")
    a, b = old["records"], new["records"]
    return {
        "from": old["through"],
        "removed": sorted(a.keys() - b.keys()),
        "added": sorted(b.keys() - a.keys()),
        "changed": {
            k: [
                field
                for field in sorted(a[k].keys() | b[k].keys())
                if a[k].get(field) != b[k].get(field)
            ]
            for k in sorted(a.keys() & b.keys())
            if a[k] != b[k]
        },
        "unchanged": sum(a[k] == b[k] for k in a.keys() & b.keys()),
    }


def articles(sweep, status, variants):
    blocked = set(sweep["conflicts"]) | set(status["pending"])
    index = defaultdict(dict)
    for row in sweep["candidates"]:
        pid = row["pmid"]
        if pid in blocked:
            continue
        for name, pairs in row["pairs"].items():
            for partner, kind in pairs.items():
                index[name, partner][pid] = [kind, "literal", row["searches"]]
    for pid, row in variants["reports"].items():
        if pid in blocked:
            continue
        for name, match in row["names"].items():
            for partner, kind in match["partners"].items():
                index[name, partner].setdefault(
                    pid, [kind, match["kind"], row["searches"]]
                )
    return index


def route(records, index):
    schedule = {}
    counts = Counter()
    for seat, r in records.items():
        tasks = set()
        candidates = {}
        if not r["captures"]:
            tasks.add("find_permit_link")
        for cap in r["captures"]:
            if cap["status"] != "html_section_7":
                tasks.add(ACTIONS[cap["status"]])
                continue
            if not cap["mentions"]:
                tasks.add("review_unmatched_terms")
            for partner in cap["mentions"]:
                hits = index.get((r["name"], partner), {})
                if not hits:
                    tasks.add("check_search_history")
                candidates[partner] = {}
                for pid, (kind, form, ids) in sorted(hits.items()):
                    tasks.add(
                        "retrieve_abstract"
                        if kind == "retrieve_abstract"
                        else "read_abstract"
                    )
                    if form != "literal":
                        tasks.add("verify_study_ingredient")
                    candidates[partner][pid] = {
                        "lead": kind,
                        "name_match": form,
                        "searches": ids,
                    }
        counts.update(tasks)
        schedule[seat] = {
            "tasks": sorted(tasks),
            "partners": dict(sorted(candidates.items())),
        }
    return {"task_seats": dict(sorted(counts.items())), "schedule": schedule}


def build(prior, current, sweep, status, variants):
    old, new, q, s = map(T["read"], (prior, current, sweep, status))
    if (
        q["scope"] != "reading_leads_only"
        or s["scope"] != "publication_status_review_only"
        or s["credit"] is not False
        or variants["scope"] != "reading_only"
        or q["patch_sha256"] != new["patch_sha256"]
        or q["through"] != new["through"]
        or q["through"] != s["through"]
        or q["through"] != variants["through"]
        or s["sweep_sha256"] != T["sha"](sweep)
        or variants["sweep_sha256"] != s["sweep_sha256"]
        or variants["status_sha256"] != T["sha"](status)
        or variants["credit"] is not False
        or variants["clinical_transfer"] is not False
    ):
        raise ValueError("Mixed literature snapshots")
    for doc in (old, new):
        if not re.fullmatch(r"\d{8}-s\d+b", doc["through"]):
            raise ValueError("Unknown study version")
        patch = ROOT / f"progress-114-{doc['through'].split('-')[1]}.json"
        if (
            T["sha"](patch) != doc["patch_sha256"]
            or T["sha"](ROOT / "identity-114.json") != doc["identity_sha256"]
        ):
            raise ValueError("Changed study version")
        current_seats = (
            T["read"](ROOT / "progress-114.json")["seats"] | T["read"](patch)["seats"]
        )
        expected = {
            k: (r["name"], r["example_code"], 3 - r["after"])
            for k, r in current_seats.items()
            if r["after"] < 3
        }
        if expected != {
            k: (r["name"], r["code"], r["needed"]) for k, r in doc["records"].items()
        }:
            raise ValueError("Changed pending seats")
    return {
        "scope": "label_reading_tasks_only",
        "credit": False,
        "clinical_transfer": False,
        "through": new["through"],
        "inputs": {p.name: T["sha"](p) for p in (prior, current, sweep, status)},
        "delta": compare(old, new),
        **route(new["records"], articles(q, s, variants)),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("prior", "current", "patch", "sweep", "status", "cache"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--extra", type=Path, nargs="*", default=[])
    a = parser.parse_args()
    variants = V["report"](a.patch, a.sweep, a.status, a.cache, a.extra)
    print(
        json.dumps(
            build(a.prior, a.current, a.sweep, a.status, variants),
            ensure_ascii=False,
            indent=2,
        )
    )
