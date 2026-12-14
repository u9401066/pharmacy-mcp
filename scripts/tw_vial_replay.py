"""Replay all curated vial strengths against a local snapshot without exporting text."""

import argparse
import asyncio
import hashlib
import json
from collections import Counter
from pathlib import Path

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.config import settings
from pharmacy_mcp.domain.models.tw_vials import EquivalentVial
from pharmacy_mcp.infrastructure.storage.tw_graph import load_vials
from pharmacy_mcp.infrastructure.storage.tw_label_html import _Anchors


def verify_pages(catalog, folder):
    for permit, entry in catalog.permits.items():
        payload = (folder / (permit + ".html")).read_bytes()
        if isinstance(entry, EquivalentVial):
            from tw_small_products import extract

            prior = (folder / f"vial-prior-{permit}.html").read_bytes()
            package = (folder / f"vial-panel-{permit}.pdf").read_bytes()
            section = extract(permit, payload)
            if (
                hashlib.sha256(prior).hexdigest() != entry.prior.sha256
                or not package.startswith(b"%PDF-")
                or hashlib.sha256(package).hexdigest() != entry.package.sha256
                or section != extract(permit, prior)
                or entry.section_sha256 != hashlib.sha256(section.encode()).hexdigest()
                or "每支小瓶含有1.5g的aztreonam" not in section
                or "相當於avibactam0.5g的avibactamsodium" not in section
                or "1mL溶液含有aztreonam131.2mg及avibactam43.7mg" not in section
            ):
                raise ValueError("Changed salt or vial label")
        html = payload.decode("utf-8-sig")
        anchors = _Anchors()
        anchors.feed(html)
        anchors.close()
        if (
            anchors.permits != [permit]
            or hashlib.sha256(payload).hexdigest() != entry.document.sha256
            or ">1.1</td>" not in html
            or (">有效成分及含量</td>" not in html)
        ):
            raise ValueError(f"Recheck TFDA 1.1 for {permit}")


async def replay(catalog):
    harness = PharmacyHarness()
    requests = {}
    for permit, entry in catalog.permits.items():
        for group in entry.groups:
            key = (entry.atc, tuple(sorted(group.mg.items())))
            requests.setdefault(key, {})[permit] = group.rows
    requests["J01CR05", (("piperacillin", 2000), ("tazobactam", 500))] = {}
    requests["J01DF51", (("avibactam", 542), ("aztreonam", 1500))] = {}
    summary = []
    fingerprints = set()
    for (code, items), expected in requests.items():
        context = {
            "system": "atc",
            "scope": "listed",
            "expected_ingredients": list(dict(items)),
            "vial_mg": dict(items),
        }
        matches = {}
        seen = set()
        stops = Counter()
        while True:
            response = await harness.query(
                code, sources=["tw-graph"], context=context, limit=5
            )
            if response.status != "partial":
                raise ValueError(f"Failed vial lookup for {code}")
            page = response.data["provider_results"]["tw-graph"]
            fingerprints.add(
                (page["snapshot"], page["composition_evidence"]["vial_sha256"])
            )
            for p in page["results"]:
                permit = p["permit"]
                if permit in seen or p["composition_check"]["status"] != "stop":
                    raise ValueError("Review change to permit-level screening")
                seen.add(permit)
                result = p["vial_check"]
                if result["status"] == "label_strength_match":
                    if (
                        result["active_mg_per_vial"] != dict(items)
                        or result["document"]["sha256"]
                        != catalog.permits[permit].document.sha256
                    ):
                        raise ValueError("Unexpected observation")
                    entry = catalog.permits[permit]
                    if isinstance(entry, EquivalentVial) and (
                        p["composition_check"]["reasons"] != ["uncertain_basis"]
                        or result["salt"] != entry.salt.model_dump()
                        or result["reconstituted_mg_per_ml"]
                        != entry.reconstituted_mg_per_ml
                        or not {
                            d.sha256
                            for d in (entry.prior, entry.package, entry.document)
                        }
                        <= {s.version for s in response.sources}
                    ):
                        raise ValueError("Changed salt declaration, sources or stop")
                    matches[permit] = result["rows"]
                else:
                    stops[result["reason"]] += 1
            if not page["next_cursor"]:
                break
            context["cursor"] = page["next_cursor"]
        if matches != expected or len(fingerprints) != 1:
            raise ValueError(f"Reconcile changed vial evidence for {code}, {items}")
        summary.append(
            {
                "atc": code,
                "vial_mg": dict(items),
                "listed": len(seen),
                "matches": matches,
                "stops": stops,
            }
        )
    ((snapshot, digest),) = fingerprints
    return {"snapshot": snapshot, "vial_sha256": digest, "examples": summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages", type=Path)
    parser.add_argument("snapshot", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    if bool(args.snapshot) != bool(args.output):
        parser.error("Supply both snapshot and output to run harness replay")
    catalog, _ = load_vials()
    verify_pages(catalog, args.pages)
    print(len(catalog.permits), "TFDA vial documents")
    if args.snapshot:
        settings.tw_graph_path = str(args.snapshot.resolve())
        result = asyncio.run(replay(catalog))
        with args.output.open("x") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
            handle.write("\n")


if __name__ == "__main__":
    main()
