"""Negative controls for the v18 uncurated-code queue."""

import runpy
from pathlib import Path

import pytest


def test_two_tablet_columns_are_independent(monkeypatch, tmp_path):
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    ops = runpy.run_path(str(scripts / "tw_small_products.py"))
    permit = "衛署藥輸字第026027號"
    heading = ops["SECTIONS"][permit][0]
    text = (
        heading
        + "Acetaminophen80mg480mg解熱Ethenzamide200mg1200mg消炎Allylisopropylacetylurea30mg180mg鎮靜AnhydrousCaffeine40mg240mg說明"
    )
    one, six = ops["tablets"](permit, text)
    assert one["Z102100285"] == "40" and six["Z102100285"] == "240"
    for bad in [
        text.replace("6錠含量", "7錠含量"),
        text.replace("480mg", "80mg"),
        text.replace("40mg", "40g"),
        text.replace("Anhydrous", ""),
        text + "Other1mg",
        text.replace("80mg480mg", ".80mg480mg"),
    ]:
        with pytest.raises(ValueError):
            ops["tablets"](permit, bad)
    file = tmp_path / "changed.pdf"
    file.write_bytes(b"%PDF-modified")
    with pytest.raises(ValueError, match="Changed original"):
        ops["check_file"](file, {"document_sha256": "0" * 64})
