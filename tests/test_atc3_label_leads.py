"""Label mentions guide article retrieval and cannot count as evidence."""

import hashlib
import json
import os
import re
import runpy
from pathlib import Path

import pytest

M = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/atc3_label_leads.py")
)
DATA = M["ROOT"]


def test_section_7_anchors_and_stops():
    index = M["T"]["read"](DATA / "s58-labels.json")
    assert not index["credit"] and not index["clinical_transfer"]
    assert (
        index["remaining"] == 176
        and index["selected"] == 8
        and index["with_mentions"] == 6
    )
    records = index["records"]
    rop = records["N04B-3"]["captures"][0]
    assert {"theophylline", "domperidone", "digoxin"} <= set(rop["mentions"])
    assert "escitalopram" not in records["N06A-2"]["captures"][0]["mentions"]
    assert records["R05C-3"]["captures"][0]["status"] == "check_sections"
    assert records["R05C-2"]["captures"][0]["mentions"] == []
    if base := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        patch = DATA / "progress-114-s57b.json"
        assert M["report"](patch, Path(base), list(records)) == index


def test_wrong_redirect_failed_request_and_changed_bytes_cannot_produce_leads(tmp_path):
    path = tmp_path / "A01A-1-1"
    url = "https://mcp.fda.gov.tw/exportpdf/permit"

    def get():
        return M["read_label"](path, "permit", url, re.compile("digoxin"), set())

    body = "加digoxin後".encode()
    meta = {
        "source": url,
        "url": "https://mcp.fda.gov.tw/im_detail_1/different?export=opendata",
        "observed": "2027-01-01T00:00:00Z",
        "code": "000",
        "exit": 28,
        "sha256": hashlib.sha256(b"").hexdigest(),
    }
    path.with_suffix(".json").write_text(json.dumps(meta))
    assert get()["status"] == "retry"
    path.with_suffix(".raw").write_bytes(body)
    with pytest.raises(ValueError, match="Unexpected body"):
        get()
    meta.update(code="200", exit=0, sha256=hashlib.sha256(body).hexdigest())
    path.with_suffix(".json").write_text(json.dumps(meta))
    assert get()["status"] == "check_redirect" and "mentions" not in get()
    path.with_suffix(".raw").write_bytes(body + b"x")
    with pytest.raises(ValueError, match="Changed TFDA bytes"):
        get()
