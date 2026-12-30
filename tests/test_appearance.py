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


def test_only_identical_double_color_can_be_collapsed(graph):
    from pharmacy_mcp.domain.models.appearance import aligned

    with closing(sqlite3.connect(graph)) as db:
        row = json.loads(
            db.execute(
                "SELECT body FROM edges WHERE source=42 AND row_no=1"
            ).fetchone()[0]
        )
        row["顏色"] = "白;;;白"
        db.execute(
            "UPDATE edges SET body=? WHERE source=42 AND row_no=1", (json.dumps(row),)
        )
        db.commit()
    before = dict(row)
    assert aligned(row)["顏色"] == "白" and row == before
    for color in ["白;;;藍", "白;;;白;;;白", ";;;", " 白;;; 白", "白;;白", "白;;;"]:
        assert aligned({**row, "顏色": color}) is None
    for field in ("標註一", "外觀尺寸", "外觀圖檔連結", "形狀", "刻痕"):
        assert aligned({**row, field: row[field] + ";;;" + row[field]}) is None
    ingest(graph, frame())
    result = search(
        graph, Appearance(imprint="B", color="白", photo=signature(frame())), 3
    )
    assert result["results"][0]["color_as_listed"] == "白;;;白"
    assert result["repeated_color_rows"] == 1 and result["excluded_with_imprint"] == 1
    assert result["action"] == "STOP"


async def test_form_disagreement_survives_truncation(graph):
    with closing(sqlite3.connect(graph)) as db:
        for i, form in enumerate(["錠劑", "腸溶膜衣錠"], 1):
            db.execute(
                "UPDATE edges SET body=json_set(body,'$.劑型',?) WHERE source=37 AND row_no=?",
                (form, i),
            )
        db.commit()
    registry = ProviderRegistry()
    registry.register(TaiwanGraphProvider(graph))
    result = await PharmacyHarness(registry).query(
        "appearance", intent="appearance", context={"imprint": "A"}, limit=1
    )
    page = result.data["provider_results"]["tw-graph"]
    assert page["multiple_listed_forms"] and page["truncated"]
    assert page["results"][0]["forms"] == ["錠劑"]
    assert any("不同劑型" in w for w in result.warnings)
    assert any("未對齊" in w for w in result.warnings)


async def test_different_codes_beyond_limit_cannot_be_merged(graph):
    with closing(sqlite3.connect(graph)) as db:
        db.execute(
            "UPDATE manifest SET body=json_insert(body,'$.sources[#]',json_object('id',43,'sha256',?,'url','https://example.org/43'))",
            (SNAP,),
        )
        for i, code in [(1, "123"), (1, "123"), (2, "123"), (2, "456")]:
            db.execute(
                "INSERT INTO edges VALUES (?,?,43,?)",
                (i, CODE.replace("000001", f"{i:06}"), json.dumps({"成分代碼": code})),
            )
        db.commit()
    registry = ProviderRegistry()
    registry.register(TaiwanGraphProvider(graph))
    result = await PharmacyHarness(registry).query(
        "appearance", intent="appearance", context={"imprint": "A"}, limit=1
    )
    page = result.data["provider_results"]["tw-graph"]
    assert page["ingredient_codes"] == "different" and page["truncated"]
    assert any("成分代碼集合" in w for w in result.warnings)
    assert any(ref.title == "TFDA export 43" for ref in result.sources)
    with closing(sqlite3.connect(graph)) as db:
        db.execute("UPDATE edges SET body='{}' WHERE source=43 AND row_no=2")
        db.commit()
    assert search(graph, Appearance(imprint="A"), 3)["ingredient_codes"] == "incomplete"


def test_public_cohort_keeps_source_denominators_and_holdouts():
    import runpy
    from pathlib import Path

    base = Path(__file__).resolve().parents[1]
    root = base / "docs/architecture/audits/tw-visual-20261218"
    report = json.loads((root / "cohort.json").read_bytes())
    lines = (root / "conflicts.jsonl").read_bytes()
    assert hashlib.sha256(lines).hexdigest() == report["conflicts_sha256"]
    groups = [json.loads(line) for line in lines.splitlines()]
    counted = runpy.run_path(str(base / "scripts/tw_appearance_cohort.py"))["counts"]
    assert (
        counted({tuple(g["key"]): g["members"] for g in groups})["collision_rows"]
        == 1518
    )
    assert len(groups) == report["after"]["collision_groups"] == 346
    assert sum(g["ingredient_codes"] == "different" for g in groups) == 264
    selected = [m["row"] for g in report["photo_groups"] for m in g["members"]]
    assert len(selected) == len(set(selected)) == 64
    assert len(report["recovered_rows"]) == 554
    assert (
        report["after"]["rows"] + sum(map(len, report["unresolved_by_field"].values()))
        == 6408
    )


def test_intake_index_only_and_unchanged_repeated_hash(graph):
    import runpy
    from pathlib import Path

    intake = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/tw_photo_intake.py")
    )["intake"]
    folder = graph.parent
    ingest(
        graph,
        frame(),
        source="tfda42",
        license="unverified",
        locator=URL,
        view="source",
    )
    cohort = folder / "cohort.json"
    cohort.write_text(
        json.dumps(
            {
                "snapshot": SNAP,
                "photo_groups": [
                    {
                        "members": [
                            {
                                "row": 2,
                                "permit": CODE.replace("000001", "000002"),
                                "locator": URL,
                            }
                        ]
                    }
                ],
            }
        )
    )
    (folder / "2").write_bytes(frame())
    output = folder / "intake"
    intake(graph, cohort, folder, "2026-12-18", output)
    assert json.loads((output / "status.json").read_bytes())["accepted"] == 1
    new = folder / "v2.db"
    new.symlink_to(graph)
    report = build(
        new,
        output / "batch.json",
        folder,
        row_files=True,
        index_only=True,
        base_graph=graph,
    )
    assert report["photos"] == 2 and not report["stores_originals"]
    assert not list((library(new) / "sha256").iterdir())
    assert (library(graph) / "sha256" / signature(frame()).sha256).exists()
    criteria = Appearance(photo=signature(frame()))
    result = search(new, criteria, 3)
    assert (
        result["catalog"]["same_digest_permits"] == 2
        and result["resolution"] == "conflicting_observations"
        and result["catalog"]["shared_reference_conflicts"] == ["appearance"]
        and not result["results"]
    )
    assert (
        search(new, Appearance(photo=signature(frame()), imprint="B"), 3)["resolution"]
        == "conflicting_observations"
    )
    with pytest.raises(ValueError):
        approve(new, report)


