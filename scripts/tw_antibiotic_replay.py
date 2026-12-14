"""核對 ATC 原頁、TFDA 43 詞表及新舊藥證候選，無網路請求。"""

import argparse
import asyncio
import csv
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.config import settings
from pharmacy_mcp.infrastructure.storage.tw_antibiotic import (
    DATA,
    atc_digest,
    reference,
    vocabulary,
)
from pharmacy_mcp.infrastructure.storage.tw_graph import _csv_file


def verify_sources(folder, source):
    names = vocabulary()
    if sha256(source.read_bytes()).hexdigest() != names["source"]["sha256"]:
        raise ValueError("Changed TFDA 43")
    observed = defaultdict(set)
    with _csv_file(source) as stream:
        for row in csv.DictReader(stream, strict=True):
            observed[row["成分代碼"].strip()].add(row["成分名稱"].strip())
    for code, (term, _) in names["terms"].items():
        if observed[code] != {term}:
            raise ValueError("Absent, conflicting or changed ingredient")
    for name in json.loads(DATA.joinpath("antibiotic_atc.json").read_bytes())[
        "entries"
    ]:
        ref = reference(name)
        code = ref["code"]
        raw = (folder / f"{code}.html").read_bytes()
        text = raw.decode("latin1")
        marker = f'<td>{code}&nbsp;</td><td><a href="./?code={code}&showdescription=yes">{ref["index_term"]}</a>'
        if (
            sha256(raw).hexdigest() != ref["sha256"]
            or text.count(marker) != 1
            or "Last updated: \n" + ref["updated_on"] not in text
        ):
            raise ValueError(f"Check ATC source {code}")
    print(
        "verified",
        len(names["terms"]),
        "TFDA terms and",
        len(json.loads(DATA.joinpath("antibiotic_atc.json").read_bytes())["entries"]),
        "ATC references",
    )


def compare(old, new):
    def rows(report):
        items = {entry["catalog_row_sha256"]: entry for entry in report["local_only"]}
        summary = report["summary"]
        if (
            len(items) != summary["records"]
            or len(report["local_only"]) != len(items)
            or any(
                (x["status"] == "candidate_only")
                != any(r["status"] == "ingredient_candidate" for r in x["results"])
                for x in items.values()
            )
            or Counter(x["status"] for x in items.values()) != summary["status"]
        ):
            raise ValueError("Invalid audit denominator")
        return items

    def candidates(items):
        return {
            (k, r["permit"])
            for k, x in items.items()
            for r in x["results"]
            if r["status"] == "ingredient_candidate"
        }

    a, b = rows(old), rows(new)
    if (
        a.keys() != b.keys()
        or any(
            old["summary"][k] != new["summary"][k]
            for k in ("catalog_sha256", "nhi_sha256")
        )
        or any(
            (r["status"] == "inactive") != (b[k]["status"] == "inactive")
            for k, r in a.items()
        )
    ):
        raise ValueError("Different catalog or NHI")
    if candidates(a) - candidates(b):
        raise ValueError("Lost prior composition candidate")
    return {
        "before": old["summary"],
        "after": new["summary"],
        "gained_pairs": len(candidates(b) - candidates(a)),
        "lost_pairs": 0,
    }


async def replay(snapshot):
    settings.tw_graph_path = str(snapshot.resolve())
    harness = PharmacyHarness()
    result = {}
    snapshots = set()
    for name in json.loads(DATA.joinpath("antibiotic_atc.json").read_bytes())[
        "entries"
    ]:
        ref = reference(name)
        context = {"system": "antibiotic", "scope": "listed"}
        matches = []
        stops = Counter()
        seen = set()
        while True:
            reply = await harness.query(
                name, sources=["tw-graph"], context=context, limit=5
            )
            if reply.status != "partial" or not any(
                s.version == ref["sha256"] for s in reply.sources
            ):
                raise ValueError("Missing classification source or stop condition")
            page = reply.data["provider_results"]["tw-graph"]
            snapshots.add(page["snapshot"])
            info = page["classification"]
            if any(info[k] != v for k, v in ref.items()) or (
                info.get("stop") and page["results"]
            ):
                raise ValueError("Classification mismatch")
            for product in page["results"]:
                permit = product["permit"]
                if permit in seen:
                    raise ValueError("Repeated permit")
                seen.add(permit)
                check = product["composition_check"]
                if check["status"] == "ingredient_candidate":
                    matches.append(permit)
                else:
                    stops.update(check["reasons"])
            if not page["next_cursor"]:
                break
            context["cursor"] = page["next_cursor"]
        result[name] = {
            "code": ref["code"],
            "scope": ref["scope"],
            "stop": info.get("stop"),
            "listed": None if info.get("stop") else len(seen),
            "candidates": matches,
            "overlapping_stops": dict(stops),
        }
    if len(snapshots) != 1:
        raise ValueError("Changing snapshot")
    return {
        "snapshot": snapshots.pop(),
        "names_sha256": vocabulary()["sha256"],
        "index_sha256": atc_digest(),
        "examples": result,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("atc", type=Path)
    parser.add_argument("tfda43", type=Path)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--compare", nargs=3, type=Path, metavar=("OLD", "STRICT", "NATIONAL")
    )
    args = parser.parse_args()
    verify_sources(args.atc, args.tfda43)
    result = asyncio.run(replay(args.snapshot))
    if args.compare:
        old, strict, national = [json.loads(p.read_bytes()) for p in args.compare]
        if (
            strict["summary"]["mode"] != "catalog_atc"
            or national["summary"]["mode"] != "national"
            or national["summary"]["index_sha256"] != result["index_sha256"]
            or any(
                x["summary"]["graph"] != result["snapshot"]
                or x["summary"]["names_sha256"] != result["names_sha256"]
                for x in [strict, national]
            )
        ):
            raise ValueError("Rebuild the catalog audit against this version")
        result["strict"] = compare(old, strict)
        result["national"] = compare(strict, national)
        for item in national["local_only"]:
            if item["national_screen"]:
                example = result["examples"][item["classification"]["query_name"]]
                matches = [
                    x["permit"]
                    for x in item["results"]
                    if x["status"] == "ingredient_candidate"
                ]
                if example["candidates"] != matches or example["listed"] != len(
                    item["results"]
                ):
                    raise ValueError("National audit and harness disagree")
    with args.output.open("x") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
