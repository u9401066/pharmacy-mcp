"""Read-only TFDA candidates, optionally filtered by a graph-bound photo collection."""

import json
import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from typing import Any

from pharmacy_mcp.domain.models.appearance import (
    MAX_DISTANCE,
    Appearance,
    PhotoRecord,
    Signature,
    aligned,
    listed_appearance,
    public_url,
    row_details,
    tablet_mg,
    visual_key,
)
from pharmacy_mcp.infrastructure.storage.tw_graph import connect, metadata

ROWS = """SELECT row_no,permit,body FROM edges JOIN listed ON listed.id=edges.permit
          WHERE source=42 ORDER BY row_no"""


def library(graph: Path) -> Path:
    return graph.with_name(graph.name + ".photos")


def picture_hits(
    graph: Path, snapshot: str, photo: Signature
) -> tuple[dict[tuple[int, str], list[dict[str, Any]]], int, str]:
    hits: dict[tuple[int, str], list[dict[str, Any]]] = {}
    with closing(connect(library(graph) / "catalog.sqlite")) as index:
        rows = index.execute("SELECT snapshot,version FROM manifest LIMIT 2").fetchall()
        if len(rows) != 1 or rows[0][0] != snapshot:
            raise ValueError("Stale photo catalog.")
        version = rows[0][1]
        count = 0
        for record, grid in index.execute("SELECT record,grid FROM images"):
            ref = PhotoRecord.model_validate_json(record)
            count += 1
            candidate = Signature(version="rgb8-v1", sha256=ref.sha256, grid=grid)
            distance = photo.distance(candidate)
            exact = ref.sha256 == photo.sha256
            if exact and distance:
                raise ValueError("Inconsistent image signature.")
            if distance <= MAX_DISTANCE * 192:
                hits.setdefault((ref.row, ref.permit), []).append(
                    {
                        "match": "same_digest" if exact else "similar_frame",
                        "rgb_error_sum": distance,
                        "view": ref.view,
                        "source": ref.source,
                        "sha256": ref.sha256,
                        "observed": ref.observed,
                        "license": ref.license,
                    }
                )
        return hits, count, version


def comparison(
    db: sqlite3.Connection,
    permits: list[str],
    *,
    ingredients: bool,
    check_mg: bool = False,
) -> dict[str, Any]:
    """Compare literal registered forms and sets of TFDA 43 codes, not clinical equivalence."""
    products = sorted(set(permits))
    forms = set()
    code_sets = set()
    mg: dict[str, set[Decimal]] = {}
    assessed = 0
    incomplete = 0
    for permit in products:
        labels = set()
        formulas = []
        observed = set()
        missing = False
        for source, body in db.execute(
            "SELECT source,body FROM edges WHERE permit=? AND source IN (37,43)",
            (permit,),
        ):
            attrs = json.loads(body)
            if source == 37:
                labels.add((attrs.get("中文品名", ""), attrs.get("劑型", "")))
                if form := attrs.get("劑型"):
                    forms.add(form)
            elif ingredients:
                formulas.append(attrs)
                code = attrs.get("成分代碼")
                if isinstance(code, str) and code.strip():
                    observed.add(code)
                else:
                    missing = True
        if check_mg and (quantity := tablet_mg(labels, formulas)):
            code, value = quantity
            mg.setdefault(code, set()).add(value)
            assessed += 1
        if missing or not observed:
            incomplete += 1
        else:
            code_sets.add(frozenset(observed))
    difference = any(len(values) > 1 for values in mg.values())
    strength = "not_compared"
    if difference:
        strength = "different"
    elif len(products) > 1:
        if assessed < len(products):
            strength = "incomplete"
        elif len(mg) == assessed:
            strength = "no_shared_code"
        else:
            strength = "no_difference_observed"
    return {
        "multiple_listed_forms": len(forms) > 1,
        "ingredient_codes": "not_compared"
        if len(products) < 2
        else "different"
        if len(code_sets) > 1
        else "incomplete"
        if incomplete
        else "no_difference_observed",
        "missing_code_sets": incomplete,
        **(
            {
                "different_listed_mg": difference,
                "listed_mg_check": strength,
                "unchecked_mg_records": len(products) - assessed,
            }
            if check_mg
            else {}
        ),
    }


