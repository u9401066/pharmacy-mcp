"""Group changed reading leads by report while preserving each directed pair."""

import argparse
import hashlib
import json
import re
import runpy
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
DATA = M["ROOT"]


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def group(prior, current, changes):
    if M["reading_changes"](prior, current) != changes:
        raise ValueError("Stale reading delta")
    candidates = {r["pmid"]: r for r in current["candidates"]}
    result = {}
    for row in changes["changes"]:
        if row["after"] is None:
            continue
        pid = row["pmid"]
        c = candidates[pid]
        record = result.setdefault(pid, {"searches": c["searches"], "pairs": []})
        record["pairs"].append({k: v for k, v in row.items() if k != "pmid"})
    return result


def archive_pages(records):
    """Select overlapping pages for preflight. bind still validates every receipt."""
    coverage = {}
    for pid, row in records.items():
        pages = row["searches"]
        if not pages or len(set(pages)) != len(pages):
            raise ValueError("Missing or duplicate search")
        for key in pages:
            coverage.setdefault(key, set()).add(pid)
    pending = set(records)
    if not pending:
        raise ValueError("No changed reports")
    selected = []
    while pending:
        page = min(coverage, key=lambda k: (-len(coverage[k] & pending), k))
        pending -= coverage.pop(page)
        selected.append(page)
    return {"reuse_searches": selected}


# Exact role cues only. A drug might also have been administered in another arm.
# "standared" is retained for PMID 26577375. Bare "is" is not an assay cue.
STANDARD = r"(?:internal|analytical)\s+stand(?:ard|ared)s?"


def assay_roles(abstract, pairs, *, viability_markers=False):
    """Return source offsets and names for inspection, never a negative finding."""
    hints = []
    definition = re.search(rf"\b{STANDARD}\s*\((?-i:IS)\)", abstract, re.I)
    for name in sorted({p[k].casefold() for p in pairs for k in ("name", "partner")}):
        term = rf"(?<!\w){re.escape(name)}(?!\w)"
        role = rf"(?:\s+(?:(?:was|is)(?:\s+used)?\s+)?as\s+(?:an?\s+|the\s+)?{STANDARD}\b|\s*\(I\.S\.\))"
        # Ex vivo transfer studies also use a viability marker in perfusate.
        # Require an explicit named role. A clinical biomarker is not enough.
        if viability_markers:
            role = (
                rf"(?:{role}|,\s+a marker to validate the cotyledon['’]s viability\b)"
            )
        # Some abstracts include the standard concentration inside the same
        # parentheses. A list of other drugs must never match as a unit.
        concentration = r"(?:\s*,\s*\d+(?:\.\d+)?\s*(?:[pnumμµ]g|g)\s*/\s*(?:mL|L))?"
        pattern = rf"{term}{role}|\b{STANDARD}\s*\(\s*{term}{concentration}\s*\)"
        for match in re.finditer(pattern, abstract, re.I):
            hints.append({"term": name, "start": match.start(), "end": match.end()})
        if definition:
            # Only a previously expanded uppercase IS can mark a named standard.
            for match in re.compile(rf"{term}\s+as\s+(?-i:IS)\b", re.I).finditer(
                abstract, definition.end()
            ):
                hints.append({"term": name, "start": match.start(), "end": match.end()})
    return hints


