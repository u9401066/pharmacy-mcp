"""Group changed reading leads by report while preserving each directed pair."""

import argparse
import hashlib
import json
import runpy
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
DATA = M["ROOT"]


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def group(prior, current, changes):
    if M["reading_changes"](prior, current) != changes:
        raise ValueError("Stale reading delta")
    candidates = {r["pmid"]: r for r in current["candidates"]}
    result = {}
    for row in changes["changes"]:
        if row["after"] is None:
            continue
        pid = row["pmid"]
        c = candidates[pid]
        record = result.setdefault(pid, {"searches": c["searches"], "pairs": []})
        record["pairs"].append({k: v for k, v in row.items() if k != "pmid"})
    return result


def bind(records, receipts, cache):
    """Load only captures behind the changed PMIDs. Preserve multiple sources."""
    pending = {}
    for pid, record in records.items():
        if not record["searches"] or len(set(record["searches"])) != len(
            record["searches"]
        ):
            raise ValueError("Missing or duplicate search")
        for search in record["searches"]:
            pending.setdefault(search, set()).add(pid)
    for filename, expected in receipts.items():
        path = DATA / filename
        if path.name != filename or M["sha"](path) != expected:
            raise ValueError("Changed receipt")
        for receipt in M["read"](path).values():
            if receipt["id"] not in pending:
                continue
            wanted = pending.pop(receipt["id"])
            for article in M["verified_articles"](receipt, cache):
                pid = article["pmid"]
                if pid not in wanted:
                    continue
                wanted.remove(pid)
                row = records[pid]
                abstract = article.get("abstract") or ""
                source = {
                    "title_sha256": digest(article["title"]),
                    "abstract_sha256": digest(abstract) if abstract else None,
                }
                if row.setdefault("source", source) != source:
                    raise ValueError("Publication version changed")
            if wanted:
                raise ValueError("Missing PMID")
    if pending:
        raise ValueError("Missing receipt")


def review(records, notes):
    if notes is None:
        return
    if notes.keys() != records.keys():
        raise ValueError("Incomplete reading batch")
    for pid, record in records.items():
        note = notes[pid]
        if (
            record["source"] != note["source"]
            or record["pairs"] != note["pairs"]
            or record["searches"] != note["searches"]
            or set(note) != set(record) | {"stop", "next_step"}
            or not all(
                isinstance(note[k], str) and note[k].strip()
                for k in ("stop", "next_step")
            )
        ):
            raise ValueError("Review must cover unchanged text and all directed pairs")
        record.update(stop=note["stop"], next_step=note["next_step"])


def batch(prior, current, changes, cache, notes=None):
    sweep = M["read"](current)
    records = group(prior, sweep, M["read"](changes))
    bind(records, sweep["receipts"], cache)
    review(records, notes)
    return {
        "scope": "reading_only",
        "credit": False,
        "clinical_transfer": False,
        "through": sweep["through"],
        "sweep_sha256": M["sha"](current),
        "delta_sha256": M["sha"](changes),
        "counts": {
            "reports": len(records),
            "pairs": sum(len(v["pairs"]) for v in records.values()),
            "missing_abstract": sum(
                not v["source"]["abstract_sha256"] for v in records.values()
            ),
        },
        "records": records,
    }


def crosscheck(work, receipts, access, status, cache):
    """Reuse the review location only. Never inherit an adjudication."""
    ledger = M["read"](access)
    scan = M["read"](status)
    sha = M["sha"](receipts)
    if (
        ledger["receipts_sha256"] != sha
        or scan["receipt_files"] != [sha]
        or ledger["scope"] != "review_only"
        or scan["scope"] != "publication_status_review_only"
    ):
        raise ValueError("Unbound review or publication check")
    selected = work["records"].keys() & ledger["studies"].keys()
    linked = {
        pid: {"searches": ledger["studies"][pid]["searches"]}
        for pid in sorted(selected)
    }
    bind(linked, {receipts.name: sha}, cache)
    for pid, item in linked.items():
        row = work["records"][pid]
        item["pairs"] = row["pairs"]
        item["previous_source"] = row["source"]
        item["action"] = (
            "publication_hold"
            if pid in scan["pending"]
            else "recheck_version"
            if item["source"] != row["source"]
            else "retrieve_abstract"
            if not item["source"]["abstract_sha256"]
            else "read_existing_note"
        )
    return {
        "scope": "reading_only",
        "credit": False,
        "clinical_transfer": False,
        "through": work["through"],
        "sweep_sha256": work["sweep_sha256"],
        "delta_sha256": work["delta_sha256"],
        "access_sha256": M["sha"](access),
        "status_sha256": M["sha"](status),
        "counts": {
            **work["counts"],
            "linked": len(linked),
            "directions": sum(len(r["pairs"]) for r in linked.values()),
        },
        "linked": linked,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("prior", "current", "changes", "cache"):
        parser.add_argument(key, type=Path)
    parser.add_argument(
        "--review",
        type=Path,
        help="Completed reading batch with stop and next_step for each report",
    )
    parser.add_argument(
        "--crosscheck",
        type=Path,
        nargs=3,
        metavar=("RECEIPTS", "ACCESS", "STATUS"),
        help="Match fresh review notes against the changed reading list by PMID and text digests",
    )
    args = parser.parse_args()
    notes = M["read"](args.review)["records"] if args.review else None
    work = batch(args.prior, args.current, args.changes, args.cache, notes)
    if args.crosscheck:
        work = crosscheck(work, *args.crosscheck, args.cache)
    print(
        json.dumps(
            work,
            indent=2,
            ensure_ascii=False,
        )
    )
