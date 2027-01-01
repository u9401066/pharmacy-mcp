"""Clinical trial tables and summaries with no verified PubMed link."""

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, Field, PositiveFloat, PositiveInt, model_validator

from pharmacy_mcp.domain.models.ddi_regulatory import Digest, Record, Text

Page = Annotated[int, Field(gt=0, strict=True)]


class Receipt(Record):
    url: Text
    sha256: Digest
    observed: AwareDatetime
    bytes: PositiveInt


class Filing(Record):
    jurisdiction: Literal["US"]
    brand: Text
    approved: date
    effective_on: None
    application: Receipt
    index: Receipt
    pdf: Receipt

    def check(self, nda: str) -> None:
        prefix = "https://www.accessdata.fda.gov/drugsatfda_docs/nda/"
        if nda not in FILINGS:
            raise ValueError("Unknown FDA application")
        brand, index, pdf, _ = FILINGS[nda]
        if (
            self.brand != brand
            or self.index.url != prefix + index
            or self.pdf.url != prefix + pdf
            or self.application.url
            != "https://api.fda.gov/drug/drugsfda.json?search=application_number:" + nda
            or min(r.observed.date() for r in (self.application, self.index, self.pdf))
            < self.approved
        ):
            raise ValueError("Unbound FDA application")


FILINGS = {
    "NDA022206": (
        "RAPAFLO",
        "2008/022206s000TOC.html",
        "2008/022206s000_ClinPharmR.pdf",
        "silodosin",
    ),
    "NDA020667": (
        "MIRAPEX",
        "98/020667.html",
        "98/020667a_clinpharm.pdf",
        "pramipexole",
    ),
    "NDA021411": (
        "STRATTERA",
        "2002/21-411_Strattera.html",
        "2002/21-411_Strattera_biopharmr_P3.pdf",
        "atomoxetine (hydrochloride)",
    ),
}


class PublicationCheck(Record):
    candidate_pmid: Annotated[str, Field(pattern=r"^[1-9][0-9]*$")]
    abstract_sha256: Digest
    observed: date
    field: Literal["coadministration_days"]
    review: Text
    abstract: Text
    status: Literal["unresolved"]
    reason: Text

    @model_validator(mode="after")
    def disagreement(self) -> "PublicationCheck":
        if self.review == self.abstract:
            raise ValueError("Missing publication difference")
        return self


class TrialValue(Record):
    endpoint: Literal[
        "Cmax", "AUC", "AUC0-12h", "AUC0-inf", "AUC0-tau", "half_life", "clearance"
    ]
    estimate: PositiveFloat
    scale: Literal["ratio", "increase_percent", "decrease_percent"]
    ci90: tuple[PositiveFloat, PositiveFloat] | None

    @model_validator(mode="after")
    def bounds(self) -> "TrialValue":
        if self.ci90 and not self.ci90[0] <= self.estimate <= self.ci90[1]:
            raise ValueError("Invalid interval")
        return self


class ArmCount(Record):
    pdf_page: Page
    locator: Text
    value: PositiveInt


class TrialConflict(Record):
    field: Literal["placebo_n"]
    values: list[ArmCount] = Field(min_length=2)
    status: Literal["unresolved"]


class TrialObservation(Record):
    nda: Text
    kind: Literal["review_table", "review_summary"]
    coadministered: Text
    affected: Text
    trial_id: Text | None
    n: PositiveInt
    pdf_pages: list[Page] = Field(min_length=1)
    locator: Text
    design: Text
    direction: Literal["increased", "no_significant_change", "reported"]
    measurements: list[TrialValue]
    limits: Text
    next_step: Text
    conflict: TrialConflict | None
    publication_check: PublicationCheck | None = None

    @model_validator(mode="after")
    def scope(self) -> "TrialObservation":
        if (
            self.coadministered == self.affected
            or any(
                key != key.casefold() for key in [self.coadministered, self.affected]
            )
            or (self.kind == "review_table") != bool(self.trial_id)
            or (not self.measurements and self.direction != "reported")
            or len({m.endpoint for m in self.measurements}) != len(self.measurements)
            or self.pdf_pages != sorted(set(self.pdf_pages))
        ):
            raise ValueError("Ambiguous trial arm")
        if self.conflict:
            values = self.conflict.values
            if len({v.value for v in values}) < 2 or not {
                v.pdf_page for v in values
            } <= set(self.pdf_pages):
                raise ValueError("Unbound trial conflict")
        return self


class TrialReviews(Record):
    schema_version: Literal["ddi-trial-reviews/1"]
    documents: dict[str, Filing]
    observations: list[TrialObservation] = Field(min_length=1)

    def index(self) -> dict[tuple[str, ...], list[dict[str, Any]]]:
        if set(self.documents) != {o.nda for o in self.observations}:
            raise ValueError("Unbound FDA review")
        for nda, doc in self.documents.items():
            doc.check(nda)
        seen = set()
        result: dict[tuple[str, ...], list[dict[str, Any]]] = {}
        for o in self.observations:
            pair = tuple(sorted((o.coadministered, o.affected)))
            if FILINGS[o.nda][3] not in pair:
                raise ValueError("Wrong FDA product")
            key = (pair, o.nda, o.trial_id)
            if key in seen:
                raise ValueError("Duplicate FDA study")
            seen.add(key)
            result.setdefault(pair, []).append(
                {
                    **o.model_dump(mode="json"),
                    "source": self.documents[o.nda].model_dump(mode="json"),
                    "clinical_transfer": False,
                    "pmid": None,
                }
            )
        return result