# Literal phrases identify where to inspect a mention, never whether the
# underlying ingredient was also administered elsewhere in the same study.
def mention_roles(article, pairs, *, flag_context=False, flag_hormones=False):
    """Return character offsets relative to the hashed title or abstract."""
    neighbors = {}
    for pair in pairs:
        left, right = pair["name"].casefold(), pair["partner"].casefold()
        neighbors.setdefault(left, set())
        neighbors.setdefault(right, set())
        if left and right and left != right:
            neighbors[left].add(right)
            neighbors[right].add(left)
    hints = []
    for term in sorted(neighbors):
        if not term:
            continue
        phrases = {"receptor": re.escape(term) + r"[ -]receptors?"}
        if term == "plasma protein":
            phrases["binding_assay"] = r"plasma protein[ -]binding"
        if term == "sulfadiazine":
            phrases["silver_salt"] = r"silver[ -]sulfadiazine|sulfadiazine[ -]silver"
        if flag_hormones and term == "thyroid":
            phrases.update(
                thyroid_function=r"thyroid function(?: tests?)?",
                thyroid_binding=r"thyroid(?: hormone)?[ -]binding (?:globulin|sites?)",
                thyroid_measurement=r"thyroid hormone (?:levels?|concentrations?)|thyroid[ -]stimulating hormone",
                thyroid_replacement=r"thyroid hormone (?:supplementation|replacement|therapy)|(?:supplementation|replacement) of thyroid hormone",
            )
        if (
            flag_hormones
            and term == "growth hormone"
            and "somatropin" in neighbors[term]
        ):
            # An umbrella term can refer to the same intervention or to a
            # different preparation. Never turn this cue into a name mapping.
            phrases["check_hormone_identity"] = r"growth hormone"
        if flag_context:
            name = re.escape(term)
            phrases.update(
                excluded_history=r"history of use of (?:[\w-]+/){0,6}"
                + name
                + r"(?:/[\w-]+){0,6} will be excluded",
                common_background=r"all patients received " + name,
                planned_rescue=r"predefined criteria for rescue therapy using " + name,
            )
            if term == "human albumin":
                phrases.update(
                    tracer=r"(?:technetium-99m|99mTc)[ -]labell?ed human albumin",
                    formulation_without=r"formulated without human albumin",
                    protein_binding=r"binding to human albumin",
                )
            if term == "thyroid":
                phrases["anatomy"] = r"thyroid (?:surgery|gland|nodule)"
                phrases["disease"] = r"thyroid (?:cancer|carcinoma)"
            # Only orient explicit switches between the two candidate names.
            # A switch does not settle whether the exposures overlapped.
            partners = neighbors[term]
            if partners:
                other = "(?:" + "|".join(re.escape(v) for v in sorted(partners)) + ")"
                switch = r"(?:switch(?:ed|ing)?|transition(?:ed|ing)?) from "
                phrases["switch_from"] = switch + name + " to " + other
                phrases["switch_to"] = switch + other + " to " + name
        for role, phrase in phrases.items():
            pattern = re.compile(r"(?<![\w-])(?:" + phrase + r")(?![\w-])", re.I)
            for field in ("title", "abstract"):
                for hit in pattern.finditer(article.get(field) or ""):
                    hints.append(
                        {
                            "term": term,
                            "role": role,
                            "field": field,
                            "start": hit.start(),
                            "end": hit.end(),
                        }
                    )
    return hints


def bind(
    records,
    receipts,
    cache,
    *,
    mark_assays=False,
    viability_markers=False,
    flag_mentions=False,
    flag_context=False,
    flag_hormones=False,
):
    """Load only captures behind the changed PMIDs. Preserve multiple sources."""
    pending = {}
    for pid, record in records.items():
        if not record["searches"] or len(set(record["searches"])) != len(
            record["searches"]
        ):
            raise ValueError("Missing or duplicate search")
        for search in record["searches"]:
            pending.setdefault(search, set()).add(pid)
    for filename, expected in receipts.items():
        path = DATA / filename
        if path.name != filename or M["sha"](path) != expected:
            raise ValueError("Changed receipt")
        for receipt in M["read"](path).values():
            if receipt["id"] not in pending:
                continue
            wanted = pending.pop(receipt["id"])
            for article in M["verified_articles"](receipt, cache):
                pid = article["pmid"]
                if pid not in wanted:
                    continue
                wanted.remove(pid)
                row = records[pid]
                abstract = article.get("abstract") or ""
                source = {
                    "title_sha256": digest(article["title"]),
                    "abstract_sha256": digest(abstract) if abstract else None,
                }
                if row.setdefault("source", source) != source:
                    raise ValueError("Publication version changed")
                if flag_mentions and "mention_hints" not in row:
                    row["mention_hints"] = mention_roles(
                        article,
                        row["pairs"],
                        flag_context=flag_context,
                        flag_hormones=flag_hormones,
                    )
                if mark_assays and "assay_hints" not in row:
                    row["assay_hints"] = assay_roles(
                        abstract, row["pairs"], viability_markers=viability_markers
                    )
            if wanted:
                raise ValueError("Missing PMID")
    if pending:
        raise ValueError("Missing receipt")


