"""Compare ingredient studies, direct DDI queries and Taiwan product lookups offline."""

import argparse
import asyncio
import json
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from curation import read
from ddi_update import midazolam_table
from tw_target_diff import collect

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.config import settings
from pharmacy_mcp.infrastructure.storage.tw_graph import connect

PROBES = {
    "losartan": ("CYP2C9", "urinary_losartan_to_E3174_ratio_fold", 4.9),
    "omeprazole": (
        "CYP2C19",
        "plasma_omeprazole_to_5_hydroxyomeprazole_ratio_fold",
        3.6,
    ),
}
PMID = "20668444"
MATERIAL = "potassium guaiacolsulfonate"


def check_probe(partner, page, study):
    pathway, metric, value = PROBES[partner]
    (claim,) = page["claims"]
    (reading,) = claim["studies"]
    paper = page["research"][PMID]
    if (
        page["resolution"] != "reported"
        or claim["coadministered"] != "noscapine"
        or claim["affected"] != partner
        or claim["pathways"] != [pathway]
        or reading["pathways"] != [pathway]
        or reading["relation"] != "primary_source"
        or reading["direction"] != "increased"
        or reading["design"] != "human_pd"
        or reading["measurements"] != {"participants": 12, metric: value}
        or reading["pmid"] != PMID
        or any(
            study[k] != paper[k]
            for k in ("pmid", "abstract_sha256", "doi", "title", "year")
        )
        or study["model"] != "human"
        or study["participants"] != 12
        or not any(
            o["endpoint"] == metric.removesuffix("_fold").replace("_to_", "_")
            and o["comparison"] == "baseline"
            and o["result"] == "increase"
            for o in study["observations"]
        )
    ):
        raise ValueError("Probe, cohort or provenance mismatch")


def check_material(item, refs):
    (trial,) = item["regimen_evidence"]["studies"]
    if (
        trial["pmid"] != "19407945"
        or trial["isolated_effect"] is not None
        or trial["cointerventions"] != ["intravenous ribavirin"]
        or (trial["exposed"], trial["comparator"], trial["participants"])
        != (98, 108, 206)
        or ("https://pubmed.ncbi.nlm.nih.gov/19407945/", trial["abstract_sha256"])
        not in refs
    ):
        raise ValueError("Unverified regimen or isolated effect")
    identity = item["identity_evidence"]
    (paper,) = identity["studies"]
    if (
        item["target"] is not None
        or identity["source_type"] != "reference_material"
        or identity["product_effect"] != "not_established"
        or identity["clinical_target"] is not None
        or paper["pmid"] != "6491940"
        or ("https://pubmed.ncbi.nlm.nih.gov/6491940/", paper["abstract_sha256"])
        not in refs
    ):
        raise ValueError(
            "Material analysis cannot establish a pharmacological endpoint"
        )

    endpoint = item.get("endpoint_evidence", {})
    scans = endpoint.get("studies", [])
    if len(scans) != 1 or endpoint.get("source_type") != "respiratory_water_proxy":
        raise ValueError("Missing independent potassium experiment")
    (study,) = scans
    if (
        study["pmid"] != "20321635"
        or study["model"] != "animal"
        or study["route"] != "injection"
        or study["observations"][0]["result"] != "no_effect_observed"
        or study["observations"][0]["endpoint"] != "respiratory_tract_water_content"
        or any(
            study[k] is not None
            for k in (
                "participants",
                "comparator",
                "effect_size",
                "human_expectorant_effect",
            )
        )
        or [p["page"] for p in study["pages"]] != [220, 221, 222, 223]
        or any((p["url"], p["sha256"]) not in refs for p in study["pages"])
    ):
        raise ValueError("Changed potassium endpoint or page citation")


