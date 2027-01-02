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


# The wording only suggests where to read. It does not establish how many
# components were tested separately, whether the doses matched or even that
# the comparator in the abstract belongs to this trial.
SINGLE = re.compile(
    r"\b(?:alone|individually|separately|monotherap(?:y|ies)|single agents?)\b", re.I
)
JOINT = re.compile(
    r"\b(?:in combination|combination(?:s)?|combined|together|co[- ]?administ\w*|concomitant\w*|plus)\b",
    re.I,
)
HUMAN = re.compile(
    r"\b(?:patients?|volunteers?|participants?|subjects?|healthy (?:men|women|adults?))\b",
    re.I,
)
MULTI = re.compile(r"\b(?:(?:[34]|three|four)[ -](?:arms?|groups?)|factorial)\b", re.I)


SPECIES = re.compile(
    r"\b(?:dogs?|canine|beagles?|cats?|feline|piglets?|pigs?|porcine|swine|"
    r"mice|mouse|murine|rats?|rabbits?|sheep|ovine|monkeys?|macaques?)\b",
    re.I,
)


FERTILITY = re.compile(r"\bin vitro(?:</i>)? fertili[sz]ation\b", re.I)


def experiment_context(papers, rows):
    """Split broad experiment flags for reading without clearing any hold."""
    groups = defaultdict(list)
    mentions = {}
    for pid, row in rows.items():
        if row["action"] != "check_species" or row["holds"]:
            continue
        item = papers[pid]
        abstract = item["abstract"]
        if (
            not abstract
            or hashlib.sha256(abstract.encode()).hexdigest() != row["abstract_sha256"]
        ):
            raise ValueError("Changed experiment abstract")
        fields = {"title": item["title"], "abstract": abstract}
        fertility = {}
        remaining = []
        for key, text in fields.items():
            matches = list(FERTILITY.finditer(text))
            if matches:
                fertility[key] = [list(m.span()) for m in matches]
            other = T["EXPERIMENT"].search(FERTILITY.sub(" ", text))
            if other:
                remaining.append(other.group().lower())
        if fertility:
            mentions[pid] = fertility
        mesh = {x.casefold() for x in item.get("mesh_terms") or []}
        if "animals" in mesh or any(SPECIES.search(t) for t in fields.values()):
            group = "check_species"
        elif remaining:
            group = "check_experimental_context"
        elif fertility:
            group = "check_fertility_context"
        else:
            group = "check_unclassified"
        groups[group].append(pid)
    return {
        "credit": False,
        "clinical_transfer": False,
        "groups": {k: sorted(v, key=int) for k, v in sorted(groups.items())},
        "fertility_mentions": mentions,
    }


def species_hints(papers, rows):
    """Point to possible animal evidence without inferring the study population."""
    found = {}
    for pid, row in rows.items():
        if row["holds"] or row["action"] == "quarantine":
            continue
        item = papers[pid]
        abstract = item.get("abstract")
        if (
            not abstract
            or hashlib.sha256(abstract.encode()).hexdigest() != row["abstract_sha256"]
        ):
            continue
        mesh = {term.casefold() for term in item.get("mesh_terms") or []}
        fields = {"title": item.get("title") or "", "abstract": abstract}
        offsets = {
            field: list(hit.span())
            for field, text in fields.items()
            if (hit := SPECIES.search(text))
        }
        if offsets or "animals" in mesh:
            found[pid] = {
                "mentions": offsets,
                "animal_index": "animals" in mesh,
                "human_index": "humans" in mesh,
                "credit": False,
            }
    return found


def review_hints(papers, rows):
    """Keep evidence syntheses as routes to sources even when trial language matches."""
    found = {}
    for pid, row in rows.items():
        if row["holds"] or row["action"] == "quarantine":
            continue
        tags = papers[pid].get("publication_types") or []
        evidence_types = sorted(
            {
                tag
                for tag in tags
                if tag.casefold()
                in {
                    "review",
                    "systematic review",
                    "meta-analysis",
                    "scoping review",
                    "network meta-analysis",
                }
            }
        )
        title = papers[pid].get("title") or ""
        title_hint = bool(
            re.match(
                r"^\s*(?:(?:systematic|scoping) review|review|meta-analysis)\s*[:–—-]",
                title,
                re.I,
            )
        )
        if evidence_types or title_hint:
            found[pid] = {
                "types": evidence_types,
                "title_prefix": title_hint,
                "next": "check_references",
                "credit": False,
                "clinical_transfer": False,
            }
    return found


def arm_hints(papers, rows):
    """Return offsets into the original receipt, never extracted trial arms."""
    found = {}
    for pid, row in rows.items():
        if row["action"] != "read_other" or row["holds"]:
            continue
        item = papers[pid]
        abstract = item.get("abstract")
        if (
            not abstract
            or hashlib.sha256(abstract.encode()).hexdigest() != row["abstract_sha256"]
        ):
            continue
        if any(T["EXCLUDE"].search(t) for t in item.get("publication_types") or []):
            continue
        mesh = {term.casefold() for term in item.get("mesh_terms") or []}
        if "animals" in mesh or ("humans" not in mesh and not HUMAN.search(abstract)):
            continue
        for field in ("title", "abstract"):
            text = item.get(field) or ""
            joint = JOINT.search(text)
            if not joint:
                continue
            single = SINGLE.search(text)
            cue = single or MULTI.search(text)
            if not cue:
                continue
            found[pid] = {
                "reason": "single_and_joint" if single else "multiple_arms",
                "field": field,
                "cue": list(cue.span()),
                "joint": list(joint.span()),
                "credit": False,
            }
            if single:
                break
    return found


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


