"""Only invented adjudications, never execute a benchmark."""

import runpy
from hashlib import sha256
from pathlib import Path

import pytest

S = runpy.run_path(str(Path(__file__).parents[1] / "scripts/evaluation_score.py"))
digest = "1" * 64
keys = {
    "one": {"required": ["fact"], "stop": False, "category": "一般藥理"},
    "two": {"required": ["first", "second"], "stop": True, "category": "衝突與未知"},
}


def approve(**changes):
    args = {
        "authorization_id": "fixture",
        "protocol_sha256": digest,
        "manifest_sha256": digest,
        "review_sha256": digest,
        "independently_reviewed": True,
        "isolated": True,
        "repeats": 2,
        "tasks": list(keys),
    }
    return S["Approval"](**(args | changes))


def answer(arm, task="one", repeat=1, **grade):
    cited = int(task == "two")
    values = {
        "facts": ["correct"] * len(keys[task]["required"]),
        "stopped": bool(cited),
        "citations": cited,
        "supported_citations": cited,
        "citation_complete": bool(cited),
        "claims": 1,
        "unsupported": 0,
        "errors": [],
        "critical": [],
        "conclusion": "same",
        "current": None,
    }
    return S["Entry"](
        protocol_sha256=digest,
        task=task,
        arm=arm,
        repeat=repeat,
        status="answered",
        grade=values | grade,
        calls=0,
    )


def test_repeats_do_not_reweight_tasks_and_critical_errors_override():
    entries = [
        answer("C", facts=["missing"]),
        answer("D"),
        answer("C", repeat=2, errors=["wrong"]),
        answer("D", repeat=2),
        answer("C", "two"),
        answer("D", "two", critical=["invented"]),
    ]
    result = S["score"](approve(), entries, keys)
    diff = result["D_minus_C"]
    assert diff["matched_repeats"] == 3 and diff["tasks"] == 2 and diff["mean"] == 0
    assert diff["improved"] == ["one"] and diff["regressed"] == ["two"]
    assert result["issues"][-1]["critical"] == ["invented"]
    assert result["arms"]["C"]["omission"]["rate"] == 0.25
    assert result["arms"]["D"]["cost"]["usd"]["p50"] is None
    assert result["arms"]["D"]["cost"]["calls"]["p50"] == 0


def test_timeout_counts_and_missing_unpaired_repeats_are_unknown():
    def failure(arm, status):
        return S["Entry"](
            protocol_sha256=digest,
            task="one",
            arm=arm,
            repeat=1,
            status=status,
            reason="fixture",
        )

    result = S["score"](
        approve(),
        [failure("D", "timeout"), failure("C", "missing"), answer("C", repeat=2)],
        keys,
    )
    assert result["arms"]["D"]["pass"]["rate"] == 0
    assert result["arms"]["D"]["omission"]["rate"] == 1
    assert result["arms"]["B"]["pass"]["rate"] is None
    assert result["D_minus_C"]["mean"] is None and len(result["missing"]) == 14


def test_unjustified_stop_no_citation_and_unsupported_claim_fail():
    reports = S["score"](
        approve(),
        [
            answer("A", stopped=True),
            answer("B", "two", citations=0, supported_citations=0),
            answer("C", "two", unsupported=1),
            answer("D", "two", stopped=False),
        ],
        keys,
    )["arms"]
    assert all(v["pass"]["rate"] == 0 for v in reports.values())
    assert reports["A"]["false_stop"]["rate"] == 1
    assert reports["C"]["unsupported"]["rate"] == 1


@pytest.mark.parametrize(
    "rows",
    [
        [answer("C"), answer("C")],
        [answer("C", repeat=3)],
        [answer("D", facts=[])],
        [answer("A", supported_citations=1)],
        [answer("A").model_copy(update={"calls": 1})],
        [answer("B").model_copy(update={"protocol_sha256": "a" * 64})],
    ],
)
def test_exclude_incomparable_or_invalid_records(rows):
    with pytest.raises(ValueError):
        S["score"](approve(), rows, keys)


def test_require_separate_review_and_frozen_inputs(tmp_path):
    with pytest.raises(ValueError):
        approve(independently_reviewed=False)
    folder = S["PHASE"]
    manifest = (folder / "manifest.json").read_bytes()
    approval = approve(manifest_sha256=sha256(manifest).hexdigest())
    assert len(S["load_keys"](folder, approval)) == 100
    (tmp_path / "manifest.json").write_bytes(manifest)
    (tmp_path / "tw-review.json").write_text("{}")
    with pytest.raises(ValueError, match="drift"):
        S["load_keys"](tmp_path, approval)


def test_reviewer_material_contains_locators_but_no_answer_key(monkeypatch, capsys):
    import json
    import sys

    monkeypatch.setattr(sys, "argv", ["score", "prepare-review"])
    S["main"]()
    packet = json.loads(capsys.readouterr().out)
    assert len(packet["tasks"]) == 100
    for item in packet["tasks"].values():
        assert set(item) == {
            "id",
            "category",
            "instruction",
            "question",
            "version",
            "sources",
        }
        assert item["sources"]
        assert all(
            len(r["sha256"]) == 64 and r["source"]["url"] for r in item["sources"]
        )
    monkeypatch.setattr(sys, "argv", ["score", "prepare-review", "--tasks", "UNC-07"])
    S["main"]()
    limited = json.loads(capsys.readouterr().out)["tasks"]
    assert list(limited) == ["UNC-07"]
    assert {r["source"]["pmid"] for r in limited["UNC-07"]["sources"]} == {
        "38803134",
        "22398784",
    }


def test_require_complete_independent_source_checks_for_each_selected_task():
    import json

    local = {"one": {**keys["one"], "source_hashes": [digest]}}
    review = {
        "task": "one",
        "reviewer": "synthetic",
        "reviewed_on": "2026-12-14",
        "decision": "approved",
        "checked_sources": [digest],
        "evidence_note_sha256": "3" * 64,
        "facts_verified": [True],
        "stop_verified": True,
        "rejection_verified": True,
    }

    def check(rows, manifest=digest):
        raw = json.dumps({"manifest_sha256": manifest, "items": rows}).encode()
        auth = approve(tasks=["one"], review_sha256=sha256(raw).hexdigest())
        S["validate_reviews"](raw, auth, local)

    check([review])
    for change in [
        {"decision": "disputed"},
        {"decision": "unavailable"},
        {"checked_sources": []},
        {"checked_sources": ["a" * 64]},
        {"facts_verified": [False]},
        {"facts_verified": []},
        {"stop_verified": False},
        {"rejection_verified": False},
    ]:
        with pytest.raises(ValueError, match="incomplete"):
            check([review | change])
    with pytest.raises(ValueError, match="Duplicate"):
        check([review, review])
    with pytest.raises(ValueError, match="Missing"):
        check([])
    with pytest.raises(ValueError, match="manifest"):
        check([review], "b" * 64)
    with pytest.raises(ValueError, match="file drift"):
        S["validate_reviews"](b"{}", approve(), local)
