"""Queue co-mentions from verified PubMed receipts without changing DDI evidence."""

import argparse
import hashlib
import json
import re
import runpy
from collections import Counter, defaultdict
from pathlib import Path

PROGRESS = runpy.run_path(str(Path(__file__).with_name("atc3_progress.py")))
ROOT = PROGRESS["ROOT"]
read = PROGRESS["read"]
sha = PROGRESS["sha"]
EXCLUDE = re.compile(
    "review|retract|preprint|meta-analysis|expression of concern|case reports?", re.I
)
EXPERIMENT = re.compile(
    r"\b(?:in vitro|microsomes?|rats?|dogs?|mice|mouse|rabbits?|beagles?|in silico|physiologically[ -]based|pbpk|simulation|xenografts?)\b",
    re.I,
)
ENDPOINT = re.compile(
    r"\b(?:auc\w*|cmax|clearance|bioavailability|exposure|plasma concentrations?|pharmacokinetic\w*|pharmacodynamic\w*)\b",
    re.I,
)


CHALLENGE = re.compile(
    r"\b(?:challenge[ds]?|provocation|pretreat(?:ment|ed)|induced|elicited)\b",
    re.I,
)
RESPONSE = re.compile(
    r"\b(?:attenuat\w*|inhibit\w*|potentiat\w*|suppress\w*|blunted|enhanced)\b",
    re.I,
)


def challenge_pair(abstract, name, partner, pattern):
    """Require local co-mention and both a challenge and response cue. Reading only."""
    for sentence in re.split(r"(?<=[.!?])\s+", abstract):
        if (
            CHALLENGE.search(sentence)
            and RESPONSE.search(sentence)
            and {name, partner} <= set(pattern.findall(sentence))
        ):
            return True
    return False


def vocabulary(evidence):
    terms = {t.casefold() for t in evidence}
    for row in evidence.values():
        terms.update(row["after"])
        terms.update(row["held"])
    return terms


def matcher(evidence):
    terms = vocabulary(evidence)
    # Prefer the entire expression, e.g. gabapentin enacarbil over gabapentin.
    # Dispatch on the first character before trying long lists of drug names.
    # Sort suffixes within each bucket so nested names keep longest-first precedence.
    buckets = defaultdict(list)
    for term in sorted(terms, key=lambda t: (-len(t), t)):
        buckets[term[:1]].append(re.escape(term[1:]))
    pattern = "|".join(
        re.escape(first) + "(?:" + "|".join(suffixes) + ")"
        for first, suffixes in buckets.items()
    )
    return re.compile(r"(?<![\w-])(?:" + pattern + r")(?![\w-])")


def leads(name, row, article, pattern, *, challenges=False):
    """An explicit pair is a reading lead only. A snippet is never an abstract."""
    title = (article.get("title") or "").casefold()
    if EXCLUDE.search(str(article.get("publication_types"))) or EXPERIMENT.search(
        title
    ):
        return {}
    abstract = (article.get("abstract") or "").casefold()
    types = " ".join(article.get("publication_types") or [])
    mesh = article.get("mesh_terms") or []
    # Human tissue is indexed under Humans. Route model-only results away
    # from the first reading queue, but retain trials with mixed experiments.
    if not re.search(r"clinical trial|controlled trial", types, re.I) and (
        EXPERIMENT.search(abstract)
        or any(
            t.startswith(("Cell Line", "Microsomes", "Xenograft", "Animals"))
            for t in mesh
        )
    ):
        return {}
    title_names = set(pattern.findall(title))
    names = title_names | set(pattern.findall(abstract))
    if name not in names:
        return {}
    eligible = names - {name} - row["after"].keys() - row["held"].keys()
    out = {}
    for partner in eligible:
        both = {name, partner} <= title_names
        if not abstract:
            if not both:
                continue
            kind = "retrieve_abstract"
        elif both:
            kind = "read_title_pair"
        elif ENDPOINT.search(abstract):
            kind = "read_abstract_pair"
        elif challenges and challenge_pair(abstract, name, partner, pattern):
            kind = "read_challenge_pair"
        else:
            continue
        out[partner] = kind
    return out


