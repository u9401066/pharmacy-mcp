"""Reconcile every component against TFDA 43 on an immutable permit cohort."""

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import (
    PERMIT,
    SOURCES,
    _csv_file,
    _edges,
    connect,
    metadata,
    profile_exports,
)


def digest(path):
    with path.open("rb") as raw:
        return hashlib.file_digest(raw, "sha256").hexdigest()


def reconcile(db, source_file, book, cohort_codes, *, on_gap=None, on_mapped=None):
    info = metadata(db)
    source = next(item for item in info["sources"] if item["id"] == 43)
    if source["sha256"] != digest(source_file):
        raise ValueError("Source file does not match graph")
    eligible = {row[0] for row in db.execute("SELECT id FROM listed")}
    rows = defaultdict(list)
    with _csv_file(source_file) as stream:
        for number, row in enumerate(csv.DictReader(stream, strict=True), 1):
            permit = row[PERMIT].strip()
            if permit in eligible:
                rows[permit].append(
                    (number, {k: row[k].strip() for k in SOURCES[43][2].split()})
                )
    if source["sha256"] != digest(source_file):
        raise ValueError("Source file changed")
    permits = sorted(
        p
        for p, items in rows.items()
        if any(v["成分代碼"] in cohort_codes for _, v in items)
    )
    gaps = []
    counts = Counter()
    component_counts = Counter()
    for permit in permits:
        raw = _edges(db, permit)
        facts = []
        if (
            permit in book.unit_stops
            or permit in book.compositions
            or permit in book.botanicals
            or permit in book.mixtures
            or permit in book.units
            or (book.reviews and permit in book.reviews.permits)
            or any(permit in batch.permits for batch in book.package_batches())
            or (book.strengths and permit in book.strengths.permits)
            or permit in book.salt_conflicts
            or any(permit in getattr(b, "stops", {}) for b in book.combinations)
            or book.formula_batch(permit)
            or (book.product_checks and permit in book.product_checks.permits)
        ):
            facts = [
                json.loads(row[0])
                for row in db.execute(
                    "SELECT body FROM facts WHERE permit=? ORDER BY id LIMIT 51",
                    (permit,),
                )
            ]
        product = book.resolve(
            {
                **raw,
                "formula_exports": profile_exports(info),
                "facts": facts[:50],
                "facts_truncated": len(facts) > 50,
            }
        )
        components = product["components"]
        if (
            raw["edges_truncated"]
            or [(c["row"], c["raw"]) for c in components] != rows[permit]
        ):
            raise ValueError("Graph component rows differ from TFDA export")
        counts[product["mapping"]] += 1
        if product["mapping"] == "mapped":
            if on_mapped is not None:
                on_mapped(product)
            continue
        missing = []
        for item in components:
            if item["mapping_status"] == "matched":
                continue
            attrs = item["raw"]
            code = attrs["成分代碼"]
            component_counts[code] += 1
            missing.append(
                {
                    "row": item["row"],
                    "code": code,
                    "name": attrs["成分名稱"],
                    "reason": item["mapping_status"],
                }
            )
        gaps.append(
            {
                "permit": permit,
                "rows": [c["row"] for c in components],
                "mapping": product["mapping"],
                "unresolved": missing,
                "stop_reasons": sorted(
                    {r["reason"] for r in missing}
                    | (
                        {product["formulation_stop"]}
                        if product.get("formulation_stop")
                        else set()
                    )
                    | (
                        {"duplicate_ingredient"}
                        if len([c for c in components if c["ingredient"]])
                        != len({c["ingredient"] for c in components if c["ingredient"]})
                        else set()
                    )
                    | ({"over_component_limit"} if len(components) > 4 else set())
                ),
            }
        )
        if on_gap is not None:
            on_gap(raw, product, gaps[-1])
    return {
        "snapshot": info["snapshot"],
        "indexed_at": info["indexed_at"],
        "source": source,
        "cohort_codes": sorted(cohort_codes),
        "listed": len(eligible),
        "permits": len(permits),
        "cohort_sha256": hashlib.sha256("\n".join(permits).encode()).hexdigest(),
        "mapping": counts,
        "unresolved_rows_by_code": component_counts,
        "gaps": gaps,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("tfda43", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Store a compact permit queue with row numbers and unresolved codes",
    )
    args = parser.parse_args()
    book, profile_hash = load_profiles()
    old = None
    if args.baseline:
        from curation import read

        old, baseline_digest = read(args.baseline)
    codes = (
        set(old["cohort_codes"])
        if old
        else {code for i in book.ingredients.values() for code in i.names}
    )
    with closing(connect(args.snapshot)) as db:
        report = reconcile(db, args.tfda43, book, codes)
    report["profile_sha256"] = profile_hash
    if old:
        if old["cohort_sha256"] != report["cohort_sha256"]:
            raise ValueError(
                "Permit cohort changed. Do not compare different denominators"
            )
        before = {x["permit"] for x in old["gaps"]}
        after = {x["permit"] for x in report["gaps"]}
        report["delta"] = {
            "baseline_sha256": baseline_digest,
            "before": old["mapping"],
            "resolved": sorted(before - after),
            "regressed": sorted(after - before),
        }
    if args.compact:
        for gap in report["gaps"]:
            gap["missing_codes"] = sorted({x["code"] for x in gap.pop("unresolved")})
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(report, out, ensure_ascii=False, indent=None if args.compact else 2)
        out.write("\n")


if __name__ == "__main__":
    main()
