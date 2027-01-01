"""Replay the s54 trial reconciliation from separate, hash-bound US public sources."""

import argparse
import hashlib
import json
import runpy
import xml.etree.ElementTree as ET
from datetime import datetime
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

M = runpy.run_path(str(Path(__file__).with_name("atc3_triage.py")))
ROOT = M["ROOT"]
TRIALS = {
    "17353373": ("NCT00359723", 13),
    "24103254": ("NCT01465685", 16),
    "36467779": ("NCT04603391", 14),
}
SET = "eb9b7377-d918-43fb-8e82-d14c85ed64a8"
SALT = "METHYLPHENIDATE HYDROCHLORIDE"


def require(value, field):
    if not value:
        raise ValueError("Recheck " + field)


def source(cache, ledger, key, url, mime="application/json"):
    path = cache / f"s55-{key}.raw"
    raw = path.read_bytes()
    meta = M["read"](path.with_suffix(".log"))
    require(
        meta["request"] == url
        and meta["response"].split(";")[0] == f"200 {url} {mime}"
        and len(raw) == meta["size"]
        and hashlib.sha256(raw).hexdigest() == meta["sha256"]
        and datetime.fromisoformat(meta["observed"]).utcoffset() is not None,
        key,
    )
    ledger[key] = meta
    return raw


def historical_tablet(root, version):
    require(
        root.find("{*}setId").get("root") == SET
        and root.find("{*}versionNumber").get("value") == str(version)
        and root.findtext(
            "{*}author/{*}assignedEntity/{*}representedOrganization/{*}name"
        )
        == "American Health Packaging",
        "label identity",
    )
    (product,) = [
        p
        for p in root.findall(".//{*}manufacturedProduct/{*}manufacturedProduct")
        if p.find("{*}code").get("code") == "68084-823"
    ]
    (active,) = [
        i
        for i in product.findall("{*}ingredient")
        if i.get("classCode").startswith("ACT")
    ]
    dose = active.find("{*}quantity")
    require(
        product.find("{*}formCode").get("displayName") == "TABLET"
        and active.findtext("{*}ingredientSubstance/{*}name") == SALT
        and dose.find("{*}numerator").attrib == {"value": "10", "unit": "mg"}
        and dose.find("{*}denominator").attrib == {"value": "1", "unit": "1"},
        "10 mg tablet",
    )
    return {
        "set_id": SET,
        "version": version,
        "effective": root.find("{*}effectiveTime").get("value"),
        "ndc": "68084-823",
        "ingredient": SALT,
        "mg": 10,
    }


def labels(cache, ledger):
    out = []
    for v in (6, 7):
        raw = source(
            cache,
            ledger,
            f"ahp{v}",
            f"https://dailymed.nlm.nih.gov/dailymed/getFile.cfm?setid={SET}&type=zip&version={v}",
            "application/zip",
        )
        with ZipFile(BytesIO(raw)) as archive:
            (info,) = [a for a in archive.infolist() if a.filename.endswith(".xml")]
            require(info.file_size < 2000000, "SPL size")
            out.append(historical_tablet(ET.fromstring(archive.read(info)), v))
    require(
        [label["effective"] for label in out] == ["20201006", "20210816"], "study dates"
    )
    nda = json.loads(
        source(
            cache,
            ledger,
            "nda",
            "https://api.fda.gov/drug/drugsfda.json?search=application_number:NDA010187",
        )
    )
    (record,) = nda["results"]
    (rit,) = [r for r in record["products"] if r["product_number"] == "006"]
    require(
        record["application_number"] == "NDA010187"
        and rit["brand_name"] == "RITALIN"
        and rit["dosage_form"] == "TABLET"
        and rit["active_ingredients"] == [{"name": SALT, "strength": "10MG"}],
        "registered brand",
    )
    return {
        "ahp": out,
        "ritalin": {
            "nda": "010187",
            "product": "006",
            "as_of": nda["meta"]["last_updated"],
            "ingredient": SALT,
            "mg": 10,
        },
    }


def primary(m, endpoint, expected, abstract):
    require(
        m["type"] == "PRIMARY"
        and endpoint in m["title"]
        and m["paramType"] == "GEOMETRIC_MEAN"
        and m["dispersionType"] == "90% Confidence Interval",
        endpoint,
    )
    require(
        m["denoms"]
        == [{"units": "Participants", "counts": [{"groupId": "OG000", "value": "24"}]}]
        and "12 subjects gave us 24 arms (2 arms/subject)"
        in m["populationDescription"],
        "paired denominator",
    )
    (measure,) = m["classes"][0]["categories"][0]["measurements"]
    values = [measure[k] for k in ("value", "lowerLimit", "upperLimit")]
    require(
        measure["groupId"] == "OG000"
        and values == expected
        and f"{values[0]} ({values[1]}, {values[2]})" in abstract,
        "GMR",
    )
    return {
        "gmr": values[0],
        "ci90": values[1:],
        "reported_participants": 24,
        "subjects": 12,
        "periods": 2,
    }


