"""逐證重播補齊成分碼後仍受組成限制的複方。原始文件及資料庫不入包。"""

import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from subprocess import SubprocessError

from pydantic import ValidationError
from tw_formulation_variants import indexed_version, observation

from pharmacy_mcp.domain.models.tw_formulation import (
    FORMS,
    CapsuleVariants,
    ExtendedFormula,
    Formula,
    FormulationBatch,
    rows_digest,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
from pharmacy_mcp.infrastructure.storage.tw_formulation import (
    extract_formula,
    extract_pdf,
)
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs

PRIOR = "87b98be1df237a2e80c3d3536d3f44588f560441ed01dfa4dbe347c380b901cd"
BASE = "ff2ffdda9b7dd81a60b763b599ed5f27d1aec0fb7e394e6613fe5d91d3a944aa"
RECHECK = "d4f898775ccd97611900d4ed523a77075ca1162081e391e1e1431ecc9079b245"
# Frozen layout and spelling review set including hydration, stereochemistry and basis controls.
RECHECK_PERMITS = {
    f"衛署藥製字第{n}號"
    for n in [
        "008768",
        "011059",
        "011471",
        "011493",
        "013965",
        "019083",
        "019847",
        "021855",
        "031301",
        "033160",
        "033222",
        "038473",
        "041827",
        "042436",
        "043792",
        "043838",
        "046182",
        "048395",
    ]
}


NEXT = {
    "pdf_heading": "核對原件是否為單一配方，未確認的標題、表格或不清晰拼寫不予採用。",
    "component_set": "確認無水型、立體化學與成分碼，禁止以基本名取代原名。",
    "no_insert_link": "查主管機關替代檔案或藥廠標示，須核對證號與版本。",
    "no_pdf_text": "取得可讀文字版並逐列核對原件，影像辨識結果不直接採用。",
    "unparsed_component": "向來源確認原件成分拼寫，勿自動更正。",
    "multiple_documents": "分別比對兩份文件的修訂日期、證號與配方，未確認前不選版。",
    "pdf_permit": "核對原件第一頁的證號與完整配方，補齊文字定位。",
    "unverified_pdf_groups": "逐一確認各口味的完整處方標示與含量，缺組時停止。",
    "amount": "確認原始含量與描述欄的精度，不自行捨入。",
    "basis": "查明缺少處方標示的列的計量基準，不向下填值。",
    "no_explicit_basis": "核對完整計量單位、成分拼寫與段落，不由劑型補值。",
}


def cohort(before, baseline):
    if sha256(before).hexdigest() != PRIOR or sha256(baseline).hexdigest() != BASE:
        raise ValueError("Expected frozen v14 and v15 gap lists")
    prior = {
        g["permit"] for g in json.loads(before)["gaps"] if g["mapping"] == "incomplete"
    }
    return {
        g["permit"]: g
        for g in json.loads(baseline)["gaps"]
        if g["mapping"] == "ambiguous" and g["permit"] in prior
    }


def reconcile(permit, records, pages, prior, notes, *, recheck=False):
    links = [
        u
        for e in records[0]["edges"]
        if e["source"] == 39
        for u in e["attributes"]["insert_urls"]
    ]
    notes["links"] = links
    if not links:
        raise ValueError("no_insert_link")
    if len(links) > 1:
        notes["documents"] = [
            observation(pages / f"{permit}-{index}.pdf")[1]
            for index in range(len(links))
        ]
        raise ValueError("multiple_documents")
    (url,) = links
    pdf = url.startswith("https://mcp.fda.gov.tw/insert/pdfcasefile/")
    rows = [e["attributes"] for e in records[0]["edges"] if e["source"] == 43]
    marks = sorted({r["處方標示"] for r in rows})
    grouped = len(rows) != len({r["成分代碼"] for r in rows})
    raw, doc = observation(pages / (permit + (".pdf" if pdf else ".html")))
    notes["latest_observation"] = doc
    if pdf:
        if grouped:
            raise ValueError("unverified_pdf_groups")
        if recheck:
            previous, old = observation(prior / (permit + ".pdf"))
            notes["previous_observation"] = old
            if raw != previous:
                raise ValueError("changed_pdf")
            notes["version_check"] = "identical_pdf"
        basis, amounts = extract_pdf(permit, raw, combination=True, recheck=recheck)
    else:
        basis, amounts = extract_formula(permit, raw, variant=grouped, combination=True)
        doc = indexed_version(
            permit,
            records,
            prior,
            notes,
            raw,
            doc,
            basis,
            amounts,
            variant=grouped,
            combination=True,
            compare_prior=recheck,
        )
    forms = [e["attributes"]["劑型"] for e in records[0]["edges"] if e["source"] == 37]
    if len(forms) != 1 or forms[0] not in FORMS[basis]:
        raise ValueError("incompatible_form")
    cls = (
        CapsuleVariants if grouped else ExtendedFormula if len(amounts) > 6 else Formula
    )
    extra = {"scope": "shared_active_composition", "marks": marks} if grouped else {}
    try:
        item = cls(
            url=url,
            section="PDF p.1 成分" if pdf else "1.1",
            jurisdiction="TW",
            effective_on=None,
            rows_sha256=rows_digest(rows),
            form=forms[0],
            basis=basis,
            mg_by_code=amounts,
            **extra,
            **doc,
        )
    except ValidationError:
        raise ValueError("unverified_group_or_amount") from None
    for record in records:
        if reason := item.conflict(record):
            if reason == "amount":
                notes["strengths"] = [
                    {
                        "code": r["成分代碼"],
                        "mg": r["含量"],
                        "description": r["含量描述"],
                        "label_mg": amounts[r["成分代碼"]],
                    }
                    for r in rows
                ]
            raise ValueError(reason)
    return item


def collect(args):
    baseline = args.baseline.read_bytes()
    if args.recheck:
        if (
            sha256(args.before.read_bytes()).hexdigest() != BASE
            or sha256(baseline).hexdigest() != RECHECK
        ):
            raise ValueError("Expected frozen v15 and v16 gap lists")
        cases = {
            g["permit"]: g
            for g in json.loads(baseline)["gaps"]
            if g["permit"] in RECHECK_PERMITS
            and g["stop_reasons"] == ["over_component_limit"]
        }
    else:
        cases = cohort(args.before.read_bytes(), baseline)
    old, digest = load_profiles("20261214d-formulas" if args.recheck else "20261214j")
    snapshots = [profile_inputs(path, list(cases)) for path in [args.r4, args.current]]
    exports = [data[0]["formula_exports"] for _, data in snapshots]
    if (
        len(cases) != (18 if args.recheck else 32)
        or digest != json.loads(baseline)["profile_sha256"]
        or snapshots[0][0]["snapshot"] != json.loads(baseline)["snapshot"]
        or exports != old.formulas.exports
    ):
        raise ValueError("Unverified cohort or exports")
    observations, outputs = {}, {}
    for (permit, gap), *records in zip(
        cases.items(), *(data for _, data in snapshots), strict=True
    ):
        notes = observations[permit] = {}
        if [e["row"] for e in records[0]["edges"] if e["source"] == 43] != gap[
            "rows"
        ] or any(
            r["permit"] != permit or old.resolve(r)["mapping"] != "ambiguous"
            for r in records
        ):
            raise ValueError("Unexpected baseline rows or state")
        try:
            item = reconcile(
                permit, records, args.pages, args.prior, notes, recheck=args.recheck
            )
        except ValueError as exc:
            notes["outcome"] = str(exc)
            notes["next_step"] = NEXT.get(
                str(exc), "重新查證來源版本、藥證與完整成分。"
            )
            continue
        except SubprocessError:
            notes["outcome"] = "pdf_extraction_failed"
            notes["next_step"] = NEXT["no_pdf_text"]
            continue
        notes["outcome"] = (
            "shared_active_composition"
            if isinstance(item, CapsuleVariants)
            else "single_formula"
        )
        outputs[permit] = item
    batch = FormulationBatch(
        version="tw-profile/17" if args.recheck else "tw-profile/16",
        base_sha256=digest,
        exports=exports,
        permits=outputs,
    )
    updated = old.with_formulas(batch, digest)
    for _, data in snapshots:
        if any(
            (updated.resolve(r)["mapping"] == "mapped") != (r["permit"] in outputs)
            for r in data
        ):
            raise ValueError("Unexpected combination result")
    report = {
        "previous_gaps_sha256": BASE if args.recheck else PRIOR,
        "baseline_gaps_sha256": RECHECK if args.recheck else BASE,
        "jurisdiction": "TW",
        "effective_on": None,
        "snapshots": [info["snapshot"] for info, _ in snapshots],
        "outcomes": Counter(n["outcome"] for n in observations.values()),
        "permits": observations,
    }
    if args.recheck:
        raw, proof = observation(args.prior / "3516.json")
        (entry,) = json.loads(raw)["InformationList"]["Information"]
        if entry["CID"] != 3516 or not {"Guaiphenesin", "guaifenesin"} <= set(
            entry["Synonym"]
        ):
            raise ValueError("Missing guaifenesin synonym")
        report["synonym"] = {
            **proof,
            "cid": 3516,
            "url": "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/guaifenesin/synonyms/JSON",
            "term": "Guaiphenesin",
        }
    return batch, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--recheck", action="store_true", help="重播第十七版的文字與排版核對組"
    )
    for name in ["before", "baseline", "r4", "current", "pages", "prior", "out"]:
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    batch, report = collect(args)
    args.out.mkdir()
    suffix = "e" if args.recheck else "d"
    (args.out / f"tw_profile_formulations_20261214{suffix}.json").write_text(
        batch.model_dump_json(indent=2) + "\n"
    )
    (args.out / "observations.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    )
    print(report["outcomes"])


if __name__ == "__main__":
    main()
