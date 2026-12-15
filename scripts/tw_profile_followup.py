"""Reconcile stopped agent responses against the private fixed-cohort follow-up list."""

import argparse
import asyncio
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.config import settings


def verify_plan(product, gap, pending):
    plan = product.get("follow_up")
    if (
        product["permit"] != gap["permit"]
        or product["mapping"] != gap["mapping"]
        or product["mapping"] == "mapped"
        or product["interaction_queries"]
        or product["mechanisms"]
        or pending["stop_reasons"] != gap["stop_reasons"]
        or not pending["actions"]
        or plan
        != {
            "status": "stop",
            "actions": pending["actions"],
            "unresolved_rows": gap["unresolved"],
            "stop_reasons": gap["stop_reasons"],
        }
    ):
        raise ValueError(f"Check follow-up for {gap['permit']}")


def check_documents(case, versions, captures):
    if case["status"] != "stop" or case["resolved_value"] is not None:
        raise ValueError("Unexpected resolution")
    for i, doc in enumerate(case["documents"]):
        if doc["sha256"] not in versions:
            raise ValueError("Uncited document")
        if captures is not None:
            suffix = "insert0" if not i else f"box{i - 1}"
            path = captures / (case["permit"][-7:-1] + "-" + suffix + ".pdf")
            raw = path.read_bytes()
            if not raw.startswith(b"%PDF-") or sha256(raw).hexdigest() != doc["sha256"]:
                raise ValueError("Changed capture: " + path.name)


async def replay(graph, worklist, captures=None):
    settings.tw_graph_path = str(graph.resolve())
    harness = PharmacyHarness()
    work = worklist["profile_followup"]
    gaps = {g["permit"]: g for g in worklist["profile"]}
    pending = {g["permit"]: g for g in work["pending"]}
    if not (
        len(gaps)
        == len(pending)
        == len(worklist["profile"])
        == len(work["pending"])
        == 171
        and gaps.keys() == pending.keys()
        and work["cohort_sha256"]
        == "f5c7998bb903eedfd94ec9b1ba5f38db78d385947852f7efcb43cd8c218ea4da"
    ):
        raise ValueError("Different stopped cohort")
    summaries = []
    cases = {}
    groups = Counter()
    counts = Counter()
    for permit, gap in gaps.items():
        reply = await harness.query(
            permit, sources=["tw-profile"], context={"interactor": "warfarin"}
        )
        data = reply.data["provider_results"]["tw-profile"]
        if (
            reply.status != "partial"
            or data["ddi"]
            or data["snapshot"] != work["snapshot"]
            or data["profile_sha256"] != work["profile_sha256"]
            or not set(work["exports"].values()) <= {r.version for r in reply.sources}
        ):
            raise ValueError("Changed follow-up source: " + permit)
        (product,) = data["products"]
        verify_plan(product, gap, pending[permit])
        if case := product.get("package_conflict"):
            if case["permit"] != permit:
                raise ValueError("Packaging permit mismatch")
            check_documents(case, {r.version for r in reply.sources}, captures)
            cases[permit] = len(case["documents"])
        steps = product["follow_up"]["actions"]
        groups[len(steps)] += 1
        counts[product["mapping"]] += 1
        summaries.append([permit, product["follow_up"]])
    if cases != {
        "內衛藥製字第014467號": 4,
        "衛署藥製字第013134號": 2,
        "衛署藥製字第016367號": 2,
    }:
        raise ValueError("Different packaging cases")
    return {
        "package_documents": cases,
        "snapshot": work["snapshot"],
        "cohort_sha256": work["cohort_sha256"],
        "profile_sha256": work["profile_sha256"],
        "checked": len(summaries),
        "mapping": counts,
        "actions": sum(k * v for k, v in groups.items()),
        "actions_per_permit": dict(sorted(groups.items())),
        "plan_sha256": sha256(
            json.dumps(sorted(summaries), ensure_ascii=False, sort_keys=True).encode()
        ).hexdigest(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("graph", "worklist", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--captures", type=Path, help="Also check the eight private TFDA PDFs"
    )
    args = parser.parse_args()
    report = asyncio.run(
        replay(args.graph, json.loads(args.worklist.read_bytes()), args.captures)
    )
    with args.output.open("x") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(report["checked"], "stops,", report["actions"], "actions")
