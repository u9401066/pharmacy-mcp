"""Check repeated NCT mentions against registry publications and participant flow."""

import argparse
import json
import re
import runpy
from pathlib import Path

LINKS = runpy.run_path(str(Path(__file__).with_name("atc3_registration_links.py")))
read, sha = LINKS["read"], LINKS["sha"]


def started(trial, enrollment):
    if trial["hasResults"] != ("resultsSection" in trial):
        raise ValueError("Inconsistent results availability")
    if not trial["hasResults"]:
        return {"state": "no_posted_results"}
    flow = trial["resultsSection"].get("participantFlowModule")
    if not flow or not flow.get("periods"):
        return {"state": "missing_flow"}
    first = flow["periods"][0]
    starts = [s for s in first["milestones"] if s["type"] == "STARTED"]
    if len(starts) != 1:
        raise ValueError("Ambiguous starting population")
    groups = {g["id"]: g["title"] for g in flow["groups"]}
    counts = {}
    for entry in starts[0]["achievements"]:
        key = entry["groupId"]
        number = entry.get("numSubjects", "")
        if key in counts or key not in groups or not re.fullmatch(r"[0-9]+", number):
            raise ValueError("Check participant counts")
        counts[key] = {"title": groups[key], "participants": int(number)}
    if (
        not counts
        or len(groups) != len(flow["groups"])
        or groups.keys() != counts.keys()
    ):
        raise ValueError("Check flow groups")
    total = sum(row["participants"] for row in counts.values())
    if enrollment.get("type") != "ACTUAL":
        state = "verify_enrollment_type"
    else:
        state = (
            "same_total_only" if total == enrollment["count"] else "check_difference"
        )
    return {
        "state": state,
        "period": first["title"],
        "groups": counts,
        "first_period_total": total,
    }


def inspect_trial(trial, nct, pmids):
    section = trial["protocolSection"]
    if section["identificationModule"]["nctId"] != nct:
        raise ValueError("Changed trial")
    refs = section.get("referencesModule", {}).get("references", [])
    links = {
        pid: sorted({ref["type"] for ref in refs if ref.get("pmid") == pid})
        for pid in pmids
    }
    enrollment = section["designModule"]["enrollmentInfo"]
    return {
        "registered": enrollment,
        "last_update": section["statusModule"]["lastUpdatePostDateStruct"],
        "references": links,
        "not_listed": [pid for pid, types in links.items() if not types],
        "flow": started(trial, enrollment),
    }


def audit(cache, receipts, preflight, plan):
    batch = LINKS["links"](cache, receipts, preflight)
    studies = batch["review"]
    notes = read(plan)
    if studies.keys() != notes.keys():
        raise ValueError("Review all registration groups")
    result = {}
    for nct, pmids in studies.items():
        row = notes[nct]
        tag = row["tag"]
        if (
            not re.fullmatch("[a-z0-9]+", tag)
            or sorted(row["articles"]) != pmids
            or not all(s.strip() for s in [*row["articles"].values(), row["next_step"]])
        ):
            raise ValueError("Check publication review")
        path = cache / "review" / f"{tag}-{nct}.raw"
        log = read(path.with_suffix(".log"))
        url = f"https://clinicaltrials.gov/api/v2/studies/{nct}"
        if (
            sha(path) != log["sha256"]
            or sha(path) != row["registry_sha256"]
            or log["request"] != url
            or log["response"] != f"200 {url} application/json"
            or path.stat().st_size != log["size"]
        ):
            raise ValueError("Changed registry capture")
        result[nct] = {
            **row,
            **inspect_trial(read(path), nct, pmids),
            "observed": log["observed"],
            "url": url,
        }
    return {
        "scope": "report_overlap_only",
        "credit": False,
        "clinical_transfer": False,
        "through": batch["through"],
        "inputs": {**batch["inputs"], plan.name: sha(plan)},
        "records": result,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "receipts", "preflight", "plan"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            audit(args.cache, args.receipts, args.preflight, args.plan),
            ensure_ascii=False,
            indent=2,
        )
    )