def verified_articles(receipt, cache):
    code = receipt["id"]
    sdk = receipt["engine"] == "sdk"
    if not re.fullmatch("[a-zA-Z0-9_-]{1,80}", code) or receipt["engine"] not in (
        "sdk",
        "unified_search",
    ):
        raise ValueError("Unknown receipt")
    path = cache / ("hits" if sdk else "pub") / (code + ".json")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != receipt["sha256"]:
        raise ValueError("Changed PubMed capture")
    items = json.loads(raw)["items" if sdk else "articles"]
    if [a["pmid"] for a in items] != receipt["pmids"]:
        raise ValueError("Changed PMID order")
    return items


def verified_cohort(patch_path):
    base = ROOT / "progress-114.json"
    screen = ROOT / "screen-114.json"
    follow = ROOT / "follow-114.json"
    frozen, patch = read(base), read(patch_path)
    if (
        patch["prior_sha256"] != sha(base)
        or patch["from"] != frozen["snapshot"]
        or frozen["receipts_sha256"] != sha(screen)
        or frozen["follow_sha256"] != sha(follow)
    ):
        raise ValueError("Broken receipt or baseline chain")
    receipts = read(screen)
    retries = read(follow)
    if retries.keys() != {n for n, r in receipts.items() if not r["pmids"]}:
        raise ValueError("Wrong second pass")
    current = PROGRESS["report"](receipts, patch["through"], retries)
    current.update(receipts_sha256=sha(screen), follow_sha256=sha(follow))
    if PROGRESS["delta"](frozen, current) != {
        key: value for key, value in patch.items() if key != "prior_sha256"
    }:
        raise ValueError("Evidence does not match the frozen graph")
    evidence = current["evidence"]
    seats = current["seats"]
    names = defaultdict(list)
    for seat, row in seats.items():
        names[row["name"]].append(seat)
    if (
        receipts.keys() != evidence.keys()
        or names.keys() != receipts.keys() - frozen["supplement"].keys()
        or len(seats) != patch["counts"]["seats"]["n"]
    ):
        raise ValueError("Changed denominator")
    return patch, evidence, names


def queue(patch_path, cache):
    patch, evidence, names = verified_cohort(patch_path)
    receipts = read(ROOT / "screen-114.json")
    retries = read(ROOT / "follow-114.json")
    pattern = matcher(evidence)
    records = {}
    totals = Counter()
    for name, keys in sorted(names.items()):
        row = evidence[name]
        needed = 3 - len(row["after"])
        if needed <= 0:
            continue
        receipt = retries.get(name, receipts[name])
        if receipt["name"] != name:
            raise ValueError("Wrong search name")
        items = verified_articles(receipt, cache)
        found = defaultdict(dict)
        for item in items:
            for partner, kind in leads(name.casefold(), row, item, pattern).items():
                found[partner][item["pmid"]] = kind
        readable = {
            p
            for p, ids in found.items()
            if any(k != "retrieve_abstract" for k in ids.values())
        }
        if readable:
            action = "read_abstracts"
        elif found:
            action = "retrieve_abstracts"
        elif items:
            action = "inspect_names_and_other_partners"
        else:
            action = "seek_other_sources"
        totals[action] += len(keys)
        records[name] = {
            "seats": sorted(keys),
            "needed": needed,
            "search": receipt["id"],
            "action": action,
            "candidates": dict(sorted(found.items())),
        }
    pending = sum(totals.values())
    if (
        pending + patch["counts"]["seats"]["after"]["at_least_3"]
        != patch["counts"]["seats"]["n"]
    ):
        raise ValueError("Incomplete queue")
    return {
        "scope": "reading_leads_only",
        "snapshot": patch["snapshot"],
        "through": patch["through"],
        "patch_sha256": sha(patch_path),
        "seats": pending,
        "names": len(records),
        "seats_by_action": dict(sorted(totals.items())),
        "records": records,
    }


