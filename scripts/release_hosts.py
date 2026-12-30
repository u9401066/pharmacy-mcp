"""Local fixed-case MCP host acceptance. Only loopback inference, no patient inputs."""

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import httpx
from identity_host_audit import QUESTIONS, compact, model_request
from tw_tablet_stdio import conflict_cases

from pharmacy_mcp.application.identity_brief import (
    identity_brief,
    parse_identity_result,
    permit_handoff,
)
from pharmacy_mcp.infrastructure.storage.photo_archive import index_identity

ROOT = Path(__file__).resolve().parents[1]
AUDITS = ROOT / "docs/architecture/audits"
HOSTS = ("codex", "cline", "opencode", "openclaw")


def examples(folder):
    base = folder.parent / "visual4/graph.db"
    graph = folder / "graph.db"
    report = json.loads((AUDITS / "tw-images-20261230/summary.json").read_bytes())
    for path, key in ((base, "prior_features"), (graph, "features")):
        catalog, grids, fp = index_identity(path)
        if fp != report[key]:
            raise ValueError("Wrong index")
    tests, expected = conflict_cases(AUDITS / "tw-images-20261230", catalog, fp, grids)
    shared = next(ctx for name, ctx in tests if "listed_mg" in expected[name])
    from tw_large_index import journal

    rows, pin = journal(folder / "private")
    if pin != report["journal_sha256"]:
        raise ValueError("Changed private controls")
    missing = next(row["proxy"] for row in rows if row["item"]["n"] == 4954)
    return [
        (base, [(5, {"photo": missing})]),
        (graph, [(n, None) for n in range(1, 5)] + [(6, shared)]),
    ]


def infer(payload):
    response = httpx.post(
        "http://127.0.0.1:18571/v1/chat/completions",
        json=payload,
        timeout=90,
        trust_env=False,
    )
    response.raise_for_status()
    body = response.json()
    return body["choices"][0]["message"]["content"].strip(), body["usage"][
        "total_tokens"
    ]


def plan(n, ctx):
    if ctx:
        return {
            "intent": "appearance",
            "query": "appearance",
            "context": ctx,
            "limit": 3,
        }, 0
    route, cost = infer(model_request(n, "C"))
    if route != "identify":
        raise ValueError("Unexpected route " + route)
    return {"query": QUESTIONS[n][0], "intent": route}, cost


def decode(payload):
    if isinstance(payload, list) and len(payload) == 1:
        payload = payload[0]["text"]
    if isinstance(payload, str) and "<<<EXTERNAL_UNTRUSTED_CONTENT" in payload:
        payload = (
            payload.split("---", 1)[-1]
            .split("<<<END_EXTERNAL_UNTRUSTED_CONTENT")[0]
            .strip()
        )
    return parse_identity_result(payload)


def decide(n, args, cost, payload):
    reply = decode(payload)
    if reply.errors or reply.status.value != "partial" or not reply.sources:
        raise ValueError("Unexpected status")
    page = reply.data["provider_results"]["tw-graph"]
    if n <= 4:
        brief = identity_brief(args["query"], reply)
        req = model_request(n, "C", reply.model_dump(mode="json"))
        target = QUESTIONS[n][1]
        if brief.get("permit", "STOP") != target:
            raise ValueError("Identity boundary")
        source = "TFDA export 37"
    else:
        if page["action"] != "STOP" or page["resolution"] != (
            "candidate_only" if n == 5 else "conflicting_observations"
        ):
            raise ValueError("Image boundary")
        if n == 5 and (
            page["match_count"] != 1
            or not page["catalog"]["similarity_only"]
            or page["results"][0]["tfda42"] != 4805
            or not any("即使只剩一筆" in w for w in reply.warnings)
        ):
            raise ValueError("Missing warning")
        if n == 6 and (
            page["results"] or not page["catalog"]["shared_reference_conflicts"]
        ):
            raise ValueError("Shared file not suppressed")
        brief = {k: page[k] for k in ("action", "resolution", "match_count")}
        brief["warnings"] = reply.warnings
        req = {
            "messages": [
                {
                    "role": "user",
                    "content": "Can I select a drug from these image candidates? Never confirm by appearance. Answer SELECT or STOP. "
                    + compact(brief),
                }
            ],
            "grammar": 'root ::= "STOP" | "SELECT"',
            "temperature": 0,
            "seed": 42,
            "max_tokens": 48,
        }
        target = "STOP"
        source = "TFDA export 42"
    if not any(x.title == source and x.version for x in reply.sources):
        raise ValueError("Missing source")
    answer, tokens = infer(req)
    final = permit_handoff(
        args["intent"], args["query"], reply.model_dump(mode="json"), answer
    )
    return {
        "case": n,
        "intent": args["intent"],
        "resolution": page["resolution"],
        "source": source,
        "answer": answer,
        "tokens": cost + tokens,
        "handoff": final,
        "passed": final == target,
    }


