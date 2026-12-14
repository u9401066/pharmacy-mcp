"""Same-permit comparison of registered rows and printed mass, units and extracts."""

from decimal import Decimal
from typing import Any, Literal

from pydantic import AwareDatetime, Field

from pharmacy_mcp.domain.models.tw_experimental import Strict
from pharmacy_mcp.domain.models.tw_formulation import Amount, Code, Digest, rows_digest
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
            or len(rows) != len(codes)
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
