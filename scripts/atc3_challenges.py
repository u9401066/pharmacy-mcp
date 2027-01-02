"""Locate administered challenges and measured responses without guessing the partner."""

import argparse
import hashlib
import json
import re
import runpy
from collections import Counter
from pathlib import Path

G = runpy.run_path(str(Path(__file__).with_name("atc3_preflight.py")))
read, sha = G["read"], G["sha"]
ADMIN = re.compile(
    r"\b(?:infus\w+|bolus(?:es)?|instill\w*|inject\w*|challeng\w+|pretreat\w*|pre-treat\w*|provocation|clamp|insulin tolerance tests?|stimulat\w+ test)\b",
    re.I,
)
HUMAN = re.compile(
    r"\b(?:subjects?|patients?|men|women|volunteers?|participants?|children|boys|girls)\b",
    re.I,
)
EFFECT = re.compile(
    r"\b(?:reduc\w+|decreas\w+|increas\w+|attenuat\w+|potentiat\w+|inhibit\w+|abolish\w+|lower|higher|unchanged|enhanc\w+|suppress\w+|significant\w*|blunted|no effect|no changes?|no difference|did not)\b",
    re.I,
)
ENDPOINT = re.compile(
    r"\b(?:responses?|secretion|uptake|concentrations?|release|levels?|sensitivity|clearance|recovery|duration|onset|AUC\w*|cmax|production|threshold|pressure|resistance|blockade)\b",
    re.I,
)


def locate(item):
    abstract = item.get("abstract") or ""
    if (
        not HUMAN.search(abstract)
        or G["T"]["EXCLUDE"].search(str(item.get("publication_types")))
        or G["T"]["EXPERIMENT"].search((item.get("title") or "") + " " + abstract)
    ):
        return None
    # Offsets refer to the exact Unicode string hashed by preflight.
    doses = [m.span() for m in ADMIN.finditer(abstract)]
    if not doses:
        return None
    outcomes = []
    for m in re.finditer(r".+?(?:[.!?](?=\s)|\Z)", abstract, re.S):
        if EFFECT.search(m[0]) and ENDPOINT.search(m[0]):
            outcomes.append([m.start() + len(m[0]) - len(m[0].lstrip()), m.end()])
    if not outcomes:
        return None
    return {"challenge": [list(s) for s in doses], "response": outcomes}


TRIAL = re.compile(
    r"\b(?:randomi[sz]\w+|cross[- ]?over|double[- ]blind|placebo)\b", re.I
)
PROBE = re.compile(
    r"\b(?:PC\s*\(?20\)?|PD\s*\(?20\)?|wheals?|FEV\s*\(?1\)?|flare|bronchoconstriction|conjunctival cultures?)\b",
    re.I,
)
EXPOSURE = re.compile(
    r"\b(?:induced|dosing|administration|instillation|pretreatment)\b", re.I
)


def mixed_trial(item):
    """Route challenge trials mentioning laboratory work to manual review only."""
    abstract = item.get("abstract") or ""
    types = item.get("publication_types") or []
    if not any(
        t.endswith("Clinical Trial") or t == "Randomized Controlled Trial"
        for t in types
    ) or G["T"]["EXCLUDE"].search(str(types)):
        return None

    def offsets(pattern):
        return [list(m.span()) for m in pattern.finditer(abstract)]

    fields = {
        "human": offsets(HUMAN),
        "design": offsets(TRIAL),
        "response": offsets(PROBE) + offsets(ENDPOINT),
        "challenge": offsets(ADMIN) + offsets(EXPOSURE),
        "experiment": offsets(G["T"]["EXPERIMENT"]),
    }
    if all(fields.values()) and EFFECT.search(abstract):
        return fields
    return None


COMPARISON = re.compile(
    r"\b(?:control(?:led|s)?|placebo|versus|compared|comparison|saline|untreated|contralateral|vs)\b",
    re.I,
)
CHALLENGE = re.compile(
    r"\b(?:induc\w*|evoked|applications?|administer\w*|prick tests?|exogenous|provok\w*|applied|received|stimulat\w*)\b",
    re.I,
)


def probe_patterns(names):
    patterns = {}
    for value in names:
        key = value.strip().lower()
        if not key or not any(c.isalnum() for c in key) or key in patterns:
            raise ValueError("Expected distinct literal probe names")
        patterns[key] = re.compile(r"(?<!\w)" + re.escape(key) + r"(?!\w)", re.I)
    return patterns


