"""Compare printed labels against the exact permit and earlier review."""

from decimal import Decimal
from typing import Any, Literal

from pydantic import AwareDatetime

from pharmacy_mcp.domain.models.tw_experimental import ExperimentalBinding, Strict
from pharmacy_mcp.domain.models.tw_formulation import (
    Code,
    Digest,
    RegistryObservation,
    TimedLabel,
    rows_digest,
)
from pharmacy_mcp.domain.models.tw_mixture import CheckedPanel, MaterialName, NameExport


class ColumnDocument(CheckedPanel):
    repeat_sha256: Digest


class SaltContext(Strict):
    salt_unii: str
    salt: str
    moiety_unii: str
    moiety: str
    product_unii: None
    equivalent_mg: None
    registry: tuple[RegistryObservation, RegistryObservation]


class ColumnCheck(Strict):
    jurisdiction: Literal["TW"]
    review: Literal["unreviewed"]
    effective_on: None
    scope: Literal["printed_columns_only"]
    stop: Literal["pack_precision", "salt_equivalence", "blank_and_dash"]
    finding: str
    next_step: str
    documents: list[ColumnDocument]
    lifecycle_by_export: dict[Digest, Digest]
    identity_code: Code | None
    identity: SaltContext | None
    experimental: ExperimentalBinding | None

    def bound(self, timed: TimedLabel) -> bool:
        inserts = [d for d in self.documents if d.role == "insert"]
        return (
            not timed.marks
            and not timed.prior_sha256
            and len(inserts) == len(timed.documents)
            and all(d.observed_at < d.rechecked_at for d in self.documents)
            and all(
                d.url == old.url
                and d.locator == old.section
                and (
                    old.active_sha256 is not None
                    or d.document_sha256
                    == d.repeat_sha256
                    == old.latest.document_sha256
                )
                for d, old in zip(inserts, timed.documents, strict=True)
            )
        )

    def matches(self, record: dict[str, Any]) -> bool:
        anchors = [
            {"source": e["source"], "attributes": e["attributes"]}
            for e in record["edges"]
            if e["source"] in (36, 37)
        ]
        return self.lifecycle_by_export.get(
            record["formula_exports"]["37"]
        ) == rows_digest(anchors) and [
            e["attributes"].get("box_urls")
            for e in record["edges"]
            if e["source"] == 39
        ] == [[d.url for d in self.documents if d.role != "insert"]]

    def describe(self, timed: TimedLabel) -> dict[str, Any]:
        # Missing values remain absent. A dash is not a zero-mass row.
        day, night = timed.day_mg, timed.night_mg
        return {
            **self.model_dump(mode="json"),
            "basis": timed.basis,
            "common_mg": {k: v for k, v in day.items() if night.get(k) == v},
            "day_only_mg": {k: v for k, v in day.items() if k not in night},
            "night_only_mg": {k: v for k, v in night.items() if k not in day},
            "different_mg": {
                k: {"day": v, "night": night[k]}
                for k, v in day.items()
                if k in night and night[k] != v
            },
        }


class BoundPanel(Strict):
    documents: list[ColumnDocument]
    signatures: dict[Digest, Digest]
    prior_stop: str
    finding: str
    next_step: str

    @staticmethod
    def signature(record: dict[str, Any], result: dict[str, Any]) -> str:
        return rows_digest(
            [
                {
                    "exports": record["formula_exports"],
                    "edges": [
                        e for e in record["edges"] if e["source"] in (36, 37, 39, 43)
                    ],
                    "prior": {
                        k: result.get(k)
                        for k in (
                            "alias_check",
                            "product_review",
                            "page_stop",
                            "components",
                            "formulation_stop",
                            "mapping",
                        )
                    },
                }
            ]
        )

    def matches(self, record: dict[str, Any], result: dict[str, Any]) -> bool:
        return (
            not record["edges_truncated"]
            and not record["facts_truncated"]
            and result.get("formulation_stop") == self.prior_stop
            and self.signatures.get(record["formula_exports"]["37"])
            == self.signature(record, result)
        )


