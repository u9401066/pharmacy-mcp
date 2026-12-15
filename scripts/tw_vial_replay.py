"""Replay all curated vial strengths against a local snapshot without exporting text."""

import argparse
import asyncio
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.config import settings
from pharmacy_mcp.domain.models.tw_vials import (
    EquivalentVial,
    HydrateVial,
    Page,
    PanelVial,
    SectionVial,
    Syringe,
)
from pharmacy_mcp.infrastructure.storage.tw_graph import load_vials
from pharmacy_mcp.infrastructure.storage.tw_label_html import _Anchors


def verify_panel(folder, permit, entry, payload):
    html = payload.decode("utf-8-sig").replace("\r\n", "\n")
    if html.count(">1.1</td>") != 1 or html.count(">1.2</td>") != 1:
        raise ValueError("Changed section boundaries")
    section = html.split(">1.1</td>")[1].split(">1.2</td>")[0].rsplit("<td", 1)[0]
    links = re.findall(r'<img[^>]*?\bsrc="([^"]+)"', section)
    if (
        hashlib.sha256(section.encode()).hexdigest() != entry.section_sha256
        or section.count("<img") != len(links)
        or ["https://mcp.fda.gov.tw" + src for src in links]
        != [i.url for i in entry.structure_images]
    ):
        raise ValueError(f"Changed panel for {permit}")
    prefix = permit[-7:-1]
    for i, doc in enumerate(entry.structure_images):
        raw = (folder / f"{prefix}-i{i}.raw").read_bytes()
        if hashlib.sha256(raw).hexdigest() != doc.sha256:
            raise ValueError(f"Changed structure image for {permit}")
    if isinstance(entry, PanelVial):
        for group in entry.groups:
            for box in group.packages:
                raw = (folder / f"{prefix}-b{box.box_index}.pdf").read_bytes()
                if (
                    not raw.startswith(b"%PDF-")
                    or hashlib.sha256(raw).hexdigest() != box.sha256
                ):
                    raise ValueError(f"Changed carton for {permit}")


