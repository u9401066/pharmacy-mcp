"""Select archived PubMed pages and PMIDs for indexing, never exposure credit."""

import argparse
import json
import runpy
from collections import Counter
from pathlib import Path

BATCH = runpy.run_path(str(Path(__file__).with_name("atc3_reading_batch.py")))
read = BATCH["M"]["read"]
sha = BATCH["M"]["sha"]

# These literals locate comparisons even without a second drug name in the title.
# A concentration or a PK term alone also finds many single-drug experiments.
COMPARISONS = {
    "alone and in combination",
    "alone and combined",
    "concomitant administration",
    "coadministered",
    "coadministration",
    "co-administered",
    "co-administration",
    "drug interaction",
    "drug interactions",
    "pharmacokinetic interaction",
    "interaction between",
    "interaction effect",
    "isobolographic",
    "isobologram",
    "factorial",
}


def partition(rows, linked, indexed):
    groups = {}
    for pid, row in sorted(rows.items()):
        hints = set().union(*row["leads"].values())
        if row["action"] not in {"seek_pmc", "seek_original"}:
            reason = row["action"]
        elif pid in linked:
            reason = "in_graph"
        elif pid in indexed:
            reason = "already_indexed"
        elif hints & COMPARISONS or len(hints) >= 3:
            reason = "preflight"
        else:
            reason = "deferred"
        groups[pid] = reason
    return groups


def focus(sweep, queue, prior):
    from pharmacy_mcp.infrastructure.providers.ddi import load_graph

    guide, work = read(sweep), read(queue)
    if (
        work["scope"] != "reading_leads_only"
        or work["clinical_transfer"]
        or work["sweep_sha256"] != sha(sweep)
        or work["through"] != guide["through"]
        or work["distinct_pmids"] != len(work["records"])
    ):
        raise ValueError("Unbound methods queue")
    graph = load_graph(guide["through"])
    if graph.snapshot != guide["snapshot"]:
        raise ValueError("Changed graph")
    earlier = set()
    for path in prior:
        report = read(path)
        if (
            report["scope"] != "indexed_leads_only"
            or report["credit"]
            or report["clinical_transfer"]
            or report["selected"] != len(report["records"])
        ):
            raise ValueError("Not an earlier index")
        earlier.update(report["records"])
    groups = partition(work["records"], graph.reports["research"], earlier)
    rows = {p: work["records"][p] for p, r in groups.items() if r == "preflight"}
    archive = BATCH["archive_pages"](rows)
    return {
        "scope": "index_focus_only",
        "clinical_transfer": False,
        "credit": False,
        "through": guide["through"],
        "sweep_sha256": sha(sweep),
        "queue_sha256": sha(queue),
        "prior_sha256": sorted(sha(p) for p in prior),
        "counts": dict(sorted(Counter(groups.values()).items())),
        "disposition": groups,
    }, archive


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sweep", "queue", "selection", "archive"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--prior", type=Path, nargs="+", default=[])
    args = parser.parse_args()
    result, pages = focus(args.sweep, args.queue, args.prior)
    for output, data in ((args.selection, result), (args.archive, pages)):
        with output.open("x") as stream:
            json.dump(data, stream, indent=2)
            stream.write("\n")
