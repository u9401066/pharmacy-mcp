"""Build immutable TFDA evidence graphs and read bounded pages without network I/O."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import tempfile
import zipfile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, TextIO

import httpx

from pharmacy_mcp.domain.models.tw_graph import (
    GraphFilters,
    check_composition,
    normalize,
    supply_signal,
)
from pharmacy_mcp.domain.models.tw_tablets import TabletCatalog
from pharmacy_mcp.domain.models.tw_vials import (
    HydrateBatch,
    PanelBatch,
    VialCatalog,
    VialExpansion,
    VialSupplement,
)
from pharmacy_mcp.infrastructure.storage.tw_antibiotic import (
    COMBINATIONS,
    label_rows,
    matching_review,
    reference,
    vocabulary,
)
from pharmacy_mcp.infrastructure.storage.tw_facts import (
    add_indication,
    index_candidates,
)
from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

# Export ID, data.gov.tw ID, relation, fields retained verbatim per source row.
NOTICE = "公告更新時間 中文品名 供應狀態"
RECALL_SCHEMA = "tw-recall-names/1"
RECALL_SYSTEMS = {"recall_product": "產品", "recall_holder": "許可證持有者"}
ORG_SCHEMA = "tw-organizations/1"
ORG_FIELDS = "發證日期 申請商統一編號 申請商名稱 製造商名稱 製造廠國別 製程"
ORG_SYSTEMS = {
    "applicant_ubn": "申請商統一編號",
    "applicant": "申請商名稱",
    "manufacturer": "製造商名稱",
}
SOURCES = {
    36: (
        9122,
        "permit_record",
        "中文品名 英文品名 劑型 註銷狀態 註銷日期 註銷理由 有效日期 異動日期 舊證字號 "
        + ORG_FIELDS,
    ),
    37: (
        9123,
        "listed_in_uncancelled_file",
        "中文品名 英文品名 許可證種類 劑型 藥品類別 適應症 異動日期 " + ORG_FIELDS,
    ),
    39: (9117, "document_links", "仿單圖檔連結 外盒圖檔連結"),
    43: (9121, "lists_ingredient", "成分名稱 成分代碼 處方標示 含量描述 含量 含量單位"),
    41: (9119, "classified_as", "代碼 主或次項"),
    42: (9120, "appearance", "形狀 顏色 刻痕 外觀尺寸 標註一 標註二 外觀圖檔連結"),
    34: (6947, "recall_notice", "產品 日期 文號 回收分級 批號 原因 許可證持有者"),
    104: (54504, "supply_with_alternatives", NOTICE),
    105: (54505, "supply_without_alternatives", NOTICE),
    106: (54506, "shortage_resolved_notice", NOTICE),
}
SCHEMA = "tw-graph/2"
PERMIT = "許可證字號"
MAX_BYTES = 256 * 1024 * 1024


@lru_cache(maxsize=1)
def load_tablets() -> tuple[TabletCatalog, str]:
    raw = read_batch("tw_tablets_20261214.json")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != "09f80866849b5b9a5cb4b1cc49df121040f45c98e6528237247ce9319d3886ae":
        raise ValueError("Changed tablet evidence")
    return TabletCatalog.model_validate_json(raw), digest


def load_vials() -> tuple[VialCatalog, str]:
    base = read_batch("tw_vials.json")
    raw = read_batch("tw_vial_equivalents.json")
    digest = hashlib.sha256(raw).hexdigest()
    catalog = VialCatalog.model_validate_json(base)
    supplement = VialSupplement.model_validate_json(raw)
    if (
        digest != "a82b19f19b0a8e79565ba623829b1f75f4e7404095191e1ff7b925a429c8ce9f"
        or supplement.base_sha256 != hashlib.sha256(base).hexdigest()
        or not catalog.permits.keys().isdisjoint(supplement.permits)
    ):
        raise ValueError("Changed vial evidence or baseline")
    latest = read_batch("tw_vials_20261215.json")
    current = hashlib.sha256(latest).hexdigest()
    extension = VialExpansion.model_validate_json(latest)
    prior = {**catalog.permits, **supplement.permits}
    if (
        current != "fdf13abd4575c8561ef3484b9f24d3258b5e78feaff0dc6ab51571de47a3bc95"
        or extension.base_sha256 != digest
        or prior.keys() & extension.permits.keys()
    ):
        raise ValueError("Changed vial evidence expansion")
    raw_hydrate = read_batch("tw_vials_hydrate_20261215.json")
    hydrate = HydrateBatch.model_validate_json(raw_hydrate)
    final = hashlib.sha256(raw_hydrate).hexdigest()
    if (
        final != "a1baca40910fc49cf05f7ca294b0af0d098d38cd077d323ea9273dfe9c0b015d"
        or hydrate.base_sha256 != current
        or hydrate.permits.keys() & (prior.keys() | extension.permits.keys())
    ):
        raise ValueError("Changed hydrate source or duplicate permit")
    raw_panels = read_batch("tw_vials_panels_20261215.json")
    panels = PanelBatch.model_validate_json(raw_panels)
    latest_digest = hashlib.sha256(raw_panels).hexdigest()
    existing = {**prior, **extension.permits, **hydrate.permits}
    if (
        latest_digest
        != "4301288d409f673bca3a85be237df9b9306fac4294e2e5433f783dd1046e5f4c"
        or panels.base_sha256 != final
        or (existing.keys() | extension.conflicts.keys())
        & (panels.permits.keys() | panels.conflicts.keys() | panels.syringes.keys())
    ):
        raise ValueError("Changed panel batch or duplicate permit")
    return VialCatalog(
        schema_id=panels.schema_id,
        exports=catalog.exports,
        permits={**existing, **panels.permits},
        conflicts={**extension.conflicts, **panels.conflicts},
        syringes=panels.syringes,
    ), latest_digest


def fetch_sources(folder: Path, *, quarantine: bool = False) -> None:
    """Fetch fixed public exports into a new directory, retaining source times."""
    folder.parent.mkdir(parents=True, exist_ok=True)
    if folder.exists():
        raise FileExistsError(folder)
    with (
        tempfile.TemporaryDirectory(dir=folder.parent) as work,
        httpx.Client(timeout=120) as client,
    ):
        stage = Path(work) / "raw"
        stage.mkdir()
        log = []
        for source in SOURCES:
            url = f"https://data.fda.gov.tw/data/opendata/export/{source}/csv"
            path = stage / f"tfda-{source}.csv"
            with client.stream("GET", url) as response, path.open("xb") as output:
                response.raise_for_status()
                for block in response.iter_bytes():
                    if output.tell() + len(block) > MAX_BYTES:
                        raise ValueError("Oversized TFDA response")
                    output.write(block)
                output.flush()
                with path.open("rb") as probe:
                    if (
                        not quarantine
                        and probe.read(4) == b"PK\x03\x04"
                        and not zipfile.is_zipfile(path)
                    ):
                        raise ValueError(f"Truncated TFDA ZIP: {source}")
                log.append(
                    {
                        "source": source,
                        "url": url,
                        "retrieved_at": datetime.now(UTC).isoformat(),
                        "last_modified": response.headers.get("last-modified"),
                    }
                )
        (stage / "retrieval.json").write_text(
            json.dumps(log, indent=2), encoding="utf-8"
        )
        stage.rename(folder)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@contextmanager
def _csv_file(path: Path) -> Iterator[TextIO]:
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("TFDA file too large")
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            files = archive.infolist()
            if (
                len(files) != 1
                or not files[0].filename.lower().endswith(".csv")
                or files[0].file_size > MAX_BYTES
            ):
                raise ValueError("Expected one bounded CSV member")
            with (
                archive.open(files[0]) as raw,
                io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as stream,
            ):
                yield stream
    else:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            yield stream


def _import(db: sqlite3.Connection, folder: Path, source: int) -> dict[str, Any]:
    dataset, relation, columns = SOURCES[source]
    fields = columns.split()
    path = folder / f"tfda-{source}.csv"
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Oversized TFDA source")
    with path.open("rb") as raw:
        digest = hashlib.file_digest(raw, "sha256").hexdigest()
    count = 0
    empty_marker = False
    with _csv_file(path) as stream:
        reader = csv.DictReader(stream, strict=True)
        header = reader.fieldnames or []
        if len(set(header)) != len(header) or not {PERMIT, *fields}.issubset(header):
            raise ValueError(f"Unexpected TFDA {source} columns")
        for number, row in enumerate(reader, 1):
            if None in row or None in row.values():
                raise ValueError(f"Incomplete TFDA {source} row {number}")
            if (
                source in (104, 105, 106)
                and row.get("編號") == "沒有資料"
                and not any(row[k] for k in [PERMIT, *fields])
            ):
                empty_marker = True
                continue
            permit = row[PERMIT].strip()
            if source in (36, 37) and not permit:
                raise ValueError("Missing permit key")
            attrs: dict[str, Any] = {key: row[key].strip() for key in fields}
            if source == 37:
                add_indication(db, permit, number, attrs.pop("適應症"))
            if source == 39:
                for field, name in (
                    ("仿單圖檔連結", "insert_urls"),
                    ("外盒圖檔連結", "box_urls"),
                ):
                    links = sorted(
                        {u.strip() for u in attrs.pop(field).split(";") if u.strip()}
                    )
                    if any(not u.startswith("https://mcp.fda.gov.tw/") for u in links):
                        raise ValueError(f"Unexpected TFDA link at row {number}")
                    attrs[name] = links
            if "供應狀態" in attrs:
                attrs["review"] = supply_signal(attrs["供應狀態"])
            body = json.dumps(attrs, ensure_ascii=False, sort_keys=True)
            db.execute(
                "INSERT INTO edges VALUES (?,?,?,?,?,?)",
                (
                    permit,
                    source,
                    number,
                    relation,
                    body,
                    _digest(json.dumps([permit, source, body])),
                ),
            )
            if source == 34 and permit:
                for role, column in RECALL_SYSTEMS.items():
                    if value := normalize(attrs[column]):
                        db.execute(
                            "INSERT OR IGNORE INTO lookup VALUES (?,?,?)",
                            (role, value, permit),
                        )
            if source in (36, 37):
                db.execute("INSERT OR IGNORE INTO permits VALUES (?)", (permit,))
                for role, column in ORG_SYSTEMS.items():
                    value = normalize(attrs[column])
                    if not value or (
                        role == "applicant_ubn" and not re.fullmatch("[0-9]{8}", value)
                    ):
                        continue
                    db.execute(
                        "INSERT OR IGNORE INTO lookup VALUES (?,?,?)",
                        (f"{source}:{role}", value, permit),
                    )
            if source == 37:
                db.execute("INSERT OR IGNORE INTO listed VALUES (?)", (permit,))
            if source in (36, 37, 41, 43):
                for system, field in (
                    ("name", "中文品名"),
                    ("name", "英文品名"),
                    ("ingredient", "成分名稱"),
                    ("ingredient_code", "成分代碼"),
                    ("atc", "代碼"),
                ):
                    if attrs.get(field):
                        db.execute(
                            "INSERT OR IGNORE INTO lookup VALUES (?,?,?)",
                            (system, normalize(attrs[field]), permit),
                        )
            count += 1
    if (count == 0 and not empty_marker) or (count > 0 and empty_marker):
        raise ValueError(f"Unexpected empty or mixed TFDA {source} file")
    with path.open("rb") as raw:
        if hashlib.file_digest(raw, "sha256").hexdigest() != digest:
            raise ValueError("TFDA source changed during import")
    unmatched = db.execute(
        "SELECT count(*) FROM edges e WHERE source=? AND NOT EXISTS (SELECT 1 FROM permits p WHERE p.id=e.permit)",
        (source,),
    ).fetchone()[0]
    return {
        "id": source,
        "url": f"https://data.gov.tw/dataset/{dataset}",
        "sha256": digest,
        "rows": count,
        "unmatched_at_import": unmatched,
        "empty_marker": empty_marker,
    }


def build_graph(
    folder: Path, target: Path, *, facts: Path | None = None
) -> dict[str, Any]:
    """Build a new snapshot. Never replace an earlier observation."""
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        stage = Path(temp) / "graph.db"
        with closing(sqlite3.connect(stage)) as db:
            db.executescript("""
                CREATE TABLE permits(id TEXT PRIMARY KEY);
                CREATE TABLE listed(id TEXT PRIMARY KEY);
                CREATE TABLE lookup(system TEXT, value TEXT, permit TEXT, PRIMARY KEY(system,value,permit)) WITHOUT ROWID;
                CREATE TABLE edges(permit TEXT, source INTEGER, row_no INTEGER, relation TEXT, body TEXT, fingerprint TEXT);
                CREATE INDEX by_permit ON edges(permit,source,row_no);
                CREATE TABLE facts(id TEXT PRIMARY KEY, permit TEXT, concept TEXT, kind TEXT, origin TEXT, section TEXT, body TEXT);
                CREATE INDEX facts_by_permit ON facts(permit,id);
                CREATE INDEX facts_by_concept ON facts(concept,permit,id);
                CREATE TABLE manifest(body TEXT NOT NULL);
            """)
            sources = [_import(db, folder, n) for n in SOURCES]
            selection = folder / "selection.json"
            if selection.exists():
                records = json.loads(selection.read_bytes())
                rows = records["sources"]
                if [item["source"] for item in rows] != list(SOURCES):
                    raise ValueError("Invalid selection order")
                for source, item in zip(sources, rows, strict=True):
                    if source["sha256"] != item["selected_sha256"]:
                        raise ValueError("Selection hash mismatch")
                    if item["status"] == "retained_truncated_zip":
                        if (
                            source["sha256"] != item["previous_sha256"]
                            or source["sha256"] == item["received_sha256"]
                        ):
                            raise ValueError("Invalid retained source")
                        source["retained_from"] = records["previous_snapshot"]
                    elif source["sha256"] != item["received_sha256"] or item[
                        "status"
                    ] not in {"unchanged", "changed"}:
                        raise ValueError("Unexpected source selection")
            fact_info = index_candidates(db, facts)
            manifest = {
                "facts": fact_info,
                "schema": SCHEMA,
                "organizations": ORG_SCHEMA,
                "recall_names": RECALL_SCHEMA,
                "indexed_at": datetime.now(UTC).isoformat(),
                "snapshot": _digest(
                    SCHEMA
                    + json.dumps(
                        [ORG_SCHEMA, RECALL_SCHEMA, sources, fact_info], sort_keys=True
                    )
                ),
                "sources": sources,
                "permits": db.execute("SELECT count(*) FROM permits").fetchone()[0],
            }
            db.execute("INSERT INTO manifest VALUES (?)", (json.dumps(manifest),))
            db.commit()
        os.link(stage, target)
    return manifest


def connect(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def metadata(db: sqlite3.Connection) -> dict[str, Any]:
    info: dict[str, Any] = json.loads(
        db.execute("SELECT body FROM manifest").fetchone()[0]
    )
    if info["schema"] not in ("tw-graph/1", SCHEMA):
        raise ValueError("Incompatible graph snapshot")
    return info


def _edges(db: sqlite3.Connection, permit: str) -> dict[str, Any]:
    rows = db.execute(
        "SELECT source,row_no,relation,body FROM edges WHERE permit=? ORDER BY source,row_no LIMIT 101",
        (permit,),
    ).fetchall()
    return {
        "permit": permit,
        "edges_truncated": len(rows) > 100,
        "edges": [
            {"source": s, "row": n, "relation": rel, "attributes": json.loads(body)}
            for s, n, rel, body in rows[:100]
        ],
    }


def query_graph(
    path: Path, text: str, filters: GraphFilters, limit: int
) -> dict[str, Any]:
    key = normalize(text)
    if not key:
        raise ValueError("Empty identifier")
    with closing(connect(path)) as db:
        info = metadata(db)
        if (
            filters.system in RECALL_SYSTEMS
            and info.get("recall_names") != RECALL_SCHEMA
        ):
            raise ValueError("Rebuild the graph with recall names")
        if filters.system in ORG_SYSTEMS:
            if info.get("organizations") != ORG_SCHEMA:
                raise ValueError("Rebuild the graph with organization fields")
            if filters.system == "applicant_ubn" and not re.fullmatch("[0-9]{8}", key):
                raise ValueError("Use an eight-digit applicant UBN")
        expected = filters.expected_ingredients
        evidence: dict[str, Any] = {}
        follow_up = (
            None
            if filters.vial_mg
            else matching_review(
                info,
                filters.system,
                text.strip() if filters.system == "permit" else key,
                expected,
                filters.scope,
            )
        )
        if follow_up:
            for label in follow_up["labels"]:
                registry = label["registry"]
                record = _edges(db, registry["permit"])
                if (
                    label_rows(record, follow_up["atc"], label["document"]["url"])
                    != registry
                ):
                    raise ValueError("Changed follow-up rows")
        classification = None
        system: str = filters.system
        names = vocabulary() if expected or filters.system == "antibiotic" else {}
        if follow_up and "atc_query" in follow_up:
            # Only exact names with a frozen, snapshot-bound ATC query. Reuse all
            # normal component, document and vocabulary checks below.
            route = GraphFilters.model_validate(follow_up["atc_query"])
            if route.system != "atc" or not route.expected_ingredients or route.vial_mg:
                raise ValueError("Invalid follow-up route")
            expected = route.expected_ingredients
            system = "atc"
            key = normalize(follow_up["atc"])
        elif filters.system == "antibiotic":
            classification = reference(key)
            name = classification["query_name"]
            parts = COMBINATIONS.get(name, [name])
            known = {v[1] for v in names["terms"].values()}
            if classification["scope"] == "related_only" or not set(parts) <= known:
                if filters.cursor is not None:
                    raise ValueError("No classification cursor")
                classification["stop"] = (
                    "related_only"
                    if classification["scope"] == "related_only"
                    else "unreviewed_tfda_name"
                )
                return {
                    "snapshot": info["snapshot"],
                    "indexed_at": info["indexed_at"],
                    "scope": filters.scope,
                    "system": system,
                    "classification": classification,
                    **({"follow_up": follow_up} if follow_up else {}),
                    "results": [],
                    "next_cursor": None,
                    "organizations": info.get("organizations"),
                    "recall_names": info.get("recall_names"),
                    "sources": info["sources"],
                }
            expected = sorted(parts)
            system = "atc"
            key = normalize(classification["code"])
        if expected:
            source: dict[str, Any] = next(
                (s for s in info["sources"] if s["id"] == 43), {}
            )
            if (
                names["source"]["sha256"] != source.get("sha256")
                or {
                    s["id"]
                    for s in info["sources"]
                    if s["id"] in {37, 41, 43} and "retained_from" not in s
                }
                != {37, 41, 43}
                or not re.fullmatch("[a-z][0-9]{2}[a-z]{2}[0-9]{2}", key)
                or not set(expected) <= {v[1] for v in names["terms"].values()}
            ):
                raise ValueError("Check component vocabulary, ATC and TFDA version")
            evidence = {
                "expected_ingredients": expected,
                "schema": names["schema"],
                "sha256": names["sha256"],
                "delta_sha256": names["delta_sha256"],
                "tfda43_sha256": source["sha256"],
            }
        vials = None
        if expected or system == "permit":
            candidate, vial_digest = load_vials()
            selected = {
                p: e.atc
                for p, e in candidate.permits.items()
                if (system == "permit" and p == text.strip())
                or (key == e.atc.casefold() and sorted(e.groups[0].mg) == expected)
            }
            selected.update(
                {
                    p: c.atc
                    for p, c in candidate.conflicts.items()
                    if (system == "permit" and p == text.strip())
                    or (key == c.atc.casefold() and c.ingredients == expected)
                }
            )
            selected.update(
                {
                    p: s.atc
                    for p, s in candidate.syringes.items()
                    if (system == "permit" and p == text.strip())
                    or (key == s.atc.casefold() and [s.ingredient] == expected)
                }
            )
            if selected or filters.vial_mg:
                versions = {
                    str(s["id"]): s["sha256"]
                    for s in info["sources"]
                    if s["id"] in {39, 41, 43} and "retained_from" not in s
                }
                if versions != candidate.exports:
                    if filters.vial_mg:
                        raise ValueError("Check vial evidence snapshot")
                else:
                    vials = candidate
                    if not names:
                        names = vocabulary()
                    if names["source"]["sha256"] != versions["43"]:
                        raise ValueError("Changed vial vocabulary source")
                    evidence.update(
                        vial_mg=filters.vial_mg,
                        vial_schema=vials.schema_id,
                        vial_sha256=vial_digest,
                    )
        tablets = None
        if system == "permit" or (expected and not filters.vial_mg):
            catalog, tablet_digest = load_tablets()
            if (system == "permit" and text.strip() in catalog.permits) or (
                expected
                and any(
                    key == t.atc.casefold() and expected == [t.ingredient]
                    for t in catalog.permits.values()
                )
            ):
                tablets = catalog
                evidence["tablet_sha256"] = tablet_digest
        token = _digest(
            json.dumps(
                [
                    info["snapshot"],
                    filters.system,
                    filters.scope,
                    key,
                    evidence,
                    *([classification] if classification else []),
                    *([filters.view] if filters.view != "full" else []),
                    *(
                        [follow_up["name"]]
                        if follow_up and "atc_query" in follow_up
                        else []
                    ),
                    *([follow_up["sha256"]] if follow_up else []),
                ]
            )
        )
        offset = 0
        if filters.cursor is not None:
            prefix, _, pos = filters.cursor.partition(".")
            if (
                prefix != token
                or not pos.isascii()
                or not pos.isdecimal()
                or len(pos) > 9
            ):
                raise ValueError("Cursor does not match query and snapshot")
            offset = int(pos)
        # Notice titles are separate from registered names and never become aliases.
        rows = db.execute(
            """
            SELECT id FROM permits
            WHERE id IN (
                SELECT :permit WHERE :system = 'permit'
                UNION ALL
                SELECT permit FROM lookup
                WHERE :system IN ('atc', 'ingredient_code', 'recall_holder') AND system = :system AND value = :key
                UNION ALL
                SELECT permit FROM lookup
                WHERE :system IN ('applicant_ubn','applicant','manufacturer')
                  AND system IN ('37:' || :system, CASE WHEN :scope='all' THEN '36:' || :system END)
                  AND value=:key
                UNION ALL
                SELECT permit FROM lookup
                WHERE :system IN ('name', 'ingredient', 'recall_product') AND system = :system AND instr(value, :key) > 0
            )
            AND (:scope = 'all' OR id IN (SELECT id FROM listed))
            ORDER BY id LIMIT :size OFFSET :offset
            """,
            {
                "system": system,
                "permit": text.strip(),
                "key": key,
                "scope": filters.scope,
                "size": limit + 1,
                "offset": offset,
            },
        ).fetchall()
        products = [_edges(db, row[0]) for row in rows[:limit]]
        if tablets:
            for product in products:
                if (entry := tablets.permits.get(product["permit"])) and (
                    system == "permit"
                    or (key == entry.atc.casefold() and expected == [entry.ingredient])
                ):
                    product["tablet_evidence"] = {
                        "catalog_sha256": evidence["tablet_sha256"],
                        **tablets.observe(product, info["sources"]),
                    }
        if field := RECALL_SYSTEMS.get(system):
            for product in products:
                matches = []
                for edge in product["edges"]:
                    if edge["source"] == 34:
                        value = normalize(edge["attributes"].get(field, ""))
                        if key in value if system == "recall_product" else key == value:
                            matches.append(edge["row"])
                if not matches:
                    raise ValueError("Notice name match not visible")
                product["recall_match_rows"] = matches
        if expected:
            for product in products:
                product["composition_check"] = check_composition(
                    product, key, expected, names["terms"]
                )
        if vials:
            for product in products:
                if filters.vial_mg:
                    product["vial_check"] = vials.check(
                        product, key, filters.vial_mg, names["terms"]
                    )
                elif product["permit"] in selected:
                    field = (
                        "syringe_evidence"
                        if product["permit"] in vials.syringes
                        else "vial_evidence"
                    )
                    product[field] = {
                        "catalog_sha256": vial_digest,
                        **vials.check(
                            product, selected[product["permit"]], None, names["terms"]
                        ),
                    }
        return {
            "snapshot": info["snapshot"],
            "indexed_at": info["indexed_at"],
            "scope": filters.scope,
            **({"composition_evidence": evidence} if expected else {}),
            **({"classification": classification} if classification else {}),
            **({"follow_up": follow_up} if follow_up else {}),
            "system": filters.system,
            "organizations": info.get("organizations"),
            "recall_names": info.get("recall_names"),
            "next_cursor": f"{token}.{offset + limit}" if len(rows) > limit else None,
            "unlinked_source_rows": {
                str(s["id"]): s["unmatched_at_import"]
                for s in info["sources"]
                if s["unmatched_at_import"]
            },
            "results": products,
            "sources": info["sources"],
        }


def organization_coverage(db: sqlite3.Connection) -> dict[str, Any]:
    """Measure observable roles, never infer legal identity or effective dates."""
    result = {}
    for source in (36, 37):
        names: dict[str, set[str]] = {}
        manufacturers: dict[str, set[str]] = {}
        incomplete = set()
        permits = set()
        rows = 0
        for permit, body in db.execute(
            "SELECT permit,body FROM edges WHERE source=?", (source,)
        ):
            rows += 1
            attrs = json.loads(body)
            ubn = normalize(attrs["申請商統一編號"])
            applicant = attrs["申請商名稱"]
            maker = attrs["製造商名稱"]
            permits.add(permit)
            if maker:
                manufacturers.setdefault(permit, set()).add(maker)
            valid = bool(re.fullmatch("[0-9]{8}", ubn))
            if valid and applicant:
                names.setdefault(ubn, set()).add(applicant)
            if not valid or not applicant or not maker:
                incomplete.add(permit)
        result[str(source)] = {
            "rows": rows,
            "permits": len(permits),
            "all_rows_have_names_and_eight_digit_id": len(permits - incomplete),
            "named_applicant_ids": len(names),
            "ids_with_multiple_name_strings": sum(len(v) > 1 for v in names.values()),
            "permits_with_multiple_manufacturer_strings": sum(
                len(v) > 1 for v in manufacturers.values()
            ),
        }
    return result


def export_events(path: Path, out: TextIO) -> None:
    """One row per notice. Preserve unlinked notices for independent review."""
    with closing(connect(path)) as db:
        info = metadata(db)
        for key, source, row, rel, body, matched, listed in db.execute("""
          SELECT e.permit,e.source,e.row_no,e.relation,e.body,p.id IS NOT NULL,l.id IS NOT NULL
          FROM edges e LEFT JOIN permits p ON p.id=e.permit LEFT JOIN listed l ON l.id=e.permit
          WHERE e.source IN (34,104,105,106) ORDER BY source,row_no"""):
            event = {
                "snapshot": info["snapshot"],
                "source": source,
                "row": row,
                "permit_raw": key,
                "linked": bool(matched),
                "in_uncancelled_file": bool(listed),
                "relation": rel,
                "attributes": json.loads(body),
            }
            print(json.dumps(event, ensure_ascii=False), file=out)


def diff_graph(before: Path, after: Path, out: TextIO) -> None:
    """Report observed changes. A disappeared row cannot establish cessation."""
    with closing(connect(before)) as db, closing(connect(after)) as other:
        left, right = metadata(db), metadata(other)
        if any(
            left.get(k) != right.get(k)
            for k in ("schema", "organizations", "recall_names")
        ):
            raise ValueError(
                "Rebuild both source sets with the same graph schema before diff"
            )
        old, new = left["snapshot"], right["snapshot"]
        db.execute(
            "ATTACH DATABASE ? AS newer", (after.resolve().as_uri() + "?mode=ro",)
        )
        for key, source, relation, fp, body, delta in db.execute("""
          SELECT permit,source,relation,fingerprint,body,sum(delta) FROM (
            SELECT permit,source,relation,fingerprint,body,-1 AS delta FROM main.edges
            UNION ALL
            SELECT permit,source,relation,fingerprint,body,1 FROM newer.edges
          ) GROUP BY permit,source,relation,fingerprint HAVING sum(delta)<>0 ORDER BY permit,source,fingerprint"""):
            print(
                json.dumps(
                    {
                        "before": old,
                        "after": new,
                        "permit_raw": key,
                        "source": source,
                        "relation": relation,
                        "fingerprint": fp,
                        "attributes": json.loads(body),
                        "observed_count_delta": delta,
                    },
                    ensure_ascii=False,
                ),
                file=out,
            )


def profile_exports(info: dict[str, Any]) -> dict[str, str]:
    """Only fresh, uniquely identified source sets can support a formula."""
    relevant = [s for s in info["sources"] if s["id"] in {37, 39, 43}]
    if len(relevant) != 3 or any("retained_from" in s for s in relevant):
        return {}
    return {str(s["id"]): s["sha256"] for s in relevant}


def profile_inputs(
    path: Path, permits: list[str]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Use the same read-only connection for both product records and their facts."""
    with closing(connect(path)) as db:
        info = metadata(db)
        if info["schema"] != SCHEMA:
            raise ValueError("Profile queries require a tw-graph/2 snapshot")
        records = []
        for permit in permits:
            if (
                db.execute("SELECT 1 FROM permits WHERE id=?", (permit,)).fetchone()
                is None
            ):
                record = {"permit": permit, "edges": [], "edges_truncated": False}
            else:
                record = _edges(db, permit)
            facts = db.execute(
                "SELECT body FROM facts WHERE permit=? ORDER BY id LIMIT 51", (permit,)
            ).fetchall()
            record["formula_exports"] = profile_exports(info)
            record["facts"] = [json.loads(row[0]) for row in facts[:50]]
            record["facts_truncated"] = len(facts) > 50
            records.append(record)
        return info, records
