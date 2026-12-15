"""Replay permit-specific document observations. Historical print readings are manual."""

import argparse
import json
import re
from hashlib import sha256
from html import unescape
from pathlib import Path

from tw_insert_history import pair
from tw_prescription_tables import verify_tables

from pharmacy_mcp.infrastructure.providers.tw_fields import field_evidence, load_fields
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs


def verify_text(raw, row):
    text = unescape(re.sub(r"<[^>]+>", " ", raw.decode()))
    text = re.sub(r"[.]{2,}|[…]{2,}|[-]{2,}", " ", text)
    text = " ".join(text.split())
    panel = text.split("有效成分及含量", 1)[1]
    active, other = panel.split("1.2 其他成分", 1)
    claims = row["observed_in_each_label"]
    if claims[-1]["kind"] == "dash":
        day, night = claims
        if (
            not active.strip().startswith(
                "Each Tablet Contains: " + day["basis"] + " " + night["basis"]
            )
            or day["label_ingredient"] + " " + day["printed"] + " -" not in active
        ):
            raise ValueError("Changed day/night columns")
    else:
        for claim in claims:
            headers = {
                "1 mL": ("Each ml contains：", "每ml中含有下列成分："),
                "1 tablet": ("每錠中含：",),
            }
            if (
                not active.strip().startswith(headers[claim["basis"]])
                or claim["label_ingredient"] + " " + claim["printed"] not in active
            ):
                raise ValueError("Changed strength or basis")
    if check := row.get("excipient_name_check"):
        excipients, sep, _ = other.partition("2 用途")
        if (
            not sep
            or "Cherry Essence" not in excipients
            or check["term"].casefold() in excipients.casefold()
        ):
            raise ValueError("Changed excipient text")


def verify_documents(folder, pdfs, row):
    p = row["permit"]
    captures = []
    for tag, observation in zip(
        ("first", "again"), row["electronic"]["captures"], strict=True
    ):
        raw = (folder / f"precautions-{tag}-{p}.html").read_bytes()
        if sha256(raw).hexdigest() != observation["sha256"]:
            raise ValueError("Changed electronic label")
        verify_text(raw, row)
        captures.append(raw)
    links = pair(p, *captures)["links"]
    for doc in row["history"]:
        i = doc["history_index"]
        if (
            links[i] != {"url": doc["url"], "filename": doc["filename"]}
            or doc["printed_permit"] != p
        ):
            raise ValueError("Different PDF link or permit")
        for observation in doc["observations"]:
            path = pdfs / f"{observation['capture']}-{p[6:-1]}-h{i}.pdf"
            if sha256(path.read_bytes()).hexdigest() != observation["sha256"]:
                raise ValueError("Changed historical PDF")


def replay(db, dates, folder, pdfs):
    book, _ = load_profiles("20261214bk")
    info, records = profile_inputs(db, list(book.prescription_tables))
    data = load_fields(info)
    if not data or {k: v for k, v in data.items() if k != "permits"} != json.loads(
        dates.read_bytes()
    ):
        raise ValueError("Snapshot or dates changed")
    verify_tables(folder, book)
    report = {}
    for record in records:
        p = record["permit"]
        product = book.resolve(record)
        table = product["prescription_table"]
        if not (table["missing_registry_units"] or table["missing_registry_amounts"]):
            continue
        row = field_evidence(data, product, record)
        if not row or product["mechanisms"] or product["interaction_queries"]:
            raise ValueError("Changed field or stop " + p)
        verify_documents(folder, pdfs, row)
        report[p] = {
            "stop": row["stop"],
            "registry_rows": [r["row"] for r in row["registry_gaps"]],
            "historical_pdfs": len(row["history"]),
        }
    if report.keys() != data["permits"].keys():
        raise ValueError("Changed cohort")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("db", "dates", "folder", "pdfs"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            replay(args.db, args.dates, args.folder, args.pdfs),
            ensure_ascii=False,
            indent=2,
        )
    )
