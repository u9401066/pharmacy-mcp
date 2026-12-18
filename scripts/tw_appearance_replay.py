"""Recheck public look-alikes and local photo conflicts. No downloads or LLM calls."""

import argparse
import asyncio
import json
from collections import Counter
from contextlib import closing
from pathlib import Path

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.application.identity_brief import identity_brief
from pharmacy_mcp.domain.models.appearance import aligned, visual_key
from pharmacy_mcp.domain.models.tw_core import SYSTEMS
from pharmacy_mcp.infrastructure.providers.registry import ProviderRegistry
from pharmacy_mcp.infrastructure.providers.tw_graph import TaiwanGraphProvider
from pharmacy_mcp.infrastructure.storage.appearance import ROWS, library
from pharmacy_mcp.infrastructure.storage.photo_archive import (
    Batch,
    read_image,
    signature,
)
from pharmacy_mcp.infrastructure.storage.tw_graph import connect

AUDIT = Path(__file__).resolve().parents[1] / "docs/architecture/audits"
BATCH = AUDIT / "tw-appearance-20261218.json"
CATALOG = "b5e9740c77359ef659d9d31fdd1ab507af739156d980e5d1152476226736ae3c"
# Frozen from TFDA 37 and 42 rows, independently of the query responses.
NAMES = {
    "Hydralazine": 1306,
    "Hydroxyzine": 7522,
    "Metoprolol Succinate": 2561,
    "Metoprolol Tartrate": 4719,
    "LIPITOR FILM-COATED TABLETS 10MG": 19070,
    "LIPITOR FILM-COATED TABLETS 40MG": 19073,
    "LIPITOR FILM-COATED TABLETS 20MG": 19076,
}
MARKS = {25: ("W", "319"), 27: ("SPC 403",), 3255: ("C75", "A100"), 6065: ("PL T20",)}


