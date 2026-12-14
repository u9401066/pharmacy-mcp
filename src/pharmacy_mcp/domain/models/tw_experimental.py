"""Distinguish the package declaration from an experimental ingredient target."""

from decimal import Decimal
from typing import Any, Generic, Literal, Self, TypeVar

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from pharmacy_mcp.domain.models.tw_formulation import Digest

ACID = "glycyrrhizic acid"
ACID_CODE = "9200004600"
GRANULE = "衛署藥製字第033395號"
POWDER = "衛署藥製字第019870號"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_min_length=1)


Doi = TypeVar("Doi", str, str | None)


class AbstractRecord(Strict, Generic[Doi]):
    pmid: str = Field(pattern=r"^[1-9][0-9]+$")
    title: str
    doi: Doi
    year: str
    abstract_sha256: Digest
    observed_at: AwareDatetime
    scope: Literal["abstract"]
    study_context: str
    finding: str


class Abstract(AbstractRecord[str]):
    """Records that require an indexed DOI."""


class ExperimentalBinding(Strict):
    source_type: Literal["experimental_binding"]
    section: Literal["PubMed abstracts"]
    experimental_target: str
    clinical_target: None
    product_effect: Literal["not_established"]
    studies: list[Abstract] = Field(min_length=1)
    limitation: str


class NameEvidence(Strict):
    cid: int
    terms: list[str]
    scope: Literal["name_only"]
    url: str
    document_sha256: Digest
    observed_at: AwareDatetime


class PackCheck(Strict):
    title: str
    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    method: Literal["agent_page_transcription"]
    locator: str
    url: str
    document_sha256: Digest
    observed_at: AwareDatetime
    synonyms: NameEvidence
    registered_basis: str
    label_pack_g: str
    registered_codes: list[str]
    label_mg_per_pack: dict[str, str]
    stop: Literal["extra_label_ingredient"] | None
    limitation: str
    next_step: str

    def matches_prior(self, permit: str, previous: dict[str, Any]) -> bool:
        return (
            previous.get("stop") == "mechanism"
            and previous["links"] == [self.url]
            and previous["latest"]["document_sha256"] == self.document_sha256
            and self.synonyms.cid == (14982 if permit == GRANULE else 14130)
            and self.stop == (None if permit == GRANULE else "extra_label_ingredient")
            and previous["missing_codes"]
            == [ACID_CODE if permit == GRANULE else "4040000412"]
        )

    def matches(self, record: dict[str, Any]) -> bool:
        # ProductChecks has already pinned source, ordered rows, form and link.
        edges = record["edges"]
        rows = [e["attributes"] for e in edges if e["source"] == 43]
        if any(
            e["attributes"].get("中文品名") != self.title
            for e in edges
            if e["source"] in (36, 37)
        ):
            return False
        by_code = {
            "2808000100": "Acetaminophen",
            "2808600900": "Ethoxybenzamide",
            "2820000450": "Caffeine Anhydrous",
            ACID_CODE: "Glycyrrhizic Acid",
            "4040000412": "Bucetin",
            "2824800300": "Allylisopropylacetylurea",
        }
        names = {by_code.get(r["成分代碼"]) for r in rows}
        if self.stop:
            names.add("Caffeine Anhydrous")
        return (
            [r["成分代碼"] for r in rows] == self.registered_codes
            and names == self.label_mg_per_pack.keys()
            and all(
                r["處方標示"] == self.registered_basis
                and r["含量單位"] == "MG"
                and Decimal(r["含量"])
                == Decimal(self.label_mg_per_pack[by_code[r["成分代碼"]]])
                for r in rows
            )
        )


class CoffeeGroup(Strict):
    n: int = Field(strict=True, gt=0)
    caffeine_mg: float = Field(gt=0, allow_inf_nan=False)
    mean_occupancy_percent: float = Field(ge=0, le=100)


class ReceptorStudy(Abstract):
    search: str
    receptor: Literal["A1", "A2A"]
    tracer: Literal["18F-CPFPX", "11C-preladenant"]
    region: Literal["cerebral", "striatal"]
    participants: int = Field(strict=True, gt=0)
    exposure: Literal["infusion", "coffee"]
    displacement_percent_range: tuple[int, int] | None
    half_displacement_uM: float | None
    coffee_groups: list[CoffeeGroup]


