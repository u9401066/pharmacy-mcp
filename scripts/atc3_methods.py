"""Prioritize study methods across frozen searches. No automated identity inference."""

import argparse
import hashlib
import json
import re
import runpy
from collections import Counter, defaultdict
from pathlib import Path

TRIAGE = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
read = TRIAGE["read"]
sha = TRIAGE["sha"]
ID = re.compile(r"[1-9][0-9]{0,11}")


def expressions(items):
    if (
        not isinstance(items, list)
        or not items
        or any(
            not isinstance(x, str) or not x.strip() or x != x.casefold() for x in items
        )
        or len(items) != len(set(items))
    ):
        raise ValueError("Expected distinct lower-case literal terms")
    return re.compile(
        r"(?<![\w-])(?:"
        + "|".join(re.escape(k) for k in sorted(items, key=lambda x: (-len(x), x)))
        + r")(?![\w-])"
    )


CAPTURE = re.compile(r"(?:[a-zA-Z0-9_-]+-)?full-([1-9][0-9]{0,11})\.json")


def cached_responses(folder, files):
    """Verify requested and returned IDs. Never mistake an access notice for a paper."""
    rows = defaultdict(list)
    for filename in sorted(files):
        match = CAPTURE.fullmatch(filename)
        if not match:
            raise ValueError("Invalid capture name")
        pid = match[1]
        raw = (folder / filename).read_bytes()
        obj = json.loads(raw)
        ids = obj.get("identifiers") or {}
        if (
            obj.get("tool") != "get_fulltext"
            or ids.get("pmid") != pid
            or ids.get("requested") != {"kind": "pmid", "value": pid}
        ):
            raise ValueError("Wrong study response")
        body = (obj.get("content") or "").strip()
        state = "unavailable"
        if "not available for public api users" in body.casefold():
            state = "notice"
        elif body and obj.get("fulltext_available") is True:
            state = "preview"
        rows[pid].append(
            {
                "file": filename,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "state": state,
                "pmc": ids.get("pmcid"),
            }
        )
    return rows


def overlap_review(abstracts, entries):
    """Flag high text overlap for manual cohort checks. Never merge PMIDs."""
    # Index distinct token windows. Only candidate papers sharing a window
    # need a comparison. Do not persist words or fingerprints of passages.
    index = defaultdict(list)
    sizes = {}
    excluded = Counter()
    flags = []
    for pid, entry in sorted(entries.items()):
        versions = abstracts.get(pid, set())
        if (
            entry["action"] in {"check_versions", "check_identifiers"}
            or len(versions) > 1
        ):
            excluded["ambiguous"] += 1
            continue
        words = re.findall(r"\w+", next(iter(versions), "").casefold())
        windows = set(
            zip(words, words[1:], words[2:], words[3:], words[4:], strict=False)
        )
        n = len(windows)
        if n < 50:
            excluded["short_or_missing"] += 1
            continue
        sizes[pid] = n
        common = Counter()
        for window in windows:
            peers = index[window]
            common.update(peers)
            peers.append(pid)
        for other, count in sorted(common.items()):
            union = n + sizes[other] - count
            if 5 * count >= 4 * union:
                flags.append(
                    {"pmids": [other, pid], "intersection": count, "union": union}
                )
    return {
        "scope": "check_possible_shared_cohort",
        "token_window": 5,
        "min_windows": 50,
        "min_jaccard": 0.8,
        "compared_pmids": len(sizes),
        "excluded": dict(sorted(excluded.items())),
        "flags": flags,
    }


