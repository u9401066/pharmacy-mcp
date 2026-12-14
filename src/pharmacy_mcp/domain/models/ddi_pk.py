"""Page-scoped full-text observations. Never infer effects from cell values."""

import hashlib
import json
from typing import Any

Record = dict[str, Any]

# A reviewed input change requires a new capture and a new additive layer.
FROZEN_SHA256 = "9eafa63ccf25a66f249fd390e82a60cc6ef8eb2718c392fabdd2f09f64c5b233"


class PKTables:
    def __init__(self, raw: bytes, snapshot: str, reports: Record):
        self.sha256 = hashlib.sha256(raw).hexdigest()
        if self.sha256 != FROZEN_SHA256:
            raise ValueError("Changed PK tables")
        data = json.loads(raw)
        if data["snapshot"] != snapshot:
            raise ValueError("Different PK baseline")
        self.studies = {s["pmid"]: s for s in data["studies"]}
        self.sources = data["sources"]
        self.rows: dict[tuple[str, tuple[str, ...]], Record] = {}
        for row in data["rows"]:
            pid = row["pmid"]
            pair = tuple(sorted((row["coexposure"], row["target"])))
            paper = reports["research"][pid]
            if any(paper.get(k) != self.studies[pid][k] for k in ("pmcid", "doi")):
                raise ValueError("Wrong PK article")
            trace = reports["traces"][pair]
            (finding,) = [
                f
                for f in trace["findings"]
                if f["pmid"] == pid
                and f["design"] == "human_pk"
                and f["endpoint"].startswith(row["target"] + " AUC")
            ]
            signals = {s["kind"] for s in trace["signals"] if pid in s["contexts"]}
            if (pid, pair) in self.rows or bool(signals) != ("remaining" in row):
                raise ValueError("Duplicate or missing PK uncertainty")
            if "discrepancy" in row and (
                "source_discrepancy" not in signals or finding.get("measurements")
            ):
                raise ValueError("Unresolved PK magnitude")
            self.rows[pid, pair] = row

    def select(self, claims: list[Record], comparisons: list[Record]) -> Record | None:
        keys = {
            (s["pmid"], tuple(sorted(c["pair"])))
            for c in claims
            for s in c.get("studies", [])
        }
        for comparison in comparisons:
            if comparison["basis"] == "same_study":
                for side in ("anchor", "candidate"):
                    pair = tuple(
                        sorted((comparison["coexposure"], comparison[side]["drug"]))
                    )
                    keys.add((comparison["pmid"], pair))
        rows = [self.rows[k] for k in sorted(keys) if k in self.rows]
        if not rows:
            return None
        ids = {r["pmid"] for r in rows}
        names = {r["publisher_table"] for r in rows if "publisher_table" in r}
        if any("discrepancy" in r for r in rows):
            names.update(["pub.html", "aws.pdf", "EU.html", "crossref.json"])
        return {
            "schema": "ddi-pk-tables/1",
            "studies": {k: self.studies[k] for k in sorted(ids)},
            "sources": {k: self.sources[k] for k in sorted(names)},
            "rows": rows,
        }
