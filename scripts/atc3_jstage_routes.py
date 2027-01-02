"""Map archived title requests to frozen seats without trusting request IDs."""

import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

D = Path(__file__).resolve().parents[1] / "docs/architecture/atc3"


def route(volume, reviewed_terms, batches):
    # Only a curator-reviewed term is a lookup key. This is never a salt mapping.
    seats = {}
    for group, data in volume["groups"].items():
        for rank, row in enumerate(data["top"], 1):
            ident = (row["name"], row["example_code"])
            seats.setdefault(ident, []).append(f"{group}-{rank}")
    result = {}
    corrections = []
    for batch, manifest in batches.items():
        for key in manifest["queries"]:
            ref = f"{batch}/{key}"
            url = manifest["sources"][key]["url"]
            terms = parse_qs(urlsplit(url).query).get("article", [])
            if len(terms) != 1 or terms[0] not in reviewed_terms or ref in result:
                raise ValueError("Duplicate or unreviewed request")
            match = reviewed_terms[terms[0]]
            candidates = seats.get((match["name"], match["example_code"]), [])
            if len(candidates) != 1:
                raise ValueError("Ambiguous or unknown frozen seat")
            seat = candidates[0]
            result[ref] = seat
            if key.rsplit("-", 1)[0] != seat:
                corrections.append(ref)
    return {
        "scope": "search_only",
        "credit": False,
        "clinical_transfer": False,
        "routes": result,
        "corrected_request_ids": corrections,
    }


def generate():
    hashes = {}

    def read(name):
        raw = (D / name).read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        return json.loads(raw)

    result = route(
        read("volume-114.json"),
        read("v07-japan-terms.json"),
        {k: read(f"{k}-japan.json") for k in ("u90", "v05")},
    )
    return {**result, "inputs": hashes}


if __name__ == "__main__":
    print(json.dumps(generate(), ensure_ascii=False, indent=2))
