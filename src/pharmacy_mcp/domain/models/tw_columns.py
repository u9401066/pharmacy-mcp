"""Compare printed day/night columns while registration remains unresolved."""

from typing import Any, Literal

from pharmacy_mcp.domain.models.tw_experimental import ExperimentalBinding, Strict
from pharmacy_mcp.domain.models.tw_formulation import (
    Code,
    Digest,
    RegistryObservation,
    TimedLabel,
    rows_digest,
)
from pharmacy_mcp.domain.models.tw_mixture import CheckedPanel


class ColumnDocument(CheckedPanel):
    repeat_sha256: Digest


class SaltContext(Strict):
    salt_unii: str
    salt: str
    moiety_unii: str
    moiety: str
    product_unii: None
    equivalent_mg: None
    registry: tuple[RegistryObservation, RegistryObservation]


class ColumnCheck(Strict):
    jurisdiction: Literal["TW"]
    review: Literal["unreviewed"]
    effective_on: None
    scope: Literal["printed_columns_only"]
    stop: Literal["pack_precision", "salt_equivalence", "blank_and_dash"]
    finding: str
    next_step: str
    documents: list[ColumnDocument]
    lifecycle_by_export: dict[Digest, Digest]
    identity_code: Code | None
    identity: SaltContext | None
    experimental: ExperimentalBinding | None

    def bound(self, timed: TimedLabel) -> bool:
        inserts = [d for d in self.documents if d.role == "insert"]
        return (
            not timed.marks
            and not timed.prior_sha256
            and len(inserts) == len(timed.documents)
            and all(d.observed_at < d.rechecked_at for d in self.documents)
            and all(
                d.url == old.url
                and d.locator == old.section
                and (
                    old.active_sha256 is not None
                    or d.document_sha256
                    == d.repeat_sha256
                    == old.latest.document_sha256
                )
                for d, old in zip(inserts, timed.documents, strict=True)
            )
        )

    def matches(self, record: dict[str, Any]) -> bool:
        anchors = [
            {"source": e["source"], "attributes": e["attributes"]}
            for e in record["edges"]
            if e["source"] in (36, 37)
        ]
        return self.lifecycle_by_export.get(
            record["formula_exports"]["37"]
        ) == rows_digest(anchors) and [
            e["attributes"].get("box_urls")
            for e in record["edges"]
            if e["source"] == 39
        ] == [[d.url for d in self.documents if d.role != "insert"]]

    def describe(self, timed: TimedLabel) -> dict[str, Any]:
        # Missing values remain absent. A dash is not a zero-mass row.
        day, night = timed.day_mg, timed.night_mg
        return {
            **self.model_dump(mode="json"),
            "basis": timed.basis,
            "common_mg": {k: v for k, v in day.items() if night.get(k) == v},
            "day_only_mg": {k: v for k, v in day.items() if k not in night},
            "night_only_mg": {k: v for k, v in night.items() if k not in day},
            "different_mg": {
                k: {"day": v, "night": night[k]}
                for k, v in day.items()
                if k in night and night[k] != v
            },
        }
