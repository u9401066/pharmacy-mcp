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
        overlap: bytes | None = None,
        publisher: bytes | None = None,
        deposit: bytes | None = None,
    ) -> None:
        self.sha256 = hashlib.sha256(raw).hexdigest()
        self.overlap_sha256 = hashlib.sha256(overlap).hexdigest() if overlap else None
        self.index: dict[tuple[str, str], list[Record]] = defaultdict(list)
        self.clarifications: dict[str, Record] = {}
        self.publisher_sha256 = (
            hashlib.sha256(publisher).hexdigest() if publisher else None
        )
        abstracts = json.loads(publisher) if publisher else []
        for paper in abstracts:
            if (
                paper.get("source_level") != "publisher_abstract"
                or paper.get("registered_pmid") is not None
                or paper["status"] not in {"held", "direct"}
                or not paper.get("abstract_sha256")
                or "pdf_sha256" in paper
                or {paper["affected"], paper["pretreatment"]} != set(paper["pair"])
            ):
                raise ValueError("Invalid abstract evidence")
        for item in [*json.loads(raw), *abstracts]:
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

        self.deposit_sha256 = hashlib.sha256(deposit).hexdigest() if deposit else None
        for item in json.loads(deposit) if deposit else []:
            pid = item["registered_pmid"]
            pair = set(item["pair"])
            keys = [("doi", item["doi"].casefold()), ("pmid", pid)]
            if (
                not isinstance(pid, str)
                or not pid.isdecimal()
                or pid in research
                or any(self.index.get(k) or claims.get(k) for k in keys)
                or item["source_level"] != "crossref_deposited_abstract"
                or not item["abstract_sha256"]
                or item["clinical_transfer"] is not False
                or item["status"] not in {"direct", "held"}
                or len(pair) != 2
                or not item["observations"]
            ):
                raise ValueError("Duplicate or invalid deposited abstract")
            for key in keys:
                self.index[key].append(item)
            for drug in pair:
                self.index["drug", drug].append(item)

        for group in json.loads(overlap) if overlap else []:
            review = overlap_review(group)
            for item in group["observations"]:
                idx = ("doi", item["doi"].casefold())
                if self.index.get(idx) or claims.get(idx):
                    raise ValueError("Already indexed DOI")
                self.index[idx].append(review)
            for drug in group["pair"]:
                self.index["drug", drug].append(review)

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


def overlap_review(group: Record) -> Record:
    """Flag matching arm-level results without deciding whether the trials are independent."""
    reports = group["observations"]
    if (
        len(reports) != 2
        or len(set(group["pair"])) != 2
        or group["status"] != "held"
        or group["scope"] != "possible_shared_population"
        or group["credit"] is not False
        or group["clinical_transfer"] is not False
        or group["independent_trials"] is not None
        or group["pooled_n"] is not None
        or len({r["doi"].casefold() for r in reports}) != 2
        or len({r["pdf_sha256"] for r in reports}) != 2
    ):
        raise ValueError("Unverified report pair")
    first, second = reports
    n = len(group["arm_order"])
    if (
        n != 3
        or len(set(group["arm_order"])) != n
        or any(
            len(first[k]) != n
            for k in ("arm_n", "least_squares_means", "standard_errors")
        )
        or len(first["vs_single_p"]) != n - 1
        or any(
            first[k] != second[k]
            for k in (
                "arm_n",
                "least_squares_means",
                "standard_errors",
                "overall_p",
                "vs_single_p",
            )
        )
    ):
        raise ValueError("Unmatched arm statistics")
    counts = second["randomized_arms"]
    if (
        len(counts) != n
        or len(second["per_protocol"]) != n
        or any(
            a != b + c or not 0 < p <= i <= a
            for a, b, c, p, i in zip(
                counts,
                second["completed"],
                second["withdrawn"],
                second["per_protocol"],
                second["arm_n"],
                strict=True,
            )
        )
    ):
        raise ValueError("Inconsistent arm flow")
    return {
        **group,
        "denominator_audit": {
            "arms_total": sum(counts),
            "completed": sum(second["completed"]),
            "withdrawn": sum(second["withdrawn"]),
            "itt": sum(second["arm_n"]),
            "per_protocol": sum(second["per_protocol"]),
            "conflict": len(
                {sum(counts), second["randomized_text"], second["randomized_abstract"]}
            )
            != 1,
        },
    }