def test_no_visual_score_credit_for_duplicate_images_or_missing_targets():
    import runpy
    from pathlib import Path

    scoring = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/tw_visual_cases.py")
    )
    case = scoring["rank_case"]([(2, 5), (4, 1), (7, 4)], [5], 5)
    assert case["has_peer"] and case["other_group"] and not case["stopped"]

    class Unit:
        def __matmul__(self, other):
            return 1.0

    rows = {
        i: {
            "group": 1,
            "permit": str(i),
            "pixels": "same",
            "sha": str(i),
            "rgb": signature(frame()),
            "embedding": Unit(),
        }
        for i in (1, 2)
    }
    results = scoring["evaluate"](rows)
    assert results["eligible"] == 0 and results["no_peer"] == 2
    for summary in results["summary"].values():
        assert summary["no_peer_stopped"] == 2 and summary["nearest_peer"] == 0


def test_visual_receipts_do_not_drop_exclusions():
    from pathlib import Path

    root = (
        Path(__file__).resolve().parents[1]
        / "docs/architecture/audits/tw-visual-20261218"
    )
    status = json.loads((root / "status.json").read_bytes())
    batch = json.loads((root / "batch.json").read_bytes())
    results = json.loads((root / "visual-cases.json").read_bytes())
    assert status["planned"] == 64 == len(batch["records"]) + len(status["excluded"])
    assert (
        status["distinct_files"] == len({r["sha256"] for r in batch["records"]}) == 51
    )
    assert all(r["license"] == "unverified" for r in batch["records"])
    assert (
        results["batch_sha256"]
        == hashlib.sha256((root / "batch.json").read_bytes()).hexdigest()
    )
    assert results["eligible"] == 39 and results["no_peer"] == 24
    assert {r["row"] for r in results["observations"]} == {
        r["row"] for r in batch["records"]
    }


def test_pinned_fetch_checks_origins_changes_and_cache(tmp_path):
    import runpy
    from pathlib import Path

    import httpx

    tools = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/tw_photo_fetch.py")
    )
    fetch = tools["fetch_one"]
    assert len(tools["pinned"](False)) == 64 and len(tools["pinned"](True)) == 4
    payload = frame()
    sha = hashlib.sha256(payload).hexdigest()
    output = tmp_path / "1"
    calls = []

    def respond(request):
        calls.append(request.url)
        if len(calls) == 1:
            return httpx.Response(302, headers={"Location": "https://example.com"})
        return httpx.Response(200, content=payload)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        with pytest.raises(ValueError):
            fetch(client, URL.replace("mcp.fda.gov.tw", "example.com"), sha, output)
        assert fetch(client, URL, sha, output) == "http_302" and not output.exists()
        assert (
            fetch(client, URL, "0" * 64, output) == "source_changed"
            and not output.exists()
        )
        assert fetch(client, URL, sha, output) == "downloaded"
        assert fetch(client, URL, sha, output) == "cached"
        assert fetch(client, URL, "a" * 64, output) == "local_conflict"
        assert len(calls) == 3 and output.read_bytes() == payload


def test_intake_all_missing_keeps_audit_without_installable_batch(graph):
    import runpy
    from pathlib import Path

    intake = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/tw_photo_intake.py")
    )["intake"]
    plan = graph.parent / "plan.json"
    plan.write_text(
        json.dumps(
            {
                "snapshot": SNAP,
                "photo_groups": [
                    {"members": [{"row": 1, "permit": CODE, "locator": URL}]}
                ],
            }
        )
    )
    dest = graph.parent / "result"
    intake(graph, plan, graph.parent, "2026-12-18", dest)
    assert not (dest / "batch.json").exists()
    status = json.loads((dest / "status.json").read_bytes())
    assert status["planned"] == 1 and status["accepted"] == 0
    assert status["excluded"][0]["reason"] == "missing_or_unreadable"


def replace_appearance(graph, row, **fields):
    with closing(sqlite3.connect(graph)) as db:
        value = json.loads(
            db.execute(
                "SELECT body FROM edges WHERE source=42 AND row_no=?", (row,)
            ).fetchone()[0]
        )
        value.update(fields)
        db.execute(
            "UPDATE edges SET body=? WHERE source=42 AND row_no=?",
            (json.dumps(value), row),
        )
        db.commit()
    return value


def test_row_level_colors_and_links_are_never_zipped(graph):
    from pharmacy_mcp.domain.models.appearance import listed_appearance

    url2 = URL.replace("aaaa", "bbbb")
    raw = replace_appearance(
        graph, 1, 顏色="藍;;;透明", 外觀圖檔連結=URL + ";;;" + url2
    )
    for color in ("藍", "透明"):
        result = search(graph, Appearance(imprint="B", color=color), 3)
        entry = result["results"][0]
        assert entry["association"] == "row_only" and entry["color"] is None
        assert entry["color_as_listed"] == "藍;;;透明" and entry["listed_colors"] == [
            "藍",
            "透明",
        ]
        assert entry["source_link"] is None and entry["source_links"] == [URL, url2]
        assert result["row_only_matches"] == 1 and result["action"] == "STOP"
    assert search(graph, Appearance(imprint="B", color="綠"), 3)["match_count"] == 0
    for malformed in (URL + ";;;https://example.com", URL + ";;;" + URL, URL + ";;;"):
        assert listed_appearance({**raw, "外觀圖檔連結": malformed}) is None
    for color in ("白;;;", "白;;; 透明", "白;;透明"):
        assert listed_appearance({**raw, "顏色": color}) is None
    with pytest.raises(ValueError):
        ingest(graph, frame())
    ingest(
        graph,
        frame(),
        source="tfda42",
        license="unverified",
        view="source",
        locator=url2,
    )
    result = search(graph, Appearance(photo=signature(frame())), 1)
    assert result["results"][0]["association"] == "row_only"