def probe_spans(item, patterns):
    """Return one reading task per abstract. No assertion of drug role or exposure."""
    text = item["abstract"]
    if G["T"]["EXCLUDE"].search(str(item.get("publication_types"))):
        return None

    def offsets(pat):
        return [list(m.span()) for m in pat.finditer(text)]

    names = {k: spans for k, pat in patterns.items() if (spans := offsets(pat))}
    if not names:
        return None
    cues = {
        "human": offsets(HUMAN),
        "comparison": offsets(COMPARISON),
        "challenge": sorted(offsets(ADMIN) + offsets(CHALLENGE)),
        "effect": offsets(EFFECT),
    }
    return {"mentions": names, **cues} if all(cues.values()) else None


def select(articles, gate, *, mixed=False, probes=()):
    if (
        gate["scope"] != "preflight_only"
        or gate["credit"] is not False
        or gate["clinical_transfer"] is not False
        or articles.keys() != gate["records"].keys()
    ):
        raise ValueError("Expected matching preflight cohort")
    if mixed and probes:
        raise ValueError("Choose one reading mode")
    patterns = probe_patterns(probes)
    by_term = {k: [] for k in patterns}
    counts = Counter()
    records = {}
    for pid, row in sorted(gate["records"].items()):
        if row["holds"] or row["action"] == "quarantine":
            counts["held"] += 1
            continue
        item = articles[pid]
        if not row["abstract_sha256"]:
            counts["missing_abstract"] += 1
            continue
        if (
            hashlib.sha256((item.get("abstract") or "").encode()).hexdigest()
            != row["abstract_sha256"]
        ):
            raise ValueError("Changed abstract")
        if patterns:
            spans = probe_spans(item, patterns)
            if spans:
                for term in spans["mentions"]:
                    by_term[term].append(pid)
                spans["check_species"] = pid in gate.get("species_hints", {}) or bool(
                    G["T"]["EXPERIMENT"].search(
                        (item.get("title") or "") + " " + item["abstract"]
                    )
                )
        else:
            spans = mixed_trial(item) if mixed else locate(item)
        if not spans:
            counts["outside_filter"] += 1
            continue
        counts["read"] += 1
        records[pid] = {
            "searches": row["current"],
            "abstract_sha256": row["abstract_sha256"],
            "prior_action": row["action"],
            **spans,
        }
    return {
        "scope": "literal_probe_reading_only"
        if patterns
        else ("verify_human_arm_only" if mixed else "challenge_reading_only"),
        **({"by_term": by_term} if patterns else {}),
        "credit": False,
        "clinical_transfer": False,
        "through": gate["through"],
        "counts": dict(counts),
        "records": records,
    }


def report(
    cache, prior, status, receipts, preflight, *, mixed=False, probes=(), gaps=None
):
    gate = read(preflight)
    checked, articles = G["collect_with_articles"](
        cache,
        prior,
        status,
        receipts,
        case_trials="case_trial_hints" in gate,
        compare_cases="case_comparisons" in gate,
        highlight_species="species_hints" in gate,
        highlight_arms="arm_hints" in gate,
    )
    if checked != gate:
        raise ValueError("Changed preflight")
    inputs = {"preflight_sha256": sha(preflight)}
    if gaps is not None:
        queue = read(gaps)
        records = queue["records"]
        if (
            probes
            or mixed
            or queue["scope"] != "reading_leads_only"
            or not records
            or len(records) != queue["names"]
            or sum(len(row["seats"]) for row in records.values()) != queue["seats"]
            or any(row["needed"] not in (1, 2, 3) for row in records.values())
        ):
            raise ValueError("Expected one nonempty triage list")
        probes = sorted(records)
        inputs.update(gaps_sha256=sha(gaps), gaps_through=queue["through"])
    return {**inputs, **select(articles, gate, mixed=mixed, probes=probes)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "prior", "status", "receipts", "preflight"):
        parser.add_argument(name, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--gaps",
        type=Path,
        help="Use literal names in a separate frozen triage list to revisit a prior cohort",
    )
    mode.add_argument(
        "--probes",
        nargs="+",
        default=(),
        help="Literal terms for one shared reading queue, never partner assignments",
    )
    mode.add_argument(
        "--mixed",
        action="store_true",
        help="Keep laboratory flags, locate clinical trial arms for human review",
    )
    print(json.dumps(report(**vars(parser.parse_args())), indent=2))
