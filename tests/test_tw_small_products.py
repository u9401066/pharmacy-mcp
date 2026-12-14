"""Negative controls for the v18 uncurated-code queue."""

import runpy
from pathlib import Path

import pytest

from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch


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


def test_incorrect_version_and_row_order_cannot_reuse_tablet_evidence():
    from pharmacy_mcp.domain.models.tw_profile import Profiles
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles("20261214k")
    assert Profiles.model_validate_json(book.model_dump_json()) == book
    checks = book.product_checks
    permit = "衛署藥製字第046047號"
    entry = checks.permits[permit]
    assert entry["rows_sha256"][0] != entry["rows_sha256"][1]
    active = [
        ("1208004620", "SCOPOLAMINE HBR", "0.240000"),
        ("2820000400", "CAFFEINE", "30.000000"),
        ("0400003310", "PROMETHAZINE HCL", "5.000000"),
    ]
    rows = [
        {
            "source": 43,
            "row": i,
            "attributes": {
                "成分代碼": c,
                "成分名稱": n,
                "含量": v,
                "含量單位": "MG",
                "含量描述": "",
                "處方標示": "EACH TABLETS CONTAINS：",
            },
        }
        for i, (c, n, v) in enumerate(active, 1)
    ]
    fixed = [
        {"source": 37, "attributes": {"劑型": "錠劑"}},
        {"source": 39, "attributes": {"insert_urls": entry["links"]}},
    ]
    record = {
        "permit": permit,
        "edges": fixed + rows,
        "edges_truncated": False,
        "facts": [],
        "facts_truncated": False,
        "formula_exports": checks.exports[0],
    }
    result = book.resolve(record)
    assert result["mapping"] == "mapped"
    result["product_check"]["per_tablet_mg"]["1208004620"] = "999"
    assert (
        book.resolve(record)["product_check"]["per_tablet_mg"]["1208004620"] == "0.24"
    )
    reordered = {
        **record,
        "edges": fixed + rows[-1:] + rows[:-1],
        "formula_exports": checks.exports[1],
    }
    assert book.resolve(reordered)["mapping"] == "mapped"
    for change in [
        {"formula_exports": {}},
        {"formula_exports": checks.exports[1]},
        {
            "facts": [
                {"origin": "label", "kind": "indication", "document_sha256": "0" * 64}
            ]
        },
        {"edges": fixed[:1] + rows},
        {"facts_truncated": True},
    ]:
        stopped = book.resolve({**record, **change})
        assert stopped["mapping"] == "ambiguous" and "product_check" not in stopped
        assert not stopped["mechanisms"] and not stopped["interaction_queries"]


def test_product_proof_and_biochemical_limits_survive_import():
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    prior, digest = load_profiles("20261214f-formulas")
    raw = read_batch("tw_profile_mechanisms_20261214k.json").decode()
    batch = MechanismBatch.model_validate_json(raw)
    assert prior.extend(batch, digest) == load_profiles("20261214k")[0]
    with pytest.raises(ValueError, match="Unverified product"):
        MechanismBatch.model_validate_json(raw.replace("salt_conflict", "no_link"))
    with pytest.raises(ValueError, match="alias evidence"):
        prior.extend(batch.model_copy(update={"alias_sources": {}}), digest)
    with pytest.raises(ValueError, match="product evidence"):
        prior.extend(batch.model_copy(update={"product_checks": None}), digest)
    batch.entries["taurine"].ingredient.target = "unsupported target"
    with pytest.raises(ValueError, match="biochemical"):
        prior.extend(batch, digest)
