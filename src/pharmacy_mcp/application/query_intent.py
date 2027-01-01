"""Explicit, local medication lookups shared by MCP, CLI and Python."""

from typing import Literal, NamedTuple

from pharmacy_mcp.domain.models.appearance import Appearance
from pharmacy_mcp.domain.models.provider import QueryCapability
from pharmacy_mcp.domain.models.tw_core import CodingIssue, project, valid_code
from pharmacy_mcp.domain.models.tw_identity import identity_key

QueryIntent = Literal[
    "product",
    "permit",
    "antibiotic",
    "interaction",
    "nhi",
    "tw_core",
    "identify",
    "appearance",
]


class LookupPlan(NamedTuple):
    source: str
    capability: QueryCapability
    context: dict[str, object]
    default_limit: int
    text: str


def _contains_multiple_ingredients(value: str) -> bool:
    if not any(c in value for c in "+/,、，"):
        return False
    # The comma in these two reviewed spellings separates chemical locants.
    from pharmacy_mcp.domain.models.ddi import CALCITRIOL_NAME, key

    return key(value) not in {
        CALCITRIOL_NAME["term"],
        CALCITRIOL_NAME["registered"].casefold(),
    }


def plan_lookup(
    intent: QueryIntent, text: str, context: dict[str, object] | None
) -> LookupPlan:
    """Choose one data source. Do not guess codes, repair names or split combinations."""
    params = dict(context or {})
    if intent == "appearance":
        try:
            if text != "appearance":
                raise ValueError
            criteria = Appearance.model_validate(params)
        except ValueError:
            raise ValueError(
                "Use query appearance with a literal context.imprint or host photo signature. Never send files or URLs."
            ) from None
        return LookupPlan(
            "tw-graph",
            QueryCapability.SEARCH,
            {"appearance": criteria.model_dump(exclude_none=True)},
            3,
            text,
        )
    if intent == "tw_core":
        # Only public coding fragments. Never accept a resource or follow a reference.
        codings = params.get("coding")
        if (
            text != "Medication"
            or set(params) != {"coding"}
            or not isinstance(codings, list)
            or not 1 <= len(codings) <= 6
            or any(
                not isinstance(c, dict)
                or not {"system", "code"}
                <= c.keys()
                <= {"system", "code", "version", "display"}
                or not all(isinstance(v, str) and 0 < len(v) <= 512 for v in c.values())
                for c in codings
            )
        ):
            raise CodingIssue("invalid_coding")
        row = project({"code": params}, "Medication", None)
        if not row["lookups"]:
            raise CodingIssue(row["resolution"])
        if len(row["lookups"]) != 1:
            raise CodingIssue("multiple_product_systems")
        lookup = row["lookups"][0]
        if lookup["sources"] == ["tw-nhi"]:
            return LookupPlan(
                "tw-nhi",
                QueryCapability.REIMBURSEMENT,
                lookup["context"],
                1,
                lookup["query"],
            )
        if lookup["sources"] == ["tw-profile"]:
            return plan_lookup("permit", lookup["query"], None)
        raise CodingIssue("unknown_system")
    if not text.strip() or len(text) > 500:
        raise ValueError("Provide one public drug identifier or name.")
    if intent == "identify" and params.keys() <= {"cursor"}:
        system, _ = identity_key(text)
        if system == "permit" and params:
            raise ValueError("No paging for permit identification.")
        return LookupPlan(
            "tw-graph",
            QueryCapability.IDENTITY,
            {"system": system, "scope": "listed", "view": "identity", **params},
            3,
            text,
        )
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
            return LookupPlan("tw-profile", QueryCapability.IDENTITY, params, 10, text)
    elif intent == "nhi":
        if not valid_code("nhi", text):
            raise ValueError("Use one exact ten-character NHI code.")
        if params.keys() <= {"expected_atc"}:
            return LookupPlan(
                "tw-nhi",
                QueryCapability.REIMBURSEMENT,
                {"nhi_exact": True, **params},
                1,
                text,
            )
    elif intent == "interaction":
        partner = params.get("partner")
        if (
            not isinstance(partner, str)
            or not partner.strip()
            or _contains_multiple_ingredients(text)
            or _contains_multiple_ingredients(partner)
            or text.strip().casefold() == partner.strip().casefold()
        ):
            raise ValueError("Use one ingredient in query and one in context.partner.")
        if params.keys() <= {"partner", "cursor"}:
            return LookupPlan(
                "ddi-evidence", QueryCapability.INTERACTION, params, 10, text
            )
    elif intent == "product" and params.keys() <= {"cursor"}:
        return LookupPlan(
            "tw-graph",
            QueryCapability.SEARCH,
            {"system": "name", "scope": "listed", **params},
            3,
            text,
        )
    elif intent == "antibiotic" and params.keys() <= {"cursor"}:
        return LookupPlan(
            "tw-graph",
            QueryCapability.SEARCH,
            {"system": "antibiotic", "scope": "listed", "view": "screen", **params},
            100,
            text,
        )
    raise ValueError(
        "Unknown intent or unsupported context. Use explicit sources for advanced options."
    )
