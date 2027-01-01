"""Replay independent response counts as a secondary check, never as clinical evidence."""

import argparse
import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

# A comparison must be explicitly reviewed. Do not infer arms from drug mentions.
RATIOS = re.compile(r"(?<![\d.])([0-9]+)/([0-9]+)\s*\(([0-9]+(?:\.\d+)?)%\)")
WORDS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
    "twenty",
]
COUNTS = re.compile(
    r"control \(n=(?P<n1>\d+)\) and an experimental group \(n=(?P<n2>\d+)\)"
    r".{1,500}?\.\s*(?P<a>[A-Za-z]+|\d+) cases \((?P<p1>\d+\.\d+)%\) responded in the control and "
    r"(?P<b>\d+) \((?P<p2>\d+\.\d+)% ?\) in the experimental group"
)


def fisher(a, n, b, m):
    """Two-sided exact test with fixed margins and probability ordering."""
    if any(type(i) is not int for i in (a, n, b, m)) or not (
        0 <= a <= n and 0 <= b <= m and n > 0 and m > 0 and 0 < a + b < n + m
    ):
        raise ValueError("Invalid or uninformative response table")
    events = a + b
    observed = math.comb(n, a) * math.comb(m, b)
    total = 0
    for i in range(max(0, events - m), min(n, events) + 1):
        weight = math.comb(n, i) * math.comb(m, events - i)
        if weight <= observed:
            total += weight
    return total / math.comb(n + m, events)


def extract(text, plan):
    """Require observed counts and published percentages to agree at printed precision."""
    if plan["design"] != "independent_parallel_response":
        raise ValueError("Not an independent binary response")
    if plan["format"] == "ratios":
        matches = list(RATIOS.finditer(text))
        if len(matches) != 2:
            raise ValueError("Expected two explicit response ratios")
        fields = [match.groups() for match in matches]
    elif plan["format"] == "control_response":
        matches = list(COUNTS.finditer(text))
        if len(matches) != 1:
            raise ValueError("Ambiguous response counts")
        marker = matches[0]
        word = marker["a"].lower()
        first = WORDS.index(word) if word in WORDS else int(word)
        fields = [
            (str(first), marker["n1"], marker["p1"]),
            (marker["b"], marker["n2"], marker["p2"]),
        ]
    else:
        raise ValueError("Unsupported response format")
    arms = []
    for label, (raw, n, pct) in zip(plan["arms"], fields, strict=True):
        events, size = int(raw), int(n)
        scale = 10 ** len(pct.partition(".")[2])
        if (
            not size
            or 2 * abs(100 * events * scale - int(pct.replace(".", "")) * size) > size
        ):
            raise ValueError("Counts do not reproduce the printed percentage")
        arms.append({"label": label, "events": events, "n": size, "percent": pct})
    if (
        sum(arm["n"] for arm in arms) != plan["analyzed_n"]
        or len(set(plan["arms"])) != 2
    ):
        raise ValueError("Check analysis denominators")
    p = fisher(arms[0]["events"], arms[0]["n"], arms[1]["events"], arms[1]["n"])
    # Only compare a claim adjacent to this endpoint. Ignore later time-to-event tests.
    tail = text[matches[-1].end() :].lstrip()
    reported = plan["reported"]
    if reported == "lt_0.05" and not tail.startswith(
        ", with statistically significant difference between the two groups (P<0.05)"
    ):
        raise ValueError("Missing significance statement for response")
    if reported == "NS" and "(P = NS)" not in tail.split(".", 1)[0]:
        raise ValueError("Missing nonsignificance statement for response")
    if reported == "not_reported" and not tail.startswith("."):
        raise ValueError("Check adjacent response claim")
    if reported not in ("lt_0.05", "NS", "not_reported"):
        raise ValueError("Unknown significance statement")
    return {
        "arms": arms,
        "spans": [list(match.span()) for match in matches],
        "reported": reported,
        "fisher_two_sided": round(p, 9),
        "review": "no_numeric_claim"
        if reported == "not_reported"
        else "check_analysis"
        if (p < 0.05) != (reported == "lt_0.05")
        else "same_side_at_0.05",
    }


def pearson(a, n, b, m, reported):
    """Independent 2x2 table, uncorrected Pearson, one degree of freedom."""
    if (
        not re.fullmatch(r"(?:0\.\d+|1\.0+)", reported)
        or any(type(v) is not int for v in (a, n, b, m))
        or not (0 <= a <= n and 0 <= b <= m and n > 0 and m > 0)
    ):
        raise ValueError("Invalid count or published P value")
    total = n + m
    events = a + b
    if min(n, m) * min(events, total - events) < 5 * total:
        raise ValueError("Expected count below five")
    chi2 = total * (a * m - b * n) ** 2 / (n * m * events * (total - events))
    p = math.erfc(math.sqrt(chi2 / 2))
    digits = len(reported.partition(".")[2])
    return {
        "reported": reported,
        "pearson_chi2": round(chi2, 9),
        "uncorrected_p": round(p, 9),
        "review": "same_printed_precision"
        if f"{p:.{digits}f}" == reported
        else "check_analysis",
    }


