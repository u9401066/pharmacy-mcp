"""Find TFDA material-name evidence for a frozen list of unresolved codes.

Join 36 and 43 by permit, never by a product name or spelling similarity.
A result is a historical lead, not a formulation or supplier link.
"""

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from curation import read, validate

from pharmacy_mcp.infrastructure.storage.tw_graph import (
    PERMIT,
    _csv_file,
    connect,
    metadata,
)


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def rows(path, source, fields):
    if fingerprint(path) != source["sha256"]:
        raise ValueError("TFDA source mismatch")
    with _csv_file(path) as stream:
        reader = csv.DictReader(stream, strict=True)
        header = reader.fieldnames or []
        if len(set(header)) != len(header) or not {PERMIT, *fields}.issubset(header):
            raise ValueError("Invalid TFDA material header")
        count = 0
        for count, row in enumerate(reader, 1):
            if None in row or None in row.values():
                raise ValueError("Incomplete TFDA row")
            yield count, row[PERMIT].strip(), [row[k].strip() for k in fields]
    if count != source["rows"] or fingerprint(path) != source["sha256"]:
        raise ValueError("TFDA row count or fingerprint changed")


def material_names(path36, path43, sources, codes):
    """Keep duplicate and mixed rows out of the single-material index."""
    permits = defaultdict(list)
    for i, p, (kind, title, summary, status, date) in rows(
        path36,
        sources[36],
        ["許可證種類", "英文品名", "主成分略述", "註銷狀態", "註銷日期"],
    ):
        if not p:
            raise ValueError("Missing TFDA 36 permit")
        permits[p].append((i, kind, title, summary, status, date))
    components = defaultdict(list)
    for i, p, (code, name) in rows(path43, sources[43], ["成分代碼", "成分名稱"]):
        if p in permits and any(row[1] == "原料藥" for row in permits[p]):
            components[p].append((i, code, name))
    by_code = {code: [] for code in sorted(codes)}
    withheld = defaultdict(list)
    for p, parts in sorted(components.items()):
        # TFDA 36 can have one row per manufacturing stage. Only the
        # identity and cancellation fields are used, and all must agree.
        raw = permits[p]
        numbers = [v[0] for v in raw]
        _, _, title, summary, status, date = raw[0]
        for code in {k for _, k, _ in parts} & codes:
            if len({r[1:] for r in raw}) != 1:
                stop = "conflicting_registration"
            elif len(parts) != 1:
                stop = "multiple_component_rows"
            elif not title or not summary or parts[0][2] != summary:
                stop = "missing_or_conflicting_name"
            else:
                stop = None
            if stop:
                withheld[code].append(
                    {
                        "permit": p,
                        "reason": stop,
                        "rows36": numbers,
                        "rows43": [r[0] for r in parts],
                    }
                )
                continue
            by_code[code].append(
                {
                    "permit": p,
                    "rows36": numbers,
                    "row43": parts[0][0],
                    "english_title": title,
                    "registered_name": summary,
                    "cancellation": status or None,
                    "cancelled_on": date or None,
                }
            )
    result = {}
    for code, links in by_code.items():
        names = {(r["english_title"], r["registered_name"]) for r in links}
        reason = (
            "none" if not names else "multiple_names" if len(names) > 1 else "one_name"
        )
        result[code] = {"status": reason, "records": links, "withheld": withheld[code]}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("gaps", "graph", "tfda36", "tfda43", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    report, digest = read(args.gaps)
    validate(report)
    by_code = defaultdict(list)
    for gap in report["gaps"]:
        for code in sorted(set(gap["missing_codes"])):
            by_code[code].append(gap["permit"])
    with closing(connect(args.graph)) as db:
        info = metadata(db)
    sources = {s["id"]: s for s in info["sources"] if s["id"] in (36, 43)}
    evidence = material_names(args.tfda36, args.tfda43, sources, set(by_code))
    result = {
        code: {"permits": sorted(by_code[code]), **item}
        for code, item in evidence.items()
    }
    data = {
        "scope": "name_leads_only",
        "gap_sha256": digest,
        "cohort_sha256": report["cohort_sha256"],
        "snapshot": info["snapshot"],
        "indexed_at": info["indexed_at"],
        "sources": sources,
        "counts": Counter(r["status"] for r in result.values()),
        "codes": result,
    }
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print(len(by_code), data["counts"])


if __name__ == "__main__":
    main()
