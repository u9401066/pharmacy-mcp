"""Replay simple JATS table rows by name. Keep disagreements with prose visible."""

import argparse
import hashlib
import json
import re
import runpy
from pathlib import Path
from xml.etree import ElementTree as ET

M = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
DATA = M["ROOT"]


def text(element):
    return " ".join("".join(element.itertext()).split())


def cells(row):
    if any(
        c.tag not in {"th", "td"}
        or c.get("colspan", "1") != "1"
        or c.get("rowspan", "1") != "1"
        for c in row
    ):
        raise ValueError("Ambiguous cell span")
    return [text(c) for c in row]


def extract(raw, pmid, pmc, label, headers, labels):
    article = ET.fromstring(raw)
    for kind, expected in [("pmid", pmid), ("pmcid", pmc)]:
        (node,) = article.findall(
            f"./front/article-meta/article-id[@pub-id-type='{kind}']"
        )
        if article.tag != "article" or node.text != expected:
            raise ValueError("Mismatched full text")
    (table,) = [
        t for t in article.findall("./body//table-wrap") if t.findtext("label") == label
    ]
    (element,) = table.findall("./table")
    (head,) = element.findall("./thead/tr")
    if cells(head) != headers or len(set(headers)) != len(headers):
        raise ValueError("Changed or ambiguous comparison columns")
    (body,) = element.findall("./tbody")
    rows = {}
    for r in body.findall("./tr"):
        values = cells(r)
        if len(values) != len(headers) or not all(values) or values[0] in rows:
            raise ValueError("Ambiguous table row")
        rows[values[0]] = dict(zip(headers[1:], values[1:], strict=True))
    if not set(labels) <= rows.keys():
        raise ValueError("Missing requested outcome")
    return {k: rows[k] for k in labels}


def original(cache, code, pid, pmc, table, columns, rows):
    source = M["read"](DATA / (code.split("-")[0] + "-receipts.json"))[code]
    (item,) = [a for a in M["verified_articles"](source, cache) if a["pmid"] == pid]
    if item["pmc_id"] != pmc:
        raise ValueError("Publication mismatch")
    raw = (cache / "review" / (pmc + ".xml")).read_bytes()
    result = extract(raw, pid, pmc, table, columns, rows)
    record = {
        "pmid": pid,
        "pmc": pmc,
        "table": table,
        "search": code,
        "capture_sha256": source["sha256"],
        "abstract_sha256": hashlib.sha256(item["abstract"].encode()).hexdigest(),
        "xml_sha256": hashlib.sha256(raw).hexdigest(),
        "rows": result,
    }
    return record, " ".join(item["abstract"].split()), ET.fromstring(raw)


def osmolarity(prose):
    (match,) = re.findall(
        r"\(182\.5\s*±\s*([0-9.]+) vs\. 141\.5\s*±\s*38\.1 mOsm; P\s*([<=])\s*(0\.001)\)",
        prose,
    )
    return {"sd": match[0], "p": match[1] + match[2]}


def audit(cache):
    urine, abstract, article = original(
        cache,
        "s51-tri-aqua",
        "34480075",
        "PMC8417075",
        "Table 2",
        ["Variables", "Trichlormethiazide−", "Trichlormethiazide+", "P value"],
        ["Urinary volume (mL/day)", "Urinary osmolarity (mOsm)"],
    )
    (prose,) = [
        text(p)
        for sec in article.findall("./body/sec")
        if sec.findtext("title") == "Results"
        for p in sec.findall("./sec/p")
        if "182.5" in text(p)
    ]
    row = urine["rows"]["Urinary osmolarity (mOsm)"]
    (sd,) = re.findall(r"^182\.5\s*±\s*([0-9.]+)$", row["Trichlormethiazide+"])
    versions = {
        "abstract": osmolarity(abstract),
        "results": osmolarity(prose),
        "table": {"sd": sd, "p": row["P value"].replace(" ", "")},
    }
    urine.update(
        versions=versions,
        disputed_fields=[
            field
            for field in ("sd", "p")
            if len({r[field] for r in versions.values()}) > 1
        ],
    )
    auc, _, _ = original(
        cache,
        "s50-bet-sele2",
        "37920833",
        "PMC10619746",
        "Table 4",
        [
            "AUC descriptive statistics",
            "B24",
            "B48",
            "B96",
            "B24 + S",
            "B48 + S",
            "B96 + S",
        ],
        ["Number of values", "Mean", "Std. deviation"],
    )
    return {
        "scope": "source_comparison",
        "clinical_transfer": False,
        "credit": False,
        "urine": urine,
        "auc": auc,
    }


