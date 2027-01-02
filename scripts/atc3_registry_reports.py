"""Check repeated NCT mentions against registry publications and participant flow."""

import argparse
import hashlib
import json
import re
import runpy
from datetime import date
from pathlib import Path
from xml.etree import ElementTree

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


def chronology(status):
    """A submission, public posting and study start can be three distinct dates."""
    start = status.get("startDateStruct", {})
    posted = status.get("studyFirstPostDateStruct", {})
    submitted = status.get("studyFirstSubmitDate")

    def full(value):
        if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
        ):
            return None
        return date.fromisoformat(value)

    first = full(submitted)
    actual = full(start.get("date")) if start.get("type") == "ACTUAL" else None
    public = full(posted.get("date")) if posted.get("type") == "ACTUAL" else None
    if first and public and public < first:
        raise ValueError("Posting precedes submission")

    def compare(value):
        if not value or not actual:
            return "unknown"
        return "before" if value < actual else "after" if value > actual else "same_day"

    return {
        "start": start,
        "submitted": submitted,
        "posted": posted,
        "submission_vs_start": compare(first),
        "posting_vs_start": compare(public),
    }


def registration_source(root, trial, pid, nct, body_ids, reviewed):
    """Keep other trials mentioned in the discussion separate from this report."""
    headings = {"trial registration", "clinical trial registration"}
    sections = [
        sec
        for sec in root.findall("./front/article-meta/abstract//sec")
        if (sec.findtext("title") or "").casefold().strip() in headings
    ]
    ids = [re.findall(r"\bNCT[0-9]{8}\b", " ".join(sec.itertext())) for sec in sections]
    if ids and ids != [[nct]]:
        raise ValueError("Ambiguous trial registration")
    if not reviewed:
        if body_ids != {nct}:
            raise ValueError("Changed trial identity")
        return {}
    other = reviewed["other_trials"]
    if (
        set(other) != body_ids - {nct}
        or not all(x.strip() for x in other.values())
        or not ids
    ):
        raise ValueError("Review all other trials")
    linked = inspect_trial(trial, nct, [pid])
    if body_ids != {nct} and "RESULT" not in linked["references"][pid]:
        raise ValueError("Missing reciprocal result link")
    return {"registry_check": linked}


def outcome_slice(trial, selection, *, interval=None):
    """Read a named result and keep its analysis denominators apart from flow."""

    def unique(rows, title):
        hits = [row for row in rows if row.get("title") == title]
        if len(hits) != 1:
            raise ValueError("Missing or ambiguous outcome")
        return hits[0]

    def group_map(rows, field):
        values = {}
        for row in rows:
            group = row[field]
            if not group or group in values:
                raise ValueError("Repeated group")
            values[group] = row
        return values

    if not trial["hasResults"]:
        raise ValueError("No posted results")
    row = unique(
        trial["resultsSection"]["outcomeMeasuresModule"]["outcomeMeasures"],
        selection["measure"],
    )
    point = unique(row["classes"], selection["time"])
    definitions = {
        None: ("PRIMARY", "MEAN", "Standard Deviation"),
        "response": ("PRIMARY", "NUMBER", "90% Confidence Interval"),
        "duration": ("SECONDARY", "MEDIAN", "95% Confidence Interval"),
        "primary_duration": ("PRIMARY", "MEDIAN", "95% Confidence Interval"),
    }
    if (
        (row["type"], row["paramType"], row["dispersionType"])
        != definitions.get(interval)
        or row["reportingStatus"] != "POSTED"
        or row["unitOfMeasure"] != selection["unit"]
        or not selection["unit"].strip()
        or len(point["categories"]) != 1
        or len(row["denoms"]) != 1
        or row["denoms"][0]["units"] != "Participants"
    ):
        raise ValueError("Different outcome definition")
    groups = group_map(row["groups"], "id")
    counts = group_map(row["denoms"][0]["counts"], "groupId")
    data = group_map(point["categories"][0]["measurements"], "groupId")
    if not groups or not groups.keys() == counts.keys() == data.keys():
        raise ValueError("Incomplete outcome groups")
    result = {}
    for group, item in groups.items():
        n = counts[group]["value"]
        if interval:
            values = data[group]
            fields = ("value", "lowerLimit", "upperLimit")
            numeric = r"[0-9]+(?:[.][0-9]+)?"
            missing = values.get("upperLimit") == "NA"
            if (
                not re.fullmatch(r"[1-9][0-9]*", n)
                or (
                    missing
                    and (
                        interval != "duration" or not values.get("comment", "").strip()
                    )
                )
                or any(
                    not re.fullmatch(numeric, values.get(k, ""))
                    for k in (fields[:2] if missing else fields)
                )
                or float(values["lowerLimit"]) > float(values["value"])
                or (
                    not missing and float(values["value"]) > float(values["upperLimit"])
                )
                or (
                    interval == "response"
                    and (
                        selection["unit"] != "proportion of participants"
                        or float(values["upperLimit"]) > 1
                    )
                )
            ):
                raise ValueError("Unverified interval")
            result[group] = {
                "arm": item["title"],
                "denominator": int(n),
                "parameter": row["paramType"],
                "interval": row["dispersionType"],
                **{k: values[k] for k in fields},
            }
            continue
        if not re.fullmatch(r"[1-9][0-9]*", n) or not all(
            re.fullmatch(r"[0-9]+(?:[.][0-9]+)?", data[group].get(field, ""))
            for field in ("value", "spread")
        ):
            raise ValueError("Unverified dose summary")
        result[group] = {
            "arm": item["title"],
            "denominator": int(n),
            "mean": data[group]["value"],
            "sd": data[group]["spread"],
        }
    return result


