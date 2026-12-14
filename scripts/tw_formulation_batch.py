"""Reconcile complete HTML and PDF formulas against pinned local TFDA exports."""

import argparse
import json
import re
from contextlib import ExitStack, closing
from datetime import UTC, datetime
from hashlib import sha256
from importlib.resources import files
from pathlib import Path

from pharmacy_mcp.domain.models.tw_formulation import (
    FORMS,
    Formula,
    FormulationBatch,
    VariantFormula,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_formulation import (
    extract_formula,
    extract_pdf,
)
from pharmacy_mcp.infrastructure.storage.tw_graph import (
    _edges,
    connect,
    metadata,
    profile_exports,
)


def verify(folder, batch):
    for permit, item in batch.permits.items():
        combination = batch.version in {"tw-profile/16", "tw-profile/17"}
        pdf = item.section != "1.1"
        payload = (folder / (permit + (".pdf" if pdf else ".html"))).read_bytes()
        found = (
            extract_pdf(
                permit,
                payload,
                combination=combination,
                recheck=batch.version == "tw-profile/17",
            )
            if pdf
            else extract_formula(
                permit,
                payload,
                variant=isinstance(item, VariantFormula),
                combination=combination,
            )
        )
        if sha256(payload).hexdigest() != item.document_sha256 or found != (
            item.basis,
            item.mg_by_code,
        ):
            raise ValueError(f"Recheck formula for {permit}")
    print(len(batch.permits), "complete TFDA formulas")


def collect(folder, baseline, snapshots, extension=False):
    book, digest = load_profiles("20261214i" if extension else "20261214h")
    prior = json.loads(baseline.read_bytes())
    if prior["profile_sha256"] != digest:
        raise ValueError("Unexpected profile baseline")
    outputs = {}
    stops = {}
    with ExitStack() as stack:
        dbs = [stack.enter_context(closing(connect(p))) for p in snapshots]
        if metadata(dbs[0])["snapshot"] != prior["snapshot"]:
            raise ValueError("Expected original graph first")
        exports = [profile_exports(metadata(db)) for db in dbs]
        for gap in prior["gaps"]:
            if gap["stop_reasons"] != ["over_component_limit"]:
                continue
            permit = gap["permit"]
            records = [_edges(db, permit) for db in dbs]
            links = [
                u
                for e in records[0]["edges"]
                if e["source"] == 39
                for u in e["attributes"]["insert_urls"]
            ]
            if len(links) != 1:
                stops[permit] = "multiple_documents" if links else "no_insert_link"
                continue
            url = links[0]
            pdf = bool(
                re.fullmatch(
                    r"https://mcp\.fda\.gov\.tw/insert/pdfcasefile/i_[a-f0-9-]{36}\?c=2",
                    url,
                )
            )
            path = folder / (permit + (".pdf" if pdf else ".html"))
            if not path.exists():
                stops[permit] = "no_local_document"
                continue
            payload = path.read_bytes()
            rows = [e["attributes"] for e in records[0]["edges"] if e["source"] == 43]
            try:
                basis, amounts = (
                    extract_pdf(permit, payload, extended=extension)
                    if pdf
                    else extract_formula(permit, payload)
                )
            except ValueError as exc:
                stops[permit] = str(exc)
                continue
            forms = [
                e["attributes"]["劑型"]
                for e in records[0]["edges"]
                if e["source"] == 37
            ]
            if len(forms) != 1:
                stops[permit] = "source_or_form"
                continue
            if forms[0] not in FORMS[basis]:
                stops[permit] = "incompatible_form"
                continue
            item = Formula(
                form=forms[0],
                url=url,
                section="PDF p.1 成分" if pdf else "1.1",
                jurisdiction="TW",
                observed_at=datetime.fromtimestamp(path.stat().st_mtime, UTC),
                effective_on=None,
                document_sha256=sha256(payload).hexdigest(),
                rows_sha256=rows_digest(rows),
                basis=basis,
                mg_by_code=amounts,
            )
            for record in records:
                if reason := item.conflict(record):
                    stops[permit] = reason
                    break
                product = book.resolve(
                    {**record, "facts": [], "facts_truncated": False}
                )
                names = [c["ingredient"] for c in product["components"]]
                if (
                    product["mapping"] != "ambiguous"
                    or not all(names)
                    or len(set(names)) != len(rows)
                ):
                    raise ValueError(
                        "Expected previously unresolved distinct ingredients"
                    )
            else:
                outputs[permit] = item
    return FormulationBatch(
        version="tw-profile/13" if extension else "tw-profile/11",
        base_sha256=digest,
        exports=exports,
        permits=outputs,
    ), stops


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--extension", action="store_true", help="build v13 from v12")
    ap.add_argument(
        "--build", type=Path, nargs=4, metavar=("BASELINE", "R4", "CURRENT", "OUT")
    )
    args = ap.parse_args()
    if args.build:
        baseline, old, new, out = args.build
        batch, stops = collect(args.folder, baseline, [old, new], args.extension)
        verify(args.folder, batch)
        out.mkdir()
        (
            out
            / (
                "tw_profile_formulations_20261214b.json"
                if args.extension
                else "tw_profile_formulations_20261214.json"
            )
        ).write_text(batch.model_dump_json(indent=2) + "\n")
        (out / "stops.json").write_text(
            json.dumps(stops, ensure_ascii=False, indent=2) + "\n"
        )
    else:
        from tw_formulation_followup import verify_followup
        from tw_formulation_scans import verify_pages

        from pharmacy_mcp.domain.models.tw_formulation import PageBatch

        for suffix in (
            "",
            "b",
            "c",
            "d",
            "e",
            "f",
            "g",
            "h",
            "i",
            "j",
            "k",
            "l",
            "m",
            "n",
            "o",
            "p",
            "q",
            "r",
            "s",
            "t",
            "u",
        ):
            raw = (
                files("pharmacy_mcp")
                .joinpath(f"data/tw_profile_formulations_20261214{suffix}.json")
                .read_bytes()
            )
            if suffix == "u":
                from tw_formulation_liquids import verify_liquids

                from pharmacy_mcp.domain.models.tw_formulation import LiquidBatch

                verify_liquids(args.folder, LiquidBatch.model_validate_json(raw))
            elif suffix == "t":
                from tw_formulation_portions import verify_portions

                from pharmacy_mcp.domain.models.tw_formulation import PortionBatch

                verify_portions(args.folder, PortionBatch.model_validate_json(raw))
            elif suffix == "s":
                from tw_formulation_declarations import verify_declarations

                from pharmacy_mcp.domain.models.tw_formulation import PreparationBatch

                verify_declarations(
                    args.folder, PreparationBatch.model_validate_json(raw)
                )
            elif suffix == "r":
                from tw_formulation_preparations import verify_preparations

                from pharmacy_mcp.domain.models.tw_formulation import PreparationBatch

                verify_preparations(
                    args.folder, PreparationBatch.model_validate_json(raw)
                )
            elif suffix == "q":
                from tw_formulation_aluminum import verify_aluminum

                from pharmacy_mcp.domain.models.tw_formulation import AluminumBatch

                verify_aluminum(args.folder, AluminumBatch.model_validate_json(raw))
            elif suffix == "p":
                from tw_formulation_recheck import verify_recheck

                from pharmacy_mcp.domain.models.tw_formulation import ObservedBatch

                verify_recheck(args.folder, ObservedBatch.model_validate_json(raw))
            elif suffix == "o":
                from tw_formulation_names import verify_names

                from pharmacy_mcp.domain.models.tw_formulation import ProductNameBatch

                verify_names(args.folder, ProductNameBatch.model_validate_json(raw))
            elif suffix == "n":
                from tw_formulation_cough import verify_cough

                from pharmacy_mcp.domain.models.tw_formulation import CoughBatch

                verify_cough(args.folder, CoughBatch.model_validate_json(raw))
            elif suffix == "m":
                from tw_formulation_extract import verify_extract

                from pharmacy_mcp.domain.models.tw_formulation import ExtractBatch

                verify_extract(args.folder, ExtractBatch.model_validate_json(raw))
            elif suffix == "l":
                from tw_formulation_multi import verify_multi

                from pharmacy_mcp.domain.models.tw_formulation import MultiBatch

                verify_multi(args.folder, MultiBatch.model_validate_json(raw))
            elif suffix == "k":
                from tw_formulation_pdf import verify_pdf

                from pharmacy_mcp.domain.models.tw_formulation import PdfBatch

                verify_pdf(args.folder, PdfBatch.model_validate_json(raw))
            elif suffix == "j":
                from tw_formulation_embedded import rebuild

                if rebuild(args.folder) != FormulationBatch.model_validate_json(raw):
                    raise ValueError("Changed embedded image evidence")
                print("1 embedded TFDA formula")
            elif suffix == "i":
                from tw_formulation_html import verify_html

                from pharmacy_mcp.domain.models.tw_formulation import HtmlBatch

                verify_html(args.folder, HtmlBatch.model_validate_json(raw))
            elif suffix in ("g", "h"):
                verify_followup(args.folder, FormulationBatch.model_validate_json(raw))
            elif suffix == "f":
                verify_pages(args.folder, PageBatch.model_validate_json(raw))
            else:
                verify(args.folder, FormulationBatch.model_validate_json(raw))


if __name__ == "__main__":
    main()
