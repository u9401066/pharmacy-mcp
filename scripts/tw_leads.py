"""Plan public searches and triage local sheet exports. No network or index writes."""

import argparse
import csv
import io
import json
import re
from collections import Counter
from contextlib import closing
from datetime import date
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode

from curation import read, validate

from pharmacy_mcp.domain.models.tw_graph import normalize
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import _edges, connect, metadata
from pharmacy_mcp.infrastructure.storage.tw_label_html import _Anchors


def plan(db, report):
    validate(report)
    info = metadata(db)
    book, digest = load_profiles()
    if (
        info["snapshot"] != report["snapshot"]
        or digest != report["profile_sha256"]
        or report["source"] not in info["sources"]
    ):
        raise ValueError("Wrong snapshot or profile")
    items = []
    for gap in report["gaps"]:
        record = _edges(db, gap["permit"])
        product = book.resolve({**record, "facts": [], "facts_truncated": False})
        components = product["components"]
        if (
            record["edges_truncated"]
            or gap["rows"] != [x["row"] for x in components]
            or product["mapping"] != gap["mapping"]
        ):
            raise ValueError("Gap no longer matches TFDA rows")
        permit = gap["permit"]
        titles = sorted(
            {
                e["attributes"]["中文品名"]
                for e in record["edges"]
                if e["source"] in {36, 37} and e["attributes"].get("中文品名")
            }
        )
        queries = [
            f'site:gov.tw "{permit}" 仿單',
            f'site:org.tw "{permit}" 藥品',
            f'site:edu.tw "{permit}" 藥劑部',
            f'site:com.tw "{permit}" 產品',
            f'site:docs.google.com/spreadsheets "{permit}"',
            f'"{permit}" filetype:xlsx',
        ]
        for title in titles:
            queries.extend(
                [f'"{title}" 醫院 藥品異動 filetype:pdf', f'"{title}" 藥廠 仿單']
            )
        missing = sorted(
            {
                x["raw"]["成分名稱"]
                for x in components
                if not x["ingredient"] and x["raw"]["成分名稱"]
            }
        )
        queries.extend(f'"{name}" 醫院 學名' for name in missing)
        items.append(
            {
                "permit": permit,
                "forms": product["tw_forms"],
                "stop": gap["stop_reasons"],
                "rows": gap["rows"],
                "queries": queries,
            }
        )
    return {"snapshot": info["snapshot"], "profile": digest, "search_only": items}


def classify(record, code, name, form):
    if record["edges_truncated"]:
        return "stop_truncated"
    forms = {
        normalize(e["attributes"]["劑型"])
        for e in record["edges"]
        if e["source"] in {36, 37} and e["attributes"].get("劑型")
    }
    found = [
        e
        for e in record["edges"]
        if e["source"] == 43 and e["attributes"]["成分代碼"] == code
    ]
    if not forms or not found:
        return "stop_missing"
    if forms != {normalize(form)} or any(
        normalize(e["attributes"]["成分名稱"]) != normalize(name) for e in found
    ):
        return "stop_conflict"
    if len(found) != 1:
        return "stop_duplicate"
    return "candidate_only"


