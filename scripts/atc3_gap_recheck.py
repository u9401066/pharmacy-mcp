"""Reconcile new search pages with each exact NHI gap and keep previous evidence visible."""

import argparse
import json
import runpy
from pathlib import Path

HERE = Path(__file__).parent
G = runpy.run_path(str(HERE / "atc3_preflight.py"))
P = runpy.run_path(str(HERE / "atc3_product_evidence.py"))
M = runpy.run_path(str(HERE / "atc3_methods.py"))
read, sha = G["read"], G["sha"]


def split_ids(pages, parent, windows):
    source = pages[parent]
    ids = set()
    for key, dates in windows.items():
        page = pages[key]
        hits = set(page["pmids"])
        if (
            page["q"] != source["q"] + " AND " + dates + "[dp]"
            or len(hits) != page["total"]
            or len(hits) != len(page["pmids"])
            or hits & ids
        ):
            raise ValueError("Window incomplete, overlapping or changed")
        ids.update(hits)
    if len(ids) != source["total"] or not ids.issuperset(source["pmids"]):
        raise ValueError("Missing studies after date split")
    return ids


def adjudicate_new(gate, tasks, groups):
    """Require one explicit disposition per new PMID and per affected code."""
    expected = {
        (code, pid) for code, task in tasks.items() for pid in task["new_pmids"]
    }
    seen = set()
    for label, group in groups.items():
        task = tasks.get(group["code"])
        if (
            not task
            or not label.strip()
            or not group["pmids"]
            or not group["basis"].strip()
            or not group["next_step"].strip()
        ):
            raise ValueError("Missing decision or code")
        for pid in group["pmids"]:
            key = group["code"], pid
            if key not in expected or key in seen:
                raise ValueError("Unknown or repeated decision")
            seen.add(key)
            row = gate["records"][pid]
            status = (
                "hold"
                if row["holds"]
                else "retrieve_text"
                if not row["abstract_sha256"]
                else "abstract_review"
            )
            if status != group["status"] or (status == "abstract_review") != (
                pid in task["read_sha256"]
            ):
                raise ValueError("Decision not supported by capture")
            task.setdefault("decisions", {})[pid] = label
    if expected != seen:
        raise ValueError("Missing new PMID")
    return {"decisions": groups, "new_code_pmids": len(expected)}


def attach_archive(cache, fresh, archive_path):
    """Reuse whole archived pages, without treating any of their articles as new."""
    old = G["replay"](cache, archive_path)
    count = old["counts"].get("reused_searches")
    if (
        not count
        or old["counts"]["new_searches"]
        or count != len(old["current_sha256"])
        or old["through"] != fresh["through"]
        or fresh["counts"].get("reused_searches")
        or old["current_sha256"].keys() & fresh["current_sha256"].keys()
        or old["records"].keys() & fresh["records"].keys()
    ):
        raise ValueError("Expected disjoint archive and current searches")
    # Both gates must replay against the same immutable sweep and notices.
    batch = old["through"].split("-", 1)[1]
    sweep, status = f"sweep-114-{batch}.json", f"{batch}-status.json"
    for name in (sweep, status):
        if old["inputs"][name] != fresh["inputs"][name]:
            raise ValueError("Different archive baseline")
    pages = {}
    for name, digest in read(archive_path.parent / sweep)["receipts"].items():
        path = archive_path.parent / name
        if path.name != name or sha(path) != digest:
            raise ValueError("Changed archive")
        for page in read(path).values():
            key = page["id"]
            if key not in old["current_sha256"]:
                continue
            if (
                old["current_sha256"][key] != page["sha256"]
                or pages.setdefault(key, page) != page
            ):
                raise ValueError("Changed archived search")
    if pages.keys() != old["current_sha256"].keys():
        raise ValueError("Missing archive pages")
    return pages, old["records"]


