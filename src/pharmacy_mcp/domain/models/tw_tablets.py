"""Permit-specific tablet observations. Never fill an empty TFDA 43 basis."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field, model_validator

from pharmacy_mcp.domain.models.tw_vials import Digest, Document, Positive, Strict


def tablet_rows(record: dict[str, Any]) -> str:
    rows = [
        (e["source"], e["row"], e["attributes"])
        for e in record["edges"]
        if e["source"] in (37, 39, 41, 43)
    ]
    return hashlib.sha256(
        json.dumps(
            rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


class TabletSource(Document):
    section: Literal["1.1", "p.1"]
    kind: Literal["label", "package", "historical_label"]
    active_mg: Positive


class Tablet(Strict):
    ingredient: str
    atc: str = Field(pattern=r"^[A-Z][0-9]{2}[A-Z]{2}[0-9]{2}$")
    form: Literal["錠劑", "膜衣錠"]
    registered_name: str
    registered_mg: str = Field(pattern=r"^[0-9]+(?:\.[0-9]+)?$")
    ingredient_row: Positive
    active_mg: Positive
    basis: Literal["per_tablet"]
    label_strengths_mg: list[Positive]
    section_sha256: Digest
    rows_sha256: Digest
    sources: list[TabletSource]
    review: Literal["unreviewed"]

    @model_validator(mode="after")
    def distinct_sources(self) -> Tablet:
        labels = [s for s in self.sources if s.kind == "label"]
        if (
            self.label_strengths_mg.count(self.active_mg) != 1
            or len(labels) != 2
            or labels[0].observed_at >= labels[1].observed_at
            or not any(s.kind == "package" for s in self.sources)
            or any(
                s.active_mg != self.active_mg
                or (s.section == "1.1") != (s.kind == "label")
                for s in self.sources
            )
        ):
            raise ValueError("Inconsistent tablet declarations")
        return self


class TabletCatalog(Strict):
    schema_id: Literal["tw-tablet/1"]
    exports: dict[str, Digest]
    permits: dict[str, Tablet] = Field(min_length=1)

    @model_validator(mode="after")
    def check_links(self) -> TabletCatalog:
        if self.exports.keys() != {"37", "39", "41", "43"}:
            raise ValueError("Missing tablet export")
        for permit, entry in self.permits.items():
            if not re.fullmatch(r"衛[署部]藥輸字第[0-9]{6}號", permit):
                raise ValueError("Invalid permit")
            for doc in entry.sources:
                if doc.kind == "label":
                    if doc.url != "https://mcp.fda.gov.tw/exportpdf/" + permit:
                        raise ValueError("Different label permit")
                else:
                    path = (
                        "pdfcasefile/i_"
                        if doc.kind == "historical_label"
                        else "lablefiles/"
                    )
                    suffix = (
                        "" if doc.kind == "historical_label" else r"(?:_[0-9]+)?\?c=2"
                    )
                    if not re.fullmatch(
                        r"https://mcp\.fda\.gov\.tw/insert/"
                        + path
                        + r"[a-f0-9-]{36}"
                        + suffix,
                        doc.url,
                    ):
                        raise ValueError("Invalid tablet source")
        return self

    def observe(
        self, record: dict[str, Any], sources: list[dict[str, Any]]
    ) -> dict[str, Any]:
        entry = self.permits[record["permit"]]
        relevant = [s for s in sources if str(s["id"]) in self.exports]
        if (
            len(relevant) != len(self.exports)
            or any("retained_from" in s for s in relevant)
            or {str(s["id"]): s["sha256"] for s in relevant} != self.exports
        ):
            return {"status": "stop", "reason": "tablet_export_changed"}
        if record["edges_truncated"] or tablet_rows(record) != entry.rows_sha256:
            return {"status": "stop", "reason": "tablet_rows_changed"}

        def attrs(key: int) -> list[dict[str, Any]]:
            return [e["attributes"] for e in record["edges"] if e["source"] == key]

        links = attrs(39)
        rows = [e for e in record["edges"] if e["source"] == 43]
        if (
            len(links) != 1
            or len(rows) != 1
            or rows[0]["row"] != entry.ingredient_row
            or {e["劑型"] for e in attrs(37)} != {entry.form}
            or [e["代碼"] for e in attrs(41) if e["主或次項"] == "主"] != [entry.atc]
            or links[0]["insert_urls"]
            != ["https://mcp.fda.gov.tw/exportpdf/" + record["permit"]]
            or [s.url for s in entry.sources if s.kind == "package"]
            != links[0]["box_urls"]
        ):
            return {"status": "stop", "reason": "tablet_identification_conflict"}
        row = rows[0]["attributes"]
        if (
            row["成分名稱"] != entry.registered_name
            or row["含量單位"] != "MG"
            or row["含量"] != entry.registered_mg
            or (
                Decimal(entry.registered_mg) != entry.active_mg
                and not re.fullmatch(
                    r"\(equivalent to "
                    + re.escape(entry.ingredient)
                    + r"[.… ]+"
                    + str(entry.active_mg)
                    + r" MG ?\)",
                    row["含量描述"],
                    re.I,
                )
            )
        ):
            return {"status": "stop", "reason": "tablet_amount_conflict"}
        return {
            "status": "label_observation",
            "registry_basis": row["處方標示"] or None,
            **entry.model_dump(mode="json"),
        }
