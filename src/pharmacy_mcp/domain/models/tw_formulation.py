"""One explicit, single-basis Taiwan formula. No implicit expansion of row limits."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Amount = Annotated[str, Field(pattern=r"^[0-9]{1,6}(?:\.[0-9]{1,6})?$")]
Code = Annotated[str, Field(pattern=r"^[0-9]{10}$")]
Basis = Literal[
    "capsule", "tablet", "mL", "g", "pack_1g", "pack_1.2g", "pack_2.5g", "two_capsules"
]
FORMS = {
    "two_capsules": {"膠囊劑"},
    "pack_1g": {"散劑"},
    "pack_2.5g": {"顆粒劑"},
    "pack_1.2g": {"內服顆粒劑"},
    "capsule": {"膠囊劑", "微粒膠囊"},
    "tablet": {"錠劑", "糖衣錠"},
    "mL": {"內服液劑", "糖漿劑"},
    "g": {"內服顆粒劑", "散劑"},
}
MARKS = {
    "two_capsules": {"each2capsulecontains:"},
    "pack_1g": {"eachpackage(gm)contains:"},
    "pack_2.5g": {"eachpackage(2.5g)contains:"},
    "pack_1.2g": {"eachpack(1.2g)contains:"},
    "capsule": {
        "eachcapsulecontains:",
        "eachcapsule(410mg)contains:",
        "eachcapsule(425mg)contains:",
        "eachcapsule(490mg)contains:",
        "eachcapsule(500mg)contains:",
    },
    "tablet": {"eachtabletcontains:", "eachtablet(300mg)contains:"},
    "mL": {"eachmlcontains:"},
    "g": {"eachgmcontains:", "eachgramcontains:"},
}


def rows_digest(rows: list[dict[str, str]]) -> str:
    """Row numbers may shift across exports. Keep the full ordered raw values."""
    return hashlib.sha256(
        json.dumps(
            rows, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


class FormulaSource(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str
    section: Literal["1.1", "PDF p.1 成分", "PDF p.1", "PDF p.2 成分"]
    jurisdiction: Literal["TW"]
    observed_at: AwareDatetime
    effective_on: None
    document_sha256: Digest
    rows_sha256: Digest
    form: str

    def valid_link(self, permit: str) -> bool:
        if self.section == "1.1":
            return self.url == "https://mcp.fda.gov.tw/exportpdf/" + permit
        return bool(
            re.fullmatch(
                r"https://mcp\.fda\.gov\.tw/insert/pdfcasefile/i_[a-f0-9-]{36}\?c=2",
                self.url,
            )
        )

    def source_conflict(self, record: dict[str, Any]) -> str | None:
        if record.get("facts_truncated") or any(
            f.get("origin") == "label"
            and (
                f.get("document_sha256") != self.document_sha256
                or f.get("url") != self.url
            )
            for f in record.get("facts", [])
        ):
            return "label_version"
        links = [
            e["attributes"]["insert_urls"] for e in record["edges"] if e["source"] == 39
        ]
        forms = [e["attributes"]["劑型"] for e in record["edges"] if e["source"] == 37]
        if (
            record["edges_truncated"]
            or links != [[self.url]]
            or not self.valid_link(record["permit"])
            or forms != [self.form]
        ):
            return "source_or_form"
        return None

    def conflict(self, record: dict[str, Any]) -> str | None:
        if reason := self.source_conflict(record):
            return reason
        rows = [e["attributes"] for e in record["edges"] if e["source"] == 43]
        if reason := self.check_rows(rows):
            return reason
        if self.rows_sha256 != rows_digest(rows):
            return "changed_row"
        return None

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        return None if len(rows) in (5, 6) else "component_set"


class PageStop(FormulaSource):
    section: Literal["PDF p.1"]
    review: Literal["unreviewed"]
    reason: Literal[
        "basis_typo",
        "no_insert",
        "unclear_permit",
        "coating",
        "no_permit",
        "effervescent",
        "extra_identifier",
        "heading",
        "component_form",
        "narrative",
    ]
    next_step: str = Field(min_length=1)


class Formula(FormulaSource):
    section: Literal["1.1", "PDF p.1 成分", "PDF p.2 成分"]
    basis: Basis
    mg_by_code: dict[Code, Amount] = Field(min_length=5, max_length=6)

    def compatible_form(self) -> bool:
        return (
            self.basis not in {"pack_2.5g", "two_capsules"}
            and self.form in FORMS[self.basis]
            and self.section != "PDF p.2 成分"
        )

    @model_validator(mode="after")
    def check_positive(self) -> Formula:
        if not self.compatible_form():
            raise ValueError("Incompatible form and basis")
        if any(Decimal(n) <= 0 for n in self.mg_by_code.values()):
            raise ValueError("Nonpositive label amount")
        return self

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        bases = {r["處方標示"] for r in rows}
        allowed = MARKS[self.basis]
        if self.form == "糖衣錠" and self.basis == "tablet":
            allowed = allowed | {"eachs.c.tabletcontains:"}
        if (
            len(bases) != 1
            or "".join(bases.pop().casefold().split()).replace("：", ":") not in allowed
        ):
            return "basis"
        return self.check_amounts(rows)

    def check_amounts(self, rows: list[dict[str, str]]) -> str | None:
        if (
            len(rows) != len(self.mg_by_code)
            or {r["成分代碼"] for r in rows} != self.mg_by_code.keys()
        ):
            return "component_set"
        for r in rows:
            if r["含量單位"] != "MG":
                return "unit"
            for value in [r["含量"]] + ([r["含量描述"]] if r["含量描述"] else []):
                if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,6})?", value) or Decimal(
                    value
                ) != Decimal(self.mg_by_code[r["成分代碼"]]):
                    return "amount"
        return None


# Only separately identified colors, flavors and shell sources. Every group
# needs a unit basis and the entire same composition. No strengths are summed.
VARIANT_MARKS: dict[Basis, str] = {
    "tablet": r"eachtabletcontains:{1,2}(?:\((?:白色錠?|黃色錠?|粉紅色|(?:人參|甜橙|草莓|葡萄|鳳梨|香檳)口味)\)|甜橙口味)?",
    "capsule": r"eachcapsulecontains:?(?:\((?:定源膠囊殼|薄荷味|膠囊殼來源衛(?:署藥製字第026824|部藥製第059412)號)\))?",
    "g": r"(?:eachg\(powder\)contains:\((?:白色|黃色|橘色)\)|eachgmcontains:\((?:人參|甜橙|草莓|葡萄|鳳梨|香檳)口味\))",
    "mL": r"(?:eachmlcontains:?\((?:(?:人蔘|杏仁|香檳|香蕉|葡萄|草莓|柑橘|當歸|高麗參|清涼薄荷|水蜜桃|梅子)口味|梅子|水蜜桃|香蕉)\):?|(?:柑橘|水蜜桃)口味eachmlcontains:|處方[一二三四]:\((?:薑|桂皮|人蔘|草莓)口味\)eachmlcontains:)",
}


class VariantFormula(Formula):
    section: Literal["1.1"]
    mg_by_code: dict[Code, Amount] = Field(min_length=1, max_length=6)
    marks: list[str] = Field(min_length=2, max_length=6)
    scope: Literal["shared_active_composition"]

    def valid_mark(self, text: str) -> bool:
        return self.basis in VARIANT_MARKS and bool(
            re.fullmatch(VARIANT_MARKS[self.basis], text)
        )

    @model_validator(mode="after")
    def distinct_marks(self) -> VariantFormula:
        seen = set()
        for mark in self.marks:
            text = "".join(mark.casefold().split()).replace("：", ":")
            if not self.valid_mark(text):
                raise ValueError("Unverified variant basis")
            identity = text.replace(":", "")
            if identity in seen:
                raise ValueError("Duplicate variant mark")
            seen.add(identity)
        return self

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if {r["處方標示"] for r in rows} != set(self.marks):
            return "variant_set"
        for mark in self.marks:
            if reason := self.check_amounts([r for r in rows if r["處方標示"] == mark]):
                return reason
        return None


class ExtendedFormula(Formula):
    """A single complete serving with seven or eight explicitly labeled ingredients."""

    mg_by_code: dict[Code, Amount] = Field(min_length=7, max_length=8)


class CapsuleVariants(VariantFormula):
    """Eight ingredients per capsule, never a mixture of different servings."""

    mg_by_code: dict[Code, Amount] = Field(min_length=8, max_length=8)

    def valid_mark(self, text: str) -> bool:
        return self.basis == "capsule" and bool(
            re.fullmatch(
                r"eachcapsulecontains(?:\((?:人參|原味|奇異果|檸檬)\):|:\((?:(?:champagne|ginseng|grape|orange|strawberry)flavour|pineappleflavor|膠囊來源衛(?:署藥製字第012950|部藥製第059412)號)\))",
                text,
            )
        )


PAGE_HEADINGS: dict[Basis, set[str]] = {
    "capsule": {"每膠囊中含", "每一粒膠囊含"},
    "tablet": {"Each Tablet Contains", "每錠含有", "每錠中含有"},
    "mL": {
        "每ml中含",
        "Each ml contains",
        "每ml含",
        "每ml含有",
        "每mL中含",
        "每ml中含有下列成分",
        "每1ml中含",
    },
    "g": {"Each gram contains", "每g中含(每包1.2g)"},
    "pack_2.5g": {"每包(2.5Gm)中含有"},
}


def page_basis(heading: str, title_form: str | None) -> Basis:
    if (heading, title_form) == ("每粒含", "錠"):
        return "tablet"
    elif (heading, title_form) == ("一粒中含", "膠囊"):
        return "capsule"
    else:
        matches = [b for b, allowed in PAGE_HEADINGS.items() if heading in allowed]
        if len(matches) != 1:
            raise ValueError("Unverified heading")
        return matches[0]


class PageFormula(Formula):
    """Agent transcription from one identified image page, never a clinical review."""

    section: Literal["PDF p.1 成分"]
    printed_permit: str
    heading: str = Field(min_length=1)
    method: Literal["agent_page_transcription"]
    review: Literal["unreviewed"]
    observation_sha256: Digest

    def compatible_form(self) -> bool:
        if page_basis(self.heading, self.form.removesuffix("劑")) != self.basis:
            return False
        if self.basis == "pack_2.5g":
            return self.form == "顆粒劑" and self.heading == "每包(2.5Gm)中含有"
        if self.form == "膜衣錠":
            return self.basis == "tablet" and self.heading == "每錠中含有"
        return super().compatible_form()

    def valid_link(self, permit: str) -> bool:
        printed = re.fullmatch(r"(衛[部署]藥製字第)([0-9]{5,6})號", self.printed_permit)
        return bool(
            printed
            and printed[1] + printed[2].zfill(6) + "號" == permit
            and super().valid_link(permit)
        )


class ReconciledFormula(Formula):
    """Bounded single servings from two individually checked PDF pages and two HTML sections."""

    method: Literal["agent_page_transcription", "html_section"]
    review: Literal["unreviewed"]
    observation_sha256: Digest
    mg_by_code: dict[Code, Amount] = Field(min_length=6, max_length=11)

    def compatible_form(self) -> bool:
        return self.form in FORMS[self.basis] and (
            self.section,
            self.basis,
            self.method,
            len(self.mg_by_code),
        ) in {
            ("1.1", "mL", "html_section", 6),
            ("1.1", "capsule", "html_section", 11),
            ("PDF p.1 成分", "mL", "agent_page_transcription", 9),
            ("PDF p.2 成分", "two_capsules", "agent_page_transcription", 7),
        }

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if self.section == "PDF p.1 成分":
            if {r["處方標示"] for r in rows} != {"EACH 1ML CONTAINS:"}:
                return "basis"
            return self.check_amounts(rows)
        return super().check_rows(rows)


class SaltFormula(Formula):
    """Single-serving salt products confirmed against the full label and registry."""

    method: Literal["agent_page_transcription", "html_section"]
    review: Literal["unreviewed"]
    observation_sha256: Digest
    salt_code: Literal["4800002410", "4800001020"]

    def compatible_form(self) -> bool:
        return super().compatible_form() and (
            set(self.mg_by_code) & {"4800002410", "4800001020"} == {self.salt_code}
            and (
                self.section,
                self.method,
                self.basis,
                len(self.mg_by_code),
                self.salt_code,
            )
            in {
                ("1.1", "html_section", "mL", 5, "4800002410"),
                ("1.1", "html_section", "capsule", 6, "4800002410"),
                (
                    "PDF p.1 成分",
                    "agent_page_transcription",
                    "capsule",
                    6,
                    "4800002410",
                ),
                ("PDF p.1 成分", "agent_page_transcription", "tablet", 6, "4800001020"),
            }
        )

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if self.section == "1.1" and self.basis == "capsule":
            if {r["處方標示"] for r in rows} != {"EACH CAPSULE(400MG) CONTAINS:"}:
                return "basis"
            return self.check_amounts(rows)
        return super().check_rows(rows)


class FormulationBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[
        "tw-profile/11",
        "tw-profile/13",
        "tw-profile/14",
        "tw-profile/16",
        "tw-profile/17",
        "tw-profile/18",
        "tw-profile/20",
        "tw-profile/22",
    ]
    base_sha256: Digest
    exports: list[dict[str, Digest]] = Field(min_length=1)
    permits: dict[
        str,
        SaltFormula
        | ReconciledFormula
        | PageFormula
        | CapsuleVariants
        | VariantFormula
        | ExtendedFormula
        | Formula,
    ] = Field(min_length=1)

    @model_validator(mode="after")
    def check_sources(self) -> FormulationBatch:
        if self.version == "tw-profile/18" and not isinstance(self, PageBatch):
            raise ValueError("Missing page stops")
        allowed = {
            "tw-profile/11": (Formula,),
            "tw-profile/13": (Formula,),
            "tw-profile/14": (VariantFormula,),
            "tw-profile/16": (Formula, ExtendedFormula, CapsuleVariants),
            "tw-profile/17": (Formula,),
            "tw-profile/18": (PageFormula,),
            "tw-profile/20": (ReconciledFormula,),
            "tw-profile/22": (SaltFormula,),
        }
        if any(type(f) not in allowed[self.version] for f in self.permits.values()):
            raise ValueError("Unexpected formulation evidence type")
        if any(set(s) != {"37", "39", "43"} for s in self.exports) or any(
            not re.fullmatch(r"(?:衛[部署]|內衛)藥[製輸]字第[0-9]{6}號", p)
            or not f.valid_link(p)
            for p, f in self.permits.items()
        ):
            raise ValueError("Invalid formulation evidence")
        return self


class PageBatch(FormulationBatch):
    version: Literal["tw-profile/18"]
    stops: dict[str, PageStop] = Field(min_length=1)

    @model_validator(mode="after")
    def separate_outcomes(self) -> PageBatch:
        if self.permits.keys() & self.stops.keys() or any(
            not re.fullmatch(r"衛[部署]藥製字第[0-9]{6}號", p) or not stop.valid_link(p)
            for p, stop in self.stops.items()
        ):
            raise ValueError("Invalid or overlapping page stops")
        return self
