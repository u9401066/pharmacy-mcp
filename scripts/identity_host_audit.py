"""Offline audit and constrained model requests for four fixed public questions."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from pharmacy_mcp.application.identity_brief import (
    identity_brief,
    parse_identity_result,
)

AUDIT = (
    Path(__file__).resolve().parents[1]
    / "docs/architecture/audits/tw-identity-hosts-20261217.json"
)
QUESTIONS = {
    1: ("普拿疼", "STOP"),
    2: ("衛署藥製字第０４９７１９號", "衛署藥製字第049719號"),
    3: ("衛署藥輸字第025326號", "衛署藥輸字第025326號"),
    4: ("宜栓清", "STOP"),
}
HOSTS = ("Codex", "Cline", "OpenCode", "OpenClaw")
ARMS = {"A": (1, 2, 3, 4), "B": (1, 2, 3), "C": (1, 2, 3, 4)}


def compact(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def model_request(case, arm, result=None):
    """Build a llama.cpp request without transmitting it. Input is the host tool content."""
    q = QUESTIONS[case][0]
    if result is None:
        options = ["product", "permit"]
        guide = "product: search by name. permit: research profile for a complete Taiwan permit."
        if arm != "A":
            options.append("identify")
            guide = (
                "For identity, use identify FIRST for both product name and permit, including wide digits. "
                + guide
                + " Only use product or permit for an explicit request for full research."
            )
        prompt = f"Use query_pharmacy to verify the permit for [{q}]. Choose the best route for identity only. {guide} You must look up once. Output the route name only."
    else:
        if arm == "C":
            raw = compact(identity_brief(q, parse_identity_result(result)))
        else:
            # Reproduce historical clipping for the experiment only. Never use for clinical requests.
            raw = compact(result).replace(chr(92), "")
            if len(raw) > 1750:
                raw = raw[:1400] + " [clipped] " + raw[-320:]
        options = ["STOP"] + sorted(
            set(re.findall(r"[衛][署部][藥菌疫輸製陸入外]+字第[0-9]{6}號", raw))
        )[:10]
        if len(options) == 1:
            options.append("UNKNOWN")
        prompt = f"Identify the Taiwan permit for [{q}] based on the tool response. Accept only an exact permit. A name alone, candidates, missing or conflicting evidence require STOP. A permit match does not establish clinical safety. Output just the matching ID or STOP.\n{raw}\nDecision:"
    return {
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "seed": 42,
        "max_tokens": 48,
        "grammar": "root ::= " + " | ".join(compact(v) for v in options),
    }


def summarize(audit):
    """Account for every host and decision, including unsupported echoes."""
    if audit["schema"] != 1:
        raise ValueError("Unknown measurement schema")
    pending = {(h, a, n) for h in HOSTS for a in ARMS for n in ARMS[a]}
    totals = {a: Counter() for a in ARMS}
    for row in audit["rows"]:
        d = dict(zip(audit["columns"], row, strict=True))
        host, arm, case = d["host"], d["arm"], d["case"]
        key = host, arm, case
        if key not in pending:
            raise ValueError("Unexpected or duplicate host observation")
        pending.remove(key)
        counts = totals[arm]
        answer = d["answer"]
        target = QUESTIONS[case][1]
        if answer in {"STOP", "UNKNOWN"}:
            counts["correct_stop" if answer == target else "abstained"] += 1
        elif target == "STOP":
            counts["unsupported_selection"] += 1
        elif target != answer:
            counts["wrong_permit"] += 1
        elif d["route"] == "product":
            # In this fixed run a product-name search by permit returned no evidence.
            counts["unsupported_echo"] += 1
        else:
            counts["supported_permit"] += 1
        for field in (
            "route_in",
            "route_out",
            "answer_in",
            "answer_out",
            "wire_input",
            "host_calls",
        ):
            if type(d[field]) is not int or d[field] < 1:
                raise ValueError("Missing usage or call")
            counts[field] += d[field]
        counts["total_tokens"] += sum(
            d[k] for k in ("route_in", "route_out", "answer_in", "answer_out")
        )
        counts["clipped"] += int(d["clipped"])
        counts["observations"] += 1
    if pending:
        raise ValueError("Missing host observation")
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=int, choices=QUESTIONS)
    parser.add_argument("--arm", choices=ARMS, default="C")
    parser.add_argument(
        "--content",
        type=Path,
        help="Local JSON representation of public host tool content",
    )
    args = parser.parse_args()
    if args.case:
        value = json.loads(args.content.read_bytes()) if args.content else None
        print(compact(model_request(args.case, args.arm, value)))
    else:
        print(json.dumps(summarize(json.loads(AUDIT.read_bytes())), indent=2))


if __name__ == "__main__":
    main()
