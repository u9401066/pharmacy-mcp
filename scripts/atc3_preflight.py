"""Check repeat hits against overlapping archive pages before drafting a new batch."""

import argparse
import hashlib
import json
import runpy
from collections import Counter, defaultdict
from pathlib import Path

PUB = runpy.run_path(str(Path(__file__).with_name("atc3_publication_status.py")))
T = PUB["M"]
action = runpy.run_path(str(Path(__file__).with_name("atc3_recheck_delta.py")))[
    "action"
]
read, sha = T["read"], T["sha"]


def title_key(title):
    # Punctuation, case and a notice prefix may differ. Never infer a DOI.
    return " ".join(
        PUB["PREFIX"].sub("", title, count=1).strip(" .:").casefold().split()
    )


def collect(cache, prior, status, fresh):
    queue, alerts = read(prior), read(status)
    if (
        alerts["sweep_sha256"] != sha(prior)
        or alerts["through"] != queue["through"]
        or not set(queue["receipts"].values()) <= set(alerts["receipt_files"])
        or fresh.name in queue["receipts"]
    ):
        raise ValueError("Mixed history")
    selection = read(fresh)
    reuse = set(selection) == {"reuse_searches"}
    current = {} if reuse else selection
    ids = selection["reuse_searches"] if reuse else [r["id"] for r in current.values()]
    if not isinstance(ids, list) or not all(isinstance(k, str) and k for k in ids):
        raise ValueError("Invalid search selection")
    keys = set(ids)
    if not keys or len(keys) != len(ids):
        raise ValueError("Empty or repeated receipt")
    # Select only from the locked history. Never trust a caller's copy of a receipt.
    historical = []
    for name, digest in queue["receipts"].items():
        path = prior.parent / name
        if path.name != name or sha(path) != digest:
            raise ValueError("Changed receipt")
        for r in read(path).values():
            if r["id"] in keys:
                if not reuse:
                    raise ValueError("Previously used search")
                if current.setdefault(r["id"], r) != r:
                    raise ValueError("Ambiguous archived search")
            else:
                historical.append(r)
    if reuse and current.keys() != keys:
        raise ValueError("Unknown archived search")
    wanted = {p for r in current.values() for p in r["pmids"]}
    historical = [r for r in historical if not wanted.isdisjoint(r["pmids"])]
    papers = {}
    versions = defaultdict(lambda: defaultdict(set))
    flagged = defaultdict(set)
    notices = defaultdict(set)
    seen = set()
    hashes = {}
    for r in [*historical, *current.values()]:
        key = r["id"]
        if key in seen:
            if hashes[key] != r["sha256"]:
                raise ValueError("Conflicting receipt ID")
            continue
        seen.add(key)
        hashes[key] = r["sha256"]
        for item in T["verified_articles"](r, cache):
            pid = item["pmid"]
            flags = PUB["flags"](item)
            if flags and item.get("title"):
                notices[title_key(item["title"])].add(pid)
            if pid not in wanted:
                continue
            flagged[pid].update(flags)
            material = [
                item.get(k)
                for k in ("title", "abstract", "publication_types", "mesh_terms")
            ]
            digest = hashlib.sha256(
                json.dumps(material, sort_keys=True).encode()
            ).hexdigest()
            versions[pid][digest].add(key)
            if key in keys:
                papers[pid] = item
    rows = {}
    for pid, item in sorted(papers.items()):
        reasons = sorted(flagged[pid])
        if pid in alerts["pending"]:
            reasons.append("prior_alert")
        if len(versions[pid]) > 1 or pid in queue["conflicts"]:
            reasons.append("version_conflict")
        linked = sorted(notices[title_key(item["title"])] - {pid})
        if linked:
            reasons.append("check_related_notice")
        abstract = item.get("abstract")
        hits = sorted({k for searches in versions[pid].values() for k in searches})
        rows[pid] = {
            "current": [k for k in hits if k in keys],
            "previous": [k for k in hits if k not in keys],
            "action": action(item, bool(reasons)),
            "holds": reasons,
            "title_matches": linked,
            "abstract_sha256": hashlib.sha256(abstract.encode()).hexdigest()
            if abstract and not reasons
            else None,
        }
    return {
        "scope": "preflight_only",
        "credit": False,
        "clinical_transfer": False,
        "through": queue["through"],
        "inputs": {p.name: sha(p) for p in (prior, status, fresh)},
        "current_sha256": {key: hashes[key] for key in sorted(keys)},
        "counts": {
            "new_searches": 0 if reuse else len(keys),
            **({"reused_searches": len(keys)} if reuse else {}),
            "historical_searches": queue["counts"]["searches"],
            "historical_pages_read": len(seen if reuse else seen - keys),
            "pmids": len(rows),
            "repeated": len(rows)
            if reuse
            else sum(bool(r["previous"]) for r in rows.values()),
        },
        "actions": dict(sorted(Counter(r["action"] for r in rows.values()).items())),
        "records": rows,
    }


def replay(cache, path):
    """Bind a preflight to the same archive and the current local captures."""
    report = read(path)
    files = {}
    for name, digest in report["inputs"].items():
        source = path.parent / name
        if source.name != name or sha(source) != digest:
            raise ValueError("Changed preflight input")
        files[name] = source
    tag = report["through"].split("-", 1)[1]
    prior = files.pop(f"sweep-114-{tag}.json")
    status = files.pop(f"{tag}-status.json")
    (fresh,) = files.values()
    if collect(cache, prior, status, fresh) != report:
        raise ValueError("Changed preflight")
    return report


def check_selection(report, row):
    """A read priority never substitutes for review. Reject quarantined evidence."""
    for key in row["searches"]:
        if key not in report["current_sha256"]:
            raise ValueError("Search outside preflight")
    for finding in row["findings"]:
        pid = finding["pmid"]
        item = report["records"].get(pid)
        if (
            not item
            or item["holds"]
            or not item["abstract_sha256"]
            or not set(row["searches"]).intersection(item["current"])
        ):
            raise ValueError(f"Unverified or quarantined PMID {pid}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("cache", "prior", "status", "fresh"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            collect(args.cache, args.prior, args.status, args.fresh),
            indent=2,
            ensure_ascii=False,
        )
    )
