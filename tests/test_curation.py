"""Recomputed curation priorities and failure cases, no network or model."""

import runpy
from copy import deepcopy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
OPS = runpy.run_path(str(ROOT / "scripts/curation.py"))
AUDITS = ROOT / "docs/architecture/audits"
BASE = AUDITS / "tw-profile-expanded-r4-v3.json"


@pytest.fixture(autouse=True)
def script_path(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))


def test_coverage_is_per_permit_and_multi_code_bundles_are_not_double_counted():
    report, _ = OPS["read"](BASE)
    result = OPS["queue"](report)
    assert result["codes"][0] == {
        "code": "2820000450",
        "rows": 538,
        "affected": 455,
        "single_gap": 39,
    }
    assert (
        len(result["manual_review"])
        + sum(r["possible_permits"] for r in result["bundles"])
        == 809
    )
    assert result["bundles"][0]["possible_permits"] == 52
    assert "衛署藥製字第013666號" in result["manual_review"]


def test_gate_rejects_unbound_counts_source_drift_and_permit_swaps():
    report, digest = OPS["read"](BASE)
    after = deepcopy(report)
    after["delta"] = {
        "baseline_sha256": digest,
        "before": report["mapping"],
        "resolved": [],
        "regressed": [],
    }
    valid = OPS["gate"]
    valid(report, after, digest)
    with pytest.raises(ValueError, match="unbound"):
        valid(report, after, "0" * 64)
    for field in ("snapshot", "cohort_sha256"):
        with pytest.raises(ValueError, match="Incomparable"):
            valid(report, {**after, field: "0" * 64}, digest)
    with pytest.raises(ValueError, match="source"):
        valid(
            report,
            {**after, "source": {**report["source"], "sha256": "a" * 64}},
            digest,
        )
    with pytest.raises(ValueError, match="totals"):
        valid(report, {**after, "mapping": {"mapped": 1402}}, digest)
    after["delta"]["resolved"] = [after["gaps"][0]["permit"]]
    after["gaps"][0]["permit"] = "another"
    after["delta"]["regressed"] = ["another"]
    with pytest.raises(ValueError, match="regressed"):
        valid(report, after, digest)


def test_phase3_before_and_after_are_pinned():
    prior, digest = OPS["read"](BASE)
    current, _ = OPS["read"](AUDITS / "tw-profile-gaps-r4-v4.json")
    result = OPS["gate"](prior, current, digest)
    assert len(result["resolved"]) == 64 and not result["regressed"]
    assert current["mapping"] == {"mapped": 657, "ambiguous": 11, "incomplete": 734}
    assert "衛署藥製字第011929號" in OPS["queue"](current)["manual_review"]


def test_current_binding_rejects_stale_profiles_or_hidden_open_questions():
    report, _ = OPS["read"](AUDITS / "tw-profile-gaps-r4-v94.json")
    queue, _ = OPS["read"](AUDITS / "ddi-20261215-azole-statin-queue.json")
    bound = OPS["bind_current"](report, queue)
    assert bound["status"] == "bound_unreviewed"
    with pytest.raises(ValueError, match="Profile"):
        OPS["bind_current"](OPS["read"](BASE)[0], queue)
    with pytest.raises(ValueError, match="DDI queue"):
        OPS["bind_current"](report, {**queue, "snapshot": "0" * 64})
    changed = deepcopy(queue)
    changed["pending"][0]["linked_pmids"].append("999999")
    with pytest.raises(ValueError, match="open questions"):
        OPS["bind_current"](report, changed)
    queue["pending"].pop()
    with pytest.raises(ValueError, match="open questions"):
        OPS["bind_current"](report, queue)


def test_packages_require_matching_data_not_just_filenames(tmp_path):
    check = runpy.run_path(str(ROOT / "scripts/audit_release_artifacts.py"))[
        "_verify_data"
    ]
    name = "pharmacy_mcp/data/tw_profile_mechanisms_20261214b.json"
    target = tmp_path / name
    target.parent.mkdir(parents=True)
    target.write_bytes(b"frozen")
    assert not check({name: b"frozen"}, tmp_path)
    for files in ({}, {name: b"stale"}, {name: b"frozen", "other.json": b"extra"}):
        assert check(files, tmp_path)