def test_repeated_attributes_do_not_authorize_positional_pairs(graph):
    from pharmacy_mcp.domain.models.appearance import listed_appearance

    raw = replace_appearance(
        graph, 1, 形狀="圓形;;;圓形", 標註一="AB;;;AB", 顏色="白;;;粉"
    )
    entry = search(graph, Appearance(imprint="AB", reverse="B"), 3)["results"][0]
    assert entry["repeated_as_listed"]["標註一"] == "AB;;;AB"
    for k in ("形狀", "刻痕", "外觀尺寸", "標註一", "標註二"):
        assert listed_appearance({**raw, k: "X;;;Y"}) is None
    replace_appearance(graph, 1, 標註一="H1;;;H2")
    for criteria in [Appearance(imprint="H1", reverse="H2"), Appearance(imprint="H2")]:
        result = search(graph, criteria, 1)
        assert result["resolution"] == "unresolved_appearance" and result[
            "unresolved_tfda42"
        ] == [1]
        assert result["match_count"] == 0 and result["action"] == "STOP"


def test_frozen_tablet_challenge_counts_and_members():
    import runpy
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    selection = runpy.run_path(str(root / "scripts/tw_photo_plan.py"))
    assert selection["title_strength"]("測試錠１０毫克")[1] == 10
    for text in ("0.5MG/5ML", "錠 5mg+2mg", "不明", "10%"):
        assert selection["title_strength"](text) is None
    data = root / "docs/architecture/audits/tw-tablet-20261218"
    report = json.loads((data / "plan.json").read_bytes())
    groups = (data / "cases.jsonl").read_bytes()
    assert hashlib.sha256(groups).hexdigest() == report["cases_sha256"]
    assert (
        len(report["unresolved"]) == 26
        and sum(map(len, report["recovered_by_field"].values())) == 1112
    )
    assert report["counts"]["eligible_rows"] + len(report["unresolved"]) == 6408
    assert (
        report["counts"]["base_missing"] == 5199 and report["counts"]["queued"] == 6810
    )
    for g in map(json.loads, groups.splitlines()):
        a, b = g["members"]
        assert a["locator"] != b["locator"]
        if g["kind"] == "different_mg":
            assert (
                a["ingredient_code"] == b["ingredient_code"]
                and a["listed_mg"] != b["listed_mg"]
            )
            assert a["permit"] != b["permit"] and a["form"] == b["form"]
        else:
            assert g["kind"] == "same_permit" and a["permit"] == b["permit"]


def test_pinned_index_only_increment_checks_feature_bytes_and_link_position(graph):
    from pharmacy_mcp.infrastructure.storage.photo_archive import index_identity

    folder = graph.parent
    url2 = URL.replace("aaaa", "bbbb")
    replace_appearance(graph, 1, 外觀圖檔連結=URL + ";;;" + url2)
    payload = frame()
    (folder / "1-0").write_bytes(payload)
    (folder / "1-1").write_bytes(frame(8))

    def manifest(locator, data):
        path = folder / "images.json"
        ref = {
            "row": 1,
            "permit": CODE,
            "source": "tfda42",
            "locator": locator,
            "observed": "2026-12-18",
            "license": "unverified",
            "attribution": "test",
            "sha256": hashlib.sha256(data).hexdigest(),
            "view": "source",
        }
        path.write_text(json.dumps({"snapshot": SNAP, "records": [ref]}))
        return path

    receipt = build(
        graph, manifest(URL, payload), folder, index_only=True, link_files=True
    )
    pin = receipt["feature_fingerprint"]
    assert index_identity(graph)[2] == pin
    next_graph = folder / "next.db"
    next_graph.symlink_to(graph)
    with pytest.raises(ValueError, match="Duplicate public"):
        build(
            next_graph,
            manifest(URL, payload),
            folder,
            index_only=True,
            link_files=True,
            base_graph=graph,
            base_fingerprint=pin,
        )
    with pytest.raises(ValueError, match="digest mismatch"):
        build(
            next_graph,
            manifest(url2, payload),
            folder,
            index_only=True,
            link_files=True,
            base_graph=graph,
            base_fingerprint=pin,
        )
    batch = manifest(url2, frame(8))
    assert (
        build(
            next_graph,
            batch,
            folder,
            index_only=True,
            link_files=True,
            base_graph=graph,
            base_fingerprint=pin,
        )["photos"]
        == 2
    )
    assert not list((library(next_graph) / "sha256").iterdir())
    assert (
        search(next_graph, Appearance(photo=signature(payload)), 1)["catalog"]["photos"]
        == 2
    )
    with closing(sqlite3.connect(library(graph) / "catalog.sqlite")) as db:
        db.execute("UPDATE images SET grid=?", (signature(frame(10)).grid,))
        db.commit()
    third = folder / "third.db"
    third.symlink_to(graph)
    with pytest.raises(ValueError, match="feature fingerprint"):
        build(
            third,
            batch,
            folder,
            index_only=True,
            link_files=True,
            base_graph=graph,
            base_fingerprint=pin,
        )
    assert not library(third).exists()


async def test_dose_disagreement_is_checked_before_truncation(graph):
    with closing(sqlite3.connect(graph)) as db:
        db.execute(
            "UPDATE manifest SET body=json_insert(body,'$.sources[#]',json_object('id',43,'sha256',?,'url','https://example.org/43'))",
            (SNAP,),
        )
        for i in (1, 2):
            db.execute(
                "UPDATE edges SET body=? WHERE source=37 AND row_no=?",
                (json.dumps({"劑型": "膜衣錠", "中文品名": f"測試膜衣錠{i}毫克"}), i),
            )
            db.execute(
                "INSERT INTO edges VALUES (?,?,43,?)",
                (
                    i,
                    CODE.replace("000001", f"{i:06}"),
                    json.dumps({"成分代碼": "123", "含量": str(i), "含量單位": "MG"}),
                ),
            )
        db.commit()
    registry = ProviderRegistry()
    registry.register(TaiwanGraphProvider(graph))
    reply = await PharmacyHarness(registry).query(
        "appearance", intent="appearance", context={"imprint": "A"}, limit=1
    )
    result = reply.data["provider_results"]["tw-graph"]
    assert (
        result["truncated"]
        and result["different_listed_mg"]
        and result["action"] == "STOP"
    )
    assert any("毫克數" in w for w in reply.warnings)
    with closing(sqlite3.connect(graph)) as db:
        db.execute(
            "UPDATE edges SET body=json_set(body,'$.含量單位','MCG') WHERE source=43 AND row_no=1"
        )
        db.commit()
    assert search(graph, Appearance(imprint="A"), 1)["listed_mg_check"] == "incomplete"


