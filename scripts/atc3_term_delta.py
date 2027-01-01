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
    args = parser.parse_args()
    print(json.dumps(report(args.prior, args.current), indent=2, ensure_ascii=False))
