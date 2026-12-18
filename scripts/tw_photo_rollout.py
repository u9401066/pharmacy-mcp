"""Bounded local batches from the frozen TFDA URL queue, never called by the agent."""

import argparse
import hashlib
import json
from collections import Counter
from contextlib import closing
from datetime import date
from pathlib import Path

import httpx
from PIL import Image

from pharmacy_mcp.domain.models.appearance import (
    PhotoRecord,
    link_list,
    listed_appearance,
)
from pharmacy_mcp.infrastructure.storage.photo_archive import (
    Batch,
    read_image,
    signature,
)
from pharmacy_mcp.infrastructure.storage.tw_graph import connect, metadata

ROOT = (
    Path(__file__).resolve().parents[1] / "docs/architecture/audits/tw-tablet-20261218"
)


def selected(graph, queue, start, count):
    plan = json.loads((ROOT / "plan.json").read_bytes())
    raw = queue.read_bytes()
    if hashlib.sha256(raw).hexdigest() != plan["queue_sha256"]:
        raise ValueError(
            "Changed or reordered queue. Regenerate it from the r12 graph."
        )
    lines = raw.splitlines()
    if not (
        0 <= start < len(lines) and 1 <= count <= 600 and start + count <= len(lines)
    ):
        raise ValueError("Choose a valid zero-based slice of at most 600 links.")
    items = list(map(json.loads, lines[start : start + count]))
    with closing(connect(graph)) as db:
        if metadata(db)["snapshot"] != plan["snapshot"]:
            raise ValueError("Wrong graph for queue.")
        for x in items:
            rows = db.execute(
                "SELECT body FROM edges JOIN listed ON listed.id=edges.permit WHERE source=42 AND row_no=? AND permit=?",
                (x["row"], x["permit"]),
            ).fetchall()
            if len(rows) != 1 or not (
                attrs := listed_appearance(json.loads(rows[0][0]))
            ):
                raise ValueError("Missing listing.")
            urls = link_list(attrs)
            if not 0 <= x["part"] < len(urls) or urls[x["part"]] != x["locator"]:
                raise ValueError("Unverified image link.")
    return plan["snapshot"], items


def inspect_image(path, expected):
    data = read_image(path)
    sha = hashlib.sha256(data).hexdigest()
    if expected and sha != expected:
        return sha, "source_changed"
    try:
        signature(data)
    except Image.DecompressionBombError:
        return sha, "pixel_limit"
    except (OSError, ValueError, SyntaxError) as exc:
        if str(exc) == "Require one bounded frame.":
            return sha, "frame_limit"
        if str(exc) == "Insufficient image contrast.":
            return sha, "low_contrast"
        return sha, "decode_failed"
    return sha, None


def observe(item, path, observed, expected, client):
    from tw_photo_fetch import receive

    if path.is_symlink():
        return None, "unsafe_path"
    if not path.exists():
        if not client:
            return None, "unavailable"
        outcome = receive(client, item["locator"], path, expected=expected)
        if outcome != "downloaded":
            return None, outcome
    sha, error = inspect_image(path, expected)
    if error:
        return None, error
    return PhotoRecord(
        row=item["row"],
        permit=item["permit"],
        locator=item["locator"],
        source="tfda42",
        observed=observed,
        attribution="衛生福利部食品藥物管理署 TFDA 42 外觀圖檔連結",
        license="unverified",
        view="source",
        sha256=sha,
    ), None


def next_step(reason):
    if reason in (
        "frame_limit",
        "byte_limit",
        "pixel_limit",
        "resource_limit",
        "low_contrast",
        "decode_failed",
    ):
        return "review_original_within_image_limits"
    if reason in ("source_changed", "unsafe_path"):
        return "quarantine_and_review_source"
    return "verify_source_and_retry_in_new_batch"


def rollout(args):
    date.fromisoformat(args.observed)
    snapshot, items = selected(args.graph, args.queue, args.start, args.count)
    if args.output.exists():
        raise FileExistsError("Keep previous reports. Choose a new output directory.")
    pins = {}
    if args.pins:
        prior = Batch.model_validate_json(args.pins.read_bytes())
        if prior.snapshot != snapshot:
            raise ValueError("Pins belong to another snapshot.")
        pins = {r.locator: r.sha256 for r in prior.records}
        if len(pins) != len(prior.records):
            raise ValueError("Conflicting source pins.")
    records = []
    issues = []
    args.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with httpx.Client(
        timeout=60,
        headers={
            "User-Agent": "pharmacy-mcp/1.0 (public TFDA appearance verification; +https://github.com/u9401066/pharmacy-mcp)"
        },
    ) as client:
        for item in items:
            path = args.folder / f"{item['row']}-{item['part']}"
            try:
                if args.pins and item["locator"] not in pins:
                    ref, error = None, "not_in_frozen_batch"
                else:
                    ref, error = observe(
                        item,
                        path,
                        args.observed,
                        pins.get(item["locator"]),
                        client if args.fetch else None,
                    )
            except (httpx.HTTPError, OSError, ValueError) as exc:
                ref, error = None, type(exc).__name__
            if ref:
                records.append(ref)
            else:
                issues.append({**item, "reason": error, "next": next_step(error)})
                if error == "http_429":
                    raise RuntimeError(
                        "Rate limited. Retain completed files and resume later."
                    )
    stats = {
        "snapshot": snapshot,
        "observed": args.observed,
        "start": args.start,
        "planned": len(items),
        "accepted": len(records),
        "distinct_files": len({r.sha256 for r in records}),
        "distinct_rows": len({r.row for r in records}),
        "failures": dict(Counter(i["reason"] for i in issues)),
    }
    args.output.mkdir(mode=0o700)
    if records:
        batch = Batch(snapshot=snapshot, records=records)
        raw = (batch.model_dump_json(indent=2) + "\n").encode()
        (args.output / "batch.json").write_bytes(raw)
        stats["batch_sha256"] = hashlib.sha256(raw).hexdigest()
    (args.output / "status.json").write_text(
        json.dumps({**stats, "issues": issues}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(stats)
    if issues:
        raise SystemExit(2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("graph", "queue", "folder", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--count", type=int, default=32)
    parser.add_argument("--observed", required=True)
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="Explicitly obtain missing official originals. No redirects.",
    )
    parser.add_argument(
        "--pins",
        type=Path,
        help="Replay only references and hashes in an accepted manifest.",
    )
    rollout(parser.parse_args())