def review(records, notes):
    if notes is None:
        return
    if notes.keys() != records.keys():
        raise ValueError("Incomplete reading batch")
    for pid, record in records.items():
        note = notes[pid]
        if (
            record["source"] != note["source"]
            or record["pairs"] != note["pairs"]
            or record["searches"] != note["searches"]
            or set(note) != set(record) | {"stop", "next_step"}
            or not all(
                isinstance(note[k], str) and note[k].strip()
                for k in ("stop", "next_step")
            )
        ):
            raise ValueError("Review must cover unchanged text and all directed pairs")
        record.update(stop=note["stop"], next_step=note["next_step"])


def bind_assay_source(row, source):
    """A verified capture may have an abstract that preflight deliberately hides."""
    if not source or not set(row["searches"]).intersection(source["current"]):
        raise ValueError("Unbound assay source")
    if source["holds"]:
        if source["action"] != "quarantine" or source["abstract_sha256"] is not None:
            raise ValueError("Invalid quarantine")
        # bind() already verified every raw page and checked version agreement.
        # Keep the directions and receipt links, suppress all text-derived hints.
        row["source"]["abstract_sha256"] = None
        row["assay_hints"] = []
        if "mention_hints" in row:
            row["mention_hints"] = []
    elif (
        source["action"] == "quarantine"
        or row["source"]["abstract_sha256"] != source["abstract_sha256"]
    ):
        raise ValueError("Unbound assay source")
    row["holds"] = source["holds"]


def partner_vocabulary(sweep, patch_path, *, aliases=None):
    """Use the exact name pool behind the sweep, including disputed terms."""
    if M["sha"](patch_path) != sweep["patch_sha256"]:
        raise ValueError("Progress does not match the sweep")
    patch, evidence, _ = M["verified_cohort"](patch_path)
    if patch["through"] != sweep["through"] or patch["snapshot"] != sweep["snapshot"]:
        raise ValueError("Changed graph version")
    if aliases is not None:
        for name, row in evidence.items():
            match = row.get("name_match") or {}
            if (
                match.get("basis") == "registry_spelling"
                and match["term"].casefold() == name.casefold()
            ):
                aliases[name] = match
    return M["vocabulary"](evidence)


def salt_overlap(name, partner):
    """Flag a literal candidate for reading only. Never make an identity mapping."""
    first, second = sorted(
        (name.casefold().strip(), partner.casefold().strip()), key=len
    )
    if not first or any(mark in first for mark in ("+", "/", "=", "(", ")")):
        return False
    return any(
        second in {f"{first} {suffix}", f"{first} ({suffix})", f"{first} (as {suffix})"}
        for suffix in (
            "hcl",
            "hydrochloride",
            "besylate",
            "besilate",
            "mesylate",
            "oxalate",
            "sulfate",
            "sulphate",
        )
    )


def partition_aliases(records, aliases, *, flag_salt_overlap=False):
    """Partition reading directions, never discard the raw candidate or count a match."""
    same = []
    possible_salts = []
    remaining = []
    for pid, record in sorted(records.items()):
        for pair in record["pairs"]:
            match = aliases.get(pair["name"])
            if match and pair["partner"].casefold() == match["target"].casefold():
                same.append(
                    {
                        "pmid": pid,
                        **pair,
                        "source_pmid": match["pmid"],
                        "holds": record["holds"],
                    }
                )
            elif flag_salt_overlap and salt_overlap(pair["name"], pair["partner"]):
                possible_salts.append({"pmid": pid, **pair, "holds": record["holds"]})
            else:
                remaining.append({"pmid": pid, **pair, "holds": record["holds"]})
    return {
        "credit": False,
        "clinical_transfer": False,
        "check_formulation": same,
        **({"check_salt_overlap": possible_salts} if flag_salt_overlap else {}),
        "other_leads": remaining,
    }


def rediscovered(records, new_terms, earlier_pages):
    """Find old captures reopened by new vocabulary. Keep both old and fresh pages."""
    result = {}
    for pid, row in records.items():
        earlier = sorted(earlier_pages.intersection(row["searches"]))
        pairs = [
            p for p in row["pairs"] if p["before"] is None and p["partner"] in new_terms
        ]
        if earlier and pairs:
            result[pid] = {
                "earlier_pages": earlier,
                "additional_pages": sorted(set(row["searches"]) - earlier_pages),
                "pairs": pairs,
                "action": "hold"
                if row["holds"]
                else "retrieve_abstract"
                if not row["source"]["abstract_sha256"]
                else "verify_assay_role"
                if row["assay_hints"]
                else "verify_exposure",
            }
    return result


