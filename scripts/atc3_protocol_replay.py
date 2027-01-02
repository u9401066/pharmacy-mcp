"""Replay regulatory pages, trial registrations and PubMed observations without assigning credit."""

import argparse
import hashlib
import json
import re
import runpy
import subprocess
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs/architecture/atc3"
BATCH = ROOT / "src/pharmacy_mcp/data/ddi_batches"
verify = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))[
    "verified_articles"
]


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def checked_file(directory, name, expected):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
        raise ValueError("Invalid receipt name")
    raw = (directory / f"{name}.json").read_bytes()
    if digest(raw) != expected:
        raise ValueError(f"Changed {name}")
    return json.loads(raw)


def compact(text):
    # Keep adjacent numeric columns separate after layout extraction.
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return "".join(re.sub(r"(?<=\d)\s+(?=\d)", "│", normalized).split())


def locate(text, terms):
    if not terms or not isinstance(terms, list):
        raise ValueError("Missing anchors")
    s = compact(text)
    for term in terms:
        token = compact(term)
        # A number inside a different dose or percentage is not a match.
        before = r"(?<![\d.])" if token and token[0].isdigit() else ""
        after = r"(?!\d|\.\d)" if token and token[-1].isdigit() else ""
        if not token or not re.search(before + re.escape(token) + after, s):
            raise ValueError(f"Missing anchor {term!r}")
    return len(terms)


def capture(cache, name, meta, mime, hosts):
    if not re.fullmatch(r"[a-z0-9]+-[a-zA-Z0-9]+(?:-[a-zA-Z0-9]+)*", name):
        raise ValueError("Invalid capture name")
    url = meta["request"]
    if (
        not url.startswith(hosts)
        or meta["response"] != f"200 {url} {mime}"
        or datetime.fromisoformat(meta["observed"]).utcoffset() is None
        or json.loads((cache / f"{name}.log").read_bytes()) != meta
    ):
        raise ValueError(f"Changed receipt {name}")
    raw = (cache / f"{name}.raw").read_bytes()
    if (
        (mime == "application/pdf" and not raw.startswith(b"%PDF-"))
        or len(raw) != meta["size"]
        or digest(raw) != meta["sha256"]
    ):
        kind = "PDF" if mime == "application/pdf" else "registry"
        raise ValueError(f"Changed {kind} {name}")
    return raw


def pages(cache, name, meta, requested):
    raw = capture(
        cache,
        name,
        meta,
        "application/pdf",
        ("https://www.pmda.go.jp/", "https://www.ema.europa.eu/en/documents/"),
    )
    if not requested or min(requested) < 1:
        raise ValueError("Invalid PDF page")
    start, end = min(requested), max(requested)
    # Feed the verified bytes, not a path reopened after validation.
    text = subprocess.run(
        [
            "pdftotext",
            "-layout",
            "-enc",
            "UTF-8",
            "-f",
            str(start),
            "-l",
            str(end),
            "-",
            "-",
        ],
        input=raw,
        capture_output=True,
        check=True,
        timeout=90,
    ).stdout.decode()
    parts = text.split("\f")
    if len(parts) != end - start + 2 or parts[-1].strip():
        raise ValueError(f"Incomplete page range {name}")
    return {i: parts[i - start] for i in requested}


def body(cache, pid, record, source, memo):
    pmc = record["pmcid"]
    if not re.fullmatch(r"PMC[1-9][0-9]*", pmc) or record["xml_sha256"] != source:
        raise ValueError("Changed article reference")
    key = pid, pmc, source
    if key not in memo:
        raw = (cache / "review" / f"{pmc}.xml").read_bytes()
        if digest(raw) != source:
            raise ValueError(f"Changed XML {pid}")
        article = ET.fromstring(raw)
        if article.tag == "pmc-articleset":
            (article,) = article.findall("article")
        for kind, expected in (("pmid", pid), ("pmcid", pmc)):
            if (
                article.findtext(
                    f"./front/article-meta/article-id[@pub-id-type='{kind}']"
                )
                != expected
            ):
                raise ValueError("Wrong article")
        memo[key] = {
            str(i): "".join(p.itertext())
            for i, p in enumerate(article.findall("./body//p"), 1)
        }
    return memo[key]


def page_result(text, terms):
    if isinstance(terms, dict):
        # A pinned PDF and a blank text layer cannot substantiate a dose.
        if (
            text.strip()
            or set(terms) != {"visual_review"}
            or not terms["visual_review"].strip()
        ):
            raise ValueError("Unexpected scan or missing visual locator")
        return {"text_verified": False, "visual_review": terms["visual_review"]}
    return locate(text, terms)