def test_rollout_rejects_reordered_queue_and_changed_files(graph):
    import runpy
    from pathlib import Path

    methods = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/tw_photo_rollout.py")
    )
    changed = graph.parent / "bad.jsonl"
    changed.write_bytes(b"{}\n")
    with pytest.raises(ValueError, match="reordered"):
        methods["selected"](graph, changed, 0, 1)
    path = graph.parent / "1-0"
    path.write_bytes(frame())
    assert methods["inspect_image"](path, "1" * 64)[1] == "source_changed"
    assert methods["inspect_image"](path, None)[1] is None
    path.write_bytes(b"partial")
    assert methods["inspect_image"](path, None)[1] == "decode_failed"


def test_same_reference_distinct_strengths_stop_even_after_matching_a_mark(graph):
    folder = graph.parent
    shared = frame()
    ingest(
        graph, shared, source="tfda42", license="unverified", locator=URL, view="source"
    )
    other = folder / "conflict.db"
    other.symlink_to(graph)
    url2 = URL.replace("aaaa", "bbbb")
    replace_appearance(graph, 2, 外觀圖檔連結=url2)
    with closing(sqlite3.connect(graph)) as db:
        db.execute(
            "UPDATE manifest SET body=json_insert(body,'$.sources[#]',json_object('id',43,'sha256',?,'url','https://example.org/43'))",
            (SNAP,),
        )
        for i, mg in [(1, "4.5"), (2, "9")]:
            db.execute(
                "UPDATE edges SET body=? WHERE source=37 AND row_no=?",
                (json.dumps({"劑型": "錠劑", "中文品名": f"測試錠{mg}毫克"}), i),
            )
            db.execute(
                "INSERT INTO edges VALUES (?,?,43,?)",
                (
                    i,
                    CODE.replace("000001", f"{i:06}"),
                    json.dumps({"成分代碼": "0001", "含量": mg, "含量單位": "MG"}),
                ),
            )
        db.commit()
    descriptor = folder / "batch.json"
    raw = json.loads(descriptor.read_bytes())
    raw["records"][0].update(
        row=2, permit=CODE.replace("000001", "000002"), locator=url2
    )
    descriptor.write_text(json.dumps(raw))
    build(other, descriptor, folder, base_graph=graph, index_only=True)
    for img in (frame(), frame(7)):
        for args in ({}, {"imprint": "B"}, {"imprint": "8"}):
            result = search(other, Appearance(photo=signature(img), **args), 1)
            assert result["catalog"]["shared_reference_conflicts"] == [
                "appearance",
                "listed_mg",
            ]
            assert result["catalog"]["conflicting_tfda42"] == [1, 2]
            assert (
                result["action"] == "STOP"
                and result["resolution"] == "conflicting_observations"
            )
            assert result["listed_mg_check"] == "different" and not result["results"]


def test_distinct_mg_duplicate_never_scores_as_good_retrieval():
    import runpy
    from pathlib import Path

    script = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/tw_tablet_pairs.py")
    )
    classify = script["classify"]
    assert classify("same_permit", True, 0, 768) == "duplicate"
    assert classify("same_permit", False, 768, 768) == "retrieved"
    assert classify("different_mg", True, 0, 768) == "different_mg_returned"
    assert classify("different_mg", False, 769, 768) == "separated"
    totals = script["summary"]([{"kind": "different_mg", "missing": [[123, 0]]}])
    assert totals["different_mg"]["rgb8"] == {"incomplete": 1}


def test_tablet_audit_accounts_for_every_planned_link_and_preserves_conflicts():
    import runpy
    from pathlib import Path

    from pharmacy_mcp.infrastructure.storage.photo_archive import Batch

    script = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/tw_tablet_pairs.py")
    )
    root = script["ROOT"]
    plan = json.loads((root / "plan.json").read_bytes())
    data = (root / "batch.json").read_bytes()
    batch = Batch.model_validate_json(data)
    status = json.loads((root / "status.json").read_bytes())
    report = json.loads((root / "pairs.json").read_bytes())
    replay = json.loads((root / "stdio.json").read_bytes())
    cases = (root / "cases.jsonl").read_bytes()
    assert (
        batch.snapshot
        == plan["snapshot"]
        == status["snapshot"]
        == report["snapshot"]
        == replay["snapshot"]
    )
    assert (
        hashlib.sha256(data).hexdigest()
        == status["batch_sha256"]
        == report["batch_sha256"]
    )
    assert (
        hashlib.sha256(cases).hexdigest()
        == plan["cases_sha256"]
        == report["cases_sha256"]
    )
    refs = {r.locator: r for r in batch.records}
    excluded = {r["locator"]: r for r in status["issues"]}
    assert len(refs) == len(batch.records) == status["accepted"]
    assert len(excluded) == len(status["issues"]) == status["planned"] - len(refs)
    assert replay["images"] == plan["counts"]["base_indexed"] + len(refs)
    assert all(
        r.license == "unverified" and r.source == "tfda42" for r in refs.values()
    )
    assert len(report["results"]) == 294
    for i, (group, result) in enumerate(
        zip(map(json.loads, cases.splitlines()), report["results"], strict=True), 1
    ):
        assert result["case"] == i and group["kind"] == result["kind"]
        missing = []
        for item in group["members"]:
            url = item["locator"]
            if url in refs:
                ref = refs.pop(url)
                assert (ref.row, ref.permit) == (item["row"], item["permit"])
            else:
                issue = excluded.pop(url)
                assert issue["reason"] and issue["next"]
                missing.append([item["row"], item["part"]])
        assert result.get("missing", []) == missing
        if missing:
            assert "rgb8" not in result and "squeezenet" not in result
        else:
            for method, key, limit in (
                ("rgb8", "rgb_error_sum", 768),
                ("squeezenet", "cosine_distance_ppm", 50000),
            ):
                assert result[method] == script["classify"](
                    group["kind"], result["same_pixels"], result[key], limit
                )
    assert not refs and not excluded
    assert report["summary"] == script["summary"](report["results"])
    assert report["results"][137]["same_pixels"]
    assert len(replay["checks"]) == 8 and all(
        r["action"] == "STOP" for r in replay["checks"]
    )
    shared = [r for r in replay["checks"] if r["case"].startswith("shared")]
    assert len(shared) == 3 and all(
        r["mg_difference"]
        and r["count"] == 0
        and r["resolution"] == "conflicting_observations"
        for r in shared
    )
    other = next(r for r in replay["checks"] if r["case"] == "different_form_codes")
    assert other["count"] == 0 and set(other["reference_conflicts"]) == {
        "form",
        "ingredient_codes",
    }


