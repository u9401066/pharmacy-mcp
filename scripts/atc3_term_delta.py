"""Compare two frozen search-term recoveries without promoting leads to evidence."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def compare(prior, current):
    for snapshot in (prior, current):
        reports = snapshot["reports"]
        if (
            snapshot["scope"] != "query_terms_only"
            or snapshot["credit"] is not False
            or snapshot["clinical_transfer"] is not False
            or snapshot["pmids"] != len(reports)
        ):
            raise ValueError("Expected uncredited term recovery")
    if prior["identity_sha256"] != current["identity_sha256"]:
        raise ValueError("Reconcile the changed identity baseline first")
    old = prior["reports"]
    new = current["reports"]
    records = {}
    unchanged = 0
    for pid, row in sorted(new.items()):
        previous = old.get(pid)
        if previous is None:
            reason = "new_to_recovery"
        elif previous["source"] != row["source"]:
            reason = "verify_source_change"
        elif previous["names"] != row["names"]:
            reason = "verify_changed_leads"
        else:
            unchanged += 1
            continue
        records[pid] = {
            "action": reason,
            "source": row["source"],
            "searches": row["searches"],
            "before": previous["names"] if previous is not None else {},
            "after": row["names"],
        }
    return {
        "scope": "term_reading_delta_only",
        "credit": False,
        "clinical_transfer": False,
        "from": prior["through"],
        "through": current["through"],
        "counts": {
            "unchanged": unchanged,
            "removed": len(old.keys() - new.keys()),
            **dict(sorted(Counter(r["action"] for r in records.values()).items())),
        },
        "removed": sorted(old.keys() - new.keys()),
        "records": records,
    }


def select_pages(delta):
    """Prefer pages covering the most unread reports. Preflight still checks overlap."""
    if (
        delta["scope"] != "term_reading_delta_only"
        or delta["credit"]
        or delta["clinical_transfer"]
    ):
        raise ValueError("Expected an uncredited reading delta")
    remaining = set(delta["records"])
    pages = {}
    for pid, lead in delta["records"].items():
        names = lead["searches"]
        if (
            not isinstance(names, list)
            or not names
            or not all(isinstance(k, str) and k.strip() for k in names)
        ):
            raise ValueError(f"No traceable search for {pid}")
        for name in names:
            pages.setdefault(name, set()).add(pid)
    selected = []
    while remaining:
        best = min(pages, key=lambda k: (-len(pages[k] & remaining), k))
        remaining -= pages.pop(best)
        selected.append(best)
    return {"reuse_searches": selected}


def report(prior, current):
    before, after = prior.read_bytes(), current.read_bytes()
    return {
        "prior_sha256": hashlib.sha256(before).hexdigest(),
        "current_sha256": hashlib.sha256(after).hexdigest(),
        **compare(json.loads(before), json.loads(after)),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prior", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument(
        "--pages", action="store_true", help="Select archived pages for preflight"
    )
    args = parser.parse_args()
    result = report(args.prior, args.current)
    print(
        json.dumps(
            select_pages(result) if args.pages else result, indent=2, ensure_ascii=False
        )
    )
