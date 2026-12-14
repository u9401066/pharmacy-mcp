"""Recheck the v18 permits whose only reported blocker was an uncurated code."""

import argparse
import json
import re
from decimal import Decimal
from hashlib import sha256
from html import unescape
from pathlib import Path
from subprocess import run

from tw_formulation_variants import observation
from tw_gap_history import read_report

from pharmacy_mcp.domain.models.tw_formulation import rows_digest
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs
from pharmacy_mcp.infrastructure.storage.tw_label_html import _Anchors, section_two

AUDITS = Path(__file__).resolve().parents[1] / "docs/architecture/audits"
LEDGER = "c7cbeee33efc5165fc70720f6288cf18bfcbebc3b96370af1a032fe2956f8a10"
# Entire active sections. Exact matches only, no guessing across adjacent columns.
SECTIONS = {
    "衛署藥製字第013931號": (
        "每錠含：主成分：",
        [
            ("Ergotaminetartrate", "1216000910"),
            ("Caffeine", "2820000400"),
            ("ScopolamineHBr", "1208004620"),
            ("Phenobarbital", "2824401200"),
        ],
    ),
    "衛署藥製字第038592號": (
        "有效成分及含量EachTabletContains：",
        [
            ("Dimenhydrinate", "5622000400"),
            ("Caffeine", "2820000400"),
            ("ScopolamineHydrobromide", "1208004620"),
        ],
    ),
    "衛署藥製字第046047號": (
        "有效成分及含量每錠中含有：",
        [
            ("PromethazineHydrochloride", "0400003310"),
            ("ScopolamineHydrobromide(Hyoscine)", "1208004620"),
            ("Caffeine", "2820000400"),
        ],
    ),
    "衛署藥輸字第026027號": (
        "有效成分及含量一日量(6錠)中：有效成分每錠含量6錠含量說明",
        [
            ("Acetaminophen", "2808000100"),
            ("Ethenzamide", "2808600900"),
            ("Allylisopropylacetylurea", "2824800300"),
            ("AnhydrousCaffeine", "Z102100285"),
        ],
    ),
}


def extract(permit, body):
    if permit == "衛署藥製字第013931號":
        raw = run(
            ["pdftotext", "-f", "1", "-l", "1", "-", "-"],
            input=body,
            capture_output=True,
            timeout=20,
            check=True,
        ).stdout
        text = "".join(raw.decode().split())
        if (
            re.findall(r"衛[部署]藥[製輸]字第[0-9]+號", text) != [permit]
            or text.count("【成分】") != 1
            or text.count("賦形劑：") != 1
        ):
            raise ValueError("Ambiguous PDF locator")
        return text.split("【成分】")[1].split("賦形劑：")[0]
    html = body.decode("utf-8-sig")
    parser = _Anchors()
    parser.feed(html)
    parser.close()
    if (
        parser.permits != [permit]
        or html.count(">1.1</td>") != 1
        or html.count(">1.2</td>") != 1
    ):
        raise ValueError("Ambiguous HTML locator")
    section = html.split(">1.1</td>")[1].split(">1.2</td>")
    if len(section) != 2 or re.search(
        r"<(?:img|script|iframe|object|svg|style)\b", section[0], re.I
    ):
        raise ValueError("Unsupported section")
    return "".join(
        unescape(re.sub("<[^>]*>", " ", section[0].rsplit("<td", 1)[0])).split()
    )


def tablets(permit, text):
    head, components = SECTIONS[permit]
    if not text.startswith(head):
        raise ValueError("Missing tablet basis")
    body = text[len(head) :]
    single = {}
    six = {}
    for name, code in components:
        match = re.match(
            re.escape(name) + r"(?:…+(?:\.+…+)?|-{2,})?([0-9]+(?:\.[0-9]+)?)mg", body
        )
        if not match:
            raise ValueError("Expected complete component")
        single[code] = match[1]
        body = body[match.end() :]
        if permit == "衛署藥輸字第026027號":
            total = re.match(r"([0-9]+)mg[\u4e00-\u9fff、，]+", body)
            if not total or Decimal(total[1]) != 6 * Decimal(match[1]):
                raise ValueError("Inconsistent six-tablet column")
            six[code] = total[1]
            body = body[total.end() :]
    if body:
        raise ValueError("Unconsumed ingredient text")
    return single, six


def check_file(path, meta):
    body, actual = observation(path)
    if actual["document_sha256"] != meta["document_sha256"]:
        raise ValueError("Changed original")
    return body


