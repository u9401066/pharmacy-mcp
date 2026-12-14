"""Offline negative controls for product-specific formula evidence."""

from copy import deepcopy

import pytest

from pharmacy_mcp.domain.models.tw_formulation import Formula, rows_digest
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_formulation import (
    extract_formula,
    pdf_formula,
)
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_exports

PERMIT = "衛署藥製字第000001號"
BODY = (
    "Acetaminophen 5mg、Dextromethorphan HBr 4mg、Caffeine Anhydrous 0.25mg、"
    "Guaifenesin 20mg、Chlorpheniramine Maleate 0.125mg"
)


def page(body):
    return (
        f'<input id="txtPdrNo" value="{PERMIT}"><td>1.1</td>'
        f'<td class="title-name">有效成分及含量</td><p>{body}</p>'
        "<td>1.2</td>"
    ).encode()


def test_entire_formula_with_unique_basis_and_permit():
    content = "每粒含：有效成分及含量：" + BODY
    expected = extract_formula(PERMIT, page(content))
    assert expected[0] == "capsule" and expected[1]["2820000450"] == "0.25"
    text = PERMIT + "【成分】Each capsule contains:" + BODY + "【適應症】"
    assert pdf_formula(PERMIT, text) == expected
    for bad in [
        text + PERMIT.replace("001", "002"),
        text.replace("【適應症】", ""),
        text.replace("【成分】", "\f【成分】"),
        text + text,
        text.replace("0.25mg", "0.2 5mg"),
    ]:
        with pytest.raises(ValueError):
            pdf_formula(PERMIT, bad)
    for bad in [
        BODY,
        content + "other 3mg",
        content + "Acetaminophen 3mg",
        content.replace("0.25mg", "0.25g"),
        content.replace("0.25mg", "0.2 5mg"),
        content + "<img>",
        content.replace("HBr", "HCl"),
    ]:
        with pytest.raises(ValueError):
            extract_formula(PERMIT, page(bad))


def test_pinned_formula_fails_closed_on_drift_or_subset():
    book, _ = load_profiles()
    old, h = load_profiles("20261214h")
    assert book.formulas.base_sha256 == h
    with pytest.raises(ValueError):
        old.with_formulas(book.formulas, "0" * 64)
    item = next(iter(book.formulas.permits.values()))
    permit = next(iter(book.formulas.permits))
    names = {c: n for i in book.ingredients.values() for c, n in i.names.items()}
    # A synthetic record cannot inherit the real permit's proof by name or code.
    rows = [
        {
            "成分代碼": code,
            "成分名稱": names[code],
            "含量": mg,
            "含量單位": "MG",
            "含量描述": "",
            "處方標示": "EACH TABLET CONTAINS:",
        }
        for code, mg in item.mg_by_code.items()
    ]
    product = {
        "permit": permit,
        "formula_exports": book.formulas.exports[0],
        "facts": [],
        "facts_truncated": False,
        "edges_truncated": False,
        "edges": [
            {"source": 39, "attributes": {"insert_urls": [item.url]}},
            {"source": 37, "attributes": {"劑型": "錠劑"}},
        ]
        + [
            {"source": 43, "row": n, "attributes": row} for n, row in enumerate(rows, 1)
        ],
    }
    assert not old.resolve(product)["mechanisms"]
    assert not book.resolve(product)["mechanisms"]
    synthetic = book.model_copy(deep=True)
    synthetic.formulas.permits[permit] = Formula.model_validate(
        {
            **item.model_dump(),
            "form": "錠劑",
            "basis": "tablet",
            "rows_sha256": rows_digest(rows),
        }
    )
    assert synthetic.resolve(product)["mapping"] == "mapped"
    for field, value in [
        ("formula_exports", {}),
        ("edges_truncated", True),
        ("facts_truncated", True),
        (
            "facts",
            [{"kind": "indication", "origin": "label", "document_sha256": "0" * 64}],
        ),
        ("edges", product["edges"][:6]),
        ("edges", product["edges"] + [product["edges"][-1]]),
        ("edges", product["edges"][1:]),
    ]:
        stopped = synthetic.resolve({**product, field: value})
        assert (
            stopped["mapping"] != "mapped"
            and not stopped["mechanisms"]
            and "formulation" not in stopped
        )
    for field, value in [
        ("含量", "0.0001"),
        ("含量單位", "GM"),
        ("含量描述", "1.111"),
        ("處方標示", "Each mL contains:"),
        ("成分名稱", "OTHER"),
    ]:
        changed = deepcopy(product)
        changed["edges"][-1]["attributes"][field] = value
        assert not synthetic.resolve(changed)["mechanisms"]


def test_retained_sources_do_not_unlock_formulas():
    sources = [{"id": i, "sha256": str(i) * 32} for i in [37, 39, 43]]
    assert len(profile_exports({"sources": sources})) == 3
    sources[-1]["retained_from"] = "earlier"
    assert not profile_exports({"sources": sources})
