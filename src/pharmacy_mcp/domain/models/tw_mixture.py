"""Same-permit comparison of registered rows and printed mass, units and extracts."""

from decimal import Decimal
from typing import Any, Literal

from pydantic import AwareDatetime, Field

from pharmacy_mcp.domain.models.tw_experimental import Abstract, Strict
from pharmacy_mcp.domain.models.tw_formulation import (
    ALUMINUM_CODES,
    ALUMINUM_NAME,
    Amount,
    Code,
    Digest,
    RegistryObservation,
    aluminum_material,
    rows_digest,
    valid_aluminum_sources,
)
from pharmacy_mcp.domain.models.tw_preparation import Panel

ANTICOL = "衛署藥製字第032102號"
YULUAN = "衛署藥製字第045968號"
CHINTENG = "衛署藥製字第048194號"


class CheckedPanel(Panel):
    rechecked_at: AwareDatetime


class Herb(Strict):
    name: str
    local_name: str
    ratio: Literal["5:1", "3.75:1"] | None


class MixtureSource(Strict):
    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    title: str
    form: str
    rows_sha256: Digest
    lifecycle_by_export: dict[Digest, Digest] = Field(min_length=2, max_length=2)
    documents: list[CheckedPanel]

    def matches_source(
        self,
        record: dict[str, Any],
        components: list[dict[str, Any]],
        codes: set[str],
        versions: set[tuple[str, str]],
        *,
        groups: int = 1,
    ) -> bool:
        edges = record["edges"]
        rows = [c["raw"] for c in components]
        anchors = [
            {"source": e["source"], "attributes": e["attributes"]}
            for e in edges
            if e["source"] in (36, 37)
        ]
        inserts = [d.url for d in self.documents if d.role == "insert"]
        boxes = [d.url for d in self.documents if d.role != "insert"]
        return not (
            record["edges_truncated"]
            or record["facts_truncated"]
            or len(rows) != len(codes) * groups
            or {r["成分代碼"] for r in rows} != codes
            or len({c["row"] for c in components}) != len(rows)
            or rows_digest(rows) != self.rows_sha256
            or rows_digest(anchors)
            != self.lifecycle_by_export.get(record["formula_exports"]["37"])
            or any(
                e["attributes"].get("中文品名") != self.title
                or e["attributes"].get("劑型") != self.form
                for e in anchors
            )
            or [
                (e["attributes"].get("insert_urls"), e["attributes"].get("box_urls"))
                for e in edges
                if e["source"] == 39
            ]
            != [(inserts, boxes)]
            or any(
                f.get("origin") == "label"
                and (f.get("url"), f.get("document_sha256")) not in versions
                for f in record["facts"]
            )
        )


class Mixture(MixtureSource):
    basis: Literal["per_gram", "per_ml"]
    label_mg: dict[Code, Amount]
    herbs: dict[Code, Herb]
    declared_noscapine_mg: Amount | None
    stop: Literal["unit_conflict", "herb_spelling"] | None
    finding: str
    next_step: str

    def bound(self, permit: str) -> bool:
        inserts = [d for d in self.documents if d.role == "insert"]
        panels = [d for d in self.documents if d.role == "active_list"]
        liquid = permit == ANTICOL
        count = 3 if liquid else 1
        if (
            len(inserts) != count
            or len(panels) != count
            or len({d.url for d in self.documents}) != (8 if liquid else 2)
            or len({d.document_sha256 for d in self.documents}) != len(self.documents)
            or any(d.rechecked_at <= d.observed_at for d in self.documents)
            or not self.herbs.keys() < self.label_mg.keys()
            or len({h.name.lower() for h in self.herbs.values()}) != len(self.herbs)
            or any(Decimal(mg) <= 0 for mg in self.label_mg.values())
        ):
            return False
        if liquid:
            return (
                self.stop == "unit_conflict"
                and self.basis == "per_ml"
                and self.form == "液劑"
                and self.label_mg.get("5610000101") == "0.011"
                and len(self.label_mg) == 5
                and self.declared_noscapine_mg is None
            )
        if (
            self.basis != "per_gram"
            or self.form != "內服顆粒劑"
            or len(self.herbs) != 7
        ):
            return False
        if permit == YULUAN:
            return (
                self.stop == "herb_spelling"
                and len(self.label_mg) == 11
                and "1212003611" in self.herbs
                and self.herbs["1212003611"].name == "Epherae herba extract"
                and self.declared_noscapine_mg is None
            )
        return (
            permit == CHINTENG
            and self.stop is None
            and len(self.label_mg) == 12
            and self.label_mg.get("4800002410") == "3.02"
            and self.declared_noscapine_mg == "2.67"
            and {k: h.ratio for k, h in self.herbs.items() if h.ratio}
            == {
                "1212003611": "3.75:1",
                "9200032100": "5:1",
                "9200095200": "5:1",
                "9200015013": "5:1",
            }
        )

    def matches(self, record: dict[str, Any], components: list[dict[str, Any]]) -> bool:
        if not self.matches_source(
            record,
            components,
            set(self.label_mg),
            {(d.url, d.document_sha256) for d in self.documents if d.role == "insert"},
        ):
            return False
        rows = [c["raw"] for c in components]
        mark = {
            CHINTENG: "Each gm contains:",
            ANTICOL: "EACH ML CONTAINS:",
            YULUAN: "EACH GM CONTAINS：",
        }[record["permit"]]
        for c in components:
            row = c["raw"]
            code = row["成分代碼"]
            unit = (
                "ML" if self.stop == "unit_conflict" and code == "5610000101" else "MG"
            )
            if (
                row["處方標示"] != mark
                or row["含量單位"] != unit
                or Decimal(row["含量"]) != Decimal(self.label_mg[code])
                or c["mapping_status"]
                != ("uncurated_code" if code in self.herbs else "matched")
            ):
                return False
            if not self.stop:
                herb = self.herbs.get(code)
                expected = f"({herb.ratio})" if herb and herb.ratio else ""
                if code == "4800002410":
                    expected = f"(eq. to NOSCAPINE {self.declared_noscapine_mg}MG)"
                if row["含量描述"] != expected:
                    return False
        return len({c["ingredient"] for c in components if c["ingredient"]}) == len(
            rows
        ) - len(self.herbs)

    def materials(self) -> dict[str, dict[str, Any]]:
        if self.stop:
            return {}
        return {
            item.name.lower() + (" extract" if item.ratio else ""): {
                "code": code,
                "scope": "registered_material_only",
                "basis": self.basis,
                "declared_mg": self.label_mg[code],
                "local_name": item.local_name,
                "extract_ratio": item.ratio,
                "molecular_identity": None,
                "pure_ingredient_mg": None,
                "product_unii": None,
                "target": None,
                "ddi_status": "not_assessed",
            }
            for code, item in self.herbs.items()
        }


