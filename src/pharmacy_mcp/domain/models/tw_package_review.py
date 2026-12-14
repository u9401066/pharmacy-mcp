"""Compare captured TFDA package panels with a single product's approved rows."""

from decimal import Decimal
from typing import Any, Literal

from pydantic import AwareDatetime

from pharmacy_mcp.domain.models.tw_formulation import Amount, Code, Digest
from pharmacy_mcp.domain.models.tw_product_review import Panel, Strict, signature

Record = dict[str, Any]
EXTRACT_TERMS = {
    "9200004401": "GLYCYRRHIZA EXTRACT",
    "9200004405": "GLYCYRRHIZAE EXTRACT",
}


class Reference(Strict):
    url: str
    observed_at: AwareDatetime
    document_sha256: Digest


class Synonyms(Reference):
    cid: Literal["3516"]
    terms: tuple[str, str]
    scope: Literal["name_only"]


class AliasCheck(Strict):
    permits: list[str]
    term: Literal["ASTRAZAN"]
    status: Literal["unresolved"]
    query: Reference
    total: Literal[0]
    names: Reference
    reference_unii: Literal["IPZ5GQ4MX4"]
    version: str
    finding: str


class PackageReview(Strict):
    jurisdiction: Literal["TW"]
    effective_on: None
    review: Literal["unreviewed"]
    method: Literal["agent_page_transcription"]
    form: str
    record_sha256: tuple[Digest, Digest]
    previous_mapping: Literal["ambiguous", "incomplete"]
    prior_stop: str | None = None
    prior_sha256: Digest | None = None
    documents: list[Panel]
    insert_count: int
    basis: Literal["mL"] | None = None
    mark: str | None = None
    code: Literal["9200004401", "9200004405"] | None = None
    registered: str | None = None
    label_name: str | None = None
    mg_by_code: dict[Code, Amount] | None = None
    equivalent_names: Synonyms | None = None
    finding: str
    stop: (
        Literal[
            "package_mass", "extra_rows", "unclear_panel", "salt_conflict", "spelling"
        ]
        | None
    ) = None
    difference: dict[str, str] | None = None
    next_step: str | None = None

    def matches(
        self, record: Record, product: Record, exports: list[dict[str, str]]
    ) -> bool:
        version = record.get("formula_exports")
        prior = product.get("page_stop", {})
        rows = product["components"]
        if (
            version not in exports
            or record["edges_truncated"]
            or record["facts_truncated"]
            or product["mapping"] != self.previous_mapping
            or product["tw_forms"] != [self.form]
            or product.get("formulation_stop") != self.prior_stop
            or prior.get("document_sha256") != self.prior_sha256
            or signature(record) != self.record_sha256[exports.index(version)]
            or len(rows) != len({r["row"] for r in rows})
            or len(product["insert_links"]) != 1
            or any(d.permit != record["permit"] for d in self.documents)
        ):
            return False
        links = product["insert_links"][0]["attributes"]
        urls = links["insert_urls"] + links["box_urls"]
        if (
            len(links["insert_urls"]) != self.insert_count
            or not links["box_urls"]
            or list(dict.fromkeys(d.url for d in self.documents)) != urls
            or any(
                f.get("origin") == "label"
                and (f.get("url"), f.get("document_sha256"))
                != (self.documents[0].url, self.documents[0].document_sha256)
                for f in record["facts"]
            )
        ):
            return False
        if self.stop:
            return bool(self.next_step)
        if (
            not self.code
            or not self.mg_by_code
            or not self.insert_count
            or self.registered != EXTRACT_TERMS[self.code]
            or self.basis != "mL"
            or len(rows) != len(self.mg_by_code)
            or {r["raw"]["成分代碼"] for r in rows} != self.mg_by_code.keys()
        ):
            return False
        for r in rows:
            attrs = r["raw"]
            code = attrs["成分代碼"]
            if (
                attrs["含量單位"] != "MG"
                or attrs["處方標示"] != self.mark
                or Decimal(attrs["含量"]) != Decimal(self.mg_by_code[code])
            ):
                return False
            if code == self.code:
                if (
                    attrs["成分名稱"] != self.registered
                    or r["mapping_status"] != "uncurated_code"
                ):
                    return False
            elif r["mapping_status"] != "matched":
                return False
        return True

    def material(self) -> Record:
        if self.stop or not self.code or not self.registered or not self.mg_by_code:
            raise ValueError("Unverified extract")
        return {
            self.registered.lower(): {
                "code": self.code,
                "scope": "registered_extract_only",
                "basis": self.basis,
                "registered": self.registered,
                "label_name": self.label_name,
                "extract_mg": self.mg_by_code[self.code],
                "molecular_identity": None,
                "species": None,
                "extraction_ratio": None,
                "glycyrrhizin_mg": None,
                "product_unii": None,
                "target": None,
                "ddi_status": "not_assessed",
            }
        }


class PackageBatch(Strict):
    version: Literal["tw-profile/42"]
    base_sha256: Digest
    exports: list[dict[str, Digest]]
    permits: dict[str, PackageReview]
    alias_check: AliasCheck
