"""Pinned TFDA section 1.1 observations for specific per-vial presentations."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Positive = Annotated[int, Field(strict=True, gt=0)]
VialAmounts = dict[str, Positive]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class VialDocument(Strict):
    jurisdiction: Literal["TW"]
    effective_on: None
    observed_at: AwareDatetime
    url: str
    section: Literal["1.1"]
    sha256: Digest


class Presentation(Strict):
    rows: dict[str, Positive]
    mg: VialAmounts


class VialEvidence(Strict):
    atc: str = Field(pattern=r"^[A-Z][0-9]{2}[A-Z]{2}[0-9]{2}$")
    rows_sha256: Digest
    document: VialDocument
    groups: list[Presentation] = Field(min_length=2)

    @model_validator(mode="after")
    def unique(self) -> VialEvidence:
        keys = self.groups[0].mg.keys()
        rows = [n for group in self.groups for n in group.rows.values()]
        if (
            not keys
            or len(keys) > 4
            or any(
                group.rows.keys() != keys or group.mg.keys() != keys
                for group in self.groups
            )
            or len({tuple(sorted(group.mg.items())) for group in self.groups})
            != len(self.groups)
            or len(set(rows)) != len(rows)
        ):
            raise ValueError("Ambiguous vial evidence")
        return self


class VialCatalog(Strict):
    schema_id: Literal["tw-vials/1"]
    exports: dict[str, Digest]
    permits: dict[str, VialEvidence] = Field(min_length=1)

    @model_validator(mode="after")
    def locators(self) -> VialCatalog:
        if self.exports.keys() != {"39", "41", "43"} or any(
            not re.fullmatch(r"(?:衛[部署]|內衛)藥[製輸]字第[0-9]{6}號", permit)
            or entry.document.url != "https://mcp.fda.gov.tw/exportpdf/" + permit
            for permit, entry in self.permits.items()
        ):
            raise ValueError("Invalid vial source")
        return self

    def check(
        self,
        record: dict[str, Any],
        atc: str,
        wanted: VialAmounts,
        terms: dict[str, list[str]],
    ) -> dict[str, Any]:
        """Reconcile every row, even those of strengths the caller did not request."""
        evidence = self.permits.get(record["permit"])
        if not evidence:
            return {"status": "stop", "reason": "no_vial_evidence"}
        edges = record["edges"]
        links = [e["attributes"]["insert_urls"] for e in edges if e["source"] == 39]
        primary = [
            e["attributes"]["代碼"]
            for e in edges
            if e["source"] == 41 and e["attributes"]["主或次項"] == "主"
        ]
        rows = [(e["row"], e["attributes"]) for e in edges if e["source"] == 43]
        raw = json.dumps(
            rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
        by_id = dict(rows)
        if (
            record["edges_truncated"]
            or links != [[evidence.document.url]]
            or primary != [evidence.atc]
            or evidence.atc.casefold() != atc.casefold()
            or hashlib.sha256(raw).hexdigest() != evidence.rows_sha256
            or len(rows) != len(by_id)
            or by_id.keys()
            != {n for group in evidence.groups for n in group.rows.values()}
        ):
            return {"status": "stop", "reason": "vial_source_conflict"}
        match = None
        for group in evidence.groups:
            for key, n in group.rows.items():
                row = by_id[n]
                factor = {"GM": 1000, "MG": 1}.get(row["含量單位"])
                if (
                    terms.get(row["成分代碼"]) != [row["成分名稱"], key]
                    or not factor
                    or not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,9})?", row["含量"])
                    or Decimal(row["含量"]) * factor != group.mg[key]
                ):
                    return {"status": "stop", "reason": "vial_component_conflict"}
            if group.mg == wanted:
                match = group
        if not match:
            return {"status": "stop", "reason": "no_exact_strength"}
        return {
            "status": "label_strength_match",
            "rows": match.rows,
            "active_mg_per_vial": match.mg,
            "document": evidence.document.model_dump(mode="json"),
        }