def registry_capture(cache, tag, nct, digest):
    if not re.fullmatch("NCT[0-9]{8}", nct) or not re.fullmatch("[a-z0-9]+", tag):
        raise ValueError("Invalid registration review")
    path = cache / "review" / f"{tag}-{nct}.raw"
    log = read(path.with_suffix(".log"))
    url = f"https://clinicaltrials.gov/api/v2/studies/{nct}"
    if (
        sha(path) != log["sha256"]
        or sha(path) != digest
        or log["request"] != url
        or log["response"] != f"200 {url} application/json"
        or path.stat().st_size != log["size"]
    ):
        raise ValueError("Changed registry capture")
    return path, log, url


def outcome_rank(trial, pid, abstract, note):
    """Replay a reviewed endpoint comparison without inferring selective reporting."""
    nct = note["nct"]
    section = trial["protocolSection"]
    summary = inspect_trial(trial, nct, [pid])
    if set(re.findall(r"\bNCT[0-9]{8}\b", abstract)) != {nct} or summary["references"][
        pid
    ] not in (["DERIVED"], ["RESULT"]):
        raise ValueError("Unverified publication link")
    phrase = note["primary_phrase"]
    if (
        not re.match(r"the primary outcome was ", phrase, re.I)
        or not phrase[len("the primary outcome was ") :].strip()
        or abstract.count(phrase) != 1
    ):
        raise ValueError("Missing or ambiguous primary outcome")
    start = abstract.index(phrase)
    outcomes = section["outcomesModule"]
    match = note["registry_phrase"]
    if not match.strip():
        raise ValueError("Empty registered measure")
    hits = []
    for group in ("primaryOutcomes", "secondaryOutcomes", "otherOutcomes"):
        for i, row in enumerate(outcomes.get(group, [])):
            if match.casefold() in row["measure"].casefold():
                hits.append((group, i))
    if len(hits) != 1 or not outcomes.get("primaryOutcomes"):
        raise ValueError("Missing or ambiguous registered measure")
    group, index = hits[0]
    return {
        **summary,
        "dates": chronology(section["statusModule"]),
        "abstract_primary_span": [start, start + len(phrase)],
        "registry_group": group,
        "registry_index": index,
        "primary_measures": [r["measure"] for r in outcomes["primaryOutcomes"]],
        "registered_measure": outcomes[group][index],
        "status": "check_definition"
        if group == "primaryOutcomes"
        else "check_rank_difference",
    }


