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
    book, _ = load_profiles("20261214-formulas")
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


def test_extension_keeps_prior_formulas_and_rejects_reuse():
    from pharmacy_mcp.domain.models.tw_formulation import FormulationBatch
    from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

    book, digest = load_profiles("20261214i")
    current, _ = load_profiles("20261214b-formulas")
    raw = read_batch("tw_profile_formulations_20261214b.json")
    batch = FormulationBatch.model_validate_json(raw)
    before = book.formulas.permits
    assert len(before) == 38 and len(batch.permits) == 22
    assert len(current.formulas.permits) == 60
    assert current.formulas.permits == before | batch.permits
    assert book.with_formulas(batch, digest) == current
    with pytest.raises(ValueError, match="baseline"):
        current.with_formulas(batch, digest)
    for field, change in [("permits", before), ("exports", batch.exports[:1])]:
        with pytest.raises(ValueError, match="Conflicting"):
            book.with_formulas(batch.model_copy(update={field: change}), digest)


def test_new_formula_requires_exact_names_units_and_single_heading():
    content = "Noscapine 1mg、Potassium Guaiacol Sulfonate 3mg、Carbinoxamine Maleate 2mg、Caffeine 5mg、Acetaminophen 10mg"
    heading = "【成分】Each Tablet Contains:"
    body = PERMIT + heading + content + "【賦形劑】"
    assert pdf_formula(PERMIT, body)[1]["4800002800"] == "3"
    with pytest.raises(ValueError):
        pdf_formula(PERMIT, body, extended=False)
    for changed in [
        body.replace("Noscapine", "Noscapine HCl"),
        body.replace("3mg", "3mL"),
        body.replace("3mg", "-3mg"),
        body.replace("5mg", "5 1mg"),
        body + heading,
        body.replace("【賦形劑】", ""),
    ]:
        with pytest.raises(ValueError):
            pdf_formula(PERMIT, changed)


def test_variants_need_identical_whole_groups_and_indexed_version():
    from pharmacy_mcp.domain.models.tw_formulation import VariantFormula

    prior, digest = load_profiles("20261214b-formulas")
    book, _ = load_profiles()
    assert len(book.variants.permits) == 14 and book.variants.base_sha256 == digest
    permit = "衛署藥製字第011929號"
    item = book.variants.permits[permit]
    names = {c: n for i in book.ingredients.values() for c, n in i.names.items()}
    rows = [
        {
            "成分代碼": code,
            "成分名稱": names[code],
            "含量": mg,
            "含量單位": "MG",
            "含量描述": "",
            "處方標示": mark,
        }
        for mark in item.marks
        for code, mg in item.mg_by_code.items()
    ]
    record = {
        "permit": permit,
        "formula_exports": book.variants.exports[0],
        "edges_truncated": False,
        "facts_truncated": False,
        "facts": [],
        "edges": [
            {"source": 39, "attributes": {"insert_urls": [item.url]}},
            {"source": 37, "attributes": {"劑型": item.form}},
        ]
        + [{"source": 43, "row": i, "attributes": r} for i, r in enumerate(rows, 1)],
    }
    assert prior.resolve(record)["mapping"] == "ambiguous"
    assert not book.resolve(record)["mechanisms"]
    synthetic = book.model_copy(deep=True)
    synthetic.variants.permits[permit] = item.model_copy(
        update={"rows_sha256": rows_digest(rows)}
    )
    product = synthetic.resolve(record)
    assert product["mapping"] == "mapped"
    assert product["variant_rows"] == dict(
        zip(item.marks, [[1, 2], [3, 4]], strict=True)
    )
    assert len(product["components"]) == 4 and len(product["mechanisms"]) == 2
    assert product["formulation"]["mg_by_code"] == {
        "1220000600": "150",
        "2808000100": "150",
    }
    assert not product["us_references"]
    assert item.check_rows(rows[:2]) == "variant_set"
    assert item.check_rows(rows + [rows[0]]) == "component_set"
    assert (
        item.check_rows(rows[:-1] + [{**rows[-1], "含量描述": "150.0001"}]) == "amount"
    )
    for mark in [
        item.marks[0].lower(),
        "EACH CAPSULE CONTAINS:(夜用)",
        "EACH TABLET CONTAINS:",
    ]:
        with pytest.raises(ValueError):
            VariantFormula.model_validate(
                {**item.model_dump(), "marks": [item.marks[0], mark]}
            )
    for patch in [
        {"formula_exports": {}},
        {"edges": record["edges"][:4]},
        {
            "facts": [
                {"origin": "label", "kind": "indication", "document_sha256": "0" * 64}
            ]
        },
    ]:
        stopped = synthetic.resolve({**record, **patch})
        assert stopped["mapping"] != "mapped" and not stopped["mechanisms"]
        assert "variant_rows" not in stopped


def test_variant_section_is_still_consumed_in_full():
    text = "每膠囊中含有：Chlorzoxazone 150mg、Acetaminophen 150mg"
    assert len(extract_formula(PERMIT, page(text), variant=True)[1]) == 2
    with pytest.raises(ValueError):
        extract_formula(PERMIT, page(text))
    for extra in ["、Other 1mg", "、Acetaminophen 1mg", "<img>", " 夜錠"]:
        with pytest.raises(ValueError):
            extract_formula(PERMIT, page(text + extra), variant=True)


def test_full_combination_requires_explicit_basis_and_batch():
    from pharmacy_mcp.domain.models.tw_formulation import FormulationBatch
    from pharmacy_mcp.infrastructure.storage.tw_formulation import extract_pdf

    body = "每包(1.2g)中含" + BODY + "、Thiamine Mononitrate 8mg、Riboflavin 4mg"
    basis, amounts = extract_formula(PERMIT, page(body), combination=True)
    assert basis == "pack_1.2g" and len(amounts) == 7
    with pytest.raises(ValueError):
        extract_formula(PERMIT, page(body))
    for bad in [
        body.replace("1.2g", "1g"),
        body.replace("Mononitrate", "HC1"),
        body + "、Riboflavin 3mg",
        body + "、Salicylamide 1mg、Noscapine 2mg",
        body.replace("8mg", "8mcg"),
    ]:
        with pytest.raises(ValueError):
            extract_formula(PERMIT, page(bad), combination=True)
    with pytest.raises(ValueError, match="layout"):
        extract_pdf("衛署藥製字第030982號", b"%PDF-changed", combination=True)
    old, digest = load_profiles("20261214j")
    book, _ = load_profiles("20261214d-formulas")
    batch = book.combinations[0]
    assert len(batch.permits) == 18 and old.with_formulas(batch, digest) == book
    with pytest.raises(ValueError, match="evidence type"):
        FormulationBatch.model_validate(
            {**batch.model_dump(), "version": "tw-profile/13"}
        )
    with pytest.raises(ValueError, match="baseline"):
        book.with_formulas(batch, digest)


def test_eight_ingredient_variants_preserve_every_flavor_and_strength():
    from pharmacy_mcp.domain.models.tw_formulation import CapsuleVariants

    book, _ = load_profiles("20261214d-formulas")
    item = book.combinations[0].permits["衛署藥製字第026510號"]
    assert isinstance(item, CapsuleVariants)
    rows = [
        {
            "成分代碼": code,
            "含量": amount,
            "含量描述": "",
            "含量單位": "MG",
            "處方標示": mark,
        }
        for mark in item.marks
        for code, amount in item.mg_by_code.items()
    ]
    assert len(rows) == 48 and item.check_rows(rows) is None
    assert item.check_rows(rows[:-1]) == "component_set"
    assert item.check_rows(rows[8:]) == "variant_set"
    rows[-1]["含量描述"] = "0.0001"
    assert item.check_rows(rows) == "amount"
    with pytest.raises(ValueError, match="basis"):
        CapsuleVariants.model_validate(
            {
                **item.model_dump(),
                "marks": [*item.marks[:-1], "Each capsule contains:(night)"],
            }
        )
    pack = book.combinations[0].permits["衛署藥製字第018831號"]
    assert pack.basis == "pack_1g" and pack.mg_by_code["2820009450"] == "25"
    assert pack.check_rows([{"處方標示": "Each gm contains:"}]) == "basis"


