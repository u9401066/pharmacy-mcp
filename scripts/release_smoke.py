"""Exercise the installed wheel and its paired plugin without using the checkout."""

import argparse
import asyncio
import hashlib
import json
import platform
import sys
from importlib.metadata import version
from pathlib import Path
from zipfile import ZipFile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import __version__ as pillow

from pharmacy_mcp.application.identity_brief import identity_brief
from pharmacy_mcp.domain.models.response import QueryResponse


def installed(config, graph):
    config["env"]["PHARMACY_MCP_TW_GRAPH_PATH"] = str(graph.absolute())
    config["command"] = str(Path(sys.executable).parent / config["command"])
    return config


async def run(plugin, graph):
    with ZipFile(plugin) as archive:
        config = json.loads(archive.read("plugins/pharmacy/.mcp.json"))["mcpServers"][
            "pharmacy"
        ]
        manifest = json.loads(
            archive.read("plugins/pharmacy/.codex-plugin/plugin.json")
        )
    config_path = Path(__file__).resolve().parents[1] / "plugins/pharmacy/.mcp.json"
    if config != json.loads(config_path.read_bytes())["mcpServers"]["pharmacy"]:
        raise ValueError("Unexpected plugin configuration")
    app = version("pharmacy-mcp")
    if manifest["version"].replace("-rc.", "rc") != app:
        raise ValueError("Plugin version mismatch")
    info = {
        "python": platform.python_version(),
        "app": app,
        "evidence": version("pharmacy-mcp-evidence"),
        "pillow": pillow,
        "plugin": manifest["version"],
    }
    async with (
        stdio_client(StdioServerParameters(**installed(config, graph))) as (
            reader,
            writer,
        ),
        ClientSession(reader, writer) as session,
    ):
        await session.initialize()
        tools = (await session.list_tools()).tools
        schemas = {t.name: [t.inputSchema, t.outputSchema] for t in tools}
        if (
            sorted(schemas)
            != ["get_nhi_data_status", "list_knowledge_sources", "query_pharmacy"]
            or len(tools) != 3
        ):
            raise ValueError("Unexpected tools")
        info["schemas"] = hashlib.sha256(
            json.dumps(schemas, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

        frozen = json.loads(
            (Path(__file__).resolve().parents[1] / "agent-contract.json").read_bytes()
        )["core_1_0"]
        if info["schemas"] != frozen["tool_schemas_sha256"]:
            raise ValueError("Frozen schema changed")

        async def query(**args):
            reply = await session.call_tool("query_pharmacy", args)
            if (
                reply.isError
                or json.loads(reply.content[0].text) != reply.structuredContent
            ):
                raise ValueError("Inconsistent payload")
            return QueryResponse.model_validate(reply.structuredContent)

        missing = await query(query="x")
        if (
            not missing.errors
            or missing.errors[0].code != "missing_query_route"
            or missing.data["providers_queried"]
        ):
            raise ValueError("Missing route was allowed")
        pair = await query(
            query="simvastatin",
            sources=["ddi-evidence"],
            context={"partner": "boceprevir"},
        )
        if pair.status.value != "partial" or pair.errors or len(pair.sources) != 4:
            raise ValueError("Missing evidence boundary")
        info["ddi_sources"] = len(pair.sources)
        for name, action in (
            ("普拿疼", "STOP"),
            ("衛署藥製字第０４９７１９號", "report_permit_only"),
            ("普拿疼zzz", "STOP"),
        ):
            brief = identity_brief(name, await query(query=name, intent="identify"))
            if brief["action"] != action or (
                action == "report_permit_only"
                and brief["permit"] != "衛署藥製字第049719號"
            ):
                raise ValueError("Unexpected identity decision")
            info["snapshot"] = brief["snapshot"]
        result = await query(
            query="appearance",
            intent="appearance",
            context={"imprint": "C75", "reverse": "A100"},
        )
        if (
            result.errors
            or result.data["provider_results"]["tw-graph"]["action"] != "STOP"
        ):
            raise ValueError("Unsafe appearance")
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plugin", type=Path)
    parser.add_argument("graph", type=Path)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(run(args.plugin, args.graph))))