NETSURYU = "衛署藥輸字第025057號"
KAZERYU = "衛署藥輸字第025415號"


class ExtractInput(Strict):
    name: str
    local_name: str
    per_sachet_g: Amount | None
    three_sachets_g: Amount


class NestedExtract(MixtureSource):
    """One declared extract with raw material inputs, never seven extra doses."""

    basis: Literal["per_sachet", "three_sachets"]
    sachet_g: Literal["1.1"]
    prior_sha256: Digest
    prior_at: AwareDatetime
    recheck_sha256: Digest
    section_sha256: Digest
    visible_sha256: Digest
    parent_code: Literal["9200033901"]
    registered_name: Literal["KAKKONTOO EXTRACT"]
    label_name: Literal["Kakkonto Extract"]
    inputs: dict[Code, ExtractInput] = Field(min_length=7, max_length=7)
    per_sachet_mg: dict[Code, Amount] | None
    three_sachets_mg: dict[Code, Amount] = Field(min_length=6, max_length=6)
    nonadditive_codes: list[Code]
    stop: Literal["missing_sachet_panel"] | None
    finding: str
    next_step: str

    def bound(self, permit: str) -> bool:
        both = permit == NETSURYU
        roles = (
            ["active_list", "appearance", "active_list"]
            if both
            else ["active_list"] * 4
        )
        if (
            permit not in {NETSURYU, KAZERYU}
            or self.form != "顆粒劑"
            or [d.role for d in self.documents] != ["insert", *roles]
            or self.documents[0].url != "https://mcp.fda.gov.tw/exportpdf/" + permit
            or len({d.url for d in self.documents}) != len(self.documents)
            or len({d.document_sha256 for d in self.documents}) != len(self.documents)
            or self.prior_at >= self.documents[0].observed_at
            or any(d.rechecked_at <= d.observed_at for d in self.documents)
            or self.inputs.keys() & self.three_sachets_mg.keys()
            or len({x.name.lower() for x in self.inputs.values()}) != 7
            or self.three_sachets_mg.get(self.parent_code) != "1500"
            or any(Decimal(n) <= 0 for n in self.three_sachets_mg.values())
            or any(Decimal(i.three_sachets_g) <= 0 for i in self.inputs.values())
        ):
            return False
        single = self.per_sachet_mg
        if not both:
            return (
                self.stop == "missing_sachet_panel"
                and self.basis == "three_sachets"
                and single is None
                and not self.nonadditive_codes
                and all(i.per_sachet_g is None for i in self.inputs.values())
            )
        return bool(
            self.stop is None
            and self.basis == "per_sachet"
            and single
            and single.keys() == self.three_sachets_mg.keys()
            and single[self.parent_code] == "500"
            and all(Decimal(n) > 0 for n in single.values())
            and all(
                i.per_sachet_g
                and Decimal(i.per_sachet_g) * 3 == Decimal(i.three_sachets_g)
                for i in self.inputs.values()
            )
            and sorted(
                code
                for code, n in single.items()
                if Decimal(n) * 3 != Decimal(self.three_sachets_mg[code])
            )
            == self.nonadditive_codes
            == ["0400000810", "2808600900", "2820000450"]
        )

    def matches(self, record: dict[str, Any], components: list[dict[str, Any]]) -> bool:
        codes = self.inputs.keys() | self.three_sachets_mg.keys()
        versions = {
            self.prior_sha256,
            self.documents[0].document_sha256,
            self.recheck_sha256,
        }
        if not self.matches_source(
            record, components, codes, {(self.documents[0].url, h) for h in versions}
        ):
            return False
        mark = (
            "EACH SACHET CONTAINS：" if self.per_sachet_mg else "each sachet contains:"
        )
        for c in components:
            row = c["raw"]
            code = row["成分代碼"]
            child = self.inputs.get(code)
            parent = code == self.parent_code
            if (
                row["處方標示"] != ("" if child else mark)
                or row["含量單位"] != ("GM" if child else "MG")
                or row["含量描述"]
                or (parent and row["成分名稱"] != self.registered_name)
                or (child and row["成分名稱"] != child.name)
                or c["mapping_status"]
                != ("uncurated_code" if child or parent else "matched")
            ):
                return False
            if self.per_sachet_mg:
                amount = child.per_sachet_g if child else self.per_sachet_mg[code]
                if amount is None or Decimal(row["含量"]) != Decimal(amount):
                    return False
        return len({c["ingredient"] for c in components if c["ingredient"]}) == 5

    def materials(self) -> dict[str, dict[str, Any]]:
        if self.stop or not self.per_sachet_mg:
            return {}
        base = {
            "basis": "per_sachet",
            "molecular_identity": None,
            "pure_ingredient_mg": None,
            "product_unii": None,
            "target": None,
            "ddi_status": "not_assessed",
        }
        return {
            self.registered_name.lower(): {
                **base,
                "code": self.parent_code,
                "local_name": "葛根湯萃取物",
                "scope": "registered_material_only",
                "declared_mg": self.per_sachet_mg[self.parent_code],
                "input_codes": list(self.inputs),
            },
            **{
                x.name.lower(): {
                    **base,
                    "code": code,
                    "local_name": x.local_name,
                    "scope": "extract_input",
                    "parent_code": self.parent_code,
                    "input_g": x.per_sachet_g,
                    "add_to_product_mass": False,
                }
                for code, x in self.inputs.items()
            },
        }


LONGCOSO = "衛署藥製字第000977號"
CHISO = "衛署藥製字第027415號"


