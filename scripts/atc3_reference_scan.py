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


def gap_targets(triage, terms, graph):
    """Join exact graph names or explicit reading leads, never infer salt equivalence."""
    if (
        triage["scope"] != "reading_leads_only"
        or graph.snapshot != triage["snapshot"]
        or terms["scope"] != "search_only"
        or terms["credit"] is not False
        or terms["clinical_transfer"] is not False
    ):
        raise ValueError("Expected the same snapshot and non-credit terms")
    rows = triage["records"]
    if not terms["terms"].keys() <= rows.keys():
        raise ValueError("Unknown gap name")
    names = {}
    for name in rows:
        reviewed = graph.reviewed_name(name.casefold())
        words = [name.casefold(), *terms["terms"].get(name, [])]
        if reviewed and reviewed["target"] not in words:
            words.append(reviewed["target"])
        if len(words) != len(set(words)) or any(
            not word or word != word.strip().casefold() for word in words
        ):
            raise ValueError("Invalid search term")
        for term in words:
            names.setdefault(term, []).append(name)
    targets = {}
    for claim in graph.reports["claims"]:
        a, b = claim["pair"]
        for drug, partner in ((a, b), (b, a)):
            for name in names.get(drug, []):
                for study in claim.get("studies", []):
                    pid = study["pmid"]
                    digest = graph.reports["research"][pid].get("abstract_sha256")
                    entry = {
                        "year": graph.reports["research"][pid].get("year", ""),
                        "requested": name.casefold(),
                        "study_drug": drug,
                        "partner": partner,
                        "abstract_sha256": digest,
                    }
                    if entry not in targets.setdefault(pid, []):
                        targets[pid].append(entry)
    for values in targets.values():
        values.sort(key=lambda v: (v["requested"], v["study_drug"], v["partner"]))
    return targets


def partition(targets, rows, previous, size):
    if not 1 <= size <= 50:
        raise ValueError("Expected a page size from 1 to 50")
    cached = {}
    for prior in previous:
        old = prior["selection"]
        if request_url(list(old["targets"])) != old["url"]:
            raise ValueError("Changed prior reference search")
        for pid, group in old["targets"].items():
            cached.setdefault(pid, set()).update(
                item["abstract_sha256"] for item in group
            )
    reuse = []
    pending = []

    def priority(pid):
        return (
            min(rows[item["requested"].upper()]["needed"] for item in targets[pid]),
            -int(pid),
        )

    for pid in sorted(targets, key=priority):
        hashes = {item["abstract_sha256"] for item in targets[pid]}
        if None not in hashes and len(hashes) == 1 and hashes == cached.get(pid):
            reuse.append(pid)
        else:
            pending.append(pid)
    pages = []
    for i in range(0, len(pending), size):
        ids = pending[i : i + size]
        pages.append({"pmids": ids, "url": request_url(ids)})
    return reuse, pages


def completed_pages(path):
    """Reuse actual PMID queries only. A plan or its skipped records are not receipts."""
    doc = read(path)
    if not re.fullmatch("[a-z0-9]+", doc["tag"]):
        raise ValueError("Invalid prior capture tag")
    report = read(path.with_name(doc["tag"] + "-references.json"))
    if (
        report["manifest_sha256"] != sha(path)
        or report["credit"] is not False
        or report["clinical_transfer"] is not False
    ):
        raise ValueError("Changed prior registry review")
    if "selection" in doc:
        sources = [doc]
    else:
        plan_path = path.with_name(doc["tag"] + "-pages.json")
        if sha(plan_path) != doc["plan_sha256"]:
            raise ValueError("Changed prior gap plan")
        plan_doc = read(plan_path)
        sources = []
        for page, receipt in zip(plan_doc["pages"], doc["pages"], strict=True):
            if page["url"] != receipt["request"]:
                raise ValueError("Changed prior request")
            sources.append(
                {
                    "selection": {
                        "url": page["url"],
                        "targets": {p: plan_doc["targets"][p] for p in page["pmids"]},
                    }
                }
            )
    ids = [pid for source in sources for pid in source["selection"]["targets"]]
    if len(set(ids)) != len(ids) or set(ids) != report["links"].keys():
        raise ValueError("Missing prior disposition")
    return sources


