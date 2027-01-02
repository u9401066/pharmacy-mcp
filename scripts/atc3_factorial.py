"""Reconcile a complete factorial table without reconstructing ambiguous arm names."""

import argparse
import json
import re
import runpy
from itertools import combinations
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_method_leads.py")))
read, sha = M["read"], M["sha"]


def reconcile(rows, factors, totals):
    """Require every subset, including placebo, once. Counts refer to one endpoint."""
    if (
        not 2 <= len(factors) <= 8
        or len(set(factors)) != len(factors)
        or "placebo" in factors
    ):
        raise ValueError("Invalid factors")
    expected = {
        frozenset(s) for i in range(len(factors) + 1) for s in combinations(factors, i)
    }
    arms = {}
    for label, allocated, excluded, analyzed in rows:
        parts = [] if label == "placebo" else label.split("/")
        key = frozenset(parts)
        if key not in expected or len(key) != len(parts):
            raise ValueError("Repeated or unexpected arm")
        expected.remove(key)
        if (
            any(type(n) is not int or n < 0 for n in (allocated, excluded, analyzed))
            or allocated != excluded + analyzed
        ):
            raise ValueError("Inconsistent arm denominator")
        arms[label] = [allocated, excluded, analyzed]
    if expected or [sum(col) for col in zip(*arms.values(), strict=True)] != totals:
        raise ValueError("Incomplete table or inconsistent totals")
    return arms


def extract(table, factors):
    rows = []
    for tr in table.findall(".//tr"):
        cells = [" ".join(" ".join(cell.itertext()).split()) for cell in tr]
        if len(cells) != 6:
            raise ValueError("Unexpected table width")
        rows.append(cells)
    header = rows.pop(0)
    totals = []
    for prefix, cell in zip(
        ("Allocated", "Excluded", "Analyzed"), header[1:4], strict=True
    ):
        if not cell.startswith(prefix) or not (
            m := re.search(r"\bn = ([0-9]+)\b", cell)
        ):
            raise ValueError("Unverified column")
        totals.append(int(m[1]))
    values = []
    for label, a, e, b, _, _ in rows:
        if not (m := re.fullmatch(r"([0-9]+) \([0-9]+%\)", e)):
            raise ValueError("Unverified exclusions")
        values.append((label, int(a), int(m[1]), int(b)))
    return {
        "allocated_excluded_analyzed": totals,
        "arms": reconcile(values, factors, totals),
    }


def audit(cache, directory):
    pid = "28052111"
    sources = directory / "u70-sources.json"
    record = read(sources)["records"][pid]
    f = cache / "u70/review" / (record["pmc"] + ".xml")
    if sha(f) != record["xml_sha256"]:
        raise ValueError("Changed full text")
    paper = M["_article"](f.read_bytes(), pid, record["pmc"])
    (table,) = [
        t
        for t in paper.findall("./body//table-wrap")
        if t.findtext("label") == "Table 4"
    ]
    result = extract(table, ["doxylamine", "pyridoxine", "dicyclomine"])
    method = " ".join(
        " ".join(paper.findall("./body//p")[10].itertext()).lower().split()
    )
    salts = sorted(set(re.findall(r"\bpyridoxine (hydrochloride|succinate)\b", method)))
    receipt = read(directory / "u70-receipts.json")[record["receipt"]]
    (item,) = [
        x for x in M["T"]["verified_articles"](receipt, cache) if x["pmid"] == pid
    ]
    passage = item["abstract"].split("eight arms: ")[1].split(". Each patient")[0]
    labels = passage.replace(" and ", ", ").split(", ")
    if len(labels) != 8 or len(salts) != 2:
        raise ValueError("Recheck intervention text")
    return {
        "scope": "factorial_arm_review",
        "credit": False,
        "clinical_transfer": False,
        "pmid": pid,
        "sources_sha256": sha(sources),
        "receipt_sha256": receipt["sha256"],
        "table": "Table 4",
        "comparison": "each_arm_vs_placebo",
        **result,
        "abstract_only_spellings": sorted(set(labels) - result["arms"].keys()),
        "table_only_spellings": sorted(result["arms"].keys() - set(labels)),
        "pyridoxine_salt_mentions": salts,
        "state": "hold_identity",
        "next_step": record["next_step"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("directory", type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2, ensure_ascii=False))
