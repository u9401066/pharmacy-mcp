"""Replay EUCTR trial searches and cross-check product fields without resolving a drug pair."""

import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from lxml import html

BASE = "https://www.clinicaltrialsregister.eu/ctr-search/"
EU = r"[0-9]{4}-[0-9]{6}-[0-9]{2}"
ENTRY = "Date on which this record was first entered in the EudraCT database:"


def read(path):
    return json.loads(path.read_bytes())


def capture(cache, key, url, kind="text/html"):
    path = cache / "review" / f"{key}.raw"
    raw = path.read_bytes()
    meta = read(path.with_suffix(".log"))
    if (
        meta["request"] != url
        or meta["response"].split(";")[0] != f"200 {url} {kind}"
        or len(raw) != meta["size"]
        or hashlib.sha256(raw).hexdigest() != meta["sha256"]
        or datetime.fromisoformat(meta["observed"]).tzinfo is None
    ):
        raise ValueError("Unverified registry capture")
    if kind == "application/json":
        return json.loads(raw), meta
    return html.fromstring(raw.decode("utf-8")), meta


def text(node):
    return " ".join(node.text_content().split())


def rows(root):
    return [
        [text(c) for c in row.xpath("./td|./th")]
        for row in root.xpath("//tr[not(.//tr) and (td or th)]")
    ]


def field(table, key):
    (value,) = [r[-1] for r in table if r[0] == key and len(r) >= 2]
    if not value:
        raise ValueError("Empty trial field")
    return value


def page_records(root, term):
    body = text(root)
    if root.xpath('//input[@id="query"]/@value') != [term]:
        raise ValueError("Wrong search term")
    records = {}
    for table in root.xpath('//table[@class="result"]'):
        (code,) = table.xpath('.//input[@name="enchx"]/@value')
        if not re.fullmatch(EU, code) or code in records:
            raise ValueError("Invalid trial identifier")
        prefix = "/ctr-search/trial/" + code + "/"
        links = [
            s.removeprefix(prefix)
            for s in table.xpath(".//a/@href")
            if s.startswith(prefix)
        ]
        if not links or any(not re.fullmatch("[A-Z]{2}|3rd|results", s) for s in links):
            raise ValueError("Missing or invalid trial links")
        records[code] = links
    if not records and "Query did not match any clinical trials." in body:
        return 0, {}
    (total,) = re.findall(
        r"([0-9]+) result\(s\) found for: " + re.escape(term) + r"\.", body
    )
    return int(total), records


def scan(cache, tag, term):
    if not re.fullmatch(r"[a-z0-9]+(?:[ -][a-z0-9]+)*", term):
        raise ValueError("Invalid intervention")
    sources = []
    trials = {}
    total = None
    for page in range(1, 101):
        q = quote(term) + (f"&page={page}" if page > 1 else "")
        root, meta = capture(cache, f"{tag}eur-{q}", BASE + "search?query=" + q)
        n, records = page_records(root, term)
        if page == 1:
            total = n
        if n != total or records.keys() & trials.keys() or (not records and total):
            raise ValueError("Changed or repeated registry page")
        sources.append(meta)
        trials.update(records)
        if len(trials) == total:
            return {"pages": sources, "trials": trials}
        if f"&page={page + 1}" not in root.xpath("//a/@href"):
            break
    raise ValueError("Truncated trial results")


def protocol(table, eudract, study):
    if field(table, "A.2") != eudract or field(table, "A.4.1").replace(
        " ", ""
    ) != study.replace(" ", ""):
        raise ValueError("Trial or sponsor identifier mismatch")
    products = []
    attributes = {
        "D.3.10.1": "unit",
        "D.3.10.2": "operator",
        "D.3.10.3": "strength",
        "D.3.9.1": "cas",
    }
    for r in table:
        key, value = r[0], r[-1]
        if key.startswith("D.IMP:"):
            if key != f"D.IMP: {len(products) + 1}":
                raise ValueError("Unexpected product order")
            products.append({"active": []})
        if not products:
            continue
        product = products[-1]
        if key == "D.3.8":
            product["active"].append({"inn": value})
        elif key in attributes:
            if not product["active"] or attributes[key] in product["active"][-1]:
                raise ValueError("Ambiguous ingredient field")
            product["active"][-1][attributes[key]] = value
        elif key in {"D.3.1", "D.3.4", "D.3.7", "D.1.2 and D.1.3", "D.2.1.1.1"}:
            if key in product:
                raise ValueError("Repeated product field")
            product[key] = value
    if not products or any(
        not p["active"]
        or any(
            not all(i.get(k) for k in ("inn", "unit", "strength", "operator"))
            for i in p["active"]
        )
        for p in products
    ):
        raise ValueError("Incomplete ingredient fields")
    return {
        "entered": field(table, ENTRY),
        "authority": field(table, "A.1"),
        "sponsor_code": field(table, "A.4.1"),
        "products": products,
    }