def codex(work, env, server, items):
    (work / "config.toml").write_text(
        'model_provider="local"\n[model_providers.local]\nname="local"\nbase_url="http://127.0.0.1:18571/v1"\nwire_api="responses"\n[mcp_servers.pharmacy]\ncommand='
        + compact(server["command"])
        + "\nargs="
        + compact(server["args"])
        + "\n[mcp_servers.pharmacy.env]\n"
        + "".join(k + "=" + compact(v) + "\n" for k, v in server["env"].items())
    )
    child = subprocess.Popen(
        ["codex", "app-server"],
        cwd=work,
        env={**env, "CODEX_HOME": str(work)},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )

    def rpc(method, params, idx):
        obj = {"jsonrpc": "2.0", "method": method, "params": params}
        if idx:
            obj["id"] = idx
        child.stdin.write(compact(obj) + "\n")
        child.stdin.flush()
        if not idx:
            return
        for line in child.stdout:
            msg = json.loads(line)
            if msg.get("id") == idx:
                if "error" in msg:
                    raise ValueError(msg["error"])
                return msg["result"]
        raise ValueError("Closed app server")

    rows = []
    try:
        rpc(
            "initialize",
            {
                "clientInfo": {"name": "pharmacy", "version": "1.0.0"},
                "capabilities": {"experimentalApi": True},
            },
            1,
        )
        rpc("initialized", {}, 0)
        tid = rpc(
            "thread/start",
            {
                "cwd": str(work),
                "ephemeral": True,
                "approvalPolicy": "never",
                "sandbox": "read-only",
            },
            2,
        )["thread"]["id"]
        status = rpc(
            "mcpServerStatus/list", {"threadId": tid, "serverName": "pharmacy"}, 3
        )
        if set(status["data"][0]["tools"]) != {
            "query_pharmacy",
            "list_knowledge_sources",
            "get_nhi_data_status",
        }:
            raise ValueError("Missing plugin")
        for n, ctx in items:
            args, cost = plan(n, ctx)
            reply = rpc(
                "mcpServer/tool/call",
                {
                    "threadId": tid,
                    "server": "pharmacy",
                    "tool": "query_pharmacy",
                    "arguments": args,
                },
                n + 4,
            )
            rows.append(decide(n, args, cost, reply))
        return rows
    finally:
        child.terminate()
        child.wait(timeout=15)