def verify_pages(catalog, folder):
    from tw_small_products import extract

    for permit, entry in {
        **catalog.permits,
        **catalog.conflicts,
        **catalog.syringes,
    }.items():
        if isinstance(entry.document, Page):
            for key, doc in [
                ("insert_urls", entry.document),
                ("box_urls", entry.package),
            ]:
                pdf = (folder / f"caz-{key}.pdf").read_bytes()
                if (
                    not pdf.startswith(b"%PDF-")
                    or hashlib.sha256(pdf).hexdigest() != doc.sha256
                ):
                    raise ValueError(f"Changed PDF for {permit}")
            continue
        payload = (folder / (permit + ".html")).read_bytes()
        if isinstance(entry, (PanelVial, Syringe)):
            verify_panel(folder, permit, entry, payload)
        elif (isinstance(entry, SectionVial) or permit in catalog.conflicts) and (
            hashlib.sha256(extract(permit, payload).encode()).hexdigest()
            != entry.section_sha256
        ):
            raise ValueError(f"Changed section for {permit}")
        if isinstance(entry, HydrateVial):
            box = (folder / "mem-box_urls.pdf").read_bytes()
            text = extract(permit, payload)
            if hashlib.sha256(box).hexdigest() != entry.package.sha256 or any(
                "相當於" + amount + "之anhydrousmeropenem" not in text
                for amount in ("500毫克", "1公克")
            ):
                raise ValueError("Changed meropenem package or declaration")
        if isinstance(entry, EquivalentVial):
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
    requests["J01CR01", (("ampicillin", 500), ("sulbactam", 500))] = {}
    requests["J01CR01", (("ampicillin", 532), ("sulbactam", 274))] = {}
    requests["J01CR01", (("ampicillin", 1063), ("sulbactam", 547))] = {}
    requests["J01CE08", (("benzathine penicillin g", 600000),)] = {}
    for mass in (285, 570, 1140):
        requests["J01DH02", (("meropenem", mass),)] = {}
    discovery = {}
    for permit, entry in {
        **catalog.permits,
        **catalog.conflicts,
        **catalog.syringes,
    }.items():
        reply = await harness.query(
            permit,
            sources=["tw-graph"],
            context={"system": "permit", "scope": "listed"},
        )
        (product,) = reply.data["provider_results"]["tw-graph"]["results"]
        evidence = product[
            "syringe_evidence" if permit in catalog.syringes else "vial_evidence"
        ]
        if isinstance(entry, (PanelVial, Syringe)) and not {
            i.sha256 for i in entry.structure_images
        } <= {s.version for s in reply.sources}:
            raise ValueError("Missing structure source")
        if (
            reply.status != "partial"
            or entry.document.sha256 not in {s.version for s in reply.sources}
            or evidence["review"] != "unreviewed"
        ):
            raise ValueError("Missing permit source or qualification")
        if isinstance(entry, Syringe):
            if (
                evidence["status"] != "syringe_presentations"
                or evidence["presentations"]
                != [g.model_dump() for g in entry.presentations]
                or "vial_evidence" in product
            ):
                raise ValueError("Changed syringe declaration")
        elif permit in catalog.permits:
            groups = [
                {"active_mg_per_vial": g.mg, "rows": g.rows} for g in entry.groups
            ]
            if isinstance(entry, PanelVial):
                for group, source in zip(groups, entry.groups, strict=True):
                    group.update(
                        registered_mg_per_vial=source.registered_mg,
                        export_only_rows=source.export_only_rows,
                        packages=[b.model_dump(mode="json") for b in source.packages],
                    )
                    if not {b.sha256 for b in source.packages} <= {
                        s.version for s in reply.sources
                    }:
                        raise ValueError("Missing strength-specific carton")
            if isinstance(entry, HydrateVial):
                for group, source in zip(groups, entry.groups, strict=True):
                    group.update(
                        registered_mg_per_vial=source.registered_mg,
                        package_match=source.package_match,
                        declaration=source.declaration,
                    )
                if entry.package.sha256 not in {s.version for s in reply.sources}:
                    raise ValueError("Missing hydrate package")
            if (
                evidence["status"] != "label_presentations"
                or evidence["presentations"] != groups
            ):
                raise ValueError("Changed vial grouping")
        elif (
            evidence["status"] != "stop"
            or evidence["reason"] != entry.reason
            or "presentations" in evidence
        ):
            raise ValueError("Conflict promoted to a presentation")
        discovery[permit] = evidence.get("reason", evidence["status"])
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
                status = (
                    "ingredient_candidate"
                    if permit == "衛署藥製字第041013號"
                    else "stop"
                )
                if permit in seen or p["composition_check"]["status"] != status:
                    raise ValueError("Review change to permit-level screening")
                seen.add(permit)
                result = p["vial_check"]
                if (conflict := catalog.conflicts.get(permit)) and (
                    result.get("reason") != conflict.reason
                    or result["status"] != "stop"
                    or result["document"]["sha256"]
                    not in {s.version for s in response.sources}
                ):
                    raise ValueError("Lost strength conflict")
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
                    if isinstance(entry, HydrateVial):
                        mass = dict(items)["meropenem"]
                        if (
                            result["registered_mg_per_vial"]
                            != {500: 570, 1000: 1140}[mass]
                            or result["package_match"]
                            is not {500: None, 1000: True}[mass]
                            or (
                                entry.package.sha256
                                in {s.version for s in response.sources}
                            )
                            != (mass == 1000)
                        ):
                            raise ValueError(
                                "Hydrate mass or package transferred across strengths"
                            )
                    if isinstance(entry, PanelVial):
                        (source,) = (g for g in entry.groups if g.mg == dict(items))
                        if (
                            result["registered_mg_per_vial"] != source.registered_mg
                            or result["packages"]
                            != [b.model_dump(mode="json") for b in source.packages]
                            or result["export_only_rows"] != source.export_only_rows
                        ):
                            raise ValueError("Changed exact panel")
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
    return {
        "snapshot": snapshot,
        "vial_sha256": digest,
        "permit_discovery": discovery,
        "examples": summary,
    }


