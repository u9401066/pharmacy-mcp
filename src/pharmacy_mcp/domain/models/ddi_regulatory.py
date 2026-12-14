"""核對監管報告的人體試驗。保留報告原單位與比較組，獨立於 PMID。"""

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    PositiveFloat,
    PositiveInt,
    model_validator,
)

Text = Annotated[str, Field(min_length=1)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class Record(BaseModel):
    model_config = ConfigDict(
        extra="forbid", allow_inf_nan=False, str_strip_whitespace=True
    )


class Measurement(Record):
    analyte: Text
    endpoint: Literal["Cmax", "Cmin", "AUC0-24h", "AUC0-48h"]
    estimate: PositiveFloat
    ci90: tuple[PositiveFloat, PositiveFloat] | None
    concordant_auc_claim: str | None = None

    @model_validator(mode="after")
    def bounds(self) -> "Measurement":
        if self.ci90 and not self.ci90[0] <= self.estimate <= self.ci90[1]:
            raise ValueError("Invalid interval")
        return self


class Contrast(Record):
    comparison: Text
    n: PositiveInt
    scale: Literal["ratio", "percent_of_reference"]
    measurements: list[Measurement] = Field(min_length=1)


class Trial(Record):
    trial_id: Text
    locator: Text
    design: Text
    limitations: Text
    contrasts: list[Contrast] = Field(min_length=1)


class Review(Record):
    jurisdiction: Literal["US"]
    nda: str = Field(pattern=r"^NDA[0-9]{6}$")
    approval_date: date
    effective_on: None
    observed_at: AwareDatetime
    brand: str = Field(pattern=r"^[A-Za-z]+$")
    index_url: Text
    url: Text
    document_sha256: Digest
    coadministered: Text
    affected: Text
    status: Literal["partial_human_pk"]
    remaining: Text
    next_step: Text
    trials: list[Trial] = Field(min_length=1)

    @model_validator(mode="after")
    def check_source(self) -> "Review":
        import re

        for url, suffix in [(self.url, "pdf"), (self.index_url, "html")]:
            root = f"https://www.accessdata.fda.gov/drugsatfda_docs/nda/{self.approval_date.year}/{self.nda[3:]}"
            if not url.startswith(root) or not re.fullmatch(
                r"[A-Za-z0-9_]+\." + suffix, url[len(root) :]
            ):
                raise ValueError("Invalid FDA review URL")
        if self.approval_date > self.observed_at.date():
            raise ValueError("Invalid observation date")
        return self


class RegulatoryEvidence(Record):
    schema_version: Literal["ddi-regulatory/1"]
    snapshot: Digest
    reviews: list[Review] = Field(min_length=1)

    def bind(
        self, snapshot: str, claims: list[dict[str, Any]]
    ) -> dict[tuple[str, ...], dict[str, Any]]:
        if self.snapshot != snapshot:
            raise ValueError("Regulatory snapshot mismatch")
        result = {}
        for review in self.reviews:
            pair = tuple(sorted([review.coadministered, review.affected]))
            related = {c["id"]: c for c in claims if sorted(c["pair"]) == list(pair)}
            if (
                not related
                or pair in result
                or len({t.trial_id for t in review.trials}) != len(review.trials)
            ):
                raise ValueError("Unknown or duplicate review pair or trial")
            for trial in review.trials:
                for arm in trial.contrasts:
                    seen = set()
                    for m in arm.measurements:
                        key = (m.analyte, m.endpoint)
                        if key in seen or m.analyte not in {
                            review.affected,
                            "simvastatin acid"
                            if review.affected == "simvastatin"
                            else review.affected,
                        }:
                            raise ValueError("Duplicate or unrelated analyte")
                        seen.add(key)
                        if m.concordant_auc_claim is not None:
                            claim = related.get(m.concordant_auc_claim, {})
                            if (
                                claim.get("affected") != review.affected
                                or claim.get("endpoint") != f"{m.analyte} AUC"
                                or m.endpoint != "AUC0-24h"
                                or arm.scale != "percent_of_reference"
                                or {"increase_percent": m.estimate - 100}
                                not in claim.get("observations", [])
                            ):
                                raise ValueError("Invalid AUC link")
            result[pair] = review.model_dump(mode="json")
        return result
