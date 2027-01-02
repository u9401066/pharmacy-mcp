"""Bound the work left even if every distinct partner term proves usable."""

import argparse
import json
import runpy
from collections import Counter, defaultdict
from pathlib import Path

V = runpy.run_path(str(Path(__file__).with_name("atc3_variants.py")))
M = V["M"]
D = M["ROOT"]


def gap(records, target, include_variants):
    # Use a slot count, not an estimate of how many new publications are needed.
    costs = []
    for r in records.values():
        partners = set(r["literal"])
        if include_variants:
            partners.update(r["verify_name"])
        costs.extend([max(0, r["needed"] - len(partners))] * len(r["seats"]))
    if not 0 <= target <= len(costs):
        raise ValueError("Impossible denominator")
    return {
        "slots_by_missing_terms": dict(sorted(Counter(map(str, costs)).items())),
        "slots_requiring_new_terms_for_target": max(0, target - costs.count(0)),
        "additional_slot_partner_terms_for_target": sum(sorted(costs)[:target]),
    }


def plan(evidence, seats, sweep, variants, blocked):
    matches = [defaultdict(lambda: defaultdict(set)) for _ in range(2)]
    for row in sweep["candidates"]:
        if row["pmid"] in blocked:
            continue
        for name, pairs in row["pairs"].items():
            for p in pairs:
                matches[0][name][p].add(row["pmid"])
    for pid, row in variants["reports"].items():
        if pid in blocked:
            continue
        for name, link in row["names"].items():
            for p in link["partners"]:
                matches[1][name][p].add(pid)
    records = {}
    for seat, item in sorted(seats.items()):
        n = item["name"]
        after = evidence[n]["after"]
        if item["after"] != len(after):
            raise ValueError("Partner count mismatch")
        if len(after) >= 3:
            continue
        if n not in records:
            excluded = (
                set(after)
                | set(evidence[n]["held"])
                | M["PROGRESS"]["OTHER"]
                | {n.casefold()}
                | V["words"](n).keys()
            )
            records[n] = {
                "seats": [],
                "needed": 3 - len(after),
                "held": evidence[n]["held"],
                **{
                    k: {
                        p: sorted(ids)
                        for p, ids in sorted(index[n].items())
                        if p not in excluded
                    }
                    for k, index in zip(
                        ("literal", "verify_name"), matches, strict=True
                    )
                },
            }
        records[n]["seats"].append(seat)
    return dict(sorted(records.items(), key=lambda kv: (kv[1]["needed"], kv[0])))


def workload(records, target):
    """Count independent slot deficits. Shared studies are reading tasks, not credits."""
    costs = {}
    by_pmid = defaultdict(dict)
    for name, row in records.items():
        need = row["needed"]
        if need not in (1, 2, 3) or not row["seats"]:
            raise ValueError("Invalid slot deficit")
        for seat in row["seats"]:
            if seat in costs:
                raise ValueError("Duplicate seat")
            costs[seat] = need
        if need != 3:
            continue
        for term, ids in row["literal"].items():
            for pid in ids:
                by_pmid[pid].setdefault(name, set()).add(term)
    if not 0 <= target <= len(costs):
        raise ValueError("Impossible workload")
    ordered = sorted(costs.values())[:target]
    grouped = {
        pid: {name: sorted(terms) for name, terms in sorted(hits.items())}
        for pid, hits in sorted(by_pmid.items())
    }
    return {
        "slots_needed": target,
        "slots_by_deficit": dict(sorted(Counter(map(str, costs.values())).items())),
        "minimum_slot_partner_additions": sum(ordered),
        "minimum_zero_slots": ordered.count(3),
        "zero_slots_literal_mentions": sum(
            len(v) for names in grouped.values() for v in names.values()
        ),
        "zero_slots_distinct_pmids": len(grouped),
        "zero_slots_multiple_partners": {
            pid: hits
            for pid, hits in grouped.items()
            if any(len(v) > 1 for v in hits.values())
        },
    }


def report(patch, sweep, status, focus, variants, *, with_workload=False):
    base = M["read"](D / "progress-114.json")
    frozen, q, s, f, v = map(M["read"], (patch, sweep, status, focus, variants))
    if (
        frozen["prior_sha256"] != M["sha"](D / "progress-114.json")
        or q["patch_sha256"] != M["sha"](patch)
        or q["snapshot"] != frozen["snapshot"]
        or q["scope"] != "reading_leads_only"
        or s["scope"] != "publication_status_review_only"
        or f["needed"] is not None
        or any(doc["through"] != frozen["through"] for doc in (q, s, f, v))
        or any(
            doc["credit"] is not False
            or doc["clinical_transfer"] is not False
            or doc["sweep_sha256"] != M["sha"](sweep)
            for doc in (f, v, s)
        )
        or any(
            doc["status_sha256"] != M["sha"](status) or doc["scope"] != "reading_only"
            for doc in (f, v)
        )
    ):
        raise ValueError("Mixed source snapshots")
    seats = base["seats"] | frozen["seats"]
    records = plan(
        base["evidence"] | frozen["evidence"],
        seats,
        q,
        v,
        set(q["conflicts"]) | set(s["pending"]),
    )
    short = sum(len(r["seats"]) for r in records.values())
    total = len(seats)
    target = (total * 9 + 9) // 10
    if (
        total != 459
        or total - short != f["gap"]["covered"]
        or total - short != frozen["counts"]["seats"]["after"]["at_least_3"]
        or target != f["gap"]["threshold"]
    ):
        raise ValueError("Wrong denominator")
    for need, group in f["groups"].items():
        if {n: r["seats"] for n, r in records.items() if r["needed"] == int(need)} != {
            n: r["seats"] for n, r in group["names"].items()
        }:
            raise ValueError("Changed cohort")
    return {
        "scope": "partner_term_shortfall_only",
        "credit": False,
        "clinical_transfer": False,
        "through": frozen["through"],
        "inputs": {
            p.name: M["sha"](p) for p in (patch, sweep, status, focus, variants)
        },
        "seats": total,
        "threshold": target,
        "remaining": short,
        "literal_only": gap(records, max(0, target - total + short), False),
        "including_unverified_names": gap(
            records, max(0, target - total + short), True
        ),
        **(
            {"workload": workload(records, max(0, target - total + short))}
            if with_workload
            else {}
        ),
        "records": records,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("patch", "sweep", "status", "focus", "variants"):
        parser.add_argument(k, type=Path)
    parser.add_argument(
        "--with-workload",
        action="store_true",
        help="Bound seat deficits and group multi-partner literal leads by PMID",
    )
    print(json.dumps(report(**vars(parser.parse_args())), ensure_ascii=False, indent=2))
