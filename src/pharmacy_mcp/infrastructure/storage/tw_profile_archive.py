"""Lossless distribution storage for independent, hash-bound profile and interaction batches."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from importlib.resources import files
from pathlib import Path

ARCHIVE = "pharmacy_evidence.json.xz"
MAX_BYTES = 8 * 1024 * 1024
DDI_DIR = "ddi_batches"
DDI_PATTERN = r"ddi_batches/[0-9]{8}-[a-z0-9]+(?:-[a-z0-9]+)*\.json"
NAME = re.compile(
    DDI_PATTERN
    + r"|ddi_(?:scope|case_reports|comparisons|evidence|pk_tables|regulatory(?:_[0-9]{8})?|roles)\.json|"
    + r"tw_profile_(?:formulations|mechanisms|repeats)_[0-9]{8}[a-z]{0,2}\.json"
)


def pack(root: Path) -> bytes:
    import lzma

    paths = sorted(
        [
            *root.glob("tw_profile_*.json"),
            *root.glob("ddi_*.json"),
            *(root / DDI_DIR).glob("*.json"),
        ]
    )
    bundle = root / ARCHIVE
    if bundle.exists():
        if paths:
            raise ValueError("Ambiguous profile archive")
        payload = bundle.read_bytes()
        unpack(payload)
        return payload
    rows = [
        [path.relative_to(root).as_posix(), path.read_bytes().decode("utf-8")]
        for path in paths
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
    root = files("pharmacy_mcp").joinpath("data")
    batches = root.joinpath(DDI_DIR)
    if any(
        p.name.startswith(("tw_profile_", "ddi_")) and p.name.endswith(".json")
        for p in root.iterdir()
    ) or (
        batches.is_dir() and any(p.name.endswith(".json") for p in batches.iterdir())
    ):
        raise ValueError("Ambiguous profile archive")
    return unpack(path.read_bytes())


def ddi_batch_names() -> list[str]:
    """Return validated paths in the same lexical order used for the graph digest."""
    packed = _archive()
    if packed is not None:
        names = [name for name in packed if name.startswith(DDI_DIR + "/")]
    else:
        directory = files("pharmacy_mcp").joinpath("data", DDI_DIR)
        names = [
            DDI_DIR + "/" + p.name
            for p in directory.iterdir()
            if p.name.endswith(".json")
        ]
    if not names or any(not NAME.fullmatch(name) for name in names):
        raise ValueError("Missing or invalid interaction batches")
    return sorted(names)


def read_batch(name: str) -> bytes:
    if not NAME.fullmatch(name):
        raise ValueError("Invalid profile name")
    data = _archive()
    if data is None:
        return files("pharmacy_mcp").joinpath("data", *name.split("/")).read_bytes()
    if name not in data:
        raise ValueError("Missing profile batch")
    return data[name]
