"""Replay the two reviewed ablation cohorts from pinned Europe PMC XML files."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from defusedxml.ElementTree import fromstring

from pharmacy_mcp.domain.models.ddi import DDIFilters
from pharmacy_mcp.infrastructure.providers.ddi import load_graph


def text(node):
    return " ".join("".join(node.itertext()).split())


def unique(pattern, value):
    matches = re.findall(pattern, value)
    if len(matches) != 1:
        raise ValueError("Missing or repeated source detail")
    return matches[0]


def section(root, identifier):
    (sec,) = root.findall(f"./body//sec[@id='{identifier}']")
    return " ".join(text(p) for p in sec.findall("p"))


def cohort_counts(rows):
    total = int(unique(r"^Cohort \(n = (\d+)\)$", rows[0][-1]))
    arms = {}
    for name in ("Apixaban", "Rivaroxaban", "Dabigatran"):
        (cell,) = [row[-1] for row in rows if len(row) > 1 and row[-2] == name]
        arms[name] = int(unique(r"^(\d+) \([\d.]+\)$", cell))
    if sum(arms.values()) != total or not all(arms.values()):
        raise ValueError("Inconsistent DOAC arms")
    return {"cohort_n": total, "apixaban_n": arms["Apixaban"]}


def postprocedure(root, rows):
    design = section(root, "sec2dot1-jcm-12-02236")
    unique(r"morning of the procedure for apixaban", design)
    unique(
        r"unfractionated heparin was injected immediately after transseptal puncture",
        design,
    )
    events = section(root, "sec3dot6-jcm-12-02236")
    unique(
        r"One patient developed a bleeding complication[^.]*\. This patient was treated with apixaban and developed bleeding from the soft palate",
        events,
    )
    return {**cohort_counts(rows), "apixaban_postprocedure_soft_palate_bleeds": 1}


def matched_counts(rows, patients):
    if (
        rows[0]
        != ["", "Before propensity score matching", "After propensity score matching"]
        or len(rows[1]) != 6
    ):
        raise ValueError("Changed matching columns")
    total = int(unique(r"^Group 1 \(n = (\d+)\)$", rows[1][3]))
    n, riva, api, edox = map(
        int,
        unique(
            r"After propensity score matching, \d+ patients were selected for comparison \(Group 1: n = (\d+) \[rivaroxaban: n = (\d+), apixaban: n = (\d+), edoxaban: n = (\d+)\]",
            patients,
        ),
    )
    if n != total or riva + api + edox != n or not all((riva, api, edox)):
        raise ValueError("Inconsistent matched arms")
    return {"matched_uninterrupted_n": total, "matched_uninterrupted_apixaban_n": api}


def major(root, rows):
    def read(number):
        return section(root, f"joa312333-sec-{number:04d}")

    unique(r"uninterruptedly used during the procedure \(Group 1\)", read(8))
    unique(r"bolus of UFH [^.]+ was administered", read(10))
    days = int(unique(r"bleeding events were assessed within (\d+) days", read(12)))
    unique(r"Major bleeding events were defined by .*?\(ISTH\)", read(12))
    events = read(18)
    unique(r"Two major bleeding events were observed in Group 1", events)
    unique(r"One major event in Group 1 [^.]+uninterrupted rivaroxaban", events)
    unique(
        r"Another major bleeding in Group 1 was pseudoaneurysm [^.]+uninterrupted apixaban",
        events,
    )
    return {
        **matched_counts(rows, read(15)),
        "matched_uninterrupted_major_bleeds": 2,
        "matched_uninterrupted_apixaban_major_bleeds": 1,
        "follow_up_days": days,
    }


def verify(folder):
    page = load_graph().lookup("apixaban", DDIFilters(partner="heparin"), 50)
    if page["truncated"]:
        raise ValueError("Incomplete query")
    result = {}
    for pmid, extract in (("36983237", postprocedure), ("32528566", major)):
        ref = page["research"][pmid]
        raw = (folder / (ref["pmcid"] + ".xml")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != ref["xml_sha256"]:
            raise ValueError(f"Changed source {pmid}")
        root = fromstring(raw)
        if (
            root.findtext("./front/article-meta/article-id[@pub-id-type='pmid']")
            != pmid
        ):
            raise ValueError("Wrong article")
        (table,) = [
            t
            for t in root.findall("./body//table-wrap")
            if t.findtext("label", "").lower() == "table 1"
        ]
        data = extract(
            root, [[text(cell) for cell in tr] for tr in table.findall(".//tr")]
        )
        (study,) = [
            s for c in page["claims"] for s in c["studies"] if s["pmid"] == pmid
        ]
        if study["measurements"] != data or not study["locator"].lower().startswith(
            "table 1 "
        ):
            raise ValueError(f"Study mismatch {pmid}")
        result[pmid] = data
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(verify(parser.parse_args().folder), indent=2))
