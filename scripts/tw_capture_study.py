"""Validate privately held original captures and evaluate the actual candidate path."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from pharmacy_mcp.domain.models.appearance import Appearance, aligned
from pharmacy_mcp.domain.models.capture import CaptureStudy
from pharmacy_mcp.infrastructure.storage.appearance import comparison, search
from pharmacy_mcp.infrastructure.storage.photo_archive import (
    Batch,
    build,
    read_image,
    signature,
)
from pharmacy_mcp.infrastructure.storage.tw_graph import connect, metadata


def pilot_plan():
    root = (
        Path(__file__).resolve().parents[1]
        / "docs/architecture/audits/tw-tablet-20261218"
    )
    original = (root / "cases.jsonl").read_bytes()
    plan = json.loads((root / "plan.json").read_bytes())
    if hashlib.sha256(original).hexdigest() != plan["cases_sha256"]:
        raise ValueError("Changed case selection.")
    slots = []
    for number, line in enumerate(original.splitlines(), 1):
        if number not in {1, 2, 3, 7, 138}:
            continue
        for j, item in enumerate(json.loads(line)["members"]):
            known = number in (7, 138) or (number in (1, 2) and j == 0)
            for device in ("D001", "D002", "D003"):
                if device == "D001" and not known:
                    continue
                slots.append(
                    {
                        "case": number,
                        "row": item["row"],
                        "permit": item["permit"],
                        "device": device,
                        "role": "gallery"
                        if device == "D001"
                        else "known"
                        if known
                        else "unseen",
                    }
                )
    return {
        "protocol": "tw-capture-v1",
        "kind": "plan_only",
        "snapshot": plan["snapshot"],
        "cases_sha256": plan["cases_sha256"],
        "units": len(slots),
        "images": 2 * len(slots),
        "slots": slots,
    }


def check_plan(study):
    plan = pilot_plan()
    expected = Counter(
        (s["row"], s["permit"], s["device"], s["role"]) for s in plan["slots"]
    )
    actual = Counter((c.row, c.permit, c.device, c.role) for c in study.captures)
    if (
        study.snapshot != plan["snapshot"]
        or study.kind != "pilot"
        or expected != actual
    ):
        raise ValueError("Not a complete r12 pilot. Keep deviations separate.")


def validate(graph, study, inbox):
    signatures = {}
    pixels = set()
    with closing(connect(graph)) as db:
        info = metadata(db)
        if info["snapshot"] != study.snapshot:
            raise ValueError("Study and graph snapshots differ.")
        for cap in study.captures:
            rows = db.execute(
                "SELECT body FROM edges JOIN listed ON listed.id=edges.permit WHERE source=42 AND row_no=? AND permit=?",
                (cap.row, cap.permit),
            ).fetchall()
            if len(rows) != 1 or aligned(json.loads(rows[0][0])) is None:
                raise ValueError("Require an unambiguous, listed package and TFDA row.")
            proof = read_image(inbox / "evidence" / cap.package_sha256)
            if hashlib.sha256(proof).hexdigest() != cap.package_sha256:
                raise ValueError("Changed package evidence.")
            for sha in (cap.front, cap.back):
                data = read_image(inbox / "images" / sha)
                if hashlib.sha256(data).hexdigest() != sha:
                    raise ValueError("Changed capture.")
                sig = signature(data, publish=True)
                with Image.open(BytesIO(data)) as image:
                    if (
                        min(image.size) < 640
                        or image.mode != "RGB"
                        or "transparency" in image.info
                    ):
                        raise ValueError(
                            "Require opaque RGB, short edge at least 640 pixels."
                        )
                    digest = hashlib.sha256(str(image.size).encode())
                    digest.update(image.tobytes())
                if digest.digest() in pixels:
                    raise ValueError("Duplicate decoded pixels.")
                pixels.add(digest.digest())
                signatures[sha] = sig
    return signatures


def summarize(results):
    hits = Counter(x["unit"] for x in results if x["target_at_3"])
    return {
        "images": len(results),
        "units": len({x["unit"] for x in results}),
        **{
            key: sum(x[key] for x in results)
            for key in (
                "target_at_1",
                "target_at_3",
                "target_at_10",
                "any_candidate",
                "other_displayed",
                "wrong_singleton",
                "different_mg_displayed",
                "mg_incomplete",
                "truncated",
                "conflict",
                "no_match",
            )
        },
        "both_sides_at_3": sum(n == 2 for n in hits.values()),
    }


def evaluate(graph, manifest, inbox, *, r12_pilot=False):
    raw = manifest.read_bytes()
    study = CaptureStudy.model_validate_json(raw)
    if r12_pilot:
        check_plan(study)
    signatures = validate(graph, study, inbox)
    gallery = [
        cap.record(side)
        for cap in study.captures
        if cap.role == "gallery"
        for side in ("front", "back")
    ]
    results = []
    groups = defaultdict(list)
    with TemporaryDirectory() as temp, closing(connect(graph)) as db:
        work = Path(temp)
        local = work / "study.db"
        local.symlink_to(graph.resolve())
        plan = work / "gallery.json"
        plan.write_text(
            Batch(snapshot=study.snapshot, records=gallery).model_dump_json()
        )
        receipt = build(local, plan, inbox / "images")
        usable_codes = any(
            s["id"] == 43 and not s.get("retained_from")
            for s in metadata(db)["sources"]
        )
        labels = dict(db.execute("SELECT row_no,permit FROM edges WHERE source=42"))
        for cap in study.captures:
            if cap.role == "gallery":
                continue
            for side in ("front", "back"):
                page = search(
                    local, Appearance(photo=signatures[getattr(cap, side)]), 10
                )
                if (
                    page["catalog"]["method"] != "rgb8-v1"
                    or page["catalog"]["max_error_sum"] != 768
                    or page["action"] != "STOP"
                    or page["catalog"]["same_digest_permits"]
                    or page["catalog"]["photos"] != len(gallery)
                ):
                    raise ValueError("Study leakage or unsafe decision.")
                displayed = page["results"]
                positions = [
                    i
                    for i, x in enumerate(displayed, 1)
                    if labels[x["tfda42"]] == cap.permit and x["basis"] == "photo"
                ]
                rank = min(positions, default=11)
                others = {labels[x["tfda42"]] for x in displayed} - {cap.permit}
                comparisons = [
                    comparison(
                        db, [cap.permit, p], ingredients=usable_codes, check_mg=True
                    )["listed_mg_check"]
                    for p in sorted(others)
                ]
                entry = {
                    "unit": cap.unit,
                    "role": cap.role,
                    "device": cap.device,
                    "side": side,
                    "lighting": cap.lighting,
                    "background": cap.background,
                    "target_at_1": rank <= 1,
                    "target_at_3": rank <= 3,
                    "target_at_10": rank <= 10,
                    "any_candidate": bool(displayed),
                    "other_displayed": bool(others),
                    "wrong_singleton": page["match_count"] == 1 and bool(others),
                    "different_mg_displayed": "different" in comparisons,
                    "mg_incomplete": "incomplete" in comparisons,
                    "truncated": page["truncated"],
                    "conflict": page["resolution"] == "conflicting_observations",
                    "no_match": page["resolution"] == "no_match",
                    "action": page["action"],
                }
                results.append(entry)
                groups[cap.role].append(entry)
                groups[f"{cap.role}/{cap.device}"].append(entry)
    return {
        "protocol": study.protocol,
        "kind": study.kind,
        "r12_pilot_checked": r12_pilot,
        "snapshot": study.snapshot,
        "manifest_sha256": hashlib.sha256(raw).hexdigest(),
        "gallery_images": len(gallery),
        "gallery_features": receipt["feature_fingerprint"],
        "method": "rgb8-v1",
        "max_error_sum": 768,
        "groups": {name: summarize(group) for name, group in sorted(groups.items())},
        "results": results,
        "action": "STOP",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("schema")
    sub.add_parser("plan")
    run = sub.add_parser("evaluate")
    run.add_argument("--r12-pilot", action="store_true")
    for field in ("graph", "manifest", "inbox"):
        run.add_argument(field, type=Path)
    args = parser.parse_args()
    if args.command == "schema":
        report = CaptureStudy.model_json_schema()
    elif args.command == "plan":
        report = pilot_plan()
    else:
        report = evaluate(
            args.graph, args.manifest, args.inbox, r12_pilot=args.r12_pilot
        )
    print(json.dumps(report, indent=2, ensure_ascii=False))
