"""Bind Crossref metadata to publisher abstracts without storing the article text."""

import argparse
import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path


class AbstractPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields = {}
        self.authors = []

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        name = fields.get("name", "")
        if tag != "meta":
            return
        if name == "dc.creator":
            self.authors.append(fields["content"].split(",")[0])
        elif name in {
            "citation_doi",
            "citation_volume",
            "citation_firstpage",
            "citation_lastpage",
            "citation_title",
            "citation_journal_title",
            "citation_publication_date",
            "dc.description",
        }:
            if name in self.fields:
                raise ValueError("Duplicate article field")
            self.fields[name] = fields["content"]


def bind(doi, metadata, raw):
    page = AbstractPage()
    page.feed(raw.decode())
    page.close()
    meta = page.fields
    abstract = meta.get("dc.description", "").strip()
    year = str(metadata["published"]["date-parts"][0][0])
    if (
        metadata["type"] != "journal-article"
        or metadata.get("update-to")
        or metadata["DOI"] != doi
        or meta["citation_doi"] != doi
        or metadata["title"] != [meta["citation_title"]]
        or metadata["container-title"] != [meta["citation_journal_title"]]
        or not meta["citation_publication_date"].startswith(year + "/")
        or metadata["volume"] != meta["citation_volume"]
        or metadata["page"]
        != meta["citation_firstpage"] + "-" + meta["citation_lastpage"]
        or not page.authors
        or page.authors != [a["family"] for a in metadata["author"]]
        or not abstract
    ):
        raise ValueError("Unmatched publisher record")
    return {
        "doi": doi,
        "url": "https://link.springer.com/article/" + doi,
        "source_level": "publisher_abstract",
        "journal": meta["citation_journal_title"],
        "year": int(year),
        "volume": metadata["volume"],
        "pages": metadata["page"],
        "authors": page.authors,
        "abstract_sha256": hashlib.sha256(abstract.encode()).hexdigest(),
    }


def replay(cache, manifest):
    def raw(key, url):
        source = manifest["sources"][key]
        if (
            not re.fullmatch(r"[A-Za-z0-9_-]+\.raw", source["file"])
            or source["http"] != 200
            or source["url"] != url
            or source.get("excluded")
        ):
            raise ValueError("Wrong capture")
        data = (cache / source["file"]).read_bytes()
        if (
            len(data) != source["bytes"]
            or hashlib.sha256(data).hexdigest() != source["sha256"]
        ):
            raise ValueError("Capture drift")
        return data

    return {
        doi: bind(
            doi,
            json.loads(raw(crossref, "https://api.crossref.org/works/" + doi))[
                "message"
            ],
            raw(publisher, "https://link.springer.com/article/" + doi),
        )
        for doi, (crossref, publisher) in manifest["articles"].items()
    }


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
