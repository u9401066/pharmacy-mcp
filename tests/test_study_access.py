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


def test_extra_searches_bind_one_capture_only_with_explicit_tags(tmp_path):
    receipts = tmp_path / "receipts.json"
    key = "s47-follow"
    other = "s47x-trial"
    receipts.write_text(
        json.dumps({k: {"id": k, "pmids": ["22"]} for k in [key, other]})
    )
    item = {"pmid": "22", "basis": "同篇", "next_step": "核原表"}
    (tmp_path / "s47-full-22.json").write_text(
        json.dumps(
            {
                "tool": "get_fulltext",
                "identifiers": {
                    "pmid": "22",
                    "requested": {"kind": "pmid", "value": "22"},
                },
            }
        )
    )
    for tags in [(), ("s47",), ("s47x", "s47x"), ("s47x", "unknown"), ("s47x", "../")]:
        with pytest.raises(ValueError):
            ACCESS(tmp_path, receipts, "s47", [item], also_tags=tags)
    report = ACCESS(tmp_path, receipts, "s47", [item], also_tags=("s47x",))
    assert report["search_tags"] == ["s47", "s47x"]
    assert report["capture_tag"] == "s47"
    assert report["studies"]["22"]["searches"] == [key, other]


def test_event_comparison_uses_ids_not_position_or_ambiguous_totals():
    check = runpy.run_path(str(ROOT / "scripts/atc3_trial_arms.py"))["compare_means"]
    doc = {
        "paramType": "MEAN",
        "dispersionType": "Standard Deviation",
        "reportingStatus": "POSTED",
        "groups": [{"id": "x", "title": "A"}, {"id": "y", "title": "B"}],
        "denoms": [
            {
                "units": "Participants",
                "counts": [
                    {"groupId": "y", "value": "5"},
                    {"groupId": "x", "value": "3"},
                ],
            }
        ],
        "classes": [
            {
                "categories": [
                    {
                        "measurements": [
                            {"groupId": "y", "value": "2", "spread": "1"},
                            {"groupId": "x", "value": "4", "spread": "2"},
                        ]
                    }
                ]
            }
        ],
    }
    assert check(doc, {"A": "4.0", "B": "2"})["status"] == "same_values"
    assert check(doc, {"A": "3", "B": "2"})["status"] == "different_values"
    result = check(doc, {"A": "2", "B": "4"})
    assert result["status"] == "reversed_values"
    assert [r["registry_n"] for r in result["arms"]] == [3, 5]
    for bad in [
        doc | {"paramType": "COUNT"},
        doc | {"groups": doc["groups"] * 2},
        doc | {"denoms": doc["denoms"] * 2},
    ]:
        with pytest.raises(ValueError):
            check(bad, {"A": "2", "B": "4"})
    doc["classes"][0]["categories"][0]["measurements"][0]["groupId"] = "x"
    with pytest.raises(ValueError, match="group ID"):
        check(doc, {"A": "2", "B": "4"})


def test_s47_two_reports_one_trial_with_opposed_arm_assignments():
    root = ROOT / "docs/architecture/atc3"
    doc = json.loads((root / "s47-mph.json").read_bytes())
    ledger = json.loads((root / "s47-access.json").read_bytes())
    receipts = root / "s47-receipts.json"
    assert doc["comparison"]["status"] == "reversed_values"
    assert not doc["credit"] and (not doc["clinical_transfer"])
    assert (
        doc["sources"]["s47-full-28640990.json"]["sha256"]
        == ledger["studies"]["28640990"]["response_sha256"]
    )
    assert set(doc["related_reports"]) <= {*ledger["studies"]}
    assert ledger["search_tags"] == ["s47", "s47x"]
    assert len(ledger["studies"]["1139387"]["searches"]) == 4
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        replay = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))["replay_intake"]
        assert replay(
            Path(base) / "hits",
            json.loads((root / "s47-intake.json").read_bytes()),
            json.loads(receipts.read_bytes()),
        ) == {
            "ready": 41,
            "excluded": 0,
            "replaced": 0,
            "zero_hits": 0,
            "prior_pmids": 4,
        }
        folder = Path(base) / "review"
        check = runpy.run_path(str(ROOT / "scripts/atc3_trial_arms.py"))["report"](
            folder
        )
        notes = [
            {"pmid": p, "basis": v["basis"], "next_step": v["next_step"]}
            for p, v in ledger["studies"].items()
        ]
        fresh = ACCESS(folder, receipts, "s47", notes, also_tags=("s47x",))
        for obj in (
            fresh["studies"],
            ledger["studies"],
            doc["sources"],
            check["sources"],
        ):
            for r in obj.values():
                r.pop("observed")
        assert ledger == fresh and doc == check
