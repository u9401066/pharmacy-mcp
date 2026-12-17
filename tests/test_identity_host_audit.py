"""Offline accounting for the fixed host replay."""

import json
import runpy
from pathlib import Path

import pytest

MODULE = runpy.run_path(
    str(Path(__file__).parents[1] / "scripts/identity_host_audit.py")
)


def test_host_rows_and_stops():
    data = json.loads(MODULE["AUDIT"].read_bytes())
    score = MODULE["summarize"](data)
    assert score["A"]["total_tokens"] == 14704
    assert score["A"]["unsupported_echo"] == 1
    assert score["B"]["unsupported_selection"] == 4
    assert score["C"]["supported_permit"] == score["C"]["correct_stop"] == 8
    assert score["C"]["total_tokens"] == 4412
    assert score["C"]["clipped"] == 0
    data["rows"].pop()
    with pytest.raises(ValueError, match="Missing"):
        MODULE["summarize"](data)
    data["rows"].append(data["rows"][0])
    with pytest.raises(ValueError, match="duplicate"):
        MODULE["summarize"](data)


def test_request_separates_gold_from_question():
    request = MODULE["model_request"]
    assert '"identify"' not in request(2, "A")["grammar"]
    assert '"identify"' in request(2, "C")["grammar"]
    assert "衛署藥製字第049719號" not in str(request(2, "C"))
    with pytest.raises(ValueError):
        request(2, "C", '{"status":"partial"}')
