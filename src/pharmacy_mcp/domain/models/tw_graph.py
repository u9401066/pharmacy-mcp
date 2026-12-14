"""Snapshot relations. A notice is evidence about a permit, not its current status."""

from __future__ import annotations

import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class GraphFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system: Literal[
        "permit",
        "ingredient_code",
        "atc",
        "name",
        "ingredient",
        "applicant_ubn",
        "applicant",
        "manufacturer",
    ] = "permit"
    scope: Literal["all", "listed"] = "all"
    cursor: str | None = Field(default=None, max_length=150)


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def supply_signal(notice: str) -> str:
    """Triage relevant source text for review, including negations and plans."""
    if any(word in notice for word in ("停產", "停止製造", "停止生產")):
        return "review_production_mention"
    if any(word in notice for word in ("停供", "停止供應", "停止進口", "停止輸入")):
        return "review_supply_mention"
    return "review_notice"
