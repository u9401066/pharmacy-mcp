"""Reconcile title-only literature with Europe PMC, Crossref and local PMC receipts."""

import argparse
import json
import re
import runpy
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_index_roles.py")))
read, sha = M["read"], M["sha"]


def title_key(text):
    return re.sub(r"[\W_]+", "", re.sub(r"<[^>]+>", "", text).casefold())


def crosscheck(article, doi, record):
    if not doi or record["DOI"].lower() != doi.lower():
        raise ValueError("Wrong Crossref response")
    years = {
        k: record[k]["date-parts"][0][0]
        for k in ("published-print", "published-online", "published")
        if record.get(k, {}).get("date-parts")
    }
    year = years.get("published-print", years.get("published"))
    first = re.split("[-–]", record.get("page") or "")[0]
    title = (record.get("title") or [""])[0]
    fields = {
        "title": bool(title_key(title))
        and title_key(title) == title_key(article["title"]),
        "year": bool(year) and str(year) == str(article["year"]),
        "issn": bool(article["issn"]) and article["issn"] in record.get("ISSN", []),
        "first_page": bool(first)
        and first == re.split("[-–]", article["pages"] or "")[0],
    }
    status = "metadata_match" if all(fields.values()) else "manual_review"
    if (
        year
        and title
        and record.get("ISSN")
        and not any(fields[k] for k in ("title", "year", "issn"))
    ):
        status = "quarantine_doi"
    return {
        "state": status,
        "matches": fields,
        "years": years,
        "registered_title": title,
        "registered_issn": record.get("ISSN", []),
        "registered_first_page": first,
    }


def xml_scope(path, pid, pmc):
    doc = ET.parse(path)
    articles = list(doc.iter("article"))
    if len(articles) != 1:
        raise ValueError("Expected one article")
    ids = articles[0].findall("./front/article-meta/article-id")
    for kind, value in (("pmid", pid), ("pmcid", pmc)):
        if [v.text for v in ids if v.get("pub-id-type") == kind] != [value]:
            raise ValueError("Wrong PMC article")
    body = articles[0].find("body")
    text = bool(body is not None and "".join(body.itertext()).strip())
    scanned = any(
        v.findtext("meta-name") == "pmc-prop-is-scanned-article"
        and v.findtext("meta-value") == "yes"
        for v in articles[0].iter("custom-meta")
    )
    return {
        "file": path.name,
        "sha256": sha(path),
        "scanned": scanned,
        "body_text": text,
    }


def batch_ids(rows):
    targets = defaultdict(list)
    for name, group in rows["groups"]["retrieve_original"].items():
        for pid in group:
            if not re.fullmatch("[1-9][0-9]*", pid):
                raise ValueError("Invalid PMID")
            targets[pid].append(name)
    if (
        not targets
        or sum(map(len, targets.values())) != rows["counts"]["retrieve_original"]
        or rows["scope"] != "indexed_roles_only"
        or rows["credit"] is not False
        or rows["clinical_transfer"] is not False
    ):
        raise ValueError("Wrong recovery cohort")
    return dict(sorted(targets.items()))


def check_batch(raw, batch, digest):
    q = "SRC:MED AND (EXT_ID:" + " OR EXT_ID:".join(batch) + ")"
    hits = raw["hits"]
    records = hits["results"]
    if (
        raw["engine"] != "0.12.0"
        or raw["q"] != q
        or raw["sha256"] != digest
        or hits["hit_count"] != len(batch)
        or len(records) != len(batch)
        or sorted(r["id"] for r in records) != batch
        or any(r["source"] != "MED" or r["id"] != r["pmid"] for r in records)
    ):
        raise ValueError("Incomplete or changed Europe PMC response")
    return {r["id"]: r for r in records}


def cohort(roles, receipts, cache, prefix):
    plan = read(roles)
    targets = batch_ids(plan)
    if not re.fullmatch("[a-zA-Z0-9_-]+", prefix) or sha(receipts) != plan[
        "inputs"
    ].get(receipts.name):
        raise ValueError("Unbound receipts or unsafe tag")
    original = {}
    for page in read(receipts).values():
        for article in M["P"]["T"]["verified_articles"](page, cache):
            pid = article["pmid"]
            if pid not in targets:
                continue
            previous = original.setdefault(pid, article)
            if article["abstract"] or any(
                previous.get(k) != article.get(k)
                for k in ("title", "year", "doi", "pmc_id", "issn", "pages")
            ):
                raise ValueError("Different article or abstract already available")
    if targets.keys() != original.keys():
        raise ValueError("Missing source article")
    return targets, original


async def fetch(roles, receipts, cache, prefix):
    targets, original = cohort(roles, receipts, cache, prefix)
    await fetch_batches(list(targets), sha(roles), cache, prefix, original=original)


