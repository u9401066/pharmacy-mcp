"""Recover locally saved PubMed Search MCP artifacts without repeating searches."""

import argparse
import asyncio
import hashlib
import json
import re
import runpy
from datetime import UTC, datetime
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
ROOT = M["ROOT"]
sha = M["sha"]
read = M["read"]
MARKER = "characters omitted from inline response."


def identify(inline):
    a = inline["artifact"]
    uid = a["artifact_id"]
    if (
        not re.fullmatch(r"[a-f0-9]{32}", uid)
        or a["tool"] != "get_fulltext"
        or a["primary_file"] != "fulltext.json"
        or MARKER not in inline["content"]
        or uid not in inline["content"]
    ):
        raise ValueError("Not a shortened full-text response")
    return uid


def verify(inline, recovered):
    identify(inline)
    if (
        recovered["success"] is not True
        or recovered["truncated"] is not False
        or recovered["offset"] != 0
        or recovered["next_offset"] is not None
        or recovered["artifact"] != inline["artifact"]
    ):
        raise ValueError("Incomplete or mismatched artifact")
    file = recovered["file"]
    raw = recovered["content"].encode()
    if (
        file["name"] != "fulltext.json"
        or file["size_bytes"] != len(raw)
        or inline["artifact"]["size_bytes"] != len(raw)
        or file["sha256"] != hashlib.sha256(raw).hexdigest()
    ):
        raise ValueError("Artifact checksum mismatch")
    document = json.loads(raw)
    if (
        any(document[k] != inline[k] for k in ("identifiers", "title", "tool"))
        or document["tool"] != "get_fulltext"
        or document["status"] != "complete"
        or document["fulltext_available"] is not True
        or not document["content"].strip()
        or MARKER in document["content"]
    ):
        raise ValueError("Changed report")
    return document


def capture_plan(cache, files=None):
    if files is None:
        files = []
        for path in sorted(cache.glob("*full-*.json")):
            obj = read(path)
            if (
                isinstance(obj, dict)
                and MARKER in str(obj.get("content", ""))
                and obj.get("artifact")
            ):
                files.append(path.name)
    groups = {}
    for name in files:
        if not re.fullmatch(r"(?:[a-z0-9]+-)?full-[0-9]+\.json", name):
            raise ValueError("Unexpected preview path")
        doc = read(cache / name)
        if not name.endswith("-" + doc["identifiers"]["pmid"] + ".json"):
            raise ValueError("Wrong PMID")
        items = groups.setdefault(identify(doc), [])
        if name in items:
            raise ValueError("Duplicate preview")
        items.append(name)
    return groups


async def retrieve(cache, plan, command):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async with (
        stdio_client(StdioServerParameters(command=command)) as streams,
        ClientSession(*streams) as session,
    ):
        await session.initialize()
        for uid, files in plan.items():
            target = cache / ("s56-read-" + uid + ".json")
            if target.exists():
                continue
            response = await session.call_tool(
                "read_session",
                {
                    "request": {
                        "action": "artifact",
                        "locator": {"kind": "artifact_id", "value": uid},
                        "artifact_file": "fulltext.json",
                    }
                },
            )
            raw = response.content[0].text
            for name in files:
                verify(read(cache / name), json.loads(raw))
            with target.open("x", encoding="utf-8") as dest:
                dest.write(raw)


def index(cache, sweep, plan):
    queue = read(sweep)
    paths = [ROOT / name for name in queue["receipts"]]
    if any(p.parent != ROOT or sha(p) != queue["receipts"][p.name] for p in paths):
        raise ValueError("Changed search receipts")
    articles, sources, conflicts, _ = M["pooled_articles"](paths, cache.parent)
    rows = {}
    total = 0
    for uid, files in plan.items():
        path = cache / ("s56-read-" + uid + ".json")
        recovered = read(path)
        previews = {}
        for name in files:
            inline = read(cache / name)
            document = verify(inline, recovered)
            previews[name] = {
                "sha256": sha(cache / name),
                "observed": datetime.fromtimestamp(
                    (cache / name).stat().st_mtime, UTC
                ).isoformat(),
            }
        pid = document["identifiers"]["pmid"]
        if pid in conflicts or pid not in articles or pid in rows:
            raise ValueError("Unverified or repeated paper version")
        (searches,) = sources[pid].values()
        rows[pid] = {
            "searches": sorted(searches),
            "previews": previews,
            "receipt_sha256": sha(path),
            "retrieved": datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(),
            "fulltext_file_sha256": recovered["file"]["sha256"],
            "content_sha256": hashlib.sha256(document["content"].encode()).hexdigest(),
            "characters": len(document["content"]),
        }
        total += len(files)
    return {
        "scope": "recovered_text_only",
        "credit": False,
        "clinical_transfer": False,
        "sweep_sha256": sha(sweep),
        "previews": total,
        "papers": dict(sorted(rows.items())),
    }


def replay(ledger, frozen):
    # Timestamps refer to the collection host. Copying files changes mtimes.
    for pid, row in ledger["papers"].items():
        old = frozen["papers"][pid]
        row["retrieved"] = old["retrieved"]
        for name, item in row["previews"].items():
            item["observed"] = old["previews"][name]["observed"]
    if ledger != frozen:
        raise ValueError("Changed local artifact receipt")
    return ledger


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("sweep", type=Path)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--preview",
        action="append",
        help="Select a captured preview by basename. Repeat to freeze only this batch.",
    )
    selection.add_argument(
        "--existing", type=Path, help="Limit replay to these frozen previews"
    )
    parser.add_argument(
        "--retrieve", action="store_true", help="Read missing local MCP artifacts"
    )
    parser.add_argument("--command", default="pubmed-search-mcp")
    args = parser.parse_args()
    files = (
        sorted(
            f for row in read(args.existing)["papers"].values() for f in row["previews"]
        )
        if args.existing
        else args.preview
    )
    plan = capture_plan(args.cache, files)
    if args.retrieve:
        asyncio.run(retrieve(args.cache, plan, args.command))
    ledger = index(args.cache, args.sweep, plan)
    if args.existing:
        replay(ledger, read(args.existing))
    print(json.dumps(ledger, indent=2))
