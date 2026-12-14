"""Read a local antibiotic catalog. Emit only national lookup requests or audit metadata."""

import argparse
import json
import re
from collections import Counter
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from pharmacy_mcp.domain.models.tw_graph import GraphFilters, normalize
from pharmacy_mcp.infrastructure.storage.tw_graph import connect, metadata, query_graph

# Explicit combination names only. Never tokenize arbitrary brands, salt forms or routes.
COMBINATIONS = {
    "amoxicillin/clavulanate": ["amoxicillin", "clavulanate"],
    "ampicillin-sulbactam": ["ampicillin", "sulbactam"],
    "ceftazidime-avibactam": ["ceftazidime", "avibactam"],
    "ceftolozane-tazobactam": ["ceftolozane", "tazobactam"],
    "imipenem-cilastatin": ["imipenem", "cilastatin"],
    "piperacillin/tazobactam": ["piperacillin", "tazobactam"],
    "trimethoprim-sulfamethoxazole": ["trimethoprim", "sulfamethoxazole"],
}


def catalog(folder):
    import yaml

    records = {}
    for path in sorted(folder.glob("*.yaml")):
        if path.name == "_index.yaml":
            continue
        if path.is_symlink() or path.stat().st_size > 2_000_000:
            raise ValueError("Invalid catalog file")
        raw = path.read_bytes()
        item = yaml.safe_load(raw)
        key = item["id"]
        if not re.fullmatch(r"DRUG-[A-Z0-9-]+", key) or key in records:
            raise ValueError("Duplicate or malformed drug ID")
        identity = item["identification"]
        records[key] = {
            "active": item.get("status") == "active",
            "name": normalize(identity["generic_name"]),
            "atc": (identity.get("international") or {}).get("atc_code") or "",
            "sha256": sha256(raw).hexdigest(),
            "codes": [
                r.get("code")
                for r in (identity.get("taiwan") or {}).get("nhi_codes", [])
                if isinstance(r, dict)
            ],
        }
    if not records:
        raise ValueError("Empty catalog")
    return records


def request_for(record, known):
    if not record["active"]:
        return "inactive", None
    atc = record["atc"]
    if not isinstance(atc, str) or not re.fullmatch(
        "[A-Z][0-9]{2}[A-Z]{2}[0-9]{2}", atc
    ):
        return "missing_or_unverified_atc", None
    name = record["name"]
    parts = COMBINATIONS.get(name, [name])
    if not set(parts) <= known:
        return "unreviewed_name", None
    return "ready_for_lookup", {
        "query": atc,
        "sources": ["tw-graph"],
        "context": {"system": "atc", "scope": "listed", "expected_ingredients": parts},
        "limit": 10,
    }


def handoff(records, decision, known):
    if (
        set(decision) != {"decision_status", "selected_drug_id", "selected_drug"}
        or decision["decision_status"] != "ready"
    ):
        raise ValueError("Require minimal ready decision without patient fields")
    item = records.get(decision["selected_drug_id"])
    if not item or normalize(decision["selected_drug"]) != item["name"]:
        raise ValueError("Unknown or conflicting identity")
    reason, request = request_for(item, known)
    if not request:
        raise ValueError(reason)
    return {"catalog_row_sha256": item["sha256"], "lookup": request}


def audit(records, known, graph, nhi):
    counts = Counter()
    nhi_counts = Counter()
    private = []
    with closing(connect(graph)) as g, closing(connect(nhi)) as db:
        info = metadata(g)
        nhi_sha = dict(db.execute("SELECT * FROM metadata"))["sha256"]
        for identifier, item in records.items():
            reason, request = request_for(item, known)
            codes = []
            if item["active"]:
                for code in item["codes"]:
                    if not isinstance(code, str) or not re.fullmatch(
                        "[A-Z0-9]{10}", code
                    ):
                        state = "placeholder_or_invalid"
                    else:
                        values = {
                            x[0]
                            for x in db.execute(
                                "SELECT DISTINCT atc_code FROM nhi_drugs WHERE nhi_code=?",
                                (code,),
                            )
                        }
                        if not values:
                            state = "no_history"
                        elif not item["atc"] or values != {item["atc"]}:
                            state = "check_atc"
                        else:
                            state = "history_only"
                    nhi_counts[state] += 1
                    codes.append(
                        {
                            "status": state,
                            "code": code if state != "placeholder_or_invalid" else None,
                            "observed_atc": sorted(values)
                            if state != "placeholder_or_invalid"
                            else [],
                        }
                    )
            rows = []
            if request:
                context = request["context"].copy()
                while True:
                    page = query_graph(
                        graph,
                        request["query"],
                        GraphFilters.model_validate(context),
                        request["limit"],
                    )
                    if page["snapshot"] != info["snapshot"]:
                        raise ValueError("Snapshot changed")
                    rows.extend(
                        {"permit": r["permit"], **r["composition_check"]}
                        for r in page["results"]
                    )
                    if not page["next_cursor"]:
                        break
                    context["cursor"] = page["next_cursor"]
                reason = (
                    "no_atc_rows"
                    if not rows
                    else (
                        "candidate_only"
                        if any(r["status"] == "ingredient_candidate" for r in rows)
                        else "all_stopped"
                    )
                )
            counts[reason] += 1
            private.append(
                {
                    "id": identifier,
                    "expected_atc": item["atc"],
                    "catalog_row_sha256": item["sha256"],
                    "status": reason,
                    "nhi": codes,
                    "results": rows,
                }
            )
    summary = {
        "schema": "antibiotic-audit/1",
        "graph": info["snapshot"],
        "nhi_sha256": nhi_sha,
        "catalog_sha256": sha256(
            json.dumps(sorted(x["sha256"] for x in records.values())).encode()
        ).hexdigest(),
        "records": len(records),
        "status": dict(counts),
        "nhi_rows": dict(nhi_counts),
        "candidate_pairs": sum(
            r["status"] == "ingredient_candidate" for x in private for r in x["results"]
        ),
        "stopped_pairs": sum(
            r["status"] == "stop" for x in private for r in x["results"]
        ),
        "scope": "discovery_only",
    }
    return {"summary": summary, "local_only": private}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("output", type=Path)
    sub = parser.add_subparsers(dest="mode", required=True)
    audit_cmd = sub.add_parser("audit")
    audit_cmd.add_argument("graph", type=Path)
    audit_cmd.add_argument("nhi", type=Path)
    sub.add_parser("handoff").add_argument("decision", type=Path)
    args = parser.parse_args()
    records = catalog(args.catalog)
    terms = (
        Path(__file__).resolve().parents[1]
        / "src/pharmacy_mcp/data/tw_antibiotic_names.json"
    ).read_bytes()
    known = {n for _, n in json.loads(terms)["terms"].values()}
    if args.mode == "handoff":
        result = handoff(records, json.loads(args.decision.read_bytes()), known)
    else:
        result = audit(records, known, args.graph, args.nhi)
        result["summary"]["names_sha256"] = sha256(terms).hexdigest()
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2, ensure_ascii=False)
        file.write("\n")


if __name__ == "__main__":
    main()
