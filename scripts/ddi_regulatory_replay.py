"""Recheck local Drugs@FDA index, review bytes and actual offline agent answers."""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

from defusedxml import ElementTree

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.infrastructure.providers.ddi import load_graph
from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch


def verify(root, review):
    def read(url):
        return (root / Path(urlsplit(url).path).name).read_bytes()

    entries = json.loads((root / (review["brand"] + "-nda")).read_bytes())["results"]
    matches = [
        s
        for entry in entries
        if entry["application_number"] == review["nda"]
        for s in entry["submissions"]
        if s["submission_type"] == "ORIG"
        and s["submission_status_date"] == review["approval_date"].replace("-", "")
        and any(
            d["type"] == "Review"
            and d["url"].replace("http:", "https:") == review["index_url"]
            for d in s["application_docs"]
        )
    ]
    if len(matches) != 1 or Path(review["url"]).name.encode() not in read(
        review["index_url"]
    ):
        raise ValueError("Drugs@FDA review mismatch")
    raw = read(review["url"])
    if (
        not raw.startswith(b"%PDF-")
        or hashlib.sha256(raw).hexdigest() != review["document_sha256"]
    ):
        raise ValueError("FDA PDF changed")


def verify_discrepancy(root, conflict, reference):
    def capture(name, kind):
        raw = (root / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != conflict[kind]["document_sha256"]:
            raise ValueError("Changed label capture")
        return raw

    (label,) = json.loads(capture("Aciphex.json", "openfda"))["results"]
    xml = ElementTree.fromstring(capture("Aciphex.xml", "dailymed"))
    ids = {
        "id": ("id", "root"),
        "set_id": ("setId", "root"),
        "version": ("versionNumber", "value"),
    }
    for key, (tag, attr) in ids.items():
        if label[key] != conflict[key] or xml.find("{*}" + tag).get(attr) != label[key]:
            raise ValueError("Different label or version")
    stamp = conflict["effective_on"].replace("-", "")
    if (
        label["effective_time"] != stamp
        or xml.find("{*}effectiveTime").get("value") != stamp
    ):
        raise ValueError("Different effective date")
    (section,) = xml.findall(".//{*}section[@ID='S12.3']")
    for text in [label["pharmacokinetics"][0], "".join(section.itertext())]:
        if (
            text.count(conflict["label_value"] + " mg once daily doses of digoxin") != 1
            or "29% and 19% increase" not in text
        ):
            raise ValueError("Missing dose discrepancy or PK results")
    (digoxin,) = json.loads((root / "digoxin.json").read_bytes())["results"]
    if (
        any(digoxin[k] != reference[k] for k in ("id", "version", "set_id"))
        or digoxin["effective_time"] != reference["effective_date"].replace("-", "")
        or "Rabeprazole 29% 19%" not in digoxin["drug_interactions"][0]
    ):
        raise ValueError("Different digoxin label")


def coverage(graph):
    from pharmacy_mcp.domain.models.ddi_regulatory import RegulatoryEvidence

    audit = Path(__file__).resolve().parents[1] / "docs/architecture/audits"
    raw = (audit / "ddi-20261214-revisit-queue.json").read_bytes()
    queue = json.loads(raw)
    if queue["snapshot"] != graph.snapshot:
        raise ValueError("Different DDI baseline")
    baseline = read_batch("ddi_regulatory.json")
    before = RegulatoryEvidence.model_validate_json(baseline).bind(
        graph.snapshot, graph.reports["claims"]
    )
    after = graph.regulatory
    pairs = {tuple(p["pair"]) for p in queue["pending"] if p["scope"] == "endpoint"}
    if len(pairs) != 8 or not before.keys() <= after.keys() <= pairs:
        raise ValueError("Changed endpoint cohort")
    rows = []
    for p in sorted(pairs):
        old = before.get(p, {}).get("trials", [])
        new = after.get(p, {}).get("trials", [])
        if any(t not in new for t in old):
            raise ValueError("Regressed trial")
        original = next(q for q in queue["pending"] if tuple(q["pair"]) == p)
        report = after.get(p, {})
        rows.append(
            {
                "pair": p,
                "prior_trials": [t["trial_id"] for t in old],
                "current_trials": [t["trial_id"] for t in new],
                "remaining": report.get("remaining", original["reason"]),
                "next_step": report.get("next_step", original["next_step"]),
                "stop": report.get("dose_conflict", {}).get("stop"),
            }
        )
    return {
        "snapshot": graph.snapshot,
        "base_sha256": hashlib.sha256(baseline).hexdigest(),
        "queue_sha256": hashlib.sha256(raw).hexdigest(),
        "regulatory_sha256": graph.regulatory_sha256,
        "scope": "FDA review with human PK table, partial evidence only",
        "denominator": len(pairs),
        "before": len(before),
        "after": len(after),
        "resolved": [],
        "remaining": rows,
    }


async def replay(root: Path | None):
    harness = PharmacyHarness()
    graph = load_graph()
    for (a, b), review in graph.regulatory.items():
        if root:
            verify(root, review)
            if conflict := review.get("dose_conflict"):
                verify_discrepancy(root, conflict, graph.reports["labels"]["digoxin"])
        for q, p in [(a, b), (b, a)]:
            response = await harness.query(
                q, sources=["ddi-evidence"], context={"partner": p}, limit=1
            )
            data = response.data["provider_results"]["ddi-evidence"]
            if (
                response.status != "partial"
                or data["regulatory_reviews"] != [review]
                or not data["open_questions"][0].get("regulatory_update")
            ):
                raise ValueError("Missing review or stop condition")
            if conflict := review.get("dose_conflict"):
                citations = {(s.uri, s.version) for s in response.sources}
                if (
                    data["uncertainty"] != "unresolved"
                    or data["open_questions"][0]["regulatory_update"].get("stop")
                    != conflict["stop"]
                    or any(
                        (conflict[k]["url"], conflict[k]["document_sha256"])
                        not in citations
                        for k in ("openfda", "dailymed")
                    )
                    or not any("維持量不一致" in w for w in response.warnings)
                ):
                    raise ValueError("Unreported dose conflict")
        print(a, b, review["nda"], [t["trial_id"] for t in review["trials"]])
    print("regulatory_sha256", graph.regulatory_sha256, "verified_raw", bool(root))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    asyncio.run(replay(args.folder))
    if args.report:
        report = coverage(load_graph("20261214-revisit", with_layers=True))
        with args.report.open("x") as out:
            json.dump(report, out, ensure_ascii=False, indent=2)
            out.write("\n")
