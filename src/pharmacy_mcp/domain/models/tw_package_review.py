"""Compare captured TFDA package panels with a single product's approved rows."""

from decimal import Decimal
from typing import Any, Literal

from pydantic import AwareDatetime

from pharmacy_mcp.domain.models.tw_formulation import Amount, Code, Digest
from pharmacy_mcp.domain.models.tw_product_review import Panel, Strict, signature

Record = dict[str, Any]
EXTRACT_TERMS = {
    "9200004401": "GLYCYRRHIZA EXTRACT",
    "9200004405": "GLYCYRRHIZAE EXTRACT",
}


class Reference(Strict):
    url: str
    observed_at: AwareDatetime
    document_sha256: Digest


class Synonyms(Reference):
    cid: Literal["3516"]
    terms: tuple[str, str]
    scope: Literal["name_only"]


class AliasCheck(Strict):
    permits: list[str]
    term: Literal["ASTRAZAN"]
    status: Literal["unresolved"]
    query: Reference
    total: Literal[0]
    names: Reference
    reference_unii: Literal["IPZ5GQ4MX4"]
    version: str
    finding: str


class DeclaredEquivalent(Strict):
    scope: Literal["label_statement_only"]
    code: Literal["2820000450"]
    registered_mg: Literal["1.37"]
    description: Literal["(eq to CAFFEINE 1.5MG)"]
    equivalent_mg: Literal["1.5"]


class SharedActives(Strict):
    scope: Literal["common_actives_only"]
    additive: Literal[False]
    marks: list[str]
    flavor_boxes: dict[str, Digest] | None

    def supported(self, basis: str, prior: str | None, panels: list[Digest]) -> bool:
        if self.flavor_boxes is None:
            return (
                prior == "numbered_groups"
                and basis == "tablet"
                and self.marks
                == ["EACH TABLET CONTAINS" + n for n in ("", "(2)", "(3)")]
                and len(set(panels)) >= 3
            )
        return (
            prior == "missing_basis"
            and basis == "capsule"
            and self.marks == sorted(self.flavor_boxes)
            and len(set(self.flavor_boxes.values())) == len(self.marks) == 6
            and set(self.flavor_boxes.values()) <= set(panels)
        )


class Microcaps(Strict):
    """One documented preparation plus a separate active row, all per gram."""

    code: Literal["2808000100"]
    description: Literal["(93%)"]
    preparation_mg: Literal["86"]
    active_mg: Literal["80"]
    excipient: Literal["Ethylcellulose"]
    excipient_mg: Literal["6.0"]
    separate_active_mg: Literal["80"]
    label_mg_per_g: Literal["160"]

    def matches(self, rows: list[Record]) -> bool:
        pending = {self.description: self.preparation_mg, "": self.separate_active_mg}
        for row in rows:
            raw = row["raw"]
            amount = pending.pop(raw["含量描述"], None)
            if (
                amount is None
                or row["mapping_status"] != "matched"
                or row["ingredient"] != "acetaminophen"
                or raw["成分代碼"] != self.code
                or raw["含量單位"] != "MG"
                or raw["處方標示"] != "EACH GM CONTAINS:"
                or Decimal(raw["含量"]) != Decimal(amount)
            ):
                return False
        return not pending


