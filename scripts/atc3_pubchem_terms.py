"""Discover search leads for uncovered ATC3 seats without creating identity aliases."""

import argparse
import json
import re
import runpy
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import urlopen

T = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
read, sha = T["read"], T["sha"]
TOKEN = re.compile(r"(?<![\w-])[a-z]{5,22}(?![\w-])")


def synonyms(raw, already):
    if "Fault" in raw:
        if (
            raw["Fault"]["Code"] != "PUGREST.NotFound"
            or raw["Fault"]["Message"] != "No CID found"
        ):
            raise ValueError("Unresolved PubChem response")
        return "no_cid", [], []
    hits = raw["InformationList"]["Information"]
    cids = [item["CID"] for item in hits]
    if (
        not cids
        or len(cids) != len(set(cids))
        or any(type(i) is not int or i < 1 for i in cids)
    ):
        raise ValueError("Invalid CID response")
    if len(cids) > 1:
        return "multiple_cids", sorted(cids), []
    names = sorted(
        {
            s.casefold()
            for s in hits[0].get("Synonym", [])
            if re.fullmatch("[a-zA-Z]{5,22}", s)
        }
        - already
    )
    return "search_only", cids, names


def cohort(selection, triage, sweep):
    plan, gaps, snap = map(read, (selection, triage, sweep))
    if (
        not plan
        or len({r["name"] for r in plan}) != len(plan)
        or not gaps["scope"] == snap["scope"] == "reading_leads_only"
        or any(
            x.get(k, False) is not False
            for x in (gaps, snap)
            for k in ("credit", "clinical_transfer")
        )
        or any(gaps[k] != snap[k] for k in ("snapshot", "through", "patch_sha256"))
    ):
        raise ValueError("Mixed or repeated cohort")
    for item in plan:
        if item["name"] not in gaps["records"] or not re.fullmatch(
            "[a-zA-Z][a-zA-Z -]{1,99}", item["query"]
        ):
            raise ValueError("Unknown selection")
    return plan, gaps, snap


def url(term):
    return (
        "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/"
        + quote(term, safe="")
        + "/synonyms/JSON"
    )


def fetch(selection, triage, sweep, cache):
    plan, _, _ = cohort(selection, triage, sweep)
    cache.mkdir(parents=True, exist_ok=True)
    manifest = cache / "plan.json"
    if manifest.exists():
        if read(manifest) != plan:
            raise ValueError("Use a separate directory for changed selection")
    else:
        with manifest.open("xb") as out:
            out.write(selection.read_bytes())
    for i, item in enumerate(plan):
        path = cache / f"pub{i}.json"
        if path.exists():
            synonyms(read(path), set())
            continue
        time.sleep(0.5)
        try:
            with urlopen(url(item["query"]), timeout=20) as response:
                raw = response.read()
        except HTTPError as exc:
            if exc.code != 404:
                raise
            raw = exc.read()
        synonyms(json.loads(raw), set())
        with path.open("xb") as out:
            out.write(raw)


def audit(selection, triage, sweep, cache, observed):
    plan, gaps, snap = cohort(selection, triage, sweep)
    if read(cache / "plan.json") != plan:
        raise ValueError("Changed query-to-file mapping")
    already = set()
    pages = set()
    for name, digest in snap["receipts"].items():
        if (
            not re.fullmatch(r"[A-Za-z0-9_-]+\.json", name)
            or sha(sweep.with_name(name)) != digest
        ):
            raise ValueError("Changed search archive")
        for receipt in read(sweep.with_name(name)).values():
            pages.add(receipt["id"])
            already.update(re.findall("[a-z]+", receipt["q"].lower()))
    if len(pages) != snap["counts"]["searches"]:
        raise ValueError("Incomplete history")
    records = {}
    index = defaultdict(list)
    for i, item in enumerate(plan):
        name = item["name"]
        path = cache / f"pub{i}.json"
        state, cids, terms = synonyms(read(path), already)
        for term in terms:
            index[term].append(name)
        records[name] = {
            "url": url(item["query"]),
            "sha256": sha(path),
            "state": state,
            "cids": cids,
            "terms": terms,
            "needed": gaps["records"][name]["needed"],
            "seats": gaps["records"][name]["seats"],
        }
    return {
        "scope": "term_discovery_only",
        "credit": False,
        "clinical_transfer": False,
        "identity_transfer": False,
        "observed": date.fromisoformat(observed).isoformat(),
        "inputs": {f.name: sha(f) for f in (selection, triage, sweep)},
        "counts": dict(Counter(r["state"] for r in records.values())),
        "names": len(records),
        "seats": sum(len(r["seats"]) for r in records.values()),
        "words": len(index),
        "shared_terms": {k: sorted(v) for k, v in index.items() if len(v) > 1},
        "not_selected": sorted(gaps["records"].keys() - records.keys()),
        "records": records,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("selection", "triage", "sweep", "cache"):
        p.add_argument(k, type=Path)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--observed", default=date.today().isoformat())
    args = vars(p.parse_args())
    retrieve = args.pop("fetch")
    observed = args.pop("observed")
    if retrieve:
        fetch(**args)
    print(json.dumps(audit(**args, observed=observed), indent=2, ensure_ascii=False))
