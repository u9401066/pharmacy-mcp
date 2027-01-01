"""Reconcile parallel-vaccine arms by group, visit and analysis population."""

import argparse
import json
import re
import runpy
from datetime import datetime
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
ROOT = M["ROOT"]
read = M["read"]
sha = M["sha"]


def require(check, message):
    if not check:
        raise ValueError(message)


def read_source(cache, key, url, mime, ledger):
    f = cache / (key + ".raw")
    meta = read(f.with_suffix(".log"))
    require(
        meta["request"] == url
        and meta["response"] == f"200 {url} {mime}"
        and meta["size"] == f.stat().st_size
        and meta["sha256"] == sha(f)
        and datetime.fromisoformat(meta["observed"]).utcoffset() is not None,
        "Changed source",
    )
    ledger[key] = meta
    return f.read_bytes()


def result(m, day, titles, population, kind):
    """Use a visit-specific denominator whenever the study has visit-level counts."""
    groups = {g["title"]: g["id"] for g in m["groups"]}
    require(
        len(groups) == len(m["groups"])
        and len(set(groups.values())) == len(groups)
        and set(titles) <= groups.keys(),
        "Unbound arm",
    )
    require(
        population in m["populationDescription"]
        and m["dispersionType"] == "95% Confidence Interval"
        and kind == m["paramType"]
        and "Rabies" in m["title"],
        "Wrong outcome",
    )
    (visit,) = [v for v in m["classes"] if v["title"] == day]
    # PPAS has missing samples. Do not substitute enrollment or overall PP counts.
    denoms = visit["denoms"] if population == "PPAS" else m["denoms"]
    (denom,) = denoms
    require(denom["units"] == "Participants", "Wrong denominator")
    (category,) = visit["categories"]
    out = {}
    for title in titles:
        group = groups[title]
        (count,) = [x for x in denom["counts"] if x["groupId"] == group]
        (estimate,) = [x for x in category["measurements"] if x["groupId"] == group]
        out[title] = {
            "n": int(count["value"]),
            "value": estimate["value"],
            "ci95": [estimate["lowerLimit"], estimate["upperLimit"]],
        }
    return out


def hrig(measures):
    rate, gmt = measures[1], measures[3]
    require(
        rate["type"] == gmt["type"] == "SECONDARY"
        and ">=0.5 IU/mL" in rate["title"]
        and gmt["unitOfMeasure"] == "IU/mL",
        "Wrong secondary endpoint",
    )
    titles = ["Group 1 VRVg-2+HRIG", "Group 4 VRVg-2"]
    out = {}
    for day in ["Day 14", "Day 28", "Day 42"]:
        a = result(rate, day, titles, "PPAS", "NUMBER")
        b = result(gmt, day, titles, "PPAS", "GEOMETRIC_MEAN")
        require(all(a[k]["n"] == b[k]["n"] for k in titles), "Check missing samples")
        out[day] = {"percent_ge_0_5": a, "gmt_iu_ml": b}
    return out


def travel(measures):
    gmc, rate = measures[3], measures[6]
    require(
        gmc["type"] == "PRIMARY"
        and gmc["unitOfMeasure"] == "IU/mL"
        and rate["type"] == "SECONDARY"
        and "≥ 0.5 IU/mL" in rate["title"],
        "Changed travel outcome",
    )
    (analysis,) = gmc["analyses"]
    require(
        analysis["testedNonInferiority"]
        and analysis["nonInferiorityComment"]
        == "GMC JE + Rab + MenACWY-CRM/GMC JE + Rab."
        and analysis["ciPctValue"] == "95"
        and "greater than 0.5" in analysis["groupDescription"],
        "Wrong contrast",
    )
    return {
        "pp_gmc_iu_ml": result(
            gmc,
            "Day 57 (Rabies)",
            ["JE+Rab+MenACWY-CRM197", "JE+Rabies"],
            "per-protocol",
            "GEOMETRIC_MEAN",
        ),
        "mitt_percent_ge_0_5": result(
            rate,
            "Day 57 (Rabies)",
            ["JE+Rabies+MenACWY-CRM197", "JE+Rabies"],
            "MITT",
            "NUMBER",
        ),
        "gmc_ratio_plus_over_without": {
            k: analysis[k]
            for k in ("statisticalMethod", "paramValue", "ciLowerLimit", "ciUpperLimit")
        },
        "lower_bound_must_exceed": "0.5",
    }


def reconcile(cache):
    ledger = {}
    path = ROOT / "s55-access.json"
    notes = read(path)
    receipts = ROOT / "s55-receipts.json"
    require(notes["receipts_sha256"] == sha(receipts), "Changed receipts")
    articles = {
        a["pmid"]: a for a in M["verified_articles"](read(receipts)["s55-rab-1"], cache)
    }
    old = read(ROOT / "s38-access.json")["followup"]["38478634"]
    preview = cache / "review/s55-full-38478634.json"
    require(
        sha(preview) == notes["studies"]["38478634"]["response_sha256"], "Wrong preview"
    )
    methods = " ".join(read(preview)["content"].split())
    require(
        "Each vaccine dose contained ≥2.5 IU inactivated rabies virus" in methods
        and "PVRV-NG2 (batch number S4497)" in methods
        and "intramuscular injection at 20 IU/kg" in methods,
        "Check study vaccine",
    )
    cdc = read_source(
        cache,
        "s55-acip",
        "https://www.cdc.gov/mmwr/preview/mmwrhtml/rr5703a1.htm",
        "text/html",
        ledger,
    )
    text = " ".join(re.sub("<[^>]+>", " ", cdc.decode("latin-1")).split())
    require(
        "PCECV" in text and "The virus is inactivated with betapropiolactone" in text,
        "Check PCECV type",
    )
    studies = {}
    for key, pid, nct in [
        ("s38-hrig", "38478634", "NCT03965962"),
        ("s55-NCT01466387", "24873986", "NCT01466387"),
    ]:
        data = json.loads(
            read_source(
                cache,
                key,
                "https://clinicaltrials.gov/api/v2/studies/" + nct,
                "application/json",
                ledger,
            )
        )
        p = data["protocolSection"]
        require(
            p["identificationModule"]["nctId"] == nct
            and nct in articles[pid]["abstract"]
            and pid in [r.get("pmid") for r in p["referencesModule"]["references"]],
            "Wrong registration",
        )
        measures = data["resultsSection"]["outcomeMeasuresModule"]["outcomeMeasures"]
        if pid == "38478634":
            require(
                old["sha256"] == ledger[key]["sha256"] and old["status"] == "held",
                "Wrong prior hold",
            )
            values = hrig(measures)
            limit = "PVRV-NG2 S4497，固定肌注五劑。第 0 日另加 HRIG 與否限次要描述，不能援用三組均有 HRIG 的主要不劣性。續查直接組間估計及感染結局。"
        else:
            require("PCECV" in articles[pid]["abstract"], "Missing vaccine class")
            values = travel(measures)
            limit = "成人，兩組均有日本腦炎及狂犬病疫苗。限 PCECV 類別，另追品牌、批號及途徑。排除黃熱病及傷寒組。"
        studies[pid] = {
            "trial": nct,
            "updated": p["statusModule"]["lastUpdatePostDateStruct"],
            "review": values,
            "limits": limit,
        }
    return {
        "scope": "study_readback_only",
        "clinical_transfer": False,
        "access_sha256": sha(path),
        "prior_sha256": sha(ROOT / "s38-access.json"),
        "sources": ledger,
        "studies": studies,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    print(
        json.dumps(reconcile(parser.parse_args().cache), indent=2, ensure_ascii=False)
    )
