"""Lossless distribution storage for independent, hash-bound profile batches."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from importlib.resources import files
from pathlib import Path

ARCHIVE = "tw_profile_batches.json.xz"
MAX_BYTES = 8 * 1024 * 1024
NAME = re.compile(
    r"tw_profile_(?:formulations|mechanisms|repeats)_[0-9]{8}[a-z]{0,2}\.json"
)


def pack(root: Path) -> bytes:
    import lzma

    bundle = root / ARCHIVE
    if bundle.exists():
        if any(root.glob("tw_profile_*.json")):
            raise ValueError("Ambiguous profile archive")
        payload = bundle.read_bytes()
        unpack(payload)
        return payload
    rows = [
        [path.name, path.read_bytes().decode("utf-8")]
        for path in sorted(root.glob("tw_profile_*.json"))
    ]
    raw = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
    if len(raw) > MAX_BYTES or not rows or not all(NAME.fullmatch(r[0]) for r in rows):
        raise ValueError("Check profile archive inputs")
    return lzma.compress(raw, preset=6 | lzma.PRESET_EXTREME)


def unpack(payload: bytes) -> dict[str, bytes]:
    import lzma

    decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=32 * 1024 * 1024)
    raw = decoder.decompress(payload, max_length=MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or not decoder.eof or decoder.unused_data:
        raise ValueError("Invalid profile archive length")
    entries = json.loads(raw)
    if not isinstance(entries, list) or not entries:
        raise ValueError("Empty profile archive")
    result = {}
    for row in entries:
        if (
            not isinstance(row, list)
            or len(row) != 2
            or not all(isinstance(x, str) for x in row)
            or not NAME.fullmatch(row[0])
            or row[0] in result
        ):
            raise ValueError("Invalid or duplicate profile entry")
        result[row[0]] = row[1].encode()
    return result


@lru_cache(maxsize=1)
def _archive() -> dict[str, bytes] | None:
    path = files("pharmacy_mcp").joinpath("data", ARCHIVE)
    if not path.is_file():
        return None
    if any(
        NAME.fullmatch(p.name) for p in files("pharmacy_mcp").joinpath("data").iterdir()
    ):
        raise ValueError("Ambiguous profile archive")
    return unpack(path.read_bytes())


def read_batch(name: str) -> bytes:
    if not NAME.fullmatch(name):
        raise ValueError("Invalid profile name")
    data = _archive()
    if data is None:
        return files("pharmacy_mcp").joinpath("data", name).read_bytes()
    if name not in data:
        raise ValueError("Missing profile batch")
    return data[name]