async def fetch_batches(ids, digest, cache, prefix, *, tag="ep", original=None):
    """Resume validated batches. Only original PubMed pages support DOI reconciliation."""
    if (
        not re.fullmatch("[a-zA-Z0-9_-]+", prefix)
        or tag not in ("ep", "notice")
        or ids != sorted(set(ids))
        or not all(re.fullmatch("[1-9][0-9]*", p) for p in ids)
    ):
        raise ValueError("Invalid batch selection")
    if not ids:
        return

    import asyncio
    import os
    from importlib.metadata import version
    from urllib.parse import quote
    from urllib.request import urlopen

    from pubmed_search.api import PubMedSearchConfig
    from pubmed_search.infrastructure.sources.europe_pmc import EuropePMCClient
    from pubmed_search.infrastructure.sources.figure_client import FigureClient

    if version("pubmed-search-mcp") != "0.12.0":
        raise ValueError("Use pinned SDK")

    class Core(EuropePMCClient):
        def _normalize_article(self, article):
            return article

    api = Core(email=os.getenv("NCBI_EMAIL", PubMedSearchConfig().email))
    for start in range(0, len(ids), 70):
        batch = ids[start : start + 70]
        path = cache / f"{prefix}{tag}-{start}.json"
        if not path.exists():
            q = "SRC:MED AND (EXT_ID:" + " OR EXT_ID:".join(batch) + ")"
            hits = await api.search(q, result_type="core", limit=100)
            raw = {
                "observed": date.today().isoformat(),
                "engine": "0.12.0",
                "sha256": digest,
                "q": q,
                "hits": hits,
            }
            check_batch(raw, batch, digest)
            with path.open("x") as out:
                json.dump(raw, out)
        rows = check_batch(read(path), batch, digest)
        for pid, item in rows.items():
            pmc = (
                original[pid].get("pmc_id")
                if original is not None
                else item.get("pmcid")
            )
            if pmc:
                if not re.fullmatch("PMC[1-9][0-9]*", pmc):
                    raise ValueError("Invalid PMCID")
                dest = cache / "review" / (pmc + ".xml")
                if not dest.exists():
                    dest.parent.mkdir(exist_ok=True)
                    xml = await FigureClient()._fetch_pmc_efetch_xml(pmc[3:])
                    if not xml:
                        raise ValueError(f"Missing PMC response for {pid}")
                    with dest.open("x") as out:
                        out.write(xml)
                    await asyncio.sleep(1)
                xml_scope(dest, pid, pmc)
            if original is None:
                continue
            doi = item.get("doi")
            dest = cache / f"{prefix}cross-{pid}.json"
            if doi and not original[pid].get("doi") and not dest.exists():
                if not re.fullmatch(r"10\.\d{4,9}/\S+", doi):
                    raise ValueError("Invalid DOI")
                with urlopen(
                    "https://api.crossref.org/works/" + quote(doi, safe=""), timeout=20
                ) as response:
                    data = response.read()
                crosscheck(original[pid], doi, json.loads(data)["message"])
                with dest.open("xb") as out:
                    out.write(data)
                await asyncio.sleep(1)


def audit(roles, receipts, cache, prefix):
    plan = read(roles)
    targets, original = cohort(roles, receipts, cache, prefix)
    ids = list(targets)
    rows = {}
    captures = {}
    for start in range(0, len(ids), 70):
        path = cache / f"{prefix}ep-{start}.json"
        raw = read(path)
        captures[path.name] = {
            "sha256": sha(path),
            "observed": date.fromisoformat(raw["observed"]).isoformat(),
        }
        records = check_batch(raw, ids[start : start + 70], sha(roles))
        for pid, entry in sorted(records.items()):
            a = original[pid]
            doi = entry.get("doi")
            pmc = a.get("pmc_id")
            same = title_key(a["title"]) == title_key(entry.get("title") or "")
            row = {
                "terms": sorted(targets[pid]),
                "title_matches": same,
                "abstract_present": bool(entry.get("abstractText")),
                "doi": doi,
                "pmc": pmc or None,
                "europe_pmc_id": entry.get("pmcid"),
                "doi_state": "missing",
            }
            if a.get("doi"):
                row["doi_state"] = (
                    "same"
                    if a["doi"].lower() == (doi or "").lower()
                    else "disagrees_or_missing"
                )
            elif doi:
                cross = cache / f"{prefix}cross-{pid}.json"
                details = crosscheck(a, doi, read(cross)["message"])
                row.update(
                    doi_state=details["state"],
                    crossref=dict(details, file=cross.name, sha256=sha(cross)),
                )
            if pmc:
                if not re.fullmatch("PMC[1-9][0-9]*", pmc):
                    raise ValueError("Invalid PMCID")
                row["xml"] = xml_scope(cache / "review" / (pmc + ".xml"), pid, pmc)
            if not same or (pmc or None) != entry.get("pmcid"):
                row["check_metadata"] = True
            rows[pid] = row
    return {
        "scope": "identifier_review_only",
        "credit": False,
        "clinical_transfer": False,
        "roles_sha256": sha(roles),
        "receipts_sha256": sha(receipts),
        "batches": captures,
        "directions": plan["counts"]["retrieve_original"],
        "pmids": len(rows),
        "doi_counts": dict(
            sorted(Counter(r["doi_state"] for r in rows.values()).items())
        ),
        "records": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("roles", "receipts", "cache"):
        parser.add_argument(name, type=Path)
    parser.add_argument("prefix")
    parser.add_argument("--fetch", action="store_true")
    args = vars(parser.parse_args())
    if args.pop("fetch"):
        import asyncio

        asyncio.run(fetch(**args))
    print(json.dumps(audit(**args), indent=2, ensure_ascii=False))
