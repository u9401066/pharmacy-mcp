"""Journal evidence without synthetic PMIDs. Never rewrite a frozen batch."""

import hashlib
import json
from collections import defaultdict
from typing import Any

Record = dict[str, Any]


class JournalLayer:
    def __init__(
        self,
        raw: bytes,
        claims: dict[tuple[str, str], list[Record]],
        research: dict[str, Record],
    ) -> None:
        self.sha256 = hashlib.sha256(raw).hexdigest()
        self.index: dict[tuple[str, str], list[Record]] = defaultdict(list)
        self.clarifications: dict[str, Record] = {}
        for item in json.loads(raw):
            doi = item["doi"].casefold()
            pair = set(item["pair"])
            if (
                len(pair) != 2
                or item["clinical_transfer"] is not False
                or not item["observations"]
                or self.index.get(("doi", doi))
                or claims.get(("doi", doi))
            ):
                raise ValueError("Invalid or overlapping journal evidence")
            pid = item["registered_pmid"]
            if pid is not None:
                rows = claims.get(("pmid", pid), [])
                paper = research.get(pid, {})
                if (
                    pid in self.clarifications
                    or item["status"] != "clarification"
                    or len(rows) != 1
                    or set(rows[0]["pair"]) != pair
                    or paper.get("abstract_sha256") != item["abstract_sha256"]
                    or paper.get("doi")
                    or len(rows[0]["studies"]) != 1
                ):
                    raise ValueError("Ambiguous journal clarification")
                self.clarifications[pid] = item
                claims["doi", doi].extend(rows)
            else:
                if item["status"] not in {"held", "formulation_only", "direct"}:
                    raise ValueError("Unreviewed DOI-only study")
                for drug in pair:
                    self.index["drug", drug].append(item)
                self.index["doi", doi].append(item)

    def project(self, claim: Record) -> Record:
        studies = claim.get("studies", [])
        if len(studies) != 1 or not (
            article := self.clarifications.get(studies[0]["pmid"])
        ):
            return claim
        old = studies[0]
        outcome = article["observations"][0]
        # Preserve enrollment separately. Arm denominators belong to the endpoint.
        values = old["measurements"]
        measurements = {
            **values,
            "enrolled_alone_n": values["alone_n"],
            "enrolled_combination_n": values["combination_n"],
            "alone_n": outcome["alone_n"],
            "combination_n": outcome["combination_n"],
            "p": outcome["p"],
        }
        condition = {
            **old["study_condition"],
            "population": article["population"],
            "limits": article["limitations"],
            "source_sha256": article["pdf_sha256"],
            "locator": article["locator"],
        }
        corrected = {
            **old,
            "study_condition": condition,
            "measurements": measurements,
            "endpoint": article["endpoint"],
            "observation": article["limitations"],
            "journal_review": article,
        }
        return {**claim, "endpoint": article["endpoint"], "studies": [corrected]}
