"""Group changed reading leads by report while preserving each directed pair."""

import argparse
import hashlib
import json
import re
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


# Exact role cues only. A drug might also have been administered in another arm.
# "standared" is retained for PMID 26577375. Bare "is" is not an assay cue.
STANDARD = r"(?:internal|analytical)\s+stand(?:ard|ared)s?"


def assay_roles(abstract, pairs):
    """Return source offsets and names for inspection, never a negative finding."""
    hints = []
    definition = re.search(rf"\b{STANDARD}\s*\((?-i:IS)\)", abstract, re.I)
    for name in sorted({p[k].casefold() for p in pairs for k in ("name", "partner")}):
        term = rf"(?<!\w){re.escape(name)}(?!\w)"
        role = rf"(?:\s+(?:(?:was|is)(?:\s+used)?\s+)?as\s+(?:an?\s+|the\s+)?{STANDARD}\b|\s*\(I\.S\.\))"
        pattern = rf"{term}{role}|\b{STANDARD}\s*\(\s*{term}\s*\)"
        for match in re.finditer(pattern, abstract, re.I):
            hints.append({"term": name, "start": match.start(), "end": match.end()})
        if definition:
            # Only a previously expanded uppercase IS can mark a named standard.
            for match in re.compile(rf"{term}\s+as\s+(?-i:IS)\b", re.I).finditer(
                abstract, definition.end()
            ):
                hints.append({"term": name, "start": match.start(), "end": match.end()})
    return hints


def bind(records, receipts, cache, *, mark_assays=False):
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
                if mark_assays and "assay_hints" not in row:
                    row["assay_hints"] = assay_roles(abstract, row["pairs"])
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


def bind_assay_source(row, source):
    """A verified capture may have an abstract that preflight deliberately hides."""
    if not source or not set(row["searches"]).intersection(source["current"]):
        raise ValueError("Unbound assay source")
    if source["holds"]:
        if source["action"] != "quarantine" or source["abstract_sha256"] is not None:
            raise ValueError("Invalid quarantine")
        # bind() already verified every raw page and checked version agreement.
        # Keep the directions and receipt links, suppress all text-derived hints.
        row["source"]["abstract_sha256"] = None
        row["assay_hints"] = []
    elif (
        source["action"] == "quarantine"
        or row["source"]["abstract_sha256"] != source["abstract_sha256"]
    ):
        raise ValueError("Unbound assay source")
    row["holds"] = source["holds"]


def batch(prior, current, changes, cache, notes=None, *, assay_preflight=None):
    sweep = M["read"](current)
    records = group(prior, sweep, M["read"](changes))
    bind(records, sweep["receipts"], cache, mark_assays=assay_preflight is not None)
    review(records, notes)
    result = {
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

    if assay_preflight is not None:
        gate = runpy.run_path(str(Path(__file__).with_name("atc3_preflight.py")))
        report = gate["replay"](cache, assay_preflight)
        if (
            report["through"] != sweep["through"]
            or report["inputs"].get(current.name) != result["sweep_sha256"]
        ):
            raise ValueError("Unbound preflight")
        result["preflight_sha256"] = M["sha"](assay_preflight)
        for pid, row in records.items():
            source = report["records"].get(pid)
            bind_assay_source(row, source)
        if held := sum(bool(row["holds"]) for row in records.values()):
            result["counts"]["publication_holds"] = held
        result["counts"]["assay_reports"] = sum(
            bool(r["assay_hints"]) for r in records.values()
        )
    return result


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
    parser.add_argument(
        "--assay-roles",
        type=Path,
        metavar="PREFLIGHT",
        help="Locate named internal standards in changed abstracts and retain every lead and hold",
    )
    args = parser.parse_args()
    if args.assay_roles and (args.review or args.crosscheck):
        parser.error("--assay-roles produces reading hints only")
    notes = M["read"](args.review)["records"] if args.review else None
    work = batch(
        args.prior,
        args.current,
        args.changes,
        args.cache,
        notes,
        assay_preflight=args.assay_roles,
    )
    if args.crosscheck:
        work = crosscheck(work, *args.crosscheck, args.cache)
    print(
        json.dumps(
            work,
            indent=2,
            ensure_ascii=False,
        )
    )