class StructureLookup(Strict):
    query: str
    url: str
    observed_at: AwareDatetime
    document_sha256: Digest
    cid: int
    inchikey: str
    scope: Literal["name_only"]


class BorneolCheck(MixtureSource):
    """Scope to the printed material. No product stereochemistry assignment."""

    registry: list[StructureLookup]
    registered_codes: list[Code]
    product_isomer: None
    prior_sha256: Digest | None = None
    prior_at: AwareDatetime | None = None
    recheck_sha256: Digest | None = None
    section_sha256: Digest | None = None
    basis: Literal["per_gram", "per_0.3_gram"]
    label_mg: dict[str, Amount]
    stop: Literal["stereochemistry", "extra_label_ingredient"]
    finding: str
    next_step: str

    def bound(self, permit: str) -> bool:
        if (
            [d.role for d in self.documents] != ["insert", "active_list"]
            or any(d.rechecked_at <= d.observed_at for d in self.documents)
            or self.form != "散劑"
            or len(set(self.registered_codes)) != 5
            or "5616000400" not in self.registered_codes
            or [r.cid for r in self.registry] != [64685, 6552009, 1201518]
            or len({r.inchikey for r in self.registry}) != 3
        ):
            return False
        if permit == LONGCOSO:
            return bool(
                self.stop == "stereochemistry"
                and self.basis == "per_gram"
                and self.label_mg.get("Borneol") == "33.33"
                and len(self.label_mg) == 5
                and self.prior_sha256
                and self.prior_at
                and self.prior_at < self.documents[0].observed_at
                and self.recheck_sha256
                and self.section_sha256
            )
        return (
            permit == CHISO
            and self.stop == "extra_label_ingredient"
            and self.basis == "per_0.3_gram"
            and self.label_mg.get("Moschus") == "0.1"
            and self.label_mg.get("Liquorice") == "16.0"
            and len(self.label_mg) == 6
            and not any(
                (
                    self.prior_sha256,
                    self.prior_at,
                    self.recheck_sha256,
                    self.section_sha256,
                )
            )
        )

    def matches(self, record: dict[str, Any], components: list[dict[str, Any]]) -> bool:
        insert = self.documents[0]
        versions = {
            (insert.url, h)
            for h in (self.prior_sha256, insert.document_sha256, self.recheck_sha256)
            if h
        }
        return self.matches_source(
            record, components, set(self.registered_codes), versions
        )

    def materials(self) -> dict[str, dict[str, Any]]:
        return {}


SUPERMON = "衛署藥製字第001343號"
CAPSULE_NAMES = {
    "dl-methionine": {"4020101503": "METHIONINE DL-"},
    "cyanocobalamin": {"8811200300": "CYANOCOBALAMIN (VIT B12)"},
}


class CapsulePanel(MixtureSource):
    """Preserve both printed units and the separate foil identity check."""

    basis: Literal["per_capsule"]
    label_mg: dict[Code, Amount]
    label_mcg: dict[Code, Amount]
    stop: None
    finding: str
    next_step: str

    def bound(self, permit: str) -> bool:
        return (
            permit == SUPERMON
            and self.form == "膠囊劑"
            and self.stop is None
            and [d.role for d in self.documents] == ["insert", "appearance"]
            and all(d.observed_at < d.rechecked_at for d in self.documents)
            and len(self.label_mg) == 8
            and self.label_mg.get("4020101503") == "200"
            and self.label_mcg == {"8811200300": "10"}
            and not self.label_mg.keys() & self.label_mcg.keys()
        )

    def matches(self, record: dict[str, Any], components: list[dict[str, Any]]) -> bool:
        insert = self.documents[0]
        expected = {
            code: (unit, Decimal(value))
            for unit, amounts in (("MG", self.label_mg), ("MCG", self.label_mcg))
            for code, value in amounts.items()
        }
        return (
            self.bound(record["permit"])
            and self.matches_source(
                record,
                components,
                set(expected),
                {(insert.url, insert.document_sha256)},
            )
            and len({c["ingredient"] for c in components}) == len(expected)
            and all(
                c["mapping_status"] == "matched"
                and c["ingredient"]
                and c["raw"]["處方標示"] == "EACH CAPSULE CONTAINS:"
                and (c["raw"]["含量單位"], Decimal(c["raw"]["含量"]))
                == expected[c["raw"]["成分代碼"]]
                for c in components
            )
        )

    def materials(self) -> dict[str, dict[str, Any]]:
        return {}


YCOLE = "內衛藥製字第000050號"
ETHYLCARBONATE = "quinine ethylcarbonate"
# Registered basis, printed basis, stop, number of registered ingredients.
PANEL_SCOPE = {
    YCOLE: ("per_gram", "per_gram", None, 7),
    "內衛成製字第000141號": ("per_tablet", "per_tablet", "extra_label_ingredient", 10),
    "內衛藥製字第010317號": ("per_bag", "per_bag", "spelling", 8),
    "衛署藥製字第010648號": ("per_capsule", "per_capsule", "spelling", 5),
    "衛部藥輸字第028248號": ("per_pack", "three_packs", "missing_sachet_panel", 8),
}


class NameCheck(Strict):
    query: str
    cid: int | None
    terms: list[str]
    scope: Literal["synonyms_only", "no_cid_returned"]
    url: str
    document_sha256: Digest
    observed_at: AwareDatetime


class PanelRow(Strict):
    """Side-by-side transcription. Only a matched panel licenses a crosswalk."""

    code: Code | None
    registered_mg: Amount | None
    printed_name: str
    printed_mg: Amount
    status: Literal[
        "matched",
        "comparison_only",
        "label_only",
        "unresolved_spelling",
        "different_basis",
    ]


