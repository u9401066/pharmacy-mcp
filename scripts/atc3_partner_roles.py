"""Replay human role decisions on every new co-mention of one partner."""

import argparse
import hashlib
import json
import runpy
from collections import Counter, defaultdict
from pathlib import Path

T = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
read, sha = T["read"], T["sha"]


def assign(expected, groups):
    result = {}
    for kind, group in groups.items():
        if (
            not kind.strip()
            or not group["basis"].strip()
            or not group["next_step"].strip()
            or not group["pmids"]
        ):
            raise ValueError("Missing rationale or next step")
        for pid in group["pmids"]:
            if pid in result:
                raise ValueError("Duplicate role")
            result[pid] = kind
    if expected != result.keys():
        raise ValueError("Incomplete role review")
    return result


def report(cache, prior, current, status, notes):
    after = read(current)
    diff = T["reading_changes"](prior, after)
    scan = read(status)
    if (
        scan["sweep_sha256"] != sha(current)
        or scan["through"] != after["through"]
        or scan["scope"] != "publication_status_review_only"
    ):
        raise ValueError("Different publication history")
    term = notes["partner"]
    names = defaultdict(list)
    for change in diff["changes"]:
        if change["partner"] == term and change["before"] is None and change["after"]:
            names[change["pmid"]].append(change["name"])
    if not names or notes["sweep_sha256"] != sha(current):
        raise ValueError("Unbound review")
    mapping = assign(set(names), notes["groups"])
    candidates = {r["pmid"]: r for r in after["candidates"] if r["pmid"] in names}
    keys = {s for item in candidates.values() for s in item["searches"]}
    sources = defaultdict(set)
    versions = defaultdict(set)
    for file, digest in after["receipts"].items():
        path = current.parent / file
        if path.name != file or sha(path) != digest:
            raise ValueError("Changed receipt")
        for rec in read(path).values():
            if rec["id"] not in keys:
                continue
            for item in T["verified_articles"](rec, cache):
                pid = item["pmid"]
                if pid in names:
                    versions[pid].add(
                        hashlib.sha256(
                            json.dumps(
                                [
                                    item.get(k)
                                    for k in (
                                        "title",
                                        "abstract",
                                        "publication_types",
                                        "mesh_terms",
                                    )
                                ],
                                sort_keys=True,
                            ).encode()
                        ).hexdigest()
                    )
                    sources[pid].add(rec["id"])
    records = {}
    for pid in sorted(names):
        targets = sorted(names[pid])
        if (
            len(versions[pid]) != 1
            or sources[pid] != set(candidates[pid]["searches"])
            or pid in after["conflicts"]
            or pid in scan["pending"]
        ):
            raise ValueError("Missing, disputed or flagged record")
        records[pid] = {
            "names": targets,
            "searches": sorted(sources[pid]),
            "material_sha256": next(iter(versions[pid])),
            "role": mapping[pid],
        }
    return {
        "scope": "partner_role_review_only",
        "credit": False,
        "clinical_transfer": False,
        "through": after["through"],
        "sweep_sha256": sha(current),
        "inputs": {p.name: sha(p) for p in (prior, current, status)},
        "partner": term,
        "directions": sum(map(len, names.values())),
        "role_counts": dict(sorted(Counter(mapping.values()).items())),
        "groups": notes["groups"],
        "records": records,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "prior", "current", "status", "notes"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            report(args.cache, args.prior, args.current, args.status, read(args.notes)),
            ensure_ascii=False,
            indent=2,
        )
    )
