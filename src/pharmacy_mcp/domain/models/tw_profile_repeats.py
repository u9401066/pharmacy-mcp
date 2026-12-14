"""Resolve shared active strengths only where a second product source agrees."""

from collections import Counter
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict

from pharmacy_mcp.domain.models.tw_formulation import (
    EXTRACT_CODE,
    EXTRACT_NAME,
    Amount,
    Code,
    Digest,
    rows_digest,
)

Record = dict[str, Any]


class RepeatedTablet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    jurisdiction: Literal["TW"]
    url: str
    section: Literal["1.1"]
    effective_on: None
    observed_at: AwareDatetime
    document_sha256: Digest
    section_sha256: Digest
    rows_sha256: Digest
    prior_sha256: Digest
    package_url: str
    package_sha256: Digest
    package_observed_at: AwareDatetime
    package_locator: str
    package_variants: list[str]
    conflict_or_limit: str
    basis: Literal["tablet"]
    ingredient: Literal["acetaminophen"]
    mg_per_tablet: Literal[500]
    row_count: Literal[3, 4]
    row_assignment: Literal["unknown"]
    scope: Literal["shared_active_composition"]
    review: Literal["unreviewed"]

    def matches(self, record: Record, product: Record) -> bool:
        prior = product.get("page_stop")
        if not prior or not (
            product["mapping"] == "ambiguous"
            and product["formulation_stop"] == prior["reason"] == "repeated_rows"
            and prior["rows_sha256"] == self.rows_sha256
            and prior["url"]
            == self.url
            == "https://mcp.fda.gov.tw/exportpdf/" + record["permit"]
            and prior["document_sha256"] == self.prior_sha256
            and datetime.fromisoformat(prior.get("latest_at", prior["observed_at"]))
            < self.observed_at
            and product["tw_forms"] == ["錠劑"]
            and len(product["insert_links"]) == 1
            and self.package_url
            in product["insert_links"][0]["attributes"].get("box_urls", [])
        ):
            return False
        rows = product["components"]
        return (
            len(rows) == self.row_count
            and rows_digest([r["raw"] for r in rows]) == self.rows_sha256
            and len({r["row"] for r in rows}) == len(rows)
            and all(
                r["ingredient"] == self.ingredient
                and r["raw"]["含量"] == "500.000000"
                and r["raw"]["含量單位"] == "MG"
                for r in rows
            )
        )


class RepeatBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal["tw-profile/38"]
    base_sha256: Digest
    permits: dict[str, RepeatedTablet]


class FlavorPanel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str
    document_sha256: Digest
    observed_at: AwareDatetime
    flavor: str
    locator: str


class SharedLiquid(BaseModel):
    """Compare each registered strength, without assigning rows to flavors."""

    model_config = ConfigDict(extra="forbid")
    jurisdiction: Literal["TW"]
    url: str
    section: Literal["1.1"]
    effective_on: None
    observed_at: AwareDatetime
    document_sha256: Digest
    section_sha256: Digest
    rows_sha256: Digest
    prior_sha256: Digest
    product_hashes: dict[Digest, Digest]
    boxes: list[FlavorPanel]
    basis: Literal["mL"]
    mg_by_code: dict[Code, Amount]
    row_count: int
    row_assignment: Literal["unknown"]
    scope: Literal["shared_active_composition"]
    method: Literal["agent_page_transcription"]
    review: Literal["unreviewed"]

    def matches(self, record: Record, product: Record) -> bool:
        prior = product.get("page_stop")
        products = [e["attributes"] for e in record["edges"] if e["source"] == 37]
        rows = product["components"]
        if not prior or not (
            product["mapping"] == "incomplete"
            and product["formulation_stop"] == prior["reason"] == "repeated_rows"
            and not record["facts_truncated"]
            and prior["rows_sha256"] == self.rows_sha256
            and prior["url"]
            == self.url
            == "https://mcp.fda.gov.tw/exportpdf/" + record["permit"]
            and prior["document_sha256"] == self.prior_sha256
            and datetime.fromisoformat(prior["observed_at"]) < self.observed_at
            and product["tw_forms"] == ["內服液劑"]
            and rows_digest(products)
            == self.product_hashes.get(record["formula_exports"]["37"])
            and len(product["insert_links"]) == 1
            and product["insert_links"][0]["attributes"].get("box_urls")
            == [box.url for box in self.boxes]
            and len(rows) == self.row_count == len({r["row"] for r in rows})
            and rows_digest([r["raw"] for r in rows]) == self.rows_sha256
        ):
            return False
        flavors = {box.flavor for box in self.boxes}
        if Counter(r["raw"]["成分代碼"] for r in rows) != {
            code: len(flavors) for code in self.mg_by_code
        }:
            return False
        for component in rows:
            raw = component["raw"]
            code = raw["成分代碼"]
            if raw["含量單位"] != "MG" or Decimal(raw["含量"]) != Decimal(
                self.mg_by_code[code]
            ):
                return False
            if code == EXTRACT_CODE:
                if (
                    raw["成分名稱"] != EXTRACT_NAME.upper()
                    or component["mapping_status"] != "uncurated_code"
                ):
                    return False
            elif component["mapping_status"] != "matched":
                return False
        return True

    def materials(self) -> Record:
        return {
            EXTRACT_NAME: {
                "code": EXTRACT_CODE,
                "scope": "registered_extract_only",
                "registered": EXTRACT_NAME.upper(),
                "label_name": "Ext. Glycyrrhiza",
                "basis": self.basis,
                "extract_mg": self.mg_by_code[EXTRACT_CODE],
                "species": None,
                "extraction_ratio": None,
                "glycyrrhizin_mg": None,
                "molecular_identity": None,
                "target": None,
                "product_unii": None,
                "ddi_status": "not_assessed",
            }
        }


class SharedLiquidBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal["tw-profile/40"]
    base_sha256: Digest
    permits: dict[str, SharedLiquid]
