"""以完整處方標示組別核對重複成分。保留所有列及拒絕原因。"""

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from pydantic import ValidationError

from pharmacy_mcp.domain.models.tw_facts import indication_text
from pharmacy_mcp.domain.models.tw_formulation import (
    FORMS,
    FormulationBatch,
    VariantFormula,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_formulation import extract_formula
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs
from pharmacy_mcp.infrastructure.storage.tw_label_html import section_two


def observation(path):
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("missing_or_invalid_document")
    raw = path.read_bytes()
    return raw, {
        "document_sha256": sha256(raw).hexdigest(),
        "observed_at": datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(),
    }


def indexed_version(
    permit,
    records,
    prior,
    notes,
    raw,
    doc,
    basis,
    amounts,
    *,
    variant,
    combination=False,
    compare_prior=False,
):
    versions = {
        f["document_sha256"]
        for r in records
        for f in r["facts"]
        if f["origin"] == "label"
    }
    if compare_prior or (versions and versions != {doc["document_sha256"]}):
        previous, original = observation(prior / permit)
        if versions and versions not in (
            {original["document_sha256"]},
            {doc["document_sha256"]},
        ):
            raise ValueError("unknown_version")
        before, after = section_two(previous, permit), section_two(raw, permit)
        if (
            not before
            or not after
            or indication_text(before) != indication_text(after)
            or extract_formula(
                permit, previous, variant=variant, combination=combination
            )
            != (basis, amounts)
        ):
            raise ValueError("section_drift")
        notes["version_check"] = "same_parsed_1.1_and_normalized_2"
        if versions == {original["document_sha256"]}:
            notes.update(indexed_observation=original)
            doc = original
        else:
            notes.update(previous_observation=original)
    return doc


def reconcile(permit, records, pages, prior, notes):
    links = [
        e["attributes"]["insert_urls"] for e in records[0]["edges"] if e["source"] == 39
    ]
    url = "https://mcp.fda.gov.tw/exportpdf/" + permit
    if links != [[url]]:
        raise ValueError("requires_unique_html")
    raw, doc = observation(pages / permit)
    notes.update(url=url, latest_observation=doc)
    basis, amounts = extract_formula(permit, raw, variant=True)
    doc = indexed_version(
        permit, records, prior, notes, raw, doc, basis, amounts, variant=True
    )
    forms = [e["attributes"]["劑型"] for e in records[0]["edges"] if e["source"] == 37]
    if len(forms) != 1 or forms[0] not in FORMS[basis]:
        raise ValueError("incompatible_form")
    rows = [e["attributes"] for e in records[0]["edges"] if e["source"] == 43]
    marks = sorted({row["處方標示"] for row in rows})
    if len(marks) < 2:
        raise ValueError("no_distinct_groups")
    try:
        item = VariantFormula(
            marks=marks,
            scope="shared_active_composition",
            url=url,
            section="1.1",
            jurisdiction="TW",
            effective_on=None,
            rows_sha256=rows_digest(rows),
            form=forms[0],
            basis=basis,
            mg_by_code=amounts,
            **doc,
        )
    except ValidationError:
        raise ValueError("unverified_group_or_amount") from None
    for record in records:
        if reason := item.conflict(record):
            raise ValueError(reason)
    return item


def collect(baseline, paths, pages, prior):
    old, digest = load_profiles("20261214b-formulas")
    if baseline["profile_sha256"] != digest:
        raise ValueError("Expected v13 baseline")
    cases = {
        g["permit"]: g
        for g in baseline["gaps"]
        if "duplicate_ingredient" in g["stop_reasons"]
    }
    if len(cases) != 59 or len(baseline["gaps"]) != 383 or baseline["permits"] != 1402:
        raise ValueError("Changed denominator")
    observations, outputs = {}, {}
    snapshots = [profile_inputs(path, list(cases)) for path in paths]
    if snapshots[0][0]["snapshot"] != baseline["snapshot"]:
        raise ValueError("Expected original graph first")
    exports = [data[0]["formula_exports"] for _, data in snapshots]
    if exports != old.formulas.exports:
        raise ValueError("Unverified exports")
    for (p, gap), *records in zip(
        cases.items(), *(data for _, data in snapshots), strict=True
    ):
        notes = observations[p] = {}
        if [e["row"] for e in records[0]["edges"] if e["source"] == 43] != gap["rows"]:
            raise ValueError("Mismatched baseline rows")
        if gap["missing_codes"]:
            notes["outcome"] = "unknown_ingredient"
            continue
        if any(old.resolve(record)["mapping"] != "ambiguous" for record in records):
            raise ValueError("Expected unresolved groups")
        try:
            item = reconcile(p, records, pages, prior, notes)
        except ValueError as exc:
            notes["outcome"] = str(exc)
            continue
        notes["outcome"] = "shared_active_composition"
        outputs[p] = item
    batch = FormulationBatch(
        version="tw-profile/14", base_sha256=digest, exports=exports, permits=outputs
    )
    updated = old.with_formulas(batch, digest)
    for _, data in snapshots:
        if any(
            (updated.resolve(r)["mapping"] == "mapped") != (r["permit"] in outputs)
            for r in data
        ):
            raise ValueError("Unexpected grouped result")
    return batch, {
        "baseline_sha256": digest,
        "jurisdiction": "TW",
        "effective_on": None,
        "snapshots": [info["snapshot"] for info, _ in snapshots],
        "outcomes": Counter(n["outcome"] for n in observations.values()),
        "permits": observations,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["baseline", "r4", "current", "pages", "prior", "synonyms", "out"]:
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    baseline = args.baseline.read_bytes()
    if (
        sha256(baseline).hexdigest()
        != "ee7249d49ceb38a213041dadab9926edcc530b578167abb1f98836ad925a5193"
    ):
        raise ValueError("Expected frozen gap list")
    raw, chem = observation(args.synonyms)
    (entry,) = json.loads(raw)["InformationList"]["Information"]
    aliases = {name.casefold() for name in entry["Synonym"]}
    if (
        entry["CID"] != 2447
        or not {"bromisovalum", "bromovalerylurea", "bromvalerylurea"} <= aliases
    ):
        raise ValueError("Unverified synonym")
    batch, report = collect(
        json.loads(baseline), [args.r4, args.current], args.pages, args.prior
    )
    args.out.mkdir()
    report["gap_list_sha256"] = sha256(baseline).hexdigest()
    report["synonym_check"] = dict(
        **chem,
        url="https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/bromvalerylurea/synonyms/JSON",
        cid=2447,
        code="2824000300",
        aliases=["bromisovalum", "bromovalerylurea", "bromvalerylurea"],
    )
    (args.out / "tw_profile_formulations_20261214c.json").write_text(
        batch.model_dump_json(indent=2) + "\n"
    )
    (args.out / "observations.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    )
    print(report["outcomes"])


if __name__ == "__main__":
    main()
