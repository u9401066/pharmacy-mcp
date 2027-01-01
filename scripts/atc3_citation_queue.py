"""Resolve selected JATS references to PubMed review leads without inferring effects."""

import argparse
import hashlib
import json
import re
import runpy
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree

M = runpy.run_path(str(Path(__file__).with_name("atc3_method_leads.py")))
read, sha = M["read"], M["sha"]


def identifiers(ref, kind):
    """Use explicit identifier fields only. Never parse prose or search URLs."""
    terms = [x.text or "" for x in ref.findall(f".//pub-id[@pub-id-type='{kind}']")]
    terms.extend(
        x.get("{http://www.w3.org/1999/xlink}href", "")
        for x in ref.findall(f".//ext-link[@ext-link-type='{kind}']")
    )
    return {t.strip().lower() for t in terms}


def reference(ref, source):
    pmids = identifiers(ref, "pmid")
    dois = identifiers(ref, "doi")
    valid = {p for p in pmids if re.fullmatch("[1-9][0-9]{0,11}", p)}
    normalized = {s for s in dois if re.fullmatch(r"10\.\d{4,9}/\S+", s)}
    state = "check_receipts"
    if (
        len(pmids) != 1
        or pmids != valid
        or source in valid
        or len(dois) > 1
        or normalized != dois
    ):
        state = "hold_identity" if pmids else "no_pmid"
    return {"pmids": sorted(valid), "dois": sorted(normalized), "state": state}


