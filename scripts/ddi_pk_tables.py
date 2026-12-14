"""Rebuild the frozen endpoint layer from local PMC and publisher captures."""

import argparse
import hashlib
import html
import json
import re
from pathlib import Path

SPRINGER = "https://link.springer.com/article/10.1007/s40262-021-01051-9"
REGISTRATION = "2017-004453-16"
ATTACHMENT = "40262_2021_1051_MOESM1_ESM.pdf"
BASE = "8c02953ae97b89237b7866ece6df8c168188c5dbc5a9b125dc1924bb7ca50c37"
OBSERVED = "2026-12-14"
TABLES = {"apixaban": 25, "edoxaban": 50, "rivaroxaban": 25}
AZOLES = {
    "itraconazole": (200, "twice"),
    "voriconazole": (400, "twice"),
    "fluconazole": (400, "once"),
    "ketoconazole": (400, "once"),
    "posaconazole": (300, "twice"),
    "isavuconazole": (200, "three times"),
}
ROWS = {
    "AUC∞ [ng/mL min]": ("auc_inf", "ng·min/mL"),
    "Cmax [pg/mL]": ("cmax", "pg/mL"),
    "CLrenal [mL/min]": ("renal_clearance", "mL/min"),
    "CLnonrenal [mL/min]": ("nonrenal_clearance", "mL/min"),
}


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", text)).split())


def require(text, *values):
    for v in values:
        if v not in text:
            raise ValueError(f"Source changed at {v}")


def table(text):
    (block,) = re.findall(r"<table\b.*?</table>", text, re.S)
    return [
        [clean(c) for c in re.findall(r"<t[hd]\b.*?</t[hd]>", r, re.S)]
        for r in re.findall(r"<tr\b.*?</tr>", block, re.S)
    ]


