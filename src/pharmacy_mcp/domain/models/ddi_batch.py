"""Append-only DDI evidence. Search hits cannot create clinical statements."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

PMID = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,11}$")]
Hash = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Text = Annotated[str, Field(min_length=1, max_length=800)]
Record = dict[str, Any]


class StrictRecord(BaseModel):
    model_config = ConfigDict(
        extra="forbid", allow_inf_nan=False, str_strip_whitespace=True
    )


class Exposure(StrictRecord):
    """Trial arms as reported, never a product dose recommendation."""

    substance: Text
    daily_mg: list[Annotated[int, Field(strict=True, gt=0)]] = Field(min_length=1)
    planned_days: int = Field(strict=True, gt=0)
    participants: int = Field(strict=True, gt=0)
    design: Literal["randomized_crossover", "randomized_parallel"]
    comparator: Literal["placebo"]
    population: Text
    applicability: Literal["study_only"]


class KineticArm(StrictRecord):
    """Observed study conditions. No extrapolation to named products."""

    probe: Text
    coadministered: Text
    cohort: Text
    participants: int = Field(strict=True, gt=0)
    probe_regimen: Text
    coadministered_regimen: Text
    comparator: Text
    design: Literal["within_subject", "crossover", "randomized_crossover"]
    observation: Literal["change", "no_apparent_change", "stratified"]
    compare_with: list[Text] = Field(default_factory=list)
    common_endpoint: Text | None = None
    applicability: Literal["study_only"]

    @model_validator(mode="after")
    def check(self) -> Self:
        if (
            self.probe == self.coadministered
            or self.probe in self.compare_with
            or self.coadministered in self.compare_with
            or len(self.compare_with) != len(set(self.compare_with))
            or bool(self.common_endpoint) != bool(self.compare_with)
            or (
                self.compare_with
                and (
                    self.design == "within_subject" or self.observation == "stratified"
                )
            )
        ):
            raise ValueError("Invalid crossover comparison")
        return self


class OralAUCStratum(StrictRecord):
    """An oral probe observation at one studied co-exposure, never a dose rule."""

    coadministered_mg: float = Field(gt=0, strict=True)
    result: Literal["increase", "no_apparent_change"]
    n: int = Field(strict=True, gt=0)
    auc_obs_gmr: float = Field(strict=True, gt=0)
    ci90: tuple[float, float]
    p_value: str = Field(pattern=r"^<?0[.][0-9]+$")
    abstract_auc_fold: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def observed(self) -> Self:
        low, high = self.ci90
        if not 0 < low <= self.auc_obs_gmr <= high or (
            (self.result == "increase" and self.auc_obs_gmr <= 1)
            or (self.result == "no_apparent_change" and not low <= 1 <= high)
        ):
            raise ValueError("Inconsistent reported oral AUC interval")
        return self


class FormulationArm(StrictRecord):
    """Separate crossover experiments, each with its own within-study control."""

    formulation: Literal["micronized", "non_micronized"]
    participants: int = Field(gt=0, strict=True)
    studied_mg: float = Field(gt=0, strict=True)
    comparator: Text
    absorption: Literal["faster", "increased_exposure"]
    total_exposure: Literal["no_change_reported", "increased"]
    auc_0_3h_fold: float | None = Field(gt=0, strict=True)
    total_auc_fold: float | None = Field(gt=0, strict=True)
    cmax_fold: float | None = Field(gt=0, strict=True)


class PsychomotorContext(StrictRecord):
    """Reported within-subject contrasts. No interaction coefficient was derived."""

    pmcid: Literal["PMC3240720"]
    content_sha256: Literal[
        "63081d909ad70f82ba799e93f06857702d28e5591f545fee780f8648373ae075"
    ]
    sections: Literal["2.1–2.4, 3.1–3.2"]
    design: Literal["randomized_double_blind_crossover"]
    healthy_volunteers: Literal[15]
    conditions: tuple[
        Literal["placebo"],
        Literal["carisoprodol"],
        Literal["oxycodone"],
        Literal["sequential_combination"],
    ]
    first: Literal["carisoprodol"]
    second: Literal["oxycodone"]
    interval_minutes: Literal[60]
    window_after_second_minutes: tuple[Literal[30], Literal[300]]
    comparator: Literal["placebo"]
    impaired_tests: tuple[Literal["ART"], Literal["DSST"], Literal["LRT"]]
    excluded_early_minutes_after_first: tuple[Literal[30], Literal[60]]
    interaction_coefficient: None
    product_effect: Literal["not_established"]


LOW_GA_EXTRACT = "glycyrrhiza glabra extract (low glycyrrhizic acid)"


class StatinTimeCourse(StrictRecord):
    """Clinical paragraph only. The AUC reported in the abstract is from rats."""

    pmcid: Literal["PMC10213937"]
    content_sha256: Literal[
        "7843c7858efb211b98a4e1b77328c9d6ee82b23ad94af3cfa4791712288431d2"
    ]
    sections: Literal[
        "Patient blood sample collection in clinics / Effects of VOR on ATO pharmacokinetics in clinical practice"
    ]
    population: Literal["critical_care_patients"]
    participants: Literal[3]
    comparator: Literal["atorvastatin alone"]
    analyte: Literal["parent atorvastatin in plasma"]
    atorvastatin_mg: Literal[20]
    voriconazole_route: Literal["intravenous"]
    postdose_hours: tuple[Literal[0], Literal[1], Literal[2], Literal[12], Literal[24]]
    reported_fold: tuple[float, float, float, float, float]
    metabolite_alignment: Literal["unresolved_four_percentages_five_times"]
    human_auc_ratio: None

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.reported_fold != (3.89, 1.60, 2.79, 10.07, 16.89):
            raise ValueError("Changed atorvastatin time points")
        return self


class SafetyArm(StrictRecord):
    """Event denominators in the reviewed parallel trial, not pooled rates."""

    daily_mg: dict[Text, Annotated[int, Field(strict=True, gt=0)]]
    randomized_fig1: int = Field(strict=True, gt=0)
    lost: int = Field(strict=True, ge=0)
    analyzed: int = Field(strict=True, gt=0)
    male: int = Field(strict=True, gt=0)
    anejaculation_male: int = Field(strict=True, ge=0)
    orthostatic_hypotension_all: int = Field(strict=True, ge=0)

    @model_validator(mode="after")
    def denominators(self) -> Self:
        if (
            self.randomized_fig1 - self.lost != self.analyzed
            or not self.anejaculation_male <= self.male <= self.analyzed
            or self.orthostatic_hypotension_all > self.analyzed
        ):
            raise ValueError("Inconsistent event denominator")
        return self


class SilodosinSafety(StrictRecord):
    """Fig. 1 and Tables 1–2. Preserve missing comparisons and reported p values."""

    arms: dict[str, SafetyArm]
    reported_p: dict[
        Text, dict[Text, Annotated[float, Field(strict=True, ge=0, le=1)] | None]
    ]
    locators: dict[Text, Text]
    population: Text
    unresolved: list[Text]
    next_step: Text
    citation: Text
    license: Text
    changes: Text
    doi: Text
    sha256: Hash
    url: Text
    observed: Text

    @model_validator(mode="after")
    def verify_source(self) -> Self:
        # Also binds the A/B/C assignments and the absent A-C p value.
        payload = json.dumps(self.model_dump(mode="json"), sort_keys=True).encode()
        if (
            hashlib.sha256(payload).hexdigest()
            != "b9c7e55ffd47d792dc9c720a8114ea9901fde34deb38a95dbdca00a83529a0d5"
        ):
            raise ValueError("Changed silodosin trial table or source")
        return self


# Per administration in the combination and each component control.
MATCHED_MONOTHERAPY_MG = {
    "17581601": {"lercanidipine": 10, "enalapril": 20},
    "31420703": {"betahistine": 8, "cinnarizine": 25},
    "3495259": {"cinnarizine": 40, "domperidone": 30},
    "21401214": {"cinnarizine": 20, "dimenhydrinate": 40},
}


class ComponentControls(StrictRecord):
    """Observed arms, with no assumption that either component dose was matched."""

    monotherapy: dict[Text, Text] = Field(min_length=2, max_length=2)
    combination: Text
    dose_basis: Literal[
        "redistributed",
        "not_verified",
        "different_schedule",
        "variable_dose",
        "different_strength",
    ]


class RatioInterval(StrictRecord):
    """Reported combination / control geometric mean ratio. No equivalence inference."""

    level: Literal[90, 95]
    estimate: float = Field(strict=True, gt=0)
    lower: float = Field(strict=True, gt=0)
    upper: float = Field(strict=True, gt=0)
    includes_unity: bool = Field(strict=True)
    claimed_significant: bool = Field(strict=True)

    @model_validator(mode="after")
    def check_bounds(self) -> Self:
        if not self.lower <= self.estimate <= self.upper or (
            self.includes_unity != (self.lower <= 1 <= self.upper)
        ):
            raise ValueError("Check ratio interval and null value")
        return self


class PFSRegistry(StrictRecord):
    """A single analysis in a registered trial, distinct from the article cutoff."""

    nct: Text
    sha256: Hash
    observed: date
    updated: date
    study: Text
    time_frame: Text
    add_on_n: int = Field(strict=True, gt=0)
    control_n: int = Field(strict=True, gt=0)
    add_on_months: Text
    control_months: Text
    hazard_ratio: Text
    hr_ci95: tuple[Text, Text]
    p_value: Text
    shared_control_with: Text | None = None
    pool: Literal[False]


class Finding(StrictRecord):
    pfs_registry: PFSRegistry | None = None
    comparison_basis: (
        Literal[
            "dose_normalized_formulations",
            "variable_dose_crossover",
            "limited_detectability",
            "observational_add_on",
            "population_pk_covariate",
            "historical_pk_control",
            "titrated_rescue",
            "discretionary_rescue",
            "combination_vs_untreated",
            "uncontrolled_combination",
        ]
        | None
    ) = None
    ratio_intervals: dict[Literal["auc", "cmax"], RatioInterval] | None = Field(
        default=None, min_length=1
    )
    component_controls: ComponentControls | None = None
    isobole: Literal["additive", "synergistic"] | None = None
    matched_monotherapy_mg: (
        dict[Text, Annotated[int, Field(strict=True, gt=0)]] | None
    ) = None
    silodosin_safety: SilodosinSafety | None = None
    statin_time_course: StatinTimeCourse | None = None
    psychomotor_context: PsychomotorContext | None = None
    formulation_arms: list[FormulationArm] | None = Field(
        default=None, min_length=2, max_length=2
    )
    oral_auc_strata: list[OralAUCStratum] | None = Field(default=None, min_length=2)
    kinetic_arm: KineticArm | None = None
    exposure: Exposure | None = None
    pmid: PMID
    design: Literal[
        "human_pk",
        "human_pk_pd",
        "human_pd",
        "observational",
        "randomized_trial",
        "randomized_add_on",
        "subgroup",
        "in_vitro",
        "in_vitro_model",
        "case_report",
        "human_mechanistic",
        "single_arm_trial",
    ]
    relation: Literal[
        "primary_source",
        "supporting_endpoint",
        "supporting_mechanism",
        "case_signal",
        "association",
        "different_endpoint",
        "different_regimen",
        "contrasting_result",
    ]
    endpoint: Text
    direction: Literal[
        "increased",
        "decreased",
        "inhibited",
        "mixed",
        "undetermined",
        "reported",
        "no_significant_change",
    ]
    observation: Text
    pathways: list[Text]
    measurements: dict[str, float] = Field(default_factory=dict)
    locator: Text = "abstract"

    def check_pfs(self, pair: tuple[str, str]) -> None:
        # These are independently reviewed article and registry estimates. The
        # same CLL11 PMID covers two contrasts, with one shared control group.
        reviewed = {
            (
                "24401022",
                "obinutuzumab",
            ): "4321b36d06a2cd832b380990e9f8a4ced2d32c0f24b47388451b51accf8a476c",
            (
                "24401022",
                "rituximab",
            ): "1d5e2e902399924bfb35b8701381014845e5db5e476fb918f9a26ef9a753ccce",
            (
                "25882396",
                "ofatumumab",
            ): "ab594170860eced26d5a43ce4ddda3cd6db9db02d8923c78aa427ae2111eeca3",
        }
        if (
            not self.pfs_registry
            or self.design != "randomized_add_on"
            or self.direction != "reported"
            or self.locator != "abstract"
            or pair[1] != "chlorambucil"
            or self.component_controls
            or self.comparison_basis
        ):
            raise ValueError("Require the original add-on comparison")
        payload = [self.pfs_registry.model_dump(mode="json"), self.measurements]
        if hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode()
        ).hexdigest() != reviewed.get((self.pmid, pair[0])):
            raise ValueError("Check publication, registry cutoff and shared controls")

    def check_statin(self, pair: tuple[str, str]) -> None:
        if (
            self.design != "human_pk"
            or self.relation != "primary_source"
            or self.locator != "abstract"
        ):
            raise ValueError("Check statin design")
        if self.pmid == "37251310":
            if (
                pair != ("voriconazole", "atorvastatin")
                or not self.statin_time_course
                or self.kinetic_arm
                or self.measurements
                or self.endpoint != "atorvastatin plasma concentration by time"
                or self.direction != "increased"
            ):
                raise ValueError("Do not transfer rat AUC to human atorvastatin")
            return
        arm = self.kinetic_arm
        if (
            not arm
            or arm.compare_with
            or arm.design != "randomized_crossover"
            or pair[0] != "fluconazole"
        ):
            raise ValueError("Check independent fluconazole studies")
        expected = {
            ("10952477", "fluvastatin"): (
                12,
                "change",
                "increased",
                "fluvastatin AUC0-infinity",
                {
                    "auc_increase_percent": 84,
                    "cmax_increase_percent": 44,
                    "half_life_increase_percent": 80,
                },
            ),
            ("10952477", "pravastatin"): (
                12,
                "no_apparent_change",
                "undetermined",
                "pravastatin pharmacokinetics",
                {},
            ),
            ("12451430", "rosuvastatin"): (
                14,
                "change",
                "increased",
                "rosuvastatin AUC0-t",
                {
                    "auc_increase_percent": 14,
                    "cmax_increase_percent": 9,
                    "auc_ci90_low": 0.967,
                    "auc_ci90_high": 1.341,
                    "cmax_ci90_low": 0.874,
                    "cmax_ci90_high": 1.355,
                    "individual_auc_ratio_min": 0.59,
                    "individual_auc_ratio_max": 2.23,
                    "individual_cmax_ratio_min": 0.52,
                    "individual_cmax_ratio_max": 2.28,
                },
            ),
        }
        if (
            arm.participants,
            arm.observation,
            self.direction,
            self.endpoint,
            self.measurements,
        ) != expected.get((self.pmid, pair[1])):
            raise ValueError("Changed statin endpoint or population")

    def check_licorice_arm(self, pair: tuple[str, str]) -> None:
        # A study of an authenticated extract cannot identify a registry-only material.
        arm = self.kinetic_arm
        if (
            not arm
            or self.relation != "primary_source"
            or self.design != "human_pk"
            or arm.compare_with
            or self.locator != "abstract"
        ):
            raise ValueError("Missing licorice study context")
        if self.pmid == "36328482":
            if (
                pair[0] != LOW_GA_EXTRACT
                or pair[1]
                not in {"alprazolam", "dextromethorphan", "tolbutamide", "caffeine"}
                or arm.participants != 14
                or arm.design != "within_subject"
                or self.endpoint != pair[1] + " serum AUC"
                or arm.observation != "no_apparent_change"
                or self.measurements
            ):
                raise ValueError("Changed low glycyrrhizic acid extract or AUC")
            return
        midazolam = self.pmid == "20393696"
        if (
            pair != ("glycyrrhizin", "midazolam" if midazolam else "omeprazole")
            or arm.participants != (16 if midazolam else 18)
            or arm.design != "randomized_crossover"
            or arm.observation != "change"
            or self.direction != "decreased"
            or self.endpoint
            != (
                "midazolam plasma AUC (0–infinity)"
                if midazolam
                else "omeprazole plasma concentration"
            )
            or self.measurements
            != (
                {
                    "auc_ratio": 0.77,
                    "auc_ci90_low": 0.70,
                    "auc_ci90_high": 0.89,
                    "cmax_ratio": 0.83,
                    "cmax_ci90_low": 0.74,
                    "cmax_ci90_high": 1.01,
                }
                if midazolam
                else {}
            )
        ):
            raise ValueError("Changed glycyrrhizin study or endpoint")

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.psychomotor_context is not None:
            if (
                self.pmid != "21840651"
                or self.design != "human_pd"
                or self.direction != "mixed"
                or self.relation != "primary_source"
                or self.locator != "abstract"
                or self.endpoint != "subjective effects and psychomotor performance"
                or self.measurements
                or self.kinetic_arm
                or self.exposure
                or self.oral_auc_strata
                or self.formulation_arms
            ):
                raise ValueError("Changed psychomotor comparison")
        elif self.pmid == "21840651":
            raise ValueError("Missing psychomotor context")
        if self.formulation_arms is not None:
            micro, standard = self.formulation_arms
            if (
                self.pmid != "1931470"
                or self.design != "human_pk_pd"
                or self.direction != "mixed"
                or self.kinetic_arm
                or self.exposure
                or self.measurements
                or micro.comparator != standard.comparator
                or (
                    micro.formulation,
                    micro.participants,
                    micro.studied_mg,
                    micro.absorption,
                    micro.total_exposure,
                )
                != ("micronized", 7, 1.75, "faster", "no_change_reported")
                or (micro.auc_0_3h_fold, micro.total_auc_fold, micro.cmax_fold)
                != (None, None, None)
                or (
                    standard.formulation,
                    standard.participants,
                    standard.studied_mg,
                    standard.absorption,
                    standard.total_exposure,
                )
                != ("non_micronized", 6, 2.5, "increased_exposure", "increased")
                or (standard.auc_0_3h_fold, standard.total_auc_fold, standard.cmax_fold)
                != (5, 3, 3)
            ):
                raise ValueError("Changed glyburide formulation or study arm")
        elif self.pmid == "1931470":
            raise ValueError("Missing glyburide formulation arms")
        if self.oral_auc_strata is not None:
            arm = self.kinetic_arm
            doses = [s.coadministered_mg for s in self.oral_auc_strata]
            if (
                self.design != "human_pk"
                or not arm
                or arm.observation != "stratified"
                or self.direction != "mixed"
                or self.endpoint != f"{arm.probe} oral AUC by {arm.coadministered} dose"
                or any(row.n > arm.participants for row in self.oral_auc_strata)
                or self.measurements
                or doses != sorted(set(doses))
                or len({s.result for s in self.oral_auc_strata}) != 2
            ):
                raise ValueError("Check dose-specific oral AUC observations")
        if (self.design == "single_arm_trial") != (
            self.comparison_basis == "uncontrolled_combination"
        ):
            raise ValueError("Single-arm trial requires an uncontrolled combination")
        if self.comparison_basis:
            if (
                self.direction != "reported"
                or self.relation != "primary_source"
                or self.pathways
                or self.component_controls
                or self.kinetic_arm
                or self.matched_monotherapy_mg
                or self.exposure
                or self.formulation_arms
            ):
                raise ValueError("Limited comparison cannot establish a causal role")
            if self.comparison_basis == "dose_normalized_formulations":
                if self.design != "human_pk" or set(self.ratio_intervals or {}) != {
                    "auc",
                    "cmax",
                }:
                    raise ValueError("Require both dose-normalized PK intervals")
            elif self.comparison_basis in {
                "observational_add_on",
                "population_pk_covariate",
                "historical_pk_control",
                "titrated_rescue",
                "discretionary_rescue",
                "combination_vs_untreated",
            }:
                expected = (
                    "observational"
                    if self.comparison_basis
                    not in {
                        "titrated_rescue",
                        "discretionary_rescue",
                        "combination_vs_untreated",
                    }
                    else "randomized_trial"
                )
                if self.design != expected or self.ratio_intervals or self.isobole:
                    raise ValueError("Wrong design for a limited response comparison")
            elif self.comparison_basis == "uncontrolled_combination":
                if self.ratio_intervals or self.isobole:
                    raise ValueError(
                        "Uncontrolled combination has no comparative estimate"
                    )
            elif self.comparison_basis == "limited_detectability":
                if self.design != "human_pk_pd" or self.ratio_intervals:
                    raise ValueError("Limited detection cannot support exposure ratios")
            elif self.design != "human_pd" or self.ratio_intervals:
                raise ValueError("Variable-dose response is not a PK contrast")
        if self.design == "randomized_add_on" and (
            self.pathways or self.relation != "primary_source"
        ):
            raise ValueError(
                "An add-on outcome cannot establish a pathway or confirm a DDI"
            )
        if (self.relation == "case_signal") != (self.design == "case_report"):
            raise ValueError("Case reports must be identified as case signals")
        if (
            self.design.startswith("in_vitro")
            and self.relation != "supporting_mechanism"
        ):
            raise ValueError("An assay cannot establish a human outcome")
        for name, value in self.measurements.items():
            if not name.isidentifier() or ("ratio" in name.split("_") and value <= 0):
                raise ValueError("Invalid measurement name or ratio")
        return self


class PublisherPDF(StrictRecord):
    """Pinned public publisher copy for the two-arm pediatric report."""

    sha256: Literal["72d526ae1cac56fd706ee38b80ea87d7bf719ac186c4dc3dcd828422f8266365"]
    url: Literal["https://pjps.pk/uploads/2025/07/1752905276.pdf"]
    observed: date


class Paper(StrictRecord):
    publisher_pdf: PublisherPDF | None = None
    pmid: PMID
    title: Text
    year: str
    doi: str | None
    abstract_sha256: Hash
    pmcid: str | None = Field(default=None, pattern=r"^PMC[0-9]+$")
    xml_sha256: Hash | None = None
    html_sha256: Hash | None = None


class Search(StrictRecord):
    # A batched OR expression can exceed the narrative fields' 800 characters.
    query: str = Field(min_length=1, max_length=2048)
    observed: date
    limit: int = Field(ge=1, le=100)
    pmids: list[PMID]
    total: int | None
    warnings: list[str]


SignalKind = Literal["discordant_results", "context_difference", "source_discrepancy"]


class TaiwanWarning(StrictRecord):
    """A reviewed TFDA insert accompanies a signal, never a new counted pair."""

    pair: tuple[Text, Text]
    permit: str = Field(pattern=r"^衛[署部]藥[製輸]字第[0-9]{6}號$")
    code: str = Field(pattern=r"^[A-Z0-9]{10}$")
    observed: Text
    sha256: Hash
    section_sha256: dict[Literal["5", "8"], Hash] = Field(min_length=1)
    summary: Text
    clinical_transfer: Literal[False]

    @model_validator(mode="after")
    def check_capture(self) -> Self:
        if datetime.fromisoformat(self.observed).tzinfo is None:
            raise ValueError("Missing TFDA observation timezone")
        return self


class Signal(StrictRecord):
    taiwan_warning: TaiwanWarning | None = None
    kind: SignalKind
    status: Literal["unresolved"] = "unresolved"
    contexts: dict[PMID, Text] = Field(min_length=1)
    variables: list[Text] = Field(min_length=1)
    uncertainty: Text


class FollowUp(StrictRecord):
    reason: Text
    next_step: Text
    scope: Literal["endpoint", "signal"]


class Decision(StrictRecord):
    follow_up: FollowUp | None = None
    signal: Signal | None = None
    pair: tuple[Text, Text]
    searches: list[Text] = Field(min_length=1)
    findings: list[Finding]
    gap: Text | None = None
    lead_pmids: list[PMID] = Field(default_factory=list)
    new: bool = False

    def is_add_on_comparison(self, conditions: list[StudyCondition]) -> bool:
        """Keep differing add-on trials together without inferring DDI direction."""
        if len(self.findings) < 2 or not self.signal or not self.follow_up:
            return False
        pmids = {f.pmid for f in self.findings}
        bound = {
            (c.pmid, c.endpoint, c.locator)
            for c in conditions
            if sorted(c.pair) == sorted(self.pair)
            and c.measured_entity == "physiologic_response"
        }
        return (
            self.signal.kind in {"context_difference", "discordant_results"}
            and self.follow_up.scope == "signal"
            and len(pmids) == len(self.findings)
            and pmids == self.signal.contexts.keys()
            and all(
                f.design == "randomized_add_on"
                and (f.pmid, f.endpoint, f.locator) in bound
                for f in self.findings
            )
        )

    def is_trial_with_case(self) -> bool:
        """Keep a newly reviewed trial and its conflicting case in one atomic decision."""
        if len(self.findings) != 2 or not self.signal or not self.follow_up:
            return False
        trial, case = self.findings
        return (
            trial.design == "randomized_trial"
            and trial.relation == "primary_source"
            and case.design == "case_report"
            and case.relation == "case_signal"
            and not case.pathways
            and trial.pmid != case.pmid
            and self.signal.kind in {"context_difference", "discordant_results"}
            and set(self.signal.contexts) == {trial.pmid, case.pmid}
            and self.follow_up.scope == "signal"
        )


class HistoricalComparison(StrictRecord):
    """Study-specific route and comparator references from the full text."""

    drug: Text
    route: Literal["intravenous", "oral", "intravitreal"]
    references: list[Text] = Field(min_length=1)
    concurrent_control: Literal[False]


class StudyCondition(StrictRecord):
    """Bind additional interpretation to one existing observation and its source."""

    pair: tuple[Text, Text]
    pmid: PMID
    endpoint: Text
    locator: Text
    source_sha256: Hash
    index_drug: Text
    measured_entity: Literal[
        "parent", "metabolite", "parent_and_metabolite", "physiologic_response"
    ]
    metabolite: Text | None = None
    historical_comparison: HistoricalComparison | None = None
    documented_background: list[Text] | None = Field(default=None, min_length=1)
    population: Text
    limits: Text
    clinical_transfer: Literal[False] = False

    @model_validator(mode="after")
    def check_scope(self) -> Self:
        if self.historical_comparison and (
            self.historical_comparison.drug not in self.pair
            or self.locator == "abstract"
        ):
            raise ValueError(
                "Historical comparison requires a full-text locator and a named study drug"
            )
        names = [*self.pair, *(self.documented_background or [])]
        if (
            self.index_drug not in self.pair
            or len(names) != len(set(names))
            or any(n != n.casefold() for n in names)
            or (self.measured_entity in ("metabolite", "parent_and_metabolite"))
            != bool(self.metabolite)
        ):
            raise ValueError("Invalid study population or analyte scope")
        return self

    def attach(self, reports: Record, batch_id: str) -> None:
        trace = reports["traces"].get(tuple(sorted(self.pair)), {})
        matches = [
            f
            for f in trace.get("findings", [])
            if (f["pmid"], f["endpoint"], f["locator"])
            == (self.pmid, self.endpoint, self.locator)
        ]
        source = reports["research"].get(self.pmid, {})
        digest = "abstract_sha256" if self.locator == "abstract" else "xml_sha256"
        expected = source.get(digest)
        if self.locator != "abstract" and source.get("publisher_pdf"):
            expected = source["publisher_pdf"]["sha256"]
        if (
            len(matches) != 1
            or "study_condition" in matches[0]
            or self.source_sha256 != expected
        ):
            raise ValueError(
                "Study condition needs one unannotated observation and matching source"
            )
        matches[0]["study_condition"] = dict(
            self.model_dump(
                mode="json",
                exclude={"pair", "pmid", "endpoint", "locator"},
                exclude_none=True,
            ),
            batch=batch_id,
        )


ADD_ON_LIMIT = "Randomized add-on outcome only. This comparison cannot establish a drug interaction, synergy or causal direction."


class AddOnReview(StrictRecord):
    """Narrow one previously directed randomized result without replacing its source."""

    pair: tuple[Text, Text]
    pmid: PMID
    original_batch: Text
    source_sha256: Hash
    locator: Text
    endpoint: Text
    reason: Text

    def apply(self, reports: Record, batch_id: str) -> None:
        pair = tuple(sorted(self.pair))
        claims = [c for c in reports["claims"] if tuple(sorted(c["pair"])) == pair]
        trace = reports["traces"].get(pair, {})
        findings = trace.get("findings", [])
        if len(claims) != 1 or len(findings) != 1 or trace.get("signals"):
            raise ValueError("Expected one undisputed trial for add-on review")
        claim, finding = claims[0], findings[0]
        condition = finding.get("study_condition", {})
        if (
            claim["type"] != "randomized_trial"
            or finding["design"] != "randomized_trial"
            or finding["relation"] != "primary_source"
            or claim.get("label")
            or claim["pathways"]
            or finding["pathways"]
            or (claim.get("coadministered"), claim.get("affected")) != self.pair
            or finding["pmid"] != self.pmid
            or finding["endpoint"] != self.endpoint
            or claim["endpoint"] != self.endpoint
            or finding["locator"] != self.locator
            or condition.get("batch") != self.original_batch
            or condition.get("measured_entity") != "physiologic_response"
            or condition.get("source_sha256") != self.source_sha256
            or reports["research"][self.pmid].get("xml_sha256") != self.source_sha256
            or self.original_batch >= batch_id
        ):
            raise ValueError("Changed source or ineligible trial for add-on review")
        finding["design_review"] = {
            "batch": batch_id,
            "previous_design": finding["design"],
            "previous_direction": finding["direction"],
            "reason": self.reason,
        }
        finding.update(design="randomized_add_on", direction="reported")
        del claim["coadministered"], claim["affected"]
        claim.update(
            joint_response=True,
            type="randomized_add_on",
            direction="reported",
            mechanism=ADD_ON_LIMIT,
        )


class ProtocolSource(StrictRecord):
    title: Text
    url: str = Field(pattern=r"^https://[^\s]+$", max_length=500)
    sha256: Hash
    observed: datetime


class ProtocolEndpoint(StrictRecord):
    batch: Text
    locator: Text
    endpoint: Text


class ProtocolReview(StrictRecord):
    """Revisit a whole pair without duplicating papers, searches or endpoints."""

    target: Text
    partner: Text
    term: Text
    permit: Text
    section_sha256: Hash
    pmid: PMID
    abstract_sha256: Hash
    source_sha256: Hash
    endpoints: list[ProtocolEndpoint] = Field(min_length=1)
    trial: Text
    sources: list[ProtocolSource] = Field(min_length=2)
    limits: Text
    clinical_transfer: Literal[False] = False

    def attach(self, reports: Record, batch_id: str) -> None:
        pair = tuple(sorted((self.target, self.partner)))
        trace = reports["traces"].get(pair, {})
        paper = reports["research"].get(self.pmid, {})
        findings = trace.get("findings", [])
        expected = {(e.batch, e.endpoint, e.locator) for e in self.endpoints}
        if (
            len({self.target, self.partner, self.term}) != 3
            or any(t.casefold() != t for t in (*pair, self.term))
            or trace.get("signals")
            or len(expected) != len(self.endpoints)
            or len(findings) != len(expected)
            or paper.get("abstract_sha256") != self.abstract_sha256
            or len({s.url for s in self.sources}) != len(self.sources)
            or not any(self.permit in s.title for s in self.sources)
        ):
            raise ValueError("Ineligible formulation review")
        for finding in findings:
            condition = finding.get("study_condition", {})
            key = (condition.get("batch"), finding["endpoint"], finding["locator"])
            digest = (
                "abstract_sha256" if finding["locator"] == "abstract" else "xml_sha256"
            )
            if (
                key not in expected
                or key[0] >= batch_id
                or finding["pmid"] != self.pmid
                or condition.get("source_sha256") != self.source_sha256
                or paper.get(digest) != self.source_sha256
                or "formulation_review" in condition
            ):
                raise ValueError("Changed formulation endpoint or source")
            expected.remove(key)
        for finding in findings:
            condition = finding["study_condition"]
            condition["formulation_review"] = dict(
                self.model_dump(mode="json", exclude={"endpoints", "limits"}),
                batch=batch_id,
                prior_limits=condition["limits"],
            )
            condition["limits"] = self.limits


class EvidenceBatch(StrictRecord):
    version: Literal["ddi-batch/1"]
    batch_id: str = Field(pattern=r"^[0-9]{8}-[a-z0-9-]{1,60}$")
    observed: date
    engine: Text
    searches: dict[str, Search]
    papers: dict[PMID, Paper]
    decisions: list[Decision]
    protocol_reviews: list[ProtocolReview] = Field(default_factory=list)
    conditions: list[StudyCondition] = Field(default_factory=list)
    add_on_reviews: list[AddOnReview] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_links(self) -> Self:
        if self.protocol_reviews:
            if (
                self.decisions
                or self.conditions
                or self.add_on_reviews
                or self.papers
                or self.searches
                or self.observed
                != max(
                    s.observed.date() for r in self.protocol_reviews for s in r.sources
                )
            ):
                raise ValueError("Formulation reviews require a separate dated batch")
            return self
        if (
            not self.decisions
            or not self.searches
            or self.observed != max(r.observed for r in self.searches.values())
        ):
            raise ValueError("Batch must use the last search date")
        seen = set()
        cited = set()
        for decision in self.decisions:
            a, b = decision.pair
            if (
                a == b
                or a != a.casefold()
                or b != b.casefold()
                or tuple(sorted((a, b))) in seen
            ):
                raise ValueError("Invalid or repeated substance pair")
            seen.add(tuple(sorted((a, b))))
            if (decision.findings and decision.gap) or not (
                decision.findings or decision.gap or decision.follow_up
            ):
                raise ValueError("Provide either checked findings or an explicit gap")
            if set(decision.searches) - self.searches.keys():
                raise ValueError("No search record")
            hits = {p for k in decision.searches for p in self.searches[k].pmids}
            if set(decision.lead_pmids) - hits:
                raise ValueError("Lead is absent from search results")
            if (
                decision.new
                and not decision.is_trial_with_case()
                and not decision.is_add_on_comparison(self.conditions)
                and (
                    len(decision.findings) != 1
                    or decision.findings[0].relation != "primary_source"
                )
            ):
                raise ValueError("A new graph edge requires its own original study")
            if decision.signal:
                signal = decision.signal
                if (warning := signal.taiwan_warning) and (
                    sorted(warning.pair) != sorted(decision.pair)
                    or not decision.follow_up
                    or decision.follow_up.scope != "signal"
                ):
                    raise ValueError("Unbound Taiwan warning")
                if not signal.contexts.keys() <= {f.pmid for f in decision.findings}:
                    raise ValueError("Every signal needs checked evidence")
                if signal.kind != "source_discrepancy" and len(signal.contexts) < 2:
                    raise ValueError(
                        "Between-study differences require multiple studies"
                    )
            for f in decision.findings:
                if f.formulation_arms and decision.pair != (
                    "magnesium hydroxide",
                    "glyburide",
                ):
                    raise ValueError("Unrelated formulation experiment")
                if (arm := f.kinetic_arm) and (
                    (arm.coadministered, arm.probe) != decision.pair
                    or f.design != "human_pk"
                    or f.exposure
                    or (arm.common_endpoint and arm.common_endpoint != f.endpoint)
                    or (
                        arm.observation == "no_apparent_change"
                        and f.direction != "undetermined"
                    )
                ):
                    raise ValueError("Wrong kinetic arm pair or endpoint")
                if f.exposure and (
                    f.exposure.substance not in decision.pair
                    or f.design not in {"human_pk", "human_pd", "human_pk_pd"}
                    or len(set(f.exposure.daily_mg)) != len(f.exposure.daily_mg)
                ):
                    raise ValueError("Exposure does not match the human study pair")
                paper = self.papers.get(f.pmid)
                if f.pmid not in hits or not paper or paper.pmid != f.pmid:
                    raise ValueError("Finding has no retrieved article")
                if f.pmid in {"24401022", "25882396"} or f.pfs_registry:
                    f.check_pfs(decision.pair)
                restricted_pk = {
                    "23624757": (
                        "population_pk_covariate",
                        ("stanozolol", "cyclosporine"),
                    ),
                    "8120555": (
                        "historical_pk_control",
                        ("chlorambucil", "cladribine"),
                    ),
                }.get(f.pmid)
                if (
                    restricted_pk
                    and (f.comparison_basis, decision.pair) != restricted_pk
                ):
                    raise ValueError(
                        "Keep original indirect PK comparison and drug pair"
                    )
                if f.comparison_basis in {
                    "population_pk_covariate",
                    "historical_pk_control",
                } and not any(
                    c.pmid == f.pmid
                    and c.endpoint == f.endpoint
                    and c.locator == f.locator
                    and set(c.pair) == {a, b}
                    and c.index_drug == b
                    and c.measured_entity == "parent"
                    for c in self.conditions
                ):
                    raise ValueError("Missing indirect PK conditions")
                comparison = {
                    "21120481": (
                        "uncontrolled_combination",
                        ("imatinib mesylate", "chlorambucil"),
                    ),
                    "17905018": ("discretionary_rescue", ("l-hyoscyamine", "glucagon")),
                    "30768493": (
                        "combination_vs_untreated",
                        ("otilonium bromide", "simethicone"),
                    ),
                    "40672632": (
                        "observational_add_on",
                        ("otilonium bromide", "trimebutine maleate"),
                    ),
                }.get(f.pmid)
                if comparison and (f.comparison_basis, decision.pair) != comparison:
                    raise ValueError("Preserve the original study comparison")
                if f.pmid in {
                    "41965525",
                    "43229610",
                    "33688374",
                    "30768493",
                    "21120481",
                } and (
                    f.comparison_basis
                    != {
                        "41965525": "titrated_rescue",
                        "30768493": "combination_vs_untreated",
                        "21120481": "uncontrolled_combination",
                        "43229610": "observational_add_on",
                        "33688374": "observational_add_on",
                    }[f.pmid]
                    or not decision.signal
                    or decision.signal.kind != "source_discrepancy"
                    or f.pmid not in decision.signal.contexts
                    or not decision.follow_up
                    or decision.follow_up.scope != "signal"
                ):
                    raise ValueError(
                        "Keep the unresolved comparison and source discrepancy"
                    )
                if f.comparison_basis in {
                    "observational_add_on",
                    "titrated_rescue",
                    "discretionary_rescue",
                    "combination_vs_untreated",
                    "uncontrolled_combination",
                } and not any(
                    c.pmid == f.pmid
                    and c.endpoint == f.endpoint
                    and c.locator == f.locator
                    and set(c.pair) == {a, b}
                    and c.measured_entity == "physiologic_response"
                    for c in self.conditions
                ):
                    raise ValueError("Missing response conditions")
                if f.pmid == "26248695" and (
                    decision.pair != ("l-carnitine", "piracetam")
                    or f.comparison_basis != "dose_normalized_formulations"
                    or {
                        k: (
                            v.level,
                            v.estimate,
                            v.lower,
                            v.upper,
                            v.claimed_significant,
                        )
                        for k, v in (f.ratio_intervals or {}).items()
                    }
                    != {
                        "cmax": (90, 0.8849, 0.8119, 0.9646, False),
                        "auc": (90, 1.0255, 1.0062, 1.0451, False),
                    }
                    or f.measurements
                    != {
                        "combination_piracetam_mg_per_tablet": 270,
                        "combination_carnitine_mg_per_tablet": 330,
                        "reference_piracetam_mg_per_tablet": 800,
                    }
                ):
                    raise ValueError(
                        "Check dose-normalized ratios and tablet strengths"
                    )
                if f.pmid == "40355915" and (
                    decision.pair != ("ambroxol hydrochloride", "peginterferon alfa-2b")
                    or f.comparison_basis != "limited_detectability"
                    or f.measurements
                    != {
                        "n": 18,
                        "groups": 3,
                        "interferon_low_ug": 90,
                        "interferon_high_ug": 180,
                        "ambroxol_hcl_mg": 15,
                    }
                ):
                    raise ValueError("Check nebulized arms and blood detection limits")
                if f.pmid == "3528889" and (
                    decision.pair != ("phosphatidylcholine", "piracetam")
                    or f.comparison_basis != "variable_dose_crossover"
                    or f.measurements
                    != {
                        "n": 18,
                        "protocols": 3,
                        "piracetam_min_g_day": 2.4,
                        "piracetam_max_g_day": 9.9,
                        "phosphatidylcholine_g_day": 18,
                    }
                ):
                    raise ValueError("Check crossover protocols and component identity")
                if f.pmid == "29552066" and (
                    decision.pair != ("tinidazole", "norfloxacin")
                    or paper.abstract_sha256
                    != "6d57bd14e1cc895ba49632c3bc1b3d08c68cc271e0136899e1e7c4d917f6357b"
                    or f.locator != "abstract"
                    or {
                        k: (
                            v.level,
                            v.estimate,
                            v.lower,
                            v.upper,
                            v.claimed_significant,
                        )
                        for k, v in (f.ratio_intervals or {}).items()
                    }
                    != {
                        "auc": (90, 1.197, 0.941, 1.522, True),
                        "cmax": (90, 1.087, 0.807, 1.463, True),
                    }
                ):
                    raise ValueError("Check norfloxacin source ratios")
                if f.ratio_intervals:
                    if f.design not in {"human_pk", "human_pk_pd"}:
                        raise ValueError("PK ratio requires a human PK study")
                    if any(
                        v.includes_unity and v.claimed_significant
                        for v in f.ratio_intervals.values()
                    ) and (
                        f.direction != "reported"
                        or f.pathways
                        or not decision.signal
                        or decision.signal.kind != "source_discrepancy"
                        or f.pmid not in decision.signal.contexts
                        or not decision.follow_up
                        or decision.follow_up.scope != "signal"
                    ):
                        raise ValueError("Review significance claim and ratio interval")
                if f.isobole or f.pmid == "9849281":
                    expected = {
                        "mivacurium": "synergistic",
                        "atracurium": "additive",
                        "vecuronium": "synergistic",
                        "rocuronium": "synergistic",
                    }
                    other = set(decision.pair) - {"cisatracurium"}
                    if (
                        f.pmid != "9849281"
                        or len(other) != 1
                        or not f.isobole
                        or f.isobole != expected.get(next(iter(other)))
                        or f.design != "human_pd"
                        or f.direction != "reported"
                        or f.pathways
                        or f.relation != "primary_source"
                    ):
                        raise ValueError("Unbound isobolographic comparison")
                if f.component_controls and (
                    set(f.component_controls.monotherapy) != {a, b}
                    or f.design not in {"randomized_trial", "human_pd", "observational"}
                    or (
                        f.design == "observational"
                        and (
                            f.component_controls.dose_basis != "not_verified"
                            or not any(
                                condition.pmid == f.pmid
                                and set(condition.pair) == {a, b}
                                and condition.endpoint == f.endpoint
                                and condition.locator == f.locator
                                and condition.measured_entity == "physiologic_response"
                                for condition in self.conditions
                            )
                        )
                    )
                    or f.relation not in {"primary_source", "supporting_endpoint"}
                    or f.pathways
                    or f.matched_monotherapy_mg
                    or f.isobole
                    or f.silodosin_safety
                    or f.psychomotor_context
                ):
                    raise ValueError("Invalid component controls")
                matched = MATCHED_MONOTHERAPY_MG.get(f.pmid)
                if f.matched_monotherapy_mg != matched or (
                    matched
                    and (
                        set(decision.pair) != set(matched)
                        or f.design != "randomized_trial"
                        or f.relation != "primary_source"
                        or f.pathways
                    )
                ):
                    raise ValueError("Unbound matched monotherapy controls")
                if (f.silodosin_safety or f.pmid == "38041752") and (
                    not f.silodosin_safety
                    or f.pmid != "38041752"
                    or paper.doi != f.silodosin_safety.doi
                    or paper.pmcid != "PMC11001674"
                    or set(decision.pair) != {"silodosin", "mirabegron"}
                    or f.design != "randomized_trial"
                    or f.direction != "reported"
                    or f.relation != "primary_source"
                    or f.endpoint
                    != "anejaculation in men and orthostatic hypotension in all analyzed participants"
                    or f.measurements
                    or f.pathways
                    or f.locator != "p. 1606 Fig. 1 and p. 1607 Tables 1-2"
                ):
                    raise ValueError("Unbound silodosin comparison")
                if f.statin_time_course and (
                    f.pmid != "37251310"
                    or paper.pmcid != f.statin_time_course.pmcid
                    or paper.doi != "10.3389/fphar.2023.1165950"
                ):
                    raise ValueError("Wrong atorvastatin clinical report")
                if f.pmid in {"37251310", "10952477", "12451430"}:
                    f.check_statin(decision.pair)
                if f.pmid in {"36328482", "20393696", "20350051"}:
                    f.check_licorice_arm(decision.pair)
                if f.psychomotor_context and (
                    decision.pair != ("carisoprodol", "oxycodone")
                    or paper.pmcid != f.psychomotor_context.pmcid
                    or paper.doi != "10.1016/j.drugalcdep.2011.07.006"
                ):
                    raise ValueError("Wrong psychomotor study or pair")
                if paper.publisher_pdf or f.pmid == "40761046":
                    if (
                        not paper.publisher_pdf
                        or paper.publisher_pdf.observed != date(2027, 1, 2)
                        or f.pmid != "40761046"
                        or paper.doi != "10.36721/PJPS.2025.38.4.REG.13415.1"
                        or paper.xml_sha256
                        or paper.html_sha256
                        or decision.pair != ("acetylcysteine", "diphylline")
                        or f.comparison_basis != "observational_add_on"
                        or f.locator != "Methods pp. 1117–1118, Tables 2–3 p. 1120"
                        or f.measurements
                        != {
                            "control_n": 45,
                            "add_on_n": 45,
                            "days": 7,
                            "control_cured_n": 18,
                            "add_on_cured_n": 28,
                            "cured_p": 0.035,
                            "control_effective_pct": 86.67,
                            "add_on_effective_pct": 93.33,
                            "effective_p": 0.292,
                            "control_adverse_pct": 11.11,
                            "add_on_adverse_pct": 15.56,
                            "adverse_p": 0.535,
                        }
                        or not any(
                            c.pmid == f.pmid
                            and c.source_sha256 == paper.publisher_pdf.sha256
                            for c in self.conditions
                        )
                    ):
                        raise ValueError(
                            "Preserve publisher PDF, add-on groups and Tables 2–3"
                        )
                elif f.oral_auc_strata or paper.html_sha256:
                    if not (
                        paper.html_sha256
                        and paper.pmcid
                        and not paper.xml_sha256
                        and f.oral_auc_strata
                        and f.locator != "abstract"
                    ):
                        raise ValueError("Missing source for stratified AUC")
                elif (
                    f.locator != "abstract"
                    and not f.silodosin_safety
                    and not (paper.pmcid and paper.xml_sha256)
                ):
                    raise ValueError("Missing original document for locator")
                cited.add(f.pmid)
        if cited != self.papers.keys():
            raise ValueError("Unreferenced paper")
        return self


def apply_batch(reports: Record, batch: EvidenceBatch) -> None:
    """Merge into a private build copy. A later gap never erases earlier studies."""
    pairs = {tuple(sorted(c["pair"])) for c in reports["claims"]}
    status = reports.setdefault("traces", {})
    for protocol in batch.protocol_reviews:
        protocol.attach(reports, batch.batch_id)
    for review in batch.add_on_reviews:
        review.apply(reports, batch.batch_id)
    for pmid, paper in batch.papers.items():
        record = paper.model_dump(mode="json", exclude_none=True)
        record.update(
            url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            checked="fulltext_section"
            if paper.xml_sha256 or paper.html_sha256 or paper.publisher_pdf
            else "abstract",
        )
        other = reports["research"].get(pmid)
        if other and any(
            other.get(k) != record.get(k) for k in ("abstract_sha256", "doi", "title")
        ):
            raise ValueError(f"Changed article requires review: {pmid}")
        if (
            other
            and other.get("xml_sha256")
            and paper.xml_sha256
            and other["xml_sha256"] != paper.xml_sha256
        ):
            raise ValueError(f"Changed full text requires review: {pmid}")
        if paper.html_sha256:
            record["url"] = f"https://pmc.ncbi.nlm.nih.gov/articles/{paper.pmcid}/"
            if other and other.get("html_sha256") not in (None, paper.html_sha256):
                raise ValueError("Changed article HTML requires review")
        if paper.publisher_pdf:
            record["url"] = paper.publisher_pdf.url
            if other and other.get("publisher_pdf") not in (
                None,
                record["publisher_pdf"],
            ):
                raise ValueError("Changed publisher PDF requires review")
        if not other or paper.xml_sha256 or paper.html_sha256 or paper.publisher_pdf:
            reports["research"][pmid] = record
    for d in batch.decisions:
        pair = tuple(sorted(d.pair))
        if (pair in pairs) == d.new:
            raise ValueError(f"Unexpected new/existing pair: {pair}")
        if d.new:
            study = d.findings[0]
            roles: Record = (
                {"joint_response": True}
                if study.matched_monotherapy_mg
                or study.comparison_basis
                or study.component_controls
                or study.isobole
                or study.silodosin_safety
                or study.psychomotor_context
                or study.design == "randomized_add_on"
                else {"coadministered": d.pair[0], "affected": d.pair[1]}
            )
            stable = json.dumps([d.pair, study.pmid, study.endpoint])
            reports["claims"].append(
                {
                    "id": hashlib.sha256(stable.encode()).hexdigest()[:16],
                    "pair": list(d.pair),
                    "label": None,
                    "sections": [],
                    "type": study.design,
                    "mechanism": "Joint neuromuscular response by isobolographic analysis. Individual ED values do not specify combination doses."
                    if study.isobole
                    else "Combination compared with both matched monotherapies. No interaction contrast, causal direction or synergy established."
                    if study.matched_monotherapy_mg
                    else "Dose-normalized formulation comparison. Product and coingredient effects cannot be separated."
                    if study.comparison_basis == "dose_normalized_formulations"
                    else "Variable-dose crossover. No isolated treatment contrast established."
                    if study.comparison_basis == "variable_dose_crossover"
                    else "Population PK covariate. No isolated exposure contrast or causal direction established."
                    if study.comparison_basis == "population_pk_covariate"
                    else "External historical PK control. Schedule differences prevent isolating a drug effect."
                    if study.comparison_basis == "historical_pk_control"
                    else "Observational add-on comparison. Baseline and treatment selection may affect the response."
                    if study.comparison_basis == "observational_add_on"
                    else "Protocol-titrated rescue use. No exposure ratio or isolated drug effect established."
                    if study.comparison_basis == "titrated_rescue"
                    else "Rescue use at clinician discretion. Individual coexposure and drug effects cannot be inferred."
                    if study.comparison_basis == "discretionary_rescue"
                    else "Uncontrolled combination trial. No isolated drug effect or clinical synergy established."
                    if study.comparison_basis == "uncontrolled_combination"
                    else "Combination compared with no medication. Neither component effect can be isolated."
                    if study.comparison_basis == "combination_vs_untreated"
                    else "Blood levels mostly below detection. No exposure ratio or causal effect established."
                    if study.comparison_basis == "limited_detectability"
                    else "Both monotherapy arms observed. Component doses may differ. No interaction coefficient, causal direction or synergy established."
                    if study.component_controls
                    else ADD_ON_LIMIT
                    if study.design == "randomized_add_on"
                    else "Secondary safety outcomes by study arm. No causal role, effect modification or equivalence established."
                    if study.silodosin_safety
                    else "Study observation. Pathway context does not establish individual mediation.",
                    "pathways": study.pathways,
                    "endpoint": study.endpoint,
                    "direction": study.direction,
                    "limitations": study.observation,
                    **roles,
                }
            )
        trace = status.setdefault(pair, {"history": [], "findings": [], "signals": []})
        if (
            d.follow_up
            and d.follow_up.scope == "signal"
            and not (trace["signals"] or d.signal)
        ):
            raise ValueError("No supported signal to follow up")
        if (
            trace["history"]
            and (prior := trace["history"][-1].get("follow_up"))
            and (not d.follow_up or prior["scope"] != d.follow_up.scope)
        ):
            raise ValueError("Open question lost or reclassified without adjudication")
        trace["history"].append(
            {
                "batch": batch.batch_id,
                "observed": batch.observed.isoformat(),
                "gap": d.gap,
                **({"follow_up": d.follow_up.model_dump()} if d.follow_up else {}),
                "lead_pmids": d.lead_pmids,
                "searches": d.searches,
            }
        )
        if d.signal:
            signal = d.signal.model_dump(mode="json", exclude_none=True)
            if signal not in trace["signals"]:
                trace["signals"].append(signal)
        for finding in d.findings:
            obj = finding.model_dump(mode="json", exclude_none=True)
            if finding.silodosin_safety:
                reports["research"][finding.pmid]["checked"] = "fulltext_section"
            if course := finding.statin_time_course:
                # The batch also binds the PubMed abstract. Expose the actual measurement locator.
                obj["locator"] = course.sections
                obj["statin_time_course"] = course.model_dump(mode="json")
                reports["research"][finding.pmid]["checked"] = "fulltext_section"
            if all(
                obj != {k: v for k, v in prior_f.items() if k != "study_condition"}
                for prior_f in trace["findings"]
            ):
                trace["findings"].append(obj)
    for condition in batch.conditions:
        condition.attach(reports, batch.batch_id)
    reports["retrieved_on"] = max(reports["retrieved_on"], batch.observed.isoformat())
