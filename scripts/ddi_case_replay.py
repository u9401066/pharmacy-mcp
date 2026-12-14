"""Verify a published signal and replay its DOI, pair and Taiwan product routes."""

import argparse
import asyncio
import json
import subprocess
from hashlib import sha256
from pathlib import Path

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.config import settings
from pharmacy_mcp.domain.models.ddi import DDIFilters
from pharmacy_mcp.infrastructure.providers.ddi import load_graph

DOI = "10.18773/austprescr.2012.040"
PERMIT = "衛署藥製字第043151號"
PAIR = ("simvastatin", "voriconazole")


def verify_capture(directory, signal):
    raw = {}
    for name, filename in (
        ("html", "aust.html"),
        ("pdf", "aust.pdf"),
        ("metadata", "crossref.json"),
    ):
        raw[name] = (directory / filename).read_bytes()
        if sha256(raw[name]).hexdigest() != signal[name]["sha256"]:
            raise ValueError("Source drift " + name)
    meta = json.loads(raw["metadata"])["message"]
    html = raw["html"].decode()
    case = html.partition('data-hash="case"')[2].partition("</section>")[0]
    pdf = subprocess.run(
        ["pdftotext", "-layout", "-", "-"],
        input=raw["pdf"],
        stdout=subprocess.PIPE,
        check=True,
    ).stdout.decode()
    page = pdf.partition(signal["title"])[2].partition("\f")[0]
    if (
        meta["DOI"] != signal["doi"]
        or meta["title"] != ["Drug interactions: " + signal["title"]]
        or meta["published"]["date-parts"] != [[2012, 6, 1]]
        or meta["container-title"] != [signal["journal"]]
        or (meta["volume"], meta["issue"], meta["page"]) != ("35", "3", "88-89")
        or any(
            f'content="{value}" name="citation_{key}"' not in html
            for key, value in (
                ("title", signal["title"]),
                ("doi", signal["doi"]),
                ("pdf_url", signal["pdf"]["url"]),
            )
        )
        or any(
            word not in text
            for text in (case, page)
            for word in (
                "rhabdomyolysis was suspected",
                "oral voriconazole",
                "simvastatin",
                "Both drugs were ceased",
                "23 200 U/L",
            )
        )
        or "88 " not in page
        or "known inhibitor" not in page
        or "cytochrome P450 3A4" not in page
    ):
        raise ValueError("Publication or signal mismatch")


async def replay():
    harness = PharmacyHarness()
    previous = load_graph("20261214-warfarin-trials")
    old = previous.lookup(PAIR[0], DDIFilters(partner=PAIR[1]), 10)
    if old["case_reports"] or old["research"] or len(old["claims"]) != 1:
        raise ValueError("Unexpected historical evidence")
    output = {}
    for query, provider, context in (
        (DOI, "ddi-evidence", {"system": "doi"}),
        (PAIR[0], "ddi-evidence", {"partner": PAIR[1]}),
        (PAIR[1], "ddi-evidence", {"partner": PAIR[0]}),
        (PERMIT, "tw-profile", {"interactor": PAIR[1]}),
    ):
        answer = await harness.query(query, sources=[provider], context=context)
        data = answer.data["provider_results"][provider]
        result = data
        if provider == "tw-profile":
            (entry,) = data["ddi"]
            if entry["query"] != PAIR[0]:
                raise ValueError("Unexpected permit mapping")
            result = entry["result"]
            output.update(
                profile_sha256=data["profile_sha256"], snapshot=data["snapshot"]
            )
        (report,) = result["case_reports"]
        (question,) = result["open_questions"]
        cited = {(source.uri, source.version) for source in answer.sources}
        if (
            report["doi"] != DOI
            or result["research"]
            or result["resolution"] != "reported"
            or question["scope"] != "endpoint"
            or question["case_updates"][0]["doi"] != DOI
            or report["stop"] not in answer.warnings
            or any(
                (report[k]["url"], report[k]["sha256"]) not in cited
                for k in ("html", "pdf", "metadata")
            )
            or (
                query == DOI
                and result["doi_match"] != {"doi": DOI, "pmids": [], "case_dois": [DOI]}
            )
        ):
            raise ValueError("Changed signal scope or missing citation")
        output[query] = {
            "status": answer.status.value,
            "context": context,
            "signal": report["doi"],
            "scope": question["scope"],
        }
    output.update(
        previous_signals=0,
        current_signals=1,
        case_sha256=result["case_sha256"],
        graph=result["snapshot"],
        remaining=report["remaining"],
        next_step=report["next_step"],
    )
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--captures", type=Path)
    args = parser.parse_args()
    settings.tw_graph_path = str(args.database.resolve())
    if args.captures:
        (signal,) = load_graph().lookup(DOI, DDIFilters(system="doi"), 10)[
            "case_reports"
        ]
        verify_capture(args.captures, signal)
    receipt = asyncio.run(replay())
    with args.output.open("x") as out:
        json.dump(receipt, out, sort_keys=True, ensure_ascii=False, indent=2)
        out.write("\n")