def test_local_observations_require_exact_set_digest_and_pinned_index(graph):
    from pharmacy_mcp.infrastructure.storage.photo_archive import index_identity

    folder = graph.parent
    baseline = frame()
    ingest(
        graph,
        baseline,
        source="tfda42",
        license="unverified",
        locator=URL,
        view="source",
    )
    pin = index_identity(graph)[2]
    other = folder / "more.db"
    other.symlink_to(graph)
    url = URL.replace("aaaa", "bbbb")
    replace_appearance(graph, 2, 外觀圖檔連結=url)
    manifest = folder / "batch.json"
    content = json.loads(manifest.read_bytes())
    observed = signature(frame(8))
    content["records"][0].update(
        row=2,
        permit=CODE.replace("000001", "000002"),
        locator=url,
        sha256=observed.sha256,
    )
    manifest.write_text(json.dumps(content))
    kwargs = {"index_only": True, "base_graph": graph, "base_fingerprint": pin}
    with pytest.raises(ValueError, match="pinned"):
        build(other, manifest, folder, verified_signatures={})
    with pytest.raises(ValueError, match="Incomplete"):
        build(other, manifest, folder, verified_signatures={}, **kwargs)
    with pytest.raises(ValueError, match="digest mismatch"):
        build(
            other,
            manifest,
            folder,
            verified_signatures={observed.sha256: signature(baseline)},
            **kwargs,
        )
    result = build(
        other,
        manifest,
        folder,
        verified_signatures={observed.sha256: observed},
        **kwargs,
    )
    assert result["photos"] == 2 and not result["stores_originals"]
    assert not list((library(other) / "sha256").iterdir())
    assert search(other, Appearance(photo=observed), 1)["action"] == "STOP"


def test_checkpoint_retry_and_public_projection(graph, monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import tw_photo_collect as collect
    import tw_photo_finish as finish

    items = [
        {"row": n, "permit": CODE, "locator": URL, "part": 0} for n in (1, 2, 1947)
    ]
    data = frame()
    path = graph.parent / "original"
    path.write_bytes(data)
    info = collect.inspect(path)
    entries = [
        {"snapshot": SNAP, "n": n, "item": item, "observed": "2026-12-19"}
        for n, item in enumerate(items)
    ]
    entries[0].update(info)
    entries[1].update(reason="http_503")
    entries[2].update(info)
    raw = finish.jsonl(entries)
    first = collect.read_checkpoint(raw, SNAP, items)
    with pytest.raises(ValueError, match="checkpoint"):
        collect.read_checkpoint(raw + raw, SNAP, items)
    with pytest.raises(ValueError, match="checkpoint"):
        collect.read_checkpoint(raw, SNAP, items[::-1])
    with pytest.raises(ValueError, match="changed"):
        finish.load_pass(path, "a" * 64, SNAP, items)
    with pytest.raises(ValueError, match="incomplete"):
        finish.combine(first, {}, 4)
    with pytest.raises(ValueError, match="Retry"):
        finish.combine(first, {}, 3)
    with pytest.raises(ValueError, match="Retry"):
        finish.combine(first, {0: first[0]}, 3)
    rows = finish.combine(first, {1: {**first[1], "reason": "byte_limit"}}, 3)
    refs, features, public = finish.projection(rows, first, "b" * 64)
    assert len(refs) == len(features) == 1
    assert public[1]["previous_failure"] == "http_503"
    assert public[2]["reason"] == "source_changed"
    assert b"grid" not in finish.jsonl(public) and info[
        "grid"
    ].encode() not in finish.jsonl(public)
    entries[0]["width"] = 16000001
    with pytest.raises(ValueError, match="dimensions"):
        collect.read_checkpoint(finish.jsonl(entries), SNAP, items)


def capture_fixture(graph):
    import runpy
    from pathlib import Path

    run = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/tw_capture_study.py")
    )["evaluate"]
    folder = graph.parent
    for name in ("images", "evidence"):
        (folder / name).mkdir()

    def put(name, data):
        key = hashlib.sha256(data).hexdigest()
        (folder / name / key).write_bytes(data)
        return key

    def original(base):
        img = Image.new("RGB", (640, 640), (base, 5, 10))
        img.paste((240, base, 0), (0, 320, 640, 640))
        stream = BytesIO()
        img.save(stream, format="PNG")
        return put("images", stream.getvalue())

    samples = []
    for i, role in enumerate(("gallery", "known", "unseen"), 1):
        n = 2 if i == 3 else 1
        samples.append(
            {
                "role": role,
                "unit": f"U{i:05}",
                "device": "D001" if i == 1 else "D002",
                "session": f"S{i:05}",
                "lot": f"L{i:05}",
                "operator": "P001",
                "row": n,
                "permit": CODE.replace("000001", f"{n:06}"),
                "observed": "2026-12-19",
                "lighting": "diffuse",
                "background": "gray",
                "package_sha256": put("evidence", f"synthetic-package-{i}".encode()),
                "front": original(4 + i),
                "back": original(204 + i if i != 3 else 90),
            }
        )
    plan = {
        "protocol": "tw-capture-v1",
        "kind": "synthetic",
        "reviewer": "P002",
        "snapshot": SNAP,
        "unmodified": True,
        "package_and_lot_checked": True,
        "rights_and_privacy_checked": True,
        "captures": samples,
    }

    def evaluate():
        path = folder / "study.json"
        path.write_text(json.dumps(plan))
        return run(graph, path, folder)

    return plan, evaluate


def test_capture_cross_device_with_unseen_false_singleton_and_no_match(graph):
    plan, evaluate = capture_fixture(graph)
    result = evaluate()
    assert result["gallery_images"] == 2 and len(result["results"]) == 4
    assert result["groups"]["known"]["both_sides_at_3"] == 1
    unseen = result["groups"]["unseen/D002"]
    assert (
        unseen["wrong_singleton"] == 1
        and unseen["no_match"] == 1
        and unseen["target_at_10"] == 0
    )
    assert all(x["action"] == "STOP" for x in result["results"])
    assert plan["captures"][0]["front"] not in json.dumps(result)
    assert not library(graph).exists()


