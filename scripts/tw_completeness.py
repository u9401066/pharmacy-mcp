"""Compare two local databases. Write a bounded public report and a private worklist."""

import argparse
import json
import re
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from curation import bind_current, read, validate
from tw_profile_gaps import digest, reconcile
from tw_refresh import check_nhi

from pharmacy_mcp.domain.models.tw_formulation import (
    ALUMINUM_CODES,
    ALUMINUM_NAME,
    DECLARATIONS,
    EXTRACT_CODE,
    EXTRACT_NAME,
    AluminumBatch,
    DeclaredFormula,
    ExtractBatch,
    LiquidFormula,
    PackFormula,
    ProductNameFormula,
)
from pharmacy_mcp.domain.models.tw_graph import normalize
from pharmacy_mcp.domain.models.tw_product_review import DL_CODE, DL_NAME, signature
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_facts import coverage_rows
from pharmacy_mcp.infrastructure.storage.tw_graph import (
    connect,
    metadata,
    profile_inputs,
)


def fields(db):
    values = defaultdict(set)
    for item in coverage_rows(db):
        permit = item["permit"]
        values["listed"].add(permit)
        for field in (
            "ingredient_code",
            "atc",
            "insert_links",
            "permit_mappings",
            "label_candidates",
            "reviewed",
        ):
            if item[field]:
                values[field].add(permit)
            else:
                values.setdefault(field, set())
    if not values["listed"]:
        raise ValueError("Empty listing")
    return values


def compare(before, after):
    if not before["listed"] or before["listed"] != after["listed"]:
        raise ValueError("Reconcile changed permit cohort separately")
    counts = {}
    for field, permits in before.items():
        lost = permits - after[field]
        if lost:
            raise ValueError(f"Review regression in {field}: {sorted(lost)[:3]}")
        counts[field] = {
            "before": len(permits),
            "after": len(after[field]),
            "missing": len(after["listed"] - after[field]),
        }
    return counts


def blockers(report):
    if report["profile_cohort"] <= 0 or report["profile_cohort"] != sum(
        report["profile_mapping"].values()
    ):
        raise ValueError("Invalid cohort size")
    gaps = {
        k: row["missing"] for k, row in report["coverage"].items() if row["missing"]
    }
    if report["all_raw_rows_have_unambiguous_code_name"] != report["profile_cohort"]:
        gaps["raw_identifiers"] = (
            report["profile_cohort"] - report["all_raw_rows_have_unambiguous_code_name"]
        )
    if report["retained_exports"]:
        gaps["retained_exports"] = len(report["retained_exports"])
    if report["unresolved_profiles"]:
        gaps["unresolved_profiles"] = report["unresolved_profiles"]
    if report["unmapped_targets_in_mapped_permits"]:
        gaps["unmapped_targets_in_mapped_permits"] = report[
            "unmapped_targets_in_mapped_permits"
        ]
    for drug, group in report.get("additional_ingredient_groups", {}).items():
        if group["remaining"]:
            gaps[drug + "_unresolved"] = len(group["remaining"])
    for scope, n in report["binding"]["open"].items():
        if n:
            gaps[scope] = n
    if report["pairs"] != report["linked_pairs"]:
        gaps["unlinked_pairs"] = report["pairs"] - report["linked_pairs"]
    return gaps