def vocabulary_delta(prior, sweep, records, patches, *, aliases=None):
    old = M["read"](prior)
    before, after = patches
    terms = partner_vocabulary(sweep, after, aliases=aliases) - partner_vocabulary(
        old, before
    )
    pages = set()
    for filename, expected in old["receipts"].items():
        path = DATA / filename
        if path.name != filename or M["sha"](path) != expected:
            raise ValueError("Changed receipt")
        pages.update(receipt["id"] for receipt in M["read"](path).values())
    return {
        "credit": False,
        "prior_sha256": M["sha"](prior),
        "progress_sha256": [M["sha"](p) for p in patches],
        "new_terms": sorted(terms),
        "records": rediscovered(records, terms, pages),
    }


def batch(
    prior,
    current,
    changes,
    cache,
    notes=None,
    *,
    assay_preflight=None,
    progress=None,
    viability_markers=False,
    split_aliases=False,
    flag_salt_overlap=False,
    flag_mentions=False,
    flag_context=False,
    flag_hormones=False,
):
    if flag_hormones and not flag_mentions:
        raise ValueError("Hormone hints require mention offsets")
    if flag_context and not flag_mentions:
        raise ValueError("Context hints require mention offsets")
    if flag_mentions and not assay_preflight:
        raise ValueError("Mention hints require verified assay sources")
    if flag_salt_overlap and not split_aliases:
        raise ValueError("Salt hints require alias review")
    if split_aliases and not progress:
        raise ValueError("Alias review requires verified progress")
    if viability_markers and not assay_preflight:
        raise ValueError("Viability markers require verified assay sources")
    if progress and not assay_preflight:
        raise ValueError("Partner vocabulary requires verified assay sources")
    sweep = M["read"](current)
    records = group(prior, sweep, M["read"](changes))
    bind(
        records,
        sweep["receipts"],
        cache,
        mark_assays=assay_preflight is not None,
        flag_mentions=flag_mentions,
        flag_context=flag_context,
        flag_hormones=flag_hormones,
        viability_markers=viability_markers,
    )
    review(records, notes)
    result = {
        "scope": "reading_only",
        "credit": False,
        "clinical_transfer": False,
        "through": sweep["through"],
        "sweep_sha256": M["sha"](current),
        "delta_sha256": M["sha"](changes),
        "counts": {
            "reports": len(records),
            "pairs": sum(len(v["pairs"]) for v in records.values()),
            "missing_abstract": sum(
                not v["source"]["abstract_sha256"] for v in records.values()
            ),
        },
        "records": records,
    }

    if viability_markers:
        result["viability_markers"] = True
    if assay_preflight is not None:
        gate = runpy.run_path(str(Path(__file__).with_name("atc3_preflight.py")))
        report = gate["replay"](cache, assay_preflight)
        if (
            report["through"] != sweep["through"]
            or report["inputs"].get(current.name) != result["sweep_sha256"]
        ):
            raise ValueError("Unbound preflight")
        result["preflight_sha256"] = M["sha"](assay_preflight)
        for pid, row in records.items():
            source = report["records"].get(pid)
            bind_assay_source(row, source)
        if held := sum(bool(row["holds"]) for row in records.values()):
            result["counts"]["publication_holds"] = held
        result["counts"]["assay_reports"] = sum(
            bool(r["assay_hints"]) for r in records.values()
        )
        if "arm_hints" in report:
            result["arm_hints"] = {
                pid: hint
                for pid, hint in report["arm_hints"].items()
                if pid in records and not records[pid]["holds"]
            }
    if flag_mentions:
        result["counts"]["reports_with_mention_hints"] = sum(
            bool(row["mention_hints"]) for row in records.values()
        )
    if progress:
        aliases = {} if split_aliases else None
        result["vocabulary_delta"] = vocabulary_delta(
            prior, sweep, records, progress, aliases=aliases
        )
        if aliases is not None:
            result["alias_review"] = partition_aliases(
                records, aliases, flag_salt_overlap=flag_salt_overlap
            )
    return result


