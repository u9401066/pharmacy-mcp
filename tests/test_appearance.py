"""Offline synthetic color frames. No medication or patient photography."""

import hashlib
import json
import sqlite3
from contextlib import closing
from io import BytesIO

import pytest
from PIL import Image, PngImagePlugin

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.application.query_intent import plan_lookup
from pharmacy_mcp.domain.models.appearance import Appearance
from pharmacy_mcp.infrastructure.providers.registry import ProviderRegistry
from pharmacy_mcp.infrastructure.providers.tw_graph import TaiwanGraphProvider
from pharmacy_mcp.infrastructure.storage.appearance import library, search
from pharmacy_mcp.infrastructure.storage.photo_archive import build, share, signature

SNAP = "c" * 64
URL = "https://mcp.fda.gov.tw/insert/shapeImg/aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa?c=o"
CODE = "衛署藥製字第000001號"


def frame(base=5, meta=False):
    pixels = bytes([base, 5, 12]) * 512 + bytes([240, base, 0]) * 512
    im = Image.frombytes("RGB", (32, 32), pixels)
    out = BytesIO()
    info = PngImagePlugin.PngInfo()
    if meta:
        info.add_text("Private", "synthetic")
    im.save(out, format="PNG", pnginfo=info)
    return out.getvalue()


@pytest.fixture
def graph(tmp_path):
    path = tmp_path / "graph.db"
    with closing(sqlite3.connect(path)) as db:
        db.executescript(
            "CREATE TABLE manifest(body);CREATE TABLE edges(row_no,permit,source,body);CREATE TABLE listed(id);"
        )
        db.execute(
            "INSERT INTO manifest VALUES (?)",
            (
                json.dumps(
                    {
                        "snapshot": SNAP,
                        "indexed_at": "fixture",
                        "schema": "tw-graph/1",
                        "sources": [
                            {"id": i, "url": f"https://example.org/{i}", "sha256": SNAP}
                            for i in [37, 42]
                        ],
                    }
                ),
            ),
        )
        for i, other in enumerate(["B", "8", "B;;;C"], 1):
            permit = CODE.replace("000001", f"{i:06}")
            db.execute("INSERT INTO listed VALUES (?)", (permit,))
            attrs = {
                "標註一": "A",
                "標註二": other,
                "形狀": "圓形",
                "顏色": "白",
                "刻痕": "無",
                "外觀尺寸": "9",
                "外觀圖檔連結": URL,
            }
            db.execute(
                "INSERT INTO edges VALUES (?,?,42,?)", (i, permit, json.dumps(attrs))
            )
            db.execute(
                "INSERT INTO edges VALUES (?,?,37,?)",
                (i, permit, json.dumps({"中文品名": "測試"})),
            )
        db.commit()
    return path


def ingest(graph, data, **kw):
    sha = hashlib.sha256(data).hexdigest()
    (graph.parent / sha).write_bytes(data)
    row = {
        "row": 1,
        "permit": CODE,
        "sha256": sha,
        "source": "original",
        "observed": "2026-12-18",
        "attribution": "synthetic",
        "locator": "fixture",
        "license": "CC0-1.0",
        "view": "front",
    }
    row.update(kw)
    path = graph.parent / "batch.json"
    path.write_text(json.dumps({"snapshot": SNAP, "records": [row]}))
    return build(graph, path, graph.parent)


def approve(graph, archive):
    path = graph.parent / "approval.json"
    path.write_text(
        json.dumps(
            [
                {
                    "record_sha256": archive["record_sha256"][0],
                    "reviewer": "fixture-review",
                    "rights_and_privacy_checked": True,
                    "package_checked": True,
                }
            ]
        )
    )
    return share(graph, path, graph.parent / "out")


async def test_host_keeps_candidates_local_and_ambiguous(graph):
    registry = ProviderRegistry()
    registry.register(TaiwanGraphProvider(graph))
    harness = PharmacyHarness(registry)
    result = await harness.query(
        "appearance", intent="appearance", context={"imprint": "A"}, limit=1
    )
    assert result.status.value == "partial" and len(result.sources) == 2
    data = result.data["provider_results"]["tw-graph"]
    assert (
        data["match_count"] == 2
        and data["truncated"]
        and data["resolution"] == "ambiguous"
    )
    assert (
        data["action"] == "STOP"
        and data["excluded_unaligned"] == 1
        and "permit" not in data["results"][0]
    )
    refused = await harness.query(
        "appearance", sources=["vector"], context={"photo": {}}
    )
    assert (
        refused.errors[0].code == "invalid_appearance_context"
        and not refused.data["providers_queried"]
    )
    unavailable = await harness.query(
        "appearance",
        intent="appearance",
        context={"photo": signature(frame()).model_dump(), "imprint": "A"},
    )
    assert unavailable.errors and not unavailable.data["provider_results"]


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {"shape": "圓形"},
        {"reverse": "A"},
        {"imprint": " "},
        {"photo": "file.png"},
        {"imprint": "A", "url": URL},
        {"imprint": "A", "patient_id": "x"},
        {"imprint": "A;;;B"},
        {"imprint": "https://example.org"},
    ],
)
def test_input_does_not_accept_urls_files_or_broad_color_search(bad):
    with pytest.raises(ValueError, match="Use query appearance"):
        plan_lookup("appearance", "appearance", bad)


