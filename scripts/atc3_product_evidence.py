"""Bind TFDA label observations to a frozen cohort and reviewed study pairs."""

import argparse
import hashlib
import json
import re
import runpy
import unicodedata
from pathlib import Path
from urllib.parse import unquote

from pharmacy_mcp.infrastructure.storage.tw_label_html import _Anchors

ATC = runpy.run_path(str(Path(__file__).with_name("atc3_inserts.py")))
ROOT = ATC["ROOT"]
SHA = ATC["SHA"]
read = ATC["read"]
PREFIX = "20261231-pk2"
PATCH = ROOT / "progress-114-pk2.json"
INDEX = ROOT / "product-114-pk2.json"
NOTES = ROOT / "product-114-pk2-review.json"


NEXT_PATCH = ROOT / "progress-114-q3b.json"
NEXT_INDEX = ROOT / "product-114-q3b.json"
NEXT_NOTES = ROOT / "product-114-q3b-review.json"
RECHECK = ROOT / "source-recheck-q3b.json"
RECEIPTS = ROOT / "q3-receipts.json"


LATEST = "r1b"
BATCHES = ("pk2", "q3b", LATEST)


def locations(batch):
    if batch not in BATCHES:
        raise ValueError("Unknown product review")
    return (
        ROOT / f"progress-114-{batch}.json",
        ROOT / f"product-114-{batch}.json",
        ROOT / f"product-114-{batch}-review.json",
    )


class Page(_Anchors):
    def __init__(self):
        super().__init__()
        self.content = {}

    def handle_data(self, data):
        if self.section and self.inner and not self.stopped and data.strip():
            self.content.setdefault(self.section, []).append(data.strip())
        super().handle_data(data)


def terms(text, partners):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    normalized = re.sub(r"(?<![a-z])rifampicin(?![a-z])", "rifampin", normalized)
    return sorted(
        p
        for p in partners
        if re.search(r"(?<![a-z])" + re.escape(p) + r"(?![a-z])", normalized)
    )


def extract(path, permit, url, partners, *, legacy_scope=False):
    receipt = read(path.with_suffix(".json"))
    raw = path.with_suffix(".raw").read_bytes()
    if (
        receipt["source"] != url
        or receipt["code"] != "200"
        or hashlib.sha256(raw).hexdigest() != receipt["sha256"]
    ):
        raise ValueError("Wrong TFDA capture")
    if raw.startswith(b"%PDF"):
        if unquote(receipt["url"]) != url:
            raise ValueError("Unexpected PDF redirect")
        text = path.with_suffix(".txt").read_text(encoding="utf8")
        if permit not in re.sub(r"\s+", "", text):
            raise ValueError("Unknown PDF permit")
        # A whole-document hit requires manual review of the printed section.
        return {**receipt, "scope": "pdf_text", "hits": terms(text, partners)}
    if (
        unquote(receipt["url"])
        != f"https://mcp.fda.gov.tw/im_detail_1/{permit}?export=opendata"
    ):
        raise ValueError("Unexpected page redirect")
    page = Page()
    page.feed(raw.decode("utf-8-sig"))
    page.close()
    if page.permits != [permit] or page.inner:
        raise ValueError("Unverified permit")
    if (
        page.sections.get("7") in ("儲存條件", "儲存方式")
        and page.sections.get("3") == "使用上注意事項"
        and "交互作用" not in page.sections.values()
    ):
        return {**receipt, "scope": "no_interaction_heading", "hits": []}
    if page.sections.get("7") != "交互作用":
        raise ValueError("Unverified label or section")
    sections = {k: " ".join(page.content.get(k, [])) for k in ("1", "3", "7")}
    if not all(sections.values()):
        raise ValueError("Missing product, administration or interaction text")
    return {
        **receipt,
        "scope": "no_information"
        if not legacy_scope
        and re.fullmatch(
            r"(?:[(（]依文獻記載[)）]\s*)?目前尚無資訊。?", sections["7"].strip()
        )
        else "html_section_7",
        "section_sha256": {
            k: hashlib.sha256(v.encode()).hexdigest() for k, v in sections.items()
        },
        "hits": terms(sections["7"], partners),
    }


def cohort(batch="pk2"):
    base = ROOT / "progress-114.json"
    prior = read(base)
    patch_path, _, _ = locations(batch)
    patch = read(patch_path)
    if (
        patch["from"] != prior["snapshot"]
        or patch["prior_sha256"] != SHA(base)
        or patch["through"] != "20261231-" + batch
        or prior["identity_sha256"] != SHA(ROOT / "identity-114.json")
        or prior["volume_sha256"] != SHA(ROOT / "volume-114.json")
    ):
        raise ValueError("Invalid cohort chain")
    return (
        prior["seats"] | patch["seats"],
        prior["evidence"] | patch["evidence"],
        patch["snapshot"],
    )


