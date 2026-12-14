"""Prepare local TW updates in new directories, with no silent source fallback."""

import argparse
import csv
import hashlib
import json
import shutil
import zipfile
from collections import defaultdict
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from pharmacy_mcp.domain.models.tw_facts import indication_code
from pharmacy_mcp.infrastructure.storage.tw_graph import (
    PERMIT,
    SOURCES,
    _csv_file,
    connect,
    metadata,
)
from pharmacy_mcp.infrastructure.storage.tw_label_html import (
    match_indication,
    verify_html,
)


def sha(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def prepare(db_path, old, new, directory, retain):
    with closing(connect(db_path)) as db:
        info = metadata(db)
    sources = {s["id"]: s for s in info["sources"]}
    retrieval = {
        s["source"]: s for s in json.loads((new / "retrieval.json").read_bytes())
    }
    if set(retrieval) != set(SOURCES) or not retain <= set(SOURCES):
        raise ValueError("Missing or invalid export ID")
    directory.mkdir(parents=True)
    report = []
    for key in SOURCES:
        file = f"tfda-{key}.csv"
        incoming = new / file
        with incoming.open("rb") as probe:
            truncated = probe.read(4) == b"PK\x03\x04" and not zipfile.is_zipfile(
                incoming
            )
        if truncated != (key in retain):
            raise ValueError(f"Explicit retention required only for broken ZIP {key}")
        selected = old / file if truncated else incoming
        previous = sources[key]["sha256"]
        expected = sha(selected)
        if truncated and expected != previous:
            raise ValueError("Unverified fallback")
        shutil.copyfile(selected, directory / file)
        if sha(directory / file) != expected:
            raise ValueError("Changed input")
        report.append(
            {
                **retrieval[key],
                "previous_sha256": previous,
                "received_sha256": sha(incoming),
                "selected_sha256": expected,
                "status": "retained_truncated_zip"
                if truncated
                else "unchanged"
                if previous == expected
                else "changed",
            }
        )
    (directory / "selection.json").write_text(
        json.dumps({"previous_snapshot": info["snapshot"], "sources": report}, indent=2)
        + "\n"
    )


def extract(folder, pages, previous, out):
    """Read local authorized HTML only. Leave unmatched records in a private log."""
    fields = defaultdict(set)
    urls = defaultdict(set)
    for source in [37, 39]:
        with _csv_file(folder / f"tfda-{source}.csv") as stream:
            for row in csv.DictReader(stream, strict=True):
                permit = row[PERMIT].strip()
                if source == 37:
                    fields[permit].add(indication_code(row["適應症"]))
                else:
                    urls[permit].update(
                        x.strip() for x in row["仿單圖檔連結"].split(";") if x.strip()
                    )
    prior = previous.read_bytes()
    existing = {json.loads(line)["permit"] for line in prior.splitlines()}
    out.mkdir(parents=True)
    decisions = []
    with (out / "candidates.jsonl").open("xb") as dest:
        dest.write(prior)
        if prior and not prior.endswith(b"\n"):
            dest.write(b"\n")
        for page in sorted(pages.iterdir()):
            permit = page.name
            url = "https://mcp.fda.gov.tw/exportpdf/" + permit
            status = {"permit": permit}
            decisions.append(status)
            if permit in existing:
                status["state"] = "prior_document_requires_comparison"
                continue
            if urls[permit] != {url} or page.is_symlink() or not page.is_file():
                status["state"] = "missing_or_multiple_sources"
                continue
            with page.open("rb") as f:
                body = f.read(8 * 1024 * 1024 + 1)
            try:
                concept = match_indication(body, permit)
            except ValueError:
                status["state"] = "invalid_page"
                continue
            if not concept:
                status["state"] = "unmapped_section"
                continue
            if fields[permit] != {concept}:
                status["state"] = "permit_field_unmapped_or_disagrees"
                continue
            candidate = {
                "permit": permit,
                "url": url,
                "document_sha256": hashlib.sha256(body).hexdigest(),
                "observed_at": datetime.fromtimestamp(
                    page.stat().st_mtime, UTC
                ).isoformat(),
                "effective_on": None,
                "extractor": "tw-section2-v1",
                "section": "2",
                "paragraph": 1,
                "kind": "indication",
                "concept": concept,
                "assertion": "affirmed",
                "population": "unspecified",
            }
            path = out / (permit + ".jsonl")
            path.write_text(json.dumps(candidate, ensure_ascii=False) + "\n")
            verify_html(page, path)
            dest.write(path.read_bytes())
            status["state"] = "candidate_unreviewed"
    (out / "decisions.json").write_text(
        json.dumps(decisions, ensure_ascii=False, indent=2) + "\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select")
    for arg in ("database", "old", "incoming", "output"):
        s.add_argument(arg, type=Path)
    s.add_argument("--retain", nargs="+", type=int, default=[])
    e = sub.add_parser("extract")
    for arg in ("folder", "pages", "previous", "output"):
        e.add_argument(arg, type=Path)
    args = parser.parse_args()
    if args.cmd == "select":
        prepare(args.database, args.old, args.incoming, args.output, set(args.retain))
    else:
        extract(args.folder, args.pages, args.previous, args.output)


if __name__ == "__main__":
    main()
