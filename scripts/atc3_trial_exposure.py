"""Replay v03 full-text checks and keep protocol arms distinct from observed drug counts."""

import argparse
import json
import re
import runpy
from pathlib import Path

M = runpy.run_path(str(Path(__file__).with_name("atc3_method_leads.py")))
D = Path(__file__).resolve().parents[1] / "docs/architecture/atc3"
read = M["read"]
sha = M["sha"]


def exposure(record, enrolled, antivirals, interferon):
    protocol = record["protocolSection"]
    drugs = protocol["armsInterventionsModule"]["interventions"]
    (arbidol,) = [r for r in drugs if r["name"] == "Arbidol Hydrochloride Granules"]
    enrollment = protocol["designModule"]["enrollmentInfo"]
    if (
        protocol["identificationModule"]["nctId"] != "NCT04273763"
        or record["hasResults"] is not False
        or enrollment != {"type": "ACTUAL", "count": sum(enrolled)}
        or sorted(arbidol["armGroupLabels"]) != ["Group A", "Group B"]
        or "recommended but not enforced" not in arbidol["description"]
        or len(enrolled) != 2
        or antivirals != enrolled
        or any(not 0 <= a <= b for a, b in zip(interferon, enrolled, strict=True))
    ):
        raise ValueError("Recheck trial arms and reported exposures")
    return {
        "scope": "trial_exposure_review_only",
        "credit": False,
        "clinical_transfer": False,
        "nct": "NCT04273763",
        "pmid": "32881359",
        "updated": protocol["statusModule"]["lastUpdatePostDateStruct"]["date"],
        "registry_status": protocol["statusModule"]["overallStatus"],
        "posted_results": False,
        "order": ["bromhexine hydrochloride", "control"],
        "enrolled": enrolled,
        "antiviral_class": antivirals,
        "interferon_alpha2b": interferon,
        "arbidol_optional": True,
        "arbidol": None,
        "hydroxychloroquine_sulfate": None,
        "overlap": None,
        "interaction_estimate": None,
        "reason": "表三的抗病毒藥人數為類別合計，註腳列出兩藥，未逐藥分組。另列 interferon，無分藥交互作用終點。",
        "next_step": "查分藥交叉表與各層終點，不由方案或合計回填。",
    }


def replay(cache):
    notes = read(D / "v04-notes.json")
    expected = read(D / "v03-trials.json")["groups"]["check_population_and_arms"]
    if len(notes) != len(expected) or set(notes) != set(expected):
        raise ValueError("Incomplete review")
    checked = read(D / "v03-checked.json")
    trace = M["trace_sources"](cache, checked, notes)
    if trace != read(D / "v04-trace.json"):
        raise ValueError("Changed passages")
    row = read(D / "v04-registry.json")
    path = cache / "v04-br.raw"
    if (
        row["url"] != "https://clinicaltrials.gov/api/v2/studies/NCT04273763"
        or row["http"] != 200
        or row["sha256"] != sha(path)
    ):
        raise ValueError("Changed registry record")
    root = M["_article"](
        (cache / "review/PMC7719397.xml").read_bytes(), "32881359", "PMC7719397"
    )
    paragraphs = [" ".join(n.itertext()) for n in root.findall("./body//p")]
    if (
        "NCT04273763" not in paragraphs[13]
        or "arbidol hydrochloride" not in paragraphs[41]
        or "hydroxychloroquine sulfate" not in paragraphs[41]
    ):
        raise ValueError("Missing registry reference or footnote")
    (table,) = [
        t
        for t in root.findall("./body//table-wrap")
        if t.findtext("label") == "Table 3"
    ]
    rows = table.findall(".//tr")

    def counts(i, label):
        cells = [" ".join(" ".join(c.itertext()).split()) for c in rows[i]]
        if len(cells) != 3 or not cells[0].startswith(label):
            raise ValueError("Changed exposure row")
        return [int(s.split()[0]) for s in cells[1:]]

    header = [" ".join(" ".join(n.itertext()).split()) for n in rows[0]]
    enrolled = []
    for label, text in zip(("BRH", "Control"), header[1:], strict=True):
        hit = re.fullmatch(label + r" group \( n = ([1-9][0-9]*)\)", text)
        if not hit:
            raise ValueError("Missing or reversed trial groups")
        enrolled.append(int(hit[1]))
    return exposure(
        read(path), enrolled, counts(2, "Antiviral drugs"), counts(3, "Interferon")
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    args = parser.parse_args()
    print(json.dumps(replay(args.cache), indent=2, ensure_ascii=False))
