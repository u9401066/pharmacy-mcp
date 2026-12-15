"""Shared stop conditions for per-permit queries and the fixed-cohort audit."""

from typing import Any

Record = dict[str, Any]


def profile_gap(product: Record) -> Record:
    components = product["components"]
    permit = product["permit"]
    missing = [
        {
            "row": item["row"],
            "code": item["raw"]["成分代碼"],
            "name": item["raw"]["成分名稱"],
            "reason": item["mapping_status"],
        }
        for item in components
        if item["mapping_status"] != "matched"
    ]
    return {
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


def followup(
    raw: Record, product: Record, gap: Record, *, strict: bool = True
) -> Record | None:
    """Preserve simultaneous barriers. Raw link lists stay in the private worklist."""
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
        if not strict:
            return None
        raise ValueError("Invalid stopped profile")
    rows = {
        str(i): [e["row"] for e in raw["edges"] if e["source"] == i]
        for i in (36, 37, 39, 43)
    }
    if not rows["37"] or not rows["43"] or rows["43"] != gap["rows"]:
        if not strict:
            return None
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
        if not strict:
            return None
        raise ValueError("Linked profile lacks follow-up evidence")
    return {
        "permit": gap["permit"],
        "rows": rows,
        "stop_reasons": gap["stop_reasons"],
        "insert_urls": inserts,
        "box_urls": boxes,
        "actions": steps,
    }


def review_steps(raw: Record, product: Record) -> Record | None:
    """No direct action list for mapped, unlisted, unbound or truncated records."""
    if product["mapping"] not in ("incomplete", "ambiguous"):
        return None
    gap = profile_gap(product)
    plan = followup(raw, product, gap, strict=False)
    if plan is None:
        return None
    return {
        "status": "stop",
        "stop_reasons": plan["stop_reasons"],
        "unresolved_rows": gap["unresolved"],
        "actions": plan["actions"],
    }