class PanelReview(MixtureSource):
    registered_basis: str
    printed_basis: str
    panels: list[PanelRow]
    registry: list[NameCheck]
    attachments: list[CheckedPanel]
    nonadditive_codes: list[Code] = Field(default_factory=list)
    prior_sha256: Digest | None = None
    prior_at: AwareDatetime | None = None
    visible_sha256: Digest | None = None
    recheck_sha256: Digest | None = None
    stop: Literal["extra_label_ingredient", "spelling", "missing_sachet_panel"] | None
    finding: str
    next_step: str

    def bound(self, permit: str) -> bool:
        registered = {r.code: r for r in self.panels if r.code}
        extra = [r for r in self.panels if not r.code]
        versions = [
            self.visible_sha256,
            self.prior_sha256,
            self.recheck_sha256,
            self.prior_at,
        ]
        docs = [*self.documents, *self.attachments]
        if (
            PANEL_SCOPE.get(permit)
            != (self.registered_basis, self.printed_basis, self.stop, len(registered))
            or not self.documents
            or self.documents[0].role != "insert"
            or len({d.url for d in docs}) != len(docs)
            or any(d.observed_at >= d.rechecked_at for d in docs)
            or len(self.panels) != len(registered) + len(extra)
            or not self.registry
            or any(
                (ref.cid is None) != (ref.scope == "no_cid_returned")
                or bool(ref.terms) != bool(ref.cid)
                for ref in self.registry
            )
            or any(
                not row.registered_mg or Decimal(row.registered_mg) <= 0
                for row in registered.values()
            )
            or any(Decimal(row.printed_mg) <= 0 for row in self.panels)
        ):
            return False
        if self.printed_basis == "three_packs":
            return (
                all(versions)
                and not extra
                and self.documents[0].url
                == "https://mcp.fda.gov.tw/exportpdf/" + permit
                and [d.role for d in docs]
                == [
                    "insert",
                    "active_list",
                    "active_list",
                    "appearance",
                    "active_list",
                    "active_list",
                    "nominal_only",
                    "active_list",
                ]
                and len(self.attachments) == 3
                and all(r.status == "different_basis" for r in self.panels)
                and sorted(
                    k
                    for k, v in registered.items()
                    if v.registered_mg
                    and Decimal(v.registered_mg) * 3 != Decimal(v.printed_mg)
                )
                == self.nonadditive_codes
                == ["4800001420", "8810101100"]
            )
        if (
            any(versions)
            or self.attachments
            or self.nonadditive_codes
            or len(docs) != (2 if permit == "衛署藥製字第010648號" else 1)
            or any(v.registered_mg != v.printed_mg for v in registered.values())
        ):
            return False
        if self.stop == "extra_label_ingredient":
            return (
                len(extra) == 1
                and extra[0].status == "label_only"
                and extra[0].registered_mg is None
                and extra[0].printed_name == "Chlorpheniramine Maleate"
                and extra[0].printed_mg == "0.8"
                and all(r.status == "comparison_only" for r in registered.values())
            )
        if extra:
            return False
        if self.stop == "spelling":
            conflict = "4800000710" if len(docs) == 2 else "2808000100"
            return (
                conflict in registered
                and all(
                    row.status
                    == (
                        "unresolved_spelling" if code == conflict else "comparison_only"
                    )
                    for code, row in registered.items()
                )
                and any(
                    x.scope == "no_cid_returned"
                    and x.query.casefold()
                    == registered[conflict].printed_name.casefold()
                    for x in self.registry
                )
            )
        return (
            all(r.status == "matched" for r in self.panels)
            and [x.cid for x in self.registry] == [1983, 6975516, 3034034]
            and "0820000620" in registered
            and registered["0820000620"].printed_name == "Quinine Ethyl Carbonate"
            and registered["0820000620"].printed_mg == "40"
            and self.form == "內服顆粒劑"
        )

    def matches(self, record: dict[str, Any], components: list[dict[str, Any]]) -> bool:
        doc = self.documents[0]
        versions = {
            (doc.url, h)
            for h in (doc.document_sha256, self.prior_sha256, self.recheck_sha256)
            if h
        }
        amounts = {
            r.code: r.registered_mg for r in self.panels if r.code and r.registered_mg
        }
        if not self.bound(record["permit"]) or not self.matches_source(
            record, components, set(amounts), versions
        ):
            return False
        if not self.stop and (
            any(
                c["mapping_status"] != "matched"
                or c["raw"]["處方標示"] != "EACH GM CONTAINS:"
                for c in components
            )
            or len({c["ingredient"] for c in components}) != len(components)
        ):
            return False
        return all(
            r["含量單位"] == "MG"
            and Decimal(r["含量"]) == Decimal(amounts[r["成分代碼"]])
            for r in (c["raw"] for c in components)
        )

    def materials(self) -> dict[str, dict[str, Any]]:
        return {}


TEIRIA = "衛署藥製字第032024號"
GRIPPETIN = "衛署藥製字第003971號"
VIKEN = "衛署藥輸字第025742號"
EDITION_SCOPE = {
    TEIRIA: (None, 5, "insert active_list"),
    GRIPPETIN: ("insert_conflict", 8, "insert insert active_list"),
    VIKEN: ("missing_label_ingredient", 6, "insert active_list active_list"),
    "衛署藥製字第035004號": ("potency_basis", 7, "insert"),
    "衛署藥製字第028346號": ("spelling", 8, "insert"),
    "內衛成製字第003343號": ("spelling", 5, "insert"),
    "內衛成製字第003774號": ("extra_label_ingredient", 6, "insert appearance"),
}
PACK_NAMES = {
    "2808600200": "Aspirin Aluminum",
    "2808000100": "Acetaminophen",
    "2824000300": "Bromovalerylurea",
    "2820000450": "Caffeine Anhydrous",
    "5604000202": "Dried Aluminum Hydroxide Gel",
}


class Printing(Strict):
    basis: Literal["pack", "gram", "pack_1g", "capsule", "tablet", "9g"]
    unit: Literal["mg", "g"]
    amounts: dict[str, Amount] = Field(min_length=1)
    potency: str | None