@pytest.mark.parametrize(
    "field", ["front", "device", "unit", "session", "lot", "package_sha256"]
)
def test_capture_refuses_gallery_leakage(graph, field):
    plan, evaluate = capture_fixture(graph)
    gallery, probe, _ = plan["captures"]
    probe[field] = gallery[field]
    with pytest.raises(ValueError, match="overlap|Reused|inconsistent"):
        evaluate()


def test_capture_refuses_unreviewed_or_changed_package(graph):
    plan, evaluate = capture_fixture(graph)
    plan["rights_and_privacy_checked"] = False
    with pytest.raises(ValueError):
        evaluate()
    plan["rights_and_privacy_checked"] = True
    plan["captures"][2]["role"] = "known"
    with pytest.raises(ValueError, match="unseen"):
        evaluate()
    plan["captures"][2]["role"] = "unseen"
    (graph.parent / "evidence" / plan["captures"][2]["package_sha256"]).write_bytes(
        b"changed"
    )
    with pytest.raises(ValueError, match="package evidence"):
        evaluate()


def test_capture_rejects_reencoded_copy_and_wrong_source(graph):
    plan, evaluate = capture_fixture(graph)
    first, probe, _ = plan["captures"]
    probe["row"] = 2
    with pytest.raises(ValueError, match="TFDA row"):
        evaluate()
    probe["row"] = 1
    folder = graph.parent / "images"
    stream = BytesIO()
    with Image.open(folder / first["front"]) as img:
        img.save(stream, format="PNG", compress_level=1)
    sha = hashlib.sha256(stream.getvalue()).hexdigest()
    assert sha != first["front"]
    (folder / sha).write_bytes(stream.getvalue())
    probe["front"] = sha
    with pytest.raises(ValueError, match="Duplicate decoded"):
        evaluate()


def test_device_pilot_plan_is_not_an_observed_study(graph):
    import runpy
    from collections import Counter
    from pathlib import Path

    api = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/tw_capture_study.py")
    )
    proposal = api["pilot_plan"]()
    assert proposal["kind"] == "plan_only" and proposal["images"] == 52
    roles = Counter(x["role"] for x in proposal["slots"])
    assert roles == {"gallery": 6, "known": 12, "unseen": 8}
    plan, _ = capture_fixture(graph)
    with pytest.raises(ValueError, match="complete r12 pilot"):
        api["check_plan"](api["CaptureStudy"].model_validate_json(json.dumps(plan)))


def test_expanded_replay_pins_catalog_and_conflict_receipts(graph):
    import runpy
    from pathlib import Path

    from pharmacy_mcp.infrastructure.storage.photo_archive import index_identity

    fn = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/tw_tablet_stdio.py")
    )["conflict_cases"]
    ingest(
        graph,
        frame(),
        source="tfda42",
        license="unverified",
        locator=URL,
        view="source",
    )
    catalog, grids, features = index_identity(graph)
    root = graph.parent
    raw = json.dumps(
        {
            "sha256": catalog.records[0].sha256,
            "different_appearance": True,
            "multiple_listed_forms": False,
            "ingredient_codes": "incomplete",
            "different_listed_mg": False,
        }
    ).encode()
    (root / "shared.jsonl").write_bytes(raw)
    (root / "summary.json").write_text(
        json.dumps(
            {
                "snapshot": SNAP,
                "features": features,
                "shared_sha256": hashlib.sha256(raw).hexdigest(),
                "shared_files_across_permits": 1,
            }
        )
    )
    cases, expected = fn(root, catalog, features, grids)
    assert expected[cases[0][0]] == {"appearance"}
    assert cases[0][1]["photo"] == signature(frame()).model_dump()
    with pytest.raises(ValueError, match="catalog"):
        fn(root, catalog, "c" * 64, grids)
    (root / "shared.jsonl").write_bytes(raw + b"\n")
    with pytest.raises(ValueError, match="Changed"):
        fn(root, catalog, features, grids)


def test_r_permit_is_exactly_graph_bound_and_does_not_enable_tw_core(graph):
    from pharmacy_mcp.domain.models.appearance import PhotoRecord
    from pharmacy_mcp.domain.models.tw_core import valid_code

    permit = "衛署藥輸字第R00063號"
    assert not valid_code("fda", permit)
    data = frame()
    values = {
        "row": 1,
        "permit": permit,
        "source": "tfda42",
        "locator": URL,
        "observed": "2026-12-19",
        "license": "unverified",
        "attribution": "test",
        "sha256": hashlib.sha256(data).hexdigest(),
        "view": "source",
    }
    for other in (
        "R00063",
        "衛署藥輸字第R000063號",
        "衛署藥輸字第r00063號",
        "衛署藥輸字第A00063號",
        "任意字第R00063號",
    ):
        with pytest.raises(ValueError):
            PhotoRecord.model_validate({**values, "permit": other})
    manifest = graph.parent / "r.json"
    manifest.write_text(json.dumps({"snapshot": SNAP, "records": [values]}))
    (graph.parent / values["sha256"]).write_bytes(data)
    with pytest.raises(ValueError, match="Unknown, unlisted"):
        build(graph, manifest, graph.parent, index_only=True)
    with closing(sqlite3.connect(graph)) as db:
        db.execute("UPDATE listed SET id=? WHERE id=?", (permit, CODE))
        db.execute("UPDATE edges SET permit=? WHERE permit=?", (permit, CODE))
        db.commit()
    receipt = build(graph, manifest, graph.parent, index_only=True)
    assert receipt["photos"] == 1
    assert search(graph, Appearance(photo=signature(data)), 1)["action"] == "STOP"


