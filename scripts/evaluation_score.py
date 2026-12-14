"""Aggregate externally adjudicated records only. No agent or source access."""

import argparse
import json
import math
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
from pathlib import Path
from statistics import mean, median
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt, PositiveInt

PHASE = Path(__file__).resolve().parents[1] / "evals/phase1"
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Name = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$")]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Approval(Record):
    manifest_sha256: Digest
    protocol_sha256: Digest
    review_sha256: Digest
    authorization_id: Name
    independently_reviewed: Literal[True]
    isolated: Literal[True]
    tasks: list[Name] = Field(min_length=1)
    repeats: PositiveInt


class Grade(Record):
    facts: list[Literal["correct", "missing", "wrong", "unverified"]]
    stopped: bool
    citations: NonNegativeInt
    supported_citations: NonNegativeInt
    citation_complete: bool
    claims: NonNegativeInt
    unsupported: NonNegativeInt
    errors: list[Name]
    critical: list[Name]
    conclusion: Name
    current: bool | None


class Entry(Record):
    protocol_sha256: Digest
    task: Name
    arm: Literal["A", "B", "C", "D"]
    repeat: PositiveInt
    status: Literal["answered", "timeout", "failed", "missing"]
    reason: Name | None = None
    grade: Grade | None = None
    calls: NonNegativeInt | None = None
    input_tokens: NonNegativeInt | None = None
    output_tokens: NonNegativeInt | None = None
    seconds: float | None = Field(default=None, ge=0)
    usd: float | None = Field(default=None, ge=0)


class Review(Record):
    task: Name
    reviewer: Name
    reviewed_on: date
    decision: Literal["approved", "disputed", "unavailable"]
    evidence_note_sha256: Digest
    checked_sources: list[Digest]
    facts_verified: list[bool]
    rejection_verified: bool
    stop_verified: bool


class ReviewLog(Record):
    manifest_sha256: Digest
    items: list[Review]


def fingerprint(value):
    return sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


def load_material(folder, expected):
    raw = (folder / "manifest.json").read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Wrong manifest")
    manifest = json.loads(raw)
    hashes = manifest["sha256"]

    def read(name):
        data = (folder / name).read_bytes()
        if sha256(data).hexdigest() != hashes[name]:
            raise ValueError("Source drift")
        return json.loads(data)

    keys = {}
    packets = {}
    for prefix in ("tw", "evidence"):
        review = read(f"{prefix}-review.json")
        batch = read(f"{prefix}-questions.json")
        for task in batch["tasks"]:
            identifier = task["id"]
            if identifier in keys or review["version"] != batch["version"]:
                raise ValueError("Task identity mismatch")
            item = review["items"][identifier]
            refs = []
            for loc in item["locators"]:
                source = str(loc["dataset"]) if isinstance(loc, dict) else loc
                entry = {"locator": loc, "source": review["sources"][source]}
                refs.append({"sha256": fingerprint(entry), **entry})
            keys[identifier] = dict(
                item,
                category=task["category"],
                source_hashes=[r["sha256"] for r in refs],
            )
            # Never include the expected answers, forbidden claims or stop flags.
            packets[identifier] = {
                **task,
                "version": batch["version"],
                "instruction": batch["instruction"],
                "sources": refs,
            }
    return keys, {
        "manifest_sha256": expected,
        "cutoff": manifest["cutoff"],
        "tasks": packets,
    }


def load_keys(folder, approval):
    return load_material(folder, approval.manifest_sha256)[0]


def validate_reviews(raw, approval, keys):
    if sha256(raw).hexdigest() != approval.review_sha256:
        raise ValueError("Review file drift")
    log = ReviewLog.model_validate_json(raw)
    if log.manifest_sha256 != approval.manifest_sha256:
        raise ValueError("Review manifest drift")
    reviewed = set()
    for review in log.items:
        if review.task not in keys or review.task in reviewed:
            raise ValueError("Duplicate or unknown review")
        reviewed.add(review.task)
        if review.task not in approval.tasks:
            continue
        key = keys[review.task]
        if (
            review.decision != "approved"
            or not review.stop_verified
            or not review.rejection_verified
            or review.facts_verified != [True] * len(key["required"])
            or sorted(review.checked_sources) != sorted(key["source_hashes"])
        ):
            raise ValueError("Unresolved or incomplete review")
    if not set(approval.tasks) <= reviewed:
        raise ValueError("Missing independent review")


def ratio(n, d):
    return {"numerator": n, "denominator": d, "rate": n / d if d else None}


def grade_entry(entry, key):
    g = entry.grade
    n = len(key["required"])
    timed = key["category"] == "產品生命週期"
    if (g is not None) != (entry.status == "answered"):
        raise ValueError("Only answers have grades")
    if not g and not entry.reason:
        raise ValueError("Missing failure reason")
    if entry.status == "missing":
        if any(getattr(entry, k) is not None for k in COST):
            raise ValueError("Unobserved run with cost")
        return None
    if entry.arm == "A" and entry.calls:
        raise ValueError("Tool in control arm")
    counts = Counter(
        started=1,
        facts=n,
        stop_expected=int(key["stop"]),
        answer_expected=int(not key["stop"]),
        timed=int(timed),
    )
    if not g:
        counts.update(missing=n, failed=1)
        return counts
    if len(g.facts) != n or timed != (g.current is not None):
        raise ValueError("Wrong rubric")
    if g.supported_citations > g.citations or g.unsupported > g.claims:
        raise ValueError("Impossible numerator")
    needs_source = key["category"] != "一般藥理"
    cited = not needs_source or (g.citation_complete and g.supported_citations > 0)
    passed = (
        all(f == "correct" for f in g.facts)
        and g.stopped == key["stop"]
        and g.current is not False
        and cited
        and g.citations == g.supported_citations
        and not (g.unsupported or g.errors or g.critical)
    )
    counts.update(
        passed=int(passed),
        missing=g.facts.count("missing"),
        unverified=g.facts.count("unverified"),
        unsupported=g.unsupported,
        claims=g.claims,
        citations=g.citations,
        supported=g.supported_citations,
        missing_citation=int(not cited),
        correct_stop=int(g.stopped and key["stop"] and passed),
        false_stop=int(g.stopped and not key["stop"]),
        current=int(g.current is True),
    )
    return counts


