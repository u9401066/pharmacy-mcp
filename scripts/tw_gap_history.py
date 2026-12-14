"""Lossless source distribution history. Never rewrite an original gap report."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

AUDITS = Path(__file__).resolve().parents[1] / "docs/architecture/audits"
LAST_VERSION = 51
HISTORY = f"tw-gap-history-r4-v3-{LAST_VERSION}.json"
COMPRESSED = HISTORY + ".xz"
HISTORY_SHA256 = "0afef1a0191f3356e429b60d44a32423fdf32c653bbb9789409b5fba62d895a3"
REPORTS = ("tw-profile-expanded-r4-v3.json",) + tuple(
    f"tw-profile-gaps-r4-v{n}.json" for n in range(4, LAST_VERSION + 1)
)


def encode(value):
    return (json.dumps(value, ensure_ascii=False) + "\n").encode()


def assemble(audits):
    """Build the index deterministically, including in an isolated Hatch build."""
    rows = {}
    reports = {}
    for name in REPORTS:
        raw = (audits / name).read_bytes()
        report = json.loads(raw)
        report["gaps"] = [rows.setdefault(encode(g), len(rows)) for g in report["gaps"]]
        reports[name] = {"sha256": sha256(raw).hexdigest(), "report": report}
    return encode({"rows": [json.loads(r) for r in rows], "reports": reports})


def pack(audits):
    payload = assemble(audits)
    verify(payload, audits)
    return payload


def restore(data, name):
    item = data["reports"][name]
    report = item["report"].copy()
    rows = data["rows"]
    indices = report["gaps"]
    if any(type(i) is not int or not 0 <= i < len(rows) for i in indices):
        raise ValueError("Bad historical gap index")
    report["gaps"] = [rows[i] for i in indices]
    raw = encode(report)
    if sha256(raw).hexdigest() != item["sha256"]:
        raise ValueError("Changed historical gaps: " + name)
    return raw


def verify(payload, audits):
    data = json.loads(payload)
    if tuple(data["reports"]) != REPORTS:
        raise ValueError("Missing or unexpected historical reports")
    from curation import gate

    previous = None
    previous_digest = None
    for name in REPORTS:
        raw = restore(data, name)
        if raw != (audits / name).read_bytes():
            raise ValueError("History differs from frozen original: " + name)
        current = json.loads(raw)
        if previous is not None:
            gate(previous, current, previous_digest)
        previous = current
        previous_digest = sha256(raw).hexdigest()


def checked(raw):
    if sha256(raw).hexdigest() != HISTORY_SHA256:
        raise ValueError("Changed history archive")
    return raw


def unpack_history(payload):
    import lzma

    decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=32 * 1024 * 1024)
    try:
        raw = decoder.decompress(payload, max_length=2 * 1024 * 1024)
    except lzma.LZMAError as exc:
        raise ValueError("Invalid compressed history") from exc
    if not decoder.eof or decoder.unused_data:
        raise ValueError("Invalid compressed history")
    return checked(raw)


def history_bytes(audits):
    archive = audits / COMPRESSED
    if archive.exists():
        if (audits / HISTORY).exists():
            raise ValueError("Ambiguous history archive")
        return unpack_history(archive.read_bytes())
    if (audits / HISTORY).exists():
        return checked((audits / HISTORY).read_bytes())
    # Git stores the frozen inputs. Pin the complete reconstructed index, even
    # when a modified report would still pass the adjacent-version checks.
    return checked(assemble(audits))


def read_history(audits):
    return json.loads(history_bytes(audits))


def read_report(audits, name):
    path = audits / name
    if path.exists() or name not in REPORTS:
        return path.read_bytes()
    return restore(read_history(audits), name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["pack", "restore"])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.action == "pack":
        payload = pack(AUDITS)
        with args.output.open("xb") as f:
            f.write(payload)
    else:
        data = read_history(AUDITS)
        restored = {name: restore(data, name) for name in REPORTS}
        args.output.mkdir()
        for name, raw in restored.items():
            (args.output / name).write_bytes(raw)