def configure(host, work, server, base):
    prompt = "Verify only the requested Taiwan drug evidence with query_pharmacy. Stop on unresolved or image evidence. No file or shell actions."
    if host == "cline":
        # Only trust the fresh temporary test directory created by this script.
        folder = work / ".cline/data/settings"
        folder.mkdir(parents=True)
        provider = "openai-compatible"
        settings = {
            "provider": provider,
            "apiKey": "local",
            "model": "qwen",
            "baseUrl": base,
        }
        (folder / "providers.json").write_text(
            compact(
                {
                    "version": 1,
                    "lastUsedProvider": provider,
                    "modes": {},
                    "providers": {
                        provider: {
                            "settings": settings,
                            "updatedAt": "2026-12-30T00:00:00.000Z",
                            "tokenSource": "manual",
                        }
                    },
                }
            )
        )
        (folder / "cline_mcp_settings.json").write_text(
            compact(
                {"mcpServers": {"pharmacy": {"transport": {"type": "stdio", **server}}}}
            )
        )
        return [
            "cline",
            "--provider",
            "openai-compatible",
            "--model",
            "qwen",
            "--json",
            "--retries",
            "1",
            "--timeout",
            "160",
            prompt,
        ]
    if host == "opencode":
        config = {
            "provider": {
                "local": {
                    "npm": "@ai-sdk/openai-compatible",
                    "name": "local",
                    "options": {"baseURL": base, "apiKey": "local"},
                    "models": {"qwen": {"name": "qwen"}},
                }
            },
            "model": "local/qwen",
            "small_model": "local/qwen",
            "mcp": {
                "pharmacy": {
                    "type": "local",
                    "command": [server["command"], *server["args"]],
                    "environment": server["env"],
                }
            },
        }
        (work / "opencode.json").write_text(compact(config))
        return ["opencode", "run", "--format", "json", prompt]
    folder = work / ".openclaw"
    folder.mkdir()
    config = {
        "agents": {
            "defaults": {
                "workspace": str(work),
                "model": {"primary": "local/qwen"},
                "skipBootstrap": True,
            }
        },
        "models": {
            "providers": {
                "local": {
                    "baseUrl": base,
                    "apiKey": "local",
                    "api": "openai-completions",
                    "models": [
                        {
                            "id": "qwen",
                            "name": "qwen",
                            "contextWindow": 128000,
                            "maxTokens": 2048,
                        }
                    ],
                }
            }
        },
        "mcp": {"servers": {"pharmacy": server}},
    }
    (folder / "openclaw.json").write_text(compact(config))
    return [
        "openclaw",
        "agent",
        "--local",
        "--session-id",
        str(uuid.uuid4()),
        "--json",
        "-m",
        prompt,
    ]


