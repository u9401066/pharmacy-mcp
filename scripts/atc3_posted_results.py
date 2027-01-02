"""Replay arm-level outcomes from pinned public registry reports, without pair credit."""

import argparse
import json
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
R = runpy.run_path(str(ROOT / "scripts/atc3_registry_reports.py"))
read, sha = R["read"], R["sha"]


def by_id(items, field):
    result = {i[field]: i for i in items}
    if not result or len(result) != len(items):
        raise ValueError("Missing or duplicate result group")
    return result


def extract(row, names):
    """Use group IDs within one outcome. An OG ID has no cross-outcome meaning."""
    (denom,) = row["denoms"]
    (category,) = row["classes"]
    (cells,) = category["categories"]
    groups = by_id(row["groups"], "id")
    counts = by_id(denom["counts"], "groupId")
    values = by_id(cells["measurements"], "groupId")
    if (
        row["reportingStatus"] != "POSTED"
        or denom["units"] != "Participants"
        or groups.keys() != counts.keys()
        or groups.keys() != values.keys()
        or len(set(names)) != len(groups)
        or {g["title"] for g in groups.values()} != set(names)
    ):
        raise ValueError("Changed outcome population")
    arms = {}
    for group, item in groups.items():
        n = int(counts[group]["value"])
        if n < 1:
            raise ValueError("Empty outcome group")
        arms[item["title"]] = {
            "n": n,
            **{
                k: v
                for k, v in values[group].items()
                if k in ("value", "lowerLimit", "upperLimit", "spread")
            },
        }
    analyses = []
    for analysis in row.get("analyses", []):
        ids = analysis["groupIds"]
        if not ids or len(ids) != len(set(ids)) or not set(ids) <= groups.keys():
            raise ValueError("Unexpected analysis group")
        analyses.append(
            {
                "groups": [groups[g]["title"] for g in ids],
                **{
                    k: analysis[k]
                    for k in (
                        "paramType",
                        "paramValue",
                        "ciLowerLimit",
                        "ciUpperLimit",
                        "pValue",
                        "pValueComment",
                        "statisticalMethod",
                    )
                    if k in analysis
                },
            }
        )
    return {
        "endpoint": row["title"],
        "rank": row["type"],
        "time": row["timeFrame"],
        "measure": row["paramType"],
        "dispersion": row["dispersionType"],
        "unit": row["unitOfMeasure"],
        "arms": arms,
        "analyses": analyses,
    }


def build(cache):
    review = read(D / "u79-review.json")
    gate = read(D / "u79-preflight.json")
    result = []

    def trial(nct, pair, selections, summary, limitation, follow_up):
        item = review["registrations"][nct]
        path, log, url = R["registry_capture"](cache, "u79", nct, item["sha256"])
        data = read(path)
        if (
            data["protocolSection"]["designModule"]["designInfo"]["allocation"]
            != "RANDOMIZED"
        ):
            raise ValueError("Changed trial design")
        details = R["inspect_trial"](data, nct, item["references"])
        if any(v != item[k] for k, v in details.items()):
            raise ValueError("Changed registry version")
        outcomes = data["resultsSection"]["outcomeMeasuresModule"]["outcomeMeasures"]
        record = {
            "nct": nct,
            "pair": pair,
            "credit": False,
            "clinical_transfer": False,
            "status": "unresolved",
            "design": "randomized_parallel",
            "observed": log["observed"],
            "last_update": item["last_update"],
            "enrolled": item["registered"]["count"],
            "outcomes": [extract(outcomes[i], names) for i, names in selections],
            "summary": summary,
            "limitations": limitation,
            "next_step": follow_up,
            "sources": [
                {
                    "title": "ClinicalTrials.gov · " + nct,
                    "url": url,
                    "sha256": sha(path),
                }
            ],
        }
        result.append(record)
        return record

    ad = trial(
        "NCT05071612",
        ["atomoxetine hydrochloride", "trazodone hydrochloride"],
        [
            (
                1,
                [
                    "AD504 Combined Dose Arms",
                    "AD504 75/100mg",
                    "AD504 75/50mg",
                    "Placebo",
                ],
            ),
            (2, ["Atomoxetine 75mg", "Placebo"]),
        ],
        "睡眠呼吸中止試驗計畫書第 21 頁明列兩種鹽酸鹽。次要終點 AHI4 變化，AD504 兩組合併對安慰劑的最小平方法平均差為 −7.68 次/小時。",
        "76 人包含兩組各 38 人。單方另與安慰劑比較，兩項分析的安慰劑估計不同，不能相減或加總人數。PMID 37812772 第六段明列 AD504 另報，未提供本複方的結果。",
        "追 AD504 對原單方的直接比較、共同對照及獨立報告，不用 AD109 資料替代。",
    )
    doc = review["external"]["prot"]
    if sha(cache / "u79-prot.raw") != doc["sha256"]:
        raise ValueError("Changed AD504 protocol")
    xml = cache / "review/PMC10765395.xml"
    methods = runpy.run_path(str(ROOT / "scripts/atc3_method_leads.py"))
    article = methods["_article"](xml.read_bytes(), "37812772", "PMC10765395")
    prose = " ".join(article.findall("./body//p")[5].itertext())
    if "AD504" not in prose or "results will be reported separately" not in prose:
        raise ValueError("Check reporting scope")
    ad["sources"].extend(
        [
            {
                "title": "APC-005 v2.0 · p.21",
                "url": doc["request"],
                "sha256": doc["sha256"],
            },
            {
                "title": "PMID 37812772 · 僅核對報告範圍",
                "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC10765395/",
                "sha256": sha(xml),
            },
        ]
    )
    fus = trial(
        "NCT00718315",
        ["erlotinib", "fusidic acid"],
        [(0, ["Fisiogel", "Stiemicyn", "Verutex"])],
        "三組均口服 erlotinib，另用不同外用製劑。Verutex 組 67 人，30 日皮疹比例 73.1%。",
        "各組 P 值為相對 61% 門檻的單側檢定，不是組間比較。計畫組名 Eritex 與結果 Stiemicyn 不同。不能推定全身性 fusidic acid 作用。",
        "查 ML21450 原報告、外用製劑及各組對照定義。",
    )
    fus["outcomes"][0]["test_scope"] = "within_arm_against_61_percent"
    neo = trial(
        "NCT00945334",
        ["neomycin", "rifaximin"],
        [(0, ["Group 1", "Group 2"])],
        "兩組均給 neomycin。加安慰劑 16 人、加 rifaximin 15 人，便祕嚴重度量表平均值各 61.2、28.6 分。",
        "收案 37 人，分析 31 人。標題為療程後第一週，時間欄為一年。PMID 24788320 數值相符但登錄未明列連結。未核實 neomycin 鹽型。",
        "追試驗識別碼、六人差額、量測時點與製劑，勿推定硫酸鹽或協同作用。",
    )
    paper = gate["records"]["24788320"]
    if paper["holds"] or not paper["abstract_sha256"]:
        raise ValueError("Unavailable or held comparison")
    neo["sources"].append(
        {
            "title": "PMID 24788320 · 僅比對摘要",
            "url": "https://pubmed.ncbi.nlm.nih.gov/24788320/",
            "sha256": paper["abstract_sha256"],
        }
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    print(json.dumps(build(parser.parse_args().cache), ensure_ascii=False, indent=2))
