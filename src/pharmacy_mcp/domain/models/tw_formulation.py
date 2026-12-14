"""One explicit, single-basis Taiwan formula. No implicit expansion of row limits."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Amount = Annotated[str, Field(pattern=r"^[0-9]{1,6}(?:\.[0-9]{1,6})?$")]
Code = Annotated[str, Field(pattern=r"^[0-9]{10}$")]
Basis = Literal[
    "100mL",
    "5mL",
    "capsule",
    "tablet",
    "mL",
    "g",
    "pack_1g",
    "pack_1.2g",
    "pack_2.5g",
    "two_capsules",
    "pack",
]
FORMS = {
    "100mL": set(),
    "5mL": set(),  # Only ServingFormula with an explicitly verified heading.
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


def rows_digest(rows: Sequence[Mapping[str, object]]) -> str:
    """Row numbers may shift across exports. Keep the full ordered raw values."""
    return hashlib.sha256(
        json.dumps(
            rows, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


class FormulaSource(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str
    section: Literal["1.1", "PDF p.1 成分", "PDF p.1", "PDF p.2 成分", "有效成分及含量"]
    jurisdiction: Literal["TW"]
    observed_at: AwareDatetime
    effective_on: None
    document_sha256: Digest
    rows_sha256: Digest
    form: str

    def valid_link(self, permit: str) -> bool:
        if self.section in ("1.1", "有效成分及含量"):
            return self.url == "https://mcp.fda.gov.tw/exportpdf/" + permit
        return bool(
            re.fullmatch(
                r"https://mcp\.fda\.gov\.tw/insert/pdfcasefile/i_[a-f0-9-]{36}\?c=2",
                self.url,
            )
        )

    def matches_forms(self, _record: dict[str, Any], forms: list[str]) -> bool:
        return forms == [self.form]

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
            or not self.matches_forms(record, forms)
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
    section: Literal["1.1", "PDF p.1 成分", "PDF p.2 成分", "有效成分及含量"]
    basis: Basis
    mg_by_code: dict[Code, Amount] = Field(min_length=5, max_length=6)

    def compatible_form(self) -> bool:
        return (
            self.basis not in {"pack_2.5g", "two_capsules", "pack"}
            and self.form in FORMS[self.basis]
            and self.section in ("1.1", "PDF p.1 成分")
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


def check_groups(
    formula: Formula, marks: list[str], rows: list[dict[str, str]]
) -> str | None:
    if {r["處方標示"] for r in rows} != set(marks):
        return "variant_set"
    for mark in marks:
        if reason := formula.check_amounts([r for r in rows if r["處方標示"] == mark]):
            return reason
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
        return check_groups(self, self.marks, rows)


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
        return (
            self.basis != "pack"
            and self.form in FORMS[self.basis]
            and (
                self.section,
                self.basis,
                self.method,
                len(self.mg_by_code),
            )
            in {
                ("1.1", "mL", "html_section", 6),
                ("1.1", "capsule", "html_section", 11),
                ("PDF p.1 成分", "mL", "agent_page_transcription", 9),
                ("PDF p.2 成分", "two_capsules", "agent_page_transcription", 7),
            }
        )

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


class HtmlFormula(Formula):
    section: Literal["1.1", "有效成分及含量"]
    method: Literal["html_active_section", "html_table"]
    review: Literal["unreviewed"]
    observation_sha256: Digest

    def compatible_form(self) -> bool:
        if self.basis == "pack":
            return (
                self.section == "有效成分及含量"
                and self.form == "內服顆粒劑"
                and self.method == "html_active_section"
                and len(self.mg_by_code) == 6
            )
        return (
            self.section == "1.1"
            and super().compatible_form()
            and (self.basis, self.method, len(self.mg_by_code))
            in {("mL", "html_active_section", 6), ("capsule", "html_table", 6)}
        )

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if self.basis == "pack":
            if {r["處方標示"] for r in rows} != {"Each Package contains:"}:
                return "basis"
            return self.check_amounts(rows)
        return super().check_rows(rows)


class HtmlVariants(VariantFormula):
    method: Literal["html_active_section", "html_table"]
    review: Literal["unreviewed"]
    observation_sha256: Digest

    def compatible_form(self) -> bool:
        return (
            self.form,
            self.basis,
            self.method,
            len(self.mg_by_code),
            len(self.marks),
        ) in {
            ("膠囊劑", "capsule", "html_active_section", 6, 2),
            ("內服液劑", "mL", "html_active_section", 4, 2),
            ("內服液劑", "mL", "html_active_section", 6, 2),
            ("液劑", "mL", "html_active_section", 4, 3),
            ("錠劑", "tablet", "html_table", 4, 6),
        }


class DayNight(BaseModel):
    model_config = ConfigDict(extra="forbid")
    basis: Literal["pack_5g", "tablet"]
    day_mg: dict[Code, Amount]
    night_mg: dict[Code, Amount]
    scope: Literal["label_columns_only"]

    def matches(
        self, rows: list[dict[str, str]], *, tablet_marks: tuple[str, str] | None = None
    ) -> bool:
        # Tablet registration marks do not assign time of day. Compare the
        # two whole sets independently of ordering, never by summing rows.
        groups: dict[str, dict[str, Decimal]] = {}
        for row in rows:
            group = groups.setdefault(row["處方標示"], {})
            code = row["成分代碼"]
            if (
                row["含量單位"] != "MG"
                or row["含量描述"]
                or code in group
                or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", row["含量"])
            ):
                return False
            group[code] = Decimal(row["含量"])
        day, night = (
            {c: Decimal(m) for c, m in column.items()}
            for column in (self.day_mg, self.night_mg)
        )
        if (
            not day
            or not day.keys() < night.keys()
            or any(n <= 0 for n in [*day.values(), *night.values()])
        ):
            return False
        if tablet_marks:
            return self.basis == "tablet" and groups == {
                tablet_marks[0]: day,
                tablet_marks[1]: night,
            }
        if self.basis == "pack_5g":
            return groups == {
                "Each bag contains:(日間型)": day,
                "Each bag contains:(夜間型)": night,
            }
        return (
            set(groups) == {"Each F.C. tablet contains：", "Each tablet contains"}
            and day in groups.values()
            and night in groups.values()
        )


class PriorOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    export: Digest
    digest: Digest


class HtmlStop(FormulaSource):
    prior_order: PriorOrder | None = None

    def conflict(self, record: dict[str, Any]) -> str | None:
        if (
            self.prior_order
            and (record.get("formula_exports") or {}).get("43")
            == self.prior_order.export
        ):
            other = self.model_copy(
                update={"prior_order": None, "rows_sha256": self.prior_order.digest}
            )
            return other.conflict(record)
        return super().conflict(record)

    section: Literal["1.1", "有效成分及含量"]
    review: Literal["unreviewed"]
    observation_sha256: Digest
    reason: Literal[
        "missing_unit",
        "spelling",
        "missing_basis",
        "repeated_rows",
        "hydration",
        "preparation",
        "amount_conflict",
        "equivalent_mass",
        "image",
        "stereochemistry",
        "numbered_groups",
        "day_night",
    ]
    next_step: str = Field(min_length=1)
    separate: DayNight | None = None

    @model_validator(mode="after")
    def check_columns(self) -> HtmlStop:
        if (self.reason == "day_night") != (self.separate is not None):
            raise ValueError("Missing or unexpected day/night evidence")
        if self.separate and (self.separate.basis, self.form, self.section) not in {
            ("pack_5g", "溶液用粉劑", "有效成分及含量"),
            ("tablet", "膜衣錠", "1.1"),
        }:
            raise ValueError("Incompatible day/night basis")
        return self

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if not rows or (self.separate and not self.separate.matches(rows)):
            return "changed_row"
        return None


class EmbeddedFormula(Formula):
    """A separately observed attachment resolving an earlier image-only stop."""

    section: Literal["有效成分及含量"]
    method: Literal["agent_page_transcription"]
    review: Literal["unreviewed"]
    attachment_url: str = Field(
        pattern=r"^https://mcp\.fda\.gov\.tw/insert/imagedata/[a-f0-9-]{36}\?c=3p$"
    )
    attachment_sha256: Digest
    first_seen: AwareDatetime
    last_seen: AwareDatetime
    prior_stop_sha256: Digest
    transcription_sha256: Digest

    def compatible_form(self) -> bool:
        return (
            self.form == "膠囊劑"
            and self.basis == "capsule"
            and len(self.mg_by_code) == 6
            and self.observed_at <= self.first_seen <= self.last_seen
        )

    def resolves_image(self, permit: str, stop: HtmlStop | None) -> bool:
        return bool(
            stop
            and stop.reason == "image"
            and self.valid_link(permit)
            and self.prior_stop_sha256 == rows_digest([stop.model_dump(mode="json")])
            and all(
                getattr(self, k) == getattr(stop, k) for k in FormulaSource.model_fields
            )
        )


# Include the exact printed heading and number, separately from the registry ID.
PDF_SERVINGS = {
    "衛署藥製字第11902號": ("每毫升(ml)含有", "糖漿劑", "mL", 5),
    "衛署藥製字第12298號": ("每ml中含", "內服液劑", "mL", 5),
    "衛署藥製字第016028號": ("Each tablet contains", "錠劑", "tablet", 4),
    "衛署藥製字第20682號": ("Each Capsule contains", "膠囊劑", "capsule", 7),
    "衛署藥製字第21251號": ("Each ml contains", "內服液劑", "mL", 5),
    "衛署藥製字第26203號": (
        "每一膠囊含(Each capsules contains)",
        "膠囊劑",
        "capsule",
        8,
    ),
    "衛署藥製字第G-9224 048170號": ("Each ml contains", "糖漿劑", "mL", 6),
}


class PrintedFormula(PageFormula):
    mg_by_code: dict[Code, Amount] = Field(min_length=4, max_length=8)
    marks: list[str] | None
    scope: Literal["shared_active_composition", "single_serving"]

    def compatible_form(self) -> bool:
        if PDF_SERVINGS.get(self.printed_permit) != (
            self.heading,
            self.form,
            self.basis,
            len(self.mg_by_code),
        ):
            return False
        if self.basis == "tablet":
            return self.scope == "shared_active_composition" and self.marks == [
                "EACH TABLET CONTAINS",
                "EACH TABLET (棕色橢圓錠)CONTAINS",
            ]
        return self.scope == "single_serving" and self.marks is None

    def valid_link(self, permit: str) -> bool:
        if self.printed_permit == "衛署藥製字第G-9224 048170號":
            return permit == "衛署藥製字第048170號" and FormulaSource.valid_link(
                self, permit
            )
        return super().valid_link(permit)

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if not self.marks:
            return super().check_rows(rows)
        return check_groups(self, self.marks, rows)


class LabelDifference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code
    basis: Literal["tablet", "mL"]
    registered_name: str = Field(min_length=1)
    registered_mg: Amount
    label_name: str = Field(min_length=1)
    label_mg: Amount

    def matches(self, rows: list[dict[str, str]]) -> bool:
        matches = [r for r in rows if r["成分代碼"] == self.code]
        if len(matches) != 1:
            return False
        r = matches[0]
        return (
            r["成分名稱"] == self.registered_name
            and r["含量單位"] == "MG"
            and r["含量"] == self.registered_mg
            and r["處方標示"]
            == (
                "EACH S.C. TABLET CONTAINS:"
                if self.basis == "tablet"
                else "EACH ML CONTAINS:"
            )
        )


PDF_TABLET_MARKS = {
    "錠劑": ("Each Day tablet contains", "Each Night Tablet contains?G"),
    "膜衣錠": ("Each Day F.C. Caplet Contains：", "Each Night F.C. Caplet Contains："),
}


class PdfStop(FormulaSource):
    section: Literal["PDF p.1"]
    review: Literal["unreviewed"]
    method: Literal["agent_page_transcription"]
    observation_sha256: Digest
    reason: Literal[
        "spelling",
        "hydration",
        "amount_conflict",
        "permit_spelling",
        "basis_typo",
        "truncated_marks",
        "missing_amount",
        "stereochemistry",
        "ingredient_conflict",
        "repeated_rows",
        "missing_basis",
        "day_night",
    ]
    next_step: str = Field(min_length=1)
    difference: LabelDifference | None = None
    separate: DayNight | None = None

    @model_validator(mode="after")
    def verify_reason(self) -> PdfStop:
        if (self.reason == "day_night") != (self.separate is not None) or (
            self.separate
            and (self.form not in PDF_TABLET_MARKS or self.separate.basis != "tablet")
        ):
            raise ValueError("Expected separate tablet columns")
        if (self.reason in {"amount_conflict", "ingredient_conflict"}) != (
            self.difference is not None
        ):
            raise ValueError("Missing or unexpected difference")
        if d := self.difference:
            if (
                d.basis == "tablet"
                and self.form != "糖衣錠"
                or d.basis == "mL"
                and self.form != "內服液劑"
            ):
                raise ValueError("Incompatible difference basis")
            if self.reason == "amount_conflict" and Decimal(d.registered_mg) == Decimal(
                d.label_mg
            ):
                raise ValueError("Identical amounts")
            if (
                self.reason == "ingredient_conflict"
                and d.registered_name.casefold() == d.label_name.casefold()
            ):
                raise ValueError("Identical ingredients")
        return self

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if not rows or self.difference and not self.difference.matches(rows):
            return "changed_row"
        if self.separate and not self.separate.matches(
            rows, tablet_marks=PDF_TABLET_MARKS[self.form]
        ):
            return "changed_row"
        return None


class PdfReference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(
        pattern=r"^https://mcp\.fda\.gov\.tw/insert/pdfcasefile/i_[a-f0-9-]{36}\?c=2$"
    )
    document_sha256: Digest
    observed_at: AwareDatetime
    observation_sha256: Digest


class ServingReference(PdfReference):
    printed_permit: str
    heading: str
    variant: Literal["黃色錠", "白色錠"] | None
    mg_by_code: dict[Code, Amount]


class MultiSource(FormulaSource):
    """The first link is a compatibility field, never a preferred version."""

    documents: tuple[PdfReference, ...] = Field(min_length=2, max_length=6)
    method: Literal["agent_page_transcription"]
    review: Literal["unreviewed"]

    @model_validator(mode="after")
    def all_links(self) -> MultiSource:
        first = self.documents[0]
        if (self.url, self.document_sha256, self.observed_at) != (
            first.url,
            first.document_sha256,
            first.observed_at,
        ) or len({d.url for d in self.documents}) != len(self.documents):
            raise ValueError("Duplicate or inconsistent PDF links")
        return self

    def source_conflict(self, record: dict[str, Any]) -> str | None:
        if record.get("facts_truncated") or any(
            f.get("origin") == "label" for f in record.get("facts", [])
        ):
            return "label_version"
        edges = record["edges"]
        if (
            record["edges_truncated"]
            or not self.valid_link(record["permit"])
            or [e["attributes"]["insert_urls"] for e in edges if e["source"] == 39]
            != [[d.url for d in self.documents]]
            or [e["attributes"]["劑型"] for e in edges if e["source"] == 37]
            != [self.form]
        ):
            return "source_or_form"
        return None


MULTI_HEADINGS = {
    "每錠含": "tablet",
    "每錠中含": "tablet",
    "每ml中含": "mL",
    "每ml中含有下列成分": "mL",
    "Each gm contains": "g",
    "每膠囊中含有下列成分": "capsule",
    "每膠囊含": "capsule",
    "Each mL Contains": "mL",
    "Each ml contains": "mL",
    "每毫升含有": "mL",
}


class MultiFormula(MultiSource, Formula):
    section: Literal["PDF p.1 成分"]
    scope: Literal["shared_active_composition"]
    documents: tuple[ServingReference, ...] = Field(min_length=2, max_length=6)
    mg_by_code: dict[Code, Amount] = Field(min_length=1, max_length=9)
    marks: list[str] | None

    def valid_link(self, permit: str) -> bool:
        for doc in self.documents:
            printed = doc.printed_permit
            if printed == "衛署藥製字006428號":
                printed = "衛署藥製字第006428號"
            if printed == "衛署藥製字第12193號":
                printed = "衛署藥製字第012193號"
            if printed != permit:
                return False
        return super().valid_link(permit)

    def compatible_form(self) -> bool:
        if not super().compatible_form() or any(
            MULTI_HEADINGS.get(d.heading) != self.basis
            or d.mg_by_code != self.mg_by_code
            for d in self.documents
        ):
            return False
        if self.marks is not None:
            return (
                self.form == "錠劑"
                and self.basis == "tablet"
                and self.mg_by_code == {"2808000100": "500"}
                and self.marks
                == ["EACH TABLET CONTAINS: (黃色錠)", "EACH TABLET CONTAINS: (白色錠)"]
                and [d.variant for d in self.documents] == ["黃色錠", "白色錠"]
                and len({d.document_sha256 for d in self.documents}) == 2
            )
        return all(d.variant is None for d in self.documents) and (
            self.form,
            self.basis,
            len(self.mg_by_code),
        ) in {
            ("糖衣錠", "tablet", 6),
            ("糖漿劑", "mL", 5),
            ("內服液劑", "mL", 5),
            ("內服液劑", "mL", 6),
            ("內服顆粒劑", "g", 9),
            ("膠囊劑", "capsule", 6),
        }

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if self.marks:
            return check_groups(self, self.marks, rows)
        if self.form == "糖衣錠":
            if {r["處方標示"] for r in rows} != {"EACH TABLET (380MG) CONTAINS:"}:
                return "basis"
            return self.check_amounts(rows)
        return super().check_rows(rows)


class MultiStop(MultiSource):
    section: Literal["PDF p.1"]
    reason: Literal[
        "active_boundary",
        "no_permit",
        "spelling",
        "stereochemistry",
        "partial_page",
        "title_conflict",
        "amount_conflict",
        "missing_basis",
        "repeated_rows",
    ]
    next_step: str = Field(min_length=1)

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        return None if rows else "changed_row"


EXTRACT_CODE = "9200004401"
EXTRACT_NAME = "glycyrrhiza extract"
EXTRACT_MARKS = [
    f"EACH ML CONTAINS:({flavor}口味)"
    for flavor in ("無", "薑", "桂皮", "薄荷", "草莓", "葡萄")
]


class ExtractContext(BaseModel):
    """General composition limits only. This source never identifies a TW product."""

    model_config = ConfigDict(extra="forbid")
    url: Literal["https://www.nccih.nih.gov/health/licorice-root"]
    updated: Literal["2025-04"]
    document_sha256: Digest
    observed_at: AwareDatetime
    jurisdiction: Literal["US"] = "US"
    section: Literal["Latin Names; What Do We Know About Safety?"] = (
        "Latin Names; What Do We Know About Safety?"
    )
    effective_on: None = None


class ExtractFormula(Formula):
    section: Literal["1.1", "PDF p.1 成分"]
    basis: Literal["mL"]
    mg_by_code: dict[Code, Amount] = Field(min_length=6, max_length=7)
    method: Literal["agent_page_transcription", "html_active_section"]
    review: Literal["unreviewed"]
    observation_sha256: Digest
    marks: list[str] | None
    printed_permit: str | None
    heading: str
    latest_sha256: Digest
    latest_at: AwareDatetime

    def compatible_form(self) -> bool:
        if (
            EXTRACT_CODE not in self.mg_by_code
            or self.latest_at <= self.observed_at
            or self.form not in ("內服液劑", "糖漿劑", "液劑")
        ):
            return False
        if self.section == "1.1":
            return (
                self.method == "html_active_section"
                and self.printed_permit is None
                and self.heading
                in {
                    "(每mL中含有)",
                    "每ml中含有",
                    "每ml中含有下列成分",
                    "EachmlContains",
                }
                and (
                    self.marks is None
                    or (
                        self.marks == EXTRACT_MARKS
                        and self.form == "內服液劑"
                        and len(self.mg_by_code) == 6
                    )
                )
            )
        return (
            self.method == "agent_page_transcription"
            and self.marks is None
            and self.document_sha256 == self.latest_sha256
            and self.printed_permit is not None
            and self.heading
            in {"Each mL contains", "每ml中含", "每毫升含有", "Each ml contains"}
        )

    def valid_link(self, permit: str) -> bool:
        if self.printed_permit:
            match = re.fullmatch(r"衛署藥製字第([0-9]{5,6})號", self.printed_permit)
            if not match or "衛署藥製字第" + match[1].zfill(6) + "號" != permit:
                return False
        return super().valid_link(permit)

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if self.marks:
            return check_groups(self, self.marks, rows)
        if {r["處方標示"] for r in rows} == {"EACH 1ML CONTAINS:"}:
            return self.check_amounts(rows)
        return super().check_rows(rows)


class ExtractMulti(MultiFormula):
    def compatible_form(self) -> bool:
        return (
            self.basis == "mL"
            and self.form == "內服液劑"
            and self.marks is None
            and len(self.mg_by_code) == 7
            and EXTRACT_CODE in self.mg_by_code
            and len(self.documents) == 3
            and all(
                d.heading == "每ml中含有下列成分"
                and d.variant is None
                and d.mg_by_code == self.mg_by_code
                for d in self.documents
            )
        )


class ExtractStop(FormulaSource):
    section: Literal["1.1", "PDF p.1"]
    review: Literal["unreviewed"]
    observation_sha256: Digest
    reason: Literal[
        "extract_name",
        "spelling",
        "basis_typo",
        "flavor_scope",
        "missing_extract",
        "stereochemistry",
        "amount_conflict",
        "ingredient_conflict",
        "abbreviation",
        "repeated_rows",
        "hydration",
    ]
    next_step: str = Field(min_length=1)
    difference: LabelDifference | None = None
    prior_order: PriorOrder | None = None

    def conflict(self, record: dict[str, Any]) -> str | None:
        if (
            self.prior_order
            and (record.get("formula_exports") or {}).get("43")
            == self.prior_order.export
        ):
            return self.model_copy(
                update={"prior_order": None, "rows_sha256": self.prior_order.digest}
            ).conflict(record)
        return super().conflict(record)

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if (
            not any(r["成分代碼"] == EXTRACT_CODE for r in rows)
            or (self.reason == "ingredient_conflict") != (self.difference is not None)
            or self.difference
            and not self.difference.matches(rows)
        ):
            return "changed_row"
        return None


class CoughFormula(Formula):
    """Only the explicit, single-unit column of the observed product."""

    basis: Literal["tablet", "capsule", "mL"]
    section: Literal["1.1", "PDF p.1 成分"]
    method: Literal["html_table", "html_active_section", "agent_page_transcription"]
    mg_by_code: dict[Code, Amount] = Field(min_length=5, max_length=7)
    heading: str
    printed_permit: str | None
    review: Literal["unreviewed"]
    observation_sha256: Digest
    latest_sha256: Digest
    latest_at: AwareDatetime
    manufacturer_rows: dict[Digest, Digest] | None

    def matches_forms(self, record: dict[str, Any], forms: list[str]) -> bool:
        if self.manufacturer_rows is None:
            return super().matches_forms(record, forms)
        rows = [e for e in record["edges"] if e["source"] == 37]
        export = record.get("formula_exports", {}).get("37")
        return (
            record["permit"] == "衛部藥輸字第026488號"
            and forms == [self.form] * 3
            and self.manufacturer_rows.get(export) == rows_digest(rows)
        )

    def compatible_form(self) -> bool:
        if (self.printed_permit == "衛部藥輸字第026488號") != (
            self.manufacturer_rows is not None
        ):
            return False
        if not super().compatible_form() or self.latest_at <= self.observed_at:
            return False
        if self.section == "PDF p.1 成分":
            if (
                not self.printed_permit
                or self.method != "agent_page_transcription"
                or self.document_sha256 != self.latest_sha256
            ):
                return False
        elif (
            self.printed_permit is not None or self.method == "agent_page_transcription"
        ):
            return False
        if (self.method == "html_table") != (self.heading == "1粒量中"):
            return False
        codes = self.mg_by_code.keys() & {
            "4800000510",
            "4800000520",
            "4800003320",
            "4800000310",
        }
        return (
            len(codes) == 1
            and (codes.pop(), self.form, self.basis, len(self.mg_by_code), self.heading)
            in {
                ("4800000510", "內服液劑", "mL", 6, "每ml中含有下列成分"),
                ("4800000510", "膠囊劑", "capsule", 5, "每顆膠囊含以下成分"),
                ("4800003320", "膠囊劑", "capsule", 6, "每膠囊含"),
                ("4800003320", "膠囊劑", "capsule", 7, "1粒量中"),
                ("4800000310", "膠囊劑", "capsule", 6, "每粒膠囊含有"),
                ("4800003320", "錠劑", "tablet", 5, "每錠含"),
                ("4800000520", "糖衣錠", "tablet", 5, "Each Tablet Contains"),
            }
            and (self.basis == "tablet") == bool(self.printed_permit)
        )

    def valid_link(self, permit: str) -> bool:
        return (
            self.printed_permit is None or self.printed_permit == permit
        ) and super().valid_link(permit)


class CoughStop(FormulaSource):
    section: Literal["PDF p.1"]
    review: Literal["unreviewed"]
    method: Literal["agent_page_transcription"]
    observation_sha256: Digest
    reason: Literal["basis_mismatch", "flavor_scope", "salt_basis"]
    next_step: str = Field(min_length=1)

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if self.reason == "salt_basis" and [
            (r["成分代碼"], r["含量"], r["含量描述"])
            for r in rows
            if r["成分代碼"] == "4800003320"
        ] != [("4800003320", "1.107000", "(EQ. TO TIPEPIDINE CITRATE 1 MG)")]:
            return "changed_row"
        return (
            None
            if len(rows)
            == {"basis_mismatch": 7, "flavor_scope": 24, "salt_basis": 6}[self.reason]
            else "component_set"
        )


# Product-local spelling links. Do not extend Ingredient.names with these.
PRODUCT_NAMES = {
    "4800001440": (
        "GUAIACOL POTASSIUM SULPHONATE",
        "potassium guaiacolsulfonate",
        "102601439",
    ),
    "8816000102": ("ASCORBIC ACID", "ascorbic acid", "54670067"),
    "4800091010": ("DEXTROMETHORPHAN (HBR)", "dextromethorphan", "5464025"),
    "2820000460": ("CAFFEINE HYDRATE", "caffeine", "64119"),
}
NAME_TERMS = {
    "102601439": (
        "potassium guaiacolsulfonate",
        "Potassium Guaiacolsulfonate",
        "potassium guaiacolsulphonate",
    ),
    "54670067": ("ascorbic acid", "ascorbic acid", "vitamin C"),
    "5464025": (
        "dextromethorphan hydrobromide",
        "Dextromethorphan HBr",
        "Dextromethorphan hydrobromide",
    ),
    "3516": ("guaifenesin", "Guaiacol glyceryl ether", "Glyceryl guaiacyl ether"),
    "64119": ("caffeine hydrate", "caffeine hydrate", "Caffeine monohydrate"),
}


class ProductNameSource(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cid: str
    terms: tuple[str, str]
    url: str
    observed_at: AwareDatetime
    document_sha256: Digest
    scope: Literal["name_only"] = "name_only"

    @model_validator(mode="after")
    def locator(self) -> ProductNameSource:
        if self.cid not in NAME_TERMS:
            raise ValueError("Unknown synonym source")
        lookup, left, right = NAME_TERMS[self.cid]
        if (
            self.terms != (left, right)
            or self.url
            != "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/"
            + lookup.replace(" ", "%20")
            + "/synonyms/JSON"
        ):
            raise ValueError("Invalid product synonym")
        return self


class ProductNameFormula(Formula):
    section: Literal["1.1", "PDF p.1 成分"]
    basis: Literal["capsule", "mL"]
    method: Literal["html_active_section", "agent_page_transcription"]
    mg_by_code: dict[Code, Amount] = Field(min_length=5, max_length=7)
    heading: str
    printed_permit: str | None
    review: Literal["unreviewed"]
    latest_at: AwareDatetime
    latest_sha256: Digest
    observation_sha256: Digest
    manufacturer_rows: dict[Digest, Digest] | None
    code: Code
    registered: str
    ingredient: str
    name_sources: tuple[ProductNameSource, ...]
    scope: Literal["verified_product_only"] = "verified_product_only"

    def compatible_form(self) -> bool:
        if self.code not in PRODUCT_NAMES or self.latest_at <= self.observed_at:
            return False
        spelling, parent, cid = PRODUCT_NAMES[self.code]
        required = (cid, "3516") if self.code == "4800091010" else (cid,)
        if (
            self.registered != spelling
            or self.ingredient != parent
            or tuple(s.cid for s in self.name_sources) != required
            or self.mg_by_code.keys() & PRODUCT_NAMES.keys() != {self.code}
        ):
            return False
        if self.section == "PDF p.1 成分":
            if (
                not self.printed_permit
                or self.method != "agent_page_transcription"
                or self.latest_sha256 != self.document_sha256
            ):
                return False
        elif self.printed_permit is not None or self.method != "html_active_section":
            return False
        return (
            self.code,
            self.heading,
            self.basis,
            self.form,
            len(self.mg_by_code),
            self.printed_permit,
            self.manufacturer_rows is not None,
        ) in {
            ("4800001440", "Eachmlcontains", "mL", "糖漿劑", 6, None, True),
            ("4800001440", "EachCapsuleContains", "capsule", "膠囊劑", 7, None, False),
            ("2820000460", "每毫升含有", "mL", "內服液劑", 5, None, False),
            (
                "4800091010",
                "每ml中含有下列成分",
                "mL",
                "液劑",
                6,
                "衛署藥製字第038769號",
                False,
            ),
            (
                "8816000102",
                "每粒含有",
                "capsule",
                "膠囊劑",
                6,
                "衛署藥製字第10479號",
                False,
            ),
        }

    def valid_link(self, permit: str) -> bool:
        if (
            self.printed_permit
            and self.printed_permit.replace("第10479號", "第010479號") != permit
        ):
            return False
        return super().valid_link(permit)

    def matches_forms(self, record: dict[str, Any], forms: list[str]) -> bool:
        if self.manufacturer_rows is None:
            return super().matches_forms(record, forms)
        export = record.get("formula_exports", {}).get("37")
        return (
            record["permit"] == "衛署藥製字第015919號"
            and forms == [self.form] * 2
            and self.manufacturer_rows.get(export)
            == rows_digest([e for e in record["edges"] if e["source"] == 37])
        )

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if [r["成分名稱"] for r in rows if r["成分代碼"] == self.code] != [
            self.registered
        ]:
            return "changed_row"
        if self.manufacturer_rows and {r["處方標示"] for r in rows} == {
            "EACH 1ML CONTAINS:"
        }:
            return self.check_amounts(rows)
        return super().check_rows(rows)


class ProductNameStop(FormulaSource):
    section: Literal["PDF p.1", "1.1"]
    review: Literal["unreviewed"]
    method: Literal["html_active_section", "agent_page_transcription"]
    observation_sha256: Digest
    reason: Literal["amount_conflict", "spelling", "basis_mismatch", "unclear_salt"]
    next_step: str = Field(min_length=1)

    difference: LabelDifference | None

    @model_validator(mode="after")
    def check_difference(self) -> ProductNameStop:
        if (self.reason == "amount_conflict") != (self.difference is not None):
            raise ValueError("Missing or unexpected amount difference")
        return self

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if (diff := self.difference) and (
            diff.basis != "tablet"
            or self.form != "膜衣錠"
            or self.section != "PDF p.1"
            or Decimal(diff.registered_mg) == Decimal(diff.label_mg)
            or [
                (r["成分名稱"], r["含量"], r["含量單位"], r["處方標示"])
                for r in rows
                if r["成分代碼"] == diff.code
            ]
            != [
                (
                    diff.registered_name,
                    diff.registered_mg,
                    "MG",
                    "EACH TABLET CONTAINS:",
                )
            ]
        ):
            return "changed_row"
        return (
            None
            if len(rows) == (10 if self.reason == "unclear_salt" else 6)
            else "component_set"
        )


# Values stay on the labelled basis. The page with the permit number may
# differ from the page with the ingredient table in the same PDF.
class ObservedSource(FormulaSource):
    latest_at: AwareDatetime
    latest_sha256: Digest
    observation_sha256: Digest
    review: Literal["unreviewed"]
    method: Literal["agent_page_transcription", "html_active_section"]

    @model_validator(mode="after")
    def check_pair(self) -> ObservedSource:
        pdf = self.section.startswith("PDF")
        if (
            self.latest_at <= self.observed_at
            or pdf != (self.method == "agent_page_transcription")
            or pdf
            and self.latest_sha256 != self.document_sha256
        ):
            raise ValueError("Inconsistent label observations")
        return self


class ServingFormula(Formula, ObservedSource):
    basis: Literal["5mL", "capsule"]
    section: Literal["1.1", "PDF p.1 成分"]
    heading: str
    printed_permit: str | None
    permit_page: Literal[1, 2] | None
    mg_by_code: dict[Code, Amount] = Field(min_length=5, max_length=6)

    def compatible_form(self) -> bool:
        return (
            self.section,
            self.printed_permit,
            self.permit_page,
            self.heading,
            self.form,
            self.basis,
            len(self.mg_by_code),
        ) in {
            (
                "PDF p.1 成分",
                "衛署藥製字第016501號",
                1,
                "Each (5ml) contains",
                "內服液劑",
                "5mL",
                5,
            ),
            (
                "PDF p.1 成分",
                "衛署藥製字第019847號",
                2,
                "一粒中含",
                "膠囊劑",
                "capsule",
                6,
            ),
            ("1.1", None, None, "每膠囊中含", "膠囊劑", "capsule", 5),
        }

    def valid_link(self, permit: str) -> bool:
        return (
            not self.printed_permit or self.printed_permit == permit
        ) and super().valid_link(permit)

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if self.basis == "5mL":
            if {r["處方標示"] for r in rows} != {"EACH 5ML CONTAINS:"}:
                return "basis"
            return self.check_amounts(rows)
        return super().check_rows(rows)


class ObservedStop(ObservedSource):
    section: Literal["1.1", "PDF p.1"]
    reason: Literal[
        "component_scope",
        "product_title",
        "missing_basis",
        "basis_typo",
        "spelling",
        "repeated_rows",
        "missing_amount",
        "missing_unit",
        "stereochemistry",
        "amount_conflict",
        "unit_conflict",
        "day_night",
        "basis_mismatch",
    ]
    next_step: str = Field(min_length=1)
    separate: DayNight | None = None

    @model_validator(mode="after")
    def check_columns(self) -> ObservedStop:
        if (self.reason == "day_night") != (self.separate is not None) or (
            self.separate
            and (self.separate.basis, self.form, self.section)
            != ("tablet", "膜衣錠", "1.1")
        ):
            raise ValueError("Invalid separate columns")
        return self

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if (
            not rows
            or self.separate
            and not self.separate.matches(
                rows,
                tablet_marks=(
                    "Each Day caplet contains：",
                    "Each Night caplet contains：",
                ),
            )
        ):
            return "changed_row"
        return None


# The primary name before the second parenthesis is complete. The remainder
# of the registry field is truncated and must never become an alias.
ALUMINUM_NAME = "aspirin aluminum"
ALUMINUM_CODES = {
    "2808600200": "ALUMINUM BIS(ACETYLSALICYLATE)(ALUMINUM ACETYLSALICYLA",
    "2808600320": "ASPIRIN ALUMINUM",
}
ALUMINUM_LABELS = {
    "016751": (
        "Each Tablet contains",
        "糖衣錠",
        "tablet",
        9,
        "2808600200",
        "Aluminum Aspirin",
    ),
    "016861": ("每膠囊含", "膠囊劑", "capsule", 8, "2808600200", "Aluminum Aspirin"),
    "018750": (
        "Each Capsule contains",
        "膠囊劑",
        "capsule",
        9,
        "2808600200",
        "Aluminum Aspirin",
    ),
    "019260": ("每膠囊含", "膠囊劑", "capsule", 9, "2808600320", "Aspirin Aluminium"),
    "020553": ("每粒含有", "錠劑", "tablet", 3, "2808600200", "Aluminum Aspirin"),
    "029243": (
        "每包(1公克)中含有",
        "散劑",
        "pack_1g",
        3,
        "2808600320",
        "Aspirin Aluminum",
    ),
    "034517": ("每錠含", "錠劑", "tablet", 4, "2808600200", "Aspirin Aluminum"),
}


class AluminumFormula(Formula, ObservedSource):
    section: Literal["1.1", "PDF p.1 成分"]
    heading: str
    printed_permit: str | None
    title_form: Literal["保利痛錠"] | None
    code: Literal["2808600200", "2808600320"]
    label_name: str
    prior_check_sha256: Digest | None
    mg_by_code: dict[Code, Amount] = Field(min_length=3, max_length=9)

    def compatible_form(self) -> bool:
        return (
            (self.section == "1.1") == (self.printed_permit is None)
            and self.mg_by_code.keys() & ALUMINUM_CODES.keys() == {self.code}
            and super().compatible_form()
        )

    def valid_link(self, permit: str) -> bool:
        k = permit[-7:-1]
        return (
            permit == "衛署藥製字第" + k + "號"
            and ALUMINUM_LABELS.get(k)
            == (
                self.heading,
                self.form,
                self.basis,
                len(self.mg_by_code),
                self.code,
                self.label_name,
            )
            and (self.title_form is not None) == (k == "020553")
            and self.printed_permit
            == (
                None if k in {"016861", "019260"} else permit.replace("020553", "20553")
            )
            and super().valid_link(permit)
        )

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if [r["成分名稱"] for r in rows if r["成分代碼"] == self.code] != [
            ALUMINUM_CODES[self.code]
        ]:
            return "name_mismatch"
        if self.title_form:
            if {r["處方標示"] for r in rows} != {"EACH TABLET (400MG) CONTAINS:"}:
                return "basis"
            return self.check_amounts(rows)
        return super().check_rows(rows)

    def matches_previous(self, prior: dict[str, Any] | None) -> bool:
        if not prior:
            return self.prior_check_sha256 is None and len(self.mg_by_code) > 4
        return (
            rows_digest([prior]) == self.prior_check_sha256
            and prior["stop"]
            == ("truncated" if self.code == "2808600200" else "aluminum")
            and prior["missing_codes"] == [self.code]
            and prior["links"] == [self.url]
            and prior["latest"]["document_sha256"] == self.document_sha256
            and set(prior["rows_sha256"]) == {self.rows_sha256}
            and prior["form"] == self.form
        )


class RegistryObservation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str
    observed_at: AwareDatetime
    version: str | None
    document_sha256: Digest


def valid_aluminum_sources(references: dict[str, RegistryObservation]) -> bool:
    docs = {k: v.model_dump(mode="json") for k, v in references.items()}
    return (
        rows_digest([docs])
        == "f1451bb8a4d645d68e11749071e2eb634da9a06b0a0ca82b30813ab37b4fa20b"
    )


def aluminum_material(
    code: str, basis: str, mg: str, references: dict[str, RegistryObservation]
) -> dict[str, Any]:
    """Preserve the declared salt mass and exclude uncertain stoichiometry."""
    return {
        "code": code,
        "scope": "registered_salt_only",
        "basis": basis,
        "salt_mg": mg,
        "aspirin_equivalent_mg": None,
        "ddi_status": "not_assessed",
        "target": None,
        "product_unii": None,
        "registry_alias_truncated": code == "2808600200",
        "reference_unii": "E33TS05V6B",
        "active_moiety": {"name": "aspirin", "unii": "R16CO5Y76E"},
        "synonym_conflict": {
            "cid": 3032790,
            "excluded_unii": "ED7L5F608H",
            "reason": "different_stoichiometry",
        },
        "references": {k: v.model_dump(mode="json") for k, v in references.items()},
    }


# Exact, versioned product declarations. An ingredient lookup is not a
# quantitative assay of the formulation or a source of molecular effects.
DECLARATIONS = {
    "4800003250": ("TERPIN HYDRATE", "terpin hydrate"),
    "8810102510": ("FURSULTIAMINE HYDROCHLORIDE", "fursultiamine hydrochloride"),
    "8832000200": ("HESPERIDIN (VIT P)", "hesperidin"),
    "8816000152": ("COATED ASCORBIC ACID (VIT.C)", "coated ascorbic acid"),
}


class DeclaredFormula(Formula, ObservedSource):
    section: Literal["1.1"]
    method: Literal["html_active_section"]
    mg_by_code: dict[Code, Amount] = Field(min_length=5, max_length=11)
    code: Literal["8832000200", "8816000152", "4800003250", "8810102510"]
    reference_unii: Literal["E750O06Y6O", "PQ6CK8PD0R", "S3V868548T", "T3557LWB27"]
    references: dict[str, RegistryObservation]

    def compatible_form(self) -> bool:
        return (
            (
                self.form == "軟膠囊劑"
                if self.code == "8810102510"
                else super().compatible_form()
            )
            and self.mg_by_code.keys() & DECLARATIONS.keys() == {self.code}
            and (self.code, self.reference_unii, self.basis, len(self.mg_by_code))
            in {
                ("4800003250", "S3V868548T", "tablet", 6),
                ("8810102510", "T3557LWB27", "capsule", 5),
                ("8832000200", "E750O06Y6O", "tablet", 11),
                ("8832000200", "E750O06Y6O", "capsule", 7),
                ("8816000152", "PQ6CK8PD0R", "tablet", 7),
            }
        )

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if [r["成分名稱"] for r in rows if r["成分代碼"] == self.code] != [
            DECLARATIONS[self.code][0]
        ]:
            return "name_mismatch"
        return super().check_rows(rows)


class PreparationStop(ObservedSource):
    section: Literal["PDF p.1"]
    method: Literal["agent_page_transcription"]
    reason: Literal[
        "identity_conflict",
        "unit_conflict",
        "amount_conflict",
        "missing_amount",
        "flavor_scope",
    ]
    next_step: str = Field(min_length=1)
    printed_permit: str
    permit_page: Literal[1, 2]
    code: Code
    label_name: str
    label_basis: Literal["1.5 g", "capsule", "mL", "g"]
    label_amount: Amount
    label_unit: Literal["mg", "mL"]
    structure_keys: dict[str, str]
    references: dict[str, RegistryObservation]

    def valid_link(self, permit: str) -> bool:
        return super().valid_link(permit) and self.printed_permit == permit.replace(
            "009282", "9282"
        ).replace("013134", "13134")

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if self.reason == "flavor_scope":
            return (
                None
                if len(rows) == 6 and len({r["處方標示"] for r in rows}) == 2
                else "variant_set"
            )
        matches = [r for r in rows if r["成分代碼"] == self.code]
        if len(matches) != 1:
            return "component_set"
        row = matches[0]
        if (
            self.reason == "unit_conflict"
            and row["含量單位"] == self.label_unit.upper()
        ):
            return "changed_row"
        if self.reason == "amount_conflict" and row["含量"] != "0.000000":
            return "changed_row"
        if self.reason == "missing_amount" and row["含量"]:
            return "changed_row"
        return None


class DeclarationStop(ObservedSource):
    section: Literal["PDF p.1", "1.1"]
    reason: Literal[
        "product_name_conflict", "unverified_alias", "ingredient_name_conflict"
    ]
    code: Code
    registered: str
    label_name: str
    label_basis: Literal["capsule", "tablet", "mL"]
    label_amount: Amount
    label_unit: Literal["mg"]
    next_step: str = Field(min_length=1)
    printed_permit: str
    differences: dict[str, tuple[str, str]] = Field(min_length=1)
    references: dict[str, RegistryObservation]
    box: RegistryObservation | None
    product_hashes: dict[Digest, Digest]

    def valid_link(self, permit: str) -> bool:
        return self.printed_permit == permit and super().valid_link(permit)

    def source_conflict(self, record: dict[str, Any]) -> str | None:
        if reason := super().source_conflict(record):
            return reason
        product = [e["attributes"] for e in record["edges"] if e["source"] == 37]
        if rows_digest(product) != self.product_hashes.get(
            record["formula_exports"]["37"]
        ):
            return "product_version"
        if self.box:
            for edge in record["edges"]:
                source = edge["source"]
                attrs = edge["attributes"]
                if source == 39 and attrs.get("box_urls") != [self.box.url]:
                    return "box_version"
                if (
                    source == 37
                    and self.reason == "product_name_conflict"
                    and any(
                        attrs[field] != pair[0]
                        for field, pair in self.differences.items()
                        if field in attrs
                    )
                ):
                    return "product_version"
        return None

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        matches = [r for r in rows if r["成分代碼"] == self.code]
        if len(matches) != 1:
            return "component_set"
        row = matches[0]
        if row["成分名稱"] != self.registered:
            return "name_mismatch"
        if (
            row["含量單位"] != "MG"
            or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", row["含量"])
            or Decimal(row["含量"]) != Decimal(self.label_amount)
        ):
            return "amount"
        return None


class PackFormula(Formula, ObservedSource):
    """Only the exact pack with an independent weight and complete per-pack panel."""

    section: Literal["1.1"]
    method: Literal["html_active_section"]
    basis: Literal["pack"]
    pack_g: Literal["5"]
    registered_basis: Literal["g"]
    box: RegistryObservation
    prior_sha256: Digest
    code: Literal["8816000102"]
    registered: Literal["ASCORBIC ACID"]
    ingredient: Literal["ascorbic acid"]

    def compatible_form(self) -> bool:
        return (
            self.form == "內服顆粒劑"
            and self.code in self.mg_by_code
            and len(self.mg_by_code) == 6
        )

    def resolves(self, prior: FormulaSource | None) -> bool:
        return (
            isinstance(prior, ProductNameStop)
            and prior.reason == "basis_mismatch"
            and rows_digest([prior.model_dump(mode="json")]) == self.prior_sha256
            and (self.url, self.rows_sha256, self.document_sha256)
            == (prior.url, prior.rows_sha256, prior.document_sha256)
        )

    def source_conflict(self, record: dict[str, Any]) -> str | None:
        if reason := super().source_conflict(record):
            return reason
        if [
            e["attributes"].get("box_urls")
            for e in record["edges"]
            if e["source"] == 39
        ] != [[self.box.url]]:
            return "box_version"
        return None

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if {r["處方標示"] for r in rows} != {"Each gm contains:"}:
            return "basis"
        if [r["成分名稱"] for r in rows if r["成分代碼"] == self.code] != [
            self.registered
        ]:
            return "name_mismatch"
        if (
            len(rows) != len(self.mg_by_code)
            or {r["成分代碼"] for r in rows} != self.mg_by_code.keys()
        ):
            return "component_set"
        for r in rows:
            if (
                r["含量單位"] != "MG"
                or r["含量描述"]
                or not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,6})?", r["含量"])
            ):
                return "unit_or_description"
            if Decimal(r["含量"]) * Decimal(self.pack_g) != Decimal(
                self.mg_by_code[r["成分代碼"]]
            ):
                return "amount"
        return None


class PortionObservation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_sha256: Digest
    observed_at: AwareDatetime


class PortionDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str
    section: Literal["PDF p.1", "有效成分及含量", "1.1"]
    first: PortionObservation
    latest: PortionObservation
    active_sha256: Digest | None = None
    indication_sha256: Digest | None = None


class TimedLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    documents: list[PortionDocument] = Field(min_length=1)
    rows_sha256: Digest
    prior_sha256: Digest | None
    form: str
    basis: Literal["tablet", "capsule", "pack_5g", "pack_12.5g"]
    day_mg: dict[str, Amount]
    night_mg: dict[str, Amount]
    marks: tuple[str, str] | None
    stop: str
    jurisdiction: Literal["TW"] = "TW"
    effective_on: None = None
    review: Literal["unreviewed"] = "unreviewed"

    def conflict(self, record: dict[str, Any]) -> str | None:
        if record["edges_truncated"] or record["facts_truncated"]:
            return "truncated"
        edges = record["edges"]
        if [e["attributes"]["劑型"] for e in edges if e["source"] == 37] != [
            self.form
        ] or [e["attributes"]["insert_urls"] for e in edges if e["source"] == 39] != [
            [d.url for d in self.documents]
        ]:
            return "source_or_form"
        pairs = {(d.url, d.first.document_sha256) for d in self.documents}
        if any(
            f.get("origin") == "label"
            and (f.get("url"), f.get("document_sha256")) not in pairs
            for f in record["facts"]
        ):
            return "label_version"
        if (
            rows_digest([e["attributes"] for e in edges if e["source"] == 43])
            != self.rows_sha256
        ):
            return "changed_row"
        return None

    def select(
        self, product: dict[str, Any], part: Literal["day", "night"]
    ) -> list[dict[str, Any]]:
        prior = product.get("page_stop")
        if (
            not self.marks
            or not prior
            or product["mapping"] != "ambiguous"
            or product.get("formulation_stop") != "day_night"
            or rows_digest([prior]) != self.prior_sha256
        ):
            return []
        columns = prior["separate"]
        if (
            columns["day_mg"] != self.day_mg
            or columns["night_mg"] != self.night_mg
            or columns["basis"] != self.basis
        ):
            return []
        groups = []
        for mark, expected in zip(
            self.marks, (self.day_mg, self.night_mg), strict=True
        ):
            group = [c for c in product["components"] if c["raw"]["處方標示"] == mark]
            if (
                len(group) != len(expected)
                or {c["raw"]["成分代碼"] for c in group} != expected.keys()
                or len({c["ingredient"] for c in group}) != len(group)
                or any(
                    not c["ingredient"]
                    or c["raw"]["含量單位"] != "MG"
                    or c["raw"]["含量描述"]
                    or Decimal(c["raw"]["含量"])
                    != Decimal(expected[c["raw"]["成分代碼"]])
                    for c in group
                )
            ):
                return []
            groups.append(group)
        if sum(map(len, groups)) != len(product["components"]):
            return []
        return groups[0 if part == "day" else 1]


# Keep both botanical code spellings. Do not merge them into a molecule.
LIQUID_TERMS = {
    EXTRACT_CODE: ("GLYCYRRHIZA EXTRACT", EXTRACT_NAME),
    "9200004405": ("GLYCYRRHIZAE EXTRACT", "glycyrrhizae extract"),
    "1212001710": ("METHOXYPHENAMINE HCL", "methoxyphenamine hydrochloride"),
    "2820000460": ("CAFFEINE HYDRATE", "caffeine"),
}


class LiquidSource(ObservedSource):
    printed_permit: str | None
    product_hashes: dict[Digest, Digest]
    boxes: list[RegistryObservation]
    references: dict[str, RegistryObservation]

    def valid_link(self, permit: str) -> bool:
        printed = permit if self.section.startswith("PDF") else None
        return self.printed_permit == printed and super().valid_link(permit)

    def source_conflict(self, record: dict[str, Any]) -> str | None:
        if reason := super().source_conflict(record):
            return reason
        product = [e["attributes"] for e in record["edges"] if e["source"] == 37]
        version = record.get("formula_exports", {}).get("37")
        if rows_digest(product) != self.product_hashes.get(version):
            return "product_version"
        if self.boxes and [
            e["attributes"].get("box_urls")
            for e in record["edges"]
            if e["source"] == 39
        ] != [[b.url for b in self.boxes]]:
            return "box_version"
        return None


class LiquidFormula(LiquidSource, Formula):
    section: Literal["1.1", "PDF p.1 成分"]
    basis: Literal["mL", "100mL"]
    mg_by_code: dict[Code, Amount] = Field(min_length=6, max_length=9)
    marks: list[str] | None
    nomenclature: RegistryObservation
    extract_label: Literal[
        "Glycyrrhiza Extract", "Ext. Glycyrrhiza", "Glycyrrhiza Ext."
    ]
    heading: str

    def compatible_form(self) -> bool:
        extra = self.mg_by_code.keys() & LIQUID_TERMS.keys()
        return (
            self.form,
            self.basis,
            self.section,
            len(self.mg_by_code),
            frozenset(extra),
            bool(self.marks),
        ) in {
            (
                "內服液劑",
                "100mL",
                "PDF p.1 成分",
                8,
                frozenset({EXTRACT_CODE, "1212001710"}),
                False,
            ),
            ("糖漿劑", "mL", "1.1", 9, frozenset({"9200004405", "1212001710"}), False),
            ("內服液劑", "mL", "1.1", 6, frozenset({"9200004405"}), True),
            (
                "內服液劑",
                "mL",
                "1.1",
                6,
                frozenset({EXTRACT_CODE, "2820000460"}),
                False,
            ),
        }

    def local_terms(self) -> dict[str, tuple[str, str]]:
        return {c: LIQUID_TERMS[c] for c in self.mg_by_code if c in LIQUID_TERMS}

    def materials(self) -> dict[str, dict[str, Any]]:
        result = {}
        for code, (registered, name) in self.local_terms().items():
            if name == "caffeine":
                continue
            common = {
                "code": code,
                "registered": registered,
                "basis": self.basis,
                "target": None,
                "product_unii": None,
                "ddi_status": "not_assessed",
            }
            if code == "1212001710":
                result[name] = {
                    **common,
                    "scope": "registered_material_only",
                    "declared_mg": self.mg_by_code[code],
                    "pure_ingredient_mg": None,
                    "reference_unii": "52V8BVV7FX",
                }
            else:
                result[name] = {
                    **common,
                    "scope": "registered_extract_only",
                    "label_name": self.extract_label,
                    "extract_mg": self.mg_by_code[code],
                    "species": None,
                    "extraction_ratio": None,
                    "glycyrrhizin_mg": None,
                    "molecular_identity": None,
                }
        return result

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        for code, (term, _) in self.local_terms().items():
            if {r["成分名稱"] for r in rows if r["成分代碼"] == code} != {term}:
                return "name_mismatch"
        if self.marks:
            return check_groups(self, self.marks, rows)
        mark = "EACH 100ML CONTAINS:" if self.basis == "100mL" else "EACH ML CONTAINS:"
        if {r["處方標示"] for r in rows} != {mark}:
            return "basis"
        return self.check_amounts(rows)


class LiquidStop(LiquidSource):
    box_mg_by_code: dict[Code, Amount] | None = None
    section: Literal["1.1", "PDF p.1"]
    reason: Literal[
        "hydration",
        "amount_conflict",
        "spelling",
        "extract_name_conflict",
        "product_name_conflict",
    ]
    differences: dict[str, tuple[str, str]] = Field(min_length=1)
    next_step: str = Field(min_length=1)

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if self.box_mg_by_code is not None:
            panel = self.box_mg_by_code
            if (
                len(rows) != len(panel)
                or {r["成分代碼"] for r in rows} != panel.keys()
                or any(
                    r["處方標示"] != "Each ml contains:"
                    or r["含量單位"] != "MG"
                    or r["含量描述"]
                    or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", r["含量"])
                    or Decimal(r["含量"]) != Decimal(panel[r["成分代碼"]])
                    for r in rows
                )
            ):
                return "package_amount"
        for code, (term, _) in self.differences.items():
            if (
                code.isdigit()
                and self.reason != "amount_conflict"
                and {r["成分名稱"] for r in rows if r["成分代碼"] == code} != {term}
            ):
                return "name_mismatch"
        if self.reason == "amount_conflict" and [
            (r["處方標示"], r["含量"], r["含量單位"])
            for r in rows
            if r["成分代碼"] == EXTRACT_CODE
        ] != [("EACH 25ML CONTAINS:", "2.000000", "MG")]:
            return "changed_row"
        return None if rows_digest(rows) == self.rows_sha256 else "changed_row"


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
        "tw-profile/23",
        "tw-profile/24",
        "tw-profile/25",
        "tw-profile/26",
        "tw-profile/27",
        "tw-profile/29",
        "tw-profile/30",
        "tw-profile/31",
        "tw-profile/32",
        "tw-profile/33",
        "tw-profile/34",
        "tw-profile/35",
        "tw-profile/36",
    ]
    base_sha256: Digest
    exports: list[dict[str, Digest]] = Field(min_length=1)
    permits: dict[
        str,
        LiquidFormula
        | PackFormula
        | DeclaredFormula
        | AluminumFormula
        | ServingFormula
        | ProductNameFormula
        | CoughFormula
        | ExtractFormula
        | ExtractMulti
        | MultiFormula
        | PrintedFormula
        | EmbeddedFormula
        | HtmlFormula
        | HtmlVariants
        | SaltFormula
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
        if self.version == "tw-profile/23" and not isinstance(self, HtmlBatch):
            raise ValueError("Missing HTML stops")
        if self.version == "tw-profile/25" and not isinstance(self, PdfBatch):
            raise ValueError("Missing PDF stops")
        if self.version == "tw-profile/26" and not isinstance(self, MultiBatch):
            raise ValueError("Missing multi-document stops")
        if self.version == "tw-profile/27" and not isinstance(self, ExtractBatch):
            raise ValueError("Missing extract context")
        if self.version == "tw-profile/29" and not isinstance(self, CoughBatch):
            raise ValueError("Missing cough evidence")
        if self.version == "tw-profile/30" and not isinstance(self, ProductNameBatch):
            raise ValueError("Missing product name evidence")
        if self.version == "tw-profile/31" and not isinstance(self, ObservedBatch):
            raise ValueError("Missing observed products")
        if self.version == "tw-profile/32" and not isinstance(self, AluminumBatch):
            raise ValueError("Missing substance references")
        if self.version in ("tw-profile/33", "tw-profile/34") and not isinstance(
            self, PreparationBatch
        ):
            raise ValueError("Missing preparation evidence")
        if self.version == "tw-profile/35" and not isinstance(self, PortionBatch):
            raise ValueError("Missing portion evidence")
        if self.version == "tw-profile/36" and not isinstance(self, LiquidBatch):
            raise ValueError("Missing liquid evidence")
        allowed = {
            "tw-profile/36": (LiquidFormula,),
            "tw-profile/35": (PackFormula,),
            "tw-profile/33": (DeclaredFormula,),
            "tw-profile/34": (DeclaredFormula,),
            "tw-profile/32": (AluminumFormula,),
            "tw-profile/31": (ServingFormula,),
            "tw-profile/30": (ProductNameFormula,),
            "tw-profile/29": (CoughFormula,),
            "tw-profile/27": (ExtractFormula, ExtractMulti),
            "tw-profile/26": (MultiFormula,),
            "tw-profile/11": (Formula,),
            "tw-profile/13": (Formula,),
            "tw-profile/14": (VariantFormula,),
            "tw-profile/16": (Formula, ExtendedFormula, CapsuleVariants),
            "tw-profile/17": (Formula,),
            "tw-profile/18": (PageFormula,),
            "tw-profile/20": (ReconciledFormula,),
            "tw-profile/22": (SaltFormula,),
            "tw-profile/23": (HtmlFormula, HtmlVariants),
            "tw-profile/24": (EmbeddedFormula,),
            "tw-profile/25": (PrintedFormula,),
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


class HtmlBatch(FormulationBatch):
    version: Literal["tw-profile/23"]
    stops: dict[str, HtmlStop] = Field(min_length=1)

    @model_validator(mode="after")
    def separate_outcomes(self) -> HtmlBatch:
        if self.permits.keys() & self.stops.keys() or any(
            not re.fullmatch(r"衛[部署]藥製字第[0-9]{6}號", p) or not stop.valid_link(p)
            for p, stop in self.stops.items()
        ):
            raise ValueError("Invalid or overlapping HTML stops")
        return self


class PdfBatch(FormulationBatch):
    version: Literal["tw-profile/25"]
    stops: dict[str, PdfStop] = Field(min_length=1)

    @model_validator(mode="after")
    def separate_outcomes(self) -> PdfBatch:
        if self.permits.keys() & self.stops.keys() or any(
            not re.fullmatch(r"衛署藥製字第[0-9]{6}號", p) or not stop.valid_link(p)
            for p, stop in self.stops.items()
        ):
            raise ValueError("Invalid or overlapping PDF stops")
        return self


class MultiBatch(FormulationBatch):
    version: Literal["tw-profile/26"]
    stops: dict[str, MultiStop] = Field(min_length=1)

    @model_validator(mode="after")
    def separate_outcomes(self) -> MultiBatch:
        if self.permits.keys() & self.stops.keys() or any(
            not re.fullmatch(r"(?:衛署|內衛)藥製字第[0-9]{6}號", p)
            or not stop.valid_link(p)
            for p, stop in self.stops.items()
        ):
            raise ValueError("Invalid or overlapping multi-document stops")
        return self


class ExtractBatch(FormulationBatch):
    version: Literal["tw-profile/27"]
    context: ExtractContext
    stops: dict[str, ExtractStop] = Field(min_length=1)

    @model_validator(mode="after")
    def separate_outcomes(self) -> ExtractBatch:
        if self.permits.keys() & self.stops.keys() or any(
            not re.fullmatch(r"衛署藥製字第[0-9]{6}號", p) or not stop.valid_link(p)
            for p, stop in self.stops.items()
        ):
            raise ValueError("Invalid or overlapping extract stops")
        return self


class CoughBatch(FormulationBatch):
    version: Literal["tw-profile/29"]
    stops: dict[str, CoughStop | MultiStop] = Field(min_length=1)

    @model_validator(mode="after")
    def separate_outcomes(self) -> CoughBatch:
        if self.permits.keys() & self.stops.keys() or any(
            not re.fullmatch(r"衛署藥製字第[0-9]{6}號", p)
            or not stop.valid_link(p)
            or (
                isinstance(stop, MultiStop)
                and (stop.reason != "repeated_rows" or len(stop.documents) != 3)
            )
            for p, stop in self.stops.items()
        ):
            raise ValueError("Invalid or overlapping cough stops")
        return self


class ProductNameBatch(FormulationBatch):
    version: Literal["tw-profile/30"]
    stops: dict[str, ProductNameStop] = Field(min_length=1)

    @model_validator(mode="after")
    def separate_outcomes(self) -> ProductNameBatch:
        if self.permits.keys() & self.stops.keys() or any(
            not re.fullmatch(r"(?:衛[部署]|內衛)藥製字第[0-9]{6}號", p)
            or not stop.valid_link(p)
            for p, stop in self.stops.items()
        ):
            raise ValueError("Invalid or overlapping product name stops")
        return self


class ObservedBatch(FormulationBatch):
    version: Literal["tw-profile/31"]
    stops: dict[str, ObservedStop] = Field(min_length=1)

    @model_validator(mode="after")
    def separate_outcomes(self) -> ObservedBatch:
        if self.permits.keys() & self.stops.keys() or any(
            not re.fullmatch(r"(?:衛[部署]|內衛)藥製字第[0-9]{6}號", p)
            or not stop.valid_link(p)
            for p, stop in self.stops.items()
        ):
            raise ValueError("Invalid or overlapping observed stops")
        return self


class AluminumBatch(FormulationBatch):
    version: Literal["tw-profile/32"]
    references: dict[str, RegistryObservation]

    @model_validator(mode="after")
    def verify_references(self) -> AluminumBatch:
        if set(self.permits) != {
            "衛署藥製字第" + k + "號" for k in ALUMINUM_LABELS
        } or not valid_aluminum_sources(self.references):
            raise ValueError("Unverified substance references or permits")
        return self


class PreparationBatch(FormulationBatch):
    version: Literal["tw-profile/33", "tw-profile/34"]
    stops: dict[str, PreparationStop | DeclarationStop] = Field(min_length=1)

    @model_validator(mode="after")
    def verify_preparations(self) -> PreparationBatch:
        if self.permits.keys() & self.stops.keys() or any(
            not s.valid_link(p) for p, s in self.stops.items()
        ):
            raise ValueError("Invalid or overlapping preparation stop")
        if (
            rows_digest([self.model_dump(mode="json")])
            != {
                "tw-profile/33": "b47f6a09430fab913d5c5fdc711e10b34191832a995e6d9491f81bc42a431f62",
                "tw-profile/34": "534d81a03378ff60d76b51f4a0e83e56ed16798d104b91189d092c23ffe3271e",
            }[self.version]
        ):
            raise ValueError("Unverified preparation evidence")
        return self


class PortionBatch(FormulationBatch):
    version: Literal["tw-profile/35"]
    portions: dict[str, TimedLabel]

    @model_validator(mode="after")
    def verify_units(self) -> PortionBatch:
        if (
            rows_digest([self.model_dump(mode="json")])
            != "4344f70cbbdc85977385d4e7d712eda8f0ba390c2e8db6bed375af975db4f120"
        ):
            raise ValueError("Unverified pack or column evidence")
        return self


class LiquidBatch(FormulationBatch):
    version: Literal["tw-profile/36"]
    stops: dict[str, LiquidStop]

    @model_validator(mode="after")
    def verify_liquids(self) -> LiquidBatch:
        if (
            self.permits.keys() & self.stops.keys()
            or any(not s.valid_link(p) for p, s in self.stops.items())
            or rows_digest([self.model_dump(mode="json")])
            != "c1de0cdc97ae8228f8e97cc4133cdfa00d920d50790789065413e1bf75dd165f"
        ):
            raise ValueError("Unverified liquid evidence")
        return self


BatchWithStops = (
    LiquidBatch
    | PreparationBatch
    | ObservedBatch
    | ProductNameBatch
    | (CoughBatch | ExtractBatch | PageBatch | HtmlBatch | PdfBatch | MultiBatch)
)
