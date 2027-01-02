"""Replay PubMed Search MCP citation and related lists for ranked partner gaps."""

import argparse
import json
import re
import runpy
from collections import defaultdict
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
read, sha = M["read"], M["sha"]
LABELS = {"citing": "Articles Citing PMID", "related": "Related Articles for PMID"}


def identifiers(body, mode, seed, limit):
    """Refuse partial markdown, including a missing or additional identifier."""
    header, _, tail = body.partition("\n")
    match = re.fullmatch(
        r".? ?\*\*" + LABELS[mode] + " " + seed + r"\*\* \(([1-9][0-9]*) found\)",
        header,
    )
    if not match or int(match[1]) > limit:
        raise ValueError("Missing or unrelated discovery result")
    n = int(match[1])
    pieces = re.split(r"(?m)^([1-9][0-9]*)\. \*\*", tail)
    if pieces[0].strip() != f"Found {n} results:" or len(pieces) != 1 + 2 * n:
        raise ValueError("Incomplete discovery page")
    result = []
    for i in range(n):
        rank, record = pieces[1 + 2 * i : 3 + 2 * i]
        ids = re.findall(r"(?m)^   PMID: ([1-9][0-9]{0,11})(?= \||$)", record)
        if rank != str(i + 1) or len(ids) != 1 or ids[0] in result or ids[0] == seed:
            raise ValueError("Invalid discovery rank or PMID")
        result.extend(ids)
    return result


def pages(pids, tag):
    if not re.fullmatch("[a-z][a-z0-9]{0,20}", tag):
        raise ValueError("Invalid search tag")
    selected = sorted(set(pids))
    if any(not re.fullmatch("[1-9][0-9]{0,11}", pid) for pid in selected):
        raise ValueError("Invalid PMID")
    rows = []
    for start in range(0, len(selected), 80):
        key = f"{tag}-neighbors-{1 + len(rows)}"
        query = " OR ".join(pid + "[pmid]" for pid in selected[start : start + 80])
        rows.append({"name": key, "id": key, "q": query, "limit": 100, "engine": "sdk"})
    return rows


def inventory(sweep, patch, seeds, cache, tag):
    if not seeds or not re.fullmatch("[a-z][a-z0-9]{0,20}", tag):
        raise ValueError("Missing seeds or invalid search tag")
    queue = read(sweep)
    if queue["scope"] != "reading_leads_only" or sha(patch) != queue["patch_sha256"]:
        raise ValueError("Wrong discovery baseline")
    frozen, evidence, names = M["verified_cohort"](patch)
    if (frozen["through"], frozen["snapshot"]) != (queue["through"], queue["snapshot"]):
        raise ValueError("Changed discovery baseline")
    known = set()
    for filename, digest in queue["receipts"].items():
        p = sweep.parent / filename
        if filename != p.name or sha(p) != digest:
            raise ValueError("Changed receipt")
        for row in read(p).values():
            known.update(row["pmids"])
    if len(known) != queue["counts"]["pmids"]:
        raise ValueError("Different archived denominator")
    paths = {}
    via = defaultdict(list)
    for pid in sorted(seeds):
        if (
            not re.fullmatch("[1-9][0-9]{0,11}", pid)
            or pid not in known
            or pid in queue["conflicts"]
        ):
            raise ValueError("Unverified seed")
        seats = {}
        for name, slots in names.items():
            entry = evidence[name]
            if len(entry["after"]) >= 3:
                continue
            for state in ("after", "held"):
                if any(pid in refs for refs in entry[state].values()):
                    for slot in slots:
                        seats.setdefault(slot, []).append(state)
        if not seats:
            raise ValueError("Seed unrelated to ranked gaps")
        for mode in LABELS:
            file = cache / "review" / f"{tag}-{mode}-{pid}.txt"
            ids = identifiers(file.read_text(), mode, pid, 50)
            paths[file.name] = {
                "sha256": sha(file),
                "seed": pid,
                "seats": seats,
                "mode": mode,
                "limit": 50,
                "pmids": ids,
            }
            for other in ids:
                via[other].append(file.name)
    new = sorted(via.keys() - known)
    return {
        "scope": "discovery_only",
        "credit": False,
        "clinical_transfer": False,
        "through": frozen["through"],
        "sweep_sha256": sha(sweep),
        "tag": tag,
        "counts": {
            "seeds": len(seeds),
            "pages": len(paths),
            "hits": sum(map(len, via.values())),
            "unique": len(via),
            "archived": len(via) - len(new),
            "pending": len(new),
        },
        "archived_conflicts": sorted(via.keys() & queue["conflicts"].keys()),
        "captures": paths,
        "plan": pages(new, tag),
    }


def reconcile(plan, receipts):
    """Check the exact returned identifiers, not just the number of hits."""
    if not plan or [r["id"] for r in plan] != list(receipts):
        raise ValueError("Different discovery pages")
    seen = set()
    for query in plan:
        receipt = receipts[query["id"]]
        expected = query["q"].split(" OR ")
        ids = receipt["pmids"]
        if (
            any(receipt[k] != v for k, v in query.items())
            or len(ids) != receipt["total"]
            or len(ids) != len(set(ids))
            or sorted(pid + "[pmid]" for pid in ids) != sorted(expected)
            or seen.intersection(ids)
        ):
            raise ValueError("Different article selection")
        seen.update(ids)
    return seen


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sweep", "patch", "cache"):
        parser.add_argument(name, type=Path)
    parser.add_argument("tag")
    parser.add_argument("seeds", nargs="+")
    parser.add_argument(
        "--receipts",
        type=Path,
        help="Check the resulting SDK receipts against the plan",
    )
    args = parser.parse_args()
    result = inventory(args.sweep, args.patch, set(args.seeds), args.cache, args.tag)
    if args.receipts:
        reconcile(result["plan"], read(args.receipts))
    print(json.dumps(result, indent=2, ensure_ascii=False))