def test_recheck_cannot_rewrite_old_layout_or_combine_forms():
    old, digest = load_profiles("20261214d-formulas")
    book, _ = load_profiles("20261214e-formulas")
    batch = book.combinations[-1]
    assert len(batch.permits) == 10 and old.with_formulas(batch, digest) == book
    assert book.combinations[:-1] == old.combinations
    prior = old.combinations[0]
    with pytest.raises(ValueError, match="Conflicting"):
        old.with_formulas(batch.model_copy(update={"permits": prior.permits}), digest)
    item = batch.permits["衛署藥製字第021855號"]
    assert item.form == "糖衣錠"
    partial = [{"處方標示": "EACH S.C. TABLET CONTAINS:"}]
    assert item.check_rows(partial) == "component_set"
    assert item.model_copy(update={"form": "錠劑"}).check_rows(partial) == "basis"
    text = PERMIT + "[成分]:每ml中含有:" + BODY + "[賦形劑]:"
    assert pdf_formula(PERMIT, text, combination=True, recheck=True)[0] == "mL"
    for bad in [text.replace("[賦形劑]:", ""), text.replace("HBr", "HCI"), text + text]:
        with pytest.raises(ValueError):
            pdf_formula(PERMIT, bad, combination=True, recheck=True)
    with pytest.raises(ValueError):
        pdf_formula(PERMIT, text, combination=True)


def test_parenthesized_anhydrous_code_requires_exact_evidence():
    permit = "衛署藥製字第046182號"
    text = "每膠囊中含有:" + BODY.replace("Caffeine Anhydrous", "Caffeine (Anhydrous)")
    raw = page(text).replace(PERMIT.encode(), permit.encode())
    assert extract_formula(permit, raw, combination=True)[1]["2820009450"] == "0.25"
    for value in [b"", b"Hydrate", b"Anhydrous"]:
        with pytest.raises(ValueError):
            extract_formula(
                permit, raw.replace(b"(Anhydrous)", value), combination=True
            )


def test_image_page_requires_pinned_transcription_and_explicit_units(monkeypatch):
    import runpy
    from pathlib import Path

    from pharmacy_mcp.domain.models.tw_formulation import PageFormula

    scripts = Path(__file__).resolve().parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    ops = runpy.run_path(str(scripts / "tw_formulation_scans.py"))
    pages = ops["pinned"]("tw-scan-pages-r11-v18.json", ops["PAGES"])["permits"]
    assert len(pages) == 38 and sum("stop" in p for p in pages.values()) == 11
    transcribe = ops["transcribe"]
    for permit, page in pages.items():
        if "stop" in page:
            with pytest.raises(ValueError, match=page["stop"]):
                transcribe(permit, page)
    permit = "衛署藥製字第012816號"
    data = transcribe(permit, pages[permit])
    item = PageFormula(**data, form="內服液劑", rows_sha256="a" * 64)
    assert item.printed_permit == "衛署藥製字第12816號" and item.valid_link(permit)
    assert item.mg_by_code["4800001430"] == "4"
    assert not item.valid_link(permit.replace("署", "部"))
    assert not item.valid_link(permit.replace("16", "17"))
    for change in (
        {"review": "reviewed"},
        {"method": "ocr"},
        {"basis": "g"},
        {"section": "1.1"},
    ):
        with pytest.raises(ValueError):
            PageFormula.model_validate({**item.model_dump(), **change})
    for part in ({"name": "Methylephedrine"}, {"unit": "g"}, {"name": "Acetaminophen"}):
        bad = deepcopy(pages[permit])
        bad["components"][2].update(part)
        with pytest.raises(ValueError):
            transcribe(permit, bad)
    with pytest.raises(ValueError, match="Changed evidence"):
        ops["pinned"]("tw-scan-pages-r11-v18.json", "0" * 64)


def test_page_batch_preserves_basis_and_explains_stops_only_on_matching_sources():
    from pharmacy_mcp.domain.models.tw_formulation import PageBatch

    old, digest = load_profiles("20261214e-formulas")
    book, _ = load_profiles("20261214f-formulas")
    batch = book.combinations[-1]
    assert isinstance(batch, PageBatch)
    assert type(book).model_validate_json(book.model_dump_json()) == book
    partial = book.model_dump()
    del partial["combinations"][-1]["stops"]
    with pytest.raises(ValueError, match="Missing page stops"):
        type(book).model_validate(partial)
    assert old.with_formulas(batch, digest) == book
    assert len(batch.permits) == 27 and len(batch.stops) == 11
    per_gram = batch.permits["衛部藥製字第059712號"]
    assert per_gram.basis == "g" and per_gram.mg_by_code["4800001010"] == "12.5"
    pack = batch.permits["衛署藥製字第029914號"]
    assert pack.basis == "pack_2.5g"
    assert pack.check_rows([{"處方標示": "Each gram contains:"}]) == "basis"
    assert (
        batch.permits["衛署藥製字第049576號"].check_rows(
            [{"處方標示": "Each S.C. tablet contains:"}]
        )
        == "basis"
    )
    with pytest.raises(ValueError):
        PageBatch.model_validate(
            {
                **batch.model_dump(),
                "stops": {next(iter(batch.permits)): next(iter(batch.stops.values()))},
            }
        )
    permit = "衛署藥製字第031762號"
    stop = batch.stops[permit]
    codes = {
        code: spelling
        for item in book.ingredients.values()
        for code, spelling in item.names.items()
    }
    rows = [{"成分代碼": c, "成分名稱": codes[c]} for c in per_gram.mg_by_code]
    clone = book.model_copy(deep=True)
    clone.combinations[-1].stops[permit].rows_sha256 = rows_digest(rows)
    record = {
        "permit": permit,
        "formula_exports": batch.exports[0],
        "facts": [],
        "edges_truncated": False,
        "facts_truncated": False,
        "edges": [
            {"source": 39, "attributes": {"insert_urls": [stop.url]}},
            {"source": 37, "attributes": {"劑型": stop.form}},
        ]
        + [{"source": 43, "attributes": r, "row": i} for i, r in enumerate(rows, 1)],
    }
    result = clone.resolve(record)
    assert (
        result["formulation_stop"] == "narrative"
        and result["page_stop"]["review"] == "unreviewed"
    )
    for change in [
        {"formula_exports": {}},
        {
            "facts": [
                {"origin": "label", "kind": "indication", "document_sha256": "0" * 64}
            ]
        },
        {"edges": record["edges"][1:]},
    ]:
        stopped = clone.resolve({**record, **change})
        assert stopped["mapping"] == "ambiguous" and "page_stop" not in stopped
        assert not stopped["mechanisms"] and not stopped["interaction_queries"]


def test_followup_requires_exact_serving_and_complete_source(monkeypatch):
    import runpy
    from pathlib import Path

    from pharmacy_mcp.domain.models.tw_formulation import ReconciledFormula

    prior, digest = load_profiles("20261214k")
    book, _ = load_profiles("20261214g-formulas")
    batch = book.combinations[-1]
    assert prior.with_formulas(batch, digest) == book
    assert len(batch.permits) == 4
    item = batch.permits["衛署藥製字第030564號"]
    assert item.section == "PDF p.2 成分" and item.basis == "two_capsules"
    assert item.mg_by_code["2808000100"] == "200"
    assert item.check_rows([{"處方標示": "EACH CAPSULE CONTAINS:"}]) == "basis"
    for change in (
        {"basis": "capsule"},
        {"section": "PDF p.1 成分"},
        {"method": "html_section"},
        {"review": "reviewed"},
    ):
        with pytest.raises(ValueError):
            ReconciledFormula.model_validate({**item.model_dump(), **change})
    assert len(batch.permits["內衛藥製字第015313號"].mg_by_code) == 11
    liquid = batch.permits["衛署藥製字第015112號"]
    assert liquid.check_rows([{"處方標示": "EACH 20ML CONTAINS:"}]) == "basis"
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    ops = runpy.run_path(str(scripts / "tw_formulation_followup.py"))
    with pytest.raises(ValueError, match="duplicate"):
        ops["amounts"]([("Acetaminophen", "10"), ("N-Acetyl-p-Aminophenol", "10")])
    with pytest.raises(ValueError, match="Unknown"):
        ops["amounts"]([("Dl-Methylephedring Hydrochloride", "2.5")])
    with pytest.raises(ValueError, match="serving"):
        ops["section_items"](
            "衛署藥製字第029847號", "有效成分及含量Each20mlcontains：Taurine…10mg"
        )


