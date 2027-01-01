"""Replay follow-up TFDA responses without changing frozen timeouts or assigning credit."""

import argparse
import hashlib
import json
import runpy
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

P = runpy.run_path(str(Path(__file__).with_name("atc3_product_evidence.py")))
read, sha = P["read"], P["SHA"]
ROOT = P["ROOT"]


def targets(batch):
    _, _, path = P["locations"](batch)
    index, notes = P["extend_review"](read(path), batch=batch)
    for key, row in sorted(index["records"].items()):
        if "retrieval_pending" not in row:
            continue
        review = notes["seats"][key]
        last = review.get("attempt_history", [row["retrieval_pending"]])[-1]
        urls = last.get("sources", [last.get("source")])
        if not urls or not all(urls) or len(set(urls)) != len(urls):
            raise ValueError("Missing or repeated link")
        partners = sorted(
            {
                p
                for r in review["route_screen"]["studies"].values()
                for p in r["partners"]
            }
        )
        yield key, last, urls, partners


def require_later(previous, observed):
    if datetime.fromisoformat(observed) <= datetime.fromisoformat(previous):
        raise ValueError("Receipt must follow the preceding attempt")


def check_complete(path):
    raw = path.read_bytes()
    if not raw.startswith(b"%PDF"):
        return None
    _, end, tail = raw.rpartition(b"%%EOF")
    if not end:
        raise ValueError("Incomplete PDF")
    if tail.strip():
        return len(tail)
    return None


def attachments(path, receipt, permit, partners):
    grouped = {}
    for n, link in enumerate(receipt["attachments"], 1):
        pdf = path.with_name(f"{path.stem.rsplit('-', 1)[0]}-attachment-{n}.raw")
        if check_complete(pdf):
            raise ValueError("Unexpected attachment suffix")
        info = P["extract"](
            pdf, permit, link, partners, include_pk=True, record_stops=True
        )
        if not info["scope"].startswith("pdf"):
            raise ValueError("Expected PDF attachment")
        require_later(receipt["observed"], info["observed"])
        group = grouped.setdefault(
            info["sha256"],
            {
                "scope": info["scope"],
                "text_sha256": sha(pdf.with_suffix(".txt")),
                "copies": [],
            },
        )
        if info["scope"] != group["scope"] or group["text_sha256"] != sha(
            pdf.with_suffix(".txt")
        ):
            raise ValueError("Different extractions of the same attachment")
        group["copies"].append(info)
    if not grouped:
        raise ValueError("Missing insert links")
    return grouped


def classify(scope):
    if scope == "attachment_index":
        return "inspect_attachments"
    if scope == "pdf_trailing_content":
        return "quarantine_response"
    if scope in ("pdf_no_text", "pdf_permit_unverified"):
        return "verify_original"
    if scope == "pdf_text":
        return "inspect_printed_section"
    if scope == "no_information":
        return "seek_other_evidence"
    if scope == "no_interaction_heading":
        return "locate_other_format"
    if scope == "html_section_7":
        return "compare_study_conditions"
    raise ValueError("Unknown extraction outcome")


def capture(cache, failures, batch):
    attempts = defaultdict(list)
    for line in failures.read_bytes().splitlines():
        row = json.loads(line)
        if row["exit_code"] != 28 or row["bytes"] < 0:
            raise ValueError("Review unexpected transfer failure")
        attempts[row["key"], row["source"]].append(
            (row, hashlib.sha256(line).hexdigest())
        )
    records = {}
    counts = Counter()
    for key, last, urls, partners in targets(batch):
        files = []
        for i, url in enumerate(urls, 1):
            previous = last["observed"]
            failed = []
            for raw, digest in attempts.pop((key, url), []):
                if any(raw[k] != last[k] for k in ("code", "permit")):
                    raise ValueError("Retry identity changed")
                require_later(previous, raw["observed"])
                previous = raw["observed"]
                failed.append(
                    {
                        "observed": previous,
                        "received_bytes": raw["bytes"],
                        "reason": "transfer_timeout",
                        "line_sha256": digest,
                    }
                )
            path = cache / f"{key}-{i}.raw"
            item = {"source": url, "failed": failed}
            if not path.exists():
                if not failed or path.with_suffix(".json").exists():
                    raise ValueError("Incomplete collection")
                item.update(action="retry_timeout", scope="timeout")
            else:
                suffix = check_complete(path)
                receipt = P["extract"](
                    path,
                    last["permit"],
                    url,
                    partners,
                    include_pk=True,
                    record_stops=True,
                )
                require_later(previous, receipt["observed"])
                if suffix:
                    receipt = {
                        **read(path.with_suffix(".json")),
                        "scope": "pdf_trailing_content",
                        "hits": [],
                        "trailing_bytes": suffix,
                    }
                scope = receipt["scope"]
                item.update(scope=scope, action=classify(scope), capture=receipt)
                if scope.startswith("pdf"):
                    item["text_sha256"] = sha(path.with_suffix(".txt"))
            if "capture" in item and item["scope"] == "attachment_index":
                item["attachments_by_sha256"] = attachments(
                    path, receipt, last["permit"], partners
                )
            files.append(item)
            counts[item["scope"]] += 1
        records[key] = {
            "code": last["code"],
            "permit": last["permit"],
            "prior_receipt_sha256": last["receipt_sha256"],
            "multiple_links": len(urls) > 1,
            "partners_screened": partners,
            "files": files,
        }
    if attempts:
        raise ValueError("Unexpected retry URL")
    return {
        "scope": "follow_up_only",
        "credit": False,
        "clinical_transfer": False,
        "batch": batch,
        "review_sha256": sha(P["locations"](batch)[2]),
        "failed_log_sha256": sha(failures),
        "counts": dict(counts),
        "records": records,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("failures", type=Path)
    parser.add_argument("--batch", required=True, choices=P["BATCHES"])
    args = parser.parse_args()
    print(
        json.dumps(
            capture(args.cache, args.failures, args.batch), ensure_ascii=False, indent=2
        )
    )
