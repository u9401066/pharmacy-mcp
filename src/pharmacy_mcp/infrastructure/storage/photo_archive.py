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


def build(
    graph: Path,
    manifest: Path,
    inbox: Path,
    *,
    index_only: bool = False,
    row_files: bool = False,
    base_graph: Path | None = None,
) -> dict[str, Any]:
    batch = Batch.model_validate_json(manifest.read_bytes())
    inputs = [
        (row, inbox / (str(row.row) if row_files else row.sha256))
        for row in batch.records
    ]
    if base_graph is not None:
        root = library(base_graph)
        with closing(connect(root / "catalog.sqlite")) as old:
            saved, version = old.execute(
                "SELECT snapshot,version FROM manifest"
            ).fetchone()
            previous = Batch(
                snapshot=saved,
                records=[
                    PhotoRecord.model_validate_json(raw)
                    for (raw,) in old.execute(
                        "SELECT record FROM images ORDER BY rowid"
                    )
                ],
            )
            if saved != batch.snapshot or digest(previous.model_dump_json()) != version:
                raise ValueError("Inconsistent base catalog.")
        inputs = [
            (row, root / "sha256" / row.sha256) for row in previous.records
        ] + inputs
        batch = Batch(snapshot=batch.snapshot, records=[r for r, _ in inputs])
    if (index_only or row_files or base_graph is not None) and any(
        row.source != "tfda42" for row in batch.records
    ):
        raise ValueError("Use only TFDA references for linked archives.")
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
                data = read_image(source_file)
                result = signature(data)
                if result.sha256 != ref.sha256:
                    raise ValueError("Image digest mismatch.")
                obj = objects / ref.sha256
                if not index_only and not obj.exists():
                    obj.write_bytes(data)
                record = ref.model_dump_json()
                index.execute("INSERT INTO images VALUES (?,?)", (record, result.grid))
                review_ids.append(digest(version + record))
            index.commit()
        staging.rename(output)
    return {
        "version": version,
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
