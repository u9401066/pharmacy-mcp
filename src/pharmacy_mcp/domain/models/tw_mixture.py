"""Same-permit comparison of registered rows and printed mass, units and extracts."""

from decimal import Decimal
from typing import Any, Literal

from pydantic import AwareDatetime, Field

from pharmacy_mcp.domain.models.tw_experimental import Strict
from pharmacy_mcp.domain.models.tw_formulation import Amount, Code, Digest, rows_digest
from pharmacy_mcp.domain.models.tw_preparation import Panel

ANTICOL = "衛署藥製字第032102號"
YULUAN = "衛署藥製字第045968號"
CHINTENG = "衛署藥製字第048194號"


class CheckedPanel(Panel):
    rechecked_at: AwareDatetime


class Herb(Strict):
    name: str
    local_name: str
    ratio: Literal["5:1", "3.75:1"] | None


class Mixture(Strict):
    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    title: str
    form: str
    basis: Literal["per_gram", "per_ml"]
    rows_sha256: Digest
    lifecycle_by_export: dict[Digest, Digest] = Field(min_length=2, max_length=2)
    documents: list[CheckedPanel]
    label_mg: dict[Code, Amount]
    herbs: dict[Code, Herb]
    declared_noscapine_mg: Amount | None
    stop: Literal["unit_conflict", "herb_spelling"] | None
    finding: str
    next_step: str

    def bound(self, permit: str) -> bool:
        inserts = [d for d in self.documents if d.role == "insert"]
        panels = [d for d in self.documents if d.role == "active_list"]
        liquid = permit == ANTICOL
        count = 3 if liquid else 1
        if (
            len(inserts) != count
            or len(panels) != count
            or len({d.url for d in self.documents}) != (8 if liquid else 2)
            or len({d.document_sha256 for d in self.documents}) != len(self.documents)
            or any(d.rechecked_at <= d.observed_at for d in self.documents)
            or not self.herbs.keys() < self.label_mg.keys()
            or len({h.name.lower() for h in self.herbs.values()}) != len(self.herbs)
            or any(Decimal(mg) <= 0 for mg in self.label_mg.values())
        ):
            return False
        if liquid:
            return (
                self.stop == "unit_conflict"
                and self.basis == "per_ml"
                and self.form == "液劑"
                and self.label_mg.get("5610000101") == "0.011"
                and len(self.label_mg) == 5
                and self.declared_noscapine_mg is None
            )
        if (
            self.basis != "per_gram"
            or self.form != "內服顆粒劑"
            or len(self.herbs) != 7
        ):
            return False
        if permit == YULUAN:
            return (
                self.stop == "herb_spelling"
                and len(self.label_mg) == 11
                and "1212003611" in self.herbs
                and self.herbs["1212003611"].name == "Epherae herba extract"
                and self.declared_noscapine_mg is None
            )
        return (
            permit == CHINTENG
            and self.stop is None
            and len(self.label_mg) == 12
            and self.label_mg.get("4800002410") == "3.02"
            and self.declared_noscapine_mg == "2.67"
            and {k: h.ratio for k, h in self.herbs.items() if h.ratio}
            == {
                "1212003611": "3.75:1",
                "9200032100": "5:1",
                "9200095200": "5:1",
                "9200015013": "5:1",
            }
        )

    def matches(self, record: dict[str, Any], components: list[dict[str, Any]]) -> bool:
        edges = record["edges"]
        rows = [c["raw"] for c in components]
        anchors = [
            {"source": e["source"], "attributes": e["attributes"]}
            for e in edges
            if e["source"] in (36, 37)
        ]
        inserts = [d.url for d in self.documents if d.role == "insert"]
        boxes = [d.url for d in self.documents if d.role != "insert"]
        if (
            record["edges_truncated"]
            or record["facts_truncated"]
            or len(rows) != len(self.label_mg)
            or {r["成分代碼"] for r in rows} != self.label_mg.keys()
            or len({c["row"] for c in components}) != len(rows)
            or rows_digest(rows) != self.rows_sha256
            or rows_digest(anchors)
            != self.lifecycle_by_export.get(record["formula_exports"]["37"])
            or any(
                e["attributes"].get("中文品名") != self.title
                or e["attributes"].get("劑型") != self.form
                for e in anchors
            )
            or [
                (e["attributes"].get("insert_urls"), e["attributes"].get("box_urls"))
                for e in edges
                if e["source"] == 39
            ]
            != [(inserts, boxes)]
            or any(
                f.get("origin") == "label"
                and (f.get("url"), f.get("document_sha256"))
                not in {
                    (d.url, d.document_sha256)
                    for d in self.documents
                    if d.role == "insert"
                }
                for f in record["facts"]
            )
        ):
            return False
        mark = {
            CHINTENG: "Each gm contains:",
            ANTICOL: "EACH ML CONTAINS:",
            YULUAN: "EACH GM CONTAINS：",
        }[record["permit"]]
        for c in components:
            row = c["raw"]
            code = row["成分代碼"]
            unit = (
                "ML" if self.stop == "unit_conflict" and code == "5610000101" else "MG"
            )
            if (
                row["處方標示"] != mark
                or row["含量單位"] != unit
                or Decimal(row["含量"]) != Decimal(self.label_mg[code])
                or c["mapping_status"]
                != ("uncurated_code" if code in self.herbs else "matched")
            ):
                return False
            if not self.stop:
                herb = self.herbs.get(code)
                expected = f"({herb.ratio})" if herb and herb.ratio else ""
                if code == "4800002410":
                    expected = f"(eq. to NOSCAPINE {self.declared_noscapine_mg}MG)"
                if row["含量描述"] != expected:
                    return False
        return len({c["ingredient"] for c in components if c["ingredient"]}) == len(
            rows
        ) - len(self.herbs)

    def materials(self) -> dict[str, dict[str, Any]]:
        if self.stop:
            return {}
        return {
            item.name.lower() + (" extract" if item.ratio else ""): {
                "code": code,
                "scope": "registered_material_only",
                "basis": self.basis,
                "declared_mg": self.label_mg[code],
                "local_name": item.local_name,
                "extract_ratio": item.ratio,
                "molecular_identity": None,
                "pure_ingredient_mg": None,
                "product_unii": None,
                "target": None,
                "ddi_status": "not_assessed",
            }
            for code, item in self.herbs.items()
        }
