"""Screen registered salt variants for reading. Never alter a name, DDI or score."""

import argparse
import json
import re
import runpy
from collections import defaultdict
from pathlib import Path

F = runpy.run_path(str(Path(__file__).with_name("atc3_reading_focus.py")))
M, S, ROOT = F["M"], F["S"], F["ROOT"]
SPELLINGS = (
    ("hydrochloride", "hcl"),
    ("hydrobromide", "hbr"),
    ("sulfate", "sulphate"),
    ("mesylate", "mesilate"),
)
QUALIFIERS = {s: variants for variants in SPELLINGS for s in variants}
QUALIFIERS.update(
    {
        s: (s,)
        for s in (
            "benzoate",
            "oxalate",
            "besylate",
            "maleate",
            "tartrate",
            "diaspartate",
            "dihydrochloride",
            "bitartrate",
            "methanesulphonate",
        )
    }
)
NAME = re.compile(r"([a-z]{5,})(?: *\( *(?:as )?([a-z]+) *\)| ([a-z]+))")


def words(name):
    match = NAME.fullmatch(name.casefold())
    if not match:
        return {}
    root, a, b = match.groups()
    qualifiers = QUALIFIERS.get(a or b)
    if not qualifiers:
        return {}
    out = {root: "unqualified"}
    for suffix in qualifiers:
        form = f"{root} {suffix}"
        if form != name.casefold():
            out[form] = "spelling"
    return out


FORMULATION = re.compile(
    r"\b(?:fixed.dose|formulations?|combination products?|bioequivalence)\b|[a-z]{5,}\s*/\s*[a-z]{5,}",
    re.I,
)


def screen(evidence, names, articles, sources, omit, prior):
    forms = defaultdict(dict)
    for n in sorted(names):
        if len(evidence[n]["after"]) >= 3:
            continue
        for word, kind in words(n).items():
            forms[word][n] = kind
    if not forms:
        return {}
    pattern = M["matcher"](dict.fromkeys(forms, {"after": {}, "held": {}}))
    partners = M["matcher"](
        {**dict.fromkeys(forms, {"after": {}, "held": {}}), **evidence}
    )
    exact = M["matcher"]({n: {"after": {}, "held": {}} for n in names})
    rows = {}
    for pid, article in sorted(articles.items()):
        if pid in omit or S["flags"](article):
            continue
        text = " ".join(article.get(k) or "" for k in ("title", "abstract")).casefold()
        targets = set(pattern.findall(text))
        if not targets:
            continue
        explicit = set(exact.findall(text))
        leads = {}
        for word in sorted(targets, key=lambda w: (-len(w), w)):
            for n, kind in forms[word].items():
                if n in leads or n.casefold() in explicit:
                    continue
                found = M["leads"](
                    word, evidence[n], article, partners, challenges=True
                )
                excluded = forms.keys() | {n.casefold()} | set(prior.get((pid, n), ()))
                found = {k: v for k, v in sorted(found.items()) if k not in excluded}
                if found:
                    leads[n] = {"matched": word, "kind": kind, "partners": found}
        if leads:
            (searches,) = sources[pid].values()
            action = F["action"](article, False, [])
            if action not in (
                "check_assay_role",
                "retrieve_abstract",
            ) and FORMULATION.search(text):
                action = "check_formulation"
            rows[pid] = {"searches": sorted(searches), "names": leads, "action": action}
    return rows


def diff(previous, current):
    def directions(report):
        return {
            (pid, n, p): [v["matched"], v["kind"], r["action"], hint]
            for pid, r in report["reports"].items()
            for n, v in r["names"].items()
            for p, hint in v["partners"].items()
        }

    a, b = directions(previous), directions(current)
    return {
        "from": previous["through"],
        "through": current["through"],
        "added": sorted(b.keys() - a.keys()),
        "removed": sorted(a.keys() - b.keys()),
        "changed": sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
        "unchanged": sum(a[k] == b[k] for k in a.keys() & b.keys()),
    }


def archive(patch, sweep, status, cache, extra=()):
    frozen, evidence, names = M["verified_cohort"](patch)
    queue = M["read"](sweep)
    scan = M["read"](status)
    if (
        scan["scope"] != "publication_status_review_only"
        or queue["scope"] != "reading_leads_only"
        or scan["credit"] is not False
        or queue["patch_sha256"] != M["sha"](patch)
        or scan["sweep_sha256"] != M["sha"](sweep)
        or frozen["through"] != queue["through"]
        or scan["through"] != queue["through"]
    ):
        raise ValueError("Snapshot mismatch")
    paths = [ROOT / k for k in queue["receipts"]]
    if any(p.parent != ROOT or M["sha"](p) != queue["receipts"][p.name] for p in paths):
        raise ValueError("Receipt mismatch")
    if S["history"](cache, sweep, list(extra)) != scan:
        raise ValueError("Changed publication status")
    articles, sources, conflicts, _ = M["pooled_articles"](paths, cache)
    if conflicts != queue["conflicts"]:
        raise ValueError("Version mismatch")
    prior = {
        (r["pmid"], n): partners
        for r in queue["candidates"]
        for n, partners in r["pairs"].items()
    }
    return (
        frozen,
        evidence,
        names,
        articles,
        sources,
        set(conflicts) | set(scan["pending"]),
        prior,
    )


def report(patch, sweep, status, cache, extra=()):
    frozen, evidence, names, articles, sources, omit, prior = archive(
        patch, sweep, status, cache, extra
    )
    rows = screen(evidence, names, articles, sources, omit, prior)
    seen = {n for _, n in prior}
    index = {}
    for pid, row in rows.items():
        for n in row["names"]:
            index.setdefault(
                n,
                {
                    "seats": sorted(names[n]),
                    "no_previous_lead": n not in seen,
                    "pmids": [],
                },
            )["pmids"].append(pid)
    return {
        "scope": "reading_only",
        "credit": False,
        "clinical_transfer": False,
        "through": frozen["through"],
        "sweep_sha256": M["sha"](sweep),
        "status_sha256": M["sha"](status),
        "counts": {
            "reports": len(rows),
            "names": len(index),
            "new_seats_with_leads": sum(
                len(r["seats"]) for r in index.values() if r["no_previous_lead"]
            ),
        },
        "index": dict(sorted(index.items())),
        "reports": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("patch", "sweep", "status", "cache"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--extra", type=Path, nargs="*", default=[])
    parser.add_argument("--changes-from", type=Path)
    args = vars(parser.parse_args())
    old = args.pop("changes_from")
    current = report(**args)
    if old:
        prior = M["read"](old)
        if prior["scope"] != "reading_only" or prior["credit"] is not False:
            raise ValueError("Wrong comparison")
        current = {
            "scope": "reading_changes_only",
            "credit": False,
            "prior_sha256": M["sha"](old),
            **diff(prior, current),
        }
    print(json.dumps(current, ensure_ascii=False, indent=2))
