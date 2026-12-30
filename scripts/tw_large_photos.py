"""One-off bounded intake of frozen r12 oversize links. Never invoked by the service."""

import argparse
import hashlib
import json
import resource
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from fcntl import LOCK_EX, LOCK_NB, flock
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from PIL import Image, ImageOps

from pharmacy_mcp.domain.models.appearance import Signature, public_url
from pharmacy_mcp.infrastructure.storage.photo_archive import signature

ROOT = (
    Path(__file__).resolve().parents[1] / "docs/architecture/audits/tw-images-20261219"
)
ISSUES = "f9ceb13b9ee24ec3ec829e4bdb327e1ef7e6ae5b90411782fcc641d1f9d50060"
LIMIT = 128_000_000
PIXELS = 88_000_000


def sources():
    data = (ROOT / "issues.jsonl").read_bytes()
    if hashlib.sha256(data).hexdigest() != ISSUES:
        raise ValueError("Changed historical exclusions.")
    rows = list(map(json.loads, data.splitlines()))
    if len(rows) != 222 or not all(
        public_url({"外觀圖檔連結": x["locator"]}) for x in rows
    ):
        raise ValueError("Unexpected source.")
    return rows


def derive(path, sha):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= LIMIT:
        raise ValueError("byte_limit")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
            raise ValueError("source_changed")
        with Image.open(stream, formats=("JPEG", "PNG")) as probe:
            w, h = probe.size
            if min(w, h) < 32 or w * h > PIXELS or getattr(probe, "n_frames", 1) != 1:
                raise ValueError("frame_limit")
            tail = b"\0\0\0\0IEND\xaeB`\x82" if probe.format == "PNG" else b"\xff\xd9"
            probe.verify()
        stream.seek(-len(tail), 2)
        if stream.read() != tail:
            raise ValueError("invalid_end")
    with Image.open(path, formats=("JPEG", "PNG")) as image:
        fmt = image.format
        ImageOps.exif_transpose(image, in_place=True)
        if image.mode == "RGB" and "transparency" not in image.info:
            rgb = image
        else:
            rgba = image.convert("RGBA")
            rgb = Image.new("RGB", rgba.size, "white")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
            rgba.close()
        grid = rgb.resize((8, 8), Image.Resampling.BOX).tobytes().hex()
        Signature(version="rgb8-v1", sha256=sha, grid=grid)
        # A separate lossy proxy is only a query control, never a new reference.
        rgb.thumbnail((320, 320), Image.Resampling.LANCZOS)
        sample = BytesIO()
        rgb.save(sample, "JPEG", quality=85)
        query = signature(sample.getvalue())
        return {
            "width": w,
            "height": h,
            "format": fmt,
            "grid": grid,
            "proxy": query.model_dump(),
        }


def decode_worker(path, sha):
    resource.setrlimit(resource.RLIMIT_AS, (2_500_000_000, 2_500_000_000))
    resource.setrlimit(resource.RLIMIT_CPU, (45, 50))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        return derive(path, sha)
    except (
        ValueError,
        OSError,
        SyntaxError,
        MemoryError,
        Image.DecompressionBombError,
    ) as exc:
        reasons = {"frame_limit", "byte_limit", "source_changed", "invalid_end"}
        return {"reason": str(exc) if str(exc) in reasons else "decode_failed"}


def fetch(client, item, path):
    start = time.monotonic()
    with client.stream("GET", item["locator"], follow_redirects=False) as r:
        if r.status_code != 200:
            return {"reason": f"http_{r.status_code}"}
        if r.headers.get("content-encoding", "identity").lower() != "identity":
            return {"reason": "unexpected_encoding"}
        length = int(r.headers.get("content-length", "0"))
        if length > LIMIT:
            return {"reason": "byte_limit", "declared_bytes": length}
        digest = hashlib.sha256()
        with path.open("xb") as f:
            for chunk in r.iter_bytes(chunk_size=65536):
                if f.tell() + len(chunk) > LIMIT:
                    return {"reason": "byte_limit"}
                if time.monotonic() - start > 1200:
                    return {"reason": "deadline"}
                digest.update(chunk)
                f.write(chunk)
            size = f.tell()
        if not size or length and size != length:
            return {"reason": "incomplete"}
        sha = digest.hexdigest()
        result = {"bytes": size, "sha256": sha}
        if "sha256" in item and item["sha256"] != sha:
            result["reason"] = "source_changed"
        return result