def pooled_articles(paths, cache, *, only_pmids=None):
    """Read each distinct search after verifying its capture hash. Never merge different versions of a PMID."""
    articles = {}
    sources = defaultdict(lambda: defaultdict(list))
    seen = {}
    count = 0
    for path in sorted(paths):
        for receipt in read(path).values():
            if only_pmids is not None and only_pmids.isdisjoint(receipt["pmids"]):
                continue
            code = receipt["id"]
            if code in seen:
                if receipt != {**seen[code], "name": receipt["name"]}:
                    raise ValueError("Changed receipt for the same search")
                continue
            seen[code] = receipt
            for article in verified_articles(receipt, cache):
                if only_pmids is not None and article["pmid"] not in only_pmids:
                    continue
                count += 1
                pid = article["pmid"]
                material = [
                    article.get(k)
                    for k in ("title", "abstract", "publication_types", "mesh_terms")
                ]
                digest = hashlib.sha256(
                    json.dumps(material, sort_keys=True).encode()
                ).hexdigest()
                sources[pid][digest].append(code)
                articles.setdefault(pid, article)
    conflicts = {
        p: dict(versions)
        for p, versions in sorted(sources.items())
        if len(versions) > 1
    }
    return (
        articles,
        sources,
        conflicts,
        {
            "searches": len(seen),
            "hits": count,
            "pmids": len(articles),
            "version_conflicts": len(conflicts),
        },
    )


def reviewed_pairs(reports):
    """Keep study arms distinct, including non-scoring add-on evidence."""
    indexed = {}
    for claim in reports["claims"]:
        key = tuple(sorted(claim["pair"]))
        for study in claim.get("studies", []):
            pid = study["pmid"]
            paper = reports["research"][pid]
            indexed[pid, key] = paper.get("abstract_sha256")
    return indexed


def split_pairs(pairs, pid, article, indexed):
    """Only suppress identical, already curated pair/abstract combinations."""
    abstract = article.get("abstract")
    digest = hashlib.sha256(abstract.encode()).hexdigest() if abstract else None
    pending, reviewed = {}, {}
    for name, partners in pairs.items():
        for partner, kind in partners.items():
            key = pid, tuple(sorted((name.casefold(), partner)))
            if key not in indexed:
                pending.setdefault(name, {})[partner] = kind
            else:
                state = (
                    "same_abstract"
                    if digest and indexed[key] == digest
                    else "recheck_capture"
                )
                reviewed.setdefault(name, {})[partner] = state
    return pending, reviewed