def targets(seats, batch):
    ids = {k for k, v in seats.items() if v["after"] >= 3}
    if batch == "q3b":
        ids -= read(INDEX)["records"].keys()
    return ids


def capture(cache, batch="pk2"):
    seats, studies, snapshot = cohort(batch)
    selected = targets(seats, batch)
    volume = read(ROOT / "volume-114.json")["groups"]
    ids = read(ROOT / "identity-114.json")["exemplars"]
    records = {}
    for key, seat in seats.items():
        if key not in selected:
            continue
        code = seat["example_code"]
        product = ids[code]
        item = volume[key[:4]]["top"][int(key[-1]) - 1]
        partners = studies[seat["name"]]["after"]
        if (
            code != item["example_code"]
            or item["name"] != seat["name"]
            or len(partners) != seat["after"]
        ):
            raise ValueError("Exemplar mismatch")
        probes = set(partners)
        if batch not in ("pk2", "q3b"):
            probes.update(studies[seat["name"]]["held"])
            if seat["name"] == "GABAPENTIN":
                probes.update(("probenecid", "cimetidine"))
        captures = [
            extract(
                cache / f"{key}-{n}",
                product["permit"],
                url,
                probes,
                legacy_scope=batch == "pk2",
            )
            for n, url in enumerate(ATC["links"](product.get("inserts", [])), 1)
        ]
        records[key] = {
            "name": seat["name"],
            "code": code,
            "ingredient": item["example_ingredient"],
            "form": product["form"],
            "identity": seat["identity"],
            "permit": product.get("permit"),
            "captures": captures,
        }
    return {
        "patch_sha256": SHA(locations(batch)[0]),
        "snapshot": snapshot,
        "records": records,
    }


def checked(index, notes, batch="pk2"):
    seats, studies, snapshot = cohort(batch)
    _, path, _ = locations(batch)
    if (
        index["patch_sha256"] != SHA(locations(batch)[0])
        or index["snapshot"] != snapshot
        or notes["index_sha256"] != SHA(path)
        or index != read(path)
    ):
        raise ValueError("Stale review or index")
    records = index["records"]
    if (
        records.keys() != targets(seats, batch)
        or notes["seats"].keys() != records.keys()
    ):
        raise ValueError("Incomplete review")
    for k, decision in notes["seats"].items():
        entry = records[k]
        fields = {"next_step", "route", "pairs"}
        if batch not in ("pk2", "q3b"):
            fields.add("withheld")
        if set(decision) != fields:
            raise ValueError("Invalid decision fields")
        if entry["code"] != seats[k]["example_code"] or not decision["next_step"]:
            raise ValueError("Missing next step or wrong exemplar")
        pairs = decision["pairs"]
        withheld = decision.get("withheld", {})
        if pairs.keys() & withheld.keys():
            raise ValueError("Ambiguous review")
        if batch not in ("pk2", "q3b") and pairs.keys() | withheld.keys() != {
            h for c in entry["captures"] for h in c["hits"]
        }:
            raise ValueError("Unclassified label hit")
        for partner, stop in withheld.items():
            if (
                not stop["reason"]
                or not stop["next_step"]
                or not any(partner in c["hits"] for c in entry["captures"])
            ):
                raise ValueError("Missing label or stop")
            if stop["status"] == "unresolved":
                ids = studies[entry["name"]]["held"].get(partner)
                if not ids or stop["pmids"] != ids:
                    raise ValueError("Missing disputed study")
            elif stop["status"] == "pending":
                ids = studies[entry["name"]]["after"].get(partner)
                if not ids or stop["pmids"] != ids:
                    raise ValueError("Missing candidate study")
            elif stop["status"] == "no_matched_study":
                receipts = read(ROOT / "r1-receipts.json")
                if (
                    partner in studies[entry["name"]]["after"]
                    or partner in studies[entry["name"]]["held"]
                    or not stop["searches"]
                    or any(
                        key not in receipts
                        or partner not in receipts[key]["q"].casefold()
                        or entry["name"].lower() not in receipts[key]["q"].casefold()
                        for key in stop["searches"]
                    )
                ):
                    raise ValueError("Unbound search")
            else:
                raise ValueError("Unknown stop")
        if pairs and (
            entry["identity"] != "concordant_fields"
            or len(entry["captures"]) != 1
            or entry["captures"][0]["scope"] not in ("html_section_7", "pdf_text")
            or decision["route"] != "oral"
            or entry["form"] in ("點耳液劑", "點眼液劑")
            or not entry["permit"]
        ):
            raise ValueError("Unresolved product")
        for partner, link in pairs.items():
            if partner not in entry["captures"][0]["hits"] or link[
                "pmid"
            ] not in studies[entry["name"]]["after"].get(partner, []):
                raise ValueError("Unbound label or study")
            if (
                link["status"]
                not in ("direction_only", "different_conditions", "source_difference")
                or not link["limits"]
            ):
                raise ValueError("Unknown adjudication")
    return records