class EditionCheck(MixtureSource):
    """One quantitative panel per document, in source order. Never merge editions."""

    registered_codes: list[str]
    printings: list[Printing | None]
    salt_sources: dict[str, RegistryObservation] = Field(default_factory=dict)
    prior_sha256: Digest | None = None
    prior_at: AwareDatetime | None = None
    visible_sha256: Digest | None = None
    recheck_sha256: Digest | None = None
    stop: (
        Literal[
            "insert_conflict",
            "missing_label_ingredient",
            "potency_basis",
            "spelling",
            "extra_label_ingredient",
        ]
        | None
    )
    finding: str
    next_step: str

    def bound(self, permit: str) -> bool:
        versions = (
            self.prior_sha256,
            self.prior_at,
            self.visible_sha256,
            self.recheck_sha256,
        )
        if (
            EDITION_SCOPE.get(permit)
            != (
                self.stop,
                len(self.registered_codes),
                " ".join(d.role for d in self.documents),
            )
            or len(set(self.registered_codes)) != len(self.registered_codes)
            or len(self.documents) != len(self.printings)
            or len({d.url for d in self.documents}) != len(self.documents)
            or any(
                d.observed_at >= d.rechecked_at
                or (d.role == "appearance") != (panel is None)
                for d, panel in zip(self.documents, self.printings, strict=True)
            )
            or any(bool(v) != (permit == VIKEN) for v in versions)
            or bool(self.salt_sources) != (permit == TEIRIA)
        ):
            return False
        panels = [v for v in self.printings if v]
        first = panels[0]
        if any(
            (v.unit == "g") != (v.basis == "9g")
            or any(Decimal(x) <= 0 for x in v.amounts.values())
            or bool(v.potency) != (self.stop == "potency_basis")
            for v in panels
        ):
            return False
        if permit == VIKEN:
            return (
                self.documents[0].url == "https://mcp.fda.gov.tw/exportpdf/" + permit
                and self.prior_at is not None
                and self.prior_at < self.documents[0].observed_at
                and first.basis == "capsule"
                and len(first.amounts) == 5
                and panels == [first] * 3
                and "4400001311" in self.registered_codes
            )
        if permit == GRIPPETIN:
            return (
                [v.basis for v in panels] == ["pack_1g", "pack_1g", "gram"]
                and [v.amounts.get("Bucetin") for v in panels] == ["30", None, None]
                and [v.amounts.get("Magnesium Trisilicate") for v in panels]
                == [None, "100", "100"]
                and all(len(v.amounts) == 8 for v in panels)
            )
        if permit == TEIRIA:
            return (
                self.form == "內服顆粒劑"
                and first.basis == "pack"
                and panels == [first, first]
                and set(self.registered_codes) == PACK_NAMES.keys()
                and first.amounts.keys() == set(PACK_NAMES.values())
                and valid_aluminum_sources(self.salt_sources)
            )
        if self.stop == "potency_basis":
            return (
                first.potency == "Lysozyme (as chloride)"
                and first.amounts.get(first.potency) == "6.67"
            )
        if self.stop == "extra_label_ingredient":
            return first.basis == "9g" and first.amounts.get("Benzoic Acid") == "0.5"
        return len(first.amounts) == len(self.registered_codes)

    def matches(self, record: dict[str, Any], components: list[dict[str, Any]]) -> bool:
        versions = {
            (d.url, d.document_sha256) for d in self.documents if d.role == "insert"
        }
        versions.update(
            (self.documents[0].url, h)
            for h in (self.prior_sha256, self.recheck_sha256)
            if h
        )
        if not self.bound(record["permit"]) or not self.matches_source(
            record, components, set(self.registered_codes), versions
        ):
            return False
        if self.stop:
            return True
        first = self.printings[0]
        if not first:
            return False
        local = {
            "2808600200": ALUMINUM_CODES["2808600200"],
            "5604000202": "ALUMINUM HYDROXIDE DRIED GEL",
        }
        for c in components:
            row = c["raw"]
            code = row["成分代碼"]
            if (
                row["處方標示"] != "EACH PACKAGE (1.4GM) CONTAINS:"
                or row["含量單位"] != "MG"
                or Decimal(row["含量"]) != Decimal(first.amounts[PACK_NAMES[code]])
                or (
                    code in local
                    and (row["成分名稱"] != local[code] or c["ingredient"])
                )
                or (code not in local and c["mapping_status"] != "matched")
            ):
                return False
        return {c["ingredient"] for c in components if c["ingredient"]} == {
            "acetaminophen",
            "bromovalerylurea",
            "caffeine",
        }

    def materials(self) -> dict[str, dict[str, Any]]:
        panel = self.printings[0]
        if self.stop or not panel:
            return {}
        return {
            ALUMINUM_NAME: aluminum_material(
                "2808600200",
                "pack",
                panel.amounts["Aspirin Aluminum"],
                self.salt_sources,
            ),
            "dried aluminum hydroxide gel": {
                "code": "5604000202",
                "basis": "pack",
                "scope": "registered_material_only",
                "declared_mg": panel.amounts["Dried Aluminum Hydroxide Gel"],
                "pure_ingredient_mg": None,
                "target": None,
                "product_unii": None,
                "ddi_status": "not_assessed",
            },
        }


CHEN_TA = "衛署藥製字第006130號"
SUFENG = "衛部藥製字第060432號"
SAUHONRO = "衛署藥製字第022197號"
SOURIREE = "衛署藥製字第040707號"
PRINTING_SCOPE = {
    CHEN_TA: ("tablet", 2, 6, 6, "no_permit", None),
    SUFENG: ("ml", 6, 18, 3, None, None),
    SAUHONRO: ("gram", 2, 3, 7, "partial_page", "partial_page"),
    SOURIREE: ("capsule", 3, 0, 6, None, "role_conflict"),
}
FLAVORS = {"葡萄", "菠蘿", "香蕉", "梅子", "桂皮", "草莓"}


