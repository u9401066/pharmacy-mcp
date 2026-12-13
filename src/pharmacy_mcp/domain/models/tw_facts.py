"""Bounded agent output and deterministic mappings for Taiwan snapshots."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from pharmacy_mcp.domain.models.tw_graph import normalize

# Entire TFDA 37 field only. Versioned local terms, never clinical codes.
INDICATIONS = {
    "高血壓": "hypertension",
    "糖尿病": "diabetes_mellitus",
    "第二型糖尿病": "type_2_diabetes_mellitus",
    "焦慮狀態": "anxiety_state",
    "失眠": "insomnia",
    "雄激素性禿髮": "androgenetic_alopecia",
    "尋常性痤瘡": "acne_vulgaris",
    "治療尋常性痤瘡": "acne_vulgaris",
    "暫時緩解局部疼痛": "temporary_local_pain_relief",
    "緩解退化性關節炎之疼痛": "osteoarthritis_pain_relief",
    "鎮咳": "cough_suppression",
    "袪痰": "expectoration",
    "祛痰": "expectoration",
    "緩解便秘": "constipation_relief",
    "緩解便祕": "constipation_relief",
    "傷口消毒": "wound_disinfection",
    "局部麻醉": "local_anesthesia",
    "成年男性勃起功能障礙": "erectile_dysfunction_adult_men",
    "末梢血管循環障礙": "peripheral_circulatory_disorder",
}


def indication_code(value: str) -> str | None:
    return INDICATIONS.get("".join(normalize(value).split()).removesuffix("。"))


Concept = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,79}$")]
Kind = Literal[
    "indication",
    "contraindication",
    "warning",
    "interaction",
    "adverse_effect",
    "route",
]
Origin = Literal["permit_field", "label"]


class LabelCandidate(BaseModel):
    """One observation. No source text, doses, approval or review assertions."""

    model_config = ConfigDict(extra="forbid", strict=True)

    permit: str = Field(min_length=1, max_length=64, pattern=r"^\S+$")
    url: str = Field(
        pattern=r"^https://mcp\.fda\.gov\.tw/(exportpdf|insert)/\S+$", max_length=500
    )
    document_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    observed_at: AwareDatetime
    effective_on: date | None
    extractor: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,64}$")
    section: str = Field(pattern=r"^[0-9]{1,2}(\.[0-9]{1,2}){0,3}$")
    paragraph: int = Field(ge=1, le=9999)
    kind: Kind
    concept: Concept
    assertion: Literal["affirmed", "negated", "uncertain"]
    population: Concept
    exposure: Concept | None = None
    comparator: Concept | None = None
    direction: Literal["increased", "decreased", "unchanged", "unknown"] | None = None

    @model_validator(mode="after")
    def require_context(self) -> Self:
        if self.kind == "route" and (
            self.concept
            not in {
                "oral",
                "intravenous",
                "intramuscular",
                "subcutaneous",
                "topical",
                "inhaled",
            }
            or self.section not in {"1", "3"}
            or self.direction
            or self.exposure
            or self.comparator
        ):
            raise ValueError(
                "Route requires an explicit product or administration section"
            )
        if self.kind == "interaction" and not (self.exposure and self.direction):
            raise ValueError("Missing interaction context")
        if self.direction and self.direction != "unknown" and not self.comparator:
            raise ValueError("Directional comparisons need a comparator")
        return self


class FactFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    system: Literal["permit", "concept", "ingredient_code", "atc"] = "permit"
    scope: Literal["all", "listed"] = "all"
    origin: Origin | None = None
    exposure: Concept | None = None
    assertion: Literal["affirmed", "negated", "uncertain"] | None = None
    kind: Kind | None = None
    section: str | None = Field(
        default=None, pattern=r"^[0-9]{1,2}(\.[0-9]{1,2}){0,3}$"
    )
    cursor: str | None = Field(default=None, max_length=150)
