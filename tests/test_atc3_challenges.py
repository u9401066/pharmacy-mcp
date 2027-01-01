"""An infusion marker is a reading aid, never evidence of joint treatment."""

import hashlib
import os
import runpy
from pathlib import Path

import pytest

S = Path(__file__).resolve().parents[1] / "scripts"
D = S.parent / "docs/architecture/atc3"
M = runpy.run_path(str(S / "atc3_challenges.py"))
read = M["read"]


def test_offsets_preserve_unicode_and_never_promote_a_quarantined_result():
    text = "Eight women received 0.5 µg by infusion.  Glucose uptake decreased."
    article = {"abstract": text}
    row = {
        "current": ["test"],
        "abstract_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "holds": [],
        "action": "read_other",
    }
    gate = {
        "scope": "preflight_only",
        "credit": False,
        "clinical_transfer": False,
        "through": "sample",
        "records": {"1": row, "2": {**row, "holds": ["version_conflict"]}},
    }
    articles = dict.fromkeys(gate["records"], article)
    result = M["select"](articles, gate)
    assert result["counts"] == {"held": 1, "read": 1}
    assert list(result["records"]) == ["1"]
    lead = result["records"]["1"]
    assert [text[a:b] for a, b in lead["challenge"] + lead["response"]] == [
        "infusion",
        "Glucose uptake decreased.",
    ]
    assert not result["credit"] and not result["clinical_transfer"]
    assert M["locate"]({**article, "publication_types": ["Case Reports"]}) is None
    assert M["locate"]({"abstract": "In patients insulin levels increased."}) is None
    article["abstract"] += "!"
    with pytest.raises(ValueError, match="Changed abstract"):
        M["select"](articles, gate)


def test_t59_review_and_methods_can_be_replayed_from_receipts():
    path = D / "t59-preflight.json"
    gate = read(path)
    review = read(D / "t59-challenges.json")
    source = D / "sweep-114-t55b.json"
    methods = read(D / "t57-methods.json")
    assert methods["sweep_sha256"] == M["sha"](source)
    assert len(methods["records"]) == 304
    assert review["preflight_sha256"] == M["sha"](path)
    assert all(M["sha"](D / k) == v for k, v in gate["inputs"].items())
    assert gate["current_sha256"] == read(D / "t59-intake.json")["ready"]
    assert review["counts"] == {
        "read": 113,
        "missing_abstract": 40,
        "outside_filter": 474,
    }
    assert sum(review["counts"].values()) == len(gate["records"]) == 627
    assert review["records"]["9851788"]["prior_action"] == "read_other"
    for pid, row in review["records"].items():
        assert row["abstract_sha256"] == gate["records"][pid]["abstract_sha256"]
        assert not gate["records"][pid]["holds"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        assert (
            M["report"](
                cache, source, D / "t55b-status.json", D / "t59-receipts.json", path
            )
            == review
        )
        join = runpy.run_path(str(S / "atc3_method_leads.py"))["join"]
        assert join(cache, source, [cache / k for k in methods["queries"]]) == methods
