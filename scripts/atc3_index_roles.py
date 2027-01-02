"""Triage indexed co-substances without treating a MeSH tree match as drug exposure."""

import argparse
import json
import re
import runpy
from collections import Counter, defaultdict
from pathlib import Path

LINKS = runpy.run_path(str(Path(__file__).with_name("atc3_index_links.py")))
P = runpy.run_path(str(Path(__file__).with_name("atc3_preflight.py")))
read, sha = P["read"], P["sha"]
ROLE = {
    "administration & dosage",
    "pharmacokinetics",
    "therapeutic use",
    "pharmacology",
    "antagonists & inhibitors",
}


def classify(name, index, article, registry, held):
    """Rank a named substance, not a whole publication or every substance on it."""
    labels = [
        drug for drug in index["substances"] if drug.casefold() == name.casefold()
    ]
    if held:
        return "hold_notice", []
    if not index["abstract_matches"] or index["linked_records"]:
        return "review_version_or_link", []
    if len(labels) != 1:
        return "check_index_name", []
    label = labels[0]
    roles = index["qualifiers"]
    if "analogs & derivatives" in roles.get(label, []):
        return "check_derivative", []
    if index["action"] == "check_species":
        return "check_species", []
    if re.search(
        r"review|case reports?|editorial|letter|comment|meta-analysis|retract|preprint",
        str(article["publication_types"]),
        re.I,
    ):
        return "check_design", []
    if registry.get(label) in (None, "", "0") or not ROLE.intersection(
        roles.get(label, [])
    ):
        return "check_target_role", []
    others = sorted(
        drug
        for drug, q in roles.items()
        if drug != label
        and ROLE.intersection(q)
        and registry.get(drug) not in (None, "", "0", registry.get(label))
        and "analogs & derivatives" not in q
    )
    if not others:
        return "check_partner_role", []
    if not article.get("abstract"):
        return "retrieve_original", others

    def mentioned(term):
        return re.search(
            r"(?<!\w)" + re.escape(term) + r"(?!\w)", article["abstract"], re.I
        )

    if not mentioned(label) or not any(mentioned(term) for term in others):
        return "check_spelling_or_role", others
    return "inspect_arms", others


def audit(receipts, gate, index, capture, links, relations, cache):
    if LINKS["audit"](gate, index, capture, relations) != read(links):
        raise ValueError("Changed links")
    pages = read(receipts)
    pre = P["replay"](cache, gate)
    if pre["inputs"].get(receipts.name) != sha(receipts) or set(pages) != set(
        pre["current_sha256"]
    ):
        raise ValueError("Unbound search selection")
    names = {}
    for key, page in pages.items():
        targets = re.findall(r'"([^"]+)"\[nm\]', page["q"])
        if len(targets) != 1 or key != page["id"]:
            raise ValueError("Expected one quoted substance per page")
        names[key] = targets[0]
    records = read(index)["records"]
    articles = {}
    for page in pages.values():
        for item in P["T"]["verified_articles"](page, cache):
            if item["pmid"] in records:
                articles[item["pmid"]] = item
    raw = read(capture)["records"]
    held = set(read(links)["held"]) | P["linked_holds"]()
    groups = defaultdict(lambda: defaultdict(dict))
    counts = Counter()
    for pid, row in sorted(records.items()):
        reg = {
            v["NameOfSubstance"]: v.get("RegistryNumber")
            for v in raw[pid]["citation"].get("ChemicalList", [])
        }
        for name in sorted({names[k] for k in pre["records"][pid]["current"]}):
            status, others = classify(name, row, articles[pid], reg, pid in held)
            groups[status][name][pid] = others
            counts[status] += 1
    return {
        "scope": "indexed_roles_only",
        "credit": False,
        "clinical_transfer": False,
        "inputs": {
            p.name: sha(p) for p in (receipts, gate, index, capture, links, relations)
        },
        "through": pre["through"],
        "pmids": len(records),
        "directions": sum(counts.values()),
        "counts": dict(sorted(counts.items())),
        "groups": dict(sorted(groups.items())),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("receipts", "gate", "index", "capture", "links", "relations", "cache"):
        parser.add_argument(key, type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2, ensure_ascii=False))
