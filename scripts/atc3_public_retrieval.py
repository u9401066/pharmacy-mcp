"""Replay public literature receipts. A DOI or a PDF link never establishes exposure."""

import argparse
import json
import re
import runpy
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

BASE = Path(__file__).parent
CHECK = runpy.run_path(str(BASE / "atc3_index_recovery.py"))
REPO = runpy.run_path(str(BASE / "atc3_repository_access.py"))
P = CHECK["M"]["P"]
read, sha = P["read"], P["sha"]


def classify(status, body, kind):
    if status == 0:
        if body is not None:
            raise ValueError("Unexpected body for failed transport")
        return "no_http_response"
    if not 100 <= status <= 599 or body is None:
        raise ValueError("Missing HTTP evidence")
    if status != 200:
        return f"http_{status}"
    if not body:
        return "empty_body"
    if body.startswith(b"%PDF-"):
        return "inspect_pdf" if b"%%EOF" in body[-1024:] else "incomplete_pdf"
    if kind == "pdf":
        return "not_pdf"
    if kind in {"openaire", "crossref"}:
        record = json.loads(body)
        if (
            not isinstance(record, dict)
            or ("response" if kind == "openaire" else "message") not in record
        ):
            raise ValueError("Unexpected metadata")
        return "metadata"
    return "catalogue" if kind == "catalogue" else "inspect_page"


def match(article, crossref, openaire):
    """Fail closed on homonyms and conflicting publication dates."""
    if crossref is None:
        return {"state": "no_crossref_record"}
    doi = article.get("doi", "")
    message = crossref["message"]
    candidates = message.get("items", [message])
    title = CHECK["title_key"](article["title"])
    hits = [
        i
        for i in candidates
        if (
            bool(doi)
            and (i.get("DOI") or "").casefold() == doi.casefold()
            or not doi
            and title
            and any(CHECK["title_key"](t) == title for t in i.get("title", []))
        )
    ]
    if len(hits) != 1:
        return {"state": "no_unique_record", "hits": len(hits)}
    row = hits[0]
    result = CHECK["crosscheck"](article, doi or row["DOI"], row)
    result["doi"] = row["DOI"]
    result["pubmed_year"] = article["year"]
    result["matches"]["volume"] = (
        bool(article["volume"]) and row.get("volume") == article["volume"]
    )
    result["matches"]["author"] = bool(
        row.get("author")
        and article.get("authors_full")
        and article["authors_full"][0].get("last_name")
    ) and CHECK["title_key"](row["author"][0].get("family", "")) == CHECK["title_key"](
        article["authors_full"][0]["last_name"]
    )
    result["openaire"] = None
    if openaire and str(openaire["response"]["header"]["total"]["$"]) == "1":
        result["openaire"] = REPO["compare"](dict(article, doi=row["DOI"]), openaire)
    if result["state"] == "metadata_match" and (
        not all(result["matches"].values())
        or (result["openaire"] or {}).get("state") != "metadata_match"
    ):
        result["state"] = "manual_review"
    result["doi_source"] = "pubmed" if doi else "title_candidate"
    return result


def audit(cache, gate, manifest):
    pre = P["replay"](cache, gate)
    raw = read(manifest)
    date.fromisoformat(raw["observed"])
    targets = raw["articles"]
    if not targets or not targets.keys() <= pre["records"].keys():
        raise ValueError("Unknown publication")
    rows = {}
    files = set()
    counts = Counter()
    pages = {}
    for pid, receipts in targets.items():
        if not receipts:
            raise ValueError("Missing retrieval attempt")
        bound = pre["records"][pid]
        search = bound["current"][0]
        if search not in pages:
            f = cache / "hits" / f"{search}.json"
            if sha(f) != pre["current_sha256"][search]:
                raise ValueError("Changed PubMed page")
            pages[search] = {i["pmid"]: i for i in read(f)["items"]}
        article = pages[search][pid]
        sources = {}
        attempts = {}
        for key, record in receipts.items():
            if not re.fullmatch(r"[a-z0-9]+-[a-z0-9]+\.raw", key) or key in files:
                raise ValueError("Repeated or invalid receipt")
            files.add(key)
            path = cache / key
            if (
                path.is_symlink()
                or (
                    path.exists()
                    and (
                        sha(path) != record["sha256"]
                        or path.stat().st_size != record["size"]
                    )
                )
                or (
                    not path.exists()
                    and (record["sha256"] is not None or record["size"] != 0)
                )
            ):
                raise ValueError("Changed public response")
            kind = record["kind"]
            if (
                kind not in {"crossref", "openaire", "pdf", "page", "catalogue"}
                or urlsplit(record["request"]).scheme != "https"
            ):
                raise ValueError("Unexpected public source")
            state = classify(
                record["http"], path.read_bytes() if path.exists() else None, kind
            )
            attempts[key] = state
            counts[state] += 1
            if state == "metadata":
                host = {"openaire": "api.openaire.eu", "crossref": "api.crossref.org"}[
                    kind
                ]
                if kind in sources or any(
                    urlsplit(record[k]).hostname != host
                    for k in ("request", "resolved")
                ):
                    raise ValueError("Ambiguous metadata provider")
                sources[kind] = read(path)
        rows[pid] = {
            "search": search,
            "holds": bound["holds"],
            "abstract_sha256": bound["abstract_sha256"],
            "attempts": attempts,
            "bibliography": match(
                article, sources.get("crossref"), sources.get("openaire")
            ),
        }
    return {
        "scope": "retrieval_only",
        "credit": False,
        "clinical_transfer": False,
        "manifest_sha256": sha(manifest),
        "gate_sha256": sha(gate),
        "through": pre["through"],
        "pages": len(pages),
        "counts": dict(sorted(counts.items())),
        "records": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("cache", "gate", "manifest"):
        parser.add_argument(key, type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2, ensure_ascii=False))
