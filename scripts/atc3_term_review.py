"""Bind manual reading decisions to a term delta and its archived search pages."""

import argparse
import json
import runpy
from collections import Counter
from pathlib import Path

PRE = runpy.run_path(str(Path(__file__).with_name("atc3_preflight.py")))
METHODS = runpy.run_path(str(Path(__file__).with_name("atc3_methods.py")))
read, sha = PRE["read"], PRE["sha"]


def sources(delta, gate):
    if (
        delta["scope"] != "term_reading_delta_only"
        or gate["scope"] != "preflight_only"
        or gate["through"] != delta["through"]
        or any(x["credit"] or x["clinical_transfer"] for x in (delta, gate))
    ):
        raise ValueError("Different baseline or unsafe scope")
    records = {}
    for pid, lead in delta["records"].items():
        source = gate["records"][pid]
        common = sorted(set(source["current"]).intersection(lead["searches"]))
        digest = lead["source"]["abstract_sha256"]
        if not common or source["holds"] or source["abstract_sha256"] != digest:
            raise ValueError(f"Unverified source {pid}")
        records[pid] = {"search": common[0], "abstract_sha256": digest}
    return records


def bind(delta, gate, notes):
    records = sources(delta, gate)
    if notes.keys() != records.keys():
        raise ValueError("Expected one decision per changed PMID")
    for pid, source in records.items():
        digest = source["abstract_sha256"]
        note = notes[pid]
        if (
            set(note) != {"action", "reason", "next_step"}
            or note["action"]
            not in {"evaluate", "methods", "retrieve", "separate", "context", "indexed"}
            or not all(isinstance(s, str) and s.strip() for s in note.values())
            or (not digest and note["action"] != "retrieve")
        ):
            raise ValueError(f"Invalid reading decision {pid}")
        records[pid] = {**note, **source}
    return records


def intake(delta, preflight, priority, cache, files=None):
    """Route work once per PMID. Prior notes and receipts never close a decision."""
    gate = PRE["replay"](cache, preflight)
    records = sources(read(delta), gate)
    prior = read(priority)
    if (
        prior["scope"] != "source_review_only"
        or prior["credit"] is not False
        or prior["clinical_transfer"] is not False
        or prior["preflight_sha256"] != sha(preflight)
        or not prior["records"].keys() <= records.keys()
    ):
        raise ValueError("Unrelated priority notes")
    folder = cache / "review"
    if files is None:
        files = [
            path.name
            for path in folder.iterdir()
            if (match := METHODS["CAPTURE"].fullmatch(path.name))
            and match[1] in records
        ]
    if len(files) != len(set(files)):
        raise ValueError("Repeated receipt")
    access = METHODS["cached_responses"](folder, files)
    if not access.keys() <= records.keys():
        raise ValueError("Unrelated receipt")
    for pid, row in records.items():
        previous = prior["records"].get(pid)
        attempts = access.get(pid, [])
        if previous is not None and (
            not row["abstract_sha256"]
            or previous["abstract_sha256"] != row["abstract_sha256"]
            or previous["pages"] != gate["records"][pid]["current"]
            or not previous["basis"].strip()
            or not previous["next_step"].strip()
            or ("capture" in previous and previous["capture"] not in attempts)
        ):
            raise ValueError(f"Stale reading or capture {pid}")
        row["priority_note"] = previous is not None
        row["receipts"] = attempts
        if any(item["state"] == "preview" for item in attempts):
            row["route"] = "verify_content"
        elif not row["abstract_sha256"]:
            row["route"] = "other_access" if attempts else "request_once"
        else:
            row["route"] = "confirm_note" if previous is not None else "read_abstract"
    return {
        "scope": "term_intake_only",
        "through": gate["through"],
        "credit": False,
        "clinical_transfer": False,
        "inputs": {p.name: sha(p) for p in (delta, preflight, priority)},
        "counts": dict(Counter(row["route"] for row in records.values())),
        "records": records,
    }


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
    parser.add_argument(
        "--intake",
        action="store_true",
        help="Pass priority notes in place of review to inventory archived receipts",
    )
    args = parser.parse_args()
    if args.intake:
        print(
            json.dumps(
                intake(args.delta, args.preflight, args.review, args.cache),
                ensure_ascii=False,
                indent=2,
            )
        )
        parser.exit()
    frozen = read(args.review)
    notes, files = decisions(frozen)
    if review(args.delta, args.preflight, notes, args.cache, files) != frozen:
        parser.error("Review differs from local captures")
    print(json.dumps(frozen["counts"], sort_keys=True))
