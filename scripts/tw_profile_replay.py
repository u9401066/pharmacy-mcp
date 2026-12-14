"""Run public permit examples through the harness. Persist only IDs and provenance."""

import argparse
import asyncio
import json
from pathlib import Path

from tw_endpoint_replay import study_sources

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.config import settings
from pharmacy_mcp.domain.models.tw_formulation import (
    ALUMINUM_NAME,
    DECLARATIONS,
    EXTRACT_NAME,
    AluminumFormula,
    BatchWithStops,
    CoughFormula,
    DeclarationStop,
    DeclaredFormula,
    EmbeddedFormula,
    ExtractFormula,
    ExtractMulti,
    ExtractStop,
    HtmlFormula,
    HtmlVariants,
    LiquidFormula,
    LiquidStop,
    MultiFormula,
    MultiSource,
    ObservedStop,
    PackFormula,
    PageFormula,
    PortionBatch,
    PreparationStop,
    PrintedFormula,
    ProductNameFormula,
    ProductNameStop,
    ReconciledFormula,
    SaltFormula,
    ServingFormula,
    VariantFormula,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

CASES = [
    ("衛署藥製字第034096號", "mapped", None, None),
    ("內衛藥製字第005246號", "mapped", None, None),
    ("衛署藥製字第037317號", "mapped", None, None),
    ("衛部藥製字第058355號", "mapped", None, None),
    ("衛部藥製字第060162號", "mapped", None, None),
    ("內衛藥製字第001450號", "ambiguous", None, None),
    ("衛署藥製字第014774號", "mapped", None, None),
    ("衛署藥製字第015740號", "mapped", None, None),
    ("衛署藥製字第016432號", "mapped", None, None),
    ("衛署藥製字第016598號", "mapped", None, None),
    ("衛署藥製字第017248號", "mapped", None, None),
    ("衛署藥製字第018742號", "mapped", None, None),
    ("衛署藥製字第018840號", "mapped", None, None),
    ("衛署藥製字第029352號", "mapped", None, None),
    ("衛署藥製字第029424號", "mapped", None, None),
    ("衛署藥製字第031088號", "mapped", None, None),
    ("衛署藥製字第032825號", "mapped", None, None),
    ("衛署藥製字第036007號", "mapped", None, None),
    ("衛署藥製字第049456號", "mapped", None, None),
    ("衛署藥輸字第025555號", "mapped", None, None),
    ("衛部藥輸字第028358號", "mapped", None, None),
    ("衛署藥輸字第023935號", "mapped", None, None),
    ("衛署藥製字第013001號", "mapped", None, None),
    ("衛署藥製字第026289號", "mapped", None, None),
    ("內衛藥製字第006164號", "mapped", None, None),
    ("衛署藥製字第012332號", "mapped", None, None),
    ("衛署藥製字第045704號", "ambiguous", None, None),
    ("衛署藥製字第037741號", "ambiguous", None, None),
    ("衛署藥製字第044479號", "mapped", "衛署藥輸字第023181號", "digoxin"),
    ("衛署藥製字第030058號", "mapped", "衛署藥製字第057842號", "digoxin"),
    ("衛署藥製字第037004號", "mapped", "衛署藥製字第046634號", None),
    ("衛署藥製字第012551號", "mapped", None, None),
    ("衛署藥製字第020611號", "mapped", None, None),
    ("衛署藥製字第027940號", "mapped", None, None),
    ("衛署藥製字第042919號", "mapped", "衛署藥製字第047374號", None),
    ("衛署藥製字第044086號", "mapped", "衛署藥製字第043038號", None),
    ("衛署藥製字第036094號", "mapped", "衛署藥製字第048603號", None),
    ("衛署藥製字第017112號", "mapped", None, None),
    ("衛署藥製字第012545號", "mapped", None, None),
    ("衛署藥製字第013977號", "mapped", None, None),
    ("衛署藥製字第015564號", "mapped", None, None),
    ("衛署藥製字第016348號", "mapped", None, None),
    ("衛署藥製字第017979號", "mapped", None, None),
    ("衛署藥製字第029253號", "mapped", None, None),
    ("衛署藥製字第039851號", "mapped", None, None),
    ("衛署藥製字第003241號", "mapped", None, None),
    ("衛署藥製字第014437號", "mapped", None, None),
    ("衛署藥製字第014755號", "mapped", None, None),
    ("衛署藥製字第019167號", "mapped", None, None),
    ("衛署藥製字第021117號", "mapped", None, None),
    ("衛署藥製字第026164號", "mapped", None, None),
    ("衛署藥製字第029037號", "mapped", None, None),
    ("衛署藥製字第039320號", "mapped", None, None),
    ("衛署藥製字第040908號", "mapped", None, None),
    ("衛署藥製字第056706號", "mapped", None, None),
    ("衛署藥輸字第024390號", "mapped", None, None),
    ("衛部藥輸字第029000號", "mapped", None, None),
    ("衛署藥製字第015199號", "mapped", None, None),
    ("衛署藥製字第002573號", "mapped", None, None),
    ("衛署藥製字第017877號", "mapped", None, None),
    ("衛署藥製字第032986號", "mapped", None, None),
    ("衛部藥製字第062376號", "mapped", None, "rifampin"),
    ("衛署藥輸字第025041號", "mapped", None, None),
    ("衛署藥製字第049719號", "mapped", None, "esomeprazole"),
    ("衛署藥製字第049792號", "mapped", "衛署藥製字第057940號", "fostamatinib"),
    ("衛部藥製字第062378號", "mapped", "衛署藥製字第049719號", None),
    ("衛署藥輸字第025326號", "mapped", None, None),
    ("衛署藥輸字第025284號", "mapped", None, "clopidogrel"),
    ("衛部藥製字第062052號", "mapped", "衛部藥製字第062066號", "warfarin"),
    ("衛部藥輸字第029062號", "mapped", "衛部藥輸字第026643號", None),
    ("衛署藥製字第057860號", "mapped", None, "clopidogrel"),
    ("衛署藥輸字第025480號", "mapped", "衛署藥輸字第025792號", None),
    ("衛署藥輸字第024876號", "mapped", None, None),
    ("衛部藥輸字第028181號", "mapped", None, None),
    ("衛署藥輸字第009714號", "mapped", None, None),
    ("衛署藥製字第043330號", "unknown", None, None),
]


async def compare_transporter(harness):
    lhs, rhs = "衛署藥製字第049170號", "衛署藥製字第003241號"
    names = ("dl-methylephedrine", "pseudoephedrine")
    results = []
    for first, second in [(lhs, rhs), (rhs, lhs)]:
        response = await harness.query(
            first, sources=["tw-profile"], context={"compare_permit": second}
        )
        data = response.data["provider_results"]["tw-profile"]
        comparison = data["comparison"]
        (row,) = [r for r in comparison["components"] if "shared_pet" in r]
        pet = row["shared_pet"]
        expected = names if first == lhs else names[::-1]
        if (
            response.status != "partial"
            or data["ddi"]
            or comparison["therapeutic_equivalence"] != "not_assessed"
            or (row["left"], row["right"]) != expected
            or (pet["left"]["substance"], pet["right"]["substance"]) != expected
            or row["target"] != "unknown"
            or row["same_target_action"] is not None
            or pet["direct_p_value"] is not None
            or pet["reference"]["substance"] != "placebo"
            or pet["product_effect"] != "not_established"
        ):
            raise ValueError("Changed DAT comparison scope")
        results.append({"left": first, "right": second, "observation": pet})
    return results


async def compare_cough_endpoints(harness):
    dxm, gua = "衛署藥製字第003241號", "衛署藥製字第003809號"
    expected = {dxm: {"24995954"}, gua: {"14665498", "19121573"}}
    results = []
    for first, second in [(dxm, gua), (gua, dxm)]:
        response = await harness.query(
            first, sources=["tw-profile"], context={"compare_permit": second}
        )
        data = response.data["provider_results"]["tw-profile"]
        comparison = data["comparison"]
        (row,) = [r for r in comparison["components"] if "capsaicin_comparison" in r]
        item = row["capsaicin_comparison"]
        if (
            response.status != "partial"
            or data["ddi"]
            or comparison["therapeutic_equivalence"] != "not_assessed"
            or row["target"] != "unknown"
            or row["same_target_action"] is not None
            or {s["pmid"] for s in item["left"]} != expected[first]
            or {s["pmid"] for s in item["right"]} != expected[second]
            or item["head_to_head"]
            or item["relative_efficacy"] is not None
        ):
            raise ValueError("Changed capsaicin study scope")
        results.append({"left": first, "right": second, "observation": item})
    return results


async def replay():
    harness = PharmacyHarness()
    summary = {}
    book, _ = load_profiles()
    formulas = {
        p: d for batch in book.formula_batches() for p, d in batch.permits.items()
    }
    additional = [(p, "mapped", None, None) for p in formulas]
    additional.extend(
        (
            p,
            "ambiguous"
            if x.stop in ("partial_page", "unclear_strength", "single_flavor_only")
            else "incomplete"
            if x.stop
            else "mapped",
            None,
            "warfarin",
        )
        for p, x in book.mixtures.items()
    )
    additional.extend((p, "mapped", None, "warfarin") for p in book.botanicals)
    additional.extend(
        (p, "incomplete" if x.stop else "mapped", None, "warfarin")
        for p, x in book.compositions.items()
    )
    repeats = book.repeats.permits if book.repeats else {}
    additional.extend((p, "mapped", None, None) for p in repeats)
    shared = book.shared_liquids.permits if book.shared_liquids else {}
    additional.extend((p, "mapped", None, None) for p in shared)
    maleates = book.maleate.products if book.maleate else {}
    if {p for p, x in maleates.items() if not x.stop} != {
        "衛署藥製字第031056號",
        "衛署藥製字第042436號",
        "衛署藥製字第043792號",
    } or maleates["衛署藥製字第011879號"].stop != "extract_specification":
        raise ValueError("Changed maleate cohort")
    packages = {
        p: item for batch in book.package_batches() for p, item in batch.permits.items()
    }
    group = book.grouped_prescription
    if (
        not group
        or group.permit != "衛署藥製字第049170號"
        or group.permit not in packages
    ):
        raise ValueError("Missing grouped prescription")
    additional.extend(
        (
            p,
            e.previous_mapping
            if e.stop
            and p not in book.capsule_variants
            and p not in maleates
            and p != group.permit
            else "mapped",
            None,
            None,
        )
        for p, e in packages.items()
    )
    printed = {p for p, panel in book.spellings.items() if not panel.stop}
    if printed != {"衛署藥製字第052586號"}:
        raise ValueError("Changed spelling decisions")
    if {p: panel.stop for p, panel in book.imprints.items()} != {
        "衛署藥製字第037172號": None,
        "衛署藥製字第017425號": None,
        "內衛藥製字第009495號": "manufacturer_conflict",
        "衛署藥製字第031698號": "manufacturer_conflict",
    }:
        raise ValueError("Changed permit imprint decisions")
    printed.update({"衛署藥製字第037172號", "衛署藥製字第017425號"})
    printed.add("衛署藥製字第031056號")
    b6 = "內衛藥製字第003159號"
    printed.add(b6)
    rx = book.prescription
    if not rx or rx.permit != "衛署藥製字第017299號":
        raise ValueError("Missing registered prescription")
    printed.add(rx.permit)
    gram = "衛署藥製字第020125號"
    night_tablet = "衛署藥製字第049524號"
    printed.add(gram)
    stops = {
        p: v
        for b in book.combinations
        if isinstance(b, BatchWithStops)
        for p, v in b.stops.items()
        if not isinstance(formulas.get(p), (EmbeddedFormula, PackFormula))
        and p not in repeats
        and p not in shared
        and p not in packages
        and p not in book.mixtures
    }
    additional.extend(
        (
            p,
            "mapped"
            if p in printed
            else "incomplete"
            if isinstance(
                stops[p],
                (
                    ExtractStop,
                    ProductNameStop,
                    PreparationStop,
                    DeclarationStop,
                    LiquidStop,
                ),
            )
            else "ambiguous",
            None,
            None,
        )
        for p in stops
    )
    additional.extend(
        (f"衛署藥製字第{k}號", "incomplete", None, None) for k in ("011298", "031083")
    )
    additional.extend(
        (p, "ambiguous", None, None)
        for p in [
            "內衛藥製字第010387號",
        ]
    )
    prior = book.product_checks.permits if book.product_checks else {}
    reviews = book.reviews.permits if book.reviews else {}
    citrate_products = book.citrate.products if book.citrate else {}
    cleared = {p for p, c in citrate_products.items() if not c.stop}
    additional.extend(
        (p, "incomplete" if e.stop and p not in cleared else "mapped", None, None)
        for p, e in reviews.items()
    )
    checked = {
        p: e
        for p, e in prior.items()
        if p not in formulas
        and p not in reviews
        and p not in book.pack_checks
        and p not in book.preparations
        and p not in book.mixtures
    }
    additional.extend(
        (p, "incomplete" if panel.stop else "mapped", None, "warfarin")
        for p, panel in book.pack_checks.items()
    )
    additional.extend(
        (p, "incomplete" if x.stop else "mapped", None, "warfarin")
        for p, x in book.preparations.items()
    )
    additional.extend(
        (
            p,
            "ambiguous"
            if entry.get("stop") == "salt_conflict"
            else "incomplete"
            if "stop" in entry
            else "mapped",
            None,
            None,
        )
        for p, entry in checked.items()
    )
    additional.extend(
        [
            ("衛署藥製字第034273號", "incomplete", None, None),
            ("衛署藥製字第043803號", "incomplete", None, None),
        ]
    )
    portions = next(
        b.portions for b in book.combinations if isinstance(b, PortionBatch)
    )
    additional.extend((p, "incomplete", None, None) for p in portions if p not in stops)
    endpoint_permits = {name: set() for name in book.endpoint_evidence}
    isomer_permits = {"dl-methylephedrine": set(), "pseudoephedrine": set()}
    pet_permits = set()
    glucose_permits = set()
    metabolite_permits = set()
    for permit, expected, other, drug in [*CASES, *additional]:
        if permit == "衛署藥製字第010588號":
            other = "衛署藥製字第005050號"
            drug = "warfarin"
        context = {}
        if other:
            context["compare_permit"] = other
        if drug:
            context["interactor"] = drug
        query = {"query": permit, "sources": ["tw-profile"], "context": context}
        response = await harness.query(
            permit, sources=query["sources"], context=context
        )
        if response.status != "partial":
            raise ValueError(f"Missing profile snapshot or source for {permit}")
        data = response.data["provider_results"]["tw-profile"]
        product = data["products"][0]
        if product["mapping"] != expected:
            raise ValueError(f"Review mapping change for {permit}")
        if (
            permit in stops
            and permit not in printed
            and permit not in maleates
            and permit != night_tablet
        ):
            stop = stops[permit]
            if (
                product.get("page_stop") != stop.model_dump(mode="json")
                or product.get("formulation_stop") != stop.reason
                or product["mechanisms"]
                or product["interaction_queries"]
                or not any(s.version == stop.document_sha256 for s in response.sources)
                or not any(stop.next_step in w for w in response.warnings)
            ):
                raise ValueError(f"Missing stop evidence for {permit}")
        if permit in formulas:
            doc = formulas[permit]
            if (
                product.get("formulation") != doc.model_dump(mode="json")
                or len(product["mechanisms"]) + len(product.get("materials", {}))
                != len(doc.mg_by_code)
                or not any(
                    source.version == doc.document_sha256 for source in response.sources
                )
            ):
                raise ValueError(f"Missing formulation evidence for {permit}")
        if isinstance(formulas.get(permit), EmbeddedFormula) and not any(
            s.uri == doc.attachment_url and s.version == doc.attachment_sha256
            for s in response.sources
        ):
            raise ValueError("Missing attachment citation")
        if isinstance(formulas.get(permit), VariantFormula) or (
            isinstance(
                formulas.get(permit),
                (PrintedFormula, MultiFormula, ExtractFormula, LiquidFormula),
            )
            and doc.marks
        ):
            groups = product["variant_rows"]
            if (
                list(groups) != doc.marks
                or any(len(rows) != len(doc.mg_by_code) for rows in groups.values())
                or sorted(n for rows in groups.values() for n in rows)
                != sorted(c["row"] for c in product["components"])
            ):
                raise ValueError(f"Missing variant rows for {permit}")
        if (
            isinstance(
                formulas.get(permit),
                (
                    PageFormula,
                    LiquidFormula,
                    MultiFormula,
                    CoughFormula,
                    ProductNameFormula,
                    ServingFormula,
                    AluminumFormula,
                    ExtractFormula,
                    ReconciledFormula,
                    SaltFormula,
                    EmbeddedFormula,
                ),
            )
            and doc.method == "agent_page_transcription"
            and not any("逐欄轉錄" in w for w in response.warnings)
        ):
            raise ValueError(f"Missing unreviewed disclosure for {permit}")
        if any(
            "glucose_evidence" in item
            for name, item in product["mechanisms"].items()
            if name != "metformin"
        ):
            raise ValueError("Metformin evidence on unrelated ingredient")
        if metformin := product["mechanisms"].get("metformin"):
            glucose_permits.add(permit)
            evidence = metformin["glucose_evidence"]
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                metformin["target"] is not None
                or evidence != book.glucose.model_dump(mode="json")
                or not any(evidence["limitation"] in w for w in response.warnings)
                or any(
                    (
                        f"https://pubmed.ncbi.nlm.nih.gov/{s['pmid']}/",
                        s["abstract_sha256"],
                    )
                    not in refs
                    for s in evidence["studies"]
                )
            ):
                raise ValueError("Missing glucose kinetics evidence or limits")
        if analgesic := product["mechanisms"].get("acetaminophen"):
            metabolite_permits.add(permit)
            evidence = analgesic["metabolite_evidence"]
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                data["labels"].get(analgesic["label"])
                != book.mechanism_sources[analgesic["label"]].model_dump(mode="json")
                or analgesic["target"] is not None
                or evidence != book.am404.model_dump(mode="json")
                or not any(evidence["limitation"] in w for w in response.warnings)
                or any(
                    (
                        f"https://pubmed.ncbi.nlm.nih.gov/{s['pmid']}/",
                        s["abstract_sha256"],
                    )
                    not in refs
                    for s in evidence["studies"]
                )
            ):
                raise ValueError("Missing AM404 evidence or limits")
        for name, item in product["mechanisms"].items():
            if name in endpoint_permits:
                endpoint = item["endpoint_evidence"]
                refs = {(s.uri, s.version) for s in response.sources}
                if (
                    item["target"] is not None
                    or endpoint != book.endpoint_evidence[name].model_dump(mode="json")
                    or item["label"] not in data["labels"]
                    or not any(endpoint["limitation"] in w for w in response.warnings)
                    or (
                        name == "ethenzamide"
                        and item["contrast"]["status"] != "unresolved"
                    )
                    or any(
                        not study_sources(study) <= refs
                        for study in endpoint["studies"]
                    )
                ):
                    raise ValueError("Missing endpoint evidence or limits")
                endpoint_permits[name].add(permit)
            elif "endpoint_evidence" in item:
                raise ValueError("Unrelated endpoint evidence")
            if name not in isomer_permits:
                if "isomer_evidence" in item:
                    raise ValueError("Unrelated isomer evidence")
                continue
            evidence = item["isomer_evidence"]
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                item["target"] is not None
                or evidence != book.isomer_evidence.for_ingredient(name)
                or item["label"] not in data["labels"]
                or not any(evidence["limitation"] in w for w in response.warnings)
                or any(
                    (
                        f"https://pubmed.ncbi.nlm.nih.gov/{study['pmid']}/",
                        study["abstract_sha256"],
                    )
                    not in refs
                    for study in evidence["studies"]
                )
            ):
                raise ValueError("Missing isomer evidence or limits")
            isomer_permits[name].add(permit)
        if mechanism := product["mechanisms"].get("caffeine"):
            pet_permits.add(permit)
            evidence = mechanism["receptor_studies"]
            if (
                mechanism["target"] is not None
                or evidence != book.caffeine_pet.model_dump(mode="json")
                or not any(evidence["limitation"] in w for w in response.warnings)
                or any(
                    not any(
                        s.uri.endswith("/" + r["pmid"] + "/")
                        and s.version == r["abstract_sha256"]
                        for s in response.sources
                    )
                    for r in evidence["studies"]
                )
            ):
                raise ValueError("Missing caffeine receptor context")
        if mixture := book.mixtures.get(permit):
            expected_check = mixture.model_dump(mode="json")
            if "inputs" in expected_check:
                expected_check["conversion_stop"] = (
                    mixture.stop or "nonadditive_columns"
                )
                if not mixture.stop and (
                    len(product.get("materials", {})) != 8
                    or sum(
                        m.get("scope") == "extract_input"
                        for m in product["materials"].values()
                    )
                    != 7
                ):
                    raise ValueError("Unexpected extract inputs")
            refs = {(s.uri, s.version) for s in response.sources}
            terms = (
                set()
                if mixture.stop
                else {
                    "acetaminophen",
                    "caffeine",
                    "chlorpheniramine",
                    "noscapine",
                    "ethenzamide",
                }
            )
            if (
                "printed_order" in expected_check
                and "history_filename" in expected_check
            ):
                terms = {"acetaminophen", "caffeine", "chlorpheniramine", "noscapine"}
                materials = product["materials"]
                url = mixture.documents[0].url
                if (
                    len(materials) != 8
                    or any(
                        m["ddi_status"] != "not_assessed"
                        or m["target"]
                        or m["pure_ingredient_mg"]
                        or m["extract_ratio"]
                        for m in materials.values()
                    )
                    or any(
                        (url, expected_check[k]) not in refs
                        for k in ("prior_sha256", "recheck_sha256")
                    )
                    or any(
                        (d["url"], d["document_sha256"]) not in refs
                        for d in expected_check["attachments"]
                    )
                    or sorted(q["query"] for q in product["interaction_queries"])
                    != sorted(terms)
                ):
                    raise ValueError("Missing granule source or expanded DDI scope")
            if "printed_mg_per_ml" in expected_check:
                if mixture.stop:
                    if product.get("materials") or product["interaction_queries"]:
                        raise ValueError("Unverified declaration escaped stop")
                else:
                    terms = {
                        "niacinamide",
                        "caffeine",
                        "taurine",
                        "thiamine",
                        "riboflavin",
                        "pyridoxine",
                        "pantothenic acid",
                    }
                    if (
                        len(product["components"]) != 11
                        or len(product["materials"]) != 4
                        or any(
                            m["target"]
                            or m["pure_ingredient_mg"]
                            or m["ddi_status"] != "not_assessed"
                            for m in product["materials"].values()
                        )
                    ):
                        raise ValueError("Unexpected extract or salt inference")
                if not any(mixture.next_step in w for w in response.warnings):
                    raise ValueError("Missing declaration follow-up")
            if "material_records" in expected_check:
                terms = {"salicylamide", "acetaminophen", "caffeine"}
                salt = product["materials"]["promethazine methylenedisalicylate"]
                if (
                    product["prior_product_check"]["stop"] != prior[permit]["stop"]
                    or salt["declared_mg"] != "13.5"
                    or salt["free_base_mg"] is not None
                    or salt["product_unii"] is not None
                    or salt["ddi_status"] != "not_assessed"
                    or any(
                        (e["url"], e["sha256"]) not in refs
                        for e in expected_check["name_exports"].values()
                    )
                    or any(
                        (e["url"], e["document_sha256"]) not in refs
                        for e in expected_check["gsrs"].values()
                    )
                    or not any(mixture.next_step in w for w in response.warnings)
                ):
                    raise ValueError(
                        "Lost material record or inferred product exposure"
                    )
            if "hesperidin_study" in expected_check:
                if product["prior_product_check"]["stop"] != prior[permit]["stop"]:
                    raise ValueError("Lost earlier salt or letter stop")
                if not mixture.stop:
                    terms = {"acetaminophen", "caffeine"}
                    study = expected_check["hesperidin_study"]
                    salt = product["materials"]["diphenhydramine tannate"]
                    if (
                        any(
                            (ref["url"], ref["document_sha256"]) not in refs
                            for ref in expected_check["gsrs"].values()
                        )
                        or (
                            "https://pubmed.ncbi.nlm.nih.gov/21068346/",
                            study["abstract_sha256"],
                        )
                        not in refs
                        or salt["free_base_mg"] is not None
                        or salt["declared_mg"] != "8"
                        or any(
                            m["ddi_status"] != "not_assessed" or m["product_unii"]
                            for m in product["materials"].values()
                        )
                        or not any(
                            expected_check["next_step"] in w for w in response.warnings
                        )
                    ):
                        raise ValueError(
                            "Missing salt evidence or inferred clinical effect"
                        )
            if "box_flavors" in expected_check:
                if (
                    product["prior_printing_stop"]["reason"] != "repeated_rows"
                    or expected_check["row_assignment"] != "unknown"
                    or "variant_rows" in product
                    or len(product["components"])
                    != (6 if mixture.stop == "single_flavor_only" else 2)
                    * len(expected_check["registered_mg"])
                    or (mixture.stop and product["interaction_queries"])
                ):
                    raise ValueError(
                        "Inferred a flavor assignment or ignored a printing conflict"
                    )
                if not mixture.stop:
                    terms = {
                        "acetaminophen",
                        "caffeine",
                        "chlorpheniramine",
                        "dl-methylephedrine",
                        "pentoxyverine",
                    }
                    if permit == "衛署藥製字第048647號":
                        terms = {
                            "acetaminophen",
                            "caffeine",
                            "potassium guaiacolsulfonate",
                        }
                    if len(product["interaction_queries"]) != len(terms):
                        raise ValueError("Repeated a shared active query")
            if "flavors" in expected_check:
                if (
                    product.get("prior_printing_stop", {}).get("reason")
                    != expected_check["prior_stop"]
                ):
                    raise ValueError("Lost prior printing evidence")
                if expected_check["flavors"]:
                    terms = {"acetaminophen", "caffeine", "chlorpheniramine"}
                    rows = product["variant_rows"]
                    material = product["materials"]["cassia liquid extract"]
                    if (
                        len(rows) != 6
                        or any(len(group) != 4 for group in rows.values())
                        or len({r for group in rows.values() for r in group}) != 24
                        or material["mass_mg"] is not None
                        or material["ddi_status"] != "not_assessed"
                    ):
                        raise ValueError("Pooled flavors or inferred extract mass")
                elif not mixture.stop:
                    terms = {
                        "acetaminophen",
                        "caffeine",
                        "chlorpheniramine",
                        "ethenzamide",
                        "dextromethorphan",
                        "dl-methylephedrine",
                    }
            if "printings" in expected_check:
                if mixture.stop:
                    if (
                        product["interaction_queries"]
                        or product["mapping"] != "incomplete"
                        or any(
                            (mixture.documents[0].url, expected_check[k]) not in refs
                            for k in ("prior_sha256", "recheck_sha256")
                            if expected_check[k]
                        )
                    ):
                        raise ValueError("Unverified edition or inferred interaction")
                else:
                    terms = {"acetaminophen", "bromovalerylurea", "caffeine"}
                    salt = product["materials"][ALUMINUM_NAME]
                    gel = product["materials"]["dried aluminum hydroxide gel"]
                    if (
                        salt["aspirin_equivalent_mg"] is not None
                        or gel["pure_ingredient_mg"] is not None
                        or any(
                            (v["url"], v["document_sha256"]) not in refs
                            for v in salt["references"].values()
                        )
                        or any(m["ddi_status"] != "not_assessed" for m in (salt, gel))
                        or not any("不換算 aspirin" in w for w in response.warnings)
                    ):
                        raise ValueError("Unsupported salt or gel conversion")
            if "panels" in expected_check:
                if any(
                    (d["url"], d["document_sha256"]) not in refs
                    for d in expected_check["attachments"]
                ):
                    raise ValueError("Missing panel attachment")
                if not mixture.stop:
                    terms = {
                        "acetaminophen",
                        "caffeine",
                        "chlorpheniramine",
                        "dl-methylephedrine",
                        "quinine ethylcarbonate",
                        "riboflavin",
                        "thiamine",
                    }
                    mechanism = product["mechanisms"]["quinine ethylcarbonate"]
                    evidence = mechanism["experimental_evidence"]
                    (study,) = evidence["studies"]
                    if (
                        study["pmid"] != "3358888"
                        or (
                            "https://pubmed.ncbi.nlm.nih.gov/3358888/",
                            study["abstract_sha256"],
                        )
                        not in refs
                        or mechanism["target"] is not None
                        or mechanism["prodrug"] is not None
                        or evidence["limitation"] not in response.warnings
                    ):
                        raise ValueError("Changed form comparison scope")
            if "label_mcg" in expected_check:
                terms = {
                    "methyltestosterone",
                    "thiamine",
                    "riboflavin",
                    "pyridoxine",
                    "niacinamide",
                    "cyanocobalamin",
                    "dl-methionine",
                    "taurine",
                    "caffeine",
                }
                evidence = product["mechanisms"]["dl-methionine"][
                    "experimental_evidence"
                ]
                if (
                    any(
                        (
                            f"https://pubmed.ncbi.nlm.nih.gov/{s['pmid']}/",
                            s["abstract_sha256"],
                        )
                        not in refs
                        for s in evidence["studies"]
                    )
                    or data["labels"]["cyanocobalamin"]["limitation"]
                    not in response.warnings
                ):
                    raise ValueError("Changed capsule source")
            if (
                any(
                    (r["url"], r["document_sha256"]) not in refs
                    for r in expected_check.get("registry", [])
                )
                or product.get("mixture_check") != expected_check
                or product.get("formulation_stop") != mixture.stop
                or any(
                    (d.url, d.document_sha256) not in refs for d in mixture.documents
                )
                or not any(mixture.finding in w for w in response.warnings)
                or set(product["mechanisms"]) != terms
                or sorted(row["query"] for row in data["ddi"]) != sorted(terms)
                or product.get("materials", {}) != mixture.materials()
                or (
                    not mixture.stop
                    and {x["ingredient"] for x in product["components"]}
                    != terms | product["materials"].keys()
                )
            ):
                raise ValueError("Unexpected mixed formula scope")
        if plant := book.botanicals.get(permit):
            refs = {(s.uri, s.version) for s in response.sources}
            terms = {"acetaminophen", "caffeine", "dl-methylephedrine"}
            if plant.basis == "per_gram":
                terms.update(["chlorpheniramine", "noscapine"])
            check = product["botanical_check"]
            if (
                check["nonadditive_codes"] != plant.discrepancies()
                or check["conversion_stop"] != "nonadditive_columns"
                or any(
                    (d.url, d.document_sha256) not in refs
                    for d in [plant.earlier, *plant.documents, plant.attachment]
                    if d
                )
                or not any(plant.next_step in w for w in response.warnings)
                or set(product["mechanisms"]) != terms
                or sorted(row["query"] for row in data["ddi"]) != sorted(terms)
                or product["materials"] != plant.materials()
                or {x["ingredient"] for x in product["components"]}
                != terms | product["materials"].keys()
            ):
                raise ValueError(
                    "Missing powder evidence or unexpected interaction scope"
                )
        if roles := book.compositions.get(permit):
            refs = {(s.uri, s.version) for s in response.sources}
            active_terms = (
                set()
                if roles.stop
                else {
                    "acetaminophen",
                    "caffeine",
                    "chlorpheniramine",
                    "dextromethorphan",
                    "dl-methylephedrine",
                    "ethenzamide",
                }
            )
            if (
                product.get("composition_check") != roles.model_dump(mode="json")
                or product.get("formulation_stop") != roles.stop
                or any(
                    (d.url, d.document_sha256) not in refs
                    for d in [roles.earlier, *roles.documents]
                )
                or roles.synonyms
                and (roles.synonyms.url, roles.synonyms.document_sha256) not in refs
                or not any(roles.finding in w for w in response.warnings)
                or set(product["mechanisms"]) != active_terms
                or sorted(row["query"] for row in data["ddi"]) != sorted(active_terms)
                or {
                    c["raw"]["成分代碼"]
                    for c in product["components"]
                    if c["mapping_status"] == "shell_excipient"
                }
                != roles.shell_by_code.keys()
            ):
                raise ValueError("Missing composition or incorrect interaction scope")
        if prep := book.preparations.get(permit):
            refs = {(s.uri, s.version) for s in response.sources}
            expected_actives = (
                set()
                if prep.stop
                else {"acetaminophen", "ascorbic acid", "caffeine", "chlorpheniramine"}
            )
            if (
                product["prior_product_check"]["stop"] != "equivalent_mass"
                or product.get("preparation_check") != prep.model_dump(mode="json")
                or product.get("formulation_stop") != prep.stop
                or any(
                    (d.url, d.document_sha256) not in refs
                    for d in [prep.insert, *prep.packages, *prep.synonyms]
                )
                or not any(prep.limitation in w for w in response.warnings)
                or set(product["mechanisms"]) != expected_actives
                or sorted(row["query"] for row in data["ddi"])
                != sorted(expected_actives)
            ):
                raise ValueError("Missing preparation or unexpected active component")
        if panel := book.pack_checks.get(permit):
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                product["prior_product_check"]["stop"] != "mechanism"
                or product.get("pack_check") != panel.model_dump(mode="json")
                or (panel.url, panel.document_sha256) not in refs
                or (panel.synonyms.url, panel.synonyms.document_sha256) not in refs
                or not any(panel.limitation in w for w in response.warnings)
            ):
                raise ValueError("Missing registered or labeled package evidence")
            if panel.stop:
                if (
                    data["ddi"]
                    or product["mechanisms"]
                    or product.get("formulation_stop") != panel.stop
                ):
                    raise ValueError("Incomplete active list inferred")
            else:
                acid = product["mechanisms"]["glycyrrhizic acid"]
                study_data = acid["experimental_evidence"]
                pages = {row["query"]: row["result"] for row in data["ddi"]}
                if (
                    len(pages) != 4
                    or pages["glycyrrhizic acid"]["resolution"] != "unknown"
                    or acid["target"] is not None
                    or study_data["limitation"] not in response.warnings
                    or any(
                        (
                            f"https://pubmed.ncbi.nlm.nih.gov/{a['pmid']}/",
                            a["abstract_sha256"],
                        )
                        not in refs
                        for a in study_data["studies"]
                    )
                ):
                    raise ValueError("Experimental scope or citations changed")
        if permit in checked:
            item = checked[permit]
            check = product.get("product_check", {})
            if (
                check.get("review") != "unreviewed"
                or any(
                    not any(
                        s.version == item[key]["document_sha256"]
                        for s in response.sources
                    )
                    for key in ("latest", "indexed")
                    if key in item
                )
                or (
                    item.get("stop")
                    and (
                        product["mechanisms"]
                        or product["interaction_queries"]
                        or product.get("formulation_stop") != item["stop"]
                    )
                )
                or (
                    not item.get("stop")
                    and len(product["mechanisms"]) != len(item["per_tablet_mg"])
                )
            ):
                raise ValueError(f"Missing product check for {permit}")
        if permit in book.salt_conflicts:
            discrepancy = book.salt_conflicts[permit]
            if (
                product.get("salt_conflict") != discrepancy.model_dump(mode="json")
                or product.get("formulation_stop") != "salt_conflict"
                or product["mechanisms"]
                or product["interaction_queries"]
                or not any(
                    s.version == discrepancy.document_sha256 for s in response.sources
                )
            ):
                raise ValueError(f"Missing salt conflict for {permit}")
        entry = formulas.get(permit) or stops.get(permit)
        multi = {}
        if book.packages and permit in book.packages.alias_check.permits:
            lookup = book.packages.alias_check
            if (
                product.get("alias_check") != lookup.model_dump(mode="json")
                or any(
                    (d.url, d.document_sha256)
                    not in {(s.uri, s.version) for s in response.sources}
                    for d in (lookup.query, lookup.names)
                )
                or (permit not in cleared and product["interaction_queries"])
                or not any(lookup.finding in w for w in response.warnings)
            ):
                raise ValueError("Missing unresolved registry lookup")
            multi["alias_check"] = product["alias_check"]
        if permit in maleates:
            evidence = product["maleate_check"]
            panel = maleates[permit]
            refs = {(s.uri, s.version) for s in response.sources}
            prior_stop = product["prior_page_stop"]
            if (
                evidence
                != {
                    **book.maleate.model_dump(mode="json", exclude={"products"}),
                    **panel.model_dump(mode="json"),
                }
                or prior_stop["reason"] != "stereochemistry"
                or (prior_stop["url"], prior_stop["document_sha256"]) not in refs
                or product.get("formulation_stop") != panel.stop
                or product["us_references"]
                or any(
                    (r.url, r.document_sha256) not in refs
                    for r in book.maleate.references.values()
                )
                or any(
                    (d.url, h) not in refs
                    for d in panel.documents
                    for h in (d.document_sha256, d.repeat_sha256)
                )
                or not any(panel.finding in w for w in response.warnings)
                or (
                    panel.stop
                    and (product["interaction_queries"] or product["mechanisms"])
                )
                or (
                    not panel.stop
                    and (
                        len(product["interaction_queries"]) != len(panel.printed_mg)
                        or "chlorpheniramine" not in product["mechanisms"]
                        or "dexchlorpheniramine" in product["mechanisms"]
                        or {q["query"] for q in product["interaction_queries"]}
                        != set(product["mechanisms"])
                    )
                )
            ):
                raise ValueError("Changed salt identity or inference")
            if permit in packages:
                if product["prior_package_review"] != packages[permit].model_dump(
                    mode="json", exclude_unset=True
                ) or any(
                    (d.url, d.document_sha256) not in refs
                    for d in packages[permit].documents
                ):
                    raise ValueError("Missing prior package evidence")
                multi["prior_package_review"] = product["prior_package_review"]
            multi.update(maleate_check=evidence, prior_page_stop=prior_stop)
            if panel.stop:
                multi["formulation_stop"] = panel.stop
        elif permit == group.permit:
            refs = {(s.uri, s.version) for s in response.sources}
            prior = packages[permit]
            if (
                product["grouped_prescription"] != group.model_dump(mode="json")
                or product["prior_package_review"]
                != prior.model_dump(mode="json", exclude_unset=True)
                or product["prior_package_stop"]["reason"] != "missing_basis"
                or product.get("formulation_stop")
                or product["us_references"]
                or len(product["components"]) != 8
                or sum(not c["raw"]["處方標示"] for c in product["components"]) != 7
                or len(product["interaction_queries"]) != len(product["mechanisms"])
                or len(product["mechanisms"]) != 8
                or {q["query"] for q in product["interaction_queries"]}
                != set(product["mechanisms"])
                or not any(group.next_step in w for w in response.warnings)
                or any((d.url, d.document_sha256) not in refs for d in prior.documents)
                or any(
                    (d.url, h) not in refs
                    for d in [*group.documents, *group.history]
                    for h in (d.document_sha256, d.repeat_sha256)
                )
            ):
                raise ValueError("Changed capsule grouping or raw fields")
            for field in (
                "prior_package_stop",
                "prior_package_review",
                "grouped_prescription",
            ):
                multi[field] = product[field]
        elif permit in book.capsule_variants:
            shell = book.capsule_variants[permit]
            package = packages[permit]
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                product["prior_package_review"]
                != package.model_dump(mode="json", exclude_unset=True)
                or product["prior_package_stop"]["reason"] != "missing_basis"
                or product["capsule_variants"] != shell.model_dump(mode="json")
                or sorted(map(len, product["variant_rows"].values())) != [6, 6]
                or set(sum(product["variant_rows"].values(), []))
                != {c["row"] for c in product["components"]}
                or len(product["interaction_queries"]) != 6
                or {q["query"] for q in product["interaction_queries"]}
                != set(product["mechanisms"])
                or product["us_references"]
                or "formulation_stop" in product
                or any(
                    (d.url, h) not in refs
                    for d in shell.documents
                    for h in (d.document_sha256, d.repeat_sha256)
                )
                or any(
                    (d.url, d.document_sha256) not in refs for d in package.documents
                )
                or not any(shell.finding in w for w in response.warnings)
            ):
                raise ValueError("Missing capsule review")
            for field in (
                "prior_package_stop",
                "prior_package_review",
                "capsule_variants",
                "variant_rows",
            ):
                multi[field] = product[field]
        elif permit in packages:
            package = packages[permit]
            materials = package.material() if package.code and not package.stop else {}
            refs = {(s.uri, s.version) for s in response.sources}
            docs = [*package.documents]
            docs.extend((package.name_context or {}).values())
            if package.equivalent_names:
                docs.append(package.equivalent_names)
            if (
                product.get("package_review")
                != package.model_dump(mode="json", exclude_unset=True)
                or product.get("formulation_stop") != package.stop
                or any((d.url, d.document_sha256) not in refs for d in docs)
                or not any(package.finding in w for w in response.warnings)
                or package.stop
                and (product["mechanisms"] or product["interaction_queries"])
                or not package.stop
                and (
                    product.get("materials", {}) != materials
                    or product.get("prior_package_stop", {}).get("reason")
                    != package.prior_stop
                    or len(product["mechanisms"]) + len(materials)
                    != len(package.mg_by_code)
                    or set(product["mechanisms"]) & materials.keys()
                    or sorted(q["query"] for q in product["interaction_queries"])
                    != sorted(product["mechanisms"])
                    or product["us_references"]
                )
            ):
                raise ValueError("Changed package review")
            if package.basis == "six_tablets_per_day":
                if (
                    len(product["components"]) != 8
                    or len(product["interaction_queries"]) != 7
                    or product["materials"]["bezoar bovis"]["declared_mg"] != "3"
                    or product["materials"]["bezoar bovis"]["ddi_status"]
                    != "not_assessed"
                ):
                    raise ValueError("Changed six-tablet basis or material")
                multi["materials"] = product["materials"]
            if package.microcaps:
                roles = product["preparation_rows"]
                rows_by_id = {c["row"]: c["raw"] for c in product["components"]}
                if (
                    set(roles) != {"microcaps", "separate_active"}
                    or set(roles.values()) != rows_by_id.keys()
                    or rows_by_id[roles["microcaps"]]["含量描述"] != "(93%)"
                    or rows_by_id[roles["separate_active"]]["含量描述"] != ""
                ):
                    raise ValueError("Changed microcapsule roles")
                multi["preparation_rows"] = roles
            if package.shared:
                groups = product["variant_rows"]
                if (
                    list(groups) != package.shared.marks
                    or any(
                        len(rows) != len(package.mg_by_code) for rows in groups.values()
                    )
                    or sorted(n for rows in groups.values() for n in rows)
                    != sorted(c["row"] for c in product["components"])
                ):
                    raise ValueError("Incomplete package group")
                multi["variant_rows"] = groups
            multi["package_review"] = product["package_review"]
        if comparison := book.comparisons.get(permit) or book.payment_checks.get(
            permit
        ):
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                product.get("panel_comparison") != comparison.model_dump(mode="json")
                or product["mapping"]
                != (
                    "incomplete"
                    if comparison.prior_stop == "role_conflict"
                    else "ambiguous"
                )
                or product["mechanisms"]
                or product["interaction_queries"]
                or product["formulation_stop"] != comparison.prior_stop
                or not any(comparison.next_step in w for w in response.warnings)
                or any(
                    (d.url, h) not in refs
                    for d in comparison.documents
                    for h in (d.document_sha256, d.repeat_sha256)
                )
                or (
                    comparison.payment
                    and (comparison.payment.url, comparison.payment.document_sha256)
                    not in refs
                )
            ):
                raise ValueError("Missing comparison or unsafe mapping")
            multi["panel_comparison"] = product["panel_comparison"]
        if permit in (gram, night_tablet):
            unit_check = book.basis_checks[permit]
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                product["basis_check"] != unit_check.model_dump(mode="json")
                or not any(unit_check.next_step in w for w in response.warnings)
                or any(
                    (d.url, h) not in refs
                    for d in unit_check.documents
                    for h in (d.document_sha256, d.repeat_sha256)
                )
            ):
                raise ValueError("Missing formula basis source")
            multi["basis_check"] = product["basis_check"]
            if permit == night_tablet:
                if (
                    product.get("prior_page_stop")
                    != stops[permit].model_dump(mode="json")
                    or product.get("formulation_stop") != "day_night"
                ):
                    raise ValueError("Changed tablet stop")
                multi.update(
                    prior_page_stop=product["prior_page_stop"],
                    formulation_stop=product["formulation_stop"],
                    timed_label=product["timed_label"],
                )
            if permit == gram:
                if (
                    product["prior_page_stop"] != stops[permit].model_dump(mode="json")
                    or product["us_references"]
                    or len(product["interaction_queries"]) != 9
                    or {q["query"] for q in product["interaction_queries"]}
                    != set(product["mechanisms"])
                ):
                    raise ValueError("Changed per-gram evidence")
                multi["prior_page_stop"] = product["prior_page_stop"]
        if permit == b6:
            panel_b6 = book.registered_salt
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                product["registered_salt"] != panel_b6.model_dump(mode="json")
                or product["prior_page_stop"] != stops[permit].model_dump(mode="json")
                or (stops[permit].url, stops[permit].document_sha256) not in refs
                or not any(panel_b6.next_step in w for w in response.warnings)
                or any(
                    (d.url, h) not in refs
                    for d in panel_b6.documents
                    for h in (d.document_sha256, d.repeat_sha256)
                )
                or any(
                    (r.url, r.document_sha256) not in refs
                    for r in panel_b6.references.values()
                )
                or product["us_references"]
                or len(product["interaction_queries"]) != 6
                or {q["query"] for q in product["interaction_queries"]}
                != set(product["mechanisms"])
                or "pyridoxine" not in product["mechanisms"]
            ):
                raise ValueError("Changed registered salt or missing sources")
            multi.update(
                registered_salt=product["registered_salt"],
                prior_page_stop=product["prior_page_stop"],
            )
        if permit == rx.permit:
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                product.get("prescription_check") != rx.model_dump(mode="json")
                or product.get("prior_page_stop")
                != stops[permit].model_dump(mode="json")
                or (stops[permit].url, stops[permit].document_sha256) not in refs
                or not any(rx.next_step in w for w in response.warnings)
                or any(
                    (d.url, h) not in refs
                    for d in [*rx.documents, *rx.history]
                    for h in (d.document_sha256, d.repeat_sha256)
                )
                or (rx.payment.url, rx.payment.document_sha256) not in refs
                or product["us_references"]
                or len(product["interaction_queries"]) != 5
                or {q["query"] for q in product["interaction_queries"]}
                != set(product["mechanisms"])
                or "dl-methylephedrine" not in product["mechanisms"]
            ):
                raise ValueError("Incomplete registered formula")
            multi.update(
                prescription_check=product["prescription_check"],
                prior_page_stop=product["prior_page_stop"],
            )
        if table := book.prescription_tables.get(permit):
            view = product.get("prescription_table", {})
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                not view
                or product["interaction_queries"]
                or product["mechanisms"]
                or view["block_sha256"] != table.block_sha256
                or (view["url"], table.detail.sha256) not in refs
                or not any(view["limitation"] in w for w in response.warnings)
                or len(view["registry_candidates_by_display_row"])
                != len(table.row_keys)
                or sorted(
                    r for ids in view["registry_rows_by_mark"].values() for r in ids
                )
                != sorted(c["row"] for c in product["components"])
            ):
                raise ValueError("Lost registry or table rows")
            multi["prescription_table_sha256"] = rows_digest([view])
        if flavors := book.flavor_evidence.get(permit):
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                product.get("formulation_stop") != flavors.prior_stop
                or product["interaction_queries"]
                or product["mechanisms"]
                or not product.get("flavor_evidence", {}).get("registry_rows_by_mark")
                or product["flavor_evidence"]["documents"]
                != flavors.model_dump(mode="json")["documents"]
                or not any(flavors.next_step in w for w in response.warnings)
                or any(
                    (doc.url, o.sha256) not in refs
                    for doc in flavors.documents
                    for o in doc.observations
                )
            ):
                raise ValueError("Missing flavor evidence or unsafe inference")
            multi["flavor_evidence"] = product["flavor_evidence"]
        if permit in book.spellings or permit in book.imprints:
            key = "permit_imprint" if permit in book.imprints else "spelling_check"
            spelling = (
                book.imprints[permit]
                if permit in book.imprints
                else book.spellings[permit]
            )
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                product.get(key) != spelling.model_dump(mode="json")
                or product.get("formulation_stop")
                != (spelling.prior_stop if spelling.stop else None)
                or not any(spelling.next_step in w for w in response.warnings)
                or any(
                    (doc.url, h) not in refs
                    for doc in [*spelling.documents, *getattr(spelling, "history", [])]
                    for h in (doc.document_sha256, doc.repeat_sha256)
                )
                or (
                    spelling.stop
                    and (product["interaction_queries"] or product["mechanisms"])
                )
            ):
                raise ValueError("Missing printed evidence")
            multi[key] = product[key]
            if permit in printed:
                stop = stops[permit]
                if (
                    product.get("prior_page_stop") != stop.model_dump(mode="json")
                    or (stop.url, stop.document_sha256) not in refs
                    or "page_stop" in product
                    or product["us_references"]
                    or len(product["interaction_queries"])
                    != {"衛署藥製字第017425號": 6, "衛署藥製字第037172號": 5}.get(
                        permit, 8
                    )
                    or {q["query"] for q in product["interaction_queries"]}
                    != set(product["mechanisms"])
                    or {c["raw"]["成分代碼"] for c in product["components"]}
                    != set(spelling.printed_mg)
                    or any("暫停映射" in w for w in response.warnings)
                ):
                    raise ValueError("Changed printed identity or scope")
                multi["prior_page_stop"] = product["prior_page_stop"]
        if permit in citrate_products:
            check_c = citrate_products[permit]
            evidence = product["citrate_check"]
            refs = {(s.uri, s.version) for s in response.sources}
            queries = sorted(q["query"] for q in product["interaction_queries"])
            if (
                evidence["global_alias_confirmed"]
                or product.get("formulation_stop") != check_c.stop
                or any(
                    (doc.url, h) not in refs
                    for doc in check_c.documents
                    for h in (doc.document_sha256, doc.repeat_sha256)
                )
                or any(
                    (e["url"], e["sha256"]) not in refs
                    for e in evidence["name_exports"].values()
                )
                or any(
                    (e["url"], e["document_sha256"]) not in refs
                    for e in evidence["identity"]["registry"]
                )
                or not any(check_c.next_step in w for w in response.warnings)
                or "tipepidine citrate" in product["mechanisms"]
                or (
                    permit in cleared
                    and (
                        queries
                        != [
                            "acetaminophen",
                            "caffeine",
                            "chlorpheniramine",
                            "dl-methylephedrine",
                            "ethenzamide",
                            "riboflavin",
                        ]
                        or product["materials"]["tipepidine citrate"]["declared_mg"]
                        != "6.67"
                    )
                )
                or (check_c.stop and (queries or product.get("materials")))
            ):
                raise ValueError("Changed citrate scope")
            multi["citrate_check"] = evidence
        if permit in reviews:
            review = reviews[permit]
            review_key = (
                "prior_product_review" if permit in cleared else "product_review"
            )
            stop_review = None if permit in cleared else review.stop
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                product.get(review_key)
                != review.model_dump(mode="json", exclude_unset=True)
                or product.get("formulation_stop") != stop_review
                or any(
                    (doc.url, doc.document_sha256) not in refs
                    for doc in review.documents
                )
                or not any(review.finding in w for w in response.warnings)
                or bool(stop_review)
                and (product["mechanisms"] or product["interaction_queries"])
                or not stop_review
                and (
                    len(product["interaction_queries"]) != 6
                    or "dl-methylephedrine" not in product["mechanisms"]
                )
                or review.shells
                and product["prior_product_check"]["stop"] != "role"
                or review.dl_hcl
                != any(
                    c["ingredient"] == "dl-methylephedrine"
                    for c in product["components"]
                )
            ):
                raise ValueError("Changed product-specific evidence")
            multi[review_key] = product[review_key]
        if permit in shared:
            common = shared[permit]
            refs = {(s.uri, s.version) for s in response.sources}
            molecular = {row["ingredient"] for row in product["components"]} - {
                EXTRACT_NAME
            }
            if (
                product.get("shared_liquid") != common.model_dump(mode="json")
                or product["prior_repeat_stop"]["reason"] != "repeated_rows"
                or len(product["components"]) != common.row_count
                or product.get("materials") != common.materials()
                or "variant_rows" in product
                or product["us_references"]
                or len(molecular) != 5
                or set(product["mechanisms"]) != molecular
                or sorted(q["query"] for q in product["interaction_queries"])
                != sorted(molecular)
                or not {
                    (common.url, common.prior_sha256),
                    (common.url, common.document_sha256),
                    *((panel.url, panel.document_sha256) for panel in common.boxes),
                }
                <= refs
                or not any("不加總" in w for w in response.warnings)
            ):
                raise ValueError("Changed shared liquid evidence")
            multi["shared_liquid"] = {
                "boxes": [panel.document_sha256 for panel in common.boxes],
                "prior_sha256": common.prior_sha256,
                "current_sha256": common.document_sha256,
                "mg_per_ml": common.mg_by_code,
                "row_assignment": common.row_assignment,
            }
        if permit in repeats:
            repeat = repeats[permit]
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                product.get("shared_tablet") != repeat.model_dump(mode="json")
                or product["prior_repeat_stop"]["reason"] != "repeated_rows"
                or len(product["components"]) != repeat.row_count
                or list(product["mechanisms"]) != ["acetaminophen"]
                or product["us_references"]
                or len(product["interaction_queries"]) != 1
                or not {
                    (repeat.url, repeat.prior_sha256),
                    (repeat.url, repeat.document_sha256),
                    (repeat.package_url, repeat.package_sha256),
                }
                <= refs
                or not any("不加總" in w for w in response.warnings)
            ):
                raise ValueError("Changed repeated tablet evidence")
            multi["shared_tablet"] = {
                "box_sha256": repeat.package_sha256,
                "prior_sha256": repeat.prior_sha256,
                "current_sha256": repeat.document_sha256,
                "row_assignment": repeat.row_assignment,
            }
        if isinstance(entry, (LiquidFormula, LiquidStop)):
            refs = {(s.uri, s.version) for s in response.sources}
            if not all(
                (ref.url, ref.document_sha256) in refs
                for ref in [*entry.boxes, *entry.references.values()]
            ):
                raise ValueError("Missing liquid references")
            if isinstance(entry, LiquidFormula):
                materials = product["materials"]
                if (
                    materials != entry.materials()
                    or (entry.nomenclature.url, entry.nomenclature.document_sha256)
                    not in refs
                    or set(materials) & product["mechanisms"].keys()
                    or any(
                        q["query"] in {*materials, "methoxyphenamine", "glycyrrhizin"}
                        for q in product["interaction_queries"]
                    )
                ):
                    raise ValueError("Unsupported material inference")
                multi["materials"] = materials
            else:
                multi["differences"] = product["page_stop"]["differences"]
            multi["box_versions"] = [v.document_sha256 for v in entry.boxes]
        if isinstance(entry, PackFormula):
            if not {
                (entry.box.url, entry.box.document_sha256),
                (entry.url, entry.latest_sha256),
            } <= {(s.uri, s.version) for s in response.sources}:
                raise ValueError("Missing pack or repeat observation")
            multi["pack_g"] = entry.pack_g
            multi["box_sha256"] = entry.box.document_sha256
        if permit in portions:
            evidence = portions[permit]
            if (
                product.get("timed_label", {}).get("selectable")
                != (bool(evidence.marks) or permit == night_tablet)
                or product["mechanisms"]
                or product["interaction_queries"]
                or not {
                    (d.url, obs.document_sha256)
                    for d in evidence.documents
                    for obs in (d.first, d.latest)
                }
                <= {(s.uri, s.version) for s in response.sources}
            ):
                raise ValueError("Changed whole-permit stop or citation")
            if columns := book.column_checks.get(permit):
                detail = product.get("column_evidence")
                refs = {(s.uri, s.version) for s in response.sources}
                if (
                    not detail
                    or detail != columns.describe(evidence)
                    or product["formulation_stop"] != "unresolved_day_night"
                    or not any(columns.next_step in w for w in response.warnings)
                    or any(
                        (d.url, digest) not in refs
                        for d in columns.documents
                        for digest in (d.document_sha256, d.repeat_sha256)
                    )
                    or (
                        columns.identity
                        and any(
                            (ref.url, ref.document_sha256) not in refs
                            for ref in columns.identity.registry
                        )
                    )
                    or (
                        columns.experimental
                        and any(
                            (
                                f"https://pubmed.ncbi.nlm.nih.gov/{study.pmid}/",
                                study.abstract_sha256,
                            )
                            not in refs
                            for study in columns.experimental.studies
                        )
                    )
                ):
                    raise ValueError("Missing column evidence or stop")
                multi["column_evidence"] = detail
            if permit not in stops:
                multi["timed_label"] = product["timed_label"]
        if isinstance(entry, (DeclaredFormula, PreparationStop, DeclarationStop)):
            refs = {(s.uri, s.version) for s in response.sources}
            if not all(
                (v.url, v.document_sha256) in refs for v in entry.references.values()
            ):
                raise ValueError("Missing preparation references")
            if (
                isinstance(entry, DeclarationStop)
                and entry.box
                and (entry.box.url, entry.box.document_sha256) not in refs
            ):
                raise ValueError("Missing packaging evidence")
            if isinstance(entry, DeclaredFormula):
                name = DECLARATIONS[entry.code][1]
                material = product["materials"][name]
                excluded = {name}
                if entry.code == "8816000152":
                    excluded.add("ascorbic acid")
                if entry.code == "8810102510":
                    excluded.update({"fursultiamine", "thiamine"})
                if (
                    material["pure_ingredient_mg"] is not None
                    or excluded.intersection(product["mechanisms"])
                    or any(
                        q["query"] in excluded for q in product["interaction_queries"]
                    )
                ):
                    raise ValueError("Unsupported preparation inference")
                multi["materials"] = product["materials"]
            else:
                multi["reported_difference"] = entry.model_dump(
                    mode="json", exclude={"references", "url", "next_step"}
                )
        if isinstance(entry, AluminumFormula):
            material = product["materials"][ALUMINUM_NAME]
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                material["aspirin_equivalent_mg"] is not None
                or material["product_unii"] is not None
                or any(
                    q["query"] in {ALUMINUM_NAME, "aspirin"}
                    for q in product["interaction_queries"]
                )
                or not all(
                    (v["url"], v["document_sha256"]) in refs
                    for v in material["references"].values()
                )
                or not any("不換算 aspirin" in w for w in response.warnings)
            ):
                raise ValueError("Missing identity evidence or unsupported inference")
            if permit in prior:
                if product["prior_product_check"]["stop"] != prior[permit]["stop"]:
                    raise ValueError("Missing historical stop")
                multi["prior_stop"] = prior[permit]["stop"]
            multi["materials"] = product["materials"]
        if isinstance(
            entry,
            (
                ServingFormula,
                ObservedStop,
                AluminumFormula,
                DeclaredFormula,
                PreparationStop,
                DeclarationStop,
                LiquidFormula,
                LiquidStop,
            ),
        ):
            if not any(
                s.uri == entry.url and s.version == entry.latest_sha256
                for s in response.sources
            ):
                raise ValueError(f"Missing repeat observation for {permit}")
            multi["latest_sha256"] = entry.latest_sha256
        if isinstance(entry, ProductNameFormula):
            refs = {(s.uri, s.version) for s in response.sources}
            if (
                not all((s.url, s.document_sha256) in refs for s in entry.name_sources)
                or (entry.url, entry.latest_sha256) not in refs
                or not any("名稱對照只適用本證" in w for w in response.warnings)
            ):
                raise ValueError("Missing product-specific citations")
            multi["name_cids"] = [s.cid for s in entry.name_sources]
        if isinstance(entry, MultiSource):
            references = {(s.uri, s.version) for s in response.sources}
            if not all(
                (d.url, d.document_sha256) in references for d in entry.documents
            ) or not any("順序不代表版本" in w for w in response.warnings):
                raise ValueError(f"Missing document set for {permit}")
            multi["documents"] = [d.document_sha256 for d in entry.documents]
        if isinstance(entry, (ExtractFormula, ExtractMulti)):
            material = product["materials"][EXTRACT_NAME]
            context = material["context_only"]
            if (
                material["glycyrrhizin_mg"] is not None
                or EXTRACT_NAME in product["mechanisms"]
                or any(
                    q["query"] == EXTRACT_NAME for q in product["interaction_queries"]
                )
                or not any("不含該萃取物" in w for w in response.warnings)
                or not any(
                    s.version == context["document_sha256"] and s.uri == context["url"]
                    for s in response.sources
                )
                or isinstance(entry, ExtractFormula)
                and not any(s.version == entry.latest_sha256 for s in response.sources)
            ):
                raise ValueError("Unbounded material inference")
            multi["materials"] = product["materials"]
        summary[permit] = {
            **(
                {
                    "mixture_check": product["mixture_check"],
                    **(
                        {"prior_product_check": product["prior_product_check"]}
                        if "gsrs" in product["mixture_check"]
                        else {}
                    ),
                    **{k: product[k] for k in ("prior_printing_stop",) if k in product},
                    "materials": product.get("materials", {}),
                    "formulation_stop": product.get("formulation_stop"),
                }
                if permit in book.mixtures
                else {}
            ),
            **(
                {
                    "botanical_check": product["botanical_check"],
                    "materials": product["materials"],
                }
                if permit in book.botanicals
                else {}
            ),
            **(
                {
                    "composition_check": product["composition_check"],
                    "formulation_stop": product.get("formulation_stop"),
                }
                if permit in book.compositions
                else {}
            ),
            **(
                {
                    "preparation_check": product["preparation_check"],
                    "prior_stop": product["prior_product_check"]["stop"],
                }
                if permit in book.preparations
                else {}
            ),
            **(
                {
                    "pack_check": product["pack_check"],
                    "prior_stop": product["prior_product_check"]["stop"],
                    "experimental_references": {
                        ref["pmid"]: ref["abstract_sha256"]
                        for mechanism in product["mechanisms"].values()
                        for ref in mechanism.get("experimental_evidence", {}).get(
                            "studies", []
                        )
                    },
                }
                if permit in book.pack_checks
                else {}
            ),
            **multi,
            **(
                {"salt_conflict": product["salt_conflict"]}
                if "salt_conflict" in product
                else {}
            ),
            **(
                {"product_check": product["product_check"]} if permit in checked else {}
            ),
            **(
                {
                    "formulation_stop": stops[permit].reason,
                    "page_sha256": stops[permit].document_sha256,
                    **(
                        {"difference": product["page_stop"]["difference"]}
                        if product["page_stop"].get("difference")
                        else {}
                    ),
                    **(
                        {"separate": product["page_stop"]["separate"]}
                        if product["page_stop"].get("separate")
                        else {}
                    ),
                }
                if permit in stops
                and permit not in printed
                and permit not in maleates
                and permit != night_tablet
                else {}
            ),
            **(
                {"formula_method": doc.method, "review": doc.review}
                if isinstance(
                    formulas.get(permit),
                    (
                        MultiFormula,
                        CoughFormula,
                        ProductNameFormula,
                        ServingFormula,
                        AluminumFormula,
                        DeclaredFormula,
                        PackFormula,
                        ExtractFormula,
                        PageFormula,
                        LiquidFormula,
                        EmbeddedFormula,
                        ReconciledFormula,
                        SaltFormula,
                        HtmlFormula,
                        HtmlVariants,
                    ),
                )
                else {}
            ),
            **(
                {
                    "formula_basis": formulas[permit].basis,
                    "component_count": len(formulas[permit].mg_by_code),
                }
                if any(permit in b.permits for b in book.combinations)
                else {}
            ),
            **(
                {"variant_rows": product["variant_rows"]}
                if "variant_rows" in product
                else {}
            ),
            **(
                {"attachment_sha256": doc.attachment_sha256}
                if isinstance(formulas.get(permit), EmbeddedFormula)
                else {}
            ),
            **(
                {"formula_sha256": formulas[permit].document_sha256}
                if permit in formulas
                else {}
            ),
            "request": query,
            "mapping": expected,
            "ingredients": sorted(product["mechanisms"]),
            "mechanism_contrasts": [
                m["contrast"]["pmid"]
                for m in product["mechanisms"].values()
                if m.get("contrast")
            ],
            "form_evidence": [
                c["form_evidence"]["id"]
                for c in product["components"]
                if c.get("form_evidence")
            ],
            "source_rows": [r["row"] for r in product["components"]],
            "label_ids": [v["id"] for v in data["labels"].values()],
            "document_hashes": sorted(
                {
                    f["document_sha256"]
                    for f in product["taiwan_candidates"]
                    if f["origin"] == "label"
                }
            ),
            "notice_rows": [
                [e["source"], e["row"]]
                for e in product["lifecycle"]
                if e["source"] not in (36, 37)
            ],
            "pmids": sorted({p for d in data["ddi"] for p in d["result"]["research"]}),
            "comparison": data["comparison"],
            "us_context_available": bool(product["us_references"]),
        }
        identity = {
            key: data[key] for key in ["snapshot", "profile_sha256", "ddi_snapshot"]
        }
        if len(summary) == 1:
            version = identity
        elif identity != version:
            raise ValueError("Changed snapshot during replay")
    comparisons = {}
    for p, evidence in portions.items():
        context = {
            "portion": "day",
            "compare_permit": p,
            "compare_portion": "night",
            "interactor": "warfarin",
        }
        response = await harness.query(p, sources=["tw-profile"], context=context)
        data = response.data["provider_results"]["tw-profile"]
        if response.status != "partial" or any(
            data[k] != v for k, v in version.items()
        ):
            raise ValueError("Changed snapshot for portion comparison")
        day, night = data["products"]
        if p == night_tablet and any(
            x.get("basis_check") != book.basis_checks[p].model_dump(mode="json")
            for x in (day, night)
        ):
            raise ValueError("Lost per-tablet evidence")
        if evidence.marks or p == night_tablet:
            if data["comparison"]["status"] != "research_only" or len(
                data["ddi"]
            ) != len(evidence.day_mg) + len(evidence.night_mg):
                raise ValueError("Missing column comparison")
            for part, product, amounts in [
                ("day", day, evidence.day_mg),
                ("night", night, evidence.night_mg),
            ]:
                queries = {d["query"] for d in data["ddi"] if d["portion"] == part}
                if (
                    product["portion"] != part
                    or product["permit_mapping"] != "ambiguous"
                    or product["us_references"]
                    or queries != product["mechanisms"].keys()
                    or len(queries) != len(amounts)
                    or {c["raw"]["成分代碼"] for c in product["components"]}
                    != amounts.keys()
                ):
                    raise ValueError("Incorrect column or leaked interaction")
        elif (
            data["ddi"]
            or day["mechanisms"]
            or night["mechanisms"]
            or data["comparison"]["status"] != "insufficient_mapping"
        ):
            raise ValueError("Unverified column inference")
        if (check := book.column_checks.get(p)) and any(
            x.get("column_evidence") != check.describe(evidence)
            or x["interaction_queries"]
            or x.get("portion")
            for x in (day, night)
        ):
            raise ValueError("Merged unverified columns")
        comparisons[p] = {
            "context": context,
            "status": data["comparison"]["status"],
            "day": sorted(day["mechanisms"]),
            "night": sorted(night["mechanisms"]),
            "documents": [d.latest.document_sha256 for d in evidence.documents],
        }
    groups = {}
    for permit in sorted(book.units.keys() | book.unit_stops.keys()):
        unit = book.units.get(permit)
        partner = (
            "simvastatin"
            if unit and unit.ingredient == "voriconazole"
            else "itraconazole"
            if unit and unit.ingredient == "rivaroxaban"
            else "rivaroxaban"
        )
        response = await harness.query(
            permit, sources=["tw-profile"], context={"interactor": partner}
        )
        data = response.data["provider_results"]["tw-profile"]
        product = data["products"][0]
        refs = {(s.uri, s.version) for s in response.sources}
        if unit:
            if (
                product.get(
                    "solution_unit"
                    if unit.basis.endswith("_ml")
                    else "vial_unit"
                    if unit.basis == "vial"
                    else "oral_unit"
                )
                != unit.model_dump(mode="json")
                or data["labels"][permit]["id"] != permit
                or (unit.source.url, unit.source.version) not in refs
                or len(data["ddi"]) != 1
                or product["us_references"]
            ):
                raise ValueError("Unbound oral unit")
            if unit.ingredient == "voriconazole":
                page = data["ddi"][0]["result"]
                (signal,) = page["case_reports"]
                if (
                    signal["doi"] != "10.18773/austprescr.2012.040"
                    or page["research"]
                    or (signal["html"]["url"], signal["html"]["sha256"]) not in refs
                    or signal["stop"] not in response.warnings
                ):
                    raise ValueError("Unexpected voriconazole signal")
                groups[permit] = {
                    "unit_mg": unit.unit_mg,
                    "basis": unit.basis,
                    "sha256": unit.source.sha256,
                    "doi": signal["doi"],
                }
                continue
            if solution := product.get("solution_unit"):
                historical = solution["history"]
                if (
                    data["ddi"][0]["study_scope"]
                    != {
                        "basis": "ingredient_only",
                        "same_daily_amount": None,
                        "product_effect": "not_established",
                    }
                    or data["labels"][permit]["section"] != "10.2"
                    or product["mechanisms"]["itraconazole"]["section"] != "10.2"
                    or product["mechanisms"]["itraconazole"]["target"] is not None
                    or (historical["url"], historical["document_sha256"]) not in refs
                    or any(
                        (unit.source.url, digest) not in refs
                        for digest in solution["rechecks"]
                    )
                    or unit.source.limitation not in response.warnings
                    or "unit_stop" in product
                ):
                    raise ValueError("Missing solution evidence or scope")
            (row,) = data["ddi"][0]["result"]["pk_tables"]["rows"]
            if (row["target"], row["coexposure"], row["pmid"]) != (
                "rivaroxaban",
                "itraconazole",
                "34273071",
            ):
                raise ValueError("Wrong PK pair")
            groups[permit] = {
                "unit_mg": unit.unit_mg,
                "basis": unit.basis,
                "sha256": unit.source.sha256,
                "pmid": row["pmid"],
                **(
                    {
                        "solution_unit": solution,
                        "study_scope": data["ddi"][0]["study_scope"],
                    }
                    if solution
                    else {}
                ),
            }
        else:
            stop = book.unit_stops[permit]
            if (
                product.get("unit_stop") != stop.public_record()
                or product["mechanisms"]
                or data["ddi"]
                or not all(
                    (doc.url, doc.document_sha256) in refs for doc in stop.documents
                )
            ):
                raise ValueError("Missing product stop")
            if (
                data["snapshot"]
                == "824cb66134a8e8fa4a614faa4b79fe3b8646cdf78adea113552355115a43f0c3"
                and permit
                in {
                    "衛署藥輸字第023648號",
                    "衛部藥輸字第026698號",
                    "衛署藥製字第050204號",
                    "衛署藥製字第050185號",
                }
            ):
                history = product["unit_history"]
                if (
                    history["permit"] != permit
                    or history["reason"] != stop.reason
                    or history["limitation"] not in response.warnings
                    or any(
                        (doc["url"], obs["sha256"]) not in refs
                        for doc in [*history["documents"], history["package_panel"]]
                        for obs in doc["observations"]
                    )
                ):
                    raise ValueError("Unbound history observations")
            groups[permit] = {
                "stop": stop.reason,
                "sources": [d.document_sha256 for d in stop.documents],
            }
    return {
        **version,
        "examples": summary,
        "glucose": {
            "permits": sorted(glucose_permits),
            "abstracts": {s.pmid: s.abstract_sha256 for s in book.glucose.studies},
        },
        "am404": {
            "permits": sorted(metabolite_permits),
            "abstracts": {s.pmid: s.abstract_sha256 for s in book.am404.studies},
        },
        "endpoint_evidence": {
            "permits": {name: sorted(ids) for name, ids in endpoint_permits.items()},
            "abstracts": {
                name: {
                    s.pmid: s.abstract_sha256
                    for s in group.studies
                    if s.scope == "abstract"
                }
                for name, group in book.endpoint_evidence.items()
                if any(s.scope == "abstract" for s in group.studies)
            },
            "scanned_pages": {
                s.pmid: {str(p.page): p.sha256 for p in s.pages}
                for group in book.endpoint_evidence.values()
                for s in group.studies
                if s.scope == "scanned_pages"
            },
            "comparisons": await compare_cough_endpoints(harness),
        },
        "isomer_evidence": {
            "permits": {name: sorted(ids) for name, ids in isomer_permits.items()},
            "abstracts": {
                s.pmid: s.abstract_sha256 for s in book.isomer_evidence.studies
            },
            "comparisons": await compare_transporter(harness),
        },
        "caffeine_pet": {
            "permits": sorted(pet_permits),
            "abstracts": {s.pmid: s.abstract_sha256 for s in book.caffeine_pet.studies},
        },
        "portion_comparisons": comparisons,
        "additional_ingredient_groups": groups,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    settings.tw_graph_path = str(args.snapshot.resolve())
    results = asyncio.run(replay())
    with args.output.open("x") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
