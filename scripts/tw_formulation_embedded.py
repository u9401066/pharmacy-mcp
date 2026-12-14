"""Bind an independently fetched embedded image to its parent HTML and earlier stop."""

import argparse
import re
from pathlib import Path

from tw_formulation_followup import amounts
from tw_formulation_html import ledger, sections, visible
from tw_formulation_scans import pinned
from tw_small_products import check_file

from pharmacy_mcp.domain.models.tw_formulation import (
    EmbeddedFormula,
    FormulaSource,
    FormulationBatch,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs

PROOF = "a7647755fa981c958a5e1ab4787ed56e2251d382cb0b22b4211766c67ef0b8dd"


def attachment_url(html):
    opening = ">有效成分及含量</td>"
    closing = ">其他成分(賦形劑)</td>"
    if html.count(opening) != 1 or html.count(closing) != 1:
        raise ValueError("Missing active section")
    block, end, _ = html.split(opening)[1].partition(closing)
    images = re.findall(r'<img src="(/insert/imagedata/[a-f0-9-]{36}\?c=3p)" />', block)
    if (
        not end
        or len(images) != 1
        or len(re.findall(r"<img\b", block, re.I)) != 1
        or visible(block + ">")
    ):
        raise ValueError("Unverified image locator or additional content")
    return "https://mcp.fda.gov.tw" + images[0]


def rebuild(folder):
    data = pinned("tw-embedded-r11-v24.json", PROOF)
    p = data["permit"]
    old, digest = load_profiles("20261214i-formulas")
    batch = old.combinations[-1]
    stop = batch.stops[p]
    if data["profile_sha256"] != digest or data["heading"] != "每粒膠囊中含有":
        raise ValueError("Changed image baseline or serving")
    note = ledger()[p]
    for tag in ("prior", "first", "latest"):
        raw = check_file(folder / f"{tag}-{p}.html", note[tag])
        sections(p, raw)
        if attachment_url(raw.decode("utf-8-sig")) != data["url"]:
            raise ValueError("Changed image link")
    a, b = [
        check_file(folder / f"{tag}-{p}.jpg", data[tag]) for tag in ("first", "latest")
    ]
    if a != b or not a.startswith(b"\xff\xd8\xff") or not a.endswith(b"\xff\xd9"):
        raise ValueError("Changed JPEG")
    item = EmbeddedFormula(
        **stop.model_dump(include=set(FormulaSource.model_fields)),
        method="agent_page_transcription",
        review=data["review"],
        basis="capsule",
        mg_by_code=amounts(data["ingredients_mg"]),
        attachment_url=data["url"],
        attachment_sha256=data["latest"]["document_sha256"],
        first_seen=data["first"]["observed_at"],
        last_seen=data["latest"]["observed_at"],
        prior_stop_sha256=data["prior_stop_sha256"],
        transcription_sha256=PROOF,
    )
    new = FormulationBatch(
        version="tw-profile/24",
        base_sha256=digest,
        exports=batch.exports,
        permits={p: item},
    )
    old.with_formulas(new, digest)
    return new


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("r4", "r11", "folder", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    old, digest = load_profiles("20261214i-formulas")
    batch = rebuild(args.folder)
    updated = old.with_formulas(batch, digest)
    (p,) = batch.permits
    for path, expected in zip((args.r4, args.r11), batch.exports, strict=True):
        _, (record,) = profile_inputs(path, [p])
        before = old.resolve(record)
        after = updated.resolve(record)
        if (
            record["permit"] != p
            or record["formula_exports"] != expected
            or before["mapping"] != "ambiguous"
            or before.get("formulation_stop") != "image"
            or after["mapping"] != "mapped"
            or "page_stop" in after
            or len(after["mechanisms"]) != 6
        ):
            raise ValueError("Unverified image resolution")
    with args.out.open("x") as f:
        f.write(batch.model_dump_json(indent=2) + "\n")


if __name__ == "__main__":
    main()
