"""Replay specific PMDA pages and PubMed observations without assigning credit."""

import argparse
import hashlib
import json
import re
import runpy
import subprocess
import unicodedata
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
    return "".join(unicodedata.normalize("NFKC", text).casefold().split())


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


def pages(cache, name, meta, requested):
    if not re.fullmatch(r"[a-z0-9]+-[a-zA-Z0-9]+", name):
        raise ValueError("Invalid PMDA capture name")
    url = meta["request"]
    if (
        not url.startswith("https://www.pmda.go.jp/")
        or meta["response"] != f"200 {url} application/pdf"
        or datetime.fromisoformat(meta["observed"]).utcoffset() is None
        or json.loads((cache / f"{name}.log").read_bytes()) != meta
    ):
        raise ValueError(f"Changed receipt {name}")
    raw = (cache / f"{name}.raw").read_bytes()
    if (
        not raw.startswith(b"%PDF-")
        or len(raw) != meta["size"]
        or digest(raw) != meta["sha256"]
    ):
        raise ValueError(f"Changed PDF {name}")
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


def replay(cache, spec):
    trials = spec["trials"]
    if not trials:
        raise ValueError("Missing protocols")
    files = {k: checked_file(DATA, k, v) for k, v in spec["files"].items()}
    batches = {k: checked_file(BATCH, k, v) for k, v in spec["batches"].items()}
    requested = {}
    for t in trials:
        if not t["pages"] or not t["condition_terms"]:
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
        if (
            condition["locator"] != "abstract"
            or digest(abstract.encode()) != condition["source_sha256"]
        ):
            raise ValueError(f"Changed abstract {pid}")
        out[code] = {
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
                    p: locate(texts[name][int(p)], terms) for p, terms in rows.items()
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
