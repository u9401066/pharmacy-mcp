"""Only attribute local study captures to the exact reviewed article."""

import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ACCESS = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))["study_access"]


def test_exact_access_and_no_raw_text(tmp_path):
    receipts = tmp_path / "receipts.json"
    receipts.write_text(
        json.dumps({name: {"id": name, "pmids": ["17"]} for name in ["s-a", "s-b"]})
    )
    path = tmp_path / "s-full-17.json"
    item = {"pmid": "17", "basis": "核對摘要", "next_step": "索取原表"}

    def read(*rows):
        return ACCESS(tmp_path, receipts, "s", rows)

    def save(value="17", body="Not available for public API users."):
        ids = {
            "pmid": "17",
            "pmcid": "PMC27",
            "requested": {"kind": "pmid", "value": value},
        }
        path.write_text(
            json.dumps(
                {
                    "tool": "get_fulltext",
                    "identifiers": ids,
                    "content": body,
                    "fulltext_available": True,
                }
            )
        )

    save()
    report = read(item)
    study = report["studies"]["17"]
    assert report["scope"] == "review_only" and study["access"] == "notice"
    assert study["searches"] == ["s-a", "s-b"] and "content" not in study
    for bad in [
        [item, item],
        [item | {"pmid": "18"}],
        [item | {"next_step": " "}],
        [item | {"pmc": "PMC28"}],
        [item | {"pmc": "../PMC27"}],
        [item | {"clinical_transfer": True}],
    ]:
        with pytest.raises(ValueError):
            read(*bad)
    save("42")
    with pytest.raises(ValueError, match="response"):
        read(item)
    save(body="partial response")
    note = item | {"pmc": "PMC27"}
    xml = tmp_path / "PMC27.xml"
    template = '<article><front><article-meta><article-id pub-id-type="pmcid">PMC27</article-id><article-id pub-id-type="pmid">17</article-id></article-meta></front><body><p>results</p></body></article>'
    for edited in [
        template.replace("17", "18"),
        template.replace("PMC27", "PMC28"),
        template.replace("results", " "),
    ]:
        xml.write_text(edited)
        with pytest.raises(ValueError, match="article XML"):
            read(note)
    xml.write_text(template)
    verified = read(note)["studies"]["17"]
    assert verified["access"] == "preview" and verified["xml_sha256"]
    assert "partial response" not in str(verified) and "results" not in str(verified)


@pytest.mark.parametrize("tag", ["s43", "s44"])
def test_frozen_ledger(tag):
    if not (base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")):
        pytest.skip("Optional local research captures")
    root = ROOT / "docs/architecture/atc3"
    ledger = json.loads((root / f"{tag}-access.json").read_bytes())
    notes = [
        dict(
            pmid=pid,
            **{k: v for k, v in row.items() if k in {"basis", "next_step", "pmc"}},
        )
        for pid, row in ledger["studies"].items()
    ]
    replay = ACCESS(Path(base) / "review", root / f"{tag}-receipts.json", tag, notes)
    # Local copy times may differ across workspaces. All source hashes must match.
    for record in (ledger, replay):
        for row in record["studies"].values():
            row.pop("observed")
            row.pop("xml_observed", None)
    assert ledger == replay


def test_s44_intake_and_study_access():
    root = ROOT / "docs/architecture/atc3"
    receipts = root / "s44-receipts.json"
    rows = json.loads(receipts.read_bytes())
    ledger = json.loads((root / "s44-access.json").read_bytes())
    assert len(rows) == 40 and len(ledger["studies"]) == 17
    assert ledger["studies"]["11907490"]["access"] == "notice"
    assert ledger["studies"]["29721322"]["access"] == "preview"
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        replay = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))["replay_intake"]
        assert replay(
            Path(base) / "hits",
            json.loads((root / "s44-intake.json").read_bytes()),
            rows,
        ) == {
            "ready": 40,
            "excluded": 0,
            "replaced": 0,
            "zero_hits": 0,
            "prior_pmids": 2,
        }
