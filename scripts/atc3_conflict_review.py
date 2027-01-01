"""Explain frozen PubMed version conflicts without choosing a winning capture."""

import argparse
import hashlib
import json
import runpy
from collections import Counter, defaultdict
from pathlib import Path

PUB = runpy.run_path(str(Path(__file__).with_name("atc3_publication_status.py")))
T = PUB["M"]
read, sha = T["read"], T["sha"]
FIELDS = ("title", "abstract", "publication_types", "mesh_terms")


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def preview_state(item, bodies):
    """Compare only literal prefixes. A matching snippet says nothing about its tail."""
    text = item.get("abstract_snippet")
    if not text:
        return "missing"
    if not bodies:
        return "no_reference"
    if item.get("abstract_truncated") is True:
        prefix = text.removesuffix("…").removesuffix("...").rstrip()
        if prefix and all(
            body.startswith(prefix) and len(body) > len(prefix) for body in bodies
        ):
            return "prefix"
        folded = " ".join(prefix.split())
        normalized = {" ".join(body.split()) for body in bodies}
        if folded and all(
            body.startswith(folded) and len(body) > len(folded) for body in normalized
        ):
            return "whitespace_prefix"
    elif all(text == body for body in bodies):
        return "exact"
    return "different"


def classify(items, pending):
    changed = [k for k in FIELDS if len({fingerprint(i.get(k)) for i in items}) > 1]
    bodies = {i["abstract"] for i in items if i.get("abstract")}
    previews = Counter(preview_state(i, bodies) for i in items if not i.get("abstract"))
    dois = {i["doi"].strip().casefold() for i in items if i.get("doi")}
    flags = {tag for i in items for tag in PUB["flags"](i)}
    if pending or flags:
        action = "check_publication_status"
    elif len(dois) > 1 or "title" in changed:
        action = "check_identity"
    elif len(bodies) > 1 or previews["different"]:
        action = "compare_text"
    elif not bodies or previews["missing"]:
        action = "retrieve_text"
    elif (
        "publication_types" in changed
        or "mesh_terms" in changed
        and len({fingerprint(i["mesh_terms"]) for i in items if i.get("mesh_terms")})
        > 1
    ):
        action = "check_indexing"
    elif previews["whitespace_prefix"]:
        action = "check_spacing"
    else:
        action = "check_capture_format"
    return {
        "changed": changed,
        "distinct_dois": len(dois),
        "full_abstract_variants": len(bodies),
        "previews": dict(sorted(previews.items())),
        "action": action,
        "hold": True,
    }


def _replay(cache, sweep, status):
    queue, alerts = read(sweep), read(status)
    if saved_scope_invalid(queue, alerts) or alerts["sweep_sha256"] != sha(sweep):
        raise ValueError("Mixed conflict review snapshots")
    wanted = queue["conflicts"]
    if len(wanted) != queue["counts"]["version_conflicts"] or any(
        len(v) < 2 for v in wanted.values()
    ):
        raise ValueError("Incomplete conflict ledger")
    articles = defaultdict(list)
    observed = defaultdict(lambda: defaultdict(list))
    seen = {}
    for name, digest in sorted(queue["receipts"].items()):
        path = sweep.parent / name
        if name != path.name or digest != sha(path):
            raise ValueError("Changed receipt")
        for r in read(path).values():
            code = r["id"]
            if code in seen:
                if r != {**seen[code], "name": r["name"]}:
                    raise ValueError("Conflicting receipt ID")
                continue
            seen[code] = r
            if wanted.keys().isdisjoint(r["pmids"]):
                continue
            for item in T["verified_articles"](r, cache):
                pid = item["pmid"]
                if pid not in wanted:
                    continue
                version = fingerprint([item.get(k) for k in FIELDS])
                observed[pid][version].append(code)
                articles[pid].append(item)
    if observed != wanted:
        raise ValueError("Version or source coverage changed")
    rows = {
        pid: classify(articles[pid], pid in alerts["pending"]) for pid in sorted(wanted)
    }
    return wanted, {
        "scope": "conflict_review_only",
        "credit": False,
        "clinical_transfer": False,
        "through": queue["through"],
        "sweep_sha256": sha(sweep),
        "status_sha256": sha(status),
        "counts": dict(sorted(Counter(r["action"] for r in rows.values()).items())),
        "records": rows,
    }


def report(cache, sweep, status):
    return _replay(cache, sweep, status)[1]


def saved_scope_invalid(queue, alerts):
    return (
        queue["scope"] != "reading_leads_only"
        or alerts["scope"] != "publication_status_review_only"
        or any(r.get("credit") or r.get("clinical_transfer") for r in (queue, alerts))
        or alerts["through"] != queue["through"]
        or not set(queue["receipts"].values()) <= set(alerts["receipt_files"])
    )


def changes(before, prior_versions, after, current_versions):
    """Triage reading effort, never clear a publication quarantine."""
    counts = Counter()
    changes = {}
    for pid in sorted(prior_versions.keys() | current_versions.keys()):
        a, b = prior_versions.get(pid, {}), current_versions.get(pid, {})
        old = before["records"].get(pid)
        new = after["records"].get(pid)
        if not a:
            action = "new_hold"
        elif not b:
            action = "missing_hold"
        elif a.keys() != b.keys():
            action = "changed_versions"
        elif old != new:
            action = "changed_review"
        elif any(sorted(a[v]) != sorted(b[v]) for v in a):
            action = "changed_receipts"
        else:
            action = "unchanged"
        counts[action] += 1
        if action != "unchanged":
            changes[pid] = {
                "action": action,
                "hold": True,
                "prior": old,
                "current": new,
                "prior_versions": a,
                "current_versions": b,
            }
    return {
        "scope": "conflict_changes_only",
        "credit": False,
        "clinical_transfer": False,
        "from": before["through"],
        "through": after["through"],
        "inputs": [
            {
                "sweep_sha256": entry["sweep_sha256"],
                "status_sha256": entry["status_sha256"],
            }
            for entry in (before, after)
        ],
        "counts": dict(sorted(counts.items())),
        "changes": changes,
    }


def compare(cache, sweep, status, prior_sweep, prior_status):
    prior, before = _replay(cache, prior_sweep, prior_status)
    current, after = _replay(cache, sweep, status)
    return changes(before, prior, after, current)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "sweep", "status"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--changes-from",
        nargs=2,
        type=Path,
        metavar=("SWEEP", "STATUS"),
        help="Replay two conflict ledgers and emit only changed holds",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            compare(args.cache, args.sweep, args.status, *args.changes_from)
            if args.changes_from
            else report(args.cache, args.sweep, args.status),
            ensure_ascii=False,
            indent=2,
        )
    )
