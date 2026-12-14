"""Replay historical TFDA links for every unresolved v66 permit, offline by default."""

import argparse
import json
import subprocess
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote

from curation import validate
from tw_formulation_html import sections
from tw_gap_history import AUDITS, read_report
from tw_insert_history import pair, paper_pair

from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs

R11 = "45c79da365917a5d87ca69250da38efb1efacb420e3f1ca4f0dfc83ba6d22de2"
REPORT = "4bd52937807f7fc0257928936ea3bcd0a2576088219fe5ecad681dce6c2ab196"
MAX = 20_000_000
NEXT = {
    "no_upload": "當期頁未列紙本上傳，另查歷史仿單。",
    "no_record": "查 TFDA 39 同證新列或核准仿單。",
    "no_insert": "保留包裝，查同證核准仿單。",
    "pdf_only": "查同證 PDF 及變更紀錄，不能從靜態檔推定歷史清單。",
    "unverified": "重取兩份當期仿單，逐項比對完整證號與歷史連結。",
    "pending": "重查缺件或異動，逐頁確認證號及含量。",
    "listed": "逐頁對照證號、劑型、單位與版本，另查核准及生效日。",
}


def captures(folder, name, url, fetch):
    blobs = []
    for tag in ("first", "again"):
        path = folder / f"{tag}-{name}"
        if fetch and not path.exists():
            res = subprocess.run(
                [
                    "curl",
                    "-fsS",
                    "--proto",
                    "=https",
                    "--max-time",
                    "50",
                    "--max-filesize",
                    str(MAX),
                    quote(url, safe=":/?="),
                ],
                capture_output=True,
            )
            if not res.returncode and res.stdout:
                with path.open("xb") as f:
                    f.write(res.stdout)
        if (
            not path.is_file()
            or path.is_symlink()
            or not 0 < path.stat().st_size <= MAX
        ):
            continue
        data = path.read_bytes()
        blobs.append(
            (
                {
                    "capture": tag,
                    "at": datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(),
                    "sha256": sha256(data).hexdigest(),
                },
                data,
            )
        )
    blobs.sort(key=lambda x: x[0]["at"])
    obs = [item for item, _ in blobs]
    if len(obs) != 2 or obs[0]["at"] == obs[1]["at"]:
        return obs, []
    return obs, [raw for _, raw in blobs]


def inspect_link(permit, ref, folder, index, seen, fetch=False):
    pdf = ref["filename"] is not None
    key = "p-" + ref["url"].rsplit("/", 1)[-1] if "uploaded" in ref else f"h{index}"
    stem = f"{permit[-7:-1]}-{key}." + ("pdf" if pdf else "html")
    obs, bodies = captures(folder, stem, ref["url"], fetch)
    entry = {
        **ref,
        "observations": obs,
        "vendor_marked": "廠商自行上傳" in (ref["filename"] or ""),
    }
    if not bodies:
        return dict(entry, status="missing_or_undated")
    a, b = bodies
    if pdf:
        if not all(x.startswith(b"%PDF-") and b"%%EOF" in x[-1024:] for x in bodies):
            return dict(entry, status="invalid_pdf")
        if a != b:
            return dict(entry, status="changed_pdf")
        digest = obs[0]["sha256"]
        if digest in seen:
            return dict(entry, status="duplicate_pdf", first_index=seen[digest])
        seen[digest] = index
        return dict(entry, status="stable_pdf")
    try:
        active = [sections(permit, body)[0] for body in bodies]
    except (ValueError, IndexError):
        return dict(entry, status="unverified_section")
    if not active[0] or active[0] != active[1]:
        return dict(entry, status="changed_section")
    return dict(
        entry,
        status="stable_section",
        section_sha256=sha256(active[0].encode()).hexdigest(),
    )


def sources(db, permits, snapshot):
    info, records = profile_inputs(db, sorted(permits))
    if (
        info["snapshot"] != snapshot
        or len(records) != len(permits)
        or {r["permit"] for r in records} != permits
        or any(r["edges_truncated"] for r in records)
    ):
        raise ValueError("Unexpected graph or permit cohort")
    return {
        r["permit"]: {
            i: [e["attributes"] for e in r["edges"] if e["source"] == i]
            for i in (39, 43)
        }
        for r in records
    }


def compare(old, new):
    def rows(items):
        return Counter(json.dumps(x, sort_keys=True) for x in items)

    if (
        old[39] != new[39]
        or len(new[39]) > 1
        or not old[43]
        or rows(old[43]) != rows(new[43])
    ):
        raise ValueError("Changed permit sources")
    return old[43] != new[43]