class CaffeinePET(Strict):
    studies: tuple[ReceptorStudy, ReceptorStudy]
    clinical_target: None
    product_effect: Literal["not_established"]
    review: Literal["unreviewed"]
    limitation: str

    def bound(self) -> bool:
        first, second = self.studies
        return (
            (
                first.pmid,
                first.receptor,
                first.region,
                first.tracer,
                first.exposure,
                first.participants,
            )
            == ("22966134", "A1", "cerebral", "18F-CPFPX", "infusion", 15)
            and first.displacement_percent_range == (5, 44)
            and first.half_displacement_uM == 67
            and not first.coffee_groups
            and (
                second.pmid,
                second.receptor,
                second.region,
                second.tracer,
                second.exposure,
                second.participants,
            )
            == ("35001424", "A2A", "striatal", "11C-preladenant", "coffee", 5)
            and second.displacement_percent_range is None
            and second.half_displacement_uM is None
            and [
                (g.n, g.caffeine_mg, g.mean_occupancy_percent)
                for g in second.coffee_groups
            ]
            == [(3, 129.5, 54.2), (2, 259, 65.1)]
        )


class HumanMetabolism(Strict):
    source_type: Literal["human_metabolism"]
    section: Literal["PubMed abstracts"]
    search: str
    clinical_target: None
    product_effect: Literal["not_established"]
    studies: list[Abstract] = Field(min_length=2, max_length=2)
    limitation: str


class FormComparison(Strict):
    """Study-only context. The reported base equivalent is not a conversion rule."""

    source_type: Literal["form_comparison"]
    section: Literal["PubMed abstract"]
    search: str
    studies: list[Abstract] = Field(min_length=1, max_length=1)
    design: Literal["crossover"]
    participants: Literal[9]
    route: Literal["oral"]
    forms: tuple[
        Literal["hydrochloride"], Literal["sulphate"], Literal["ethyl carbonate"]
    ]
    base_equivalent_mg: Literal[600]
    clinical_target: None
    product_effect: Literal["not_established"]
    limitation: str


class MetaboliteObservation(Abstract):
    population: Literal["adult_male_patients"]
    exposure: Literal["intravenous_acetaminophen"]
    dose_mg: int = Field(strict=True, gt=0)
    sampling_minutes: tuple[int, int]
    specimen: Literal["CSF"]
    assay: Literal["LC-MS/MS"]
    evaluable: int = Field(strict=True, gt=0)
    detected: int = Field(strict=True, gt=0)
    concentration_nmol_per_l: tuple[int, int]
    analgesic_endpoint: None
    receptor_occupancy: None


class AnimalObservation(Abstract):
    species: Literal["mouse", "rat"]
    intervention: str
    endpoints: list[str] = Field(min_length=1)
    implicated_pathway: list[str] = Field(min_length=1)


class ChannelObservation(Abstract):
    model: Literal["recombinant_human_TRPV1_HEK293"]
    ligand: Literal["AM404"]
    endpoint: Literal["channel_activation"]
    concentration_operator: Literal[">"]
    concentration_umol_per_l: int = Field(strict=True, gt=0)


class AM404Evidence(Strict):
    """Human detection, animal responses and recombinant channels have distinct endpoints."""

    source_type: Literal["metabolite_pathway"]
    metabolite: Literal["AM404"]
    searches: tuple[str, str]
    studies: tuple[
        MetaboliteObservation, AnimalObservation, AnimalObservation, ChannelObservation
    ]
    clinical_target: None
    product_effect: Literal["not_established"]
    review: Literal["unreviewed"]
    limitation: str
    next_step: str


class GlucoseStudy(Abstract):
    population: str
    design: str
    participants: int | None = Field(gt=0, strict=True)
    comparison: str
    duration: str | None
    trial: str | None = Field(pattern=r"^NCT[0-9]{8}$")


class ProductionStudy(GlucoseStudy):
    egp_direction: Literal["decreased", "increased", "no_change_reported"]
    egp_change_percent: int | None
    approximate: bool
    glucose_clearance_change_percent: int | None
    glucagon_subgroup_above_pg_per_ml: int | None


class IntestinalStudy(GlucoseStudy):
    endpoint: Literal[
        "intestinal_FDG_uptake", "luminal_FDG_SUVmax", "estimated_luminal_glucose_flux"
    ]
    small_intestine_fold: int | None = None
    colon_fold: int | None = None
    treated_g_per_hour: float | None = None
    untreated_g_per_hour: float | None = None


