"""Pinned TFDA section 1.1 observations for specific per-vial presentations."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Positive = Annotated[int, Field(strict=True, gt=0)]
VialAmounts = dict[str, Positive]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Document(Strict):
    jurisdiction: Literal["TW"]
    effective_on: None
    observed_at: AwareDatetime
    url: str
    sha256: Digest


class VialDocument(Document):
    section: Literal["1.1"]


class Package(Document):
    section: Literal["p.1、2"]


class SaltDeclaration(Strict):
    ingredient: Literal["avibactam"]
    registered: Literal["Avibactam sodium"]
    registered_mg: Literal[542]
    equivalent_mg: Literal[500]
    description: Literal["( Equivalent to Avibactam) (500mg)"]


class Presentation(Strict):
    rows: dict[str, Positive]
    mg: VialAmounts


class VialEvidence(Strict):
    atc: str = Field(pattern=r"^[A-Z][0-9]{2}[A-Z]{2}[0-9]{2}$")
    rows_sha256: Digest
    document: VialDocument
    groups: Sequence[Presentation] = Field(min_length=2)

    @model_validator(mode="after")
    def unique(self) -> VialEvidence:
        keys = self.groups[0].mg.keys()
        rows = [n for group in self.groups for n in group.rows.values()]
        if (
            not keys
            or len(keys) > 4
            or any(
                group.rows.keys() != keys or group.mg.keys() != keys
                for group in self.groups
            )
            or len({tuple(sorted(group.mg.items())) for group in self.groups})
            != len(self.groups)
            or len(set(rows)) != len(rows)
        ):
            raise ValueError("Ambiguous vial evidence")
        return self


class EquivalentVial(VialEvidence):
    """A single declared presentation with two independent TFDA mass bases."""

    groups: list[Presentation] = Field(min_length=1, max_length=1)
    prior: VialDocument
    package: Package
    section_sha256: Digest
    review: Literal["unreviewed"]
    salt: SaltDeclaration
    reconstituted_mg_per_ml: dict[str, str]

    @model_validator(mode="after")
    def check_declaration(self) -> EquivalentVial:
        if (
            self.atc != "J01DF51"
            or self.groups[0].mg
            != {"aztreonam": 1500, "avibactam": self.salt.equivalent_mg}
            or self.reconstituted_mg_per_ml
            != {"aztreonam": "131.2", "avibactam": "43.7"}
            or self.prior.url != self.document.url
            or self.prior.observed_at >= self.document.observed_at
            or self.package.sha256 in {self.document.sha256, self.prior.sha256}
        ):
            raise ValueError("Inconsistent salt or vial declaration")
        return self


class VialSupplement(Strict):
    schema_id: Literal["tw-vials/2"]
    base_sha256: Digest
    permits: dict[str, EquivalentVial] = Field(min_length=1)


class SectionVial(VialEvidence):
    section_sha256: Digest


class Page(Document):
    section: Literal["p.1"]


class HydratePresentation(Presentation):
    registered_mg: Positive
    declaration: str
    package_match: Literal[True] | None


class HydrateVial(SectionVial):
    package: Page
    registered_form: Literal["MEROPENEM TRIHYDRATE"]
    active_form: Literal["anhydrous meropenem"]
    groups: list[HydratePresentation] = Field(min_length=2, max_length=2)

    @model_validator(mode="after")
    def verify_bases(self) -> HydrateVial:
        if self.atc != "J01DH02" or not self.package.url.startswith(
            "https://mcp.fda.gov.tw/insert/lablefiles/"
        ):
            raise ValueError("Invalid hydrate evidence")
        for g in self.groups:
            if (g.mg != {"meropenem": 500} and g.mg != {"meropenem": 1000}) or (
                g.registered_mg,
                g.declaration,
                g.package_match,
            ) != {
                500: (570, "(corresponding to anhydrous Meropenem....500 mg)", None),
                1000: (1140, "(corresponding to anhydrous Meropenem....1 g)", True),
            }[g.mg["meropenem"]]:
                raise ValueError("Invalid per-vial hydrate declaration")
        return self


class HydrateBatch(Strict):
    schema_id: Literal["tw-vials/4"]
    base_sha256: Digest
    permits: dict[str, HydrateVial] = Field(min_length=1)


class VialConflict(Strict):
    atc: str = Field(pattern=r"^[A-Z][0-9]{2}[A-Z]{2}[0-9]{2}$")
    rows_sha256: Digest
    ingredients: list[str] = Field(min_length=1)
    document: VialDocument | Page
    section_sha256: Digest | None = None
    package: Page | None = None
    reason: Literal[
        "unit_conflict",
        "unconfirmed_strength",
        "equivalence_conflict",
        "presentation_scope",
    ]
    detail: str = Field(min_length=1)


class VialExpansion(Strict):
    schema_id: Literal["tw-vials/3"]
    base_sha256: Digest
    permits: dict[str, SectionVial] = Field(min_length=1)
    conflicts: dict[str, VialConflict] = Field(min_length=1)


class Carton(Document):
    box_index: int = Field(ge=0, strict=True)
    section: Literal["p.2", "p.3", "p.4"]
    url: str = Field(pattern=r"^https://mcp\.fda\.gov\.tw/insert/lablefiles/")


class StructureImage(VialDocument):
    url: str = Field(pattern=r"^https://mcp\.fda\.gov\.tw/insert/imagedata/")


class PanelGroup(Presentation):
    registered_mg: VialAmounts
    export_only_rows: dict[str, Positive]
    packages: list[Carton]

    @model_validator(mode="after")
    def check_basis(self) -> PanelGroup:
        if self.registered_mg.keys() != self.mg.keys() or (
            self.export_only_rows and self.export_only_rows.keys() != self.mg.keys()
        ):
            raise ValueError("Incomplete panel")
        if self.registered_mg != self.mg:
            pairs = [
                ({"meropenem": 285}, {"meropenem": 250}),
                ({"meropenem": 570}, {"meropenem": 500}),
                (
                    {"sulbactam": 274, "ampicillin": 532},
                    {"sulbactam": 250, "ampicillin": 500},
                ),
                (
                    {"sulbactam": 547, "ampicillin": 1063},
                    {"sulbactam": 500, "ampicillin": 1000},
                ),
            ]
            if (self.registered_mg, self.mg) not in pairs:
                raise ValueError("Unconfirmed active amount")
        return self


class PanelVial(SectionVial):
    """Raw section fingerprint includes reviewed structure-image locators."""

    groups: list[PanelGroup] = Field(min_length=2)
    structure_images: list[StructureImage]

    @model_validator(mode="after")
    def check_scopes(self) -> PanelVial:
        rows = [
            n
            for g in self.groups
            for n in (*g.rows.values(), *g.export_only_rows.values())
        ]
        if len(rows) != len(set(rows)):
            raise ValueError("Repeated registration row")
        return self

    def matches(self, by_id: dict[int, Any], boxes: list[list[str]]) -> bool:
        if len(boxes) != 1 or by_id.keys() != {
            n
            for g in self.groups
            for n in (*g.rows.values(), *g.export_only_rows.values())
        }:
            return False
        for group in self.groups:
            if any(
                b.box_index >= len(boxes[0]) or boxes[0][b.box_index] != b.url
                for b in group.packages
            ):
                return False
            for key, n in group.rows.items():
                row = by_id[n]
                if "外銷" in row["處方標示"]:
                    return False
                if key in group.export_only_rows and by_id[
                    group.export_only_rows[key]
                ] != {**row, "處方標示": row["處方標示"] + "(外銷專用)"}:
                    return False
        return True


class SyringeFill(Strict):
    row: Positive
    nominal_ml: Positive
    nominal_units: Positive
    fill_ml: str
    fill_units: Positive


class Syringe(Strict):
    atc: Literal["J01CE08"]
    ingredient: Literal["benzathine penicillin g"]
    rows_sha256: Digest
    document: VialDocument
    section_sha256: Digest
    structure_images: list[StructureImage] = Field(min_length=1)
    presentations: list[SyringeFill]

    @model_validator(mode="after")
    def verify_fill(self) -> Syringe:
        if [
            (g.row, g.nominal_ml, g.nominal_units, g.fill_ml, g.fill_units)
            for g in self.presentations
        ] != [
            (9340, 1, 600000, "1.17", 620100),
            (9339, 2, 1200000, "2.34", 1240200),
            (9338, 4, 2400000, "4.67", 2475100),
        ]:
            raise ValueError("Changed syringe declaration")
        return self

    def matches(self, by_id: dict[int, Any], terms: dict[str, list[str]]) -> bool:
        if by_id.keys() != {g.row for g in self.presentations}:
            return False
        for g in self.presentations:
            row = by_id[g.row]
            if (
                terms.get(row["成分代碼"]) != [row["成分名稱"], self.ingredient]
                or row["含量單位"] != "LF(UNITS)"
                or row["處方標示"] != f"每支針筒內含{g.nominal_units:,}單位"
                or Decimal(row["含量"]) != g.fill_units
            ):
                return False
        return True


class PanelBatch(Strict):
    schema_id: Literal["tw-vials/5"]
    base_sha256: Digest
    permits: dict[str, PanelVial] = Field(min_length=1)
    syringes: dict[str, Syringe] = Field(min_length=1)
    conflicts: dict[str, VialConflict] = Field(min_length=1)


class VialCatalog(Strict):
    schema_id: Literal[
        "tw-vials/1", "tw-vials/2", "tw-vials/3", "tw-vials/4", "tw-vials/5"
    ]
    conflicts: dict[str, VialConflict] = Field(default_factory=dict)
    syringes: dict[str, Syringe] = Field(default_factory=dict)
    exports: dict[str, Digest]
    permits: dict[
        str, VialEvidence | EquivalentVial | SectionVial | HydrateVial | PanelVial
    ] = Field(min_length=1)

    @model_validator(mode="after")
    def locators(self) -> VialCatalog:
        if {p for p, v in self.permits.items() if isinstance(v, HydrateVial)} != (
            {"衛部藥輸字第026737號"}
            if self.schema_id in ("tw-vials/4", "tw-vials/5")
            else set()
        ):
            raise ValueError("Check hydrate permit")
        if self.syringes.keys() != (
            {"衛部藥輸字第026966號"} if self.schema_id == "tw-vials/5" else set()
        ) or self.syringes.keys() & (self.permits.keys() | self.conflicts.keys()):
            raise ValueError("Check syringe permit")
        extra = {p for p, v in self.permits.items() if isinstance(v, EquivalentVial)}
        if extra != (
            {"衛部藥輸字第029036號"} if self.schema_id != "tw-vials/1" else set()
        ):
            raise ValueError("Unexpected vial supplement")
        located: dict[str, VialEvidence | Syringe] = {**self.permits, **self.syringes}
        if self.exports.keys() != {"39", "41", "43"} or any(
            not re.fullmatch(r"(?:衛[部署]|內衛)藥[製輸]字第[0-9]{6}號", permit)
            or entry.document.url != "https://mcp.fda.gov.tw/exportpdf/" + permit
            for permit, entry in located.items()
        ):
            raise ValueError("Invalid vial source")
        if self.permits.keys() & self.conflicts.keys() or bool(self.conflicts) != (
            self.schema_id in ("tw-vials/3", "tw-vials/4", "tw-vials/5")
        ):
            raise ValueError("Conflicting vial outcomes")
        for p, stop in self.conflicts.items():
            if isinstance(stop.document, Page):
                if (
                    not stop.package
                    or stop.section_sha256
                    or not stop.document.url.startswith(
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_"
                    )
                    or not stop.package.url.startswith(
                        "https://mcp.fda.gov.tw/insert/lablefiles/"
                    )
                ):
                    raise ValueError("Check vial PDF locators")
            elif (
                stop.document.url != "https://mcp.fda.gov.tw/exportpdf/" + p
                or not stop.section_sha256
                or stop.package
            ):
                raise ValueError("Check conflict section")
        return self

    def check(
        self,
        record: dict[str, Any],
        atc: str,
        wanted: VialAmounts | None,
        terms: dict[str, list[str]],
    ) -> dict[str, Any]:
        """Reconcile every row, even those of strengths the caller did not request."""
        evidence = self.permits.get(record["permit"])
        conflict = self.conflicts.get(record["permit"])
        syringe = self.syringes.get(record["permit"])
        source = evidence or conflict or syringe
        if not source:
            return {"status": "stop", "reason": "no_vial_evidence"}
        edges = record["edges"]
        links = [e["attributes"]["insert_urls"] for e in edges if e["source"] == 39]
        primary = [
            e["attributes"]["代碼"]
            for e in edges
            if e["source"] == 41 and e["attributes"]["主或次項"] == "主"
        ]
        rows = [(e["row"], e["attributes"]) for e in edges if e["source"] == 43]
        raw = json.dumps(
            rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
        by_id = dict(rows)
        if (
            record["edges_truncated"]
            or links != [[source.document.url]]
            or primary != [source.atc]
            or source.atc.casefold() != atc.casefold()
            or hashlib.sha256(raw).hexdigest() != source.rows_sha256
            or len(rows) != len(by_id)
        ):
            return {"status": "stop", "reason": "vial_source_conflict"}
        if syringe:
            if not syringe.matches(by_id, terms):
                return {"status": "stop", "reason": "syringe_source_conflict"}
            if wanted is not None:
                return {"status": "stop", "reason": "not_per_vial_mg"}
            return {
                "status": "syringe_presentations",
                "review": "unreviewed",
                **syringe.model_dump(mode="json"),
            }
        if conflict:
            if (wanted is not None and sorted(wanted) != conflict.ingredients) or (
                conflict.package
                and [
                    e["attributes"].get("box_urls") for e in edges if e["source"] == 39
                ]
                != [[conflict.package.url]]
            ):
                return {"status": "stop", "reason": "vial_source_conflict"}
            return {
                "status": "stop",
                "review": "unreviewed",
                **conflict.model_dump(mode="json", exclude_none=True),
            }
        if isinstance(evidence, PanelVial):
            if not evidence.matches(
                by_id,
                [
                    e["attributes"].get("box_urls", [])
                    for e in edges
                    if e["source"] == 39
                ],
            ):
                return {"status": "stop", "reason": "vial_source_conflict"}
        elif not evidence or by_id.keys() != {
            n for group in evidence.groups for n in group.rows.values()
        }:
            return {"status": "stop", "reason": "vial_source_conflict"}
        if isinstance(evidence, (EquivalentVial, HydrateVial)) and [
            e["attributes"].get("box_urls") for e in edges if e["source"] == 39
        ] != [[evidence.package.url]]:
            return {"status": "stop", "reason": "vial_source_conflict"}
        match = None
        for group in evidence.groups:
            for key, n in group.rows.items():
                row = by_id[n]
                registered = (
                    group.registered_mg[key]
                    if isinstance(group, PanelGroup)
                    else group.mg[key]
                )
                if isinstance(evidence, EquivalentVial):
                    salt = evidence.salt
                    is_salt = key == salt.ingredient
                    if (
                        row.get("處方標示") != ""
                        or row.get("含量描述") != (salt.description if is_salt else "")
                        or row["含量單位"] != "MG"
                        or row["成分名稱"]
                        != (salt.registered if is_salt else "AZTREONAM")
                    ):
                        return {"status": "stop", "reason": "vial_component_conflict"}
                    if is_salt:
                        registered = salt.registered_mg
                if isinstance(evidence, HydrateVial):
                    if (
                        not isinstance(group, HydratePresentation)
                        or row["成分名稱"] != evidence.registered_form
                        or row["含量描述"] != group.declaration
                        or row["含量單位"] != "MG"
                        or row["處方標示"] != "Each vial contains:"
                    ):
                        return {"status": "stop", "reason": "vial_component_conflict"}
                    registered = group.registered_mg
                factor = {"GM": 1000, "MG": 1}.get(row["含量單位"])
                if (
                    terms.get(row["成分代碼"]) != [row["成分名稱"], key]
                    or not factor
                    or not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,9})?", row["含量"])
                    or Decimal(row["含量"]) * factor != registered
                ):
                    return {"status": "stop", "reason": "vial_component_conflict"}
            if group.mg == wanted:
                match = group
        if wanted is not None and not match:
            return {"status": "stop", "reason": "no_exact_strength"}
        extra: dict[str, Any] = {}
        if isinstance(evidence, PanelVial):
            extra["structure_images"] = [
                i.model_dump(mode="json") for i in evidence.structure_images
            ]
        if isinstance(evidence, SectionVial):
            extra.update(section_sha256=evidence.section_sha256, review="unreviewed")
        if isinstance(evidence, EquivalentVial):
            extra = evidence.model_dump(
                mode="json", exclude={"document", "atc", "groups", "rows_sha256"}
            )
        if isinstance(evidence, HydrateVial):
            extra.update(
                registered_form=evidence.registered_form,
                active_form=evidence.active_form,
            )
            if match is None or (
                isinstance(match, HydratePresentation) and match.package_match
            ):
                extra["package"] = evidence.package.model_dump(mode="json")

        def amounts(g: Presentation) -> dict[str, Any]:
            result: dict[str, Any] = {"active_mg_per_vial": g.mg, "rows": g.rows}
            if isinstance(g, PanelGroup):
                result.update(
                    registered_mg_per_vial=g.registered_mg,
                    export_only_rows=g.export_only_rows,
                    packages=[b.model_dump(mode="json") for b in g.packages],
                )
            if isinstance(g, HydratePresentation):
                result.update(
                    registered_mg_per_vial=g.registered_mg,
                    package_match=g.package_match,
                    declaration=g.declaration,
                )
            return result

        if wanted is None:
            return {
                **extra,
                "status": "label_presentations",
                "review": "unreviewed",
                "document": evidence.document.model_dump(mode="json"),
                "presentations": [amounts(g) for g in evidence.groups],
            }
        assert match is not None
        return {
            **extra,
            "status": "label_strength_match",
            **amounts(match),
            "document": evidence.document.model_dump(mode="json"),
        }
