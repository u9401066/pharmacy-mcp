"""Pharmacology indexed by curated ingredient code and source spelling."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from copy import deepcopy
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from pharmacy_mcp.domain.models.tw_columns import (
    CapsuleVariants,
    CitrateCheck,
    ColumnCheck,
    ColumnDocument,
    CrossCheckedImprint,
    GramPanel,
    GroupedPrescription,
    LiquidSpelling,
    MaleateNames,
    PanelComparison,
    PaymentComparison,
    PermitImprint,
    PrescriptionPanel,
    PrintedSpelling,
    RegisteredSalt,
    TabletPanel,
)
from pharmacy_mcp.domain.models.tw_composition import (
    GRANULES,
    RELECOLD,
    TABLETS,
    TMAO,
    BotanicalCheck,
    Composition,
)
from pharmacy_mcp.domain.models.tw_experimental import (
    ACID,
    ACID_CODE,
    GRANULE,
    POWDER,
    AM404Evidence,
    CaffeinePET,
    EndpointEvidence,
    ExperimentalBinding,
    FormComparison,
    GlucoseEvidence,
    HumanMetabolism,
    IdentityEvidence,
    IsomerEvidence,
    PackCheck,
    RegimenEvidence,
    ReportingEvidence,
    compare_challenges,
    shared_pet,
)
from pharmacy_mcp.domain.models.tw_formulation import (
    ALUMINUM_CODES,
    ALUMINUM_NAME,
    DECLARATIONS,
    EXTRACT_CODE,
    EXTRACT_NAME,
    AluminumBatch,
    AluminumFormula,
    BatchWithStops,
    CoughBatch,
    DeclaredFormula,
    EmbeddedFormula,
    ExtractBatch,
    ExtractFormula,
    FormulaSource,
    FormulationBatch,
    HtmlBatch,
    LiquidBatch,
    LiquidFormula,
    MultiBatch,
    MultiFormula,
    MultiStop,
    ObservedBatch,
    PackFormula,
    PageBatch,
    PdfBatch,
    PdfStop,
    PortionBatch,
    PreparationBatch,
    PrintedFormula,
    ProductNameBatch,
    ProductNameFormula,
    VariantFormula,
    aluminum_material,
    rows_digest,
)
from pharmacy_mcp.domain.models.tw_graph import normalize
from pharmacy_mcp.domain.models.tw_mixture import (
    ANTICOL,
    CAPSULE_NAMES,
    CASPIN,
    CHINTENG,
    CHISIONHON,
    CHISO,
    DECLARATION_PINS,
    EDITION_SCOPE,
    ETHYLCARBONATE,
    FONANLIN,
    KAZERYU,
    LONGCOSO,
    NETSURYU,
    PANEL_SCOPE,
    PRINTING_SCOPE,
    SUPERMON,
    SUTUNANHOW,
    TANNATE_PRODUCTS,
    TSZ_TUNG,
    WUNZUCUN,
    YCOLE,
    YULUAN,
    BorneolCheck,
    CapsulePanel,
    DeclarationPanel,
    EditionCheck,
    GranulePanel,
    HistoricalSalt,
    Mixture,
    NestedExtract,
    PanelReview,
    PrintingSet,
    SharedPanels,
    TannatePanels,
)
from pharmacy_mcp.domain.models.tw_package_review import PackageBatch, UnitBatch
from pharmacy_mcp.domain.models.tw_preparation import CAPSULE, DRINK, Preparation
from pharmacy_mcp.domain.models.tw_product_review import (
    DL_CODE,
    DL_NAME,
    DL_TERM,
    ReviewBatch,
)
from pharmacy_mcp.domain.models.tw_profile_repeats import RepeatBatch, SharedLiquidBatch
from pharmacy_mcp.domain.models.tw_small_products import ProductChecks

Record = dict[str, Any]


def _public_check(check: Record) -> Record:
    return {
        "review": "unreviewed",
        "jurisdiction": "TW",
        "effective_on": None,
        **{k: v for k, v in check.items() if k not in {"rows_sha256", "missing_codes"}},
    }


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ProfileFilters(Strict):
    portion: Literal["day", "night"] | None = None
    compare_portion: Literal["day", "night"] | None = None
    compare_permit: str | None = Field(default=None, min_length=1, max_length=64)
    interactor: str | None = Field(default=None, min_length=1, max_length=120)


class Ingredient(Strict):
    names: dict[str, str] = Field(min_length=1)
    target: str | None
    action: str
    active_entity: str
    prodrug: bool | None
    label: str


class Reference(Strict):
    label_id: str
    version: str
    composition: list[str] = Field(min_length=1)
    fields_sha256: dict[str, str]
    form: str
    route: str
    indication: str
    renal: str
    hepatic: str
    pediatric: str


Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class MechanismSource(Strict):
    """An ingredient-specific observation, never a matching product label."""

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    version: str = Field(min_length=1)
    jurisdiction: Literal["US", "EU", "JP", "TW"]
    url: str
    section: str = Field(min_length=1)
    effective_on: date | None
    observed_at: AwareDatetime
    sha256: Digest
    fields_sha256: dict[str, Digest]
    limitation: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_locator(self) -> MechanismSource:
        if self.jurisdiction == "US":
            if (
                self.url != "https://api.fda.gov/drug/label.json?search=id:" + self.id
                or not {"mechanism_of_action", "clinical_pharmacology"}.intersection(
                    self.fields_sha256
                )
            ):
                raise ValueError("Missing FDA mechanism locator")
        elif self.jurisdiction == "TW":
            if (
                not re.fullmatch(r"(?:衛[部署]|內衛)藥[製輸]字第[0-9]{6}號", self.id)
                or self.url != "https://mcp.fda.gov.tw/exportpdf/" + self.id
                or self.version != "sha256:" + self.sha256
                or self.section
                != (
                    "10.2"
                    if self.id in {"衛署藥製字第047443號", "衛署藥製字第050129號"}
                    else "10.1"
                )
                or self.effective_on is not None
                or self.fields_sha256
            ):
                raise ValueError("Invalid TFDA mechanism locator")
        elif self.jurisdiction == "JP":
            # The cover gives the revision month, not a day of legal effect.
            if (
                not re.fullmatch(r"[0-9]{8}", self.id)
                or self.url != f"https://pins.japic.or.jp/pdf/newPINS/{self.id}.pdf"
                or not re.fullmatch(
                    r"[0-9]{4}-(?:0[1-9]|1[0-2]) rev [1-9][0-9]* sha256:" + self.sha256,
                    self.version,
                )
                or self.version[:7] > self.observed_at.strftime("%Y-%m")
                or self.effective_on is not None
                or self.fields_sha256
                or not re.fullmatch(
                    r"18\.1(?:\.[0-9]+)?, 19(?:\.[0-9]+)?", self.section
                )
            ):
                raise ValueError("Missing JAPIC document or revision locator")
        elif (
            not self.url.startswith(
                "https://www.ema.europa.eu/en/documents/product-information/"
            )
            or self.version != "sha256:" + self.sha256
        ):
            raise ValueError("Missing EMA document fingerprint")
        return self


class MechanismContrast(Strict):
    """An observation in a different system from the product label."""

    pmid: str = Field(pattern=r"^[1-9][0-9]{0,10}$")
    title: str = Field(min_length=1)
    doi: str = Field(min_length=1)
    abstract_sha256: Digest
    observed: date
    status: Literal["unresolved"]
    study_context: str = Field(min_length=1)
    finding: str = Field(min_length=1)
    next_step: str = Field(min_length=1)


class ComponentRoleSource(Strict):
    """A manufacturer's ingredient role, with no product or target inference."""

    source_type: Literal["manufacturer_component_role"]
    id: Literal["evea", "lulu_a_tab_s"]
    title: str = Field(min_length=1)
    version: str
    jurisdiction: Literal["JP"]
    url: str
    section: str
    term: str
    effective_on: None
    observed_at: AwareDatetime
    sha256: Digest
    limitation: str = Field(min_length=1)

    def supports(self, item: Ingredient) -> bool:
        terms = {
            "apronalide": ("evea", "2824800300", "アリルイソプロピルアセチル尿素"),
            "noscapine": ("lulu_a_tab_s", "4800002400", "ノスカピン"),
            "potassium guaiacolsulfonate": (
                "lulu_a_tab_s",
                "4800002800",
                "グアヤコールスルホン酸カリウム",
            ),
        }
        url, section = (
            ("https://www.ssp.co.jp/eve/products/evea/", "成分（2錠中）")
            if self.id == "evea"
            else (
                "https://www.daiichisankyo-hc.co.jp/products/details/lulu_a_tab_s/",
                "成分・分量",
            )
        )
        return (
            self.url == url
            and self.version == "sha256:" + self.sha256
            and self.section == section + " · " + self.term
            and len(item.names) == 1
            and terms.get(item.label) == (self.id, next(iter(item.names)), self.term)
            and item.active_entity == item.label
            and item.target is None
            and item.prodrug is None
        )


class BiochemicalRoleSource(MechanismSource):
    """Biochemical context only, potentially described on another product."""

    source_type: Literal["biochemical_role"]


class PubChemObservation(Strict):
    url: str
    version: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")
    observed_at: AwareDatetime


class ThiamineNitrateIdentity(PubChemObservation):
    id: Literal["10762"]
    title: Literal["PubChem · thiamine nitrate"]
    limitation: str = Field(min_length=1)
    components: PubChemObservation
    moiety: PubChemObservation

    @model_validator(mode="after")
    def check_locators(self) -> ThiamineNitrateIdentity:
        base = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/"
        if (
            self.url != base + "name/thiamine%20mononitrate/synonyms/JSON"
            or self.components.url != base + "cid/10762/cids/JSON?cids_type=component"
            or self.moiety.url != base + "name/thiamine/cids/JSON"
        ):
            raise ValueError("Invalid salt identity locator")
        return self


class MechanismEntry(Strict):
    salt_identity: ThiamineNitrateIdentity | None = None
    ingredient: Ingredient
    source: (
        BiochemicalRoleSource
        | MechanismSource
        | ComponentRoleSource
        | FormComparison
        | HumanMetabolism
        | ExperimentalBinding
    )
    additional_source: MechanismSource | None = None
    contrast: MechanismContrast | None = None


class SynonymSource(Strict):
    """PubChem name observation. No product or regulatory scope."""

    id: str = Field(pattern=r"^[1-9][0-9]*$")
    canonical: str = Field(pattern=r"^[a-z0-9-]+$")
    term: str = Field(min_length=1)
    salt_term: str | None = None
    title: str = Field(min_length=1)
    version: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")
    url: str
    observed_at: AwareDatetime
    limitation: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_url(self) -> SynonymSource:
        lookup = self.canonical
        if self.salt_term is not None:
            if normalize(
                self.salt_term
            ) != self.canonical + " maleate" or not re.fullmatch(
                "[a-z-]+ maleate", normalize(self.term)
            ):
                raise ValueError("Mismatched maleate synonym")
            lookup = normalize(self.term).replace(" ", "%20")
        if (
            self.url
            != f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{lookup}/synonyms/JSON"
        ):
            raise ValueError("Invalid PubChem locator")
        return self

    def supports(self, name: str, spelling: str) -> bool:
        value, term = normalize(spelling), normalize(self.term)
        return self.canonical == name and (
            value == term or value.endswith(f" (eq to {term})")
        )


# TFDA spelling, parent name, PubChem lookup, synonym and component identifiers.
# Registry salt identity provides no potency, route or clinical equivalence.
SALT_FORMS = {
    "4800002410": (
        "NOSCAPINE HCL",
        "noscapine",
        "noscapine hydrochloride",
        "Noscapine HCl",
        9933439,
        275196,
        313,
    ),
    "4800001020": (
        "DEXTROMETHORPHAN HCL",
        "dextromethorphan",
        "dextromethorphan hydrochloride",
        "Dextromethorphan HCl",
        5483943,
        5360696,
        313,
    ),
    "8812300200": (
        "PANTOTHENATE CALCIUM",
        "pantothenic acid",
        "calcium pantothenate",
        "Pantothenate calcium",
        443753,
        6613,
        5460341,
    ),
}


class SaltIdentity(PubChemObservation):
    code: Literal["4800002410", "4800001020", "8812300200"]
    scope: Literal["salt_identity_only"]
    id: str
    title: str
    parent: str
    parent_cid: int
    other_cid: int
    term: str
    limitation: str = Field(min_length=1)
    components: PubChemObservation
    moiety: PubChemObservation

    @model_validator(mode="after")
    def validate_salt(self) -> SaltIdentity:
        return self.verify_locators()

    def verify_locators(self) -> SaltIdentity:
        _, name, lookup, term, cid, parent, other = SALT_FORMS[self.code]
        base = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/"
        if (
            (self.id, self.parent, self.parent_cid, self.other_cid, self.term)
            != (str(cid), name, parent, other, term)
            or self.title != "PubChem · " + lookup
            or self.url
            != base + "name/" + lookup.replace(" ", "%20") + "/synonyms/JSON"
            or self.components.url != base + f"cid/{cid}/cids/JSON?cids_type=component"
            or self.moiety.url
            != base + "name/" + name.replace(" ", "%20") + "/cids/JSON"
        ):
            raise ValueError("Mismatched PubChem salt or component locator")
        return self


class SaltConflict(FormulaSource):
    section: Literal["1.1", "PDF p.1 成分"]
    code: Literal["4800001020"]
    registered: Literal["DEXTROMETHORPHAN HCL"]
    labeled: Literal["Dextromethorphan Hydrobromide"]
    review: Literal["unreviewed"]
    next_step: str = Field(min_length=1)

    def check_rows(self, rows: list[dict[str, str]]) -> str | None:
        if [r["成分名稱"] for r in rows if r["成分代碼"] == self.code] != [
            self.registered
        ]:
            return "changed_row"
        return None


class TabletStrength(Strict):
    source: MechanismSource
    salt_mg: str
    free_base_mg: int

    def mismatch(self, record: Record) -> str | None:
        def rows(source: int) -> list[Record]:
            return [e["attributes"] for e in record["edges"] if e["source"] == source]

        titles = rows(37)
        if not titles or any(
            r.get("中文品名") != self.source.title or r.get("劑型") != "膜衣錠"
            for r in titles + rows(36)
        ):
            return "product_identity"
        if [r.get("insert_urls") for r in rows(39)] != [[self.source.url]]:
            return "insert_link"
        if rows(43) != [
            {
                "成分代碼": "9200081910",
                "成分名稱": "Edoxaban Tosilate",
                "處方標示": "Each tablets contains:",
                "含量": self.salt_mg,
                "含量單位": "MG",
                "含量描述": f"(as edoxaban free base.........{self.free_base_mg} MG)",
            }
        ]:
            return "tablet_strength"
        if record.get("facts_truncated") or any(
            f.get("origin") == "label"
            and f.get("document_sha256") != self.source.sha256
            for f in record["facts"]
        ):
            return "label_version"
        return None


class TabletSeries(Strict):
    exports: list[dict[str, Digest]]
    permits: dict[str, TabletStrength]

    @model_validator(mode="after")
    def verify_series(self) -> TabletSeries:
        raw = json.dumps(
            self.model_dump(mode="json"), ensure_ascii=False, sort_keys=True
        ).encode()
        if (
            hashlib.sha256(raw).hexdigest()
            != "a38cf02ba776732939b85774b1e1759841ebf10a320a9ad38f22ee8878c4067d"
        ):
            raise ValueError("Changed tablet evidence")
        return self


