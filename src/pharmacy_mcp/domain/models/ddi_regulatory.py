"""核對監管報告的人體試驗。保留報告原單位與比較組，獨立於 PMID。"""

from copy import deepcopy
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
    scale: Literal["ratio", "percent_of_reference", "increase_percent"]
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

        # This older FDA application uses a two-digit year and an unpadded NDA.
        if self.nda == "NDA020973":
            base = "https://www.accessdata.fda.gov/drugsatfda_docs/nda/99/20973_Aciphex"
            if (
                self.approval_date != date(1999, 8, 19)
                or self.observed_at.date() < self.approval_date
                or self.brand != "Aciphex"
                or self.index_url != base + ".html"
                or self.url != base + "_clinphrmr_P10.pdf"
                or (self.coadministered, self.affected) != ("rabeprazole", "digoxin")
            ):
                raise ValueError("Invalid Aciphex review locator")
            return self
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
                                or arm.scale
                                not in ("percent_of_reference", "increase_percent")
                                or {
                                    "increase_percent": m.estimate
                                    - (
                                        100
                                        if arm.scale == "percent_of_reference"
                                        else 0
                                    )
                                }
                                not in claim.get("observations", [])
                            ):
                                raise ValueError("Invalid AUC link")
            result[pair] = review.model_dump(mode="json")
        return result


class LabelCapture(Record):
    url: Text
    observed_at: AwareDatetime
    document_sha256: Digest


class DoseConflict(Record):
    """Two representations of one label disagree with a protocol. Neither is a recommendation."""

    trial_id: Literal["E3810-A001-102"]
    status: Literal["unresolved"]
    scope: Literal["study_conditions_only"]
    drug: Literal["digoxin"]
    field: Literal["maintenance_mg_per_day"]
    protocol_value: Literal["0.25"]
    protocol_locator: Literal["Part 10 p.132, days 2–24"]
    label_value: Literal["2.5"]
    label_locator: Literal["12.3"]
    jurisdiction: Literal["US"]
    set_id: Literal["1eb38279-0237-4967-be7a-c53a826c1138"]
    id: Literal["cc6cb214-ac28-4c8b-9b57-7635ef896038"]
    version: Literal["3"]
    effective_on: date
    openfda: LabelCapture
    dailymed: LabelCapture
    stop: Literal["do_not_infer_dose"]

    @model_validator(mode="after")
    def label_version(self) -> "DoseConflict":
        if (
            self.openfda.url
            != "https://api.fda.gov/drug/label.json?search=id:" + self.id
            or self.dailymed.url
            != "https://dailymed.nlm.nih.gov/dailymed/services/v2/spls/"
            + self.set_id
            + ".xml"
            or self.effective_on != date(2026, 1, 27)
            or any(
                s.observed_at.date() < self.effective_on
                for s in (self.openfda, self.dailymed)
            )
        ):
            raise ValueError("Invalid label version")
        return self


class PeriodArm(Record):
    period1: tuple[PositiveFloat, PositiveFloat]
    period2: tuple[PositiveFloat, PositiveFloat]
    # The change is reported separately, never inferred from rounded means.
    change: tuple[float, PositiveFloat]


class PeriodResult(Record):
    endpoint: Literal["Cmax", "AUC0-24h"]
    unit: Literal["ng/mL", "ng*h/mL"]
    rabeprazole: PeriodArm
    placebo: PeriodArm
    p_between_changes: float = Field(ge=0, le=1)


class PeriodTable(Record):
    trial_id: Literal["E3810-A001-102"]
    locator: Text
    statistic: Literal["mean_sd"]
    rabeprazole_n: Literal[9]
    placebo_n: Literal[7]
    rows: tuple[PeriodResult, PeriodResult]

    @model_validator(mode="after")
    def endpoint_units(self) -> "PeriodTable":
        if {(r.endpoint, r.unit) for r in self.rows} != {
            ("Cmax", "ng/mL"),
            ("AUC0-24h", "ng*h/mL"),
        }:
            raise ValueError("Inconsistent endpoint or unit")
        return self


class RegulatoryAddition(Record):
    schema_version: Literal["ddi-regulatory-addition/1"]
    base_sha256: Digest
    evidence: RegulatoryEvidence
    dose_conflict: DoseConflict
    period_results: PeriodTable

    def extend(
        self,
        base: dict[tuple[str, ...], dict[str, Any]],
        digest: str,
        snapshot: str,
        claims: list[dict[str, Any]],
    ) -> dict[tuple[str, ...], dict[str, Any]]:
        if digest != self.base_sha256:
            raise ValueError("Regulatory baseline mismatch")
        additions = self.evidence.bind(snapshot, claims)
        ran = ("digoxin", "ranolazine")
        acip = ("digoxin", "rabeprazole")
        if additions.keys() != {ran, acip} or ran not in base or acip in base:
            raise ValueError("Conflicting regulatory coverage")
        prior = base[ran]
        continuation = additions[ran]
        if any(
            prior[k] != continuation[k]
            for k in prior
            if k not in {"trials", "remaining", "next_step"}
        ):
            raise ValueError("Different review document")
        if (
            [t["trial_id"] for t in continuation["trials"]] != ["CVT 3011"]
            or any(t["trial_id"] == "CVT 3011" for t in prior["trials"])
            or any(
                c["scale"] != "percent_of_reference"
                for c in continuation["trials"][0]["contrasts"]
            )
        ):
            raise ValueError("Invalid or repeated CVT trial")
        continuation["trials"] = deepcopy(prior["trials"]) + continuation["trials"]
        report = additions[acip]
        if report["nda"] != "NDA020973" or [
            t["trial_id"] for t in report["trials"]
        ] != [self.dose_conflict.trial_id]:
            raise ValueError("Conflicting dose provenance")
        trial = report["trials"][0]
        (arm,) = trial["contrasts"]
        values = {
            m["endpoint"]: (m["estimate"], m["concordant_auc_claim"])
            for m in arm["measurements"]
        }
        if (
            arm["scale"] != "increase_percent"
            or arm["n"] != self.period_results.rabeprazole_n
            or values != {"Cmax": (29, None), "AUC0-24h": (19, "9d7a607d5654cdf9")}
        ):
            raise ValueError("Inconsistent period comparison")
        trial["period_results"] = self.period_results.model_dump(mode="json")
        report["dose_conflict"] = self.dose_conflict.model_dump(mode="json")
        return {**base, **additions}