def test_salt_products_require_whole_section_and_exact_basis(monkeypatch):
    import runpy
    from pathlib import Path

    from pharmacy_mcp.domain.models.tw_formulation import SaltFormula

    old, digest = load_profiles("20261214l")
    book, _ = load_profiles("20261214h-formulas")
    batch = book.combinations[-1]
    assert old.with_formulas(batch, digest) == book
    assert len(batch.permits) == 5
    item = batch.permits["衛署藥製字第041495號"]
    assert item.basis == "capsule" and item.mg_by_code["4800002410"] == "10"
    assert item.check_rows([{"處方標示": "EACH CAPSULE(410MG) CONTAINS:"}]) == "basis"
    for field, value in (
        ("salt_code", "4800001020"),
        ("review", "reviewed"),
        ("method", "agent_page_transcription"),
    ):
        with pytest.raises(ValueError):
            SaltFormula.model_validate({**item.model_dump(), field: value})
    rows = [
        {
            "處方標示": "EACH CAPSULE(400MG) CONTAINS:",
            "含量單位": "MG",
            "成分代碼": code,
            "含量": n,
            "含量描述": "",
        }
        for code, n in item.mg_by_code.items()
    ]
    assert item.check_rows(rows) is None
    rows[0]["含量"] = ""
    assert item.check_rows(rows) == "amount"
    rows[0]["成分代碼"] = "4800001020"
    assert item.check_rows(rows) == "component_set"
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    ops = runpy.run_path(str(scripts / "tw_formulation_followup.py"))
    p = "衛署藥製字第011850號"
    text = "有效成分及含量每毫升(mL)含有：NoscapineHCl0.3毫克(mg)。"
    basis, items = ops["section_items"](p, text)
    assert basis == "mL" and ops["amounts"](items) == {"4800002410": "0.3"}
    for changed in (
        text.replace("毫克", "微克"),
        text + "Caffeine",
        text.replace("每毫升", "每五毫升"),
    ):
        with pytest.raises(ValueError):
            ops["section_items"](p, changed)
    with pytest.raises(ValueError, match="duplicate"):
        ops["amounts"]([("Noscapine Hydrochloride", "10"), ("Noscapine HCl", "10")])
    batch = batch.model_copy(deep=True)
    batch.permits["衛署藥製字第039645號"] = item
    with pytest.raises(ValueError, match="baseline"):
        old.with_formulas(batch, digest)


def test_html_day_night_stops_keep_separate_label_columns():
    from pharmacy_mcp.domain.models.tw_formulation import (
        HtmlBatch,
        HtmlStop,
        rows_digest,
    )

    prior, digest = load_profiles("20261214h-formulas")
    book, _ = load_profiles("20261214i-formulas")
    batch = book.combinations[-1]
    assert isinstance(batch, HtmlBatch) and (len(batch.permits), len(batch.stops)) == (
        8,
        33,
    )
    assert prior.with_formulas(batch, digest) == book
    p = "衛署藥製字第047807號"
    stop = batch.stops[p]
    assert stop.separate.day_mg == {"2808000100": "500", "1212002610": "60"}
    assert stop.separate.night_mg == {
        "2808000100": "500",
        "1212002610": "30",
        "0400001610": "25",
    }
    assert batch.stops["衛署藥製字第048659號"].reason == "missing_unit"
    with pytest.raises(ValueError):
        HtmlStop.model_validate({**stop.model_dump(), "separate": None})
    rows = [
        {
            "處方標示": f"Each bag contains:({tag}間型)",
            "成分代碼": code,
            "含量": amount,
            "含量單位": "MG",
            "含量描述": "",
        }
        for tag, group in [("日", stop.separate.day_mg), ("夜", stop.separate.night_mg)]
        for code, amount in group.items()
    ]
    assert not stop.check_rows(rows)
    assert stop.check_rows([*rows, rows[0]]) == "changed_row"
    rows[1]["含量"] = "30"
    assert stop.check_rows(rows) == "changed_row"
    rows[1]["含量"] = "60"
    edges = [
        {"source": 37, "attributes": {"劑型": stop.form}},
        {"source": 39, "attributes": {"insert_urls": [stop.url]}},
    ]
    names = {c: s for i in book.ingredients.values() for c, s in i.names.items()}
    for i, row in enumerate(rows):
        row["成分名稱"] = names[row["成分代碼"]]
        edges.append({"source": 43, "row": i, "attributes": row})
    clone = book.model_copy(deep=True)
    clone.combinations[-1].stops[p].rows_sha256 = rows_digest(rows)
    record = {
        "permit": p,
        "edges": edges,
        "facts": [],
        "facts_truncated": False,
        "edges_truncated": False,
        "formula_exports": batch.exports[-1],
    }
    result = clone.resolve(record)
    assert (
        result["mapping"] == "ambiguous" and result["formulation_stop"] == "day_night"
    )
    assert not result["mechanisms"] and not result["interaction_queries"]
    assert result["page_stop"]["separate"]["scope"] == "label_columns_only"
    for delta in (
        {"formula_exports": {}},
        {"facts_truncated": True},
        {"edges_truncated": True},
    ):
        assert "page_stop" not in clone.resolve({**record, **delta})


def test_html_columns_require_units_and_intact_order(monkeypatch):
    import runpy
    from pathlib import Path

    scripts = Path(__file__).resolve().parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    ops = runpy.run_path(str(scripts / "tw_formulation_html.py"))
    table = "<table><tr><th>每一錠含有：</th><th>日錠</th><th>夜錠</th></tr><tr><td>Diphenhydramine HCl</td><td>-</td><td>25mg</td></tr></table>"
    active = "有效成分及含量每一錠含有：日錠夜錠DiphenhydramineHCl-25mg"

    def parse(html):
        return ops["columns"]("055055", ">1.1</td>" + html + ">1.2</td>", active)

    assert parse(table) == [["DiphenhydramineHCl", "-", "25mg"]]
    for bad in (
        table.replace("日錠", "夜錠"),
        table.replace("<td>-</td>", ""),
        table.replace("<th>", '<th colspan="2">'),
        table + table,
    ):
        with pytest.raises(ValueError):
            parse(bad)
    with pytest.raises(ValueError, match="unit"):
        ops["day_night"]("055055", active, [["DiphenhydramineHCl", "-", "25"]])
    with pytest.raises(ValueError):
        ops["parse_line"]("Acetaminophen...15mgCaffeine...1.5")
    book, _ = load_profiles("20261214i-formulas")
    batch = book.combinations[-1]
    assert (
        batch.permits["衛部藥製字第061472號"].check_rows(
            [{"處方標示": "Each Gram contains:"}]
        )
        == "basis"
    )
    formula = batch.permits["衛署藥製字第038478號"]
    assert len(formula.marks) == 6
    assert formula.check_rows([{"處方標示": formula.marks[0]}]) == "variant_set"


