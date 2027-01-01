"""Group verified abstracts by NCT or paired EudraCT and ISRCTN identifiers. Never combine endpoints or enrollments."""

import argparse
import hashlib
import json
import re
import runpy
from collections import defaultdict
from pathlib import Path

ENROLLMENT = runpy.run_path(str(Path(__file__).with_name("atc3_trial_enrollment.py")))
TRIAGE = ENROLLMENT["TRIAGE"]
sha, read = TRIAGE["sha"], TRIAGE["read"]


def paired_registration(text):
    """Require both labelled IDs, preserving only unambiguous reading leads."""
    eu = re.findall(
        r"\bEudraCT(?:\s+number)?[\s:,]*([0-9]{4}-(?:[0-9]{6}|[0-9]{3},[0-9]{3})-[0-9]{2})\b",
        text,
        re.I,
    )
    uk = re.findall(
        r"\b(?:ISRCTN?|International Standard RCT Number)(?:\s+number)?[\s:,]*N?([0-9]{8}|[0-9]{2},[0-9]{3},[0-9]{3})\b(?!,[0-9])",
        text,
        re.I,
    )
    if not (eu or uk):
        return None
    a = {v.replace(",", "") for v in eu}
    b = {v.replace(",", "") for v in uk}
    if len(a) != 1 or len(b) != 1 or re.search(r"\bNCT[0-9]{8}\b", text, re.I):
        return ()
    return (a.pop(), b.pop())


def group(pages, gate, *, paired=False):
    records = gate["records"]
    if gate["scope"] != "preflight_only" or gate["credit"] or gate["clinical_transfer"]:
        raise ValueError("Expected reading preflight")
    grouped = defaultdict(set)
    skipped = defaultdict(list)
    seen = defaultdict(set)
    for key, papers in pages.items():
        for paper in papers:
            pid = paper["pmid"]
            row = records[pid]
            if key not in row["current"] or key in seen[pid]:
                raise ValueError("Changed article membership")
            seen[pid].add(key)
            if row["holds"] or not row["abstract_sha256"]:
                continue
            abstract = paper["abstract"]
            if hashlib.sha256(abstract.encode()).hexdigest() != row["abstract_sha256"]:
                raise ValueError("Changed abstract")
            if paired:
                ids = paired_registration(abstract)
                if ids:
                    grouped[ids].add(pid)
                elif ids is not None:
                    skipped["check_registrations"].append(pid)
                continue
            numbers = sorted(set(re.findall(r"\bNCT[0-9]{8}\b", abstract)))
            if len(numbers) > 1:
                skipped["multiple_registrations"].append(pid)
            elif numbers:
                grouped[numbers[0]].add(pid)
    if set(records) != set(seen) or any(
        seen[pid] != set(row["current"]) for pid, row in records.items()
    ):
        raise ValueError("Incomplete preflight")
    for pid, row in records.items():
        if row["holds"]:
            skipped["hold"].append(pid)
        elif not row["abstract_sha256"]:
            skipped["no_abstract"].append(pid)
    if paired:
        mapping = defaultdict(set)
        for eu, uk in grouped:
            mapping[eu].add(uk)
            mapping[uk].add(eu)
        accepted = {}
        for (eu, uk), papers in grouped.items():
            if len(mapping[eu]) > 1 or len(mapping[uk]) > 1:
                skipped["discordant_ids"].extend(papers)
            else:
                accepted[f"EudraCT {eu} / ISRCTN {uk}"] = papers
        grouped = accepted
    return {
        "scope": "paired_registration_leads_only"
        if paired
        else "registration_leads_only",
        "credit": False,
        "clinical_transfer": False,
        "through": gate["through"],
        "review": {
            key: sorted(value)
            for key, value in sorted(grouped.items())
            if len(value) > 1
        },
        "search": {
            key: next(iter(value))
            for key, value in sorted(grouped.items())
            if len(value) == 1
        },
        "skipped": {key: sorted(set(ids)) for key, ids in sorted(skipped.items())},
    }


def links(cache, receipts, preflight, *, paired=False):
    pages = read(receipts)
    gate = read(preflight)
    if (
        gate["inputs"].get(receipts.name) != sha(receipts)
        or {k: v["sha256"] for k, v in pages.items()} != gate["current_sha256"]
        or any(k != v["id"] for k, v in pages.items())
    ):
        raise ValueError("Changed source pages")
    result = group(
        {
            k: TRIAGE["verified_articles"](receipt, cache)
            for k, receipt in pages.items()
        },
        gate,
        paired=paired,
    )
    return {**result, "inputs": {p.name: sha(p) for p in (receipts, preflight)}}


def reconcile(cache, receipts, preflight, plan):
    batch = links(cache, receipts, preflight)
    nct = plan["nct"]
    if not re.fullmatch(r"NCT[0-9]{8}", nct) or not re.fullmatch(
        r"[a-z0-9]+", plan["tag"]
    ):
        raise ValueError("Check registry capture")
    pmids = (plan["protocol"], plan["result"])
    if len(set(pmids)) != 2 or not set(pmids) <= set(batch["review"].get(nct, [])):
        raise ValueError("Check registration group")
    path = cache / "review" / f"{plan['tag']}-{nct}.raw"
    log = read(path.with_suffix(".log"))
    url = f"https://clinicaltrials.gov/api/v2/studies/{nct}"
    if (
        sha(path) != log["sha256"]
        or log["request"] != url
        or log["response"] != f"200 {url} application/json"
        or log["size"] != path.stat().st_size
        or sha(path) != plan["registry_sha256"]
    ):
        raise ValueError("Changed registration")
    trial = read(path)
    module = trial["protocolSection"]["armsInterventionsModule"]
    if {arm["label"]: arm["interventionNames"] for arm in module["armGroups"]} != plan[
        "interventions"
    ]:
        raise ValueError("Check intervention names")
    if (
        any(type(n) is not int or n <= 0 for n in plan["randomized"].values())
        or sum(plan["randomized"].values()) != plan["reported"]
        or set(plan["randomized"]) != set(plan["interventions"])
    ):
        raise ValueError("Check arm totals")
    receipt = read(receipts)[plan["receipt"]]
    page = TRIAGE["verified_articles"](receipt, cache)
    for pid in pmids:
        (article,) = [paper for paper in page if paper["pmid"] == pid]
        item = {
            "nct": nct,
            "pmid": pid,
            "arms": sorted(plan["interventions"]),
            "abstract_sha256": read(preflight)["records"][pid]["abstract_sha256"],
            "reported": plan["reported"],
            "analyzed": plan["analyzed"],
        }
        matched = ENROLLMENT["reconcile"](item, trial, article)
    return {
        **plan,
        "scope": "registration_review_only",
        "credit": False,
        "clinical_transfer": False,
        "inputs": batch["inputs"],
        "url": url,
        "observed": log["observed"],
        "registered": matched["registered"],
        "enrollment_check": matched["status"],
        "last_update": matched["last_update"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "receipts", "preflight"):
        parser.add_argument(name, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plan", type=Path)
    mode.add_argument(
        "--paired-registrations",
        action="store_true",
        help="Require both EudraCT and ISRCTN identifiers for a reading lead",
    )
    args = parser.parse_args()
    data = (
        reconcile(args.cache, args.receipts, args.preflight, read(args.plan))
        if args.plan
        else links(
            args.cache, args.receipts, args.preflight, paired=args.paired_registrations
        )
    )
    print(json.dumps(data, ensure_ascii=False, indent=2))
