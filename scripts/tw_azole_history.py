"""Reconstruct the four stopped v80 azole records from local TFDA captures."""

import argparse
import json
import re
from datetime import UTC, date, datetime
from hashlib import sha256
from pathlib import Path
from subprocess import run

from tw_formulation_html import visible
from tw_history_inventory import MAX, captures
from tw_insert_history import pair
from tw_small_products import extract

from pharmacy_mcp.domain.models.tw_formulation import rows_digest
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs

SNAPSHOT = "824cb66134a8e8fa4a614faa4b79fe3b8646cdf78adea113552355115a43f0c3"
VFEND = "衛署藥輸字第023648號"
SANDOZ = "衛部藥輸字第026698號"
OTHER = "衛部藥輸字第026308號"
CAPSULE = "衛署藥製字第050204號"
TYFEND = "衛署藥製字第050185號"
COHORT = {VFEND, SANDOZ, CAPSULE, TYFEND}
VIAL = "每一小瓶輸注溶液用凍晶粉末中含有200毫克的voriconazole"


def updates(body, links):
    """Bind each date to its own row URL. A page update is not an effective date."""
    section = (
        body.decode("utf-8-sig")
        .split('data_popup="popup-history">')[1]
        .split('data-popup_close="popup-history"')[0]
    )
    result = []
    for row in re.findall("<tr>(.*?)</tr>", section, re.S):
        if 'data-label="仿單更新時間"' not in row:
            continue
        dates = re.findall(
            '<td data-label="仿單更新時間">\\s*(\\d{3})/(\\d{2})/(\\d{2})\\s*</td>', row
        )
        urls = re.findall('href="([^"]+)"', row)
        if len(dates) != 1 or len(urls) != 1:
            raise ValueError("Ambiguous history row")
        year, month, day = map(int, dates[0])
        result.append(
            (
                "https://mcp.fda.gov.tw" + urls[0],
                date(year + 1911, month, day).isoformat(),
            )
        )
    if [url for url, _ in result] != [
        r["url"] for r in links if not r["filename"]
    ] or len(dict(result)) != len(result):
        raise ValueError("Unbound update dates")
    return dict(result)


def html_fields(permit, raw):
    active = extract(permit, raw)
    html = raw.decode("utf-8-sig")
    text = visible(html)
    if (
        active.count(VIAL) != 1
        or active.count("每一小瓶") != 1
        or html.count('data-label="成分代碼"') != 1
        or (text.count("主成分0812204300VORICONAZOLE211.300000MG") != 1)
    ):
        raise ValueError("Changed vial amounts or code")
    versions = re.findall("(?:版本|版次)[:：]?(CDS\\d{8}-\\d+|TWI-\\d{6})", text)
    if len(versions) > 1:
        raise ValueError("Ambiguous version")
    return {
        "locator": "1.1",
        "version_token": versions[0] if versions else None,
        "section_sha256": sha256(active.encode()).hexdigest(),
        "label_vial_mg": "200",
        "displayed_table_mg": "211.3",
    }


def historical_pdf(permit, raw):
    if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-1024:]:
        raise ValueError("Invalid PDF")
    text = run(
        ["pdftotext", "-layout", "-f", "1", "-l", "1", "-", "-"],
        input=raw,
        capture_output=True,
        timeout=20,
        check=True,
    ).stdout.decode()
    page = "".join(text.split())
    printed = re.findall("衛[部署]藥[製輸]字第[0-9]+號", page)
    expected = {
        VFEND: ["衛署藥輸字第023647號", "衛署藥輸字第023646號", VFEND],
        SANDOZ: [OTHER],
    }
    if printed != expected[permit] or page.count(VIAL) != 1:
        raise ValueError("Review historical PDF identity")
    return {
        "locator": "PDF p.1",
        "printed_permits": printed,
        "identity": "shared_insert" if permit in printed else "different_permit",
        "usable_for_mapping": False,
    }


def paired(folder, name, url):
    observations, bodies = captures(folder, name, url, False)
    if not bodies:
        raise ValueError(f"Missing separate captures for {name}")
    return (observations, bodies)


def vial(folder, permit, url):
    slug = permit[-7:-1]
    obs, bodies = paired(folder, f"{slug}-0.html", url)
    links = pair(permit, *bodies)["links"]
    if [bool(r["filename"]) for r in links] != [False] * 5 + [True]:
        raise ValueError("Changed historical inventory")
    dates = updates(bodies[0], links)
    if dates != updates(bodies[1], links):
        raise ValueError("Changed historical dates")
    result = []
    for i, ref in enumerate([{"url": url, "filename": None}, *links]):
        pdf = bool(ref["filename"])
        if i:
            ext = "pdf" if pdf else "html"
            obs, bodies = paired(folder, f"{slug}-h{i - 1}.{ext}", ref["url"])
        if pdf:
            if bodies[0] != bodies[1]:
                raise ValueError("Changed historical PDF")
            fields = historical_pdf(permit, bodies[0])
        else:
            fields = html_fields(permit, bodies[0])
            if fields != html_fields(permit, bodies[1]):
                raise ValueError("Changed section or version")
        result.append(
            {
                **ref,
                "kind": "historical" if i else "current",
                "listed_update": dates.get(ref["url"]),
                "observations": obs,
                **fields,
            }
        )
    return result


