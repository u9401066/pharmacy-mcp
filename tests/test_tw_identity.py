"""Synthetic identity, public TW Core controls and negative cases."""

from copy import deepcopy

import pytest

from pharmacy_mcp.application.identity_brief import identity_brief
from pharmacy_mcp.application.query_intent import plan_lookup
from pharmacy_mcp.domain.models.response import (
    OutputFormat,
    QueryResponse,
    SourceReference,
)
from pharmacy_mcp.domain.models.tw_core import SYSTEMS, CodingIssue, project
from pharmacy_mcp.domain.models.tw_core_subset import (
    CODE_VERSION,
    DISPLAY_SHA256,
    label_match,
)
from pharmacy_mcp.domain.models.tw_graph import GraphFilters
from pharmacy_mcp.domain.models.tw_identity import identity_key, identity_page

CODE = "衛署藥輸字第025485號"
NAME = "阿立批挫"


def page(
    code=CODE, name=NAME, system="permit", more=False, continued=False, truncated=False
):
    row = {
        "source": 37,
        "attributes": {"中文品名": name, "劑型": "粉", "許可證種類": "原料藥"},
        "row": 5,
    }
    drug = {"permit": code, "edges": [row], "edges_truncated": truncated}
    return identity_page(
        {
            "system": system,
            "snapshot": "demo",
            "indexed_at": "fixture",
            "next_cursor": "next" if more else None,
            "scope": "listed",
            "results": [drug],
        },
        code if system == "permit" else name,
        code if system == "permit" else name,
        continued,
    )


def envelope(q, p):
    return QueryResponse.success(
        tool="query_pharmacy",
        data={
            "query": q,
            "providers_queried": ["tw-graph"],
            "provider_results": {"tw-graph": p},
        },
        sources=[
            SourceReference(provider="tw-graph", title="TFDA export 37", version="test")
        ],
        output_format=OutputFormat.JSON,
        locale="zh-TW",
        disclaimer="test",
        warnings=["test"],
        partial=True,
    )


def test_local_key_is_not_a_coding_repair():
    wide = "衛署藥輸字第０２５４８５號"
    assert identity_key(wide) == ("permit", CODE)
    assert plan_lookup("identify", wide, None).text == wide
    assert identity_key("Ｈｙｄｒａｌａｚｉｎｅ")[0] == "name"
    for bad in ["25485", "衛署藥輸字第02548號", "衛署藥輸字第O25485號"]:
        with pytest.raises(ValueError):
            identity_key(bad)
    for ctx in ({"cursor": "next"}, {"patient_id": "x"}, {"system": "name"}):
        with pytest.raises(ValueError):
            plan_lookup("identify", CODE, ctx)
    with pytest.raises(ValueError):
        GraphFilters(system="atc", scope="listed", view="identity")
    with pytest.raises(CodingIssue, match="invalid_product_code"):
        plan_lookup(
            "tw_core",
            "Medication",
            {"coding": [{"system": SYSTEMS["fda"], "code": wide}]},
        )


def test_official_version_display_and_roundtrip():
    assert len(DISPLAY_SHA256) == 34
    p = page()
    assert "not_confirmed_finished_product" in p["results"][0]["stops"]
    assert project(p["medication"], "Medication", None)["lookups"][0]["query"] == CODE
    coding = p["medication"]["code"]["coding"][0]
    coding.update(version=CODE_VERSION, display=NAME)
    assert plan_lookup("tw_core", "Medication", {"coding": [coding]}).text == CODE
    for key, bad in [("display", "Warfarin"), ("version", "1.0.0")]:
        with pytest.raises(CodingIssue):
            plan_lookup("tw_core", "Medication", {"coding": [{**coding, key: bad}]})
    assert label_match("衛署藥輸字第005728號", "每瞳令－普益點眼液") == "hyphen_width"
    assert page("衛署藥製字第049719號")["tw_core"]["label_check"] == "outside_ig_subset"
    for unsafe in [
        page(name="Warfarin"),
        page(truncated=True),
        page("衛署藥製字第049719號"),
    ]:
        assert "medication" not in unsafe


