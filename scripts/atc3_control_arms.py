"""Find trial-arm descriptions before a partner is known. Never assign DDI credit."""

import argparse
import hashlib
import json
import re
import runpy
from collections import Counter, defaultdict
from pathlib import Path

V = runpy.run_path(str(Path(__file__).with_name("atc3_variants.py")))
M = V["M"]
MANY = re.compile(
    r"\b(?:three|four|3|4)[- ]+(?:(?:study|treatment|parallel|different|randomi[sz]ed) )?(?:groups?|arms?|regimens?|treatments?)\b|\b(?:2\s*[x×]\s*2|factorial)\b|\b(?:group|arm) (?:3|iii|c)\b",
    re.I,
)
JOINT = re.compile(
    r"\b(?:combin(?:ed|ations?)|co-?administ\w*|concomitant\w*|both|plus|together|in conjunction)\b|\s\+\s",
    re.I,
)
SINGLE = re.compile(
    r"\b(?:alone|monotherap\w*|single[- ]agent\w*|individually|separately|either drug|each component)\b",
    re.I,
)
TRIAL = re.compile(
    r"\b(?:randomi[sz]\w*|double[- ]blind\w*|crossover|cross-over|controlled trial)\b",
    re.I,
)


# Lists may have no explicit arm count or "alone". Only flag them for reading.
LISTED = re.compile(
    r"\b(?:one of (?:these|the following) (?:treatments|regimens|groups|arms)"
    r"[^.\n]{0,180}\bcombination of (?:them|both)|"
    r"(?:or|and) (?:their combination|a combination of (?:both|the two)|both drugs)|"
    r"(?:third|fourth) (?:group|arm) (?:received|was given|took) "
    r"(?:a |the )?(?:combination|both))\b",
    re.I,
)


def select(evidence, names, articles, sources, omit, prior, reviewed, *, listed=False):
    terms = defaultdict(set)
    for name in names:
        if len(evidence[name]["after"]) >= 3:
            continue
        terms[name.casefold()].add(name)
        for word, kind in V["words"](name).items():
            if kind == "spelling":
                terms[word].add(name)
    if not terms:
        return {}
    focus = M["matcher"]({k: {"after": {}, "held": {}} for k in terms})
    output = {}
    for pid, item in sorted(articles.items()):
        body = item.get("abstract") or ""
        types = " ".join(item.get("publication_types") or [])
        if (
            pid in omit
            or not body
            or M["EXCLUDE"].search(types)
            or not TRIAL.search(types + " " + body)
            or not JOINT.search(body)
        ):
            continue
        if M["EXPERIMENT"].search(body) and "humans" not in {
            t.casefold() for t in item.get("mesh_terms") or []
        }:
            continue
        cues = [
            label
            for label, pattern in (("multiple_arms", MANY), ("single_agent", SINGLE))
            if pattern.search(body)
        ]
        if listed and LISTED.search(body):
            cues.append("listed_combination")
        if not cues:
            continue
        matched = defaultdict(list)
        for term in sorted(set(focus.findall(body.casefold()))):
            for n in sorted(terms[term]):
                matched[n].append(term)
        if not matched:
            continue
        row = {}
        for n, words in sorted(matched.items()):
            row[n] = {
                "seats": sorted(names[n]),
                "terms": words,
                "needed": 3 - len(evidence[n]["after"]),
                "existing_leads": sorted(prior.get((pid, n), {})),
                "reviewed_partners": sorted(reviewed.get((pid, n.casefold()), set())),
            }
        output[pid] = {
            "cues": cues,
            "names": row,
            "searches": sorted(next(iter(sources[pid].values()))),
            "abstract_sha256": hashlib.sha256(body.encode()).hexdigest(),
        }
    return output


