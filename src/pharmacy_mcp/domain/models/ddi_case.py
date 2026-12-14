"""DOI-indexed published signals, separate from quantitative studies."""

from datetime import date
from typing import Literal

from pydantic import AwareDatetime, Field

from pharmacy_mcp.domain.models.ddi_batch import Hash, Record, StrictRecord, Text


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