class PackageReview(Strict):
    microcaps: Microcaps | None = None
    declared_equivalent: DeclaredEquivalent | None = None
    shared: SharedActives | None = None
    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    method: Literal["agent_page_transcription"]
    form: str
    record_sha256: tuple[Digest, Digest]
    previous_mapping: Literal["ambiguous", "incomplete"]
    prior_stop: str | None = None
    prior_sha256: Digest | None = None
    documents: list[Panel]
    insert_count: int
    pack_g: Literal["5"] | None = None
    registered_basis: Literal["g"] | None = None
    weight_box: Digest | None = None
    basis: (
        Literal["mL", "tablet", "capsule", "pack", "g", "six_tablets_per_day"] | None
    ) = None
    basis_boxes: list[Digest] | None = None
    mark: str | None = None
    code: Literal["9200004401", "9200004405", "2824000210"] | None = None
    registered: str | None = None
    label_name: str | None = None
    mg_by_code: dict[Code, Amount] | None = None
    equivalent_names: Synonyms | None = None
    name_context: dict[str, Reference] | None = None
    box_mg: dict[Digest, Amount] | None = None
    finding: str
    stop: (
        Literal[
            "package_mass",
            "layers",
            "preparation",
            "hydration",
            "stereochemistry",
            "coating",
            "salt_basis",
            "strength_conflict",
            "flavor_scope",
            "extra_rows",
            "unclear_panel",
            "salt_conflict",
            "spelling",
            "missing_basis",
            "name_conflict",
            "missing_unit",
            "basis_mismatch",
        ]
        | None
    ) = None
    difference: dict[str, str] | None = None
    next_step: str | None = None

    def matches(
        self, record: Record, product: Record, exports: list[dict[str, str]]
    ) -> bool:
        version = record.get("formula_exports")
        prior = product.get("page_stop", {})
        rows = product["components"]
        if (
            version not in exports
            or record["edges_truncated"]
            or record["facts_truncated"]
            or product["mapping"] != self.previous_mapping
            or product["tw_forms"] != [self.form]
            or product.get("formulation_stop") != self.prior_stop
            or prior.get("document_sha256") != self.prior_sha256
            or signature(record) != self.record_sha256[exports.index(version)]
            or len(rows) != len({r["row"] for r in rows})
            or len(product["insert_links"]) != 1
            or any(d.permit != record["permit"] for d in self.documents)
        ):
            return False
        links = product["insert_links"][0]["attributes"]
        urls = links["insert_urls"] + links["box_urls"]
        if (
            len(links["insert_urls"]) != self.insert_count
            or not links["box_urls"]
            or list(dict.fromkeys(d.url for d in self.documents)) != urls
            or any(
                f.get("origin") == "label"
                and (f.get("url"), f.get("document_sha256"))
                != (self.documents[0].url, self.documents[0].document_sha256)
                for f in record["facts"]
            )
        ):
            return False
        if self.stop:
            if self.box_mg is not None:
                panels = {
                    d.document_sha256
                    for d in self.documents
                    if d.url in links["box_urls"]
                }
                if self.stop != "strength_conflict" or self.box_mg.keys() != panels:
                    return False
            return bool(self.next_step)
        if self.basis == "six_tablets_per_day" or self.code == "2824000210":
            return self.matches_daily_tablets(links, rows)
        if self.basis_boxes is not None:
            return self.matches_unit(links, rows)
        if (
            not self.code
            or not self.mg_by_code
            or not self.insert_count
            or self.registered != EXTRACT_TERMS[self.code]
            or self.basis != "mL"
            or len(rows) != len(self.mg_by_code)
            or {r["raw"]["成分代碼"] for r in rows} != self.mg_by_code.keys()
        ):
            return False
        for r in rows:
            attrs = r["raw"]
            code = attrs["成分代碼"]
            if (
                attrs["含量單位"] != "MG"
                or attrs["處方標示"] != self.mark
                or Decimal(attrs["含量"]) != Decimal(self.mg_by_code[code])
            ):
                return False
            if code == self.code:
                if (
                    attrs["成分名稱"] != self.registered
                    or r["mapping_status"] != "uncurated_code"
                ):
                    return False
            elif r["mapping_status"] != "matched":
                return False
        return True

    def matches_daily_tablets(self, links: Record, rows: list[Record]) -> bool:
        """The labelled daily total is a single panel, never a tablet strength."""
        inserts = [d for d in self.documents if d.url in links["insert_urls"]]
        panels = [
            d.document_sha256 for d in self.documents if d.url in links["box_urls"]
        ]
        if (
            self.basis != "six_tablets_per_day"
            or self.previous_mapping != "incomplete"
            or self.prior_stop
            or self.form != "糖衣錠"
            or self.mark != "CONTAIN DOSAGE A DAY (6 TABLETS)："
            or self.code != "2824000210"
            or self.registered != "BEZOAR BOVIS"
            or self.label_name != "Bezoar Bovis"
            or self.insert_count != 1
            or len(inserts) != 2
            or inserts[0].permit != "衛部藥輸字第027129號"
            or not inserts[0].section_sha256
            or inserts[0].section_sha256 != inserts[1].section_sha256
            or len(panels) != 8
            or len(set(panels) | {d.document_sha256 for d in inserts}) != 10
            or self.basis_boxes
            != panels[:6] + panels[7:]  # seventh file contains QR text only
            or not self.mg_by_code
            or len(rows) != 8
            or len(self.mg_by_code) != 8
            or self.mg_by_code.get(self.code) != "3"
            or {r["raw"]["成分代碼"] for r in rows} != self.mg_by_code.keys()
            or len({r["ingredient"] for r in rows}) != 8
        ):
            return False
        for row in rows:
            raw = row["raw"]
            code = raw["成分代碼"]
            if (
                raw["處方標示"] != self.mark
                or raw["含量單位"] != "MG"
                or raw["含量描述"] != ""
                or Decimal(raw["含量"]) != Decimal(self.mg_by_code[code])
                or Decimal(raw["含量"]) <= 0
            ):
                return False
            if code == self.code:
                if (
                    raw["成分名稱"] != self.registered
                    or row["mapping_status"] != "uncurated_code"
                ):
                    return False
            elif row["mapping_status"] != "matched" or not row["ingredient"]:
                return False
        return True

    def matches_unit(self, links: Record, rows: list[Record]) -> bool:
        """Accept a transcribed unit only for the pinned insert, boxes and complete MG rows."""
        forms = {
            "pack": {"內服顆粒劑"},
            "g": {"內服顆粒劑"},
            "mL": {"糖漿劑", "內服液劑"},
            "tablet": {"錠劑", "膜衣錠"},
            "capsule": {"膠囊劑"},
        }
        boxes = {
            d.document_sha256 for d in self.documents if d.url in links["box_urls"]
        }
        inserts = [d for d in self.documents if d.url in links["insert_urls"]]
        multiplier = Decimal(1)
        if self.basis == "pack":
            if (
                self.prior_stop != "basis_mismatch"
                or self.pack_g != "5"
                or self.registered_basis != "g"
                or not self.basis_boxes
                or self.weight_box not in self.basis_boxes
                or self.mark != "Each gm contains："
                or len(rows) != 6
                or not all(d.section_sha256 for d in inserts)
            ):
                return False
            multiplier = Decimal(self.pack_g)
        elif self.pack_g or self.registered_basis or self.weight_box:
            return False
        if (
            self.previous_mapping != "ambiguous"
            or self.insert_count != 1
            or not inserts
            or self.prior_sha256 != inserts[0].document_sha256
            or len({d.section_sha256 for d in inserts}) != 1
            or any(d.document_sha256 in boxes for d in inserts)
            or not self.basis_boxes
            or not set(self.basis_boxes) <= boxes
            or not self.basis
            or self.form not in forms[self.basis]
            or self.code
            or not self.mg_by_code
            or self.difference
            or {r["raw"]["成分代碼"] for r in rows} != self.mg_by_code.keys()
            or len({r["ingredient"] for r in rows}) != len(self.mg_by_code)
        ):
            return False
        eq = self.declared_equivalent
        if self.basis == "g" or self.microcaps:
            return bool(
                self.basis == "g"
                and self.microcaps
                and self.prior_stop == "preparation"
                and self.mark == "EACH GM CONTAINS:"
                and not eq
                and not self.shared
                and self.mg_by_code
                == {self.microcaps.code: self.microcaps.label_mg_per_g}
                and len(inserts) == len({d.document_sha256 for d in inserts}) == 2
                and all(
                    d.section_sha256 and d.permit == "衛署藥製字第042650號"
                    for d in inserts
                )
                and len(self.basis_boxes) == len(boxes) == 2
                and set(self.basis_boxes) == boxes
                and self.microcaps.matches(rows)
            )
        if self.shared:
            if (
                self.mark
                or eq
                or not all(d.section_sha256 for d in inserts)
                or not self.shared.supported(
                    self.basis, self.prior_stop, self.basis_boxes
                )
            ):
                return False
            marks = self.shared.marks
        else:
            if not self.mark:
                return False
            if eq:
                if (
                    self.prior_stop != "equivalent_mass"
                    or self.basis != "mL"
                    or self.mark != "EACH ML CONTAINS:"
                    or self.mg_by_code.get(eq.code) != eq.registered_mg
                ):
                    return False
            elif self.prior_stop == "heading":
                if self.basis != "capsule" or self.mark != "EACH CAPSULE CONTAINS:":
                    return False
            elif self.basis != "pack" and self.prior_stop not in {
                "basis_typo",
                "missing_basis",
            }:
                return False
            marks = [self.mark]
        # Require the full Cartesian product, not just equal total row counts.
        pending = {(mark, code) for mark in marks for code in self.mg_by_code}
        for row in rows:
            raw = row["raw"]
            code = raw["成分代碼"]
            key = (raw["處方標示"], code)
            amount = self.mg_by_code[code]
            descriptions = ("", amount) if multiplier == 1 else ("",)
            if eq and code == eq.code:
                descriptions = (eq.description,)
            if (
                row["mapping_status"] != "matched"
                or not row["ingredient"]
                or key not in pending
                or raw["含量單位"] != "MG"
                or raw["含量描述"] not in descriptions
                or Decimal(raw["含量"]) * multiplier != Decimal(amount)
                or Decimal(amount) <= 0
            ):
                return False
            pending.remove(key)
        return not pending

    def material(self) -> Record:
        if self.stop or not self.code or not self.registered or not self.mg_by_code:
            raise ValueError("Unverified extract")
        if self.code == "2824000210":
            return {
                self.registered.lower(): {
                    "code": self.code,
                    "registered": self.registered,
                    "scope": "registered_material_only",
                    "basis": self.basis,
                    "declared_mg": self.mg_by_code[self.code],
                    "product_unii": None,
                    "molecular_identity": None,
                    "target": None,
                    "ddi_status": "not_assessed",
                }
            }
        return {
            self.registered.lower(): {
                "code": self.code,
                "scope": "registered_extract_only",
                "basis": self.basis,
                "registered": self.registered,
                "label_name": self.label_name,
                "extract_mg": self.mg_by_code[self.code],
                "molecular_identity": None,
                "species": None,
                "extraction_ratio": None,
                "glycyrrhizin_mg": None,
                "product_unii": None,
                "target": None,
                "ddi_status": "not_assessed",
            }
        }


class PackageBatch(Strict):
    version: Literal["tw-profile/42"]
    base_sha256: Digest
    exports: list[dict[str, Digest]]
    permits: dict[str, PackageReview]
    alias_check: AliasCheck


class UnitBatch(Strict):
    version: Literal["tw-profile/43", "tw-profile/44", "tw-profile/45", "tw-profile/46"]
    base_sha256: Digest
    exports: list[dict[str, Digest]]
    permits: dict[str, PackageReview]