def followup(raw, product, gap):
    """Keep simultaneous barriers and locator rows in the local worklist only."""
    if (
        raw["edges_truncated"]
        or product["facts_truncated"]
        or not raw["permit"] == product["permit"] == gap["permit"]
        or product["mapping"] != gap["mapping"]
        or product["mapping"] == "mapped"
        or product["interaction_queries"]
        or product["mechanisms"]
        or not gap["stop_reasons"]
    ):
        raise ValueError("Invalid stopped profile")
    rows = {
        str(i): [e["row"] for e in raw["edges"] if e["source"] == i]
        for i in (36, 37, 39, 43)
    }
    if not rows["37"] or not rows["43"] or rows["43"] != gap["rows"]:
        raise ValueError("Missing permit or component rows")
    links = [e["attributes"] for e in raw["edges"] if e["source"] == 39]
    inserts = [url for edge in links for url in edge["insert_urls"]]
    boxes = [url for edge in links for url in edge["box_urls"]]
    steps = []
    if not inserts:
        steps.append(
            {
                "field": "tfda39",
                "reason": "no_insert" if links else "no_link",
                "next_step": "查更新的 TFDA 39 或申請商核定仿單，以完整證號、品名、製造商、劑型及逐項計量核對。保留原始版本。",
            }
        )
    for key, check in product.items():
        if (
            key.startswith("prior_")
            or not isinstance(check, dict)
            or "next_step" not in check
        ):
            continue
        if not isinstance(check["next_step"], str) or not check["next_step"].strip():
            raise ValueError("Missing follow-up action")
        steps.append(
            {
                "field": key,
                "reason": check.get("stop")
                or check.get("reason")
                or product.get("formulation_stop")
                or key,
                "next_step": check["next_step"],
                **({"finding": check["finding"]} if check.get("finding") else {}),
            }
        )
    if not steps:
        raise ValueError("Linked profile lacks follow-up evidence")
    return {
        "permit": gap["permit"],
        "rows": rows,
        "stop_reasons": gap["stop_reasons"],
        "insert_urls": inserts,
        "box_urls": boxes,
        "actions": steps,
    }


def title_leads(permits, registry, records):
    """Find candidate rows only. Never turn a name or URL into a permit mapping."""
    pairs = defaultdict(set)
    by_chinese = defaultdict(set)
    by_english = defaultdict(set)
    observed = set()
    for permit, cn, en in registry:
        cn, en = normalize(cn), normalize(en)
        if cn and en:
            pairs[cn, en].add(permit)
        if permit in permits:
            observed.add(permit)
            if cn:
                by_chinese[cn].add(permit)
            if en:
                by_english[en].add(permit)
    if observed != set(permits):
        raise ValueError("Missing TFDA 37 permit for NHI search")
    result = {p: [] for p in sorted(permits)}
    for row, code, cn, en, url, start, end, ingredient in records:
        cn, en = normalize(cn), normalize(en)
        zh = by_chinese.get(cn, set())
        english = by_english.get(en, set())
        for permit in zh | english:
            match = re.fullmatch(
                r"https://lmspiq\.fda\.gov\.tw/web/DRPIQ/DRPIQ1000Result\?licId=([0-9]{8})",
                url,
            )
            locator = match[1] if match and match[1] != "00000000" else None
            both = pairs.get((cn, en), set())
            result[permit].append(
                {
                    "rowid": row,
                    "nhi_code": code,
                    "name_match": "both"
                    if permit in both
                    else "separate_rows"
                    if permit in zh and permit in english
                    else "chinese"
                    if permit in zh
                    else "english",
                    "other_bilingual_permits": sorted(both - {permit}),
                    "link_id": locator,
                    "appears_in_prior_ids": bool(
                        locator and locator in permits[permit]
                    ),
                    "effective_start": start,
                    "effective_end": end,
                    "ingredient": ingredient,
                }
            )
    return result


def nhi_leads(path, metadata, permits, registry):
    with closing(connect(path)) as db:
        if dict(db.execute("SELECT * FROM metadata")) != metadata:
            raise ValueError("Changed NHI index during reconciliation")
        rows = db.execute("""SELECT rowid,nhi_code,chinese_name,english_name,license_url,
            effective_start,effective_end,ingredient FROM nhi_drugs ORDER BY rowid""")
        return title_leads(permits, registry, rows)


