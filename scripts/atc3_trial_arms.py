"""Replay the trial, article and formulation checks without inferring a correction."""

import argparse
import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path


def compare_means(outcome, paper_means):
    """Match by registered group ID, never by array position or dose order."""
    if (
        outcome["paramType"] != "MEAN"
        or outcome["dispersionType"] != "Standard Deviation"
        or outcome["reportingStatus"] != "POSTED"
    ):
        raise ValueError("Expected posted mean and SD")
    (denom,) = outcome["denoms"]
    (block,) = outcome["classes"]
    (category,) = block["categories"]
    groups = {g["id"]: g["title"] for g in outcome["groups"]}
    if (
        len(groups) != 2
        or len(outcome["groups"]) != 2
        or set(groups.values()) != set(paper_means)
        or (len(paper_means) != 2)
        or (denom["units"] != "Participants")
    ):
        raise ValueError("Unexpected trial arms")

    def keyed(rows):
        by_id = {row["groupId"]: row for row in rows}
        if by_id.keys() != groups.keys() or len(rows) != len(groups):
            raise ValueError("Missing or duplicate group ID")
        return by_id

    counts = keyed(denom["counts"])
    means = keyed(category["measurements"])
    records = []
    for key, name in sorted(groups.items()):
        row = means[key]
        n = counts[key]["value"]
        nums = [
            Decimal(str(value))
            for value in (paper_means[name], row["value"], row["spread"])
        ]
        if (
            not isinstance(n, str)
            or not n.isdecimal()
            or int(n) < 1
            or any(not v.is_finite() or v < 0 for v in nums)
        ):
            raise ValueError("Invalid event summary")
        records.append(
            {
                "id": key,
                "arm": name,
                "registry_n": int(n),
                "registry_mean": row["value"],
                "registry_sd": row["spread"],
                "article_mean": paper_means[name],
            }
        )
    registry = [Decimal(r["registry_mean"]) for r in records]
    paper = [Decimal(r["article_mean"]) for r in records]
    status = (
        "same_values"
        if registry == paper
        else "reversed_values"
        if registry == paper[::-1]
        else "different_values"
    )
    return {"status": status, "arms": records}


def report(folder):
    sources = {}

    def load(name, url):
        path = folder / name
        raw = path.read_bytes()
        sources[name] = {
            "url": url,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "observed": datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(),
        }
        return raw

    nct = "NCT01673594"
    registry = json.loads(
        load("s47-" + nct + ".json", "https://clinicaltrials.gov/api/v2/studies/" + nct)
    )
    protocol = registry["protocolSection"]
    refs = protocol["referencesModule"]["references"]
    if protocol["identificationModule"]["nctId"] != nct or not {
        "28640990",
        "29617066",
    } <= {r.get("pmid") for r in refs}:
        raise ValueError("Unlinked trial or report")
    article = json.loads(
        load(
            "s47-full-28640990.json",
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC6438372/",
        )
    )
    ids = article["identifiers"]
    if (
        ids["pmid"] != "28640990"
        or ids["pmcid"] != "PMC6438372"
        or ids["doi"].lower() != "10.4088/jcp.16m11012"
        or (article["tool"] != "get_fulltext")
    ):
        raise ValueError("Unverified article")
    marker = "### Adverse Events"
    section = article["content"].split(marker)
    if (
        len(section) != 2
        or "mean number of AEs reported by those on naltrexone versus placebo (4.75 vs. 6.73; t = −1.37, df = 29, P = 0.18)"
        not in section[1].split("###")[0]
    ):
        raise ValueError("Recheck published groups, values and test")
    (outcome,) = [
        r
        for r in registry["resultsSection"]["outcomeMeasuresModule"]["outcomeMeasures"]
        if r["title"] == "Safety"
        and r["timeFrame"] == "6 Weeks"
        and (r["unitOfMeasure"] == "adverse events")
    ]
    comparison = compare_means(outcome, {"Naltrexone": "4.75", "Placebo": "6.73"})
    (drug,) = [
        r
        for r in protocol["armsInterventionsModule"]["interventions"]
        if r["name"] == "SODAS MPH"
    ]
    if drug["otherNames"] != ["Ritalin LA"] or set(drug["armGroupLabels"]) != {
        "Naltrexone",
        "Placebo",
    }:
        raise ValueError("Missing common long-acting formulation")
    index = json.loads(
        load(
            "s47-NDA021284.json",
            "https://api.fda.gov/drug/drugsfda.json?search=application_number:NDA021284",
        )
    )
    (nda,) = index["results"]
    url = "https://www.accessdata.fda.gov/drugsatfda_docs/label/2013/021284s023lbl.pdf"
    if (
        nda["application_number"] != "NDA021284"
        or not any(
            p["brand_name"] == "RITALIN LA"
            and p["dosage_form"] == "CAPSULE, EXTENDED RELEASE"
            and (
                [i["name"] for i in p["active_ingredients"]]
                == ["METHYLPHENIDATE HYDROCHLORIDE"]
            )
            for p in nda["products"]
        )
        or (
            not any(
                s["submission_status_date"] == "20131213"
                and d["type"] == "Label"
                and (d["url"].replace("http://", "https://") == url)
                for s in nda["submissions"]
                for d in s.get("application_docs", [])
            )
        )
    ):
        raise ValueError("Unlinked NDA or formulation")
    pdf = load("s47-021284s023lbl.pdf", url)
    if (
        hashlib.sha256(pdf).hexdigest()
        != "bde71d205f6460eaa826074cf6106040914857fee8f417c0ee9f0dbd8bb1c4f4"
    ):
        raise ValueError("Changed 2013 label")
    return {
        "scope": "source_discrepancy",
        "clinical_transfer": False,
        "credit": False,
        "trial": nct,
        "publication": "28640990",
        "related_reports": ["29617066"],
        "posted": protocol["statusModule"]["lastUpdatePostDateStruct"],
        "sources": sources,
        "endpoint": "Safety",
        "unit": "adverse events",
        "time_frame": "6 Weeks",
        "registry_location": "resultsSection.outcomeMeasuresModule",
        "article_location": "Adverse Events",
        "article_p": "0.18",
        "comparison": comparison,
        "formulation": {
            "brand": "Ritalin LA",
            "basis": "NDA021284, 2013-12-13, Description p. 1",
            "ingredient": "methylphenidate hydrochloride",
            "scope": "SODAS MPH only",
        },
        "limits": "兩篇屬同一登錄。只核實共同使用的長效製劑，未證明另一篇速放測試藥的鹽型。平均事件數不能當成患者比例或推定安全。",
        "next_step": "追查分組代碼、分析分母、原表及勘誤。未核定前不指定方向。",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = report(args.folder)
    with args.output.open("x", encoding="utf8") as out:
        print(json.dumps(data, ensure_ascii=False, indent=2), file=out)
    print(data["comparison"]["status"])


if __name__ == "__main__":
    main()