def test_embedded_image_supersedes_only_its_own_matching_stop(monkeypatch):
    import runpy
    from pathlib import Path

    from pharmacy_mcp.domain.models.tw_formulation import EmbeddedFormula

    scripts = Path(__file__).resolve().parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    locate = runpy.run_path(str(scripts / "tw_formulation_embedded.py"))[
        "attachment_url"
    ]
    old, digest = load_profiles("20261214i-formulas")
    book, _ = load_profiles("20261214j-formulas")
    batch = book.combinations[-1]
    p = "衛署藥製字第032026號"
    doc = batch.permits[p]
    assert isinstance(doc, EmbeddedFormula)
    assert old.with_formulas(batch, digest) == book
    assert old.combinations[-1].stops[p].reason == "image"
    assert doc.mg_by_code["2808600900"] == "83.33"
    assert doc.attachment_sha256 != doc.document_sha256
    tag = (
        '<img src="'
        + doc.attachment_url.removeprefix("https://mcp.fda.gov.tw")
        + '" />'
    )

    def html(body):
        return (
            ">有效成分及含量</td><tr><td>"
            + body
            + "</td></tr><td>其他成分(賦形劑)</td>"
        )

    assert locate(html(tag)) == doc.attachment_url
    for body in (
        tag + tag,
        tag + "more",
        tag.replace("/insert", "https://example.org/insert"),
        "",
    ):
        with pytest.raises(ValueError):
            locate(html(body))
    for update in (
        {"review": "approved"},
        {"basis": "tablet"},
        {"attachment_url": doc.url},
        {"last_seen": doc.observed_at},
    ):
        with pytest.raises(ValueError):
            EmbeddedFormula.model_validate({**doc.model_dump(), **update})
    for key in ("document_sha256", "prior_stop_sha256", "rows_sha256"):
        changed = batch.model_copy(deep=True)
        setattr(changed.permits[p], key, "0" * 64)
        with pytest.raises(ValueError, match="image"):
            old.with_formulas(changed, digest)
    changed = old.model_copy(deep=True)
    changed.combinations[-1].stops[p].reason = "missing_unit"
    with pytest.raises(ValueError, match="image"):
        changed.with_formulas(batch, digest)


def test_printed_groups_need_each_complete_serving():
    from pharmacy_mcp.domain.models.tw_formulation import PdfBatch, PrintedFormula

    old, digest = load_profiles("20261214j-formulas")
    book, _ = load_profiles("20261214k-formulas")
    batch = book.combinations[-1]
    assert isinstance(batch, PdfBatch)
    assert (len(batch.permits), len(batch.stops)) == (7, 21)
    assert old.with_formulas(batch, digest) == book
    item = batch.permits["衛署藥製字第016028號"]
    rows = [
        {
            "處方標示": mark,
            "成分代碼": code,
            "含量": value,
            "含量單位": "MG",
            "含量描述": "",
        }
        for mark in item.marks
        for code, value in item.mg_by_code.items()
    ]
    assert item.check_rows(rows) is None
    assert item.check_rows(rows[:4]) == "variant_set"
    assert item.check_rows(rows[:-1]) == "component_set"
    rows[0]["含量"] = "400"
    assert item.check_rows(rows) == "amount"
    for change in (
        {"basis": "capsule"},
        {"marks": None},
        {"heading": "Each 2 tablets contain"},
        {"scope": "single_serving"},
    ):
        with pytest.raises(ValueError):
            PrintedFormula.model_validate({**item.model_dump(), **change})
    extra = batch.permits["衛署藥製字第048170號"]
    assert not extra.valid_link("衛署藥製字第048171號")
    assert extra.valid_link("衛署藥製字第048170號")
    assert len(batch.permits["衛署藥製字第026203號"].mg_by_code) == 8


def test_pdf_difference_needs_current_sources_and_day_night_groups():
    from pharmacy_mcp.domain.models.tw_formulation import PdfStop, rows_digest

    book, _ = load_profiles("20261214k-formulas")
    batch = book.combinations[-1]
    stop = batch.stops["衛署藥製字第016367號"]
    d = stop.difference
    assert (d.registered_mg, d.label_mg) == ("15.000000", "5")
    with pytest.raises(ValueError, match="Identical"):
        PdfStop.model_validate(
            {**stop.model_dump(), "difference": {**d.model_dump(), "label_mg": "15"}}
        )
    current = batch.stops["衛署藥製字第036487號"].difference
    assert current.registered_name == "CARBINOXAMINE MALEATE"
    assert current.label_name == "Chlorpheniramine Maleate"
    row = {
        "成分代碼": current.code,
        "處方標示": "EACH ML CONTAINS:",
        "成分名稱": current.registered_name,
        "含量單位": "MG",
        "含量": "0.124000",
    }
    assert current.matches([row])
    assert not current.matches([{**row, "含量單位": "MCG"}])
    assert not current.matches([row, row])
    p = "衛署藥製字第050166號"
    clone = book.model_copy(deep=True)
    item = clone.combinations[-1].stops[p]
    columns = item.separate
    assert "0400001610" not in columns.day_mg and columns.night_mg["0400001610"] == "25"
    names = {
        c: s
        for ingredient in book.ingredients.values()
        for c, s in ingredient.names.items()
    }
    rows = [
        {
            "處方標示": f"Each {tag} F.C. Caplet Contains：",
            "成分代碼": code,
            "成分名稱": names[code],
            "含量": mg,
            "含量單位": "MG",
            "含量描述": "",
        }
        for tag, parts in (("Day", columns.day_mg), ("Night", columns.night_mg))
        for code, mg in parts.items()
    ]
    item.rows_sha256 = rows_digest(rows)
    edges = [
        {"source": 37, "attributes": {"劑型": item.form}},
        {"source": 39, "attributes": {"insert_urls": [item.url]}},
    ]
    edges.extend(
        {"source": 43, "row": i, "attributes": row} for i, row in enumerate(rows)
    )
    record = {
        "permit": p,
        "edges": edges,
        "edges_truncated": False,
        "facts": [],
        "facts_truncated": False,
        "formula_exports": batch.exports[0],
    }
    result = clone.resolve(record)
    assert result["formulation_stop"] == "day_night" and not result["mechanisms"]
    assert (
        not result["interaction_queries"]
        and result["page_stop"]["separate"]["day_mg"] == columns.day_mg
    )
    for delta in (
        {"formula_exports": {}},
        {"facts_truncated": True},
        {"edges_truncated": True},
    ):
        assert "page_stop" not in clone.resolve({**record, **delta})
    rows[-1]["處方標示"] = rows[0]["處方標示"]
    item.rows_sha256 = rows_digest(rows)
    assert clone.resolve(record)["formulation_stop"] == "changed_row"


def test_all_insert_links_are_required_even_for_duplicate_content():
    from pharmacy_mcp.domain.models.tw_formulation import MultiBatch, MultiFormula

    prior, digest = load_profiles("20261214k-formulas")
    book, _ = load_profiles("20261214l-formulas")
    batch = book.combinations[-1]
    assert isinstance(batch, MultiBatch)
    assert prior.with_formulas(batch, digest) == book
    assert (len(batch.permits), len(batch.stops)) == (9, 10)
    permit = "衛署藥製字第016387號"
    item = batch.permits[permit]
    urls = [d.url for d in item.documents]
    assert len(urls) == 6 and len({d.document_sha256 for d in item.documents}) == 3
    rec = {
        "permit": permit,
        "facts": [],
        "facts_truncated": False,
        "edges_truncated": False,
        "edges": [
            {"source": 37, "attributes": {"劑型": item.form}},
            {"source": 39, "attributes": {"insert_urls": urls}},
        ],
    }
    assert item.source_conflict(rec) is None
    for changed in [urls[:-1], urls[::-1], urls + [urls[0]]]:
        bad = deepcopy(rec)
        bad["edges"][1]["attributes"]["insert_urls"] = changed
        assert item.source_conflict(bad) == "source_or_form"
    assert item.source_conflict({**rec, "edges_truncated": True}) == "source_or_form"
    assert (
        item.source_conflict({**rec, "facts": [{"origin": "label"}]}) == "label_version"
    )
    assert item.source_conflict({**rec, "facts_truncated": True}) == "label_version"
    for change in [
        {"heading": "每錠含"},
        {"url": urls[0]},
        {"mg_by_code": {**item.mg_by_code, "2820000400": "2"}},
    ]:
        bad = item.model_dump()
        bad["documents"][-1].update(change)
        with pytest.raises(ValueError):
            MultiFormula.model_validate(bad)
    bad = batch.model_dump()
    bad["permits"][permit]["documents"][1]["printed_permit"] = "衛署藥製字第016386號"
    with pytest.raises(ValueError):
        MultiBatch.model_validate(bad)


