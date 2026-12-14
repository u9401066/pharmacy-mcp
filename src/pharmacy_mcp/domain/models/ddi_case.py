"""DOI-indexed published signals, separate from quantitative studies."""

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, model_validator

from pharmacy_mcp.domain.models.ddi_batch import PMID, Hash, Record, StrictRecord, Text


class Capture(StrictRecord):
    url: str = Field(pattern=r"^https://[^/]+/\S+$")
    sha256: Hash
    observed_at: AwareDatetime


class PublishedSignal(StrictRecord):
    doi: str = Field(pattern=r"^10\.[0-9]{4,9}/\S+$")
    pmid: None
    claim_id: Text
    pair: tuple[Text, Text]
    jurisdiction: Text
    title: Text
    publication_date: date
    journal: Text
    locator: Text
    html: Capture
    pdf: Capture
    metadata: Capture
    design: Literal["case_report"]
    relation: Literal["case_signal"]
    review: Literal["unreviewed"]
    n: int = Field(strict=True, ge=1, le=1)
    endpoint: Text
    finding: Text
    limitations: list[Text] = Field(min_length=1)
    pathway: Text
    mechanism_status: Literal["proposed_only"]
    causality: Literal["suspected"]
    incidence: None
    exposure_ratio: None
    stop: Text
    remaining: Text
    next_step: Text


class CaseReports(StrictRecord):
    version: Literal["ddi-case-reports/1"]
    through: Text
    snapshot: Hash
    reports: list[PublishedSignal] = Field(min_length=1)

    def bind(self, snapshot: str | None, graph: Record) -> dict[str, list[Record]]:
        if snapshot != self.snapshot:
            raise ValueError("Changed case evidence baseline")
        seen = {(p.get("doi") or "").casefold() for p in graph["research"].values()}
        bound: dict[str, list[Record]] = {}
        for signal in self.reports:
            claims = [c for c in graph["claims"] if c["id"] == signal.claim_id]
            if len(claims) != 1 or tuple(claims[0]["pair"]) != signal.pair:
                raise ValueError("Unmatched case reference")
            if (
                signal.doi.casefold() in seen
                or signal.metadata.url != "https://api.crossref.org/works/" + signal.doi
                or len({signal.html.sha256, signal.pdf.sha256, signal.metadata.sha256})
                != 3
                or any(
                    c.observed_at.date() < signal.publication_date
                    for c in (signal.html, signal.pdf, signal.metadata)
                )
            ):
                raise ValueError("Duplicate or invalid publication")
            seen.add(signal.doi.casefold())
            bound.setdefault(signal.claim_id, []).append(signal.model_dump(mode="json"))
        return bound


class ReportDay(StrictRecord):
    locator: Text
    days: int = Field(strict=True, gt=0)


class TimingDifference(StrictRecord):
    kind: Literal["source_discrepancy"]
    status: Literal["unresolved"]
    endpoint: Text
    narrative: ReportDay
    table: ReportDay


class ReportingRatio(StrictRecord):
    measure: Literal["PRR"]
    value: float = Field(gt=0)
    ci95: tuple[float, float]


class RegistrySignal(StrictRecord):
    """A published series of spontaneous reports, independent of study edges."""

    pair: tuple[Text, Text]
    title: Text
    doi: str = Field(pattern=r"^10\.[0-9]{4,9}/\S+$")
    pmid: PMID
    pmcid: str | None = Field(pattern=r"^PMC[0-9]+$")
    online_date: date
    issue: Text
    html: Capture
    locator: Text
    jurisdiction: Text
    registry: Text
    through_month: str | None = Field(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")
    design: Literal["spontaneous_reports"]
    relation: Literal["case_signal"]
    review: Literal["unreviewed"]
    reports: int = Field(strict=True, gt=0)
    reported_events: dict[Text, Annotated[int, Field(strict=True, gt=0)]] | None
    reports_by_year: (
        dict[
            Annotated[str, Field(pattern=r"^[0-9]{4}$")],
            Annotated[int, Field(strict=True, gt=0)],
        ]
        | None
    )
    follow_up_reported: int | None = Field(strict=True, ge=0)
    finding: Text
    reporting_ratio: ReportingRatio | None
    discrepancy: TimingDifference | None
    limitations: list[Text] = Field(min_length=1)
    causality: Literal["suspected"]
    incidence: None
    exposure_ratio: None
    stop: Text
    next_step: Text

    @model_validator(mode="after")
    def validate_source(self) -> Self:
        left, right = self.pair
        if self.reporting_ratio:
            lower, upper = self.reporting_ratio.ci95
            if not 0 < lower <= self.reporting_ratio.value <= upper:
                raise ValueError("Inconsistent PRR interval")
        if (
            left == right
            or left != left.casefold()
            or right != right.casefold()
            or (
                self.pmcid is not None
                and self.html.url
                != f"https://pmc.ncbi.nlm.nih.gov/articles/{self.pmcid}/"
            )
            or (
                self.pmcid is None
                and not self.html.url.startswith("https://tidsskriftet.no/")
            )
            or (
                self.follow_up_reported is not None
                and self.follow_up_reported > self.reports
            )
            or (self.reported_events is None and self.reports_by_year is None)
            or any(
                sum(group.values()) != self.reports
                for group in (self.reported_events, self.reports_by_year)
                if group is not None
            )
            or (
                self.discrepancy
                and self.discrepancy.narrative.days == self.discrepancy.table.days
            )
        ):
            raise ValueError("Inconsistent registry signal")
        return self
