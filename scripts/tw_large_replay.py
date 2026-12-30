"""Replay measured MCP queries. Controls are same-source thumbnails, not device photos."""

import argparse
import asyncio
import hashlib
import json
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from tw_large_index import ROOT, journal, project

from pharmacy_mcp import __version__
from pharmacy_mcp.domain.models.appearance import (
    Appearance,
    Signature,
    listed_appearance,
)
from pharmacy_mcp.domain.models.response import QueryResponse
from pharmacy_mcp.infrastructure.storage.appearance import ROWS
from pharmacy_mcp.infrastructure.storage.photo_archive import index_identity
from pharmacy_mcp.infrastructure.storage.tw_graph import connect

CONFIG = Path(__file__).resolve().parents[1] / "plugins/pharmacy/.mcp.json"


def measure(reply, target, labels, version, photo):
    page = reply.data["provider_results"]["tw-graph"]
    items = page["results"]
    if (
        reply.status.value != "partial"
        or reply.errors
        or page["action"] != "STOP"
        or page["catalog"]["version"] != version
        or photo["grid"] in reply.model_dump_json()
        or any("permit" in x for x in items)
        or len(items) > 3
        or not {"TFDA export 42", "Local photo catalog"}
        <= {s.title for s in reply.sources}
        or (
            page["catalog"]["shared_reference_conflicts"]
            and (items or page["resolution"] != "conflicting_observations")
        )
    ):
        raise ValueError("Unexpected or unsafe MCP response.")
    similar = page["catalog"].get("similarity_only", False)
    if similar and not any("即使只剩一筆" in warning for warning in reply.warnings):
        raise ValueError("Missing similarity warning.")
    rank = next(
        (
            k
            for k, x in enumerate(items, 1)
            if x["tfda42"] == target["row"] and x["basis"] == "photo"
        ),
        None,
    )
    others = any(labels[x["tfda42"]] != target["permit"] for x in items)
    return {
        "n": target["n"],
        "resolution": page["resolution"],
        "action": page["action"],
        "count": page["match_count"],
        "rank": rank,
        "other_permit_in_top3": others,
        "similarity_warning": similar,
        "wrong_singleton": page["match_count"] == 1 and others,
        "truncated": page["truncated"],
        "mg_alert": page["different_listed_mg"],
    }


def metrics(checks):
    return {
        "queries": len(checks),
        "target_first": sum(x["rank"] == 1 for x in checks),
        "target_top3": sum(x["rank"] is not None for x in checks),
        **{
            key: sum(x[key] for x in checks)
            for key in (
                "other_permit_in_top3",
                "wrong_singleton",
                "similarity_warning",
                "truncated",
                "mg_alert",
            )
        },
        "decisions": dict(Counter(x["resolution"] for x in checks)),
    }


async def replay(graph, base, private, audit):
    rows, pin = journal(private)
    info = json.loads((audit / "summary.json").read_bytes())
    if info["journal_sha256"] != pin:
        raise ValueError("Stale control data.")
    refs, _, _ = project(rows)
    by_url = {r.locator: r for r in refs}
    controls = [r for r in rows if r["item"]["locator"] in by_url]
    with closing(connect(graph)) as db:
        labels = {}
        marks = {}
        for n, p, b in db.execute(ROWS):
            labels[n] = p
            if attrs := listed_appearance(json.loads(b)):
                values = [attrs[key] for key in ("標註一", "標註二") if attrs[key]]
                if values:
                    literal = dict(zip(("imprint", "reverse"), values, strict=False))
                    try:
                        Appearance.model_validate(literal)
                    except ValueError:
                        continue
                    marks[n] = literal
    results = {}
    summary = {}
    novel = []
    for path, group in ((base, "before"), (graph, "after")):
        catalog, grids, fingerprint = index_identity(path)
        required = (
            json.loads((ROOT / "summary.json").read_bytes())
            if group == "before"
            else info
        )
        if fingerprint != required["features"] or catalog.snapshot != info["snapshot"]:
            raise ValueError("Stale reference index.")
        if group == "before":
            known = {r.permit for r in catalog.records}
            novel = [
                r["item"]["n"] for r in controls if r["item"]["permit"] not in known
            ]
        config = json.loads(CONFIG.read_bytes())["mcpServers"]["pharmacy"]
        config["env"]["PHARMACY_MCP_TW_GRAPH_PATH"] = str(path.absolute())
        config["command"] = str(Path(sys.executable).parent / config["command"])
        async with (
            stdio_client(StdioServerParameters(**config)) as (reader, writer),
            ClientSession(reader, writer) as session,
        ):
            await session.initialize()
            names = sorted(x.name for x in (await session.list_tools()).tools)
            if len(names) != 3 or "query_pharmacy" not in names:
                raise ValueError("Unexpected agent tool surface.")
            for kind in (
                ["proxy", "marked"]
                if group == "before"
                else ["proxy", "exact", "marked"]
            ):
                checks = []
                for row in controls:
                    target = row["item"]
                    ref = by_url[target["locator"]]
                    if kind == "exact":
                        photo = Signature(
                            version="rgb8-v1",
                            sha256=ref.sha256,
                            grid=grids[ref.model_dump_json()],
                        ).model_dump()
                    else:
                        photo = row["proxy"]
                    context = {"photo": photo}
                    if kind == "marked":
                        if target["row"] not in marks:
                            continue
                        context.update(marks[target["row"]])
                    result = await session.call_tool(
                        "query_pharmacy",
                        {
                            "query": "appearance",
                            "intent": "appearance",
                            "context": context,
                            "limit": 3,
                        },
                    )
                    reply = QueryResponse.model_validate(result.structuredContent)
                    checks.append(
                        measure(reply, target, labels, required["catalog"], photo)
                    )
                name = f"{group}_{kind}"
                results[name] = checks
                summary[name] = metrics(checks)
                summary[name + "_prior_unseen"] = metrics(
                    [x for x in checks if x["n"] in novel]
                )
                print(name, summary[name], file=sys.stderr, flush=True)
    subset = {x["n"] for x in results["after_marked"]}
    summary["before_proxy_paired"] = metrics(
        [x for x in results["before_proxy"] if x["n"] in subset]
    )
    summary["after_proxy_paired"] = metrics(
        [x for x in results["after_proxy"] if x["n"] in subset]
    )
    return {
        "version": __version__,
        "config_sha256": hashlib.sha256(CONFIG.read_bytes()).hexdigest(),
        "tools": names,
        "snapshot": info["snapshot"],
        "features": info["features"],
        "prior_features": info["prior_features"],
        "control": "same_source_320px_jpeg_q85",
        "planned": len(rows),
        "unavailable": len(rows) - len(controls),
        "prior_unseen": novel,
        "summary": summary,
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("graph", "base", "private", "audit"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            asyncio.run(replay(args.graph, args.base, args.private, args.audit)),
            indent=2,
        )
    )
