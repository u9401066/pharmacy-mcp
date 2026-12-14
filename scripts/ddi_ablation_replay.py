"""Replay AXAFA-AFNET 5 Table 3 against the linked trial, never pool definitions."""

import argparse
import hashlib
import re
from pathlib import Path

from defusedxml.ElementTree import fromstring

from pharmacy_mcp.domain.models.ddi import DDIFilters
from pharmacy_mcp.infrastructure.providers.ddi import load_graph


def counts(rows):
    """Require a unique header, consistent denominators and patient counts per row."""
    header, *body = rows
    if header != ["", "All patients", "Apixaban", "VKA"]:
        raise ValueError("Changed treatment columns")

    def cells(label, pattern):
        matches = [row[1:] for row in body if row and row[0] == label]
        if len(matches) != 1 or len(matches[0]) != 3:
            raise ValueError("Missing or repeated endpoint")
        result = []
        for value in matches[0]:
            match = re.fullmatch(pattern, value)
            if not match:
                raise ValueError("Unexpected patient count")
            result.append(int(match[1]))
        if result[0] != sum(result[1:]):
            raise ValueError("Inconsistent arm totals")
        return result[1:]

    sizes = cells(
        "Patients with primary endpoint: composite of all-cause death, stroke or major bleeding",
        r"\d+/([1-9]\d*) \([\d.]+%\)(?:, .+)?",
    )
    result = {}
    for key, values in (
        ("n", sizes),
        ("barc_2_5", cells("Major bleeding (BARC 2–5)", r"(\d+) \([\d.]+%\)")),
        ("isth_major", cells("ISTH major bleeding", r"(\d+) \([\d.]+%\)")),
    ):
        for arm, value, size in zip(("apixaban", "vka"), values, sizes, strict=True):
            if value > size:
                raise ValueError("Events exceed arm size")
            result[f"{arm}_{key}"] = value
    return result


def verify(raw):
    page = load_graph().lookup("apixaban", DDIFilters(partner="heparin"), 50)
    pmid = "29579168"
    ref = page["research"][pmid]
    if hashlib.sha256(raw).hexdigest() != ref["xml_sha256"]:
        raise ValueError("Changed source")
    root = fromstring(raw)
    if root.findtext("./front/article-meta/article-id[@pub-id-type='pmid']") != pmid:
        raise ValueError("Wrong article")
    (table,) = root.findall("./body//table-wrap[@id='ehy176-T3']")
    rows = [
        [" ".join("".join(cell.itertext()).split()) for cell in row]
        for row in table.findall(".//tr")
    ]
    data = counts(rows)
    (trial,) = [s for c in page["claims"] for s in c["studies"] if s["pmid"] == pmid]
    if (
        page["truncated"]
        or trial["measurements"] != data
        or not trial["locator"].startswith("Table 3 ")
    ):
        raise ValueError("Check clinical definitions and denominators")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xml", type=Path)
    print(verify(parser.parse_args().xml.read_bytes()))
