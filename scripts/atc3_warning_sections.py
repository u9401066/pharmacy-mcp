"""Scan named ingredients across TFDA HTML sections without assigning pair evidence."""

import argparse
import hashlib
import json
import re
import runpy
from pathlib import Path

PRODUCT = runpy.run_path(str(Path(__file__).with_name("atc3_product_evidence.py")))
ROOT = PRODUCT["ROOT"]
HEADINGS = {
    "5": "警語及注意事項",
    "7": "交互作用",
    "8": "副作用/不良反應",
    "11": "藥物動力學特性",
}


def sections(raw, permit, partners, *, contraindications=False):
    page = PRODUCT["Page"]()
    page.feed(raw.decode("utf-8-sig"))
    page.close()
    if page.permits != [permit] or page.inner or page.heading:
        raise ValueError("Unverified permit or incomplete page")
    out = {}
    headings = {"4": "禁忌", **HEADINGS} if contraindications else HEADINGS
    for key, title in headings.items():
        text = " ".join(page.content.get(key, []))
        if page.sections.get(key) != title or not text:
            raise ValueError(f"Missing or unexpected section {key}")
        out[key] = {
            "heading": title,
            "sha256": hashlib.sha256(text.encode()).hexdigest(),
            "mentions": PRODUCT["terms"](text, partners),
        }
    return out


def screen(folder, plan, *, contraindications=False):
    volume = ROOT / "volume-114.json"
    identity = ROOT / "identity-114.json"
    ids = PRODUCT["read"](identity)
    groups = PRODUCT["read"](volume)["groups"]
    if not plan or ids["volume_sha256"] != PRODUCT["SHA"](volume):
        raise ValueError("Missing plan or wrong frozen volume")
    rows = {}
    for seat, partners in plan.items():
        if (
            not re.fullmatch(r"[A-Z][0-9]{2}[A-Z]-[1-3]", seat)
            or not isinstance(partners, list)
            or not partners
            or any(
                not isinstance(x, str) or not x.strip() or x != x.strip().casefold()
                for x in partners
            )
            or len(set(partners)) != len(partners)
        ):
            raise ValueError("Expected ranked seat and distinct lower-case terms")
        item = groups[seat[:4]]["top"][int(seat[-1]) - 1]
        code = item["example_code"]
        product = ids["exemplars"][code]
        permit = product["permit"]
        urls = PRODUCT["ATC"]["links"](product["inserts"])
        if not permit or len(urls) != 1:
            raise ValueError("Review multiple or absent inserts separately")
        path = folder / f"{seat}-1.raw"
        source = PRODUCT["extract"](path, permit, urls[0], partners)
        if source["scope"] not in ("html_section_7", "no_information"):
            raise ValueError("Expected structured HTML")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != source["sha256"]:
            raise ValueError("Changed insert")
        records = sections(raw, permit, partners, contraindications=contraindications)
        core = set(records["7"]["mentions"] + records["11"]["mentions"])
        warnings = set(records["5"]["mentions"] + records["8"]["mentions"])
        if contraindications:
            warnings.update(records["4"]["mentions"])
        rows[seat] = {
            "name": item["name"],
            "code": code,
            "permit": permit,
            "form": product["form"],
            "identity": product["status"],
            "record_modified": product["modified"],
            "terms": partners,
            "source": {
                k: source[k] for k in ("url", "source", "sha256", "observed", "scope")
            },
            "sections": records,
            "additional_mentions": sorted(warnings - core),
        }
    return {
        "scope": "mentions_only",
        "credit": False,
        "clinical_transfer": False,
        "identity_sha256": PRODUCT["SHA"](identity),
        "records": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--contraindications",
        action="store_true",
        help="Require and scan section 4 even if section 7 has no information",
    )
    args = parser.parse_args()
    report = screen(
        args.folder,
        json.loads(args.plan.read_bytes()),
        contraindications=args.contraindications,
    )
    with args.output.open("x", encoding="utf8") as f:
        print(json.dumps(report, indent=2, ensure_ascii=False), file=f)


if __name__ == "__main__":
    main()