def cited(cache, review, selection):
    if review.get("scope") != "fulltext_review_only" or not selection:
        raise ValueError("Expected reviewed sources")
    records = {}
    for pid, ordinals in selection.items():
        if (
            pid not in review["records"]
            or not ordinals
            or len(set(ordinals)) != len(ordinals)
        ):
            raise ValueError("Check selected references")
        source = review["records"][pid]
        pmc = source["pmc"]
        if not re.fullmatch(r"PMC[1-9][0-9]*", pmc):
            raise ValueError("Invalid article")
        raw = (cache / "review" / (pmc + ".xml")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != source["xml_sha256"]:
            raise ValueError("Changed article")
        root = ElementTree.fromstring(raw)
        for kind, expected in (("pmid", pid), ("pmcid", pmc)):
            ids = root.findall(
                f"./front/article-meta/article-id[@pub-id-type='{kind}']"
            )
            if len(ids) != 1 or ids[0].text != expected:
                raise ValueError("Wrong publication")
        lists = root.findall("./body//ref-list") + root.findall("./back//ref-list")
        if len(lists) != 1:
            raise ValueError("Missing or ambiguous bibliography")
        refs = lists[0].findall("ref")
        for i in ordinals:
            if type(i) is not int or not 1 <= i <= len(refs):
                raise ValueError("Invalid citation position")
            records[f"{pid}/{i}"] = reference(refs[i - 1], pid)
    return records


def merge(records, archive):
    owners = defaultdict(set)
    rows = defaultdict(lambda: {"references": [], "dois": set()})
    holds = set()
    for key, item in records.items():
        for pid in item["pmids"]:
            if item["state"] != "check_receipts":
                holds.add(pid)
            rows[pid]["references"].append(key)
            rows[pid]["dois"].update(item["dois"])
    for pid, row in rows.items():
        row["receipts"] = {}
        for page, doi in archive.get(pid, {}).items():
            row["receipts"][page] = doi
            if doi:
                row["dois"].add(doi.strip().lower())
        for doi in row["dois"]:
            owners[doi].add(pid)
    for pid, row in rows.items():
        row["dois"] = sorted(row["dois"])
        row["action"] = (
            "hold_identity"
            if pid in holds
            or len(row["dois"]) > 1
            or any(len(owners[d]) != 1 for d in row["dois"])
            else "run_preflight"
            if row["receipts"]
            else "collect_pubmed"
        )
    return dict(sorted(rows.items()))


def queue(cache, sweep, review, selection, additional):
    refs = cited(cache, read(review), read(selection))
    target = {p for row in refs.values() for p in row["pmids"]}
    archive = defaultdict(dict)
    pages = read(sweep)["receipts"]
    for f in additional:
        if f.parent.resolve() != sweep.parent.resolve() or f.name in pages:
            raise ValueError("Repeated or misplaced receipt")
        pages[f.name] = sha(f)
    for name, digest in pages.items():
        f = sweep.parent / name
        if f.name != name or sha(f) != digest:
            raise ValueError("Changed receipt")
        for row in read(f).values():
            if target.isdisjoint(row["pmids"]):
                continue
            for a in M["T"]["verified_articles"](row, cache):
                pid = a["pmid"]
                if pid in target:
                    if row["id"] in archive[pid]:
                        raise ValueError("Repeated receipt for publication")
                    archive[pid][row["id"]] = a.get("doi")
    inputs = {p.name: sha(p) for p in (sweep, review, selection, *additional)}
    return {
        "scope": "citation_leads_only",
        "credit": False,
        "clinical_transfer": False,
        "inputs": inputs,
        "references": refs,
        "records": merge(refs, archive),
    }


def compare_doi(expected, received):
    if not expected or not received:
        return "unconfirmed"
    if expected != [received.strip().lower()]:
        return "conflict"
    return "same"


def reconcile(cache, report, selection, receipts, gate):
    if gate["inputs"].get(receipts.name) != sha(receipts) or gate["inputs"].get(
        "sweep-114-" + gate["through"].split("-", 1)[1] + ".json"
    ) != report["inputs"].get(
        "sweep-114-" + gate["through"].split("-", 1)[1] + ".json"
    ):
        raise ValueError("Different source baseline")
    planned = M["capture_plan"](report, selection)
    pages = read(receipts)
    if pages.keys() != selection.keys() or {
        pid for batch in selection.values() for pid in batch
    } != {
        pid
        for pid, row in report["records"].items()
        if row["action"] == "collect_pubmed"
    }:
        raise ValueError("Incomplete page selection")
    rows = {}
    for item in planned:
        k = item["id"]
        page = pages[k]
        if (
            not item.items() <= page.items()
            or page["total"] != page["limit"]
            or sorted(page["pmids"]) != sorted(selection[k])
            or gate["current_sha256"].get(k) != page["sha256"]
        ):
            raise ValueError("Unexpected receipt")
        for article in M["T"]["verified_articles"](page, cache):
            pid = article["pmid"]
            status = gate["records"][pid]
            if k not in status["current"]:
                raise ValueError("Unverified study")
            match = compare_doi(report["records"][pid]["dois"], article.get("doi"))
            rows[pid] = {
                "page": k,
                "doi_check": match,
                "holds": status["holds"],
                "action": "hold"
                if match != "same" or status["holds"]
                else "inspect_source",
            }
    return {
        "scope": "reference_identity_only",
        "credit": False,
        "clinical_transfer": False,
        "records": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "sweep", "review", "selection"):
        parser.add_argument(name, type=Path)
    parser.add_argument("additional", nargs="*", type=Path)
    parser.add_argument("--prefix")
    parser.add_argument("--pages", type=Path)
    parser.add_argument("--receipts", type=Path)
    parser.add_argument("--preflight", type=Path)
    args = parser.parse_args()
    result = queue(args.cache, args.sweep, args.review, args.selection, args.additional)
    if args.prefix:
        if args.pages or args.receipts or args.preflight:
            parser.error("Choose page selection or reconciliation")
        result = M["novel_pages"](result, args.prefix)
    elif args.receipts or args.preflight:
        if not (args.pages and args.receipts and args.preflight):
            parser.error("Expected pages, receipts and preflight")
        result = reconcile(
            args.cache, result, read(args.pages), args.receipts, read(args.preflight)
        )
    elif args.pages:
        result = M["capture_plan"](result, read(args.pages))
    print(json.dumps(result, ensure_ascii=False, indent=2))
