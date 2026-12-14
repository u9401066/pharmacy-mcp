"""Classify TFDA 43 repetitions without modifying any row or inferring a dose."""

import argparse
import json
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from curation import read, validate

from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import _edges, connect, metadata


def classify(rows):
    if len(rows) < 2:
        raise ValueError("Need repeated component rows")
    if all(r == rows[0] for r in rows):
        return "identical_fields"
    if len({(r["含量"], r["含量單位"], r["含量描述"]) for r in rows}) > 1:
        return "different_quantity_fields"
    if len({r["處方標示"] for r in rows}) > 1:
        return "different_bases"
    return "different_code_or_spelling"


def review(db, report):
    validate(report)
    info = metadata(db)
    book, digest = load_profiles()
    if info["snapshot"] != report["snapshot"] or digest != report["profile_sha256"]:
        raise ValueError("Wrong snapshot or profile")
    cases = []
    reasons = Counter()
    for gap in report["gaps"]:
        record = _edges(db, gap["permit"])
        product = book.resolve({**record, "facts": [], "facts_truncated": False})
        groups = defaultdict(list)
        if (
            record["edges_truncated"]
            or [r["row"] for r in product["components"]] != gap["rows"]
        ):
            raise ValueError("Missing TFDA source rows")
        for component in product["components"]:
            if component["ingredient"]:
                groups[component["ingredient"]].append(component)
        duplicates = []
        for group in groups.values():
            if len(group) > 1:
                reason = classify([item["raw"] for item in group])
                reasons[reason] += 1
                duplicates.append(
                    {"rows": [item["row"] for item in group], "reason": reason}
                )
        if bool(duplicates) != ("duplicate_ingredient" in gap["stop_reasons"]):
            raise ValueError("Repeat status changed")
        if duplicates:
            cases.append(
                {"permit": gap["permit"], "status": "stop", "groups": duplicates}
            )
    return {
        "snapshot": info["snapshot"],
        "profile_sha256": digest,
        "permits": len(cases),
        "group_counts": dict(reasons),
        "cases": cases,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ["snapshot", "report", "output"]:
        p.add_argument(name, type=Path)
    args = p.parse_args()
    report, digest = read(args.report)
    with closing(connect(args.snapshot)) as db:
        result = review(db, report)
    with args.output.open("x", encoding="utf-8") as f:
        json.dump({**result, "report_sha256": digest}, f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
