"""Batch ClinicalTrials.gov reference lookups for formulation leads, without resolving them."""

import argparse
import json
import re
import runpy
from pathlib import Path
from urllib.parse import urlencode

REG = runpy.run_path(str(Path(__file__).with_name("atc3_registry_reports.py")))
read, sha = REG["read"], REG["sha"]
FIELDS = "NCTId,OverallStatus,EnrollmentCount,EnrollmentType,ReferencePMID,ReferenceType,InterventionName,InterventionOtherName,LastUpdatePostDate"


def request_url(ids):
    if (
        not ids
        or len(ids) > 50
        or not all(re.fullmatch(r"[1-9]\d{0,11}", p) for p in ids)
        or len(ids) != len(set(ids))
    ):
        raise ValueError("Expected 1–50 distinct PMIDs")
    query = "AREA[ReferencePMID](" + " OR ".join(sorted(ids, key=int)) + ")"
    return "https://clinicaltrials.gov/api/v2/studies?" + urlencode(
        {"query.term": query, "fields": FIELDS, "pageSize": 100, "countTotal": "true"}
    )


def delta(targets, prior):
    """A changed partner, formulation or abstract reopens the whole PMID."""
    old = prior["selection"]
    if old["url"] != request_url(list(old["targets"])):
        raise ValueError("Changed prior reference search")
    return {
        "recheck": sorted(
            (pid for pid, rows in targets.items() if old["targets"].get(pid) != rows),
            key=int,
        ),
        "removed": sorted(old["targets"].keys() - targets.keys(), key=int),
        "unchanged": sorted(
            (pid for pid, rows in targets.items() if old["targets"].get(pid) == rows),
            key=int,
        ),
    }


def plan(through, *, previous=None, pmids=None):
    from pharmacy_mcp.domain.models.ddi import FORMULATION_LEADS
    from pharmacy_mcp.infrastructure.providers.ddi import load_graph

    graph = load_graph(through)
    targets = {}
    for term, partner in sorted(FORMULATION_LEADS):
        lead = graph.formulation_lead(term, partner)
        if not lead:
            raise ValueError("Missing reviewed lead in this snapshot")
        pid = lead["pmid"]
        targets.setdefault(pid, []).append(
            {
                k: lead[k]
                for k in ("requested", "partner", "study_drug", "abstract_sha256")
            }
        )
    extra = {}
    if previous:
        change = delta(targets, read(previous))
        extra = {"previous_sha256": sha(previous), "delta": change}
        targets = {pid: targets[pid] for pid in change["recheck"]}
    if pmids is not None:
        request_url(pmids)
        if not set(pmids) <= targets.keys():
            raise ValueError("Requested PMID outside the pending list")
        targets = {pid: targets[pid] for pid in pmids}
    return {
        "through": through,
        "targets": targets,
        "url": request_url(list(targets)) if targets else None,
        **extra,
    }


def references(page, targets):
    """Group every target including no hit. Multiple links never merge studies."""
    trials = page["studies"]
    if (
        page.get("nextPageToken")
        or page["totalCount"] != len(trials)
        or len(trials) > 100
    ):
        raise ValueError("Incomplete registry page. Split the PMID list")
    by_pid = {p: {} for p in targets}
    review = {}
    seen = set()
    for trial in trials:
        section = trial["protocolSection"]
        nct = section["identificationModule"]["nctId"]
        if not re.fullmatch(r"NCT[0-9]{8}", nct) or nct in seen:
            raise ValueError("Ambiguous registry identifier")
        seen.add(nct)
        matched = False
        for ref in section["referencesModule"]["references"]:
            pid = ref.get("pmid")
            if pid not in targets:
                continue
            matched = True
            kind = ref["type"]
            if kind not in ("RESULT", "DERIVED", "BACKGROUND"):
                raise ValueError("Unknown reference type")
            by_pid[pid].setdefault(nct, []).append(kind)
            if kind != "BACKGROUND":
                review.setdefault(nct, set()).add(pid)
        if not matched:
            raise ValueError("Unrelated registry hit")
    return by_pid, {n: sorted(ids) for n, ids in sorted(review.items())}


def replay(cache, manifest):
    doc = read(manifest)
    tag = doc["tag"]
    if not re.fullmatch("[a-z0-9]+", tag):
        raise ValueError("Invalid capture tag")
    selection = doc["selection"]
    if selection["url"] != request_url(list(selection["targets"])):
        raise ValueError("Changed reference search")
    page = cache / "review" / f"{tag}-trials.json"
    if sha(page) != doc["sha256"]:
        raise ValueError("Changed registry search response")
    index = read(page)
    links, review = references(index, selection["targets"])
    if review.keys() != doc["reviews"].keys():
        raise ValueError("Review all non-background references")
    details = {}
    for nct, ids in review.items():
        row = doc["reviews"][nct]
        path, log, url = REG["registry_capture"](cache, tag, nct, row["sha256"])
        trial = read(path)
        info = REG["inspect_trial"](trial, nct, ids)
        partial = next(
            t["protocolSection"]
            for t in index["studies"]
            if t["protocolSection"]["identificationModule"]["nctId"] == nct
        )
        full = trial["protocolSection"]
        actual = full.get("armsInterventionsModule", {}).get("interventions", [])
        listed = partial.get("armsInterventionsModule", {}).get("interventions", [])
        if [
            {key: i[key] for key in ("name", "otherNames") if key in i} for i in actual
        ] != listed:
            raise ValueError("Interventions changed between captures")
        current = REG["inspect_trial"](trial, nct, list(links))["references"]
        if any(
            current[p] != sorted(set(hits.get(nct, []))) for p, hits in links.items()
        ):
            raise ValueError("Changed publication links")
        if (
            info["registered"] != partial["designModule"]["enrollmentInfo"]
            or info["last_update"]["date"]
            != partial["statusModule"]["lastUpdatePostDateStruct"]["date"]
            or not row["limit"].strip()
            or not row["next_step"].strip()
        ):
            raise ValueError("Check registry version and reference roles")
        details[nct] = {
            **row,
            **info,
            "url": url,
            "observed": log["observed"],
            "interventions": [i["name"] for i in actual],
        }
    return {
        "scope": "registry_references_only",
        "credit": False,
        "clinical_transfer": False,
        "manifest_sha256": sha(manifest),
        "links": links,
        "reviews": details,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--through")
    mode.add_argument("--manifest", type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument(
        "--previous",
        type=Path,
        help="Skip unchanged lookups from an earlier manifest and report removals",
    )
    parser.add_argument(
        "--pmid",
        action="append",
        help="Limit the request to specified pending PMIDs, e.g. to split a long page",
    )
    args = parser.parse_args()
    if args.manifest and (args.previous or args.pmid):
        parser.error("Incremental plans require --through")
    if args.manifest and not args.cache:
        parser.error("Replay requires --cache")
    result = (
        plan(args.through, previous=args.previous, pmids=args.pmid)
        if args.through
        else replay(args.cache, args.manifest)
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
