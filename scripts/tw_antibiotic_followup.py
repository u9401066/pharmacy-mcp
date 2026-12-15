"""重算固定三十筆的全庫與列名觀測。原始目錄、仿單與逐筆交接結果不入庫。"""

import argparse
import asyncio
import csv
import json
from collections import Counter
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.config import settings
from pharmacy_mcp.domain.models.tw_graph import normalize
from pharmacy_mcp.infrastructure.storage.tw_antibiotic import followup_batch, label_rows
from pharmacy_mcp.infrastructure.storage.tw_graph import (
    _csv_file,
    _edges,
    connect,
    metadata,
)
from pharmacy_mcp.infrastructure.storage.tw_label_html import _Anchors


def observed(db, nhi, terms, code, probes):
    permits = {
        p: bool(listed)
        for p, listed in db.execute(
            "SELECT permit,id FROM lookup LEFT JOIN listed ON permit=id WHERE system='atc' AND value=?",
            (normalize(code),),
        )
    }
    return {
        "atc_permits_all": len(permits),
        "atc_permits_listed": sum(permits.values()),
        "nhi_history_codes_atc_only": nhi.execute(
            "SELECT count(DISTINCT nhi_code) FROM nhi_drugs WHERE atc_code=?", (code,)
        ).fetchone()[0],
        "tfda43_substring_rows": {
            key: sum(count for s, count in terms.items() if key in s) for key in probes
        },
    }


def name_counts(path, digest):
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("Changed TFDA 43")
    with _csv_file(path) as stream:
        return Counter(
            normalize(x["成分名稱"]) for x in csv.DictReader(stream, strict=True)
        )


def verify_document(folder, entry):
    permit = entry["registry"]["permit"]
    doc = entry["document"]
    pdf = doc["section"].startswith("p.")
    raw = (folder / (permit + (".pdf" if pdf else ".html"))).read_bytes()
    if sha256(raw).hexdigest() != doc["sha256"]:
        raise ValueError(f"Changed label for {permit}")
    if pdf:
        if not raw.startswith(b"%PDF-") or not doc["url"].startswith(
            "https://mcp.fda.gov.tw/insert/pdfcasefile/"
        ):
            raise ValueError("Check scanned label")
        return
    parser = _Anchors()
    parser.feed(raw.decode("utf-8-sig"))
    parser.close()
    if (
        parser.permits != [permit]
        or doc["url"] != "https://mcp.fda.gov.tw/exportpdf/" + permit
    ):
        raise ValueError("Changed electronic label identity")


def check_sources(batch, labels, db, nhi, raw):
    meta = metadata(db)
    history = dict(nhi.execute("select * from metadata"))
    if meta["snapshot"] != batch["snapshot"] or any(
        history.get(k) != v for k, v in batch["nhi_history"].items()
    ):
        raise ValueError("Wrong snapshot")
    terms = name_counts(raw, batch["exports"]["43"])
    for row in batch["entries"].values():
        counts = row["observations"]
        if (
            observed(db, nhi, terms, row["atc"], counts["tfda43_substring_rows"])
            != counts
        ):
            raise ValueError("Changed lookup counts")
        for entry in row["labels"]:
            verify_document(labels, entry)
            reg = entry["registry"]
            if (
                label_rows(
                    _edges(db, reg["permit"]), row["atc"], entry["document"]["url"]
                )
                != reg
            ):
                raise ValueError("Changed registration")


def check_catalog(batch, folder, baseline, current):
    from tw_antibiotic_handoff import catalog
    from tw_antibiotic_replay import compare_release

    records = catalog(folder)
    comparison = compare_release(baseline, current)
    if (
        comparison["active"] != 82
        or comparison["lost_pairs"]
        or comparison["gained_pairs"] != 1
    ):
        raise ValueError("Changed fixed cohort")
    for side, report in (("baseline", baseline), ("outcome", current)):
        if (
            report["summary"]["catalog_sha256"] != batch["catalog_sha256"]
            or report["summary"]["graph"] != batch["snapshot"]
        ):
            raise ValueError("Changed cohort or graph")
        statuses = {}
        for item in report["local_only"]:
            record = records[item["id"]]
            if record["sha256"] != item["catalog_row_sha256"]:
                raise ValueError("Changed catalog record")
            if item["status"] not in ("candidate_only", "inactive"):
                statuses[record["name"]] = item["status"]
        if statuses != {
            name: r[side]
            for name, r in batch["entries"].items()
            if r[side] != "candidate_only"
        }:
            raise ValueError("Changed follow-up denominator")


