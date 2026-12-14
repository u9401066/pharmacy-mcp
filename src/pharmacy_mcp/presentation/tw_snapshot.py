"""Operator-only offline dataset preparation, never exposed to tool arguments."""

import argparse
import json
import sys
import textwrap
from contextlib import closing
from pathlib import Path

from pharmacy_mcp.domain.models.tw_facts import LabelCandidate
from pharmacy_mcp.domain.models.tw_graph import GraphFilters
from pharmacy_mcp.infrastructure.storage.nhi_index import NHIIndex
from pharmacy_mcp.infrastructure.storage.tw_facts import (
    coverage_rows,
    coverage_summary,
    export_indications,
)
from pharmacy_mcp.infrastructure.storage.tw_graph import (
    build_graph,
    connect,
    diff_graph,
    export_events,
    fetch_sources,
    metadata,
    organization_coverage,
    query_graph,
)
from pharmacy_mcp.infrastructure.storage.tw_label_html import verify_html


def render_dot(path: Path, permit: str) -> str:
    """Graphviz source for a single permit, grouping identical projected facts."""
    data = query_graph(path, permit, GraphFilters(), 1)
    if not data["results"]:
        raise ValueError("Permit not found in this snapshot")
    result = data["results"][0]
    if result["edges_truncated"]:
        raise ValueError("Too many rows for a complete diagram")
    fields = {
        36: ("藥證紀錄", ["中文品名", "註銷狀態", "註銷日期", "註銷理由"]),
        37: ("未註銷清單", ["英文品名"]),
        39: ("文件索引", ["insert_urls", "box_urls"]),
        43: ("處方成分", ["成分名稱", "成分代碼"]),
        41: ("ATC", ["代碼", "主或次項"]),
        42: ("外觀紀錄", ["形狀", "顏色", "刻痕", "標註一", "標註二"]),
        34: ("回收公告", ["日期", "產品", "回收分級", "批號"]),
        104: ("供應公告 · 有替代品", ["公告更新時間", "供應狀態"]),
        105: ("供應公告 · 無替代品", ["公告更新時間", "供應狀態"]),
        106: ("解除短缺公告", ["公告更新時間", "供應狀態"]),
    }

    def quote(label: str) -> str:
        return json.dumps(label, ensure_ascii=False)

    lines = [
        "digraph evidence {",
        'graph [rankdir=LR, bgcolor="#F7F9FC", pad=0.4, nodesep=0.16, ranksep=0.70, fontname="Noto Sans CJK TC", fontcolor="#425775", fontsize=11];',
        'node [shape=box, style="rounded,filled", margin="0.24,0.13", fontname="Noto Sans CJK TC", fontsize=13, color="#BED0DE", fillcolor="white", fontcolor="#143854"];',
        'edge [color="#7797AD", arrowsize=0.65];',
        "label="
        + quote(
            "TFDA  ·  "
            + data["snapshot"][:12]
            + "   |   同一顯示內容合併呈現，公告摘要不代表當前供貨狀態"
        ),
        'permit [fillcolor="#0C425B",fontcolor="white",fontsize=16,label='
        + quote(result["permit"])
        + "];",
    ]
    seen = set()
    for i, edge in enumerate(result["edges"]):
        source = edge["source"]
        title, keys = fields[source]
        values = edge["attributes"]
        parts = [f"{title}  ·  TFDA {source}"]
        for key in keys:
            if source == 39:
                category = "仿單" if key == "insert_urls" else "外盒"
                parts.append(f"{category}連結 {len(values[key])} 筆")
                continue
            val = " ".join(values.get(key, "").split())
            if val:
                if key == "供應狀態":
                    val = val.split("。")[0].removeprefix("1.")
                    if "，" in val and len(val.split("，")[0]) >= 12:
                        val = val.split("，")[0] + "…"
                short = val[:65] + "…" if len(val) > 65 else val
                parts.extend(textwrap.wrap(short, width=32))
        if source in {34, 36, 37}:
            for role in (
                "申請商統一編號",
                "申請商名稱",
                "製造商名稱",
                "製程",
                "許可證持有者",
            ):
                if values.get(role):
                    parts.extend(textwrap.wrap(f"{role} · {values[role]}", width=32))
        label = quote("\n".join(parts))
        if label in seen:
            continue
        seen.add(label)
        color = (
            "#FFEAC8"
            if source in (34, 104, 105, 106)
            else "#DFF4ED"
            if source == 43
            else "white"
        )
        lines.append(f'n{i} [fillcolor="{color}",label={label}]; permit -> n{i};')
    return "\n".join([*lines, "}"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    tasks = parser.add_subparsers(dest="operation", required=True)
    fetch = tasks.add_parser("fetch")
    fetch.add_argument("source", type=Path)
    fetch.add_argument(
        "--quarantine",
        action="store_true",
        help="Keep truncated ZIP inputs in a separate folder for explicit reconciliation",
    )
    diagram = tasks.add_parser("dot")
    diagram.add_argument("source", type=Path)
    diagram.add_argument("permit")
    tasks.add_parser("fact-schema")
    check = tasks.add_parser("verify-html")
    check.add_argument("html", type=Path)
    check.add_argument("facts", type=Path)
    for operation in ("coverage", "indications", "audit"):
        tasks.add_parser(operation).add_argument("source", type=Path)
    for operation in ("build", "nhi", "diff", "events"):
        command = tasks.add_parser(operation)
        command.add_argument("source", type=Path)
        if operation == "build":
            command.add_argument("--facts", type=Path)
        if operation != "events":
            command.add_argument("target", type=Path)
    args = parser.parse_args()
    if args.operation == "verify-html":
        print(json.dumps(verify_html(args.html, args.facts)))
    elif args.operation == "fact-schema":
        print(json.dumps(LabelCandidate.model_json_schema(), indent=2))
    elif args.operation in ("coverage", "indications", "audit"):
        with closing(connect(args.source)) as db:
            info = metadata(db)
            if "facts" not in info:
                parser.error("Build a graph with a fact index first")
            if args.operation == "audit":
                report = coverage_summary(db, info)
                if info.get("organizations"):
                    report["organization_observations"] = organization_coverage(db)
                print(json.dumps(report, ensure_ascii=False, indent=2))
            elif args.operation == "coverage":
                for row in coverage_rows(db):
                    print(json.dumps(row, ensure_ascii=False))
            else:
                export_indications(db, sys.stdout)
    elif args.operation == "fetch":
        fetch_sources(args.source, quarantine=args.quarantine)
    elif args.operation == "dot":
        print(render_dot(args.source, args.permit))
    elif args.operation == "build":
        print(json.dumps(build_graph(args.source, args.target, facts=args.facts)))
    elif args.operation == "diff":
        diff_graph(args.source, args.target, sys.stdout)
    elif args.operation == "events":
        export_events(args.source, sys.stdout)
    else:
        index = NHIIndex(args.target, auto_download=False)
        if args.target.exists():
            parser.error("Choose a new NHI snapshot path")
        index.build_from_csv(args.source, replace=False)
        print(json.dumps(index.status()))


if __name__ == "__main__":
    main()
