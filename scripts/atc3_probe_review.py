"""Reconcile named abstract leads against two frozen evidence snapshots."""

import argparse
import hashlib
import json
import runpy
from collections import Counter
from pathlib import Path

NEXT = {
    "arms": "查明同一組內是否有具名共同用藥，不跨臂配對。",
    "control": "查獨立夥伴與實際暴露，安慰劑或未治療組不算夥伴。",
    "endpoint": "追具名給藥與對照，不把指標、共病或亞群算作共同藥物。",
    "identity": "核對製劑成分與原始試驗用藥，身分不同不沿用。",
    "nondrug": "另找有具名藥物暴露的研究，物理介入不計。",
    "history": "確認當期用藥與時序，既往使用或過敏史不算合用。",
    "lab": "查有患者實際合用與對照的原始研究，離體結果另列。",
    "rescue": "核實實際接受救援的人數、先後與適應症，勿推定計畫性合用。",
    "sequence": "追逐期用藥及重疊時段，換藥不視為共同暴露。",
    "background": "拆查共用背景、具名對照與可分離的終點。",
    "addon": "補查獨立單方對照及效應，單一加藥結果不給直接夥伴分數。",
    "already": "沿用已核摘要，確認同一成分與夥伴，勿重複計數。",
    "held": "保留原圖譜暫停狀態，依對應藥對的未解訊號追查原表與版本。",
}


def read(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Repeated key {key}")
            result[key] = value
        return result

    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def links(evidence, terms, pid):
    return [
        [term, status, partner]
        for term in terms
        for status in ("after", "held")
        for partner, pmids in sorted(evidence[term.upper()][status].items())
        if pid in pmids
    ]


def reconcile(queue, limits, before, after, notes):
    if (
        queue["scope"] != "literal_probe_reading_only"
        or limits["scope"] != "reading_only"
        or any(
            data[k] is not False
            for data in (queue, limits)
            for k in ("credit", "clinical_transfer")
        )
        or before["through"] != queue["gaps_through"]
        or after["through"] < before["through"]
    ):
        raise ValueError("Wrong gap snapshot or queue")
    pending = limits["unreviewed"]
    prior = limits["reviewed"]
    if (
        sorted(notes) != sorted(pending)
        or notes.keys() & prior.keys()
        or sorted([*pending, *prior, *limits["intersection"]])
        != sorted(queue["records"])
    ):
        raise ValueError("Incomplete or overlapping reading sets")
    rows = {}
    for pid, note in sorted((prior | notes).items()):
        source = queue["records"][pid]
        terms = sorted(source["mentions"])
        if (
            not terms
            or note["terms"] != terms
            or note["abstract_sha256"] != source["abstract_sha256"]
        ):
            raise ValueError(f"Changed name or abstract {pid}")
        if pid in prior:
            continue
        status = note["status"]
        if (
            set(note) != {"terms", "abstract_sha256", "status", "reason"}
            or status not in NEXT
            or not note["reason"].strip()
        ):
            raise ValueError(f"Invalid reading note {pid}")
        old = links(before["evidence"], terms, pid)
        current = links(after["evidence"], terms, pid)
        if status == "already":
            valid = old == current and bool(old) and all(t[1] == "after" for t in old)
        elif status == "held":
            valid = bool(current) and all(t[1] == "held" for t in current)
        else:
            valid = not old and not current
        if not valid:
            raise ValueError(f"Review drug and partner again {pid}")
        rows[pid] = {**note, "before": old, "after": current, "next_step": NEXT[status]}
    return {
        "scope": "abstract_screen_only",
        "credit": False,
        "clinical_transfer": False,
        "from": before["through"],
        "through": after["through"],
        "previous": len(prior),
        "screened": len(rows),
        "counts": dict(sorted(Counter(r["status"] for r in rows.values()).items())),
        "records": rows,
    }


def report(queue, limits, before, after, notes):
    paths = (queue, limits, before, after)
    inputs = {p.name: digest(p) for p in paths}
    task = read(limits)
    if len(inputs) != 4 or task["inputs"].get(queue.name) != inputs[queue.name]:
        raise ValueError("Unbound reading list")
    verified = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))[
        "verified_cohort"
    ]
    snapshots = []
    for path in (before, after):
        patch, evidence, _ = verified(path)
        snapshots.append({"through": patch["through"], "evidence": evidence})
    return {"inputs": inputs, **reconcile(read(queue), task, *snapshots, notes)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("queue", "limits", "before", "after", "notes"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    raw = read(args.notes)
    replay = raw.get("scope") == "abstract_screen_only"
    notes = (
        {
            pid: {k: row[k] for k in ("terms", "abstract_sha256", "status", "reason")}
            for pid, row in raw["records"].items()
        }
        if replay
        else raw
    )
    result = report(args.queue, args.limits, args.before, args.after, notes)
    if replay and result != raw:
        raise ValueError("Changed review or evidence snapshot")
    print(json.dumps(result, indent=2, ensure_ascii=False))