def reconcile(cache):
    ledger = {}
    rows = {}
    access = ROOT / "s54-access.json"
    receipts = ROOT / "s54-receipts.json"
    notes = M["read"](access)
    require(notes["receipts_sha256"] == M["sha"](receipts), "receipts")
    for pid, (nct, n) in TRIALS.items():
        note = notes["studies"][pid]
        receipt = M["read"](receipts)[note["searches"][0]]
        (article,) = [
            a for a in M["verified_articles"](receipt, cache) if a["pmid"] == pid
        ]
        data = json.loads(
            source(
                cache, ledger, nct, "https://clinicaltrials.gov/api/v2/studies/" + nct
            )
        )
        p = data["protocolSection"]
        design = p["designModule"]
        require(
            p["identificationModule"]["nctId"] == nct
            and design["enrollmentInfo"] == {"count": n, "type": "ACTUAL"}
            and data["hasResults"] == (pid == "36467779"),
            nct,
        )
        rows[pid] = row = {
            "nct": nct,
            "search": receipt["id"],
            "updated": p["statusModule"]["lastUpdatePostDateStruct"],
            "enrolled": n,
            "posted_results": data["hasResults"],
            "masking": design["designInfo"]["maskingInfo"]["masking"],
            "model": design["designInfo"]["interventionModel"],
        }
        if not data["hasResults"]:
            require(
                pid in [r.get("pmid") for r in p["referencesModule"]["references"]],
                "publication link",
            )
            if pid == "17353373":
                require(
                    "tapping speed"
                    in p["outcomesModule"]["primaryOutcomes"][0]["measure"]
                    and nct in article["abstract"]
                    and "remaining 12 subjects completed" in article["abstract"],
                    "motor endpoint",
                )
                row.update(
                    completed=12,
                    decision="primary_endpoint_only",
                    difference="登錄列四種盲化角色，摘要稱雙盲。13 人收案，1 人未達 levodopa 敲擊反應門檻。",
                    next_step="查盲化角色及調藥後的背景治療。顫抖另列。",
                )
            else:
                row.update(
                    decision="hold",
                    difference="登錄列單組及 Ritalin、Concerta 別名。合用 MDMA 的主觀與心血管終點不能互代。",
                    next_step="核實服用的製劑、釋放型式與交叉順序。",
                )
            continue
        xml = cache / "review" / "PMC9710314.xml"
        require(M["sha"](xml) == note["xml_sha256"], "full text")
        body = "".join(ET.parse(xml).getroot().itertext())
        require(
            nct in body
            and "dl-MPH 10 mg tablets were from a single lot source and manufactured by American Health Packaging"
            in body
            and "Ritalin®"
            in p["armsInterventionsModule"]["interventions"][0]["otherNames"],
            "product sources",
        )
        results = data["resultsSection"]
        periods = results["participantFlowModule"]["periods"]
        flow = [
            [int(a["numSubjects"]) for a in m["achievements"]]
            for period in periods
            for m in period["milestones"]
            if m["type"] in ("STARTED", "COMPLETED")
        ]
        require(
            flow == [[8, 6]] + [[6, 6]] * 5 and "Washout" in periods[1]["title"],
            "crossover flow",
        )
        row.update(started=flow[0], completed=flow[-1])
        a, b = results["outcomeMeasuresModule"]["outcomeMeasures"][:2]
        row.update(
            cmax=primary(a, "Cmax", ["1.08", "0.85", "1.37"], article["abstract"]),
            auc_inf=primary(
                b, "0-infinity", ["1.09", "0.89", "1.32"], article["abstract"]
            ),
            decision="ingredient_only",
            study_product_ndc=None,
            comparison=labels(cache, ledger),
            difference="登錄別名 Ritalin，論文錠劑來源 American Health Packaging。兩者支持相同鹽型，未核實實際品號。24 為 12 人各兩期。",
            next_step="索取發藥或批號記錄。兩個區間均越過等效上界，不能推定等效。",
        )
    return {
        "scope": "review_only",
        "access_sha256": M["sha"](access),
        "sources": ledger,
        "studies": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    print(
        json.dumps(reconcile(parser.parse_args().cache), ensure_ascii=False, indent=2)
    )