def collect(folder, fetch_enabled, retry=False, workers=2):
    if not fetch_enabled:
        raise ValueError("Network intake requires --fetch.")
    folder.mkdir(mode=0o700, exist_ok=True)
    if folder.is_symlink() or folder.stat().st_mode & 0o077:
        raise ValueError("Use a private directory.")
    with (folder / ".writer").open("a") as handle:
        flock(handle, LOCK_EX | LOCK_NB)
        observe_batch(folder, retry, workers)


def observe_batch(folder, retry, workers):
    stop = threading.Event()
    decode = threading.Semaphore(2)
    gate = threading.Lock()
    last = [0.0]

    def observe(item):
        key = item["n"]
        target = folder / f"{key}.json"
        if target.exists():
            if target.is_symlink() or json.loads(target.read_bytes())["item"] != item:
                raise ValueError("Inconsistent checkpoint.")
            first = json.loads(target.read_bytes())
            if not retry or first.get("reason") not in {
                "RemoteProtocolError",
                "ReadTimeout",
                "ReadError",
                "deadline",
                "incomplete",
                "http_502",
                "http_503",
                "http_504",
            }:
                return
            target = folder / f"{key}.retry.json"
            if target.exists():
                return
        with gate:
            if stop.wait(max(0, last[0] + 0.6 - time.monotonic())):
                return
            last[0] = time.monotonic()
        try:
            with TemporaryDirectory() as tmp:
                path = Path(tmp) / "file"
                result = fetch(client, item, path)
                if result.get("reason") in ("http_429", "http_403"):
                    stop.set()
                    print("Paused", key, result["reason"], flush=True)
                    return
                if "reason" not in result:
                    with decode:
                        try:
                            child = subprocess.run(
                                [
                                    sys.executable,
                                    "-I",
                                    str(Path(__file__).resolve()),
                                    "decode",
                                    str(path),
                                    result["sha256"],
                                ],
                                timeout=70,
                                capture_output=True,
                                check=False,
                                env={"LANG": "C.UTF-8"},
                            )
                            result.update(
                                json.loads(child.stdout)
                                if child.returncode == 0
                                else {"reason": "worker_failed"}
                            )
                        except subprocess.TimeoutExpired:
                            result["reason"] = "decode_timeout"
        except httpx.ConnectError:
            stop.set()
            raise
        except httpx.HTTPError as exc:
            result = {"reason": type(exc).__name__}
        output = {
            "item": item,
            "observed": datetime.now(UTC).date().isoformat(),
            **result,
        }
        temp = folder / f"{key}.part"
        temp.write_text(json.dumps(output, ensure_ascii=False))
        temp.rename(target)
        print(key, result.get("reason", "ok"), flush=True)

    headers = {
        "Accept-Encoding": "identity",
        "User-Agent": "pharmacy-mcp/1.0 (TFDA reference audit; +https://github.com/u9401066/pharmacy-mcp)",
    }
    with (
        httpx.Client(headers=headers, timeout=90) as client,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):
        for _ in pool.map(observe, sources()):
            pass
    if stop.is_set():
        raise SystemExit(2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    worker = sub.add_parser("decode")
    worker.add_argument("path", type=Path)
    worker.add_argument("sha")
    live = sub.add_parser("collect")
    live.add_argument("folder", type=Path)
    live.add_argument("--fetch", action="store_true")
    live.add_argument("--retry", action="store_true")
    live.add_argument("--workers", type=int, choices=range(1, 9), default=2)
    args = parser.parse_args()
    if args.command == "decode":
        print(json.dumps(decode_worker(args.path, args.sha)))
    else:
        collect(args.folder, args.fetch, args.retry, args.workers)
