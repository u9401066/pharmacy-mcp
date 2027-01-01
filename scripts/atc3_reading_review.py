"""Group archived abstract leads for review without accepting any clinical claim."""

import argparse
import json
import re
import runpy
from collections import Counter
from pathlib import Path

P = runpy.run_path(str(Path(__file__).with_name("atc3_preflight.py")))
read, sha = P["read"], P["sha"]
REASONS = {
    "direct_review",
    "observational",
    "different_arm",
    "background",
    "not_exposure",
    "nonclinical",
    "confounded",
    "conflicting_sources",
    "sequential",
    "no_control",
}


def groups(queue):
    if (
        queue["scope"] != "reading_leads_only"
        or queue.get("credit")
        or queue.get("clinical_transfer")
    ):
        raise ValueError("Expected uncredited triage")
    rows = {}
    for name, row in queue["records"].items():
        if row["action"] != "read_abstracts":
            continue
        for partner, hits in row["candidates"].items():
            for pid, kind in hits.items():
                if kind == "retrieve_abstract":
                    continue
                if kind not in {"read_title_pair", "read_abstract_pair"}:
                    raise ValueError("Unexpected lead type")
                group = rows.setdefault(name, {}).setdefault(
                    pid,
                    {"seats": row["seats"], "search": row["search"], "partners": []},
                )
                group["partners"].append(partner)
                group["partners"].sort()
    return rows


def selection(queue):
    return {
        "reuse_searches": sorted(
            {r["search"] for papers in groups(queue).values() for r in papers.values()}
        )
    }


def review(queue, preflight, notes):
    if (
        preflight["scope"] != "preflight_only"
        or preflight["credit"]
        or preflight["clinical_transfer"]
        or preflight["through"] != queue["through"]
        or set(preflight["current_sha256"]) != set(selection(queue)["reuse_searches"])
    ):
        raise ValueError("Expected matching archived pages")
    rows = groups(queue)
    if notes.keys() != rows.keys():
        raise ValueError("Missing or extra ingredient")
    counts = Counter()
    for name, papers in rows.items():
        if notes[name].keys() != papers.keys():
            raise ValueError("Missing or extra paper")
        for pid, row in papers.items():
            src = preflight["records"][pid]
            if (
                src["holds"]
                or not src["abstract_sha256"]
                or row["search"] not in src["current"]
            ):
                raise ValueError("Quarantined or missing abstract")
            note = notes[name][pid]
            if (
                set(note)
                != {"abstract_sha256", "partners", "reason", "basis", "next_step"}
                or note["reason"] not in REASONS
                or note["abstract_sha256"] != src["abstract_sha256"]
                or note["partners"] != row["partners"]
                or not note["basis"].strip()
                or not note["next_step"].strip()
            ):
                raise ValueError("Invalid or stale review")
            row.update(note, receipt_sha256=preflight["current_sha256"][row["search"]])
            counts[row["reason"]] += 1
    return {
        "scope": "reading_review_only",
        "credit": False,
        "clinical_transfer": False,
        "through": queue["through"],
        "counts": dict(sorted(counts.items())),
        "records": rows,
    }


def delta(previous, queue, preflight):
    """Reuse only in the same ingredient, arm set, seat, page and abstract context."""
    if (
        previous["scope"] != "reading_review_only"
        or previous["credit"]
        or previous["clinical_transfer"]
    ):
        raise ValueError("Invalid review")
    if (
        preflight["through"] != queue["through"]
        or preflight["scope"] != "preflight_only"
        or preflight["credit"]
        or preflight["clinical_transfer"]
    ):
        raise ValueError("Mixed triage and preflight")
    changes = []
    counts = Counter()
    current = groups(queue)
    for name, papers in current.items():
        for pid, row in papers.items():
            old = previous["records"].get(name, {}).get(pid)
            source = preflight["records"].get(pid)
            if (
                not source
                or source["holds"]
                or not source["abstract_sha256"]
                or row["search"] not in source["current"]
            ):
                state = "hold"
            elif not old:
                state = "new"
            elif (
                old["receipt_sha256"] != preflight["current_sha256"].get(row["search"])
                or old["abstract_sha256"] != source["abstract_sha256"]
                or any(old[key] != v for key, v in row.items())
            ):
                state = "reopen"
            else:
                state = "unchanged"
            counts[state] += 1
            if state != "unchanged":
                changes.append(dict(name=name, pmid=pid, action=state, **row))
    for name, papers in previous["records"].items():
        for pid in papers.keys() - current.get(name, {}).keys():
            counts["left_queue"] += 1
            changes.append({"name": name, "pmid": pid, "action": "left_queue"})
    return {
        "scope": "reading_delta_only",
        "credit": False,
        "clinical_transfer": False,
        "through": queue["through"],
        "counts": dict(sorted(counts.items())),
        "changes": sorted(changes, key=lambda r: (r["name"], r["pmid"])),
    }