# A title-prefix match is a screening heuristic. Bind a separate interpretation
# to exact inputs, never change the original quarantine or release other PMIDs.
TITLE_REVIEWS = {
    "15481": (
        "8ea4379455b614724777867d95b9f5fdad4d0f5a18322cc25757dc8f8ab5105a",
        "480a9377bad7c7915aa452fd839067448b040c7179d7c3ca9751e8881ba28950",
        "67ada37c07b0ecaada14a6565957e4437e2aaab2b7ac565afee842c27d6575a5",
    )
}


def interpret_title(cache, status, fresh, rows, papers):
    decision = read(fresh)["title_review"]
    pid = decision["publication"]
    if pid not in TITLE_REVIEWS or sha(fresh) != TITLE_REVIEWS[pid][0]:
        raise ValueError("Unreviewed title interpretation")
    source = fresh.parent / decision["links"]
    if source.name != decision["links"] or sha(source) != TITLE_REVIEWS[pid][1]:
        raise ValueError("Changed notice review")
    links = read(source)
    capture = cache / links["file"]
    audit = runpy.run_path(str(Path(__file__).with_name("atc3_notice_links.py")))[
        "audit"
    ]
    if capture.name != links["file"] or audit(status, capture) != links:
        raise ValueError("Changed publication indexing")
    entry = links["records"][pid]
    history = read(status)["pending"][pid]
    row = rows[pid]
    article = papers[pid]
    if (
        entry["action"] != "review_title"
        or entry["pubmed_links"]
        or entry["epmc_links"]
        or not entry["vernacular_sha256"]
        or not entry["title_agrees"]
        or set(entry["publication_types"]) != {"Journal Article", "English Abstract"}
        or set(entry["publication_types"]) != set(entry["epmc_types"])
        or not article["abstract"]
        or entry["same_abstract_sha256"]
        != hashlib.sha256(article["abstract"].encode()).hexdigest()
        or entry["title_sha256"]
        != hashlib.sha256(article["title"].encode()).hexdigest()
        or not {
            "Humans",
            "Drug Interactions",
            *(n.capitalize() for n in decision["pair"]),
        }
        <= set(article["mesh_terms"])
        or set(row["current"] + row["previous"]) != history.keys()
        or any(v["flags"] != ["check_title"] for v in history.values())
        or row["holds"] != ["check_title", "prior_alert"]
        or row["title_matches"]
    ):
        raise ValueError("Inconsistent title evidence")
    return {
        **decision,
        "scope": "specific_title_only",
        "credit": False,
        "clinical_transfer": False,
        "original": row,
        "abstract_sha256": entry["same_abstract_sha256"],
        "links_sha256": sha(source),
        "selection_sha256": sha(fresh),
    }


def collect(
    cache,
    prior,
    status,
    fresh,
    *,
    case_trials=False,
    compare_cases=False,
    highlight_arms=False,
    highlight_species=False,
    highlight_experiments=False,
    highlight_reviews=False,
):
    report, _ = collect_with_articles(
        cache,
        prior,
        status,
        fresh,
        case_trials=case_trials,
        compare_cases=compare_cases,
        highlight_arms=highlight_arms,
        highlight_species=highlight_species,
        highlight_experiments=highlight_experiments,
        highlight_reviews=highlight_reviews,
    )
    return report


def collect_with_articles(
    cache,
    prior,
    status,
    fresh,
    *,
    case_trials=False,
    compare_cases=False,
    highlight_arms=False,
    highlight_species=False,
    highlight_experiments=False,
    highlight_reviews=False,
):
    """Keep the selected articles local for downstream screening in the same pass."""
    queue, alerts = read(prior), read(status)
    if (
        alerts["sweep_sha256"] != sha(prior)
        or alerts["through"] != queue["through"]
        or not set(queue["receipts"].values()) <= set(alerts["receipt_files"])
        or fresh.name in queue["receipts"]
    ):
        raise ValueError("Mixed history")
    selection = read(fresh)
    review = set(selection) == {"reuse_searches", "title_review"}
    reuse = review or set(selection) == {"reuse_searches"}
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
    species = species_hints(papers, rows) if highlight_species else {}
    report = {
        "scope": "preflight_only",
        **(
            {"experiment_context": experiment_context(papers, rows)}
            if highlight_experiments
            else {}
        ),
        **({"review_hints": review_hints(papers, rows)} if highlight_reviews else {}),
        **({"species_hints": species} if highlight_species else {}),
        **(
            {"title_review": interpret_title(cache, status, fresh, rows, papers)}
            if review
            else {}
        ),
        **(
            {"case_comparisons": case_comparisons(papers, rows)}
            if compare_cases
            else {}
        ),
        **(
            {
                "arm_hints": {
                    pid: hint
                    for pid, hint in arm_hints(papers, rows).items()
                    if pid not in species
                }
            }
            if highlight_arms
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
    return report, papers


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
            highlight_arms="arm_hints" in report,
            highlight_species="species_hints" in report,
            highlight_experiments="experiment_context" in report,
            highlight_reviews="review_hints" in report,
        )
        != report
    ):
        raise ValueError("Changed preflight")
    return report


