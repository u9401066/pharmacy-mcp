"""Explicit maintenance-only retrieval of pinned TFDA 42 files. Never invoked by MCP."""

import argparse
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

import httpx

from pharmacy_mcp.domain.models.appearance import public_url
from pharmacy_mcp.infrastructure.storage.photo_archive import (
    MAX_BYTES,
    Batch,
    read_image,
)

AUDITS = Path(__file__).resolve().parents[1] / "docs/architecture/audits"
DATA = AUDITS / "tw-visual-20261218"


def pinned(base: bool):
    manifest = AUDITS / "tw-appearance-20261218.json" if base else DATA / "batch.json"
    batch = Batch.model_validate_json(manifest.read_bytes())
    pins = {r.row: (r.locator, r.sha256) for r in batch.records if r.source == "tfda42"}
    if len(pins) != len(batch.records):
        raise ValueError("Require distinct pinned TFDA rows.")
    if not base:
        status = json.loads((DATA / "status.json").read_bytes())
        plan = json.loads((DATA / "cohort.json").read_bytes())
        urls = {
            m["row"]: m["locator"]
            for group in plan["photo_groups"]
            for m in group["members"]
        }
        for row in status["excluded"]:
            # Quarantined items remain separate from the accepted manifest.
            if row.get("sha256"):
                pins[row["row"]] = (urls[row["row"]], row["sha256"])
        if set(pins) != set(urls) or any(
            url != urls[n] for n, (url, _) in pins.items()
        ):
            raise ValueError("Incomplete or changed public cohort.")
    return pins


def fetch_one(client, url, expected, target):
    if not url or public_url({"外觀圖檔連結": url}) != url:
        raise ValueError("Unsupported source URL.")
    if target.is_symlink():
        return "unsafe_path"
    if target.exists():
        return (
            "cached"
            if hashlib.sha256(read_image(target)).hexdigest() == expected
            else "local_conflict"
        )
    return receive(client, url, target, expected=expected)


def receive(client, url, target, *, expected):
    """For a new observation, store only in a private staging directory until intake."""
    if not url or public_url({"外觀圖檔連結": url}) != url:
        raise ValueError("Unsupported source URL.")
    start = time.monotonic()
    with client.stream(
        "GET", url, headers={"Accept-Encoding": "identity"}, follow_redirects=False
    ) as response:
        if response.status_code != 200:
            return f"http_{response.status_code}"
        if response.headers.get("content-encoding", "identity").lower() != "identity":
            return "unexpected_encoding"
        if int(response.headers.get("content-length", "0")) > MAX_BYTES:
            return "byte_limit"
        with tempfile.NamedTemporaryFile(dir=target.parent) as tmp:
            digest = hashlib.sha256()
            for chunk in response.iter_bytes(chunk_size=65536):
                if (
                    time.monotonic() - start > 300
                    or tmp.tell() + len(chunk) > MAX_BYTES
                ):
                    return "resource_limit"
                digest.update(chunk)
                tmp.write(chunk)
            if expected is not None and digest.hexdigest() != expected:
                return "source_changed"
            tmp.flush()
            os.link(tmp.name, target)
    return "downloaded"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--base",
        action="store_true",
        help="Use the original four-image archive with digest filenames.",
    )
    parser.add_argument(
        "--row", type=int, action="append", help="Limit to one or more source rows."
    )
    args = parser.parse_args()
    pins = pinned(args.base)
    selected = sorted(set(args.row or pins))
    if not set(selected) <= pins.keys():
        parser.error("Unknown TFDA row for this cohort.")
    args.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    failed = False
    with httpx.Client(
        timeout=60,
        headers={
            "User-Agent": "pharmacy-mcp/1.0 (public TFDA appearance verification; +https://github.com/u9401066/pharmacy-mcp)"
        },
    ) as client:
        for n in selected:
            url, expected = pins[n]
            target = args.folder / (expected if args.base else str(n))
            try:
                outcome = fetch_one(client, url, expected, target)
            except (OSError, httpx.HTTPError, ValueError) as exc:
                outcome = type(exc).__name__
            print(json.dumps({"row": n, "status": outcome}), flush=True)
            failed |= outcome not in {"cached", "downloaded"}
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
