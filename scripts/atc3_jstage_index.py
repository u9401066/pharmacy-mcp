"""Screen archived J-STAGE title feeds and reconcile selected full-text captures."""

import argparse
import hashlib
import json
import re
import runpy
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

JSTAGE = runpy.run_path(str(Path(__file__).with_name("atc3_jstage.py")))


def page(raw, url, *, start=1, partial=False):
    if b"<!DOCTYPE" in raw.upper() or len(raw) > 4_000_000:
        raise ValueError("Unexpected XML")
    root = ET.fromstring(raw)

    def field(name):
        return (root.findtext("{*}" + name) or "").strip()

    query = parse_qs(urlsplit(url).query)
    if (
        not url.startswith("https://api.jstage.jst.go.jp/searchapi/do?")
        or field("id") != url
        or field("servicecd") != "3"
        or query.get("service") != ["3"]
        or len(query.get("article", [])) != 1
    ):
        raise ValueError("Changed J-STAGE search")
    status = field("result/{*}status")
    if status != "0":
        return {"held": status or "missing_status", "total": None}, []
    total = int(field("totalResults"))
    entries = root.findall("{*}entry")
    if (
        field("startIndex") != str(start)
        or int(field("itemsPerPage")) != len(entries)
        or (not partial and total != len(entries))
        or total < start - 1 + len(entries)
    ):
        return {"held": "incomplete_page", "total": total}, []
    links = {}
    for e in entries:
        doi = (e.findtext("{*}doi") or "").strip().lower()
        link = (
            e.findtext("{*}article_link/{*}ja")
            or e.findtext("{*}article_link/{*}en")
            or ""
        )
        link = link.split("_article")[0] + "_article"
        if not re.fullmatch(
            r"https://www\.jstage\.jst\.go\.jp/article/(?:[\w./-]|(?<=\d),(?=\d))+/_article",
            link,
        ):
            raise ValueError("Unusable article identifier")
        key = doi or link
        if key in links:
            raise ValueError("Duplicate article on page")
        links[key] = link
    return {"total": total}, list(links.items())


def collect_pages(key, tails, sources, raw):
    """Credit no title hits until every contiguous page is accounted for."""
    url = sources[key]["url"]
    if "start" in parse_qs(urlsplit(url).query):
        raise ValueError("Unexpected first page")
    info, rows = page(raw(key), url, partial=bool(tails))
    if not tails:
        return info, rows
    if "held" in info or not rows:
        raise ValueError("Invalid initial page")
    for tail in tails:
        start = len(rows) + 1
        expected = f"{url}&start={start}"
        if sources[tail]["url"] != expected:
            raise ValueError("Non-contiguous request")
        next_info, more = page(raw(tail), expected, start=start, partial=True)
        if next_info != info or not more:
            raise ValueError("Inconsistent continuation")
        rows.extend(more)
    if len(rows) != info["total"] or any(
        len(set(column)) != len(rows) for column in zip(*rows, strict=True)
    ):
        raise ValueError("Incomplete or overlapping pages")
    return {**info, "pages": 1 + len(tails)}, rows


def reconcile(cache, manifest):
    sources = manifest["sources"]

    def raw(key):
        s = sources[key]
        if s["http"] != 200 or not re.fullmatch(r"[\w-]+\.raw", s["file"]):
            raise ValueError("Rejected response")
        data = (cache / s["file"]).read_bytes()
        if len(data) != s["bytes"] or hashlib.sha256(data).hexdigest() != s["sha256"]:
            raise ValueError("Changed source")
        return data

    hits = defaultdict(list)
    urls = {}
    pages = {}
    continuations = manifest.get("continuations", {})
    if continuations.keys() - set(manifest["queries"]):
        raise ValueError("Orphan continuation")
    for key in manifest["queries"]:
        if key in pages:
            raise ValueError("Duplicate query")
        pages[key], rows = collect_pages(key, continuations.get(key, []), sources, raw)
        for ident, url in rows:
            if urls.setdefault(ident, url) != url:
                raise ValueError("Conflicting article locators")
            hits[ident].append(key)
    bindings = JSTAGE["replay"](cache, manifest)
    for key, r in manifest["review"].items():
        doi = r["doi"]
        meta = json.loads(raw(key + "jal"))["data"]
        tags = JSTAGE["Citation"]()
        tags.feed(raw(key + "jp").decode())
        if (
            meta["doi"] != doi
            or tags.tags.get("citation_doi") != doi
            or sources[key + "jal"]["url"]
            != "https://api.japanlinkcenter.org/dois/" + doi
            or sources[key + "jp"]["url"] != urls.get(doi.lower(), "") + "/-char/ja/"
            or (r["scope"] == "pdf") != (doi in bindings)
        ):
            raise ValueError("Unbound review")
        if r["scope"] == "login":
            f = key + "pdf"
            if (
                not sources[f].get("excluded")
                or b"Sign in with subscription number" not in raw(f)
                or tags.tags["citation_pdf_url"] != sources[f]["url"]
            ):
                raise ValueError("Recheck access")
    return {
        "credit": False,
        "clinical_transfer": False,
        "queries": pages,
        "records": sum(map(len, hits.values())),
        "distinct": len(hits),
        "held": sum("held" in s for s in pages.values()),
        "hits": dict(sorted(hits.items())),
        "bindings": bindings,
    }


def incremental(cache, manifest, prior):
    """Replay each batch before comparing DOI or publisher keys, never clinical effects."""
    report = reconcile(cache, manifest)
    seen = set()
    for earlier in prior:
        seen.update(reconcile(cache, earlier)["hits"])
    if prior:
        hits = report["hits"].keys()
        report["delta"] = {
            "prior_distinct": len(seen),
            "new_distinct": len(hits - seen),
            "repeated": sorted(hits & seen),
            "combined_distinct": len(hits | seen),
        }
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("manifest", type=Path)
    p.add_argument("--prior", type=Path, action="append", default=[])
    args = p.parse_args()
    print(
        json.dumps(
            incremental(
                args.cache,
                json.loads(args.manifest.read_bytes()),
                [json.loads(f.read_bytes()) for f in args.prior],
            ),
            ensure_ascii=False,
            indent=2,
        )
    )
