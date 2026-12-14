"""Batch-scoped checks on products with one or more newly curated ingredients."""

import json
from hashlib import sha256
from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator

from pharmacy_mcp.domain.models.tw_formulation import Digest, rows_digest

# Canonical output of tw_small_products.py for the frozen 23-permit cohort.
CHECKS_SHA256 = "05b5f72c496eed157f377ce0f7f4e08568f7848f96776ae3cf1a3860b5d8f5b9"


class ProductChecks(BaseModel):
    model_config = ConfigDict(extra="forbid")
    exports: list[dict[str, Digest]]
    permits: dict[str, dict[str, Any]]

    @model_validator(mode="after")
    def pinned(self) -> "ProductChecks":
        raw = json.dumps(
            self.model_dump(), sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
        if sha256(raw).hexdigest() != CHECKS_SHA256:
            raise ValueError("Unverified product evidence")
        return self

    def conflict(self, record: dict[str, Any]) -> str | None:
        entry = self.permits[record["permit"]]
        exports = record.get("formula_exports")
        if exports not in self.exports:
            return "source_version"
        edges = record["edges"]
        rows = [e["attributes"] for e in edges if e["source"] == 43]
        if rows_digest(rows) != entry["rows_sha256"][self.exports.index(exports)]:
            return "changed_row"
        if (
            record["edges_truncated"]
            or [e["attributes"]["劑型"] for e in edges if e["source"] == 37]
            != [entry["form"]]
            or [
                u
                for e in edges
                if e["source"] == 39
                for u in e["attributes"]["insert_urls"]
            ]
            != entry["links"]
        ):
            return "source_or_form"
        indexed = entry.get("indexed", entry.get("latest"))
        if record["facts_truncated"] or any(
            f["origin"] == "label"
            and (
                not indexed
                or f.get("document_sha256") != indexed["document_sha256"]
                or f.get("url") not in entry["links"]
            )
            for f in record["facts"]
        ):
            return "label_version"
        return None
