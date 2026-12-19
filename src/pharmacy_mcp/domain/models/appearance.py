"""Conservative retrieval of public Taiwan appearance records. Never identify a pill."""

import re
import unicodedata
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pharmacy_mcp.domain.models.tw_core import valid_code

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Mark = Annotated[
    str, Field(min_length=1, max_length=64, pattern=r"^[^;\x00-\x1f\x7f]+$")
]
FIELDS = ("標註一", "標註二", "形狀", "顏色", "刻痕", "外觀尺寸", "外觀圖檔連結")
MAX_DISTANCE = 4


def title_strength(name: str) -> tuple[str, Decimal] | None:
    """Only a single literal mg expression. Do not infer strengths from salt conversions."""
    text = "".join(unicodedata.normalize("NFKC", name).lower().split())
    hits = re.findall(r"[0-9]+(?:\.[0-9]+)?(?:毫克|mg)", text)
    if len(hits) != 1 or any(c in text for c in "/+%"):
        return None
    return text.replace(hits[0], ""), Decimal(hits[0][:-2])


def tablet_mg(
    labels: set[tuple[str, str]], formulas: list[dict[str, str]]
) -> tuple[str, Decimal] | None:
    if len(labels) != 1 or len(formulas) != 1:
        return None
    name, form = next(iter(labels))
    ref = formulas[0]
    if (
        "錠" not in form
        or not ref.get("成分代碼", "").strip()
        or ref.get("含量單位") != "MG"
    ):
        return None
    try:
        value = Decimal(ref.get("含量", ""))
    except (TypeError, InvalidOperation):
        return None
    stated = title_strength(name)
    if stated and value.is_finite() and value > 0 and value == stated[1]:
        return ref["成分代碼"], value
    return None


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Signature(Strict):
    version: Literal["rgb8-v1"]
    sha256: Digest
    grid: str = Field(pattern=r"^[0-9a-f]{384}$")

    @model_validator(mode="after")
    def contrast(self) -> Self:
        rgb = bytes.fromhex(self.grid)
        if all(max(rgb[c::3]) - min(rgb[c::3]) < 12 for c in range(3)):
            raise ValueError("Insufficient image contrast.")
        return self

    def distance(self, other: Self) -> int:
        # Absolute differences in 64 RGB cells, in 8-bit channel units. No probability.
        return sum(
            abs(a - b)
            for a, b in zip(
                bytes.fromhex(self.grid), bytes.fromhex(other.grid), strict=True
            )
        )


class Appearance(Strict):
    imprint: Mark | None = None
    reverse: Mark | None = None
    shape: Mark | None = None
    color: Mark | None = None
    photo: Signature | None = None

    @model_validator(mode="after")
    def require_anchor(self) -> Self:
        if not self.imprint and (self.reverse or not self.photo):
            raise ValueError("Supply a literal imprint or a local photo signature.")
        for field in self.model_fields_set:
            value = getattr(self, field)
            if value is None or (
                isinstance(value, str)
                and (
                    value != value.strip()
                    or "://" in value
                    or value.startswith(("/", "\\"))
                )
            ):
                raise ValueError("Use exact public markings.")
        return self

    def matches(self, attrs: dict[str, str]) -> bool:
        marks = (attrs["標註一"], attrs["標註二"])
        if self.imprint and self.imprint not in marks:
            return False
        if self.reverse and (self.imprint, self.reverse) not in (marks, marks[::-1]):
            return False
        return (not self.shape or self.shape == attrs["形狀"]) and (
            not self.color or self.color in attrs["顏色"].split(";;;")
        )


def single(attrs: dict[str, str]) -> bool:
    return all(isinstance(attrs.get(k), str) and ";" not in attrs[k] for k in FIELDS)


def aligned(attrs: dict[str, str]) -> dict[str, str] | None:
    """Accept exactly two byte-identical color tokens only when every other field is scalar."""
    if single(attrs):
        return attrs
    color = attrs.get("顏色")
    if not isinstance(color, str):
        return None
    parts = color.split(";;;")
    if (
        len(parts) != 2
        or parts[0] != parts[1]
        or not parts[0].strip()
        or parts[0] != parts[0].strip()
    ):
        return None
    result = {**attrs, "顏色": parts[0]}
    return result if single(result) else None


