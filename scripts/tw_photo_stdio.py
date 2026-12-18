"""Replay the frozen local TFDA reference frames using the plugin's real stdio route."""

import argparse
import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from pharmacy_mcp.domain.models.response import QueryResponse
from pharmacy_mcp.infrastructure.storage.photo_archive import (
    Batch,
    read_image,
    signature,
)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs/architecture/audits/tw-visual-20261218"
VERSION = "e0861edf306e6878e74f2d605051e59a2e9c82f0cd18c2f1c5382c3675ff1c9a"


async def replay(graph, folder):
    refs = Batch.model_validate_json((DATA / "batch.json").read_bytes()).records
    cfg = json.loads((ROOT / "plugins/pharmacy/.mcp.json").read_text())["mcpServers"][
        "pharmacy"
    ]
    cfg["env"]["PHARMACY_MCP_TW_GRAPH_PATH"] = str(graph.absolute())
    cfg["command"] = str(Path(sys.executable).parent / cfg["command"])
    count = Counter()
    async with (
        stdio_client(StdioServerParameters(**cfg)) as (r, w),
        ClientSession(r, w) as session,
    ):
        await session.initialize()
        for ref in refs:
            q = signature(read_image(folder / str(ref.row)))
            if q.sha256 != ref.sha256:
                raise ValueError(f"Changed local file for row {ref.row}")
            a = await session.call_tool(
                "query_pharmacy",
                {
                    "query": "appearance",
                    "intent": "appearance",
                    "limit": 10,
                    "context": {"photo": q.model_dump()},
                },
            )
            res = QueryResponse.model_validate(a.structuredContent)
            page = res.data["provider_results"]["tw-graph"]
            same = page["catalog"]["same_digest_permits"]
            if (
                same < 1
                or page["catalog"]["version"] != VERSION
                or page["catalog"]["photos"] != 67
                or (
                    same > 1
                    and not any("多張藥證" in warning for warning in res.warnings)
                )
                or page["action"] != "STOP"
                or res.errors
                or res.status.value != "partial"
                or page["resolution"] != "ambiguous"
                or any("permit" in row for row in page["results"])
                or not any(row["tfda42"] == ref.row for row in page["results"])
                or not any(s.title == "TFDA export 42" for s in res.sources)
                or q.grid in res.model_dump_json()
            ):
                raise ValueError(f"Check candidate controls for row {ref.row}")
            count[page["resolution"]] += 1
            if same > 1:
                count["shared_digest_rows"] += 1
    return {"version": VERSION, "references": len(refs), **count}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graph", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(replay(args.graph, args.folder)), indent=2))