class CitrateProduct(BoundPanel):
    basis: Literal["per_capsule", "per_ml"]
    declared_mg: str
    prior_stop: Literal["alias", "ingredient_name_conflict"]
    stop: Literal["ingredient_name_conflict"] | None


class PreviousInsert(ColumnDocument):
    filename: str | None
    printed: str


class PrintedSpelling(BoundPanel):
    history: list[PreviousInsert]
    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    scope: Literal["permit_only"]
    basis: Literal["per_capsule", "per_tablet", "per_ml"]
    prior_stop: Literal["spelling"]
    stop: Literal["spelling"] | None
    section_sha256: Digest | None
    printed_mg: dict[Code, str]
    disputed_code: Code
    insert_text: str
    packaging_text: str

    def matches(self, record: dict[str, Any], result: dict[str, Any]) -> bool:
        if not super().matches(record, result):
            return False
        rows = result["components"]
        return (
            (
                self.stop is not None
                or (
                    bool(self.history)
                    and all(h.printed == self.packaging_text for h in self.history)
                    and self.packaging_text != self.insert_text
                    and self.disputed_code in self.printed_mg
                )
            )
            and result["mapping"] == "ambiguous"
            and result.get("page_stop", {}).get("reason") == self.prior_stop
            and len(rows)
            == len(self.printed_mg)
            == len({c["ingredient"] for c in rows})
            and all(
                c["mapping_status"] == "matched"
                and c["raw"]["含量單位"] == "MG"
                and Decimal(c["raw"]["含量"])
                == Decimal(self.printed_mg[c["raw"]["成分代碼"]])
                for c in rows
            )
        )


class PublicProductPage(Strict):
    """Public catalog text has no authority to amend the registered formulation."""

    permit: str
    name: str
    url: str
    permit_url: str
    observed_at: AwareDatetime
    rechecked_at: AwareDatetime
    document_sha256: Digest
    scope: Literal["manufacturer_listing_only"]
    basis: Literal["per_ml"]
    listed_mg: dict[str, str]
    conflicts: dict[Code, str]
    effective_on: None


class LiquidSpelling(PrintedSpelling):
    permit: str
    web_page: PublicProductPage | None
    printed_suffix_uncertain: Literal[True]

    def matches(self, record: dict[str, Any], result: dict[str, Any]) -> bool:
        page = self.web_page
        return (
            self.stop == "spelling"
            and self.basis == "per_ml"
            and self.permit == record["permit"]
            and bool(self.history)
            and self.section_sha256 is not None
            and (
                page is None
                or (
                    page.permit == self.permit
                    and page.permit_url
                    == "https://mcp.fda.gov.tw/im_detail_1/" + self.permit
                    and page.observed_at < page.rechecked_at
                    and page.conflicts.keys() <= self.printed_mg.keys()
                    and all(text in page.listed_mg for text in page.conflicts.values())
                )
            )
            and super().matches(record, result)
        )


class CitrateCheck(Strict):
    jurisdiction: Literal["TW"]
    review: Literal["unreviewed"]
    effective_on: None
    material_code: Code
    scope: Literal["registered_material_only"]
    global_alias_confirmed: Literal[False]
    name_exports: dict[str, NameExport]
    material_records: list[MaterialName]
    identity: SaltContext
    products: dict[str, CitrateProduct]