def fulltext_receipt(path, pmid):
    """Summarize an MCP response without crediting an access notice as text."""
    response = read(path)
    if (
        response.get("tool") != "get_fulltext"
        or response.get("identifiers", {}).get("pmid") != pmid
    ):
        raise ValueError("Wrong full text response")
    body = (response.get("content") or "").strip()
    status = "unavailable"
    if body.casefold().startswith("not available for public api users"):
        status = "access_notice"
    elif body and any(
        (s.get("content") or "").strip()
        for s in response.get("content_sections", []) or []
    ):
        status = "preview_only"
    return {"sha256": SHA(path), "response": status}


def followups(seat, review):
    expected = {
        k: v for k, v in review["pairs"].items() if v["status"] == "source_difference"
    }
    result = {}
    for path, patch, notes, receipts in (
        (RECHECK, NEXT_PATCH, NOTES, RECEIPTS),
        (
            ROOT / "source-recheck-r1b.json",
            *locations("r1b")[::2],
            ROOT / "r1-receipts.json",
        ),
    ):
        document = read(path)
        if (
            document["review_sha256"] != SHA(notes)
            or document["receipts_sha256"] != SHA(receipts)
            or document["snapshot"] != read(patch)["snapshot"]
            or document["patch_sha256"] != SHA(patch)
        ):
            raise ValueError("Stale follow-up")
        checks = document["seats"].get(seat, {})
        if not checks:
            continue
        prior = read(notes)["seats"][seat]["pairs"]
        searches = read(receipts)
        for key, check in checks.items():
            search = searches[check["search"]]
            if (
                key in result
                or key not in expected
                or expected[key] != prior.get(key)
                or check["original"] != expected[key]["pmid"]
                or not {
                    check["original"],
                    *check["reviewed"],
                    *check.get("excluded", {}),
                }
                <= set(search["pmids"])
                or check["status"] != "unresolved"
                or not check["limits"]
                or not check["next_step"]
            ):
                raise ValueError("Unbound follow-up")
            result[key] = {
                **check,
                "snapshot": document["snapshot"],
                "observed": search["observed"],
            }
    if result.keys() != expected.keys():
        raise ValueError("Missing source difference")
    return result


def lookup(code):
    _, path, review_path = locations(LATEST)
    index, notes = read(path), read(review_path)
    records = checked(index, notes, LATEST)
    matches = [k for k, v in records.items() if v["code"] == code]
    if len(matches) != 1:
        raise ValueError("Expected one exact NHI exemplar code in this review")
    k = matches[0]
    item = records[k]
    review = notes["seats"][k]
    return {
        "seat": k,
        "snapshot": index["snapshot"],
        "permit": item["permit"],
        "form": item["form"],
        "ingredient": item["ingredient"],
        "code": code,
        "identity": item["identity"],
        "study_urls": {
            partner: f"https://pubmed.ncbi.nlm.nih.gov/{link['pmid']}/"
            for partner, link in review["pairs"].items()
        },
        "source_followups": followups(k, review),
        "evidence_scope": "research_only",
        "clinical_transfer": False,
        "approved_label_version": None,
        "sources": [
            {field: c[field] for field in ("source", "observed", "sha256", "scope")}
            for c in item["captures"]
        ],
        **review,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="mode", required=True)
    build = sub.add_parser("capture")
    build.add_argument("cache", type=Path)
    build.add_argument("output", type=Path)
    build.add_argument("--batch", choices=BATCHES, default=LATEST)
    query = sub.add_parser("lookup")
    query.add_argument("code")
    args = parser.parse_args()
    if args.mode == "lookup":
        try:
            print(json.dumps(lookup(args.code), ensure_ascii=False))
        except ValueError as exc:
            parser.error(str(exc))
    else:
        report = capture(args.cache, args.batch)
        with args.output.open("x", encoding="utf8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
            f.write("\n")
