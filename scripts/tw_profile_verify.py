"""Verify local openFDA/EMA material without retaining or emitting label text."""

import argparse
import json
from hashlib import sha256
from importlib.resources import files
from pathlib import Path

from pharmacy_mcp.domain.models.tw_profile import MechanismBatch


def verify(source, payload):
    if source.jurisdiction == "EU":
        if sha256(payload).hexdigest() != source.sha256:
            raise ValueError("EMA document changed")
        return "document"
    records = json.loads(payload)["results"]
    if len(records) != 1 or (records[0]["id"], records[0]["version"]) != (
        source.id,
        source.version,
    ):
        raise ValueError("Different or ambiguous label version")
    item = records[0]
    if item["effective_time"] != source.effective_on.strftime("%Y%m%d"):
        raise ValueError("Label effective date changed")
    for field, expected in source.fields_sha256.items():
        value = json.dumps(
            item[field], ensure_ascii=False, separators=(",", ":")
        ).encode()
        if sha256(value).hexdigest() != expected:
            raise ValueError(f"Changed source field: {field}")
    return "fields"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    batch = MechanismBatch.model_validate_json(
        files("pharmacy_mcp")
        .joinpath("data/tw_profile_mechanisms_20261213.json")
        .read_bytes()
    )
    for name, entry in batch.entries.items():
        ext = "json" if entry.source.jurisdiction == "US" else "pdf"
        print(name, verify(entry.source, (args.folder / f"{name}.{ext}").read_bytes()))


if __name__ == "__main__":
    main()