class PrintingSet(MixtureSource):
    """One declared formula shared only within the checked printing set."""

    basis: Literal["tablet", "ml", "gram", "capsule"]
    printed_permit: str
    mg_by_code: dict[Code, Amount]
    ml_by_code: dict[Code, Amount]
    flavors: list[str]
    glucuronic_acid: list[Literal["excipient", "unspecified_100mg"]]
    prior_stop: Literal["no_permit", "partial_page"] | None
    stop: Literal["partial_page", "role_conflict"] | None
    finding: str
    next_step: str

    def bound(self, permit: str) -> bool:
        basis, inserts, boxes, masses, prior, stop = PRINTING_SCOPE[permit]
        docs = self.documents
        if (
            (self.basis, self.prior_stop, self.stop) != (basis, prior, stop)
            or self.printed_permit
            != ("衛署藥製字第06130號" if permit == CHEN_TA else permit)
            or len(self.mg_by_code) != masses
            or self.ml_by_code != ({"5610000171": "0.01"} if permit == SUFENG else {})
            or self.glucuronic_acid
            != (
                ["excipient", "unspecified_100mg", "excipient"]
                if permit == SOURIREE
                else []
            )
            or len(docs) != inserts + boxes
            or len({d.url for d in docs}) != len(docs)
            or any(
                (i < inserts) != (d.role == "insert") or d.observed_at >= d.rechecked_at
                for i, d in enumerate(docs)
            )
        ):
            return False
        hashes = [d.document_sha256 for d in docs]
        if permit == SUFENG:
            return (
                set(self.flavors[:inserts]) == FLAVORS
                and len(self.flavors) == len(docs)
                and all(self.flavors[inserts:].count(flavor) == 3 for flavor in FLAVORS)
                and all(
                    d.locator.startswith(f + "口味")
                    for d, f in zip(docs, self.flavors, strict=True)
                )
                and len(set(hashes)) == 23
                and hashes[10] == hashes[19]
                and self.flavors[10] == self.flavors[19] == "菠蘿"
            )
        if self.flavors:
            return False
        if permit == CHEN_TA:
            return (
                len(set(hashes)) == 4
                and hashes[0] == hashes[1]
                and hashes[5:] == [hashes[3], hashes[4], hashes[2]]
            )
        return len(set(hashes)) == len(docs)

    def matches(self, record: dict[str, Any], components: list[dict[str, Any]]) -> bool:
        marks = (
            {f"Each ml contains: ({f}口味)" for f in FLAVORS}
            if self.flavors
            else {
                {
                    "tablet": "EACH TABLET CONTAINS:",
                    "gram": "EACH GM CONTAINS:",
                    "capsule": "EACH CAPSULE (800MG) CONTAINS:",
                }[self.basis]
            }
        )
        codes = self.mg_by_code.keys() | self.ml_by_code.keys()
        if not self.matches_source(
            record,
            components,
            codes,
            {(d.url, d.document_sha256) for d in self.documents},
            groups=len(marks),
        ):
            return False
        remaining = {(mark, code) for mark in marks for code in codes}
        for c in components:
            r = c["raw"]
            code = r["成分代碼"]
            key = (r["處方標示"], code)
            if key not in remaining:
                return False
            remaining.remove(key)
            if code in self.ml_by_code:
                if (
                    r["成分名稱"] != "CASSIA LIQUID EXTRACT"
                    or r["含量單位"] != "ML"
                    or Decimal(r["含量"]) != Decimal(self.ml_by_code[code])
                ):
                    return False
            elif (
                r["含量單位"] != "MG"
                or Decimal(r["含量"]) != Decimal(self.mg_by_code[code])
                or (not self.stop and not c["ingredient"])
            ):
                return False
        return not remaining

    def materials(self) -> dict[str, Any]:
        if not self.ml_by_code:
            return {}
        return {
            "cassia liquid extract": {
                "code": "5610000171",
                "label_name": "Cassia Liquid Extract",
                "scope": "registered_extract_volume_only",
                "basis": "per_ml",
                "declared_ml": self.ml_by_code["5610000171"],
                "mass_mg": None,
                "species": None,
                "target": None,
                "ddi_status": "not_assessed",
            }
        }


TSZ_TUNG = "衛署藥製字第033026號"
FONANLIN = "衛署藥製字第052574號"
WUNZUCUN = "衛署藥製字第048647號"
SUTUNANHOW = "衛署藥製字第039977號"


class SharedPanels(MixtureSource):
    """Common actives can be checked without assigning a flavor to a TFDA row."""

    basis: Literal["per_ml"]
    registered_mg: dict[Code, Amount]
    prior_stop: Literal["repeated_rows"]
    row_assignment: Literal["unknown"]
    scope: Literal["shared_active_composition", "registration_only"]
    box_flavors: list[str]
    unclear_indices: list[int]
    unclear_code: Code | None
    stop: Literal["unclear_strength", "single_flavor_only"] | None
    finding: str
    next_step: str

    def bound(self, permit: str) -> bool:
        docs = self.documents
        hashes = [d.document_sha256 for d in docs]
        if permit == TSZ_TUNG:
            inserts = 3
            boxes = "草莓 草莓橘子 草莓橘子 草莓 草莓橘子 草莓橘子 草莓 草莓橘子"
            amounts = {
                "2808000100": "10",
                "0400000810": "0.083",
                "4800000510": "0.333",
                "2820000450": "0.833",
                "1212001813": "0.333",
            }
            duplicates = [(0, 2)]
        elif permit == FONANLIN:
            inserts = 3
            boxes = "人蔘 香檳 人蔘 香檳 人蔘 香檳 香檳 香檳 人蔘 人蔘 人蔘"
            amounts = {
                "2808000100": "10",
                "0400000810": "0.083",
                "4800002800": "3",
                "2820000450": "1.2",
            }
            duplicates = [(0, 1), (8, 10), (3, 11)]
        elif permit == WUNZUCUN:
            inserts = 2
            boxes = "香檳 玉桂 玉桂 玉桂 玉桂 玉桂 香檳 玉桂"
            amounts = {"2808000100": "10", "4800002800": "3", "2820000450": "1.65"}
            duplicates = []
        elif permit == SUTUNANHOW:
            inserts = 1
            boxes = "香檳"
            amounts = {
                "2808000100": "11.67",
                "2820000450": "1.33",
                "0400000810": "0.13",
                "1212001813": "0.67",
            }
            duplicates = []
        else:
            return False
        stop = {FONANLIN: "unclear_strength", SUTUNANHOW: "single_flavor_only"}.get(
            permit
        )
        role = "appearance" if permit == SUTUNANHOW else "active_list"
        return (
            self.form == "內服液劑"
            and self.stop == stop
            and self.scope
            == ("registration_only" if stop else "shared_active_composition")
            and self.unclear_indices == ([0, 1] if permit == FONANLIN else [])
            and self.unclear_code == ("2820000450" if permit == FONANLIN else None)
            and self.registered_mg == amounts
            and self.box_flavors == boxes.split()
            and len(docs) == inserts + len(self.box_flavors)
            and len({d.url for d in docs}) == len(docs)
            and len(set(hashes)) == len(docs) - len(duplicates)
            and all(hashes[i] == hashes[j] for i, j in duplicates)
            and all(
                d.rechecked_at > d.observed_at
                and d.role == ("insert" if i < inserts else role)
                for i, d in enumerate(docs)
            )
            and all(
                d.locator.startswith(f + "味")
                for d, f in zip(docs[inserts:], self.box_flavors, strict=True)
            )
        )

    def matches(self, record: dict[str, Any], components: list[dict[str, Any]]) -> bool:
        copies = 6 if record["permit"] == SUTUNANHOW else 2
        if not self.matches_source(
            record,
            components,
            set(self.registered_mg),
            {(d.url, d.document_sha256) for d in self.documents},
            groups=copies,
        ):
            return False
        counts = dict.fromkeys(self.registered_mg, 0)
        for c in components:
            r = c["raw"]
            code = r["成分代碼"]
            counts[code] += 1
            if (
                c["mapping_status"] != "matched"
                or r["含量單位"] != "MG"
                or Decimal(r["含量"]) != Decimal(self.registered_mg[code])
            ):
                return False
        return all(n == copies for n in counts.values())

    def materials(self) -> dict[str, Any]:
        return {}