def sweep(patch_path, cache, paths, *, split_reviewed=False, challenges=False):
    """Look across searches for unreviewed pairs. A candidate never changes the denominator."""
    patch, evidence, names = verified_cohort(patch_path)
    files = {path.name: sha(path) for path in paths}
    if not files or len(files) != len(paths):
        raise ValueError("Need distinct receipt files")
    articles, sources, conflicts, counts = pooled_articles(paths, cache)
    pending = {
        name.casefold(): name for name in names if len(evidence[name]["after"]) < 3
    }
    focus = (
        matcher({n: {"after": {}, "held": {}} for n in pending}) if pending else None
    )
    pattern = matcher(evidence)
    candidates = []
    separated = []
    if split_reviewed:
        from pharmacy_mcp.infrastructure.providers.ddi import load_graph

        indexed = reviewed_pairs(load_graph(patch["through"]).reports)
    for pid, article in articles.items():
        if pid in conflicts or not focus:
            continue
        fields = [(article.get(k) or "").casefold() for k in ("title", "abstract")]
        possible = {word for field in fields for word in focus.findall(field)}
        if not possible:
            continue
        pairs = {}
        for term in sorted(possible):
            name = pending[term]
            row = evidence[name]
            for partner, kind in leads(
                term, row, article, pattern, challenges=challenges
            ).items():
                pairs.setdefault(name, {})[partner] = kind
        if pairs and split_reviewed:
            pairs, known = split_pairs(pairs, pid, article, indexed)
            if known:
                separated.append(
                    {
                        "pmid": pid,
                        "searches": sorted(next(iter(sources[pid].values()))),
                        "pairs": {n: dict(sorted(d.items())) for n, d in known.items()},
                    }
                )
        if pairs:
            candidates.append(
                {
                    "pmid": pid,
                    "searches": sorted(next(iter(sources[pid].values()))),
                    "needed": min(3 - len(evidence[name]["after"]) for name in pairs),
                    "pairs": {n: dict(sorted(d.items())) for n, d in pairs.items()},
                }
            )
    candidates.sort(key=lambda x: (x["needed"], -len(x["pairs"]), x["pmid"]))
    return {
        "scope": "reading_leads_only",
        "through": patch["through"],
        "snapshot": patch["snapshot"],
        "patch_sha256": sha(patch_path),
        "receipts": dict(sorted(files.items())),
        **({"include_challenges": True} if challenges else {}),
        "counts": {
            **counts,
            "candidate_pmids": len(candidates),
            "candidate_names": len({n for c in candidates for n in c["pairs"]}),
        },
        "conflicts": conflicts,
        **(
            {"previously_reviewed": sorted(separated, key=lambda row: row["pmid"])}
            if split_reviewed
            else {}
        ),
        "candidates": candidates,
    }


def reading_changes(prior_path, current):
    """Compare queue entries, never infer that a disappeared lead was resolved."""
    raw = prior_path.read_bytes()
    prior = json.loads(raw)
    if (
        prior.get("scope") != "reading_leads_only"
        or current.get("scope") != "reading_leads_only"
        or not prior.get("receipts")
        or not prior["receipts"].items() <= current["receipts"].items()
        or prior.get("include_challenges", False)
        != current.get("include_challenges", False)
        or ("previously_reviewed" in prior) != ("previously_reviewed" in current)
        or prior["through"] == current["through"]
    ):
        raise ValueError("Incompatible reading queues or changed baseline receipt")

    def flatten(queue):
        arms = {}
        seen = set()
        for row in queue["candidates"]:
            pid = row["pmid"]
            if pid in seen or pid in queue["conflicts"] or not row["pairs"]:
                raise ValueError("Ambiguous or quarantined reading candidate")
            seen.add(pid)
            for name, partners in row["pairs"].items():
                for partner, kind in partners.items():
                    arms[pid, name, partner] = kind
        if len(seen) != queue["counts"]["candidate_pmids"]:
            raise ValueError("Incomplete reading queue")
        return arms

    before, after = flatten(prior), flatten(current)
    rows = []
    for key in sorted(before.keys() | after.keys()):
        old, new = before.get(key), after.get(key)
        if old == new:
            continue
        pid, name, partner = key
        rows.append(
            {"pmid": pid, "name": name, "partner": partner, "before": old, "after": new}
        )
    return {
        "scope": "reading_changes_only",
        "prior_sha256": hashlib.sha256(raw).hexdigest(),
        "from": prior["through"],
        "through": current["through"],
        "patch_sha256": current["patch_sha256"],
        "sources_added": sorted(current["receipts"].keys() - prior["receipts"].keys()),
        "new_conflicts": sorted(
            current["conflicts"].keys() - prior["conflicts"].keys()
        ),
        "counts": {
            "added": len(after.keys() - before.keys()),
            "removed": len(before.keys() - after.keys()),
            "reclassified": sum(
                before[k] != after[k] for k in before.keys() & after.keys()
            ),
            "unchanged": len(before.keys() | after.keys()) - len(rows),
        },
        "changes": rows,
    }