def visual_key(attrs: dict[str, str]) -> tuple[str, ...]:
    """Keep both sides exchangeable. Missing values are never wildcards."""
    return (
        *sorted((attrs["標註一"], attrs["標註二"])),
        attrs["形狀"],
        attrs["顏色"],
        attrs["刻痕"],
        attrs["外觀尺寸"],
    )


def public_url(attrs: dict[str, str]) -> str | None:
    url = attrs["外觀圖檔連結"]
    if re.fullmatch(
        r"https://mcp\.fda\.gov\.tw/insert/shapeImg/[a-f0-9-]{36}(?:_img_[0-9]+)?\?c=o",
        url,
    ):
        return url
    return None


INVARIANT_FIELDS = ("形狀", "刻痕", "外觀尺寸", "標註一", "標註二")


def link_list(attrs: dict[str, str]) -> tuple[str, ...]:
    """Return only complete TFDA URL lists, with no implied order or view."""
    value = attrs.get("外觀圖檔連結", "")
    if not value:
        return ()
    urls = value.split(";;;")
    if (
        len(urls) > 16
        or len(set(urls)) != len(urls)
        or not all(public_url({"外觀圖檔連結": url}) for url in urls)
    ):
        return ()
    return tuple(urls)


def listed_appearance(raw: dict[str, str]) -> dict[str, str] | None:
    """Only row-level observations. Never zip colors, links or markings by position."""
    legacy = aligned(raw)
    if legacy is not None:
        return legacy
    if not all(isinstance(raw.get(k), str) for k in FIELDS):
        return None
    if raw["外觀圖檔連結"] and not link_list(raw):
        return None
    result = raw.copy()
    for k in (*INVARIANT_FIELDS, "顏色"):
        tokens = raw[k].split(";;;")
        if len(tokens) > 16 or any(";" in v or v.strip() != v for v in tokens):
            return None
        values = sorted(set(tokens))
        if len(values) > 1 and (k != "顏色" or "" in values):
            return None
        result[k] = ";;;".join(values)
    return result


def row_details(raw: dict[str, str], attrs: dict[str, str]) -> dict[str, object]:
    """Expose unassigned evidence without suggesting a particular colored side."""
    urls = link_list(raw)
    details: dict[str, object] = {}
    if len(urls) > 1:
        details.update(source_links=list(urls[:3]), source_link_count=len(urls))
    if ";" in raw["顏色"]:
        details["color_as_listed"] = raw["顏色"]
    if ";" in attrs["顏色"]:
        details.update(color=None, listed_colors=attrs["顏色"].split(";;;"))
    repeated = {k: raw[k] for k in INVARIANT_FIELDS if ";" in raw[k]}
    if repeated:
        details["repeated_as_listed"] = repeated
    if aligned(raw) is None:
        details["association"] = "row_only"
    return details


class PhotoRecord(Strict):
    row: int = Field(gt=0)
    permit: Mark
    sha256: Digest
    source: Literal["tfda42", "original"]
    observed: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    attribution: Mark
    locator: str = Field(min_length=1, max_length=200)
    license: Literal["unverified", "private", "CC0-1.0", "CC-BY-4.0"]
    view: Literal["source", "front", "back", "both"]

    @model_validator(mode="after")
    def provenance(self) -> Self:
        from datetime import date

        date.fromisoformat(self.observed)
        # TFDA 37 also lists R-prefixed permits. This archive key is checked against
        # the source row during ingestion and grants no TW Core export eligibility.
        if not valid_code("fda", self.permit) and not re.fullmatch(
            r"衛[署部]藥[製輸]字第R[0-9]{5}號", self.permit
        ):
            raise ValueError("A complete permit is required.")
        if self.source == "tfda42":
            if self.license != "unverified" or self.view != "source":
                raise ValueError("Linked third-party photos are local only.")
        elif (
            self.view == "source"
            or self.license == "unverified"
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", self.locator)
        ):
            raise ValueError("Provide a capture ID and declared rights.")
        return self
