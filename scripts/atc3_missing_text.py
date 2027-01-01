"""Plan or replay full-text follow-up across all title-only sweep directions."""

import argparse
import json
import runpy
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
R = runpy.run_path(str(HERE / "atc3_reading_review.py"))
M = runpy.run_path(str(HERE / "atc3_methods.py"))
P = R["P"]
read, sha = P["read"], P["sha"]


def cohort(sweep):
    if (
        sweep["scope"] != "reading_leads_only"
        or sweep.get("credit")
        or sweep.get("clinical_transfer")
        or not sweep["receipts"]
    ):
        raise ValueError("Expected a sweep with receipts")
    targets = {}
    for row in sweep["candidates"]:
        pid = row["pmid"]
        hints = {h for pairs in row["pairs"].values() for h in pairs.values()}
        if "retrieve_abstract" not in hints:
            continue
        if (
            hints != {"retrieve_abstract"}
            or pid in targets
            or pid in sweep["conflicts"]
        ):
            raise ValueError("Mixed or duplicated missing record")
        targets[pid] = row
    return targets


def selection(targets):
    return {
        "reuse_searches": sorted({k for t in targets.values() for k in t["searches"]})
    }


def group(targets, gate, captures):
    if (
        gate["scope"] != "preflight_only"
        or gate["credit"] is not False
        or gate["clinical_transfer"] is not False
        or set(gate["current_sha256"]) != set(selection(targets)["reuse_searches"])
        or not captures.keys() <= targets.keys()
    ):
        raise ValueError("Mismatched search pages or captures")
    records = {}
    for pid, orig in sorted(targets.items()):
        row = gate["records"][pid]
        if row["abstract_sha256"] is not None or set(row["current"]) != set(
            orig["searches"]
        ):
            raise ValueError("Changed abstract or source set")
        history = captures.get(pid, [])
        if row["holds"] or row["action"] == "quarantine":
            state = "quarantine"
        elif row["action"] != "retrieve_abstract":
            raise ValueError("Expected a missing abstract")
        elif not history:
            state = "missing_abstract"
        elif len({i["pmc"] for i in history if i["pmc"]}) > 1:
            state = "check_identifiers"
        elif any(i["state"] == "preview" for i in history):
            state = "read_content"
        else:
            state = "seek_other_source"
        records[pid] = {
            **orig,
            "state": state,
            "holds": row["holds"],
            "captures": history,
            "abstract_sha256": None,
        }
    return {
        "scope": "follow_up_only",
        "through": gate["through"],
        "credit": False,
        "clinical_transfer": False,
        "records": records,
        "counts": dict(sorted(Counter(r["state"] for r in records.values()).items())),
        "directions": sum(
            len(pairs) for r in records.values() for pairs in r["pairs"].values()
        ),
    }


def report(cache, sweep, preflight, files):
    targets = cohort(read(sweep))
    gate = P["replay"](cache, preflight)
    if gate["inputs"].get(sweep.name) != sha(sweep) or len(files) != len(set(files)):
        raise ValueError("Unbound sweep or duplicate capture")
    result = group(targets, gate, M["cached_responses"](cache / "review", files))
    result["inputs"] = {p.name: sha(p) for p in (sweep, preflight)}
    return result


def manifest(cache, targets):
    return sorted(
        p.name
        for p in (cache / "review").glob("*full-*.json")
        if (m := M["CAPTURE"].fullmatch(p.name)) and m[1] in targets
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("sweep", type=Path)
    parser.add_argument("--preflight", type=Path)
    parser.add_argument(
        "--captures", type=Path, help="Replay only the named response files"
    )
    parser.add_argument("--requests", action="store_true")
    args = parser.parse_args()
    targets = cohort(read(args.sweep))
    if args.preflight:
        files = read(args.captures) if args.captures else manifest(args.cache, targets)
        result = report(args.cache, args.sweep, args.preflight, files)
        if args.requests:
            result = R["missing_requests"](result)
    else:
        if args.requests or args.captures:
            parser.error("Run the archived page preflight first")
        result = selection(targets)
    print(json.dumps(result, indent=2, ensure_ascii=False))