def inventory(frozen, current, folder, fetch=False, uploads=False):
    group = "uploads" if uploads else "history"
    raw = read_report(AUDITS, "tw-profile-gaps-r4-v66.json")
    if sha256(raw).hexdigest() != REPORT:
        raise ValueError("Wrong baseline")
    report = json.loads(raw)
    permits = validate(report)
    old = sources(frozen, permits, report["snapshot"])
    new = sources(current, permits, R11)
    rows = {}
    stems = set()
    for p in sorted(permits):
        links = new[p][39]
        urls = links[0]["insert_urls"] if links else []
        item = {
            "rows_reordered": compare(old[p], new[p]),
            "insert_urls": urls,
            group: [],
        }
        rows[p] = item
        status = "pdf_only" if urls else "no_insert" if links else "no_record"
        if any("/exportpdf/" in u for u in urls):
            if urls != ["https://mcp.fda.gov.tw/exportpdf/" + p] or p[-7:-1] in stems:
                raise ValueError("Unexpected or ambiguous capture path")
            stems.add(p[-7:-1])
            obs, bodies = captures(folder, p[-7:-1] + "-0.html", urls[0], fetch)
            item["observations"] = obs
            status = "unverified"
            if bodies:
                try:
                    refs = (
                        paper_pair(p, *bodies) if uploads else pair(p, *bodies)["links"]
                    )
                except ValueError as exc:
                    item["error"] = str(exc)
                else:
                    seen = {}
                    files = [
                        inspect_link(p, r, folder, i, seen, fetch)
                        for i, r in enumerate(refs)
                    ]
                    item[group] = files
                    status = (
                        "listed"
                        if files
                        and all(
                            f["status"]
                            in {"stable_section", "duplicate_pdf", "stable_pdf"}
                            for f in files
                        )
                        else "pending"
                    )
                    if uploads and not files:
                        status = "no_upload"
        item.update(status=status, next_step=NEXT[status])
    files = [f for item in rows.values() for f in item[group]]
    return {
        "jurisdiction": "TW",
        "review": "unreviewed",
        "effective_on": None,
        "scope": "paper_uploads_only" if uploads else "history_links_only",
        "r4_v66_sha256": REPORT,
        "snapshot": R11,
        "cohort": report["permits"],
        "unresolved": len(rows),
        "by_permit": Counter(item["status"] for item in rows.values()),
        "by_link": Counter(f["status"] for f in files),
        "vendor_marked": sum(f["vendor_marked"] for f in files),
        "permits": rows,
    }


def compare_uploads(result, history_bytes):
    """Cross-reference identical PDF bytes within one permit only."""
    digest = sha256(history_bytes).hexdigest()
    if (
        digest != "ed33aabcce487583900a0206eb657bb9e8b092f4ba9037c27d51e81e4ce5bf96"
        or result["scope"] != "paper_uploads_only"
    ):
        raise ValueError("Expected frozen v66 history and paper uploads")
    historical = json.loads(history_bytes)["permits"]
    if historical.keys() != result["permits"].keys():
        raise ValueError("Mismatched paper cohort")
    result["history_sha256"] = digest
    for permit, entry in result["permits"].items():
        for pdf in entry["uploads"]:
            if pdf["status"] in {"stable_pdf", "duplicate_pdf"}:
                pdf["same_bytes_as_history"] = [
                    i
                    for i, item in enumerate(historical[permit]["history"])
                    if item["status"] in {"stable_pdf", "duplicate_pdf"}
                    and item["observations"][0]["sha256"]
                    == pdf["observations"][0]["sha256"]
                ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("frozen", "current", "captures", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="Download absent captures via validated TFDA links only",
    )
    parser.add_argument(
        "--uploads",
        action="store_true",
        help="Read the separate TFDA paper insert popup",
    )
    parser.add_argument(
        "--compare-history",
        type=Path,
        help="Match uploads against the frozen v66 history report",
    )
    args = parser.parse_args()
    if args.compare_history and not args.uploads:
        parser.error("--compare-history requires --uploads")
    if args.fetch:
        args.captures.mkdir(exist_ok=True, parents=True)
    result = inventory(
        args.frozen, args.current, args.captures, args.fetch, args.uploads
    )
    if args.compare_history:
        compare_uploads(result, args.compare_history.read_bytes())
    with args.output.open("x") as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print({k: v for k, v in result.items() if k != "permits"})
