"""Resolve a single active strength only where a second product source agrees."""

from datetime import datetime
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict

from pharmacy_mcp.domain.models.tw_formulation import Digest, rows_digest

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