class CapsuleVariants(BoundPanel):
    """Two inserts declare the same per-capsule actives with distinct shell recipes."""

    jurisdiction: Literal["TW"]
    review: Literal["unreviewed"]
    effective_on: None
    scope: Literal["common_actives_only"]
    basis: Literal["per_capsule"]
    additive: Literal[False]
    prior_stop: Literal["missing_basis"]
    shell_permit: Literal["衛署藥製字第026824號"]
    empty_shell_gelatin_mg: Literal["101.98"]
    selected_shell: None
    mg_by_code: dict[Code, str]
    active_sha256: Digest
    excipients_sha256: Digest
    shell_active_sha256: Digest
    history_files: list[str | None]

    def matches(self, record: dict[str, Any], result: dict[str, Any]) -> bool:
        if (
            not super().matches(record, result)
            or result["mapping"] != "ambiguous"
            or result["package_review"].get("stop") != self.prior_stop
            or self.active_sha256
            != result["package_review"]["documents"][0].get("section_sha256")
            or len(self.mg_by_code) != 6
        ):
            return False
        pending = {
            (mark, code)
            for mark in ("EACH CAPSULE CONTAINS:", "衛署藥製026824號膠囊殼")
            for code in self.mg_by_code
        }
        for component in result["components"]:
            raw = component["raw"]
            key = (raw["處方標示"], raw["成分代碼"])
            if (
                key not in pending
                or component["mapping_status"] != "matched"
                or raw["含量單位"] != "MG"
                or raw["含量描述"]
                or Decimal(raw["含量"]) != Decimal(self.mg_by_code[key[1]])
            ):
                return False
            pending.remove(key)
        return not pending and len({c["ingredient"] for c in result["components"]}) == 6


class Imprint(BoundPanel):
    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    scope: Literal["permit_only"]
    stop: Literal["manufacturer_conflict"] | None
    printed_permit: str
    title: str
    form: str
    printed_manufacturer: str
    registered_manufacturer: str
    manufacturer_rows: dict[Digest, int]
    printed_names: dict[Code, str]
    printed_mg: dict[Code, str]

    def _matches_rows(
        self,
        record: dict[str, Any],
        result: dict[str, Any],
        count: int,
        declaration: str,
    ) -> bool:
        if not super().matches(record, result):
            return False
        rows = result["components"]
        page = result.get("page_stop", {})
        insert = self.documents[0]
        return (
            self.printed_permit == record["permit"]
            and self.signatures.keys() == self.manufacturer_rows.keys()
            and result["mapping"] == "ambiguous"
            and page.get("reason") == self.prior_stop
            and page.get("document_sha256") == insert.document_sha256
            and page.get("form") == self.form
            and page.get("url") == insert.url
            and insert.role == "insert"
            and all(
                d.observed_at < d.rechecked_at and d.document_sha256 == d.repeat_sha256
                for d in self.documents
            )
            and all(
                (e["attributes"]["中文品名"], e["attributes"]["劑型"])
                == (self.title, self.form)
                # r4 omits the maker from edges. The exact 37 export and row are verified separately.
                and (
                    "製造商名稱" not in e["attributes"]
                    or self.registered_manufacturer == e["attributes"]["製造商名稱"]
                )
                for e in record["edges"]
                if e["source"] in (36, 37)
            )
            and self.printed_names.keys()
            == self.printed_mg.keys()
            == {c["raw"]["成分代碼"] for c in rows}
            and len(rows) == count == len({c["ingredient"] for c in rows})
            and all(
                c["mapping_status"] == "matched"
                and c["raw"]["處方標示"] == declaration
                and c["raw"]["含量單位"] == "MG"
                and Decimal(c["raw"]["含量"])
                == Decimal(self.printed_mg[c["raw"]["成分代碼"]])
                for c in rows
            )
        )


class PermitImprint(Imprint):
    """A printed permit located outside the original heading or handwritten field."""

    basis: Literal["per_ml"]
    prior_stop: Literal["no_permit", "unclear_permit"]

    def matches(self, record: dict[str, Any], result: dict[str, Any]) -> bool:
        if len(self.documents) != 2 or not self._matches_rows(
            record, result, 5, "EACH ML CONTAINS:"
        ):
            return False
        insert, label = self.documents
        duplicate = insert.document_sha256 == label.document_sha256
        return (
            label.role == ("duplicate" if duplicate else "active_list")
            and (
                self.stop is not None
                or (
                    not duplicate
                    and self.printed_manufacturer == self.registered_manufacturer
                )
            )
            and [
                e["attributes"]["box_urls"]
                for e in record["edges"]
                if e["source"] == 39
            ]
            == [[label.url]]
        )