def select(plan, receipts, cache, conflicts, prior, *, abstracts=None):
    """Only literal co-mentions, including unconfirmed parent names and strengths."""
    if (
        not isinstance(plan, dict)
        or not plan
        or any(
            not n.strip()
            or not isinstance(v, dict)
            or set(v) != {"search", "partners"}
            or set(v["search"]) & set(v["partners"])
            for n, v in plan.items()
        )
    ):
        raise ValueError("Empty reading plan")
    queries = {
        name: (expressions(row["search"]), expressions(row["partners"]))
        for name, row in plan.items()
    }
    focus = expressions(sorted({x for row in plan.values() for x in row["search"]}))
    searches = {}
    hits = {}
    pids = defaultdict(set)
    for receipt in receipts:
        code = receipt["id"]
        if code in searches:
            if receipt != {**searches[code], "name": receipt["name"]}:
                raise ValueError("Mismatched duplicate receipt")
            continue
        searches[code] = receipt
        for article in TRIAGE["verified_articles"](receipt, cache):
            pid = article["pmid"]
            if not ID.fullmatch(pid):
                raise ValueError("Invalid PMID")
            if pmc := article.get("pmc_id"):
                pids[pid].add(pmc)
            text = " ".join(
                article.get(k) or "" for k in ("title", "abstract")
            ).casefold()
            if not focus.search(text) or TRIAGE["EXCLUDE"].search(
                str(article.get("publication_types"))
            ):
                continue
            for name, (terms, partners) in queries.items():
                if not terms.search(text):
                    continue
                co = sorted(set(partners.findall(text)))
                if not co:
                    continue
                row = hits.setdefault(
                    pid, {"searches": set(), "leads": defaultdict(set)}
                )
                if abstracts is not None:
                    abstracts[pid].add((article.get("abstract") or "").strip())
                row["searches"].add(code)
                row["leads"][name].update(co)
    owners = defaultdict(set)
    for pid, files in prior.items():
        if pid not in hits:
            continue
        pids[pid].update(f["pmc"] for f in files if f["pmc"])
    for pid, ids in pids.items():
        for value in ids:
            owners[value].add(pid)
    out = {}
    for pid, row in sorted(hits.items()):
        files = prior.get(pid, [])
        ids = pids[pid]
        if pid in conflicts:
            action = "check_versions"
        elif len(ids) > 1 or any(
            len(owners[value]) != 1 or not re.fullmatch("PMC[1-9][0-9]{0,11}", value)
            for value in ids
        ):
            action = "check_identifiers"
        elif any(f["state"] == "preview" for f in files):
            action = "read_cached_preview"
        elif files:
            action = "check_access"
        elif ids:
            action = "seek_pmc"
        else:
            action = "seek_original"
        out[pid] = {
            "action": action,
            "searches": sorted(row["searches"]),
            "leads": {k: sorted(v) for k, v in sorted(row["leads"].items())},
            "pmc": sorted(ids),
            "captures": files,
        }
    return out


def report(sweep, plan, cache, captures, *, overlap=False):
    guide = read(sweep)
    if guide["scope"] != "reading_leads_only" or not guide["receipts"]:
        raise ValueError("Needs a frozen sweep")
    targets = read(plan)
    frozen = read(sweep.parent / "screen-114.json")
    if not targets.keys() <= frozen.keys() or guide["receipts"].get(
        "screen-114.json"
    ) != sha(sweep.parent / "screen-114.json"):
        raise ValueError("Unknown target or unbound cohort")
    rows = []
    for name, digest in guide["receipts"].items():
        path = sweep.parent / name
        if path.name != name or sha(path) != digest:
            raise ValueError("Changed receipt set")
        rows.extend(read(path).values())
    abstracts = defaultdict(set) if overlap else None
    entries = select(
        targets,
        rows,
        cache,
        guide["conflicts"],
        cached_responses(cache / "review", captures),
        abstracts=abstracts,
    )
    return {
        "scope": "reading_leads_only",
        "clinical_transfer": False,
        "through": guide["through"],
        "search_mentions": sum(len(x["searches"]) for x in entries.values()),
        "distinct_pmids": len(entries),
        "sweep_sha256": sha(sweep),
        "plan_sha256": sha(plan),
        "counts": dict(
            sorted(Counter(entry["action"] for entry in entries.values()).items())
        ),
        **({"overlap": overlap_review(abstracts, entries)} if overlap else {}),
        "records": entries,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("sweep", "plan", "cache", "output"):
        p.add_argument(name, type=Path)
    p.add_argument(
        "--replay",
        type=Path,
        help="Replay only the captures bound to this earlier result",
    )
    p.add_argument(
        "--overlap",
        action="store_true",
        help="Flag high abstract overlap between distinct PMIDs for human review",
    )
    args = p.parse_args()
    if args.replay:
        frozen = read(args.replay)
        captures = {
            f["file"] for row in frozen["records"].values() for f in row["captures"]
        }
    else:
        captures = {
            f.name
            for f in (args.cache / "review").glob("*full-*.json")
            if CAPTURE.fullmatch(f.name)
        }
    result = report(
        args.sweep,
        args.plan,
        args.cache,
        captures,
        overlap=args.overlap or bool(args.replay and "overlap" in frozen),
    )
    if args.replay and frozen != result:
        raise ValueError("Changed reading inputs")
    with args.output.open("x") as out:
        print(json.dumps(result, ensure_ascii=False, indent=2), file=out)
    print(result["counts"])


if __name__ == "__main__":
    main()
