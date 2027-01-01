"""Keep reappearing reports in the reading queue even after a seat reaches three."""

import argparse
import hashlib
import json
import re
import runpy
from collections import Counter, defaultdict
from pathlib import Path

T = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
sha, read = T["sha"], T["read"]
CONTROL = re.compile(
    r"\b(?:placebo|crossover|cross-over|randomi[zs]ed|controlled)\b", re.I
)
SIGNAL = re.compile(
    r"\b(?:hypoglyca?emia|toxicity|adverse|tolerability|exposure|auc|pharmacokinetic\w*|cmax|clearance)\b",
    re.I,
)


def action(article, blocked):
    if blocked:
        return "quarantine"
    abstract = article.get("abstract")
    if not abstract:
        return "retrieve_abstract"
    if T["EXPERIMENT"].search(abstract + " " + article["title"]):
        return "check_species"
    if CONTROL.search(abstract) and SIGNAL.search(abstract):
        return "inspect_control_and_endpoint"
    return "read_other"


def report(prior, current, status, cache):
    old, now, alerts = map(read, (prior, current, status))
    before = old["receipts"]
    if (
        not before.items() < now["receipts"].items()
        or alerts["sweep_sha256"] != sha(current)
        or alerts["through"] != now["through"]
        or not set(now["receipts"].values()) <= set(alerts["receipt_files"])
    ):
        raise ValueError("Changed history or status")
    added = []
    previous = defaultdict(set)
    for name, digest in now["receipts"].items():
        path = current.parent / name
        if path.name != name or sha(path) != digest:
            raise ValueError("Changed receipt")
        if name not in before:
            added.append(path)
        else:
            for r in read(path).values():
                for pid in r["pmids"]:
                    previous[pid].add(r["id"])
    articles, sources, conflicts, counts = T["pooled_articles"](added, cache)
    if not conflicts.keys() <= now["conflicts"].keys():
        raise ValueError("Conflict missing from sweep")
    records = {}
    for pid, item in sorted(articles.items()):
        searches = sorted({s for ids in sources[pid].values() for s in ids})
        prior_ids = sorted(previous.get(pid, ()))
        if set(searches) & set(prior_ids):
            raise ValueError("Reused search ID")
        held = pid in now["conflicts"] or pid in alerts["pending"]
        abstract = item.get("abstract")
        records[pid] = {
            "previous": prior_ids,
            "current": searches,
            "action": action(item, held),
            "abstract_sha256": hashlib.sha256(abstract.encode()).hexdigest()
            if abstract and not held
            else None,
        }
    repeated = sum(bool(r["previous"]) for r in records.values())
    if counts["pmids"] - repeated != now["counts"]["pmids"] - old["counts"]["pmids"]:
        raise ValueError("Inconsistent PMID totals")
    return {
        "scope": "reading_only",
        "credit": False,
        "clinical_transfer": False,
        "inputs": {p.name: sha(p) for p in (prior, current, status)},
        "counts": {**counts, "repeated": repeated, "new": len(records) - repeated},
        "actions": dict(sorted(Counter(r["action"] for r in records.values()).items())),
        "records": records,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prior", "current", "status", "cache"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            report(args.prior, args.current, args.status, args.cache),
            ensure_ascii=False,
            indent=2,
        )
    )