def crosscheck(work, receipts, access, status, cache):
    """Reuse the review location only. Never inherit an adjudication."""
    ledger = M["read"](access)
    scan = M["read"](status)
    sha = M["sha"](receipts)
    if (
        ledger["receipts_sha256"] != sha
        or scan["receipt_files"] != [sha]
        or ledger["scope"] != "review_only"
        or scan["scope"] != "publication_status_review_only"
    ):
        raise ValueError("Unbound review or publication check")
    selected = work["records"].keys() & ledger["studies"].keys()
    linked = {
        pid: {"searches": ledger["studies"][pid]["searches"]}
        for pid in sorted(selected)
    }
    bind(linked, {receipts.name: sha}, cache)
    for pid, item in linked.items():
        row = work["records"][pid]
        item["pairs"] = row["pairs"]
        item["previous_source"] = row["source"]
        item["action"] = (
            "publication_hold"
            if pid in scan["pending"]
            else "recheck_version"
            if item["source"] != row["source"]
            else "retrieve_abstract"
            if not item["source"]["abstract_sha256"]
            else "read_existing_note"
        )
    return {
        "scope": "reading_only",
        "credit": False,
        "clinical_transfer": False,
        "through": work["through"],
        "sweep_sha256": work["sweep_sha256"],
        "delta_sha256": work["delta_sha256"],
        "access_sha256": M["sha"](access),
        "status_sha256": M["sha"](status),
        "counts": {
            **work["counts"],
            "linked": len(linked),
            "directions": sum(len(r["pairs"]) for r in linked.values()),
        },
        "linked": linked,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("prior", "current", "changes", "cache"):
        parser.add_argument(key, type=Path)
    parser.add_argument(
        "--review",
        type=Path,
        help="Completed reading batch with stop and next_step for each report",
    )
    parser.add_argument(
        "--crosscheck",
        type=Path,
        nargs=3,
        metavar=("RECEIPTS", "ACCESS", "STATUS"),
        help="Match fresh review notes against the changed reading list by PMID and text digests",
    )
    parser.add_argument(
        "--assay-roles",
        type=Path,
        metavar="PREFLIGHT",
        help="Locate named internal standards in changed abstracts and retain every lead and hold",
    )
    parser.add_argument(
        "--progress",
        type=Path,
        nargs=2,
        metavar=("OLD_PROGRESS", "NEW_PROGRESS"),
        help="Use with --assay-roles to flag new partner names in previously captured pages",
    )
    parser.add_argument(
        "--viability-markers",
        action="store_true",
        help="Also locate explicitly named placental viability markers with --assay-roles",
    )
    parser.add_argument(
        "--split-aliases",
        action="store_true",
        help="Use verified registry names from --progress to separate possible self-pairs",
    )
    parser.add_argument(
        "--flag-salt-overlap",
        action="store_true",
        help="With --split-aliases, flag exact salt and unsuffixed names for review only",
    )
    parser.add_argument(
        "--flag-mentions",
        action="store_true",
        help="With --assay-roles, locate receptor, protein binding and silver salt phrases without excluding reports",
    )
    parser.add_argument(
        "--flag-context",
        action="store_true",
        help="With --flag-mentions, locate exclusion, common background, rescue, tracer, binding and anatomical terms for inspection",
    )
    parser.add_argument(
        "--flag-hormones",
        action="store_true",
        help="With --flag-mentions, locate thyroid context and possible somatropin name overlaps",
    )
    parser.add_argument(
        "--archive-pages",
        action="store_true",
        help="Only select existing search pages for preflight of changed reports",
    )
    args = parser.parse_args()
    if args.archive_pages:
        if any(
            value
            for key, value in vars(args).items()
            if key not in {"prior", "current", "changes", "cache", "archive_pages"}
        ):
            parser.error("--archive-pages selects pages only")
        records = group(args.prior, M["read"](args.current), M["read"](args.changes))
        print(json.dumps(archive_pages(records), indent=2))
        raise SystemExit
    if args.assay_roles and (args.review or args.crosscheck):
        parser.error("--assay-roles produces reading hints only")
    notes = M["read"](args.review)["records"] if args.review else None
    work = batch(
        args.prior,
        args.current,
        args.changes,
        args.cache,
        notes,
        assay_preflight=args.assay_roles,
        progress=args.progress,
        viability_markers=args.viability_markers,
        split_aliases=args.split_aliases,
        flag_salt_overlap=args.flag_salt_overlap,
        flag_mentions=args.flag_mentions,
        flag_context=args.flag_context,
        flag_hormones=args.flag_hormones,
    )
    if args.crosscheck:
        work = crosscheck(work, *args.crosscheck, args.cache)
    print(
        json.dumps(
            work,
            indent=2,
            ensure_ascii=False,
        )
    )