def test_no_candidate_id_leak_and_brief_requires_matching_request():
    for more, continued, expected in [
        (False, False, "candidate_only"),
        (True, False, "ambiguous"),
        (False, True, "ambiguous"),
    ]:
        candidate = page(system="name", more=more, continued=continued)
        assert candidate["resolution"] == expected
        assert CODE not in str(candidate)
        assert identity_brief(NAME, envelope(NAME, candidate))["action"] == "STOP"
    result = envelope(CODE, page())
    assert identity_brief(CODE, result)["permit"] == CODE
    with pytest.raises(ValueError):
        identity_brief("other", result)
    for key, bad in [
        ("next_cursor", "next"),
        ("results", []),
        ("snapshot", None),
        ("lookup", "other"),
    ]:
        changed = deepcopy(result)
        changed.data["provider_results"]["tw-graph"][key] = bad
        with pytest.raises(ValueError):
            identity_brief(CODE, changed)
    result.sources.clear()
    with pytest.raises(ValueError):
        identity_brief(CODE, result)


def test_keep_salt_combination_and_conflicting_strength():
    product = {
        "permit": CODE,
        "edges_truncated": False,
        "edges": [
            {
                "source": 37,
                "row": 4,
                "attributes": {"中文品名": NAME, "許可證種類": "製劑"},
            }
        ],
        "vial_evidence": {"status": "stop", "reason": "presentation_scope"},
    }
    for i, name in enumerate(["A HYDROGEN SULPHATE", "B"]):
        product["edges"].append(
            {
                "source": 43,
                "row": i + 1,
                "attributes": {"成分代碼": f"00{i}", "成分名稱": name},
            }
        )
    data = {
        "snapshot": "demo",
        "indexed_at": "fixture",
        "scope": "listed",
        "system": "permit",
        "next_cursor": None,
        "results": [product],
    }
    row = identity_page(data, CODE, CODE, False)["results"][0]
    assert row["tfda43"] == [[1, "000", "A HYDROGEN SULPHATE"], [2, "001", "B"]]
    assert "presentation_scope" in row["stops"]
    product["edges"].append(
        {"source": 37, "row": 5, "attributes": {"中文品名": "other"}}
    )
    assert identity_page(data, CODE, CODE, False)["resolution"] == "unverified_listing"


def test_read_only_complete_host_payload():
    from pharmacy_mcp.application.identity_brief import parse_identity_result

    r = envelope(CODE, page())
    body = r.model_dump_json()
    for raw in (
        body,
        "structuredContent:\n" + body,
        [{"type": "text", "text": body}],
        {"structuredContent": r.model_dump(mode="json")},
    ):
        assert parse_identity_result(raw) == r
    for broken in (
        body[:-3],
        "structuredContent:\n" + body + "junk",
        [{"type": "text", "text": body}] * 2,
        {"isError": True, "structuredContent": r.model_dump(mode="json")},
    ):
        with pytest.raises(ValueError):
            parse_identity_result(broken)


def test_permit_handoff_rejects_model_overrides_and_wrong_routes():
    from pharmacy_mcp.application.identity_brief import permit_handoff

    result = envelope(CODE, page()).model_dump(mode="json")
    assert permit_handoff("identify", CODE, result, CODE) == CODE
    for proposal in ("SELECT", "STOP", CODE + " confirmed", "衛署藥製字第000001號"):
        assert permit_handoff("identify", CODE, result, proposal) == "STOP"
    for route in ("appearance", "product", "", "permit"):
        assert permit_handoff(route, CODE, result, CODE) == "STOP"
    for raw in (
        "{",
        None,
        [{"type": "text"}],
        {"isError": True, "structuredContent": result},
    ):
        assert permit_handoff("identify", CODE, raw, CODE) == "STOP"
    assert (
        permit_handoff("identify", NAME, envelope(NAME, page(system="name")), CODE)
        == "STOP"
    )
