"""Bounded, offline intake of a frozen, locally obtained TFDA 42 cohort."""

import argparse
import hashlib
import json
from contextlib import closing
from datetime import date
from pathlib import Path

from PIL import Image

from pharmacy_mcp.domain.models.appearance import PhotoRecord, aligned, public_url
from pharmacy_mcp.infrastructure.storage.photo_archive import (
    Batch,
    read_image,
    signature,
)
from pharmacy_mcp.infrastructure.storage.tw_graph import connect, metadata


def intake(graph: Path, cohort: Path, folder: Path, observed: str, output: Path):
    """Read files named by TFDA 42 row. Do not fetch, repair or publish images."""
    date.fromisoformat(observed)
    plan = json.loads(cohort.read_bytes())
    members = [member for group in plan["photo_groups"] for member in group["members"]]
    records = []
    skipped = []
    seen = set()
    with closing(connect(graph)) as db:
        if metadata(db)["snapshot"] != plan["snapshot"]:
            raise ValueError("Unexpected graph snapshot.")
        for item in members:
            row = item["row"]
            if type(row) is not int or row <= 0 or row in seen:
                raise ValueError("Invalid or duplicate source row.")
            seen.add(row)
            rows = db.execute(
                "SELECT body FROM edges JOIN listed ON listed.id=edges.permit WHERE source=42 AND row_no=? AND permit=?",
                (row, item["permit"]),
            ).fetchall()
            if (
                len(rows) != 1
                or not (attrs := aligned(json.loads(rows[0][0])))
                or not public_url(attrs)
                or public_url(attrs) != item["locator"]
            ):
                raise ValueError("Listing or source URL mismatch.")
            path = folder / str(row)
            try:
                data = read_image(path)
            except (ValueError, OSError):
                skipped.append(
                    {
                        "row": row,
                        "reason": "missing_or_unreadable",
                        "next": "retrieve_original_within_byte_limit",
                    }
                )
                continue
            sha = hashlib.sha256(data).hexdigest()
            try:
                signature(data)
            except (
                ValueError,
                OSError,
                SyntaxError,
                Image.DecompressionBombError,
            ) as exc:
                skipped.append(
                    {
                        "row": row,
                        "sha256": sha,
                        "bytes": len(data),
                        "reason": "image_guard",
                        "guard": str(exc)
                        if str(exc)
                        in {
                            "Require one bounded frame.",
                            "Insufficient image contrast.",
                        }
                        else "decode_failed",
                        "next": "inspect_source_within_decoder_policy",
                    }
                )
                continue
            records.append(
                PhotoRecord(
                    **item,
                    sha256=sha,
                    source="tfda42",
                    observed=observed,
                    attribution="衛生福利部食品藥物管理署 TFDA 42 外觀圖檔連結",
                    license="unverified",
                    view="source",
                )
            )
    output.mkdir()
    if records:
        batch = Batch(snapshot=plan["snapshot"], records=records)
        (output / "batch.json").write_text(
            batch.model_dump_json(indent=2) + "\n", encoding="utf-8"
        )
    status = {
        "cohort_sha256": hashlib.sha256(cohort.read_bytes()).hexdigest(),
        "observed": observed,
        "planned": len(members),
        "accepted": len(records),
        "distinct_files": len({x.sha256 for x in records}),
        "excluded": skipped,
    }
    (output / "status.json").write_text(
        json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(status)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("graph", "cohort", "folder", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--observed", required=True)
    args = parser.parse_args()
    intake(args.graph, args.cohort, args.folder, args.observed, args.output)
