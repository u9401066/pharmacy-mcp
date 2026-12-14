"""Recompress Hatch's local release files without changing any payload bytes."""

import gzip
import zipfile
from copy import copy
from pathlib import Path
from tempfile import TemporaryDirectory

import zopfli.gzip
import zopfli.zlib


class _Deflate:
    """Encode one member written in a single call, without zlib framing."""

    def compress(self, data: bytes) -> bytes:
        return zopfli.zlib.compress(data, numiterations=15)[2:-4]

    def flush(self) -> bytes:
        return b""


def _wheel(source: Path, target: Path) -> None:
    with zipfile.ZipFile(source) as src:
        if len(src.namelist()) != len(set(src.namelist())):
            raise ValueError("Duplicate wheel member")
        with zipfile.ZipFile(target, "x") as dst:
            dst.comment = src.comment
            for entry in src.infolist():
                body = src.read(entry)
                info = copy(entry)
                if entry.filename.endswith(".xz"):
                    info.compress_type = zipfile.ZIP_STORED
                with dst.open(info, "w") as member:
                    # CPython has no public custom encoder API. Change just this
                    # member, never global zipfile state. Other implementations
                    # keep their own compressor. XZ is already compressed.
                    if (
                        entry.compress_type == zipfile.ZIP_DEFLATED
                        and not entry.filename.endswith(".xz")
                        and hasattr(member, "_compressor")
                    ):
                        member._compressor = _Deflate()
                    member.write(body)
        with zipfile.ZipFile(target) as result:
            if src.namelist() != result.namelist() or any(
                src.read(e) != result.read(e.filename)
                or e.external_attr != result.getinfo(e.filename).external_attr
                or e.date_time != result.getinfo(e.filename).date_time
                for e in src.infolist()
            ):
                raise ValueError("Wheel payload changed")


def repack(path: Path) -> None:
    """Replace only after re-reading the complete candidate with the stdlib."""
    with TemporaryDirectory(dir=path.parent) as temp:
        output = Path(temp) / path.name
        if path.name.endswith(".tar.gz"):
            tar = gzip.decompress(path.read_bytes())
            output.write_bytes(zopfli.gzip.compress(tar, numiterations=8))
            if gzip.decompress(output.read_bytes()) != tar:
                raise ValueError("Source payload changed")
        elif path.suffix == ".whl":
            _wheel(path, output)
        else:
            raise ValueError("Unknown release format")
        if output.stat().st_size < path.stat().st_size:
            output.replace(path)