def capture(root, name, url):
    data = (root / name).read_bytes()
    return {
        "file": name,
        "url": url,
        "observed_on": OBSERVED,
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def article(root, pmcid, pmid, doi, published):
    source = capture(
        root, pmcid + ".html", f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/"
    )
    text = (root / source["file"]).read_text()
    for field, value in [("doi", doi), ("pmid", pmid), ("publication_date", published)]:
        require(text, f'name="citation_{field}" content="{value}"')
    require(text, source["url"])
    return {
        "pmid": pmid,
        "pmcid": pmcid,
        "doi": doi,
        "citation_date": published,
        "source": source,
    }, text


def cell(text):
    m = re.fullmatch(r"([\d.]+)(\*|ns)? \(([\d.]+)– *([\d.]+)\)", text)
    if not m:
        raise ValueError(text)
    mean, mark, lo, hi = m.groups()
    if not 0 < float(lo) <= float(mean) <= float(hi):
        raise ValueError(text)
    return {"geometric_mean": float(mean), "ci95": [float(lo), float(hi)]}, mark


def azoles(root):
    study, raw = article(
        root, "PMC8761715", "34273071", "10.1007/s40262-021-01051-9", "2021 Jul 17"
    )
    text = clean(raw)
    require(
        text,
        REGISTRATION,
        "Twelve healthy volunteers",
        "completed all study parts",
        "geometric mean (95% CI)",
        "administered 1 h before administration of the FXaI cocktail",
        "24 h dosing",
    )
    study.update(
        registration=REGISTRATION,
        design="randomised_crossover",
        population="healthy_volunteers",
        study_n=12,
    )
    result = []
    for i, (drug, dose) in enumerate(TABLES.items(), 1):
        section = raw.split(f'id="Tab{i}">')[1].split("</section>")[0]
        mirror = (root / f"Tab{i + 1}.html").read_text()
        caption = f"{drug} after a single oral {dose} µg dose"
        require(clean(section), caption, "12 healthy volunteers")
        require(clean(mirror), caption, study["doi"])
        header, *rows = table(section)
        if header != [drug.title(), "Baseline", *[z.title() for z in AZOLES]] or [
            header,
            *rows,
        ] != table(mirror):
            raise ValueError("PMC and Springer disagree")
        for col, (azole, (mg, freq)) in enumerate(AZOLES.items(), 2):
            require(text, f"{mg} mg {azole} {freq} daily")
            endpoints = []
            for label, (name, unit) in ROWS.items():
                (r,) = [r for r in rows if r[0] == label and len(r) == len(header)]
                control, ref = cell(r[1])
                exposed, sig = cell(r[col])
                if ref or not sig:
                    raise ValueError("Missing comparison marker")
                endpoints.append(
                    {
                        "endpoint": name,
                        "unit": unit,
                        "route": "oral",
                        "n": 12,
                        "control": control,
                        "exposed": exposed,
                        "significant_vs_baseline": sig == "*",
                    }
                )
            result.append(
                {
                    "pmid": study["pmid"],
                    "target": drug,
                    "coexposure": azole,
                    "locator": f"Table {i}",
                    "comparator": "baseline",
                    "publisher_table": f"Tab{i + 1}.html",
                    "conditions": {
                        "microdose_ug": dose,
                        "azole_dose_mg": mg,
                        "doses_per_24h": {"once": 1, "twice": 2, "three times": 3}[
                            freq
                        ],
                        "first_azole_lead_minutes": 60,
                        "fasting": True,
                    },
                    "endpoints": endpoints,
                    "stop": "僅限健康受試者的微劑量與短期暴露。組內顯著性不能用於藥間排名，勿外推治療劑量、出血或替代性。",
                }
            )
    return study, result


def digoxin(root):
    study, raw = article(
        root, "PMC1884337", "12848773", "10.1046/j.1365-2125.2003.01824.x", "2003 Jul"
    )
    text = clean(raw)
    require(
        text,
        "12 healthy men",
        "250 mg clarithromycin twice daily for 3 days",
        "30 min before digoxin",
        "2 h before digoxin",
        "intravenous study was stopped after the third participant",
        "thrombophlebitis",
        "Values calculated for 10 participants",
        "Values calculated for three participants",
        "Data are given as mean ± SD",
    )
    study.update(
        design="randomised_double_blind_crossover", population="healthy_men", study_n=12
    )
    header, *rows = table(raw.split('id="tbl1">')[1].split("</section>")[0])
    if header != [
        "Parameter",
        "Placebo",
        "Clarithromycin",
        "P-value",
        "95% CI (diff.)",
    ]:
        raise ValueError("Changed comparator")
    endpoints = []
    for label, name, unit, n, mark in [
        ("AUC(0,24) (µg L−1 h)", "auc_0_24", "µg·h/L", 12, ""),
        ("AUCiv(0,24) (µg L−1 h)", "auc_0_24", "µg·h/L", 3, "†"),
        ("ClR(0,24) (mL min−1)", "renal_clearance_0_24", "mL/min", 10, "*"),
        (
            "ClRng(0,24) (mL min−1)",
            "nonglomerular_renal_clearance_0_24",
            "mL/min",
            10,
            "*",
        ),
    ]:
        ((_, a, b, p, ci),) = [r for r in rows if r[0] == label]

        def stats(value, footnote):
            if not value.endswith(footnote):
                raise ValueError("Wrong denominator")
            mean, sd = value.removesuffix(footnote).split(" ± ")
            return {"mean": float(mean), "sd": float(sd)}

        iv = mark == "†"
        if (bool(p), bool(ci)) != (not iv, not iv):
            raise ValueError("Check IV uncertainty")
        endpoints.append(
            {
                "endpoint": name,
                "unit": unit,
                "route": "iv" if iv else "oral",
                "n": n,
                "clarithromycin_lead_minutes": 120 if iv else 30,
                "control": stats(a, mark),
                "exposed": stats(b, mark),
                "p_value": float(p) if p else None,
                "difference_ci95": [float(x) for x in ci.replace("−", "-").split(", ")]
                if ci
                else None,
            }
        )
    return study, {
        "pmid": study["pmid"],
        "target": "digoxin",
        "coexposure": "clarithromycin",
        "locator": "Methods, Table 1 and footnotes, Results",
        "comparator": "placebo",
        "conditions": {
            "clarithromycin_oral_mg": 250,
            "doses_per_day": 2,
            "days": 3,
            "digoxin_oral_mg": 0.75,
            "digoxin_iv_mg_per_kg": 0.01,
            "iv_subset_of_oral": True,
            "iv_stopped_early": "注射部位不良事件，靜脈部分於第 3 人後停止。",
        },
        "endpoints": endpoints,
        "stop": "靜脈子組僅 3 人且提前停止，未列差值信賴區間及 p 值。勿合併途徑或將總腎清除率與非腎絲球清除率混用。",
        "remaining": "與 PMID 12362931 的條件差異仍在，尚無法定量拆分腸道與腎臟作用。",
        "next_step": "核對對照研究的採樣、併用時序、尿液回收及個體配對值。",
    }


def rebuild(root):
    from pypdf import PdfReader

    study, rows = azoles(root)
    second, row = digoxin(root)
    rows.append(row)
    urls = {f"Tab{i}.html": f"{SPRINGER}/tables/{i}" for i in [2, 3, 4]}
    urls.update(
        {
            "pub.html": SPRINGER,
            "aws.pdf": f"https://pmc-oa-opendata.s3.amazonaws.com/PMC8761715.1/{ATTACHMENT}",
            "EU.html": f"https://www.clinicaltrialsregister.eu/ctr-search/trial/{REGISTRATION}/results",
            "crossref.json": "https://api.crossref.org/works/" + study["doi"],
        }
    )
    for f in ["pub.html", "PMC8761715.html"]:
        raw = (root / f).read_text()
        require(raw, ATTACHMENT)
        require(
            clean(raw),
            "itraconazole (AUC 1.52; Cmax 1.59-fold)",
            "isavuconazole (AUC 1.52; Cmax 1.59-fold)",
        )
    pdf = PdfReader(root / "aws.pdf")
    _, fig = pdf.pages
    require(
        " ".join(fig.extract_text().split()),
        "Supplemental figure 1",
        "individual exposure of ketoconazole",
    )
    require(
        (root / "EU.html").read_text(),
        "There are no public results for the specified EudraCT number",
    )
    meta = json.loads((root / "crossref.json").read_bytes())["message"]
    if (
        meta["DOI"] != study["doi"]
        or meta.get("relation")
        or meta.get("update-to")
        or meta.get("updated-by")
    ):
        raise ValueError("Review Crossref changes")
    (conflict,) = [
        r
        for r in rows
        if (r["target"], r["coexposure"]) == ("edoxaban", "itraconazole")
    ]
    conflict.update(
        discrepancy={
            "locator": "Results vs Table 2",
            "disputed_text_only": {"auc_inf_fold": 1.52, "cmax_fold": 1.59},
            "supplement": "補充圖 1 僅涉及 ketoconazole。",
            "registry": "本次登錄頁未公開結果。",
            "crossref": "該 DOI 本次回傳未列更正關聯，不能排除另有勘誤。",
        },
        remaining="正文的 AUC 與 Cmax 倍數亦出現在 isavuconazole 段落，無從確定原因。",
        next_step="需作者的估計方法、原始配對值或正式更正。",
    )
    conflict["stop"] += " AUC 與 Cmax 僅保留方向，禁採正文倍數或由表格反算。"
    return {
        "snapshot": BASE,
        "studies": [study, second],
        "sources": {k: capture(root, k, url) for k, url in urls.items()},
        "rows": rows,
    }


def encode(data):
    return (
        json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    ).encode()


def coverage(graph):
    """The denominator includes signals with no table and no successful resolution."""
    from pharmacy_mcp.domain.models.ddi import DDIFilters

    root = Path(__file__).resolve().parents[1] / "docs/architecture/audits"
    frozen = (root / "ddi-20261214-revisit-queue.json").read_bytes()
    queue = json.loads(frozen)
    if queue["snapshot"] != graph.snapshot or queue["counts"] != {
        "signal": 6,
        "endpoint": 8,
    }:
        raise ValueError("Changed queue")
    signals = []
    for question in queue["pending"]:
        if question["scope"] != "signal":
            continue
        a, b = question["pair"]
        page = graph.lookup(a, DDIFilters(partner=b), 50)
        if page["uncertainty"] != "unresolved" or not any(
            q["scope"] == "signal" for q in page["open_questions"]
        ):
            raise ValueError("Lost signal")
        rows = (page["pk_tables"] or {}).get("rows", [])
        signals.append(
            {
                "pair": [a, b],
                "tables": [r["pmid"] for r in rows],
                "remaining": rows[0]["remaining"] if rows else question["reason"],
                "next_step": rows[0]["next_step"] if rows else question["next_step"],
            }
        )
    rows = list(graph.pk_tables.rows.values())
    return {
        "snapshot": graph.snapshot,
        "queue_sha256": hashlib.sha256(frozen).hexdigest(),
        "pk_sha256": graph.pk_sha256,
        "pk_table_pairs_before": 0,
        "pk_table_pairs_after": len({(r["target"], r["coexposure"]) for r in rows}),
        "all_pairs": queue["pairs"],
        "endpoint_rows": sum(len(r["endpoints"]) for r in rows),
        "signals_with_table_before": 0,
        "signals_with_table_after": sum(bool(s["tables"]) for s in signals),
        "signals_open": len(signals),
        "signals": signals,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    data = encode(rebuild(args.directory))
    with args.output.open("xb") as out:
        out.write(data)
    print(hashlib.sha256(data).hexdigest())
