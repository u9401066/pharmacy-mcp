"""Separate a listed Taiwan permit from its names, ingredients and presentations."""

from typing import Any

from pharmacy_mcp.domain.models.tw_core import ROOT, SYSTEMS, valid_code
from pharmacy_mcp.domain.models.tw_core_subset import CODE_VERSION, label_match

PROFILE = f"{ROOT}/StructureDefinition/Medication-twcore"
_DIGITS = str.maketrans("０１２３４５６７８９", "0123456789")


def identity_key(text: str) -> tuple[str, str]:
    """Only fold full-width digits for a complete permit. Never repair partial codes."""
    key = text.strip().translate(_DIGITS)
    if valid_code("fda", key):
        return "permit", key
    if "字第" in key or key.isdecimal() or len(key) < 2:
        raise ValueError("Supply the complete Taiwan permit or a product name.")
    return "name", text.strip()


def _candidate(product: dict[str, Any]) -> dict[str, Any]:
    labels: set[tuple[str, str, str, str]] = set()
    label_rows = []
    ingredients = []
    for edge in product["edges"]:
        attrs = edge["attributes"]
        if edge["source"] == 37:
            labels.add(
                (
                    attrs.get("中文品名", ""),
                    attrs.get("英文品名", ""),
                    attrs.get("劑型", ""),
                    attrs.get("許可證種類", ""),
                )
            )
            label_rows.append(edge["row"])
        if edge["source"] == 43:
            ingredients.append(
                [edge["row"], attrs.get("成分代碼", ""), attrs.get("成分名稱", "")]
            )
    row: dict[str, Any] = {
        "permit": product["permit"],
        "tfda37": label_rows,
        "tfda43": ingredients,
    }
    stops = []
    if product["edges_truncated"]:
        stops.append("truncated")
    if len(labels) != 1:
        stops.append("label_conflict" if labels else "missing_listing")
    else:
        zh, en, form, kind = next(iter(labels))
        row.update(zh=zh, en=en, form=form, kind=kind)
        if not (zh or en):
            stops.append("missing_name")
        if "".join(kind.split()) != "製劑":
            stops.append("not_confirmed_finished_product")
    if not ingredients or any(not code or not name for _, code, name in ingredients):
        stops.append("incomplete_ingredients")
    for field in ("tablet_evidence", "vial_evidence", "syringe_evidence"):
        if evidence := product.get(field):
            row[field] = {
                k: evidence[k]
                for k in ("status", "reason", "review", "catalog_sha256")
                if k in evidence
            }
            if evidence.get("status") == "stop":
                stops.append(evidence.get("reason") or field)
    row["stops"] = stops
    return row


def identity_page(
    data: dict[str, Any], original: str, key: str, continued: bool
) -> dict[str, Any]:
    """Only an exact permit can produce a minimal, code-only R4 resource."""
    rows = [_candidate(p) for p in data["results"]]
    more = bool(data["next_cursor"])
    result = {
        k: data[k] for k in ("snapshot", "indexed_at", "scope", "system", "next_cursor")
    }
    result.update(input=original, lookup=key, results=rows)
    if not rows:
        resolution = "end_of_page" if continued else "not_found"
    elif data["system"] != "permit":
        resolution = (
            "ambiguous" if more or continued or len(rows) > 1 else "candidate_only"
        )
    elif (
        len(rows) != 1
        or more
        or continued
        or rows[0]["permit"] != key
        or not valid_code("fda", key)
    ):
        resolution = "unverified_permit"
    elif any(
        s in rows[0]["stops"]
        for s in ("truncated", "label_conflict", "missing_listing", "missing_name")
    ):
        resolution = "unverified_listing"
    else:
        resolution = "permit_only"
        match = label_match(key, rows[0]["zh"])
        result["tw_core"] = {
            "ig": "1.0.0",
            "terminology": CODE_VERSION,
            "label_check": match,
        }
        if match in {"exact", "hyphen_width"}:
            result["medication"] = {
                "resourceType": "Medication",
                "meta": {"profile": [PROFILE]},
                "text": {
                    "status": "generated",
                    "div": f'<div xmlns="http://www.w3.org/1999/xhtml"><p>臺灣藥品許可證 {key}</p></div>',
                },
                "code": {"coding": [{"system": SYSTEMS["fda"], "code": key}]},
            }
        elif match == "display_conflict":
            rows[0]["stops"].append(match)
            resolution = "unverified_listing"
    if resolution != "permit_only":
        # A surprisingly common model failure is copying the first permit on a page.
        result["results"] = [
            {
                k: v
                for k, v in item.items()
                if k in {"zh", "en", "form", "kind", "tfda37", "stops"}
            }
            for item in rows
        ]
    result["resolution"] = resolution
    result["next_action"] = {
        "type": "inspect_evidence"
        if resolution == "permit_only"
        else "next_page"
        if more
        else "verify_permit",
        "retry_same_query": False,
    }
    return result
