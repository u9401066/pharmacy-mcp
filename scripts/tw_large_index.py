"""Reconcile a private large-image journal with the frozen fourth r12 catalog."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from tw_large_photos import ISSUES, LIMIT, PIXELS, ROOT, sources
from tw_photo_finish import collisions, coverage, jsonl
from tw_photo_rollout import next_step

from pharmacy_mcp.domain.models.appearance import PhotoRecord, Signature
from pharmacy_mcp.infrastructure.storage.photo_archive import (
    Batch,
    build,
    index_identity,
)


def journal(folder):
    if folder.is_symlink() or folder.stat().st_mode & 0o077:
        raise ValueError("Private input required.")
    rows = []
    for item in sources():
        path = folder / f"{item['n']}.json"
        retry = path.with_suffix(".retry.json")
        if path.is_symlink() or retry.is_symlink():
            raise ValueError("Linked input.")
        record = json.loads(path.read_bytes())
        if retry.exists():
            if record["item"] != item or "reason" not in record or "sha256" in record:
                raise ValueError("Invalid retry.")
            record = {
                **json.loads(retry.read_bytes()),
                "previous_failure": record["reason"],
            }
        if record["item"] != item:
            raise ValueError("Changed source or position.")
        rows.append(record)
    return rows, hashlib.sha256(jsonl(rows)).hexdigest()


def project(rows):
    refs = []
    features = {}
    public = []
    for row in rows:
        item = row["item"]
        out = {
            **item,
            "previous_reason": item["reason"],
            "previous_observed": item["observed"],
            "observed": row["observed"],
        }
        del out["reason"], out["next"]
        for k in ("bytes", "width", "height", "sha256"):
            if k in item:
                out["previous_" + k] = out.pop(k)
        for k in (
            "bytes",
            "width",
            "height",
            "format",
            "sha256",
            "previous_failure",
            "declared_bytes",
        ):
            if k in row:
                out[k] = row[k]
        reason = row.get("reason")
        if "sha256" in row and item.get("sha256", row["sha256"]) != row["sha256"]:
            reason = "source_changed"
        if reason:
            out.update(reason=reason, next=next_step(reason))
        else:
            if not (
                0 < row["bytes"] <= LIMIT
                and min(row["width"], row["height"]) >= 32
                and row["width"] * row["height"] <= PIXELS
                and row["format"] in ("JPEG", "PNG")
            ):
                raise ValueError("Oversized or invalid record.")
            sig = Signature(version="rgb8-v1", sha256=row["sha256"], grid=row["grid"])
            proxy = Signature.model_validate(row["proxy"])
            if (
                proxy.sha256 == sig.sha256
                or features.setdefault(sig.sha256, sig) != sig
            ):
                raise ValueError("Repeated query or conflicting reference.")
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
        public.append(out)
    return refs, features, public


def install(graph, base_graph, private, pin, output):
    rows, actual = journal(private)
    if actual != pin:
        raise ValueError("Observation journal changed.")
    if output.exists():
        raise FileExistsError("Choose a new audit path.")
    baseline = json.loads((ROOT / "summary.json").read_bytes())
    base, _, prior = index_identity(base_graph)
    if prior != baseline["features"] or base.snapshot != baseline["snapshot"]:
        raise ValueError("Wrong fourth catalog.")
    refs, features, records = project(rows)
    stats = coverage(graph, base.records, refs, sources())
    if (
        stats["before"] != baseline["after"]
        or stats["denominators"] != baseline["denominators"]
    ):
        raise ValueError("Changed reference denominator.")
    shared = list(collisions(graph, base.records + refs))
    issues = [x for x in records if "reason" in x]
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp)
        batch = stage / "batch.json"
        batch.write_text(Batch(snapshot=base.snapshot, records=refs).model_dump_json())
        receipt = build(
            graph,
            batch,
            stage,
            index_only=True,
            base_graph=base_graph,
            base_fingerprint=prior,
            verified_signatures=features,
        )
        batch.unlink()
        report = {
            **stats,
            "snapshot": base.snapshot,
            "prior_features": prior,
            "features": receipt["feature_fingerprint"],
            "catalog": receipt["version"],
            "prior_issues_sha256": ISSUES,
            "journal_sha256": actual,
            "source": "tfda42",
            "view": "source",
            "license": "unverified",
            "attribution": refs[0].attribution,
            "planned": len(records),
            "accepted": len(refs),
            "failures": dict(Counter(x["reason"] for x in issues)),
            "shared_files_across_permits": len(shared),
            "retries": sum("previous_failure" in x for x in records),
        }
        for name, items in (
            ("records", records),
            ("issues", issues),
            ("shared", shared),
        ):
            data = jsonl(items)
            report[name + "_sha256"] = hashlib.sha256(data).hexdigest()
            (stage / f"{name}.jsonl").write_bytes(data)
        (stage / "summary.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        )
        stage.rename(output)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("fingerprint").add_argument("private", type=Path)
    cmd = sub.add_parser("build")
    for field in ("graph", "base", "private", "output"):
        cmd.add_argument(field, type=Path)
    cmd.add_argument("--sha256", required=True)
    args = parser.parse_args()
    if args.command == "fingerprint":
        print(journal(args.private)[1])
    else:
        print(install(args.graph, args.base, args.private, args.sha256, args.output))