def test_color_variants_need_two_complete_separate_documents():
    from pharmacy_mcp.domain.models.tw_formulation import MultiFormula

    batch = load_profiles("20261214l-formulas")[0].combinations[-1]
    item = batch.permits["衛署藥製字第013666號"]
    rows = [
        {
            "處方標示": mark,
            "成分代碼": "2808000100",
            "含量": "500",
            "含量單位": "MG",
            "含量描述": "",
        }
        for mark in item.marks
    ]
    assert item.check_rows(rows) is None
    assert item.check_rows(rows[:1]) == "variant_set"
    assert item.check_rows(rows + [rows[0]]) == "component_set"
    assert item.check_rows([rows[0], {**rows[1], "含量": "250"}]) == "amount"
    for change in [{"variant": "黃色錠"}, {"document_sha256": item.document_sha256}]:
        bad = item.model_dump()
        bad["documents"][1].update(change)
        with pytest.raises(ValueError):
            MultiFormula.model_validate(bad)
    assert batch.stops["衛署藥製字第031388號"].reason == "title_conflict"
    for key in ["048647", "052574"]:
        assert batch.stops[f"衛署藥製字第{key}號"].reason == "repeated_rows"


def test_extract_is_only_mapped_on_a_verified_product_and_not_a_ddi_query():
    from pharmacy_mcp.application.tw_profile import build_profile
    from pharmacy_mcp.domain.models.tw_formulation import (
        EXTRACT_CODE,
        EXTRACT_NAME,
        ExtractBatch,
    )
    from pharmacy_mcp.domain.models.tw_profile import ProfileFilters
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_graph

    book, _ = load_profiles("20261214m-formulas")
    batch = book.combinations[-1]
    assert isinstance(batch, ExtractBatch)
    assert (len(batch.permits), len(batch.stops)) == (16, 13)
    p = "衛署藥製字第011195號"
    item = batch.permits[p]
    names = {
        code: spelling
        for i in book.ingredients.values()
        for code, spelling in i.names.items()
    }
    assert EXTRACT_CODE not in names
    names[EXTRACT_CODE] = "GLYCYRRHIZA EXTRACT"
    rows = [
        {
            "處方標示": "EACH ML CONTAINS:",
            "成分代碼": code,
            "成分名稱": names[code],
            "含量": mg,
            "含量描述": "",
            "含量單位": "MG",
        }
        for code, mg in item.mg_by_code.items()
    ]
    item.rows_sha256 = rows_digest(rows)
    record = {
        "permit": p,
        "facts": [],
        "facts_truncated": False,
        "edges_truncated": False,
        "formula_exports": batch.exports[0],
        "edges": [
            {"source": 37, "attributes": {"劑型": item.form}},
            {"source": 39, "attributes": {"insert_urls": [item.url]}},
            *[{"source": 43, "row": i, "attributes": r} for i, r in enumerate(rows)],
        ],
    }
    data = build_profile(
        [record, record], book, load_graph(), ProfileFilters(interactor="warfarin"), 5
    )
    result = data["products"][0]
    assert result["mapping"] == "mapped"
    material = result["materials"][EXTRACT_NAME]
    assert material["extract_mg"] == "6" and material["glycyrrhizin_mg"] is None
    assert (
        material["molecular_identity"] is None
        and material["ddi_status"] == "not_assessed"
    )
    assert len(result["mechanisms"]) == 5 and EXTRACT_NAME not in result["mechanisms"]
    assert len(data["ddi"]) == 10 and all(
        q["query"] != EXTRACT_NAME for q in data["ddi"]
    )
    assert data["comparison"]["materials"] == [
        {
            "name": EXTRACT_NAME,
            "registration_match": "same_key",
            "left_code": "9200004401",
            "right_code": "9200004401",
            "left_scope": "registered_extract_only",
            "right_scope": "registered_extract_only",
            "other_names_for_code": [],
            "same_registered_material": True,
            "same_molecular_composition": None,
        }
    ]
    assert data["comparison"]["therapeutic_equivalence"] == "not_assessed"
    for change in [
        {"permit": PERMIT},
        {"formula_exports": {}},
        {"facts_truncated": True},
    ]:
        failed = book.resolve({**record, **change})
        assert (
            failed["mapping"] != "mapped"
            and "materials" not in failed
            and not failed["interaction_queries"]
        )
    extract = next(r for r in rows if r["成分代碼"] == EXTRACT_CODE)
    for field, bad in [
        ("成分名稱", "GLYCYRRHIZINE EXTRACT"),
        ("成分代碼", "9200004405"),
        ("含量", "3"),
    ]:
        before = extract[field]
        extract[field] = bad
        stop = book.resolve(record)
        assert (
            stop["mapping"] != "mapped"
            and not stop["mechanisms"]
            and "materials" not in stop
        )
        extract[field] = before


def test_extract_scopes_and_conflicts_are_not_interchangeable(monkeypatch):
    from pathlib import Path

    from pharmacy_mcp.domain.models.tw_formulation import ExtractFormula, ExtractMulti

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from tw_formulation_extract import amounts, parse_active

    prefix = "有效成分及含量每ml中含有下列成分："
    text = prefix + "GlycyrrhizaExtract……6mg"
    assert amounts(PERMIT, parse_active(text)[1]) == {"9200004401": "6"}
    for bad in [
        text.replace("Extract", "Ext"),
        text.replace("Glycyrrhiza", "Glycyrrhizine"),
        text.replace("6mg", "6mcg"),
        text.replace("每ml", "每10ml"),
        text + "Other…1mg",
    ]:
        with pytest.raises(ValueError):
            amounts(PERMIT, parse_active(bad)[1])
    batch = load_profiles("20261214m-formulas")[0].combinations[-1]
    formula = batch.permits["衛署藥製字第041471號"]
    assert len(formula.marks) == 6
    for change in [
        {"marks": formula.marks[:-1]},
        {"basis": "g"},
        {"latest_at": formula.observed_at},
    ]:
        with pytest.raises(ValueError):
            ExtractFormula.model_validate({**formula.model_dump(), **change})
    multi = batch.permits["衛署藥製字第034303號"].model_dump()
    multi["documents"][-1]["mg_by_code"]["9200004401"] = "3"
    with pytest.raises(ValueError):
        ExtractMulti.model_validate(multi)
    assert (
        batch.stops["衛署藥製字第036457號"].difference.registered_name
        == "CARBINOXAMINE MALEATE"
    )
    assert batch.stops["衛署藥製字第032218號"].reason == "missing_extract"


def test_cough_table_requires_explicit_capsule_column_and_salt(monkeypatch):
    import runpy
    from pathlib import Path

    scripts = Path(__file__).resolve().parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    ops = runpy.run_path(str(scripts / "tw_formulation_cough.py"))
    from tw_formulation_html import columns

    p = "衛署藥輸字第023984號"
    html = ">1.1</td><table><tr><th>有效成分</th><th>1日量(3粒)中</th><th>1粒量中</th><th>說明</th></tr><tr><td>TipepidineHibenzate</td><td>40mg</td><td>13.33mg</td><td></td></tr></table>>1.2</td>"
    active = (
        "有效成分及含量有效成分1日量(3粒)中1粒量中說明TipepidineHibenzate40mg13.33mg"
    )
    table = columns("023984", html, active)
    assert ops["parse_active"](p, active, table)[2] == [
        ("TipepidineHibenzate", "13.33")
    ]
    for word in ("13.33mg", "1粒量中"):
        with pytest.raises(ValueError):
            columns("023984", html.replace(word, ""), active.replace(word, ""))
    with pytest.raises(ValueError, match="unit"):
        ops["parse_active"](p, active, [["TipepidineHibenzate", "40mg", "13.33", ""]])
    with pytest.raises(ValueError, match="Unknown"):
        ops["amounts"](p, [("Tipepidine citrate", "1")])