def test_two_distinct_sides_and_literal_spelling(graph):
    hits = search(graph, Appearance(imprint="B", reverse="A", shape="圓形"), 3)
    assert hits["resolution"] == "candidate_only" and hits["results"][0]["tfda42"] == 1
    for criteria in (
        Appearance(imprint="a"),
        Appearance(imprint="A", reverse="A"),
        Appearance(imprint="A", color="藍"),
    ):
        assert search(graph, criteria, 3)["match_count"] == 0


def test_images_matching_and_verified_release(graph):
    original = frame()
    batch = ingest(graph, original)
    for img, kind in [(original, "same_digest"), (frame(7), "similar_frame")]:
        data = search(graph, Appearance(photo=signature(img)), 3)
        assert data["results"][0]["photos"][0]["match"] == kind
        assert data["action"] == "STOP" and "permit" not in data["results"][0]
    assert (
        search(graph, Appearance(photo=signature(frame(180))), 3)["resolution"]
        == "no_match"
    )
    assert (
        search(graph, Appearance(photo=signature(original), imprint="8"), 3)[
            "resolution"
        ]
        == "conflicting_observations"
    )
    with pytest.raises(ValueError):
        search(
            graph,
            Appearance(
                photo=signature(frame(7)).model_copy(
                    update={"sha256": signature(original).sha256}
                )
            ),
            3,
        )
    with pytest.raises(FileExistsError):
        ingest(graph, original)
    assert approve(graph, batch) == 1
    assert (graph.parent / "out" / signature(original).sha256).read_bytes() == original
    assert not (graph.parent / "out/catalog.sqlite").exists()


@pytest.mark.parametrize(
    "case", ["private", "metadata", "linked", "tampered", "stale", "unapproved"]
)
def test_local_only_or_changed_assets_never_export(graph, case):
    options = {
        "private": {"license": "private"},
        "linked": {
            "source": "tfda42",
            "license": "unverified",
            "locator": URL,
            "view": "source",
        },
    }.get(case, {})
    batch = ingest(graph, frame(meta=case == "metadata"), **options)
    if case == "tampered":
        (library(graph) / "sha256" / signature(frame()).sha256).write_bytes(frame(6))
    if case == "unapproved":
        batch["record_sha256"] = ["c" * 64]
    if case == "stale":
        with closing(sqlite3.connect(graph)) as db:
            db.execute("UPDATE manifest SET body=replace(body,?,?)", (SNAP, "b" * 64))
            db.commit()
        with pytest.raises(ValueError):
            search(graph, Appearance(photo=signature(frame())), 3)
    with pytest.raises(ValueError):
        approve(graph, batch)
    assert not (graph.parent / "out").exists()


def test_atomic_failure_and_decoder_guards(graph):
    for bad in (frame()[:-4], frame() + b"x", b"unreadable"):
        with pytest.raises((OSError, ValueError, SyntaxError)):
            signature(bad)
    with pytest.raises(ValueError):
        ingest(graph, frame(), row=2)
    with pytest.raises(ValueError):
        ingest(
            graph,
            frame(),
            source="tfda42",
            license="unverified",
            view="source",
            locator=URL + "x",
        )
    assert not library(graph).exists()


def test_same_appearance_outside_photo_library_is_retained_even_when_truncated(graph):
    # Another product, same declared attributes, opposite order of sides.
    with closing(sqlite3.connect(graph)) as db:
        attrs = json.loads(
            db.execute(
                "SELECT body FROM edges WHERE row_no=1 AND source=42"
            ).fetchone()[0]
        )
        attrs.update(標註一="B", 標註二="A", 外觀圖檔連結="")
        db.execute(
            "UPDATE edges SET body=? WHERE row_no=2 AND source=42", (json.dumps(attrs),)
        )
        db.commit()
    ingest(graph, frame())
    photo = Appearance(photo=signature(frame()), imprint="B", reverse="A")
    partial = search(graph, photo, 1)
    assert (
        partial["resolution"] == "ambiguous"
        and partial["truncated"]
        and partial["match_count"] == 2
    )
    both = search(graph, photo, 3)
    assert both["additional_lookalikes"] == 1 and both["action"] == "STOP"
    assert [item["basis"] for item in both["results"]] == [
        "photo",
        "same_listed_appearance",
    ]
    assert both["results"][1]["photos"] == []
