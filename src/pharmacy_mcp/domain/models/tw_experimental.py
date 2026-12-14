"""Distinguish the package declaration from an experimental ingredient target."""

from decimal import Decimal
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from pharmacy_mcp.domain.models.tw_formulation import Digest

ACID = "glycyrrhizic acid"
ACID_CODE = "9200004600"
GRANULE = "衛署藥製字第033395號"
POWDER = "衛署藥製字第019870號"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_min_length=1)


class Abstract(Strict):
    pmid: str = Field(pattern=r"^[1-9][0-9]+$")
    title: str
    doi: str
    year: str
    abstract_sha256: Digest
    observed_at: AwareDatetime
    scope: Literal["abstract"]
    study_context: str
    finding: str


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
