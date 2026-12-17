"""Explicit, local medication lookups shared by MCP, CLI and Python."""

from typing import Literal, NamedTuple

from pharmacy_mcp.domain.models.provider import QueryCapability
from pharmacy_mcp.domain.models.tw_core import valid_code

QueryIntent = Literal["product", "permit", "antibiotic", "interaction", "nhi"]


class LookupPlan(NamedTuple):
    source: str
    capability: QueryCapability
    context: dict[str, object]
    default_limit: int


def plan_lookup(
    intent: QueryIntent, text: str, context: dict[str, object] | None
) -> LookupPlan:
    """Choose one data source. Do not guess codes, repair names or split combinations."""
    params = dict(context or {})
    if not text.strip() or len(text) > 500:
        raise ValueError("Provide one public drug identifier or name.")
    if intent == "permit":
        if not valid_code("fda", text) or (
            "compare_permit" in params
            and not valid_code("fda", str(params["compare_permit"]))
        ):
            raise ValueError(
                "Use a complete Taiwan permit, including prefix and suffix."
            )
        if params.keys() <= {
            "interactor",
            "compare_permit",
            "portion",
            "compare_portion",
        }:
            return LookupPlan("tw-profile", QueryCapability.IDENTITY, params, 10)
    elif intent == "nhi":
        if not valid_code("nhi", text):
            raise ValueError("Use one exact ten-character NHI code.")
        if params.keys() <= {"expected_atc"}:
            return LookupPlan(
                "tw-nhi",
                QueryCapability.REIMBURSEMENT,
                {"nhi_exact": True, **params},
                1,
            )
    elif intent == "interaction":
        partner = params.get("partner")
        if (
            not isinstance(partner, str)
            or not partner.strip()
            or any(c in text or c in partner for c in "+/,、")
            or text.strip().casefold() == partner.strip().casefold()
        ):
            raise ValueError("Use one ingredient in query and one in context.partner.")
        if params.keys() <= {"partner", "cursor"}:
            return LookupPlan("ddi-evidence", QueryCapability.INTERACTION, params, 10)
    elif intent == "product" and params.keys() <= {"cursor"}:
        return LookupPlan(
            "tw-graph",
            QueryCapability.SEARCH,
            {"system": "name", "scope": "listed", **params},
            3,
        )
    elif intent == "antibiotic" and params.keys() <= {"cursor"}:
        return LookupPlan(
            "tw-graph",
            QueryCapability.SEARCH,
            {"system": "antibiotic", "scope": "listed", "view": "screen", **params},
            100,
        )
    raise ValueError(
        "Unknown intent or unsupported context. Use explicit sources for advanced options."
    )
