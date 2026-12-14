"""Reconcile the single-heading TFDA popup against the fixed electronic-label cohort."""

import argparse
import json
import re
from collections import Counter
from hashlib import sha256
from html import unescape
from pathlib import Path

from pharmacy_mcp.domain.models.tw_profile import PrescriptionTable
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs

COLUMNS = ("成分類別", "成分代碼", "成分名稱", "含量描述", "含量", "單位")


def extract_table(permit, raw):
    text = raw.decode("utf-8")
    start = 'data_popup="popup-element">'
    end = 'data-popup_close="popup-element"'
    if (
        text.count(f"<span>{permit}</span>") != 1
        or text.count(start) != 1
        or text.count(end) != 1
    ):
        raise ValueError("Changed TFDA identity or popup")
    block, sep, _ = text.split(start)[1].partition(end)
    tables = re.findall(r'<table class="table">(.*?)</table>', block, re.S)
    if (
        not sep
        or len(tables) != 2
        or block.count("<table") != 2
        or re.search(r"<(?:script|style|img|svg|iframe)\b|rowspan|colspan", block, re.I)
    ):
        raise ValueError("Ambiguous TFDA tables")
    match = re.fullmatch(
        r'\s*<thead>\s*<tr>\s*<th scope="col">處方標示</th>\s*<td>([^<]*)</td>\s*</tr>\s*</thead>\s*',
        tables[0],
    )
    header, sep, body = tables[1].partition("<tbody>")
    expected = (
        "<thead><tr>"
        + "".join(f'<thscope="col">{column}</th>' for column in COLUMNS)
        + "</tr></thead>"
    )
    if (
        not match
        or not sep
        or "".join(header.split()) != expected
        or not body.strip().endswith("</tbody>")
    ):
        raise ValueError("Changed TFDA table heading")
    rows = []
    for tr in re.findall(r"<tr>(.*?)</tr>", body, re.S):
        cells = re.findall(r'<td data-label="([^"]+)">([^<]*)</td>', tr)
        if (
            tuple(k for k, _ in cells) != COLUMNS
            or cells[0][1] != "主成分"
            or tr.count("<td") != len(COLUMNS)
        ):
            raise ValueError("Changed TFDA cell layout")
        rows.append(PrescriptionTable.key(tuple(unescape(v) for _, v in cells[1:])))
    if (
        not rows
        or body.count("<tr") != len(rows)
        or body.count("<td") != len(rows) * len(COLUMNS)
    ):
        raise ValueError("Missing table rows")
    return unescape(match[1]).strip(), tuple(rows), sha256(block.encode()).hexdigest()


def verify_tables(folder, book):
    for permit, table in book.prescription_tables.items():
        source = book.precautions.get(permit) or book.other_precautions[permit]
        for tag, receipt in zip(
            ("precautions-first", "precautions-again", "detail"),
            (*source.captures, table.detail),
            strict=True,
        ):
            raw = (folder / f"{tag}-{permit}.html").read_bytes()
            if sha256(raw).hexdigest() != receipt.sha256:
                raise ValueError("Changed source " + permit)
            heading, keys, block = extract_table(permit, raw)
            if (
                heading != table.heading
                or keys != table.row_keys
                or (tag == "detail" and block != table.block_sha256)
            ):
                raise ValueError("Changed table " + permit)


def replay(book, records):
    results = {}
    for record in records:
        p = record["permit"]
        result = book.resolve(record)
        view = result.get("prescription_table")
        if (
            not view
            or p in results
            or result["mechanisms"]
            or result["interaction_queries"]
        ):
            raise ValueError("Missing comparison or unsafe inference " + p)
        results[p] = view
    if results.keys() != book.prescription_tables.keys():
        raise ValueError("Changed cohort")
    return results


def report(db, folder=None):
    book, digest = load_profiles("20261214bk")
    if folder:
        verify_tables(folder, book)
    _, records = profile_inputs(db, sorted(book.prescription_tables))
    views = replay(book, records)

    def flagged(field):
        return [p for p, v in sorted(views.items()) if v[field]]

    return {
        "profile_sha256": digest,
        "permits": len(views),
        "display_rows": sum(
            len(v["registry_candidates_by_display_row"]) for v in views.values()
        ),
        "nonunique_rows": sum(v["nonunique_display_rows"] for v in views.values()),
        "multi_mark": flagged("multiple_registry_marks"),
        "nonunique": flagged("nonunique_display_rows"),
        "missing_amounts": flagged("missing_registry_amounts"),
        "missing_units": flagged("missing_registry_units"),
        "distinct_mark_counts": dict(
            sorted(
                Counter(len(v["registry_rows_by_mark"]) for v in views.values()).items()
            )
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path)
    parser.add_argument("--captures", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.db, args.captures), ensure_ascii=False, indent=2))
