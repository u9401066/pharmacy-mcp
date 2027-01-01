"""Replay a TFDA insert history against digest-bound page readings."""

import argparse
import json
import re
import runpy
from pathlib import Path
from urllib.parse import quote

M = runpy.run_path(str(Path(__file__).with_name("atc3_identity.py")))
D, sha = M["ROOT"], M["sha"]
PERMIT = "衛署藥製字第037622號"


def electronic(html):
    """Require both fields. Never silently fall back to the adjacent empty cell."""
    text = " ".join(re.sub("<[^>]+>", " ", html).split())
    body = re.findall(
        r"1\.1 有效成分及含量 Each gm Contains ： Clindamycin Phosphate (\d+(?:\.\d+)?) mg \(eq\.to Clindamycin Base (\d+(?:\.\d+)?) mg\)",
        text,
    )
    table = re.findall(
        r'<td data-label="成分代碼">0812000230</td>\s*<td data-label="成分名稱">CLINDAMYCIN PHOSPHATE</td>\s*<td data-label="含量描述">(\d+(?:\.\d+)?)</td>\s*<td data-label="含量"></td>\s*<td data-label="單位">MG</td>',
        html,
    )
    if (
        PERMIT not in text
        or text.count("EACH GM CONTAINS:") != 1
        or len(body) != 1
        or len(table) != 1
    ):
        raise ValueError("Unresolved strength fields")
    return {
        "section_1_1_mg_per_g": body[0][0],
        "base_equivalent_mg_per_g": body[0][1],
        "table_description_mg_per_g": table[0],
        "table_amount": None,
    }


def page_reading(pages, digest):
    if digest not in pages:
        raise ValueError("New PDF requires page review")
    return pages[digest]


def history(cache, tfda):
    basis = D / "s65-strength.json"
    item = json.loads(basis.read_text())["records"]["D10A-1"]
    parent = cache / "s59labels/D10A-1-1.raw"
    if item["permit"] != PERMIT or sha(parent) != item["insert"]["sha256"]:
        raise ValueError("Different TFDA parent")
    links = re.findall(
        r'href="(/(?:im_detail_1/'
        + PERMIT
        + r'\?item=\d+|insert/(?:pdfcasefile/i_|lablefiles/)[a-zA-Z0-9_?=-]+))">([^<>]*)</a>',
        parent.read_text(),
    )
    path = D / "s67-pages.json"
    pages = json.loads(path.read_text())
    if len(links) != 18 or len(pages) != 16:
        raise ValueError("Changed attachment count")
    table = tfda / "tfda-39.csv"
    (row,) = [r for r in M["rows"](table, 39) if r["許可證字號"] == PERMIT]
    docs = []
    folder = cache / "s67history"
    for i, (uri, title) in enumerate(links):
        raw = folder / f"{i}.raw"
        receipt = json.loads((folder / f"{i}.json").read_text())
        url = "https://mcp.fda.gov.tw" + quote(uri, safe="/?=")
        digest = sha(raw)
        if (
            receipt["request"] != url
            or receipt["title"] != title
            or receipt["index"] != i
            or receipt["exit"]
            or not receipt["response"].startswith("200 ")
            or receipt["sha256"] != digest
            or receipt["size"] != raw.stat().st_size
        ):
            raise ValueError("Source receipt mismatch")
        kind = (
            "electronic"
            if uri.startswith("/im_detail_1/")
            else ("label" if "/lablefiles/" in uri else "insert")
        )
        if kind == "electronic":
            fields = electronic(raw.read_text())
        else:
            if not raw.read_bytes().startswith(b"%PDF-"):
                raise ValueError("Expected PDF")
            fields = page_reading(pages, digest)
        docs.append(
            dict(
                kind=kind,
                url=url,
                title=title,
                observed=receipt["observed"],
                sha256=digest,
                size=receipt["size"],
                **fields,
            )
        )
    labels = {r["url"] for r in docs if r["kind"] == "label"}
    if (
        len({r["sha256"] for r in docs}) != len(docs)
        or labels != set(row["外盒圖檔連結"].split(";"))
        or item["insert"]["source"] != row["仿單圖檔連結"]
    ):
        raise ValueError("Attachment inventory mismatch")
    return {
        "scope": "strength_history_only",
        "jurisdiction": "TW",
        "permit": PERMIT,
        "code": item["code"],
        "effective_date": None,
        "credit": False,
        "clinical_transfer": False,
        "allow_conversion": False,
        "inputs": {p.name: sha(p) for p in (basis, path, table, parent)},
        "status": "source_difference",
        "next_step": "請核對主管機關核定版與更正紀錄。廠商上傳檔名不證明生效日期，不能以多數決推定正確含量。",
        "documents": docs,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("tfda", type=Path)
    args = parser.parse_args()
    print(json.dumps(history(args.cache, args.tfda), ensure_ascii=False, indent=2))
