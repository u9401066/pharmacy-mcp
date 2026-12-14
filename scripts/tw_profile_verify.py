"""Verify local openFDA/EMA/JAPIC/PubChem material without retaining or emitting label text."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from pharmacy_mcp.domain.models.tw_profile import SynonymSource
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles


def verify(source, payload):
    if isinstance(source, SynonymSource):
        records = json.loads(payload)["InformationList"]["Information"]
        if (
            source.version != "sha256:" + sha256(payload).hexdigest()
            or len(records) != 1
            or str(records[0]["CID"]) != source.id
            or not {source.canonical, source.term} <= set(records[0]["Synonym"])
        ):
            raise ValueError("Changed or ambiguous PubChem synonym")
        return "synonym"
    if source.jurisdiction in {"EU", "JP"}:
        if sha256(payload).hexdigest() != source.sha256:
            raise ValueError(f"{source.jurisdiction} document changed")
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
    book, _ = load_profiles()
    for name, source in {**book.mechanism_sources, **book.alias_sources}.items():
        if isinstance(source, SynonymSource):
            print(
                name, verify(source, (args.folder / f"{source.id}.json").read_bytes())
            )
            continue
        ext = "json" if source.jurisdiction == "US" else "pdf"
        print(name, verify(source, (args.folder / f"{name}.{ext}").read_bytes()))

    for name, contrast in book.contrasts.items():
        record = json.loads((args.folder / f"{contrast.pmid}.json").read_bytes())
        if (
            str(record["pmid"]) != contrast.pmid
            or record["doi"] != contrast.doi
            or record["title"] != contrast.title
            or sha256(record["abstract"].encode()).hexdigest()
            != contrast.abstract_sha256
        ):
            raise ValueError("Changed contrasting study")
        print(name, contrast.pmid, "abstract")


if __name__ == "__main__":
    main()
