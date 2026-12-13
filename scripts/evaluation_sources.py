"""Compare evaluation locators to immutable TFDA exports without invoking a model."""

import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

from pharmacy_mcp.infrastructure.storage.tw_graph import PERMIT, _csv_file


def verify(review, folder):
    requests = defaultdict(lambda: defaultdict(list))
    for item in review["items"].values():
        for ref in item["locators"]:
            requests[str(ref["dataset"])][ref["permit"]].append(ref["rows"])
    checked = 0
    for key, permits in requests.items():
        source = review["sources"][key]
        path = folder / f"tfda-{int(key)}.csv"
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != source["sha256"]:
                raise ValueError(f"Different TFDA {key} observation")
        found = defaultdict(list)
        with _csv_file(path) as stream:
            for n, row in enumerate(csv.DictReader(stream, strict=True), 1):
                permit = row[PERMIT].strip()
                if permit in permits:
                    found[permit].append(n)
        for permit, groups in permits.items():
            for rows in groups:
                if not rows or not set(rows).issubset(found[permit]):
                    raise ValueError(f"Invalid TFDA {key} locator")
                if key in {"37", "43"} and found[permit] != rows:
                    raise ValueError(f"Incomplete TFDA {key} product rows")
                checked += len(rows)
    return checked


if __name__ == "__main__":
    data = json.loads(Path("evals/phase1/tw-review.json").read_text(encoding="utf-8"))
    print("TFDA locator rows checked:", verify(data, Path(sys.argv[1])))