class GlucoseEvidence(Strict):
    """Whole-body production and intestinal tracer endpoints cannot be pooled."""

    source_type: Literal["human_glucose_kinetics"]
    searches: tuple[str, str, str]
    studies: tuple[
        ProductionStudy,
        ProductionStudy,
        ProductionStudy,
        ProductionStudy,
        IntestinalStudy,
        IntestinalStudy,
        IntestinalStudy,
    ]
    egp_status: Literal["unresolved"]
    possible_modifiers: list[str] = Field(min_length=1)
    clinical_target: None
    product_effect: Literal["not_established"]
    review: Literal["unreviewed"]
    limitation: str
    next_step: str


class IsomerResponse(Strict):
    isomer: Literal["d-methylephedrine", "l-methylephedrine"]
    direction: Literal["increase", "decrease", "slight_increase"]
    observation: str
    interpretation: str


class IsolatedTissue(Abstract):
    model: Literal["guinea_pig_trachea", "rat_vas_deferens", "rat_right_atrium"]
    endpoint: Literal["histamine_contraction", "evoked_twitch", "beating_rate"]
    responses: list[IsomerResponse] = Field(min_length=1, max_length=2)
    direct_binding_measured: None


class OccupancyArm(Strict):
    substance: Literal["dl-methylephedrine", "pseudoephedrine", "placebo"]
    study_mg: int | None = Field(strict=True, gt=0)
    occupancy_percent: float = Field(ge=0, le=100)
    p_vs_placebo: float | None = Field(ge=0, le=1)
    comparison_vs_placebo: Literal["reference", "no_significant_difference", "higher"]


class BrainRegion(Strict):
    region: Literal["caudate", "putamen", "striatum"]
    arms: list[OccupancyArm] = Field(min_length=2, max_length=3)


class TransporterPET(Abstract):
    endpoint: Literal["brain_DAT_occupancy"]
    method: Literal["PET"]
    participants: int | None = Field(strict=True, gt=0)
    regions: list[BrainRegion] = Field(min_length=1, max_length=2)


class IsomerEvidence(Strict):
    """Separate isolated stereoisomers from human racemate and comparator arms."""

    source_type: Literal["isomer_and_transporter"]
    searches: tuple[str, str]
    studies: tuple[
        IsolatedTissue, IsolatedTissue, IsolatedTissue, TransporterPET, TransporterPET
    ]
    clinical_target: None
    product_effect: Literal["not_established"]
    review: Literal["unreviewed"]
    limitation: str
    next_step: str

    def for_ingredient(self, name: str) -> dict[str, Any]:
        if name == "dl-methylephedrine":
            return self.model_dump(mode="json")
        if name != "pseudoephedrine":
            raise ValueError("No matching study arm")
        # Only the last study includes the comparator. Do not transfer animal evidence.
        return {
            **self.model_dump(mode="json", exclude={"studies", "searches"}),
            "source_type": "transporter_comparator",
            "studies": [self.studies[-1].model_dump(mode="json")],
            "limitation": "僅列與安慰劑比較的紋狀體 DAT 占有率。非產品、周邊作用或臨床效應證據，未提供兩藥間的直接檢定。",
            "next_step": "查原文的受試者數、影像時間窗與兩成分直接比較，不能推論鼻部作用或劑量等效。",
        }


def shared_pet(
    left: dict[str, Any], right: dict[str, Any], a: str, b: str
) -> dict[str, Any] | None:
    """Report two arms and their actual reference, never a derived head-to-head test."""
    if {a, b} != {"dl-methylephedrine", "pseudoephedrine"}:
        return None

    def common(item: dict[str, Any]) -> dict[str, Any] | None:
        studies = item.get("isomer_evidence", {}).get("studies", [])
        return next((s for s in studies if s["pmid"] == "39242643"), None)

    study = common(left)
    if not study or study != common(right):
        return None
    (region,) = study["regions"]
    arms = {r["substance"]: r for r in region["arms"]}
    return {
        "pmid": study["pmid"],
        "abstract_sha256": study["abstract_sha256"],
        "endpoint": study["endpoint"],
        "region": region["region"],
        "left": arms[a],
        "right": arms[b],
        "reference": arms["placebo"],
        "direct_p_value": None,
        "product_effect": "not_established",
    }


