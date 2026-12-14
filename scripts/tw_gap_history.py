"""Lossless source distribution history. Never rewrite an original gap report."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

AUDITS = Path(__file__).resolve().parents[1] / "docs/architecture/audits"
LAST_VERSION = 94
HISTORY = f"tw-gap-history-r4-v3-{LAST_VERSION}.json"
COMPRESSED = HISTORY + ".xz"
HISTORY_SHA256 = "3757fbb0bd0d80d63296818708f943485877993811e0bdd24e94f6822cd58234"
MAX_BYTES = 2 * 1024 * 1024


def report_names(through):
    return ("tw-profile-expanded-r4-v3.json",) + tuple(
        f"tw-profile-gaps-r4-v{n}.json" for n in range(4, through + 1)
    )


REPORTS = report_names(LAST_VERSION)


def encode(value):
    return (json.dumps(value, ensure_ascii=False) + "\n").encode()


def assemble(audits, names=REPORTS):
    """Build the index deterministically, including in an isolated Hatch build."""
    rows = {}
    reports = {}

    def payload():
        return encode({"rows": [json.loads(r) for r in rows], "reports": reports})

    for name in names:
        raw = (audits / name).read_bytes()
        report = json.loads(raw)
        report["gaps"] = [rows.setdefault(encode(g), len(rows)) for g in report["gaps"]]
        reports[name] = {"sha256": sha256(raw).hexdigest(), "report": report}
        if len(reports) == len(REPORTS) and len(names) > len(REPORTS):
            checked(payload())
    return payload()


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


def verify(payload, audits, names=REPORTS):
    data = json.loads(payload)
    if tuple(data["reports"]) != names:
        raise ValueError("Missing or unexpected historical reports")
    from curation import gate

    previous = None
    previous_digest = None
    for name in names:
        raw = restore(data, name)
        if raw != (audits / name).read_bytes():
            raise ValueError("History differs from frozen original: " + name)
        current = json.loads(raw)
        if previous is not None:
            gate(previous, current, previous_digest)
        previous = current
        previous_digest = sha256(raw).hexdigest()


def plan(audits, through):
    """Check the existing pin before proposing an append. Never write files."""
    if through < LAST_VERSION:
        raise ValueError("Cannot discard frozen versions")
    for n in range(LAST_VERSION + 1, through + 1):
        path = audits / f"tw-profile-gaps-r4-v{n}.json"
        if not path.is_file():
            raise FileNotFoundError(path)
    names = report_names(through)
    raw = assemble(audits, names)
    if through == LAST_VERSION:
        checked(raw)
    if len(raw) > MAX_BYTES:
        raise ValueError("History exceeds the distribution decoder limit")
    verify(raw, audits, names)
    data = json.loads(raw)
    reports = data["reports"]
    changes = []
    for name in names[len(REPORTS) :]:
        report = reports[name]["report"]
        changes.append(
            {
                "file": name,
                "sha256": reports[name]["sha256"],
                "mapping": report["mapping"],
                **report["delta"],
            }
        )
    return {
        "pinned_through": LAST_VERSION,
        "through": through,
        "sha256": sha256(raw).hexdigest(),
        "bytes": len(raw),
        "reports": len(reports),
        "distinct_rows": len(data["rows"]),
        "rows": sum(len(r["report"]["gaps"]) for r in reports.values()),
        "changes": changes,
    }


def checked(raw):
    if sha256(raw).hexdigest() != HISTORY_SHA256:
        raise ValueError("Changed history archive")
    return raw


def decompress(payload):
    import lzma

    decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=32 * 1024 * 1024)
    try:
        raw = decoder.decompress(payload, max_length=MAX_BYTES)
    except lzma.LZMAError as exc:
        raise ValueError("Invalid compressed history") from exc
    if not decoder.eof or decoder.unused_data:
        raise ValueError("Invalid compressed history")
    return raw


def unpack_history(payload):
    return checked(decompress(payload))


LEDGERS = (
    "tw-aspirin-aluminum-r11-v32.json",
    "tw-combinations-r11-v20.json",
    "tw-combinations-r11-v22.json",
    "tw-cough-r11-v29.json",
    "tw-declarations-r11-v34.json",
    "tw-embedded-r11-v24.json",
    "tw-extract-r11-v27.json",
    "tw-html-r11-v23.json",
    "tw-liquids-r11-v36.json",
    "tw-multi-r11-v26.json",
    "tw-pdf-r11-v25.json",
    "tw-portions-r11-v35.json",
    "tw-preparations-r11-v33.json",
    "tw-product-names-r11-v30.json",
    "tw-replayed-labels-r11-v31.json",
    "tw-scan-pages-r11-v18.json",
    "tw-material-names-r11-v63.json",
    "tw-20261214-labels-r11.json",
    "tw-20261214-recheck-r11.json",
    "tw-20261214-page-observations.json",
    "tw-small-products-r11-v19.json",
    "tw-extract-recheck-r11-v51.json",
)
LEDGER_ARCHIVE = "tw-formulation-ledgers-v4.json.xz"
LEDGER_SHA256 = "2ce426a1b5a65351841e4e6ffbceb25a51cd012dd40ff7d647c31ecadebb54aa"


def check_ledgers(raw):
    if sha256(raw).hexdigest() != LEDGER_SHA256:
        raise ValueError("Changed formulation ledgers")
    return raw


def ledger_codec():
    # The isolated hatch build has no installed project dependencies.
    import runpy

    path = (
        Path(__file__).resolve().parents[1]
        / "src/pharmacy_mcp/infrastructure/storage/tw_profile_archive.py"
    )
    return runpy.run_path(str(path))


def pack_ledgers(audits):
    import lzma

    raw = ledger_codec()["_index"](ledger_bytes(audits))
    filters = [
        {"id": lzma.FILTER_LZMA2, "preset": 6 | lzma.PRESET_EXTREME, "lc": 4, "pb": 0}
    ]
    return lzma.compress(raw, filters=filters)


def unpack_ledgers(payload):
    codec = ledger_codec()
    encoded = decompress(payload)
    raw = codec["_expand"](encoded)
    if len(raw) > MAX_BYTES or codec["_index"](raw) != encoded:
        raise ValueError("Invalid formulation ledger index")
    return check_ledgers(raw)


def ledger_bytes(audits):
    if any(
        p.name != LEDGER_ARCHIVE
        for p in audits.glob("tw-formulation-ledgers-*.json.xz")
    ):
        raise ValueError("Incompatible formulation ledgers")
    bundle = audits / LEDGER_ARCHIVE
    if bundle.is_file():
        if any((audits / name).exists() for name in LEDGERS):
            raise ValueError("Ambiguous formulation ledgers")
        return unpack_ledgers(bundle.read_bytes())
    sources = {name: (audits / name).read_bytes().decode() for name in LEDGERS}
    return check_ledgers(
        json.dumps(sources, ensure_ascii=False, separators=(",", ":")).encode()
    )


def history_bytes(audits):
    # The source distribution omits these files in favour of the pinned index.
    # Never silently drop a newly staged report that has yet to be indexed.
    unindexed = {
        p.name for p in audits.glob("tw-profile-gaps-r4-v[0-9][0-9]*.json")
    } - set(REPORTS)
    if unindexed:
        raise ValueError(f"Unindexed gap reports: {sorted(unindexed)}")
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
    if name in LEDGERS and (audits / LEDGER_ARCHIVE).is_file():
        return json.loads(ledger_bytes(audits))[name].encode()
    path = audits / name
    if path.exists() or name not in REPORTS:
        return path.read_bytes()
    return restore(read_history(audits), name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("pack", "restore"):
        commands.add_parser(action).add_argument("output", type=Path)
    commands.add_parser("plan").add_argument("through", type=int)
    args = parser.parse_args()
    if args.action == "plan":
        print(json.dumps(plan(AUDITS, args.through), ensure_ascii=False, indent=2))
    elif args.action == "pack":
        payload = pack(AUDITS)
        with args.output.open("xb") as f:
            f.write(payload)
    else:
        data = read_history(AUDITS)
        restored = {name: restore(data, name) for name in REPORTS}
        args.output.mkdir()
        for name, raw in restored.items():
            (args.output / name).write_bytes(raw)