def sheet(db, payload, locator, observed):
    # Keep even authorized sheet IDs private. No web request, worksheet text or URL in output.
    if not re.fullmatch(
        r"https://docs\.google\.com/spreadsheets/d/(?:[A-Za-z0-9_-]+/edit#gid=[0-9]+|e/[A-Za-z0-9_-]+/pub\?gid=[0-9]+&single=true&output=csv)",
        locator,
    ):
        raise ValueError("Use a sheet locator with gid and no credentials")
    if len(payload) > 5_000_000:
        raise ValueError("Oversized export")
    reader = csv.reader(
        io.StringIO(payload.decode("utf-8-sig"), newline=""), strict=True
    )
    if next(reader, None) != ["permit", "form", "code", "name"]:
        raise ValueError("Unexpected columns")
    rows = []
    seen = Counter()
    for number, row in enumerate(reader, 2):
        if len(row) != 4 or any(
            not x.strip()
            or len(x) > 256
            or x.strip().startswith(("=", "+", "-", "@"))
            or not x.isprintable()
            for x in row
        ):
            raise ValueError(f"Invalid sheet record {number}")
        permit, form, code, name = map(str.strip, row)
        if not re.fullmatch(r"[一-鿿]{2,12}第[0-9]{6}號", permit) or not re.fullmatch(
            "[0-9]{10}", code
        ):
            raise ValueError(f"Invalid identifier at {number}")
        status = classify(_edges(db, permit), code, name, form)
        seen[permit, code] += 1
        rows.append((number, permit, code, status))
    if not rows:
        raise ValueError("Empty export")
    return {
        "snapshot": metadata(db)["snapshot"],
        "observed": observed.isoformat(),
        "locator_sha256": sha256(locator.encode()).hexdigest(),
        "csv_sha256": sha256(payload).hexdigest(),
        "records": [
            {
                "row": number,
                "status": "stop_duplicate"
                if seen[permit, code] > 1 and status == "candidate_only"
                else status,
            }
            for number, permit, code, status in rows
        ],
    }


class HospitalTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cell = None
        self.cells = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag == "td" and dict(attrs).get("data-th") == "藥品資訊":
            if self.cell is not None:
                raise ValueError("Nested cell")
            self.cell = []
        if tag == "br" and self.cell is not None:
            self.cell.append("\n")

    def handle_data(self, data):
        if data.strip():
            self.text.append(data.strip())
            if self.cell is not None:
                self.cell.append(data.strip())

    def handle_endtag(self, tag):
        if tag == "td" and self.cell is not None:
            self.cells.append("".join(self.cell).strip().splitlines())
            self.cell = None


def hospital(payload, keyword, observed):
    """Replay a single public CGMH result page. Never select a local-code winner."""
    if len(payload) > 5_000_000 or not re.fullmatch("[a-zA-Z0-9 -]{2,80}", keyword):
        raise ValueError("Invalid public search input")
    table = HospitalTable()
    table.feed(payload.decode("utf-8-sig"))
    table.close()
    if (
        table.cell is not None
        or table.text.count("查詢關鍵字") != 1
        or table.text[table.text.index("查詢關鍵字") + 1 :][:1] != [keyword]
        or bool(table.cells) == ("查無相關資訊!" in table.text)
    ):
        raise ValueError("Unrecognized hospital search page")
    rows = []
    for number, parts in enumerate(table.cells, 1):
        if (
            len(parts) < 4
            or not re.fullmatch("[A-Z0-9]{3,16}", parts[0])
            or not parts[1].startswith("商品名：")
            or not parts[2].startswith("學名：")
            or not parts[-1].startswith("異動日期：")
        ):
            raise ValueError("Changed hospital columns")
        rows.append(
            {
                "ordinal": number,
                "local_code": parts[0],
                "change_date": date.fromisoformat(parts[-1][5:]).isoformat(),
                "product_sha256": sha256("\n".join(parts[1:3]).encode()).hexdigest(),
            }
        )
    counts = Counter(r["local_code"] for r in rows)
    for row in rows:
        row["status"] = (
            "stop_multiple_products"
            if counts[row["local_code"]] > 1
            else "candidate_only"
        )
    return {
        "url": "https://www.cgmh.org.tw/tw/Services/DrugSearch?"
        + urlencode({"keyword": keyword}),
        "observed": observed.isoformat(),
        "html_sha256": sha256(payload).hexdigest(),
        "scope": "CGMH",
        "status": "review" if rows else "no_result_on_page",
        "rows": rows,
    }


EXPORT = "https://mcp.fda.gov.tw/exportpdf/"


