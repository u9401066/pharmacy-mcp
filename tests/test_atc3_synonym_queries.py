"""Only remove explicit failed OR terms. Keep queries, warnings and missing captures."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_synonym_queries.py"))
read = M["read"]


def test_retry_does_not_relax_clinical_scope():
    retry = M["retry"]
    warn = ["PubMed did not find term 'trialodine'; that clause matched nothing."]
    group = "(trialodine[tiab] OR tombran[tiab])"
    tail = " AND humans[mh] NOT review[pt]"
    assert retry(group + tail, warn) == "(tombran[tiab])" + tail
    for q, w in [
        (group + tail, ["ignored"]),
        ("(trialodine[tiab])" + tail, warn),
        (group.replace(" OR ", " AND ") + tail, warn),
        (group + tail, []),
    ]:
        with pytest.raises(ValueError):
            retry(q, w)


@pytest.mark.parametrize(
    ("tag", "ready", "missing", "replaced", "papers"),
    [("u61", 8, 3, 6, 175), ("u62", 19, 1, 14, 178)],
)
def test_alias_capture_chain(tag, ready, missing, replaced, papers):
    folder = os.getenv("PHARMACY_ATC3_CAPTURE_DIR")
    intake = D / f"{tag}-intake.json"
    docs = D / f"{tag}-receipts.json"
    report = read(D / f"{tag}-query.json")
    assert M["audit"](D / "u61-terms.json", intake, docs) == report
    assert (
        sum(r["status"] == "missing_capture" for r in report["records"].values())
        == missing
    )
    assert not report["credit"] and not report["identity_transfer"]
    gate = D / f"{tag}-preflight.json"
    index = D / f"{tag}-index.json"
    assert read(index)["selected"] == papers
    if folder:
        c = Path(folder)
        cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        result = cli["replay_intake"](c / "hits", read(intake), read(docs))
        assert result["ready"] == ready and result["replaced"] == replaced
        original = [
            r
            for r in [*read(intake)["excluded"].values(), *read(docs).values()]
            if not r["id"].endswith("r")
        ]
        jobs = M["repair"](original, c / "hits")
        assert len(jobs) == replaced
        for job in jobs:
            assert job["q"] == read(docs)[job["id"]]["q"]
        pre = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
        pre["replay"](c, gate)
        links = runpy.run_path(str(ROOT / "scripts/atc3_index_links.py"))
        raw = c / f"{tag}-medline.json"
        assert links["INDEX"]["audit"](gate, raw) == read(index)
        if tag == "u62":
            checks = links["audit"](gate, index, raw, c / "u62-comments.json")
            assert checks == read(D / "u62-links.json") and checks["states"] == {
                "reciprocal": 7
            }
        else:
            assert not any(r["linked_records"] for r in read(index)["records"].values())