class CrossCheckedImprint(Imprint):
    """Keep the transcription of each insert separate from the registry key."""

    prior_stop: Literal["permit_spelling", "active_boundary"]
    basis: Literal["per_ml", "per_30ml"]
    insert_permits: list[str]
    insert_manufacturers: list[str]
    label_permit: str
    excipients_in_split_panel: list[str]

    def matches(self, record: dict[str, Any], result: dict[str, Any]) -> bool:
        split = self.prior_stop == "active_boundary"
        roles = (
            ["insert", "insert", "active_list", "appearance", "active_list"]
            if split
            else ["insert", "active_list"]
        )
        if [d.role for d in self.documents] != roles or len(
            {d.document_sha256 for d in self.documents}
        ) != len(roles):
            return False
        links = [e["attributes"] for e in record["edges"] if e["source"] == 39]
        n = 2 if split else 1
        if (
            len(links) != 1
            or links[0]["insert_urls"] != [d.url for d in self.documents[:n]]
            or links[0]["box_urls"] != [d.url for d in self.documents[n:]]
            or self.printed_manufacturer != self.registered_manufacturer
            or not self._matches_rows(
                record,
                result,
                6,
                "EACH 30ML CONTAINS:" if split else "EACH ML CONTAINS:",
            )
        ):
            return False
        if split:
            return (
                self.stop == "manufacturer_conflict"
                and self.basis == "per_30ml"
                and self.printed_permit == "內衛藥製字第009495號"
                and self.label_permit == "內衛藥製字第09495號"
                and self.insert_permits == [self.label_permit] * 2
                and self.insert_manufacturers
                == ["三能化學股份有限公司", self.registered_manufacturer]
                and self.insert_manufacturers[0] != self.registered_manufacturer
                and len(set(self.excipients_in_split_panel)) == 8
                and [(d.url, d.document_sha256) for d in self.documents[:2]]
                == [
                    (x["url"], x["document_sha256"])
                    for x in result["page_stop"]["documents"]
                ]
            )
        return (
            self.stop is None
            and self.basis == "per_ml"
            and self.printed_permit == "衛署藥製字第017425號"
            and self.label_permit == "衛署藥製字第17425號"
            and self.insert_permits == ["衛屬藥製字第17425號"]
            and self.insert_manufacturers == [self.registered_manufacturer]
            and not self.excipients_in_split_panel
        )


class StereoPanel(BoundPanel):
    """Only the name of the maleate is reconciled, not product stereopurity."""

    prior_stop: Literal["stereochemistry"]
    stop: Literal["extract_specification"] | None
    code: Literal["0400000810", "0400000813"]
    printed_name: str
    basis: Literal["per_ml", "per_gram", "per_capsule"]
    printed_mg: dict[Code, str]
    section_sha256: Digest | None

    def matches(self, record: dict[str, Any], result: dict[str, Any]) -> bool:
        if (
            not super().matches(record, result)
            or result.get("page_stop", {}).get("reason") != self.prior_stop
        ):
            return False
        mark = {"per_ml": "ML", "per_capsule": "CAPSULE", "per_gram": "GRAM"}[
            self.basis
        ]
        rows = result["components"]
        pending = {"9200004401"} if self.stop else set()
        return (
            result["mapping"] == ("incomplete" if pending else "ambiguous")
            and self.printed_name.lower()
            == (
                "dl-chlorpheniramine maleate"
                if self.code == "0400000810"
                else "chlorpheniramine maleate"
            )
            and self.code in self.printed_mg
            and len(rows)
            == len(self.printed_mg)
            == len({c["ingredient"] for c in rows})
            and {c["raw"]["成分代碼"] for c in rows} == self.printed_mg.keys()
            and {c["raw"]["成分代碼"] for c in rows if c["mapping_status"] != "matched"}
            == pending
            and all(
                c["raw"]["處方標示"] == f"EACH {mark} CONTAINS:"
                and c["raw"]["含量單位"] == "MG"
                and Decimal(c["raw"]["含量"])
                == Decimal(self.printed_mg[c["raw"]["成分代碼"]])
                for c in rows
            )
        )


