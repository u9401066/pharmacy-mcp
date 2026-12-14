"""Keep class warnings and arm-specific estimates on their own claims."""

import hashlib
import json
from typing import Any

Record = dict[str, Any]


class EndpointScope:
    def __init__(self, raw: bytes, claims: list[Record]):
        self.sha256 = hashlib.sha256(raw).hexdigest()
        if (
            self.sha256
            != "94fe1fe65fe6b9301ba13d13e20cf90a810e2c4c9d78d0c39f604c12921bf2b7"
        ):
            raise ValueError("Changed endpoint scope")
        data = json.loads(raw)
        self.sources = data["sources"]
        self.rows: dict[str, Record] = {}
        for row in data["rows"]:
            key = row["claim"]
            (claim,) = [c for c in claims if c["id"] == key]
            if claim["pair"] != row["pair"] or key in self.rows:
                raise ValueError("Endpoint claim mismatch")
            if pid := row.get("pmid"):
                if not any(
                    s["pmid"] == pid
                    and s["design"] == "human_pk"
                    and s["endpoint"].startswith(row["pair"][1] + " AUC")
                    for s in claim.get("studies", [])
                ):
                    raise ValueError("Missing human PK endpoint")
            elif claim["type"] != "label_class_pk" or claim.get("studies"):
                raise ValueError("Review the scope of new evidence")
            self.rows[key] = row

    def select(
        self, claims: list[Record], questions: dict[tuple[str, ...], Record]
    ) -> Record | None:
        rows = [self.rows[c["id"]] for c in claims if c["id"] in self.rows]
        if not rows:
            return None
        for row in rows:
            if "next_step" in row and (q := questions.get(tuple(sorted(row["pair"])))):
                q["scope_update"] = {k: row[k] for k in ("basis", "stop", "next_step")}
        names = sorted({n for r in rows for n in r["sources"]})
        return {
            "schema": "ddi-scope/1",
            "sha256": self.sha256,
            "sources": {n: self.sources[n] for n in names},
            "rows": rows,
        }
