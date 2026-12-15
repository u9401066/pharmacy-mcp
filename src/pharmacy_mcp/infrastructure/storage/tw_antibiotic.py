"""Frozen name and ATC evidence shared by graph queries and the catalog adapter."""

import json
import re
from datetime import date, datetime
from hashlib import sha256
from typing import Any

from pharmacy_mcp.domain.models.tw_graph import normalize
from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

COMBINATIONS = {
    "aztreonam-avibactam": ["aztreonam", "avibactam"],
    "imipenem/cilastatin/relebactam": ["imipenem", "cilastatin", "relebactam"],
    "meropenem-vaborbactam": ["meropenem", "vaborbactam"],
    "sulbactam-durlobactam": ["sulbactam", "durlobactam"],
}


def merge_names(base: bytes, delta: bytes) -> dict[str, Any]:
    old = json.loads(base)
    return extend_names(old, delta, "tw-antibiotic-names/2", base)


def extend_names(
    old: dict[str, Any], delta: bytes, schema: str, base: bytes
) -> dict[str, Any]:
    batch = json.loads(delta)
    if (
        batch["base_sha256"] != sha256(base).hexdigest()
        or batch["tfda43_sha256"] != old["source"]["sha256"]
        or batch["jurisdiction"] != "TW"
        or batch["schema"] != schema
        or batch["url"] != "https://data.fda.gov.tw/data/opendata/export/43/csv"
        or not datetime.fromisoformat(batch["observed_at"]).tzinfo
        or batch["effective_on"] is not None
        or not batch["terms"]
        or old["terms"].keys() & batch["terms"].keys()
    ):
        raise ValueError("Conflicting antibiotic vocabulary")
    for code, (spelling, name) in batch["terms"].items():
        if (
            not re.fullmatch("[0-9]{10}", code)
            or not spelling.strip()
            or not re.fullmatch("[a-z]+(?: [a-z]+){0,2}", name)
        ):
            raise ValueError("Invalid antibiotic form")
    return {
        "terms": {**old["terms"], **batch["terms"]},
        "source": old["source"],
        "schema": batch["schema"],
        "sha256": sha256(base + delta).hexdigest(),
        "delta_sha256": sha256(delta).hexdigest(),
    }


def vocabulary() -> dict[str, Any]:
    base = read_batch("tw_antibiotic_names.json")
    previous = read_batch("tw_antibiotic_names_20261214.json")
    old = merge_names(base, previous)
    return extend_names(
        old,
        read_batch("tw_antibiotic_names_20261215.json"),
        "tw-antibiotic-names/3",
        base + previous,
    )


class UnknownAntibiotic(ValueError):
    """No curated entry for this name. Distinct from corrupt evidence."""


def atc_digest() -> str:
    return sha256(read_batch("antibiotic_atc.json")).hexdigest()


def reference(name: str) -> dict[str, Any]:
    raw = read_batch("antibiotic_atc.json")
    doc = json.loads(raw)
    name = normalize(name)
    if name == "colistimethate sodium (cms)":
        name = "colistimethate sodium"
    if name not in doc["entries"]:
        raise UnknownAntibiotic("No curated antibiotic classification")
    row = doc["entries"][name]
    code = row["code"]
    if (
        not re.fullmatch("[A-Z][0-9]{2}[A-Z]{2}[0-9]{2}", code)
        or row["url"]
        != "https://atcddd.fhi.no/atc_ddd_index/?code=" + code + "&showdescription=no"
        or row["scope"] not in {"class_screen", "name_screen", "related_only"}
        or not re.fullmatch("[0-9a-f]{64}", row["sha256"])
        or date.fromisoformat(row["updated_on"])
        > datetime.fromisoformat(row["observed_at"]).date()
        or row["effective_on"] is not None
    ):
        raise ValueError("Invalid ATC locator")
    return {
        **row,
        "query_name": name,
        "jurisdiction": doc["jurisdiction"],
        "source": doc["source"],
        "index_sha256": sha256(raw).hexdigest(),
    }
