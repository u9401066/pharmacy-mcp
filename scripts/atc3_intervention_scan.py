"""Plan and replay a ClinicalTrials.gov intervention search independent of graph PMIDs."""

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def request_url(term, *, posted=False):
    if not re.fullmatch(r"[a-z0-9]+(?:[ -][a-z0-9]+)*", term):
        raise ValueError("Expected a literal intervention name")
    return "https://clinicaltrials.gov/api/v2/studies?" + urlencode(
        {
            "query.intr": f'"{term}"',
            **(
                {"filter.advanced": "AREA[HasResults]true"}
                if posted
                else {
                    "query.term": "(AREA[ReferenceType]RESULT OR AREA[ReferenceType]DERIVED)"
                }
            ),
            "fields": "NCTId,BriefTitle,OverallStatus,EnrollmentCount,ReferencePMID,ReferenceType,InterventionName,InterventionOtherName,LastUpdatePostDate"
            + (",HasResults" if posted else ""),
            "pageSize": 1000,
            "countTotal": "true",
        }
    )


def extract(page, term, *, posted=False):
    """Keep explicit name hits separate from registry expansion. Neither proves exposure."""
    if page.get("nextPageToken") or len(page["studies"]) != page["totalCount"]:
        raise ValueError("Truncated registry page")
    hits = {}
    results = {}
    expanded = []
    seen = set()
    missing = []
    pattern = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.I)
    for study in page["studies"]:
        protocol = study["protocolSection"]
        nct = protocol["identificationModule"]["nctId"]
        if not re.fullmatch("NCT[0-9]{8}", nct) or nct in seen:
            raise ValueError("Invalid or repeated trial")
        seen.add(nct)
        arms = protocol.get("armsInterventionsModule", {}).get("interventions", [])
        literal = any(
            pattern.search(name)
            for arm in arms
            for name in [arm.get("name", ""), *arm.get("otherNames", [])]
        )
        if not literal:
            expanded.append(nct)
            if not posted:
                continue
        refs = {}
        for ref in protocol.get("referencesModule", {}).get("references", []):
            pid = ref.get("pmid")
            if ref.get("type") in ("RESULT", "DERIVED") and pid:
                if not re.fullmatch(r"[1-9][0-9]{0,11}", pid):
                    raise ValueError("Invalid PMID")
                refs.setdefault(pid, set()).add(ref["type"])
        if posted:
            if study.get("hasResults") is not True:
                raise ValueError("Expected posted results")
            stamp = protocol["statusModule"]["lastUpdatePostDateStruct"]["date"]
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", stamp):
                raise ValueError("Missing posted date")
            results[nct] = {
                "updated": datetime.fromisoformat(stamp).date().isoformat(),
                "literal": literal,
                "linked": bool(refs),
                "intervention_count": len(arms),
                "record_sha256": hashlib.sha256(
                    json.dumps(study, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest(),
            }
            if not literal:
                continue
        if refs:
            hits[nct] = {k: sorted(v) for k, v in sorted(refs.items())}
        else:
            missing.append(nct)
    return {
        **({"posted": dict(sorted(results.items()))} if posted else {}),
        "total": len(seen),
        "expanded_only": sorted(expanded),
        "missing_pmid": sorted(missing),
        "links": dict(sorted(hits.items())),
    }


def run(triage, selection, cache=None, previous=None):
    data = read(triage)
    plan = read(selection)
    if (
        data["scope"] != "reading_leads_only"
        or sha(triage) != plan["triage_sha256"]
        or not re.fullmatch(r"[a-z0-9]+", plan["tag"])
    ):
        raise ValueError("Unexpected gap selection")
    mode = plan.get("mode", "references")
    if mode not in ("references", "posted"):
        raise ValueError("Unknown intervention mode")
    posted = mode == "posted"
    report = {
        **({"mode": mode} if posted else {}),
        "scope": "intervention_search_only",
        "credit": False,
        "clinical_transfer": False,
        "selection_sha256": sha(selection),
        "through": data["through"],
        "pages": {},
    }
    links = {}
    for idx, entry in enumerate(plan["queries"]):
        term = entry["term"]
        if term in report["pages"]:
            raise ValueError("Duplicate term")
        row = data["records"][entry["name"]]
        path = f"review/{plan['tag']}i{idx}-trials.json"
        page = {
            "name": entry["name"],
            "seats": row["seats"],
            "needed": row["needed"],
            "request": request_url(term, posted=posted),
            "path": path,
        }
        report["pages"][term] = page
        if cache:
            capture = cache / path
            log = read(capture.with_suffix(".log"))
            if (
                log["request"] != page["request"]
                or log["term"] != term
                or log["sha256"] != sha(capture)
                or datetime.fromisoformat(log["observed"]).tzinfo is None
            ):
                raise ValueError("Changed intervention capture")
            page.update(
                observed=log["observed"],
                sha256=log["sha256"],
                **extract(read(capture), term, posted=posted),
            )
            for trial, papers in page["links"].items():
                for pid, kinds in papers.items():
                    links.setdefault(pid, []).append([term, trial, kinds])
    if cache:
        old = {}
        if previous:
            prior = read(previous)
            if (
                prior.get("mode", "references") != mode
                or prior["scope"] != report["scope"]
                or "delta" not in prior
            ):
                raise ValueError("Expected a completed prior scan")
            report["previous_sha256"] = sha(previous)
            for term, page in prior["pages"].items():
                for trial, papers in page["links"].items():
                    for pid, kinds in papers.items():
                        old.setdefault(pid, []).append([term, trial, kinds])
        report["delta"] = changes(links, old)
        if posted:
            report["trial_delta"] = trial_changes(
                report["pages"], prior["pages"] if previous else {}
            )
    elif previous:
        raise ValueError("Delta requires captures")
    return report


def trial_changes(pages, previous):
    """Track all NCT records, even if they have no linked PMID or only match an alias."""

    def by_trial(data):
        records = {}
        for term, page in data.items():
            for nct, row in page["posted"].items():
                records.setdefault(nct, {})[term] = row
        return records

    current = by_trial(pages)
    prior = by_trial(previous)
    return {
        "unique_trials": len(current),
        "without_result_pmid": sorted(
            n
            for n, terms in current.items()
            if not any(row["linked"] for row in terms.values())
        ),
        "added": sorted(current.keys() - prior.keys()),
        "changed": sorted(
            n for n in current.keys() & prior.keys() if current[n] != prior[n]
        ),
        "removed": sorted(prior.keys() - current.keys()),
    }


def changes(links, old):
    revisit = sorted(
        (p for p, v in links.items() if sorted(old.get(p, [])) != sorted(v)), key=int
    )
    return {
        "pmids": len(links),
        "revisit": revisit,
        "removed": sorted(old.keys() - links.keys(), key=int),
        "unchanged": len(links) - len(revisit),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("triage", type=Path)
    cli.add_argument("selection", type=Path)
    cli.add_argument("--cache", type=Path)
    cli.add_argument("--previous", type=Path)
    print(json.dumps(run(**vars(cli.parse_args())), ensure_ascii=False, indent=2))