class ProductUnit(Strict):
    source: MechanismSource
    rows_sha256: Digest
    unit_mg: Literal["2.5", "10", "15", "20", "100", "50", "200"]
    ingredient: Literal["rivaroxaban", "itraconazole", "voriconazole"]
    form: Literal["膜衣錠", "膠囊劑", "凍晶注射劑", "內服液劑", "注射劑"]
    basis: Literal["tablet", "capsule", "vial", "oral_ml", "concentrate_ml"]
    section: Literal["1.1"]

    def mismatch(self, record: Record) -> str | None:
        def rows(source: int) -> list[Record]:
            return [e["attributes"] for e in record["edges"] if e["source"] == source]

        titles = rows(37)
        if isinstance(self, SolutionUnit) and (
            len(rows(36)) != 1 or len(titles) != 1 or record["edges_truncated"]
        ):
            return "product_identity"
        if (
            self.source.id != record["permit"]
            or not titles
            or any(
                r.get("中文品名") != self.source.title or r.get("劑型") != self.form
                for r in titles + rows(36)
            )
        ):
            return "product_identity"
        if [r.get("insert_urls") for r in rows(39)] != [[self.source.url]]:
            return "insert_link"
        if rows_digest(rows(43)) != self.rows_sha256 or len(rows(43)) != 1:
            return "unit_strength"
        if record.get("facts_truncated") or any(
            f.get("origin") == "label"
            and (
                f.get("document_sha256") != self.source.sha256
                or f.get("url") != self.source.url
            )
            for f in record["facts"]
        ):
            return "label_version"
        return None


class SolutionUnit(ProductUnit):
    history: ColumnDocument
    rechecks: dict[Digest, AwareDatetime]
    mixed_mg_per_ml: Literal["3.33"] | None


class UnitDocument(Strict):
    url: str
    document_sha256: Digest
    observed_at: AwareDatetime
    locator: str
    printed_permit: str


class UnitStop(Strict):
    jurisdiction: Literal["TW"]
    effective_on: None
    rows_sha256: Digest
    documents: list[UnitDocument]
    reason: Literal[
        "different_permit",
        "mechanism_unavailable",
        "vial_amount_difference",
        "unresolved_version",
    ]
    registered_mg: Literal["211.3"] | None = None
    label_mg: Literal["200"] | None = None
    observation: str
    next_step: str

    def public_record(self) -> Record:
        exclude = set() if self.registered_mg else {"registered_mg", "label_mg"}
        return self.model_dump(mode="json", exclude=exclude)

    def matches(self, record: Record) -> bool:
        links = [
            e["attributes"].get("insert_urls")
            for e in record["edges"]
            if e["source"] == 39
        ]
        rows = [e["attributes"] for e in record["edges"] if e["source"] == 43]
        versions = {(d.url, d.document_sha256) for d in self.documents}
        return (
            not record["edges_truncated"]
            and not record["facts_truncated"]
            and rows_digest(rows) == self.rows_sha256
            and links == [[d.url for d in self.documents]]
            and all(
                (f.get("url"), f.get("document_sha256")) in versions
                for f in record["facts"]
                if f.get("origin") == "label"
            )
        )


class PrecautionItem(Strict):
    section: Literal["3.1", "3.2", "3.3"]
    layout: Literal["subheading", "list", "inline", "paragraph"]
    ordinal: int = Field(gt=0, strict=True)
    topic: str = Field(min_length=1)
    item_sha256: Digest


class LabelCapture(Strict):
    observed_at: AwareDatetime
    sha256: Digest


class PrecautionSource(Strict):
    """Permit-only index of label headings, independent of mechanism resolution."""

    permit: str
    url: str
    jurisdiction: Literal["TW"]
    effective_date: None
    review: Literal["unreviewed"]
    captures: tuple[LabelCapture, LabelCapture]
    snapshot_rows: dict[Digest, Digest]

    @model_validator(mode="after")
    def check_identity(self) -> PrecautionSource:
        if (
            self.url != "https://mcp.fda.gov.tw/exportpdf/" + self.permit
            or self.captures[0].observed_at >= self.captures[1].observed_at
            or not self.snapshot_rows
        ):
            raise ValueError("Changed label identity or capture order")
        return self

    @staticmethod
    def fingerprints(record: Record) -> tuple[str, str]:
        return rows_digest([record["formula_exports"]]), rows_digest(
            [e for e in record["edges"] if e["source"] in (36, 37, 39, 43)]
        )

    def matches(self, record: Record) -> bool:
        if (
            record["permit"] != self.permit
            or record.get("edges_truncated", True)
            or record.get("facts_truncated", True)
            or not record.get("formula_exports")
        ):
            return False
        version, rows = self.fingerprints(record)
        return self.snapshot_rows.get(version) == rows


class PrecautionPanel(PrecautionSource):
    items: tuple[PrecautionItem, ...] = Field(min_length=3)

    @model_validator(mode="after")
    def check_panel(self) -> PrecautionPanel:
        for section in ("3.1", "3.2", "3.3"):
            group = [i for i in self.items if i.section == section]
            if (
                not group
                or [i.ordinal for i in group] != list(range(1, len(group) + 1))
                or len({i.layout for i in group}) != 1
            ):
                raise ValueError("Missing or mixed precaution items")
        return self

    def public(self) -> Record:
        return {
            **self.model_dump(mode="json", exclude={"snapshot_rows", "items"}),
            "scope": "whole_label_index_only",
            "sections": {
                section: {
                    "heading": heading,
                    "items": [
                        i.model_dump(exclude={"section", "item_sha256"})
                        for i in self.items
                        if i.section == section
                    ],
                }
                for section, heading in (
                    ("3.1", "請勿使用"),
                    ("3.2", "使用前請洽醫師診治"),
                    ("3.3", "使用前請先諮詢醫師藥師藥劑生"),
                )
            },
            "limitation": "僅索引同證仿單 3.1 至 3.3 節。標題與個別條件須併讀，保留重疊警語。未獨立覆核或確認生效日。缺項不表示安全，不據此推論成分、特定錠別、交互作用或用藥建議。",
        }


class LabelTopic(Strict):
    locator: str = Field(min_length=1)
    topic: str = Field(min_length=1)
    scope: Literal["label", "night"]


class LabelSection(Strict):
    heading: str = Field(min_length=1)
    section_sha256: Digest
    status: Literal["no_information_stated", "reported"]
    items: tuple[LabelTopic, ...]

    @model_validator(mode="after")
    def check_status(self) -> LabelSection:
        if bool(self.items) != (self.status == "reported") or len(
            {i.locator for i in self.items}
        ) != len(self.items):
            raise ValueError("Missing or conflicting section items")
        return self


class LabelDifference(Strict):
    kind: Literal["unresolved", "information_elsewhere", "trial_source_unknown"]
    sections: tuple[str, str]
    issue: str = Field(min_length=1)
    next_step: str = Field(min_length=1)


class PeakConcentration(Strict):
    table: Literal[2, 3]
    substance: Literal["carisoprodol", "meprobamate"]
    day: Literal[1, 14]
    n: Literal[12, 13]
    mean_ng_ml: float = Field(gt=0, strict=True)
    sd_ng_ml: float = Field(gt=0, strict=True)


class DispositionTables(Strict):
    url: Literal["https://pmc.ncbi.nlm.nih.gov/articles/PMC8836664/"]
    document_sha256: Digest
    observed_at: AwareDatetime
    cmax: tuple[PeakConcentration, ...]

    @model_validator(mode="after")
    def conditions(self) -> DispositionTables:
        if [(r.table, r.substance, r.day, r.n) for r in self.cmax] != [
            (table, analyte, day, n)
            for table, analyte in ((2, "carisoprodol"), (3, "meprobamate"))
            for day, n in ((1, 13), (14, 12))
        ]:
            raise ValueError("Wrong table, analyte or day denominator")
        return self


class OtherPrecautions(PrecautionSource):
    """Exact headings for nonstandard inserts. Absence is not a negative finding."""

    sections: dict[str, LabelSection] = Field(min_length=1)
    differences: tuple[LabelDifference, ...]
    context_pmid: Literal["35160309"] | None
    disposition: DispositionTables | None

    @model_validator(mode="after")
    def check_links(self) -> OtherPrecautions:
        if any(
            not k or (k != "unnumbered" and not k.isdecimal()) for k in self.sections
        ):
            raise ValueError("Unexpected heading")
        for difference in self.differences:
            a, b = difference.sections
            if a == b or a not in self.sections or b not in self.sections:
                raise ValueError("Unbound section difference")
            if difference.kind == "information_elsewhere" and (
                self.sections[a].status != "no_information_stated"
                or not self.sections[b].items
            ):
                raise ValueError("Changed section status")
        if (self.disposition is None) != (self.context_pmid is None) or (
            self.context_pmid is not None
        ) != (self.permit == "衛署藥製字第047884號"):
            raise ValueError("Unrelated context study")
        return self

    def public(self) -> Record:
        return {
            **self.model_dump(
                mode="json", exclude={"snapshot_rows", "context_pmid", "disposition"}
            ),
            "scope": "selected_label_sections_only",
            "limitation": "同證仿單選段，未獨立覆核，生效日未知。no_information_stated 只代表該節明示缺資訊，未收錄段落仍未知。須併讀不同章節及限定條件。不得推論無交互作用、成分映射、個別錠別或臨床適用性。",
        }


class FlavorDocument(Strict):
    role: Literal["insert", "history", "box"]
    url: str
    format: Literal["html", "pdf"]
    locator: str
    observations: tuple[LabelCapture, ...] = Field(min_length=2)
    tfda39_position: int | None = None
    flavor: str | None = None
    selected_excipients: tuple[str, ...] = ()
    comparison: (
        Literal["conflict", "selected_markers_agree", "no_excipient_panel"] | None
    ) = None
    draft: Literal[True] | None = None

    @model_validator(mode="after")
    def check_document(self) -> FlavorDocument:
        times = [o.observed_at for o in self.observations]
        if (
            not self.url.startswith("https://mcp.fda.gov.tw/")
            or sorted(set(times)) != times
            or (
                self.format == "pdf" and len({o.sha256 for o in self.observations}) != 1
            )
            or (self.role == "box") != (self.tfda39_position is not None)
        ):
            raise ValueError("Invalid document or capture sequence")
        return self


class BoxAmounts(Strict):
    grams: int = Field(gt=0, strict=True)
    per_gram_mg: dict[str, str]
    per_packet_mg: dict[str, str]

    @model_validator(mode="after")
    def check_amounts(self) -> BoxAmounts:
        from decimal import Decimal

        if (
            not self.per_gram_mg
            or self.per_gram_mg.keys() != self.per_packet_mg.keys()
            or any(
                not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value)
                for values in (self.per_gram_mg, self.per_packet_mg)
                for value in values.values()
            )
            or any(
                Decimal(amount) * self.grams != Decimal(self.per_packet_mg[name])
                for name, amount in self.per_gram_mg.items()
            )
        ):
            raise ValueError("Inconsistent packet amounts")
        return self


class FlavorEvidence(Strict):
    """Compare documents without assigning a formulation to a product or lot."""

    permit: str
    jurisdiction: Literal["TW"]
    scope: Literal["document_comparison_only"]
    review: Literal["not_independently_reviewed"]
    effective_on: None
    selected_version: None
    selected_lot: None
    snapshot_rows: dict[Digest, Digest]
    prior_stop: Literal["spelling", "flavor_scope", "single_flavor_only"]
    documents: tuple[FlavorDocument, ...] = Field(min_length=2)
    box_amounts: BoxAmounts | None
    insert_markers_by_flavor: dict[str, tuple[str, ...]]
    finding: str
    next_step: str
    limitation: str

    @model_validator(mode="after")
    def check_boxes(self) -> FlavorEvidence:
        boxes = [d for d in self.documents if d.role == "box"]
        if (
            self.documents[0].role != "insert"
            or not boxes
            or [d.tfda39_position for d in boxes] != list(range(1, len(boxes) + 1))
        ):
            raise ValueError("Missing insert or box position")
        for doc in boxes:
            if not self.insert_markers_by_flavor:
                if doc.comparison is not None:
                    raise ValueError("Missing reference for comparison")
                continue
            expected = "no_excipient_panel"
            if doc.selected_excipients:
                if doc.flavor not in self.insert_markers_by_flavor:
                    raise ValueError("Unknown flavor")
                expected = (
                    "selected_markers_agree"
                    if doc.selected_excipients
                    == self.insert_markers_by_flavor[doc.flavor]
                    else "conflict"
                )
            if doc.comparison != expected:
                raise ValueError("Changed flavor comparison")
        return self

    def matches(self, record: Record, result: Record) -> bool:
        if (
            record["permit"] != self.permit
            or result.get("formulation_stop") != self.prior_stop
            or record.get("edges_truncated", True)
            or record.get("facts_truncated", True)
            or not record.get("formula_exports")
        ):
            return False
        version, rows = PrecautionSource.fingerprints(record)
        return self.snapshot_rows.get(version) == rows

    def public(self, record: Record) -> Record:
        # These are literal registration marks. Repeats have no implied divisor or dose.
        groups: dict[str, dict[str, list[int]]] = {}
        for edge in record["edges"]:
            if edge["source"] == 43:
                attrs = edge["attributes"]
                key = rows_digest([attrs])
                groups.setdefault(attrs["處方標示"], {}).setdefault(key, []).append(
                    edge["row"]
                )
        return {
            **self.model_dump(mode="json"),
            "registry_rows_by_mark": {
                mark: list(entries.values()) for mark, entries in groups.items()
            },
        }


class PrescriptionTable(Strict):
    """The portal prints one heading even when TFDA 43 has multiple marks."""

    permit: str
    detail: LabelCapture
    heading: str
    block_sha256: Digest
    row_keys: tuple[Digest, ...] = Field(min_length=1)

    @staticmethod
    def key(fields: tuple[str, ...]) -> str:
        # Positional comparison only. Keep the two numeric/text columns separate.
        return rows_digest([{"cells": [value.strip() for value in fields]}])

    def public(self, record: Record, source: PrecautionSource) -> Record | None:
        if self.permit != source.permit or not source.matches(record):
            return None
        marks: dict[str, list[int]] = {}
        by_key: dict[str, list[int]] = {}
        missing_units = []
        missing_values = []
        for edge in record["edges"]:
            if edge["source"] != 43:
                continue
            row = edge["row"]
            attrs = edge["attributes"]
            marks.setdefault(attrs["處方標示"], []).append(row)
            key = self.key(
                tuple(
                    attrs[k]
                    for k in ("成分代碼", "成分名稱", "含量", "含量描述", "含量單位")
                )
            )
            by_key.setdefault(key, []).append(row)
            if not attrs["含量單位"]:
                missing_units.append(row)
            if not attrs["含量"]:
                missing_values.append(row)
        if (
            Counter(self.row_keys) != {k: len(v) for k, v in by_key.items()}
            or self.heading not in marks
        ):
            return None
        multiple = len(marks) > 1
        ambiguous = sum(len(by_key[k]) > 1 for k in self.row_keys)
        return {
            "scope": "document_rows_only",
            "jurisdiction": "TW",
            "review": "unreviewed",
            "effective_on": None,
            "url": "https://mcp.fda.gov.tw/im_detail_1/" + self.permit,
            "detail": self.detail.model_dump(mode="json"),
            "block_sha256": self.block_sha256,
            "displayed_heading": self.heading,
            "multiple_registry_marks": multiple,
            "registry_rows_by_mark": marks,
            "registry_candidates_by_display_row": [
                list(by_key[k]) for k in self.row_keys
            ],
            "nonunique_display_rows": ambiguous,
            "missing_registry_units": missing_units,
            "missing_registry_amounts": missing_values,
            "limitation": (
                "詳細處方僅有一個表頭，登記有多種標示，不能把整表歸給單一組別。"
                if multiple
                else "單一表頭不能證明成分與版本已核定。"
            )
            + "依代碼、名稱、兩個內容欄與單位逐列比對，未獨立覆核。網頁的含量描述及含量依序對照登記的含量及含量描述，保留原欄位。不得據此合計、補值或推定可併用。",
        }


