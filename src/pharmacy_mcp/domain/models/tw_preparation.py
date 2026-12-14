"""Permit-specific declarations of prepared materials and their active contents."""

from decimal import Decimal
from typing import Any, Literal

from pydantic import AwareDatetime, Field

from pharmacy_mcp.domain.models.tw_experimental import NameEvidence, Strict
from pharmacy_mcp.domain.models.tw_formulation import Digest

CAPSULE = "衛署藥輸字第024428號"
DRINK = "衛署藥製字第050050號"


class Panel(Strict):
    url: str
    document_sha256: Digest
    observed_at: AwareDatetime
    locator: str
    role: Literal["insert", "active_list", "appearance", "nominal_only", "duplicate"]


class DeclaredPart(Strict):
    registered_name: str
    registered_mg: str
    declared_name: str
    declared_mg: str
    ingredient: str | None
    excipient: str | None
    excipient_mg: str | None


class Preparation(Strict):
    title: str
    jurisdiction: Literal["TW"]
    review: Literal["unreviewed"]
    effective_on: None
    basis: Literal["per_capsule", "per_gram"]
    registered_basis: str
    parts: dict[str, DeclaredPart]
    other_label_mg: dict[str, str]
    insert: Panel
    prior_sha256: Digest
    section_sha256: Digest | None
    packages: list[Panel] = Field(min_length=1)
    synonyms: list[NameEvidence]
    limitation: str
    next_step: str
    stop: Literal["equivalent_mass"] | None

    def matches_prior(self, permit: str, prior: dict[str, Any]) -> bool:
        if (
            prior.get("stop") != "equivalent_mass"
            or prior["links"] != [self.insert.url]
            or prior["latest"]["document_sha256"] != self.prior_sha256
            or self.insert.role != "insert"
            or prior["missing_codes"] != list(self.parts)
        ):
            return False
        if permit == DRINK:
            return (
                self.basis == "per_gram"
                and self.stop == "equivalent_mass"
                and self.insert.document_sha256 == self.prior_sha256
                and [d.role for d in self.packages] == ["nominal_only"]
                and all(x.ingredient is None for x in self.parts.values())
            )
        return (
            permit == CAPSULE
            and self.basis == "per_capsule"
            and self.stop is None
            and self.section_sha256 is not None
            and [d.role for d in self.packages].count("active_list") == 3
            and {s.cid for s in self.synonyms} == {1983, 2519, 5281068}
            and [x.ingredient for x in self.parts.values()]
            == ["acetaminophen", "ascorbic acid"]
            and all(
                x.excipient
                and x.excipient_mg
                and Decimal(x.declared_mg) + Decimal(x.excipient_mg)
                == Decimal(x.registered_mg)
                for x in self.parts.values()
            )
        )

    def matches(self, record: dict[str, Any]) -> bool:
        # ProductChecks already binds ordered rows including exact 含量描述, form,
        # export versions, insert link and indexed facts. Also require every box.
        edges = record["edges"]
        rows = [e["attributes"] for e in edges if e["source"] == 43]
        return (
            all(
                e["attributes"].get("中文品名") == self.title
                for e in edges
                if e["source"] in (36, 37)
            )
            and [e["attributes"].get("box_urls") for e in edges if e["source"] == 39]
            == [[d.url for d in self.packages]]
            and {r["成分代碼"] for r in rows}
            == self.parts.keys() | self.other_label_mg.keys()
            and all(
                r["處方標示"] == self.registered_basis
                and r["含量單位"] == "MG"
                and (
                    r["成分名稱"] == part.registered_name
                    and Decimal(r["含量"]) == Decimal(part.registered_mg)
                    if (part := self.parts.get(r["成分代碼"]))
                    else Decimal(r["含量"])
                    == Decimal(self.other_label_mg[r["成分代碼"]])
                )
                for r in rows
            )
        )
