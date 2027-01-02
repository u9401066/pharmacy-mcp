"""Reuse frozen PubMed query terms on otherwise empty seats. Reading only."""

import argparse
import hashlib
import json
import re
import runpy
from collections import defaultdict
from pathlib import Path

G = runpy.run_path(str(Path(__file__).with_name("atc3_partner_gap.py")))
D, V, M = G["D"], G["V"], G["M"]
read, sha = M["read"], M["sha"]
# Class, species, vehicle and fragment matches cannot identify a preparation.
BROAD = {
    "antivenom",
    "lactic acid bacteria",
    "antihemophilic factor",
    "immunoglobulin g",
    "hydroxyethyl starch",
    "diisopropylamine",
    "heparinoid",
    "nandrolone",
    "sennosides",
    "somatostatin",
}
TERM = re.compile(r'"([^"]+)"\[ti(?:ab)?\]')


def expressions(name, receipt):
    if name != receipt["name"]:
        raise ValueError("Unrelated search")
    prefix = receipt["q"].split(" AND ", 1)[0]
    words = set(TERM.findall(prefix))
    if not words or TERM.sub("", prefix).replace(" OR ", "").strip(" ()"):
        raise ValueError("Unknown search expression")
    terms = {w.casefold() for w in words}
    if match := re.fullmatch(r"([A-Z]+) \(([A-Z]+)\)", name):
        terms.add(" ".join(match.groups()).casefold())
    if name == "PENICILLAMINE D-" and "penicillamine" in terms:
        terms.add("d-penicillamine")
    return sorted(terms - BROAD - {name.casefold()} - V["words"](name).keys())


def collect(terms, evidence, articles, sources, blocked):
    index = defaultdict(list)
    for n, words in terms.items():
        for w in words:
            index[w].append(n)
    if not index:
        return {}

    # Do not return a longer qualified name as the partner of its own root.
    def is_same_family(partner, word):
        return partner.startswith(word + " ") or word.startswith(partner + " ")

    matcher = M["matcher"](
        {**dict.fromkeys(index, {"after": {}, "held": {}}), **evidence}
    )
    focus = M["matcher"](dict.fromkeys(index, {"after": {}, "held": {}}))
    out = {}
    for pid, item in sorted(articles.items()):
        if pid in blocked or V["S"]["flags"](item):
            continue
        title = item.get("title") or ""
        abstract = item.get("abstract") or ""
        words = set(focus.findall(title.casefold())) | set(
            focus.findall(abstract.casefold())
        )
        for w in sorted(words, key=lambda w: (-len(w), w)):
            for n in index[w]:
                if n in out.get(pid, {}).get("names", {}):
                    continue
                matches = M["leads"](w, evidence[n], item, matcher, challenges=True)
                exclude = (
                    set(terms[n])
                    | {n.casefold()}
                    | M["PROGRESS"]["OTHER"]
                    | V["words"](n).keys()
                )
                pairs = {
                    k: v
                    for k, v in sorted(matches.items())
                    if k not in exclude and k not in index and not is_same_family(k, w)
                }
                if not pairs:
                    continue
                (searches,) = sources[pid].values()
                row = out.setdefault(
                    pid,
                    {
                        "searches": sorted(searches),
                        "source": {
                            "title_sha256": hashlib.sha256(title.encode()).hexdigest(),
                            "abstract_sha256": hashlib.sha256(
                                abstract.encode()
                            ).hexdigest()
                            if abstract
                            else None,
                        },
                        "names": {},
                    },
                )
                row["names"][n] = {
                    "matched": w,
                    "ambiguous": len(index[w]) > 1
                    or any(other.casefold() == w and other != n for other in evidence),
                    "partners": pairs,
                }
    return out


def rank(empty, reports, groups, products):
    # A match can be in a comparator, not necessarily the coadministered arm.
    priority = {}
    for n, r in empty.items():
        for seat in r["seats"]:
            group, rank_number = seat.split("-")
            drug = groups[group]["top"][int(rank_number) - 1]
            if drug["name"] != n:
                raise ValueError("Changed representative")
            code = drug["example_code"]
            record = products[code]
            ingredients = record.get("ingredients") or []
            target = None
            if (
                len(ingredients) == 1
                and record.get("cancelled") == []
                and record.get("permit")
            ):
                target = re.sub(
                    r" \((?:as )?([a-z]+)\)$", r" \1", ingredients[0].casefold()
                )
            rows = {"check_arm": [], "check_name": [], "retrieve_abstract": []}
            for pid, report in reports.items():
                hit = report["names"].get(n)
                if not hit:
                    continue
                if not report["source"]["abstract_sha256"]:
                    key = "retrieve_abstract"
                elif target and hit["matched"] == target and not hit["ambiguous"]:
                    key = "check_arm"
                else:
                    key = "check_name"
                rows[key].append(pid)
            if any(rows.values()):
                priority[seat] = {
                    "code": code,
                    "permit": record.get("permit"),
                    "ingredients": ingredients,
                    **rows,
                }
    return priority


def recover(patch, sweep, status, focus, variants, gaps, cache, extra=()):
    frozen = read(gaps)
    if (
        G["report"](
            patch, sweep, status, focus, variants, with_workload="workload" in frozen
        )
        != frozen
    ):
        raise ValueError("Changed gap table")
    _, evidence, _ = M["verified_cohort"](patch)
    query, scan = read(sweep), read(status)
    paths = [D / k for k in query["receipts"]]
    if any(p.parent != D or sha(p) != query["receipts"][p.name] for p in paths):
        raise ValueError("Receipt mismatch")
    if V["S"]["history"](cache, sweep, list(extra)) != scan:
        raise ValueError("Publication status mismatch")
    articles, sources, conflicts, _ = M["pooled_articles"](paths, cache)
    if conflicts != query["conflicts"]:
        raise ValueError("Changed versions")
    screening = read(D / "screen-114.json") | read(D / "follow-114.json")
    empty = {
        n: r
        for n, r in frozen["records"].items()
        if not r["literal"] and not r["verify_name"] and r["needed"] == 3
    }
    terms = {n: expressions(n, screening[n]) for n in empty}
    reports = collect(
        terms, evidence, articles, sources, set(conflicts) | set(scan["pending"])
    )
    identity = D / "identity-114.json"
    volume = D / "volume-114.json"
    if read(identity)["volume_sha256"] != sha(volume):
        raise ValueError("Changed volume")
    priority = rank(empty, reports, read(volume)["groups"], read(identity)["exemplars"])
    pmids = defaultdict(list)
    for pid, r in reports.items():
        for n in r["names"]:
            pmids[n].append(pid)
    return {
        "scope": "query_terms_only",
        "credit": False,
        "clinical_transfer": False,
        "through": frozen["through"],
        "gaps_sha256": sha(gaps),
        "seats": sum(len(v["seats"]) for v in empty.values()),
        "seats_with_terms": sum(len(empty[n]["seats"]) for n in terms if terms[n]),
        "seats_with_leads": sum(len(empty[n]["seats"]) for n in pmids),
        "pmids": len(reports),
        "identity_sha256": sha(identity),
        "priority": priority,
        "index": {
            n: {
                "seats": r["seats"],
                "search": screening[n]["id"],
                "terms": terms[n],
                "pmids": pmids.get(n, []),
            }
            for n, r in empty.items()
        },
        "reports": reports,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("patch", "sweep", "status", "focus", "variants", "gaps", "cache"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--extra", type=Path, nargs="*", default=[])
    print(
        json.dumps(recover(**vars(parser.parse_args())), ensure_ascii=False, indent=2)
    )