async def replay(batch, path):
    settings.tw_graph_path = str(path.resolve())
    harness = PharmacyHarness()
    examples = {}

    async def lookup(q, context):
        reply = await harness.query(q, sources=["tw-graph"], context=context, limit=5)
        if reply.status != "partial":
            raise ValueError("Missing qualification")
        page = reply.data["provider_results"]["tw-graph"]
        review = page["follow_up"]
        if (
            review["review"] != "unreviewed"
            or review["nhi_history"] != batch["nhi_history"]
            or not {
                batch["nhi_history"]["sha256"],
                *(e["document"]["sha256"] for e in review["labels"]),
            }
            <= {s.version for s in reply.sources}
        ):
            raise ValueError("Missing follow-up references")
        return page

    for name, row in batch["entries"].items():
        context = row["query"].copy()
        query = name if context["system"] == "antibiotic" else row["atc"]
        matches = []
        seen = set()
        while True:
            page = await lookup(query, context)
            review = page["follow_up"]
            if review["name"] != name or any(
                review[k] != row[k]
                for k in ("labels", "observations", "atc", "recheck")
            ):
                raise ValueError("Wrong follow-up")
            if row["outcome"] in ("unreviewed_name", "related_only") and (
                not page["classification"].get("stop") or page["results"]
            ):
                raise ValueError("Unexpected promotion")
            for product in page["results"]:
                if product["permit"] in seen:
                    raise ValueError("Repeated permit")
                seen.add(product["permit"])
                if product["composition_check"]["status"] == "ingredient_candidate":
                    matches.append(product["permit"])
            if not page["next_cursor"]:
                break
            context["cursor"] = page["next_cursor"]
        if bool(matches) != (row["outcome"] == "candidate_only"):
            raise ValueError("Changed composition screen")
        for item in row["labels"]:
            permit = item["registry"]["permit"]
            page = await lookup(permit, {"system": "permit", "scope": "all"})
            if page["follow_up"]["labels"] != [item] or [
                r["permit"] for r in page["results"]
            ] != [permit]:
                raise ValueError("Shared label transferred between products")
        examples[name] = {
            "matches": matches,
            "outcome": row["outcome"],
            "label_permits": [e["registry"]["permit"] for e in row["labels"]],
        }
    return examples


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("graph", "nhi", "tfda43", "labels", "output"):
        p.add_argument(key, type=Path)
    p.add_argument(
        "--cohort", type=Path, nargs=3, metavar=("CATALOG", "BASELINE", "CURRENT")
    )
    args = p.parse_args()
    batch = followup_batch()
    if args.cohort:
        folder, old, new = args.cohort
        check_catalog(
            batch, folder, json.loads(old.read_bytes()), json.loads(new.read_bytes())
        )
    with closing(connect(args.graph)) as db, closing(connect(args.nhi)) as nhi:
        check_sources(batch, args.labels, db, nhi, args.tfda43)
    examples = asyncio.run(replay(batch, args.graph))
    result = {
        "snapshot": batch["snapshot"],
        "catalog_sha256": batch["catalog_sha256"],
        "baseline": "4833558",
        "baseline_gaps": len(examples),
        "remaining": sum(x["outcome"] != "candidate_only" for x in examples.values()),
        "examples": examples,
    }
    with args.output.open("x") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(
        len(examples),
        "queries,",
        sum(len(x["label_permits"]) for x in examples.values()),
        "label permits,",
        result["remaining"],
        "unresolved",
    )


if __name__ == "__main__":
    main()