SIMULATION = re.compile(
    r"\b(?:prior[- ]predictive (?:simulation|Monte Carlo)|Monte Carlo simulation|"
    r"no observed (?:\w+ ){0,3}outcomes were analy[sz]ed|simulated clinical trial)s?\b",
    re.I,
)
COMPARATOR = re.compile(
    r"\b(?:compared? (?:with|to)|comparison (?:with|of)|versus|vs\.? |"
    r"(?:its|their) (?:single|individual) components)\b",
    re.I,
)
BOTH_CONTROLS = re.compile(
    r"\b(?:each (?:component|drug) (?:alone|separately)|"
    r"(?:its|their) (?:single|individual) components|"
    r"(?:alone|separately) (?:and|or) in combination|"
    r"either (?:drug|agent) alone)\b",
    re.I,
)


def arm_delta(previous, papers, articles):
    """Surface new arm descriptions once per PMID. Cues never resolve treatment roles."""
    changes = {}
    for pid, row in papers.items():
        old = previous.get(pid)
        if old and old["abstract_sha256"] == row["abstract_sha256"]:
            # Repeated pages or a changed seat deficit alone do not require rereading.
            names = [
                name
                for name, item in row["names"].items()
                if row["cues"] != old["cues"]
                or name not in old["names"]
                or any(
                    item[k] != old["names"][name][k]
                    for k in ("terms", "existing_leads", "reviewed_partners")
                )
            ]
            if not names:
                continue
        else:
            names = list(row["names"])
        body = articles[pid]["abstract"]
        changes[pid] = {
            "names": sorted(names),
            "action": "check_simulation"
            if SIMULATION.search(body)
            else "check_components"
            if BOTH_CONTROLS.search(body) or "listed_combination" in row["cues"]
            else "inspect_arms",
            "verify_comparator": bool(COMPARATOR.search(body)),
        }
    return {
        "changed": changes,
        "removed": sorted(previous.keys() - papers.keys()),
        "counts": dict(sorted(Counter(v["action"] for v in changes.values()).items())),
    }


def report(patch, sweep, status, cache, extra=(), previous=None, listed=False):
    from pharmacy_mcp.infrastructure.providers.ddi import load_graph

    frozen, evidence, names, articles, sources, omit, prior = V["archive"](
        patch, sweep, status, cache, extra
    )
    reviewed = defaultdict(set)
    for pid, (left, right) in M["reviewed_pairs"](
        load_graph(frozen["through"]).reports
    ):
        reviewed[pid, left].add(right)
        reviewed[pid, right].add(left)
    papers = select(
        evidence, names, articles, sources, omit, prior, reviewed, listed=listed
    )
    coverage = Counter()
    for row in papers.values():
        for fields in row["names"].values():
            coverage[
                "already_curated"
                if fields["reviewed_partners"]
                else "prior_lead"
                if fields["existing_leads"]
                else "new_context"
            ] += 1
    result = {
        "scope": "arm_reading_only",
        "credit": False,
        "clinical_transfer": False,
        "through": frozen["through"],
        "inputs": {p.name: M["sha"](p) for p in (patch, sweep, status, *extra)},
        "counts": {
            "papers": len(papers),
            "names": len({n for row in papers.values() for n in row["names"]}),
            "by_context": dict(sorted(coverage.items())),
        },
        "papers": papers,
    }
    if listed:
        result["listed_combinations"] = True
    if previous:
        old = M["read"](previous)
        if (
            old["scope"] != "arm_reading_only"
            or old["credit"] is not False
            or old["clinical_transfer"] is not False
            or old["through"] >= frozen["through"]
        ):
            raise ValueError("Invalid prior arm report")
        result["inputs"][previous.name] = M["sha"](previous)
        result["delta"] = arm_delta(old["papers"], papers, articles)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("patch", "sweep", "status", "cache"):
        parser.add_argument(field, type=Path)
    parser.add_argument(
        "--listed",
        action="store_true",
        help="Include enumerated combination arms in the reading queue",
    )
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--extra", type=Path, nargs="*", default=[])
    print(json.dumps(report(**vars(parser.parse_args())), indent=2, ensure_ascii=False))