def replay(cache, spec):
    trials = spec["trials"]
    if not trials:
        raise ValueError("Missing protocols")
    files = {k: checked_file(DATA, k, v) for k, v in spec["files"].items()}
    batches = {k: checked_file(BATCH, k, v) for k, v in spec["batches"].items()}
    requested = {}
    for t in trials:
        if not (t["pages"] or t.get("registry_terms")) or not t["condition_terms"]:
            raise ValueError("Missing study conditions or pages")
        for doc, anchors in t["pages"].items():
            if not anchors:
                raise ValueError("Missing protocol pages")
            requested.setdefault(doc, set()).update(map(int, anchors))
    if requested.keys() != spec["pdf"].keys():
        raise ValueError("Unbound document")
    texts = {}
    for tag, indices in requested.items():
        ref, keys = spec["pdf"][tag]
        meta = files[ref]
        for k in keys:
            meta = meta[k]
        texts[tag] = pages(cache, tag, meta, indices)
    registries = {}
    for tag, (ref, key) in spec.get("registries", {}).items():
        meta = files[ref][key]
        if meta["request"].startswith("https://clinicaltrials.gov/api/v2/studies/"):
            mime, host = (
                "application/json",
                "https://clinicaltrials.gov/api/v2/studies/",
            )
        else:
            mime, host = (
                "text/html; charset=UTF-8",
                "https://center6.umin.ac.jp/cgi-open-bin/ctr_e/",
            )
        registries[tag] = capture(cache, tag, meta, mime, host).decode()
    xml = {}
    hits = {}
    out = {}
    seen = set()
    for trial in trials:
        ref, key = trial["receipt"]
        if (ref, key) not in hits:
            hits[ref, key] = verify(files[ref][key], cache)
        pid = trial["pmid"]
        pair = sorted(trial["pair"])
        code = trial["protocol"]
        arm = (pid, *pair, trial["endpoint"])
        if code in out or arm in seen or len(set(pair)) != 2 or len(pair) != 2:
            raise ValueError("Duplicate or incomplete protocol")
        seen.add(arm)
        (paper,) = [a for a in hits[ref, key] if a["pmid"] == pid]
        abstract = paper.get("abstract") or ""
        (condition,) = [
            c
            for c in batches[trial["batch"]]["conditions"]
            if sorted(c["pair"]) == pair
            and c["pmid"] == pid
            and c["endpoint"] == trial["endpoint"]
        ]
        # A later condition-only batch can refer to an earlier abstract.
        record = batches[trial["batch"]]["papers"].get(pid)
        sha = digest(abstract.encode())
        if record and sha != record["abstract_sha256"]:
            raise ValueError(f"Changed abstract {pid}")
        extra = {}
        if condition["locator"] == "abstract":
            if condition["source_sha256"] != sha or "body_terms" in trial:
                raise ValueError("Wrong abstract locator or digest")
        else:
            if not record or not trial.get("body_terms"):
                raise ValueError("Missing full-text anchors or paper")
            rows = body(cache, pid, record, condition["source_sha256"], xml)
            extra["body"] = {
                i: locate(rows.get(i, ""), terms)
                for i, terms in trial["body_terms"].items()
            }
        if "registry_terms" in trial:
            if not trial["registry_terms"]:
                raise ValueError("Missing registry anchors")
            extra["registries"] = {
                tag: locate(registries[tag], terms)
                for tag, terms in trial["registry_terms"].items()
            }
        out[code] = {
            **extra,
            "pmid": pid,
            "pair": pair,
            "endpoint": trial["endpoint"],
            "abstract_terms": locate(abstract, trial["abstract_terms"]),
            "condition_terms": locate(
                condition["population"] + " " + condition["limits"],
                trial["condition_terms"],
            ),
            "pages": {
                name: {
                    p: page_result(texts[name][int(p)], terms)
                    for p, terms in rows.items()
                }
                for name, rows in trial["pages"].items()
            },
        }
    return {
        "scope": "protocol_anchors_only",
        "credit": False,
        "clinical_transfer": False,
        "documents": len(texts),
        "pages": sum(len(p) for p in texts.values()),
        "search_pages": len(hits),
        "records": out,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("spec", type=Path)
    args = parser.parse_args()
    raw = args.spec.read_bytes()
    print(
        json.dumps(
            {"spec_sha256": digest(raw), **replay(args.cache, json.loads(raw))},
            ensure_ascii=False,
            indent=2,
        )
    )
