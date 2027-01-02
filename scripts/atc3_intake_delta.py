"""Append verified search receipts without re-reading unrelated articles. Fixed graph only."""

import argparse
import json
import runpy
from pathlib import Path

T = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
EXT = runpy.run_path(str(Path(__file__).with_name("atc3_page_extension.py")))
read, sha = T["read"], T["sha"]


def combine(prior, incoming, touched, conflicts, sources):
    if (
        prior["scope"] != "reading_leads_only"
        or not incoming["receipts"]
        or prior["receipts"].keys() & incoming["receipts"].keys()
        or any(
            prior.get(k) != incoming.get(k)
            for k in (
                "scope",
                "snapshot",
                "through",
                "patch_sha256",
                "include_challenges",
            )
        )
        or "previously_reviewed" not in prior
        or "previously_reviewed" not in incoming
    ):
        raise ValueError("Need additional receipts under the same reviewed graph")
    if not prior["conflicts"].keys() & touched <= conflicts.keys():
        raise ValueError("Unaccounted version conflict")
    result = {
        **prior,
        "receipts": dict(sorted((prior["receipts"] | incoming["receipts"]).items())),
        "conflicts": dict(sorted((prior["conflicts"] | conflicts).items())),
    }
    for key in ("candidates", "previously_reviewed"):
        rows = [r for r in prior[key] if r["pmid"] not in touched]
        for row in incoming[key]:
            pid = row["pmid"]
            if pid not in touched:
                raise ValueError("Unexpected PMID")
            if pid not in conflicts:
                (ids,) = sources[pid].values()
                rows.append({**row, "searches": sorted(ids)})
        if key == "candidates":
            rows.sort(key=lambda r: (r["needed"], -len(r["pairs"]), r["pmid"]))
        else:
            rows.sort(key=lambda r: r["pmid"])
        result[key] = rows
    return result


def extend(source, patch, cache, paths):
    prior = read(source)
    if sha(patch) != prior["patch_sha256"] or any(
        p.parent.resolve() != source.parent.resolve() for p in paths
    ):
        raise ValueError("Changed baseline or outside receipts")
    old = EXT["archive"](source)
    known = {pid for r in old.values() for pid in r["pmids"]}
    if (
        len(known) != prior["counts"]["pmids"]
        or len(old) != prior["counts"]["searches"]
        or sum(len(r["pmids"]) for r in old.values()) != prior["counts"]["hits"]
    ):
        raise ValueError("Prior archive count mismatch")
    pages = [r for p in paths for r in read(p).values()]
    keys = {r["id"] for r in pages}
    if not keys or keys.intersection(old) or len(keys) != len(pages):
        raise ValueError("Reused page identifier")
    touched = {pid for r in pages for pid in r["pmids"]}
    incoming = T["sweep"](
        patch,
        cache,
        paths,
        split_reviewed=True,
        challenges=prior.get("include_challenges", False),
    )
    archive_paths = [source.parent / k for k in prior["receipts"]]
    _, sources, conflicts, counts = T["pooled_articles"](
        archive_paths + paths, cache, only_pmids=touched
    )
    if set(sources) != touched:
        raise ValueError("Incomplete receipt index")
    result = combine(prior, incoming, touched, conflicts, sources)
    result["counts"] = {
        "searches": len(old) + len(pages),
        "hits": prior["counts"]["hits"] + incoming["counts"]["hits"],
        "pmids": len(known | touched),
        "version_conflicts": len(result["conflicts"]),
        "candidate_pmids": len(result["candidates"]),
        "candidate_names": len(
            {n for row in result["candidates"] for n in row["pairs"]}
        ),
    }
    delta = {
        "scope": "reading_leads_only",
        "credit": False,
        "clinical_transfer": False,
        "parent_sha256": sha(source),
        "added_receipts": incoming["receipts"],
        "added_searches": len(keys),
        "old_pages_reopened": sum(
            not touched.isdisjoint(r["pmids"]) for r in old.values()
        ),
        "touched": counts["pmids"],
        "already_known": len(touched & known),
        "new_pmids": len(touched - known),
        "new_conflicts": sorted(conflicts.keys() - prior["conflicts"].keys()),
        "new_candidates": [r for r in result["candidates"] if r["pmid"] not in known],
    }
    return result, delta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "patch", "cache"):
        parser.add_argument(key, type=Path)
    parser.add_argument("receipts", type=Path, nargs="+")
    parser.add_argument("--sweep", action="store_true")
    args = parser.parse_args()
    result, delta = extend(args.source, args.patch, args.cache, args.receipts)
    print(json.dumps(result if args.sweep else delta, ensure_ascii=False, indent=2))