def test_database_coverage_rejects_swapped_permits_and_hidden_losses(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    checks = runpy.run_path(str(ROOT / "scripts/tw_completeness.py"))
    historical = {"listed": {"a", "b"}, "atc": {"a"}}
    with pytest.raises(ValueError, match="cohort"):
        checks["compare"](historical, {"listed": {"a", "c"}, "atc": {"a"}})
    with pytest.raises(ValueError, match="regression"):
        checks["compare"](historical, {"listed": {"a", "b"}, "atc": {"b"}})
    report, _ = OPS["read"](AUDITS / "tw-20261214-completeness.json")
    assert report["blockers"] == checks["blockers"](report)
    assert report["status"] == "incomplete"
    assert (
        report["all_raw_rows_have_unambiguous_code_name"]
        == report["profile_cohort"]
        == 1402
    )
    assert report["blockers"]["unresolved_profiles"] == 649
    assert report["blockers"]["reviewed"] == 22281
    assert report["blockers"]["endpoint"] == 8 and report["blockers"]["signal"] == 6
    assert report["retained_exports"] == [36, 37]
    assert report["blockers"]["unlinked_pairs"] == 7
    assert report["nhi"]["source_changed"] is False
    for key, name in [
        ("after", "tw-20261214-r5.json"),
        ("before", "tw-20261213-r4.json"),
    ]:
        snapshot, _ = OPS["read"](AUDITS / name)
        assert report[key] == snapshot["manifest"]["snapshot"]
    for key, name in [
        ("profile_report_sha256", "tw-profile-gaps-r4-v5.json"),
        ("queue_sha256", "ddi-20261214-revisit-queue.json"),
    ]:
        assert report[key] == OPS["read"](AUDITS / name)[1]


def test_release_excludes_local_reconciliation_files():
    check = runpy.run_path(str(ROOT / "scripts/audit_release_artifacts.py"))[
        "_forbidden_name_errors"
    ]
    assert (
        len(
            check(
                "package",
                [
                    "pkg/local/worklist.json",
                    "pkg/verified_pages/permit",
                    "pkg/authorized-pages/permit",
                ],
                strip_root=True,
            )
        )
        == 3
    )
    assert not check(
        "package",
        ["pkg/docs/architecture/audits/tw-20261214-completeness.json"],
        strip_root=True,
    )


def test_duplicate_triage_distinguishes_form_variants_from_equal_rows(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    classify = runpy.run_path(str(ROOT / "scripts/tw_duplicate_review.py"))["classify"]
    row = {"含量": "500", "含量單位": "MG", "含量描述": "", "處方標示": "白色錠"}
    assert classify([row, row]) == "identical_fields"
    assert classify([row, {**row, "處方標示": "黃色錠"}]) == "different_bases"
    assert classify([row, {**row, "含量": "250"}]) == "different_quantity_fields"
    with pytest.raises(ValueError):
        classify([row])


def test_gap_history_preserves_frozen_rows_and_rejects_changed_indices(
    tmp_path, monkeypatch
):
    import json

    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import tw_gap_history as history

    raw = history.history_bytes(AUDITS)
    (tmp_path / history.HISTORY).write_bytes(raw)
    for name in history.REPORTS:
        restored = history.read_report(tmp_path, name)
        if (AUDITS / name).exists():
            assert restored == (AUDITS / name).read_bytes()
        (tmp_path / name).write_bytes(restored)
    assert history.pack(tmp_path) == raw
    # The Git checkout can build the pinned index from individual reports alone.
    (tmp_path / history.HISTORY).unlink()
    assert history.history_bytes(tmp_path) == raw
    future = tmp_path / f"tw-profile-gaps-r4-v{history.LAST_VERSION + 1}.json"
    future.write_bytes(b"{}")
    with pytest.raises(ValueError, match="Unindexed gap"):
        history.history_bytes(tmp_path)
    future.unlink()
    changed_report = tmp_path / history.REPORTS[-1]
    frozen = changed_report.read_bytes()
    changed_report.write_bytes(
        frozen.replace(b'"indexed_at": "', b'"indexed_at": "other-')
    )
    with pytest.raises(ValueError, match="Changed history archive"):
        history.history_bytes(tmp_path)
    changed_report.write_bytes(frozen)
    (tmp_path / history.HISTORY).write_bytes(raw)
    name = history.REPORTS[0]
    changed = json.loads(raw)
    indices = changed["reports"][name]["report"]["gaps"]
    indices.reverse()
    with pytest.raises(ValueError, match="Changed historical"):
        history.restore(changed, name)
    indices[0] = -1
    with pytest.raises(ValueError, match="Bad historical"):
        history.restore(changed, name)
    del changed["reports"][name]
    with pytest.raises(ValueError, match="Missing"):
        history.verify(history.encode(changed), tmp_path)
    # Both the source and its digest now agree, but the delta names a different baseline.
    latest = history.REPORTS[-1]
    original = (tmp_path / latest).read_bytes()
    broken = json.loads(original)
    broken["delta"]["baseline_sha256"] = "0" * 64
    (tmp_path / latest).write_bytes(history.encode(broken))
    with pytest.raises(ValueError, match="unbound delta"):
        history.pack(tmp_path)
    (tmp_path / latest).write_bytes(original)
    (tmp_path / name).write_bytes(b"changed")
    assert history.read_report(tmp_path, name) == b"changed"
    with pytest.raises(ValueError, match="differs"):
        history.verify(raw, tmp_path)


def test_history_binds_latest_baseline_and_rejects_self_consistent_edits(
    tmp_path, monkeypatch
):
    import json
    from hashlib import sha256

    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import tw_gap_history as history

    path = tmp_path / history.HISTORY
    path.write_bytes(history.history_bytes(AUDITS))
    latest = history.REPORTS[-1]
    assert latest == "tw-profile-gaps-r4-v94.json"
    restored, _ = OPS["read"](tmp_path / latest)
    by_permit = {row["permit"]: row for row in restored["gaps"]}
    assert "衛署藥製字第001343號" not in by_permit
    assert "衛署藥製字第032024號" not in by_permit
    assert "衛署藥製字第006130號" not in by_permit
    assert "衛部藥製字第060432號" not in by_permit
    assert "衛署藥製字第033026號" not in by_permit
    assert "衛署藥製字第048647號" not in by_permit
    assert "衛署藥製字第019401號" not in by_permit
    assert "衛署藥製字第031051號" not in by_permit
    assert "excipient_letter" in by_permit["衛署藥製字第055050號"]["stop_reasons"]
    assert "single_flavor_only" in by_permit["衛署藥製字第039977號"]["stop_reasons"]
    assert "unclear_strength" in by_permit["衛署藥製字第052574號"]["stop_reasons"]
    assert restored["mapping"] == {"mapped": 1231, "ambiguous": 86, "incomplete": 85}
    assert not restored["delta"]["resolved"] and "衛署藥製字第049170號" not in by_permit
    assert "name_conflict" in by_permit["衛署藥製字第027096號"]["stop_reasons"]
    assert (
        not restored["delta"]["regressed"] and "衛署藥製字第017299號" not in by_permit
    )
    for number in ("042367", "044808", "034818"):
        assert "missing_basis" in by_permit[f"衛署藥製字第{number}號"]["stop_reasons"]
    assert "衛署藥製字第020125號" not in by_permit
    assert "duplicate_ingredient" in by_permit["衛署藥製字第049524號"]["stop_reasons"]
    assert "內衛藥製字第003159號" not in by_permit
    assert "衛署藥製字第040707號" in by_permit
    assert "衛署藥製字第017425號" not in by_permit
    assert "active_boundary" in by_permit["內衛藥製字第009495號"]["stop_reasons"]
    assert "extract_specification" in by_permit["衛署藥製字第011879號"]["stop_reasons"]
    for k in ("031056", "042436", "043792"):
        assert f"衛署藥製字第{k}號" not in by_permit
    assert "衛署藥製字第037172號" not in by_permit
    assert "unclear_permit" in by_permit["衛署藥製字第031698號"]["stop_reasons"]
    assert "衛署藥製字第038624號" not in by_permit
    assert "衛署藥製字第042079號" not in by_permit
    assert "衛署藥製字第052586號" not in by_permit
    for k in ("005127", "013908", "015469", "017127", "018361", "031494"):
        assert "spelling" in by_permit[f"衛署藥製字第{k}號"]["stop_reasons"]
    assert "衛署藥製字第051525號" not in by_permit
    for p in ("衛署藥製字第055022號", "衛署藥製字第057301號", "衛署藥輸字第024438號"):
        assert "unresolved_day_night" in by_permit[p]["stop_reasons"]
    assert "衛署藥製字第041470號" not in by_permit
    for permit, stop in {
        "內衛藥製字第013446號": "foreign_permit",
        "內衛藥製字第015650號": "calcium_form",
        "衛署藥製字第003290號": "salt_and_hydrate",
        "衛署藥製字第033974號": "fluidextract_name",
        "衛署藥製字第040970號": "pack_precision",
        "衛署藥製字第041392號": "amino_acid_basis",
        "衛署藥製字第003971號": "insert_conflict",
        "衛署藥製字第040707號": "role_conflict",
        "衛署藥製字第022197號": "partial_page",
        "衛署藥輸字第025742號": "missing_label_ingredient",
        "衛署藥製字第035004號": "potency_basis",
        "衛署藥製字第028346號": "spelling",
        "內衛成製字第003343號": "spelling",
        "內衛成製字第003774號": "extra_label_ingredient",
    }.items():
        assert stop in by_permit[permit]["stop_reasons"]
    assert "內衛藥製字第000050號" not in by_permit
    assert "extra_label_ingredient" in by_permit["內衛成製字第000141號"]["stop_reasons"]
    assert "missing_sachet_panel" in by_permit["衛部藥輸字第028248號"]["stop_reasons"]
    for permit in ("衛署藥製字第010648號", "內衛藥製字第010317號"):
        assert "spelling" in by_permit[permit]["stop_reasons"]
    assert "extra_label_ingredient" in by_permit["衛署藥製字第027415號"]["stop_reasons"]
    assert "stereochemistry" in by_permit["衛署藥製字第000977號"]["stop_reasons"]
    assert "衛署藥製字第048194號" not in by_permit
    assert "衛署藥輸字第025057號" not in by_permit
    assert "missing_sachet_panel" in by_permit["衛署藥輸字第025415號"]["stop_reasons"]
    assert "衛署藥輸字第024428號" not in by_permit
    assert "equivalent_mass" in by_permit["衛署藥製字第050050號"]["stop_reasons"]
    assert "shell_conflict" in by_permit["衛署藥製字第047884號"]["stop_reasons"]
    assert "衛署藥輸字第024045號" not in by_permit
    assert (
        "ingredient_name_conflict" in by_permit["衛署藥製字第036501號"]["stop_reasons"]
    )
    assert "衛署藥製字第049630號" not in by_permit
    assert "衛署藥製字第042650號" not in by_permit
    assert "衛署藥製字第029248號" not in by_permit
    assert "amount_conflict" in by_permit["衛署藥製字第055986號"]["stop_reasons"]
    assert "衛部藥輸字第026856號" not in by_permit
    assert "衛部藥輸字第028241號" not in by_permit
    assert "name_conflict" in by_permit["衛署藥製字第027096號"]["stop_reasons"]
    name = "tw-profile-gaps-r4-v35.json"
    report, digest = OPS["read"](tmp_path / name)
    current, _ = OPS["read"](AUDITS / "tw-profile-gaps-r4-v36.json")
    assert len(OPS["gate"](report, current, digest)["resolved"]) == 4
    changed = json.loads(path.read_bytes())
    entry = changed["reports"][name]
    entry["report"]["gaps"].reverse()
    report["gaps"].reverse()
    entry["sha256"] = sha256(history.encode(report)).hexdigest()
    path.write_bytes(history.encode(changed))
    with pytest.raises(ValueError, match="Changed history archive"):
        OPS["read"](tmp_path / name)
    with pytest.raises(FileNotFoundError):
        OPS["read"](tmp_path / "unknown.json")


def test_history_plan_checks_old_pin_before_extending(tmp_path, monkeypatch):
    import json

    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import tw_gap_history as history

    for name in history.report_names(53):
        (tmp_path / name).write_bytes(history.read_report(AUDITS, name))
    frozen = "8446ef4cbab49cea490e5d5aa2ec46db234cf0d2e9bf9f53a2289b3c0aab8d82"
    monkeypatch.setattr(history, "LAST_VERSION", 53)
    monkeypatch.setattr(history, "REPORTS", history.report_names(53))
    monkeypatch.setattr(history, "HISTORY_SHA256", frozen)
    with pytest.raises(ValueError, match="discard"):
        history.plan(tmp_path, 52)
    with pytest.raises(FileNotFoundError):
        history.plan(tmp_path, 55)
    with (
        pytest.raises(ValueError, match="decoder limit"),
        monkeypatch.context() as limits,
    ):
        limits.setattr(history, "MAX_BYTES", 128)
        history.plan(tmp_path, 53)
    monkeypatch.setattr(history, "LAST_VERSION", 51)
    monkeypatch.setattr(history, "REPORTS", history.report_names(51))
    monkeypatch.setattr(
        history,
        "HISTORY_SHA256",
        "0afef1a0191f3356e429b60d44a32423fdf32c653bbb9789409b5fba62d895a3",
    )
    result = history.plan(tmp_path, 53)
    assert result["sha256"] == frozen
    assert result["reports"] == 51
    assert [x["resolved"] for x in result["changes"]] == [
        ["衛署藥製字第048194號"],
        ["衛署藥輸字第025057號"],
    ]
    assert not any(x["regressed"] for x in result["changes"])
    assert sorted(x.name for x in tmp_path.iterdir()) == sorted(
        history.report_names(53)
    )
    latest = tmp_path / history.REPORTS[-1]
    changed = json.loads(latest.read_bytes())
    changed["indexed_at"] = "edited"
    latest.write_bytes(history.encode(changed))
    with pytest.raises(ValueError, match="Changed history archive"):
        history.plan(tmp_path, 53)


def test_profile_archive_is_byte_exact_and_never_falls_back(tmp_path, monkeypatch):
    import json
    import lzma

    from pharmacy_mcp.infrastructure.storage import tw_profile_archive as storage

    name = "tw_profile_mechanisms_20261214b.json"
    original = '{"scope":"臺灣"}\r\n'.encode()
    (tmp_path / name).write_bytes(original)
    packed = storage.pack(tmp_path)
    assert storage.unpack(packed) == {name: original}
    (tmp_path / storage.ARCHIVE).write_bytes(packed)
    with pytest.raises(ValueError, match="Ambiguous"):
        storage.pack(tmp_path)
    released = tmp_path / "released"
    released.mkdir()
    (released / storage.ARCHIVE).write_bytes(packed)
    assert storage.pack(released) == packed
    (released / storage.ARCHIVE).write_bytes(packed[:-1])
    with pytest.raises(ValueError):
        storage.pack(released)
    assert storage.NAME.fullmatch("tw_profile_formulations_20261214aa.json")
    assert not storage.NAME.fullmatch("tw_profile_formulations_20261214aaa.json")
    for malformed in (
        packed[:-1],
        packed + packed,
        lzma.compress(b"[]"),
        lzma.compress(json.dumps([[name, "a"], [name, "b"]]).encode()),
        lzma.compress(b'[["../a","x"]]'),
    ):
        with pytest.raises(ValueError):
            storage.unpack(malformed)
    monkeypatch.setattr(storage, "_archive", lambda: {name: original})
    assert storage.read_batch(name) == original
    with pytest.raises(ValueError, match="Missing"):
        storage.read_batch("tw_profile_mechanisms_20261213.json")
    monkeypatch.setattr(storage, "MAX_BYTES", 2)
    with pytest.raises(ValueError, match="length"):
        storage.unpack(packed)


def test_compressed_history_requires_one_complete_pinned_stream(tmp_path):
    import lzma

    import tw_gap_history as history

    raw = history.history_bytes(AUDITS)
    payload = lzma.compress(raw, preset=4)
    (tmp_path / history.COMPRESSED).write_bytes(payload)
    assert history.history_bytes(tmp_path) == raw
    assert history.read_report(tmp_path, BASE.name) == history.read_report(
        AUDITS, BASE.name
    )
    (tmp_path / history.HISTORY).write_bytes(raw)
    with pytest.raises(ValueError, match="Ambiguous"):
        history.read_history(tmp_path)
    for broken in (payload[:-1], payload + b"extra", lzma.compress(b"changed")):
        with pytest.raises(ValueError):
            history.unpack_history(broken)


def test_extract_recheck_never_converts_a_lookup_or_changed_package_into_evidence(
    tmp_path,
):
    from hashlib import sha256

    from tw_extract_recheck import baseline, compare

    data = baseline()["held"]
    permit = "衛署藥製字第011298號"
    prior = data[permit]["documents"][0]
    assert prior["role"] == "lookup_only"
    (tmp_path / "011298-0.html").write_text(permit)
    assert compare(tmp_path, permit, 0, prior)["comparison"] == "check_new_page"
    permit = "衛署藥製字第034951號"
    prior = data[permit]["documents"][1]
    assert "千鶴感冒液" in data[permit]["finding"]
    path = tmp_path / "034951-1.pdf"
    path.write_bytes(b"%PDF-example")
    result = compare(tmp_path, permit, 1, prior)
    assert result["comparison"] == "review_document" and "finding" not in result
    assert (
        compare(
            tmp_path,
            permit,
            1,
            {**prior, "document_sha256": sha256(path.read_bytes()).hexdigest()},
        )["comparison"]
        == "same_bytes"
    )


def test_packaged_ddi_uses_only_ordered_evidence_paths(tmp_path, monkeypatch):
    from pharmacy_mcp.infrastructure.storage import tw_profile_archive as storage

    names = [
        "ddi_batches/20261213-p0.json",
        "ddi_batches/20261214-warfarin-trials.json",
    ]
    (tmp_path / "ddi_batches").mkdir()
    evidence = {"ddi_evidence.json": b"{}\r\n", names[1]: b"[]", names[0]: b"[]\n"}
    for key, raw in evidence.items():
        (tmp_path / key).write_bytes(raw)
    payload = storage.pack(tmp_path)
    assert storage.unpack(payload) == evidence
    monkeypatch.setattr(storage, "_archive", lambda: evidence)
    assert storage.ddi_batch_names() == names
    assert [storage.read_batch(n) for n in names] == [b"[]\n", b"[]"]
    for key in [
        "ddi_batches/../ddi_roles.json",
        "ddi_batches/20261213-p0.json/extra",
        "ddi_batches//20261213-p0.json",
    ]:
        with pytest.raises(ValueError, match="Invalid"):
            storage.read_batch(key)
    (tmp_path / storage.ARCHIVE).write_bytes(payload)
    with pytest.raises(ValueError, match="Ambiguous"):
        storage.pack(tmp_path)
    monkeypatch.setattr(storage, "_archive", lambda: {"ddi_roles.json": b"{}"})
    with pytest.raises(ValueError, match="Missing"):
        storage.ddi_batch_names()


def test_formulation_ledgers_are_lossless_and_unambiguous(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import lzma

    import tw_gap_history as history

    raw = history.ledger_bytes(AUDITS)
    f = tmp_path / history.LEDGER_ARCHIVE
    with pytest.raises(ValueError, match="version"):
        history.unpack_ledgers(lzma.compress(raw))
    f.write_bytes(history.pack_ledgers(AUDITS))
    for name in history.LEDGERS:
        assert history.read_report(tmp_path, name) == history.read_report(AUDITS, name)
    (tmp_path / name).write_bytes(b"duplicate")
    with pytest.raises(ValueError, match="Ambiguous"):
        history.read_report(tmp_path, name)
    with pytest.raises(ValueError, match="Changed formulation"):
        history.check_ledgers(raw + b" ")


def test_release_repack_keeps_member_bytes_and_rejects_corrupt_candidates(
    tmp_path, monkeypatch
):
    import gzip
    import zipfile

    import zopfli.gzip
    import zopfli.zlib

    repack = runpy.run_path(str(ROOT / "scripts/repack_release.py"))["repack"]
    wheel = tmp_path / "demo.whl"
    source = tmp_path / "demo.tar.gz"
    payload = "成分及證號\r\n".encode() * 80
    with zipfile.ZipFile(wheel, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("data/file.json", payload)
        archive.writestr("data/file.xz", b"\x00\xff")
        archive.writestr("dist-info/RECORD", b"example\n")
    source.write_bytes(gzip.compress(payload, compresslevel=0, mtime=0))
    repack(wheel)
    repack(source)
    assert gzip.decompress(source.read_bytes()) == payload
    with zipfile.ZipFile(wheel) as archive:
        assert archive.read("data/file.json") == payload
        assert archive.read("data/file.xz") == b"\x00\xff"
        assert archive.getinfo("data/file.xz").compress_type == zipfile.ZIP_STORED
        assert archive.read("dist-info/RECORD") == b"example\n"
    old = source.read_bytes()
    monkeypatch.setattr(
        zopfli.gzip, "compress", lambda *_a, **_k: gzip.compress(b"wrong")
    )
    with pytest.raises(ValueError, match="Source payload"):
        repack(source)
    assert source.read_bytes() == old
    old = wheel.read_bytes()
    monkeypatch.setattr(zopfli.zlib, "compress", lambda *_a, **_k: b"xx\x03\x00xxxx")
    with pytest.raises((ValueError, zipfile.BadZipFile)):
        repack(wheel)
    assert wheel.read_bytes() == old


def test_material_names_preserve_cancelled_records_and_stop_on_ambiguous_rows(tmp_path):
    from tw_material_names import fingerprint, material_names

    titles = tmp_path / "36.csv"
    codes = tmp_path / "43.csv"
    titles.write_text(
        "許可證字號,許可證種類,英文品名,主成分略述,註銷狀態,註銷日期,製程\n"
        "A,原料藥,NAME,TERM,已註銷,2001/01/01,生產\n"
        "A,原料藥,NAME,TERM,已註銷,2001/01/01,包裝\n"
        "B,原料藥,OTHER,TERM,,,\n"
        "C,原料藥,NAME,TERM,,,\n"
        "D,製劑,NAME,TERM,,,\n"
        "E,原料藥,NAME,TERM,,,\n"
        "F,原料藥,NAME,TERM,,,\n"
        "F,原料藥,DIFFERENT,TERM,,,\n",
        encoding="utf-8",
    )
    codes.write_text(
        "許可證字號,成分代碼,成分名稱\nA,01,TERM\nB,01,TERM\nC,01,TERM\nC,01,TERM\nD,02,TERM\nE,02,TERMS\nF,02,TERM\n",
        encoding="utf-8",
    )
    sources = {
        36: {"rows": 8, "sha256": fingerprint(titles)},
        43: {"rows": 7, "sha256": fingerprint(codes)},
    }
    index = material_names(titles, codes, sources, {"01", "02"})
    assert index["01"]["status"] == "multiple_names"
    first, second = index["01"]["records"]
    assert first["rows36"] == [1, 2] and first["cancelled_on"] == "2001/01/01"
    assert second["permit"] == "B"
    assert index["01"]["withheld"][0]["reason"] == "multiple_component_rows"
    assert index["02"]["status"] == "none" and index["02"]["records"] == []
    assert [x["reason"] for x in index["02"]["withheld"]] == [
        "missing_or_conflicting_name",
        "conflicting_registration",
    ]
    sources[43]["rows"] = 6
    with pytest.raises(ValueError, match="row count"):
        material_names(titles, codes, sources, {"01"})
    titles.write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="source mismatch"):
        material_names(titles, codes, sources, {"01"})


def test_digest_index_is_canonical_and_bounds_expansion(tmp_path, monkeypatch):
    import lzma

    from pharmacy_mcp.infrastructure.storage import tw_profile_archive as storage

    name = "tw_profile_mechanisms_20261214ah.json"
    digest = b"0a" * 32
    raw = b'["' + digest + b'","' + digest + b'","' + digest.upper() + b'"]\r\n'
    (tmp_path / name).write_bytes(raw)
    packed = storage.pack(tmp_path)
    assert storage.unpack(packed) == {name: raw}
    index = lzma.decompress(packed)
    assert index[:7] == b"PE5" + (32).to_bytes(4, "big")
    assert index[47:].count(b"\x01") == 1
    assert index[47:].count(b"\x00\x00\x00") == 1
    for corrupt in (
        index[:34],
        index[:47] + b"\x00\x00",
        index[:47] + b"\x00\x00\x00",
        index[:47] + b"[]",
        index[:47] + b"\x02",
        index[:47] + b"\x03",
        index[:3]
        + (64).to_bytes(4, "big")
        + index[7:47]
        + index[15:47]
        + index[47:].replace(b"\0\0\0", b"\x01", 1),
    ):
        with pytest.raises(ValueError):
            storage.unpack(lzma.compress(corrupt))
    monkeypatch.setattr(storage, "MAX_BYTES", len(index))
    with pytest.raises(ValueError, match="expanded length"):
        storage.unpack(packed)


def test_history_popup_is_same_permit_and_never_promotes_an_upload(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from tw_insert_history import pair

    permit = "衛署藥製字第052586號"
    route = "/insert/pdfcasefile/i_8279e38b-a298-42b2-8cb5-a0867c321f33"
    body = f'''<input id="txtPdrNo" value="{permit}">
    <a href="elsewhere"></a><div class="popup" data_popup="popup-history">
    <a href="/im_detail_1/{permit}?item=1">檢視</a>
    <a href="{route}">仿單(廠商自行上傳).pdf</a>
    <a data-popup_close="popup-history">✖</a></div>'''
    encoded = body.encode()
    result = pair(permit, encoded, encoded)
    assert result["links"] == [
        {
            "url": f"https://mcp.fda.gov.tw/im_detail_1/{permit}?item=1",
            "filename": None,
        },
        {"url": "https://mcp.fda.gov.tw" + route, "filename": "仿單(廠商自行上傳).pdf"},
    ]
    for bad in (
        body + body,
        body.replace("052586", "017127"),
        body.replace("廠商自行上傳", ""),
        body.replace(route, "https://invalid.example/other"),
        body.replace(route, route + "?x=2"),
    ):
        with pytest.raises(ValueError):
            pair(permit, encoded, bad.encode())


def test_history_files_require_two_distinct_observations_and_preserve_multiplicity(
    tmp_path,
):
    import os

    from tw_history_inventory import compare, inspect_link

    a = {39: [], 43: [{"code": "a"}, {"code": "b"}, {"code": "b"}]}
    assert compare(a, {39: [], 43: list(reversed(a[43]))})
    for other in ({39: [], 43: a[43][:2]}, {39: [{}], 43: a[43]}):
        with pytest.raises(ValueError):
            compare(a, other)

    permit = "衛署藥製字第015280號"
    ref = {
        "filename": "仿單(廠商自行上傳).pdf",
        "url": "https://mcp.fda.gov.tw/insert/example",
    }
    seen = {}

    def inspect(idx=0):
        return inspect_link(permit, ref, tmp_path, idx, seen)

    assert inspect()["status"] == "missing_or_undated"
    for idx in (0, 1):
        for tag in ("first", "again"):
            path = tmp_path / f"{tag}-015280-h{idx}.pdf"
            path.write_bytes(b"%PDF-1.5\n%%EOF")
            os.utime(path, (100, 100))
        assert inspect(idx)["status"] == "missing_or_undated"
        os.utime(path, (101, 101))
        result = inspect(idx)
        assert result["vendor_marked"]
        assert result["status"] == ("stable_pdf" if not idx else "duplicate_pdf")
    assert result["first_index"] == 0
    path.write_bytes(b"%PDF-1.6\n%%EOF")
    assert inspect(1)["status"] == "changed_pdf"
    path.write_bytes(b"%PDF-truncated")
    assert inspect(1)["status"] == "invalid_pdf"


def test_catalogs_are_exact_and_never_shadow_a_packaged_copy(tmp_path, monkeypatch):
    from pharmacy_mcp.infrastructure.storage import tw_profile_archive as storage

    root = tmp_path / "data"
    root.mkdir()
    originals = {
        name: (f'{{"藥證":"{name}"}}\r\n').encode() for name in storage.CATALOGS
    }
    for name, body in originals.items():
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_bytes(body)
    payload = storage.pack(root)
    assert storage.unpack(payload) == originals
    (root / storage.ARCHIVE).write_bytes(payload)
    monkeypatch.setattr(storage, "files", lambda _package: tmp_path)
    with pytest.raises(ValueError, match="Ambiguous"):
        storage._archive.__wrapped__()
    for invalid in [
        "tw_profilesXjson",
        "tw_profiles.json/../tw_profiles.json",
        "tw_antibiotic_names_00000000.json",
    ]:
        with pytest.raises(ValueError, match="Invalid"):
            storage.read_batch(invalid)


def test_gap_followup_preserves_distinct_actions_and_stops_on_missing_evidence():
    followup = runpy.run_path(str(ROOT / "scripts/tw_completeness.py"))["followup"]
    raw = {
        "permit": "P",
        "edges_truncated": False,
        "edges": [{"source": 37, "row": 1}, {"source": 43, "row": 2}],
    }
    gap = {
        "permit": "P",
        "mapping": "ambiguous",
        "rows": [2],
        "stop_reasons": ["over_component_limit"],
    }
    product = {
        "permit": "P",
        "mapping": "ambiguous",
        "facts_truncated": False,
        "interaction_queries": [],
        "mechanisms": {},
    }
    assert followup(raw, product, gap)["actions"][0]["reason"] == "no_link"
    raw["edges"].append(
        {
            "source": 39,
            "row": 3,
            "attributes": {"insert_urls": [], "box_urls": ["label"]},
        }
    )
    assert followup(raw, product, gap)["actions"][0]["reason"] == "no_insert"
    raw["edges"][-1]["attributes"]["insert_urls"] = ["insert"]
    with pytest.raises(ValueError, match="lacks follow-up"):
        followup(raw, product, gap)
    product.update(
        page_stop={"reason": "unclear_permit", "next_step": "identify"},
        permit_imprint={"stop": "manufacturer_conflict", "next_step": "verify"},
        prior_page_stop={"next_step": "old"},
    )
    assert [s["reason"] for s in followup(raw, product, gap)["actions"]] == [
        "unclear_permit",
        "manufacturer_conflict",
    ]
    for invalid in (
        dict(product, permit="Q"),
        dict(product, mechanisms={"unexpected": True}),
        dict(product, facts_truncated=True),
    ):
        with pytest.raises(ValueError):
            followup(raw, invalid, gap)
    with pytest.raises(ValueError, match="component rows"):
        followup(raw, product, dict(gap, rows=[3]))


def test_time_uuid_roundtrip_and_incompatible_archives(tmp_path, monkeypatch):
    from pharmacy_mcp.infrastructure.storage import tw_profile_archive as storage

    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setattr(storage, "files", lambda _package: tmp_path)
    uid = b"00112233-4455-6677-8899-aabbccddeeff"
    parts = [
        uid,
        b"00:00:00.000000",
        uid.upper(),
        b"23:59:59.999999",
        b"03:12:22.1234567",
        b"ab" * 32,
    ]
    raw = b'["' + b'","'.join(parts + parts[::-1]) + b'"]\r\n'
    name = "tw_profiles.json"
    (root / name).write_bytes(raw)
    assert storage.unpack(storage.pack(root)) == {name: raw}
    (root / "pharmacy_evidence.v4.xz").write_bytes(b"")
    with pytest.raises(ValueError, match="Incompatible"):
        storage.pack(root)
    with pytest.raises(ValueError, match="Incompatible"):
        storage._archive.__wrapped__()


def test_target_followup_distinguishes_overlap_studies_and_materials():
    checks = runpy.run_path(str(ROOT / "scripts/tw_completeness.py"))
    evidence = checks["target_evidence"]
    group = checks["target_followup"]
    ingredient = {
        "label": "example",
        "section": "12.1",
        "target": None,
        "receptor_studies": {"studies": [{"pmid": "123"}, {"pmid": "456"}]},
    }
    sample = {
        "mapping": "mapped",
        "mechanisms": {"first": ingredient, "known": {"target": "known"}},
        "materials": {"first": {"code": "0001", "scope": "registered_extract_only"}},
    }
    items = list(evidence(sample))
    assert len(items) == 2
    assert items[0]["study_pmids"] == ["123", "456"]
    assert items[0]["scope"] == "receptor_studies"
    assert items[1]["kind"] == "material"
    index = {"b": items, "a": items[:1]}
    result = group(index, ["a", "b"])
    assert result["permits"] == 2
    assert result["single_gap_permits"] == result["multiple_gap_permits"] == 1
    first, second = result["groups"]
    assert first["permits"] == ["a", "b"] and first["only_gap_permits"] == ["a"]
    assert second["permits"] == ["b"] and not second["only_gap_permits"]
    assert ingredient["target"] is None
    with pytest.raises(ValueError, match="Unresolved"):
        list(evidence(dict(sample, mapping="ambiguous")))
    with pytest.raises(ValueError, match="permit set"):
        group(index, ["a", "c"])
    for invalid in ([], items * 2, [dict(items[0], study_pmids=[])]):
        with pytest.raises(ValueError, match="target evidence"):
            group(dict(index, b=invalid), ["a", "b"])


def test_nhi_names_are_leads_even_with_a_previous_license_url():
    leads = runpy.run_path(str(ROOT / "scripts/tw_completeness.py"))["title_leads"]
    prior = {"P": {"00000000"}, "Q": {"12009544"}, "R": set()}
    titles = [
        ("P", "感冒錠", "CANMOR"),
        ("other", "感冒錠", "COLD"),
        ("Q", "糖漿", "Syrup 1"),
        ("R", "", "Another"),
    ]
    root = "https://lmspiq.fda.gov.tw/web/DRPIQ/DRPIQ1000Result?licId="
    records = [
        (1, "A", "感冒錠", "cold", root + "01017633", "840301", "970630", "four"),
        (2, "B", "糖漿", " SYRUP  １ ", root + "12009544", "1", "2", "first"),
        (3, "B", "糖漿", "Syrup 1", root + "12009544", "3", "4", "second"),
        (4, "C", "", "", root + "00000000", "", "", ""),
        (5, "D", "", "CANMOR", root + "00000000", "", "", ""),
        (6, "E", "糖漿", "", root + "12009544&other=1", "", "", ""),
    ]
    out = leads(prior, titles, records)
    assert out["R"] == []
    assert [r["name_match"] for r in out["P"]] == ["chinese", "english"]
    assert out["P"][0]["other_bilingual_permits"] == ["other"]
    assert out["P"][1]["link_id"] is None
    assert [r["appears_in_prior_ids"] for r in out["Q"]] == [True, True, False]
    assert [r["ingredient"] for r in out["Q"]] == ["first", "second", ""]
    assert out["Q"][0]["name_match"] == "both"
    assert out["Q"][2]["link_id"] is None
    with pytest.raises(ValueError, match="Missing TFDA"):
        leads(prior, titles[:-1], records)


def test_paper_upload_identity_and_date_are_independent_of_link_position(tmp_path):
    from tw_history_inventory import inspect_link
    from tw_insert_history import paper_pair

    permit = "內衛藥製字第003159號"
    uuid = "45a735c0-fada-4e2b-bd86-aed79efe659d"
    route = "/fileshow/" + uuid
    stamp = "2026-10-21 13:12:34"
    body = f'''<input id="txtPdrNo" value="{permit}">
    <div data_popup="popup-new2">紙本仿單樣式(自行上傳)
    <tr><td data-label="檔案名稱"><a href="{route}">仿單.pdf</a></td>
    <td data-label="上傳日期">{stamp}</td></tr>
    <a data-popup_close="popup-new2">✖</a></div>'''
    data = body.encode()
    (ref,) = paper_pair(permit, data, data)
    assert ref["uploaded"] == stamp
    assert ref["url"] == "https://mcp.fda.gov.tw" + route
    # A positional cache may belong to another upload when the list changes.
    for tag in ("first", "again"):
        (tmp_path / f"{tag}-003159-p0.pdf").write_bytes(b"%PDF-1.7\n%%EOF")
    assert not inspect_link(permit, ref, tmp_path, 0, {})["observations"]
    legacy = body.replace(uuid, "trans0506" + uuid).replace(stamp, "").encode()
    (old,) = paper_pair(permit, legacy, legacy)
    assert old["uploaded"] is None
    for changed in (
        body.replace(permit, "衛署藥製字第040707號"),
        body.replace(stamp, ""),
        body.replace(route, "https://invalid.example/a"),
        body.replace(route, route + "?a"),
        body.replace("仿單.pdf", "仿單.docx"),
        body + body,
    ):
        with pytest.raises(ValueError):
            paper_pair(permit, data, changed.encode())
        if stamp in changed:
            with pytest.raises(ValueError):
                paper_pair(permit, changed.encode(), changed.encode())


def test_paper_comparison_rejects_unpinned_history():
    from tw_history_inventory import compare_uploads

    with pytest.raises(ValueError, match="frozen"):
        compare_uploads({"scope": "paper_uploads_only"}, b"{}")


def test_evidence_framing_rejects_ambiguous_members(tmp_path):
    import lzma

    from pharmacy_mcp.infrastructure.storage import tw_profile_archive as storage

    name = "tw_profiles.json"
    raw = b'["\\u0004","\\u0005","10:11:12.123456","19:55:43.210987"]\r\n'
    (tmp_path / name).write_bytes(raw)
    assert storage.unpack(storage.pack(tmp_path)) == {name: raw}
    item = name.encode() + b"\x05" + raw
    for bad in (
        item + b"\x04" + item,
        item + b"\x05",
        b"../file\x05{}",
        item + b"\x04",
        item + b"\xff",
    ):
        with pytest.raises(ValueError):
            storage.unpack(lzma.compress(storage._index(bad)))
    for marker in (*range(6), *range(14, 25), 27):
        (tmp_path / name).write_bytes(raw + bytes([marker]))
        with pytest.raises(ValueError, match="reserved"):
            storage.pack(tmp_path)


def test_packaged_formula_cannot_be_shadowed_by_a_nested_file(tmp_path, monkeypatch):
    from pharmacy_mcp.infrastructure.storage import tw_profile_archive as storage

    root = tmp_path / "data"
    path = root / "formulas/trusted_pk_ddi.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"{}")
    (root / storage.ARCHIVE).write_bytes(storage.pack(root))
    monkeypatch.setattr(storage, "files", lambda _package: tmp_path)
    with pytest.raises(ValueError, match="Ambiguous"):
        storage._archive.__wrapped__()


def test_index_preserves_whitespace_and_rejects_noncanonical_indent():
    import lzma

    from pharmacy_mcp.infrastructure.storage import tw_profile_archive as storage

    raw = b'{\r\n   "field": [\n' + b" " * 25 + b"1\n  ]\n}\n"
    assert storage._expand(storage._index(raw)) == raw
    index = storage._index(b"tw_profiles.json\x05" + raw)
    with pytest.raises(ValueError, match="Noncanonical"):
        storage.unpack(lzma.compress(index.replace(b"\x1b", b'": ')))
    with pytest.raises(ValueError, match="version"):
        storage.unpack(lzma.compress(b"PE4" + index[3:]))


def test_installed_evidence_requires_exact_version_contents_and_one_archive(
    tmp_path, monkeypatch
):
    from types import SimpleNamespace

    from pharmacy_mcp.infrastructure.storage import tw_profile_archive as storage

    folder = tmp_path / "pharmacy_mcp_evidence"
    folder.mkdir()
    package = SimpleNamespace(
        version=storage.EVIDENCE_VERSION, locate_file=lambda name: tmp_path / name
    )
    monkeypatch.setattr(storage, "files", lambda _package: tmp_path)
    monkeypatch.setattr(storage, "distribution", lambda _name: package)
    raw = tmp_path / "originals"
    raw.mkdir()
    payload = {"tw_profiles.json": b"{}"}
    monkeypatch.setattr(storage, "EVIDENCE_SHA256", storage.evidence_digest(payload))
    profile = raw / "tw_profiles.json"
    profile.write_bytes(b"{}")
    path = folder / storage.ARCHIVE
    path.write_bytes(storage.pack(raw))
    read = storage._archive.__wrapped__
    assert read() == payload
    package.version = "0.1"
    with pytest.raises(ValueError, match="Incompatible"):
        read()
    package.version = storage.EVIDENCE_VERSION
    profile.write_bytes(b"[]")
    path.write_bytes(storage.pack(raw))
    with pytest.raises(ValueError, match="Changed"):
        read()
    (folder / "old.xz").write_bytes(b"")
    with pytest.raises(ValueError, match="ambiguous"):
        read()

    def missing(_name):
        raise storage.PackageNotFoundError

    monkeypatch.setattr(storage, "distribution", missing)
    with pytest.raises(ValueError, match="Missing pharmacy-mcp-evidence"):
        read()


def test_release_rejects_multiple_pins_and_legacy_evidence():
    from email.parser import Parser

    audit = runpy.run_path(str(ROOT / "scripts/audit_release_artifacts.py"))
    message = Parser().parsestr(
        "Requires-Dist: pharmacy-mcp-evidence==1\nRequires-Dist: pharmacy-mcp-evidence==2\n"
    )
    errors = []
    audit["_check_pair"](
        {"evidence_pins": audit["_dependency"](message)},
        ["pharmacy_mcp/data/tw_profiles.json"],
        "2",
        errors,
    )
    assert len(errors) == 2


def test_fixed_study_links_count_ingredients_without_double_counting_papers():
    compare = runpy.run_path(str(ROOT / "scripts/tw_target_diff.py"))["compare"]
    a = {
        "kind": "ingredient",
        "name": "A",
        "scope": "mechanism",
        "permits": ["1", "2"],
        "study_pmids": ["111"],
        "contrast": None,
    }
    b = dict(
        a,
        name="B",
        permits=["1"],
        study_pmids=[],
        next_step="check",
        contrast={"status": "unresolved", "pmid": "222"},
    )
    material = {"kind": "material", "name": "A", "code": "123", "permits": ["1"]}
    before = [a, b, material]
    linked = dict(b, study_pmids=["111"])
    result = compare(before, [linked, material, a])
    assert result["before"]["pairs_with_studies"] == 2
    assert result["after"]["pairs_with_studies"] == 3
    for key in ("before", "after"):
        counts = result[key]
        assert counts["ingredient_permit_pairs"] == 3 and counts["distinct_pmids"] == 1
        assert (
            counts["permits_with_any_study"] == 2
            and counts["material_groups_excluded"] == 1
        )
    assert result["separate_contrasts"] == {"B": b["contrast"]}
    assert not result["without_study_links"]
    (missing,) = compare(before, before)["without_study_links"]
    assert missing["ingredient"] == "B"
    for invalid, reason in [
        ([a, dict(linked, regimen_only_pmids=["111"]), material], "Non-attributable"),
        ([a, dict(linked, identity_only_pmids=["111"]), material], "Non-attributable"),
        (
            [a, dict(linked, signal_only_pmids=["111"]), material],
            "reclassified reporting",
        ),
        ([a, dict(linked, animal_only_pmids=["222"]), material], "Mismatched animal"),
        ([a, linked], "target groups"),
        ([a, linked, material, material], "Duplicate"),
        ([a, dict(b, permits=["2"]), material], "target permits"),
        ([dict(a, study_pmids=["333"]), linked, material], "Lost study"),
        ([a, dict(linked, contrast=None), material], "Changed contrast"),
    ]:
        with pytest.raises(ValueError, match=reason):
            compare(before, invalid)


def test_endpoint_replay_keeps_the_permit_scoped_alias_and_counts_overlap_once():
    audit = runpy.run_path(str(ROOT / "scripts/tw_endpoint_replay.py"))
    select = audit["expected_names"]
    narrow = {"dextromethorphan": {"4800001010", "4800001020"}}
    scoped = {("衛署藥製字第038769號", "4800091010"): "dextromethorphan"}
    assert select("衛署藥製字第038769號", {"4800091010"}, narrow, scoped) == {
        "dextromethorphan"
    }
    assert not select("other", {"4800091010"}, narrow, scoped)
    assert not select("衛署藥製字第038769號", {"other"}, narrow, scoped)
    assert select("other", {"4800001010"}, narrow, scoped) == {"dextromethorphan"}
    linkage = audit["summarize"](
        {"a": {"animal", "human"}, "b": {"animal"}},
        {
            "animal": {"studies": [{"pmid": "123", "model": "animal"}]},
            "human": {"studies": [{"pmid": "456", "model": "human"}]},
        },
    )
    assert linkage["distinct_permits"] == 2 and linkage["pairs"] == 3
    assert (
        linkage["with_human_ingredient_study"]
        == linkage["without_human_ingredient_study"]
        == 1
    )


def test_endpoint_replay_rejects_unbound_sources_and_leaking_stops():
    check = runpy.run_path(str(ROOT / "scripts/tw_endpoint_replay.py"))["check_product"]
    evidence = {
        "product_effect": "not_established",
        "limitation": "scope",
        "studies": [{"pmid": "123", "abstract_sha256": "1" * 64}],
    }
    group = {"A": evidence}
    refs = {("https://pubmed.ncbi.nlm.nih.gov/123/", "1" * 64)}
    product = {
        "mapping": "mapped",
        "mechanisms": {"A": {"target": None, "endpoint_evidence": evidence}},
        "interaction_queries": [],
    }
    check(product, "mapped", {"A"}, group, refs, ["scope"])
    with pytest.raises(ValueError, match="attribution"):
        check(product, "mapped", {"B"}, group, refs, ["scope"])
    for sources, warnings in [
        (refs, []),
        ({("https://pubmed.ncbi.nlm.nih.gov/123/", "2" * 64)}, ["scope"]),
    ]:
        with pytest.raises(ValueError, match="source or scope"):
            check(product, "mapped", {"A"}, group, sources, warnings)
    for changed in [
        dict(product, mapping="ambiguous"),
        dict(product, mapping="ambiguous", mechanisms={}, interaction_queries=["A"]),
    ]:
        with pytest.raises(ValueError, match="Unresolved"):
            check(changed, "ambiguous", set(), group, refs, [])


def test_probe_replay_rejects_wrong_compartment_and_model_promotion(tmp_path):
    from pharmacy_mcp.domain.models.ddi import DDIFilters
    from pharmacy_mcp.infrastructure.providers.ddi import load_graph
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    checks = runpy.run_path(str(ROOT / "scripts/tw_probe_replay.py"))
    book, _ = load_profiles()
    study = next(
        s.model_dump(mode="json")
        for s in book.endpoint_evidence["noscapine"].studies
        if s.pmid == "20668444"
    )
    page = load_graph().lookup("noscapine", DDIFilters(partner="losartan"), 10)
    checks["check_probe"]("losartan", page, study)
    for change in (
        {"model": "in_vitro_model"},
        {"participants": None},
        {"abstract_sha256": "a" * 64},
        {"observations": study["observations"][1:]},
    ):
        with pytest.raises(ValueError):
            checks["check_probe"]("losartan", page, {**study, **change})
    page["claims"][0]["studies"][0]["measurements"] = {
        "participants": 12,
        "auc_ratio": 4.9,
    }
    with pytest.raises(ValueError):
        checks["check_probe"]("losartan", page, study)
    item = {
        "target": None,
        "regimen_evidence": book.regimen_evidence[checks["MATERIAL"]].model_dump(
            mode="json"
        ),
        "identity_evidence": book.identity_evidence[checks["MATERIAL"]].model_dump(
            mode="json"
        ),
    }
    ref = {
        (
            "https://pubmed.ncbi.nlm.nih.gov/6491940/",
            item["identity_evidence"]["studies"][0]["abstract_sha256"],
        )
    }
    with pytest.raises(ValueError, match="regimen"):
        checks["check_material"](item, ref)
    ref.add(
        (
            "https://pubmed.ncbi.nlm.nih.gov/19407945/",
            item["regimen_evidence"]["studies"][0]["abstract_sha256"],
        )
    )
    with pytest.raises(ValueError, match="independent"):
        checks["check_material"](item, ref)
    item["endpoint_evidence"] = book.endpoint_evidence[checks["MATERIAL"]].model_dump(
        mode="json"
    )
    (scan,) = item["endpoint_evidence"]["studies"]
    with pytest.raises(ValueError, match="page citation"):
        checks["check_material"](item, ref)
    ref.update((p["url"], p["sha256"]) for p in scan["pages"])
    checks["check_material"](item, ref)
    with pytest.raises(ValueError):
        checks["check_material"]({**item, "endpoint_evidence": {}}, ref)
    series = load_graph().lookup("warfarin", DDIFilters(partner="noscapine"), 10)
    sources = {
        (r["html"]["url"], r["html"]["sha256"]) for r in series["registry_signals"]
    }
    html = tmp_path / "wrong.html"
    html.write_text("17875192")
    with pytest.raises(ValueError, match="Changed HTML"):
        checks["check_series"](series, sources, (html, html))


def test_probe_replay_scopes_vitamins_to_pack_salt_and_declared_preparation():
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    replay = runpy.run_path(str(ROOT / "scripts/tw_endpoint_replay.py"))
    book, _ = load_profiles()
    scoped = replay["scoped_names"](book, book.endpoint_evidence)
    assert scoped["內衛藥製字第003159號", "8810609300"] == "pyridoxine"
    assert not replay["expected_names"](
        "衛署藥製字第003159號", {"8810609300"}, {}, scoped
    )
    for p, code in (
        ("衛署藥製字第057190號", "8816000102"),
        ("衛署藥輸字第024428號", "8816000130"),
    ):
        assert scoped[p, code] == "ascorbic acid"
        assert not replay["expected_names"]("other", {code}, {}, scoped)
    assert not replay["expected_names"](
        "衛署藥製字第050050號", {"8816000130"}, {}, scoped
    )


def test_scanned_article_verifier_rejects_wrong_index_page_and_png(tmp_path):
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    verify = runpy.run_path(str(ROOT / "scripts/tw_profile_verify.py"))["verify_scan"]
    book, _ = load_profiles()
    (study,) = book.endpoint_evidence["potassium guaiacolsulfonate"].studies
    hit = {"retrieval": {"tier": "exact"}, "pmc": study.pmcid, "abstract_snippet": None}
    article = {"pmc_id": study.pmcid, "abstract": "", "pages": "220-3"}
    html = tmp_path / "PMC537807.html"
    header = (
        f'<meta name="citation_pmid" content="{study.pmid}">'
        f'<link rel="canonical" href="https://pmc.ncbi.nlm.nih.gov/articles/{study.pmcid}/">'
        f'<meta name="citation_title" content="{study.title.rstrip(".")}">'
    )
    links = [f'<img class="graphic" src="{p.url}" alt="{p.page}">' for p in study.pages]
    html.write_text(header.replace(study.pmid, "6491940"))
    with pytest.raises(ValueError, match="article"):
        verify(tmp_path, study, hit, article)
    html.write_text(header + "".join(reversed(links)))
    with pytest.raises(ValueError, match="page order"):
        verify(tmp_path, study, hit, article)
    html.write_text(header + "".join(links))
    (tmp_path / "PMC537807-220.png").write_bytes(b"<html>not a scan</html>")
    with pytest.raises(ValueError, match="fingerprint"):
        verify(tmp_path, study, hit, article)


def test_reporting_replay_rejects_missing_source_and_wrong_ingredient():
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles()
    signal = book.reporting_evidence["apronalide"].model_dump(mode="json")
    item = {"reporting_evidence": signal}
    prod = {"mechanisms": {"apronalide": item}}
    refs = {
        (signal["url"], signal["document_sha256"]),
        ("https://pubmed.ncbi.nlm.nih.gov/28966270/", signal["abstract_sha256"]),
    }
    check = runpy.run_path(str(ROOT / "scripts/tw_endpoint_replay.py"))["check_signals"]
    groups = {"apronalide": signal}
    check(prod, set(groups), groups, refs, [signal["limitation"]])
    for stale in refs:
        with pytest.raises(ValueError, match="source"):
            check(prod, set(groups), groups, refs - {stale}, [signal["limitation"]])
    with pytest.raises(ValueError, match="attribution"):
        check(prod, {"acetaminophen"}, groups, refs, [signal["limitation"]])
    verify = runpy.run_path(str(ROOT / "scripts/tw_profile_verify.py"))[
        "check_reporting_tables"
    ]
    with pytest.raises(ValueError, match="Missing JADER"):
        verify(book.reporting_evidence["apronalide"], "abstract only")


def test_manufacturer_listing_keeps_source_terms_and_rejects_mixed_layouts():
    from tw_profile_verify import product_listing

    permit = "衛署藥製字第032043號"
    name = "風熱嗽感冒液(無糖)"
    label = (
        f'<h1>{name}</h1><a href="https://mcp.fda.gov.tw/im_detail_1/{permit}">仿單</a>'
    )
    panel = "<p>每ml含：</p><ul><li>Acetaminophe 10 mg</li></ul>"
    assert product_listing((label + panel * 2).encode(), name, permit) == {
        "Acetaminophe": "10"
    }
    for invalid in (
        label.replace("032043", "035036") + panel * 2,
        label + panel + panel.replace("10 mg", "1 mg"),
        label + panel.replace("每ml", "每瓶") * 2,
        label + panel.replace("</ul>", "<li>Acetaminophe 10 mg</li></ul>") * 2,
    ):
        with pytest.raises(ValueError):
            product_listing(invalid.encode(), name, permit)


def test_agent_followup_requires_complete_stopped_evidence():
    from pharmacy_mcp.domain.models.tw_profile_followup import (
        followup,
        profile_gap,
        review_steps,
    )

    verify = runpy.run_path(str(ROOT / "scripts/tw_profile_followup.py"))["verify_plan"]
    raw = {
        "permit": "P",
        "edges_truncated": False,
        "edges": [{"source": 37, "row": 1}, {"source": 43, "row": 2}],
    }
    product = {
        "permit": "P",
        "mapping": "incomplete",
        "facts_truncated": False,
        "components": [
            {
                "row": 2,
                "raw": {"成分代碼": "1", "成分名稱": "X"},
                "mapping_status": "uncurated_code",
                "ingredient": None,
            }
        ],
        "mechanisms": {},
        "interaction_queries": [],
        "page_stop": {"reason": "unknown", "next_step": "verify"},
        "prior_page_stop": {"next_step": "old"},
    }
    gap = profile_gap(product)
    pending = followup(raw, product, gap)
    plan = review_steps(raw, product)
    assert [a["reason"] for a in plan["actions"]] == ["no_link", "unknown"]
    assert not {"insert_urls", "box_urls", "rows"} & plan.keys()
    verify(dict(product, follow_up=plan), gap, pending)
    for change in (
        {"facts_truncated": True},
        {"mapping": "mapped"},
        {"permit": "Q"},
        {"mechanisms": {"X": {}}},
    ):
        assert review_steps(raw, dict(product, **change)) is None
    assert review_steps(dict(raw, edges_truncated=True), product) is None
    for change in (
        {"follow_up": dict(plan, actions=plan["actions"][:1])},
        {"follow_up": plan, "mechanisms": {"X": {}}},
    ):
        with pytest.raises(ValueError):
            verify(dict(product, **change), gap, pending)


def test_packaging_drift_cannot_settle_strength(tmp_path):
    import json

    from pharmacy_mcp.infrastructure.providers.tw_fields import package_conflict
    from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

    data = json.loads(read_batch("tw_package_conflicts_20261215.json"))
    check = runpy.run_path(str(ROOT / "scripts/tw_profile_followup.py"))[
        "check_documents"
    ]
    for permit, case in data["permits"].items():
        insert, *boxes = case["documents"]
        page = {
            "url": insert["url"],
            "reason": case["reason"],
            "rows_sha256": case["rows_sha256"],
            "document_sha256": insert["sha256"],
        }
        product = {
            "permit": permit,
            "mapping": "ambiguous",
            "follow_up": {"status": "stop"},
            "page_stop": page,
            "formulation_stop": case["reason"],
        }
        links = {"insert_urls": [insert["url"]], "box_urls": [d["url"] for d in boxes]}
        record = {
            "permit": permit,
            "edges_truncated": False,
            "edges": [case["registry"], {"source": 39, "attributes": links}],
        }
        snapshot = data["snapshot"]
        result = package_conflict(snapshot, product, record)
        assert result["resolved_value"] is None and result["status"] == "stop"
        assert package_conflict("other", product, record) is None
        for field in (
            "url",
            "document_sha256",
            "rows_sha256",
            "latest_sha256",
            "reason",
        ):
            assert (
                package_conflict(
                    snapshot, dict(product, page_stop={**page, field: "other"}), record
                )
                is None
            )
        for key in ("insert_urls", "box_urls"):
            original = links[key]
            links[key] = original[::-1] if len(original) > 1 else []
            assert package_conflict(snapshot, product, record) is None
            links[key] = original
        case["registry"]["attributes"]["含量"] = "0"
        assert package_conflict(snapshot, product, record) is None
        (tmp_path / (permit[-7:-1] + "-insert0.pdf")).write_bytes(b"%PDF-changed")
        with pytest.raises(ValueError, match="Changed capture"):
            check(result, {insert["sha256"]}, tmp_path)
        with pytest.raises(ValueError, match="Unexpected resolution"):
            check(dict(result, resolved_value="5 mg"), set(), None)


def test_material_audit_preserves_each_registered_basis():
    audit = runpy.run_path(str(ROOT / "scripts/tw_profile_materials.py"))[
        "material_row"
    ]
    raw = {"成分代碼": "C", "成分名稱": "X", "處方標示": "1"}
    row = {"row": 7, "raw": raw, "ingredient": "x", "mapping_status": "matched"}
    product = {
        "permit": "P",
        "mapping": "mapped",
        "components": [row, dict(row, row=8, raw={**raw, "處方標示": "2"})],
        "mechanisms": {},
        "interaction_queries": [],
    }
    material = {
        "code": "C",
        "target": None,
        "ddi_status": "not_assessed",
    }
    product["material_follow_up"] = {
        "x": {"status": "stop", "reason": "input_only", "next_step": "check"}
    }
    with pytest.raises(ValueError):
        audit(dict(product, material_follow_up={}), "x", material)
    with pytest.raises(ValueError):
        audit(
            product, "x", dict(material, follow_up=product["material_follow_up"]["x"])
        )
    assert [i["basis"] for i in audit(product, "x", material)["registry"]] == ["1", "2"]
    for change in ({"row": 7}, {"ingredient": "other"}, {"mapping_status": "unknown"}):
        with pytest.raises(ValueError):
            audit(
                dict(product, components=[row, {**product["components"][1], **change}]),
                "x",
                material,
            )
    with pytest.raises(ValueError):
        audit(product, "x", dict(material, target="inferred"))


def test_legacy_renal_table_cannot_enter_a_distribution(tmp_path):
    from pharmacy_mcp.infrastructure.storage import tw_profile_archive as storage

    name = "renal_adjustments.json"
    assert name not in storage.CATALOGS
    with pytest.raises(ValueError, match="Invalid"):
        storage.read_batch(name)
    audit = runpy.run_path(str(ROOT / "scripts/audit_release_artifacts.py"))
    key = "pharmacy_mcp/data/" + name
    folder = tmp_path / "pharmacy_mcp/data"
    folder.mkdir(parents=True)
    (folder / name).write_bytes(b"{}")
    assert not audit["_verify_data"]({}, tmp_path)
    assert audit["_verify_data"]({key: b"{}"}, tmp_path)
    assert audit["_forbidden_name_errors"]("example", [key], strip_root=False)
