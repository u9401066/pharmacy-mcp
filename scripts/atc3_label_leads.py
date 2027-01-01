"""Build a reading queue from TFDA section 7 before three partners are available."""

import argparse
import hashlib
import json
import re
import runpy
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
V = runpy.run_path(str(HERE / "atc3_variants.py"))
P = runpy.run_path(str(HERE / "atc3_product_evidence.py"))
T = runpy.run_path(str(HERE / "atc3_triage.py"))
ROOT = T["ROOT"]


def read_label(path, permit, url, pattern, ignore):
    receipt = T["read"](path.with_suffix(".json"))
    if (
        receipt["source"] != url
        or datetime.fromisoformat(receipt["observed"]).utcoffset() is None
    ):
        raise ValueError("Unbound TFDA receipt")
    row = {
        "receipt_sha256": T["sha"](path.with_suffix(".json")),
        "source": url,
        "observed": receipt["observed"],
        "code": receipt["code"],
    }
    raw_path = path.with_suffix(".raw")
    if receipt["code"] != "200":
        if raw_path.exists() or receipt["sha256"] != hashlib.sha256(b"").hexdigest():
            raise ValueError("Unexpected body for failed download")
        return {**row, "status": "retry", "exit": receipt["exit"]}
    raw = raw_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != receipt["sha256"] or receipt.get("exit", 0):
        raise ValueError("Changed TFDA bytes")
    row["sha256"] = receipt["sha256"]
    if raw.startswith(b"%PDF"):
        if unquote(receipt["url"]) != url:
            raise ValueError("Unexpected PDF redirect")
        return {**row, "status": "pdf_needs_review"}
    if (
        unquote(receipt["url"])
        != f"https://mcp.fda.gov.tw/im_detail_1/{permit}?export=opendata"
    ):
        return {**row, "status": "check_redirect"}
    page = P["Page"]()
    page.feed(raw.decode("utf-8-sig"))
    page.close()
    if page.permits != [permit] or page.inner:
        return {**row, "status": "check_permit"}
    if page.sections.get("7") != "交互作用" or not all(
        page.content.get(k) for k in ("1", "3", "7")
    ):
        return {**row, "status": "check_sections"}
    section = " ".join(page.content["7"])
    text = (
        unicodedata.normalize("NFKC", section)
        .casefold()
        .replace("rifampicin", "rifampin")
    )
    # Chinese prose frequently has no spaces around a Latin drug name.
    probes = set(pattern.findall(re.sub(r"[\u3400-\u9fff]", " ", text))) - ignore
    checked = P["extract"](path, permit, url, probes)
    return {
        **row,
        "status": checked["scope"],
        "sections": checked["section_sha256"],
        "mentions": checked["hits"],
    }


def report(patch, cache, selection=None):
    frozen, evidence, names = T["verified_cohort"](patch)
    identity = ROOT / "identity-114.json"
    exemplars = T["read"](identity)["exemplars"]
    current = T["read"](ROOT / "progress-114.json")["seats"] | frozen["seats"]
    remaining = {
        k: name
        for name, seats in names.items()
        if len(evidence[name]["after"]) < 3
        for k in seats
    }
    selected = sorted(remaining if selection is None else selection)
    if (
        not selected
        or len(set(selected)) != len(selected)
        or set(selected) - remaining.keys()
    ):
        raise ValueError("Unknown or repeated unresolved seat")
    # Additional literal search terms from s58. Do not split fixed combinations.
    pattern = T["matcher"](
        {
            **evidence,
            **dict.fromkeys(
                ("lansoprazole", "levobunolol", "mivacurium"), {"after": {}, "held": {}}
            ),
        }
    )
    queue = {}
    statuses = Counter()
    for k in selected:
        n = remaining[k]
        code = current[k]["example_code"]
        item = exemplars[code]
        urls = P["ATC"]["links"](item.get("inserts", []))
        omit = {
            n.casefold(),
            *V["words"](n),
            *evidence[n]["after"],
            *evidence[n]["held"],
        }
        files = [
            read_label(cache / f"{k}-{i}", item["permit"], url, pattern, omit)
            for i, url in enumerate(urls, 1)
        ]
        statuses.update(f["status"] for f in files)
        queue[k] = {
            "name": n,
            "code": code,
            "permit": item.get("permit"),
            "identity": item["status"],
            "form": item["form"],
            "needed": 3 - len(evidence[n]["after"]),
            "captures": files,
        }
    return {
        "scope": "section_7_reading_only",
        "credit": False,
        "clinical_transfer": False,
        "through": frozen["through"],
        "patch_sha256": T["sha"](patch),
        "identity_sha256": T["sha"](identity),
        "remaining": len(remaining),
        "selected": len(queue),
        "without_link": sum(not r["captures"] for r in queue.values()),
        "with_mentions": sum(
            any(f.get("mentions") for f in r["captures"]) for r in queue.values()
        ),
        "statuses": dict(statuses),
        "records": queue,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patch", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("seats", nargs="*")
    args = parser.parse_args()
    print(
        json.dumps(
            report(args.patch, args.cache, args.seats or None),
            ensure_ascii=False,
            indent=2,
        )
    )
