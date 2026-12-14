"""核對特定錠劑的兩次仿單取件、包裝原件與共用查詢結果。"""

import argparse
import asyncio
import json
import re
from decimal import Decimal
from hashlib import sha256
from html import unescape
from pathlib import Path
from subprocess import run

from tw_insert_history import history_links

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.config import settings
from pharmacy_mcp.infrastructure.storage.tw_graph import load_tablets
from pharmacy_mcp.infrastructure.storage.tw_label_html import _Anchors


def read_capture(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Source changed: {path.name}")
    return data


def section_text(raw, permit, digest):
    anchors = _Anchors()
    anchors.feed(raw.decode("utf-8-sig"))
    anchors.close()
    if (
        anchors.permits != [permit]
        or raw.count(b">1.1</td>") != 1
        or raw.count(b">1.2</td>") != 1
    ):
        raise ValueError("Wrong permit or ambiguous section")
    body, sep, _ = raw.split(b">1.1</td>")[1].partition(b">1.2</td>")
    if not sep or sha256(body).hexdigest() != digest:
        raise ValueError("Recheck label section 1.1")
    # These two reviewed bedaquiline labels have a structure image after the text.
    html = body.decode().rsplit("<td", 1)[0]
    if re.search(r"<(?:script|iframe|object|svg|style)\b", html, re.I):
        raise ValueError("Unsupported section")
    text = "".join(unescape(re.sub("<[^>]+>", " ", html)).replace("\ufeff", "").split())
    if "<img" in html and not (
        html.count("<img") == 1
        and text.endswith("分子結構如下：")
        and html.index("<img") > html.index("分子結構如下")
    ):
        raise ValueError("Unreviewed section image")
    return text


def declarations(text):
    if text == "有效成分及含量每顆藥錠含有效成分fidaxomicin200毫克。":
        return "fidaxomicin", {200: "200"}
    matches = re.findall(
        r"每顆SIRTURO®(\d+)毫克錠劑含有(\d+)毫克bedaquiline\(相當於([\d.]+)毫克bedaquilinefumarate\)。",
        text,
    )
    if (
        len(matches) != 2
        or len({m[0] for m in matches}) != 2
        or any(a != b for a, b, _ in matches)
    ):
        raise ValueError("Ambiguous tablet strengths")
    return "bedaquiline", {int(a): salt for a, _, salt in matches}


def verify(folder):
    catalog, _ = load_tablets()
    for permit, entry in catalog.permits.items():
        number = permit[-7:-1]
        labels = [s for s in entry.sources if s.kind == "label"]
        for tag, doc in zip(("first", "second"), labels, strict=True):
            raw = read_capture(folder / f"{tag}-{number}-0.html", doc.sha256)
            text = section_text(raw, permit, entry.section_sha256)
            name, strengths = declarations(text)
            if (
                name != entry.ingredient
                or sorted(strengths) != entry.label_strengths_mg
                or entry.active_mg not in strengths
                or Decimal(strengths[entry.active_mg]) != Decimal(entry.registered_mg)
            ):
                raise ValueError("Check declared active and salt amounts")
            prior = [s for s in entry.sources if s.kind == "historical_label"]
            if prior and [link["url"] for link in history_links(permit, raw)] != [
                s.url for s in prior
            ]:
                raise ValueError("Changed history")
        for i, doc in enumerate((s for s in entry.sources if s.kind == "package"), 1):
            for tag in ("first", "second"):
                if not read_capture(
                    folder / f"{tag}-{number}-{i}.pdf", doc.sha256
                ).startswith(b"%PDF-"):
                    raise ValueError("Invalid package")
        for doc in prior:
            pdf = read_capture(folder / f"prior-{number}.pdf", doc.sha256)
            first = run(
                ["pdftotext", "-f", "1", "-l", "1", "-layout", "-", "-"],
                input=pdf,
                capture_output=True,
                check=True,
                timeout=20,
            )
            flat = "".join(first.stdout.decode().split())
            if permit not in flat or "每顆藥錠含有效成分fidaxomicin200毫克" not in flat:
                raise ValueError("Historical strength mismatch")


async def replay():
    harness = PharmacyHarness()
    catalog, digest = load_tablets()
    snapshots = set()
    checks = []

    async def page(query, context):
        reply = await harness.query(query, sources=["tw-graph"], context=context)
        if reply.status != "partial":
            raise ValueError("Missing uncertainty")
        result = reply.data["provider_results"]["tw-graph"]
        snapshots.add(result["snapshot"])
        if result["next_cursor"]:
            raise ValueError("Unexpected additional page")
        for item in result["results"]:
            if proof := item.get("tablet_evidence"):
                if (
                    proof["status"] != "label_observation"
                    or proof["catalog_sha256"] != digest
                ):
                    raise ValueError("Stopped or changed tablet evidence")
                evidence = catalog.permits[item["permit"]]
                if proof["active_mg"] != evidence.active_mg or not {
                    s.sha256 for s in evidence.sources
                } <= {s.version for s in reply.sources}:
                    raise ValueError("Missing source or wrong strength")
        return result["results"]

    for name in sorted({t.ingredient for t in catalog.permits.values()}):
        expected = {p for p, t in catalog.permits.items() if t.ingredient == name}
        (atc,) = {catalog.permits[p].atc for p in expected}
        rows = await page(name, {"system": "antibiotic", "scope": "listed"})
        by_code = await page(
            atc, {"system": "atc", "scope": "listed", "expected_ingredients": [name]}
        )
        if (
            rows != by_code
            or len(rows) != len(expected)
            or {r["permit"] for r in rows} != expected
        ):
            raise ValueError("Recheck fixed permit membership")
        for row in rows:
            permit = row["permit"]
            (record,) = await page(permit, {})
            evidence = row["tablet_evidence"]
            composition = row["composition_check"]
            if record["tablet_evidence"] != evidence or composition["observed"] != [
                name
            ]:
                raise ValueError("Inconsistent routes")
            stopped = permit in ("衛署藥輸字第025757號", "衛部藥輸字第028210號")
            if (
                (evidence["registry_basis"] is None) != stopped
                or composition["status"]
                != ("stop" if stopped else "ingredient_candidate")
                or composition["reasons"] != (["uncertain_basis"] if stopped else [])
            ):
                raise ValueError("Registry state changed")
            checks.append(
                {
                    "permit": permit,
                    "atc": atc,
                    "ingredient": name,
                    "active_mg_per_tablet": evidence["active_mg"],
                    "registered_mg": evidence["registered_mg"],
                    "composition": composition,
                    "sources": len(evidence["sources"]),
                }
            )
    wrong = await page(
        "J04AK05",
        {"system": "atc", "scope": "listed", "expected_ingredients": ["fidaxomicin"]},
    )
    if len(wrong) != 2 or any(
        "tablet_evidence" in r
        or r["composition_check"]["status"] != "stop"
        or "different_composition" not in r["composition_check"]["reasons"]
        for r in wrong
    ):
        raise ValueError("Incorrect ingredient accepted")
    (snapshot,) = snapshots
    return {
        "snapshot": snapshot,
        "catalog_sha256": digest,
        "observations": checks,
        "wrong_ingredient_stops": len(wrong),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--captures", type=Path)
    args = parser.parse_args()
    settings.tw_graph_path = str(args.database.resolve())
    if args.captures:
        verify(args.captures)
    data = asyncio.run(replay())
    with args.output.open("x") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