class SaltObservation(RegistryObservation):
    rechecked_at: AwareDatetime


class MaleateNames(Strict):
    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    scope: Literal["salt_name_only"]
    product_unii: None
    matched_unii: Literal["V1Q0O9OJ9Z"]
    excluded_unii: Literal["B10YD955QW"]
    references: dict[str, SaltObservation]
    products: dict[str, StereoPanel]


class RegisteredSalt(BoundPanel):
    permit: str
    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    scope: Literal["permit_salt_name_only"]
    product_unii: None
    matched_unii: str
    references: dict[str, SaltObservation]
    code: Code
    registered_name: str
    insert_text: str
    packaging_text: str
    paper_uploaded: str
    basis: Literal["per_capsule"]
    prior_stop: Literal["spelling"]
    printed_mg: dict[Code, str]

    def matches(self, record: dict[str, Any], result: dict[str, Any]) -> bool:
        if record["permit"] != self.permit or not super().matches(record, result):
            return False
        rows = result["components"]
        return (
            result["mapping"] == "incomplete"
            and result.get("page_stop", {}).get("reason") == self.prior_stop
            and len(rows)
            == len({r["raw"]["成分代碼"] for r in rows})
            == len(self.printed_mg)
            and self.code in self.printed_mg
            and all(
                r["raw"]["處方標示"] == "EACH CAPSULE CONTAINS:"
                and r["raw"]["含量單位"] == "MG"
                and Decimal(r["raw"]["含量"])
                == Decimal(self.printed_mg[r["raw"]["成分代碼"]])
                and (
                    r["mapping_status"] == "uncurated_code"
                    and r["raw"]["成分名稱"] == self.registered_name
                    if r["raw"]["成分代碼"] == self.code
                    else r["mapping_status"] == "matched"
                )
                for r in rows
            )
        )


class GramPanel(Imprint):
    """A declared gram is a composition basis, not a dispensing unit."""

    prior_stop: Literal["basis_typo"]
    basis: Literal["per_gram"]
    registered_basis: str
    bottle_g: list[int]
    can_g: list[int]
    package_mg: None

    def matches(self, record: dict[str, Any], result: dict[str, Any]) -> bool:
        return (
            self.stop is None
            and len(self.documents) == 1
            and self.printed_manufacturer == self.registered_manufacturer
            and self._matches_rows(record, result, 9, self.registered_basis)
        )


class PaymentFile(Strict):
    url: str
    document_sha256: Digest
    observed_at: AwareDatetime
    code: str
    link_id: str
    periods: list[tuple[int, str, str]]


class PaymentPanel(PaymentFile):
    title: str
    english: str
    components: list[str]


class GroupedPrescription(BoundPanel):
    """Keep the eight-row label basis separate from the sparse export column."""

    permit: Literal["衛署藥製字第049170號"]
    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    scope: Literal["label_formula_only"]
    basis: Literal["per_capsule"]
    prior_stop: Literal["missing_basis"]
    package_sha256: Digest
    section_sha256: Digest
    detail_sha256: Digest
    names: dict[Code, str]
    printed_mg: dict[Code, str]
    history: tuple[PreviousInsert]

    def matches(self, record: dict[str, Any], result: dict[str, Any]) -> bool:
        if record["permit"] != self.permit or not super().matches(record, result):
            return False
        items = result["components"]
        page = result.get("page_stop", {})
        return (
            result["mapping"] == "ambiguous"
            and page.get("reason") == self.prior_stop
            and rows_digest([result.get("package_review", {})]) == self.package_sha256
            and len(items) == len({c["ingredient"] for c in items}) == 8
            and len(self.names) == 8
            and {c["raw"]["成分代碼"] for c in items}
            == self.printed_mg.keys()
            == self.names.keys()
            and all(
                c["mapping_status"] == "matched"
                and raw["成分名稱"] == self.names[code]
                and raw["含量單位"] == "MG"
                and Decimal(raw["含量"]) == Decimal(self.printed_mg[code])
                and raw["處方標示"]
                == ("Each capsule contains：" if code == "8810101000" else "")
                for c in items
                for raw in [c["raw"]]
                for code in [raw["成分代碼"]]
            )
        )