def results(table, code, nct, study):
    if field(table, "EudraCT number") != code:
        raise ValueError("Wrong posted results")
    out = {
        "version": field(table, "Results version number"),
        "posted": field(table, "This version publication date"),
    }
    if not any(r[0] == "Subject analysis sets values" for r in table):
        if any(
            r[0] in {"Worldwide total number of subjects", "Number of subjects"}
            for r in table
        ):
            raise ValueError("Unidentified analysis populations")
        return out
    if field(table, "Sponsor protocol code").replace(" ", "") != study.replace(" ", ""):
        raise ValueError("Result sponsor mismatch")
    out["posted_nct"] = (
        field(table, "US NCT number")
        if any(r[0] == "US NCT number" for r in table)
        else None
    )
    if out["posted_nct"] not in (None, "-", nct):
        raise ValueError("Different NCT")
    (pos,) = [j for j, r in enumerate(table) if r[0] == "Subject analysis sets values"]
    names = table[pos][1:]
    count = table[pos + 1]
    total = int(field(table, "Worldwide total number of subjects"))
    if (
        count[0] != "Number of subjects"
        or not names
        or not all(names)
        or len(set(names)) != len(names)
        or any(not n.isdecimal() or int(n) > total for n in count[1:])
    ):
        raise ValueError("Unverified group counts")
    return {
        **out,
        "enrolled": total,
        "populations": dict(zip(names, map(int, count[1:]), strict=True)),
    }


def product_groups(protocols):
    """Compare only recorded facts. Site order and local product numbers are not identities."""
    groups = {}
    for country, site in protocols.items():
        signature = []
        for product in site["products"]:
            formulation = tuple(
                product[k] for k in ("D.1.2 and D.1.3", "D.3.4", "D.3.7")
            )
            substances = tuple(
                sorted(
                    tuple(i[k] for k in ("inn", "unit", "operator", "strength"))
                    for i in product["active"]
                )
            )
            signature.append((formulation, substances))
        groups.setdefault(tuple(sorted(signature)), []).append(country)
    return sorted(sorted(g) for g in groups.values())


def reconcile(cache, tag, code, links, entry):
    nct = entry["nct"]
    if (
        not re.fullmatch(EU, code)
        or not re.fullmatch("NCT[0-9]{8}", nct)
        or not re.fullmatch("[a-z0-9]+", entry["source"])
    ):
        raise ValueError("Invalid registration identifier")
    trial, log = capture(
        cache,
        entry["source"] + "-" + nct,
        "https://clinicaltrials.gov/api/v2/studies/" + nct,
        "application/json",
    )
    info = trial["protocolSection"]
    ids = info["identificationModule"]
    eudract = [
        v["id"]
        for v in ids.get("secondaryIdInfos", [])
        if v.get("type") == "EUDRACT_NUMBER"
    ]
    if ids["nctId"] != nct or (eudract and eudract != [code]):
        raise ValueError("Conflicting trial identifiers")
    study = ids["orgStudyIdInfo"]["id"]
    pmids = {
        v["pmid"]
        for v in info["referencesModule"]["references"]
        if v.get("type") in {"DERIVED", "RESULT"} and v.get("pmid")
    }
    if not entry["pmids"] or not set(entry["pmids"]) <= pmids:
        raise ValueError("No matched original citation")
    result = {
        "nct": nct,
        "source": log,
        "sponsor_code": study,
        "explicit_eudract": bool(eudract),
        "pmids": entry["pmids"],
        "protocols": {},
    }
    for suffix in links:
        root, meta = capture(
            cache, f"{tag}imp-{code}-{suffix}", BASE + "trial/" + code + "/" + suffix
        )
        if suffix == "results":
            result["results"] = {
                "capture": meta,
                **results(rows(root), code, nct, study),
            }
        else:
            result["protocols"][suffix] = {
                "capture": meta,
                **protocol(rows(root), code, study),
            }
    if not result["protocols"] or not study.strip():
        raise ValueError("No trial protocol")
    result["matching_product_fields"] = product_groups(result["protocols"])
    return result


