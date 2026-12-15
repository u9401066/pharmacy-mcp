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


REGISTRATION_SHA256 = "9c65b10c2d6e350f6d186c880519cf0f0b07f3dfd058466068a86988fa9a1219"


def registration_evidence(
    snapshot: str, record: dict[str, Any]
) -> dict[str, Any] | None:
    """Bind the registration-only reading to the exact permit and all observed rows."""
    if record["edges_truncated"] or any(e["source"] == 39 for e in record["edges"]):
        return None
    raw = read_batch("tw_registration_20261215.json")
    if hashlib.sha256(raw).hexdigest() != REGISTRATION_SHA256:
        raise ValueError("Changed registration evidence")
    data = json.loads(raw)
    row = data["permits"].get(record["permit"])
    if not row or data["snapshot"] != snapshot:
        return None
    edges = [
        {k: e[k] for k in ("source", "row", "attributes")}
        for e in record["edges"]
        if e["source"] in (36, 37, 43)
    ]
    if rows_digest(edges) != row["binding"]:
        return None
    return {
        "schema": data["schema"],
        "sha256": REGISTRATION_SHA256,
        "scope": "registry_names_only",
        "jurisdiction": "TW",
        "review": "unreviewed",
        "effective_on": None,
        "name_check": "same_names_with_multiplicity_36_37_43",
        "history_basis": "舊證字號與通關簽審文件編號中間八碼的唯一匹配，僅供查核。",
        "limitation": "缺 TFDA 39 列。登記名單相符不能確認藥理映射。舊證候選不能補作本證仿單、證明配方沿用或判定供應及停產。",
        "next_step": "取得本證核定仿單、變更依據與適用日期，逐列核對成分、規格及劑型。",
        **row,
    }


PACKAGE_SHA256 = "b39e4bf132d16e9436d547995e49f01c42f76cb202b6351d9bb0955717098f8c"


def package_conflict(
    snapshot: str, product: dict[str, Any], record: dict[str, Any]
) -> dict[str, Any] | None:
    """Only compare the observed insert and all its packaging on the matching export."""
    page = product.get("page_stop")
    if (
        not page
        or product.get("follow_up", {}).get("status") != "stop"
        or record["edges_truncated"]
        or product["permit"] != record["permit"]
        or product["mapping"] not in ("incomplete", "ambiguous")
    ):
        return None
    raw = read_batch("tw_package_conflicts_20261215.json")
    if hashlib.sha256(raw).hexdigest() != PACKAGE_SHA256:
        raise ValueError("Changed packaging evidence")
    data = json.loads(raw)
    row = data["permits"].get(record["permit"])
    if not row or data["snapshot"] != snapshot:
        return None
    insert, *boxes = row["documents"]
    links = [e["attributes"] for e in record["edges"] if e["source"] == 39]
    registry = [
        {k: e[k] for k in ("row", "source", "attributes")}
        for e in record["edges"]
        if e["source"] == 43 and e["row"] == row["registry"]["row"]
    ]
    if (
        row["permit"] != record["permit"]
        or registry != [row["registry"]]
        or row["reason"] != page["reason"]
        or row["reason"] != product.get("formulation_stop")
        or row["rows_sha256"] != page["rows_sha256"]
        or insert["url"] != page["url"]
        or insert["sha256"] != page["document_sha256"]
        or page.get("latest_sha256", insert["sha256"]) != insert["sha256"]
        or [insert["url"]] != [url for link in links for url in link["insert_urls"]]
        or [d["url"] for d in boxes]
        != [url for link in links for url in link["box_urls"]]
    ):
        return None
    return {"schema": data["schema"], "sha256": PACKAGE_SHA256, **row}