def search(graph: Path, criteria: Appearance, limit: int) -> dict[str, Any]:
    with closing(connect(graph)) as db:
        info = metadata(db)
        sources = [s for s in info["sources"] if s["id"] in (37, 42)]
        if {s["id"] for s in sources} != {37, 42}:
            raise ValueError("Missing appearance or listing source.")
        hits = None
        catalog = None
        if criteria.photo:
            hits, size, version = picture_hits(graph, info["snapshot"], criteria.photo)
            catalog = {
                "photos": size,
                "version": version,
                "method": "rgb8-v1",
                "max_error_sum": MAX_DISTANCE * 192,
            }
        codes = [
            s for s in info["sources"] if s["id"] == 43 and not s.get("retained_from")
        ]
        shared: dict[str, set[tuple[int, str]]] = {}
        for identity, photos in (hits or {}).items():
            for item in photos:
                shared.setdefault(item["sha256"], set()).add(identity)
        keys: dict[tuple[int, str], tuple[str, ...]] = {}
        found = []
        others: dict[tuple[str, ...], list[tuple[int, str, dict[str, str]]]] = {}
        repeated = 0
        raw_by_row: dict[int, dict[str, str]] = {}
        row_only = set()
        pending: list[int] = []
        excluded = 0
        total = 0
        for row, permit, body in db.execute(ROWS):
            total += 1
            raw = json.loads(body)
            attrs = listed_appearance(raw)
            if attrs is None:
                excluded += 1
                # Count either literal observation only. Never create pairs from arrays.
                if any(
                    mark
                    and isinstance(raw.get(side), str)
                    and mark in raw[side].split(";;;")
                    for mark in (criteria.imprint, criteria.reverse)
                    for side in ("標註一", "標註二")
                ):
                    pending.append(row)
                continue
            if attrs is not raw:
                if aligned(raw) is None:
                    row_only.add(row)
                else:
                    repeated += 1
            pictures = hits.get((row, permit), []) if hits is not None else []
            if pictures:
                keys[(row, permit)] = visual_key(attrs)
            if not criteria.matches(attrs):
                continue
            raw_by_row[row] = raw
            if hits is not None and not pictures:
                others.setdefault(visual_key(attrs), []).append((row, permit, attrs))
                continue
            pictures.sort(
                key=lambda p: (
                    p["match"] != "same_digest",
                    p["rgb_error_sum"],
                    p["sha256"],
                )
            )
            found.append(
                (
                    pictures[0]["rgb_error_sum"] if pictures else 0,
                    row,
                    permit,
                    attrs,
                    pictures,
                )
            )
        exact = {
            k
            for k, v in (hits or {}).items()
            if any(p["match"] == "same_digest" for p in v)
        }
        blocked: set[tuple[int, str]] = set()
        reasons = set()
        visible = {(r, p) for _, r, p, _, _ in found}
        for identities in shared.values():
            if len(identities) < 2 or not identities.intersection(visible | exact):
                continue
            facts = comparison(
                db, [p for _, p in identities], ingredients=bool(codes), check_mg=True
            )
            issues = set()
            if len({keys.get(k) for k in identities}) != 1:
                issues.add("appearance")
            if facts["different_listed_mg"]:
                issues.add("listed_mg")
            if facts["ingredient_codes"] == "different":
                issues.add("ingredient_codes")
            if facts["multiple_listed_forms"]:
                issues.add("form")
            if issues:
                reasons.update(issues)
                blocked.update(identities)
        if catalog is not None:
            catalog["same_digest_permits"] = len({permit for _, permit in exact})
            catalog["shared_reference_conflicts"] = sorted(reasons)
            catalog["conflicting_tfda42"] = sorted(row for row, _ in blocked)[:10]
        if blocked:
            found.clear()
        # Never let a near neighbour win when contrary markings eliminated the original.
        if exact and not exact.issubset({(r, p) for _, r, p, _, _ in found}):
            found.clear()
        # A sparse library cannot rule out another listing with the same appearance.
        direct = len(found)
        if hits:
            for key in {visual_key(entry[3]) for entry in found}:
                for row, permit, attrs in others.get(key, []):
                    found.append((MAX_DISTANCE * 192 + 1, row, permit, attrs, []))
        # Include form disagreements outside the display limit. Missing values cannot establish agreement.
        if found or blocked:
            sources.extend(codes)
        checks = comparison(
            db,
            [item[2] for item in found] + [p for _, p in blocked],
            ingredients=bool(codes),
            check_mg=True,
        )
        if catalog is not None:
            catalog["similarity_only"] = bool(direct and not exact)
            catalog["imprint_supplied"] = criteria.imprint is not None
        candidates = []
        for _, row, permit, attrs, pictures in sorted(found)[: min(limit, 10)]:
            names = db.execute(
                "SELECT row_no, json_extract(body,'$.中文品名'), json_extract(body,'$.劑型') FROM edges WHERE source=37 AND permit=? ORDER BY row_no LIMIT 4",
                (permit,),
            ).fetchall()
            candidates.append(
                {
                    "tfda42": row,
                    "basis": "photo"
                    if pictures
                    else "same_listed_appearance"
                    if hits is not None
                    else "markings",
                    "tfda37": [n[0] for n in names[:3]],
                    "labels": list(dict.fromkeys(n[1] for n in names[:3])),
                    "more_labels": len(names) > 3,
                    "imprints": [attrs["標註一"], attrs["標註二"]],
                    "color": attrs["顏色"],
                    **row_details(raw_by_row[row], attrs),
                    "forms": list(dict.fromkeys(n[2] for n in names[:3] if n[2])),
                    "shape": attrs["形狀"],
                    "score_line": attrs["刻痕"],
                    "size_as_listed": attrs["外觀尺寸"],
                    "source_link": public_url(attrs),
                    "photos": pictures[:2],
                    "photo_count": len(pictures),
                }
            )
        resolution = (
            "ambiguous"
            if len(found) > 1
            else "candidate_only"
            if found
            else "conflicting_observations"
            if hits
            else "unresolved_appearance"
            if pending
            else "no_match"
        )
        return {
            "snapshot": info["snapshot"],
            "indexed_at": info["indexed_at"],
            "sources": sources,
            "catalog": catalog,
            "scope": "listed",
            "listed_rows": total,
            "excluded_unaligned": excluded,
            "repeated_color_rows": repeated,
            "row_only_records": len(row_only),
            "row_only_matches": sum(row in row_only for _, row, *_ in found),
            "excluded_with_imprint": len(pending),
            "unresolved_tfda42": pending[:3],
            **checks,
            "resolution": resolution,
            "match_count": len(found),
            "additional_lookalikes": len(found) - direct,
            "truncated": len(candidates) < len(found),
            "results": candidates,
            "action": "STOP",
            "next_action": {
                "type": "check_package_and_permit",
                "retry_same_query": False,
            },
        }
