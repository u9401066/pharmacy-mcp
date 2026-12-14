"""Compare captures to the frozen 14-permit extract review without carrying over claims."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from tw_basis_recheck import observation
from tw_gap_history import AUDITS, read_report
from tw_small_products import extract

from pharmacy_mcp.domain.models.tw_formulation import rows_digest
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs

PIN = "52747f12af1c3f4925157d778b0a157624161d9b5a2b4157847d794d753f69ed"


def baseline():
    raw = (AUDITS / "tw-extract-recheck-r11-v51.json").read_bytes()
    report = read_report(AUDITS, "tw-profile-gaps-r4-v51.json")
    data = json.loads(raw)
    gaps = json.loads(report)
    permits = {
        x["permit"] for x in gaps["gaps"] if x["missing_codes"] == ["9200004401"]
    }
    if (
        sha256(raw).hexdigest() != PIN
        or sha256(report).hexdigest() != data["baseline_sha256"]
        or gaps["profile_sha256"] != data["profile_sha256"]
        or len(permits) != 14
        or permits != data["held"].keys()
    ):
        raise ValueError("Unbound extract review")
    return data


def compare(folder, permit, index, prior):
    html = "/exportpdf/" in prior["url"]
    body, doc = observation(
        folder,
        f"{permit[-7:-1]}-{index}" + (".html" if html else ".pdf"),
        prior["url"],
        prior["role"],
    )
    if prior["role"] == "lookup_only":
        text = body.decode()
        if (
            'name="s_licence"' not in text
            or permit[-7:-1] in text
            or ">1.1</td>" in text
        ):
            return {**doc, "comparison": "check_new_page"}
    if doc["document_sha256"] == prior["document_sha256"]:
        return {**doc, "comparison": "same_bytes"}
    if html and "section_sha256" in prior:
        try:
            digest = sha256(extract(permit, body).encode()).hexdigest()
        except ValueError:
            return {**doc, "comparison": "review_document"}
        if digest == prior["section_sha256"]:
            return {**doc, "comparison": "same_section_only", "section_sha256": digest}
    return {**doc, "comparison": "review_document"}


def recheck(db, folder):
    data = baseline()
    book, digest = load_profiles("20261214t")
    meta, records = profile_inputs(db, sorted(data["held"]))
    if digest != data["profile_sha256"] or meta["snapshot"] != data["snapshot"]:
        raise ValueError("Expected r11 and profile 51")
    observations = {}
    for record in records:
        p = record["permit"]
        product = book.resolve(record)
        expected = data["held"][p]
        documents = expected["documents"]
        links = [
            (url, role)
            for edge in product["insert_links"]
            for key, role in (("insert_urls", "insert"), ("box_urls", "package"))
            for url in edge["attributes"][key]
        ]
        if not links:
            links = [("https://mcp.fda.gov.tw/exportpdf/" + p, "lookup_only")]
        if (
            product["mapping"] != "incomplete"
            or product.get("formulation_stop", "no_link_search_form")
            != expected["reason"]
            or rows_digest([c["raw"] for c in product["components"]])
            != expected["rows_sha256"]
            or links != [(d["url"], d["role"]) for d in documents]
        ):
            raise ValueError("Changed extract baseline " + p)
        observations[p] = [compare(folder, p, i, d) for i, d in enumerate(documents)]
    if observations.keys() != data["held"].keys():
        raise ValueError("Incomplete replay")
    return {
        "review_sha256": PIN,
        "observations": observations,
        "changed": [
            p
            for p, items in observations.items()
            if any(d["comparison"] != "same_bytes" for d in items)
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("db", "folder", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    result = recheck(args.db, args.folder)
    with args.output.open("x") as f:
        print(json.dumps(result, ensure_ascii=False, indent=2), file=f)
    if result["changed"]:
        raise SystemExit(2)
