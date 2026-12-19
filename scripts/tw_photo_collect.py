"""Bounded, resumable TFDA observation. Keep the journal private (contains descriptors)."""

import argparse
import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, date, datetime
from fcntl import LOCK_EX, LOCK_NB, flock
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from PIL import Image
from tw_photo_fetch import receive
from tw_photo_rollout import ROOT, selected

from pharmacy_mcp.domain.models.appearance import (
    Signature,
    link_list,
    listed_appearance,
)
from pharmacy_mcp.infrastructure.storage.photo_archive import (
    MAX_BYTES,
    read_image,
    signature,
)
from pharmacy_mcp.infrastructure.storage.tw_graph import connect


def backlog(graph, queue):
    items = []
    for start in range(588, 6810, 600):
        snapshot, subset = selected(graph, queue, start, min(600, 6810 - start))
        items.extend(subset)
    prior = json.loads((ROOT / "status.json").read_bytes())
    _, first = selected(graph, queue, 0, 588)
    failed = {x["locator"] for x in prior["issues"]}
    if len(failed) != 24:
        raise ValueError("Unexpected previous failures.")
    items.extend(x for x in first if x["locator"] in failed)
    with closing(connect(graph)) as db:
        permit, body = db.execute(
            "SELECT permit,body FROM edges JOIN listed ON listed.id=edges.permit WHERE source=42 AND row_no=1947"
        ).fetchone()
        (url,) = link_list(listed_appearance(json.loads(body)))
        items.append({"row": 1947, "part": 0, "permit": permit, "locator": url})
    if len(items) != 6247 or len({x["locator"] for x in items}) != 6247:
        raise ValueError("Unexpected r12 backlog")
    return snapshot, items


def inspect(path):
    data = read_image(path)
    result = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    try:
        with Image.open(path, formats=("JPEG", "PNG")) as image:
            result.update(width=image.width, height=image.height)
        result["grid"] = signature(data).grid
    except Image.DecompressionBombError:
        result["reason"] = "pixel_limit"
    except (ValueError, OSError, SyntaxError) as exc:
        result["reason"] = {
            "Require one bounded frame.": "frame_limit",
            "Insufficient image contrast.": "low_contrast",
        }.get(str(exc), "decode_failed")
    return result


def read_checkpoint(data, snapshot, items):
    rows = {}
    for line in data.splitlines():
        row = json.loads(line)
        n = row["n"]
        if (
            type(n) is not int
            or not 0 <= n < len(items)
            or row["snapshot"] != snapshot
            or items[n] != row["item"]
            or n in rows
        ):
            raise ValueError("Invalid checkpoint.")
        date.fromisoformat(row["observed"])
        if "reason" in row:
            if "grid" in row or not isinstance(row["reason"], str) or not row["reason"]:
                raise ValueError("Invalid failure.")
        else:
            Signature(version="rgb8-v1", sha256=row["sha256"], grid=row["grid"])
            if not (
                0 < row["bytes"] <= MAX_BYTES
                and min(row["width"], row["height"]) >= 32
                and row["width"] * row["height"] <= 16_000_000
            ):
                raise ValueError("Invalid image dimensions.")
        rows[n] = row
    return rows


def transient(reason):
    return reason in {
        "ReadError",
        "ReadTimeout",
        "RemoteProtocolError",
        "ConnectTimeout",
        "WriteError",
        "PoolTimeout",
        "ProxyError",
        "http_408",
    } or reason.startswith("http_5")


def collect(args):
    snapshot, items = backlog(args.graph, args.queue)
    if not args.fetch:
        raise ValueError("Requires explicit --fetch.")
    folder = args.private
    folder.mkdir(mode=0o700, exist_ok=True)
    if folder.is_symlink() or folder.stat().st_mode & 0o077:
        raise ValueError("Require private directory.")
    with (folder / ".writer.lock").open("a") as handle:
        flock(handle, LOCK_EX | LOCK_NB)
        run_pass(args, snapshot, items, folder)


def run_pass(args, snapshot, items, folder):
    journal = folder / "observations.jsonl"
    if journal.is_symlink():
        raise ValueError("Refuse symlink.")
    done = (
        set(read_checkpoint(journal.read_bytes(), snapshot, items))
        if journal.exists()
        else set()
    )
    target = set(range(len(items)))
    if args.retry:
        original = read_checkpoint(args.retry.read_bytes(), snapshot, items)
        if len(original) != len(items) or args.retry.resolve() == journal.resolve():
            raise ValueError("Retry into a fresh directory after the first pass.")
        target = {n for n, row in original.items() if transient(row.get("reason", ""))}
    if not done <= target:
        raise ValueError("Wrong checkpoint for this pass.")
    todo = sorted(target - done)
    stop = threading.Event()
    lock = threading.Lock()
    last = [0.0]

    def worker(n):
        with lock:
            if stop.wait(max(0, last[0] + 0.4 - time.monotonic())):
                return
            last[0] = time.monotonic()
        item = items[n]
        try:
            with TemporaryDirectory() as tmp:
                path = Path(tmp) / "file"
                status = receive(client, item["locator"], path, expected=None)
                if status in ("http_429", "http_403"):
                    stop.set()
                    print("Stop", status, n, flush=True)
                    return
                result = inspect(path) if status == "downloaded" else {"reason": status}
        except httpx.HTTPError as exc:
            if isinstance(exc, httpx.ConnectError):
                stop.set()
                raise
            result = {"reason": type(exc).__name__}
        except BaseException:
            stop.set()
            raise
        row = {
            "snapshot": snapshot,
            "n": n,
            "item": item,
            "observed": datetime.now(UTC).date().isoformat(),
            **result,
        }
        with write_lock:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
            done.add(n)
            if len(done) % 100 == 0 or len(done) <= 3:
                print(len(done), row.get("reason", "ok"), flush=True)

    write_lock = threading.Lock()
    with (
        journal.open("a", encoding="utf-8") as out,
        httpx.Client(
            timeout=60,
            headers={
                "User-Agent": "pharmacy-mcp/1.0 (public TFDA appearance verification; +https://github.com/u9401066/pharmacy-mcp)"
            },
        ) as client,
        ThreadPoolExecutor(max_workers=10) as pool,
    ):
        for _ in pool.map(worker, todo):
            pass
    if stop.is_set():
        raise SystemExit(2)
    print("journal_sha256", hashlib.sha256(journal.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("graph", "queue", "private"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument(
        "--retry",
        type=Path,
        help="Completed first journal. Retry transient failures only, in a separate directory.",
    )
    collect(parser.parse_args())