class Observation(Strict):
    """A result has one endpoint and one comparator, including null results."""

    endpoint: str
    comparison: str
    stratum: str | None = None
    result: Literal[
        "increase",
        "decrease",
        "no_significant_difference",
        "no_effect_observed",
        "difference_direction_unspecified",
        "reported_superior",
        "superiority_not_shown",
        "reported",
        "predicted_increase",
    ]
    p_value: float | None = Field(ge=0, le=1)


class EndpointStudy(AbstractRecord[str | None]):
    """An absent DOI must be explicit and agree with both PubMed captures."""

    model: Literal[
        "human",
        "animal",
        "cultured_cells",
        "isolated_tissue_and_animal",
        "in_vitro",
        "in_vitro_model",
        "pbpk_model",
    ]
    population: str
    participants: int | None = Field(strict=True, gt=0)
    count_basis: Literal["enrolled", "completed", "studied"] | None
    trial: str | None = Field(default=None, pattern=r"^NCT[0-9]{8}$")
    observations: list[Observation] = Field(min_length=1)


class IdentityEvidence(Strict):
    """Analytical composition is separate from pharmacological endpoints."""

    source_type: Literal["reference_material"]
    searches: list[str] = Field(min_length=1)
    studies: list[Abstract] = Field(min_length=1)
    clinical_target: None
    product_effect: Literal["not_established"]
    review: Literal["unreviewed"]
    limitation: str
    next_step: str


class RegimenStudy(AbstractRecord[str | None]):
    """The two arms differ in multiple ingredients. Preserve allocation, not causality."""

    participants: int = Field(gt=0, strict=True)
    exposed: int = Field(gt=0, strict=True)
    comparator: int = Field(gt=0, strict=True)
    cointerventions: list[str] = Field(min_length=1)
    comparator_regimen: list[str] = Field(min_length=1)
    isolated_effect: None

    @model_validator(mode="after")
    def check_arms(self) -> Self:
        if self.exposed + self.comparator != self.participants or set(
            self.cointerventions
        ) == set(self.comparator_regimen):
            raise ValueError("Check allocation and unmatched cointerventions")
        return self


class RegimenEvidence(Strict):
    source_type: Literal["regimen_only"]
    searches: list[str] = Field(min_length=1)
    studies: list[RegimenStudy] = Field(min_length=1)
    product_effect: Literal["not_established"]
    review: Literal["unreviewed"]
    limitation: str
    next_step: str


class ReportCells(Strict):
    event: int = Field(strict=True, ge=0)
    other: int = Field(strict=True, ge=0)
    total: int = Field(strict=True, gt=0)
    percent: float = Field(strict=True, ge=0, le=100)

    @model_validator(mode="after")
    def check_cells(self) -> Self:
        if (
            self.event + self.other != self.total
            or round(100 * self.event / self.total, 1) != self.percent
        ):
            raise ValueError("Inconsistent reporting table cells")
        return self


class ReportingContrast(Strict):
    soc: str
    with_aiau: ReportCells
    without_aiau: ReportCells
    reported_relative_risk: float = Field(strict=True, gt=0)
    pearson_p: str = Field(pattern=r"^(?:0[.][0-9]{4}|<0[.]001)$")

    @model_validator(mode="after")
    def check_comparison(self) -> Self:
        if self.with_aiau.total != 246 or self.without_aiau.total != 478:
            raise ValueError("Wrong JADER comparison denominators")
        return self


class ReportingEvidence(Strict):
    """Distinct denominators for drug-class reporting odds and ingredient strata."""

    pmid: Literal["28966270"]
    doi: Literal["10.1248/yakushi.17-00120"]
    jurisdiction: Literal["JP"]
    source_type: Literal["spontaneous_reports"]
    database: Literal["JADER"]
    period: Literal["2004-04/2016-11"]
    url: Literal[
        "https://www.jstage.jst.go.jp/article/yakushi/137/10/137_17-00120/_pdf"
    ]
    document_sha256: Digest
    abstract_sha256: Digest
    observed_at: AwareDatetime
    locator: Literal["pp. 1303-1306, Tables 2 and 4"]
    database_reports: Literal[430587]
    otc_analgesic_antipyretic_reports: Literal[750]
    reports_with_ingredient_data: Literal[609]
    classification: Literal["MedDRA 19.0 primary SOC"]
    class_skin_ror_all_reports: Literal["7.58 (6.56-8.76)"]
    class_skin_ror_otc_reports: Literal["1.66 (1.41-1.96)"]
    ingredient: Literal["allylisopropylacetylurea"]
    unit: Literal["reported_event_entries"]
    strata: list[ReportingContrast] = Field(min_length=10, max_length=10)
    ingredient_ror: None
    patient_incidence: None
    causality: None
    product_effect: Literal["not_established"]
    review: Literal["unreviewed"]
    limitation: str
    next_step: str

    @model_validator(mode="after")
    def check_strata(self) -> Self:
        if len({r.soc for r in self.strata}) != len(self.strata):
            raise ValueError("Repeated reporting category")
        return self