class MechanismBatch(Strict):
    capsule_variants: dict[str, CapsuleVariants] = Field(default_factory=dict)
    maleate: MaleateNames | None = None
    imprints: dict[str, PermitImprint | CrossCheckedImprint] = Field(
        default_factory=dict
    )
    spellings: dict[str, LiquidSpelling | PrintedSpelling] = Field(default_factory=dict)
    citrate: CitrateCheck | None = None
    column_checks: dict[str, ColumnCheck] = Field(default_factory=dict)
    comparisons: dict[str, PanelComparison] = Field(default_factory=dict)
    grouped_prescription: GroupedPrescription | None = None
    prescription: PrescriptionPanel | None = None
    payment_checks: dict[str, PaymentComparison] = Field(default_factory=dict)
    basis_checks: dict[str, GramPanel | TabletPanel] = Field(default_factory=dict)
    registered_salt: RegisteredSalt | None = None
    glucose: GlucoseEvidence | None = None
    am404: AM404Evidence | None = None
    isomer_evidence: IsomerEvidence | None = None
    endpoint_evidence: dict[str, EndpointEvidence] = Field(default_factory=dict)
    identity_evidence: dict[str, IdentityEvidence] = Field(default_factory=dict)
    regimen_evidence: dict[str, RegimenEvidence] = Field(default_factory=dict)
    reporting_evidence: dict[str, ReportingEvidence] = Field(default_factory=dict)
    precautions: dict[str, PrecautionPanel] = Field(default_factory=dict)
    other_precautions: dict[str, OtherPrecautions] = Field(default_factory=dict)
    flavor_evidence: dict[str, FlavorEvidence] = Field(default_factory=dict)
    prescription_tables: dict[str, PrescriptionTable] = Field(default_factory=dict)
    caffeine_pet: CaffeinePET | None = None
    mixtures: dict[
        str,
        Mixture
        | GranulePanel
        | NestedExtract
        | BorneolCheck
        | CapsulePanel
        | PanelReview
        | EditionCheck
        | PrintingSet
        | SharedPanels
        | TannatePanels
        | DeclarationPanel
        | HistoricalSalt,
    ] = Field(default_factory=dict)
    botanicals: dict[str, BotanicalCheck] = Field(default_factory=dict)
    compositions: dict[str, Composition] = Field(default_factory=dict)
    preparations: dict[str, Preparation] = Field(default_factory=dict)
    pack_checks: dict[str, PackCheck] = Field(default_factory=dict)
    unit_stops: dict[str, UnitStop] = Field(default_factory=dict)
    units: dict[str, SolutionUnit | ProductUnit] = Field(default_factory=dict)
    strengths: TabletSeries | None = None
    version: Literal[
        "tw-profile/2",
        "tw-profile/3",
        "tw-profile/4",
        "tw-profile/5",
        "tw-profile/6",
        "tw-profile/7",
        "tw-profile/8",
        "tw-profile/9",
        "tw-profile/10",
        "tw-profile/12",
        "tw-profile/15",
        "tw-profile/19",
        "tw-profile/21",
        "tw-profile/28",
        "tw-profile/37",
        "tw-profile/39",
        "tw-profile/47",
        "tw-profile/48",
        "tw-profile/49",
        "tw-profile/50",
        "tw-profile/51",
        "tw-profile/52",
        "tw-profile/53",
        "tw-profile/54",
        "tw-profile/55",
        "tw-profile/56",
        "tw-profile/57",
        "tw-profile/58",
        "tw-profile/59",
        "tw-profile/60",
        "tw-profile/61",
        "tw-profile/62",
        "tw-profile/63",
        "tw-profile/64",
        "tw-profile/65",
        "tw-profile/66",
        "tw-profile/67",
        "tw-profile/68",
        "tw-profile/69",
        "tw-profile/70",
        "tw-profile/71",
        "tw-profile/72",
        "tw-profile/73",
        "tw-profile/74",
        "tw-profile/75",
        "tw-profile/76",
        "tw-profile/77",
        "tw-profile/78",
        "tw-profile/79",
        "tw-profile/80",
        "tw-profile/81",
        "tw-profile/82",
        "tw-profile/83",
        "tw-profile/84",
        "tw-profile/85",
        "tw-profile/86",
        "tw-profile/87",
        "tw-profile/88",
        "tw-profile/89",
        "tw-profile/90",
        "tw-profile/91",
        "tw-profile/92",
        "tw-profile/93",
        "tw-profile/94",
    ]
    salt_forms: dict[str, SaltIdentity] = Field(default_factory=dict)
    salt_conflicts: dict[str, SaltConflict] = Field(default_factory=dict)
    product_checks: ProductChecks | None = None
    base_sha256: Digest
    tfda43_sha256: Digest
    entries: dict[str, MechanismEntry]
    alias_sources: dict[str, MechanismSource | SynonymSource] = Field(
        default_factory=dict
    )
    additional_names: dict[str, dict[str, str]] = Field(default_factory=dict)