TANNATE_PRODUCTS = {
    "衛署藥製字第019401號": "19401",
    "衛署藥製字第031051號": "031051",
    "衛署藥製字第055050號": "0055050",
}


class TannatePanels(MixtureSource):
    basis: Literal["per_gram"]
    registered_mg: dict[Code, Amount]
    box_number: str
    prior_reason: Literal["tannate", "multiple_pages"]
    stop: Literal["excipient_letter"] | None
    gsrs: dict[str, RegistryObservation]
    hesperidin_study: Abstract | None
    finding: str
    next_step: str

    def bound(self, permit: str) -> bool:
        if (
            self.box_number != TANNATE_PRODUCTS.get(permit)
            or self.form != "內服顆粒劑"
            or [d.role for d in self.documents] != ["insert", "active_list"]
            or any(d.observed_at >= d.rechecked_at for d in self.documents)
            or self.documents[0].document_sha256 == self.documents[1].document_sha256
        ):
            return False
        amounts = {"2808000100": "100", "0400001650": "8", "8832000200": "4"}
        if self.box_number == "0055050":
            return (
                self.prior_reason == "multiple_pages"
                and self.stop == "excipient_letter"
                and not self.gsrs
                and not self.hesperidin_study
                and self.registered_mg == amounts
            )
        return (
            self.prior_reason == "tannate"
            and self.stop is None
            and self.registered_mg == {**amounts, "2820000450": "10"}
            and rows_digest(
                [self.model_dump(mode="json", include={"gsrs", "hesperidin_study"})]
            )
            == "730f930f9b5cee76c417eb0d209b900d576cc2713b3c38268518fb62fb4510bb"
        )

    def matches(self, record: dict[str, Any], components: list[dict[str, Any]]) -> bool:
        if not self.matches_source(record, components, set(self.registered_mg), set()):
            return False
        for c in components:
            r = c["raw"]
            code = r["成分代碼"]
            if (
                r["含量單位"] != "MG"
                or Decimal(r["含量"]) != Decimal(self.registered_mg[code])
                or (
                    c["mapping_status"] != "matched"
                    and code not in {"0400001650", "8832000200"}
                )
            ):
                return False
        return True

    def materials(self) -> dict[str, Any]:
        if self.stop:
            return {}
        return {
            name: {
                "code": code,
                "scope": "registered_material_only",
                "basis": self.basis,
                "declared_mg": self.registered_mg[code],
                "pure_ingredient_mg": None,
                "product_unii": None,
                "target": None,
                "ddi_status": "not_assessed",
                **(
                    {
                        "registry_active_moiety": "Diphenhydramine",
                        "moiety_unii": "8GTS82S83M",
                        "free_base_mg": None,
                    }
                    if code == "0400001650"
                    else {}
                ),
            }
            for name, code in (
                ("diphenhydramine tannate", "0400001650"),
                ("hesperidin", "8832000200"),
            )
        }


class PrintedAmount(Strict):
    printed: str
    mg: Amount
    material: str | None


# Frozen transcriptions are not inferred from matching amounts or a similar name.
DECLARATION_PINS = {
    "內衛藥製字第013446號": "a888cbcdb7e208d4c00d9f50a409c0ba513635d224a93e8628200f1252e1286c",
    "內衛藥製字第015650號": "4db4a0138744f1bc73d39f3c9d103506e65cd9e804540fe1858c792ec5680592",
    "衛署藥製字第003290號": "c11732f971c19adb6f42663504989e95454f02cfce1470e755356931dc9bef5e",
    "衛署藥製字第033974號": "4fec321a07c832ed199f1a796591ba70ba2befd25d57f5ee909d05fe2eb6394a",
    "衛署藥製字第040970號": "8464f52473430f3f9a0e995dbd7f0afe3951240e2b391ddbad44a321e3ea52d5",
    "衛署藥製字第041392號": "09f78144607679e37471147d66f96115ba08ae7561b9a81bbbbb805448111773",
    "衛署藥製字第041470號": "960d0748144ffcc497710b081f4ab7c6a98fd75e1b44f21de3be68b4795fd4e2",
}


