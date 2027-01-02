"""Bind one arm review per PMID to all indexed directions and available PMC files."""

import argparse
import json
import re
import runpy
from collections import defaultdict
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_index_recovery.py")))
read, sha = (M["read"], M["sha"])


def assign(roles, notes):
    targets = defaultdict(list)
    for name, group in roles["groups"]["inspect_arms"].items():
        for pid in group:
            targets[pid].append(name)
    if (
        not targets
        or sum(map(len, targets.values())) != roles["counts"]["inspect_arms"]
        or roles["scope"] != "indexed_roles_only"
        or (roles["credit"] is not False)
        or (roles["clinical_transfer"] is not False)
    ):
        raise ValueError("Unexpected arm cohort")
    mapping = {}
    for i, group in enumerate(notes):
        if (
            not isinstance(group["pmids"], list)
            or not group["pmids"]
            or group["decision"] not in ("hold", "extract")
            or (not group["reason"].strip())
            or (not group["next_step"].strip())
        ):
            raise ValueError("Missing disposition")
        for pid in group["pmids"]:
            if not re.fullmatch("[1-9][0-9]*", pid) or pid in mapping:
                raise ValueError("Duplicate or invalid PMID")
            mapping[pid] = i
    if targets.keys() != mapping.keys():
        raise ValueError("Incomplete or foreign arm review")
    return (targets, mapping)


def audit(roles, notes, receipts, gate, cache):
    cohort = read(roles)
    groups = read(notes)
    targets, mapping = assign(cohort, groups)
    if any(cohort["inputs"].get(f.name) != sha(f) for f in (gate, receipts)):
        raise ValueError("Unbound role inputs")
    P = M["M"]["P"]
    pre = P["replay"](cache, gate)
    if pre["inputs"].get(receipts.name) != sha(receipts):
        raise ValueError("Unbound receipt")
    xml = {}
    records = {}
    for page in read(receipts).values():
        for item in P["T"]["verified_articles"](page, cache):
            pid = item["pmid"]
            if pid not in mapping:
                continue
            source = pre["records"][pid]
            pmc = item.get("pmc_id") or ""
            row = {
                "targets": sorted(targets[pid]),
                "group": mapping[pid],
                "abstract_sha256": source["abstract_sha256"],
                "pmc_id": pmc,
            }
            if (
                records.setdefault(pid, row) != row
                or not row["abstract_sha256"]
                or source["previous"]
                or source["holds"]
            ):
                raise ValueError("Conflicting or held record")
            if pmc and pid not in xml:
                if not re.fullmatch("PMC[1-9][0-9]*", pmc):
                    raise ValueError("Malformed PMC ID")
                xml[pid] = M["xml_scope"](cache / "review" / (pmc + ".xml"), pid, pmc)
    if records.keys() != mapping.keys():
        raise ValueError("Missing primary receipt")
    return {
        "scope": "arm_review_only",
        "credit": False,
        "clinical_transfer": False,
        "inputs": {f.name: sha(f) for f in (roles, notes, receipts, gate)},
        "directions": cohort["counts"]["inspect_arms"],
        "pmids": len(records),
        "extract": sorted(
            (pid for pid, i in mapping.items() if groups[i]["decision"] == "extract")
        ),
        "xml": dict(sorted(xml.items())),
        "records": dict(sorted(records.items())),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("roles", "notes", "receipts", "gate", "cache"):
        parser.add_argument(key, type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2, ensure_ascii=False))