def test_final_image_audit_accounts_for_every_link_and_shared_conflict():
    from collections import Counter, defaultdict
    from pathlib import Path

    from pharmacy_mcp.infrastructure.storage.photo_archive import Batch

    audits = Path(__file__).resolve().parents[1] / "docs/architecture/audits"
    root = audits / "tw-images-20261219"
    stats = json.loads((root / "summary.json").read_bytes())
    old = audits / "tw-tablet-20261218"
    replay = json.loads((root / "stdio.json").read_bytes())
    assert replay["features"] == stats["features"]
    assert (
        stats["prior_features"]
        == json.loads((old / "stdio.json").read_bytes())["features"]
    )
    assert stats["license"] == "unverified"
    groups = defaultdict(set)
    urls = set()
    rows = set()
    for source in [
        audits / "tw-appearance-20261218.json",
        audits / "tw-visual-20261218/batch.json",
        old / "batch.json",
    ]:
        batch = Batch.model_validate_json(source.read_bytes())
        assert batch.snapshot == stats["snapshot"] == replay["snapshot"]
        for ref in batch.records:
            urls.add(ref.locator)
            rows.add(ref.row)
            groups[ref.sha256].add(ref.row)
    assert len(urls) == stats["before"]["links"] == 631

    def read(name):
        data = (root / f"{name}.jsonl").read_bytes()
        assert hashlib.sha256(data).hexdigest() == stats[f"{name}_sha256"]
        assert b'"grid"' not in data
        return list(map(json.loads, data.splitlines()))

    records = read("records")
    issues = read("issues")
    assert len(records) == stats["planned"] == 6247
    assert [x for x in records if "reason" in x] == issues
    assert len(records) - len(issues) == stats["accepted"] == 6025
    assert (
        Counter(x["reason"] for x in issues)
        == stats["failures"]
        == {"byte_limit": 107, "frame_limit": 115}
    )
    assert {x["locator"] for x in records[6222:-1]} == {
        x["locator"] for x in json.loads((old / "status.json").read_bytes())["issues"]
    }
    assert (
        records[-1]["row"] == 1947
        and records[-1]["sha256"]
        == json.loads((audits / "tw-visual-20261218/status.json").read_bytes())[
            "excluded"
        ][0]["sha256"]
    )
    for n, r in enumerate(records):
        assert n == r["n"] and r["locator"] not in urls
        urls.add(r["locator"])
        if "reason" in r:
            assert r["next"]
            if r["reason"] == "frame_limit":
                assert r["width"] * r["height"] > 16_000_000
            else:
                assert "sha256" not in r
            continue
        assert 0 < r["bytes"] <= 20_000_000 and r["width"] * r["height"] <= 16_000_000
        groups[r["sha256"]].add(r["row"])
        rows.add(r["row"])
    assert len(urls) == stats["denominators"]["links"] == 6878
    assert (
        len(urls) - len(issues) == replay["images"] == stats["after"]["links"] == 6656
    )
    assert len(rows) == stats["after"]["rows"] == 6197
    assert len(groups) == stats["after"]["files"] == 6564
    shared = read("shared")
    assert len(shared) == stats["shared_files_across_permits"] == 74
    assert {x["sha256"]: set(x["rows"]) for x in shared} == {
        sha: g for sha, g in groups.items() if len(g) > 1
    }
    conflicts = {
        f"conflict_{x['sha256']}"
        for x in shared
        if x["different_appearance"]
        or x["multiple_listed_forms"]
        or x["ingredient_codes"] == "different"
        or x["different_listed_mg"]
    }
    assert len(conflicts) == 28
    assert {x["case"] for x in replay["checks"][8:]} == conflicts
    assert all(x["action"] == "STOP" for x in replay["checks"])
    assert all(
        x["resolution"] == "conflicting_observations" and x["count"] == 0
        for x in replay["checks"][8:]
    )


def test_local_photo_stdin_never_routed_or_retried(graph, monkeypatch, capsys):
    import sys
    from types import SimpleNamespace

    from pharmacy_mcp.config import settings
    from pharmacy_mcp.presentation.cli import run_cli

    data = frame()
    ingest(
        graph, data, source="tfda42", license="unverified", locator=URL, view="source"
    )
    monkeypatch.setattr(settings, "tw_graph_path", str(graph))

    def feed(payload):
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=BytesIO(payload)))

    feed(data)
    args = [
        "appearance",
        "--intent",
        "appearance",
        "--photo-stdin",
        "--format",
        "json_compact",
    ]
    for invalid in (
        ["abc", "--photo-stdin"],
        args + ["--source", "rxnorm"],
        args + ["--context-json", '{"photo":{}}'],
    ):
        with pytest.raises(SystemExit):
            run_cli(invalid)
        assert sys.stdin.buffer.tell() == 0
    capsys.readouterr()
    assert run_cli(args) == 0
    text = capsys.readouterr().out
    assert signature(data).grid not in text and "STOP" in text and "same_digest" in text
    feed(b"not a photo")
    with pytest.raises(SystemExit):
        run_cli(args + ["--context-json", '{"imprint":"A"}'])
    error = capsys.readouterr()
    assert not error.out and "Image rejected" in error.err


def test_oversize_maintenance_is_separate_from_host_decoding(tmp_path, monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import tw_large_index as index
    import tw_large_photos as large

    data = frame()
    sha = hashlib.sha256(data).hexdigest()
    path = tmp_path / "input"
    path.write_bytes(data)
    result = large.derive(path, sha)
    assert result["grid"] == signature(data).grid and result["proxy"]["sha256"] != sha
    with pytest.raises(ValueError, match="source_changed"):
        large.derive(path, SNAP)
    monkeypatch.setattr(large, "PIXELS", 16)
    with pytest.raises(ValueError, match="frame_limit"):
        large.derive(path, sha)
    grouped = large.sources()
    assert len(grouped) == 222
    row = {
        "item": grouped[0],
        "observed": "2026-12-30",
        "sha256": sha,
        "bytes": len(data),
        **result,
    }
    refs, _, public = index.project([row])
    assert len(refs) == 1 and refs[0].license == "unverified"
    assert not {"proxy", "grid", "reason"} & set(public[0])
    row["item"] = next(x for x in grouped if "sha256" in x)
    refs, _, public = index.project([row])
    assert not refs and public[0]["reason"] == "source_changed"
    assert public[0]["previous_sha256"] == row["item"]["sha256"]


def test_large_origin_bounded_get_rejects_truncation_and_redirects(
    tmp_path, monkeypatch
):
    from pathlib import Path

    import httpx

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import tw_large_photos as large

    item = large.sources()[0]

    def request(code, headers, body=b""):
        with httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(code, headers=headers, content=body)
            )
        ) as client:
            return large.fetch(client, item, tmp_path / str(code))

    assert request(302, {"Location": "https://example.org/"})["reason"] == "http_302"
    assert (
        request(200, {"Content-Length": str(large.LIMIT + 1)})["reason"] == "byte_limit"
    )
    assert request(200, {"Content-Length": "999"}, b"small") == {"reason": "incomplete"}
    with pytest.raises(ValueError, match="fetch"):
        large.collect(tmp_path, False)


