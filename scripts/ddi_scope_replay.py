"""Replay exact pairs, a Taiwan permit and optional source captures."""

import argparse
import asyncio
import json
import re
import subprocess
from hashlib import sha256
from pathlib import Path

from ddi_pk_tables import article, clean, require, table

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.config import settings
from pharmacy_mcp.infrastructure.providers.ddi import load_graph


def verify_table(raw, row):
    drug = row["pair"][1]
    name = drug.title()
    tables = re.findall(r"<table\b.*?</table>", raw, re.S)
    n = row["table"]
    summary, model = map(table, tables[n - 2 : n])
    require(
        str(summary),
        name + " alone (day 1, n = 10)",
        name + f" + boceprevir (day {row['with_day']}, n = {row['completed']})",
    )
    start, end = row["boceprevir_days_inclusive"]
    require(
        clean(raw),
        f"days {start} to {end} (Fig. 1)",
        f"{drug} (40 mg)",
        "800 mg three times daily",
        "7 to 10 days",
    )
    for offset, key, endpoint in [(1, "cmax", "Cmax"), (3, "auc_inf", "AUCinf")]:
        treated, alone = model[offset : offset + 2]
        require(
            str(treated), endpoint + " (", name + " + boceprevir vs " + drug + " alone"
        )
        values = row[key]
        if "n" in model[0]:
            counts = [int(alone[-2]), int(treated[-5])]
        else:
            require(
                clean(raw.split(tables[n - 1])[1][:1400]),
                "Ten subjects were included in the study.",
            )
            counts = [10, 10]
        if (
            alone[0] != name + " alone"
            or counts != [values["n_alone"], values["n_with"]]
            or [float(alone[-1]), float(treated[-4]), float(treated[-2])]
            != [
                values["ls_geometric_mean_alone"],
                values["ls_geometric_mean_with"],
                values["gmr"],
            ]
            or list(map(float, treated[-1].split("–"))) != values["ci90"]
        ):
            raise ValueError("Check endpoint denominators and ratios")


def verify(directory, scope):
    pages = {}
    for name, ref in scope.sources.items():
        b = (directory / ref["file"]).read_bytes()
        if sha256(b).hexdigest() != ref["sha256"]:
            raise ValueError("Source drift " + name)
        if ref["file"].endswith(".pdf"):
            text = subprocess.run(
                ["pdftotext", "-layout", "-", "-"],
                input=b,
                stdout=subprocess.PIPE,
                check=True,
            ).stdout.decode()
            pages[name] = [" ".join(t.split()) for t in text.split("\f")]
    require(
        pages["assessment"][34],
        "committed to further",
        "methadone, simvastatin, atorvastatin",
    )
    require(
        pages["variation"][13],
        "II/0005",
        "21/06/2012",
        "31/07/2012",
        "P08124",
        "atorvastatin and pravastatin",
    )
    require(
        pages["variation"][14],
        "new contraindication",
        "Victrelis with simvastatin and lovastatin",
    )
    require(pages["victrelis"][4], "Contraindications", "simvastatin, lovastatin")
    require(pages["victrelis"][8], "indicated with *")
    require(pages["eliquis"][9], "St. John’s Wort) may lead to a ~50%")
    require(
        pages["eliquis"][10],
        "with rifampicin",
        "54% and 42% decrease in mean apixaban AUC and Cmax",
        "St. John’s Wort) may also lead",
    )
    _, raw = article(
        directory, "PMC3716144", "23529734", "10.1128/AAC.02347-12", "2013 Jun"
    )
    for row in scope.rows.values():
        if row["basis"] == "trial_table":
            drug = row["pair"][1]
            label = row["label_increase_percent"]
            require(
                pages["victrelis"][13],
                drug.title() + "*",
                f"{drug} AUC ↑ {label['auc']}%",
                f"{drug} Cmax ↑ {label['cmax']}%",
            )
            verify_table(raw, row)


async def replay(scope):
    harness = PharmacyHarness()
    output = []
    for row in scope.rows.values():
        a, b = row["pair"]
        routes = [
            (a, "ddi-evidence", {"partner": b}),
            (b, "ddi-evidence", {"partner": a}),
        ]
        if b == "simvastatin":
            routes.append(("衛署藥製字第043151號", "tw-profile", {"interactor": a}))
        for q, provider, ctx in routes:
            answer = await harness.query(q, sources=[provider], context=ctx)
            result = answer.data["provider_results"][provider]
            if provider == "tw-profile":
                (entry,) = result["ddi"]
                result = entry["result"]
            data = result["endpoint_scope"]
            cited = {(s.uri, s.version) for s in answer.sources}
            if (
                data["rows"] != [row]
                or set(data["sources"]) != set(row["sources"])
                or any(
                    (s["url"], s["sha256"]) not in cited
                    for s in data["sources"].values()
                )
                or row["stop"] not in answer.warnings
                or set(result["research"])
                != ({row["pmid"]} if row.get("pmid") else set())
                or (
                    "next_step" in row
                    and result["open_questions"][0]["scope_update"]["next_step"]
                    != row["next_step"]
                )
            ):
                raise ValueError("Endpoint scope drift " + q)
            output.append(
                {
                    "query": q,
                    "context": ctx,
                    "basis": row["basis"],
                    "pmids": sorted(result["research"]),
                    "status": answer.status.value,
                }
            )
    return {"graph": load_graph().snapshot, "scope": scope.sha256, "routes": output}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--captures", type=Path)
    args = parser.parse_args()
    settings.tw_graph_path = str(args.database.resolve())
    scope = load_graph().scope
    if args.captures:
        verify(args.captures, scope)
    result = asyncio.run(replay(scope))
    with args.output.open("x") as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
        out.write("\n")
