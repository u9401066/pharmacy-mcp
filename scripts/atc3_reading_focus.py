"""Plan one reading pass over reports for names with the same partner shortfall."""

import argparse
import json
import re
import runpy
from collections import Counter
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
S = runpy.run_path(str(Path(__file__).with_name("atc3_publication_status.py")))
ROOT = M["ROOT"]

# Reading hints only. Neither a positive nor a negative match adjudicates a study.
ASSAY = re.compile(r"\b(?:internal standard|analytical standard)\b", re.I)
CONTROL = re.compile(
    r"\b(?:with and without|alone and (?:in combination|with)|in the (?:presence|absence) and (?:absence|presence)|versus (?:a )?placebo|pretreatment with|pretreated with|before and after|separate injections?)\b",
    re.I,
)
EXPOSURE = re.compile(
    r"\b(?:clearance|bioavailability|half.life|pharmacokinetic\w*|AUC\w*|Cmax|area under the (?:plasma |serum )?(?:concentration|curve))\b",
    re.I,
)


def action(item, flagged, notes):
    if flagged or S["flags"](item):
        return "publication_hold"
    if not item.get("abstract"):
        return "retrieve_abstract"
    if notes:
        return "check_existing_note"
    text = item["abstract"]
    if ASSAY.search(text):
        return "check_assay_role"
    control = CONTROL.search(text)
    exposure = EXPOSURE.search(text)
    if control and exposure:
        return "control_and_exposure"
    if control:
        return "control"
    return "exposure" if exposure else "other"


def plan(evidence, names, candidates, articles, pending, access, needed):
    target = {
        n: {
            "seats": sorted(names[n]),
            "partners": sorted(evidence[n]["after"]),
            "pmids": [],
        }
        for n in sorted(names)
        if 3 - len(evidence[n]["after"]) == needed
    }
    records = {}
    for c in candidates:
        pid = c["pmid"]
        focus = sorted(target.keys() & c["pairs"].keys())
        if not focus:
            continue
        if pid in records:
            raise ValueError("Repeated candidate")
        notes = [
            file
            for file, studies in sorted(access.items())
            if pid in studies and set(studies[pid]["searches"]) & set(c["searches"])
        ]
        todo = action(articles[pid], pid in pending, notes)
        records[pid] = {"action": todo, "notes": notes, "focus": focus}
        for n in focus:
            target[n]["pmids"].append(pid)
    return {
        "names": target,
        "reports": records,
        "counts": {
            "names": len(target),
            "reports": len(records),
            "directions": sum(
                len(c["pairs"][n])
                for c in candidates
                for n in c["pairs"]
                if n in target
            ),
            "by_action": dict(
                sorted(Counter(r["action"] for r in records.values()).items())
            ),
        },
    }


def remaining(groups, total, covered):
    """Counts by ranked slot. A candidate is a work item, never evidence."""
    counts = {}
    seen = set()
    for n, group in groups.items():
        entries = group["names"].values()
        slots = [seat for item in entries for seat in item["seats"]]
        if len(set(slots)) != len(slots) or seen.intersection(slots):
            raise ValueError("Repeated seat")
        seen.update(slots)
        counts[n] = {
            "slots": len(slots),
            "no_candidate": sum(
                len(row["seats"]) for row in entries if not row["pmids"]
            ),
        }
    if len(seen) + covered != total:
        raise ValueError("Incomplete shortfall")
    target = (9 * total + 9) // 10
    empty = sum(v["no_candidate"] for v in counts.values())
    return {
        "seats": total,
        "covered": covered,
        "threshold": target,
        "still_needed": max(target - covered, 0),
        "by_shortfall": counts,
        "no_candidate": empty,
        "minimum_new_seat_leads": max(target - (total - empty), 0),
    }


def focus(patch, sweep, status, cache, access_files, needed, extra=()):
    if needed not in (None, 1, 2, 3):
        raise ValueError("Expected one, two or three missing partners")
    frozen, evidence, names = M["verified_cohort"](patch)
    queue = M["read"](sweep)
    scan = M["read"](status)
    if (
        queue["patch_sha256"] != M["sha"](patch)
        or scan["sweep_sha256"] != M["sha"](sweep)
        or queue["through"] != frozen["through"]
        or scan["through"] != queue["through"]
        or scan["scope"] != "publication_status_review_only"
    ):
        raise ValueError("Mismatched study snapshot")
    if S["history"](cache, sweep, list(extra)) != scan:
        raise ValueError("Changed publication status")
    paths = [ROOT / k for k in queue["receipts"]]
    for path in paths:
        if path.parent != ROOT or M["sha"](path) != queue["receipts"][path.name]:
            raise ValueError("Changed search receipt")
    if M["sweep"](patch, cache, paths, split_reviewed=True, challenges=True) != queue:
        raise ValueError("Changed reading queue")
    articles, sources, conflicts, _ = M["pooled_articles"](paths, cache)
    if any(c["pmid"] in conflicts for c in queue["candidates"]):
        raise ValueError("Conflicting article")
    receipt_ids = {M["sha"](p): set(M["read"](p)) for p in paths}
    access = {}
    for path in access_files:
        ledger = M["read"](path)
        ids = receipt_ids.get(ledger["receipts_sha256"])
        if not ids or ledger["scope"] != "review_only" or path.name in access:
            raise ValueError("Unbound or duplicate review")
        for pid, study in ledger["studies"].items():
            if (
                not study["searches"]
                or not set(study["searches"]) <= ids
                or not set(study["searches"])
                <= {s for keys in sources.get(pid, {}).values() for s in keys}
            ):
                raise ValueError("Untraced note")
        access[path.name] = ledger["studies"]

    def select(n):
        return plan(
            evidence, names, queue["candidates"], articles, scan["pending"], access, n
        )

    if needed is None:
        groups = {str(n): select(n) for n in (1, 2, 3)}
        reports = Counter(pid for group in groups.values() for pid in group["reports"])
        if len(reports) != queue["counts"]["candidate_pmids"]:
            raise ValueError("Incomplete reading plan")
        seats = frozen["counts"]["seats"]
        summary = {
            "gap": remaining(groups, seats["n"], seats["after"]["at_least_3"]),
            "groups": groups,
            "unique_pmids": len(reports),
            "shared_pmids": sorted(pid for pid, count in reports.items() if count > 1),
        }
    else:
        summary = select(needed)
    return {
        "scope": "reading_only",
        "credit": False,
        "clinical_transfer": False,
        "through": queue["through"],
        "needed": needed,
        "sweep_sha256": M["sha"](sweep),
        "extra": {p.name: M["sha"](p) for p in extra},
        "status_sha256": M["sha"](status),
        "notes": {p.name: M["sha"](p) for p in access_files},
        **summary,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("patch", "sweep", "status", "cache"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--extra", nargs="*", type=Path, default=[])
    parser.add_argument("--access", nargs="*", type=Path, default=[])
    parser.add_argument(
        "--needed",
        type=int,
        choices=[1, 2, 3],
        help="Omit to group all shortfalls in one pass",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            focus(
                args.patch,
                args.sweep,
                args.status,
                args.cache,
                args.access,
                args.needed,
                args.extra,
            ),
            indent=2,
            ensure_ascii=False,
        )
    )
