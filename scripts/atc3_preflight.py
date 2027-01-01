"""Check repeat hits against overlapping archive pages before drafting a new batch."""

import argparse
import hashlib
import json
import re
import runpy
from collections import Counter, defaultdict
from pathlib import Path

PUB = runpy.run_path(str(Path(__file__).with_name("atc3_publication_status.py")))
T = PUB["M"]
action = runpy.run_path(str(Path(__file__).with_name("atc3_recheck_delta.py")))[
    "action"
]
read, sha = T["read"], T["sha"]


def title_key(title):
    # Punctuation, case and a notice prefix may differ. Never infer a DOI.
    return " ".join(
        PUB["PREFIX"].sub("", title, count=1).strip(" .:").casefold().split()
    )


def case_trial_hint(item):
    """Find mixed indexing and trial mentions, including negated statements."""
    types = item.get("publication_types") or []
    if not any(t.casefold() in {"case report", "case reports"} for t in types):
        return None
    if any(
        re.search(r"\bclinical trial\b|\brandomi[sz]ed controlled trial\b", t, re.I)
        for t in types
    ):
        return "mixed_index"
    if re.search(
        r"\brandomi[sz]ed\b|\bdouble[ -]masked\b", item.get("abstract") or "", re.I
    ):
        return "text_only"
    return None


def participant_counts(outcome):
    """Bind one posted binary outcome to its own arm IDs and actual denominators."""
    if (
        outcome["reportingStatus"] != "POSTED"
        or outcome["paramType"] != "COUNT_OF_PARTICIPANTS"
        or outcome["unitOfMeasure"] != "Participants"
        or not outcome.get("timeFrame")
    ):
        raise ValueError("Expected a posted participant count")
    (denom,) = outcome["denoms"]
    (strata,) = outcome["classes"]
    (category,) = strata["categories"]
    if denom["units"] != "Participants":
        raise ValueError("Wrong denominator unit")
    arms = {g["id"]: g["title"] for g in outcome["groups"]}
    if (
        len(arms) < 2
        or len(arms) != len(outcome["groups"])
        or not all(arms)
        or not all(arms.values())
    ):
        raise ValueError("Invalid arm identifiers")

    def counts(rows):
        values = {r["groupId"]: r["value"] for r in rows}
        if (
            values.keys() != arms.keys()
            or len(rows) != len(arms)
            or any(not re.fullmatch(r"[0-9]+", str(v)) for v in values.values())
        ):
            raise ValueError("Unmatched participant counts")
        return {k: int(v) for k, v in values.items()}

    totals = counts(denom["counts"])
    events = counts(category["measurements"])
    if any(not totals[k] or totals[k] < events[k] for k in arms):
        raise ValueError("Impossible participant counts")
    comparisons = []
    for analysis in outcome.get("analyses", []):
        ids = analysis["groupIds"]
        if len(ids) != 2 or len(set(ids)) != 2 or not set(ids) <= arms.keys():
            raise ValueError("Expected two distinct registered arms")
        comparisons.append(
            {
                k: v
                for k, v in analysis.items()
                if k
                in (
                    "groupIds",
                    "pValue",
                    "statisticalMethod",
                    "paramType",
                    "paramValue",
                    "ciPctValue",
                    "ciNumSides",
                    "ciLowerLimit",
                    "ciUpperLimit",
                )
            }
        )
    return {
        "time": outcome["timeFrame"],
        "arms": {
            k: {"name": v, "events": events[k], "n": totals[k]} for k, v in arms.items()
        },
        "comparisons": comparisons,
    }