def verify(args):
    raw = (AUDITS / "tw-small-products-r11-v19.json").read_bytes()
    baseline = read_report(AUDITS, "tw-profile-gaps-r4-v18.json")
    report = json.loads(raw)
    if (
        sha256(raw).hexdigest() != LEDGER
        or sha256(baseline).hexdigest() != report["baseline_sha256"]
    ):
        raise ValueError("Changed cohort")
    cases = {
        g["permit"]: g
        for g in json.loads(baseline)["gaps"]
        if g["stop_reasons"] == ["uncurated_code"]
    }
    old, digest = load_profiles("20261214f-formulas")
    if (
        cases.keys() != report["permits"].keys()
        or digest != json.loads(baseline)["profile_sha256"]
    ):
        raise ValueError("Unverified baseline")
    snapshots = [profile_inputs(p, list(cases)) for p in [args.r4, args.r11]]
    exports = [records[0]["formula_exports"] for _, records in snapshots]
    if (
        exports != old.formulas.exports
        or snapshots[0][0]["snapshot"] != json.loads(baseline)["snapshot"]
    ):
        raise ValueError("Unverified exports")
    for (permit, gap), *records in zip(
        cases.items(), *(data for _, data in snapshots), strict=True
    ):
        entry = report["permits"][permit]
        for i, record in enumerate(records):
            edges = record["edges"]
            rows = [e["attributes"] for e in edges if e["source"] == 43]
            if (
                record["permit"] != permit
                or record["edges_truncated"]
                or record["facts_truncated"]
                or old.resolve(record)["mapping"] != "incomplete"
                or rows_digest(rows) != entry["rows_sha256"][i]
                or [e["attributes"]["劑型"] for e in edges if e["source"] == 37]
                != [entry["form"]]
                or [
                    u
                    for e in edges
                    if e["source"] == 39
                    for u in e["attributes"]["insert_urls"]
                ]
                != entry["links"]
                or (
                    i == 0
                    and [e["row"] for e in edges if e["source"] == 43] != gap["rows"]
                )
            ):
                raise ValueError(f"Changed input for {permit}")
        if not entry["links"]:
            if entry.get("stop") != "no_link":
                raise ValueError("Missing label")
            continue
        (url,) = entry["links"]
        ext = ".html" if entry["section"] == "1.1" else ".pdf"
        body = check_file(args.pages / (permit + ext), entry["latest"])
        if "indexed" in entry:
            original = check_file(args.prior / permit, entry["indexed"])
            before = section_two(original, permit)
            if (
                not before
                or before != section_two(body, permit)
                or extract(permit, original) != extract(permit, body)
            ):
                raise ValueError("Changed composition or indication")
        if any(
            f["url"] != url
            or f["document_sha256"]
            != entry.get("indexed", entry["latest"])["document_sha256"]
            for r in records
            for f in r["facts"]
            if f["origin"] == "label"
        ):
            raise ValueError("Unrecognized indexed version")
        if "stop" in entry:
            continue
        amounts, six = tablets(permit, extract(permit, body))
        if (
            amounts != entry["per_tablet_mg"]
            or six != entry.get("six_tablets_mg", {})
            or entry["form"] != "錠劑"
        ):
            raise ValueError("Unverified transcription")
        for r in records:
            detail = [e["attributes"] for e in r["edges"] if e["source"] == 43]
            marks = {
                "".join(row["處方標示"].lower().split()).replace("：", ":")
                for row in detail
            }
            if (
                len(marks) != 1
                or not marks
                <= {
                    "eachtabletcontains:",
                    "eachtabletscontains:",
                    "eachtablet(200mg)contains:",
                }
                or len(detail) != len(amounts)
                or {row["成分代碼"] for row in detail} != amounts.keys()
                or any(
                    row["含量單位"] != "MG"
                    or Decimal(row["含量"]) != Decimal(amounts[row["成分代碼"]])
                    or (
                        row["含量描述"]
                        and Decimal(row["含量描述"]) != Decimal(row["含量"])
                    )
                    for row in detail
                )
            ):
                raise ValueError("Incompatible strengths")
    return {"exports": exports, "permits": report["permits"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("r4", "r11", "pages", "prior", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = verify(args)
    with args.out.open("x") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(len(result["permits"]), "permits,", len(SECTIONS), "matched sections")


if __name__ == "__main__":
    main()