def test_cough_registration_multiplicity_requires_all_pinned_rows():
    from pharmacy_mcp.domain.models.tw_formulation import CoughBatch

    book, _ = load_profiles("20261214n-formulas")
    batch = book.combinations[-1]
    assert isinstance(batch, CoughBatch)
    assert (len(batch.permits), len(batch.stops)) == (7, 4)
    p = "衛部藥輸字第026488號"
    item = batch.permits[p]
    rows = [
        {
            "source": 37,
            "row": i,
            "attributes": {"劑型": item.form, "製造商名稱": str(i)},
        }
        for i in range(3)
    ]
    record = {"permit": p, "edges": rows, "formula_exports": batch.exports[0]}
    assert not item.matches_forms(record, [item.form] * 3)
    item.manufacturer_rows = {batch.exports[0]["37"]: rows_digest(rows)}
    assert item.matches_forms(record, [item.form] * 3)
    assert not item.matches_forms(record, [item.form])
    assert not item.matches_forms(
        {**record, "formula_exports": batch.exports[1]}, [item.form] * 3
    )
    rows[0]["attributes"]["製造商名稱"] = "changed"
    assert not item.matches_forms(record, [item.form] * 3)
    assert batch.stops["衛署藥製字第041790號"].reason == "salt_basis"
    assert batch.stops["衛署藥製字第033026號"].reason == "repeated_rows"


def test_product_alias_requires_the_entire_observed_product():
    from pharmacy_mcp.domain.models.tw_formulation import ProductNameBatch

    book, _ = load_profiles("20261214o-formulas")
    batch = book.combinations[-1]
    assert isinstance(batch, ProductNameBatch)
    assert (len(batch.permits), len(batch.stops)) == (5, 4)
    permit = "衛署藥製字第033286號"
    item = batch.permits[permit]
    assert item.code not in book.ingredients["caffeine"].names
    names = {
        code: spelling
        for i in book.ingredients.values()
        for code, spelling in i.names.items()
    }
    names[item.code] = item.registered
    rows = [
        {
            "處方標示": "EACH ML CONTAINS:",
            "成分代碼": code,
            "成分名稱": names[code],
            "含量": mg,
            "含量描述": "",
            "含量單位": "MG",
        }
        for code, mg in item.mg_by_code.items()
    ]
    item.rows_sha256 = rows_digest(rows)
    record = {
        "permit": permit,
        "facts": [],
        "facts_truncated": False,
        "edges_truncated": False,
        "formula_exports": batch.exports[0],
        "edges": [
            {"source": 37, "attributes": {"劑型": item.form}},
            {"source": 39, "attributes": {"insert_urls": [item.url]}},
            *[{"source": 43, "row": i, "attributes": r} for i, r in enumerate(rows)],
        ],
    }
    result = book.resolve(record)
    assert result["mapping"] == "mapped"
    assert result["formulation"]["scope"] == "verified_product_only"
    for override in [
        {"permit": "衛署藥製字第000001號"},
        {"formula_exports": {}},
        {
            "facts": [
                {"origin": "label", "kind": "ingredient", "document_sha256": "0" * 64}
            ]
        },
    ]:
        changed = book.resolve({**record, **override})
        assert not changed["mechanisms"] and not changed["interaction_queries"]
        assert (
            next(c for c in changed["components"] if c["raw"]["成分代碼"] == item.code)[
                "ingredient"
            ]
            is None
        )
    rows[0]["含量"] = "123"
    assert book.resolve(record)["formulation_stop"] == "amount"


def test_product_name_evidence_cannot_hide_a_strength_conflict():
    from pharmacy_mcp.domain.models.tw_formulation import ProductNameFormula

    book, _ = load_profiles("20261214o-formulas")
    batch = book.combinations[-1]
    item = batch.permits["衛署藥製字第038769號"]
    assert [proof.cid for proof in item.name_sources] == ["5464025", "3516"]
    wrong = item.model_dump()
    wrong["name_sources"] = wrong["name_sources"][:1]
    with pytest.raises(ValueError):
        ProductNameFormula.model_validate(wrong)
    stop = batch.stops["衛署藥製字第039056號"]
    assert (stop.difference.registered_mg, stop.difference.label_mg) == (
        "0.840000",
        "0.83",
    )
    assert stop.check_rows([{"成分代碼": "unknown"}] * 6) == "changed_row"


def test_rechecked_servings_require_original_basis_and_permit_page():
    from pharmacy_mcp.domain.models.tw_formulation import ServingFormula

    batch = load_profiles("20261214p-formulas")[0].combinations[-1]
    assert (len(batch.permits), len(batch.stops)) == (3, 22)
    liquid = batch.permits["衛署藥製字第016501號"]
    assert liquid.basis == "5mL" and liquid.mg_by_code["2808000100"] == "50"
    rows = [
        {
            "處方標示": "EACH 5ML CONTAINS:",
            "成分代碼": code,
            "含量": v,
            "含量單位": "MG",
            "含量描述": "",
        }
        for code, v in liquid.mg_by_code.items()
    ]
    assert liquid.check_rows(rows) is None
    for row in rows:
        row["處方標示"] = "EACH ML CONTAINS:"
    assert liquid.check_rows(rows) == "basis"
    product = batch.permits["衛署藥製字第019847號"]
    assert product.permit_page == 2 and product.section == "PDF p.1 成分"
    for override in [
        {"permit_page": 1},
        {"latest_sha256": "0" * 64},
        {"latest_at": product.observed_at},
    ]:
        with pytest.raises(ValueError):
            ServingFormula.model_validate({**product.model_dump(), **override})
    assert batch.stops["衛署藥製字第049170號"].reason == "missing_basis"
    assert batch.stops["衛署藥製字第011059號"].reason == "product_title"


def test_rechecked_day_night_requires_exact_separate_columns(monkeypatch):
    monkeypatch.syspath_prepend("scripts")
    from tw_formulation_html import day_night
    from tw_formulation_recheck import capsule

    batch = load_profiles("20261214p-formulas")[0].combinations[-1]
    stop = batch.stops["衛署藥製字第048683號"]
    pair = stop.separate
    assert "0400001610" not in pair.day_mg and pair.night_mg["0400001610"] == "25"
    rows = [
        {
            "處方標示": f"Each {mark} caplet contains：",
            "成分代碼": code,
            "含量": v,
            "含量描述": "",
            "含量單位": "MG",
        }
        for mark, group in (("Day", pair.day_mg), ("Night", pair.night_mg))
        for code, v in group.items()
    ]
    assert stop.check_rows(rows) is None
    rows[-1]["處方標示"] = "Each Day caplet contains："
    assert stop.check_rows(rows) == "changed_row"
    with pytest.raises(ValueError):
        day_night("048683", "", [["DiphenhydramineHCl", "25mg", "－"]])
    with pytest.raises(ValueError):
        capsule(
            "衛署藥製字第047047號",
            "有效成分及含量有效成分及含量：每膠囊中含：Acetaminophen325mg",
        )