def page_receipt(folder, permit):
    """Record only the locator and form structure. Never promote an insert."""
    if not re.fullmatch(r"[一-鿿]{2,12}第[0-9]{6}號", permit):
        raise ValueError("Expected full permit")
    path = folder / (permit + ".raw")
    if (
        path.is_symlink()
        or not path.is_file()
        or not 0 < path.stat().st_size <= 5_000_000
    ):
        raise ValueError(f"Missing or invalid capture for {permit}")
    payload = path.read_bytes()
    html = payload.decode("utf-8-sig")
    parser = _Anchors()
    parser.feed(html)
    parser.close()
    search = "<title>藥品仿單查詢平台-西藥品仿單資料查詢</title>" in html
    if search and parser.permits == [""] and not parser.sections:
        status = "search_form"
    elif (
        not search
        and parser.permits == [permit]
        and parser.sections.get("1") == "成分"
        and "<title>藥品仿單查詢平台-仿單資料</title>" in html
    ):
        status = "candidate_only"
    else:
        status = "stop_unverified"
    return {
        "permit": permit,
        "requested_url": EXPORT + permit,
        "sha256": sha256(payload).hexdigest(),
        "status": status,
    }


def insert_pages(db, report, folder, observed, control):
    """Compare frozen unresolved permits against a separately identified snapshot."""
    permits = validate(report)
    info = metadata(db)
    (source,) = [s for s in info["sources"] if s["id"] == 39]
    rows = []
    check = page_receipt(folder, control)
    if control in permits or check["status"] != "candidate_only":
        raise ValueError("Invalid positive control")
    for permit in [control, *sorted(permits)]:
        record = _edges(db, permit)
        edges = record["edges"]
        if record["edges_truncated"] or not {37, 43}.issubset(
            {e["source"] for e in edges}
        ):
            raise ValueError("Missing product or incomplete graph")
        documents = [e for e in edges if e["source"] == 39]
        links = [url for edge in documents for url in edge["attributes"]["insert_urls"]]
        if permit == control:
            if links != [EXPORT + permit]:
                raise ValueError("Unbound positive control")
        elif not links:
            rows.append(
                {
                    **page_receipt(folder, permit),
                    "tfda39_rows": [e["row"] for e in documents],
                    "box_links": sum(
                        len(e["attributes"]["box_urls"]) for e in documents
                    ),
                }
            )
    return {
        "observed": observed.isoformat(),
        "snapshot": info["snapshot"],
        "tfda39": source["sha256"],
        "baseline_snapshot": report["snapshot"],
        "cohort_sha256": report["cohort_sha256"],
        "cohort": report["permits"],
        "unresolved": len(permits),
        "without_insert_url": len(rows),
        "control": check,
        "counts": dict(Counter(r["status"] for r in rows)),
        "records": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="mode", required=True)
    for name in ("plan", "sheet", "insert-pages"):
        cmd = actions.add_parser(name)
        cmd.add_argument("db", type=Path)
        cmd.add_argument("source", type=Path)
        cmd.add_argument("output", type=Path)
        if name == "insert-pages":
            cmd.add_argument("--captures", type=Path, required=True)
            cmd.add_argument("--control", required=True)
            cmd.add_argument("--observed", type=date.fromisoformat, required=True)
        if name == "sheet":
            cmd.add_argument("--locator-file", type=Path, required=True)
            cmd.add_argument("--observed", type=date.fromisoformat, required=True)
    hospital_cmd = actions.add_parser("hospital")
    hospital_cmd.add_argument("source", type=Path)
    hospital_cmd.add_argument("keyword")
    hospital_cmd.add_argument("output", type=Path)
    hospital_cmd.add_argument("--observed", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    if args.mode == "hospital":
        with args.source.open("rb") as stream:
            result = hospital(stream.read(5_000_001), args.keyword, args.observed)
    else:
        with closing(connect(args.db)) as db:
            if args.mode == "insert-pages":
                report, digest = read(args.source)
                result = {
                    **insert_pages(
                        db, report, args.captures, args.observed, args.control
                    ),
                    "report_sha256": digest,
                }
            elif args.mode == "plan":
                report, digest = read(args.source)
                result = {**plan(db, report), "report_sha256": digest}
            else:
                with args.source.open("rb") as stream:
                    result = sheet(
                        db,
                        stream.read(5_000_001),
                        args.locator_file.read_text().strip(),
                        args.observed,
                    )
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