def check_series(page, refs, capture=None):
    signal, norway = page["registry_signals"]
    norwegian_source = norway["html"]
    if (
        norway["pmid"] != "19282895"
        or norway["jurisdiction"] != "NO"
        or norway["registry"] != "RELIS Øst"
        or norway["reports"] != 4
        or norway["reports_by_year"] != {"2008": 1, "2009": 3}
        or norway["reported_events"] is not None
        or norway["reporting_ratio"] is not None
        or norway["follow_up_reported"] is not None
        or (norwegian_source["url"], norwegian_source["sha256"]) not in refs
    ):
        raise ValueError(
            "Check Norwegian reports separately from cited Swedish reports"
        )
    discrepancy = signal["discrepancy"]
    source = signal["html"]
    if (
        page["resolution"] != "case_signal_only"
        or page["claims"]
        or page["research"]
        or page["uncertainty"] != "unresolved"
        or signal["pmid"] != "17875192"
        or signal["reports"] != 8
        or signal["reported_events"] != {"bleeding": 1, "increased_inr": 7}
        or signal["follow_up_reported"] != 4
        or signal["reporting_ratio"]
        != {"measure": "PRR", "value": 11.9, "ci95": [4.1, 34.4]}
        or discrepancy["narrative"]["days"] != 6
        or discrepancy["table"]["days"] != 5
        or discrepancy["endpoint"] != "INR 7.2"
        or (source["url"], source["sha256"]) not in refs
    ):
        raise ValueError("Registry counts, discrepancy or source mismatch")
    if capture is None:
        return
    swedish, norwegian = capture
    raw = swedish.read_bytes()
    if sha256(raw).hexdigest() != source["sha256"]:
        raise ValueError("Changed HTML capture, review source before reuse")
    document = norwegian.read_bytes()
    if sha256(document).hexdigest() != norwegian_source["sha256"]:
        raise ValueError("Changed Norwegian HTML capture")
    letter = document.decode().replace("&nbsp;", " ")
    if (
        'name="citation_doi" content="' + norway["doi"] + '"' not in letter
        or "I 2008 mottok RELIS Øst en bivirkningsmelding" not in letter
        or "økt INR (&gt; 8)" not in letter
        or "I 2009 har vi mottatt ytterligere tre rapporter" not in letter
        or "i alt åtte tilfeller rapportert til det svenske bivirkningsregisteret"
        not in letter
    ):
        raise ValueError("Check RELIS events and Swedish citations")
    text = raw.decode()
    table = text.split('id="tbl1">', 1)[1].split("</tbody>", 1)[0]
    rows = table.split("<tbody>")[1].split("<tr>")[1:]
    if (
        'name="citation_pmid" content="17875192"' not in text
        or 'name="citation_doi" content="' + signal["doi"] + '"' not in text
        or "a total of eight cases" not in text
        or "bleeding in one case and increased INR in the remaining cases" not in text
        or "four cases where follow-up was reported" not in text
        or "After 6 days of noscapine (50 mg tid) INR was 7.2" not in text
        or len(rows) != signal["reports"]
        or "Five days after starting noscapine INR 7.2" not in rows[5]
        or "PRR was 11.9 (95% confidence interval 4.1, 34.4)" not in text
    ):
        raise ValueError("Review PMC narrative and table independently")


KINETICS = {
    ("glyburide", "magnesium hydroxide"): {"1931470"},
    ("dyphylline", "probenecid"): {"6851414"},
    ("tramadol", "paroxetine"): {"15903129"},
    ("tramadol", "escitalopram"): {"19710642"},
    ("chlorzoxazone", "midazolam"): {"31222796", "11736864"},
    ("chlorzoxazone", "aspirin"): {"16397290"},
    ("chlorzoxazone", "disulfiram"): {"8513656"},
    ("thiamine", "trimethoprim"): {"37151050"},
}


