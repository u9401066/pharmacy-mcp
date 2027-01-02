"""Validate optional synonym searches and repair only explicit failed OR terms."""

import argparse
import json
import re
import runpy
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_pubchem_terms.py")))
read, sha = M["read"], M["sha"]


def clause(words):
    return "(" + " OR ".join(w + "[tiab]" for w in words) + ")"


def terms(query):
    group, sep, rest = query.partition(")")
    words = re.findall(r"([a-z]{5,22})\[tiab\]", group)
    if (
        not words
        or len(words) != len(set(words))
        or group + sep != clause(words)
        or not rest.endswith(" NOT review[pt]")
    ):
        raise ValueError("Expected a distinct positive synonym group")
    return words, rest


def retry(query, warnings):
    words, suffix = terms(query)
    failed = set()
    for message in warnings:
        match = re.fullmatch(
            r"PubMed did not find term '([a-z]+)'; that clause matched nothing\.",
            message,
        )
        if not match or match[1] not in words:
            raise ValueError("Check search diagnostics manually")
        failed.add(match[1])
    keep = [v for v in words if v not in failed]
    if not keep or not failed:
        raise ValueError("No automatic retry")
    return clause(keep) + suffix


def repair(plan, cache):
    jobs = []
    for item in plan:
        key = item["id"]
        if not re.fullmatch("[a-zA-Z0-9_-]{1,79}", key):
            raise ValueError("Invalid search id")
        file = cache / (key + ".json")
        if not file.exists():
            continue
        raw = read(file)
        if raw["q"] != item["q"] or raw["limit"] != item["limit"]:
            raise ValueError("Changed capture")
        if raw["warnings"]:
            jobs.append(
                {
                    **item,
                    "id": key + "r",
                    "name": key + "r",
                    "q": retry(item["q"], raw["warnings"]),
                }
            )
    return jobs


def audit(discovery, intake, receipts):
    bank = read(discovery)
    if bank["scope"] != "term_discovery_only" or any(
        bank[k] is not False
        for k in ("identity_transfer", "clinical_transfer", "credit")
    ):
        raise ValueError("Cannot import alias assignments")
    log = read(intake)
    live = read(receipts)
    if log["ready"] != {k: v["sha256"] for k, v in live.items()}:
        raise ValueError("Mismatched active queries")
    rows = {}
    for key, item in {**log["excluded"], **live}.items():
        words, _ = terms(item["q"])
        targets = [
            name
            for name, row in bank["records"].items()
            if row["state"] == "search_only" and set(words) <= set(row["terms"])
        ]
        if len(targets) != 1 or set(words) & bank["shared_terms"].keys():
            raise ValueError("Ambiguous or unknown candidate")
        if (replacement := item.get("replacement")) and (
            retry(item["q"], item["warnings"]) != live[replacement]["q"]
        ):
            raise ValueError("Changed synonym retry")
        rows[key] = {
            "name": targets[0],
            "terms": words,
            "status": item.get("reason", "ready"),
        }
    return {
        "scope": "synonym_queries_only",
        "credit": False,
        "identity_transfer": False,
        "clinical_transfer": False,
        "inputs": {f.name: sha(f) for f in (discovery, intake, receipts)},
        "records": dict(sorted(rows.items())),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_subparsers(dest="mode", required=True)
    fix = cmd.add_parser("retry")
    fix.add_argument("plan", type=Path)
    fix.add_argument("hits", type=Path)
    check = cmd.add_parser("audit")
    for k in ("discovery", "intake", "receipts"):
        check.add_argument(k, type=Path)
    args = cli.parse_args()
    print(
        json.dumps(
            repair(read(args.plan), args.hits)
            if args.mode == "retry"
            else audit(args.discovery, args.intake, args.receipts),
            indent=2,
            ensure_ascii=False,
        )
    )
