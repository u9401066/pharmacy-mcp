"""Prepare local TW updates in new directories, with no silent source fallback."""

import argparse
import asyncio
import csv
import hashlib
import json
import shutil
import zipfile
from collections import defaultdict
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from pharmacy_mcp.domain.models.tw_facts import ANTIBIOTIC_SCOPE, indication_text
from pharmacy_mcp.infrastructure.storage.nhi_index import (
    NHI_DATASET_URL,
    NHI_INDEX_SCHEMA_VERSION,
    NHI_RESOURCE_ID,
)
from pharmacy_mcp.infrastructure.storage.tw_facts import vocabulary_bytes
from pharmacy_mcp.infrastructure.storage.tw_graph import (
    PERMIT,
    SOURCES,
    _csv_file,
    connect,
    metadata,
)
from pharmacy_mcp.infrastructure.storage.tw_label_html import (
    IndicationMismatch,
    match_indication,
    section_two,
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


def check_nhi(database):
    with closing(connect(database)) as db:
        info = dict(db.execute("SELECT * FROM metadata"))
        count = db.execute("SELECT count(*) FROM nhi_drugs").fetchone()[0]
        if not count or count != int(info["row_count"]):
            raise ValueError("NHI index count mismatch")
        return info


def observed(value):
    if not isinstance(value, str) or datetime.fromisoformat(value).tzinfo is None:
        raise ValueError("Missing observation time with UTC offset")
    return value


def unchanged(database, incoming, selected, nhi_database, output):
    """Recreate a receipt from local observations, never from a prior receipt."""
    with closing(connect(database)) as db:
        info = metadata(db)
    records = json.loads((incoming / "retrieval.json").read_bytes())
    if [r["id"] for r in info["sources"]] != list(SOURCES) or [
        r["source"] for r in records
    ] != list(SOURCES):
        raise ValueError("Missing, reordered or duplicate TFDA observation")
    rows = []
    for prior, record in zip(info["sources"], records, strict=True):
        key = prior["id"]
        url = f"https://data.fda.gov.tw/data/opendata/export/{key}/csv"
        if record["url"] != url or "retained_from" in prior:
            raise ValueError(f"Unverified TFDA source {key}")
        file = f"tfda-{key}.csv"
        digest = prior["sha256"]
        if sha(incoming / file) != digest or sha(selected / file) != digest:
            raise ValueError(f"Changed TFDA export {key}")
        rows.append(
            {
                "source": key,
                "url": url,
                "retrieved_at": observed(record["retrieved_at"]),
                "last_modified": record["last_modified"],
                "previous_sha256": digest,
                "received_sha256": digest,
                "selected_sha256": digest,
                "status": "unchanged",
            }
        )
    receipt = {"previous_snapshot": info["snapshot"], "sources": rows}
    if receipt != json.loads((selected / "selection.json").read_bytes()):
        raise ValueError("TFDA selection mismatch")
    index = check_nhi(nhi_database)
    data = incoming / "nhi.csv"
    observation = json.loads((incoming / "nhi-retrieval.json").read_bytes())
    if (
        index["resource_id"] != NHI_RESOURCE_ID
        or index["schema_version"] != NHI_INDEX_SCHEMA_VERSION
        or index["source_url"] != NHI_DATASET_URL
        or observation["url"] != NHI_DATASET_URL
        or index["sha256"] != sha(data)
    ):
        raise ValueError("Changed or unverified NHI export")
    receipt["nhi"] = {
        "retrieved_at": observed(observation["retrieved_at"]),
        "url": NHI_DATASET_URL,
        "received_sha256": index["sha256"],
        "bytes": data.stat().st_size,
        "status": "unchanged",
    }
    with output.open("x") as dest:
        dest.write(json.dumps(receipt, indent=2) + "\n")


def comparison(path, hashes, permit, current):
    if len(hashes) != 1 or not path.is_file() or path.is_symlink():
        return "prior_unavailable"
    with path.open("rb") as stream:
        old = stream.read(8 * 1024 * 1024 + 1)
    if hashlib.sha256(old).hexdigest() not in hashes:
        raise ValueError("Previous page does not match stored document")
    before = section_two(old, permit)
    after = section_two(current, permit)
    if not before or not after:
        return "section_unavailable"
    return (
        "same_normalized_text"
        if indication_text(before) == indication_text(after)
        else "different_text"
    )


def extract(folder, pages, previous, out, previous_pages=None):
    """Read local authorized HTML only. Leave unmatched records in a private log."""
    fields = defaultdict(set)
    urls = defaultdict(set)
    for source in [37, 39]:
        with _csv_file(folder / f"tfda-{source}.csv") as stream:
            for row in csv.DictReader(stream, strict=True):
                permit = row[PERMIT].strip()
                if source == 37:
                    fields[permit].add(row["適應症"])
                else:
                    urls[permit].update(
                        x.strip() for x in row["仿單圖檔連結"].split(";") if x.strip()
                    )
    prior = previous.read_bytes()
    existing = defaultdict(set)
    for line in prior.splitlines():
        item = json.loads(line)
        existing[item["permit"]].add(item["document_sha256"])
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
            if urls[permit] != {url} or page.is_symlink() or not page.is_file():
                status["state"] = "missing_or_multiple_sources"
                continue
            with page.open("rb") as f:
                body = f.read(8 * 1024 * 1024 + 1)
            fingerprint = hashlib.sha256(body).hexdigest()
            status.update(
                url=url,
                sha256=fingerprint,
                observed_at=datetime.fromtimestamp(
                    page.stat().st_mtime, UTC
                ).isoformat(),
                effective_on=None,
                jurisdiction="TW",
            )
            if permit in existing:
                status["previous_sha256"] = sorted(existing[permit])
                if previous_pages:
                    status["section2_comparison"] = comparison(
                        previous_pages / permit, existing[permit], permit, body
                    )
                status["state"] = (
                    "prior_document_unchanged"
                    if existing[permit] == {fingerprint}
                    else "prior_document_requires_comparison"
                )
                continue
            try:
                concept = match_indication(body, permit, expected_fields=fields[permit])
            except IndicationMismatch:
                status["state"] = "permit_text_differs"
                continue
            except ValueError:
                status["state"] = "invalid_page"
                continue
            if not concept:
                value = section_two(body, permit)
                status["state"] = (
                    "section_unavailable"
                    if not value
                    else (
                        "permit_text_differs"
                        if {indication_text(x) for x in fields[permit]}
                        != {indication_text(value)}
                        else "unmapped_section"
                    )
                )
                continue
            candidate = {
                "permit": permit,
                "url": url,
                "document_sha256": fingerprint,
                "observed_at": datetime.fromtimestamp(
                    page.stat().st_mtime, UTC
                ).isoformat(),
                "effective_on": None,
                "extractor": "tw-section2-v2",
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


async def replay(snapshot, batch, output):
    """Replay every newly added label candidate and check the public observation."""
    from pharmacy_mcp.application.harness import PharmacyHarness
    from pharmacy_mcp.config import settings

    settings.tw_graph_path = str(snapshot.resolve())
    harness = PharmacyHarness()
    observed = json.loads((batch / "decisions.json").read_bytes())
    summary = {}
    with closing(connect(snapshot)) as db:
        info = metadata(db)
    digest = hashlib.sha256(vocabulary_bytes())
    with (batch / "candidates.jsonl").open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    if info["facts"]["input_sha256"] != digest.hexdigest():
        raise ValueError("Wrong candidate batch")
    for entry in observed:
        if entry["state"] != "candidate_unreviewed":
            continue
        permit = entry["permit"]
        if permit in summary or not permit.isalnum():
            raise ValueError("Duplicate or invalid candidate")
        (candidate,) = map(
            json.loads, (batch / (permit + ".jsonl")).read_bytes().splitlines()
        )
        response = await harness.query(
            permit,
            sources=["tw-facts"],
            context={"origin": "label", "kind": "indication", "section": "2"},
        )
        if response.status != "partial":
            raise ValueError("Expected partial Taiwan evidence")
        data = response.data["provider_results"]["tw-facts"]
        (result,) = data["results"]
        if (scope := ANTIBIOTIC_SCOPE.get(candidate["concept"])) and (
            result.get("label_scope") != scope
            or result.get("susceptibility") != "not_assessed"
        ):
            raise ValueError("Lost antibiotic scope")
        if (
            data["snapshot"] != info["snapshot"]
            or result["review"] != "unreviewed"
            or any(
                result[k] != candidate[k]
                for k in (
                    "permit",
                    "concept",
                    "document_sha256",
                    "url",
                    "extractor",
                    "assertion",
                    "section",
                    "kind",
                )
            )
            or result["document_sha256"] != entry["sha256"]
        ):
            raise ValueError("Changed candidate")
        summary[permit] = result["concept"]
    files = {f.stem for f in batch.glob("*.jsonl") if f.name != "candidates.jsonl"}
    if not summary or files != summary.keys():
        raise ValueError("Incomplete candidate replay")
    with output.open("x") as f:
        json.dump(
            {
                "snapshot": info["snapshot"],
                "observations_sha256": sha(batch / "decisions.json"),
                "label_candidates_unreviewed": summary,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
        f.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select")
    for arg in ("database", "old", "incoming", "output"):
        s.add_argument(arg, type=Path)
    s.add_argument("--retain", nargs="+", type=int, default=[])
    u = sub.add_parser(
        "unchanged",
        help="Rebuild a receipt only for byte-identical TFDA and NHI observations",
    )
    for arg in ("database", "incoming", "selected", "nhi_database", "output"):
        u.add_argument(arg, type=Path)
    e = sub.add_parser("extract")
    for arg in ("folder", "pages", "previous", "output"):
        e.add_argument(arg, type=Path)
    e.add_argument("--previous-pages", type=Path)
    r = sub.add_parser("replay")
    for arg in ("snapshot", "batch", "output"):
        r.add_argument(arg, type=Path)
    args = parser.parse_args()
    if args.cmd == "replay":
        asyncio.run(replay(args.snapshot, args.batch, args.output))
    elif args.cmd == "unchanged":
        unchanged(
            args.database, args.incoming, args.selected, args.nhi_database, args.output
        )
    elif args.cmd == "select":
        prepare(args.database, args.old, args.incoming, args.output, set(args.retain))
    else:
        extract(
            args.folder, args.pages, args.previous, args.output, args.previous_pages
        )


if __name__ == "__main__":
    main()
