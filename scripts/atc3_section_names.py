"""Flag discordant drug names across sections without merging names or inferring exposure."""

import argparse
import json
import re
import runpy
from collections import defaultdict
from html import unescape
from pathlib import Path
from xml.etree import ElementTree as ET

BASE = Path(__file__).parent
M = runpy.run_path(str(BASE / "atc3_conflict_review.py"))
read, sha = M["read"], M["sha"]


def watchlist(pairs):
    mapping = defaultdict(set)
    for a, b in pairs:
        if (
            a == b
            or a in mapping[b]
            or not all(re.fullmatch("[a-z]+", x) for x in (a, b))
        ):
            raise ValueError("Invalid or repeated name pair")
        mapping[a].add(b)
        mapping[b].add(a)
    if not mapping:
        raise ValueError("Empty watchlist")
    return mapping


def words(text):
    return set(re.findall(r"\b[a-z]+\b", text.casefold()))


def compare(article, mapping):
    """Check one text version at a time. Never join a title to another capture."""
    title = words(article["title"])
    probes = title & mapping.keys()
    if not probes or not article.get("abstract"):
        return []
    text = re.sub("<[^>]+>", " ", unescape(article["abstract"]))
    sections = {"abstract": words(text)}
    for n, match in enumerate(
        re.finditer(
            r"\bmethods?\s*:(.*?)(?=\b(?:results?|conclusions?|discussion)\s*:|$)",
            text,
            re.I | re.S,
        ),
        1,
    ):
        sections[f"methods_{n}"] = words(match[1])
    return [
        {"title": a, "section": section, "other": b}
        for a in sorted(probes)
        for b in sorted(mapping[a] - title)
        for section, found in sections.items()
        if b in found and a not in found
    ]


def xml_names(path, pmid, pmcid, terms):
    doc = ET.parse(path)
    articles = list(doc.iter("article"))
    if len(articles) != 1 or any(
        [
            i.text
            for i in articles[0].findall(
                f"./front/article-meta/article-id[@pub-id-type='{key}']"
            )
        ]
        != [expected]
        for key, expected in [("pmid", pmid), ("pmcid", pmcid)]
    ):
        raise ValueError("Unbound original")
    paper = articles[0]
    out = {}

    def collect(where, node):
        names = sorted(terms & words("".join(node.itertext())))
        if names:
            if where in out:
                raise ValueError("Ambiguous locator")
            out[where] = names

    for key, expr in [
        ("title", "./front/article-meta/title-group/article-title"),
        ("abstract", "./front/article-meta/abstract"),
    ]:
        for node in paper.findall(expr):
            collect(key, node)
    for s, section in enumerate(paper.findall("./body/sec"), 1):
        title = section.find("title")
        if title is not None and "methods" in words("".join(title.itertext())):
            for n, node in enumerate(section.findall("p"), 1):
                collect(f"body/sec[{s}]/p[{n}]", node)
    for t in paper.findall("./body//table-wrap"):
        for node in t.findall("table-wrap-foot"):
            collect(f"{t.findtext('label')} foot", node)
    return {"pmcid": pmcid, "sha256": sha(path), "mentions": out}


def scan(cache, sweep, status, visit):
    frozen, alerts = read(sweep), read(status)
    if M["saved_scope_invalid"](frozen, alerts) or sha(sweep) != alerts["sweep_sha256"]:
        raise ValueError("Mixed search snapshots")
    pages = {}
    seen = set()
    hits = 0
    for name, digest in sorted(frozen["receipts"].items()):
        path = sweep.parent / name
        if name != path.name or sha(path) != digest:
            raise ValueError("Changed search ledger")
        for r in read(path).values():
            code = r["id"]
            if code in pages:
                if r != {**pages[code], "name": r["name"]}:
                    raise ValueError("Conflicting receipt")
                continue
            pages[code] = r
            for item in M["T"]["verified_articles"](r, cache):
                hits += 1
                pid = item["pmid"]
                seen.add(pid)
                visit(code, item)
    counts = {"searches": len(pages), "hits": hits, "pmids": len(seen)}
    if any(frozen["counts"][k] != v for k, v in counts.items()):
        raise ValueError("Changed search denominator")
    return frozen, alerts, counts


def audit(cache, sweep, status, watch, xml):
    pairs = read(watch)
    mapping = watchlist(pairs)
    rows = {}

    def visit(code, item):
        pid = item["pmid"]
        if not (found := compare(item, mapping)):
            return
        row = rows.setdefault(
            pid,
            {
                "prior_version_conflict": False,
                "publication_alert": False,
                "versions": {},
            },
        )
        version = M["fingerprint"]([item["title"], item["abstract"]])
        batch = row["versions"].setdefault(version, {"flags": found, "searches": []})
        batch["searches"].append(code)

    frozen, alerts, counts = scan(cache, sweep, status, visit)
    for pid, row in rows.items():
        row["prior_version_conflict"] = pid in frozen["conflicts"]
        row["publication_alert"] = pid in alerts["pending"]
    for pid, pmc in read(xml).items():
        if pid not in rows or not re.fullmatch("PMC[0-9]+", pmc):
            raise ValueError("Unselected or invalid article")
        terms = {
            flag[k]
            for v in rows[pid]["versions"].values()
            for flag in v["flags"]
            for k in ("title", "other")
        }
        rows[pid]["original"] = xml_names(
            cache / "review" / (pmc + ".xml"), pid, pmc, terms
        )
    return {
        "scope": "name_review_only",
        "credit": False,
        "clinical_transfer": False,
        "through": frozen["through"],
        "inputs": {p.name: sha(p) for p in [sweep, status, watch, xml]},
        "counts": dict(counts, pairs=len(pairs), flagged=len(rows)),
        "records": dict(sorted(rows.items())),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ["cache", "sweep", "status", "watch", "xml"]:
        parser.add_argument(arg, type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2, ensure_ascii=False))
