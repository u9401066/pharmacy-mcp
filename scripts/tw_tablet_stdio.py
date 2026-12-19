"""Replay fixed safety cases and corroborate expanded shared-file conflicts via MCP."""

import argparse
import asyncio
import hashlib
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from pharmacy_mcp.domain.models.appearance import Signature
from pharmacy_mcp.domain.models.response import QueryResponse
from pharmacy_mcp.infrastructure.storage.photo_archive import (
    index_identity,
    read_image,
    signature,
)

ROOT = Path(__file__).resolve().parents[1]


def conflict_cases(audit, catalog, fingerprint, grids):
    summary = json.loads((audit / "summary.json").read_bytes())
    if summary["snapshot"] != catalog.snapshot or summary["features"] != fingerprint:
        raise ValueError("Unverified expanded catalog.")
    catalog_refs = {r.sha256: r for r in catalog.records}
    tests = []
    expected = {}
    content = (audit / "shared.jsonl").read_bytes()
    if hashlib.sha256(content).hexdigest() != summary["shared_sha256"]:
        raise ValueError("Changed shared-file report.")
    groups = content.splitlines()
    if len(groups) != summary["shared_files_across_permits"]:
        raise ValueError("Incomplete shared-file report.")
    for item in map(json.loads, groups):
        flags = {
            "appearance": item["different_appearance"],
            "form": item["multiple_listed_forms"],
            "ingredient_codes": item["ingredient_codes"] == "different",
            "listed_mg": item["different_listed_mg"],
        }
        reasons = {name for name, flag in flags.items() if flag}
        if not reasons:
            continue
        sha = item["sha256"]
        ref = catalog_refs[sha]
        name = f"conflict_{sha}"
        sig = Signature(
            version="rgb8-v1", sha256=sha, grid=grids[ref.model_dump_json()]
        )
        tests.append((name, {"photo": sig.model_dump()}))
        expected[name] = reasons
    return tests, expected


async def verify(graph, folder, audit=None):
    catalog, grids, fingerprint = index_identity(graph)
    if folder is None:
        manifest = ROOT / "docs/architecture/audits/tw-tablet-20261218/cases.jsonl"
        urls = {
            (m["row"], m["part"]): m["locator"]
            for line in manifest.read_bytes().splitlines()
            for m in json.loads(line)["members"]
        }
        refs = {(r.row, r.locator): r for r in catalog.records}
    config = json.loads((ROOT / "plugins/pharmacy/.mcp.json").read_bytes())[
        "mcpServers"
    ]["pharmacy"]
    config["env"]["PHARMACY_MCP_TW_GRAPH_PATH"] = str(graph.absolute())
    config["command"] = str(Path(sys.executable).parent / config["command"])

    def photo(n, part=0):
        if folder is None:
            ref = refs[n, urls[n, part]]
            return Signature(
                version="rgb8-v1", sha256=ref.sha256, grid=grids[ref.model_dump_json()]
            ).model_dump()
        sig = signature(read_image(folder / f"{n}-{part}"))
        if not any(r.row == n and r.sha256 == sig.sha256 for r in catalog.records):
            raise ValueError("Not an indexed reference.")
        return sig.model_dump()

    shared = photo(4129)
    if shared != photo(4130):
        raise ValueError("Recheck changed source pair.")
    other = photo(366, 1)
    if other != photo(4010) or other != photo(5529, 1):
        raise ValueError("Recheck changed reference across three permits.")
    cases = [
        ("multiple_colors", {"imprint": "YSP BTCp", "color": "透明"}),
        ("multiple_links", {"imprint": "T P 602", "color": "棕"}),
        ("unresolved", {"imprint": "H2"}),
        ("different_strengths", {"photo": photo(240)}),
        ("different_form_codes", {"photo": other}),
        ("shared", {"photo": shared}),
        ("shared_first_mark", {"photo": shared, "imprint": "4 5"}),
        ("shared_second_mark", {"photo": shared, "imprint": "9"}),
    ]
    expected = {}
    if audit:
        extra, expected = conflict_cases(audit, catalog, fingerprint, grids)
        cases.extend(extra)
    checks = []
    async with (
        stdio_client(StdioServerParameters(**config)) as (reader, writer),
        ClientSession(reader, writer) as session,
    ):
        await session.initialize()
        for case, context in cases:
            result = await session.call_tool(
                "query_pharmacy",
                {
                    "intent": "appearance",
                    "query": "appearance",
                    "context": context,
                    "limit": 1,
                },
            )
            reply = QueryResponse.model_validate(result.structuredContent)
            page = reply.data["provider_results"]["tw-graph"]
            source_ids = {ref.title for ref in reply.sources}
            attrs = page["catalog"] or {}
            reasons = attrs.get("shared_reference_conflicts", [])
            if (
                reply.status.value != "partial"
                or reply.errors
                or page["action"] != "STOP"
                or page["snapshot"] != catalog.snapshot
                or "TFDA export 42" not in source_ids
                or any("permit" in entry for entry in page["results"])
                or (
                    "photo" in context
                    and context["photo"]["grid"] in reply.model_dump_json()
                )
            ):
                raise ValueError(f"Unsafe response for {case}")
            if case in expected:
                passed = (
                    page["resolution"] == "conflicting_observations"
                    and not page["results"]
                    and page["match_count"] == 0
                    and attrs["same_digest_permits"] >= 2
                    and expected[case] <= set(reasons)
                )
            elif case.startswith("shared"):
                passed = (
                    page["resolution"] == "conflicting_observations"
                    and not page["results"]
                    and page["match_count"] == 0
                    and attrs["same_digest_permits"] >= 2
                    and {"appearance", "listed_mg"} <= set(reasons)
                    and page["different_listed_mg"]
                    and "TFDA export 43" in source_ids
                )
            elif case == "different_form_codes":
                passed = (
                    page["resolution"] == "conflicting_observations"
                    and not page["results"]
                    and page["match_count"] == 0
                    and attrs["same_digest_permits"] == 3
                    and {"form", "ingredient_codes"} <= set(reasons)
                    and {366, 4010, 5529} <= set(attrs["conflicting_tfda42"])
                    and "TFDA export 43" in source_ids
                )
            elif case == "different_strengths":
                passed = (
                    page["different_listed_mg"]
                    and page["truncated"]
                    and any("毫克數" in w for w in reply.warnings)
                )
            elif case == "unresolved":
                passed = (
                    page["resolution"] == "unresolved_appearance"
                    and 339 in page["unresolved_tfda42"]
                )
            else:
                item = page["results"][0]
                passed = (
                    item["association"] == "row_only"
                    and item["color"] is None
                    and item["tfda42"] == (8 if case == "multiple_colors" else 50)
                )
            if not passed:
                raise ValueError(f"Unexpected decision for {case}")
            checks.append(
                {
                    "case": case,
                    "resolution": page["resolution"],
                    "action": page["action"],
                    "count": page["match_count"],
                    "truncated": page["truncated"],
                    "mg_difference": page["different_listed_mg"],
                    "reference_conflicts": reasons,
                }
            )
    return {
        "snapshot": catalog.snapshot,
        "features": fingerprint,
        "images": len(catalog.records),
        "checks": checks,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graph", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("folder", type=Path, nargs="?")
    source.add_argument(
        "--index-audit",
        type=Path,
        help="Use verified local signatures instead of re-opening original files.",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            asyncio.run(verify(args.graph, args.folder, args.index_audit)), indent=2
        )
    )