class PrescriptionPanel(BoundPanel):
    """Only identical detailed prescriptions, never a spelling alias."""

    permit: str
    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    scope: Literal["registered_formula_only"]
    basis: Literal["per_capsule"]
    prior_stop: Literal["spelling"]
    stop: None
    code: Code
    names: dict[Code, str]
    printed_mg: dict[Code, str]
    insert_text: str
    pdf_text: str
    history: tuple[PreviousInsert, PreviousInsert]
    payment: PaymentPanel

    def matches(self, record: dict[str, Any], result: dict[str, Any]) -> bool:
        if self.permit != record["permit"] or not super().matches(record, result):
            return False
        rows = result["components"]
        return (
            result["mapping"] == "ambiguous"
            and result.get("page_stop", {}).get("reason") == self.prior_stop
            and len(rows) == len({c["ingredient"] for c in rows}) == 5
            and {c["raw"]["成分代碼"] for c in rows}
            == self.printed_mg.keys()
            == self.names.keys()
            and all(
                c["mapping_status"] == "matched"
                and c["raw"]["處方標示"] == "EACH CAPSULE CONTAINS:"
                and c["raw"]["含量單位"] == "MG"
                and c["raw"]["成分名稱"] == self.names[c["raw"]["成分代碼"]]
                and Decimal(c["raw"]["含量"])
                == Decimal(self.printed_mg[c["raw"]["成分代碼"]])
                for c in rows
            )
        )


class PaymentComparison(BoundPanel):
    """Document-specific observations without merging editions or payment periods."""

    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    scope: Literal["source_only"]
    stop: Literal["strength_conflict", "payment_omission", "name_conflict"]
    payment: PaymentPanel
    tfda_code: Code | None
    printed_name: str
    basis: Literal["per_ml", "per_gram", "per_capsule"]
    printed_mg_by_document: list[str | None]
    role_by_document: list[Literal["active", "excipient", "unknown"]]


class PaymentSalt(PaymentFile):
    tfda_code: Code
    tfda_name: str
    section_sha256: Digest
    printed_name: str
    payment_component: str


class PanelComparison(BoundPanel):
    """Observations on stopped products never authorize a mapping."""

    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    scope: Literal["source_only"]
    prior_stop: Literal["missing_basis", "name_conflict"]
    stop: Literal[
        "edition_unknown",
        "registry_basis_blank",
        "payment_salt_conflict",
        "historical_unit_conflict",
        "manufacturer_conflict",
    ]
    basis_by_document: list[Literal["per_capsule", "per_ml", "per_tablet"] | None]
    printed_mg: dict[Code, str]
    payment: PaymentSalt | None


class TabletPanel(BoundPanel):
    prior_stop: Literal["day_night"]
    basis: Literal["tablet"]
    scope: Literal["separate_columns_only"]
    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    title: str
    form: str
    registered_manufacturer: str
    manufacturer_rows: dict[Digest, int]
    marks: tuple[str, str]
    day_mg: dict[Code, str]
    night_mg: dict[Code, str]

    def bind(
        self, record: dict[str, Any], result: dict[str, Any], timed: TimedLabel
    ) -> TimedLabel | None:
        if (
            not self.matches(record, result)
            or timed.marks
            or timed.day_mg != self.day_mg
            or timed.night_mg != self.night_mg
            or self.basis != timed.basis
            or [
                e["attributes"]["box_urls"]
                for e in record["edges"]
                if e["source"] == 39
            ]
            != [[d.url for d in self.documents[1:]]]
            or self.documents[0].document_sha256
            != timed.documents[0].latest.document_sha256
        ):
            return None
        # Match the complete raw strings, including the unidentified suffix.
        return timed.model_copy(update={"marks": self.marks, "stop": self.next_step})
