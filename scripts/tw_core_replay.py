"""Reproduce the TW Core Medication subset cross-check and local validator controls."""

import argparse
import asyncio
import json
import tarfile
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.application.identity_brief import identity_brief
from pharmacy_mcp.domain.models.tw_core import SYSTEMS
from pharmacy_mcp.domain.models.tw_core_subset import (
    CODE_VERSION,
    CODESET_SHA256,
    DISPLAY_SHA256,
)
from pharmacy_mcp.domain.models.tw_identity import PROFILE
from pharmacy_mcp.infrastructure.providers.registry import ProviderRegistry
from pharmacy_mcp.infrastructure.providers.tw_graph import TaiwanGraphProvider

PACKAGE_SHA = "2fa1419fa48d15452cd2d0ab7678a5404026bb6edac4d5331a43be5837e275c7"
CONTROLS = {
    "duplicate": "max allowed",
    "badform": "matching slice is required",
    "cross": "Wrong Display Name",
}


def read_package(path: Path) -> None:
    if sha256(path.read_bytes()).hexdigest() != PACKAGE_SHA:
        raise ValueError("Review changed TW Core package before replay")
    with tarfile.open(path, "r:gz") as package:

        def member(name: str) -> bytes:
            f = package.extractfile("package/" + name + ".json")
            if not f:
                raise ValueError("Missing package member")
            return f.read()

        raw = member("CodeSystem-medication-fda-tw")
        cs = json.loads(raw)
        if (
            sha256(raw).hexdigest() != CODESET_SHA256
            or cs["version"] != CODE_VERSION
            or cs["url"] != SYSTEMS["fda"]
            or {
                item["code"]: sha256(item["display"].encode()).hexdigest()
                for item in cs["concept"]
            }
            != DISPLAY_SHA256
        ):
            raise ValueError("Unexpected TW Core coding subset")


async def prepare(package: Path, graph: Path, out: Path, source: Path) -> None:
    read_package(package)
    raw = source.read_bytes()
    if (
        sha256(raw).hexdigest()
        != "4b1a673864fc6933de4f6277bf461cefdaf981cb75817e72b92efa915a84d751"
    ):
        raise ValueError("Review changed official example")
    example = json.loads(raw)
    registry = ProviderRegistry()
    registry.register(TaiwanGraphProvider(graph))
    h = PharmacyHarness(registry)
    resources = {"example": example}
    for control in CONTROLS:
        case = deepcopy(example)
        case.pop("text", None)
        if control == "badform":
            case["form"]["coding"] = [
                {"system": "http://www.whocc.no/atc", "code": "J01DD04"}
            ]
        if control == "cross":
            case["code"]["coding"][0]["display"] = "Warfarin"
        if control == "duplicate":
            case["code"]["coding"] *= 2
        resources[control] = case
    counts: Counter[str] = Counter()
    snapshots = set()
    for n, key in enumerate(sorted(DISPLAY_SHA256)):
        r = await h.query(key, intent="identify")
        decision = identity_brief(key, r)
        page = r.data["provider_results"]["tw-graph"]
        snapshots.add(page["snapshot"])
        counts[page.get("tw_core", {}).get("label_check", page["resolution"])] += 1
        if "medication" in page:
            if decision.get("permit") != key or page["medication"]["meta"][
                "profile"
            ] != [PROFILE]:
                raise ValueError("Unexpected export")
            resources[f"permit-{n:02}"] = page["medication"]
    if len(snapshots) != 1 or len(resources) == len(CONTROLS) + 1:
        raise ValueError("Missing positive exports or changed snapshot")
    out.mkdir(exist_ok=False)
    for name, resource in resources.items():
        (out / f"{name}.json").write_text(
            json.dumps(resource, ensure_ascii=False), encoding="utf-8"
        )
    print(
        json.dumps(
            {
                "snapshot": snapshots.pop(),
                "subset": len(DISPLAY_SHA256),
                "counts": counts,
                "resources": len(resources),
            }
        )
    )


def check(cases: Path, outcome: Path) -> None:
    expected = {p.stem for p in cases.glob("*.json")}
    if not {*CONTROLS, "example"} <= expected or not any(
        k.startswith("permit-") for k in expected
    ):
        raise ValueError("Incomplete controls")
    counts: Counter[str] = Counter()
    for entry in json.loads(outcome.read_bytes())["entry"]:
        r = entry["resource"]
        if r["resourceType"] != "OperationOutcome":
            raise ValueError("Missing OperationOutcome")
        metadata = {
            item["url"].split("/")[-1]: item["valueString"]
            for item in r["extension"]
            if "valueString" in item
        }
        if "Version 7.0.10 " not in metadata["validator-version"]:
            raise ValueError("Unexpected validator version")
        path = Path(metadata["operationoutcome-file"])
        name = path.stem
        if (
            path.parent.resolve() != cases.resolve()
            or name not in expected
            or not r.get("issue")
        ):
            raise ValueError("Unexpected or duplicate outcome")
        expected.remove(name)
        issues = r["issue"]
        counts.update(i["severity"] for i in issues)
        errors = [
            i["details"]["text"] for i in issues if i["severity"] in {"error", "fatal"}
        ]
        if name in CONTROLS:
            if len(errors) != 1 or CONTROLS[name] not in errors[0]:
                raise ValueError(f"Wrong rejection: {name}")
        elif errors or any(i["severity"] == "warning" for i in issues):
            raise ValueError(f"Unexpected error: {name}")
    if expected:
        raise ValueError("Missing validator result")
    print(json.dumps(counts))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("--package", type=Path)
    parser.add_argument("--example", type=Path)
    parser.add_argument("--graph", type=Path)
    parser.add_argument("--outcome", type=Path)
    args = parser.parse_args()
    if args.package and args.graph and args.example and not args.outcome:
        asyncio.run(prepare(args.package, args.graph, args.cases, args.example))
    elif args.outcome and not (args.package or args.graph or args.example):
        check(args.cases, args.outcome)
    else:
        parser.error("Use --package, --example and --graph, or --outcome")


if __name__ == "__main__":
    main()
