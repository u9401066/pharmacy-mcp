"""Compose the two local graphs without routing any identifiers off device."""

from decimal import Decimal

from pharmacy_mcp.domain.models.ddi import DDIFilters, DDIGraph, key
from pharmacy_mcp.domain.models.tw_profile import (
    ProfileFilters,
    Profiles,
    Record,
    compare_profiles,
)


def _study_scope(product: Record, name: str, page: Record) -> Record | None:
    if product.get("solution_unit"):
        return {
            "basis": "ingredient_only",
            "same_daily_amount": None,
            "product_effect": "not_established",
        }
    arms = {
        study["pmid"]: exposure["daily_mg"]
        for claim in page["claims"]
        for study in claim.get("studies", [])
        if (exposure := study.get("exposure")) and exposure["substance"] == name
    }
    if not arms:
        return None
    scope: Record = {
        "study_daily_mg": arms,
        "label_daily_mg": None,
        "same_daily_amount": None,
        "product_effect": "not_established",
    }
    panel = product.get("package_review", {})
    if panel.get("basis") == "six_tablets_per_day":
        codes = [
            r["raw"]["成分代碼"]
            for r in product["components"]
            if r["ingredient"] == name
        ]
        if len(codes) == 1:
            amount = panel["mg_by_code"][codes[0]]
            scope.update(
                label_daily_mg=amount,
                same_daily_amount=any(
                    Decimal(amount) == mg for values in arms.values() for mg in values
                ),
            )
    return scope


def build_profile(
    raw: list[Record],
    profiles: Profiles,
    graph: DDIGraph,
    filters: ProfileFilters,
    limit: int,
) -> Record:
    products = [
        profiles.resolve(r, filters.portion if i == 0 else filters.compare_portion)
        for i, r in enumerate(raw)
    ]
    data: Record = {
        "schema": profiles.version,
        "ddi_snapshot": graph.snapshot,
        "products": products,
        "ddi": [],
        "comparison": None,
        "labels": {},
        "review": "unreviewed",
    }
    for product in products:
        for name, item in product["mechanisms"].items():
            code = item["label"]
            source = profiles.mechanism_sources.get(code)
            if (
                unit := product.get("tablet_strength")
                or product.get("solution_unit")
                or product.get("oral_unit")
                or product.get("vial_unit")
            ):
                # Each strength has a distinct permit and official insert.
                data["labels"][product["permit"]] = unit["source"]
            elif "experimental_evidence" not in item:
                data["labels"][code] = (
                    source.model_dump(mode="json")
                    if source
                    else graph.reports["labels"][code]
                )
            if filters.interactor:
                if key(filters.interactor) == name:
                    raise ValueError("Interactor must be distinct from each ingredient")
                ctx = DDIFilters(partner=filters.interactor)
                page = graph.lookup(name, ctx, limit)
                scope = _study_scope(product, name, page)
                data["ddi"].append(
                    {
                        "permit": product["permit"],
                        **(
                            {"portion": product["portion"]}
                            if "portion" in product
                            else {}
                        ),
                        "query": name,
                        "context": ctx.model_dump(exclude_none=True),
                        "result": page,
                        **({"study_scope": scope} if scope else {}),
                    }
                )
    if len(products) == 2:
        data["comparison"] = compare_profiles(products[0], products[1])
    return data
