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


def label_rows(record: dict[str, Any], code: str, url: str) -> dict[str, Any]:
    permit = record["permit"]
    rows = [e for e in record["edges"] if e["source"] in (36, 37, 39, 41, 43)]

    def pick(s: int) -> list[dict[str, Any]]:
        return [e["attributes"] for e in rows if e["source"] == s]

    if (
        record["edges_truncated"]
        or [x["代碼"] for x in pick(41) if x["主或次項"] == "主"] != [code]
        or [x["insert_urls"] for x in pick(39)] != [[url]]
        or not pick(36)
        or len(pick(43)) != 1
    ):
        raise ValueError("Check label and permit")
    (state,) = {(x["註銷狀態"], x["註銷日期"], x["註銷理由"]) for x in pick(36)}
    return {
        "permit": permit,
        "registered": pick(43)[0]["成分名稱"],
        "form": pick(36)[0]["劑型"],
        "listed": bool(pick(37)),
        "cancellation_on": state[1] or None,
        "cancellation_reason": state[2] or None,
        "rows": {
            str(s): [e["row"] for e in rows if e["source"] == s]
            for s in (36, 37, 39, 41, 43)
        },
        "rows_sha256": sha256(
            json.dumps(rows, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest(),
    }


FOLLOWUP_DIGEST = "a71ca1b382f2542ed2f4efad8d57d72dfe90725d569f5121be50657c0eeb2fd3"


def followup_batch() -> dict[str, Any]:
    raw = read_batch("tw_antibiotic_followup_20261215.json")
    if sha256(raw).hexdigest() != FOLLOWUP_DIGEST:
        raise ValueError("Changed antibiotic follow-up")
    batch: dict[str, Any] = json.loads(raw)
    return batch


def matching_review(
    info: dict[str, Any], system: str, key: str, expected: list[str] | None, scope: str
) -> dict[str, Any] | None:
    """Keep historical label observations apart from listed composition matches."""
    if system not in ("permit", "antibiotic") and (system != "atc" or not expected):
        return None
    batch = followup_batch()
    if batch["snapshot"] != info["snapshot"] or batch["exports"] != {
        str(s["id"]): s["sha256"]
        for s in info["sources"]
        if str(s["id"]) in batch["exports"] and "retained_from" not in s
    }:
        return None
    for name, entry in batch["entries"].items():
        route = entry["query"]
        labels = entry["labels"]
        by_name = (
            system == "antibiotic"
            and scope == "listed"
            and key == name
            and expected is None
            and route["system"] == "atc"
        )
        if system == "permit":
            labels = [
                x
                for x in labels
                if x["registry"]["permit"] == key
                and (scope == "all" or x["registry"]["listed"])
            ]
            if not labels:
                continue
        elif not by_name and (
            route["system"] != system
            or route.get("expected_ingredients") != expected
            or key != (name if system == "antibiotic" else normalize(entry["atc"]))
        ):
            continue
        if (
            batch["index_sha256"] != atc_digest()
            or batch["names_sha256"] != vocabulary()["sha256"]
        ):
            raise ValueError("Recheck follow-up after terminology update")
        return {
            **({"atc_query": route} if by_name else {}),
            "schema": batch["schema"],
            "sha256": FOLLOWUP_DIGEST,
            "review": "unreviewed",
            "jurisdiction": batch["jurisdiction"],
            "effective_on": batch["effective_on"],
            "name": name,
            "atc": entry["atc"],
            "observations": entry["observations"],
            "nhi_history": batch["nhi_history"],
            "recheck": entry["recheck"],
            "labels": labels,
        }
    return None
