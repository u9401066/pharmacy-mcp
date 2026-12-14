"""Replay ingredient-study provenance and all stopped permits through the local agent API."""

import argparse
import asyncio
import json
from collections import Counter
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from curation import read, validate
from tw_profile_gaps import reconcile

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.config import settings
from pharmacy_mcp.domain.models.tw_formulation import PackFormula, ProductNameFormula
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import connect


def expected_names(permit, codes, ordinary, scoped):
    """Some code mappings require an exact permit in addition to TFDA 43."""
    return {name for name, ids in ordinary.items() if codes & ids} | {
        name for (p, code), name in scoped.items() if p == permit and code in codes
    }


def scoped_names(book, evidence):
    """Use only form- and permit-bound identities, including prepared materials."""
    scoped = {
        (p, formula.code): formula.ingredient
        for batch in book.combinations
        for p, formula in batch.permits.items()
        if isinstance(formula, (ProductNameFormula, PackFormula))
        and formula.ingredient in evidence
    }
    for permit, prep in book.preparations.items():
        if prep.stop is not None:
            continue
        for code, part in prep.parts.items():
            if (
                part.ingredient in evidence
                and scoped.setdefault((permit, code), part.ingredient)
                != part.ingredient
            ):
                raise ValueError("Conflicting permit-specific identities")
    if (
        (panel := book.registered_salt)
        and "pyridoxine" in evidence
        and scoped.setdefault((panel.permit, panel.code), "pyridoxine") != "pyridoxine"
    ):
        raise ValueError("Conflicting registered salt identity")
    return scoped


def study_sources(study):
    if study.get("scope") == "scanned_pages":
        return {(p["url"], p["sha256"]) for p in study["pages"]}
    return {
        (f"https://pubmed.ncbi.nlm.nih.gov/{study['pmid']}/", study["abstract_sha256"])
    }


def check_product(product, mapping, expected, evidence, refs, warnings):
    if product["mapping"] != mapping:
        raise ValueError("Unexpected mapping")
    mechanisms = product["mechanisms"]
    if mapping != "mapped":
        if mechanisms or product["interaction_queries"]:
            raise ValueError("Unresolved permit activated a mechanism")
        return
    found = {name for name, item in mechanisms.items() if "endpoint_evidence" in item}
    if found != expected or mechanisms.keys() & evidence.keys() != expected:
        raise ValueError("Unexpected study attribution")
    for name in expected:
        mechanism = mechanisms[name]
        group = evidence[name]
        if (
            mechanism["endpoint_evidence"] != group
            or mechanism["target"] is not None
            or group["product_effect"] != "not_established"
            or not any(group["limitation"] in w for w in warnings)
            or any(not study_sources(s) <= refs for s in group["studies"])
        ):
            raise ValueError("Changed endpoint, source or scope")


def summarize(expected, evidence):
    groups = {}
    human = set()
    for name, group in evidence.items():
        ids = sorted(p for p, names in expected.items() if name in names)
        if not ids:
            raise ValueError("Missing ingredient group")
        models = {study["pmid"]: study["model"] for study in group["studies"]}
        if "human" in models.values():
            human.update(ids)
        groups[name] = {
            "permits": len(ids),
            "permits_sha256": sha256("\n".join(ids).encode()).hexdigest(),
            "study_models": models,
        }
    return {
        "scope": "endpoint_evidence_only",
        "groups": groups,
        "distinct_permits": len(expected),
        "pairs": sum(len(names) for names in expected.values()),
        "with_human_ingredient_study": len(human),
        "without_human_ingredient_study": len(expected.keys() - human),
        "overlap": dict(
            sorted(
                Counter(
                    " + ".join(sorted(names)) for names in expected.values()
                ).items()
            )
        ),
    }


def check_signals(product, expected, signals, refs, warnings):
    actual = {
        name: item["reporting_evidence"]
        for name, item in product["mechanisms"].items()
        if "reporting_evidence" in item
    }
    if actual != {name: signals[name] for name in expected & signals.keys()}:
        raise ValueError("Wrong reporting signal attribution")
    for signal in actual.values():
        if (
            (signal["url"], signal["document_sha256"]) not in refs
            or (
                f"https://pubmed.ncbi.nlm.nih.gov/{signal['pmid']}/",
                signal["abstract_sha256"],
            )
            not in refs
            or not any(signal["limitation"] in w for w in warnings)
            or signal["patient_incidence"] is not None
            or signal["causality"] is not None
        ):
            raise ValueError("Invalid reporting source or inference")


