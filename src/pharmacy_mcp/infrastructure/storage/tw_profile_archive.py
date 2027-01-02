"""Lossless distribution storage for independent, hash-bound profile and interaction batches."""

from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, distribution
from importlib.resources import files
from pathlib import Path

ARCHIVE = "pharmacy_evidence.v5.xz"
EVIDENCE_VERSION = "2027.1.2.39"
EVIDENCE_SHA256 = "6ebe856c1b33319809a35bf854c41ad7b109a1ab1d4835bc061ba8a6e96990db"
MAX_BYTES = 8 * 1024 * 1024
DDI_DIR = "ddi_batches"
DDI_PATTERN = r"ddi_batches/[0-9]{8}-[a-z0-9]+(?:-[a-z0-9]+)*\.json"
CATALOGS = (
    "formulary.json",
    "formulas/trusted_pk_ddi.json",
    "antibiotic_atc.json",
    "tw_antibiotic_names.json",
    "tw_antibiotic_names_20261214.json",
    "tw_profiles.json",
    "tw_azole_history_20261214.json",
    "tw_registration_20261215.json",
    "tw_fields_20261215.json",
    "tw_vial_equivalents.json",
    "tw_package_conflicts_20261215.json",
    "tw_antibiotic_followup_20261215.json",
    "tw_vials_panels_20261215.json",
    "tw_vials_hydrate_20261215.json",
    "tw_vials_20261215.json",
    "tw_antibiotic_names_20261215.json",
    "tw_vials.json",
    "tw_tablets_20261214.json",
)
NAME = re.compile(
    "|".join(map(re.escape, CATALOGS))
    + "|"
    + DDI_PATTERN
    + r"|ddi_(?:aciphex|scope|posted|exposure_20270102|deposit_20270102|publisher_20270102|overlap_20270102|jstage_20270102|registry|case_reports|comparisons|evidence|pk_tables|statin_table_20261215|regulatory(?:_[0-9]{8})?|regulatory_20270101_wakix|roles)\.json|"
    + r"tw_profile_(?:formulations|mechanisms|repeats)_[0-9]{8}[a-z]{0,2}\.json"
)


# Reserve 14–24 for LF plus pairs of spaces and 27 for a JSON key suffix.
# Mark each new digest, UUID or
# microsecond clock reading once, and refer to repeats by encounter order.
_MAGIC = b"PE5"
_TOKEN = re.compile(
    rb'\n(?:  ){0,10}|": |'
    rb"[0-9a-f]{64}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|\d\d:\d\d:\d\d\.\d{6}(?!\d)"
)
_MARK = re.compile(rb"[\x00-\x03\x0e-\x18\x1b]")
_WIDTH = (0, 32, 16, 5)


