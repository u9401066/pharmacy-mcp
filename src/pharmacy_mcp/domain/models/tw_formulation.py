"""One explicit, single-basis Taiwan formula. No implicit expansion of row limits."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Amount = Annotated[str, Field(pattern=r"^[0-9]{1,6}(?:\.[0-9]{1,6})?$")]
Code = Annotated[str, Field(pattern=r"^[0-9]{10}$")]
Basis = Literal["capsule", "tablet", "mL", "g"]
FORMS = {
    "capsule": {"膠囊劑"},
    "tablet": {"錠劑", "糖衣錠"},
    "mL": {"內服液劑", "糖漿劑"},
    "g": {"內服顆粒劑", "散劑"},
}
MARKS = {
    "capsule": {
        "eachcapsulecontains:",
        "eachcapsule(410mg)contains:",
        "eachcapsule(425mg)contains:",
        "eachcapsule(490mg)contains:",
        "eachcapsule(500mg)contains:",
    },
    "tablet": {"eachtabletcontains:", "eachtablet(300mg)contains:"},
    "mL": {"eachmlcontains:"},
    "g": {"eachgmcontains:", "eachgramcontains:"},
}


def rows_digest(rows: list[dict[str, str]]) -> str:
    """Row numbers may shift across exports. Keep the full ordered raw values."""
    return hashlib.sha256(
        json.dumps(
            rows, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


class Formula(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str
    section: Literal["1.1", "PDF p.1 成分"]
    jurisdiction: Literal["TW"]
    observed_at: AwareDatetime
    effective_on: None
    document_sha256: Digest
    rows_sha256: Digest
    form: str
    basis: Basis
    mg_by_code: dict[Code, Amount] = Field(min_length=5, max_length=6)

    @model_validator(mode="after")
    def check_positive(self) -> Formula:
        if self.form not in FORMS[self.basis]:
            raise ValueError("Incompatible form and basis")
        if any(Decimal(n) <= 0 for n in self.mg_by_code.values()):
            raise ValueError("Nonpositive label amount")
        return self

    def valid_link(self, permit: str) -> bool:
        if self.section == "1.1":
            return self.url == "https://mcp.fda.gov.tw/exportpdf/" + permit
        return bool(
            re.fullmatch(
                r"https://mcp\.fda\.gov\.tw/insert/pdfcasefile/i_[a-f0-9-]{36}\?c=2",
                self.url,
            )
        )

    def conflict(self, record: dict[str, Any]) -> str | None:
        if record.get("facts_truncated") or any(
            f.get("origin") == "label"
            and (
                f.get("document_sha256") != self.document_sha256
                or f.get("url") != self.url
            )
            for f in record.get("facts", [])
        ):
            return "label_version"
        edges = record["edges"]
        links = [e["attributes"]["insert_urls"] for e in edges if e["source"] == 39]
        forms = [e["attributes"]["劑型"] for e in edges if e["source"] == 37]
        if (
            record["edges_truncated"]
            or links != [[self.url]]
            or not self.valid_link(record["permit"])
            or forms != [self.form]
        ):
            return "source_or_form"
        rows = [e["attributes"] for e in edges if e["source"] == 43]
        if (
            len(rows) != len(self.mg_by_code)
            or {r["成分代碼"] for r in rows} != self.mg_by_code.keys()
        ):
            return "component_set"
        bases = {r["處方標示"] for r in rows}
        if (
            len(bases) != 1
            or "".join(bases.pop().casefold().split()).replace("：", ":")
            not in MARKS[self.basis]
        ):
            return "basis"
        for r in rows:
            if r["含量單位"] != "MG":
                return "unit"
            for value in [r["含量"]] + ([r["含量描述"]] if r["含量描述"] else []):
                if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,6})?", value) or Decimal(
                    value
                ) != Decimal(self.mg_by_code[r["成分代碼"]]):
                    return "amount"
        if self.rows_sha256 != rows_digest(rows):
            return "changed_row"
        return None


class FormulationBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal["tw-profile/11", "tw-profile/13"]
    base_sha256: Digest
    exports: list[dict[str, Digest]] = Field(min_length=1)
    permits: dict[str, Formula] = Field(min_length=1)

    @model_validator(mode="after")
    def check_sources(self) -> FormulationBatch:
        if any(set(s) != {"37", "39", "43"} for s in self.exports) or any(
            not re.fullmatch(r"(?:衛[部署]|內衛)藥[製輸]字第[0-9]{6}號", p)
            or not f.valid_link(p)
            for p, f in self.permits.items()
        ):
            raise ValueError("Invalid formulation evidence")
        return self
