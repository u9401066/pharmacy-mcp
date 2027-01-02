"""Bind reviewed J-STAGE PDFs to the publisher page and JaLC DOI metadata offline."""

import argparse
import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path


class Citation(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = {}

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        key = fields.get("name") or ""
        if tag == "meta" and key in {
            "citation_doi",
            "citation_volume",
            "citation_firstpage",
            "citation_pdf_url",
        }:
            if key in self.tags:
                raise ValueError("Ambiguous article metadata")
            self.tags[key] = fields["content"]


def bind(doi, metadata, html, url, pdf):
    article = Citation()
    article.feed(html.decode())
    tags = article.tags
    if not all(metadata.get(k) for k in ("doi", "first_page", "volume")) or (
        metadata["doi"] != doi
        or tags.get("citation_doi") != doi
        or tags.get("citation_volume") != str(metadata["volume"])
        or tags.get("citation_firstpage") != str(metadata["first_page"])
        or tags.get("citation_pdf_url") != url
        or not re.fullmatch(
            r"https://www\.jstage\.jst\.go\.jp/article/[\w./-]+/_pdf", url
        )
    ):
        raise ValueError("Publisher and DOI metadata disagree")
    if not pdf.startswith(b"%PDF-") or not pdf.rstrip().endswith(b"%%EOF"):
        raise ValueError("Missing or truncated PDF")
    pmids = [
        r["alternate_identifier"]
        for r in metadata.get("alternate_identifier_list", [])
        if r["type"] == "PMID"
    ]
    if len(pmids) > 1 or (pmids and not re.fullmatch("[1-9][0-9]*", pmids[0])):
        raise ValueError("Ambiguous PMID")
    return {
        "doi": doi,
        "registered_pmid": next(iter(pmids), None),
        "volume": metadata["volume"],
        "first_page": metadata["first_page"],
        "url": url,
        "pdf_sha256": hashlib.sha256(pdf).hexdigest(),
    }


def replay(cache, manifest):
    sources = manifest["sources"]

    def raw(key):
        row = sources[key]
        if (
            not re.fullmatch("[A-Za-z0-9_-]+", key)
            or not re.fullmatch(r"[A-Za-z0-9_-]+\.raw", row["file"])
            or row["http"] != 200
            or row.get("excluded")
        ):
            raise ValueError("Unusable capture")
        data = (cache / row["file"]).read_bytes()
        if (
            len(data) != row["bytes"]
            or hashlib.sha256(data).hexdigest() != row["sha256"]
        ):
            raise ValueError("Source drift")
        return data

    results = {}
    for doi, keys in manifest["articles"].items():
        jal, page, file = keys
        url = sources[file]["url"]
        if (
            sources[jal]["url"] != "https://api.japanlinkcenter.org/dois/" + doi
            or sources[page]["url"] != url.removesuffix("_pdf") + "_article/-char/ja/"
        ):
            raise ValueError("Unrelated article page")
        results[doi] = bind(
            doi, json.loads(raw(jal))["data"], raw(page), url, raw(file)
        )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            replay(args.cache, json.loads(args.manifest.read_bytes())),
            indent=2,
            ensure_ascii=False,
        )
    )