def case_comparisons(papers, rows):
    """Find separate human case and trial records with shared indexing for reading."""
    cases = {}
    trials = defaultdict(set)
    terms = {}
    excluded = {
        "humans",
        "animals",
        "male",
        "female",
        "aged",
        "adult",
        "child",
        "middle aged",
        "adolescent",
        "young adult",
        "infant",
        "aged, 80 and over",
        "risk factors",
        "drug interactions",
        "treatment outcome",
        "time factors",
        "follow-up studies",
        "double-blind method",
        "cross-over studies",
        "drug therapy, combination",
        "dose-response relationship, drug",
        "retrospective studies",
        "prospective studies",
    }
    for pid, item in papers.items():
        mesh = {v.casefold() for v in item.get("mesh_terms") or []}
        if (
            "humans" not in mesh
            or not rows[pid]["abstract_sha256"]
            or rows[pid]["holds"]
        ):
            continue
        types = {v.casefold() for v in item.get("publication_types") or []}
        terms[pid] = mesh - excluded
        if types & {"case reports", "case report"}:
            if "drug interactions" in mesh:
                cases[pid] = terms[pid]
        elif types & {
            "clinical trial",
            "randomized controlled trial",
            "controlled clinical trial",
        }:
            for term in terms[pid]:
                trials[term].add(pid)

    def mentions(pid, term):
        row = papers[pid]
        return bool(
            re.search(
                r"(?<!\w)" + re.escape(term) + r"(?!\w)",
                (row.get("title") or "") + " " + row["abstract"],
                re.I,
            )
        )

    matches = []
    for case, keys in sorted(cases.items()):
        candidates = Counter(pid for key in keys for pid in trials[key])
        for trial, count in sorted(candidates.items()):
            if count < 2:
                continue
            shared = sorted(keys & terms[trial])
            literals = [
                term
                for term in shared
                if mentions(case, term) and mentions(trial, term)
            ]
            if literals:
                matches.append(
                    {
                        "case": case,
                        "trial": trial,
                        "shared_mesh": shared,
                        "shared_literals": literals,
                        "credit": False,
                        "clinical_transfer": False,
                    }
                )
    return matches


def collect(cache, prior, status, fresh, *, case_trials=False, compare_cases=False):
    queue, alerts = read(prior), read(status)
    if (
        alerts["sweep_sha256"] != sha(prior)
        or alerts["through"] != queue["through"]
        or not set(queue["receipts"].values()) <= set(alerts["receipt_files"])
        or fresh.name in queue["receipts"]
    ):
        raise ValueError("Mixed history")
    selection = read(fresh)
    reuse = set(selection) == {"reuse_searches"}
    current = {} if reuse else selection
    ids = selection["reuse_searches"] if reuse else [r["id"] for r in current.values()]
    if not isinstance(ids, list) or not all(isinstance(k, str) and k for k in ids):
        raise ValueError("Invalid search selection")
    keys = set(ids)
    if not keys or len(keys) != len(ids):
        raise ValueError("Empty or repeated receipt")
    # Select only from the locked history. Never trust a caller's copy of a receipt.
    historical = []
    for name, digest in queue["receipts"].items():
        path = prior.parent / name
        if path.name != name or sha(path) != digest:
            raise ValueError("Changed receipt")
        for r in read(path).values():
            if r["id"] in keys:
                if not reuse:
                    raise ValueError("Previously used search")
                if current.setdefault(r["id"], r) != r:
                    raise ValueError("Ambiguous archived search")
            else:
                historical.append(r)
    if reuse and current.keys() != keys:
        raise ValueError("Unknown archived search")
    wanted = {p for r in current.values() for p in r["pmids"]}
    historical = [r for r in historical if not wanted.isdisjoint(r["pmids"])]
    papers = {}
    versions = defaultdict(lambda: defaultdict(set))
    flagged = defaultdict(set)
    notices = defaultdict(set)
    seen = set()
    hashes = {}
    for r in [*historical, *current.values()]:
        key = r["id"]
        if key in seen:
            if hashes[key] != r["sha256"]:
                raise ValueError("Conflicting receipt ID")
            continue
        seen.add(key)
        hashes[key] = r["sha256"]
        for item in T["verified_articles"](r, cache):
            pid = item["pmid"]
            flags = PUB["flags"](item)
            if flags and item.get("title"):
                notices[title_key(item["title"])].add(pid)
            if pid not in wanted:
                continue
            flagged[pid].update(flags)
            material = [
                item.get(k)
                for k in ("title", "abstract", "publication_types", "mesh_terms")
            ]
            digest = hashlib.sha256(
                json.dumps(material, sort_keys=True).encode()
            ).hexdigest()
            versions[pid][digest].add(key)
            if key in keys:
                papers[pid] = item
    rows = {}
    hints = {}
    for pid, item in sorted(papers.items()):
        reasons = sorted(flagged[pid])
        if pid in alerts["pending"]:
            reasons.append("prior_alert")
        if len(versions[pid]) > 1 or pid in queue["conflicts"]:
            reasons.append("version_conflict")
        linked = sorted(notices[title_key(item["title"])] - {pid})
        if linked:
            reasons.append("check_related_notice")
        abstract = item.get("abstract")
        hits = sorted({k for searches in versions[pid].values() for k in searches})
        rows[pid] = {
            "current": [k for k in hits if k in keys],
            "previous": [k for k in hits if k not in keys],
            "action": action(item, bool(reasons)),
            "holds": reasons,
            "title_matches": linked,
            "abstract_sha256": hashlib.sha256(abstract.encode()).hexdigest()
            if abstract and not reasons
            else None,
        }
        if case_trials and (hint := case_trial_hint(item)):
            hints[pid] = {
                "reason": hint,
                "types": item["publication_types"],
                "credit": False,
                "holds": reasons,
            }
    return {
        "scope": "preflight_only",
        **(
            {"case_comparisons": case_comparisons(papers, rows)}
            if compare_cases
            else {}
        ),
        **({"case_trial_hints": hints} if case_trials else {}),
        "credit": False,
        "clinical_transfer": False,
        "through": queue["through"],
        "inputs": {p.name: sha(p) for p in (prior, status, fresh)},
        "current_sha256": {key: hashes[key] for key in sorted(keys)},
        "counts": {
            "new_searches": 0 if reuse else len(keys),
            **({"reused_searches": len(keys)} if reuse else {}),
            "historical_searches": queue["counts"]["searches"],
            "historical_pages_read": len(seen if reuse else seen - keys),
            "pmids": len(rows),
            "repeated": len(rows)
            if reuse
            else sum(bool(r["previous"]) for r in rows.values()),
        },
        "actions": dict(sorted(Counter(r["action"] for r in rows.values()).items())),
        "records": rows,
    }