def replay(cache, selection):
    plan = read(selection)
    tag = plan["tag"]
    if not re.fullmatch("[a-z0-9]+", tag) or len(plan["terms"]) != len(
        set(plan["terms"])
    ):
        raise ValueError("Invalid search selection")
    searches = {t: scan(cache, tag, t) for t in plan["terms"]}
    trials = {}
    for code, entry in plan["trials"].items():
        links = searches[entry["term"]]["trials"][code]
        trials[code] = reconcile(cache, tag, code, links, entry)
    return {
        "scope": "protocol_review_only",
        "credit": False,
        "clinical_transfer": False,
        "selection_sha256": hashlib.sha256(selection.read_bytes()).hexdigest(),
        "searches": searches,
        "trials": trials,
    }


def screen_fields(root, code, term):
    """Literal mentions only. Nested translations can occur inside a value cell."""
    table = rows(root)
    if field(table, "A.2") != code:
        raise ValueError("Trial identifier mismatch")
    pattern = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.I)
    fields = set()
    ids = []
    for row in root.xpath("//tr[td]"):
        cells = row.xpath("./td")
        if len(cells) != 3:
            continue
        key = text(cells[0])
        if not re.fullmatch(r"[A-Z](?:\.\d+)+", key):
            continue
        value = " ".join(" ".join(cells[-1].itertext()).split())
        if key == "A.5.2" and value:
            ids.append(value)
        if pattern.search(value):
            fields.add(key)
    if "D.3.8" in fields:
        match = "inn"
    elif fields & {"D.2.1.1.1", "D.3.1", "D.3.2", "D.3.9.3"}:
        match = "product_name"
    elif fields == {"E.4"}:
        match = "exclusion_only"
    elif fields and fields <= {"E.3", "E.4"}:
        match = "eligibility_only"
    elif fields:
        match = "other_fields"
    else:
        match = "no_literal_match"
    return {
        "entered": field(table, ENTRY),
        "authority": field(table, "A.1"),
        "registry_ids_raw": ids,
        "fields": sorted(fields),
        "match": match,
    }


def screen(cache, selection):
    parent = replay(cache, selection)
    tag = read(selection)["tag"]
    records = {}
    for term, search in parent["searches"].items():
        for code, links in search["trials"].items():
            if code in records:
                raise ValueError("Overlapping trial terms require separate review")
            countries = [k for k in links if re.fullmatch("[A-Z]{2}", k)]
            record = {"term": term}
            records[code] = record
            if code in parent["trials"]:
                record["match"] = "already_reviewed"
                continue
            if not countries:
                record["match"] = "no_national_link"
                continue
            site = next((s for s in ("GB", "IE") if s in countries), countries[0])
            root, meta = capture(
                cache, f"{tag}imp-{code}-{site}", BASE + "trial/" + code + "/" + site
            )
            record.update(country=site, capture=meta, **screen_fields(root, code, term))
    return {
        "scope": "one_national_record_per_unreviewed_trial",
        "credit": False,
        "clinical_transfer": False,
        "selection_sha256": parent["selection_sha256"],
        "counts": dict(Counter(v["match"] for v in records.values())),
        "records": records,
    }


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("cache", type=Path)
    cmd.add_argument("selection", type=Path)
    cmd.add_argument("--screen", action="store_true")
    args = cmd.parse_args()
    action = screen if args.screen else replay
    print(json.dumps(action(args.cache, args.selection), ensure_ascii=False, indent=2))
