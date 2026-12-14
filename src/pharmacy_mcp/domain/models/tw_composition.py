"""Evidence for active and shell rows within a single licensed presentation."""

from decimal import Decimal
from typing import Any, Literal

from pydantic import Field

from pharmacy_mcp.domain.models.tw_experimental import NameEvidence, Strict
from pharmacy_mcp.domain.models.tw_formulation import Amount, Code, Digest, rows_digest
from pharmacy_mcp.domain.models.tw_preparation import Panel

RELECOLD = "衛署藥製字第029248號"
TMAO = "衛署藥製字第055986號"


class AmountConflict(Strict):
    code: Code
    registered_mg: Amount
    label_mg: Amount
    repeated_code: Code
    separate_rows_mg: list[Amount]


class Composition(Strict):
    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    title: str
    form: str
    basis: Literal["per_capsule", "per_caplet"]
    rows_sha256: Digest
    section_sha256: Digest
    earlier: Panel
    documents: list[Panel] = Field(min_length=3)
    label_mg: dict[Code, Amount] = Field(min_length=6, max_length=6)
    shell_by_code: dict[Code, str]
    synonyms: NameEvidence | None
    stop: Literal["amount_conflict"] | None
    conflict: AmountConflict | None
    finding: str
    next_step: str

    def bound(self, permit: str) -> bool:
        insert, *boxes = self.documents
        if (
            self.earlier.url != insert.url
            or insert.url != "https://mcp.fda.gov.tw/exportpdf/" + permit
            or self.earlier.observed_at >= insert.observed_at
            or self.earlier.role != "insert"
            or insert.role != "insert"
            or len({d.document_sha256 for d in boxes if d.role == "active_list"}) != 2
            or len({d.url for d in boxes}) != len(boxes)
        ):
            return False
        if permit == RELECOLD:
            return (
                self.basis == "per_capsule"
                and self.form == "膠囊劑"
                and self.stop is None
                and self.conflict is None
                and len(self.shell_by_code) == 5
                and not self.shell_by_code.keys() & self.label_mg.keys()
                and self.synonyms is not None
                and self.synonyms.cid == 17466
                and self.shell_by_code.get("9602040301") == "New Coccin"
                and {"New coccine", "New Coccin"} <= set(self.synonyms.terms)
            )
        return (
            permit == TMAO
            and self.basis == "per_caplet"
            and self.form == "錠劑"
            and self.stop == "amount_conflict"
            and self.conflict is not None
            and not self.shell_by_code
            and not self.synonyms
            and self.label_mg.get(self.conflict.code) == self.conflict.label_mg
            and Decimal(self.conflict.registered_mg) != Decimal(self.conflict.label_mg)
        )

    def matches(self, record: dict[str, Any], components: list[dict[str, Any]]) -> bool:
        edges = record["edges"]
        rows = [c["raw"] for c in components]
        if (
            record["edges_truncated"]
            or record["facts_truncated"]
            or rows_digest(rows) != self.rows_sha256
            or len({c["row"] for c in components}) != len(rows)
            or [
                (e["attributes"].get("中文品名"), e["attributes"].get("劑型"))
                for e in edges
                if e["source"] in (36, 37)
            ]
            != [(self.title, self.form)] * 2
            or {e["source"] for e in edges if e["source"] in (36, 37)} != {36, 37}
            or [
                (e["attributes"].get("insert_urls"), e["attributes"].get("box_urls"))
                for e in edges
                if e["source"] == 39
            ]
            != [([self.earlier.url], [d.url for d in self.documents[1:]])]
            or any(
                f.get("origin") == "label"
                and (
                    f.get("url") != self.earlier.url
                    or f.get("document_sha256")
                    not in {
                        self.earlier.document_sha256,
                        self.documents[0].document_sha256,
                    }
                )
                for f in record["facts"]
            )
        ):
            return False
        if self.conflict:

            def amounts(code: str) -> list[Decimal]:
                return [Decimal(r["含量"]) for r in rows if r["成分代碼"] == code]

            return amounts(self.conflict.code) == [
                Decimal(self.conflict.registered_mg)
            ] and amounts(self.conflict.repeated_code) == [
                Decimal(m) for m in self.conflict.separate_rows_mg
            ]
        actives = [c for c in components if c["raw"]["成分代碼"] in self.label_mg]
        shells = [r for r in rows if r["成分代碼"] in self.shell_by_code]
        return (
            len(rows) == len(self.label_mg) + len(self.shell_by_code)
            and {r["成分代碼"] for r in shells} == self.shell_by_code.keys()
            and all(
                r["處方標示"] == "capsule shell"
                and not any(r[k] for k in ("含量", "含量描述", "含量單位"))
                for r in shells
            )
            and {c["raw"]["成分代碼"] for c in actives} == self.label_mg.keys()
            and all(c["mapping_status"] == "matched" for c in actives)
            and len({c["ingredient"] for c in actives}) == len(self.label_mg)
            and all(
                r["處方標示"] == "EACH CAPSULE CONTAINS:"
                and r["含量單位"] == "MG"
                and Decimal(r["含量"])
                == Decimal(r["含量描述"])
                == Decimal(self.label_mg[r["成分代碼"]])
                for r in (c["raw"] for c in actives)
            )
        )
