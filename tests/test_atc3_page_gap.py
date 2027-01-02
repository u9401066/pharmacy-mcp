"""An ESummary-only record cannot supply a primary endpoint."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_page_gap.py"))
read = M["read"]


def test_split_page_cannot_hide_changed_details():
    def page(q, ids, total):
        return {
            "q": q,
            "items": [{"pmid": pid} for pid in ids],
            "warnings": [],
            "total": total,
        }

    query = "(drug) AND (2015:2099[dp])"
    args = [
        page("drug", "12", 3),
        page("(drug) AND (1800:2014[dp])", "1", 1),
        page(query, "2", 2),
        page(query, "23", 2),
        page("(" + query + ") NOT 3[pmid]", "2", 1),
        page("(drug) NOT 3[pmid]", "12", 2),
    ]
    assert M["reconcile"](*args)["summary_only"]["pmid"] == "3"
    for index, bad in [
        (1, {"q": "(drug) AND (1800:2015[dp])"}),
        (3, {"items": [{"pmid": "2"}] * 2}),
        (4, {"items": [{"pmid": "2", "title": "changed"}]}),
        (5, {"q": "(drug) NOT 2[pmid]"}),
    ]:
        broken = args.copy()
        broken[index] = dict(args[index], **bad)
        with pytest.raises(ValueError):
            M["reconcile"](*broken)


def test_gap_is_not_a_zero_hit_or_an_extra_study():
    report = read(D / "u57-gap.json")
    assert report["summary_only"]["pmid"] == "29262060" and not report["credit"]
    assert report["year_counts"] == [24, 31] and report["distinct_details"] == 55
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(folder)
        assert (
            M["audit"](
                D / "u56-intake.json",
                "u56-tr2",
                D / "u57-intake.json",
                D / "u57-receipts.json",
                "u57-tra",
                "u57-trb",
                "u57-barticle",
                "u57-fullarticle",
                c / "u57metadata.json",
                c,
            )
            == report
        )
        cli = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        pre = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
        for name, count in [("u56", 6), ("u57", 3)]:
            assert (
                cli["replay_intake"](
                    c / "hits",
                    read(D / f"{name}-intake.json"),
                    read(D / f"{name}-receipts.json"),
                )["ready"]
                == count
            )
            pre["replay"](c, D / f"{name}-preflight.json")