def gap_plan(triage_path, terms_path, prior_paths, size):
    from pharmacy_mcp.infrastructure.providers.ddi import load_graph

    triage = read(triage_path)
    targets = gap_targets(triage, read(terms_path), load_graph(triage["through"]))
    rows = triage["records"]
    reuse, pages = partition(
        targets, rows, [s for p in prior_paths for s in completed_pages(p)], size
    )
    seats = {
        k: {"needed": r["needed"], "seats": r["seats"], "pmids": []}
        for k, r in rows.items()
    }
    for pid in sorted(targets, key=int):
        for name in sorted({v["requested"].upper() for v in targets[pid]}):
            seats[name]["pmids"].append(pid)
    return {
        "scope": "gap_reference_search_only",
        "credit": False,
        "clinical_transfer": False,
        "through": triage["through"],
        "triage_sha256": sha(triage_path),
        "terms_sha256": sha(terms_path),
        "previous_sha256": [sha(p) for p in prior_paths],
        "records": seats,
        "targets": targets,
        "reuse": reuse,
        "pages": pages,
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


def check_details(trial, nct, ids, links, partial, row):
    info = REG["inspect_trial"](trial, nct, ids)
    full = trial["protocolSection"]
    actual = full.get("armsInterventionsModule", {}).get("interventions", [])
    listed = partial.get("armsInterventionsModule", {}).get("interventions", [])
    if [
        {key: i[key] for key in ("name", "otherNames") if key in i} for i in actual
    ] != listed:
        raise ValueError("Interventions changed between captures")
    current = REG["inspect_trial"](trial, nct, list(links))["references"]
    if any(current[p] != sorted(set(hits.get(nct, []))) for p, hits in links.items()):
        raise ValueError("Changed publication links")
    if (
        info["registered"] != partial["designModule"]["enrollmentInfo"]
        or info["last_update"]["date"]
        != partial["statusModule"]["lastUpdatePostDateStruct"]["date"]
        or not row["limit"].strip()
        or not row["next_step"].strip()
    ):
        raise ValueError("Check registry version and reference roles")
    return {**info, "interventions": [i["name"] for i in actual]}


def chronology(links, dates, years):
    """A reference predating enrollment cannot validate the trial formulation."""
    checks = {}
    for pid, hits in links.items():
        targets = [n for n, kinds in hits.items() if set(kinds) - {"BACKGROUND"}]
        if not targets:
            continue
        year = str(years.get(pid, ""))
        states = {}
        for nct in sorted(targets):
            start = dates[nct]
            if not re.fullmatch(r"[1-9]\d{3}", year) or not re.fullmatch(
                r"[1-9]\d{3}(?:-\d\d){0,2}", start
            ):
                state = "missing_year"
            elif year < start[:4]:
                state = "predates_start"
            else:
                state = "compare_protocol"
            states[nct] = {"start": start, "action": state}
        checks[pid] = {
            "year": year,
            "multiple_registrations": len(targets) > 1,
            "registrations": states,
        }
    return checks


def gap_replay(cache, plan_path, manifest):
    """Check all pages, loading each complete registration only once."""
    selection = read(plan_path)
    doc = read(manifest)
    tag = doc["tag"]
    if (
        selection["scope"] != "gap_reference_search_only"
        or selection["credit"] is not False
        or selection["clinical_transfer"] is not False
        or sha(plan_path) != doc["plan_sha256"]
        or not re.fullmatch("[a-z0-9]+", tag)
        or len(selection["pages"]) != len(doc["pages"])
    ):
        raise ValueError("Changed reference plan")
    links = {}
    trials = {}
    work = {}
    for i, (page, receipt) in enumerate(
        zip(selection["pages"], doc["pages"], strict=True), 1
    ):
        file = cache / "review" / f"{tag}p{i}-trials.json"
        ids = page["pmids"]
        if (
            request_url(ids) != page["url"]
            or page["url"] != receipt["request"]
            or sha(file) != receipt["sha256"]
            or not receipt["observed"]
            or links.keys() & set(ids)
        ):
            raise ValueError("Changed or duplicate registry page")
        index = read(file)
        page_links, review = references(index, ids)
        links.update(page_links)
        for trial in index["studies"]:
            nct = trial["protocolSection"]["identificationModule"]["nctId"]
            if trials.setdefault(nct, trial) != trial:
                raise ValueError("Changed trial across pages")
        for nct, matched in review.items():
            work.setdefault(nct, []).extend(matched)
    reused = set(selection["reuse"])
    if (
        len(reused) != len(selection["reuse"])
        or reused & links.keys()
        or reused | links.keys() != selection["targets"].keys()
        or work.keys() != doc["reviews"].keys()
    ):
        raise ValueError("Incomplete search or review")
    dates = {}
    details = {}
    for nct, ids in sorted(work.items()):
        ids.sort()
        row = doc["reviews"][nct]
        path, log, url = REG["registry_capture"](cache, tag, nct, row["sha256"])
        trial = read(path)
        full = trial["protocolSection"]
        dates[nct] = full["statusModule"].get("startDateStruct", {}).get("date", "")
        info = check_details(
            trial, nct, ids, links, trials[nct]["protocolSection"], row
        )
        details[nct] = {**row, **info, "url": url, "observed": log["observed"]}
    years = {pid: group[0]["year"] for pid, group in selection["targets"].items()}
    return {
        "scope": "gap_registry_review_only",
        "credit": False,
        "clinical_transfer": False,
        "manifest_sha256": sha(manifest),
        "links": links,
        "reviews": details,
        "chronology": chronology(links, dates, years),
    }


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
        partial = next(
            t["protocolSection"]
            for t in index["studies"]
            if t["protocolSection"]["identificationModule"]["nctId"] == nct
        )
        info = check_details(trial, nct, ids, links, partial, row)
        details[nct] = {**row, **info, "url": url, "observed": log["observed"]}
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
    mode.add_argument(
        "--gaps",
        type=Path,
        help="Frozen triage to scan for studies with or without qualified partners",
    )
    parser.add_argument(
        "--terms",
        type=Path,
        help="Explicit additional names used only to find registry leads",
    )
    parser.add_argument(
        "--reuse",
        type=Path,
        action="append",
        default=[],
        help="Prior reference manifest with unchanged PMID and abstract to skip",
    )
    parser.add_argument("--size", type=int, default=50)
    parser.add_argument(
        "--gap-plan",
        type=Path,
        help="Check a saved multi-page selection with its review manifest",
    )
    args = parser.parse_args()
    if args.gap_plan and not args.manifest:
        parser.error("--gap-plan requires --manifest")
    if args.gaps:
        if not args.terms or args.pmid or args.previous or args.cache:
            parser.error("--gaps requires --terms and supports --reuse and --size")
        print(
            json.dumps(
                gap_plan(args.gaps, args.terms, args.reuse, args.size),
                ensure_ascii=False,
                indent=2,
            )
        )
        raise SystemExit
    if args.terms or args.reuse or args.size != 50:
        parser.error("--terms, --reuse and --size require --gaps")
    if args.manifest and (args.previous or args.pmid):
        parser.error("Incremental plans require --through")
    if args.manifest and not args.cache:
        parser.error("Replay requires --cache")
    result = (
        plan(args.through, previous=args.previous, pmids=args.pmid)
        if args.through
        else gap_replay(args.cache, args.gap_plan, args.manifest)
        if args.gap_plan
        else replay(args.cache, args.manifest)
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