class DeclarationPanel(MixtureSource):
    row_codes: list[Code]
    printed_mg_per_ml: dict[Code, PrintedAmount]
    rhizome_name_rows: dict[Digest, list[int]]
    stop: (
        Literal[
            "foreign_permit",
            "calcium_form",
            "salt_and_hydrate",
            "fluidextract_name",
            "pack_precision",
            "amino_acid_basis",
        ]
        | None
    )
    finding: str
    next_step: str

    def bound(self, permit: str) -> bool:
        return (
            rows_digest([self.model_dump(mode="json")]) == DECLARATION_PINS.get(permit)
            and len(set(self.row_codes)) == len(self.row_codes)
            and all(d.observed_at < d.rechecked_at for d in self.documents)
            and (
                not self.printed_mg_per_ml and not self.rhizome_name_rows
                if self.stop
                else self.printed_mg_per_ml.keys() == set(self.row_codes)
                and len(self.rhizome_name_rows) == 2
            )
        )

    def matches(self, record: dict[str, Any], components: list[dict[str, Any]]) -> bool:
        if not self.matches_source(record, components, set(self.row_codes), set()):
            return False
        if self.stop:
            return True
        for c in components:
            r = c["raw"]
            line = self.printed_mg_per_ml[r["成分代碼"]]
            if (
                r["處方標示"] != "EACH ML CONTAINS:"
                or r["含量單位"] != "MG"
                or Decimal(r["含量"]) != Decimal(line.mg)
                or c["mapping_status"]
                != ("uncurated_code" if line.material else "matched")
            ):
                return False
        return True

    def materials(self) -> dict[str, Any]:
        return {
            line.material: {
                "code": code,
                "scope": "registered_material_only",
                "basis": "per_ml",
                "label_name": line.printed,
                "declared_mg": line.mg,
                "pure_ingredient_mg": None,
                "product_unii": None,
                "target": None,
                "ddi_status": "not_assessed",
            }
            for code, line in self.printed_mg_per_ml.items()
            if line.material and not self.stop
        }


class NameExport(Strict):
    url: str
    sha256: Digest
    observed_at: AwareDatetime
    rows: int


class MaterialName(Strict):
    permit: str
    rows36: list[int]
    row43: int
    english_title: str
    registered_name: str
    cancellation: str
    cancelled_on: str


CASPIN = "衛署藥製字第051525號"


class HistoricalSalt(MixtureSource):
    """Material permits identify a name only, never the product's supplier."""

    basis: Literal["per_capsule"]
    prior_reason: Literal["salt_spelling"]
    stop: None
    printed_mg: dict[Code, Amount]
    material_code: Code
    name_exports: dict[str, NameExport]
    material_records: list[MaterialName]
    gsrs: dict[str, RegistryObservation]
    finding: str
    next_step: str

    def bound(self, permit: str) -> bool:
        return (
            permit == CASPIN
            and rows_digest([self.model_dump(mode="json")])
            == "f29fdca25915c1a149df115b82481bce7cbddce46f9f5d352cdffdc6f846c7d9"
            and self.documents[0].observed_at < self.documents[0].rechecked_at
            and len({r.permit for r in self.material_records}) == 2
            and len(
                {(r.english_title, r.registered_name) for r in self.material_records}
            )
            == 1
        )

    def matches(self, record: dict[str, Any], components: list[dict[str, Any]]) -> bool:
        if not self.matches_source(record, components, set(self.printed_mg), set()):
            return False
        for c in components:
            row = c["raw"]
            code = row["成分代碼"]
            salt = code == self.material_code
            if (
                row["處方標示"] != "Each Capsule contains:"
                or row["含量單位"] != "MG"
                or row["含量描述"]
                or Decimal(row["含量"]) != Decimal(self.printed_mg[code])
                or (
                    salt and row["成分名稱"] != self.material_records[0].registered_name
                )
                or c["mapping_status"] != ("uncurated_code" if salt else "matched")
            ):
                return False
        return True

    def materials(self) -> dict[str, Any]:
        ref = self.material_records[0]
        return {
            ref.english_title.lower(): {
                "code": self.material_code,
                "scope": "registered_material_only",
                "basis": self.basis,
                "label_name": ref.registered_name,
                "declared_mg": self.printed_mg[self.material_code],
                "registry_salt_unii": "75S19OE56R",
                "registry_active_moiety": "Promethazine",
                "moiety_unii": "FF28EJQ494",
                "free_base_mg": None,
                "pure_ingredient_mg": None,
                "product_unii": None,
                "target": None,
                "ddi_status": "not_assessed",
            }
        }


CHISIONHON = "衛署藥製字第038624號"


class GranulePanel(Mixture):
    """Bind a printed bilingual ingredient list to this one TFDA product table."""

    prior_sha256: Digest
    prior_at: AwareDatetime
    recheck_sha256: Digest
    section_sha256: Digest
    visible_sha256: Digest
    attachments: list[CheckedPanel]
    history_filename: str
    printed_order: list[Code]
    global_alias_confirmed: Literal[False]

    def bound(self, permit: str) -> bool:
        return (
            permit == CHISIONHON
            and self.stop is None
            and self.basis == "per_gram"
            and self.form == "內服顆粒劑"
            and self.declared_noscapine_mg is None
            and len(self.label_mg) == len(self.printed_order) == 12
            and set(self.printed_order) == self.label_mg.keys()
            and set(self.printed_order[4:]) == self.herbs.keys()
            and not any(h.ratio for h in self.herbs.values())
            and len(self.materials()) == 8
            and len(self.documents) == 6
            and len(self.attachments) == 1
            and self.prior_at < self.documents[0].observed_at
            and all(
                d.observed_at < d.rechecked_at
                for d in [*self.documents, *self.attachments]
            )
            and rows_digest([self.model_dump(mode="json")])
            == "88d257d8c1a17ade58744f47614afb876eefded973f850bf4e13bc9557652b54"
        )

    def matches(self, record: dict[str, Any], components: list[dict[str, Any]]) -> bool:
        versions = {
            (self.documents[0].url, h)
            for h in (
                self.prior_sha256,
                self.documents[0].document_sha256,
                self.recheck_sha256,
            )
        }
        if not self.matches_source(record, components, set(self.label_mg), versions):
            return False
        for item in components:
            row = item["raw"]
            code = row["成分代碼"]
            if (
                row["處方標示"] != "EACH GM CONTAINS:"
                or row["含量單位"] != "MG"
                or Decimal(row["含量"]) != Decimal(self.label_mg[code])
                or item["mapping_status"]
                != ("uncurated_code" if code in self.herbs else "matched")
            ):
                return False
        return len({c["ingredient"] for c in components if c["ingredient"]}) == 4