def report(cache, gaps, receipts, preflight, notes):
    source = read(gaps)
    batch = source["through"].split("-", 1)[1]
    if source != P["ranked_gaps"](batch, 1):
        raise ValueError("Changed one-partner queue")
    gate = G["replay"](cache, preflight)
    if gate["through"] != source["through"] or gate["inputs"].get(receipts.name) != sha(
        receipts
    ):
        raise ValueError("Unbound pages")
    pages = read(receipts)
    review = read(notes)
    jobs = review["records"]
    inputs = [gaps, receipts, preflight, notes]
    reused = {}
    if "archive_preflight" in review:
        name = review["archive_preflight"]
        if not name or Path(name).name != name or name in {p.name for p in inputs}:
            raise ValueError("Invalid archive preflight")
        archive = notes.parent / name
        prior_pages, reused = attach_archive(cache, gate, archive)
        inputs.append(archive)
        if pages.keys() & prior_pages.keys() or "decisions" not in review:
            raise ValueError("Overlapping pages or missing decisions")
        pages = {**pages, **prior_pages}
        gate = {**gate, "records": {**gate["records"], **reused}}
    if (
        jobs.keys() != source["records"].keys()
        or {k for job in jobs.values() for k in job["pages"]} != pages.keys()
    ):
        raise ValueError("Incomplete recheck")
    partial = {k for k, r in pages.items() if len(r["pmids"]) != r["total"]}
    if partial != review["windows"].keys():
        raise ValueError("Unresolved partial pages")
    extra = {}
    for k, windows in review["windows"].items():
        ids = split_ids(pages, k, windows)
        extra[k] = sorted(ids - set(pages[k]["pmids"]))
    tasks = {}
    all_ids = set()
    for code, row in jobs.items():
        keys = set(row["pages"])
        if not keys or any(
            not keys.issuperset(review["windows"][key]) for key in keys & partial
        ):
            raise ValueError("Split windows must stay together")
        ids = {p for k in keys for p in pages[k]["pmids"]}
        if (
            "decisions" in row
            or not row["basis"].strip()
            or not row["next_step"].strip()
            or not set(row["read"]) <= ids
        ):
            raise ValueError("Missing interpretation or unrelated study")
        all_ids.update(ids)
        access = row.get("access", {})
        names = [cap["file"] for history in access.values() for cap in history]
        if (
            not set(access) <= set(row["read"])
            or len(names) != len(set(names))
            or M["cached_responses"](cache / "review", names) != access
        ):
            raise ValueError("Unbound study access")
        held = sorted(pid for pid in ids if gate["records"][pid]["holds"])
        if (
            len(row["read"]) != len(set(row["read"]))
            or any(not gate["records"][pid]["abstract_sha256"] for pid in row["read"])
            or set(held) & set(row["read"])
        ):
            raise ValueError("Quarantined, repeated or missing abstract")
        tasks[code] = {
            **row,
            "seat": source["records"][code]["seat"],
            "distinct": len(ids),
            "held": held,
            "new_pmids": sorted(
                pid
                for pid in ids
                if pid not in reused and not gate["records"][pid]["previous"]
            ),
            "read_sha256": {
                pid: gate["records"][pid]["abstract_sha256"] for pid in row["read"]
            },
        }
    if all_ids != gate["records"].keys():
        raise ValueError("Different study cohort")
    extra_review = (
        adjudicate_new(gate, tasks, review["decisions"])
        if "decisions" in review
        else {}
    )
    return {
        **extra_review,
        "scope": "search_review_only",
        "credit": False,
        "clinical_transfer": False,
        "inputs": {p.name: sha(p) for p in inputs},
        "through": source["through"],
        "distinct": len(all_ids),
        "page_hits": sum(len(p["pmids"]) for p in pages.values()),
        "new": sum(
            pid not in reused and not item["previous"]
            for pid, item in gate["records"].items()
        ),
        **(
            {"archived_pmids": len(reused), "archived_pages": len(prior_pages)}
            if "archive_preflight" in review
            else {}
        ),
        "additional_after_split": extra,
        "records": tasks,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("cache", "gaps", "receipts", "preflight", "notes"):
        parser.add_argument(arg, type=Path)
    print(json.dumps(report(**vars(parser.parse_args())), ensure_ascii=False, indent=2))
