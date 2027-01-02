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


def request_url(term):
    if not re.fullmatch(r"[a-z0-9]+(?:[ -][a-z0-9]+)*", term):
        raise ValueError("Expected a literal intervention name")
    return "https://clinicaltrials.gov/api/v2/studies?" + urlencode(
        {
            "query.intr": f'"{term}"',
            "query.term": "(AREA[ReferenceType]RESULT OR AREA[ReferenceType]DERIVED)",
            "fields": "NCTId,BriefTitle,OverallStatus,EnrollmentCount,ReferencePMID,ReferenceType,InterventionName,InterventionOtherName,LastUpdatePostDate",
            "pageSize": 1000,
            "countTotal": "true",
        }
    )


def extract(page, term):
    """Keep explicit name hits separate from registry expansion. Neither proves exposure."""
    if page.get("nextPageToken") or len(page["studies"]) != page["totalCount"]:
        raise ValueError("Truncated registry page")
    hits = {}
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
        if not any(
            pattern.search(name)
            for arm in arms
            for name in [arm.get("name", ""), *arm.get("otherNames", [])]
        ):
            expanded.append(nct)
            continue
        refs = {}
        for ref in protocol.get("referencesModule", {}).get("references", []):
            pid = ref.get("pmid")
            if ref.get("type") in ("RESULT", "DERIVED") and pid:
                if not re.fullmatch(r"[1-9][0-9]{0,11}", pid):
                    raise ValueError("Invalid PMID")
                refs.setdefault(pid, set()).add(ref["type"])
        if refs:
            hits[nct] = {k: sorted(v) for k, v in sorted(refs.items())}
        else:
            missing.append(nct)
    return {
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
    report = {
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
            "request": request_url(term),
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
                **extract(read(capture), term),
            )
            for trial, papers in page["links"].items():
                for pid, kinds in papers.items():
                    links.setdefault(pid, []).append([term, trial, kinds])
    if cache:
        old = {}
        if previous:
            prior = read(previous)
            if prior["scope"] != report["scope"] or "delta" not in prior:
                raise ValueError("Expected a completed prior scan")
            report["previous_sha256"] = sha(previous)
            for term, page in prior["pages"].items():
                for trial, papers in page["links"].items():
                    for pid, kinds in papers.items():
                        old.setdefault(pid, []).append([term, trial, kinds])
        report["delta"] = changes(links, old)
    elif previous:
        raise ValueError("Delta requires captures")
    return report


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
