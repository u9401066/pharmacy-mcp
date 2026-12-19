"""Freeze one complete r12 observation pass and build a new private index."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from tw_photo_collect import ROOT, backlog, read_checkpoint, transient
from tw_photo_rollout import next_step

from pharmacy_mcp.domain.models.appearance import (
    PhotoRecord,
    Signature,
    aligned,
    link_list,
    listed_appearance,
)
from pharmacy_mcp.infrastructure.storage.appearance import ROWS, comparison
from pharmacy_mcp.infrastructure.storage.photo_archive import (
    Batch,
    build,
    index_identity,
)
from pharmacy_mcp.infrastructure.storage.tw_graph import connect


def load_pass(path, pin, snapshot, items):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError("Observation journal changed.")
    return read_checkpoint(raw, snapshot, items)


def combine(first, retry, count):
    if set(first) != set(range(count)):
        raise ValueError("Do not freeze an incomplete observation pass.")
    pending = {i for i, x in first.items() if transient(x.get("reason", ""))}
    if retry.keys() != pending:
        raise ValueError("Retry only outstanding transient failures before freezing.")
    return [retry.get(n, first[n]) for n in range(count)]


def projection(rows, first, prior_hash):
    """Allowlist public metadata. Keep every failed observation in the denominator."""
    public = []
    refs = []
    features = {}
    for row in rows:
        n = row["n"]
        item = row["item"]
        entry = {"n": n, **item, "observed": row["observed"]}
        if row != first[n]:
            entry["previous_failure"] = first[n]["reason"]
        for field in ("sha256", "bytes", "width", "height"):
            if field in row:
                entry[field] = row[field]
        reason = row.get("reason")
        if item["row"] == 1947 and "sha256" in row and row["sha256"] != prior_hash:
            reason = "source_changed"
        if reason:
            entry.update(reason=reason, next=next_step(reason))
        else:
            sig = Signature(version="rgb8-v1", sha256=row["sha256"], grid=row["grid"])
            if features.setdefault(sig.sha256, sig) != sig:
                raise ValueError("Inconsistent observations of a shared original.")
            refs.append(
                PhotoRecord(
                    row=item["row"],
                    permit=item["permit"],
                    locator=item["locator"],
                    sha256=sig.sha256,
                    observed=row["observed"],
                    source="tfda42",
                    attribution="衛生福利部食品藥物管理署 TFDA 42 外觀圖檔連結",
                    license="unverified",
                    view="source",
                )
            )
        public.append(entry)
    return refs, features, public


def coverage(graph, old, refs, items):
    universe = set()
    original = set()
    with closing(connect(graph)) as db:
        for n, p, b in db.execute(ROWS):
            raw = json.loads(b)
            attrs = listed_appearance(raw)
            if attrs is not None:
                for u in link_list(attrs):
                    universe.add((n, p, u))
                    if aligned(raw) is not None:
                        original.add((n, p, u))

    def counts(records):
        keys = {(r.row, r.permit, r.locator) for r in records}
        if not keys <= universe or len(keys) != len(records):
            raise ValueError("Unverified or repeated reference.")
        return {
            "links": len(keys),
            "legacy_links": len(original & keys),
            "rows": len({r.row for r in records}),
            "files": len({r.sha256 for r in records}),
        }

    expected = universe - {(r.row, r.permit, r.locator) for r in old}
    if expected != {(r["row"], r["permit"], r["locator"]) for r in items}:
        raise ValueError("Backlog differs from uncovered graph links.")
    return {
        "denominators": {
            "links": len(universe),
            "legacy_links": len(original),
            "rows": len({t[0] for t in universe}),
        },
        "before": counts(old),
        "after": counts(old + refs),
    }


def collisions(graph, records):
    from pharmacy_mcp.domain.models.appearance import visual_key

    groups = defaultdict(list)
    for r in records:
        groups[r.sha256].append(r)
    with closing(connect(graph)) as db:
        appearances = {
            n: visual_key(a)
            for n, _, b in db.execute(ROWS)
            if (a := listed_appearance(json.loads(b))) is not None
        }
        for sha, group in sorted(groups.items()):
            if len({r.permit for r in group}) < 2:
                continue
            facts = comparison(
                db, [r.permit for r in group], ingredients=True, check_mg=True
            )
            yield {
                "sha256": sha,
                "rows": sorted({r.row for r in group}),
                "different_appearance": len({appearances[r.row] for r in group}) > 1,
                **facts,
            }


def jsonl(data):
    return "".join(
        json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n" for x in data
    ).encode()


def finish(args):
    if args.output.exists():
        raise FileExistsError("Select a fresh output directory.")
    snapshot, items = backlog(args.graph, args.queue)
    first = load_pass(args.journal, args.sha256, snapshot, items)
    retry = (
        load_pass(Path(args.retry[0]), args.retry[1], snapshot, items)
        if args.retry
        else {}
    )
    rows = combine(first, retry, len(items))
    base, _, pin = index_identity(args.base)
    receipt = json.loads((ROOT / "stdio.json").read_bytes())
    if (
        base.snapshot != snapshot
        or pin != receipt["features"]
        or len(base.records) != receipt["images"]
    ):
        raise ValueError("Expected the frozen third index.")
    prior = json.loads((ROOT.parent / "tw-visual-20261218/status.json").read_bytes())[
        "excluded"
    ][0]
    refs, features, public = projection(rows, first, prior["sha256"])
    stats = coverage(args.graph, base.records, refs, items)
    shared = list(collisions(args.graph, base.records + refs))
    content = jsonl(public)
    issues = [x for x in public if "reason" in x]
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        stage = Path(tmp)
        manifest = stage / "batch.json"
        manifest.write_bytes(
            Batch(snapshot=snapshot, records=refs).model_dump_json().encode()
        )
        new = build(
            args.graph,
            manifest,
            stage,
            index_only=True,
            base_graph=args.base,
            base_fingerprint=pin,
            verified_signatures=features,
        )
        manifest.unlink()
        summary = {
            "snapshot": snapshot,
            "prior_features": pin,
            "features": new["feature_fingerprint"],
            "catalog": new["version"],
            "records_sha256": hashlib.sha256(content).hexdigest(),
            "shared_sha256": hashlib.sha256(jsonl(shared)).hexdigest(),
            "issues_sha256": hashlib.sha256(jsonl(issues)).hexdigest(),
            "source": "tfda42",
            "attribution": "衛生福利部食品藥物管理署 TFDA 42 外觀圖檔連結",
            "license": "unverified",
            "view": "source",
            "planned": len(items),
            "accepted": len(refs),
            "prior_exclusions_rechecked": 25,
            "retries": len(retry),
            "failures": dict(Counter(x["reason"] for x in issues)),
            "shared_files_across_permits": len(shared),
            **stats,
        }
        (stage / "records.jsonl").write_bytes(content)
        (stage / "shared.jsonl").write_bytes(jsonl(shared))
        (stage / "issues.jsonl").write_bytes(jsonl(issues))
        (stage / "summary.json").write_text(
            json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        stage.rename(args.output)
    print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("graph", "queue", "base", "journal", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--retry", nargs=2, metavar=("JOURNAL", "SHA256"))
    finish(parser.parse_args())