class Profiles(Strict):
    version: Literal[
        "tw-profile/1",
        "tw-profile/2",
        "tw-profile/3",
        "tw-profile/4",
        "tw-profile/5",
        "tw-profile/6",
        "tw-profile/7",
        "tw-profile/8",
        "tw-profile/9",
        "tw-profile/10",
        "tw-profile/11",
        "tw-profile/12",
        "tw-profile/13",
        "tw-profile/14",
        "tw-profile/15",
        "tw-profile/16",
        "tw-profile/17",
        "tw-profile/18",
        "tw-profile/19",
        "tw-profile/20",
        "tw-profile/21",
        "tw-profile/22",
        "tw-profile/23",
        "tw-profile/24",
        "tw-profile/25",
        "tw-profile/26",
        "tw-profile/27",
        "tw-profile/28",
        "tw-profile/29",
        "tw-profile/30",
        "tw-profile/31",
        "tw-profile/32",
        "tw-profile/33",
        "tw-profile/34",
        "tw-profile/35",
        "tw-profile/36",
        "tw-profile/37",
        "tw-profile/38",
        "tw-profile/39",
        "tw-profile/40",
        "tw-profile/41",
        "tw-profile/42",
        "tw-profile/43",
        "tw-profile/44",
        "tw-profile/45",
        "tw-profile/46",
        "tw-profile/47",
        "tw-profile/48",
        "tw-profile/49",
        "tw-profile/50",
        "tw-profile/51",
        "tw-profile/52",
        "tw-profile/53",
        "tw-profile/54",
        "tw-profile/55",
        "tw-profile/56",
        "tw-profile/57",
        "tw-profile/58",
        "tw-profile/59",
        "tw-profile/60",
        "tw-profile/61",
        "tw-profile/62",
        "tw-profile/63",
        "tw-profile/64",
        "tw-profile/65",
        "tw-profile/66",
        "tw-profile/67",
        "tw-profile/68",
        "tw-profile/69",
        "tw-profile/70",
        "tw-profile/71",
        "tw-profile/72",
        "tw-profile/73",
        "tw-profile/74",
        "tw-profile/75",
        "tw-profile/76",
        "tw-profile/77",
        "tw-profile/78",
        "tw-profile/79",
        "tw-profile/80",
        "tw-profile/81",
        "tw-profile/82",
        "tw-profile/83",
        "tw-profile/84",
        "tw-profile/85",
        "tw-profile/86",
        "tw-profile/87",
        "tw-profile/88",
        "tw-profile/89",
        "tw-profile/90",
        "tw-profile/91",
        "tw-profile/92",
        "tw-profile/93",
        "tw-profile/94",
    ]
    packages: PackageBatch | None = None
    unit_reviews: tuple[UnitBatch, ...] = ()
    reviews: ReviewBatch | None = None
    shared_liquids: SharedLiquidBatch | None = None
    units: dict[str, SolutionUnit | ProductUnit] = Field(default_factory=dict)
    repeats: RepeatBatch | None = None
    capsule_variants: dict[str, CapsuleVariants] = Field(default_factory=dict)
    maleate: MaleateNames | None = None
    imprints: dict[str, PermitImprint | CrossCheckedImprint] = Field(
        default_factory=dict
    )
    spellings: dict[str, LiquidSpelling | PrintedSpelling] = Field(default_factory=dict)
    citrate: CitrateCheck | None = None
    column_checks: dict[str, ColumnCheck] = Field(default_factory=dict)
    comparisons: dict[str, PanelComparison] = Field(default_factory=dict)
    grouped_prescription: GroupedPrescription | None = None
    prescription: PrescriptionPanel | None = None
    payment_checks: dict[str, PaymentComparison] = Field(default_factory=dict)
    basis_checks: dict[str, GramPanel | TabletPanel] = Field(default_factory=dict)
    registered_salt: RegisteredSalt | None = None
    glucose: GlucoseEvidence | None = None
    am404: AM404Evidence | None = None
    isomer_evidence: IsomerEvidence | None = None
    endpoint_evidence: dict[str, EndpointEvidence] = Field(default_factory=dict)
    identity_evidence: dict[str, IdentityEvidence] = Field(default_factory=dict)
    regimen_evidence: dict[str, RegimenEvidence] = Field(default_factory=dict)
    reporting_evidence: dict[str, ReportingEvidence] = Field(default_factory=dict)
    precautions: dict[str, PrecautionPanel] = Field(default_factory=dict)
    other_precautions: dict[str, OtherPrecautions] = Field(default_factory=dict)
    flavor_evidence: dict[str, FlavorEvidence] = Field(default_factory=dict)
    prescription_tables: dict[str, PrescriptionTable] = Field(default_factory=dict)
    caffeine_pet: CaffeinePET | None = None
    mixtures: dict[
        str,
        Mixture
        | GranulePanel
        | NestedExtract
        | BorneolCheck
        | CapsulePanel
        | PanelReview
        | EditionCheck
        | PrintingSet
        | SharedPanels
        | TannatePanels
        | DeclarationPanel
        | HistoricalSalt,
    ] = Field(default_factory=dict)
    botanicals: dict[str, BotanicalCheck] = Field(default_factory=dict)
    compositions: dict[str, Composition] = Field(default_factory=dict)
    preparations: dict[str, Preparation] = Field(default_factory=dict)
    pack_checks: dict[str, PackCheck] = Field(default_factory=dict)
    unit_stops: dict[str, UnitStop] = Field(default_factory=dict)
    strengths: TabletSeries | None = None
    salt_conflicts: dict[str, SaltConflict] = Field(default_factory=dict)
    product_checks: ProductChecks | None = None
    formulas: FormulationBatch | None = None
    variants: FormulationBatch | None = None
    combinations: tuple[BatchWithStops | FormulationBatch, ...] = ()
    observed: str
    mapping_source: Record
    ingredients: dict[str, Ingredient]
    references: dict[str, Reference]
    alias_sources: dict[
        str, MechanismSource | SynonymSource | ThiamineNitrateIdentity | SaltIdentity
    ] = Field(default_factory=dict)
    contrasts: dict[str, MechanismContrast] = Field(default_factory=dict)
    mechanism_sources: dict[
        str,
        BiochemicalRoleSource
        | MechanismSource
        | ComponentRoleSource
        | FormComparison
        | HumanMetabolism
        | ExperimentalBinding,
    ] = Field(default_factory=dict)
    additional_sources: dict[str, MechanismSource] = Field(default_factory=dict)

    def _check_units(self, batch: MechanismBatch) -> None:
        prior = self.units.keys() | self.unit_stops.keys()
        current = batch.units.keys() | batch.unit_stops.keys()
        specs = {
            ("rivaroxaban", "tablet"): (
                "膜衣錠",
                "9200099500",
                "factor Xa",
                {"2.5", "10", "15", "20"},
            ),
            ("itraconazole", "capsule"): ("膠囊劑", "0812203500", None, {"100"}),
            ("voriconazole", "tablet"): ("膜衣錠", "0812204300", None, {"50", "200"}),
            ("voriconazole", "vial"): ("凍晶注射劑", "0812204300", None, {"200"}),
        }
        vori = batch.version == "tw-profile/47"
        expected = {"voriconazole"} if vori else {"rivaroxaban", "itraconazole"}
        if (
            not self.strengths
            or not batch.unit_stops
            or prior & current
            or batch.units.keys() & batch.unit_stops.keys()
            or set(batch.entries) != expected
            or {u.ingredient for u in batch.units.values()} != expected
        ):
            raise ValueError("Inconsistent product unit evidence")
        for permit, unit in batch.units.items():
            item = batch.entries[unit.ingredient].ingredient
            spec = specs.get((unit.ingredient, unit.basis))
            if (
                not spec
                or unit.form != spec[0]
                or unit.source.id != permit
                or unit.source.jurisdiction != "TW"
                or item.names != {spec[1]: unit.ingredient.upper()}
                or item.target != spec[2]
                or item.active_entity != unit.ingredient
                or unit.unit_mg not in spec[3]
                or (vori and unit.source.title.count(unit.unit_mg + "毫克") != 1)
            ):
                raise ValueError("Mismatched product unit evidence")
        for permit, stop in batch.unit_stops.items():
            difference = stop.reason == "vial_amount_difference"
            versions = stop.reason == "unresolved_version"
            if (
                (difference or versions) != vori
                or (stop.registered_mg, stop.label_mg)
                != (("211.3", "200") if difference else (None, None))
                or (
                    vori
                    and (
                        len(stop.documents) != (2 if versions else 1)
                        or any(doc.printed_permit != permit for doc in stop.documents)
                    )
                )
            ):
                raise ValueError("Mismatched product stop")

    def extend(self, batch: MechanismBatch, base_sha256: str) -> Profiles:
        if (
            (self.version, batch.version)
            not in {
                ("tw-profile/1", "tw-profile/2"),
                ("tw-profile/2", "tw-profile/3"),
                ("tw-profile/3", "tw-profile/4"),
                ("tw-profile/4", "tw-profile/5"),
                ("tw-profile/5", "tw-profile/6"),
                ("tw-profile/6", "tw-profile/7"),
                ("tw-profile/7", "tw-profile/8"),
                ("tw-profile/8", "tw-profile/9"),
                ("tw-profile/9", "tw-profile/10"),
                ("tw-profile/11", "tw-profile/12"),
                ("tw-profile/14", "tw-profile/15"),
                ("tw-profile/18", "tw-profile/19"),
                ("tw-profile/20", "tw-profile/21"),
                ("tw-profile/27", "tw-profile/28"),
                ("tw-profile/36", "tw-profile/37"),
                ("tw-profile/38", "tw-profile/39"),
                ("tw-profile/46", "tw-profile/47"),
                ("tw-profile/47", "tw-profile/48"),
                ("tw-profile/48", "tw-profile/49"),
                ("tw-profile/49", "tw-profile/50"),
                ("tw-profile/50", "tw-profile/51"),
                ("tw-profile/51", "tw-profile/52"),
                ("tw-profile/52", "tw-profile/53"),
                ("tw-profile/53", "tw-profile/54"),
                ("tw-profile/54", "tw-profile/55"),
                ("tw-profile/55", "tw-profile/56"),
                ("tw-profile/56", "tw-profile/57"),
                ("tw-profile/57", "tw-profile/58"),
                ("tw-profile/58", "tw-profile/59"),
                ("tw-profile/59", "tw-profile/60"),
                ("tw-profile/60", "tw-profile/61"),
                ("tw-profile/61", "tw-profile/62"),
                ("tw-profile/62", "tw-profile/63"),
                ("tw-profile/63", "tw-profile/64"),
                ("tw-profile/64", "tw-profile/65"),
                ("tw-profile/65", "tw-profile/66"),
                ("tw-profile/66", "tw-profile/67"),
                ("tw-profile/67", "tw-profile/68"),
                ("tw-profile/68", "tw-profile/69"),
                ("tw-profile/69", "tw-profile/70"),
                ("tw-profile/70", "tw-profile/71"),
                ("tw-profile/71", "tw-profile/72"),
                ("tw-profile/72", "tw-profile/73"),
                ("tw-profile/73", "tw-profile/74"),
                ("tw-profile/74", "tw-profile/75"),
                ("tw-profile/75", "tw-profile/76"),
                ("tw-profile/76", "tw-profile/77"),
                ("tw-profile/77", "tw-profile/78"),
                ("tw-profile/78", "tw-profile/79"),
                ("tw-profile/79", "tw-profile/80"),
                ("tw-profile/80", "tw-profile/81"),
                ("tw-profile/81", "tw-profile/82"),
                ("tw-profile/82", "tw-profile/83"),
                ("tw-profile/83", "tw-profile/84"),
                ("tw-profile/84", "tw-profile/85"),
                ("tw-profile/85", "tw-profile/86"),
                ("tw-profile/86", "tw-profile/87"),
                ("tw-profile/87", "tw-profile/88"),
                ("tw-profile/88", "tw-profile/89"),
                ("tw-profile/89", "tw-profile/90"),
                ("tw-profile/90", "tw-profile/91"),
                ("tw-profile/91", "tw-profile/92"),
                ("tw-profile/92", "tw-profile/93"),
                ("tw-profile/93", "tw-profile/94"),
            }
            or batch.base_sha256 != base_sha256
            or batch.tfda43_sha256 != self.mapping_source["sha256"]
        ):
            raise ValueError("Mismatched profile or TFDA source")
        if (batch.version == "tw-profile/19") != (batch.product_checks is not None):
            raise ValueError("Missing or unexpected product evidence")
        cough = batch.version == "tw-profile/28"
        if cough:
            expected = {
                "pentoxyverine": (
                    "00065574",
                    {
                        "4800000510": "CARBETAPENTANE CITRATE (eq to Pentoxyverine Citrate)",
                        "4800000520": "Pentoxyverine Citrate",
                    },
                ),
                "bromhexine": ("00066792", {"4800000310": "BROMHEXINE HCL"}),
                "tipepidine": ("00050617", {"4800003320": "TIPEPIDINE HIBENZATE"}),
            }
            if expected.keys() != batch.entries.keys():
                raise ValueError("Missing cough ingredient")
            for key, (doc, names) in expected.items():
                observation = batch.entries[key]
                extra = observation.additional_source
                if (
                    not isinstance(observation.source, MechanismSource)
                    or observation.source.jurisdiction != "JP"
                    or observation.source.id != doc
                    or observation.source.section != "18.1, 19"
                    or observation.ingredient.names != names
                    or observation.ingredient.active_entity != key
                    or observation.ingredient.target is not None
                    or observation.ingredient.prodrug is not None
                    or (extra.id if extra else None)
                    != ("衛署藥製字第024236號" if key == "pentoxyverine" else None)
                ):
                    raise ValueError("Unverified cough ingredient or mechanism scope")
        if batch.version == "tw-profile/21":
            if (
                batch.salt_forms.keys() != SALT_FORMS.keys()
                or set(batch.entries) != {"pantothenic acid"}
                or batch.additional_names
            ):
                raise ValueError("Incomplete salt identity batch")
            if batch.entries["pantothenic acid"].ingredient.names != {
                "8812300200": SALT_FORMS["8812300200"][0]
            }:
                raise ValueError("Unverified calcium pantothenate")
            if set(batch.salt_conflicts) != {
                "衛署藥製字第034273號",
                "衛署藥製字第039645號",
            } or any(
                not conflict.valid_link(p)
                for p, conflict in batch.salt_conflicts.items()
            ):
                raise ValueError("Missing salt discrepancy")
        elif batch.salt_forms or batch.salt_conflicts:
            raise ValueError("Unexpected salt identity batch")
        result = self.model_copy(deep=True)
        if batch.version == "tw-profile/63":
            columns = next(
                (b.portions for b in self.combinations if isinstance(b, PortionBatch)),
                {},
            )
            if (
                batch.entries
                or self.column_checks
                or rows_digest([batch.model_dump(mode="json")["column_checks"]])
                != "edfd08423141a05c7eb05d7b770e7dccc892cfcdf49f8d0dd00b1d9abf3c3ba9"
                or any(
                    p not in columns or not check.bound(columns[p])
                    for p, check in batch.column_checks.items()
                )
            ):
                raise ValueError("Changed printed columns")
            result.column_checks = deepcopy(batch.column_checks)
        elif batch.column_checks:
            raise ValueError("Unexpected printed columns")
        mixture_permits = {
            "tw-profile/52": {ANTICOL, CHINTENG, YULUAN},
            "tw-profile/53": {NETSURYU, KAZERYU},
            "tw-profile/54": {LONGCOSO, CHISO},
            "tw-profile/55": {SUPERMON},
            "tw-profile/56": set(PANEL_SCOPE),
            "tw-profile/57": set(EDITION_SCOPE),
            "tw-profile/58": set(PRINTING_SCOPE),
            "tw-profile/59": {TSZ_TUNG, FONANLIN},
            "tw-profile/60": {WUNZUCUN, SUTUNANHOW},
            "tw-profile/61": set(TANNATE_PRODUCTS),
            "tw-profile/62": set(DECLARATION_PINS),
            "tw-profile/64": {CASPIN},
            "tw-profile/68": {CHISIONHON},
        }
        if batch.version == "tw-profile/70":
            if (
                batch.entries
                or self.maleate
                or not batch.maleate
                or rows_digest([batch.maleate.model_dump(mode="json")])
                != "246cb0b39eadf15793a4d398cf11eaa021d2fea722ee4b0a7dcb983570147bb9"
            ):
                raise ValueError("Changed maleate evidence")
            result.maleate = deepcopy(batch.maleate)
        elif batch.maleate:
            raise ValueError("Unexpected maleate evidence")
        if batch.version == "tw-profile/69":
            if (
                batch.entries
                or self.imprints
                or rows_digest([batch.model_dump(mode="json")["imprints"]])
                != "6a5320425a54872cc8f327abe1b3bdab6472889defba8139b4e9b296c2856195"
            ):
                raise ValueError("Changed permit imprint evidence")
            result.imprints = deepcopy(batch.imprints)
        elif batch.version == "tw-profile/71":
            if (
                batch.entries
                or self.imprints.keys() & batch.imprints.keys()
                or rows_digest([batch.model_dump(mode="json")["imprints"]])
                != "c0a03cbf7343ce7817f1aa999ffae54cc0984e75d2909bd029897c3f9a78f137"
            ):
                raise ValueError("Changed cross-checked imprints")
            result.imprints = deepcopy(self.imprints | batch.imprints)
        elif batch.imprints:
            raise ValueError("Unexpected permit imprint evidence")
        if batch.version == "tw-profile/67":
            if (
                batch.entries
                or self.capsule_variants
                or rows_digest([batch.model_dump(mode="json")["capsule_variants"]])
                != "892a1519895a011bdbfab42acc7e80e504d8d0e510cfaec655ce62e6b347a315"
            ):
                raise ValueError("Changed capsule evidence")
            result.capsule_variants = deepcopy(batch.capsule_variants)
        elif batch.capsule_variants:
            raise ValueError("Unexpected capsule evidence")
        if batch.version == "tw-profile/66":
            if (
                batch.entries
                or self.spellings
                or rows_digest([batch.model_dump(mode="json")["spellings"]])
                != "89769f93744f7deeebfb9032f463dcad77559f2b55a57ff837e027a8fbc9861a"
            ):
                raise ValueError("Changed printed spelling evidence")
            result.spellings = deepcopy(batch.spellings)
        elif batch.version == "tw-profile/92":
            if (
                batch.entries
                or self.spellings.keys() & batch.spellings.keys()
                or rows_digest([batch.model_dump(mode="json")["spellings"]])
                != "2dd2e10da7ef963db1cd2df4a70db6616736dd5ee96f94431c547562aa5a7a34"
            ):
                raise ValueError("Changed liquid spelling evidence")
            result.spellings = deepcopy(self.spellings | batch.spellings)
        elif batch.spellings:
            raise ValueError("Unexpected printed spelling evidence")
        if batch.version == "tw-profile/65":
            if (
                batch.entries
                or self.citrate
                or not batch.citrate
                or not self.packages
                or not self.reviews
                or rows_digest([batch.citrate.model_dump(mode="json")])
                != "e62855647c07b358c2dfb6bbf94d3673ab8c52f07ee8cfac54497b33ebe6f886"
            ):
                raise ValueError("Changed citrate evidence")
            result.citrate = deepcopy(batch.citrate)
        elif batch.citrate:
            raise ValueError("Unexpected citrate evidence")
        if batch.identity_evidence and batch.version != "tw-profile/84":
            raise ValueError("Unexpected analytical evidence")
        if batch.version == "tw-profile/87":
            regimens = batch.regimen_evidence
            if (
                self.regimen_evidence
                or rows_digest(
                    [{k: v.model_dump(mode="json") for k, v in regimens.items()}]
                )
                != "64c23c6e2cf2db8bfcd635bb396b4fe9d12ddb99a3efab877f18c5baf55f7728"
            ):
                raise ValueError("Changed regimen evidence or attribution")
            result.regimen_evidence = deepcopy(regimens)
        elif batch.regimen_evidence:
            raise ValueError("Unexpected regimen evidence")
        if batch.version == "tw-profile/94":
            tables = batch.prescription_tables
            if (
                batch.entries
                or self.prescription_tables
                or tables.keys()
                != self.precautions.keys() | self.other_precautions.keys()
                or any(p != table.permit for p, table in tables.items())
                or rows_digest([batch.model_dump(mode="json")["prescription_tables"]])
                != "a63dbf01de9a20a018643f31b569d6cf1fad4d0d3b415e3681f5a1cb664581be"
            ):
                raise ValueError("Changed prescription table coverage")
            result.prescription_tables = deepcopy(tables)
        elif batch.prescription_tables:
            raise ValueError("Unexpected prescription tables")
        if batch.version == "tw-profile/93":
            if (
                batch.entries
                or self.flavor_evidence
                or rows_digest([batch.model_dump(mode="json")["flavor_evidence"]])
                != "45b3d53ecdc72013bc63d4bd87045267941dfe74263c4f03e3d256b56fa1d86d"
            ):
                raise ValueError("Changed flavor evidence")
            result.flavor_evidence = deepcopy(batch.flavor_evidence)
        elif batch.flavor_evidence:
            raise ValueError("Unexpected flavor evidence")
        if batch.version == "tw-profile/91":
            others = batch.other_precautions
            if (
                batch.entries
                or self.other_precautions
                or self.precautions.keys() & others.keys()
                or any(p != other.permit for p, other in others.items())
                or rows_digest(
                    [batch.model_dump(mode="json", include={"other_precautions"})]
                )
                != "d3fcd3c460a8d5e7d2122be78efea88d0b1fe1232faecfd419c6f23c0196748d"
                or "carisoprodol" not in self.endpoint_evidence
                or sum(
                    study.pmid == "35160309"
                    for study in self.endpoint_evidence["carisoprodol"].studies
                )
                != 1
            ):
                raise ValueError("Changed alternate label evidence or context")
            result.other_precautions = deepcopy(others)
        elif batch.other_precautions:
            raise ValueError("Unexpected alternate label evidence")
        if batch.version == "tw-profile/90":
            panels = batch.precautions
            if (
                batch.entries
                or self.precautions
                or any(p != panel.permit for p, panel in panels.items())
                or rows_digest([batch.model_dump(mode="json", include={"precautions"})])
                != "9480868afc0aa4dae7a3bff34b8f9c246725faad8305cf8619a63bd01d40a3ac"
            ):
                raise ValueError("Changed precaution panel or permit")
            result.precautions = deepcopy(panels)
        elif batch.precautions:
            raise ValueError("Unexpected precaution panel")
        if batch.version == "tw-profile/89":
            signals = batch.reporting_evidence
            if (
                batch.entries
                or self.reporting_evidence
                or set(signals) != {"apronalide"}
                or "apronalide" not in self.endpoint_evidence
                or rows_digest([signals["apronalide"].model_dump(mode="json")])
                != "c6e1e58156c19ed9b808b893c1d2e7918fa401c21fe007a118970b668fc841ec"
            ):
                raise ValueError("Changed JADER strata or ingredient scope")
            result.reporting_evidence = deepcopy(signals)
        elif batch.reporting_evidence:
            raise ValueError("Unexpected reporting evidence")
        if batch.version == "tw-profile/88":
            salt = "potassium guaiacolsulfonate"
            groups = batch.endpoint_evidence
            if (
                batch.entries
                or set(groups) != {salt}
                or salt in self.endpoint_evidence
                or salt not in self.identity_evidence
                or salt not in self.regimen_evidence
                or salt not in self.ingredients
                or self.ingredients[salt].target is not None
                or rows_digest([{salt: groups[salt].model_dump(mode="json")}])
                != "a63e290adf8e34c1a45af6fea0320284c8e54fca6c66d1abb6d2da5a1ff65522"
            ):
                raise ValueError("Changed potassium salt experiment or scope")
            result.endpoint_evidence = {**self.endpoint_evidence, **deepcopy(groups)}
        elif batch.version in {"tw-profile/85", "tw-profile/86", "tw-profile/87"}:
            expected_studies = {
                "tw-profile/87": "d47fd8047ef7ab857140432456ae042ca510cc699636bc04d2eacf1715ba51e3",
                "tw-profile/85": "c8735ff0426750b322105578b345e938a2f63419c1df542422e44fcb19fc4c28",
                "tw-profile/86": "5faae24ffffab5655dffbff9c03e420b639b77d48a8502a0e45d32170cf5efe1",
            }
            groups = batch.endpoint_evidence
            if (
                batch.entries
                or self.endpoint_evidence.keys() & groups.keys()
                or self.identity_evidence.keys() & groups.keys()
                or any(
                    name not in self.ingredients
                    or self.ingredients[name].target is not None
                    for name in groups
                )
                or rows_digest(
                    [
                        {
                            name: group.model_dump(mode="json")
                            for name, group in groups.items()
                        }
                    ]
                )
                != expected_studies[batch.version]
            ):
                raise ValueError("Changed disposition studies or scope")
            result.endpoint_evidence = {**self.endpoint_evidence, **deepcopy(groups)}
        elif batch.version == "tw-profile/84":
            groups = batch.endpoint_evidence
            identities = batch.identity_evidence
            if (
                batch.entries
                or set(groups) != {"bromovalerylurea", "noscapine"}
                or set(identities) != {"potassium guaiacolsulfonate"}
                or self.identity_evidence
                or self.endpoint_evidence.keys() & groups.keys()
                or any(
                    self.ingredients[name].target is not None
                    for name in (*groups, *identities)
                )
                or rows_digest(
                    [
                        {name: e.model_dump(mode="json") for name, e in group.items()}
                        for group in (groups, identities)
                    ]
                )
                != "0ef321e9012fc63fbd7d1ab17e126f57a398de5e8ad10577b699b131e93031e9"
            ):
                raise ValueError("Changed ingredient study scope or observations")
            result.endpoint_evidence = {**self.endpoint_evidence, **deepcopy(groups)}
            result.identity_evidence = deepcopy(identities)
        elif batch.version == "tw-profile/83":
            endpoints = batch.endpoint_evidence
            if (
                batch.entries
                or self.endpoint_evidence
                or set(endpoints) != {"ethenzamide", "dextromethorphan", "guaifenesin"}
                or any(self.ingredients[name].target is not None for name in endpoints)
                or rows_digest(
                    [{name: e.model_dump(mode="json") for name, e in endpoints.items()}]
                )
                != "70aa579af20a298e8b8737954c1b884533906bb3a1acdd4d6d839b604b33d196"
            ):
                raise ValueError("Changed endpoint evidence")
            result.endpoint_evidence = deepcopy(endpoints)
        elif batch.endpoint_evidence:
            raise ValueError("Unexpected endpoint evidence")
        if batch.version == "tw-profile/82":
            if (
                batch.entries
                or self.isomer_evidence
                or not batch.isomer_evidence
                or any(
                    self.ingredients[name].target is not None
                    for name in ("dl-methylephedrine", "pseudoephedrine")
                )
                or rows_digest([batch.isomer_evidence.model_dump(mode="json")])
                != "8040fb765371d83259b807884435c716a74f4f7c2245eff988632b9d1964921e"
            ):
                raise ValueError("Changed isomer evidence")
            result.isomer_evidence = deepcopy(batch.isomer_evidence)
        elif batch.isomer_evidence:
            raise ValueError("Unexpected isomer evidence")
        if batch.version == "tw-profile/81":
            if (
                batch.entries
                or self.grouped_prescription
                or not batch.grouped_prescription
                or rows_digest([batch.grouped_prescription.model_dump(mode="json")])
                != "d16609de1465072012c8386cc63c8aefaf595a903b0d74e30b0e40abfe8b06c7"
            ):
                raise ValueError("Changed grouped prescription")
            result.grouped_prescription = deepcopy(batch.grouped_prescription)
        elif batch.grouped_prescription:
            raise ValueError("Unexpected grouped prescription")
        if batch.version == "tw-profile/78":
            if (
                batch.entries
                or self.prescription
                or not batch.prescription
                or rows_digest([batch.prescription.model_dump(mode="json")])
                != "1217dc392a23545757fb76073dfb7c9d7b0e56df7eb675aa6fe9c1b48cf36339"
            ):
                raise ValueError("Changed detailed prescription")
            result.prescription = deepcopy(batch.prescription)
        elif batch.prescription:
            raise ValueError("Unexpected detailed prescription")
        if batch.version == "tw-profile/77":
            if (
                batch.entries
                or self.payment_checks
                or rows_digest([batch.model_dump(mode="json")["payment_checks"]])
                != "bbdbf644b5245f629dad8f3f7c860c54562e6d865f39254b59966bfda395698b"
            ):
                raise ValueError("Changed payment evidence")
            result.payment_checks = deepcopy(batch.payment_checks)
        elif batch.payment_checks:
            raise ValueError("Unexpected payment evidence")
        if batch.version == "tw-profile/76":
            if (
                batch.entries
                or self.comparisons
                or rows_digest([batch.model_dump(mode="json")["comparisons"]])
                != "ef1cee64650c3cd181df4b9222db10cd2ccc93543d6b0aef703f3318ee9ba893"
            ):
                raise ValueError("Changed comparison evidence")
            result.comparisons = deepcopy(batch.comparisons)
        elif batch.version == "tw-profile/79":
            if (
                batch.entries
                or self.comparisons.keys() & batch.comparisons.keys()
                or rows_digest([batch.model_dump(mode="json")["comparisons"]])
                != "e9152ea70cc8c162f34d63afd83a1d1755536517088802b796c12006357d68e8"
            ):
                raise ValueError("Changed comparison evidence")
            result.comparisons.update(deepcopy(batch.comparisons))
        elif batch.comparisons:
            raise ValueError("Unexpected comparison evidence")
        if batch.version == "tw-profile/75":
            if (
                batch.entries
                or self.basis_checks
                or rows_digest([batch.model_dump(mode="json")["basis_checks"]])
                != "d1ab017d372045975ac5990313f858a5d8dacca89987d5f87ae7353850c2cc62"
            ):
                raise ValueError("Changed unit evidence")
            result.basis_checks = deepcopy(batch.basis_checks)
        elif batch.basis_checks:
            raise ValueError("Unexpected unit evidence")
        if batch.version == "tw-profile/74":
            if (
                batch.entries
                or self.registered_salt
                or not batch.registered_salt
                or self.ingredients["pyridoxine"].names
                != {"8810600300": "PYRIDOXINE HCL"}
                or rows_digest([batch.registered_salt.model_dump(mode="json")])
                != "b108e6208fede8d8f53b1ac7b906a94238077d63d63353e251ddf8ac42d03174"
            ):
                raise ValueError("Changed registered salt evidence")
            result.registered_salt = deepcopy(batch.registered_salt)
        elif batch.registered_salt:
            raise ValueError("Unexpected registered salt evidence")
        if batch.version == "tw-profile/73":
            if (
                batch.entries
                or self.glucose
                or not batch.glucose
                or self.ingredients["metformin"].target is not None
                or rows_digest([batch.glucose.model_dump(mode="json")])
                != "9d420a896ebb52fbae8b9642c36b777fa87a5fd2c7b591c99043cf32f961ef42"
            ):
                raise ValueError("Changed glucose evidence")
            result.glucose = deepcopy(batch.glucose)
        elif batch.glucose:
            raise ValueError("Unexpected glucose evidence")
        if batch.version == "tw-profile/72":
            if (
                batch.entries
                or self.am404
                or not batch.am404
                or self.ingredients["acetaminophen"].target is not None
                or rows_digest([batch.am404.model_dump(mode="json")])
                != "0e469616e17495181576792c9cf47ef5fb11c109d1787cf6165069dd32b20c97"
            ):
                raise ValueError("Changed AM404 evidence")
            result.am404 = deepcopy(batch.am404)
        elif batch.am404:
            raise ValueError("Unexpected AM404 evidence")
        if batch.version == "tw-profile/54":
            if (
                not batch.caffeine_pet
                or not batch.caffeine_pet.bound()
                or self.caffeine_pet
                or self.ingredients["caffeine"].target is not None
            ):
                raise ValueError("Changed caffeine PET evidence")
            result.caffeine_pet = deepcopy(batch.caffeine_pet)
        elif batch.caffeine_pet:
            raise ValueError("Unexpected caffeine PET evidence")
        capsule_batch = batch.version == "tw-profile/55"
        if capsule_batch:
            if set(batch.entries) != set(CAPSULE_NAMES) or not isinstance(
                batch.mixtures.get(SUPERMON), CapsulePanel
            ):
                raise ValueError("Missing capsule evidence")
            dl = batch.entries["dl-methionine"].source
            vit = batch.entries["cyanocobalamin"].source
            if (
                not isinstance(dl, HumanMetabolism)
                or [r.pmid for r in dl.studies] != ["445853", "108991"]
                or not isinstance(vit, BiochemicalRoleSource)
                or vit.id != "5a299d3b-fc7a-44a0-a9bc-fbcd7eb83e19"
                or any(
                    e.ingredient.names != CAPSULE_NAMES[k]
                    or e.ingredient.active_entity != k
                    or e.ingredient.target is not None
                    or e.ingredient.prodrug is not None
                    or e.contrast
                    or e.additional_source
                    for k, e in batch.entries.items()
                )
            ):
                raise ValueError("Changed capsule scope")
        elif any(isinstance(e.source, HumanMetabolism) for e in batch.entries.values()):
            raise ValueError("Unexpected metabolism study")
        panel_batch = batch.version == "tw-profile/56"
        if panel_batch:
            form = batch.entries.get(ETHYLCARBONATE)
            if (
                set(batch.entries) != {ETHYLCARBONATE}
                or not form
                or not isinstance(form.source, FormComparison)
                or form.source.studies[0].pmid != "3358888"
                or form.ingredient.names != {"0820000620": "QUININE ETHYLCARBONATE"}
                or form.ingredient.target is not None
                or form.ingredient.active_entity != ETHYLCARBONATE
                or form.ingredient.prodrug is not None
                or form.contrast
                or form.additional_source
                or not all(
                    isinstance(panel, PanelReview) for panel in batch.mixtures.values()
                )
            ):
                raise ValueError("Changed form comparison")
        elif any(isinstance(e.source, FormComparison) for e in batch.entries.values()):
            raise ValueError("Unexpected form comparison")
        if batch.version in mixture_permits:
            if (
                not self.product_checks
                or (batch.entries and not (capsule_batch or panel_batch))
                or set(batch.mixtures) != mixture_permits[batch.version]
                or batch.mixtures.keys() & self.mixtures.keys()
                or any(
                    (
                        isinstance(mixture, EditionCheck)
                        != (batch.version == "tw-profile/57")
                    )
                    or (
                        isinstance(mixture, PrintingSet)
                        != (batch.version == "tw-profile/58")
                    )
                    or (
                        isinstance(mixture, SharedPanels)
                        != (batch.version in ("tw-profile/59", "tw-profile/60"))
                    )
                    or (
                        isinstance(mixture, TannatePanels)
                        != (batch.version == "tw-profile/61")
                    )
                    or (
                        isinstance(mixture, DeclarationPanel)
                        != (batch.version == "tw-profile/62")
                    )
                    or (
                        isinstance(mixture, HistoricalSalt)
                        != (batch.version == "tw-profile/64")
                    )
                    or (
                        isinstance(mixture, GranulePanel)
                        != (batch.version == "tw-profile/68")
                    )
                    or not mixture.bound(p)
                    or self.formula_batch(p)
                    or p in self.compositions
                    or p in self.botanicals
                    for p, mixture in batch.mixtures.items()
                )
            ):
                raise ValueError("Unbound mixture evidence")
            result.mixtures.update(deepcopy(batch.mixtures))
        elif batch.mixtures:
            raise ValueError("Unexpected mixture evidence")
        if batch.version == "tw-profile/51":
            if (
                not self.product_checks
                or batch.entries
                or set(batch.botanicals) != {GRANULES, TABLETS}
                or any(
                    not plant.bound(p)
                    or self.formula_batch(p)
                    or p in self.compositions
                    for p, plant in batch.botanicals.items()
                )
            ):
                raise ValueError("Unbound botanical evidence")
            result.botanicals = deepcopy(batch.botanicals)
        elif batch.botanicals:
            raise ValueError("Unexpected botanical evidence")
        if batch.version == "tw-profile/50":
            if (
                not self.product_checks
                or batch.entries
                or set(batch.compositions) != {RELECOLD, TMAO}
                or any(
                    not panel.bound(p) or self.formula_batch(p)
                    for p, panel in batch.compositions.items()
                )
            ):
                raise ValueError("Unbound composition evidence")
            result.compositions = deepcopy(batch.compositions)
        elif batch.compositions:
            raise ValueError("Unexpected composition evidence")
        if batch.version == "tw-profile/49":
            if (
                not self.product_checks
                or batch.entries
                or set(batch.preparations) != {CAPSULE, DRINK}
                or any(
                    not prep.matches_prior(p, self.product_checks.permits[p])
                    for p, prep in batch.preparations.items()
                )
            ):
                raise ValueError("Unbound preparation evidence")
            result.preparations = deepcopy(batch.preparations)
        elif batch.preparations:
            raise ValueError("Unexpected preparation evidence")
        if batch.version == "tw-profile/48":
            if (
                not self.product_checks
                or set(batch.pack_checks) != {GRANULE, POWDER}
                or set(batch.entries) != {ACID}
                or any(
                    not panel.matches_prior(p, self.product_checks.permits[p])
                    for p, panel in batch.pack_checks.items()
                )
            ):
                raise ValueError("Unbound package evidence")
            result.pack_checks = deepcopy(batch.pack_checks)
        elif batch.pack_checks:
            raise ValueError("Unexpected package evidence")
        if batch.version == "tw-profile/80":
            if (
                batch.entries
                or batch.unit_stops
                or rows_digest([batch.model_dump(mode="json")["units"]])
                != "6de059eeb071e53498f635c29c9ab205d1e8143543d731d3ff3fb85f73b99b51"
            ):
                raise ValueError("Changed solution evidence")
            for permit, solution in batch.units.items():
                prior = result.unit_stops.pop(permit, None)
                if (
                    not prior
                    or prior.reason != "mechanism_unavailable"
                    or prior.rows_sha256 != solution.rows_sha256
                    or prior.documents[0].document_sha256 != solution.source.sha256
                ):
                    raise ValueError("Unbound solution evidence")
            result.units.update(deepcopy(batch.units))
        elif (batch.version in {"tw-profile/39", "tw-profile/47"}) != bool(batch.units):
            raise ValueError("Missing or unexpected unit evidence")
        if batch.unit_stops and not batch.units:
            raise ValueError("Unexpected unit stop")
        if batch.units and batch.version != "tw-profile/80":
            if any(isinstance(u, SolutionUnit) for u in batch.units.values()):
                raise ValueError("Unexpected solution evidence")
            self._check_units(batch)
            result.units.update(deepcopy(batch.units))
            result.unit_stops.update(deepcopy(batch.unit_stops))
        if (batch.version == "tw-profile/37") != (batch.strengths is not None):
            raise ValueError("Missing or unexpected strength evidence")
        if batch.strengths:
            entry = batch.entries.get("edoxaban")
            if (
                set(batch.entries) != {"edoxaban"}
                or not entry
                or entry.source
                != batch.strengths.permits["衛部藥輸字第026599號"].source
                or entry.ingredient
                != Ingredient(
                    names={"9200081910": "Edoxaban Tosilate"},
                    target="factor Xa",
                    action="inhibition",
                    active_entity="edoxaban",
                    prodrug=None,
                    label="edoxaban",
                )
                or entry.additional_source
                or entry.contrast
            ):
                raise ValueError("Unverified edoxaban mechanism")
            result.strengths = batch.strengths.model_copy(deep=True)
        if batch.product_checks:
            if (
                not self.formulas
                or self.formulas.exports != batch.product_checks.exports
                or any(
                    b.permits.keys() & batch.product_checks.permits.keys()
                    for b in self.formula_batches()
                )
            ):
                raise ValueError("Incompatible product evidence")
            result.product_checks = batch.product_checks.model_copy(deep=True)
        codes = {code for item in result.ingredients.values() for code in item.names}
        aliases = {
            code for entries in batch.additional_names.values() for code in entries
        }
        if (
            batch.version
            in {"tw-profile/6", "tw-profile/7", "tw-profile/10", "tw-profile/19"}
            and aliases != batch.alias_sources.keys()
        ) or not batch.alias_sources.keys() <= aliases:
            raise ValueError("Missing or unrelated alias evidence")
        if (
            not batch.entries
            and not batch.units
            and not batch.preparations
            and not batch.compositions
            and not batch.botanicals
            and not batch.capsule_variants
            and not batch.comparisons
            and not batch.payment_checks
            and not batch.grouped_prescription
            and not batch.prescription
            and not batch.basis_checks
            and not batch.registered_salt
            and not batch.glucose
            and not batch.endpoint_evidence
            and not batch.reporting_evidence
            and not batch.precautions
            and not batch.other_precautions
            and not batch.flavor_evidence
            and not batch.prescription_tables
            and not batch.isomer_evidence
            and not batch.am404
            and not batch.maleate
            and not batch.imprints
            and not batch.spellings
            and not batch.citrate
            and not batch.column_checks
            and not batch.mixtures
            and (batch.version != "tw-profile/7" or not aliases)
        ):
            raise ValueError("Empty mechanism batch")
        result.alias_sources.update(batch.alias_sources)
        for name, names in batch.additional_names.items():
            if (
                batch.version
                not in {
                    "tw-profile/4",
                    "tw-profile/5",
                    "tw-profile/6",
                    "tw-profile/7",
                    "tw-profile/10",
                    "tw-profile/19",
                }
                or (
                    name not in self.mechanism_sources
                    and not (batch.version == "tw-profile/19" and name in batch.entries)
                )
                or not names
                or not all(names)
                or not all(names.values())
                or codes.intersection(names)
            ):
                raise ValueError("Conflicting ingredient alias")
            for code, spelling in names.items():
                proof = batch.alias_sources.get(code)
                if isinstance(proof, SynonymSource):
                    if proof.salt_term and (
                        name not in self.ingredients
                        or normalize(proof.salt_term)
                        not in {
                            normalize(raw)
                            for raw in self.ingredients[name].names.values()
                        }
                    ):
                        raise ValueError("Unverified salt form")
                    if not proof.supports(name, spelling):
                        raise ValueError("Unrelated synonym")
                elif batch.version in {
                    "tw-profile/7",
                    "tw-profile/10",
                    "tw-profile/19",
                }:
                    raise ValueError("Missing synonym proof")
            if name in result.ingredients:
                result.ingredients[name].names.update(names)
            codes.update(names)
        for name, entry in batch.entries.items():
            item = entry.ingredient.model_copy(deep=True)
            if isinstance(entry.source, ExperimentalBinding):
                if (
                    batch.version != "tw-profile/48"
                    or name != ACID
                    or set(item.names) != {ACID_CODE}
                    or item.target is not None
                    or item.prodrug is not None
                    or item.active_entity != ACID
                    or entry.additional_source
                    or entry.contrast
                    or entry.source.experimental_target != "HMGB1"
                    or [s.pmid for s in entry.source.studies]
                    != ["17462578", "22266336"]
                ):
                    raise ValueError("Unsupported experimental binding")
            elif batch.version == "tw-profile/48":
                raise ValueError("Missing experimental binding")
            if name in {"taurine", "pantothenic acid"} and not isinstance(
                entry.source, BiochemicalRoleSource
            ):
                raise ValueError("Missing biochemical scope")
            if isinstance(entry.source, BiochemicalRoleSource):
                if (
                    item.target is not None
                    or entry.source.jurisdiction != "US"
                    or entry.contrast
                    or entry.additional_source
                ):
                    raise ValueError("Unsupported biochemical inference")
            elif batch.version == "tw-profile/15" and name in {
                "thiamine",
                "riboflavin",
                "niacinamide",
            }:
                raise ValueError("Missing biochemical scope")
            if entry.salt_identity or name == "thiamine":
                if (
                    not entry.salt_identity
                    or name != "thiamine"
                    or item.names
                    != {
                        "8810100900": "THIAMINE HYDROCHLORIDE",
                        "8810101001": "THIAMINE MONONITRATE",
                        "8810101000": "THIAMINE NITRATE",
                        "8810100500": "THIAMINE (VITAMIN B1)",
                        "8810191010": "VITAMIN B1 (THIAMINE HCL)",
                    }
                ):
                    raise ValueError("Unverified thiamine identity")
                for code in ("8810101001", "8810101000"):
                    result.alias_sources[code] = entry.salt_identity
            if isinstance(entry.source, ComponentRoleSource) and (
                not entry.source.supports(item)
                or entry.additional_source
                or entry.contrast
            ):
                raise ValueError("Unsupported manufacturer component role")
            if (
                name in result.ingredients
                or name in result.references
                or item.label != name
                or codes.intersection(item.names)
                or not all(item.names)
                or not all(item.names.values())
            ):
                raise ValueError("Conflicting mechanism crosswalk")
            if other := entry.additional_source:
                if (
                    not isinstance(entry.source, MechanismSource)
                    or other.jurisdiction != "TW"
                    or (not cough and entry.source.jurisdiction != "TW")
                    or entry.source.id == other.id
                    or item.target is not None
                ):
                    raise ValueError("Invalid parallel TFDA observation")
                result.additional_sources[name] = other
            if entry.contrast:
                if item.target is not None:
                    raise ValueError("Cannot compare unresolved target as settled")
                result.contrasts[name] = entry.contrast
            codes.update(item.names)
            item.names.update(batch.additional_names.get(name, {}))
            result.ingredients[name] = item
            result.mechanism_sources[name] = entry.source
        result.salt_conflicts.update(deepcopy(batch.salt_conflicts))
        for code, salt_proof in batch.salt_forms.items():
            spelling, parent, *_ = SALT_FORMS[code]
            salt_proof.verify_locators()
            if (
                salt_proof.code != code
                or code in result.alias_sources
                or (code in codes and parent not in batch.entries)
            ):
                raise ValueError("Conflicting salt identity")
            result.ingredients[parent].names[code] = spelling
            result.alias_sources[code] = salt_proof
        result.version = batch.version
        return result

    def with_formulas(self, batch: FormulationBatch, base_sha256: str) -> Profiles:
        if (
            (self.version, batch.version)
            not in {
                ("tw-profile/10", "tw-profile/11"),
                ("tw-profile/12", "tw-profile/13"),
                ("tw-profile/13", "tw-profile/14"),
                ("tw-profile/15", "tw-profile/16"),
                ("tw-profile/16", "tw-profile/17"),
                ("tw-profile/17", "tw-profile/18"),
                ("tw-profile/19", "tw-profile/20"),
                ("tw-profile/21", "tw-profile/22"),
                ("tw-profile/22", "tw-profile/23"),
                ("tw-profile/23", "tw-profile/24"),
                ("tw-profile/24", "tw-profile/25"),
                ("tw-profile/25", "tw-profile/26"),
                ("tw-profile/26", "tw-profile/27"),
                ("tw-profile/28", "tw-profile/29"),
                ("tw-profile/29", "tw-profile/30"),
                ("tw-profile/30", "tw-profile/31"),
                ("tw-profile/31", "tw-profile/32"),
                ("tw-profile/32", "tw-profile/33"),
                ("tw-profile/33", "tw-profile/34"),
                ("tw-profile/34", "tw-profile/35"),
                ("tw-profile/35", "tw-profile/36"),
            }
            or bool(self.formulas) != (batch.version != "tw-profile/11")
            or bool(self.variants)
            != (
                batch.version
                in {
                    "tw-profile/16",
                    "tw-profile/17",
                    "tw-profile/18",
                    "tw-profile/20",
                    "tw-profile/22",
                    "tw-profile/23",
                    "tw-profile/24",
                    "tw-profile/25",
                    "tw-profile/26",
                    "tw-profile/27",
                    "tw-profile/29",
                    "tw-profile/30",
                    "tw-profile/31",
                    "tw-profile/32",
                    "tw-profile/33",
                    "tw-profile/34",
                    "tw-profile/35",
                    "tw-profile/36",
                }
            )
            or len(self.combinations)
            != {
                "tw-profile/17": 1,
                "tw-profile/18": 2,
                "tw-profile/20": 3,
                "tw-profile/22": 4,
                "tw-profile/23": 5,
                "tw-profile/24": 6,
                "tw-profile/25": 7,
                "tw-profile/26": 8,
                "tw-profile/27": 9,
                "tw-profile/29": 10,
                "tw-profile/30": 11,
                "tw-profile/31": 12,
                "tw-profile/32": 13,
                "tw-profile/33": 14,
                "tw-profile/34": 15,
                "tw-profile/35": 16,
                "tw-profile/36": 17,
            }.get(batch.version, 0)
            or (
                self.product_checks is not None
                and not isinstance(batch, AluminumBatch)
                and bool(self.product_checks.permits.keys() & batch.permits.keys())
            )
            or bool(self.salt_conflicts.keys() & batch.permits.keys())
            or (batch.version == "tw-profile/18") != isinstance(batch, PageBatch)
            or (batch.version == "tw-profile/23") != isinstance(batch, HtmlBatch)
            or (batch.version == "tw-profile/25") != isinstance(batch, PdfBatch)
            or (batch.version == "tw-profile/26") != isinstance(batch, MultiBatch)
            or (batch.version == "tw-profile/27") != isinstance(batch, ExtractBatch)
            or (batch.version == "tw-profile/29") != isinstance(batch, CoughBatch)
            or (batch.version in ("tw-profile/33", "tw-profile/34"))
            != isinstance(batch, PreparationBatch)
            or (batch.version == "tw-profile/36") != isinstance(batch, LiquidBatch)
            or (batch.version == "tw-profile/35") != isinstance(batch, PortionBatch)
            or (batch.version == "tw-profile/32") != isinstance(batch, AluminumBatch)
            or (batch.version == "tw-profile/31") != isinstance(batch, ObservedBatch)
            or (batch.version == "tw-profile/30") != isinstance(batch, ProductNameBatch)
            or batch.base_sha256 != base_sha256
        ):
            raise ValueError("Mismatched formulation baseline")
        resolved_source: FormulationBatch | None = None
        if isinstance(batch, PortionBatch):
            resolved_source = next(
                (b for b in self.combinations if isinstance(b, ProductNameBatch)), None
            )
            if not isinstance(resolved_source, ProductNameBatch) or any(
                not isinstance(f, PackFormula)
                or not f.resolves(resolved_source.stops.get(p))
                for p, f in batch.permits.items()
            ):
                raise ValueError("Unverified previous basis mismatch")
        if batch.version == "tw-profile/24":
            prior_batch = self.combinations[-1]
            if (
                not isinstance(prior_batch, HtmlBatch)
                or not batch.permits
                or any(
                    not isinstance(item, EmbeddedFormula)
                    or not item.resolves_image(p, prior_batch.stops.get(p))
                    for p, item in batch.permits.items()
                )
            ):
                raise ValueError("Unverified image resolution")
            resolved_source = prior_batch
        if isinstance(batch, BatchWithStops) and (
            self.salt_conflicts.keys() & batch.stops.keys()
            or (
                self.product_checks
                and self.product_checks.permits.keys() & batch.stops.keys()
            )
            or any(
                isinstance(b, BatchWithStops) and b.stops.keys() & batch.stops.keys()
                for b in self.combinations
            )
        ):
            raise ValueError("Overlapping product checks")
        code_index = {
            code: name for name, item in self.ingredients.items() for code in item.names
        }
        if isinstance(batch, ExtractBatch):
            if EXTRACT_CODE in code_index or EXTRACT_NAME in self.ingredients:
                raise ValueError("Material cannot be a molecular ingredient")
            code_index[EXTRACT_CODE] = EXTRACT_NAME
        if isinstance(batch, AluminumBatch):
            if (
                not self.product_checks
                or self.product_checks.exports != batch.exports
                or ALUMINUM_NAME in self.ingredients
                or ALUMINUM_CODES.keys() & code_index.keys()
                or any(
                    not isinstance(f, AluminumFormula)
                    or not f.matches_previous(self.product_checks.permits.get(p))
                    for p, f in batch.permits.items()
                )
            ):
                raise ValueError("Unverified prior salt stop or conflicting name")
            code_index.update(dict.fromkeys(ALUMINUM_CODES, ALUMINUM_NAME))
        if isinstance(batch, PreparationBatch):
            for code in {
                f.code for f in batch.permits.values() if isinstance(f, DeclaredFormula)
            }:
                material = DECLARATIONS[code][1]
                if code in code_index or material in self.ingredients:
                    raise ValueError("Conflicting preparation code")
                code_index[code] = material
        for item in batch.permits.values():
            index = code_index
            if isinstance(item, LiquidFormula):
                local = {c: name for c, (_, name) in item.local_terms().items()}
                if (
                    local.keys() & index.keys()
                    or item.materials().keys() & self.ingredients.keys()
                    or not set(local.values())
                    <= self.ingredients.keys() | item.materials().keys()
                ):
                    raise ValueError("Conflicting liquid identity")
                index = {**index, **local}
            if isinstance(item, (ProductNameFormula, PackFormula)):
                if item.code in index or item.ingredient not in self.ingredients:
                    raise ValueError("Conflicting product-local mapping")
                index = {**index, item.code: item.ingredient}
            names = {index.get(code) for code in item.mg_by_code}
            if None in names or len(names) != len(item.mg_by_code):
                raise ValueError("Unknown or duplicate formula ingredient")
        if self.formulas:
            if any(
                prior.exports != batch.exports
                or prior.permits.keys() & batch.permits.keys()
                or (
                    isinstance(prior, BatchWithStops)
                    and prior is not resolved_source
                    and prior.stops.keys() & batch.permits.keys()
                )
                or (
                    isinstance(batch, BatchWithStops)
                    and prior.permits.keys() & batch.stops.keys()
                )
                for prior in self.formula_batches()
            ):
                raise ValueError("Conflicting formulation extension")
            if batch.version == "tw-profile/14":
                return self.model_copy(
                    update={"variants": batch, "version": batch.version}, deep=True
                )
            if batch.version in {
                "tw-profile/23",
                "tw-profile/24",
                "tw-profile/25",
                "tw-profile/26",
                "tw-profile/27",
                "tw-profile/29",
                "tw-profile/30",
                "tw-profile/31",
                "tw-profile/32",
                "tw-profile/33",
                "tw-profile/34",
                "tw-profile/35",
                "tw-profile/36",
                "tw-profile/16",
                "tw-profile/17",
                "tw-profile/18",
                "tw-profile/20",
                "tw-profile/22",
            }:
                return self.model_copy(
                    update={
                        "combinations": (*self.combinations, batch),
                        "version": batch.version,
                    },
                    deep=True,
                )
            batch = batch.model_copy(
                update={"permits": {**self.formulas.permits, **batch.permits}}
            )
        return self.model_copy(
            update={"formulas": batch, "version": batch.version}, deep=True
        )

    def check_sources(self, labels: Record) -> None:
        seen: set[str] = set()
        for drug, item in self.ingredients.items():
            if item.label in self.mechanism_sources:
                if (
                    drug != item.label
                    or item.label in labels
                    or seen.intersection(item.names)
                ):
                    raise ValueError("Unverified mechanism mapping")
                seen.update(item.names)
                continue
            ref = self.references[item.label]
            if drug not in ref.composition or seen.intersection(item.names):
                raise ValueError("Inconsistent ingredient crosswalk")
            seen.update(item.names)
        for key, reference in self.references.items():
            label = labels[key]
            if (
                label["id"] != reference.label_id
                or label["version"] != reference.version
                or label["jurisdiction"] != "US"
            ):
                raise ValueError("Unverified label version")

    def package_batches(self) -> tuple[PackageBatch | UnitBatch, ...]:
        return (self.packages, *self.unit_reviews) if self.packages else ()

    def formula_batches(self) -> tuple[FormulationBatch, ...]:
        return tuple(
            b
            for b in (self.formulas, self.variants, *self.combinations)
            if b is not None
        )

    def formula_batch(self, permit: str) -> FormulationBatch | None:
        return next(
            (b for b in self.formula_batches() if permit in b.permits),
            None,
        )

    def resolve(
        self, record: Record, portion: Literal["day", "night"] | None = None
    ) -> Record:
        result = self._resolve(record, portion)
        if (
            portion is None
            and result["mapping"] in ("ambiguous", "incomplete")
            and (
                precautions := self.precautions.get(record["permit"])
                or self.other_precautions.get(record["permit"])
            )
            and precautions.matches(record)
        ):
            result["label_precautions"] = precautions.public()
            if (table := self.prescription_tables.get(record["permit"])) and (
                comparison := table.public(record, precautions)
            ):
                result["prescription_table"] = comparison
            if (
                isinstance(precautions, OtherPrecautions)
                and precautions.context_pmid
                and precautions.disposition
            ):
                (study,) = (
                    s
                    for s in self.endpoint_evidence["carisoprodol"].studies
                    if s.pmid == precautions.context_pmid
                )
                result["label_precautions"]["external_context"] = {
                    "scope": "ingredient_research_only",
                    "study": study.model_dump(mode="json"),
                    "tables": precautions.disposition.model_dump(mode="json"),
                    "limitation": "此研究區分原藥與代謝物，不能解決仿單內部差異、替代 120 人試驗或證明本產品效果。",
                }
        if (
            portion is None
            and result["mapping"] in ("ambiguous", "incomplete")
            and (flavors := self.flavor_evidence.get(record["permit"]))
            and flavors.matches(record, result)
        ):
            result["flavor_evidence"] = flavors.public(record)
        if (
            (panel := self.payment_checks.get(record["permit"]))
            and result["mapping"] in ("incomplete", "ambiguous")
            and panel.matches(record, result)
        ):
            result["panel_comparison"] = panel.model_dump(mode="json")
        return result

    def _resolve(
        self, record: Record, portion: Literal["day", "night"] | None = None
    ) -> Record:
        edges = record["edges"]
        components = []
        crosswalk = {
            code: (normalize(spelling), ingredient)
            for ingredient, item in self.ingredients.items()
            for code, spelling in item.names.items()
        }
        if record["permit"] != YCOLE:
            crosswalk.pop("0820000620", None)
        if record["permit"] != SUPERMON:
            for scoped_names in CAPSULE_NAMES.values():
                for scoped_code in scoped_names:
                    crosswalk.pop(scoped_code, None)
        batch = self.formula_batch(record["permit"])
        # A botanical material is identified only for evidence-bound permits.
        if isinstance(batch, ExtractBatch):
            crosswalk[EXTRACT_CODE] = (normalize(EXTRACT_NAME), EXTRACT_NAME)
        formula = batch.permits[record["permit"]] if batch else None
        conflict = None
        if batch and formula:
            # The formulation evidence remains independent from single-tablet amounts.
            conflict = (
                formula.conflict(record)
                if record.get("formula_exports") in batch.exports
                else "source_version"
            )
        strength = None
        if self.strengths:
            strength = self.strengths.permits.get(record["permit"])
            if strength:
                conflict = conflict or (
                    strength.mismatch(record)
                    if record.get("formula_exports") in self.strengths.exports
                    else "source_version"
                )
            else:
                crosswalk.pop("9200081910", None)
        unit = self.units.get(record["permit"])
        if self.units:
            for drug, code in (
                ("rivaroxaban", "9200099500"),
                ("itraconazole", "0812203500"),
                ("voriconazole", "0812204300"),
            ):
                if not unit or drug != unit.ingredient:
                    crosswalk.pop(code, None)
            if unit:
                conflict = conflict or (
                    unit.mismatch(record)
                    if self.strengths
                    and record.get("formula_exports") in self.strengths.exports
                    else "source_version"
                )
        check = None
        if self.product_checks and record["permit"] in self.product_checks.permits:
            conflict = conflict or self.product_checks.conflict(record)
            if not conflict:
                check = deepcopy(self.product_checks.permits[record["permit"]])
                if isinstance(formula, AluminumFormula):
                    if not formula.matches_previous(check):
                        conflict = "prior_check"
                else:
                    conflict = check.get("stop")
        prep = self.preparations.get(record["permit"])
        if prep:
            if check and conflict == "equivalent_mass" and prep.matches(record):
                conflict = prep.stop
                if not conflict:
                    for code, part in prep.parts.items():
                        if part.ingredient:
                            crosswalk[code] = (
                                normalize(part.registered_name),
                                part.ingredient,
                            )
            else:
                conflict = conflict if not check else "preparation_version"
                prep = None
        pack = self.pack_checks.get(record["permit"])
        if pack:
            if check and conflict == "mechanism" and pack.matches(record):
                conflict = pack.stop
            else:
                conflict = conflict if not check else "pack_version"
                pack = None
        if not pack or record["permit"] != GRANULE:
            crosswalk.pop(ACID_CODE, None)
        if isinstance(formula, AluminumFormula) and not conflict:
            crosswalk[formula.code] = (
                normalize(ALUMINUM_CODES[formula.code]),
                ALUMINUM_NAME,
            )
        if isinstance(formula, LiquidFormula) and not conflict:
            crosswalk.update(
                {
                    c: (normalize(term), name)
                    for c, (term, name) in formula.local_terms().items()
                }
            )
        if isinstance(formula, DeclaredFormula) and not conflict:
            spelling, material = DECLARATIONS[formula.code]
            crosswalk[formula.code] = (normalize(spelling), material)
        if isinstance(formula, (ProductNameFormula, PackFormula)) and not conflict:
            crosswalk[formula.code] = (
                normalize(formula.registered),
                formula.ingredient,
            )
        review = self.reviews.permits.get(record["permit"]) if self.reviews else None
        if review and self.reviews:
            if not review.matches(record, self.reviews.exports):
                conflict = "review_version"
                review = None
            elif review.shells:
                if not check or check.get("stop") != "role":
                    conflict = "prior_check"
                    review = None
                else:
                    conflict = review.stop
            elif review.dl_hcl and not conflict:
                crosswalk[DL_CODE] = (normalize(DL_TERM), DL_NAME)
                conflict = review.stop
            else:
                conflict = conflict or review.stop
        for edge in edges:
            if edge["source"] != 43:
                continue
            attrs = edge["attributes"]
            code = attrs["成分代碼"]
            name = normalize(attrs["成分名稱"])
            match = crosswalk.get(code)
            if not code or not name:
                status = "missing_identifier"
            elif not match:
                status = "uncurated_code"
            elif match[0] != name:
                status = "name_mismatch"
            else:
                status = "matched"
            components.append(
                {
                    "row": edge["row"],
                    "raw": attrs,
                    "ingredient": match[1] if match and status == "matched" else None,
                    "mapping_status": status,
                }
            )
        known = sorted({x["ingredient"] for x in components if x["ingredient"]})
        variant = isinstance(formula, VariantFormula) or (
            isinstance(
                formula, (PrintedFormula, MultiFormula, ExtractFormula, LiquidFormula)
            )
            and bool(formula.marks)
        )
        discrepancy = self.salt_conflicts.get(record["permit"])
        mismatch = None
        if discrepancy:
            mismatch = (
                discrepancy.conflict(record)
                if self.formulas
                and record.get("formula_exports") in self.formulas.exports
                else "source_version"
            )
            conflict = mismatch or "salt_conflict"
        if record["edges_truncated"]:
            reason = "truncated"
        elif not components or not known:
            reason = "unknown"
        elif any(not x["ingredient"] for x in components):
            reason = "incomplete"
        elif (
            conflict
            or (len(components) != len(known) and not variant)
            or (formula and len(known) != len(formula.mg_by_code))
            or (
                len(known) > 4
                and not formula
                and not (review and review.dl_hcl and not review.stop)
            )
        ):
            reason = "ambiguous"
        else:
            reason = "mapped"
        forms = sorted(
            {
                e["attributes"]["劑型"]
                for e in edges
                if e["source"] in (36, 37) and e["attributes"].get("劑型")
            }
        )
        routes = [
            f
            for f in record["facts"]
            if f["kind"] == "route" and f["origin"] == "label"
        ]
        route = (
            routes[0]["concept"]
            if len(routes) == 1
            and routes[0]["assertion"] == "affirmed"
            and not record["facts_truncated"]
            else None
        )
        result: Record = {
            "permit": record["permit"],
            "mapping": reason,
            "components": components,
            "tw_forms": forms,
            "tw_route_candidate": route,
            "taiwan_candidates": record["facts"],
            "facts_truncated": record["facts_truncated"],
            "lifecycle": [
                e for e in edges if e["source"] in (34, 36, 37, 104, 105, 106)
            ],
            "insert_links": [e for e in edges if e["source"] == 39],
            "mechanisms": {},
            "us_references": {},
            "interaction_queries": [],
        }
        if mix := self.mixtures.get(record["permit"]):
            if isinstance(mix, (TannatePanels, HistoricalSalt)):
                if (
                    not check
                    or conflict != mix.prior_reason
                    or check["stop"] != mix.prior_reason
                    or check["latest"]["document_sha256"]
                    != mix.documents[0].document_sha256
                ):
                    result["formulation_stop"] = conflict or "prior_product_mismatch"
                    return result
                result["prior_product_check"] = _public_check(check)
                check = None
                conflict = None
            if (
                conflict
                or not self.product_checks
                or record.get("formula_exports") not in self.product_checks.exports
                or not mix.matches(record, components)
            ):
                if reason == "mapped":
                    result["mapping"] = "ambiguous"
                result["formulation_stop"] = conflict or "mixture_version"
                return result
            if isinstance(mix, (PrintingSet, SharedPanels)):
                if mix.prior_stop:
                    previous = next(
                        (
                            b.stops[record["permit"]]
                            for b in self.combinations
                            if isinstance(b, BatchWithStops)
                            and record["permit"] in b.stops
                            and record["formula_exports"] in b.exports
                        ),
                        None,
                    )
                    if (
                        not isinstance(previous, (MultiStop, PdfStop))
                        or previous.reason != mix.prior_stop
                        or previous.conflict(record)
                        or [
                            (d.url, d.document_sha256)
                            for d in (
                                previous.documents
                                if isinstance(previous, MultiStop)
                                else (previous,)
                            )
                        ]
                        != [
                            (d.url, d.document_sha256)
                            for d in mix.documents
                            if d.role == "insert"
                        ]
                    ):
                        result["mapping"] = "ambiguous"
                        result["formulation_stop"] = "prior_printing_mismatch"
                        return result
                    result["prior_printing_stop"] = previous.model_dump(mode="json")
                if isinstance(mix, PrintingSet) and mix.flavors:
                    result["variant_rows"] = {
                        mark: [
                            c["row"] for c in components if c["raw"]["處方標示"] == mark
                        ]
                        for mark in sorted({c["raw"]["處方標示"] for c in components})
                    }
            result["mixture_check"] = mix.model_dump(mode="json")
            if isinstance(mix, NestedExtract):
                result["mixture_check"]["conversion_stop"] = (
                    mix.stop or "nonadditive_columns"
                )
            if mix.stop:
                result["mapping"] = (
                    "ambiguous"
                    if isinstance(mix, (PrintingSet, SharedPanels)) and mix.prior_stop
                    else "incomplete"
                )
                result["formulation_stop"] = mix.stop
                return result
            result["materials"] = mix.materials()
            names = {m["code"]: name for name, m in result["materials"].items()}
            for c in components:
                if c["raw"]["成分代碼"] in names:
                    c.update(
                        mapping_status="matched", ingredient=names[c["raw"]["成分代碼"]]
                    )
            variant = True
            result["mapping"] = reason = "mapped"
        if plant := self.botanicals.get(record["permit"]):
            if (
                conflict
                or not self.product_checks
                or record.get("formula_exports") not in self.product_checks.exports
                or not plant.matches(record, components)
            ):
                if reason == "mapped":
                    result["mapping"] = "ambiguous"
                result["formulation_stop"] = conflict or "botanical_version"
                return result
            result["botanical_check"] = {
                **plant.model_dump(mode="json"),
                "nonadditive_codes": plant.discrepancies(),
                "conversion_stop": "nonadditive_columns",
            }
            result["materials"] = plant.materials()
            for c in components:
                if powder := plant.powders.get(c["raw"]["成分代碼"]):
                    c.update(mapping_status="matched", ingredient=powder.name.lower())
            variant = True
            result["mapping"] = reason = "mapped"
        if panel := self.compositions.get(record["permit"]):
            if (
                conflict
                or not self.product_checks
                or record.get("formula_exports") not in self.product_checks.exports
                or not panel.matches(record, components)
            ):
                if reason == "mapped":
                    result["mapping"] = "ambiguous"
                result["formulation_stop"] = conflict or "composition_version"
                return result
            result["composition_check"] = panel.model_dump(mode="json")
            if panel.stop:
                result["mapping"] = "incomplete"
                result["formulation_stop"] = panel.stop
                return result
            for c in components:
                if c["raw"]["成分代碼"] in panel.shell_by_code:
                    c.update(mapping_status="shell_excipient", ingredient=None)
            known = sorted({c["ingredient"] for c in components if c["ingredient"]})
            result["mapping"] = reason = "mapped"
        if review:
            result["product_review"] = review.model_dump(
                mode="json", exclude_unset=True
            )
        if block := self.unit_stops.get(record["permit"]):
            result["mapping"] = "unknown"
            if (
                self.strengths
                and record.get("formula_exports") in self.strengths.exports
                and block.matches(record)
            ):
                result["unit_stop"] = block.public_record()
                result["formulation_stop"] = block.reason
            else:
                result["formulation_stop"] = "source_version"
            return result
        if unit and reason == "mapped":
            result[
                "solution_unit"
                if isinstance(unit, SolutionUnit)
                else "vial_unit"
                if unit.basis == "vial"
                else "oral_unit"
            ] = unit.model_dump(mode="json")
        if strength and reason == "mapped":
            result["tablet_strength"] = {
                "basis": "per_tablet",
                "salt": "Edoxaban Tosilate",
                "active_entity": "edoxaban",
                **strength.model_dump(mode="json"),
            }
        if discrepancy and not mismatch:
            result["salt_conflict"] = discrepancy.model_dump(mode="json")
        if prep:
            result["preparation_check"] = prep.model_dump(mode="json")
        if pack:
            result["pack_check"] = pack.model_dump(mode="json")
        if check:
            result[
                "prior_product_check"
                if pack
                or prep
                or isinstance(formula, AluminumFormula)
                or (review and review.shells)
                else "product_check"
            ] = _public_check(check)
        if not formula and conflict:
            result["formulation_stop"] = conflict
        if formula:
            if reason == "mapped":
                result["formulation"] = formula.model_dump(mode="json")
                if variant:
                    result["variant_rows"] = {
                        mark: [
                            x["row"] for x in components if x["raw"]["處方標示"] == mark
                        ]
                        for mark in result["formulation"]["marks"]
                    }
            else:
                result["formulation_stop"] = conflict or reason
        if not formula and reason in ("ambiguous", "incomplete"):
            for prior in self.combinations:
                if reason == "incomplete" and not isinstance(
                    prior,
                    (ExtractBatch, ProductNameBatch, PreparationBatch, LiquidBatch),
                ):
                    continue
                if isinstance(prior, BatchWithStops) and (
                    stop := prior.stops.get(record["permit"])
                ):
                    if record.get("formula_exports") not in prior.exports:
                        result["formulation_stop"] = "source_version"
                    elif mismatch := stop.conflict(record):
                        result["formulation_stop"] = mismatch
                    else:
                        result["formulation_stop"] = stop.reason
                        result["page_stop"] = stop.model_dump(mode="json")
        for component in components:
            evidence = self.alias_sources.get(component["raw"]["成分代碼"])
            if component["ingredient"] and evidence:
                component["form_evidence"] = evidence.model_dump(mode="json")
        units = next(
            (b for b in self.combinations if isinstance(b, PortionBatch)), None
        )
        timed = units.portions.get(record["permit"]) if units else None
        if portion is not None and (not timed or portion not in ("day", "night")):
            raise ValueError("No day/night evidence for permit")
        basis_check = self.basis_checks.get(record["permit"])
        if isinstance(basis_check, GramPanel):
            if not basis_check.matches(record, result):
                if result["mapping"] == "mapped":
                    result["mapping"] = "ambiguous"
                    result["formulation_stop"] = "basis_mismatch"
                return result
            result["basis_check"] = basis_check.model_dump(mode="json")
            result["prior_page_stop"] = result.pop("page_stop")
            result.pop("formulation_stop")
            result["mapping"] = reason = "mapped"
            variant = True
        if units and timed:
            changed = (
                timed.conflict(record)
                if record.get("formula_exports") in units.exports
                else "source_version"
            )
            if changed:
                if result["mapping"] == "mapped":
                    result["mapping"] = "ambiguous"
                result.pop("page_stop", None)
                result["formulation_stop"] = changed
                return result
            if result["mapping"] == "mapped":
                raise ValueError("A timed label must not be pooled")
            if isinstance(basis_check, TabletPanel):
                rebound = basis_check.bind(record, result, timed)
                if rebound is None:
                    result["formulation_stop"] = "column_version"
                    return result
                timed = rebound
                result["basis_check"] = basis_check.model_dump(mode="json")
            if columns_check := self.column_checks.get(record["permit"]):
                if not columns_check.matches(record):
                    result["formulation_stop"] = "column_version"
                    return result
                result["column_evidence"] = columns_check.describe(timed)
            result["timed_label"] = {
                **timed.model_dump(mode="json"),
                "key_type": "ingredient_code" if timed.prior_sha256 else "label_name",
                "selectable": bool(timed.select(result, "day")),
            }
            if portion is not None and (selected := timed.select(result, portion)):
                result.pop("page_stop")
                result.pop("formulation_stop")
                result.update(
                    permit_mapping=reason,
                    mapping="mapped",
                    portion=portion,
                    components=selected,
                )
                reason = "mapped"
                known = sorted(c["ingredient"] for c in selected)
                variant = True
            elif not result.get("formulation_stop"):
                result["formulation_stop"] = "unresolved_day_night"
            if isinstance(basis_check, TabletPanel) and "page_stop" in result:
                result["prior_page_stop"] = result.pop("page_stop")
        if self.maleate and (salt_panel := self.maleate.products.get(record["permit"])):
            if not salt_panel.matches(record, result):
                if result["mapping"] == "mapped":
                    result["mapping"] = "ambiguous"
                    result["formulation_stop"] = "maleate_mismatch"
                return result
            for previous_package in self.package_batches():
                if old_panel := previous_package.permits.get(record["permit"]):
                    if (
                        not self.packages
                        or old_panel.stop != salt_panel.prior_stop
                        or not old_panel.matches(record, result, self.packages.exports)
                    ):
                        result["formulation_stop"] = "package_evidence_mismatch"
                        return result
                    result["prior_package_review"] = old_panel.model_dump(
                        mode="json", exclude_unset=True
                    )
            if (
                not salt_panel.stop
                and len(salt_panel.documents) > 1
                and "prior_package_review" not in result
            ):
                result["formulation_stop"] = "package_evidence_mismatch"
                return result
            result["maleate_check"] = {
                **self.maleate.model_dump(mode="json", exclude={"products"}),
                **salt_panel.model_dump(mode="json"),
            }
            result["prior_page_stop"] = result.pop("page_stop")
            if salt_panel.stop:
                result["formulation_stop"] = salt_panel.stop
                return result
            result.pop("formulation_stop")
            result["mapping"] = reason = "mapped"
            variant = True
        elif self.packages:
            alias = self.packages.alias_check
            if record["permit"] in alias.permits and result.get("formulation_stop") in (
                "alias",
                "ingredient_name_conflict",
            ):
                result["alias_check"] = alias.model_dump(mode="json")
            package = next(
                (
                    b.permits[record["permit"]]
                    for b in self.package_batches()
                    if record["permit"] in b.permits
                ),
                None,
            )
            if package:
                if not package.matches(record, result, self.packages.exports):
                    if result["mapping"] == "mapped":
                        result["mapping"] = "ambiguous"
                    result["formulation_stop"] = "package_evidence_mismatch"
                    return result
                result["package_review"] = package.model_dump(
                    mode="json", exclude_unset=True
                )
                if package.stop:
                    result["formulation_stop"] = package.stop
                    if comparison := self.comparisons.get(record["permit"]):
                        if comparison.matches(record, result):
                            result["panel_comparison"] = comparison.model_dump(
                                mode="json"
                            )
                        return result
                    if (
                        (note := self.spellings.get(record["permit"]))
                        and note.stop
                        and note.matches(record, result)
                    ):
                        result["spelling_check"] = note.model_dump(mode="json")
                    grouped = self.grouped_prescription
                    if grouped and grouped.permit == record["permit"]:
                        if not grouped.matches(record, result):
                            return result
                        result["grouped_prescription"] = grouped.model_dump(mode="json")
                        result["prior_package_review"] = result.pop("package_review")
                    else:
                        capsule = self.capsule_variants.get(record["permit"])
                        if not capsule or not capsule.matches(record, result):
                            return result
                        result["prior_package_review"] = result.pop("package_review")
                        result["capsule_variants"] = capsule.model_dump(mode="json")
                        result["variant_rows"] = {
                            mark: [
                                c["row"]
                                for c in components
                                if c["raw"]["處方標示"] == mark
                            ]
                            for mark in sorted(
                                {c["raw"]["處方標示"] for c in components}
                            )
                        }
                if "page_stop" in result:
                    result["prior_package_stop"] = result.pop("page_stop")
                    result.pop("formulation_stop")
                if microcaps := package.microcaps:
                    result["preparation_rows"] = {
                        "microcaps"
                        if c["raw"]["含量描述"] == microcaps.description
                        else "separate_active": c["row"]
                        for c in components
                    }
                if package.shared:
                    result["variant_rows"] = {
                        mark: [
                            c["row"] for c in components if c["raw"]["處方標示"] == mark
                        ]
                        for mark in package.shared.marks
                    }
                if package.code:
                    result["materials"] = package.material()
                    for row in components:
                        if row["raw"]["成分代碼"] == package.code:
                            row.update(
                                ingredient=next(iter(result["materials"])),
                                mapping_status="matched",
                            )
                result["mapping"] = reason = "mapped"
                variant = True
        if (
            self.citrate
            and (panel_c := self.citrate.products.get(record["permit"]))
            and panel_c.matches(record, result)
        ):
            result["citrate_check"] = {
                **self.citrate.model_dump(mode="json", exclude={"products"}),
                **panel_c.model_dump(mode="json"),
            }
            if not panel_c.stop:
                # Keep the registered salt out of the mechanism and DDI query set.
                result["prior_product_review"] = result.pop("product_review")
                result.pop("formulation_stop")
                result["materials"] = {
                    "tipepidine citrate": {
                        "code": self.citrate.material_code,
                        "scope": self.citrate.scope,
                        "basis": panel_c.basis,
                        "declared_mg": panel_c.declared_mg,
                        "pure_ingredient_mg": None,
                        "product_unii": None,
                        "target": None,
                        "ddi_status": "not_assessed",
                    }
                }
                for component in components:
                    if component["raw"]["成分代碼"] == self.citrate.material_code:
                        component.update(
                            ingredient="tipepidine citrate", mapping_status="matched"
                        )
                result["mapping"] = reason = "mapped"
                variant = True
        if (
            printed_spelling := self.spellings.get(record["permit"])
        ) and printed_spelling.matches(record, result):
            result["spelling_check"] = printed_spelling.model_dump(mode="json")
            if not printed_spelling.stop:
                result["prior_page_stop"] = result.pop("page_stop")
                result.pop("formulation_stop")
                result["mapping"] = reason = "mapped"
                variant = True
        if (rx := self.prescription) and rx.permit == record["permit"]:
            if not rx.matches(record, result):
                if result["mapping"] == "mapped":
                    result["mapping"] = "ambiguous"
                    result["formulation_stop"] = "prescription_mismatch"
                return result
            result["prescription_check"] = rx.model_dump(mode="json")
            result["prior_page_stop"] = result.pop("page_stop")
            result.pop("formulation_stop")
            result["mapping"] = reason = "mapped"
            variant = True
        if (b6_panel := self.registered_salt) and record["permit"] == b6_panel.permit:
            if not b6_panel.matches(record, result):
                if result["mapping"] == "mapped":
                    result["mapping"] = "ambiguous"
                    result["formulation_stop"] = "b6_panel_mismatch"
                return result
            result["registered_salt"] = b6_panel.model_dump(mode="json")
            result["prior_page_stop"] = result.pop("page_stop")
            result.pop("formulation_stop")
            for row in components:
                if row["raw"]["成分代碼"] == b6_panel.code:
                    row.update(ingredient="pyridoxine", mapping_status="matched")
            known = sorted({row["ingredient"] for row in components})
            result["mapping"] = reason = "mapped"
            variant = True
        if imprint := self.imprints.get(record["permit"]):
            if not imprint.matches(record, result):
                if result["mapping"] == "mapped":
                    result["mapping"] = "ambiguous"
                    result["formulation_stop"] = "imprint_mismatch"
                return result
            result["permit_imprint"] = imprint.model_dump(mode="json")
            if not imprint.stop:
                result["prior_page_stop"] = result.pop("page_stop")
                result.pop("formulation_stop")
                result["mapping"] = reason = "mapped"
                variant = True
        tablet = self.repeats and self.repeats.permits.get(record["permit"])
        liquid = self.shared_liquids and self.shared_liquids.permits.get(
            record["permit"]
        )
        if common := tablet or liquid:
            if not common.matches(record, result):
                # Even a single row left after a deletion needs new evidence.
                if result["mapping"] == "mapped":
                    result["mapping"] = "ambiguous"
                if result.get("formulation_stop") in (None, "repeated_rows"):
                    result["formulation_stop"] = "repeat_evidence_mismatch"
                return result
            result["prior_repeat_stop"] = result.pop("page_stop")
            result.pop("formulation_stop")
            if liquid:
                result["shared_liquid"] = liquid.model_dump(mode="json")
                result["materials"] = liquid.materials()
                for row in components:
                    if row["raw"]["成分代碼"] == EXTRACT_CODE:
                        row.update(ingredient=EXTRACT_NAME, mapping_status="matched")
            else:
                result["shared_tablet"] = common.model_dump(mode="json")
            result["mapping"] = reason = "mapped"
            variant = True
        if reason != "mapped":
            return result
        if isinstance(formula, LiquidFormula):
            result["materials"] = formula.materials()
        for name in known:
            if name in result.get("materials", {}):
                continue
            if (
                isinstance(formula, DeclaredFormula)
                and name == DECLARATIONS[formula.code][1]
            ):
                result["materials"] = {
                    name: {
                        "code": formula.code,
                        "basis": formula.basis,
                        "scope": "registered_material_only",
                        "declared_mg": formula.mg_by_code[formula.code],
                        "pure_ingredient_mg": None,
                        "product_unii": None,
                        "reference_unii": formula.reference_unii,
                        "target": None,
                        "ddi_status": "not_assessed",
                    }
                }
                continue
            if (
                name == ALUMINUM_NAME
                and isinstance(batch, AluminumBatch)
                and isinstance(formula, AluminumFormula)
            ):
                result["materials"] = {
                    name: aluminum_material(
                        formula.code,
                        formula.basis,
                        formula.mg_by_code[formula.code],
                        batch.references,
                    )
                }
                continue
            if name == EXTRACT_NAME and isinstance(batch, ExtractBatch) and formula:
                result["materials"] = {
                    name: {
                        "code": EXTRACT_CODE,
                        "scope": "registered_extract_only",
                        "basis": formula.basis,
                        "extract_mg": formula.mg_by_code[EXTRACT_CODE],
                        "species": None,
                        "extraction_ratio": None,
                        "glycyrrhizin_mg": None,
                        "molecular_identity": None,
                        "ddi_status": "not_assessed",
                        "context_only": batch.context.model_dump(mode="json"),
                    }
                }
                continue
            item = self.ingredients[name]
            source = self.mechanism_sources.get(item.label)
            result["mechanisms"][name] = {
                **item.model_dump(exclude={"names"}),
                "section": unit.source.section
                if unit
                else source.section
                if source
                else "12.1",
            }
            if isinstance(
                source,
                ComponentRoleSource
                | BiochemicalRoleSource
                | HumanMetabolism
                | FormComparison,
            ):
                result["mechanisms"][name]["evidence_scope"] = source.source_type
            if isinstance(
                source, ExperimentalBinding | HumanMetabolism | FormComparison
            ):
                result["mechanisms"][name]["experimental_evidence"] = source.model_dump(
                    mode="json"
                )
            # Sitagliptin shares a reference label with metformin. Scope by resolved ingredient.
            if name == "metformin" and self.glucose:
                result["mechanisms"][name]["glucose_evidence"] = (
                    self.glucose.model_dump(mode="json")
                )
            if name == "acetaminophen" and self.am404:
                result["mechanisms"][name]["metabolite_evidence"] = (
                    self.am404.model_dump(mode="json")
                )
            if (
                name in {"dl-methylephedrine", "pseudoephedrine"}
                and self.isomer_evidence
            ):
                result["mechanisms"][name]["isomer_evidence"] = (
                    self.isomer_evidence.for_ingredient(name)
                )
            if identity := self.identity_evidence.get(name):
                result["mechanisms"][name]["identity_evidence"] = identity.model_dump(
                    mode="json"
                )
            if signal := self.reporting_evidence.get(name):
                result["mechanisms"][name]["reporting_evidence"] = signal.model_dump(
                    mode="json"
                )
            if regimen := self.regimen_evidence.get(name):
                result["mechanisms"][name]["regimen_evidence"] = regimen.model_dump(
                    mode="json"
                )
            if endpoint := self.endpoint_evidence.get(name):
                result["mechanisms"][name]["endpoint_evidence"] = endpoint.model_dump(
                    mode="json"
                )
            if name == "caffeine" and self.caffeine_pet:
                result["mechanisms"][name]["receptor_studies"] = (
                    self.caffeine_pet.model_dump(mode="json")
                )
            if other := self.additional_sources.get(name):
                result["mechanisms"][name]["additional_source"] = other.model_dump(
                    mode="json"
                )
            if contrast := self.contrasts.get(name):
                result["mechanisms"][name]["contrast"] = contrast.model_dump(
                    mode="json"
                )
            result["interaction_queries"].append(
                {"query": name, "sources": ["ddi-evidence"]}
            )
            if source or variant:
                continue
            ref = self.references[item.label]
            if (
                (not routes or route == ref.route)
                and not record["facts_truncated"]
                and sorted(ref.composition) == known
                and len(forms) == 1
                and forms[0] in {"膜衣錠", "錠劑", "糖衣錠"}
            ):
                result["us_references"][item.label] = {
                    **ref.model_dump(),
                    "sections": {
                        "form": "3",
                        "route": "openfda.route",
                        "indication": "1",
                        "renal": "8.6",
                        "hepatic": "8.7",
                        "pediatric": "8.4",
                    },
                }
        return result


