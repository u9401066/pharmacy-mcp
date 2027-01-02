"""Keep historical doses, arms and PMDA page anchors distinct."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_protocol_replay.py"))
SPEC = M["DATA"] / "t90-protocols.json"
REPORT = M["DATA"] / "t90-replay.json"


def test_t90_protocols_replay_and_use_unique_source_pages():
    spec = json.loads(SPEC.read_bytes())
    result = json.loads(REPORT.read_bytes())
    assert result["spec_sha256"] == M["digest"](SPEC.read_bytes())
    assert not result["credit"] and not result["clinical_transfer"]
    assert (result["documents"], result["pages"], result["search_pages"]) == (5, 13, 2)
    assert len(result["records"]) == 4
    assert len({row["pmid"] for row in result["records"].values()}) == 3
    for source, folder in (("files", M["DATA"]), ("batches", M["BATCH"])):
        for name, expected in spec[source].items():
            M["checked_file"](folder, name, expected)
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert {
            "spec_sha256": M["digest"](SPEC.read_bytes()),
            **M["replay"](Path(base), spec),
        } == result
        rows = spec["trials"][0]["pages"]["t88-esR"]
        rows["46"] = rows.pop("45")
        with pytest.raises(ValueError, match="Missing anchor"):
            M["replay"](Path(base), spec)


@pytest.mark.parametrize(
    ("text", "term"),
    [
        ("2.5 mg", "5 mg"),
        ("11.51", "1.51"),
        ("1.514", "1.51"),
        ("5.01", "5"),
        ("５ mg", "50 mg"),
        ("A190", "A19"),
        ("A190", " "),
    ],
)
def test_anchor_requires_complete_numbers(text, term):
    assert M["locate"]("劑量 ２.５ mg", ["2.5mg"]) == 1
    with pytest.raises(ValueError, match="anchor"):
        M["locate"](text, [term])


def test_mutated_document_never_reaches_pdf_parser(tmp_path):
    meta = json.loads((M["DATA"] / "t88-protocols.json").read_bytes())["review"]
    (tmp_path / "t88-esR.log").write_text(json.dumps(meta))
    (tmp_path / "t88-esR.raw").write_bytes(b"%PDF-changed")
    with pytest.raises(ValueError, match="Changed PDF"):
        M["pages"](tmp_path, "t88-esR", meta, {45})
    with pytest.raises(ValueError, match="Changed receipt"):
        M["pages"](
            tmp_path, "t88-esR", {**meta, "request": "https://example.com/"}, {45}
        )
    with pytest.raises(ValueError, match="Invalid"):
        M["checked_file"](tmp_path, "../review", "0" * 64)


def test_trial_with_wrong_page_or_missing_terms_fails_closed(tmp_path):
    spec = json.loads(SPEC.read_bytes())
    with pytest.raises(ValueError, match="Missing anchors"):
        M["locate"]("5.3.3.4-1", [])
    with pytest.raises(ValueError, match="Missing anchor"):
        M["locate"]("5.3.3.4-5", ["5.3.3.4-1"])
    spec["trials"][0]["pages"] = {}
    with pytest.raises(ValueError, match="Missing study"):
        M["replay"](tmp_path, spec)


def test_t92_jats_registry_and_scanned_pages_keep_different_scopes():
    spec_file = M["DATA"] / "t92-protocols.json"
    spec = json.loads(spec_file.read_bytes())
    report = json.loads((M["DATA"] / "t92-replay.json").read_bytes())
    assert report["spec_sha256"] == M["digest"](spec_file.read_bytes())
    assert (report["documents"], report["pages"], report["search_pages"]) == (6, 9, 4)
    assert not report["credit"] and not report["clinical_transfer"]
    records = report["records"]
    assert len(records) == 6 and len({v["pmid"] for v in records.values()}) == 4
    assert not records["PKH-16257-009/omeprazole"]["pages"]["t91-ivaK105"]["2"][
        "text_verified"
    ]
    assert "11" in records["UMIN000023022/VAS"]["body"]
    assert "16" in records["UMIN000023022/DMA"]["body"]
    for source, folder in (("files", M["DATA"]), ("batches", M["BATCH"])):
        for name, expected in spec[source].items():
            M["checked_file"](folder, name, expected)
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert {
            "spec_sha256": report["spec_sha256"],
            **M["replay"](Path(base), spec),
        } == report
        paragraphs = spec["trials"][2]["body_terms"]
        paragraphs["16"] = paragraphs.pop("11")
        with pytest.raises(ValueError, match="Missing anchor"):
            M["replay"](Path(base), spec)


def test_t92_refuse_unbound_xml_and_blank_or_misread_pages(tmp_path):
    (tmp_path / "review").mkdir()
    (tmp_path / "review" / "PMC1.xml").write_bytes(b"<article/>")
    with pytest.raises(ValueError, match="Changed XML"):
        M["body"](
            tmp_path, "1", {"pmcid": "PMC1", "xml_sha256": "0" * 64}, "0" * 64, {}
        )
    with pytest.raises(ValueError, match="scan"):
        M["page_result"]("contains searchable text", {"visual_review": "p.280"})
    with pytest.raises(ValueError, match="Missing anchor"):
        M["page_result"]("", ["10mg"])
    assert M["locate"]("36.6   42.7", ["36.6", "42.7"]) == 2
    with pytest.raises(ValueError, match="Missing anchor"):
        M["locate"]("36.6   42.7", ["36.642"])
