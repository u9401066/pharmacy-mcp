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


def select(articles, gate, *, mixed=False):
    if (
        gate["scope"] != "preflight_only"
        or gate["credit"] is not False
        or gate["clinical_transfer"] is not False
        or articles.keys() != gate["records"].keys()
    ):
        raise ValueError("Expected matching preflight cohort")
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
        "scope": "verify_human_arm_only" if mixed else "challenge_reading_only",
        "credit": False,
        "clinical_transfer": False,
        "through": gate["through"],
        "counts": dict(counts),
        "records": records,
    }


def report(cache, prior, status, receipts, preflight, *, mixed=False):
    gate = read(preflight)
    if G["collect"](cache, prior, status, receipts) != gate:
        raise ValueError("Changed preflight")
    articles, _, _, _ = G["T"]["pooled_articles"]([receipts], cache)
    return {"preflight_sha256": sha(preflight), **select(articles, gate, mixed=mixed)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "prior", "status", "receipts", "preflight"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--mixed",
        action="store_true",
        help="Keep laboratory flags, locate clinical trial arms for human review",
    )
    print(json.dumps(report(**vars(parser.parse_args())), indent=2))
