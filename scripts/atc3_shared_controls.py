"""Reconcile split CLL11 registrations without counting participants twice."""

import argparse
import json
import runpy
from pathlib import Path

R = runpy.run_path(str(Path(__file__).with_name("atc3_registry_reports.py")))
read, sha = R["read"], R["sha"]
TRIALS = {
    "NCT01010061": ("BO21004 (Stage 1a)", "obinutuzumab", "24401022"),
    "NCT01998880": ("BO21004 (Stage 1b)", "rituximab", "24401022"),
    "NCT02053610": ("BO21004 (Stage 2)", None, "24401022"),
    "NCT00748189": ("OMB110911", "ofatumumab", "25882396"),
}
PFS = "Progression-free Survival (PFS)"
IRC = "Progression-Free Survival (PFS), as Assessed by the Independent Review Committee (IRC)"
CONTROL = "Chlorambucil (Clb)"
G = "Obinutuzumab + Chlorambucil (GClb)"
RTX = "Rituximab + Chlorambucil (RClb)"
ARMS = {
    "NCT01010061": {G: 238, CONTROL: 118},
    "NCT01998880": {RTX: 233, CONTROL: 118},
    "NCT02053610": {RTX: 330, G: 333},
    "NCT00748189": {"Chlorambucil": 226, "Ofatumumab + Chlorambucil": 221},
}


def extract(trial, nct):
    study, drug, pid = TRIALS[nct]
    protocol = trial["protocolSection"]
    split = study.startswith("BO21004")
    if (
        protocol["identificationModule"]["nctId"] != nct
        or protocol["identificationModule"]["orgStudyIdInfo"]["id"] != study
        or protocol["designModule"]["enrollmentInfo"]
        != {"type": "ACTUAL", "count": 787 if split else 447}
    ):
        raise ValueError("Check enrollment and stage identity")
    if nct in {"NCT01010061", "NCT00748189"} and not any(
        ref.get("pmid") == pid for ref in protocol["referencesModule"]["references"]
    ):
        raise ValueError("Missing primary registry reference")
    results = trial["resultsSection"]
    flow = results["participantFlowModule"]
    if split and (
        "6 patient safety run-in prior to randomization, 781 patients were randomized"
        not in flow["recruitmentDetails"]
        or "589 patients were randomized" not in flow["preAssignmentDetails"]
        or "192 randomized" not in flow["preAssignmentDetails"]
    ):
        raise ValueError("Changed run-in or randomization")
    started = R["started"](trial, protocol["designModule"]["enrollmentInfo"])
    groups = started["groups"]
    if (
        len(groups) != 2
        or {v["title"]: v["participants"] for v in groups.values()} != ARMS[nct]
    ):
        raise ValueError("Changed stage population")
    title = PFS if split else IRC
    matches = [
        m
        for m in results["outcomeMeasuresModule"]["outcomeMeasures"]
        if m["title"] == title
    ]
    if len(matches) != 1 or matches[0]["unitOfMeasure"].lower() != "months":
        raise ValueError("Ambiguous primary PFS")
    m = matches[0]
    values = R["outcome_slice"](
        trial,
        {"measure": title, "unit": m["unitOfMeasure"], "time": None},
        interval="primary_duration",
    )
    if (
        len(values) != 2
        or {v["arm"]: v["denominator"] for v in values.values()} != ARMS[nct]
    ):
        raise ValueError("Changed PFS analysis arms")
    if len(m["analyses"]) != 1:
        raise ValueError("Check PFS hazard comparison")
    hr = m["analyses"][0]
    if (
        len(hr["groupIds"]) != 2
        or set(hr["groupIds"]) != values.keys()
        or hr["paramType"] != "Hazard Ratio (HR)"
        or hr["ciNumSides"] != "TWO_SIDED"
        or hr["ciPctValue"] != "95"
        or not 0
        < float(hr["ciLowerLimit"])
        <= float(hr["paramValue"])
        <= float(hr["ciUpperLimit"])
        < float("inf")
    ):
        raise ValueError("Invalid hazard comparison")
    return {
        "org_study": study,
        "pmid": pid,
        "add_on": drug,
        "updated": protocol["statusModule"]["lastUpdatePostDateStruct"]["date"],
        "time_frame": m["timeFrame"],
        "arms": values,
        "analysis": {
            k: hr[k]
            for k in [
                "paramValue",
                "ciLowerLimit",
                "ciUpperLimit",
                "pValue",
                "statisticalMethod",
            ]
        },
    }


def reconcile(rows):
    a, b, c = [rows[n]["arms"] for n in list(TRIALS)[:3]]

    def arm(data, label):
        return next(v for v in data.values() if v["arm"] == label)

    if arm(a, CONTROL) != arm(b, CONTROL):
        raise ValueError("Shared control results differ")
    shared = arm(a, CONTROL)["denominator"]
    stage_one = arm(a, G)["denominator"] + arm(b, RTX)["denominator"] + shared
    additional = sum(v["denominator"] for v in c.values()) - (stage_one - shared)
    if (stage_one, additional, stage_one + additional + 6) != (589, 192, 787):
        raise ValueError("Inconsistent randomization")
    return {
        "enrolled": 787,
        "safety_run_in": 6,
        "randomized": stage_one + additional,
        "stage_one": stage_one,
        "shared_controls": shared,
        "additional_randomized": additional,
        "pool": False,
    }


def audit(folder, manifest):
    receipts = read(manifest)
    if set(receipts) != set(TRIALS):
        raise ValueError("Incomplete trial family")
    rows = {}
    for nct, source in receipts.items():
        path = folder / f"u66-{nct}.json"
        if (
            source["url"] != "https://clinicaltrials.gov/api/v2/studies/" + nct
            or source["sha256"] != sha(path)
            or source["observed"] != "2027-01-02"
        ):
            raise ValueError("Changed registry capture")
        rows[nct] = extract(read(path), nct)
    return {
        "scope": "trial_context_only",
        "credit": False,
        "clinical_transfer": False,
        "manifest_sha256": sha(manifest),
        "cll11": reconcile(rows),
        "reports": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("manifest", type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())), ensure_ascii=False, indent=2))
