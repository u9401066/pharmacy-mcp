"""Offline look-alike retrieval checks. The target is a different permit, never identity."""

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

MODEL_SHA = "1eeff551a67ae8d565ca33b572fc4b66e3ef357b0eb2863bb9ff47a918cc4088"
ROOT = (
    Path(__file__).resolve().parents[1] / "docs/architecture/audits/tw-visual-20261218"
)


def rank_case(pairs, peers, limit):
    """Lower values rank first. Count a mixed result as containing an outsider."""
    ordered = sorted(pairs)
    selected = [n for score, n in ordered if score <= limit]
    return {
        "nearest": ordered[0][1] if ordered else None,
        "top3": [n for _, n in ordered[:3]],
        "has_peer": any(n in peers for n in selected),
        "other_group": any(n not in peers for n in selected),
        "stopped": not selected,
        "selected": selected,
    }


def evaluate(samples):
    methods = {"rgb8": 768, "squeezenet": 50000}
    rows = []
    for n, q in sorted(samples.items()):
        gallery = {
            r: s
            for r, s in samples.items()
            if s["permit"] != q["permit"]
            and s["pixels"] != q["pixels"]
            and s["sha"] != q["sha"]
        }
        peers = sorted(r for r, s in gallery.items() if s["group"] == q["group"])
        item = {"row": n, "peers": peers, "gallery_rows": len(gallery)}
        for method, limit in methods.items():
            scores = []
            for r, s in gallery.items():
                if method == "rgb8":
                    distance = q["rgb"].distance(s["rgb"])
                else:
                    distance = round(
                        (1 - float(q["embedding"] @ s["embedding"])) * 1_000_000
                    )
                scores.append((distance, r))
            item[method] = rank_case(scores, peers, limit)
        rows.append(item)
    summary = {}
    eligible = [row for row in rows if row["peers"]]
    for method in methods:
        summary[method] = {
            "nearest_peer": sum(r[method]["nearest"] in r["peers"] for r in eligible),
            "peer_in_top3": sum(
                any(n in r["peers"] for n in r[method]["top3"]) for r in eligible
            ),
            "returned_peer": sum(r[method]["has_peer"] for r in eligible),
            "returned_other_group": sum(r[method]["other_group"] for r in eligible),
            "stopped": sum(r[method]["stopped"] for r in eligible),
            "no_peer_stopped": sum(
                r[method]["stopped"] for r in rows if not r["peers"]
            ),
            "no_peer_returned_other": sum(
                not r[method]["stopped"] for r in rows if not r["peers"]
            ),
        }
    return {
        "limits": methods,
        "eligible": len(eligible),
        "no_peer": len(rows) - len(eligible),
        "summary": summary,
        "observations": rows,
    }


def encoder(model):
    import numpy as np
    import onnx
    import onnxruntime as ort
    from PIL import Image

    raw = model.read_bytes()
    if hashlib.sha256(raw).hexdigest() != MODEL_SHA:
        raise ValueError("Unexpected SqueezeNet 1.1 weights.")
    net = onnx.load_model_from_string(raw)
    feature = "squeezenet0_concat7"
    net.graph.output.append(
        onnx.helper.make_tensor_value_info(
            feature, onnx.TensorProto.FLOAT, [1, 512, 13, 13]
        )
    )
    config = ort.SessionOptions()
    config.intra_op_num_threads = 1
    session = ort.InferenceSession(
        net.SerializeToString(), config, providers=["CPUExecutionProvider"]
    )

    def encode(rgb):
        image = rgb.resize((224, 224), Image.Resampling.BILINEAR)
        x = np.asarray(image, dtype=np.float32) / 255
        x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
        vector = session.run(
            [feature], {"data": x.transpose(2, 0, 1)[None].astype(np.float32)}
        )[0].mean(axis=(2, 3))[0]
        norm = np.linalg.norm(vector)
        if not np.isfinite(norm) or norm == 0:
            raise ValueError("Invalid image features.")
        return vector / norm

    return encode


def run(folder, model):
    from PIL import Image, ImageOps

    encode = encoder(model)
    batch = Batch.model_validate_json((ROOT / "batch.json").read_bytes())
    plan = json.loads((ROOT / "cohort.json").read_bytes())
    receipt = json.loads((ROOT / "status.json").read_bytes())
    groups = {
        m["row"]: (i, m)
        for i, g in enumerate(plan["photo_groups"])
        for m in g["members"]
    }
    if (
        hashlib.sha256((ROOT / "cohort.json").read_bytes()).hexdigest()
        != receipt["cohort_sha256"]
        or batch.snapshot != plan["snapshot"]
        or len(batch.records) != receipt["accepted"]
        or {r.row for r in batch.records}
        != {*groups} - {e["row"] for e in receipt["excluded"]}
    ):
        raise ValueError("Incomplete frozen cohort.")
    samples = {}
    for ref in batch.records:
        group, source = groups[ref.row]
        raw = read_image(folder / str(ref.row))
        sig = signature(raw)
        if (
            ref.source != "tfda42"
            or ref.sha256 != sig.sha256
            or ref.locator != source["locator"]
            or ref.permit != source["permit"]
        ):
            raise ValueError(f"Changed reference at row {ref.row}.")
        with Image.open(BytesIO(raw)) as image:
            rgba = ImageOps.exif_transpose(image).convert("RGBA")
            rgb = Image.new("RGB", rgba.size, "white")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
            hashed = hashlib.sha256(str(rgb.size).encode())
            hashed.update(rgb.tobytes())
            samples[ref.row] = {
                "group": group,
                "permit": ref.permit,
                "sha": sig.sha256,
                "rgb": sig,
                "pixels": hashed.hexdigest(),
                "embedding": encode(rgb),
            }
    counts = Counter(s["pixels"] for s in samples.values())
    return {
        "model_sha256": MODEL_SHA,
        "batch_sha256": hashlib.sha256((ROOT / "batch.json").read_bytes()).hexdigest(),
        "pixel_groups": len(counts),
        "duplicate_pixel_groups": sum(n > 1 for n in counts.values()),
        **evaluate(samples),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.folder, args.model), indent=2))
