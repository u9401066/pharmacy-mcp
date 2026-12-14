"""Offline maintenance queue and fixed-cohort checks. Never publish or mutate inputs."""

import argparse
import json
import re
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path


def validate(report):
    for key in ("snapshot", "profile_sha256", "cohort_sha256"):
        if not re.fullmatch("[a-f0-9]{64}", report[key]):
            raise ValueError("Missing fingerprint")
    if report["source"]["id"] != 43 or not re.fullmatch(
        "[a-f0-9]{64}", report["source"]["sha256"]
    ):
        raise ValueError("Invalid TFDA source")
    statuses = Counter()
    seen = set()
    rows = set()
    for gap in report["gaps"]:
        if (
            not gap["permit"]
            or gap["permit"] in seen
            or gap["mapping"] not in {"ambiguous", "incomplete", "unknown"}
        ):
            raise ValueError("Duplicate or invalid permit")
        seen.add(gap["permit"])
        statuses[gap["mapping"]] += 1
        if not gap["rows"] or not gap["stop_reasons"]:
            raise ValueError("Missing attribution")
        for n in gap["rows"]:
            if (
                type(n) is not int
                or not 1 <= n <= report["source"]["rows"]
                or n in rows
            ):
                raise ValueError("Invalid source row")
            rows.add(n)
    if not 0 < report["permits"] <= report["listed"] or len(seen) > report["permits"]:
        raise ValueError("Invalid denominator")
    statuses["mapped"] = report["permits"] - len(seen)
    if statuses != Counter(report["mapping"]):
        raise ValueError("Inconsistent mapping totals")
    return seen


def queue(report):
    validate(report)
    combinations = defaultdict(list)
    affected = Counter()
    held = Counter()
    review = []
    for gap in report["gaps"]:
        codes = (
            tuple(sorted(set(gap["missing_codes"])))
            if "missing_codes" in gap
            else tuple(sorted({x["code"] for x in gap["unresolved"]}))
        )
        reasons = set(gap["stop_reasons"])
        affected.update(codes)
        if (
            reasons == {"uncurated_code"}
            and codes
            and all(codes)
            and gap["mapping"] == "incomplete"
        ):
            combinations[codes].append(gap["permit"])
        else:
            held.update(reasons)
            review.append(gap["permit"])
    if affected.keys() != report["unresolved_rows_by_code"].keys() or any(
        report["unresolved_rows_by_code"][k] < v for k, v in affected.items()
    ):
        raise ValueError("Inconsistent unresolved row counts")
    bundles = [
        {"codes": list(k), "possible_permits": len(v), "example": min(v)}
        for k, v in combinations.items()
    ]
    bundles.sort(key=lambda r: (-r["possible_permits"], len(r["codes"]), r["codes"]))
    codes = [
        {
            "code": k,
            "rows": report["unresolved_rows_by_code"][k],
            "affected": n,
            "single_gap": len(combinations.get((k,), [])),
        }
        for k, n in affected.items()
    ]
    codes.sort(key=lambda r: (-r["single_gap"], -r["affected"], r["code"]))
    return {
        "permit_count": report["permits"],
        "mapping": report["mapping"],
        "manual_review": sorted(review),
        "overlapping_reasons": dict(sorted(held.items())),
        "codes": codes,
        "bundles": bundles,
    }


def gate(before, after, baseline_hash):
    left = validate(before)
    right = validate(after)
    for key in (
        "snapshot",
        "source",
        "cohort_sha256",
        "permits",
        "listed",
        "cohort_codes",
    ):
        if before[key] != after[key]:
            raise ValueError(f"Incomparable {key}")
    expected = {
        "baseline_sha256": baseline_hash,
        "before": before["mapping"],
        "resolved": sorted(left - right),
        "regressed": sorted(right - left),
    }
    if after.get("delta") != expected:
        raise ValueError("Inconsistent or unbound delta")
    if expected["regressed"]:
        raise ValueError("Previously complete permit regressed")
    if left != right and before["profile_sha256"] == after["profile_sha256"]:
        raise ValueError("Changed result without a profile change")
    return expected


def read(path):
    raw = path.read_bytes()
    return json.loads(raw), sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    report, digest = read(args.report)
    result = {
        "report_sha256": digest,
        "profile_sha256": report["profile_sha256"],
        "queue": queue(report),
    }
    if args.baseline:
        old, base_hash = read(args.baseline)
        result["checked_delta"] = gate(old, report, base_hash)
    with args.output.open("x", encoding="utf8") as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
        out.write("\n")


if __name__ == "__main__":
    main()