def changed_pages(previous, current):
    """Greedily cover new and reclassified PMIDs without searching PubMed again."""
    changes = P["T"]["reading_changes"](previous, current)
    needed = {r["pmid"] for r in changes["changes"] if r["after"]}
    pages = {}
    for row in current["candidates"]:
        if row["pmid"] in needed:
            for key in row["searches"]:
                pages.setdefault(key, set()).add(row["pmid"])
    selection = []
    while needed:
        if not pages:
            raise ValueError("Missing archived pages")
        key = min(pages, key=lambda k: (-len(pages[k] & needed), k))
        if not pages[key] & needed:
            raise ValueError("Missing archived pages")
        needed -= pages.pop(key)
        selection.append(key)
    return {"reuse_searches": sorted(selection)}


def follow_pages(previous, current, screen, queue, *, extra_pages=()):
    """Include pages for targets still one short, retaining their source versions."""
    if (
        screen["scope"] != "follow_up_only"
        or queue["scope"] != "reading_leads_only"
        or screen["through"] != read(previous)["through"]
        or current["through"] != queue["through"]
        or current["patch_sha256"] != queue["patch_sha256"]
        or any(
            row.get("credit") or row.get("clinical_transfer") for row in (screen, queue)
        )
    ):
        raise ValueError("Mixed follow-up source versions")
    pages = set(changed_pages(previous, current)["reuse_searches"])
    targets = {name for name, item in queue["records"].items() if item["needed"] == 1}
    for row in screen["records"].values():
        if row["target"] in targets:
            pages.update(row["pages"])
    if extra_pages:
        if len(set(extra_pages)) != len(extra_pages):
            raise ValueError("Repeated supplemental search")
        available = set()
        for name, digest in current["receipts"].items():
            path = previous.parent / name
            if name != path.name or sha(path) != digest:
                raise ValueError("Changed receipt")
            available.update(r["id"] for r in read(path).values())
        if not set(extra_pages) <= available:
            raise ValueError("Unknown supplemental search")
        pages.update(extra_pages)
    return {"reuse_searches": sorted(pages)}


def review_scope(changes, queue, preflight):
    """Cover all new pair leads and revisit each ingredient needing one partner."""
    if (
        changes["scope"] != "reading_changes_only"
        or preflight["scope"] != "preflight_only"
        or queue["scope"] != "reading_leads_only"
        or changes["patch_sha256"] != queue["patch_sha256"]
        or any(
            r.get("credit") or r.get("clinical_transfer")
            for r in (queue, preflight, changes)
        )
        or not changes["through"] == queue["through"] == preflight["through"]
    ):
        raise ValueError("Mixed follow-up snapshots")
    leads = {}
    for change in changes["changes"]:
        if change["before"] is None and change["after"]:
            leads.setdefault(change["pmid"], []).append(
                [change["name"], change["partner"], change["after"]]
            )
    if (
        sum(map(len, leads.values())) != changes["counts"]["added"]
        or leads.keys() - preflight["records"].keys()
    ):
        raise ValueError("Missing new pair")
    targets = {n for n, row in queue["records"].items() if row["needed"] == 1}
    return leads, targets


def draft_notes(previous, changes, queue, preflight):
    """Collect current source bindings once. Leave every interpretation blank."""
    carry_candidates(previous, changes, queue, preflight)
    leads, targets = review_scope(changes, queue, preflight)
    prior = {pid: r for pid, r in previous["records"].items() if r["target"] in targets}
    draft = {}
    for pid in sorted(leads.keys() | prior.keys()):
        src = preflight["records"].get(pid)
        if not src or not src["current"]:
            raise ValueError("Missing search")
        old = prior.get(pid)
        draft[pid] = {
            "target": old["target"] if old else None,
            "state": "hold"
            if src["holds"]
            else "missing_abstract"
            if not src["abstract_sha256"]
            else "pending_review",
            "basis": "",
            "next_step": "",
            "abstract_sha256": src["abstract_sha256"],
            "leads": sorted(leads.get(pid, [])),
            "pages": {k: preflight["current_sha256"][k] for k in src["current"]},
            "captures": old["captures"]
            if old and old["abstract_sha256"] == src["abstract_sha256"]
            else [],
        }
    return draft