def table_block(article, table_id, start, layout, *, sections=1, section=0):
    """Preserve a reviewed block, including spanning headers. Never infer missing cells."""
    (table,) = [t for t in article.findall(".//table-wrap") if t.get("id") == table_id]
    parts = table.findall("./table")
    if len(parts) != sections or not 0 <= section < sections:
        raise ValueError("Unexpected table sections")
    element = parts[section]
    rows = element.findall(".//tr")
    if start < 0 or not layout or start + len(layout) > len(rows):
        raise ValueError("Missing reviewed block")
    block = []
    for row, expected in zip(rows[start : start + len(layout)], layout, strict=True):
        shape = [(int(c.get("rowspan", "1")), int(c.get("colspan", "1"))) for c in row]
        if (
            shape != expected
            or not row[:]
            or any(c.tag not in {"td", "th"} for c in row)
        ):
            raise ValueError("Changed reviewed table layout")
        block.append([text(c) for c in row])
    return block


def grouped_endpoints(cache):
    result = {}
    for pid, pmc, table in [
        ("24906174", "PMC4166043", "T3"),
        ("28219917", "PMC5523746", "jah32008-tbl-0002"),
    ]:
        raw = (cache / "review" / f"{pmc}.xml").read_bytes()
        code = "u38-26630216" if pid == "24906174" else "u36-registry-7"
        source = M["read"](DATA / (code.split("-")[0] + "-receipts.json"))[code]
        (item,) = [a for a in M["verified_articles"](source, cache) if a["pmid"] == pid]
        if item["pmc_id"] != pmc:
            raise ValueError("Publication mismatch")
        root = ET.fromstring(raw)
        if root.tag != "pmc-articleset":
            raise ValueError("Expected a PMC article set")
        (article,) = root.findall("./article")
        for kind, expected in [("pmid", pid), ("pmcid", pmc)]:
            (node,) = article.findall(
                f"./front/article-meta/article-id[@pub-id-type='{kind}']"
            )
            if article.tag != "article" or node.text != expected:
                raise ValueError("Unexpected article")
        entry = {
            "search": code,
            "capture_sha256": source["sha256"],
            "pmc": pmc,
            "table": table,
            "xml_sha256": hashlib.sha256(raw).hexdigest(),
        }
        result[pid] = entry
        one = [(1, 1)]
        if pid == "24906174":
            head, label, sbp, dbp = table_block(
                article,
                table,
                0,
                [one * 10, [(1, 10)], one * 10, one * 10],
                sections=2,
                section=1,
            )
            if (
                label != ["Home BP (N = 854)"]
                or sbp[0] != "SBP (mmHg)"
                or dbp[0] != "DBP (mmHg)"
                or len(set(head)) != 10
            ):
                raise ValueError("Unexpected home readings")
            entry.update(arms=head[1:], scope=label[0], sbp=sbp[1:], dbp=dbp[1:])
        else:
            arms, visits = table_block(
                article, table, 0, [[(2, 1)] + [(1, 4)] * 3, one * 12]
            )
            (rm,) = table_block(article, table, 9, [one * 13])
            if arms[1:] != ["ISDN", "ISDN+Hydral", "Placebo"] or rm[0] != "RM":
                raise ValueError("Unexpected reflection groups")
            entry["groups"] = {
                arm: {
                    "headers": visits[4 * i : 4 * i + 4],
                    "rm": rm[4 * i + 1 : 4 * i + 5],
                }
                for i, arm in enumerate(arms[1:])
            }
            prose = text(article.findall("./body//p")[14])
            counts = re.findall(
                r"provided ([36])‐month[^()]*\(ISDN=([0-9]+), ISDN\+hydral=([0-9]+), PB=([0-9]+)\)",
                prose,
            )
            if [seq[0] for seq in counts] != ["3", "6"]:
                raise ValueError("Missing follow-up counts")
            entry["prose_n"] = {month: list(map(int, ns)) for month, *ns in counts}
    return {
        "scope": "grouped_endpoint_review_only",
        "credit": False,
        "clinical_transfer": False,
        "records": result,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--grouped-endpoints", action="store_true")
    args = parser.parse_args()
    result = (
        grouped_endpoints(args.cache) if args.grouped_endpoints else audit(args.cache)
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