def test_aluminum_identity_never_projects_an_aspirin_weight_or_query():
    from pharmacy_mcp.domain.models.tw_formulation import ALUMINUM_NAME

    permit = "衛署藥製字第029243號"
    before = load_profiles("20261214p-formulas")[0]
    after = load_profiles("20261214q-formulas")[0]
    batch = after.combinations[-1]
    item = batch.permits[permit]
    rows = [
        {
            "處方標示": "EACH PACKAGE (GM) CONTAINS:",
            "含量單位": "MG",
            "含量": mg + ".000000",
            "含量描述": mg,
            "成分代碼": code,
            "成分名稱": name,
        }
        for code, name, mg in [
            ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)", "300"),
            ("2808600320", "ASPIRIN ALUMINUM", "333"),
            ("2820000450", "CAFFEINE ANHYDROUS", "83"),
        ]
    ]
    record = {
        "permit": permit,
        "formula_exports": batch.exports[1],
        "facts": [],
        "facts_truncated": False,
        "edges_truncated": False,
        "edges": [
            {"source": 37, "attributes": {"劑型": "散劑"}},
            {"source": 39, "attributes": {"insert_urls": [item.url]}},
            *[
                {"source": 43, "row": i, "attributes": row}
                for i, row in enumerate(rows)
            ],
        ],
    }
    assert before.resolve(record)["formulation_stop"] == "aluminum"
    result = after.resolve(record)
    assert (
        result["mapping"] == "mapped"
        and result["prior_product_check"]["stop"] == "aluminum"
    )
    material = result["materials"][ALUMINUM_NAME]
    assert material["salt_mg"] == "333" and material["aspirin_equivalent_mg"] is None
    assert (
        material["product_unii"] is None and material["reference_unii"] == "E33TS05V6B"
    )
    assert material["synonym_conflict"]["excluded_unii"] == "ED7L5F608H"
    assert {q["query"] for q in result["interaction_queries"]} == {
        "acetaminophen",
        "caffeine",
    }
    assert set(result["mechanisms"]) == {"acetaminophen", "caffeine"}
    for changes in (
        {"formula_exports": {}},
        {"permit": "衛署藥製字第000001號"},
        {"facts_truncated": True},
    ):
        assert after.resolve({**record, **changes})["mapping"] != "mapped"
    rows[1]["成分名稱"] = "ALUMINUM ACETYLSALICYLATE"
    rejected = after.resolve(record)
    assert not rejected["interaction_queries"] and "materials" not in rejected


def test_salt_resolution_requires_unchanged_previous_stop_and_both_records():
    from pharmacy_mcp.domain.models.tw_formulation import AluminumBatch

    book = load_profiles("20261214q-formulas")[0]
    batch = book.combinations[-1]
    permit = "衛署藥製字第034517號"
    prior = book.product_checks.permits[permit]
    item = batch.permits[permit]
    assert item.matches_previous(prior)
    assert not item.matches_previous({**prior, "stop": "salt_conflict"})
    assert not item.matches_previous(None)
    raw = batch.model_dump()
    del raw["references"]["ED7L5F608H-record"]
    with pytest.raises(ValueError):
        AluminumBatch.model_validate(raw)
    assert not item.valid_link("衛署藥製字第020553號")


def test_registered_coating_cannot_be_replaced_with_pure_ascorbic_acid():
    from pharmacy_mcp.domain.models.tw_formulation import DECLARATIONS, PreparationBatch

    book = load_profiles("20261214r-formulas")[0]
    batch = book.combinations[-1]
    assert isinstance(batch, PreparationBatch)
    p = "衛部藥製字第061804號"
    item = batch.permits[p]
    terms = {
        code: label
        for i in book.ingredients.values()
        for code, label in i.names.items()
    }
    assert item.code not in terms
    terms[item.code] = DECLARATIONS[item.code][0]
    rows = [
        {
            "處方標示": "Each tablet contains:",
            "含量單位": "MG",
            "含量": item.mg_by_code[code] + ".000000",
            "含量描述": "",
            "成分代碼": code,
            "成分名稱": terms[code],
        }
        for code in [
            "8816000152",
            "2808000100",
            "4800001010",
            "4800002800",
            "0400000610",
            "8810200400",
            "2820000450",
        ]
    ]
    assert rows_digest(rows) == item.rows_sha256
    record = {
        "permit": p,
        "formula_exports": batch.exports[1],
        "facts": [],
        "facts_truncated": False,
        "edges_truncated": False,
        "edges": [
            {"source": 37, "attributes": {"劑型": item.form}},
            {"source": 39, "attributes": {"insert_urls": [item.url]}},
            *[
                {"source": 43, "row": i, "attributes": row}
                for i, row in enumerate(rows)
            ],
        ],
    }
    result = book.resolve(record)
    assert result["mapping"] == "mapped"
    material = result["materials"]["coated ascorbic acid"]
    assert material["declared_mg"] == "60" and material["pure_ingredient_mg"] is None
    assert not {"ascorbic acid", "coated ascorbic acid"} & {
        q["query"] for q in result["interaction_queries"]
    }
    rows[0]["成分名稱"] = "ASCORBIC ACID (VIT C)"
    stopped = book.resolve(record)
    assert not stopped["mechanisms"] and "materials" not in stopped


def test_preparation_stops_preserve_name_conflicts_and_original_units(monkeypatch):
    monkeypatch.syspath_prepend("scripts")
    from tw_formulation_preparations import parse_ingredients

    from pharmacy_mcp.domain.models.tw_formulation import PreparationBatch

    batch = load_profiles("20261214r-formulas")[0].combinations[-1]
    assert (len(batch.permits), len(batch.stops)) == (3, 6)
    stop = batch.stops["衛署藥製字第013134號"]
    assert stop.reason == "unit_conflict" and stop.label_unit == "mg"
    assert stop.check_rows([{"成分代碼": stop.code, "含量單位": "MG"}]) == "changed_row"
    zero = batch.stops["衛署藥製字第013445號"]
    assert (
        zero.check_rows([{"成分代碼": zero.code, "含量": "0.068000"}]) == "changed_row"
    )
    raw = batch.model_dump()
    keys = raw["stops"]["內衛藥製字第000977號"]["structure_keys"]
    assert keys["10621"] != keys["53477767"]
    keys["10621"] = keys["53477767"]
    with pytest.raises(ValueError, match="Unverified preparation"):
        PreparationBatch.model_validate(raw)
    with pytest.raises(ValueError):
        parse_ingredients(
            "內衛藥製字第001097號", "有效成分及含量每一膠囊中含有：Hesperidine5mg"
        )


def test_declarations_require_exact_salt_form_and_source(monkeypatch):
    monkeypatch.syspath_prepend("scripts")
    from tw_formulation_declarations import parse_declaration

    from pharmacy_mcp.domain.models.tw_formulation import PreparationBatch

    before = load_profiles("20261214r-formulas")[0]
    book = load_profiles("20261214s-formulas")[0]
    batch = book.combinations[-1]
    p = "衛署藥輸字第025270號"
    assert not any(p in b.permits for b in before.formula_batches())
    item = batch.permits[p]
    assert item.form == "軟膠囊劑" and item.reference_unii == "T3557LWB27"
    assert item.mg_by_code[item.code] == "1"
    assert not item.model_copy(update={"form": "膠囊劑"}).compatible_form()
    with pytest.raises(ValueError):
        parse_declaration(p, "有效成分及含量每顆膠囊中含有下列成分：Fursultiamine1mg")
    raw = batch.model_dump()
    raw["permits"][p]["reference_unii"] = "S3V868548T"
    with pytest.raises(ValueError):
        PreparationBatch.model_validate(raw)


def test_box_and_product_conflicts_do_not_follow_a_changed_link_or_name():
    batch = load_profiles("20261214s-formulas")[0].combinations[-1]
    p = "衛署藥製字第043831號"
    stop = batch.stops[p]
    assert stop.reason == "product_name_conflict"
    attrs = {k: pair[0] for k, pair in stop.differences.items() if k != "申請商名稱"}
    attrs.update(
        {"劑型": "錠劑", "許可證種類": "製　劑", "藥品類別": "醫師藥師藥劑生指示藥品"}
    )
    link = {"insert_urls": [stop.url], "box_urls": [stop.box.url]}
    record = {
        "permit": p,
        "formula_exports": batch.exports[0],
        "facts": [],
        "edges_truncated": False,
        "edges": [
            {"source": 37, "attributes": attrs},
            {"source": 39, "attributes": link},
        ],
    }
    assert stop.source_conflict(record) is None
    link["box_urls"] = []
    assert stop.source_conflict(record) == "box_version"
    link["box_urls"] = [stop.box.url]
    attrs["中文品名"] = stop.differences["中文品名"][1]
    assert stop.source_conflict(record) == "product_version"
    other = batch.stops["衛署藥製字第036501號"]
    assert other.differences["4800002800"] == (
        "POTASSIUM GUAIACOLSULFONATE",
        "Potassium Guaiacol Sulfate",
    )
    assert other.box.url != stop.box.url