def replay(cache, path):
    """Bind a preflight to the same archive and the current local captures."""
    report = read(path)
    files = {}
    for name, digest in report["inputs"].items():
        source = path.parent / name
        if source.name != name or sha(source) != digest:
            raise ValueError("Changed preflight input")
        files[name] = source
    tag = report["through"].split("-", 1)[1]
    prior = files.pop(f"sweep-114-{tag}.json")
    status = files.pop(f"{tag}-status.json")
    (fresh,) = files.values()
    if (
        collect(
            cache,
            prior,
            status,
            fresh,
            case_trials="case_trial_hints" in report,
            compare_cases="case_comparisons" in report,
        )
        != report
    ):
        raise ValueError("Changed preflight")
    return report


def check_selection(report, row):
    """A read priority never substitutes for review. Reject quarantined evidence."""
    for key in row["searches"]:
        if key not in report["current_sha256"]:
            raise ValueError("Search outside preflight")
    for finding in row["findings"]:
        pid = finding["pmid"]
        item = report["records"].get(pid)
        if (
            not item
            or item["holds"]
            or not item["abstract_sha256"]
            or not set(row["searches"]).intersection(item["current"])
        ):
            raise ValueError(f"Unverified or quarantined PMID {pid}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("cache", "prior", "status", "fresh"):
        parser.add_argument(key, type=Path)
    parser.add_argument(
        "--case-trials",
        action="store_true",
        help="Flag trial mentions on case reports without changing eligibility",
    )
    parser.add_argument(
        "--compare-cases",
        action="store_true",
        help="Link separate case and trial PMIDs by shared human indexing for review",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            collect(
                args.cache,
                args.prior,
                args.status,
                args.fresh,
                case_trials=args.case_trials,
                compare_cases=args.compare_cases,
            ),
            indent=2,
            ensure_ascii=False,
        )
    )
