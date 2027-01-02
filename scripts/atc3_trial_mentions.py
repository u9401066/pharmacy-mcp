"""Index explicit registration mentions in cached abstracts for the seats one partner short."""

import argparse
import json
import re
import runpy
from collections import defaultdict
from html import unescape
from pathlib import Path

S = runpy.run_path(str(Path(__file__).with_name("atc3_section_names.py")))
read, sha = S["read"], S["sha"]
# Search words only. Neither salts nor formulations are assigned by this index.
TERMS = {
    "BOTULINUM TOXIN TYPE A": "botulinum",
    "IRON (HYDROXIDE POLYMALTOSE COMPLEX)": "polymaltose",
    "LEVOCETIRIZINE DIHYDROCHLORIDE": "levocetirizine",
    "NEOMYCIN (SULFATE)": "neomycin",
    "TRAZODONE HYDROCHLORIDE": "trazodone",
}
IDENTIFIER = re.compile(
    r"(?<![\w-])(?:ISRCTN\s*[0-9]{8}|DRKS[0-9]{8}|ACTRN[0-9]{14}|"
    r"ChiCTR(?:[0-9]{10}|-[A-Z]{2,4}-[0-9]{8})|CTRI/[0-9]{4}/[0-9]{2}/[0-9]{6}|"
    r"ITMCTR[0-9]{10}|LBCTR[0-9]{10}|IRCT[0-9]{12,14}N[0-9]+|"
    r"NTR[0-9]{4,5}|JapicCTI-[0-9]{6}|UMIN[0-9]{9}|KCT[0-9]{7}|"
    r"PACTR[0-9]{15}|TCTR[0-9]{11}|jRCT[a-z]?[0-9]{9,10})(?![\w-])",
    re.I,
)
# Preserve ambiguous local or nonstandard strings separately, never correct them.
UNVERIFIED = re.compile(
    r"(?<!\w)(?:ANZCTRN[0-9]{14}|NL[0-9]{5}\.[0-9]{3}\.[0-9]{2})(?![\w-])", re.I
)


def mentions(text):
    return [
        (t, m[0])
        for t, pattern in [("candidate", IDENTIFIER), ("unverified", UNVERIFIED)]
        for m in pattern.finditer(text)
    ]


def audit(cache, sweep, status, triage):
    queue = read(triage)
    targets = {k: v["seats"] for k, v in queue["records"].items() if v["needed"] == 1}
    terms = {k: TERMS.get(k, k.lower()) for k in targets}
    matcher = re.compile(
        r"\b(?:" + "|".join(map(re.escape, terms.values())) + r")\b", re.I
    )
    groups = defaultdict(dict)
    seen = defaultdict(set)
    linked = defaultdict(set)

    def visit(code, item):
        text = re.sub(
            "<[^>]+>", " ", unescape(item["title"] + " " + (item.get("abstract") or ""))
        )
        words = {w.lower() for w in matcher.findall(text)}
        if not words:
            return
        pid = item["pmid"]
        names = sorted(k for k, v in terms.items() if v in words)
        for k in names:
            seen[k].add(pid)
        for field_text in (item["title"], item.get("abstract") or ""):
            for kind, raw in mentions(unescape(field_text)):
                for name in names:
                    linked[name].add(pid)
                key = re.sub(r"\s+", "", raw.upper())
                v = S["M"]["fingerprint"]([item["title"], item.get("abstract")])
                record = (
                    groups[key]
                    .setdefault(pid, {})
                    .setdefault(
                        v, {"kind": kind, "names": names, "raw": [], "searches": []}
                    )
                )
                for field, val in (("raw", raw), ("searches", code)):
                    if val not in record[field]:
                        record[field].append(val)

    frozen, alerts, counts = S["scan"](cache, sweep, status, visit)
    if any(frozen[k] != queue[k] for k in ("through", "snapshot", "patch_sha256")):
        raise ValueError("Mixed seat and search snapshots")
    pids = set().union(*groups.values())
    return {
        "scope": "registration_mentions_only",
        "credit": False,
        "clinical_transfer": False,
        "through": frozen["through"],
        "inputs": {p.name: sha(p) for p in (sweep, status, triage)},
        "counts": dict(
            counts,
            seats=sum(map(len, targets.values())),
            mentions_pmids=len(pids),
            keys=len(groups),
        ),
        "targets": {
            k: {
                "seats": v,
                "word": terms[k],
                "matching_pmids": len(seen[k]),
                "linked": sorted(linked[k]),
            }
            for k, v in targets.items()
        },
        "conflicts": sorted(pids.intersection(frozen["conflicts"])),
        "publication_alerts": sorted(pids.intersection(alerts["pending"])),
        "records": dict(sorted(groups.items())),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("cache", "sweep", "status", "triage"):
        parser.add_argument(arg, type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2, ensure_ascii=False))
