"""Replay a fixed ATC3 evidence ledger without promoting search results."""

import argparse
import csv
import hashlib
import json
import re
import runpy
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "docs/architecture/atc3"
BEFORE = "20261215-azole-statin"
AFTER = "20270102-u84b"
DIRECT = {
    "human_pk",
    "human_pk_pd",
    "human_pd",
    "randomized_trial",
    "OCLA randomized trial",
}
OTHER = {
    "glycyrrhiza glabra extract (low glycyrrhizic acid)",
    "glycyrrhizin",
    "st. john's wort",
    "caffeine",
    "grapefruit juice",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def capture(plan, cache):
    excludes_humans = runpy.run_path(str(Path(__file__).with_name("ddi_update.py")))[
        "excludes_human_index"
    ]
    out = {}
    for row in plan:
        name = row["name"]
        code = row["id"]
        if name in out or not re.fullmatch("[a-zA-Z0-9_-]{1,80}", code):
            raise ValueError("Duplicate name or unsafe id")
        sdk = row["engine"] == "sdk"
        path = cache / ("hits" if sdk else "pub") / (code + ".json")
        hit = read(path)
        if sdk:
            q, n, results, total, observed = (
                hit[k] for k in ("q", "limit", "items", "total", "observed")
            )
            warnings = hit["warnings"]
        elif row["engine"] == "unified_search":
            meta = hit["source_metadata"]["pubmed"]
            q = meta["logical_query"]
            if (
                hit["search_status"]["state"] != "completed"
                or not meta["query_executed"]
                or q != meta["physical_query"]
                or meta["provider_mode"] != "relevance"
                or meta.get("relaxation_attempts")
            ):
                raise ValueError("Relaxed or incomplete search")
            n, results, total, warnings = (
                15,
                hit["articles"],
                meta["total_available"],
                meta["warnings"],
            )
            observed = (
                datetime.fromtimestamp(path.stat().st_mtime, UTC).date().isoformat()
            )
        else:
            raise ValueError("Unknown engine")
        ids = [r["pmid"] for r in results]
        if (
            warnings
            or (q, n) != (row["q"], row["limit"])
            or not q.strip()
            or excludes_humans(q)
            or not 1 <= n <= 100
            or total is None
            or len(ids) != min(n, total)
            or len(ids) != len(set(ids))
            or any(not re.fullmatch("[1-9][0-9]{0,11}", i) for i in ids)
        ):
            raise ValueError(f"Review search {code}")
        out[name] = {
            **row,
            "observed": observed,
            "sha256": sha(path),
            "total": total,
            "pmids": ids,
        }
    return out


def verify_partial(exclusions, receipts, cache=None):
    """A short SDK page is never a negative result, even after a narrower search."""
    valid = {row["id"]: row for row in receipts.values()}
    seen = set()
    for row in exclusions:
        code = row["id"]
        alternate = valid.get(row["replacement"])
        if (
            not re.fullmatch("[a-zA-Z0-9_-]{1,80}", code)
            or code in seen
            or code in valid
            or row["reason"] != "partial_response_excluded"
            or not row["q"].strip()
            or not 1 <= row["limit"] <= 100
            or not 0 <= row["returned"] < min(row["limit"], row["total"])
            or not re.fullmatch("[a-f0-9]{64}", row["sha256"])
            or not alternate
            or alternate["q"] == row["q"]
            or len(alternate["pmids"]) != min(alternate["limit"], alternate["total"])
        ):
            raise ValueError("Invalid partial search or replacement")
        seen.add(code)
        if cache is not None:
            path = cache / "hits" / (code + ".json")
            raw = read(path)
            if (
                sha(path) != row["sha256"]
                or raw["warnings"]
                or len(raw["items"]) != row["returned"]
                or any(row[k] != raw[k] for k in ("q", "limit", "observed", "total"))
            ):
                raise ValueError("Partial search does not replay")


def plan(rows):
    return [
        {
            k: r[k]
            for k in ("name", "id", "q", "limit", "engine", "reason", "old")
            if k in r
        }
        for r in rows.values()
    ]


def pairs(claims):
    refs = defaultdict(set)
    disputed = set()
    context = defaultdict(set)
    for claim in claims:
        key = tuple(sorted(claim["pair"]))
        if claim.get("signals"):
            disputed.add(key)
        for s in claim.get("studies", []):
            context[key].add(s["pmid"])
            if (
                s["relation"] in ("primary_source", "supporting_endpoint")
                and s["design"] in DIRECT
                and s.get("comparison_basis")
                not in {
                    "combination_vs_untreated",
                    "discretionary_rescue",
                    "titrated_rescue",
                }
            ):
                refs[key].add(s["pmid"])
    for key in disputed:
        refs.setdefault(key, set())
    selected = defaultdict(dict)
    withheld = defaultdict(dict)
    for (a, b), pmids in sorted(refs.items()):
        if a == b or {a, b} & OTHER:
            continue
        for left, right in ((a, b), (b, a)):
            dst = withheld if (a, b) in disputed else selected
            dst[left.upper()][right] = sorted(
                context[a, b] if dst is withheld else pmids
            )
    return selected, withheld


def align_registration(graph, groups, ident, after, held, link, exemplars):
    """Require every reviewed presentation before linking one ranked name."""
    name = link["term"].upper()
    target = link["target"].upper()
    found = {
        f"{group}-{rank}": item["example_code"]
        for group, data in groups.items()
        for rank, item in enumerate(data["top"], 1)
        if item["name"] == name
    }
    if (
        sha(ROOT / "identity-114.json") != link["identity_sha256"]
        or found.keys() != exemplars.keys()
        or graph.reviewed_name(link["term"]) != link
        or after.get(name)
        or held.get(name)
        or not after.get(target)
    ):
        raise ValueError(f"Unverified {target.lower()} name")
    for seat, (code, permit, form) in exemplars.items():
        product = ident["exemplars"].get(code, {})
        if (
            found[seat] != code
            or product.get("permit") != permit
            or product.get("cancelled") != []
            or product.get("form") != form
            or product.get("ingredients") != [link["registered"]]
        ):
            raise ValueError(f"Changed {target.lower()} exemplar")
    after[name] = after[target]
    held[name] = held.get(target, {})
    return {name: link}


def align_names(graph, groups, ident, after, held):
    """Bind exact NHI aliases to graph keys without changing historical cohorts."""
    from pharmacy_mcp.domain.models.ddi import NHI_STUDY_NAMES

    matched = {}
    for link in NHI_STUDY_NAMES:
        group, rank = link["seat"].split("-")
        exemplar = groups[group]["top"][int(rank) - 1]
        name = exemplar["name"]
        product = ident["exemplars"][exemplar["example_code"]]
        target = link["target"].upper()
        if (
            name.casefold() != link["term"]
            or exemplar["example_code"] != link["code"]
            or product["permit"] != link["permit"]
            or product.get("cancelled")
            or product["ingredients"] != [link["registered"]]
            or graph.reviewed_name(link["term"]) != link
            or name in matched
            or after.get(name)
            or held.get(name)
            or not after.get(target)
        ):
            raise ValueError("Unverified study name")
        matched[name] = link
        after[name] = after[target]
        held[name] = held[target]
    return matched


def report(receipts, through, follow=None):
    from pharmacy_mcp.infrastructure.providers.ddi import load_graph

    baseline = load_graph(BEFORE)
    latest = load_graph(through)
    before, _ = pairs(baseline.reports["claims"])
    after, held = pairs(latest.reports["claims"])
    volume = read(ROOT / "volume-114.json")
    ident = read(ROOT / "identity-114.json")
    if ident["volume_sha256"] != sha(ROOT / "volume-114.json"):
        raise ValueError("Wrong identity cohort")
    groups = volume["groups"]
    aliases = (
        align_names(latest, groups, ident, after, held)
        if through >= "20261231-s18"
        else {}
    )
    from pharmacy_mcp.domain.models.ddi import REGISTRY_NAMES

    for start, link, exemplars in REGISTRY_NAMES:
        if through >= start:
            aliases.update(
                align_registration(latest, groups, ident, after, held, link, exemplars)
            )
    if through >= "20270102-u19b":
        from pharmacy_mcp.domain.models.ddi import D_PENICILLAMINE_NAME as stereo

        name = stereo["term"].upper()
        target = stereo["target"].upper()
        seat = groups["M01C"]["top"][0]
        ledger = ROOT / "u19-stereo.json"
        if (
            sha(ledger) != stereo["source_sha256"]
            or seat["name"] != name
            or seat["example_code"] != stereo["code"]
            or ident["exemplars"][stereo["code"]]["status"] != stereo["permit_status"]
            or latest.reviewed_name(stereo["term"]) != stereo
            or after.get(name)
            or held.get(name)
            or not after.get(target)
        ):
            raise ValueError("Unverified D-penicillamine spelling")
        aliases[name] = stereo
        after[name] = after[target]
        held[name] = held.get(target, {})
    from pharmacy_mcp.domain.models.ddi import RIBOFLAVIN_NAME, SERRAPEPTASE_NAME

    for start, manifest, historic, expected_atc in (
        ("20270102-u23b", "u23-name.json", RIBOFLAVIN_NAME, "A11HA04"),
        ("20270102-u84b", "u84-name.json", SERRAPEPTASE_NAME, "B06AA91"),
    ):
        if through < start:
            continue
        group, rank = historic["seat"].split("-")
        seat = groups[group]["top"][int(rank) - 1]
        name = historic["term"].upper()
        target = historic["target"].upper()
        product = ident["exemplars"][historic["code"]]
        if (
            sha(ROOT / manifest) != historic["source_sha256"]
            or seat["name"] != name
            or seat["example_code"] != historic["code"]
            or seat["atc"] != [expected_atc]
            or (expected_atc == "B06AA91" and product["atcs"] != ["V03AX"])
            or product["cancelled"] != historic["cancelled"]
            or product["permit"] != historic["permit"]
            or product["ingredients"] != [historic["registered"]]
            or latest.reviewed_name(historic["term"]) != historic
            or after.get(name)
            or held.get(name)
            or not after.get(target)
        ):
            raise ValueError("Unverified historical spelling")
        aliases[name] = historic
        after[name] = after[target]
        held[name] = held.get(target, {})
    pair_matches = {}
    # Only these individually checked protocols can contribute to a salt.
    # Keep historical snapshots stable, even when the same PMID covers two trials.
    for start, group, rank, code, target, partners, pmid, digest in (
        (
            "20270101-s62b",
            "G02C",
            3,
            "AC32942100",
            "bromocriptine",
            ("octreotide",),
            "8045964",
            "785c05edae76cf369615dfce7aa71a100c7d60a9ea64994b8fedf60e7ae973da",
        ),
        (
            "20270101-t88b",
            "N06A",
            2,
            "AA49629100",
            "escitalopram",
            ("cimetidine", "omeprazole"),
            "16120067",
            "b6666cf1aa48a799bb3ad0404db0237f00f6a4b2ff3a23da5fd1271736138a9c",
        ),
        (
            "20270102-t91b",
            "C01E",
            2,
            "BC26097100",
            "ivabradine",
            ("omeprazole", "lansoprazole"),
            "16988209",
            "a69405f02cc66aa1d73c5ab144e438b1a2e4e2697564ebef39afd7ff76ed24de",
        ),
        (
            "20270102-t91b",
            "C01E",
            2,
            "BC26097100",
            "ivabradine",
            ("capsaicin",),
            "36241872",
            "2ed39949f1cefa659d242707157566d2506294a378226217662a7aa2f12e1000",
        ),
    ):
        if through < start:
            continue
        seat = groups[group]["top"][rank - 1]
        name = seat["name"]
        for partner in partners:
            link = latest.protocol_name(name.casefold(), partner)
            if (
                seat["example_code"] != code
                or not link
                or link["target"] != target
                or link["pmid"] != pmid
                or link["permit"] != ident["exemplars"][code]["permit"]
                or link["abstract_sha256"] != digest
                or partner in after[name]
                or partner in held[name]
            ):
                raise ValueError(f"Changed study mapping for {code} and {partner}")
            root = target.upper()
            if pmid in after[root].get(partner, []):
                after[name][partner] = [pmid]
            elif pmid in held[root].get(partner, []):
                held[name][partner] = held[root][partner]
            else:
                raise ValueError("Missing reviewed study")
            pair_matches.setdefault(name, {})[partner] = link
    if through >= "20270102-u71b":
        from pharmacy_mcp.domain.models.ddi import MALEATE_SOURCE, MALEATE_STUDIES

        path = ROOT / "u72-salt.json"
        verified = read(path)
        seat = groups["G02A"]["top"][1]
        name = seat["name"]
        if (
            sha(path) != MALEATE_SOURCE
            or sha(ROOT / "u72-access.json") != verified["access_sha256"]
            or verified["identity_sha256"] != sha(ROOT / "identity-114.json")
            or verified["code"] != seat["example_code"]
            or verified["term"] != name.lower()
        ):
            raise ValueError("Changed G02A-2 substance")
        for partner, (pid, digest) in MALEATE_STUDIES.items():
            link = latest.protocol_name(verified["term"], partner)
            if (
                not link
                or any(
                    link[k] != verified[k]
                    for k in ("term", "target", "unii", "cid", "permit")
                )
                or link["pmid"] != pid
                or link["abstract_sha256"] != digest
                or after[link["target"].upper()].get(partner) != [pid]
                or partner in held[name]
                or partner in after[name]
            ):
                raise ValueError("Unverified maleate study")
            # The reversal report does not enumerate those treated.
            bucket = held if link["scope"] == "rescue_denominator_unknown" else after
            bucket[name][partner] = [pid]
            pair_matches.setdefault(name, {})[partner] = link
    names = {x["name"] for v in groups.values() for x in v["top"]}
    supp = {}
    with (ROOT / "supplement-114.tsv").open(encoding="utf8", newline="") as f:
        for drug, partner, pmid, question in csv.reader(f, delimiter="\t"):
            name = drug.upper()
            if (
                name in names
                or name in supp
                or not any(
                    set(c["pair"]) == {drug, partner}
                    and any(s["pmid"] == pmid for s in c.get("studies", []))
                    for c in baseline.reports["claims"]
                )
            ):
                raise ValueError("Invalid supplement")
            supp[name] = {"partner": partner, "pmid": pmid, "question": question}
    for name, r in receipts.items():
        code = r["id"].removesuffix("-alternate")
        if re.fullmatch("[A-Z][0-9]{2}[A-Z]-[012]", code):
            group, index = code.split("-")
            if groups[group]["top"][int(index)]["name"] != name:
                raise ValueError("Wrong seat in search")
        elif code.removeprefix("supp-").upper() != name or (
            name in supp
        ) != code.startswith("supp-"):
            raise ValueError("Wrong name in search")
    if receipts.keys() != names | supp.keys() or any(
        r["name"] != k for k, r in receipts.items()
    ):
        raise ValueError("Search denominator changed")
    if follow is not None:
        empty = {name for name, entry in receipts.items() if not entry["pmids"]}
        if follow.keys() != empty or any(
            entry["name"] != name or entry["id"] != receipts[name]["id"] + "-follow"
            for name, entry in follow.items()
        ):
            raise ValueError("Follow-up must match previous zeros")
    leads = {name: row["pmids"] for name, row in (receipts | (follow or {})).items()}
    seats = {}
    for code, g in groups.items():
        for rank, r in enumerate(g["top"], start=1):
            name = r["name"]
            exemplar = r["example_code"]
            check = ident["exemplars"][exemplar]
            seats[f"{code}-{rank}"] = {
                "name": name,
                "example_code": exemplar,
                "identity": check["status"],
                "insert_link": bool(check.get("inserts")),
                "before": len(before[name]),
                "after": len(after[name]),
            }
    counts = {}
    for label, keys in (
        ("seats", [r["name"] for r in seats.values()]),
        ("names", sorted(names)),
        ("supplement", sorted(supp)),
    ):
        counts[label] = {
            "n": len(keys),
            "with_leads": sum(bool(receipts[k]["pmids"]) for k in keys),
            "including_follow_up": sum(bool(leads[k]) for k in keys),
        }
        for phase, d in (("before", before), ("after", after)):
            counts[label][phase] = {
                f"at_least_{i}": sum(len(d[k]) >= i for k in keys) for i in (1, 3)
            }
    counts["seats"]["field_match_and_3"] = sum(
        row["identity"] == "concordant_fields" and row["after"] >= 3
        for row in seats.values()
    )
    ranked = {}
    for name, row in sorted(receipts.items()):
        todo = ["check_product_version_route"]
        if held[name]:
            todo.append("compare_discordant_endpoints")
        if row.get("reason") or not row["pmids"]:
            todo.append("check_synonyms_and_label")
        if not leads[name]:
            todo.append("seek_regulator_insert")
        if len(after[name]) < 3:
            todo.append("seek_partner_studies")
        if leads[name]:
            todo.append("screen_title_hits")
        ranked[name] = {
            **({"name_match": aliases[name]} if name in aliases else {}),
            **({"pair_matches": pair_matches[name]} if name in pair_matches else {}),
            "before": before[name],
            "after": after[name],
            "held": held[name],
            "next": todo,
        }
    return {
        "volume_sha256": ident["volume_sha256"],
        "identity_sha256": sha(ROOT / "identity-114.json"),
        "supplement_sha256": sha(ROOT / "supplement-114.tsv"),
        "baseline": baseline.snapshot,
        "through": through,
        "snapshot": latest.snapshot,
        "counts": counts,
        "classes": len(groups),
        "short_classes": {
            k: len(v["top"]) for k, v in groups.items() if len(v["top"]) < 3
        },
        "retries": dict(
            Counter(x["reason"] for x in receipts.values() if x.get("reason"))
        ),
        "seats": seats,
        "supplement": supp,
        "evidence": ranked,
    }


def delta(prior, current):
    """Keep a compact, reversible patch relative to a complete frozen report."""
    for key in (
        "volume_sha256",
        "identity_sha256",
        "supplement_sha256",
        "baseline",
        "supplement",
        "classes",
        "short_classes",
        "receipts_sha256",
        "follow_sha256",
        "retries",
    ):
        if prior.get(key) != current.get(key):
            raise ValueError(f"Different cohort or searches: {key}")
    changed = {}
    for table in ("seats", "evidence"):
        if prior[table].keys() != current[table].keys():
            raise ValueError("Denominator changed")
        rows = {}
        for key, item in current[table].items():
            old = prior[table][key]
            if old == item:
                continue
            if old["before"] != item["before"] or (
                table == "seats"
                and any(
                    old[k] != item[k]
                    for k in ("name", "example_code", "identity", "insert_link")
                )
            ):
                raise ValueError("Seat or baseline mismatch")
            rows[key] = item
        changed[table] = rows
    return {
        "from": prior["snapshot"],
        "from_batch": prior["through"],
        "snapshot": current["snapshot"],
        "through": current["through"],
        "counts": current["counts"],
        "previous_counts": prior["counts"],
        "reached_three": [
            k
            for k, row in changed["seats"].items()
            if prior["seats"][k]["after"] < 3 <= row["after"]
        ],
        "lost_three": [
            k
            for k, row in changed["seats"].items()
            if row["after"] < 3 <= prior["seats"][k]["after"]
        ],
        **changed,
    }


def abstract(receipts, cache, search, pmid):
    """Read one unmodified abstract from a verified local receipt, without exporting it."""
    rows = {k: v for k, v in receipts.items() if v["id"] == search}
    if len(rows) != 1 or not re.fullmatch("[1-9][0-9]{0,11}", pmid):
        raise ValueError("Identify one search and PMID")
    row = next(iter(rows.values()))
    if pmid not in row["pmids"] or capture(plan(rows), cache) != rows:
        raise ValueError("PMID or receipt does not replay")
    sdk = row["engine"] == "sdk"
    raw = (cache / ("hits" if sdk else "pub") / (search + ".json")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != row["sha256"]:
        raise ValueError("Capture changed during review")
    items = json.loads(raw)["items" if sdk else "articles"]
    item = next(i for i in items if i["pmid"] == pmid)
    body = item.get("abstract")
    if not isinstance(body, str) or not body.strip():
        raise ValueError("No abstract in this receipt")
    # An inequality followed by another can look like a markup tag.
    return {
        "search": search,
        "pmid": pmid,
        "observed": row["observed"],
        "publication_types": item.get("publication_types"),
        "abstract_sha256": hashlib.sha256(body.encode()).hexdigest(),
        "abstract": body,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["capture", "plan", "report", "abstract"])
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--search")
    parser.add_argument("--pmid")
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--through", default=AFTER)
    parser.add_argument("--follow", type=Path)
    parser.add_argument(
        "--excluded",
        type=Path,
        help="Verify excluded partial SDK pages against their replacement receipts",
    )
    parser.add_argument("--sdk", action="store_true")
    parser.add_argument(
        "--prior", type=Path, help="Store only changes from a full report"
    )
    a = parser.parse_args()
    if a.prior and a.mode != "report":
        parser.error("--prior requires report")
    if a.excluded and a.mode != "capture":
        parser.error("--excluded requires capture")
    if a.mode == "abstract":
        if a.output or not (a.search and a.pmid and a.cache) or a.sdk or a.follow:
            parser.error(
                "Use abstract RECEIPTS --cache DIR --search ID --pmid PMID without an output file"
            )
        print(
            json.dumps(
                abstract(read(a.input), a.cache, a.search, a.pmid), ensure_ascii=False
            )
        )
        return
    if not a.output or a.search or a.pmid:
        parser.error("Supply an output file. --search and --pmid require abstract")
    source = read(a.input)
    if a.mode == "capture":
        if not a.cache:
            parser.error("Use --cache with captured PubMed pages")
        result = capture(source, a.cache)
        if a.excluded:
            verify_partial(read(a.excluded), result, a.cache)
    elif a.mode == "plan":
        result = plan(source)
        if a.sdk:
            for item in result:
                item["engine"] = "sdk"
    else:
        result = report(source, a.through, read(a.follow) if a.follow else None)
        if a.follow:
            result["follow_sha256"] = sha(a.follow)
        result["receipts_sha256"] = sha(a.input)
        if a.prior:
            previous = read(a.prior)
            old = report(
                source, previous["through"], read(a.follow) if a.follow else None
            )
            if a.follow:
                old["follow_sha256"] = sha(a.follow)
            old["receipts_sha256"] = sha(a.input)
            if previous != old:
                raise ValueError("Prior report does not replay")
            result = delta(previous, result)
            result["prior_sha256"] = sha(a.prior)
        print(result["counts"])
    with a.output.open("x", encoding="utf8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