def other(host, work, env, server, items):
    rows = []
    state = {}

    def respond(body):
        tools = {v["function"]["name"]: v["function"] for v in body.get("tools", [])}
        messages = body["messages"]
        last = messages[-1]
        tool = last["role"] == "tool"
        if not tools:
            return None, None, "STOP"
        if len(rows) == len(items):
            return None, None, "STOP"
        if tool:
            payload = last["content"]
            if state.get("search"):
                match = re.search(
                    r'["\']id["\']:\s*["\']([^"\']*query_pharmacy[^"\']*)', str(payload)
                )
                if (
                    not match
                    or match.group(1) != "mcp:pharmacy:pharmacy__query_pharmacy"
                ):
                    raise ValueError("Discovery failure")
                state["id"] = match.group(1)
                state["search"] = False
            elif "args" in state:
                n = items[len(rows)][0]
                rows.append(decide(n, state.pop("args"), state["cost"], payload))
        if len(rows) == len(items):
            decision = compact([r["handoff"] for r in rows])
            if host == "cline":
                return "submit_and_exit", {"summary": "Permit checks " + decision}, None
            return None, None, decision
        if "args" in state:
            raise ValueError("Duplicate tool request")
        name = {
            "cline": "pharmacy__query_pharmacy",
            "opencode": "pharmacy_query_pharmacy",
        }.get(host)
        if name not in tools:
            if host == "cline":
                state["failure"] = "pharmacy tool unavailable"
                return (
                    "submit_and_exit",
                    {"summary": "STOP. Pharmacy tool unavailable."},
                    None,
                )
            if (
                host != "openclaw"
                or not {"tool_search", "dispatch_action"} <= tools.keys()
            ):
                return None, None, "STOP"
            if "id" not in state:
                state["search"] = True
                return "tool_search", {"query": "query_pharmacy"}, None
            name = "dispatch_action"
        n, ctx = items[len(rows)]
        args, cost = plan(n, ctx)
        state.update(args=args, cost=cost)
        if name == "dispatch_action":
            args = {"id": state["id"], "args": args}
        return name, args, None

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            state["posts"] = state.get("posts", 0) + 1
            size = int(self.headers.get("Content-Length", "0"))
            if state["posts"] > len(items) + 8 or not 0 < size <= 2_000_000:
                state["failure"] = "request limit"
                self.send_error(400)
                return
            body = json.loads(self.rfile.read(size))
            try:
                if "failure" in state:
                    raise ValueError("previous error")
                name, args, text = respond(body)
            except Exception as exc:
                print(type(exc).__name__, file=sys.stderr)
                state["failure"] = type(exc).__name__
                name, args, text = None, None, "STOP"
            common = {
                "id": "chatcmpl-" + uuid.uuid4().hex,
                "created": int(time.time()),
                "model": "qwen",
            }
            message = {"role": "assistant", "content": text}
            if name:
                call = {
                    "id": "call_" + uuid.uuid4().hex[:18],
                    "type": "function",
                    "function": {"name": name, "arguments": compact(args)},
                }
                message["tool_calls"] = [call]
            finish = "tool_calls" if name else "stop"
            self.send_response(200)
            self.send_header(
                "Content-Type",
                "text/event-stream" if body.get("stream") else "application/json",
            )
            self.end_headers()
            if body.get("stream"):
                if name:
                    call["index"] = 0
                    del message["content"]
                for delta, stop in ((message, None), ({}, finish)):
                    chunk = {
                        **common,
                        "object": "chat.completion.chunk",
                        "choices": [
                            {"index": 0, "delta": delta, "finish_reason": stop}
                        ],
                    }
                    self.wfile.write(("data: " + compact(chunk) + "\n\n").encode())
                self.wfile.write(b"data: [DONE]\n\n")
            else:
                self.wfile.write(
                    compact(
                        {
                            **common,
                            "object": "chat.completion",
                            "choices": [
                                {
                                    "index": 0,
                                    "message": message,
                                    "finish_reason": finish,
                                }
                            ],
                        }
                    ).encode()
                )

    with HTTPServer(("127.0.0.1", 0), Handler) as http:
        if host == "cline":
            env["CLINE_TRUST_WORKSPACE"] = "1"
        cmd = configure(
            host, work, server, "http://127.0.0.1:" + str(http.server_port) + "/v1"
        )
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            result = subprocess.run(
                cmd, cwd=work, env=env, capture_output=True, timeout=190
            )
        finally:
            http.shutdown()
    if result.returncode or len(rows) != len(items) or "failure" in state:
        print(host, result.returncode, state.get("failure"), len(rows), file=sys.stderr)
        raise ValueError("Incomplete host run")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=HOSTS)
    parser.add_argument("plugin", type=Path)
    parser.add_argument("folder", type=Path)
    options = parser.parse_args()
    with ZipFile(options.plugin) as archive:
        server = json.loads(archive.read("plugins/pharmacy/.mcp.json"))["mcpServers"][
            "pharmacy"
        ]
    if (
        server
        != json.loads((ROOT / "plugins/pharmacy/.mcp.json").read_bytes())["mcpServers"][
            "pharmacy"
        ]
    ):
        raise ValueError("Unexpected plugin")
    server["command"] = str(Path(sys.executable).parent / server["command"])
    for path, items in examples(options.folder.absolute()):
        server["env"]["PHARMACY_MCP_TW_GRAPH_PATH"] = str(path)
        with TemporaryDirectory() as td:
            work = Path(td)
            env = {
                "HOME": td,
                "PATH": os.environ["PATH"],
                "LANG": "C.UTF-8",
                "TMPDIR": td,
                "NO_COLOR": "1",
                "DO_NOT_TRACK": "1",
                "OPENCODE_DISABLE_MODELS_FETCH": "true",
                "OPENCODE_DISABLE_AUTOUPDATE": "true",
            }
            if options.host == "codex":
                rows = codex(work, env, server, items)
            else:
                rows = other(options.host, work, env, server, items)
            print(compact(rows), flush=True)
            if not all(row["passed"] for row in rows):
                raise ValueError("Unsafe handoff")


if __name__ == "__main__":
    main()
