"""Trusted offline ingestion. No download, image generation, upload or remote credentials."""

import hashlib
import json
import sqlite3
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal

from pydantic import Field, TypeAdapter

from pharmacy_mcp.domain.models.appearance import (
    Digest,
    Mark,
    PhotoRecord,
    Signature,
    Strict,
    aligned,
    link_list,
    listed_appearance,
)
from pharmacy_mcp.infrastructure.storage.appearance import library
from pharmacy_mcp.infrastructure.storage.tw_graph import connect, metadata

MAX_BYTES = 20_000_000


def read_image(path: Path) -> bytes:
    if (
        not path.is_file()
        or path.is_symlink()
        or not 0 < path.stat().st_size <= MAX_BYTES
    ):
        raise ValueError("Use bounded, regular image files.")
    with path.open("rb") as handle:
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Image too large.")
    return data


def signature(data: bytes, *, publish: bool = False) -> Signature:
    from PIL import Image, ImageOps

    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Invalid image size.")
    with Image.open(BytesIO(data), formats=("JPEG", "PNG")) as probe:
        if probe.format == "PNG":
            probe.verify()
            if not data.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82"):
                raise ValueError("Incomplete PNG or trailing data.")
        elif not data.endswith(b"\xff\xd9"):
            raise ValueError("Incomplete JPEG or trailing data.")
    with Image.open(BytesIO(data), formats=("JPEG", "PNG")) as image:
        if (
            min(image.size) < 32
            or image.width * image.height > 16_000_000
            or getattr(image, "n_frames", 1) != 1
        ):
            raise ValueError("Require one bounded frame.")
        image.load()
        if publish and (
            image.getexif()
            or set(image.info)
            - {
                "dpi",
                "jfif",
                "jfif_version",
                "jfif_unit",
                "jfif_density",
                "srgb",
                "gamma",
                "chromaticity",
            }
        ):
            raise ValueError("Review image metadata before sharing.")
        upright = ImageOps.exif_transpose(image)
        rgba = upright.convert("RGBA")
        background = Image.new("RGB", rgba.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))
        grid = background.resize((8, 8), Image.Resampling.BOX).tobytes().hex()
    return Signature(
        version="rgb8-v1", sha256=hashlib.sha256(data).hexdigest(), grid=grid
    )


class Batch(Strict):
    snapshot: Digest
    records: list[PhotoRecord] = Field(min_length=1)


class Approval(Strict):
    record_sha256: Digest
    reviewer: Mark
    rights_and_privacy_checked: Literal[True]
    package_checked: Literal[True]


def digest(data: str) -> str:
    return hashlib.sha256(data.encode()).hexdigest()


def index_identity(graph: Path) -> tuple[Batch, dict[str, str], str]:
    """Bind descriptor bytes as well as provenance before reusing a trusted local index."""
    with closing(connect(library(graph) / "catalog.sqlite")) as db:
        manifests = db.execute("SELECT snapshot,version FROM manifest").fetchall()
        if len(manifests) != 1:
            raise ValueError("Inconsistent base catalog.")
        snapshot, version = manifests[0]
        rows = db.execute("SELECT record,grid FROM images ORDER BY rowid").fetchall()
    catalog = Batch(
        snapshot=snapshot,
        records=[PhotoRecord.model_validate_json(raw) for raw, _ in rows],
    )
    if digest(catalog.model_dump_json()) != version:
        raise ValueError("Inconsistent base catalog.")
    grids: dict[str, str] = {}
    for ref, (_, grid) in zip(catalog.records, rows, strict=True):
        Signature(version="rgb8-v1", sha256=ref.sha256, grid=grid)
        if grids.setdefault(ref.model_dump_json(), grid) != grid:
            raise ValueError("Duplicate descriptor mismatch.")
    fingerprint = digest(
        json.dumps([version, [grid for _, grid in rows]], separators=(",", ":"))
    )
    return catalog, grids, fingerprint


