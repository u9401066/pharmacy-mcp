"""Recheck TFDA contraindications against the current ranked partners, keeping every gap."""

import argparse
import hashlib
import json
import runpy
from collections import Counter
from pathlib import Path

P = runpy.run_path(str(Path(__file__).with_name("atc3_product_evidence.py")))
sha, read = P["SHA"], P["read"]
STRUCTURED = {"html_section_7", "no_information"}


def scan(raw, permit, source, partners):
    if hashlib.sha256(raw).hexdigest() != source["sha256"]:
        raise ValueError("Changed source")
    page = P["Page"]()
    page.feed(raw.decode("utf-8-sig"))
    page.close()
    if page.permits != [permit] or page.heading or page.inner:
        raise ValueError("Unverified product")
    if page.sections.get("7") != "交互作用":
        raise ValueError("Missing interaction section")
    section7 = " ".join(page.content.get("7", []))
    if hashlib.sha256(section7.encode()).hexdigest() != source["section_sha256"]["7"]:
        raise ValueError("Changed section 7")
    section4 = " ".join(page.content.get("4", []))
    if not section4 or page.sections.get("4") != "禁忌":
        return {"state": "verify_heading"}
    terms = P["terms"](section4, partners)
    return {
        "state": "review_context" if terms else "no_named_hit",
        "section4_sha256": hashlib.sha256(section4.encode()).hexdigest(),
        "section7_sha256": source["section_sha256"]["7"],
        "mentions": terms,
        "absent_from_section7": sorted(
            set(terms) - set(P["terms"](section7, partners))
        ),
    }


def report(batch, original, recovery):
    patch, index_path, notes = P["locations"](batch)
    index, review = P["extend_review"](read(notes), batch=batch)
    seats, evidence, snapshot = P["cohort"](batch)
    recovered = P["recovered_rows"]()
    records = {}
    counts = Counter()
    for key, row in sorted(index["records"].items()):
        if seats[key]["example_code"] != row["code"]:
            raise ValueError("Changed representative")
        drug = evidence[row["name"]]
        partners = sorted(drug["after"].keys() | drug["held"].keys())
        folder = original
        sources = [(s["scope"], s) for s in row["captures"]]
        pending = review["seats"][key].get(
            "attempt_history", [row.get("retrieval_pending")]
        )[-1]
        recovered_here = bool(
            pending and P["match_recovery"](pending, recovered.get(key))
        )
        if recovered_here:
            folder = recovery
            sources = [(s["scope"], s.get("capture")) for s in recovered[key]["files"]]
        checks = []
        for number, (scope, source) in enumerate(sources, 1):
            check = {"scope": scope, "number": number, "state": "other_format"}
            if scope in STRUCTURED:
                if not source or source["scope"] != scope:
                    raise ValueError("Unverified capture scope")
                raw = (folder / f"{key}-{number}.raw").read_bytes()
                check.update(scan(raw, row["permit"], source, partners))
                check.update(
                    source_sha256=source["sha256"], observed=source["observed"]
                )
            counts[check["state"]] += 1
            checks.append(check)
        records[key] = {
            "code": row["code"],
            "permit": row["permit"],
            "ingredient": row["name"],
            "partners": partners,
            "attempt": "recovery"
            if recovered_here
            else "pending"
            if pending
            else "original"
            if sources
            else "no_capture",
            "checks": checks,
        }
    return {
        "scope": "mentions_only",
        "credit": False,
        "clinical_transfer": False,
        "batch": batch,
        "snapshot": snapshot,
        "inputs": {
            path.name: sha(path) for path in (patch, index_path, notes, P["RECOVERY"])
        },
        "counts": {
            "seats": len(records),
            "files": sum(counts.values()),
            **dict(sorted(counts.items())),
        },
        "records": records,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", choices=P["BATCHES"])
    for key in ("original", "recovery", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    data = report(args.batch, args.original, args.recovery)
    with args.output.open("x", encoding="utf-8") as out:
        print(json.dumps(data, indent=2, ensure_ascii=False), file=out)
