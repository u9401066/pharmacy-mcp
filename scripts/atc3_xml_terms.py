"""Locate literal drug names in archived JATS methods, results and tables for review."""

import argparse
import json
import re
import runpy
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

METHODS = runpy.run_path(str(Path(__file__).with_name("atc3_methods.py")))
GATE = runpy.run_path(str(Path(__file__).with_name("atc3_preflight.py")))
read, sha = GATE["read"], GATE["sha"]


ROLE_CUES = {
    "check_assay": r"\b(?:internal|analytical) standards?\b",
    "check_eligibility": r"\b(?:ineligible|exclu(?:de[ds]?|sion)|prohibited|disallowed|contraindicated)\b",
    "check_background": r"\b(?:concomitant|background|routine|standard of care|rescue|both groups|all patients)\b",
    "check_comparison": r"\b(?:placebo|alone|versus|monotherapy|with or without|cross[- ]?over)\b",
}


def role_markers(text):
    """Index cues within the same passage. Do not assign them to a drug."""
    return {
        role: list(m.span())
        for role, pattern in ROLE_CUES.items()
        if (m := re.search(pattern, text))
    }


def locate(xml, pid, pmc, terms, *, markers=None):
    root = ET.fromstring(xml)
    if root.tag == "pmc-articleset":
        if len(root) != 1:
            raise ValueError("Expected exactly one PMC article")
        root = root[0]
    if root.tag != "article" or root.find("body") is None:
        raise ValueError("Expected a single article with a body")
    for key, expected in (("pmid", pid), ("pmcid", pmc)):
        ids = root.findall(f"./front/article-meta/article-id[@pub-id-type='{key}']")
        if len(ids) != 1 or ids[0].text != expected:
            raise ValueError("Wrong or ambiguous article identity")

    # Preserve the tail after a nested table without counting its cells as methods.
    def prose(node):
        if node.text:
            yield node.text
        for child in node:
            if child.tag != "table-wrap":
                yield from prose(child)
            if child.tail:
                yield child.tail

    body = root.find("body")
    assert body is not None
    locations = {}

    def record(key, chunks):
        text = " ".join(" ".join(chunks).casefold().split())
        if matches := sorted(set(terms.findall(text))):
            locations[key] = matches
            if markers is not None and (cues := role_markers(text)):
                markers[key] = cues

    for n, table in enumerate(body.iter("table-wrap"), 1):
        record(f"table/{n}", table.itertext())
    table_paragraphs = {p for t in body.iter("table-wrap") for p in t.iter("p")}
    for i, section in enumerate(body.findall("sec"), 1):
        title = (section.findtext("title") or "").casefold()
        title = re.sub(r"^\d+\.?\s+", "", title.strip())
        scope = (
            "methods"
            if title
            in {
                "methods",
                "research design and methods",
                "materials and methods",
                "material and methods",
                "patients and methods",
            }
            else "other"
        )
        for j, p in enumerate(section.iter("p"), 1):
            if p not in table_paragraphs:
                record(f"{scope}/{i}/p/{j}", prose(p))
    return locations


def screen(cache, preflight, plan):
    report = GATE["replay"](cache, preflight)
    selected = read(plan)
    terms = METHODS["expressions"](selected["terms"])
    wanted = selected["studies"]
    if not wanted or len(wanted) != len(set(wanted.values())):
        raise ValueError("Empty selection or reused PMCID")
    pages = {}
    rows = {}
    for pid, pmc in wanted.items():
        item = report["records"].get(pid)
        if not item or item["holds"] or not re.fullmatch("PMC[1-9][0-9]*", pmc):
            raise ValueError("Unknown or quarantined study")
        for code in item["current"]:
            if code not in pages:
                path = cache / "hits" / (code + ".json")
                if sha(path) != report["current_sha256"][code]:
                    raise ValueError("Changed SDK page")
                pages[code] = {r["pmid"]: r.get("pmc_id") for r in read(path)["items"]}
            if pages[code].get(pid) != pmc:
                raise ValueError("PMCID differs from search capture")
        path = cache / "review" / (pmc + ".xml")
        markers = {} if selected.get("role_cues") is True else None
        locations = locate(path.read_bytes(), pid, pmc, terms, markers=markers)
        action = (
            "inspect_methods"
            if any(k.startswith("methods/") for k in locations)
            else "verify_population"
            if locations
            else "seek_formulation"
        )
        rows[pid] = {
            "pmc": pmc,
            "xml_sha256": sha(path),
            "locations": locations,
            **({"passage_cues": markers} if markers is not None else {}),
            "action": action,
        }
    return {
        "scope": "literal_locations_only",
        "credit": False,
        "clinical_transfer": False,
        "inputs": {p.name: sha(p) for p in (preflight, plan)},
        "counts": dict(Counter(row["action"] for row in rows.values())),
        "records": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("cache", "preflight", "plan"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            screen(args.cache, args.preflight, args.plan), indent=2, ensure_ascii=False
        )
    )
