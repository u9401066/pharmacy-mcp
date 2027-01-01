"""核對人工摘錄的審查表與試驗登錄。只讀本機收件，不新增藥對。"""

import hashlib
import json
import runpy
import sys
from datetime import datetime
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "docs/architecture/atc3"
METRICS = ("parent_cmax", "parent_auc_inf", "M4_cmax", "M4_auc_inf")
REGISTRY = "https://clinicaltrials.gov/api/v2/studies?query.term={}&pageSize=16"


def require(ok, field):
    if not ok:
        raise ValueError(f"Protocol mismatch: {field}")


def capture(base, tag, url):
    meta = json.loads((base / f"s57-{tag}.log").read_bytes())
    raw = (base / f"s57-{tag}.raw").read_bytes()
    kind = "application/pdf" if url.endswith(".pdf") else "application/json"
    require(
        meta["request"] == url
        and meta["response"].split(";")[0] == f"200 {url} {kind}",
        tag,
    )
    require(
        datetime.fromisoformat(meta["observed"]).utcoffset() is not None, "timestamp"
    )
    require(
        len(raw) == meta["size"] and hashlib.sha256(raw).hexdigest() == meta["sha256"],
        "digest",
    )
    if kind == "application/pdf":
        require(raw.startswith(b"%PDF-"), "pdf")
    return (meta, raw)


def compare(o, metric, row):
    name = o["title"]
    m4 = metric.startswith("M4")
    require(
        ("RO5468924" in name) == m4
        and ("Alectinib" in name or "RO5424802" in name) != m4,
        "analyte",
    )
    require(
        ("Cmax" in name) == metric.endswith("cmax")
        and ("0-inf" in name) == metric.endswith("inf"),
        "endpoint",
    )
    ids = ["OG000", "OG001"]
    groups = o["groups"]
    require(
        [g["id"] for g in groups] == ids
        and [g["title"] for g in groups] == row["arms"],
        "arms",
    )
    counts = [{"groupId": i, "value": str(row["pk_n"])} for i in ids]
    require(
        len(o["denoms"]) == 1
        and o["denoms"][0]["units"] == "Participants"
        and (o["denoms"][0]["counts"] == counts),
        "denominator",
    )
    (analysis,) = o["analyses"]
    description = analysis.get("groupDescription", "") + analysis["estimateComment"]
    require(
        analysis["groupIds"] == ids
        and row["contrast"] in description
        and ("percentages" in description),
        "contrast",
    )
    require(
        analysis["paramType"] == "Geometric Least Square Mean Ratio"
        and analysis["ciPctValue"] == "90"
        and (analysis["ciNumSides"] == "TWO_SIDED"),
        "interval",
    )
    triple = [
        float(analysis[k]) for k in ("paramValue", "ciLowerLimit", "ciUpperLimit")
    ]
    require(
        triple == row["fda_pct_90ci"][metric]
        and 0 < triple[1] <= triple[0] <= triple[2],
        "estimate",
    )
    return triple


def reconcile(code, study, row):
    p = study["protocolSection"]
    ident = p["identificationModule"]
    require(
        ident["orgStudyIdInfo"]["id"] == code and ident["nctId"] == row["nct"], "study"
    )
    require(
        p["designModule"]["enrollmentInfo"]
        == {"count": row["enrolled"], "type": "ACTUAL"},
        "enrollment",
    )
    result = {"last_update": p["statusModule"]["lastUpdatePostDateStruct"]}
    if "hold" in row:
        return result
    r = study["resultsSection"]
    start = r["participantFlowModule"]["periods"][0]["milestones"][0]
    enrolled = [int(a["numSubjects"]) for a in start["achievements"]]
    require(
        start["type"] == "STARTED"
        and enrolled == row["flow"]
        and (sum(enrolled) == row["enrolled"])
        and (0 < row["pk_n"] <= enrolled[row["cohort"]] == row["paper_n"]),
        "cohort",
    )
    outcomes = r["outcomeMeasuresModule"]["outcomeMeasures"]
    result["registry_pct_90ci"] = {
        metric: compare(outcomes[i], metric, row)
        for metric, i in zip(METRICS, row["indices"], strict=True)
    }
    return result


def replay(base):
    spec = json.loads((DATA / "s57-protocols.json").read_bytes())
    receipts = json.loads((DATA / "s57-receipts.json").read_bytes())
    verify = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))[
        "verified_articles"
    ]
    papers = {
        a["pmid"]: a
        for r in receipts.values()
        for a in verify(r, base)
        if a.get("abstract")
    }
    sources = {}
    for tag, url in spec["references"].items():
        sources[tag], raw = capture(base, tag, url)
        if tag == "maxalt-label":
            label = json.loads(raw)["results"][0]
            require(
                label["set_id"] == "007b4644-e0e7-4863-9ae3-fe09676b3f5f"
                and label["effective_time"] == "20260129",
                "label",
            )
    trials = {}
    for code, row in spec["trials"].items():
        sources[code], raw = capture(base, code, REGISTRY.format(code))
        (study,) = json.loads(raw)["studies"]
        trials[code] = reconcile(code, study, row)
    anchors = {}
    for pid, terms in spec["anchors"].items():
        abstract = papers[pid]["abstract"]
        require(all(t.lower() in abstract.lower() for t in terms), pid)
        anchors[pid] = hashlib.sha256(abstract.encode()).hexdigest()
    return {
        "credit": False,
        "clinical_transfer": False,
        "sources": sources,
        "trials": trials,
        "abstract_sha256": anchors,
    }


if __name__ == "__main__":
    print(json.dumps(replay(Path(sys.argv[1])), ensure_ascii=False, indent=2))
