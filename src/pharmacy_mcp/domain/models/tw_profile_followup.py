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


def material_review(name: str, material: Record) -> Record:
    """State the missing product-specific evidence before considering molecular targets."""
    scope = material["scope"]
    if scope == "extract_input":
        reason, step = (
            "input_only",
            "核對投入藥材、萃取製程、收率與成品定量。投入量不能當作成品含量。",
        )
    elif scope == "registered_salt_only":
        reason, step = (
            "salt_composition",
            "查核定鋁鹽組成、化學計量與適用版次。不得從異名選定 UNII 或換算 aspirin。",
        )
    elif scope == "registered_extract_volume_only":
        reason, step = (
            "volume_only",
            "取得同規格的萃取比例、密度與指標成分定量。不得把體積當質量。",
        )
    elif scope == "registered_extract_only" or name.endswith(" extract"):
        reason, step = (
            "extract_specification",
            "核對同證藥材來源、部位、製程、萃取比例與指標成分定量。",
        )
    elif material["code"] == "8816000152":
        reason, step = (
            "coating_fraction",
            "查同證包衣原料規格、有效成分比例與標示基準。不能套用其他產品的當量。",
        )
    elif name.endswith(
        (" hydrochloride", " citrate", " tannate", " methylenedisalicylate", " hydrate")
    ):
        reason, step = (
            "chemical_form",
            "查核定鹽型或水合狀態、化學計量與標示基準，核實母體身分及當量。",
        )
    else:
        reason, step = (
            "material_specification",
            "查同證核定原料規格、來源、鑑別、含量基準及與研究物質的對照。",
        )
    return {"status": "stop", "reason": reason, "next_step": step}


def compare_materials(left: Record, right: Record) -> list[Record]:
    """Compare registration keys only. Keep same-code spelling differences visible."""
    rows = []
    for name in sorted(left.keys() | right.keys()):
        a, b = left.get(name, {}), right.get(name, {})
        x, y = a.get("code"), b.get("code")
        alternatives = sorted(
            {
                other
                for side, code in ((right, x), (left, y))
                for other, item in side.items()
                if code and other != name and item.get("code") == code
            }
        )
        if not a or not b:
            match = "code_only" if alternatives else "one_side"
        elif not x or not y or not a.get("scope") or not b.get("scope"):
            match = "missing_key"
        elif x != y:
            match = "different_codes"
        elif a["scope"] != b["scope"]:
            match = "different_scopes"
        elif a["scope"] == "extract_input":
            match = "input_only"
        else:
            match = "same_key"
        rows.append(
            {
                "name": name,
                "left_code": x,
                "right_code": y,
                "left_scope": a.get("scope"),
                "right_scope": b.get("scope"),
                "other_names_for_code": alternatives,
                "registration_match": match,
                "same_registered_material": True if match == "same_key" else None,
                "same_molecular_composition": None,
            }
        )
    return rows