async def replay(graph: Path, photos: bool, holdout: Path | None = None) -> dict:
    batch = Batch.model_validate_json(BATCH.read_bytes())
    registry = ProviderRegistry()
    registry.register(TaiwanGraphProvider(graph))
    harness = PharmacyHarness(registry)
    rows = []
    for query, expected in NAMES.items():
        cursor = None
        seen = set()
        matches = []
        while True:
            reply = await harness.query(
                query, intent="identify", context={"cursor": cursor} if cursor else None
            )
            action = identity_brief(query, reply)["action"]
            page = reply.data["provider_results"]["tw-graph"]
            if (
                page["snapshot"] != batch.snapshot
                or action != "STOP"
                or "medication" in page
            ):
                raise ValueError("Unsafe name resolution.")
            matches.extend(page["results"])
            cursor = page["next_cursor"]
            if not cursor:
                break
            if cursor in seen or len(seen) > 100:
                raise ValueError("Cursor did not terminate.")
            seen.add(cursor)
        observed = [n for item in matches for n in item["tfda37"]]
        if (
            not matches
            or expected not in observed
            or any(
                "permit" in item or query.casefold() not in item["en"].casefold()
                for item in matches
            )
        ):
            raise ValueError(
                f"Check retrieved names and listing rows for {query}: {observed}"
            )
        rows.append(
            {
                "query": query,
                "tfda37": observed,
                "pages": len(seen) + 1,
                "resolution": page["resolution"],
                "action": action,
            }
        )
    system = SYSTEMS["fda"]
    code = {"system": system, "code": "衛署藥輸字第025485號"}
    reply = await harness.query(
        "Medication",
        intent="tw_core",
        context={
            "coding": [
                {**code, "version": "2024-06-20"},
                {**code, "version": "2099-01-01"},
            ]
        },
    )
    if (
        reply.data["providers_queried"]
        or not reply.errors
        or reply.errors[0].code != "unverified_coding_version"
    ):
        raise ValueError("Inconsistent public coding should stop before dispatch.")

    async def appearance(context):
        result = await harness.query("appearance", intent="appearance", context=context)
        if (
            result.status.value != "partial"
            or result.errors
            or result.data["providers_queried"] != ["tw-graph"]
        ):
            raise ValueError("Check graph and local photo catalog.")
        page = result.data["provider_results"]["tw-graph"]
        if (
            page["snapshot"] != batch.snapshot
            or page["action"] != "STOP"
            or "medication" in page
            or any("permit" in item for item in page["results"])
        ):
            raise ValueError("Unexpected identification or data version.")
        return page

    collisions = await appearance({"imprint": "CCP"})
    if collisions["resolution"] != "ambiguous" or not collisions["truncated"]:
        raise ValueError("Do not select a single permit for a common imprint.")
    report = {
        "snapshot": batch.snapshot,
        "listed": collisions["listed_rows"],
        "excluded": collisions["excluded_unaligned"],
        "CCP_candidates": collisions["match_count"],
        "names": rows,
        "mixed_version": reply.errors[0].code,
    }
    with closing(connect(graph)) as db:
        groups = Counter(
            visual_key(a)
            for _, _, body in db.execute(ROWS)
            if (a := aligned(json.loads(body))) is not None
        )
    report["appearance_groups"] = {
        "distinct": len(groups),
        "collisions": sum(n > 1 for n in groups.values()),
        "rows_in_collisions": sum(n for n in groups.values() if n > 1),
    }
    marks = []
    for row, sides in MARKS.items():
        context = {"imprint": sides[-1]}
        if len(sides) == 2:
            context["reverse"] = sides[0]
        found = await appearance(context)
        if row not in [item["tfda42"] for item in found["results"]]:
            raise ValueError(f"Check official markings at {row}.")
        marks.append({"row": row, "input": context, "count": found["match_count"]})
    report["marks"] = marks
    if not photos:
        return report

    images = []
    for ref in batch.records:
        sig = signature(read_image(library(graph) / "sha256" / ref.sha256))
        if sig.sha256 != ref.sha256:
            raise ValueError("Unexpected local photo digest.")
        context = {"photo": sig.model_dump()}
        found = await appearance(context)
        if (
            found["catalog"]["version"] != CATALOG
            or found["catalog"]["photos"] != 4
            or found["match_count"] != (2 if ref.row == 6065 else 1)
            or (
                ref.row == 6065
                and (
                    found["resolution"] != "ambiguous"
                    or found["results"][1]["tfda42"] != 1356
                    or found["results"][1]["basis"] != "same_listed_appearance"
                )
            )
            or found["results"][0]["tfda42"] != ref.row
            or found["results"][0]["photos"][0]["match"] != "same_digest"
        ):
            raise ValueError(f"Review image overlap at {ref.row}.")
        rejected = []
        for row, sides in MARKS.items():
            if row == ref.row:
                continue
            conflict = await appearance({**context, "imprint": sides[0]})
            if (
                conflict["resolution"] != "conflicting_observations"
                or conflict["match_count"]
                or conflict["results"]
            ):
                raise ValueError("Conflicting image and imprint must stop.")
            rejected.append(row)
        images.append(
            {
                "row": ref.row,
                "same_digest": True,
                "additional_lookalikes": found["additional_lookalikes"],
                "conflicts_stopped": rejected,
            }
        )
    report.update(catalog=CATALOG, photos=images)
    if holdout:
        other = signature(read_image(holdout))
        if (
            other.sha256
            != "5e819516ff932850d326082c462b69dc6ea182334a010b9ef786590fc8fc847c"
        ):
            raise ValueError("Check the new source file for TFDA 42 row 1356.")
        new = await appearance({"photo": other.model_dump()})
        distances = {
            str(r.row): other.distance(
                signature(read_image(library(graph) / "sha256" / r.sha256))
            )
            for r in batch.records
        }
        if new["resolution"] != "no_match" or new["match_count"] != 0:
            raise ValueError("Inspect unexpected out-of-library match.")
        report["holdout"] = {
            "tfda42": 1356,
            "observed": "2026-12-18",
            "source": "TFDA 42",
            "license": "unverified",
            "url": "https://mcp.fda.gov.tw/insert/shapeImg/becfa08c-9a7a-4df8-bda7-e4b732246983?c=o",
            "sha256": other.sha256,
            "resolution": new["resolution"],
            "rgb_error_sum": distances,
        }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graph", type=Path)
    parser.add_argument("--photos", action="store_true")
    parser.add_argument(
        "--holdout",
        type=Path,
        help="Unmodified TFDA 42 row 1356 image, outside the local archive.",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            asyncio.run(
                replay(args.graph, args.photos or bool(args.holdout), args.holdout)
            ),
            ensure_ascii=False,
            indent=2,
        )
    )