def linked_holds():
    # An erratum may be immaterial. Require review before importing its original
    # or treating the notice itself as evidence. Comments alone are not errata.
    path = T["ROOT"] / "u22-links.json"
    if sha(path) != "58720ed0b6dbee299a918f9142c9a01f51356ca92d815fa7c4bbf8b7f7fc0014":
        raise ValueError("Changed publication notice ledger")
    extra = T["ROOT"] / "u54-links.json"
    if sha(extra) != "146b1697e8cc5440fa44d20aa36770fe8aad6b359697d6013b526099e9aa1acb":
        raise ValueError("Changed substance index notice ledger")
    links = T["ROOT"] / "u52-links.json"
    review = T["ROOT"] / "u52-correction.json"
    if (
        sha(links) != "e307c9b616172a0840cb83001fe2f1efdbd61e59c3397f8f9851e158cdc12b71"
        or sha(review)
        != "721f9a7f2da8506e86250237541b614cf56f16f432cd161b4b0b36c8468b82ac"
    ):
        raise ValueError("Changed IELSG-19 correction review")
    # Only the reviewed original can be reused. Never count the erratum.
    return (
        frozenset(read(path)["held"])
        | set(read(extra)["held"])
        | (set(read(links)["held"]) - {read(review)["pmid"]})
    )


def check_name_holds(row):
    """Only reviewed exposure ambiguities stop intake, never lexical hints alone."""
    source = T["ROOT"] / "u68-names.json"
    notes = T["ROOT"] / "u68-review.json"
    if sha(notes) != "837b5ef809b7d9e1ca9b2219c0fe06d038feeb41ab85493e718c9fbe15f1c3d4":
        raise ValueError("Changed name review")
    review = read(notes)
    if review["source_sha256"] != sha(source):
        raise ValueError("Changed section names")
    factorial = T["ROOT"] / "u70-factorial.json"
    if (
        sha(factorial)
        != "fd05d0dd78f10139c2a60391b743be1f51a318421f344b1a829ffb717f4d0690"
    ):
        raise ValueError("Changed factorial review")
    entry = read(factorial)
    if entry["sources_sha256"] != sha(T["ROOT"] / "u70-sources.json"):
        raise ValueError("Changed factorial sources")
    for finding in row["findings"]:
        pid = str(finding["pmid"]).strip()
        note = entry if pid == entry["pmid"] else review["records"].get(pid)
        if note and note["state"] == "hold_identity":
            raise ValueError(
                f"Unresolved intervention identity {pid}: {note['next_step']}"
            )


def check_selection(report, row):
    """A read priority never substitutes for review. Reject quarantined evidence."""
    check_name_holds(row)
    for key in row["searches"]:
        if key not in report["current_sha256"]:
            raise ValueError("Search outside preflight")
    held = linked_holds()
    for finding in row["findings"]:
        pid = finding["pmid"]
        if pid in held:
            raise ValueError(f"Unresolved publication notice {pid}")
        item = report["records"].get(pid)
        review = report.get("title_review")
        if review and pid == review["publication"]:
            if (
                TITLE_REVIEWS.get(pid)
                == (
                    review["selection_sha256"],
                    review["links_sha256"],
                    hashlib.sha256(
                        json.dumps(review, sort_keys=True).encode()
                    ).hexdigest(),
                )
                and review["selection_sha256"] in report["inputs"].values()
                and item == review["original"]
                and item["holds"] == ["check_title", "prior_alert"]
                and not item["title_matches"]
                and item["action"] == "quarantine"
                and row["searches"] == item["current"]
                and row["pair"] == review["pair"]
                and finding.get("design") == review["design"]
                and finding.get("endpoint") == review["endpoint"]
                and finding.get("relation") == "primary_source"
            ):
                continue
            raise ValueError("Different study or title review")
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
    parser.add_argument(
        "--arm-hints",
        action="store_true",
        help="Locate possible separate and joint study arms among other reading leads",
    )
    parser.add_argument(
        "--species-hints",
        action="store_true",
        help="Route species mentions and animal indexing to review before ranking arm hints",
    )
    parser.add_argument(
        "--experiment-context",
        action="store_true",
        help="Separate fertility mentions within broad experiment flags without overriding species checks",
    )
    parser.add_argument(
        "--review-hints",
        action="store_true",
        help="Identify review and meta-analysis tags without overriding holds or source actions",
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
                highlight_arms=args.arm_hints,
                highlight_species=args.species_hints,
                highlight_experiments=args.experiment_context,
                highlight_reviews=args.review_hints,
            ),
            indent=2,
            ensure_ascii=False,
        )
    )