def compare_profiles(left: Record, right: Record) -> Record:
    if left["mapping"] != "mapped" or right["mapping"] != "mapped":
        return {"status": "insufficient_mapping"}
    rows = []
    for a, x in left["mechanisms"].items():
        for b, y in right["mechanisms"].items():
            target = "unknown"
            if x["target"] and y["target"]:
                target = "same" if x["target"] == y["target"] else "different"
            rows.append(
                {
                    "left": a,
                    "right": b,
                    "same_ingredient": a == b,
                    **(
                        {"capsaicin_comparison": comparison}
                        if (comparison := compare_challenges(x, y))
                        else {}
                    ),
                    **({"shared_pet": pet} if (pet := shared_pet(x, y, a, b)) else {}),
                    "target": target,
                    "same_target_action": x["action"] == y["action"]
                    if target == "same"
                    else None,
                    "prodrug_difference": x["prodrug"] != y["prodrug"]
                    if None not in (x["prodrug"], y["prodrug"])
                    else None,
                }
            )
    materials = left.get("materials", {}).keys() | right.get("materials", {}).keys()
    return {
        **(
            {
                "materials": [
                    {
                        "name": name,
                        "same_registered_material": name in left.get("materials", {})
                        and name in right.get("materials", {}),
                        "same_molecular_composition": None,
                    }
                    for name in sorted(materials)
                ]
            }
            if materials
            else {}
        ),
        "status": "research_only",
        "components": rows,
        "therapeutic_equivalence": "not_assessed",
    }
