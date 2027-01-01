"""Replay arm-specific abstract decisions across two Taiwan insert queues."""

import argparse
import json
import runpy
from collections import Counter
from pathlib import Path

B = runpy.run_path(str(Path(__file__).with_name("atc3_reading_batch.py")))
C = runpy.run_path(str(Path(__file__).with_name("atc3_methods.py")))
T = B["M"]
D = B["DATA"]


def reports(path, cache):
    doc = T["read"](path)
    if (
        doc["scope"] != "label_reading_tasks_only"
        or doc["credit"] is not False
        or doc["clinical_transfer"] is not False
    ):
        raise ValueError("Expected research queue")
    sources = doc["inputs"]
    for f, digest in sources.items():
        if Path(f).name != f or T["sha"](D / f) != digest:
            raise ValueError("Changed queue source")
    (sweep,) = [k for k in sources if k.startswith("sweep-")]
    (status,) = [k for k in sources if k.endswith("-status.json")]
    scan = T["read"](D / status)
    work = T["read"](D / sweep)
    if (
        scan["scope"] != "publication_status_review_only"
        or scan["credit"] is not False
        or work["scope"] != "reading_leads_only"
        or scan["sweep_sha256"] != sources[sweep]
        or scan["through"] != work["through"]
        or work["through"] != doc["through"]
    ):
        raise ValueError("Mixed versions")
    (labels,) = [
        j
        for k in sources
        if k.endswith("-labels.json")
        and (j := T["read"](D / k))["through"] == doc["through"]
    ]
    if (
        labels["scope"] != "section_7_reading_only"
        or labels["credit"] is not False
        or labels["clinical_transfer"] is not False
        or labels["patch_sha256"] != work["patch_sha256"]
    ):
        raise ValueError("Changed insert scope")
    if labels["records"].keys() != doc["schedule"].keys():
        raise ValueError("Missing slot")
    blocked = set(scan["pending"]) | set(work["conflicts"])
    grouped = {}
    for k, row in sorted(doc["schedule"].items()):
        label = labels["records"][k]
        terms = {term for f in label["captures"] for term in f.get("mentions", [])}
        if terms != row["partners"].keys():
            raise ValueError("Missing or unexpected insert term")
        for partner, papers in sorted(row["partners"].items()):
            hashes = sorted(
                f["sha256"]
                for f in label["captures"]
                if partner in f.get("mentions", [])
            )
            for pid, m in papers.items():
                if pid in blocked:
                    raise ValueError("Publication on hold")
                r = grouped.setdefault(pid, {"searches": m["searches"], "pairs": []})
                if r["searches"] != m["searches"]:
                    raise ValueError("Different searches")
                r["pairs"].append(
                    {
                        "seat": k,
                        "code": label["code"],
                        "name": label["name"],
                        "partner": partner,
                        "match": m["name_match"],
                        "insert_sha256": hashes,
                    }
                )
    B["bind"](grouped, work["receipts"], cache)
    return grouped


def classify(old, new, notes):
    if not notes.keys() <= old.keys():
        raise ValueError("Unbound prior note")
    todo = {}
    for pid, note in notes.items():
        if (
            note["source"] != old[pid]["source"]
            or not note["source"]["abstract_sha256"]
            or note["pairs"] != old[pid]["pairs"]
            or not note["stop"].strip()
            or not note["next_step"].strip()
        ):
            raise ValueError("Review does not match the abstract and all arms")
    for pid, r in sorted(new.items()):
        if pid not in notes:
            action = (
                "retrieve_abstract"
                if not r["source"]["abstract_sha256"]
                else "read_abstract"
            )
        elif r["source"] != notes[pid]["source"]:
            action = "recheck_version"
        elif r["pairs"] != notes[pid]["pairs"]:
            action = "recheck_arms"
        elif notes[pid]["reason"] in {
            "check_formulation",
            "combined_treatment",
            "confounding",
        }:
            action = "seek_methods"
        else:
            action = "keep_exclusion"
        todo.setdefault(action, []).append(pid)
    return todo


def report(first, last, review, cache):
    old = reports(first, cache)
    new = reports(last, cache)
    doc = T["read"](review)
    if (
        doc["queue_sha256"] != T["sha"](first)
        or doc["scope"] != "abstract_review_only"
        or doc["credit"] is not False
        or doc["clinical_transfer"] is not False
    ):
        raise ValueError("Unbound review")
    notes = doc["notes"]
    for r in notes.values():
        if r["reason"] not in {
            "check_formulation",
            "combined_treatment",
            "confounding",
            "separate_arms",
            "different_drug",
            "measured_response",
            "secondary_source",
            "nonclinical",
        }:
            raise ValueError("Unknown stop")
    if len(set(doc["captures"])) != len(doc["captures"]):
        raise ValueError("Repeated capture")
    receipts = C["cached_responses"](cache / "review", doc["captures"])
    if not receipts.keys() <= notes.keys():
        raise ValueError("Unreviewed response")
    schedule = classify(old, new, notes)
    return {
        "scope": "abstract_follow_up_only",
        "credit": False,
        "clinical_transfer": False,
        "inputs": {p.name: T["sha"](p) for p in (first, last, review)},
        "pmids_before": len(old),
        "pmids_after": len(new),
        "pairs_before": sum(len(v["pairs"]) for v in old.values()),
        "pairs_after": sum(len(v["pairs"]) for v in new.values()),
        "removed": sorted(old.keys() - new.keys()),
        "added": sorted(new.keys() - old.keys()),
        "reviewed": len(notes),
        "stops": dict(sorted(Counter(n["reason"] for n in notes.values()).items())),
        "schedule": schedule,
        "access": receipts,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("first", "last", "review", "cache"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(report(**vars(args)), ensure_ascii=False, indent=2))