def verify_selection(catalog, folder, graph, manifest, prior):
    """Recreate the eligible electronic-label cohort from the frozen audit."""
    from contextlib import closing

    from pharmacy_mcp.domain.models.tw_vials import VialDocument
    from pharmacy_mcp.infrastructure.storage.tw_graph import _edges, connect, metadata

    baseline = prior["summary"]
    if baseline["mode"] != "national" or (
        baseline["graph"],
        baseline["catalog_sha256"],
        baseline["names_sha256"],
    ) != (
        manifest["graph"],
        manifest["catalog_sha256"],
        manifest["prior_names_sha256"],
    ):
        raise ValueError("Wrong audit baseline")
    if (
        hashlib.sha256(
            json.dumps(
                sorted(x["catalog_row_sha256"] for x in prior["local_only"])
            ).encode()
        ).hexdigest()
        != baseline["catalog_sha256"]
    ):
        raise ValueError("Changed catalog")
    eligible = set()
    with closing(connect(graph)) as db:
        if metadata(db)["snapshot"] != manifest["graph"]:
            raise ValueError("Changed snapshot")
        for item in prior["local_only"]:
            if item["status"] != "all_stopped":
                continue
            for row in item["results"]:
                permit = row["permit"]
                if (
                    permit in catalog.permits
                    and not isinstance(catalog.permits[permit], SectionVial)
                ) or set(row["reasons"]) & {
                    "not_unique_primary_atc",
                    "no_composition",
                    "missing_or_invalid_quantity",
                }:
                    continue
                product = _edges(db, permit)
                if not product["edges_truncated"] and [
                    e["attributes"]["insert_urls"]
                    for e in product["edges"]
                    if e["source"] == 39
                ] == [["https://mcp.fda.gov.tw/exportpdf/" + permit]]:
                    eligible.add(permit)
    if eligible != manifest["observations"].keys() or len(eligible) != 24:
        raise ValueError("Changed selection denominator")
    for permit, row in manifest["observations"].items():
        doc = VialDocument.model_validate(row["source"])
        payload = (folder / (permit + ".html")).read_bytes()
        anchors = _Anchors()
        anchors.feed(payload.decode("utf-8-sig"))
        anchors.close()
        if (
            doc.url != "https://mcp.fda.gov.tw/exportpdf/" + permit
            or hashlib.sha256(payload).hexdigest() != doc.sha256
            or anchors.permits != [permit]
        ):
            raise ValueError("Changed selected label")
        target = (
            catalog.permits.get(permit)
            or catalog.conflicts.get(permit)
            or catalog.syringes.get(permit)
        )
        if not target and permit != "衛署藥輸字第025757號":
            raise ValueError("Missing follow-up")
        if target and doc != target.document:
            raise ValueError("Inconsistent selected source")
        # Preserve the v4 manifest's seven pending dispositions.
        expected = (
            "pending"
            if isinstance(target, (PanelVial, Syringe))
            or permit == "衛署藥輸字第024790號"
            else "vial"
            if permit in catalog.permits
            else "conflict"
            if permit in catalog.conflicts
            else "tablet"
            if permit == "衛署藥輸字第025757號"
            else "pending"
        )
        if row["status"] != expected or (
            expected in ("pending", "conflict") and not row.get("next_step")
        ):
            raise ValueError("Review label disposition")
    print(
        "eligible",
        len(eligible),
        Counter(x["status"] for x in manifest["observations"].values()),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages", type=Path)
    parser.add_argument("snapshot", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument(
        "--selection", type=Path, nargs=2, metavar=("MANIFEST", "PRIOR_NATIONAL")
    )
    args = parser.parse_args()
    if args.selection and not args.snapshot:
        parser.error("Supply snapshot for selection replay")
    if bool(args.snapshot) != bool(args.output):
        parser.error("Supply both snapshot and output to run harness replay")
    catalog, _ = load_vials()
    verify_pages(catalog, args.pages)
    if args.selection:
        verify_selection(
            catalog,
            args.pages,
            args.snapshot,
            *(json.loads(p.read_bytes()) for p in args.selection),
        )
    print(
        len(catalog.permits), "TFDA vial entries,", len(catalog.conflicts), "conflicts"
    )
    if args.snapshot:
        settings.tw_graph_path = str(args.snapshot.resolve())
        result = asyncio.run(replay(catalog))
        with args.output.open("x") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
            handle.write("\n")


if __name__ == "__main__":
    main()