async def replay(args):
    report, report_hash = read(args.fixed)
    stopped = validate(report)
    book, digest = load_profiles()
    if report["profile_sha256"] != digest or not book.endpoint_evidence:
        raise ValueError("Wrong endpoint evidence version")
    evidence = {k: v.model_dump(mode="json") for k, v in book.endpoint_evidence.items()}
    signals = {k: v.model_dump(mode="json") for k, v in book.reporting_evidence.items()}
    if not signals.keys() <= evidence.keys():
        raise ValueError("Reporting signal outside replay")
    ordinary = {name: set(book.ingredients[name].names) for name in evidence}
    scoped = scoped_names(book, evidence)
    expected = {}

    def capture(product):
        permit = product["permit"]
        codes = {item["raw"]["成分代碼"] for item in product["components"]}
        names = expected_names(permit, codes, ordinary, scoped)
        if names != product["mechanisms"].keys() & evidence.keys():
            raise ValueError(f"Review code attribution for {permit}")
        if names:
            expected[permit] = names

    with closing(connect(args.database)) as db:
        current = reconcile(
            db, args.tfda43, book, set(report["cohort_codes"]), on_mapped=capture
        )
    if (
        current["cohort_sha256"] != report["cohort_sha256"]
        or current["mapping"] != report["mapping"]
        or validate({**current, "profile_sha256": digest}) != stopped
    ):
        raise ValueError("Changed cohort or mapping")
    mappings = {item["permit"]: item["mapping"] for item in current["gaps"]}
    settings.tw_graph_path = str(args.database.resolve())
    harness = PharmacyHarness()

    if not (book.precautions.keys() | book.other_precautions.keys()) <= stopped:
        raise ValueError("Precautions escaped stopped cohort")

    async def query(permit):
        response = await harness.query(permit, sources=["tw-profile"])
        data = response.data["provider_results"]["tw-profile"]
        (product,) = data["products"]
        if (
            response.status != "partial"
            or data["snapshot"] != current["snapshot"]
            or data["profile_sha256"] != digest
            or data["ddi"]
            or product["permit"] != permit
        ):
            raise ValueError(f"Wrong query scope for {permit}")
        panel = book.precautions.get(permit) or book.other_precautions.get(permit)
        actual = (
            dict(product["label_precautions"])
            if "label_precautions" in product
            else None
        )
        context = actual.pop("external_context", None) if actual else None
        if permit == "衛署藥製字第047884號":
            (study,) = (
                s
                for s in evidence["carisoprodol"]["studies"]
                if s["pmid"] == "35160309"
            )
            tables = book.other_precautions[permit].disposition.model_dump(mode="json")
            if (
                not context
                or context["scope"] != "ingredient_research_only"
                or context["study"] != study
                or context["tables"] != tables
                or not any(context["limitation"] in w for w in response.warnings)
                or not {
                    (
                        "https://pubmed.ncbi.nlm.nih.gov/35160309/",
                        study["abstract_sha256"],
                    ),
                    (tables["url"], tables["document_sha256"]),
                }
                <= {(s.uri, s.version) for s in response.sources}
            ):
                raise ValueError("Unverified accumulation context")
        elif context:
            raise ValueError("Unrelated accumulation context")
        if actual != (panel.public() if panel else None):
            raise ValueError(f"Changed precaution attribution for {permit}")
        if panel and (
            any(
                (panel.url, c.sha256)
                not in {(s.uri, s.version) for s in response.sources}
                for c in panel.captures
            )
            or not any(panel.public()["limitation"] in w for w in response.warnings)
        ):
            raise ValueError(f"Missing precaution sources or scope for {permit}")
        check_signals(
            product,
            expected.get(permit, set()),
            signals,
            {(s.uri, s.version) for s in response.sources},
            response.warnings,
        )
        check_product(
            product,
            mappings.get(permit, "mapped"),
            expected.get(permit, set()),
            evidence,
            {(s.uri, s.version) for s in response.sources},
            response.warnings,
        )

    permits = sorted(expected.keys() | stopped)
    for i in range(0, len(permits), 4):
        await asyncio.gather(*(query(p) for p in permits[i : i + 4]))
    return {
        "snapshot": current["snapshot"],
        "tfda43": current["source"]["sha256"],
        "report_sha256": report_hash,
        "profile_sha256": digest,
        "cohort": current["permits"],
        "cohort_sha256": current["cohort_sha256"],
        "queries": len(permits),
        "stopped": len(stopped),
        "additional_label_sections": {
            p: {
                "items": sum(len(s.items) for s in panel.sections.values()),
                "sections": {k: s.status for k, s in panel.sections.items()},
                "differences": [d.kind for d in panel.differences],
            }
            for p, panel in book.other_precautions.items()
        },
        "label_precautions_only": {
            p: len(panel.items) for p, panel in book.precautions.items()
        },
        **summarize(expected, evidence),
        "separate_reporting_signals": {
            name: {
                "pmid": v["pmid"],
                "document_sha256": v["document_sha256"],
                "permits": sorted(p for p, names in expected.items() if name in names),
                "strata": len(v["strata"]),
            }
            for name, v in signals.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("database", "tfda43", "fixed", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    report = asyncio.run(replay(args))
    with args.output.open("x") as dest:
        dest.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