def binary_table(cache, pid, pmc, entry):
    """Replay reviewed JATS rows only, preserving the paper's precision and arm order."""
    if not re.fullmatch(r"PMC[1-9][0-9]*", pmc or "") or entry["pmc"] != pmc:
        raise ValueError("Wrong full text")
    raw = (cache / "review" / (pmc + ".xml")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry["xml_sha256"]:
        raise ValueError("Changed full text")
    doc = ET.fromstring(raw)
    for key, value in (("pmid", pid), ("pmcid", pmc)):
        identity = doc.findall(f"./front/article-meta/article-id[@pub-id-type='{key}']")
        if len(identity) != 1 or identity[0].text != value:
            raise ValueError("Wrong article")
    (table,) = [
        tab
        for tab in doc.findall("./body//table-wrap")
        if tab.findtext("label") == entry["table"]
    ]
    rows = [
        [" ".join("".join(cell.itertext()).split()) for cell in tr]
        for tr in table.findall(".//tr")
    ]
    if (
        len(entry["arms"]) != 2
        or len(set(entry["arms"])) != 2
        or not entry["rows"]
        or rows[0][1:3] != entry["arms"]
        or entry["test_note"] not in " ".join(" ".join(table.itertext()).split())
    ):
        raise ValueError("Check trial arms and test note")
    sizes = [
        int(re.search(r"\(n=(\d+)\)$", label)[1])
        for label in entry["arms"]
        if re.search(r"\(n=(\d+)\)$", label)
    ]
    if len(sizes) != 2 or sum(sizes) != entry["analyzed_n"]:
        raise ValueError("Changed analysis denominator")
    checks = {}
    for label in entry["rows"]:
        (row,) = [r for r in rows if r and r[0] == label]
        if label in checks or not re.fullmatch(r"[01]\.\d+\*{3}", row[3]):
            raise ValueError("Repeated endpoint or changed test marker")
        counts = []
        for cell, size in zip(row[1:3], sizes, strict=True):
            match = re.fullmatch(r"(\d+) \((\d+)%\)", cell)
            if not match or 100 * int(match[1]) != size * int(match[2]):
                raise ValueError("Check printed percentages")
            counts.append(int(match[1]))
        checks[label] = {
            "events": counts,
            **pearson(counts[0], sizes[0], counts[1], sizes[1], row[3][:-3]),
        }
    return {
        "pmc": pmc,
        "table": entry["table"],
        "xml_sha256": entry["xml_sha256"],
        "arms": entry["arms"],
        "checks": checks,
    }


def audit(cache, gate, plan):
    if gate["scope"] != "preflight_only" or gate["credit"] or not plan:
        raise ValueError("Missing preflight")
    pages = {}
    results = {}
    for pid, entry in sorted(plan.items()):
        key = entry["receipt"]
        row = gate["records"][pid]
        if (
            not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", key)
            or row["holds"]
            or key not in row["current"]
            or not entry["limit"].strip()
            or not entry["next_step"].strip()
        ):
            raise ValueError("Unverified or held response")
        if key not in pages:
            raw = (cache / "hits" / (key + ".json")).read_bytes()
            if hashlib.sha256(raw).hexdigest() != gate["current_sha256"][key]:
                raise ValueError("Changed receipt")
            pages[key] = json.loads(raw)["items"]
        (paper,) = [item for item in pages[key] if item["pmid"] == pid]
        text = paper.get("abstract")
        if (
            not text
            or hashlib.sha256(text.encode()).hexdigest() != row["abstract_sha256"]
        ):
            raise ValueError("Changed abstract")
        if entry["design"] == "independent_pearson_table":
            finding = binary_table(cache, pid, paper["pmc_id"], entry)
        elif entry["design"] == "stop":
            if text.count(entry["marker"]) != 1:
                raise ValueError("Changed stop reason")
            finding = {"review": "hold", "marker_offset": text.index(entry["marker"])}
        else:
            finding = extract(text, entry)
        results[pid] = {
            "receipt": key,
            "abstract_sha256": row["abstract_sha256"],
            "endpoint": entry["endpoint"],
            "limit": entry["limit"],
            "next_step": entry["next_step"],
            **finding,
        }
    return {
        "scope": "response_count_check_only",
        "credit": False,
        "clinical_transfer": False,
        "through": gate["through"],
        "records": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "preflight", "plan"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            audit(
                args.cache,
                json.loads(args.preflight.read_bytes()),
                json.loads(args.plan.read_bytes()),
            ),
            indent=2,
            ensure_ascii=False,
        )
    )
