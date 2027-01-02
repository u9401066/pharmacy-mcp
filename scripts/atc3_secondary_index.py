"""Revisit indexed substances in studies already credited to incomplete seats."""

import argparse
import json
import runpy
from collections import Counter, defaultdict
from pathlib import Path

P = runpy.run_path(str(Path(__file__).with_name("atc3_preflight.py")))
T = P["T"]
read, sha = T["read"], T["sha"]


def anchors(evidence, names):
    refs = defaultdict(dict)
    for name, seats in sorted(names.items()):
        partners = evidence[name]["after"]
        if not 0 < len(partners) < 3:
            continue
        for partner, ids in sorted(partners.items()):
            if not ids:
                raise ValueError("Missing primary publication")
            for pid in ids:
                study = refs[pid].setdefault(
                    name, {"seats": sorted(seats), "partners": []}
                )
                study["partners"].append(partner)
    return dict(sorted(refs.items()))


def pages(refs, receipts):
    """Prefer fewer unrelated records while covering each anchor at least once."""
    hits = {}
    for r in receipts:
        if refs.keys().isdisjoint(r["pmids"]):
            continue
        key = r["id"]
        if hits.setdefault(key, r) != r:
            raise ValueError("Conflicting search")
    coverage = {k: refs.keys() & set(r["pmids"]) for k, r in hits.items()}
    missing = set(refs)
    selected = []
    while missing:
        sizes = {k: len(ids & missing) for k, ids in coverage.items() if ids & missing}
        if not sizes:
            raise ValueError("Missing study receipt")
        key = min(
            sizes, key=lambda k: ((1 + len(hits[k]["pmids"])) / sizes[k], -sizes[k], k)
        )
        selected.append(key)
        missing -= coverage[key]
    if not selected:
        raise ValueError("No studies")
    return {"reuse_searches": selected}


def focus(refs, gate):
    partition = {}
    for pid in refs:
        row = gate["records"][pid]
        partition[pid] = (
            "held"
            if row["holds"] or row["title_matches"] or row["action"] == "quarantine"
            else "preflight"
        )
    return {
        "disposition": partition,
        "counts": dict(sorted(Counter(partition.values()).items())),
        "anchors": refs,
    }


def write(path, data):
    with path.open("x") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def prepare(cache, ledger, sweep, status, selection, gate, plan):
    patch, evidence, names = T["verified_cohort"](ledger)
    history = read(sweep)
    if (
        history["through"] != patch["through"]
        or history["patch_sha256"] != sha(ledger)
        or history["snapshot"] != patch["snapshot"]
    ):
        raise ValueError("Different ledger")
    refs = anchors(evidence, names)
    receipts = []
    for name, digest in history["receipts"].items():
        path = sweep.parent / name
        if path.name != name or sha(path) != digest:
            raise ValueError("Changed history")
        receipts.extend(read(path).values())
    write(selection, pages(refs, receipts))
    report, _ = P["collect_with_articles"](cache, sweep, status, selection)
    write(gate, report)
    write(
        plan,
        dict(
            scope="index_focus_only",
            credit=False,
            clinical_transfer=False,
            through=patch["through"],
            sweep_sha256=sha(sweep),
            preflight_sha256=sha(gate),
            ledger_sha256=sha(ledger),
            **focus(refs, report),
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "ledger", "sweep", "status", "selection", "gate", "plan"):
        parser.add_argument(name, type=Path)
    prepare(**vars(parser.parse_args()))
