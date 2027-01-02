"""Join unchanged title-only reviews and reciprocal notices before retrieving details."""

import argparse
import json
import re
import runpy
from pathlib import Path

R = runpy.run_path(str(Path(__file__).with_name("atc3_index_recovery.py")))
read, sha = R["read"], R["sha"]


def select(review, gate, previous, recovered, links, probes):
    for record, scope in [
        (review, "reading_only"),
        (gate, "preflight_only"),
        (previous, "preflight_only"),
        (recovered, "identifier_review_only"),
        (links, "index_links_only"),
    ]:
        if (
            record["scope"] != scope
            or record["credit"] is not False
            or record["clinical_transfer"] is not False
        ):
            raise ValueError("Wrong review scope")
    if review["through"] != gate["through"]:
        raise ValueError("Mixed reading snapshots")
    rows = review["records"]
    if (
        not rows
        or review["counts"]["reports"] != len(rows)
        or sum(len(row["pairs"]) for row in rows.values()) != review["counts"]["pairs"]
    ):
        raise ValueError("Incomplete review")
    reuse = []
    collect = set(probes)
    edges = {}
    missing = 0
    for pid, row in rows.items():
        source = gate["records"][pid]
        if source["abstract_sha256"] != row["source"]["abstract_sha256"] or not set(
            source["current"]
        ).intersection(row["searches"]):
            raise ValueError("Changed review source")
        if not source["abstract_sha256"]:
            missing += 1
            old = previous["records"].get(pid, {})
            known = recovered["records"].get(pid)
            overlap = set(source["current"]).intersection(old.get("current", []))
            if (
                known
                and known["title_matches"]
                and not known["abstract_present"]
                and not old["abstract_sha256"]
                and not old["holds"]
                and not source["holds"]
                and any(
                    gate["current_sha256"][k] == previous["current_sha256"][k]
                    for k in overlap
                )
            ):
                reuse.append(pid)
            else:
                collect.add(pid)
        for edge in links["records"].get(pid, {}).get("links", []):
            if (
                edge["kind"] not in ("CommentOn", "ErratumIn")
                or edge["state"] != "reciprocal"
            ):
                continue
            peer = edge["pmid"]
            inverse = "CommentIn" if edge["kind"] == "CommentOn" else "ErratumFor"
            if not any(
                r["pmid"] == pid and r["kind"] == inverse and r["state"] == "reciprocal"
                for r in links["records"][peer]["links"]
            ):
                raise ValueError("Missing reciprocal relationship")
            collect.update([pid, peer])
            edges.setdefault(pid, []).append({"kind": edge["kind"], "pmid": peer})
    if missing != review["counts"]["missing_abstract"]:
        raise ValueError("Wrong missing count")
    held = set(links["held"])
    if not all(re.fullmatch("[1-9][0-9]*", p) for p in collect | held):
        raise ValueError("Invalid PMID")
    return {
        "scope": "follow_up_only",
        "credit": False,
        "clinical_transfer": False,
        "reuse": sorted(set(reuse) - collect - held),
        "links": edges,
        "held": sorted(held),
        "primary": sorted(collect),
        "remaining_notices": sorted(held - collect),
    }


def plan(review, gate, previous, roles, recovered, links, probes):
    prior = read(roles)
    recovery = read(recovered)
    if (
        recovery["roles_sha256"] != sha(roles)
        or any(prior["inputs"].get(f.name) != sha(f) for f in (previous, links))
        or read(links)["inputs"].get(previous.name) != sha(previous)
    ):
        raise ValueError("Unbound earlier index")
    report = select(
        read(review), read(gate), read(previous), recovery, read(links), probes
    )
    report["inputs"] = {
        f.name: sha(f) for f in (review, gate, previous, roles, recovered, links)
    }
    return report


def batches(report, prefix):
    if not re.fullmatch("[a-zA-Z0-9_-]+", prefix):
        raise ValueError("Unsafe prefix")
    for key, tag, scope in (
        ("primary", "ep", "preflight"),
        ("remaining_notices", "notice", "links"),
    ):
        ids = report[key]
        (digest,) = [
            v
            for k, v in report["inputs"].items()
            if k.endswith("-" + scope + ".json")
            and (scope == "links" or k == prefix + "-preflight.json")
        ]
        yield ids, tag, digest


async def fetch(report, cache, prefix):
    for ids, tag, digest in batches(report, prefix):
        await R["fetch_batches"](ids, digest, cache, prefix, tag=tag)


def verify(report, cache, prefix):
    output = {}
    captures = {}
    for ids, tag, digest in batches(report, prefix):
        for offset in range(0, len(ids), 70):
            path = cache / f"{prefix}{tag}-{offset}.json"
            raw = read(path)
            batch = R["check_batch"](raw, ids[offset : offset + 70], digest)
            captures[path.name] = {"observed": raw["observed"], "sha256": sha(path)}
            for pid, item in batch.items():
                pmc = item.get("pmcid")
                row = {
                    "doi": item.get("doi"),
                    "pmc": pmc,
                    "abstract": bool(item.get("abstractText")),
                }
                if pmc:
                    if not re.fullmatch("PMC[1-9][0-9]*", pmc):
                        raise ValueError("Invalid PMC ID")
                    row["xml"] = R["xml_scope"](
                        cache / "review" / (pmc + ".xml"), pid, pmc
                    )
                output[pid] = row
    return {**report, "captures": captures, "details": dict(sorted(output.items()))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("review", "gate", "previous", "roles", "recovered", "links"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--probes", nargs="*", default=[])
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = vars(parser.parse_args())
    retrieve = args.pop("fetch")
    cache = args.pop("cache")
    report = plan(**args)
    prefix = args["gate"].stem.removesuffix("-preflight")
    if retrieve:
        import asyncio

        if not cache:
            parser.error("--fetch requires --cache")
        asyncio.run(fetch(report, cache, prefix))
    if cache:
        report = verify(report, cache, prefix)
    print(json.dumps(report, indent=2, ensure_ascii=False))