class ScanPage(Strict):
    page: int = Field(gt=0, strict=True)
    url: str = Field(
        pattern=r"^https://cdn\.ncbi\.nlm\.nih\.gov/pmc/blobs/[a-z0-9/_.-]+\.png$"
    )
    sha256: Digest
    observed_at: AwareDatetime


class RatWaterStudy(Strict):
    """The potassium salt paragraph has no count, dose, control details or effect size."""

    pmid: Literal["20321635"]
    pmcid: Literal["PMC537807"]
    title: str
    doi: None
    year: Literal["1940"]
    scope: Literal["scanned_pages"]
    pages: list[ScanPage] = Field(min_length=4, max_length=4)
    locator: Literal["p. 223, Potassium guaiacolsulphonate, N.F."]
    model: Literal["animal"]
    population: Literal["rat"]
    route: Literal["injection"]
    participants: None
    count_basis: None
    dose: None
    comparator: None
    effect_size: None
    human_expectorant_effect: None
    study_context: str
    finding: str
    observations: list[Observation] = Field(min_length=1, max_length=1)

    @model_validator(mode="after")
    def check_scope(self) -> Self:
        observation = self.observations[0]
        if (
            [p.page for p in self.pages] != [220, 221, 222, 223]
            or len({p.sha256 for p in self.pages}) != 4
            or len({p.url for p in self.pages}) != 4
            or observation.endpoint != "respiratory_tract_water_content"
            or observation.result != "no_effect_observed"
            or observation.p_value is not None
        ):
            raise ValueError("Incorrect scan pages or potassium salt endpoint")
        return self


class EndpointEvidence(Strict):
    """Keep the indication and trial population distinct from the marketed product."""

    source_type: Literal[
        "gastric_model",
        "cough_mechanisms",
        "mucus_and_reflex",
        "sedation_and_disposition",
        "cough_and_cyp",
        "vitamin_transport",
        "probe_disposition",
        "conjugation",
        "age_and_accumulation",
        "route_and_absorption",
        "disulfide_metabolism",
        "parent_and_metabolite",
        "occupancy_and_sleepiness",
        "experimental_pain",
        "hepatic_enzyme_activity",
        "oral_disposition_and_nutrition",
        "renal_elimination",
        "acid_base_response",
        "particle_size_and_absorption",
        "phenotype_and_prediction",
        "respiratory_water_proxy",
    ]
    searches: list[str] = Field(min_length=1)
    studies: list[EndpointStudy | RatWaterStudy] = Field(min_length=1)
    clinical_target: None
    product_effect: Literal["not_established"]
    review: Literal["unreviewed"]
    limitation: str
    next_step: str


def compare_challenges(
    left: dict[str, Any], right: dict[str, Any]
) -> dict[str, Any] | None:
    """Relate capsaicin challenges without merging unlike populations or time windows."""

    def challenges(item: dict[str, Any]) -> list[dict[str, Any]]:
        return [
            {
                "pmid": study["pmid"],
                "population": study["population"],
                "stratum": observation["stratum"],
                "endpoint": observation["endpoint"],
            }
            for study in item.get("studies", [])
            for observation in study["observations"]
            if observation["endpoint"]
            in {"capsaicin_log_C5", "capsaicin_log10_C5_AUC_0_12h"}
        ]

    a = left.get("endpoint_evidence", {})
    b = right.get("endpoint_evidence", {})
    if {a.get("source_type"), b.get("source_type")} != {
        "cough_mechanisms",
        "mucus_and_reflex",
    }:
        return None
    first, second = challenges(a), challenges(b)
    if not first or not second:
        return None
    return {
        "scope": "separate_capsaicin_studies",
        "left": first,
        "right": second,
        "head_to_head": False,
        "relative_efficacy": None,
        "limitation": "兩側為不同研究，族群、時間窗或 C5 摘要方式不同。不能比較效力或推定合用效果。",
    }
