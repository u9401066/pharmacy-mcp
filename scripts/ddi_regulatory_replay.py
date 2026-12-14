"""Recheck local Drugs@FDA index, review bytes and actual offline agent answers."""

import asyncio
import hashlib
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.infrastructure.providers.ddi import load_graph


def verify(root, review):
    def read(url):
        return (root / Path(urlsplit(url).path).name).read_bytes()

    entries = json.loads((root / (review["brand"] + "-nda")).read_bytes())["results"]
    matches = [
        s
        for entry in entries
        if entry["application_number"] == review["nda"]
        for s in entry["submissions"]
        if s["submission_type"] == "ORIG"
        and s["submission_status_date"] == review["approval_date"].replace("-", "")
        and any(
            d["type"] == "Review"
            and d["url"].replace("http:", "https:") == review["index_url"]
            for d in s["application_docs"]
        )
    ]
    if len(matches) != 1 or Path(review["url"]).name.encode() not in read(
        review["index_url"]
    ):
        raise ValueError("Drugs@FDA review mismatch")
    raw = read(review["url"])
    if (
        not raw.startswith(b"%PDF-")
        or hashlib.sha256(raw).hexdigest() != review["document_sha256"]
    ):
        raise ValueError("FDA PDF changed")


async def replay(root: Path | None):
    harness = PharmacyHarness()
    graph = load_graph()
    for (a, b), review in graph.regulatory.items():
        if root:
            verify(root, review)
        for q, p in [(a, b), (b, a)]:
            response = await harness.query(
                q, sources=["ddi-evidence"], context={"partner": p}, limit=1
            )
            data = response.data["provider_results"]["ddi-evidence"]
            if (
                response.status != "partial"
                or data["regulatory_reviews"] != [review]
                or not data["open_questions"][0].get("regulatory_update")
            ):
                raise ValueError("Missing review or stop condition")
        print(a, b, review["nda"], [t["trial_id"] for t in review["trials"]])
    print("regulatory_sha256", graph.regulatory_sha256, "verified_raw", bool(root))


if __name__ == "__main__":
    asyncio.run(replay(Path(sys.argv[1]) if len(sys.argv) > 1 else None))
