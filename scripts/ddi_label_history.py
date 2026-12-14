"""Rebuild the US Aciphex label chronology from two local Drugs@FDA captures."""

import argparse
import hashlib
import json
import re
import subprocess
from datetime import date, datetime
from pathlib import Path

INDEX = "https://api.fda.gov/drug/drugsfda.json?search=application_number:NDA020973"
SCAN = "f9d6db2b8fee89c7ceae545e6746065151aa347345a0aca9488325bd91ffc596"
PATIENT = "425ba4dae2370a5f0bde76830f9efec617fad8eebed7dea24d5b43eb167f2cf2"


def classify(pages):
    """Match ordered endpoints, not just percentages elsewhere on the page."""
    matches = []
    for page, raw in enumerate(pages, 1):
        text = " ".join(raw.split())
        for _ in re.finditer(
            r"AUC and Cmax for digoxin (?:of|by) 19% and 29%, respectively", text
        ):
            matches.append((page, "pk_only"))
        for _ in re.finditer(
            r"Digoxin: In healthy adult subjects \(n=16\), co-administration of 20 mg rabeprazole sodium delayed-release tablets with 2\.5 mg once daily doses of digoxin at steady state resulted in approximately 29% and 19% increase in mean Cmax and AUC\(0-24\) of digoxin",
            text,
        ):
            matches.append((page, "label_value"))
    if len(matches) != 1:
        raise ValueError("Missing or repeated PK statement")
    return matches[0]


def paired(root, name):
    a, b = [(root / tag / name).read_bytes() for tag in ("first", "again")]
    if not a or a != b:
        raise ValueError("Changed source " + name)
    return a, hashlib.sha256(a).hexdigest()


def rebuild(root, observed):
    raw, digest = paired(root, "index.json")
    index = json.loads(raw)
    (entry,) = index["results"]
    if (
        entry["application_number"] != "NDA020973"
        or index["meta"]["results"]["total"] != 1
    ):
        raise ValueError("Wrong application")
    labels = []
    missing = []
    submissions = sorted(
        entry["submissions"], key=lambda r: r["submission_status_date"]
    )
    for row in submissions:
        approved = datetime.strptime(row["submission_status_date"], "%Y%m%d").date()
        if row["submission_status"] != "AP" or approved > observed:
            raise ValueError("Review application dates")
        number = row["submission_type"] + "-" + row["submission_number"]
        docs = [d for d in row.get("application_docs", []) if d["type"] == "Label"]
        if not docs:
            missing.append(number)
            continue
        (doc,) = docs
        url = doc["url"].replace("http:", "https:")
        if not re.fullmatch(
            r"https://www\.accessdata\.fda\.gov/drugsatfda_docs/label/\d{4}/[\w,]+\.pdf",
            url,
        ):
            raise ValueError("Unexpected label URL")
        pdf, sha = paired(root, url.rsplit("/", 1)[-1])
        if not pdf.startswith(b"%PDF-") or b"%%EOF" not in pdf[-1024:]:
            raise ValueError("Invalid PDF")
        if sha == SCAN:
            page, statement = 4, "pk_only_scan"
        elif sha == PATIENT:
            page, statement = 1, "patient_info"
        else:
            pages = (
                subprocess.check_output(
                    ["pdftotext", "-q", "-raw", "-", "-"], input=pdf
                )
                .decode()
                .split("\f")
            )
            page, statement = classify(pages)
        labels.append(
            {
                "submission": number,
                "approved": approved.isoformat(),
                "page": page,
                "statement": statement,
                "url": url,
                "sha256": sha,
            }
        )
        if number in {"SUPPL-35", "SUPPL-33"}:
            (letter,) = [d for d in row["application_docs"] if d["type"] == "Letter"]
            uri = letter["url"].replace("http:", "https:")
            if not uri.startswith(
                "https://www.accessdata.fda.gov/drugsatfda_docs/appletter/"
            ):
                raise ValueError("Unexpected approval URL")
            _, pin = paired(root, uri.rsplit("/", 1)[-1])
            expected, subject = {
                "SUPPL-35": (
                    "3861ac70ae4ea9c5c6a0aa62f87070cb40c568654ecf97d1c036e16e33319968",
                    "B12 deficiency and mycophenolate mofetil",
                ),
                "SUPPL-33": (
                    "85372eb4c5210d2c12e9ab0eba8026211c6bcf631aac2b589804961af754368b",
                    "tablet and sprinkle labeling split, reorganization and contraindication updates",
                ),
            }[number]
            if pin != expected:
                raise ValueError("Review the changed approval letter")
            labels[-1]["approval_letter"] = {
                "url": uri,
                "sha256": pin,
                "page": 1,
                "effective_on": approved.isoformat(),
                "subject": subject,
                "digoxin_dose_explained": False,
            }
    if (
        len(labels) != 20
        or len({r["sha256"] for r in labels}) != 20
        or len(missing) != 13
    ):
        raise ValueError("Review the new label cohort separately")
    return {
        "nda": "NDA020973",
        "observed_on": observed.isoformat(),
        "index_url": INDEX,
        "index_sha256": digest,
        "index_updated": index["meta"]["last_updated"],
        "without_label": missing,
        "scope": "US label statements only",
        "same_trial": None,
        "pk_increase_percent": {"digoxin_auc": 19, "digoxin_cmax": 29},
        "label_value_context": {
            "healthy_adults": 16,
            "steady_state": True,
            "auc_hours": 24,
        },
        "next_step": "兩函未解釋維持量。查 SUPPL-33 送審仿單修訂對照及原試驗報告，另核實檢體及採樣點。不得由版本重複推定劑量。",
        "labels": labels,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path)
    parser.add_argument("--observed", required=True, type=date.fromisoformat)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = rebuild(args.captures, args.observed)
    payload = (json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode()
    if args.output:
        with args.output.open("xb") as out:
            out.write(payload)
    else:
        from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

        if read_batch("ddi_aciphex.json") != payload:
            raise ValueError("Changed history")
    print(len(result["labels"]), "PDFs", hashlib.sha256(payload).hexdigest())
