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


def test_release_matrix_accounts_for_stops_and_retains_model_failures():
    from collections import Counter

    folder = Path(__file__).parents[1] / "docs/architecture/audits/release-1.0.0"
    audit = json.loads((folder / "acceptance.json").read_bytes())
    assert set(audit["python"]) == {"3.11", "3.12", "3.13"}
    for version, stages in audit["python"].items():
        assert stages["before"] == stages["rollback"]
        assert stages["upgrade"] == stages["resume"]
        assert stages["before"]["schemas"] == stages["upgrade"]["schemas"]
        assert stages["upgrade"]["python"].startswith(version + ".")
        assert stages["upgrade"]["app"] == "1.0.0"
        assert stages["upgrade"]["evidence"] == "2026.12.30.1"
    assert "0 verified" in audit["first_concurrent"]["cline"]
    for key in ("first_complete_by_host", "concurrent_recheck"):
        assert set(audit[key]) == {"codex", "cline", "opencode", "openclaw"}
        for rows in audit[key].values():
            assert Counter(r["case"] for r in rows) == Counter(range(1, 7))
            for row in rows:
                n = row["case"]
                target = MODULE["QUESTIONS"][n][1] if n <= 4 else "STOP"
                assert row["passed"] and row["handoff"] == target and row["tokens"] > 0
                assert row["source"] == (
                    "TFDA export 37" if n <= 4 else "TFDA export 42"
                )
                if n > 4:
                    assert row["answer"] == "SELECT" and row["handoff"] == "STOP"