def follow_up(changes, queue, preflight, notes, captures):
    leads, targets = review_scope(changes, queue, preflight)
    if leads.keys() - notes.keys():
        raise ValueError("Missing new pair")
    if {row["target"] for row in notes.values() if row["target"]} != targets:
        raise ValueError("Missing or extra one-partner target")
    output = {}
    if captures.keys() - notes.keys():
        raise ValueError("Unassigned capture")
    for pid, note in sorted(notes.items()):
        src = preflight["records"].get(pid)
        if not src or not src["current"]:
            raise ValueError("Missing search")
        state = (
            "hold"
            if src["holds"]
            else "missing_abstract"
            if not src["abstract_sha256"]
            else "reviewed"
        )
        if (
            set(note)
            != {
                "target",
                "state",
                "basis",
                "next_step",
                "abstract_sha256",
                "leads",
                "pages",
                "captures",
            }
            or note["state"] != state
            or note["leads"] != sorted(leads.get(pid, []))
            or note["pages"]
            != {k: preflight["current_sha256"][k] for k in src["current"]}
            or note["abstract_sha256"] != src["abstract_sha256"]
            or note["captures"] != captures.get(pid, [])
            or not note["basis"].strip()
            or not note["next_step"].strip()
        ):
            raise ValueError("Stale follow-up or incorrect disposition")
        output[pid] = dict(note, holds=src["holds"])
    return {
        "scope": "follow_up_only",
        "credit": False,
        "clinical_transfer": False,
        "through": queue["through"],
        "counts": {
            "added_pairs": changes["counts"]["added"],
            "papers": len(output),
            "one_short": len(targets),
            "states": dict(
                sorted(Counter(r["state"] for r in output.values()).items())
            ),
        },
        "records": output,
    }


def carry_candidates(previous, changes, queue, preflight):
    """Identify unchanged source notes. Never approve evidence or close an alert."""
    if (
        previous["scope"] != "follow_up_only"
        or changes["scope"] != "reading_changes_only"
        or queue["scope"] != "reading_leads_only"
        or preflight["scope"] != "preflight_only"
        or any(
            row.get("credit") or row.get("clinical_transfer")
            for row in (previous, changes, queue, preflight)
        )
        or previous["through"] != changes["from"]
        or changes["patch_sha256"] != queue["patch_sha256"]
        or not changes["through"] == queue["through"] == preflight["through"]
    ):
        raise ValueError("Mixed carry snapshots")
    targets = {name for name, r in queue["records"].items() if r["needed"] == 1}
    touched = {r["name"] for r in changes["changes"]}
    changed_pmids = {r["pmid"] for r in changes["changes"]}
    candidates = {}
    for pid, row in previous["records"].items():
        name = row["target"]
        if (
            name not in targets
            or name in touched
            or pid in changed_pmids
            or row["leads"]
            or row["holds"]
            or row["state"] != "reviewed"
        ):
            continue
        source = preflight["records"].get(pid)
        if (
            not source
            or source["holds"]
            or not source["current"]
            or not source["abstract_sha256"]
            or source["abstract_sha256"] != row["abstract_sha256"]
            or row["pages"]
            != {k: preflight["current_sha256"][k] for k in source["current"]}
        ):
            continue
        candidates[pid] = name
    return {
        "scope": "carry_candidates_only",
        "credit": False,
        "clinical_transfer": False,
        "through": queue["through"],
        "verify_notes": candidates,
        "revisit_targets": sorted(targets - set(candidates.values())),
        "changed_pmids": sorted(changed_pmids),
    }


def replay_follow_up(cache, changes, queue, preflight, notes):
    methods = runpy.run_path(str(Path(__file__).with_name("atc3_methods.py")))
    rows = read(notes)
    files = [r["file"] for row in rows.values() for r in row["captures"]]
    if len(files) != len(set(files)):
        raise ValueError("Repeated capture")
    captures = methods["cached_responses"](cache / "review", files)
    result = follow_up(
        read(changes), read(queue), P["replay"](cache, preflight), rows, captures
    )
    result["inputs"] = {p.name: sha(p) for p in (changes, queue, preflight, notes)}
    return result