def test_appearance_agent_metrics_do_not_count_nonvisual_matches(monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from tw_large_replay import measure, metrics

    photo = signature(frame()).model_dump()
    page = {
        "action": "STOP",
        "results": [{"tfda42": 2, "basis": "photo"}],
        "truncated": False,
        "different_listed_mg": False,
        "resolution": "candidate_only",
        "match_count": 1,
        "catalog": {"shared_reference_conflicts": [], "version": "catalog"},
    }
    reply = SimpleNamespace(
        status=SimpleNamespace(value="partial"),
        errors=[],
        sources=[
            SimpleNamespace(title=x) for x in ("TFDA export 42", "Local photo catalog")
        ],
        data={"provider_results": {"tw-graph": page}},
        model_dump_json=lambda: "{}",
    )

    def score():
        return measure(
            reply,
            {"n": 0, "row": 1, "permit": CODE},
            {1: CODE, 2: "other"},
            "catalog",
            photo,
        )

    assert score()["wrong_singleton"]
    page["results"] = [{"tfda42": 1, "basis": "same_listed_appearance"}]
    assert not score()["rank"]
    page["results"][0]["basis"] = "photo"
    assert metrics([score()])["target_top3"] == 1
    page["action"] = "select"
    with pytest.raises(ValueError, match="unsafe"):
        score()


async def test_similar_singleton_requires_independent_marking_and_stop(graph):
    ingest(graph, frame())
    registry = ProviderRegistry()
    registry.register(TaiwanGraphProvider(graph))
    app = PharmacyHarness(registry)
    for base, extra in ((5, {}), (7, {}), (7, {"imprint": "B"})):
        reply = await app.query(
            "appearance",
            intent="appearance",
            context={"photo": signature(frame(base)).model_dump(), **extra},
            limit=1,
        )
        page = reply.data["provider_results"]["tw-graph"]
        assert page["match_count"] == 1 and page["action"] == "STOP"
        assert page["catalog"]["similarity_only"] == (base == 7)
        assert page["catalog"]["imprint_supplied"] == bool(extra)
        assert any("即使只剩一筆" in x for x in reply.warnings) == (base == 7)
        assert any("不可從候選反填" in x for x in reply.warnings) == (
            base == 7 and not extra
        )
    result = await app.query(
        "appearance",
        intent="appearance",
        context={"photo": signature(frame(7)).model_dump(), "imprint": "other"},
    )
    page = result.data["provider_results"]["tw-graph"]
    assert page["resolution"] == "conflicting_observations" and not page["results"]
    assert not page["catalog"]["similarity_only"]


def test_large_audit_reconciles_frozen_sources_and_agent_decisions(monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from tw_large_photos import ISSUES, ROOT, sources
    from tw_large_replay import metrics

    folder = ROOT.with_name("tw-images-20261230")
    info = json.loads((folder / "summary.json").read_bytes())
    old = json.loads((ROOT / "summary.json").read_bytes())
    assert info["prior_issues_sha256"] == ISSUES
    assert info["prior_features"] == old["features"]
    assert info["before"] == old["after"]
    assert info["denominators"] == old["denominators"]

    def read(name):
        raw = (folder / f"{name}.jsonl").read_bytes()
        assert hashlib.sha256(raw).hexdigest() == info[f"{name}_sha256"]
        assert b'"grid"' not in raw and b'"proxy"' not in raw
        return [json.loads(line) for line in raw.splitlines()]

    records = read("records")
    assert len(records) == info["planned"] == 222
    assert read("issues") == [r for r in records if "reason" in r]
    assert len(read("shared")) == info["shared_files_across_permits"]
    accepted = []
    for item, row in zip(sources(), records, strict=True):
        assert all(item[k] == row[k] for k in ("n", "permit", "row", "part", "locator"))
        assert row["previous_reason"] == item["reason"]
        assert row.get("previous_sha256") == item.get("sha256")
        if "reason" in row:
            assert row["next"]
            continue
        assert len(bytes.fromhex(row["sha256"])) == 32
        assert row["sha256"] == item.get("sha256", row["sha256"])
        accepted.append(row["n"])
    assert (
        len(accepted)
        == info["accepted"]
        == info["after"]["links"] - info["before"]["links"]
    )

    replay = json.loads((folder / "replay.json").read_bytes())
    assert replay["features"] == info["features"]
    assert replay["planned"] - replay["unavailable"] == len(accepted)
    results = replay["results"]
    marked = [x["n"] for x in results["after_marked"]]
    assert set(marked) <= set(accepted)
    for phase in (
        "before_proxy",
        "before_marked",
        "after_proxy",
        "after_exact",
        "after_marked",
    ):
        checks = results[phase]
        assert [x["n"] for x in checks] == (
            marked if phase.endswith("marked") else accepted
        )
        assert all(x["action"] == "STOP" for x in checks)
        assert replay["summary"][phase] == metrics(checks)
        if phase.endswith("proxy"):
            assert replay["summary"][phase + "_paired"] == metrics(
                [x for x in checks if x["n"] in marked]
            )
    errors = [x for x in results["before_proxy"] if x["wrong_singleton"]]
    assert {x["n"] for x in errors} == {2722, 4954}
    assert all(
        x["similarity_warning"] and x["n"] in replay["prior_unseen"] for x in errors
    )
    assert replay["summary"]["after_proxy_paired"]["other_permit_in_top3"] == 18
    assert replay["summary"]["after_marked"]["other_permit_in_top3"] == 0
    stdio = json.loads((folder / "stdio.json").read_bytes())
    assert stdio["features"] == replay["features"]
    assert len(stdio["checks"]) == 36
    assert all(x["action"] == "STOP" for x in stdio["checks"])
    assert all(
        x["resolution"] == "conflicting_observations" and not x["count"]
        for x in stdio["checks"][8:]
    )
    assert sum(map(len, results.values())) + len(stdio["checks"]) == 370
