"""Recheck all NHI products behind incomplete seats without changing representatives."""

import argparse
import json
import runpy
from collections import Counter
from pathlib import Path

V = runpy.run_path(str(Path(__file__).with_name("atc3_volume.py")))
IDENTITY = runpy.run_path(str(Path(__file__).with_name("atc3_identity.py")))
D = V["ROOT"]
sha = V["sha"]


def prepare(queue, volume, members):
    seats = {}
    targets = {}
    for name, record in queue["records"].items():
        for seat in record["seats"]:
            group, rank = seat.split("-")
            original = volume["groups"][group]["top"][int(rank) - 1]
            rows = members[seat]
            if (
                name != original["name"]
                or seat in seats
                or len(rows) != original["products"]
            ):
                raise ValueError("Changed seat")
            seats[seat] = {
                "name": name,
                "example_code": original["example_code"],
                "codes": [],
            }
            for code, atc, ingredient, _ in rows:
                if code in targets:
                    raise ValueError("Duplicate cohort member")
                targets[code] = {"atc": [atc], "example_ingredient": ingredient}
                seats[seat]["codes"].append(code)
            if original["example_code"] not in seats[seat]["codes"]:
                raise ValueError("Missing representative")
    if len(seats) != queue["seats"] or len(queue["records"]) != queue["names"]:
        raise ValueError("Incomplete queue")
    return targets, seats


def report(master, claims, raw, triage):
    volume = D / "volume-114.json"
    identity = D / "identity-114.json"
    frozen = json.loads(identity.read_bytes())
    members = {}
    rebuilt = V["build"](master, claims, members=members)
    if rebuilt != json.loads(volume.read_bytes()) or frozen["volume_sha256"] != sha(
        volume
    ):
        raise ValueError("Changed NHI inputs or ranking")
    queue = json.loads(triage.read_bytes())
    targets, seats = prepare(queue, rebuilt, members)
    sources, products = IDENTITY["resolve_codes"](master, raw, targets)
    if {str(k): v for k, v in sources.items()} != frozen["sources"]:
        raise ValueError("Changed TFDA inputs")
    for item in seats.values():
        code = item["example_code"]
        if products[code] != frozen["exemplars"][code]:
            raise ValueError("Changed representative")
        item["registered_spellings"] = sorted(
            {name for k in item["codes"] for name in products[k].get("ingredients", [])}
        )
        item["cancelled"] = sorted(
            k for k in item["codes"] if products[k].get("cancelled")
        )
    return {
        "scope": "member_identity_only",
        "credit": False,
        "clinical_transfer": False,
        "inputs": {p.name: sha(p) for p in (triage, volume, identity)},
        "counts": {
            "seats": len(seats),
            "codes": len(products),
            "cancelled": sum(bool(r.get("cancelled")) for r in products.values()),
            "status": dict(
                sorted(Counter(r["status"] for r in products.values()).items())
            ),
        },
        "seats": seats,
        "products": {
            code: {
                "source_ingredient": targets[code]["example_ingredient"],
                **{k: v for k, v in product.items() if k != "inserts"},
            }
            for code, product in products.items()
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("master", "claims", "raw", "triage", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    result = report(args.master, args.claims, args.raw, args.triage)
    with args.output.open("x") as f:
        print(json.dumps(result, indent=2, ensure_ascii=False), file=f)
    print(result["counts"])
