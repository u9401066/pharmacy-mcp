"""Check registration IDs in indexed abstracts before selecting full texts."""

import argparse
import json
import re
import runpy
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_intervention_queue.py")))
T, partition, sha, read = M["T"], M["partition"], M["sha"], M["read"]


def classify_links(ncts, item):
    """NCT mentions can refer to other studies. Never infer assignment or exposure."""
    abstract = item.get("abstract") or ""
    text = item["title"] + "\n" + abstract
    stated = set(re.findall(r"(?<![A-Z0-9])NCT[0-9]{8}(?![A-Z0-9])", text.upper()))
    if not abstract.strip():
        status = "need_abstract"
    elif not stated:
        status = "no_nct_in_text"
    elif stated == ncts:
        status = "same_ids"
    elif stated & ncts:
        status = "overlap_only"
    else:
        status = "different_ids"
    cues = {
        "joint": r"\b(?:concomitant\w*|co[- ]?administ\w*|in combination with|adjunctive|add[- ]on|combined with|plus)\b",
        "comparator": r"\b(?:head[- ]to[- ]head|versus|vs|compared (?:with|to))\b",
        "exposure": r"\b(?:pharmacokinetic\w*|bioavailability|Cmax|AUC\w*)\b",
    }
    return {
        "check": status,
        "mentioned": sorted(stated),
        "cues": [k for k, v in cues.items() if re.search(v, text, re.I)],
    }


def crosscheck(scan, sweep, cache, queue, receipts, preflight, status, previous=None):
    """Rejoin only pages that contain linked PMIDs and diff the verified versions."""
    q = read(queue)
    manifest = read(scan)
    archive = read(sweep)
    gate = read(preflight)
    pub = read(status)
    if (
        q["scan_sha256"] != sha(scan)
        or q["sweep_sha256"] != sha(sweep)
        or pub["sweep_sha256"] != sha(sweep)
        or any(gate["inputs"].get(p.name) != sha(p) for p in (sweep, receipts, status))
        or len({x["through"] for x in (q, manifest, archive, gate, pub)}) != 1
        or any(
            x["credit"] is not False or x["clinical_transfer"] is not False
            for x in (q, manifest, gate, pub)
        )
    ):
        raise ValueError("Mixed intervention captures")
    linked = {}
    for term, page in manifest["pages"].items():
        for nct, refs in page["links"].items():
            for pid, kinds in refs.items():
                linked.setdefault(pid, {}).setdefault(nct, {})[term] = kinds
    queue_ids = [pid for group in q["queues"].values() for pid in group]
    if set(queue_ids) != linked.keys() or len(queue_ids) != len(linked):
        raise ValueError("Wrong queue population")
    fresh = read(receipts)
    for request in q["plan"]:
        row = fresh[request["id"]]
        expected = re.findall(r"([0-9]+)\[pmid\]", request["q"])
        if (
            not request.items() <= row.items()
            or sorted(row["pmids"], key=int) != sorted(expected, key=int)
            or row["total"] != len(expected)
        ):
            raise ValueError("Incomplete registry page")
    files = []
    for name, digest in archive["receipts"].items():
        path = sweep.parent / name
        if name != path.name or sha(path) != digest:
            raise ValueError("Changed intervention archive")
        if any(linked.keys() & set(r["pmids"]) for r in read(path).values()):
            files.append(path)
    old, _, old_conflicts, _ = T["pooled_articles"](
        files, cache, only_pmids=linked.keys()
    )
    if partition(manifest["pages"], old, old_conflicts, q["tag"], q["size"]) != (
        q["queues"],
        q["plan"],
    ):
        raise ValueError("Changed intervention queue")
    items, sources, conflicts, _ = T["pooled_articles"](
        files + [receipts], cache, only_pmids=linked.keys()
    )
    rows = {}
    counts = {}
    for pid in sorted(linked, key=int):
        if pid not in items:
            raise ValueError("Missing linked PMID")
        holds = gate["records"].get(pid, {}).get("holds", [])
        if (
            pid in conflicts
            or holds
            or pid in pub["pending"]
            or pid in pub["graph"]["flagged"]
        ):
            result = {
                "check": "hold",
                "flags": holds,
                "publication": pid in pub["pending"] or pid in pub["graph"]["flagged"],
                "conflict": pid in conflicts,
            }
        else:
            result = classify_links(set(linked[pid]), items[pid])
        rows[pid] = {
            "references": linked[pid],
            "versions": dict(sources[pid]),
            **result,
        }
        key = result["check"]
        counts[key] = counts.get(key, 0) + 1
    before = {}
    if previous:
        prior = read(previous)
        if (
            prior["scope"] != "registry_text_crosscheck_only"
            or prior["through"] != q["through"]
        ):
            raise ValueError("Mixed registry review snapshots")
        before = prior["records"]
    return {
        "scope": "registry_text_crosscheck_only",
        "credit": False,
        "clinical_transfer": False,
        "through": q["through"],
        "inputs": {
            p.name: sha(p) for p in (scan, sweep, queue, receipts, preflight, status)
        },
        "prior_sha256": sha(previous) if previous else None,
        "counts": counts,
        "revisit": [pid for pid, r in rows.items() if before.get(pid) != r],
        "removed": sorted(before.keys() - rows.keys(), key=int),
        "records": rows,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for field in ("scan", "sweep", "cache", "queue", "receipts", "preflight", "status"):
        cli.add_argument(field, type=Path)
    cli.add_argument("--previous", type=Path)
    print(
        json.dumps(crosscheck(**vars(cli.parse_args())), indent=2, ensure_ascii=False)
    )