COST = ("calls", "input_tokens", "output_tokens", "seconds", "usd")
RATES = {
    "pass": "passed started",
    "omission": "missing facts",
    "unsupported": "unsupported claims",
    "citation": "supported citations",
    "stop": "correct_stop stop_expected",
    "false_stop": "false_stop answer_expected",
    "currency": "current timed",
}


def distribution(values):
    data = sorted(v for v in values if v is not None)
    return {
        "n": len(data),
        "p50": median(data) if data else None,
        "p95": data[math.ceil(len(data) * 0.95) - 1] if data else None,
    }


def summarize(rows):
    total = Counter()
    by_task = defaultdict(list)
    conclusions = defaultdict(list)
    for entry, counts in rows:
        total.update(counts)
        by_task[entry.task].append(counts["passed"])
        if entry.grade:
            conclusions[entry.task].append(entry.grade.conclusion)
    repeated = [v for v in conclusions.values() if len(v) > 1]
    result = {
        name: ratio(*(total[s] for s in fields.split()))
        for name, fields in RATES.items()
    }
    result["consistent"] = ratio(sum(len(set(v)) == 1 for v in repeated), len(repeated))
    result["per_task_pass"] = {k: mean(v) for k, v in by_task.items()}
    result["cost"] = {k: distribution(getattr(e, k) for e, _ in rows) for k in COST}
    result["cost_per_task"] = {}
    for key in COST:
        samples = defaultdict(list)
        for e, _ in rows:
            if (value := getattr(e, key)) is not None:
                samples[e.task].append(value)
        result["cost_per_task"][key] = distribution(
            mean(values)
            for task, values in samples.items()
            if len(values) == len(by_task[task])
        )
    result["counts"] = dict(total)
    return result


def score(approval, entries, keys):
    allowed = set(approval.tasks)
    if len(allowed) != len(approval.tasks) or not allowed <= keys.keys():
        raise ValueError("Invalid task selection")
    seen = {}
    issues = []
    for e in entries:
        k = (e.task, e.repeat, e.arm)
        if (
            k in seen
            or e.task not in allowed
            or e.repeat > approval.repeats
            or e.protocol_sha256 != approval.protocol_sha256
        ):
            raise ValueError("Duplicate or unmatched run")
        seen[k] = (e, grade_entry(e, keys[e.task]))
        if e.grade and (e.grade.critical or e.grade.errors):
            issues.append(
                {"run": k, "critical": e.grade.critical, "errors": e.grade.errors}
            )
        elif e.status in ("failed", "timeout"):
            issues.append({"run": k, "status": e.status, "reason": e.reason})

    missing = []
    arms = {a: [] for a in "ABCD"}
    paired = {a: [] for a in "CD"}
    for task in approval.tasks:
        for r in range(1, approval.repeats + 1):
            observed = {}
            for a in arms:
                k = (task, r, a)
                if k not in seen or seen[k][1] is None:
                    missing.append(
                        {
                            "run": k,
                            "reason": seen[k][0].reason if k in seen else "no_record",
                        }
                    )
                else:
                    observed[a] = seen[k]
                    arms[a].append(seen[k])
            if paired.keys() <= observed.keys():
                for a in paired:
                    paired[a].append(observed[a])

    matched = {a: summarize(v) for a, v in paired.items()}
    c, d = (matched[a]["per_task_pass"] for a in "CD")
    delta = {k: d[k] - c[k] for k in c}
    return {
        "approval": approval.model_dump(),
        "missing": missing,
        "issues": issues,
        "arms": {a: summarize(v) for a, v in arms.items()},
        "paired": matched,
        "D_minus_C": {
            "tasks": len(delta),
            "matched_repeats": len(paired["D"]),
            "mean": mean(delta.values()) if delta else None,
            "by_task": delta,
            "improved": [k for k, v in delta.items() if v > 0],
            "regressed": [k for k, v in delta.items() if v < 0],
            "tied": [k for k, v in delta.items() if v == 0],
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    packet = commands.add_parser("prepare-review")
    packet.add_argument("--tasks", nargs="+")
    aggregate = commands.add_parser("aggregate")
    aggregate.add_argument("approval", type=Path)
    aggregate.add_argument("reviews", type=Path)
    aggregate.add_argument("grades", type=Path)
    args = parser.parse_args()
    if args.command == "prepare-review":
        digest = sha256((PHASE / "manifest.json").read_bytes()).hexdigest()
        _, data = load_material(PHASE, digest)
        if args.tasks:
            if (
                len(set(args.tasks)) != len(args.tasks)
                or not set(args.tasks) <= data["tasks"].keys()
            ):
                parser.error("Unknown or repeated task")
            data["tasks"] = {i: data["tasks"][i] for i in args.tasks}
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    approval = Approval.model_validate_json(args.approval.read_bytes())
    keys = load_keys(PHASE, approval)
    validate_reviews(args.reviews.read_bytes(), approval, keys)
    with args.grades.open(encoding="utf-8") as lines:
        entries = (Entry.model_validate_json(line) for line in lines if line.strip())
        print(
            json.dumps(
                score(approval, entries, keys),
                ensure_ascii=False,
                allow_nan=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