def last_partner(prior_path, current_path, receipt_path, notes):
    """Trace every name one partner short at baseline, without scoring leads."""
    base = ROOT / "progress-114.json"
    frozen = read(base)
    prior, current = read(prior_path), read(current_path)
    receipts = read(receipt_path)
    paths = (prior_path, current_path, receipt_path)
    if any(
        patch["prior_sha256"] != sha(base) or patch["from"] != frozen["snapshot"]
        for patch in (prior, current)
    ) or notes["inputs"] != [sha(path) for path in paths]:
        raise ValueError("Unbound review inputs")
    before = frozen["evidence"] | prior["evidence"]
    after = frozen["evidence"] | current["evidence"]
    names = {seat["name"] for seat in frozen["seats"].values()}
    targets = {name for name in names if len(before[name]["after"]) == 2}
    if notes["records"].keys() != targets:
        raise ValueError("Incomplete last partner review")
    remaining = {}
    for name, decision in notes["records"].items():
        if (
            not decision["next_step"].strip()
            or not decision["reason"].strip()
            or not decision["searches"]
        ):
            raise ValueError("Missing rationale or next step")
        partners = after[name]["after"]
        added = partners.keys() - before[name]["after"].keys()
        cited = set()
        for code, pmids in decision["searches"].items():
            row = receipts.get(code)
            if (
                not row
                or row["id"] != code
                or not set(pmids) <= set(row["pmids"])
                or (not pmids and (row["total"] != 0 or row["pmids"]))
            ):
                raise ValueError("Unverified search or false zero")
            cited.update(pmids)
        if set(decision["added"]) != added or any(
            not cited.intersection(partners[p]) for p in added
        ):
            raise ValueError("New partners need direct study IDs")
        if len(partners) < 3:
            remaining[name] = decision["next_step"]
    return remaining


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("patch", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--last-partner", nargs=3, type=Path, metavar=("PRIOR", "RECEIPTS", "NOTES")
    )
    parser.add_argument(
        "--sweep",
        nargs="+",
        type=Path,
        metavar="RECEIPTS",
        help="Pool verified receipts across all still-open names",
    )
    parser.add_argument(
        "--split-reviewed",
        action="store_true",
        help="Separate already reviewed PMID/pair combinations in a sweep",
    )
    parser.add_argument(
        "--challenges",
        action="store_true",
        help="Include same-sentence provocation and response leads in a sweep",
    )
    parser.add_argument(
        "--changes-from",
        nargs=2,
        type=Path,
        metavar=("PRIOR_SWEEP", "CHANGES"),
        help="Also emit a reading-only PMID, name and partner delta from a compatible sweep",
    )
    args = parser.parse_args()
    if args.changes_from:
        previous, changes = args.changes_from
        if (
            not args.sweep
            or changes.resolve() == args.output.resolve()
            or changes.exists()
            or args.output.exists()
        ):
            parser.error(
                "--changes-from needs --sweep and separate unused output paths"
            )
    if args.challenges and not args.sweep:
        parser.error("--challenges requires --sweep")
    if args.split_reviewed and not args.sweep:
        parser.error("--split-reviewed requires --sweep")
    if args.last_partner:
        prior, receipts, notes = args.last_partner
        print(
            json.dumps(
                last_partner(prior, args.patch, receipts, read(notes)),
                ensure_ascii=False,
            )
        )
    report = (
        sweep(
            args.patch,
            args.cache,
            args.sweep,
            split_reviewed=args.split_reviewed,
            challenges=args.challenges,
        )
        if args.sweep
        else queue(args.patch, args.cache)
    )
    delta = reading_changes(previous, report) if args.changes_from else None
    with args.output.open("x", encoding="utf8") as stream:
        print(json.dumps(report, ensure_ascii=False, indent=2), file=stream)
    if delta is not None:
        with changes.open("x", encoding="utf8") as stream:
            print(json.dumps(delta, ensure_ascii=False, indent=2), file=stream)
    print(report["counts"] if args.sweep else report["seats_by_action"])
