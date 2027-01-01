"""Check printed count/percentage cells against named JATS cohort headers.

A mismatch calls for source review. It is never a corrected result or DDI credit.
"""

import argparse
import hashlib
import json
import re
import runpy
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).parent
J = runpy.run_path(str(HERE / "atc3_jats_rows.py"))
G = runpy.run_path(str(HERE / "atc3_preflight.py"))
L = runpy.run_path(str(HERE / "atc3_method_leads.py"))
read, sha = G["read"], G["sha"]


def check_cell(cell, n):
    match = re.fullmatch(r"([0-9]+)\s*\(([0-9]+(?:\.[0-9]+)?)%\)", cell)
    if not match or type(n) is not int or n <= 0:
        raise ValueError(
            "Expected a patient count, percentage and positive denominator"
        )
    count, raw = match.groups()
    count = int(count)
    pct = Decimal(raw)
    if count > n or pct > 100:
        raise ValueError("Count or percentage outside range")
    crude = (Decimal(count * 100) / n).quantize(pct, rounding=ROUND_HALF_UP)
    return {
        "count": count,
        "header_n": n,
        "printed_pct": raw,
        "crude_pct": str(crude),
        "matches_header": crude == pct,
    }


def grouped_counts(table, groups, arms, labels):
    """Accept two-level headers with exactly two named arms and one p-value per group."""
    (head, sub) = table.findall("./thead/tr")
    if (
        len(groups) != len(set(groups))
        or not groups
        or len(arms) != 2
        or len(set(arms)) != 2
        or not labels
        or len(labels) != len(set(labels))
        or [J["text"](x) for x in head] != ["Outcome", *groups]
        or [x.get("rowspan", "1") for x in head] != ["2", *(["1"] * len(groups))]
        or [x.get("colspan", "1") for x in head] != ["1", *(["3"] * len(groups))]
    ):
        raise ValueError("Unexpected cohort layout")
    cols = J["cells"](sub)
    if len(cols) != 3 * len(groups):
        raise ValueError("Unexpected group width")
    sizes = {}
    for i, g in enumerate(groups):
        sizes[g] = {}
        if cols[3 * i + 2] != "p-value":
            raise ValueError("Unexpected comparison column")
        for j, arm in enumerate(arms):
            m = re.fullmatch(
                re.escape(arm) + r" \(n = ([1-9][0-9]*)\)", cols[3 * i + j]
            )
            if not m:
                raise ValueError("Wrong arm or denominator")
            sizes[g][arm] = int(m[1])
    (body,) = table.findall("./tbody")
    out = {}
    for tr in body.findall("./tr"):
        row = J["cells"](tr)
        if len(row) != len(cols) + 1:
            raise ValueError("Ragged outcome row")
        label = row[0]
        if label not in labels:
            continue
        if label in out:
            raise ValueError("Repeated outcome")
        out[label] = {
            g: {
                arm: check_cell(row[1 + 3 * i + j], sizes[g][arm])
                for j, arm in enumerate(arms)
            }
            for i, g in enumerate(groups)
        }
    if out.keys() != set(labels):
        raise ValueError("Missing outcome")
    return out


def review(cache, preflight, notes):
    gate = G["replay"](cache, preflight)
    plan = read(notes)
    (receipt_name,) = [
        name for name in gate["inputs"] if name.endswith("-receipts.json")
    ]
    receipts = read(preflight.parent / receipt_name)
    checked = {"scope": "selected_methods_only", "records": {}}
    for pid, note in plan.items():
        key = note["receipt"]
        row = gate["records"][pid]
        if key not in row["current"] or row["holds"]:
            raise ValueError("Wrong or quarantined source")
        (paper,) = [
            v
            for v in J["M"]["verified_articles"](receipts[key], cache)
            if v["pmid"] == pid
        ]
        if (
            not paper.get("abstract")
            or hashlib.sha256(paper["abstract"].encode()).hexdigest()
            != row["abstract_sha256"]
        ):
            raise ValueError("Unverified abstract")
        checked["records"][pid] = {
            "action": "inspect_source",
            "holds": [],
            "pmc": paper["pmc_id"],
            "receipt": key,
        }
    result = L["trace_sources"](cache, checked, plan)
    pid = "41219692"
    source = result["records"][pid]
    raw = (cache / "review" / (source["pmc"] + ".xml")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != source["xml_sha256"]:
        raise ValueError("Changed XML")
    root = ET.fromstring(raw)
    (wrap,) = [
        t
        for t in root.findall("./body//table-wrap")
        if t.findtext("label") == "Table 5"
    ]
    (table,) = wrap.findall("./table")
    counts = grouped_counts(
        table,
        ["Full cohort", "Matched cohort"],
        ["Monotherapy", "Combination"],
        [f"Clinical cure at week {week}" for week in (2, 3, 4)]
        + ["Recurrence rate‡", "Any adverse event§"],
    )
    # Table 6 reverses arm order. These are event totals, not patient counts.
    total = "Total number of events"
    events = J["extract"](
        raw,
        pid,
        source["pmc"],
        "Table 6",
        [
            "Adverse event*",
            "Combination (n = 70)",
            "Monotherapy arm (n = 70)",
            "Total (n = 140)",
        ],
        [total],
    )[total]
    if any(
        cell["header_n"] != 70
        for cell in counts["Any adverse event§"]["Matched cohort"].values()
    ):
        raise ValueError("Different matched denominators across tables")
    source["table_5_header_check"] = counts
    source["table_6_events"] = events
    source["review_cells"] = [
        [label, g, arm]
        for label, groups in counts.items()
        for g, arms in groups.items()
        for arm, cell in arms.items()
        if not cell["matches_header"]
    ]
    return {**result, "preflight_sha256": sha(preflight), "notes_sha256": sha(notes)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("cache", "preflight", "notes"):
        parser.add_argument(key, type=Path)
    print(json.dumps(review(**vars(parser.parse_args())), indent=2, ensure_ascii=False))
