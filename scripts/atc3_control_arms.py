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


def select(evidence, names, articles, sources, omit, prior, reviewed):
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


def report(patch, sweep, status, cache, extra=()):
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
    papers = select(evidence, names, articles, sources, omit, prior, reviewed)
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
    return {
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("patch", "sweep", "status", "cache"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--extra", type=Path, nargs="*", default=[])
    print(json.dumps(report(**vars(parser.parse_args())), indent=2, ensure_ascii=False))
