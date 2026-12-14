"""Replay held r11 permits against local TFDA captures. Never promote a mapping."""

import argparse
import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from tw_gap_history import AUDITS, read_report
from tw_small_products import extract

from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs


def observation(folder, name, url, role):
    path = folder / name
    if (
        not path.is_file()
        or path.is_symlink()
        or path.stat().st_size > 10 * 1024 * 1024
    ):
        raise ValueError("Missing or invalid capture")
    body = path.read_bytes()
    if name.endswith(".pdf") and not body.startswith(b"%PDF-"):
        raise ValueError("Expected a PDF")
    return body, {
        "url": url,
        "role": role,
        "document_sha256": sha256(body).hexdigest(),
        "observed_at": datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(),
    }


def recheck(db, folder):
    raw = read_report(AUDITS, "tw-profile-gaps-r4-v49.json")
    gaps = json.loads(raw)
    groups = {
        r["permit"]: set(r["stop_reasons"])
        for r in gaps["gaps"]
        if set(r["stop_reasons"])
        in ({"over_component_limit"}, {"over_component_limit", "missing_basis"})
    }
    if len(groups) != 18:
        raise ValueError("Changed review group")
    book, digest = load_profiles("20261214r")
    meta, records = profile_inputs(db, sorted(groups))
    if (
        digest != gaps["profile_sha256"]
        or meta["snapshot"]
        != "45c79da365917a5d87ca69250da38efb1efacb420e3f1ca4f0dfc83ba6d22de2"
    ):
        raise ValueError("Changed profile or r11 graph")
    held = {}
    for record in records:
        p = record["permit"]
        stem = p[-7:-1]
        product = book.resolve(record)
        if product["mapping"] != "ambiguous":
            raise ValueError("Review the prior mapping")
        links = [e["attributes"] for e in product["insert_links"]]
        documents = []
        if "missing_basis" not in groups[p]:
            if links:
                raise ValueError("New TFDA link")
            body, doc = observation(
                folder,
                stem + ".html",
                "https://mcp.fda.gov.tw/exportpdf/" + p,
                "lookup_only",
            )
            text = body.decode()
            if 'name="s_licence"' not in text or stem in text or ">1.1</td>" in text:
                raise ValueError("Recheck possible permit-specific page")
            documents.append(doc)
            reason = "no_link_search_form"
            next_step = "查 TFDA 更新的同證仿單連結或申請商所載有完整證號、劑型和定量處方的核定本。"
        else:
            (source,) = links
            review = product["package_review"]
            reason = review["stop"]
            next_step = review["next_step"]
            for i, url in enumerate(source["insert_urls"] + source["box_urls"]):
                html = "/exportpdf/" in url
                role = "insert" if i < len(source["insert_urls"]) else "package"
                body, doc = observation(
                    folder, f"{stem}-{i}" + (".html" if html else ".pdf"), url, role
                )
                if html:
                    doc["section_sha256"] = sha256(
                        extract(p, body).encode()
                    ).hexdigest()
                field = "section_sha256" if html else "document_sha256"
                prior = [d for d in review["documents"] if d["url"] == url]
                if not prior:
                    raise ValueError("Changed source link " + p)
                doc["previous_sha256"] = prior[-1]["document_sha256"]
                doc["comparison"] = (
                    "same_bytes"
                    if doc["document_sha256"] == doc["previous_sha256"]
                    else "same_section_1.1"
                    if html and prior[-1].get(field) == doc[field]
                    else "changed_review_required"
                )
                documents.append(doc)
        held[p] = {
            "reason": reason,
            "next_step": next_step,
            "documents": documents,
            "distinct_files": len({d["document_sha256"] for d in documents}),
        }
    if set(held) != groups.keys():
        raise ValueError("Missing permit")
    return {
        "jurisdiction": "TW",
        "effective_on": None,
        "review": "unreviewed",
        "snapshot": meta["snapshot"],
        "baseline_sha256": sha256(raw).hexdigest(),
        "profile_sha256": digest,
        "held": held,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = recheck(args.db, args.folder)
    with args.output.open("x") as report:
        print(json.dumps(result, ensure_ascii=False, indent=2), file=report)