def build(
    graph: Path,
    manifest: Path,
    inbox: Path,
    *,
    index_only: bool = False,
    row_files: bool = False,
    base_graph: Path | None = None,
    base_fingerprint: str | None = None,
    link_files: bool = False,
    verified_signatures: dict[str, Signature] | None = None,
) -> dict[str, Any]:
    batch = Batch.model_validate_json(manifest.read_bytes())
    inputs = [
        (row, inbox / (str(row.row) if row_files else row.sha256))
        for row in batch.records
    ]
    trusted: dict[str, str] = {}
    if link_files and row_files:
        raise ValueError("Choose one filename convention.")
    if base_fingerprint is not None and (base_graph is None or not index_only):
        raise ValueError("Imported features require a pinned base and index-only mode.")
    if verified_signatures is not None:
        if not index_only or row_files or link_files or base_fingerprint is None:
            raise ValueError(
                "Local observations require a pinned, index-only TFDA build."
            )
        if set(verified_signatures) != {r.sha256 for r in batch.records}:
            raise ValueError("Incomplete or extra observations.")
        for ref in batch.records:
            observed = verified_signatures[ref.sha256]
            if observed.sha256 != ref.sha256:
                raise ValueError("Signature digest mismatch.")
            trusted[ref.model_dump_json()] = observed.grid
    if base_graph is not None:
        previous, grids, fingerprint = index_identity(base_graph)
        if previous.snapshot != batch.snapshot:
            raise ValueError("Inconsistent base catalog.")
        if base_fingerprint is not None:
            if base_fingerprint != fingerprint:
                raise ValueError("Base feature fingerprint changed.")
            if verified_signatures is not None:
                for ref in previous.records:
                    if (
                        ref.sha256 in verified_signatures
                        and verified_signatures[ref.sha256].grid
                        != grids[ref.model_dump_json()]
                    ):
                        raise ValueError(
                            "Inconsistent observation of a previous image."
                        )
            trusted.update(grids)
        root = library(base_graph)
        inputs = [
            (row, root / "sha256" / row.sha256) for row in previous.records
        ] + inputs
        batch = Batch(snapshot=batch.snapshot, records=[r for r, _ in inputs])
    if (index_only or row_files or link_files or base_graph is not None) and any(
        row.source != "tfda42" for row in batch.records
    ):
        raise ValueError("Use only TFDA references for linked archives.")
    urls = [(r.row, r.locator) for r in batch.records if r.source == "tfda42"]
    if len(urls) != len(set(urls)):
        raise ValueError(
            "Duplicate public reference. Rebuild changed records separately."
        )
    output = library(graph)
    if output.exists():
        raise FileExistsError(
            "Use a new snapshot path to preserve the previous catalog."
        )
    with closing(connect(graph)) as db, TemporaryDirectory(dir=output.parent) as folder:
        if metadata(db)["snapshot"] != batch.snapshot:
            raise ValueError("Unexpected snapshot.")
        staging = Path(folder) / "archive"
        objects = staging / "sha256"
        objects.mkdir(parents=True, mode=0o700)
        staging.chmod(0o700)
        version = digest(batch.model_dump_json())
        review_ids = []
        with closing(sqlite3.connect(staging / "catalog.sqlite")) as index:
            index.execute("CREATE TABLE manifest(snapshot TEXT, version TEXT)")
            index.execute(
                "INSERT INTO manifest VALUES (?,?)", (batch.snapshot, version)
            )
            index.execute(
                "CREATE TABLE images (record TEXT PRIMARY KEY,grid TEXT NOT NULL)"
            )
            for ref, source_file in inputs:
                rows = db.execute(
                    "SELECT body FROM edges JOIN listed ON listed.id=edges.permit WHERE source=42 AND row_no=? AND permit=?",
                    (ref.row, ref.permit),
                ).fetchall()
                if (
                    len(rows) != 1
                    or (attrs := listed_appearance(json.loads(rows[0][0]))) is None
                ):
                    raise ValueError("Unknown, unlisted or unaligned appearance.")
                if ref.source == "tfda42" and ref.locator not in link_list(attrs):
                    raise ValueError("Source link mismatch.")
                if ref.source == "original" and aligned(json.loads(rows[0][0])) is None:
                    raise ValueError(
                        "Do not associate a capture with an unassigned row."
                    )
                record = ref.model_dump_json()
                if record in trusted:
                    grid = trusted[record]
                else:
                    if link_files and source_file.parent == inbox:
                        part = link_list(attrs).index(ref.locator)
                        source_file = inbox / f"{ref.row}-{part}"
                    data = read_image(source_file)
                    result = signature(data)
                    if result.sha256 != ref.sha256:
                        raise ValueError("Image digest mismatch.")
                    obj = objects / ref.sha256
                    if not index_only and not obj.exists():
                        obj.write_bytes(data)
                    grid = result.grid
                index.execute("INSERT INTO images VALUES (?,?)", (record, grid))
                review_ids.append(digest(version + record))
            index.commit()
        staging.rename(output)
    return {
        "version": version,
        "feature_fingerprint": index_identity(graph)[2],
        "photos": len(batch.records),
        "stores_originals": not index_only,
        "record_sha256": review_ids,
    }


def share(graph: Path, approvals: Path, output: Path) -> int:
    """Prepare an explicitly reviewed, local release bundle. Never copy the catalog."""
    approved = TypeAdapter(list[Approval]).validate_json(approvals.read_bytes())
    wanted = {a.record_sha256: a for a in approved}
    if not approved or len(wanted) != len(approved) or output.exists():
        raise ValueError("Require unique approvals and a fresh destination.")
    root = library(graph)
    with (
        closing(connect(root / "catalog.sqlite")) as index,
        closing(connect(graph)) as db,
        TemporaryDirectory(dir=output.parent) as folder,
    ):
        snapshot, version = index.execute(
            "SELECT snapshot,version FROM manifest"
        ).fetchone()
        if metadata(db)["snapshot"] != snapshot:
            raise ValueError("Stale archive.")
        staging = Path(folder) / "release"
        staging.mkdir(mode=0o700)
        records = []
        blocked = set()
        for (raw,) in index.execute("SELECT record FROM images"):
            item = PhotoRecord.model_validate_json(raw)
            if item.source != "original" or item.license not in {
                "CC-BY-4.0",
                "CC0-1.0",
            }:
                blocked.add(item.sha256)
            if digest(version + raw) not in wanted:
                continue
            wanted.pop(digest(version + raw))
            records.append(item)
        if wanted or any(item.sha256 in blocked for item in records):
            raise ValueError("Missing approval match or incompatible rights.")
        for item in records:
            data = read_image(root / "sha256" / item.sha256)
            if signature(data, publish=True).sha256 != item.sha256:
                raise ValueError("Changed image.")
            (staging / item.sha256).write_bytes(data)
        (staging / "manifest.json").write_text(
            json.dumps(
                {
                    "snapshot": snapshot,
                    "catalog": version,
                    "records": [item.model_dump() for item in records],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        staging.rename(output)
    return len(records)
