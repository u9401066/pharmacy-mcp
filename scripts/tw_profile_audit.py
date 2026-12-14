"""Compare two local TFDA cohorts without exporting source text or candidate facts."""

import argparse
import hashlib
import json
from collections import Counter
from contextlib import closing
from pathlib import Path

from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import (
    _edges,
    connect,
    metadata,
    profile_exports,
)


def state(db):
    info = metadata(db)
    if info["schema"] != "tw-graph/2":
        raise ValueError("Rebuild both graph snapshots with tw-graph/2")
    permits = {r[0] for r in db.execute("SELECT id FROM listed")}
    facts = {
        fid: (permit, kind)
        for fid, permit, kind in db.execute(
            "SELECT id,permit,kind FROM facts WHERE origin='label'"
        )
    }
    return info, permits, facts


def compare(before, after):
    left, old, prior = state(before)
    right, new, current = state(after)

    def count(facts):
        rows = [(permit, kind) for permit, kind in facts.values() if permit in old]
        return {
            "covered": len({p for p, _ in rows}),
            "rows": len(rows),
            "kinds": Counter(k for _, k in rows),
        }

    a = {s["id"]: s["sha256"] for s in left["sources"]}
    b = {s["id"]: s["sha256"] for s in right["sources"]}
    return {
        "from": left["snapshot"],
        "to": right["snapshot"],
        "fixed_listed": len(old),
        "cohort_sha256": hashlib.sha256("\n".join(sorted(old)).encode()).hexdigest(),
        "before": count(prior),
        "after": count(current),
        "newly_listed": len(new - old),
        "no_longer_listed": len(old - new),
        "added_candidate_ids": len(current.keys() - prior),
        "removed_candidate_ids": len(prior.keys() - current),
        "source_changes": sorted(
            i for i in a.keys() | b.keys() if a.get(i) != b.get(i)
        ),
    }


def mapping_summary(db, book):
    # Restrict the candidate set by exact code. Then require the complete product match.
    codes = [code for item in book.ingredients.values() for code in item.names]
    rows = db.execute(
        """SELECT DISTINCT permit FROM lookup JOIN listed ON listed.id=lookup.permit
        WHERE system='ingredient_code' AND value IN (SELECT lower(value) FROM json_each(?))""",
        (json.dumps(codes),),
    )
    counts = Counter()
    exports = profile_exports(metadata(db))
    for (permit,) in rows:
        record = _edges(db, permit)
        facts = [
            json.loads(r[0])
            for r in db.execute(
                "SELECT body FROM facts WHERE permit=? ORDER BY id LIMIT 51", (permit,)
            )
        ]
        counts[
            book.resolve(
                {
                    **record,
                    "formula_exports": exports,
                    "facts": facts[:50],
                    "facts_truncated": len(facts) > 50,
                }
            )["mapping"]
        ] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    book, profile_hash = load_profiles()
    with closing(connect(args.before)) as old, closing(connect(args.after)) as new:
        result = compare(old, new)
        result["profile_sha256"] = profile_hash
        result["listed_with_curated_code"] = mapping_summary(new, book)
    with args.output.open("x", encoding="utf8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