def check_table(page, capture):
    paper = page["research"]["31222796"]
    (claim,) = page["claims"]
    (study,) = [f for f in claim["studies"] if f["pmid"] == "31222796"]
    low, high = study["oral_auc_strata"]
    if (
        page["uncertainty"] != "unresolved"
        or page["open_questions"][0]["scope"] != "signal"
        or claim["affected"] != "midazolam"
        or low["auc_obs_gmr"] != 0.97
        or high["auc_obs_gmr"] != 2.50
        or high["abstract_auc_fold"] != 2
        or "abstract_auc_fold" in low
        or low["n"] != 12
        or high["n"] != 12
        or study["locator"] != "Table 4, AUCobs and abstract"
    ):
        raise ValueError("Changed AUC estimates, exposure or follow-up")
    if capture:
        raw = capture.read_bytes()
        if (
            sha256(raw).hexdigest() != paper["html_sha256"]
            or midazolam_table(raw) != study["oral_auc_strata"]
        ):
            raise ValueError("Changed table 4 capture")


async def replay(args):
    report, digest = read(args.fixed)
    with closing(connect(args.database)) as db:
        current, groups = collect(db, args.tfda43, report, None)
    by_name = {g["name"]: g for g in groups if g["kind"] == "ingredient"}
    ingredient = by_name["noscapine"]
    material = by_name[MATERIAL]
    if (
        PMID not in ingredient["study_pmids"]
        or material["identity_only_pmids"] != ["6491940"]
        or material["study_pmids"] != ["20321635"]
        or material["regimen_only_pmids"] != ["19407945"]
        or len(set(material["permits"])) != 67
        or len(set(ingredient["permits"])) != 39
    ):
        raise ValueError("Unexpected probe or analytical groups")
    settings.tw_graph_path = str(args.database.resolve())
    harness = PharmacyHarness()
    direct = {}
    for partner in (*PROBES, "warfarin", "midazolam"):
        for a, b in (("noscapine", partner), (partner, "noscapine")):
            reply = await harness.query(
                a, sources=["ddi-evidence"], context={"partner": b}
            )
            page = reply.data["provider_results"]["ddi-evidence"]
            if partner == "warfarin":
                if reply.status != "partial":
                    raise ValueError("Missing case-only stop")
                check_series(
                    page, {(r.uri, r.version) for r in reply.sources}, args.capture
                )
            elif partner == "midazolam":
                if (
                    reply.status != "partial"
                    or page["resolution"] != "unknown"
                    or page["claims"]
                    or page["research"]
                    or not any("不能排除交互作用" in w for w in reply.warnings)
                ):
                    raise ValueError("Unrecorded pair did not stop")
            elif reply.status != "ok":
                raise ValueError("Missing direct probe")
            if direct.setdefault(partner, page) != page:
                raise ValueError("Direction-dependent result")
    kinetics = {}
    for pair, pmids in KINETICS.items():
        for a, b in (pair, pair[::-1]):
            reply = await harness.query(
                a, sources=["ddi-evidence"], context={"partner": b}
            )
            page = reply.data["provider_results"]["ddi-evidence"]
            if (
                reply.status != ("partial" if "31222796" in pmids else "ok")
                or set(page["research"]) != pmids
                or page["truncated"]
                or kinetics.setdefault(pair, page) != page
            ):
                raise ValueError("Changed pair, evidence or query direction")
            if "31222796" in pmids:
                check_table(page, args.table)
    (snapshot,) = {p["snapshot"] for p in (*kinetics.values(), *direct.values())}

    async def query(permit, name, partner):
        response = await harness.query(
            permit,
            sources=["tw-profile"],
            context={"interactor": partner} if partner else {},
        )
        data = response.data["provider_results"]["tw-profile"]
        (product,) = data["products"]
        if (
            response.status != "partial"
            or data["snapshot"] != current["snapshot"]
            or data["profile_sha256"] != report["profile_sha256"]
            or data["ddi_snapshot"] != snapshot
            or product["permit"] != permit
            or product["mapping"] != "mapped"
        ):
            raise ValueError("Product scope or snapshot changed")
        refs = {(s.uri, s.version) for s in response.sources}
        if not partner:
            check_material(product["mechanisms"][MATERIAL], refs)
            return
        (row,) = [r for r in data["ddi"] if r["query"] == name]
        expected = direct[partner] if name == "noscapine" else kinetics[name, partner]
        if (
            row["permit"] != permit
            or row["context"] != {"system": "drug", "partner": partner}
            or row["result"] != expected
        ):
            raise ValueError("Nested DDI and direct pair disagree")
        studies = {
            s["pmid"]: s
            for s in product["mechanisms"][name]["endpoint_evidence"]["studies"]
        }
        if name != "noscapine":
            for pmid, paper in expected["research"].items():
                if (
                    studies[pmid]["abstract_sha256"] != paper["abstract_sha256"]
                    or (
                        paper["url"],
                        paper.get("html_sha256") or paper["abstract_sha256"],
                    )
                    not in refs
                ):
                    raise ValueError(
                        "Missing or mismatched ingredient / interaction source"
                    )
            return
        if partner in PROBES:
            check_probe(partner, row["result"], studies[PMID])
            return
        if partner == "midazolam":
            if not any(
                "noscapine" in w and "不能排除交互作用" in w for w in response.warnings
            ):
                raise ValueError("Missing stop for the unresolved ingredient")
            return
        check_series(row["result"], refs)
        for pmid in ("24046330", "20233183"):
            study = studies[pmid]
            if (
                study["model"] != "in_vitro_model"
                or not any(
                    o["result"] == "predicted_increase" for o in study["observations"]
                )
                or (
                    f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    study["abstract_sha256"],
                )
                not in refs
            ):
                raise ValueError("Missing model context")

    tasks = [
        (p, "noscapine", partner) for p in ingredient["permits"] for partner in direct
    ]
    tasks.extend((p, MATERIAL, None) for p in material["permits"])
    for name, partner in kinetics:
        tasks.extend((p, name, partner) for p in by_name[name]["permits"])
    for i in range(0, len(tasks), 4):
        await asyncio.gather(*(query(*task) for task in tasks[i : i + 4]))
    return {
        "report_sha256": digest,
        "snapshot": current["snapshot"],
        "tfda43": current["source"]["sha256"],
        "profile_sha256": report["profile_sha256"],
        "ddi_snapshot": snapshot,
        "registry_sha256": direct["warfarin"]["registry_sha256"],
        "registry_pmids": [s["pmid"] for s in direct["warfarin"]["registry_signals"]],
        "direct_queries": 2 * (len(direct) + len(kinetics)),
        "kinetics": [
            {
                "pair": list(pair),
                "pmids": sorted(page["research"]),
                "uncertainty": page["uncertainty"],
            }
            for pair, page in kinetics.items()
        ],
        "table4_sha256": kinetics["chlorzoxazone", "midazolam"]["research"]["31222796"][
            "html_sha256"
        ],
        "product_queries": len(tasks),
        "regimen_only_pmids": material["regimen_only_pmids"],
        "rat_water_pmids": material["study_pmids"],
        "groups": {
            g["name"]: {
                "permits": len(g["permits"]),
                "permits_sha256": sha256(
                    "\n".join(sorted(g["permits"])).encode()
                ).hexdigest(),
            }
            for g in (
                ingredient,
                material,
                by_name["thiamine"],
                by_name["chlorzoxazone"],
                by_name["tramadol"],
                by_name["glyburide"],
                by_name["dyphylline"],
            )
        },
        "pair_resolution": {k: v["resolution"] for k, v in direct.items()},
        "probe_study": PMID,
        "model_only_pmids": ["24046330", "20233183"],
        "identity_only_pmids": material["identity_only_pmids"],
        "review": "unreviewed",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("database", "tfda43", "fixed", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--capture", nargs=2, metavar=("SWEDIS_HTML", "RELIS_HTML"), type=Path
    )
    parser.add_argument("--table", type=Path)
    args = parser.parse_args()
    result = asyncio.run(replay(args))
    with args.output.open("x") as dest:
        dest.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