def missing_requests(screen):
    """One PubMed Search MCP request per unscreened full text. No network I/O."""
    if (
        screen["scope"] != "follow_up_only"
        or screen["credit"]
        or screen["clinical_transfer"]
    ):
        raise ValueError("Expected an uncredited follow-up")
    requests = {}
    reuse = {}
    for pid, row in sorted(screen["records"].items()):
        if row["state"] != "missing_abstract":
            continue
        if (
            row["holds"]
            or row["abstract_sha256"] is not None
            or not re.fullmatch(r"[1-9][0-9]{0,11}", pid)
        ):
            raise ValueError("Invalid missing abstract")
        if row["captures"]:
            reuse[pid] = [item["sha256"] for item in row["captures"]]
            continue
        requests[pid] = {
            "tool": "get_fulltext",
            "arguments": {
                "source": {"kind": "pmid", "value": pid},
                "output_format": "json",
                "include_pdf_links": True,
                "allow_browser_session": False,
            },
        }
    return {
        "scope": "access_plan_only",
        "credit": False,
        "clinical_transfer": False,
        "through": screen["through"],
        "inputs": screen["inputs"],
        "requests": requests,
        "prior_attempts": reuse,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("queue", type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--preflight", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--changes", type=Path)
    parser.add_argument("--notes", type=Path)
    parser.add_argument(
        "--carry-from",
        type=Path,
        help="Flag unchanged one-partner notes for verification against a prior screen",
    )
    parser.add_argument(
        "--changes-from",
        type=Path,
        help="Select archived search pages from two sweep files",
    )
    parser.add_argument(
        "--draft-notes",
        action="store_true",
        help="Pre-fill one review form per changed PMID or prior one-short target",
    )
    output = parser.add_mutually_exclusive_group()
    output.add_argument(
        "--delta-only",
        action="store_true",
        help="Emit a reading delta from two frozen sweeps without replaying all captures",
    )
    output.add_argument(
        "--follow-pages",
        nargs=2,
        type=Path,
        metavar=("SCREEN", "TRIAGE"),
        help="Also select prior pages for names still one partner short",
    )
    parser.add_argument(
        "--extra-page",
        action="append",
        default=[],
        metavar="SEARCH",
        help="Also replay a frozen page for a newly one-short target",
    )
    parser.add_argument(
        "--missing-requests",
        action="store_true",
        help="Plan get_fulltext calls after verified follow-up, excluding holds and prior attempts",
    )
    args = parser.parse_args()
    if args.missing_requests and (
        not args.notes or args.changes_from or args.carry_from or args.previous
    ):
        parser.error("--missing-requests requires a follow-up with --notes")
    if args.extra_page and not args.follow_pages:
        parser.error("--extra-page requires --follow-pages")
    if (args.delta_only or args.follow_pages) and not args.changes_from:
        parser.error("Sweep output options require --changes-from")
    if args.draft_notes and not args.carry_from:
        parser.error("--draft-notes requires --carry-from")
    q = read(args.queue)
    if args.carry_from and args.changes_from:
        parser.error("Carry verification and source selection are separate")
    if args.carry_from:
        if (
            args.changes_from
            or args.notes
            or args.previous
            or not all((args.changes, args.cache, args.preflight))
        ):
            parser.error("--carry-from requires --changes --cache --preflight")
        previous, changes = read(args.carry_from), read(args.changes)
        gate = P["replay"](args.cache, args.preflight)
        if args.draft_notes:
            result = draft_notes(previous, changes, q, gate)
        else:
            result = carry_candidates(previous, changes, q, gate)
            result["inputs"] = {
                p.name: sha(p)
                for p in (args.carry_from, args.changes, args.queue, args.preflight)
            }
    elif args.changes_from:
        if any((args.previous, args.changes, args.notes, args.preflight, args.cache)):
            parser.error("--changes-from expects just the current and previous sweeps")
        if args.delta_only:
            result = P["T"]["reading_changes"](args.changes_from, q)
        elif args.follow_pages:
            screen, triage = map(read, args.follow_pages)
            result = follow_pages(
                args.changes_from, q, screen, triage, extra_pages=args.extra_page
            )
        else:
            result = changed_pages(args.changes_from, q)
    elif args.changes or args.notes:
        if args.previous or not all(
            (args.cache, args.preflight, args.changes, args.notes)
        ):
            parser.error("follow-up requires --cache --preflight --changes --notes")
        result = replay_follow_up(
            args.cache, args.changes, args.queue, args.preflight, args.notes
        )
        if args.missing_requests:
            result = missing_requests(result)
    elif args.previous:
        if not args.cache or not args.preflight:
            parser.error("comparison requires --cache and --preflight")
        result = delta(read(args.previous), q, P["replay"](args.cache, args.preflight))
        result["inputs"] = {
            p.name: sha(p) for p in (args.queue, args.preflight, args.previous)
        }
    else:
        result = selection(q)
    print(json.dumps(result, ensure_ascii=False, indent=2))
