"""Reconcile every r12 material with its exact TFDA 43 row and audit name/code collisions."""

import argparse
import asyncio
import csv
import io
import json
import zipfile
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.config import settings


def collisions(rows, key, other):
    index = defaultdict(set)
    for row in rows:
        index[row[key]].add(row[other])
    return {k: sorted(v) for k, v in sorted(index.items()) if len(v) > 1}


def material_row(product, name, material):
    plan = product.get("material_follow_up", {}).get(name, {})
    rows = [
        c for c in product["components"] if c["raw"]["成分代碼"] == material["code"]
    ]
    if (
        product["mapping"] != "mapped"
        or not rows
        or any(
            c["ingredient"] != name or c["mapping_status"] != "matched" for c in rows
        )
        or len({c["row"] for c in rows}) != len(rows)
        or material.get("target") is not None
        or "follow_up" in material
        or material["ddi_status"] != "not_assessed"
        or name in product["mechanisms"]
        or any(q["query"] == name for q in product["interaction_queries"])
        or plan.get("status") != "stop"
        or not plan.get("next_step")
    ):
        raise ValueError("Unbound material: " + product["permit"] + " " + name)
    return {
        "permit": product["permit"],
        "registry": [
            {
                "row": c["row"],
                "raw_name": c["raw"]["成分名稱"],
                "basis": c["raw"]["處方標示"],
            }
            for c in rows
        ],
        "reason": plan["reason"],
    }


def verify_export(source, digest, groups):
    raw = source.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError("Changed TFDA 43")
    expected = {
        (obs["permit"], g["code"]): obs["registry"]
        for g in groups
        for obs in g["observations"]
    }
    actual = defaultdict(list)
    with (
        zipfile.ZipFile(io.BytesIO(raw)) as z,
        io.TextIOWrapper(
            z.open("43_2.csv"), encoding="utf-8-sig", newline=""
        ) as stream,
    ):
        for number, row in enumerate(csv.DictReader(stream), 1):
            key = (row["許可證字號"], row["成分代碼"])
            if key in expected:
                actual[key].append(
                    {
                        "row": number,
                        "raw_name": row["成分名稱"],
                        "basis": row["處方標示"],
                    }
                )
    if actual != expected or len(expected) != 81:
        raise ValueError("Different TFDA 43 rows")


async def replay(graph, work, source):
    settings.tw_graph_path = str(graph.resolve())
    harness = PharmacyHarness()
    targets = work["target_followup"]
    exports = work["profile_followup"]["exports"]
    expected = {
        (g["name"], g["code"], g["scope"]): set(g["permits"])
        for g in targets["groups"]
        if g["kind"] == "material"
    }
    permits = sorted(set.union(*expected.values()))
    if (len(expected), len(permits), sum(map(len, expected.values()))) != (45, 49, 81):
        raise ValueError("Changed material cohort")
    seen = defaultdict(list)
    for permit in permits:
        reply = await harness.query(
            permit, sources=["tw-profile"], context={"interactor": "warfarin"}
        )
        data = reply.data["provider_results"]["tw-profile"]
        if (
            data["snapshot"] != targets["snapshot"]
            or data["profile_sha256"] != targets["profile_sha256"]
            or not set(exports.values()) <= {r.version for r in reply.sources}
        ):
            raise ValueError("Changed sources")
        (product,) = data["products"]
        if product["permit"] != permit or product["facts_truncated"]:
            raise ValueError("Changed product")
        if product["materials"].keys() != product.get("material_follow_up", {}).keys():
            raise ValueError("Different follow-up keys")
        for name, m in product["materials"].items():
            seen[name, m["code"], m["scope"]].append(material_row(product, name, m))
    if {k: {r["permit"] for r in v} for k, v in seen.items()} != expected:
        raise ValueError("Changed material keys")
    groups = [
        {"name": n, "code": c, "scope": s, "observations": rows}
        for (n, c, s), rows in sorted(seen.items())
    ]
    row_count = sum(len(obs["registry"]) for items in seen.values() for obs in items)
    verify_export(source, exports["43"], groups)
    if row_count != 94:
        raise ValueError("Changed source rows")
    return {
        "registry_rows": row_count,
        "snapshot": targets["snapshot"],
        "profile_sha256": targets["profile_sha256"],
        "cohort_sha256": targets["cohort_sha256"],
        "exports": exports,
        "permits": len(permits),
        "observations": sum(map(len, seen.values())),
        "codes_by_shared_name": collisions(groups, "name", "code"),
        "names_by_shared_code": collisions(groups, "code", "name"),
        "groups": groups,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("graph", "worklist", "source", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = asyncio.run(
        replay(args.graph, json.loads(args.worklist.read_bytes()), args.source)
    )
    with args.output.open("x") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(len(result["groups"]), "groups", result["observations"], "observations")
