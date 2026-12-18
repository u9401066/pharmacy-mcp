"""Measure whole-frame similarity on paired public labels, never infer a clinical dose."""

import argparse
import hashlib
import json
from collections import Counter
from io import BytesIO
from pathlib import Path

from pharmacy_mcp.infrastructure.storage.photo_archive import (
    Batch,
    read_image,
    signature,
)

ROOT = (
    Path(__file__).resolve().parents[1] / "docs/architecture/audits/tw-tablet-20261218"
)


def classify(kind, same, score, limit):
    if kind == "same_permit":
        if same:
            return "duplicate"
        return "retrieved" if score <= limit else "miss"
    if kind != "different_mg":
        raise ValueError("Unknown group.")
    return "different_mg_returned" if score <= limit else "separated"


def summary(rows):
    output = {}
    for kind in ("same_permit", "different_mg"):
        items = [r for r in rows if r["kind"] == kind]
        output[kind] = {
            "planned": len(items),
            "distinct_pixels": sum(r.get("same_pixels") is False for r in items),
            "same_pixels": sum(r.get("same_pixels") is True for r in items),
            **{
                method: dict(Counter(item.get(method, "incomplete") for item in items))
                for method in ("rgb8", "squeezenet")
            },
        }
    return output


def extract(path, ref, encode):
    from PIL import Image, ImageOps

    data = read_image(path)
    if hashlib.sha256(data).hexdigest() != ref.sha256:
        raise ValueError("Local file differs from the accepted manifest.")
    rgb8 = signature(data)
    with Image.open(BytesIO(data)) as im:
        rgba = ImageOps.exif_transpose(im).convert("RGBA")
        img = Image.new("RGB", rgba.size, "white")
        img.paste(rgba, mask=rgba.getchannel("A"))
        raw = hashlib.sha256(str(img.size).encode())
        raw.update(img.tobytes())
        return rgb8, raw.hexdigest(), encode(img)


def replay(folder, batch_file, weights):
    from tw_visual_cases import MODEL_SHA, encoder

    info = json.loads((ROOT / "plan.json").read_bytes())
    content = (ROOT / "cases.jsonl").read_bytes()
    if hashlib.sha256(content).hexdigest() != info["cases_sha256"]:
        raise ValueError("Changed selection.")
    raw = batch_file.read_bytes()
    batch = Batch.model_validate_json(raw)
    refs = {r.locator: r for r in batch.records}
    if len(refs) != len(batch.records) or batch.snapshot != info["snapshot"]:
        raise ValueError("Unexpected or duplicate source.")
    encode = encoder(weights)
    results = []
    for number, group in enumerate(map(json.loads, content.splitlines()), 1):
        kind = group["kind"]
        members = group["members"]
        pair = []
        missing = []
        for item in members:
            ref = refs.pop(item["locator"], None)
            if not ref:
                missing.append([item["row"], item["part"]])
                continue
            if (
                ref.source != "tfda42"
                or ref.row != item["row"]
                or ref.permit != item["permit"]
            ):
                raise ValueError("Reference does not match selection.")
            pair.append((folder / f"{ref.row}-{item['part']}", ref))
        result = {"case": number, "kind": kind}
        if missing:
            result["missing"] = missing
        else:
            a, b = [extract(path, ref, encode) for path, ref in pair]
            same = a[1] == b[1]
            distance = a[0].distance(b[0])
            delta = round((1 - float(a[2] @ b[2])) * 1_000_000)
            result.update(
                same_pixels=same,
                rgb_error_sum=distance,
                cosine_distance_ppm=delta,
                rgb8=classify(kind, same, distance, 768),
                squeezenet=classify(kind, same, delta, 50000),
            )
        results.append(result)
    if refs:
        raise ValueError("Unexpected references outside the planned pairs.")
    return {
        "snapshot": batch.snapshot,
        "cases_sha256": info["cases_sha256"],
        "batch_sha256": hashlib.sha256(raw).hexdigest(),
        "model_sha256": MODEL_SHA,
        "summary": summary(results),
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("folder", "batch", "model"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(replay(args.folder, args.batch, args.model), indent=2))