def target_evidence(product):
    """Index evidence already present without assigning a single target."""
    if product["mapping"] != "mapped":
        raise ValueError("Unresolved profile in target queue")
    for name, item in product["mechanisms"].items():
        if item["target"] is not None:
            continue
        experimental = (
            item.get("glucose_evidence")
            or item.get("metabolite_evidence")
            or item.get("isomer_evidence")
            or item.get("endpoint_evidence")
            or item.get("experimental_evidence", {})
        )
        studies = item.get("receptor_studies", {})
        scope = (
            "receptor_studies"
            if studies
            else experimental.get("source_type")
            or item.get("evidence_scope")
            or "mechanism"
        )
        yield {
            "kind": "ingredient",
            **(
                {
                    "egp_status": experimental["egp_status"],
                    "directions": {
                        s["pmid"]: s["egp_direction"]
                        for s in experimental["studies"]
                        if "egp_direction" in s
                    },
                }
                if "egp_status" in experimental
                else {}
            ),
            "name": name,
            "scope": scope,
            "label": item["label"],
            "contrast": {k: item["contrast"][k] for k in ("status", "pmid")}
            if item.get("contrast")
            else None,
            "additional_source_id": item.get("additional_source", {}).get("id"),
            "section": item["section"],
            "study_pmids": sorted(
                {
                    s["pmid"]
                    for group in (studies, experimental)
                    for s in group.get("studies", [])
                }
            ),
            **(
                {
                    "identity_only_pmids": [
                        s["pmid"] for s in item["identity_evidence"]["studies"]
                    ]
                }
                if "identity_evidence" in item
                else {}
            ),
            **(
                {
                    "regimen_only_pmids": [
                        s["pmid"] for s in item["regimen_evidence"]["studies"]
                    ]
                }
                if "regimen_evidence" in item
                else {}
            ),
            **(
                {"animal_only_pmids": [s["pmid"] for s in experimental["studies"]]}
                if experimental.get("studies")
                and all(s.get("model") == "animal" for s in experimental["studies"])
                and not studies
                else {}
            ),
            **(
                {
                    "signal_only_pmids": [item["reporting_evidence"]["pmid"]],
                    "signal_next_step": item["reporting_evidence"]["next_step"],
                }
                if "reporting_evidence" in item
                else {}
            ),
            "next_step": experimental.get("next_step")
            or item.get("regimen_evidence", {}).get("next_step")
            or item.get("identity_evidence", {}).get("next_step")
            or (
                "查原研究的物質、受體或終點、暴露及適用族群，保留多標的和實驗限制。"
                if studies or experimental
                else "核對作用敘述與來源章節，另查直接標的研究。不可由成分角色推定單一標的。"
            ),
        }
    for name, material in product.get("materials", {}).items():
        if material.get("target") is None:
            yield {
                "kind": "material",
                "name": name,
                "scope": material["scope"],
                "code": material["code"],
                "next_step": "先確認原料規格、含量基準及分子身分，保留萃取物和投入原料的區別。",
            }


def target_followup(index, expected):
    """Keep overlaps explicit and check the independent raw-code denominator."""
    if sorted(index) != sorted(expected):
        raise ValueError("Changed target permit set")
    groups = {}
    only = 0
    for permit, items in sorted(index.items()):
        keys = set()
        if not items:
            raise ValueError("Missing target evidence")
        only += len(items) == 1
        for item in items:
            key = item["kind"], item["name"], item["scope"], item.get("code")
            evidence, permits, alone = groups.setdefault(key, (item, [], []))
            if key in keys or evidence != item:
                raise ValueError("Duplicate or inconsistent target evidence")
            keys.add(key)
            permits.append(permit)
            if len(items) == 1:
                alone.append(permit)
    rows = [dict(item, permits=p, only_gap_permits=a) for item, p, a in groups.values()]
    return {
        "permits": len(index),
        "single_gap_permits": only,
        "multiple_gap_permits": len(index) - only,
        "groups": sorted(
            rows,
            key=lambda x: (
                -len(x["permits"]),
                x["kind"],
                x["name"],
                x["scope"],
                x.get("code", ""),
            ),
        ),
    }


