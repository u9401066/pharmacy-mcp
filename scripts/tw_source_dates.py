"""Bind TFDA header dates to unchanged CSV snapshots by replaying entire exports."""

import argparse
import csv
import hashlib
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from pharmacy_mcp.infrastructure.storage.tw_graph import MAX_BYTES, SOURCES, _csv_file

BASE = "https://data.fda.gov.tw/data/opendata/export/"
HEADER = re.compile(
    r'<\?xml version="1.0" encoding="utf-8" \?><\?Information 最後更新日期="(\d{4}/\d{2}/\d{2})" \?><dataList>'
)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def supplement(path, previous):
    number = path.stem
    fmt = path.suffix[1:]
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Oversized export")
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            members = archive.infolist()
            if (
                len(members) != 1
                or members[0].file_size > MAX_BYTES
                or members[0].filename
                != number + {"xml": "_1.xml", "json": "_5.json"}[fmt]
            ):
                raise ValueError("Unexpected archive member")
            raw = archive.read(members[0])
    else:
        raw = path.read_bytes()
    digest = sha(path)
    if previous is not None and previous["sha256"] != digest:
        raise ValueError("Changed observation")
    observed = (
        previous["observed_at"]
        if previous is not None
        else datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat()
    )
    return raw.decode("utf-8-sig"), {
        "url": f"{BASE}{number}/{fmt}",
        "sha256": digest,
        "observed_at": observed,
    }


def xml_rows(text, columns):
    root = None
    for event, element in ET.iterparse(io.StringIO(text), events=("start", "end")):
        if root is None:
            root = element
        if event == "end" and element.tag == "rows":
            if (
                len(root) == 0
                or root[0] is not element
                or element.attrib
                or element.text
                or element.tail
                or [item.tag for item in element] != columns
                or any(len(item) or item.attrib or item.tail for item in element)
            ):
                raise ValueError("Unexpected XML row")
            yield [item.text or "" for item in element]
            root.remove(element)
    if root is None or root.tag != "dataList" or root.text or len(root):
        raise ValueError("Unexpected XML structure")


def compare(path, text, ingredients=None):
    header = HEADER.match(text)
    if not header or "<!DOCTYPE" in text or text.count("<?") != 2:
        raise ValueError("Unexpected XML header")
    declared = datetime.strptime(header[1], "%Y/%m/%d").date().isoformat()
    rows = nulls = missing_units = 0
    with _csv_file(path) as stream:
        reader = csv.reader(stream, strict=True)
        columns = next(reader)
        if len(columns) != len(set(columns)):
            raise ValueError("Duplicate column")
        for rows, (csv_row, xml_row) in enumerate(
            zip(reader, xml_rows(text, columns), strict=True), 1
        ):
            # XML 1.0 normalizes line endings even inside CDATA.
            if [
                v.replace("\r\n", "\n").replace("\r", "\n") for v in csv_row
            ] != xml_row:
                raise ValueError(f"XML differs at {path.name} row {rows}")
            if ingredients is not None:
                item = ingredients[rows - 1]
                if item["含量"] is None and csv_row[columns.index("含量")] == "":
                    nulls += 1
                    item = {**item, "含量": ""}
                if item != dict(zip(columns, csv_row, strict=True)):
                    raise ValueError(f"JSON differs at row {rows}")
                missing_units += item["含量單位"] == ""
    if not rows or (ingredients is not None and rows != len(ingredients)):
        raise ValueError("Unexpected record count")
    return declared, rows, nulls, missing_units


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def build(raw, folder, selection, previous):
    receipt = json.loads(selection.read_bytes())
    if [s["source"] for s in receipt["sources"]] != list(SOURCES):
        raise ValueError("Incomplete source set")
    sources = []
    for s in receipt["sources"]:
        number = s["source"]
        path = raw / f"tfda-{number}.csv"
        if not (
            s["status"] == "unchanged"
            and s["url"] == f"{BASE}{number}/csv"
            and s["previous_sha256"]
            == s["received_sha256"]
            == s["selected_sha256"]
            == sha(path)
        ):
            raise ValueError("Requires an unchanged, directly observed CSV")
        prior = previous["exports"][len(sources)] if previous else {}
        xml, meta = supplement(folder / f"{number}.xml", prior.get("xml"))
        entry = {
            "id": number,
            "csv_sha256": s["selected_sha256"],
            "csv_retrieved_at": s["retrieved_at"],
            "xml": meta,
        }
        ingredients = None
        if number == 43:
            payload, entry["json"] = supplement(folder / "43.json", prior.get("json"))
            ingredients = json.loads(payload, object_pairs_hook=unique)
            if not isinstance(ingredients, list):
                raise ValueError("Expected ingredient rows")
        declared, rows, nulls, units = compare(path, xml, ingredients)
        entry.update(xml_declared_update=declared, rows=rows)
        if number == 43:
            entry.update(json_null_amounts=nulls, empty_units=units)
        sources.append(entry)
    result = {
        "schema": "tw-source-dates/1",
        "snapshot": receipt["previous_snapshot"],
        "selection_sha256": sha(selection),
        "exports": sources,
    }
    if previous is not None and previous != result:
        raise ValueError("Replay differs")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("raw", "folder", "selection", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    result = build(
        args.raw,
        args.folder,
        args.selection,
        json.loads(args.replay.read_bytes()) if args.replay else None,
    )
    with args.output.open("x", encoding="utf-8") as out:
        print(json.dumps(result, ensure_ascii=False, indent=2), file=out)
