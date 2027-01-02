"""Reconcile journal supplements with a frozen PMID-based ATC3 cohort."""

import argparse
import hashlib
import json
import math
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
PROGRESS = runpy.run_path(str(ROOT / "scripts/atc3_progress.py"))
BATCH = ROOT / "src/pharmacy_mcp/data/ddi_jstage_20270102.json"


def table_check(rows):
    # Table 5, p. 563. Retain only arm aggregates, never participant records.
    stats = [(5, 11.45, 38.2225), (7, 45.65, 371.0353)]
    row = next(r for r in rows if r["doi"] == "10.5631/jibirin.66.557")
    result = next(r for r in row["observations"] if r["table"] == 5)
    means = [round(total / n, 2) for n, total, _ in stats]
    sd = [round(math.sqrt((sq - total**2 / n) / (n - 1)), 4) for n, total, sq in stats]
    if (
        row["status"] != "held"
        or means != result["mean_ug_g"]
        or sd != result["recalculated_sample_sd"]
        or sd == result["printed_sd"]
        or [n for n, _, _ in stats] != [result["alone_n"], result["combination_n"]]
    ):
        raise ValueError("Recheck Table 5 and any correction before promotion")
    return {
        "doi": row["doi"],
        "table": 5,
        "n_sum_sum_squares": [list(r) for r in stats],
        "means": means,
        "sample_sd": sd,
        "printed_sd": result["printed_sd"],
        "status": "held",
    }


def additional(partners, held, rows, drug):
    """A registry ID is not a second partner. Hold disputed pairs across sources."""
    added = {}
    disputed = set(held)
    for row in rows:
        pair = set(row["pair"])
        if drug not in pair or len(pair) != 2:
            continue
        partner = (pair - {drug}).pop()
        if row["status"] == "held":
            disputed.add(partner)
        if (
            row["status"] == "direct"
            and row["design"] in PROGRESS["DIRECT"]
            and row["relation"] in {"primary_source", "supporting_endpoint"}
            and (
                row["registered_pmid"] is None
                or row.get("source_level") == "crossref_deposited_abstract"
            )
            and partner not in partners
            and row["clinical_transfer"] is False
            and not pair & PROGRESS["OTHER"]
        ):
            added.setdefault(partner, set()).add(row["doi"])
    if disputed.intersection(partners):
        raise ValueError("Resolve a new dispute with a counted partner first")
    return {p: sorted(added[p]) for p in sorted(added.keys() - disputed)}


def report(progress, *, publisher=False, deposit=False):
    bindings = D / "u87-bindings.json"
    inputs = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in [progress, bindings, BATCH]
    }
    triage = runpy.run_path(str(ROOT / "scripts/atc3_triage.py"))
    base, evidence_by_name, _ = triage["verified_cohort"](progress)
    sources = json.loads(bindings.read_bytes())
    rows = json.loads(BATCH.read_bytes())
    if len({r["doi"] for r in rows}) != len(rows) or any(
        any(r[k] != v for k, v in sources[r["doi"]].items()) for r in rows
    ):
        raise ValueError("Duplicate or inconsistent source")
    layers = []
    if publisher or deposit:
        layers.append(("u94", "publisher"))
    if deposit:
        layers.append(("u97", "deposit"))
    for tag, kind in layers:
        mapping = D / f"{tag}-bindings.json"
        batch = BATCH.with_name(f"ddi_{kind}_20270102.json")
        for path in (mapping, batch):
            inputs[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        extra = json.loads(batch.read_bytes())
        bound = json.loads(mapping.read_bytes())
        if (
            {r["doi"] for r in extra} != bound.keys()
            or len({r["doi"].casefold() for r in rows + extra})
            != len(rows) + len(extra)
            or any(any(r[k] != v for k, v in bound[r["doi"]].items()) for r in extra)
        ):
            raise ValueError("Unbound publisher evidence")
        ids = [r["registered_pmid"] for r in rows + extra if r["registered_pmid"]]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate supplemental PMID")
        rows.extend(extra)
    checks = table_check(rows)
    seats = json.loads((D / "progress-114.json").read_bytes())["seats"] | base["seats"]
    if len(seats) != 459 or len({s["name"] for s in seats.values()}) != 436:
        raise ValueError("Different ATC3 denominator")
    changes = {}
    pending = {str(k): [] for k in (1, 2, 3)}
    for code, seat in seats.items():
        name = seat["name"]
        evidence = evidence_by_name[name]
        partners = evidence.get("after", {})
        if len(partners) != seat["after"]:
            raise ValueError("Inconsistent partner count")
        drug = name.casefold()
        link = evidence.get("name_match", {})
        if link.get("basis") == "cancelled_enzyme_insert":
            if (
                link["seat"] != code
                or link["term"] != drug
                or link["code"] != seat["example_code"]
                or link["target"] != "serrapeptase"
                or not link["cancelled"]
            ):
                raise ValueError("Check historical name")
            drug = link["target"]
        added = additional(partners, evidence.get("held", {}), rows, drug)
        count = len(partners) + len(added)
        if added:
            changes[code] = {
                "name": name,
                "prior": partners,
                "added": added,
                "after": count,
                "identity": seat["identity"],
            }
        if count < 3:
            pending[str(3 - count)].append(code)
    before = sum(s["after"] >= 3 for s in seats.values())
    if before != base["counts"]["seats"]["after"]["at_least_3"]:
        raise ValueError("Unexpected baseline coverage")
    after = 459 - sum(map(len, pending.values()))
    return {
        "scope": "ingredient_research_only",
        "clinical_transfer": False,
        "inputs": inputs,
        "through": base["through"],
        "denominator": len(seats),
        "required": 414,
        "prior": before,
        "combined": after,
        "missing_to_target": max(0, 414 - after),
        "changes": changes,
        "needs_partners": pending,
        "excluded": {r["doi"]: r["status"] for r in rows if r["status"] != "direct"},
        "table_check": checks,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("progress", type=Path)
    parser.add_argument("--publisher", action="store_true")
    parser.add_argument("--deposit", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            report(args.progress, publisher=args.publisher, deposit=args.deposit),
            indent=2,
            ensure_ascii=False,
        )
    )
