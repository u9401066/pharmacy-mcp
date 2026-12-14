"""Bounded agent output and deterministic mappings for Taiwan snapshots."""

from __future__ import annotations

import hashlib
from datetime import date
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from pharmacy_mcp.domain.models.tw_graph import normalize

# Entire TFDA 37 field only. Versioned local terms, never clinical codes.
INDICATIONS = {
    "緩解由脊髓或肌肉痙攣引起之疼痛": "spinal_or_muscle_spasm_pain_relief",
    "緩解由脊髓或肌肉痙攣引起的疼痛": "spinal_or_muscle_spasm_pain_relief",
    "緩解由脊髓或肌肉痙攣引起的疼痛、神經緊張、精神性焦慮": "spinal_or_muscle_spasm_pain_relief_nervous_tension_and_anxiety",
    "緩解發炎及因發炎反應引起之疼痛": "inflammation_and_inflammatory_pain_relief",
    "鎮咳袪痰(支氣管炎、喉頭炎、支氣管氣喘等引起之咳嗽及喀痰)": "cough_and_sputum_relief_bronchitis_laryngitis_bronchial_asthma_etc",
    "鎮咳、袪痰(支氣管炎、喉頭炎、咽頭炎等引起之咳嗽及喀痰)": "cough_and_sputum_relief_bronchitis_laryngitis_pharyngitis_etc",
    "暈動病(噁心、眩暈)之預防與治療": "motion_sickness_nausea_vertigo_prevention_and_treatment",
    "咳嗽、喀痰": "cough_and_sputum",
    "感冒諸症狀(噴嚏、發熱、流鼻涕、鼻塞、頭痛、肌肉痛、咳嗽、喀痰)之緩解": "common_cold_symptom_relief",
    "緩解感冒之各種症狀(發燒、頭痛、喉嚨痛、咳嗽、肌肉酸痛、喀痰、畏寒、關節痛)": "common_cold_symptom_relief",
    "鎮咳、袪痰": "cough_suppression_and_expectoration",
    "鎮咳、祛痰": "cough_suppression_and_expectoration",
    "緩解過敏性鼻炎、枯草熱所引起之相關症狀(鼻塞、流鼻水、打噴嚏、眼睛及喉部搔癢)": "allergic_rhinitis_and_hay_fever_symptom_relief",
    "緩解過敏性鼻炎、枯草熱所引起之相關症狀(流鼻水、打噴嚏、眼睛及喉部搔癢)及過敏所引起之搔癢、皮膚癢疹": "rhinitis_hay_fever_and_allergic_itch_relief",
    "短期使用以緩解因發炎反應引起之局部疼痛": "short_term_local_inflammatory_pain_relief",
    "氣喘及支氣管痙攣": "asthma_and_bronchospasm",
    "預防或緩解動暈症(暈車、暈船、暈機)引起之頭暈、噁心、嘔吐、頭痛等症狀": "motion_sickness_symptom_prevention_or_relief",
    "痛風、高尿酸血症": "gout_and_hyperuricemia",
    "慢性肝病、肝硬變及脂肪肝之佐藥": "adjunct_chronic_liver_disease_cirrhosis_and_fatty_liver",
    "治療勃起功能障礙": "erectile_dysfunction",
    "焦慮狀態、失眠、肌肉痙攣": "anxiety_insomnia_and_muscle_spasm",
    "末梢血行障礙之輔助治療": "adjunct_peripheral_circulatory_disorder",
    "營養補給": "nutritional_supplementation",
    "高膽固醇血症、高三酸甘油酯血症": "hypercholesterolemia_and_hypertriglyceridemia",
    "幫助消化": "digestive_aid",
    "血管性頭痛,如偏頭痛、組織胺性頭痛": "vascular_headache",
    "腰痛、背痛、肌肉痙攣僵硬": "lower_back_and_back_pain_muscle_spasm_and_stiffness",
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


# Full-field templates. Do not infer individual symptom indications.
SYMPTOM_FIELDS = {
    "common_cold_symptom_relief": (
        ["緩解感冒之各種症狀({})", "感冒諸症狀({})之緩解"],
        [
            "鼻塞",
            "流鼻水",
            "打噴嚏",
            "咳嗽",
            "咳痰",
            "咽喉痛",
            "喀痰",
            "畏寒",
            "發燒",
            "發熱",
            "頭痛",
            "關節痛",
            "關節酸痛",
            "肌肉痛",
            "肌肉痠痛",
            "肌肉酸痛",
        ],
    ),
    "fever_and_pain_relief": (
        ["退燒、止痛(緩解{})", "解熱、鎮痛({})"],
        [
            "頭痛",
            "牙痛",
            "咽喉痛",
            "關節痛",
            "神經痛",
            "肌肉痛",
            "肌肉酸痛",
            "肌肉痠痛",
            "月經痛",
        ],
    ),
}


def indication_text(value: str) -> str:
    return "".join(normalize(value).split()).removesuffix("。")


# Whole normalized TFDA fields. Lists are kept together, never expanded into
# organism-by-disease assertions or patient susceptibility predictions.
ANTIBIOTIC_FIELDS = {
    "bf805a359af9cecd43119cf345fc55267a49c31faaa31cd81878701f344bdffa": "staphylococcal_streptococcal_pneumococcal_meningococcal_or_other_susceptible",
    "bba3aba3a10b1846f4c1022d9eda0d6eb0fa067261e54f677839d70f907e2c02": "severe_mdr_gram_negative_infection_after_standard_antibiotic_failure",
    "a17c6bcb761ee2a9799aac3b601ead79e95a6d10b94dbf52ed93ba84b81ec284": "infections_due_to_e_coli_p_mirabilis_or_k_pneumoniae",
    "f3f969dac08fa4f92ebac8969eaf0bb6e53b8b6501a7c1dceaab6e3aa1a52818": "cefixime_susceptible_listed_organisms_and_infections",
}
ANTIBIOTIC_SCOPE = {
    "staphylococcal_streptococcal_pneumococcal_meningococcal_or_other_susceptible": {
        "organisms": [
            "Staphylococcus",
            "Streptococcus",
            "pneumococcus",
            "meningococcus",
        ],
        "qualifiers": ["other_susceptible_bacteria_also_listed"],
    },
    "severe_mdr_gram_negative_infection_after_standard_antibiotic_failure": {
        "organisms": ["Gram-negative bacteria"],
        "qualifiers": [
            "severe_infection",
            "multidrug_resistance",
            "standard_antibiotics_ineffective",
        ],
    },
    "infections_due_to_e_coli_p_mirabilis_or_k_pneumoniae": {
        "organisms": ["Escherichia coli", "Proteus mirabilis", "Klebsiella pneumoniae"],
        "qualifiers": ["named_organisms_only"],
    },
    "cefixime_susceptible_listed_organisms_and_infections": {
        "organisms": [
            "Streptococcus spp.",
            "S. pneumoniae",
            "N. gonorrhoeae",
            "Branhamella catarrhalis",
            "E. coli",
            "Klebsiella spp.",
            "Serratia spp.",
            "Proteus spp.",
            "H. influenzae",
        ],
        "qualifiers": [
            "cefixime_susceptibility_required",
            "listed_infections_only",
            "no_organism_site_pairing_inferred",
        ],
        "infections": [
            "支氣管炎",
            "支氣管擴張症合併感染",
            "慢性呼吸系疾病繼發感染",
            "肺炎",
            "腎盂腎炎",
            "膀胱炎",
            "細菌性尿道炎",
            "中耳炎",
            "副鼻竇炎",
        ],
    },
}


def indication_code(value: str) -> str | None:
    text = indication_text(value)
    if abx := ANTIBIOTIC_FIELDS.get(hashlib.sha256(text.encode()).hexdigest()):
        return abx
    if exact := INDICATIONS.get(text):
        return exact
    for concept, (templates, allowed) in SYMPTOM_FIELDS.items():
        for template in templates:
            prefix, suffix = template.split("{}")
            if text.startswith(prefix) and text.endswith(suffix):
                terms = text[len(prefix) : -len(suffix)].split("、")
                if 2 <= len(terms) == len(set(terms)) and set(terms) <= set(allowed):
                    return concept
    return None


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
