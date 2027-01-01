"""Reconcile reviewed enrollment counts without substituting analysis denominators."""

import argparse
import hashlib
import json
import re
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRIAGE = runpy.run_path(str(ROOT / "scripts/atc3_triage.py"))
DATA = ROOT / "docs/architecture/atc3"


def compare(info, reported, analyzed=None):
    registered, kind = info["count"], info["type"]
    numbers = [registered, reported]
    if analyzed is not None:
        numbers.append(analyzed)
    if any(type(n) is not int or n <= 0 for n in numbers) or (
        analyzed is not None and analyzed > reported
    ):
        raise ValueError("Check enrollment vs analysis population")
    if kind == "ESTIMATED":
        return "planned_only"
    if kind != "ACTUAL":
        raise ValueError("Missing enrollment type")
    return "different_actual" if registered != reported else "same_total_only"


def reconcile(plan, trial, article):
    protocol = trial["protocolSection"]
    nct, pmid = plan["nct"], plan["pmid"]
    refs = protocol["referencesModule"]["references"]
    abstract = article["abstract"]
    arms = [a["label"] for a in protocol["armsInterventionsModule"]["armGroups"]]
    if (
        protocol["identificationModule"]["nctId"] != nct
        or not any(r.get("pmid") == pmid for r in refs)
        or article["pmid"] != pmid
        or not re.search(rf"\b{re.escape(nct)}\b", abstract)
        or hashlib.sha256(abstract.encode()).hexdigest() != plan["abstract_sha256"]
        or len(arms) < 2
        or len(set(arms)) != len(arms)
        or sorted(arms) != sorted(plan["arms"])
        or trial["hasResults"] is not False
        or "resultsSection" in trial
    ):
        raise ValueError("Review registry identity, publication, arms and new results")
    info = protocol["designModule"]["enrollmentInfo"]
    return {
        **plan,
        "url": f"https://clinicaltrials.gov/api/v2/studies/{nct}",
        "last_update": protocol["statusModule"]["lastUpdatePostDateStruct"],
        "registered": info,
        "posted_results": False,
        "status": compare(info, plan["reported"], plan["analyzed"]),
    }


def screen(cache, tag, plans):
    if not re.fullmatch(r"s[0-9]+", tag) or not plans:
        raise ValueError("Expected batch and plans")
    receipts = json.loads((DATA / f"{tag}-receipts.json").read_bytes())
    records = {}
    for plan in plans:
        nct, pmid = plan["nct"], plan["pmid"]
        if not re.fullmatch(r"NCT[0-9]{8}", nct) or pmid in records:
            raise ValueError("Unexpected registration or duplicate report")
        receipt = receipts[plan["receipt"]]
        items = TRIAGE["verified_articles"](receipt, cache)
        (article,) = [item for item in items if item["pmid"] == pmid]
        raw = (cache / "review" / f"{tag}-{nct}.json").read_bytes()
        records[pmid] = {
            **reconcile(plan, json.loads(raw), article),
            "capture_sha256": hashlib.sha256(raw).hexdigest(),
            "receipt_sha256": receipt["sha256"],
        }
    return {
        "scope": "enrollment_only",
        "credit": False,
        "clinical_transfer": False,
        "records": records,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("tag")
    args = parser.parse_args()
    plans = (
        json.loads((DATA / f"{args.tag}-enrollment-plan.json").read_bytes())
        if re.fullmatch(r"s[0-9]+", args.tag)
        else []
    )
    print(json.dumps(screen(args.cache, args.tag, plans), ensure_ascii=False, indent=2))
