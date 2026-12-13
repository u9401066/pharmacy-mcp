"""Rebuild the pinned US FDA Table 1 role edges from an operator's saved HTML."""

import argparse
import hashlib
import html
import json
import re
from pathlib import Path

URL = "https://www.fda.gov/drugs/drug-interactions-labeling/healthcare-professionals-fdas-examples-drugs-interact-cyp-enzymes-and-transporter-systems"
DIGEST = "4e410d8dbbbadf89361fe38ce8a1ece987b66079b3a1f948642fc27e9b2ccdce"
GRADES = ("strong", "moderate", "weak") * 2 + (
    "sensitive",
    "moderately_sensitive",
    None,
    None,
)
# These are restrictions on interpretation. Preserve the original note numbers.
NOTES = {
    1: "活性成分與前驅藥的運輸角色須分開。",
    2: "原藥不屬敏感受質。CYP2B6 參與活性代謝物生成。",
    3: "分類來自藥物遺傳學研究。",
    4: "分類基於每日 200 mg，較高劑量可能不同。",
    5: "限靜脈給藥研究。",
    6: "常與 ritonavir 合用，須分辨合併療法。",
    7: "對特定受質的作用可能更強。",
    8: "對部分 CYP3A 受質的作用可能更強。",
    9: "濃度、製備與用量影響強度。",
    10: "依據 PBPK 模擬。",
    11: "S 異構物的敏感度與 CYP2C19 表型有關。",
    12: "分類基於每日 200 mg，較高劑量誘導可能更強。",
    13: "限單次給藥。",
    14: "單方效應不可直接套用於合併抗病毒療法。",
    15: "高劑量 CYP1A2 誘導資料不適用於低劑量。",
    16: "誘導強度依單用劑量而異。",
    17: "靜脈給藥不適用此 P-gp 和 BCRP 抑制分類。",
    18: "製備方式影響效應。",
    19: "限 S-warfarin。",
    20: "對特定 CYP1A2 受質可能表現強抑制。",
    21: "敏感受質為活性代謝物 ACT-333679。",
}


def clean(cell: str) -> str:
    return " ".join(
        html.unescape(
            re.sub(r"<[^>]+>", "", re.sub(r"<sup>.*?</sup>", "", cell))
        ).split()
    )


def build(page: str) -> dict[str, object]:
    match = re.search(r'<table[^>]*summary="Table 1\.".*?</table>', page, re.S)
    if not match or hashlib.sha256(match[0].encode()).hexdigest() != DIGEST:
        raise ValueError(
            "FDA table changed. Review headers, footnotes and exceptions before importing."
        )
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", match[0], re.S)[1:]
    edges = []
    for n, row in enumerate(rows, 1):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        if len(cells) != 11:
            raise ValueError(f"Unexpected cell count at row {n}")
        drug = clean(cells[0]).casefold().replace("’", "'")
        for column, cell in enumerate(cells[1:], 1):
            if not clean(cell):
                continue
            if drug == "bupropion" and column == 7:
                continue  # Footnote 2 explicitly contradicts a parent sensitive-substrate edge.
            refs = sorted(
                {
                    int(i)
                    for s in re.findall(r"<sup>(.*?)</sup>", cells[0] + cell)
                    for i in re.findall(r"\d+", s)
                }
            )
            role = (
                "inhibitor"
                if column <= 3 or column == 9
                else "inducer"
                if column <= 6
                else "substrate"
            )
            pathways = re.findall(
                r"1A2|2B6|2C(?:8|9|19)|2D6|3A|BCRP|P-gp|MATE1|MATE2-K|OATP1B[13]?|OAT[13]|OCT2",
                clean(cell),
            )
            if not pathways:
                raise ValueError(f"Unmapped cell {n}, {column}")
            for pathway in pathways:
                if column <= 8:
                    pathway = "CYP" + pathway
                notes = [a for a in refs if a != 20 or pathway == "CYP1A2"]
                entity = {"selexipag": "ACT-333679", "warfarin": "S-warfarin"}.get(
                    drug, drug
                )
                edges.append(
                    {
                        "row": n,
                        "column": column + 1,
                        "drug": drug,
                        "entity": entity,
                        "role": role,
                        "pathway": pathway,
                        "grade": GRADES[column - 1],
                        "notes": notes,
                    }
                )
    return {
        "url": URL,
        "version": "2026-05-29",
        "table_sha256": DIGEST,
        "rows": len(rows),
        "notes": NOTES,
        "excluded": [{"row": 24, "column": 8, "note": 2}],
        "edges": edges,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    payload = build(args.page.read_text(encoding="utf-8"))
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