def run(args):
    fixed, fixed_hash = read(args.fixed)
    pending, queue_hash = read(args.queue)
    binding = bind_current(fixed, pending)
    book, _ = load_profiles()
    if book.reviews:
        for file in (args.before, args.after):
            for permit, review in book.reviews.permits.items():
                shells = review.shells or {}
                _, (product, *suppliers) = profile_inputs(file, [permit, *shells])
                if not review.matches(product, book.reviews.exports):
                    raise ValueError(f"Changed product review inputs: {permit}")
                for supplier in suppliers:
                    entry = shells[supplier["permit"]]
                    i = book.reviews.exports.index(supplier["formula_exports"])
                    if (
                        supplier["edges_truncated"]
                        or signature(supplier) != entry.record_sha256[i]
                    ):
                        raise ValueError("Changed empty shell record")
    with closing(connect(args.before)) as old, closing(connect(args.after)) as db:
        base = metadata(old)
        info = metadata(db)
        if base["snapshot"] != fixed["snapshot"]:
            raise ValueError("Wrong historical database")
        before = fields(old)
        after = fields(db)
        coverage = compare(before, after)
        for conn in (old, db):
            if conn.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("Damaged database")

        def label_ids(conn):
            return {
                r[0] for r in conn.execute("SELECT id FROM facts WHERE origin='label'")
            }

        if label_ids(old) - label_ids(db):
            raise ValueError("Existing label candidate disappeared")
        crosswalk = {
            code: (normalize(spelling), key)
            for key, item in book.ingredients.items()
            for code, spelling in item.names.items()
        }
        if any(isinstance(b, ExtractBatch) for b in book.combinations):
            crosswalk[EXTRACT_CODE] = (normalize(EXTRACT_NAME), EXTRACT_NAME)
        if any(isinstance(b, AluminumBatch) for b in book.combinations):
            crosswalk.update(
                {
                    c: (normalize(term), ALUMINUM_NAME)
                    for c, term in ALUMINUM_CODES.items()
                }
            )
        declarations = set()
        for batch in book.combinations:
            for formula in batch.permits.values():
                if isinstance(formula, LiquidFormula):
                    for c, (term, name) in formula.local_terms().items():
                        crosswalk[c] = (normalize(term), name)
                        if name in formula.materials():
                            declarations.add(c)
                if isinstance(formula, DeclaredFormula):
                    declarations.add(formula.code)
                    term, material = DECLARATIONS[formula.code]
                    crosswalk[formula.code] = (normalize(term), material)
                if isinstance(formula, (ProductNameFormula, PackFormula)):
                    crosswalk[formula.code] = (
                        normalize(formula.registered),
                        formula.ingredient,
                    )
        for preparation in book.preparations.values():
            if not preparation.stop:
                for c, part in preparation.parts.items():
                    if part.ingredient:
                        crosswalk[c] = (
                            normalize(part.registered_name),
                            part.ingredient,
                        )
        seen = set()
        names = defaultdict(set)
        row_by_permit = defaultdict(list)
        for permit, raw in db.execute("SELECT permit,body FROM edges WHERE source=43"):
            row = json.loads(raw)
            code = row["成分代碼"]
            spelling = normalize(row["成分名稱"])
            names[code].add(spelling)
            if code in crosswalk:
                if crosswalk[code][0] != spelling:
                    raise ValueError(f"Conflicting spelling: {code}")
                seen.add(code)
            row_by_permit[permit].append(code)
        if seen != crosswalk.keys():
            raise ValueError("Missing mapped code")
        cohort = {
            p
            for p in after["listed"]
            if set(row_by_permit[p]).intersection(fixed["cohort_codes"])
        }
        exports = {
            str(s["id"]): s["sha256"]
            for s in info["sources"]
            if s["id"] in (36, 37, 39, 43)
        }
        if len(exports) != 4:
            raise ValueError("Incomplete follow-up sources")
        actions = []
        targets = {}

        def capture_targets(product):
            items = list(target_evidence(product))
            if items:
                targets[product["permit"]] = items

        prior_ids = {}

        def capture(raw, product, gap):
            prior_ids[gap["permit"]] = {
                e["attributes"].get("舊證字號", "")
                for e in raw["edges"]
                if e["source"] == 36
            }
            actions.append(followup(raw, product, gap))

        replay = reconcile(
            db,
            args.tfda43,
            book,
            set(fixed["cohort_codes"]),
            on_gap=capture,
            on_mapped=capture_targets,
        )
        # The three strengths are outside r4's original 1,402, so measure
        # them separately against the same source rows in both profile versions.
        old_book, old_sha = load_profiles("20261214u-formulas")
        codes = set(book.ingredients["edoxaban"].names)
        prior = reconcile(db, args.tfda43, old_book, codes)
        current = reconcile(db, args.tfda43, book, codes)
        permits = {g["permit"] for g in prior["gaps"]}
        if (
            not book.strengths
            or permits != book.strengths.permits.keys()
            or permits & cohort
            or prior["mapping"] != {"unknown": 3}
            or current["mapping"] != {"mapped": 3}
            or current["cohort_sha256"] != prior["cohort_sha256"]
        ):
            raise ValueError("Changed tablet cohort or unresolved strength")
        strengths = {
            "prior_profile_sha256": old_sha,
            "cohort_sha256": current["cohort_sha256"],
            "permits": sorted(permits),
            "before": prior["mapping"],
            "after": current["mapping"],
        }
        oral = {}
        for drug in ("rivaroxaban", "itraconazole", "voriconazole"):
            previous, _ = load_profiles(
                "20261214aa-formulas" if drug == "voriconazole" else "20261214-repeats"
            )
            drug_codes = set(book.ingredients[drug].names)
            prior = reconcile(db, args.tfda43, previous, drug_codes)
            current = reconcile(db, args.tfda43, book, drug_codes)
            resolved = {p for p, unit in book.units.items() if unit.ingredient == drug}
            stopped = {
                p for p in book.unit_stops if drug_codes.intersection(row_by_permit[p])
            }
            group = resolved | stopped
            if (
                {g["permit"] for g in prior["gaps"]} != group
                or group & cohort
                or current["cohort_sha256"] != prior["cohort_sha256"]
                or current["permits"] != len(group)
                or {g["permit"] for g in current["gaps"]} != stopped
                or any(
                    book.unit_stops[g["permit"]].reason not in g["stop_reasons"]
                    for g in current["gaps"]
                )
            ):
                raise ValueError("Changed oral evidence cohort or stops")
            oral[drug] = {
                "before": prior["mapping"],
                "after": current["mapping"],
                "cohort_sha256": current["cohort_sha256"],
                "resolved": sorted(resolved),
                "remaining": sorted(stopped),
            }
        replay["profile_sha256"] = binding["profile_sha256"]
        if (
            replay["cohort_sha256"] != fixed["cohort_sha256"]
            or replay["permits"] != fixed["permits"]
            or fixed["listed"] != len(before["listed"])
        ):
            raise ValueError("Different profile denominator")
        if validate(replay) != validate(fixed) or replay["mapping"] != fixed["mapping"]:
            raise ValueError(
                "Changed mapping on source refresh, establish new baseline"
            )
        unresolved = validate(replay)
        if [item["permit"] for item in actions] != sorted(unresolved):
            raise ValueError("Incomplete follow-up queue")
        # A product label can refine a nonspecific code for this permit only.
        scoped = (
            {
                p
                for p, item in book.reviews.permits.items()
                if item.dl_hcl and not item.stop
            }
            if book.reviews
            else set()
        )
        registered = {
            p: item.code
            for batch in book.package_batches()
            for p, item in batch.permits.items()
            if item.code and not item.stop
        }
        shells = {
            p: review.shell_by_code
            for p, review in book.compositions.items()
            if not review.stop
        }
        powders = {p: entry.powders for p, entry in book.botanicals.items()}
        powders.update(
            {
                p: {m["code"]: m for m in entry.materials().values()}
                for p, entry in book.mixtures.items()
                if not entry.stop
            }
        )
        unknown_targets = sorted(
            p
            for p in cohort - unresolved
            if any(
                c == EXTRACT_CODE
                or c in powders.get(p, {})
                or c == registered.get(p)
                or c in ALUMINUM_CODES
                or c in declarations
                or book.ingredients[
                    DL_NAME if p in scoped and c == DL_CODE else crosswalk[c][1]
                ].target
                is None
                for c in row_by_permit[p]
                if c not in shells.get(p, {})
            )
        )
        raw_ambiguous = sorted(
            p
            for p in cohort
            if any(
                not c or len(names[c]) != 1 or not all(names[c])
                for c in row_by_permit[p]
            )
        )
        gaps = {
            field: sorted(after["listed"] - s)
            for field, s in after.items()
            if field != "listed"
        }
        registry = []
        for permit, body in db.execute("SELECT permit,body FROM edges WHERE source=37"):
            attrs = json.loads(body)
            registry.append((permit, attrs["中文品名"], attrs["英文品名"]))
        gaps.update(
            profile=replay["gaps"],
            profile_followup={
                "snapshot": info["snapshot"],
                "profile_sha256": fixed["profile_sha256"],
                "cohort_sha256": fixed["cohort_sha256"],
                "exports": exports,
                "pending": actions,
            },
            unknown_targets=unknown_targets,
            target_followup={
                "snapshot": info["snapshot"],
                "profile_sha256": fixed["profile_sha256"],
                "cohort_sha256": fixed["cohort_sha256"],
                **target_followup(targets, unknown_targets),
            },
            raw_identifiers=raw_ambiguous,
        )
    if len(unknown_targets) > replay["mapping"]["mapped"]:
        raise ValueError("Invalid target denominator")
    first = check_nhi(args.old_nhi)
    last = check_nhi(args.nhi)
    if first["sha256"] == last["sha256"] and first["row_count"] != last["row_count"]:
        raise ValueError("Unchanged NHI file has a different row count")
    if (
        last["sha256"] != digest(args.nhi_csv)
        or first["resource_id"] != last["resource_id"]
    ):
        raise ValueError("Wrong NHI source")
    # A matched title can refer to a different product or an obsolete permit.
    earlier = nhi_leads(args.old_nhi, first, prior_ids, registry)
    later = nhi_leads(args.nhi, last, prior_ids, registry)
    gaps["nhi_title_leads"] = {
        "scope": "discovery_only",
        "tfda37": exports["37"],
        "tfda36": exports["36"],
        "before": first["sha256"],
        "after": last["sha256"],
        "permits": {p: {"before": earlier[p], "after": later[p]} for p in later},
    }
    from pharmacy_mcp.infrastructure.providers.ddi import load_graph

    claims = load_graph().reports["claims"]
    linked = {tuple(sorted(c["pair"])) for c in claims if c.get("studies")}
    result = {
        "before": base["snapshot"],
        "after": info["snapshot"],
        "profile_report_sha256": fixed_hash,
        "queue_sha256": queue_hash,
        "binding": binding,
        "coverage": coverage,
        "retained_exports": [
            s["id"] for s in info["sources"] if s.get("retained_from")
        ],
        "tfda43": replay["source"],
        "codes_verified": len(seen),
        "profile_cohort": len(cohort),
        "separate_tablet_cohort": strengths,
        "additional_ingredient_groups": oral,
        "pk_sha256": load_graph().pk_sha256,
        "endpoint_scope_sha256": load_graph().scope.sha256,
        "case_sha256": load_graph().case_sha256,
        "doi_case_pairs_without_pmid": sorted(
            {
                tuple(sorted(signal["pair"]))
                for group in load_graph().cases.values()
                for signal in group
            }
            - linked
        ),
        "regulatory_sha256": load_graph().regulatory_sha256,
        "all_raw_rows_have_unambiguous_code_name": len(cohort) - len(raw_ambiguous),
        "profile_mapping": dict(replay["mapping"]),
        "unresolved_profiles": len(unresolved),
        "unmapped_targets_in_mapped_permits": len(unknown_targets),
        "pairs": pending["pairs"],
        "linked_pairs": len(linked),
        "nhi": {
            "before": first,
            "after": last,
            "source_changed": first["sha256"] != last["sha256"],
        },
        "profile_stop_reasons_overlapping": dict(
            Counter(reason for gap in replay["gaps"] for reason in gap["stop_reasons"])
        ),
    }
    result["blockers"] = blockers(result)
    result["status"] = "incomplete" if result["blockers"] else "awaiting_review"
    return result, gaps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in (
        "before",
        "after",
        "tfda43",
        "fixed",
        "queue",
        "old_nhi",
        "nhi",
        "nhi_csv",
        "output",
    ):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--require-complete", action="store_true")
    args = parser.parse_args()
    result, gaps = run(args)
    args.output.mkdir(parents=True)
    for name, data in (("report", result), ("worklist", gaps)):
        with (args.output / (name + ".json")).open("x", encoding="utf-8") as out:
            json.dump(data, out, indent=2, ensure_ascii=False)
            out.write("\n")
    print(result["status"], result["blockers"])
    if args.require_complete and result["blockers"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