def test_day_night_selection_checks_both_groups_and_never_pools():
    from pharmacy_mcp.application.tw_profile import build_profile
    from pharmacy_mcp.domain.models.tw_profile import ProfileFilters
    from pharmacy_mcp.infrastructure.providers.ddi import load_graph

    book = load_profiles("20261214t-formulas")[0]
    batch = book.combinations[-1]
    p = "衛署藥製字第047807號"
    timed = batch.portions[p]
    terms = {
        c: t
        for ingredient in book.ingredients.values()
        for c, t in ingredient.names.items()
    }
    rows = [
        {
            "處方標示": mark,
            "成分代碼": code,
            "成分名稱": terms[code],
            "含量單位": "MG",
            "含量": amount + ".000000",
            "含量描述": "",
        }
        for mark, group in zip(timed.marks, [timed.day_mg, timed.night_mg], strict=True)
        for code, amount in group.items()
    ]
    assert rows_digest(rows) == timed.rows_sha256
    r = {
        "permit": p,
        "formula_exports": batch.exports[1],
        "facts": [],
        "facts_truncated": False,
        "edges_truncated": False,
        "edges": [
            {"source": 37, "attributes": {"劑型": timed.form}},
            {"source": 39, "attributes": {"insert_urls": [timed.documents[0].url]}},
            *[
                {"source": 43, "row": i, "attributes": row}
                for i, row in enumerate(rows)
            ],
        ],
    }
    assert book.resolve(r)["mapping"] == "ambiguous"
    day = book.resolve(r, "day")
    night = book.resolve(r, "night")
    assert day["permit_mapping"] == night["permit_mapping"] == "ambiguous"
    assert day["components"][1]["raw"]["含量"] == "60.000000"
    assert night["components"][1]["raw"]["含量"] == "30.000000"
    assert (
        "diphenhydramine" in night["mechanisms"]
        and "diphenhydramine" not in day["mechanisms"]
    )
    assert not night["us_references"] and not day["us_references"]
    other = deepcopy(r)
    other["permit"] = "未知"
    other["edges"] = []
    data = build_profile(
        [other, r],
        book,
        load_graph(),
        ProfileFilters(
            compare_permit=p, compare_portion="night", interactor="warfarin"
        ),
        10,
    )
    assert data["comparison"]["status"] == "insufficient_mapping"
    assert len(data["ddi"]) == 3 and all(d["portion"] == "night" for d in data["ddi"])
    assert "portion" not in data["products"][0]
    rows[-1]["含量"] = "20.000000"
    assert not book.resolve(r, "day")["mechanisms"]
    rows[-1]["含量"] = "25.000000"
    r["edges"] = r["edges"][:4]
    stopped = book.resolve(r, "day")
    assert (
        stopped["mapping"] != "mapped"
        and not stopped["interaction_queries"]
        and "timed_label" not in stopped
    )


def test_pack_requires_explicit_weight_and_exact_per_gram_values(monkeypatch):
    monkeypatch.syspath_prepend("scripts")
    from tw_formulation_portions import pack_amounts

    from pharmacy_mcp.domain.models.tw_formulation import PortionBatch

    batch = load_profiles("20261214t-formulas")[0].combinations[-1]
    item = batch.permits["衛署藥製字第057190號"]
    assert item.pack_g == "5" and item.mg_by_code["8816000102"] == "125"
    with pytest.raises(ValueError, match="Unverified pack weight"):
        pack_amounts("有效成分及含量每包含：Ascorbicacid125mg", "每包5公克")
    rows = [
        {
            "處方標示": "Each gm contains:",
            "含量單位": "MG",
            "含量描述": "",
            "成分代碼": code,
            "成分名稱": item.registered if code == item.code else "",
            "含量": value,
        }
        for code, value in zip(
            item.mg_by_code, ["65", "1", "3", "7.5", "0.4", "25"], strict=True
        )
    ]
    assert item.check_rows(rows) is None
    rows[-1]["含量"] = "24.999999"
    assert item.check_rows(rows) == "amount"
    raw = batch.model_dump()
    raw["portions"]["衛署藥製字第055055號"]["marks"] = (
        "Each tablet contains",
        "Each F.C. tablet contains：",
    )
    with pytest.raises(ValueError, match="Unverified pack"):
        PortionBatch.model_validate(raw)


def test_liquid_checks_both_flavors_before_exposing_materials():
    book = load_profiles("20261214u-formulas")[0]
    batch = book.combinations[-1]
    p = "衛署藥製字第010743號"
    item = batch.permits[p]
    names = {
        code: term
        for ingredient in book.ingredients.values()
        for code, term in ingredient.names.items()
    }
    assert "9200004405" not in names
    names["9200004405"] = "GLYCYRRHIZAE EXTRACT"
    rows = [
        {
            "處方標示": mark,
            "成分代碼": code,
            "成分名稱": names[code],
            "含量單位": "MG",
            "含量": mg,
            "含量描述": "",
        }
        for mark in item.marks
        for code, mg in [
            ("0400000810", "0.120000"),
            ("1212001813", "0.495000"),
            ("2820000450", "1.500000"),
            ("2808000100", "15.000000"),
            ("4800001420", "2.490000"),
            ("9200004405", "6.000000"),
        ]
    ]
    assert rows_digest(rows) == item.rows_sha256
    assert item.check_rows(rows) is None
    assert item.materials()["glycyrrhizae extract"]["extract_mg"] == "6"
    assert item.materials()["glycyrrhizae extract"]["glycyrrhizin_mg"] is None
    rows[-1]["含量"] = "6.000001"
    assert item.check_rows(rows) == "amount"
    rows[-1]["成分名稱"] = "GLYCYRRHIZA EXTRACT"
    assert item.check_rows(rows) == "name_mismatch"
    assert item.check_rows(rows[:6]) == "variant_set"
    assert item.check_rows(rows[:6] * 2) == "variant_set"


def test_liquid_keeps_the_denominator_and_multiple_materials(monkeypatch):
    monkeypatch.syspath_prepend("scripts")
    from tw_formulation_liquids import amounts

    from pharmacy_mcp.domain.models.tw_formulation import LiquidBatch

    batch = load_profiles("20261214u-formulas")[0].combinations[-1]
    p = "內衛藥製字第008544號"
    item = batch.permits[p]
    assert item.basis == "100mL" and item.heading == "每100cc中含有"
    assert (
        item.check_rows(
            [
                {"成分代碼": code, "成分名稱": term, "處方標示": "EACH ML CONTAINS:"}
                for code, (term, _) in item.local_terms().items()
            ]
        )
        == "basis"
    )
    materials = item.materials()
    assert materials["glycyrrhiza extract"]["extract_mg"] == "50"
    salt = materials["methoxyphenamine hydrochloride"]
    assert (
        salt["declared_mg"] == "100"
        and salt["product_unii"] is None
        and salt["ddi_status"] == "not_assessed"
    )
    assert set(materials) == {"glycyrrhiza extract", "methoxyphenamine hydrochloride"}
    raw = batch.model_dump()
    raw["permits"][p]["basis"] = "mL"
    with pytest.raises(ValueError):
        LiquidBatch.model_validate(raw)
    with pytest.raises(ValueError):
        amounts("033287", "有效成分及含量每毫升含有GlycyrrhizineExtract……6mg", {})
    stopped = batch.stops["內衛藥製字第014467號"]
    assert stopped.differences["9200004401"] == ("2 mg/25 mL", "0.2 mg/mL")
    assert (
        stopped.check_rows(
            [
                {
                    "處方標示": "EACH 25ML CONTAINS:",
                    "成分代碼": "9200004401",
                    "含量": "5.000000",
                    "含量單位": "MG",
                }
            ]
        )
        == "changed_row"
    )


def test_package_agreement_does_not_correct_a_label_typo():
    batch = load_profiles("20261214u-formulas")[0].combinations[-1]
    stop = batch.stops["衛部藥製字第058952號"]
    assert stop.reason == "spelling" and len(stop.boxes) == 1
    assert stop.differences["1212001710"][1] == "Methoxyphenamine HC1"
    assert stop.box_mg_by_code["1212001710"] == "2.0" and len(stop.box_mg_by_code) == 8
    assert stop.check_rows([]) == "package_amount"