def audit_outcomes(cache, receipts, preflight, plan):
    gate = runpy.run_path(str(Path(__file__).with_name("atc3_preflight.py")))["replay"](
        cache, preflight
    )
    if gate["inputs"].get(receipts.name) != sha(receipts):
        raise ValueError("Changed search selection")
    result = {}
    for pid, note in read(plan).items():
        record = gate["records"][pid]
        if (
            record["holds"]
            or record["title_matches"]
            or not record["abstract_sha256"]
            or not note["basis"].strip()
            or not note["next_step"].strip()
        ):
            raise ValueError("Unverified study or missing interpretation")
        path, log, url = registry_capture(
            cache, note["tag"], note["nct"], note["registry_sha256"]
        )
        page = cache / "hits" / (record["current"][0] + ".json")
        if sha(page) != gate["current_sha256"][record["current"][0]]:
            raise ValueError("Changed page")
        (abstract,) = (i["abstract"] for i in read(page)["items"] if i["pmid"] == pid)
        if hashlib.sha256(abstract.encode()).hexdigest() != record["abstract_sha256"]:
            raise ValueError("Changed abstract")
        result[pid] = {
            **note,
            **outcome_rank(read(path), pid, abstract, note),
            "abstract_sha256": record["abstract_sha256"],
            "url": url,
            "observed": log["observed"],
        }
    if not result:
        raise ValueError("No outcome reviews")
    return {
        "scope": "registered_outcome_review_only",
        "credit": False,
        "clinical_transfer": False,
        "through": gate["through"],
        "inputs": {p.name: sha(p) for p in (receipts, preflight, plan)},
        "records": result,
    }


def audit_dates(cache, receipts, preflight, plan):
    """Bind the reviewed paper to a registry snapshot. Never establish efficacy."""
    gate = runpy.run_path(str(Path(__file__).with_name("atc3_preflight.py")))["replay"](
        cache, preflight
    )
    if gate["inputs"].get(receipts.name) != sha(receipts):
        raise ValueError("Changed search selection")
    result = {}
    for pid, note in read(plan).items():
        nct, pmc, tag = note["nct"], note["pmc"], note["tag"]
        if (
            not re.fullmatch("NCT[0-9]{8}", nct)
            or not re.fullmatch("PMC[1-9][0-9]*", pmc)
            or not re.fullmatch("[a-z0-9]+", tag)
            or not note["next_step"].strip()
            or not note["basis"].strip()
        ):
            raise ValueError("Invalid registration review")
        record = gate["records"][pid]
        article = cache / "review" / (pmc + ".xml")
        if (
            record["holds"]
            or not record["abstract_sha256"]
            or sha(article) != note["xml_sha256"]
        ):
            raise ValueError("Unverified paper")
        root = ElementTree.parse(article)
        section_body = root.find("./body")
        body = " ".join(section_body.itertext()) if section_body is not None else ""
        if (
            root.findtext("./front/article-meta/article-id[@pub-id-type='pmid']") != pid
            or root.findtext("./front/article-meta/article-id[@pub-id-type='pmcid']")
            != pmc
        ):
            raise ValueError("Changed trial identity")
        path, log, url = registry_capture(cache, tag, nct, note["registry_sha256"])
        trial = read(path)
        section = trial["protocolSection"]
        if section["identificationModule"]["nctId"] != nct:
            raise ValueError("Changed trial registry")
        extra = registration_source(
            root,
            trial,
            pid,
            nct,
            set(re.findall(r"\bNCT[0-9]{8}\b", body)),
            note.get("registration_review"),
        )
        if "dose_summary" in note:
            extra["posted_groups"] = outcome_slice(trial, note["dose_summary"])
        result[pid] = {
            **note,
            **extra,
            "abstract_sha256": record["abstract_sha256"],
            "url": url,
            "observed": log["observed"],
            "dates": chronology(section["statusModule"]),
            "last_update": section["statusModule"]["lastUpdatePostDateStruct"],
            "enrollment": section["designModule"]["enrollmentInfo"],
            "has_results": trial["hasResults"],
        }
    if not result:
        raise ValueError("Missing registration review")
    return {
        "scope": "registry_timing_only",
        "credit": False,
        "clinical_transfer": False,
        "inputs": {p.name: sha(p) for p in (receipts, preflight, plan)},
        "records": result,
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
        path, log, url = registry_capture(cache, tag, nct, row["registry_sha256"])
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--outcomes",
        action="store_true",
        help="Check the reported primary outcome against one linked registry snapshot",
    )
    mode.add_argument(
        "--dates",
        action="store_true",
        help="Check trial dates against full-text identifiers",
    )
    args = parser.parse_args()
    build = audit_outcomes if args.outcomes else audit_dates if args.dates else audit
    print(
        json.dumps(
            build(args.cache, args.receipts, args.preflight, args.plan),
            ensure_ascii=False,
            indent=2,
        )
    )
