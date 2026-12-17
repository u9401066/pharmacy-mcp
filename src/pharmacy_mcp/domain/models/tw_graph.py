"""Snapshot relations. A notice is evidence about a permit, not its current status."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pharmacy_mcp.domain.models.tw_vials import VialAmounts


class GraphFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system: Literal[
        "permit",
        "ingredient_code",
        "atc",
        "antibiotic",
        "name",
        "ingredient",
        "recall_product",
        "recall_holder",
        "applicant_ubn",
        "applicant",
        "manufacturer",
    ] = "permit"
    scope: Literal["all", "listed"] = "all"
    view: Literal["full", "screen", "identity"] = "full"
    cursor: str | None = Field(default=None, max_length=150)
    vial_mg: VialAmounts | None = None
    expected_ingredients: list[str] | None = Field(
        default=None, min_length=1, max_length=4
    )

    @model_validator(mode="after")
    def validate_composition(self) -> GraphFilters:
        if self.view == "identity" and (
            self.system not in ("name", "permit")
            or self.scope != "listed"
            or not self.model_fields_set <= {"view", "system", "scope", "cursor"}
            or (self.system == "permit" and self.cursor is not None)
        ):
            raise ValueError("Identity requires a listed name or permit.")
        if self.view == "screen" and (
            "vial_mg" in self.model_fields_set
            or not (
                self.system == "antibiotic"
                or (self.system == "atc" and self.expected_ingredients)
            )
        ):
            raise ValueError(
                "Screen only a listed antibiotic or an ATC with ingredients"
            )
        if self.system == "antibiotic" and (
            self.scope != "listed"
            or self.expected_ingredients is not None
            or "vial_mg" in self.model_fields_set
        ):
            raise ValueError("Use a listed generic name without composition overrides")
        if self.expected_ingredients is not None:
            names = sorted(normalize(x) for x in self.expected_ingredients)
            if (
                self.system != "atc"
                or self.scope != "listed"
                or len(set(names)) != len(names)
                or any(
                    not re.fullmatch("[a-z]{2,60}", n)
                    and n
                    not in {
                        "benzathine penicillin g",
                        "cefpodoxime proxetil",
                        "ceftaroline fosamil",
                        "colistimethate sodium",
                        "penicillin g",
                        "penicillin v",
                        "polymyxin b",
                        "tedizolid phosphate",
                    }
                    for n in names
                )
            ):
                raise ValueError(
                    "Explicit listed ATC and distinct ingredient names required"
                )
            self.expected_ingredients = names
        if "vial_mg" in self.model_fields_set:
            if not self.vial_mg or sorted(self.vial_mg) != self.expected_ingredients:
                raise ValueError("Supply exact positive active mg for every ingredient")
            self.vial_mg = dict(sorted(self.vial_mg.items()))
        return self


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def supply_signal(notice: str) -> str:
    """Triage relevant source text for review, including negations and plans."""
    if any(word in notice for word in ("停產", "停止製造", "停止生產")):
        return "review_production_mention"
    if any(word in notice for word in ("停供", "停止供應", "停止進口", "停止輸入")):
        return "review_supply_mention"
    return "review_notice"


def check_composition(
    record: dict[str, Any], atc: str, expected: list[str], terms: dict[str, list[str]]
) -> dict[str, Any]:
    """Test one permit. Do not collapse repeated rows or infer product equivalence."""
    primary = []
    actual = []
    reasons = set()
    rows = []
    bases = set()
    if record["edges_truncated"]:
        reasons.add("truncated")
    for edge in record["edges"]:
        attrs = edge["attributes"]
        if edge["source"] == 41 and attrs["主或次項"] == "主":
            primary.append(normalize(attrs["代碼"]))
        if edge["source"] != 43:
            continue
        rows.append(edge["row"])
        entry = terms.get(attrs["成分代碼"])
        if not entry:
            reasons.add("unreviewed_code")
        elif normalize(entry[0]) != normalize(attrs["成分名稱"]):
            reasons.add("code_name_conflict")
        else:
            actual.append(entry[1])
        bases.add(normalize(attrs["處方標示"]))
        amount = attrs["含量"]
        if (
            not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", amount)
            or not any(c in "123456789" for c in amount)
            or not attrs["含量單位"].strip()
        ):
            reasons.add("missing_or_invalid_quantity")
    if primary != [normalize(atc)]:
        reasons.add("not_unique_primary_atc")
    if not rows:
        reasons.add("no_composition")
    elif len(bases) != 1 or "" in bases:
        reasons.add("uncertain_basis")
    if len(actual) != len(set(actual)):
        reasons.add("duplicate_ingredient")
    if len(rows) > 4:
        reasons.add("over_component_limit")
    if len(actual) == len(rows) and rows and sorted(actual) != sorted(expected):
        reasons.add("different_composition")
    return {
        "status": "stop" if reasons else "ingredient_candidate",
        "reasons": sorted(reasons),
        "rows": rows,
        "observed": actual,
    }


def screening_page(data: dict[str, Any]) -> dict[str, Any]:
    """Project a verified page without dropping stops, cursor or provenance."""
    rows = []
    for item in data["results"]:
        check = item["composition_check"]
        row = {
            "permit": item["permit"],
            "edges_truncated": item["edges_truncated"],
            "composition": check["status"],
            "reasons": check["reasons"],
            "tfda43_rows": check["rows"],
        }
        for field in ("tablet_evidence", "syringe_evidence", "vial_evidence"):
            if obs := item.get(field):
                row[field] = {
                    k: obs[k]
                    for k in ("status", "review", "reason", "detail", "catalog_sha256")
                    if k in obs
                }
        rows.append(row)
    return {
        **data,
        "results": rows,
        "view": "screen",
        "page": {
            "returned": len(rows),
            "ingredient_candidates": sum(
                r["composition"] == "ingredient_candidate" for r in rows
            ),
            "has_more": data["next_cursor"] is not None,
            "next_step": "continue_cursor"
            if data["next_cursor"]
            else "inspect_full_evidence"
            if rows
            else "check_coverage",
        },
    }
