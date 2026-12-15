"""Snapshot-bound Taiwan export metadata and document observations."""

import hashlib
import json
from typing import Any

from pharmacy_mcp.domain.models.tw_formulation import rows_digest
from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

FIELDS_SHA256 = "b9e17cd08350e74e533c71896890565c87b0e8698e50fe77a2dfaf07d8c42eef"


def load_fields(info: dict[str, Any]) -> dict[str, Any] | None:
    """Return a fresh copy per request. A later or retained export needs new review."""
    raw = read_batch("tw_fields_20261215.json")
    if hashlib.sha256(raw).hexdigest() != FIELDS_SHA256:
        raise ValueError("Changed TFDA observations")
    data: dict[str, Any] = json.loads(raw)
    if (
        info["snapshot"] != data["snapshot"]
        or any("retained_from" in s for s in info["sources"])
        or [(s["id"], s["sha256"]) for s in info["sources"]]
        != [(s["id"], s["csv_sha256"]) for s in data["exports"]]
    ):
        return None
    return data


def field_evidence(
    catalog: dict[str, Any], product: dict[str, Any], record: dict[str, Any]
) -> dict[str, Any] | None:
    """Do not transfer fields between permits, formulation stops or table versions."""
    row = catalog["permits"].get(product["permit"])
    if not row:
        return None
    gaps = [
        {"row": e["row"], **e["attributes"]}
        for e in record["edges"]
        if e["source"] == 43
        and (not e["attributes"]["含量"] or not e["attributes"]["含量單位"])
    ]
    label = product.get("label_precautions", {})
    table = product.get("prescription_table")
    if (
        product["permit"] != record["permit"]
        or row["permit"] != record["permit"]
        or row["stop"] != product.get("formulation_stop")
        or not table
        or rows_digest([table]) != row["registry_table_sha256"]
        or label.get("url") != row["electronic"]["url"]
        or label.get("captures") != row["electronic"]["captures"]
        or row["registry_gaps"] != gaps
    ):
        return None
    return {**row, "sha256": FIELDS_SHA256}
