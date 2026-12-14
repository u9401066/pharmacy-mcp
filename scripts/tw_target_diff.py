"""Replay adjacent study-only releases on one TW graph. Count evidence links, not clinical certainty."""

import argparse
import json
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from curation import gate, read, validate
from tw_completeness import target_evidence, target_followup
from tw_profile_gaps import reconcile

from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import connect


def collect(db, source, report, through):
    book, digest = load_profiles(through)
    if digest != report["profile_sha256"]:
        raise ValueError("Wrong profile version")
    index = {}
    expected = set()

    def capture(product):
        if any(
            item.get("target") is None
            for section in ("mechanisms", "materials")
            for item in product.get(section, {}).values()
        ):
            expected.add(product["permit"])
        items = list(target_evidence(product))
        if items:
            index[product["permit"]] = items

    replay = reconcile(db, source, book, set(report["cohort_codes"]), on_mapped=capture)
    if (
        replay["cohort_sha256"] != report["cohort_sha256"]
        or replay["mapping"] != report["mapping"]
        or validate({**replay, "profile_sha256": digest}) != validate(report)
    ):
        raise ValueError("Changed cohort or mapping")
    return replay, target_followup(index, expected)["groups"]


def keyed(groups):
    items = {}
    for group in groups:
        key = group["kind"], group["name"], group.get("code")
        if (
            key[0] not in ("ingredient", "material")
            or key in items
            or not group["permits"]
            or len(set(group["permits"])) != len(group["permits"])
        ):
            raise ValueError("Duplicate group or invalid permit list")
        items[key] = group
    return items


def summarize(groups):
    ingredients = [g for g in groups if g["kind"] == "ingredient"]
    linked = [g for g in ingredients if g["study_pmids"]]
    return {
        "ingredient_groups": len(ingredients),
        "groups_with_studies": len(linked),
        "distinct_pmids": len({p for g in linked for p in g["study_pmids"]}),
        "permits_with_any_study": len({p for g in linked for p in g["permits"]}),
        "ingredient_permit_pairs": sum(len(g["permits"]) for g in ingredients),
        "pairs_with_studies": sum(len(g["permits"]) for g in linked),
        "material_groups_excluded": sum(g["kind"] == "material" for g in groups),
    }


def compare(before, after):
    left, right = keyed(before), keyed(after)
    if not left or left.keys() != right.keys():
        raise ValueError("Changed target groups")
    changes = []
    missing = []
    contrasts = {}
    animal_only = []
    signals = []
    members = sha256()
    for key, row in sorted(right.items()):
        old = left[key]
        if sorted(old["permits"]) != sorted(row["permits"]):
            raise ValueError("Changed target permits")
        members.update(json.dumps([key, sorted(row["permits"])]).encode() + b"\n")
        if key[0] == "material":
            continue
        if old["contrast"] != row["contrast"]:
            raise ValueError("Changed contrast requires separate review")
        if row["contrast"]:
            contrasts[row["name"]] = row["contrast"]
        prior, now = set(old["study_pmids"]), set(row["study_pmids"])
        if now.intersection(row.get("regimen_only_pmids", [])) or now.intersection(
            row.get("identity_only_pmids", [])
        ):
            raise ValueError("Non-attributable evidence counted as ingredient study")
        old_signal = set(old.get("signal_only_pmids", []))
        signal = set(row.get("signal_only_pmids", []))
        if (old_signal | signal) & (prior | now) or old_signal - signal:
            raise ValueError("Lost or reclassified reporting signal")
        if signal:
            signals.append(
                {
                    "ingredient": row["name"],
                    "permits": len(row["permits"]),
                    "before": sorted(old_signal),
                    "after": sorted(signal),
                    "next_step": row["signal_next_step"],
                }
            )
        if animal := row.get("animal_only_pmids"):
            if set(animal) != now:
                raise ValueError("Mismatched animal study scope")
            animal_only.append(
                {
                    "ingredient": row["name"],
                    "permits": len(row["permits"]),
                    "pmids": sorted(animal),
                    "next_step": row["next_step"],
                }
            )
        if prior - now:
            raise ValueError("Lost study linkage")
        if now - prior:
            changes.append(
                {
                    "ingredient": row["name"],
                    "permits": len(row["permits"]),
                    "before": sorted(prior),
                    "after": sorted(now),
                    "scope": row["scope"],
                }
            )
        if not now:
            missing.append(
                {
                    "ingredient": row["name"],
                    "permits": len(row["permits"]),
                    "next_step": row["next_step"],
                    **(
                        {"regimen_only_pmids": row["regimen_only_pmids"]}
                        if row.get("regimen_only_pmids")
                        else {}
                    ),
                }
            )
    return {
        "scope": "ingredient_study_links_only",
        "members_sha256": members.hexdigest(),
        "before": summarize(before),
        "after": summarize(after),
        "changes": changes,
        "separate_contrasts": contrasts,
        "animal_only_followup": animal_only,
        "separate_reporting_signals": signals,
        "without_study_links": sorted(
            missing, key=lambda r: (-r["permits"], r["ingredient"])
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("database", "tfda43", "before", "after", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--through", nargs=2, required=True, metavar=("OLD", "NEW"))
    args = parser.parse_args()
    before, first = read(args.before)
    after, last = read(args.after)
    delta = gate(before, after, first)
    if delta["resolved"] or before["gaps"] != after["gaps"]:
        raise ValueError("Not a study-only comparison")
    with closing(connect(args.database)) as db:
        old, left = collect(db, args.tfda43, before, args.through[0])
        current, right = collect(db, args.tfda43, after, args.through[1])
    if current != old:
        raise ValueError("Changed TFDA replay")
    report = {
        "snapshot": current["snapshot"],
        "tfda43": current["source"]["sha256"],
        "cohort_sha256": current["cohort_sha256"],
        "permits": current["permits"],
        "reports": [first, last],
        "profiles": [before["profile_sha256"], after["profile_sha256"]],
        **compare(left, right),
    }
    with args.output.open("x") as out:
        out.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
