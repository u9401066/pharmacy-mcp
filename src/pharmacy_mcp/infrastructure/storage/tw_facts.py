"""Index bounded candidates independently from source rows. No network access."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any, TextIO

from pydantic import ValidationError

from pharmacy_mcp.domain.models.tw_facts import (
    ANTIBIOTIC_FIELDS,
    ANTIBIOTIC_SCOPE,
    INDICATIONS,
    SYMPTOM_FIELDS,
    FactFilters,
    LabelCandidate,
    indication_code,
)
from pharmacy_mcp.domain.models.tw_graph import normalize


def _insert(db: sqlite3.Connection, fact: dict[str, Any]) -> None:
    if fact["kind"] == "indication" and fact["concept"] in ANTIBIOTIC_SCOPE:
        if fact["assertion"] != "affirmed":
            raise ValueError("Unsupported antibiotic indication polarity")
        if fact["origin"] == "label" and (
            fact["section"] != "2"
            or not db.execute(
                "SELECT 1 FROM facts WHERE permit=? AND origin='permit_field' AND concept=?",
                (fact["permit"], fact["concept"]),
            ).fetchone()
        ):
            raise ValueError("No matching antibiotic indication field")
        fact["label_scope"] = ANTIBIOTIC_SCOPE[fact["concept"]]
        fact["susceptibility"] = "not_assessed"
    body = json.dumps(fact, sort_keys=True, ensure_ascii=False)
    key = hashlib.sha256(body.encode()).hexdigest()
    db.execute(
        "INSERT INTO facts VALUES (?,?,?,?,?,?,?)",
        (
            key,
            fact["permit"],
            fact["concept"],
            fact["kind"],
            fact["origin"],
            fact.get("section"),
            body,
        ),
    )


def add_indication(db: sqlite3.Connection, permit: str, row: int, text: str) -> None:
    concept = indication_code(text)
    if concept:
        _insert(
            db,
            {
                "permit": permit,
                "origin": "permit_field",
                "source": 37,
                "row": row,
                "field": "適應症",
                "kind": "indication",
                "assertion": "affirmed",
                "concept": concept,
                "extractor": "exact-antibiotic-v1"
                if concept in ANTIBIOTIC_SCOPE
                else "exact-field-v2",
                "review": "unreviewed",
            },
        )


def vocabulary_bytes() -> bytes:
    """The candidate fingerprint includes the exact indication vocabulary."""
    return json.dumps(
        [
            "exact-field-v2",
            INDICATIONS,
            SYMPTOM_FIELDS,
            "exact-antibiotic-v1",
            ANTIBIOTIC_FIELDS,
            ANTIBIOTIC_SCOPE,
        ],
        sort_keys=True,
    ).encode()


def index_candidates(db: sqlite3.Connection, path: Path | None) -> dict[str, Any]:
    digest = hashlib.sha256(vocabulary_bytes())
    if path is not None:
        with path.open("rb") as stream:
            for row, line in enumerate(iter(lambda: stream.readline(8193), b""), 1):
                if len(line) > 8192:
                    raise ValueError(f"Oversized candidate at row {row}")
                try:
                    item = LabelCandidate.model_validate_json(line)
                except ValidationError:
                    raise ValueError(f"Invalid candidate at row {row}") from None
                link = db.execute(
                    """
                    SELECT e.row_no FROM edges e JOIN permits p ON p.id=e.permit
                    WHERE e.permit=? AND e.source=39 AND EXISTS
                    (SELECT 1 FROM json_each(e.body,'$.insert_urls') WHERE value=?)
                    ORDER BY e.row_no LIMIT 1""",
                    (item.permit, item.url),
                ).fetchone()
                if link is None:
                    raise ValueError(f"Unlinked label at row {row}")
                try:
                    _insert(
                        db,
                        dict(
                            **item.model_dump(mode="json"),
                            origin="label",
                            source=39,
                            row=link[0],
                            review="unreviewed",
                        ),
                    )
                except sqlite3.IntegrityError:
                    raise ValueError(f"Duplicate candidate at row {row}") from None
                digest.update(line)
            if not stream.tell():
                raise ValueError("Empty candidate file")
    return {
        "schema": "tw-facts/1",
        "input_sha256": digest.hexdigest(),
        "origins": {
            origin: {"rows": n, "permits": p}
            for origin, n, p in db.execute(
                "SELECT origin,count(*),count(DISTINCT permit) FROM facts GROUP BY origin"
            )
        },
    }


def query_facts(
    db: sqlite3.Connection,
    info: dict[str, Any],
    text: str,
    filters: FactFilters,
    limit: int,
) -> dict[str, Any]:
    if "facts" not in info:
        raise ValueError("Snapshot lacks fact index")
    key = text.strip() if filters.system == "permit" else normalize(text)
    if not key:
        raise ValueError("Missing identifier")
    if filters.system == "concept":
        key = indication_code(key) or key
    token = hashlib.sha256(
        json.dumps(
            [info["snapshot"], key, filters.model_dump(exclude={"cursor"})]
        ).encode()
    ).hexdigest()
    offset = 0
    if filters.cursor is not None:
        prefix, _, pos = filters.cursor.partition(".")
        if prefix != token or not pos.isascii() or not pos.isdecimal() or len(pos) > 9:
            raise ValueError("Invalid fact cursor")
        offset = int(pos)
    # Keep the indexed lookup paths separate and bind all filter values.
    rows = db.execute(
        """
        SELECT id, body FROM facts
        WHERE (
            (:system = 'permit' AND permit = :key)
            OR (:system = 'concept' AND concept = :key)
            OR (:system IN ('atc', 'ingredient_code') AND permit IN (
                SELECT permit FROM lookup WHERE system = :system AND value = :key
            ))
        )
        AND (:scope = 'all' OR permit IN (SELECT id FROM listed))
        AND (:origin IS NULL OR origin = :origin)
        AND (:kind IS NULL OR kind = :kind)
        AND (:section IS NULL OR section = :section)
        AND (:exposure IS NULL OR json_extract(body, '$.exposure') = :exposure)
        AND (:assertion IS NULL OR json_extract(body, '$.assertion') = :assertion)
        ORDER BY permit, id LIMIT :size OFFSET :offset
        """,
        {
            **filters.model_dump(exclude={"cursor"}),
            "key": key,
            "size": limit + 1,
            "offset": offset,
        },
    ).fetchall()
    return {
        "jurisdiction": "TW",
        "snapshot": info["snapshot"],
        "indexed_at": info["indexed_at"],
        "inventory": info["facts"],
        "resolution": "candidates" if rows else "unknown",
        "results": [{"id": i, **json.loads(body)} for i, body in rows[:limit]],
        "next_cursor": f"{token}.{offset + limit}" if len(rows) > limit else None,
    }


def export_indications(db: sqlite3.Connection, out: TextIO) -> None:
    """Only distribute the mappings derived from open permit fields."""
    for key, body in db.execute(
        "SELECT id,body FROM facts WHERE origin='permit_field' ORDER BY permit,id"
    ):
        print(json.dumps({"id": key, **json.loads(body)}, ensure_ascii=False), file=out)


def coverage_rows(db: sqlite3.Connection) -> Iterator[dict[str, Any]]:
    """One row per distinct listed permit, including zero-link cases."""
    rows = db.execute("""
        WITH links AS (
            SELECT permit, count(DISTINCT i.value) AS n
            FROM edges, json_each(body, '$.insert_urls') i WHERE source=39 GROUP BY permit
        ), boxes AS (
            SELECT permit, count(DISTINCT b.value) AS n
            FROM edges, json_each(body, '$.box_urls') b WHERE source=39 GROUP BY permit
        ), claims AS (
            SELECT permit, sum(origin='permit_field') AS mappings,
                   sum(origin='label') AS candidates, count(DISTINCT json_extract(body,'$.document_sha256')) AS documents
            FROM facts GROUP BY permit
        )
        SELECT l.id,group_concat(DISTINCT json_extract(e.body,'$.許可證種類')),
           max(e.source=43 AND coalesce(json_extract(e.body,'$.成分代碼'),'')!=''),
           max(e.source=41 AND coalesce(json_extract(e.body,'$.代碼'),'')!=''),
           max(e.source=42 AND coalesce(json_extract(e.body,'$.外觀圖檔連結'),'')!=''),
           coalesce(links.n,0),coalesce(boxes.n,0),coalesce(mappings,0),coalesce(candidates,0),coalesce(documents,0)
        FROM listed l JOIN edges e ON e.permit=l.id
        LEFT JOIN links ON links.permit=l.id LEFT JOIN boxes ON boxes.permit=l.id
        LEFT JOIN claims ON claims.permit=l.id
        GROUP BY l.id ORDER BY l.id
    """)
    for (
        permit,
        category,
        ingredient,
        atc,
        appearance,
        inserts,
        boxes,
        mappings,
        candidates,
        documents,
    ) in rows:
        yield {
            "permit": permit,
            "category": "".join(category.split()),
            "ingredient_code": bool(ingredient),
            "atc": bool(atc),
            "appearance_url": bool(appearance),
            "insert_links": inserts,
            "box_links": boxes,
            "permit_mappings": mappings,
            "label_candidates": candidates,
            "documents_with_candidates": documents,
            "reviewed": 0,
        }


def coverage_summary(db: sqlite3.Connection, info: dict[str, Any]) -> dict[str, Any]:
    """Compare distinct permits across snapshots without exposing label contents."""
    groups: dict[str, dict[str, int]] = {}
    overall: dict[str, int] = {}
    for row in coverage_rows(db):
        metrics = {
            "permits": True,
            "ingredient_code": row["ingredient_code"],
            "atc": row["atc"],
            "appearance": row["appearance_url"],
            "box": row["box_links"] > 0,
            "insert": row["insert_links"] > 0,
            "multiple_inserts": row["insert_links"] > 1,
            "ingredient_atc_insert": row["ingredient_code"]
            and row["atc"]
            and row["insert_links"] > 0,
            "permit_mapping": row["permit_mappings"] > 0,
            "mapping_without_insert": row["permit_mappings"] > 0
            and not row["insert_links"],
            "label_candidate": row["label_candidates"] > 0,
            "reviewed": row["reviewed"] > 0,
        }
        for bucket in (overall, groups.setdefault(row["category"], {})):
            for key, present in metrics.items():
                bucket[key] = bucket.get(key, 0) + int(present)
    return {"manifest": info, "listed": overall, "by_category": groups}
