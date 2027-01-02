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


def probe_targets(pages, selection):
    """Bind each initial positive OR clause to a curated index term for triage only."""
    targets = {}
    for row in selection:
        if not isinstance(row, dict) or set(row) != {"pages", "terms", "index_term"}:
            raise ValueError("Unexpected target fields")
        label, terms, keys = row["index_term"], row["terms"], row["pages"]
        if (
            not isinstance(label, str)
            or not label.strip()
            or label != label.strip()
            or not isinstance(terms, list)
            or not terms
            or not all(
                isinstance(t, str)
                and re.fullmatch(r"[A-Za-z0-9]+(?:[ -][A-Za-z0-9]+)*", t)
                and not {"AND", "OR", "NOT"}.intersection(t.upper().split())
                for t in terms
            )
            or len({t.casefold() for t in terms}) != len(terms)
            or not isinstance(keys, list)
            or not keys
            or not all(isinstance(k, str) for k in keys)
        ):
            raise ValueError("Invalid probe terms")
        clause = "(" + " OR ".join(t + "[tiab]" for t in terms) + ") AND ("
        for key in keys:
            if (
                key in targets
                or key not in pages
                or pages[key]["id"] != key
                or not pages[key]["q"].startswith(clause)
            ):
                raise ValueError("Changed or repeated probe page")
            targets[key] = label
    if targets.keys() != pages.keys():
        raise ValueError("Missing probe page")
    return targets


def audit(receipts, gate, index, capture, links, relations, cache, *, targets=None):
    if LINKS["audit"](gate, index, capture, relations) != read(links):
        raise ValueError("Changed links")
    pages = read(receipts)
    pre = P["replay"](cache, gate)
    if pre["inputs"].get(receipts.name) != sha(receipts) or set(pages) != set(
        pre["current_sha256"]
    ):
        raise ValueError("Unbound search selection")
    if targets is not None:
        names = probe_targets(pages, read(targets))
    else:
        names = {}
        for key, page in pages.items():
            quoted = re.findall(r'"([^"]+)"\[nm\]', page["q"])
            if len(quoted) != 1 or key != page["id"]:
                raise ValueError("Expected one quoted substance per page")
            names[key] = quoted[0]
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
        **(
            {"probe_targets_sha256": sha(targets), "index_terms_only": True}
            if targets is not None
            else {}
        ),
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
    parser.add_argument(
        "--targets",
        type=Path,
        help="Bind reviewed [tiab] probe pages without asserting ingredient identity",
    )
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2, ensure_ascii=False))
