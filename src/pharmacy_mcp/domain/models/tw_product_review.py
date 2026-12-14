"""Permit-bound label refinements and unresolved shell or stereochemistry evidence."""

from decimal import Decimal
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict

from pharmacy_mcp.domain.models.tw_formulation import Amount, Code, Digest, rows_digest

Record = dict[str, Any]
DL_CODE = "1212001810"
DL_TERM = "METHYLEPHEDRINE HCL"
DL_NAME = "dl-methylephedrine"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Panel(Strict):
    permit: str
    url: str
    observed_at: AwareDatetime
    document_sha256: Digest
    locator: str
    section_sha256: Digest | None = None
    shell_sha256: Digest | None = None


class Shell(Strict):
    product_row_mg: Amount | None
    empty_shell_mg: Amount
    comparison: Literal["same_amount", "different_amount", "no_product_row"]
    record_sha256: tuple[Digest, Digest]


def signature(record: Record) -> str:
    return rows_digest(
        [
            {"source": e["source"], "attributes": e["attributes"]}
            for e in record["edges"]
            if e["source"] in (37, 39, 43)
        ]
    )


class ProductReview(Strict):
    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    form: str
    record_sha256: tuple[Digest, Digest]
    documents: list[Panel]
    basis: Literal["mL", "capsule"] | None = None
    dl_hcl: bool = False
    mg_by_code: dict[Code, Amount] | None = None
    shells: dict[str, Shell] | None = None
    finding: str
    stop: Literal["shell_conflict", "stereochemistry", "alias"] | None = None
    next_step: str | None = None

    def matches(self, record: Record, exports: list[dict[str, str]]) -> bool:
        version = record.get("formula_exports")
        if (
            version not in exports
            or record["edges_truncated"]
            or record["facts_truncated"]
            or signature(record) != self.record_sha256[exports.index(version)]
        ):
            return False
        if any(
            e["source"] == 36
            and e["attributes"].get("劑型") not in (None, "", self.form)
            for e in record["edges"]
        ):
            return False
        if any(
            f["origin"] == "label"
            and (f.get("url"), f.get("document_sha256"))
            != (self.documents[0].url, self.documents[0].document_sha256)
            for f in record["facts"]
        ):
            return False
        edges = [e for e in record["edges"] if e["source"] == 43]
        if len({e["row"] for e in edges}) != len(edges):
            return False
        if not self.dl_hcl:
            return bool(self.stop)
        if not self.mg_by_code or len(self.mg_by_code) != len(edges):
            return False
        rows = {e["attributes"]["成分代碼"]: e["attributes"] for e in edges}
        return (
            rows.keys() == self.mg_by_code.keys()
            and rows[DL_CODE]["成分名稱"] == DL_TERM
            and all(
                rows[c]["含量單位"] == "MG" and Decimal(rows[c]["含量"]) == Decimal(mg)
                for c, mg in self.mg_by_code.items()
            )
        )


class ReviewBatch(Strict):
    version: Literal["tw-profile/41"]
    base_sha256: Digest
    exports: list[dict[str, Digest]]
    permits: dict[str, ProductReview]
