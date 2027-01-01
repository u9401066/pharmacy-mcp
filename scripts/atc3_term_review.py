"""Bind manual reading decisions to a term delta and its archived search pages."""

import argparse
import json
import runpy
from collections import Counter
from pathlib import Path

PRE = runpy.run_path(str(Path(__file__).with_name("atc3_preflight.py")))
METHODS = runpy.run_path(str(Path(__file__).with_name("atc3_methods.py")))
read, sha = PRE["read"], PRE["sha"]


def bind(delta, gate, notes):
    if (
        delta["scope"] != "term_reading_delta_only"
        or gate["scope"] != "preflight_only"
        or gate["through"] != delta["through"]
        or any(x["credit"] or x["clinical_transfer"] for x in (delta, gate))
    ):
        raise ValueError("Different baseline or unsafe scope")
    if notes.keys() != delta["records"].keys():
        raise ValueError("Expected one decision per changed PMID")
    records = {}
    for pid, lead in delta["records"].items():
        source = gate["records"][pid]
        common = sorted(set(source["current"]).intersection(lead["searches"]))
        digest = lead["source"]["abstract_sha256"]
        if not common or source["holds"] or source["abstract_sha256"] != digest:
            raise ValueError(f"Unverified source {pid}")
        note = notes[pid]
        if (
            set(note) != {"action", "reason", "next_step"}
            or note["action"]
            not in {"evaluate", "methods", "retrieve", "separate", "context", "indexed"}
            or not all(isinstance(s, str) and s.strip() for s in note.values())
            or (not digest and note["action"] != "retrieve")
        ):
            raise ValueError(f"Invalid reading decision {pid}")
        records[pid] = {**note, "search": common[0], "abstract_sha256": digest}
    return records


def review(delta, preflight, notes, cache, files):
    gate = PRE["replay"](cache, preflight)
    records = bind(read(delta), gate, notes)
    access = METHODS["cached_responses"](cache / "review", files)
    if not access.keys() <= records.keys():
        raise ValueError("Unrelated full-text request")
    return {
        "scope": "term_review_only",
        "through": gate["through"],
        "credit": False,
        "clinical_transfer": False,
        "inputs": {p.name: sha(p) for p in (delta, preflight)},
        "counts": dict(Counter(row["action"] for row in records.values())),
        "access": access,
        "records": records,
    }


def decisions(report):
    notes = {
        pid: {key: row[key] for key in ("action", "reason", "next_step")}
        for pid, row in report["records"].items()
    }
    files = [
        request["file"] for group in report["access"].values() for request in group
    ]
    return notes, files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("delta", "preflight", "review", "cache"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    frozen = read(args.review)
    notes, files = decisions(frozen)
    if review(args.delta, args.preflight, notes, args.cache, files) != frozen:
        parser.error("Review differs from local captures")
    print(json.dumps(frozen["counts"], sort_keys=True))
