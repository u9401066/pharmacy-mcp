"""Flag inconsistent arm sizes and bound same-cohort overlap without assuming coadministration."""

import argparse
import json
import re
import runpy
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_method_leads.py")))
read = M["read"]


def overlap(n, first, second):
    """Only defined for two participant counts sharing one denominator."""
    if any(type(k) is not int or not 0 <= k <= n for k in (n, first, second)) or n == 0:
        raise ValueError("Invalid participant counts")
    return {
        "minimum": max(0, first + second - n),
        "maximum": min(first, second),
        "concurrent_use": "unknown",
    }


def compare_headers(headers):
    """Group explicit '(N=...)' headings by literal arm. Do not merge synonyms."""
    arms = {}
    for label, cells in headers.items():
        for cell in cells:
            match = re.fullmatch(r"(.+?)\s*\([nN]\s*=\s*([0-9]+)\)", cell)
            if not match:
                continue
            name, n = match.groups()
            if label in arms.setdefault(name, {}) or not int(n):
                raise ValueError("Invalid or repeated heading")
            arms[name][label] = int(n)
    return {k: v for k, v in arms.items() if len(set(v.values())) > 1}


def audit(cache, directory):
    path = directory / "u73-screen.json"
    report = read(path)
    if (
        M["screen_sources"](
            cache,
            read(directory / "u70-checked.json"),
            read(directory / "u70-preflight.json"),
            read(directory / "u73-plan.json"),
        )
        != report
    ):
        raise ValueError("Changed source review")
    changes = {}
    control = None
    for pid, row in report["records"].items():
        if row["state"] != "fulltext_review":
            continue
        raw = (cache / "review" / (row["pmc"] + ".xml")).read_bytes()
        root = M["_article"](raw, pid, row["pmc"])
        headers = {}
        for i, table in enumerate(
            root.findall("./body//table-wrap")
            + root.findall("./floats-group/table-wrap"),
            1,
        ):
            cells = table.findall(".//tr")
            if not cells:
                continue
            key = f"{i}. {table.findtext('label', '')}"
            header = [" ".join(" ".join(col.itertext()).split()) for col in cells[0]]
            headers[key] = header
            if pid == "33152450" and table.findtext("label") == "Table 2":
                if header[2] != "Control (n = 18)" or control is not None:
                    raise ValueError("Unverified cohort")
                control = {}
                for tr in cells[1:]:
                    text = [" ".join(" ".join(col.itertext()).split()) for col in tr]
                    if text[0] in ("Hydroxychloroquine", "Arbidol"):
                        m = re.fullmatch(r"([0-9]+)\s*\([0-9.]+\)", text[2])
                        if not m or text[0] in control:
                            raise ValueError("Unverified treatment count")
                        control[text[0]] = int(m[1])
        if conflicts := compare_headers(headers):
            changes[pid] = conflicts
    if not control or len(control) != 2:
        raise ValueError("Missing drug margins")
    return {
        "scope": "review_only",
        "credit": False,
        "clinical_transfer": False,
        "review_sha256": M["sha"](path),
        "different_headers": changes,
        "margins": {
            "pmid": "33152450",
            "table": "Table 2",
            "arm": "Control",
            "n": 18,
            "counts": control,
            "same_cohort_only": overlap(18, *control.values()),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("directory", type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2, ensure_ascii=False))
