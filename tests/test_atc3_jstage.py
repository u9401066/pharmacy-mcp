"""PDF and DOI must refer to the same article, even for a successful HTTP response."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_jstage.py"))


def test_reject_mismatched_page_and_short_response():
    url = "https://www.jstage.jst.go.jp/article/j/1/2/3/_pdf"
    article = {"doi": "10.1234/X", "volume": "1", "first_page": "3"}
    tags = {**article, "firstpage": "3", "pdf_url": url}
    html = "".join(
        f'<meta name="citation_{k}" content="{v}">' for k, v in tags.items()
    ).encode()
    pdf = b"%PDF-1.4\n%%EOF"
    bind = M["bind"]
    assert bind(article["doi"], article, html, url, pdf)["registered_pmid"] is None
    with pytest.raises(ValueError, match="disagree"):
        bind(article["doi"], article | {"first_page": "4"}, html, url, pdf)
    with pytest.raises(ValueError, match="truncated"):
        bind(article["doi"], article, html, url, pdf[:-4])
    with pytest.raises(ValueError, match="Ambiguous PMID"):
        bind(
            article["doi"],
            article
            | {
                "alternate_identifier_list": [
                    {"type": "PMID", "alternate_identifier": "1"}
                ]
                * 2
            },
            html,
            url,
            pdf,
        )


def test_japan_receipts_do_not_generate_clinical_credit():
    manifest = json.loads((D / "u87-japan.json").read_bytes())
    expected = json.loads((D / "u87-bindings.json").read_bytes())
    assert not manifest["credit"] and not manifest["clinical_transfer"]
    assert len(expected) == 5
    assert {v["registered_pmid"] for v in expected.values()} == {None, "3525882"}
    assert manifest["sources"]["hexpdf"]["excluded"] == "timeout_partial_http_200"
    if root := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(root)
        assert M["replay"](cache, manifest) == expected
        gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
        assert gate["replay"](cache, D / "u87-preflight.json")["counts"]["pmids"] == 58
