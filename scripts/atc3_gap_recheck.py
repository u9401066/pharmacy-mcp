"""Reconcile new search pages with each exact NHI gap and keep previous evidence visible."""

import argparse
import json
import re
import runpy
from collections import Counter, defaultdict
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


def adjudicate_new(gate, tasks, groups, *, allow_pending=False):
    """Require one explicit disposition per new PMID and per affected code."""
    expected = {
        (code, pid) for code, task in tasks.items() for pid in task["new_pmids"]
    }
    pending = defaultdict(list)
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
            if (
                allow_pending
                and status == "abstract_review"
                and group["status"] == "abstract_pending"
            ):
                status = "abstract_pending"
                pending[pid].append(group["code"])
            if status != group["status"] or (status == "abstract_review") != (
                pid in task["read_sha256"]
            ):
                raise ValueError("Decision not supported by capture")
            task.setdefault("decisions", {})[pid] = label
    if expected != seen:
        raise ValueError("Missing new PMID")
    result = {"decisions": groups, "new_code_pmids": len(expected)}
    if allow_pending:
        result["pending_by_pmid"] = {
            pid: {
                "codes": sorted(codes),
                "abstract_sha256": gate["records"][pid]["abstract_sha256"],
                "action": gate["records"][pid]["action"],
                "check_species": pid in gate.get("species_hints", {}),
                "check_arms": pid in gate.get("arm_hints", {}),
            }
            for pid, codes in sorted(pending.items())
        }
    return result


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
    review = read(notes)
    needed = review.get("needed", 1)
    if (
        type(needed) is not int
        or needed not in (1, 2, 3)
        or source != P["ranked_gaps"](batch, needed)
    ):
        raise ValueError("Changed partner queue")
    if "needed" in review and "decisions" not in review:
        raise ValueError("Missing dispositions")
    gate = G["replay"](cache, preflight)
    if gate["through"] != source["through"] or gate["inputs"].get(receipts.name) != sha(
        receipts
    ):
        raise ValueError("Unbound pages")
    pages = read(receipts)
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
        adjudicate_new(
            gate, tasks, review["decisions"], allow_pending="needed" in review
        )
        if "decisions" in review
        else {}
    )
    return {
        **extra_review,
        **({"needed": needed} if "needed" in review else {}),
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


def missing_sources(cache, review, tag):
    """Bind one get_fulltext receipt per missing PMID across all reviewed codes."""
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", tag):
        raise ValueError("Invalid capture tag")
    codes = defaultdict(set)
    for code, task in review["records"].items():
        for pid, label in task.get("decisions", {}).items():
            decision = review["decisions"][label]
            if decision["status"] != "retrieve_text":
                continue
            if (
                decision["code"] != code
                or pid not in decision["pmids"]
                or pid in task["held"]
                or pid in task["read_sha256"]
                or pid not in task["new_pmids"]
            ):
                raise ValueError("Unexpected missing source")
            codes[pid].add(code)
    if not codes:
        raise ValueError("No missing sources")
    return access_records(cache, review, tag, codes)


def access_records(cache, review, tag, codes, *, include_errors=False):
    folder = cache / "review"
    captures = M["cached_responses"](
        folder, [f"{tag}-full-{pid}.json" for pid in codes]
    )
    records = {}
    for pid in sorted(codes):
        (capture,) = captures[pid]
        response = read(folder / capture["file"])
        errors = {entry.get("code") for entry in response.get("source_errors") or []}
        state = capture["state"]
        retry = bool({"rate_limited", "timeout"} & errors)
        records[pid] = {
            "codes": sorted(codes[pid]),
            "capture": capture,
            "partial": response.get("status") == "partial",
            "retryable": retry,
            **(
                {"source_error_codes": sorted(x for x in errors if isinstance(x, str))}
                if include_errors
                else {}
            ),
            "landing_page_only": bool(response.get("pdf_links"))
            and all(
                link.get("type") == "landing_page" for link in response["pdf_links"]
            ),
            "next_step": "verify_body_and_identity"
            if state == "preview"
            else "seek_authorized_copy"
            if state == "notice"
            else "retry_incomplete_sources"
            if retry
            else "check_library_or_publisher",
        }
    return {
        "scope": "missing_abstract_access_only",
        "through": review["through"],
        "inputs": review["inputs"],
        "credit": False,
        "clinical_transfer": False,
        "capture_tag": tag,
        "code_pmids": sum(map(len, codes.values())),
        "states": dict(
            sorted(Counter(r["capture"]["state"] for r in records.values()).items())
        ),
        "records": records,
    }


def retry_access(cache, original, tags):
    """Keep both receipts and narrow each retry to unresolved transient errors."""
    used = {original["capture_tag"]}
    records = original["records"]
    changes = []
    for tag in tags:
        if tag in used or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", tag):
            raise ValueError("Invalid or repeated retry tag")
        used.add(tag)
        codes = {
            pid: row["codes"]
            for pid, row in records.items()
            if row["next_step"] == "retry_incomplete_sources"
        }
        if not codes:
            raise ValueError("No transient source failures to retry")
        batch = access_records(cache, original, tag, codes, include_errors=True)
        changes.append(batch)
        records = {**records, **batch["records"]}
    return {
        "scope": "source_retry_only",
        "credit": False,
        "clinical_transfer": False,
        "original": original,
        "retries": changes,
        "latest_states": dict(
            sorted(Counter(r["capture"]["state"] for r in records.values()).items())
        ),
        "next_by_pmid": {pid: r["next_step"] for pid, r in records.items()},
    }


def advance(report, batches):
    """Replay independent, PMID-keyed readings against the original pending queue."""
    pending = report.get("pending_by_pmid")
    if not batches or not pending:
        raise ValueError("Expected a pending queue and reading batches")
    remaining = dict(pending)
    inputs = dict(report["inputs"])
    changes = []
    for path in batches:
        batch = read(path)
        if path.name in inputs or batch.get("inputs") != report["inputs"]:
            raise ValueError("Duplicate batch or different source inputs")
        entries = batch.get("readings")
        if not isinstance(entries, list) or not entries:
            raise ValueError("Missing readings")
        before = len(remaining)
        for row in entries:
            if not isinstance(row, dict) or set(row) != {
                "pmid",
                "codes",
                "abstract_sha256",
                "basis",
                "next_step",
            }:
                raise ValueError("Expected reading only")
            pid = row["pmid"]
            original = remaining.get(pid) if isinstance(pid, str) else None
            if (
                not original
                or row["codes"] != original["codes"]
                or row["abstract_sha256"] != original["abstract_sha256"]
                or any(
                    not isinstance(row[key], str) or not row[key].strip()
                    for key in ("basis", "next_step")
                )
            ):
                raise ValueError("Stale, duplicate or incomplete pending reading")
            del remaining[pid]
        inputs[path.name] = sha(path)
        changes.append(
            {
                "file": path.name,
                "before": before,
                "after": len(remaining),
                "reviewed": [row["pmid"] for row in entries],
            }
        )
    return {
        "scope": "abstract_reading_only",
        "through": report["through"],
        "inputs": inputs,
        "credit": False,
        "clinical_transfer": False,
        "changes": changes,
        "remaining_by_pmid": remaining,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("cache", "gaps", "receipts", "preflight", "notes"):
        parser.add_argument(arg, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--advance",
        type=Path,
        action="append",
        help="Replay one incremental reading batch, repeat in order",
    )
    mode.add_argument(
        "--access-tag", help="Replay one get_fulltext response per missing PMID"
    )
    parser.add_argument(
        "--retry-tag",
        action="append",
        help="With --access-tag, replay a separate receipt for each transient failure, in order",
    )
    args = vars(parser.parse_args())
    tag = args.pop("access_tag")
    batches = args.pop("advance")
    retries = args.pop("retry_tag")
    if retries and tag is None:
        parser.error("--retry-tag requires --access-tag")
    result = report(**args)
    if batches:
        result = advance(result, batches)
    if tag is not None:
        result = missing_sources(args["cache"], result, tag)
    if retries:
        result = retry_access(args["cache"], result, retries)
    print(json.dumps(result, ensure_ascii=False, indent=2))