def _index(raw: bytes) -> bytes:
    table: dict[bytes, int] = {}
    pools = [bytearray() for _ in _WIDTH]

    def ref(match: re.Match[bytes]) -> bytes:
        token = match[0]
        if token.startswith(b"\n"):
            return bytes([14 + len(token) // 2])
        if token == b'": ':
            return b"\x1b"
        if token in table:
            return b"\0" + table[token].to_bytes(2, "big")
        if len(table) >= 65535:
            raise ValueError("Too many distinct evidence tokens")
        table[token] = len(table)
        if len(token) == 15:
            kind = 3
            value = int(token.translate(None, b":.")).to_bytes(5, "big")
        else:
            kind = 1 if len(token) == 64 else 2
            value = bytes.fromhex(token.replace(b"-", b"").decode("ascii"))
        pools[kind].extend(value)
        return bytes([kind])

    body = _TOKEN.sub(ref, raw)
    # Clock readings have common high bytes. Store each byte position together.
    clock = pools[3]
    pools[3] = bytearray().join(clock[i::5] for i in range(5))
    lengths = b"".join(len(pool).to_bytes(4, "big") for pool in pools[1:])
    return _MAGIC + lengths + b"".join(pools) + body


def _expand(raw: bytes) -> bytes:
    if len(raw) < 15 or not raw.startswith(_MAGIC):
        raise ValueError("Invalid evidence archive version")
    start = 15
    pools = [memoryview(b"")]
    for offset in (3, 7, 11):
        end = start + int.from_bytes(raw[offset : offset + 4], "big")
        if end >= len(raw) or (end - start) % _WIDTH[len(pools)]:
            raise ValueError("Truncated evidence table")
        pools.append(memoryview(raw)[start:end])
        start = end
    readings = bytearray(len(pools[3]))
    size = len(readings) // 5
    for i in range(5):
        readings[i::5] = pools[3][size * i : size * (i + 1)]
    pools[3] = memoryview(readings)
    table: list[bytes] = []
    data = bytearray()
    pos = start
    while match := _MARK.search(raw, pos):
        i = match.start()
        kind = raw[i]
        pos = i + 1
        if not kind:
            idx = int.from_bytes(raw[pos : pos + 2], "big")
            pos += 2
            if pos > len(raw) or idx >= len(table):
                raise ValueError("Invalid evidence reference")
            token = table[idx]
        elif kind >= 14:
            token = b'": ' if kind == 27 else b"\n" + b"  " * (kind - 14)
        else:
            width = _WIDTH[kind]
            if len(table) >= 65535 or len(pools[kind]) < width:
                raise ValueError("Invalid evidence token")
            block = pools[kind][:width]
            pools[kind] = pools[kind][width:]
            if kind == 3:
                clock = f"{int.from_bytes(block, 'big'):012d}"
                text = f"{clock[:2]}:{clock[2:4]}:{clock[4:6]}.{clock[6:]}"
            else:
                text = block.hex()
                if kind == 2:
                    text = f"{text[:8]}-{text[8:12]}-{text[12:16]}-{text[16:20]}-{text[20:]}"
            token = text.encode("ascii")
            table.append(token)
        if len(data) + i - start + len(token) > MAX_BYTES:
            raise ValueError("Invalid expanded length")
        data.extend(raw[start:i])
        data.extend(token)
        start = pos
    if any(pools) or len(data) + len(raw) - pos > MAX_BYTES:
        raise ValueError("Invalid expanded length or unused token")
    data.extend(raw[pos:])
    return bytes(data)


def pack(root: Path) -> bytes:
    import lzma

    paths = sorted(
        [
            *(root / name for name in CATALOGS if (root / name).exists()),
            *root.glob("tw_profile_*.json"),
            *root.glob("ddi_*.json"),
            *(root / DDI_DIR).glob("*.json"),
        ]
    )
    if any(f.name != ARCHIVE for f in root.glob("pharmacy_evidence.*.xz")):
        raise ValueError("Incompatible evidence archive")
    bundle = root / ARCHIVE
    if bundle.exists():
        if paths:
            raise ValueError("Ambiguous profile archive")
        payload = bundle.read_bytes()
        unpack(payload)
        return payload
    rows = []
    for path in paths:
        name = path.relative_to(root).as_posix()
        body = path.read_bytes()
        body.decode("utf-8")
        if not NAME.fullmatch(name) or re.search(rb"[\x00-\x05\x0e-\x18\x1b]", body):
            raise ValueError("Invalid profile name or reserved byte")
        rows.append(name.encode() + b"\x05" + body)
    raw = b"\x04".join(rows)
    if len(raw) > MAX_BYTES or not rows:
        raise ValueError("Check profile archive inputs")
    indexed = _index(raw)
    if len(indexed) > MAX_BYTES or _expand(indexed) != raw:
        raise ValueError("Evidence index mismatch")
    return lzma.compress(
        indexed,
        filters=[
            {
                "id": lzma.FILTER_LZMA2,
                "preset": 6 | lzma.PRESET_EXTREME,
                "pb": 0,
                "lc": 4,
            }
        ],
    )


def unpack(payload: bytes) -> dict[str, bytes]:
    import lzma

    decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=32 * 1024 * 1024)
    raw = decoder.decompress(payload, max_length=MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or not decoder.eof or decoder.unused_data:
        raise ValueError("Invalid profile archive length")
    restored = _expand(raw)
    if _index(restored) != raw:
        raise ValueError("Noncanonical evidence index")
    result = {}
    for row in restored.split(b"\x04"):
        key, sep, body = row.partition(b"\x05")
        name = key.decode("ascii")
        if not sep or not NAME.fullmatch(name) or name in result or b"\x05" in body:
            raise ValueError("Invalid or duplicate profile entry")
        body.decode("utf-8")
        result[name] = body
    return result


def evidence_digest(items: dict[str, bytes]) -> str:
    """Bind sorted logical paths and exact bytes, independent of XZ encoder."""
    digest = hashlib.sha256()
    for name, body in sorted(items.items()):
        digest.update(name.encode("ascii") + b"\0" + hashlib.sha256(body).digest())
    return digest.hexdigest()


def verify_payload(version: str, payload: bytes) -> dict[str, bytes]:
    if version != EVIDENCE_VERSION or len(payload) > MAX_BYTES:
        raise ValueError("Incompatible evidence distribution")
    data = unpack(payload)
    if evidence_digest(data) != EVIDENCE_SHA256:
        raise ValueError("Changed evidence contents")
    return data


@lru_cache(maxsize=1)
def _archive() -> dict[str, bytes] | None:
    root = files("pharmacy_mcp").joinpath("data")
    if root.is_dir():
        names = {p.name for p in root.iterdir()}
        if any(
            n.startswith("pharmacy_evidence.") and n.endswith(".xz") and n != ARCHIVE
            for n in names
        ):
            raise ValueError("Incompatible evidence archive")
        if ARCHIVE in names or "SOURCES.md" not in names:
            raise ValueError("Ambiguous local evidence")
        return None
    # Resolve as data through installed metadata without importing third-party code.
    try:
        package = distribution("pharmacy-mcp-evidence")
    except PackageNotFoundError as exc:
        raise ValueError("Missing pharmacy-mcp-evidence " + EVIDENCE_VERSION) from exc
    folder = Path(str(package.locate_file("pharmacy_mcp_evidence")))
    path = folder / ARCHIVE
    if (
        not folder.is_dir()
        or folder.is_symlink()
        or path.is_symlink()
        or not path.is_file()
        or path.stat().st_size > MAX_BYTES
        or {p.name for p in folder.iterdir()} != {ARCHIVE}
    ):
        raise ValueError("Missing or ambiguous evidence archive")
    return verify_payload(package.version, path.read_bytes())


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
