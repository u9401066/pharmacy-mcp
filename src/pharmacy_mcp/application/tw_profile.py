"""Compose the two local graphs without routing any identifiers off device."""

from pharmacy_mcp.domain.models.ddi import DDIFilters, DDIGraph, key
from pharmacy_mcp.domain.models.tw_profile import (
    ProfileFilters,
    Profiles,
    Record,
    compare_profiles,
)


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
            if tablet := product.get("tablet_strength") or product.get("oral_unit"):
                # Each strength has a distinct permit and official insert.
                data["labels"][product["permit"]] = tablet["source"]
            else:
                data["labels"][code] = (
                    source.model_dump(mode="json")
                    if source
                    else graph.reports["labels"][code]
                )
            if filters.interactor:
                if key(filters.interactor) == name:
                    raise ValueError("Interactor must be distinct from each ingredient")
                ctx = DDIFilters(partner=filters.interactor)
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
                        "result": graph.lookup(name, ctx, limit),
                    }
                )
    if len(products) == 2:
        data["comparison"] = compare_profiles(products[0], products[1])
    return data
