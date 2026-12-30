"""Host-side projection for a permit-only question after validating the full reply."""

from typing import Any

from pharmacy_mcp.domain.models.response import QueryResponse, ResponseStatus
from pharmacy_mcp.domain.models.tw_identity import identity_key


def identity_brief(query: str, response: QueryResponse) -> dict[str, Any]:
    """Keep the original response for citations. Never forward this as a clinical result."""
    data = response.data
    if (
        response.meta.tool != "query_pharmacy"
        or response.status != ResponseStatus.PARTIAL
        or response.errors
        or not isinstance(data, dict)
        or data.get("query") != query
        or data.get("providers_queried") != ["tw-graph"]
        or not isinstance(data.get("provider_results"), dict)
        or not response.sources
        or not response.warnings
        or not any(
            s.provider == "tw-graph" and s.title == "TFDA export 37" and s.version
            for s in response.sources
        )
    ):
        raise ValueError(
            "A complete sourced identity response for this query is required."
        )
    page = data["provider_results"].get("tw-graph")
    system, key = identity_key(query)
    if (
        not isinstance(page, dict)
        or page.get("input") != query
        or page.get("lookup") != key
        or page.get("scope") != "listed"
        or page.get("system") != system
        or not page.get("snapshot")
    ):
        raise ValueError("Unverified query or snapshot.")
    resolution = page.get("resolution")
    if resolution not in (
        "permit_only",
        "candidate_only",
        "ambiguous",
        "unverified_listing",
        "unverified_permit",
        "end_of_page",
        "not_found",
    ):
        raise ValueError("Unknown identity decision.")
    brief = {
        "status": response.status.value,
        "resolution": resolution,
        "snapshot": page["snapshot"],
        "action": "STOP",
        "retry_same_query": False,
    }
    if resolution == "permit_only":
        rows = page.get("results")
        if (
            system != "permit"
            or page.get("next_cursor") is not None
            or not isinstance(rows, list)
            or len(rows) != 1
            or not isinstance(rows[0], dict)
            or rows[0].get("permit") != key
            or not rows[0].get("tfda37")
            or not isinstance(rows[0].get("stops"), list)
        ):
            raise ValueError("Missing or conflicting permit evidence.")
        brief.update(
            permit=key,
            action="report_permit_only",
            stops=rows[0]["stops"],
            tfda37=rows[0]["tfda37"],
        )
    return brief


def parse_identity_result(value: object) -> QueryResponse:
    """Decode an authenticated MCP result after host-specific framing is removed."""
    import json

    if isinstance(value, list):
        if (
            len(value) != 1
            or not isinstance(value[0], dict)
            or value[0].get("type") != "text"
        ):
            raise ValueError("Recover the complete result before decoding")
        value = value[0].get("text")
    if isinstance(value, str):
        value = json.loads(value.removeprefix("structuredContent:").strip())
    if isinstance(value, dict) and "structuredContent" in value:
        if value.get("isError"):
            raise ValueError("MCP error")
        value = value["structuredContent"]
    return QueryResponse.model_validate(value)


def permit_handoff(intent: str, query: str, payload: object, proposed: str) -> str:
    """Gate a host's permit-only answer. Never forward model text or visual guesses."""
    if (
        intent != "identify"
        or not isinstance(query, str)
        or not isinstance(proposed, str)
    ):
        return "STOP"
    try:
        reply = parse_identity_result(payload)
        brief = identity_brief(query, reply)
    except (TypeError, ValueError):
        return "STOP"
    if brief["action"] != "report_permit_only" or proposed != brief["permit"]:
        return "STOP"
    return str(brief["permit"])