def rechecks(folder, permit, stop):
    result = []
    for i, doc in enumerate(stop.documents):
        f = folder / f"first-{permit[-7:-1]}-{i}.pdf"
        if f.is_symlink() or not f.is_file() or (not 0 < f.stat().st_size <= MAX):
            raise ValueError("Invalid PDF path")
        digest = sha256(f.read_bytes()).hexdigest()
        at = datetime.fromtimestamp(f.stat().st_mtime, UTC)
        if digest != doc.document_sha256 or at <= doc.observed_at:
            raise ValueError("Missing later matching PDF")
        result.append(
            {
                "kind": "current",
                "url": doc.url,
                "printed_permits": [doc.printed_permit],
                "locator": doc.locator,
                "observations": [
                    {
                        "capture": "original",
                        "at": doc.observed_at.isoformat(),
                        "sha256": digest,
                    },
                    {"capture": "first", "at": at.isoformat(), "sha256": digest},
                ],
            }
        )
    return result


# One visually inspected panel per stopped permit. Do not transfer annotations
# between revisions, even when a later PDF has the same URL or product title.
PANELS = {
    CAPSULE: (
        3,
        "a0e1b8e7d913d7facfe03eec6afa45e75b0247a9b6c57988e07a677e97920406",
        "p.1 安去黴標籤右側成分及許可證號",
        "itraconazole",
        "capsule",
        "100",
    ),
    TYFEND: (
        0,
        "98ce4b394f95126f3ea4688e60880b37815b597a6515a31e295263a2cd60e8e1",
        "p.1 提克黴外盒右側成份、中央條碼上方 050185，另有 G-10630 字樣",
        "voriconazole",
        "vial",
        "200",
    ),
    VFEND: (
        0,
        "910cd03c0a4cb0fd7aff652d756600333dc3c96f04f618d099d51c824c0ee3e0",
        "p.1 上圖 VFEND 200 mg 及 1 vial、下圖右側證號",
        "voriconazole",
        "vial",
        "200",
    ),
    SANDOZ: (
        2,
        "813015b01eba22a2b247adbddbca078153e27cdd6bc0983f1130bdaa0ee57e67",
        "p.1 歐癬平外盒正面每小瓶含量及右側證號",
        "voriconazole",
        "vial",
        "200",
    ),
}


def panel(folder, permit, record):
    position, pin, locator, ingredient, basis, mg = PANELS[permit]
    (source,) = [e["attributes"] for e in record["edges"] if e["source"] == 39]
    url = source["box_urls"][position]
    index = len(source["insert_urls"]) + position
    observations, bodies = paired(folder, f"{permit[-7:-1]}-{index}.pdf", url)
    if bodies[0] != bodies[1] or sha256(bodies[0]).hexdigest() != pin:
        raise ValueError("Review changed packaging image")
    return {
        "kind": "package_panel",
        "url": url,
        "locator": locator,
        "observations": observations,
        "transcription": "agent_visual_unreviewed",
        "permit_digits": permit[-7:-1],
        "ingredient": ingredient,
        "basis": basis,
        "displayed_mg": mg,
        "effective_on": None,
        "usable_for_mapping": False,
    }


def registry(record):
    def one(source, keys):
        values = [
            {k: e["attributes"][k] for k in keys}
            for e in record["edges"]
            if e["source"] == source
        ]
        if not values or any(v != values[0] for v in values):
            raise ValueError("Missing or conflicting registry identity")
        return values[0]

    return {
        **one(36, ["中文品名", "劑型", "異動日期", "註銷日期", "註銷理由"]),
        **one(43, ["處方標示", "成分代碼", "成分名稱", "含量", "含量單位"]),
    }


def build(db, folder):
    book, _ = load_profiles("20261214aw")
    permits = COHORT | {OTHER, "衛署藥製字第046283號"}
    info, records = profile_inputs(db, sorted(permits))
    if (
        info["snapshot"] != SNAPSHOT
        or {r["permit"] for r in records} != permits
        or any(r["edges_truncated"] for r in records)
    ):
        raise ValueError("Unbound azole cohort")
    result = {}
    index = {r["permit"]: r for r in records}
    for permit in sorted(COHORT):
        stop = book.unit_stops[permit]
        if not stop.matches(index[permit]):
            raise ValueError("Changed stopped prescription or insert list")
        is_vial = permit in {VFEND, SANDOZ}
        docs = (
            vial(folder, permit, stop.documents[0].url)
            if is_vial
            else rechecks(folder, permit, stop)
        )
        others = {
            p for d in docs for p in d.get("printed_permits", []) if p not in COHORT
        }
        other = {p: registry(index[p]) for p in sorted(others) if p in index}
        note = (
            "歷史頁附帶的處方表可能顯示目前登記，不能回推當時核准裝量。更新日不代表生效日。"
            if is_vial
            else "重取檔案與原件相同，不能據此選版或拼接不同證號。"
        )
        if permit == SANDOZ:
            note += "歷史 PDF 首頁印 026308，登記為已註銷的 50 mg 膜衣錠，與本證凍晶注射劑不符。須查 TFDA 更正或核准原件。"
        if permit == CAPSULE:
            note += "同證標籤另見每膠囊 itraconazole 100 mg，仍缺同證核准仿單正面。"
        note += "包裝影像僅為未覆核的獨立觀測，不能用於選版或解釋裝量。"
        result[permit] = {
            "stop_sha256": rows_digest([stop.public_record()]),
            "reason": stop.reason,
            "registry": registry(index[permit]),
            "other_registrations": other,
            "documents": docs,
            "package_panel": panel(folder, permit, index[permit]),
            "limitation": note,
            "next_step": stop.next_step,
        }
    return {
        "version": "tw-azole-history/1",
        "snapshot": SNAPSHOT,
        "jurisdiction": "TW",
        "effective_on": None,
        "review": "unreviewed",
        "permits": result,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path)
    parser.add_argument("captures", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = build(args.db, args.captures)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
