"""Explicit local crosswalk. Return source-linked comparisons and stopping conditions."""

import asyncio
import hashlib
import json
import sqlite3
from functools import lru_cache
from pathlib import Path
from typing import Any

from pharmacy_mcp.application.tw_profile import build_profile
from pharmacy_mcp.domain.models.provider import ProviderQuery, ProviderResult
from pharmacy_mcp.domain.models.response import (
    ErrorDetail,
    ResponseStatus,
    SourceReference,
)
from pharmacy_mcp.domain.models.tw_formulation import (
    AluminumBatch,
    CoughBatch,
    ExtractBatch,
    FormulationBatch,
    HtmlBatch,
    LiquidBatch,
    MultiBatch,
    ObservedBatch,
    PageBatch,
    PdfBatch,
    PortionBatch,
    PreparationBatch,
    ProductNameBatch,
    rows_digest,
)
from pharmacy_mcp.domain.models.tw_package_review import PackageBatch, UnitBatch
from pharmacy_mcp.domain.models.tw_product_review import ReviewBatch
from pharmacy_mcp.domain.models.tw_profile import (
    MechanismBatch,
    ProfileFilters,
    Profiles,
)
from pharmacy_mcp.domain.models.tw_profile_followup import material_review, review_steps
from pharmacy_mcp.domain.models.tw_profile_repeats import RepeatBatch, SharedLiquidBatch
from pharmacy_mcp.infrastructure.providers.catalog import get_provider_descriptor
from pharmacy_mcp.infrastructure.providers.ddi import (
    CONFLICT_WARNING,
    UNKNOWN_WARNING,
    case_sources,
    conflict_sources,
    kinetic_warnings,
    load_graph,
    pk_sources,
    scope_sources,
    trial_sources,
)
from pharmacy_mcp.infrastructure.providers.tw_fields import (
    FIELDS_SHA256,
    field_evidence,
    load_fields,
    package_conflict,
    registration_evidence,
)
from pharmacy_mcp.infrastructure.storage.tw_graph import profile_inputs
from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

# The first pinned batch predates the last formulation reviews. Only the
# full manifest digest authenticates the ordered names and full file hashes.
_MECHANISMS = (
    "20261214o",
    "20261214p",
    "20261214q",
    "20261214r",
    "20261214s",
    "20261214t",
    "20261214u",
    "20261214v",
    "20261214w",
    "20261214x",
    "20261214y",
    "20261214z",
    "20261214aa",
    "20261214ab",
    "20261214ac",
    "20261214ad",
    "20261214ae",
    "20261214af",
    "20261214ag",
    "20261214ah",
    "20261214ai",
    "20261214aj",
    "20261214ak",
    "20261214al",
    "20261214am",
    "20261214an",
    "20261214ao",
    "20261214ap",
    "20261214aq",
    "20261214ar",
    "20261214as",
    "20261214at",
    "20261214au",
    "20261214av",
    "20261214aw",
    "20261214ax",
    "20261214ay",
    "20261214az",
    "20261214ba",
    "20261214bb",
    "20261214bc",
    "20261214bd",
    "20261214be",
    "20261214bf",
    "20261214bg",
    "20261214bh",
    "20261214bi",
    "20261214bj",
    "20261214bk",
)
_MECHANISM_ROOT = "ff037b906f1856b3a07619254a7eeb4c2b28241b65cbf6bbf85b629fd71cd87b"


def _pinned_mechanisms() -> dict[str, bytes]:
    batches = {}
    manifest = hashlib.sha256()
    for key in _MECHANISMS:
        raw = read_batch(f"tw_profile_mechanisms_{key}.json")
        manifest.update(key.encode("ascii") + b"\0" + hashlib.sha256(raw).digest())
        batches[key] = raw
    if manifest.hexdigest() != _MECHANISM_ROOT:
        raise ValueError("Changed mechanism source set")
    return batches


@lru_cache(maxsize=4)
def load_profiles(through: str | None = None) -> tuple[Profiles, str]:
    """Pin the immutable baseline and the separately versioned mechanism addendum."""
    base = read_batch("tw_profiles.json")
    book = Profiles.model_validate_json(base)
    digest = hashlib.sha256(base)
    batches = (
        "20261213",
        "20261214",
        "20261214b",
        "20261214c",
        "20261214d",
        "20261214e",
        "20261214f",
        "20261214g",
        "20261214h",
        "20261214-formulas",
        "20261214i",
        "20261214b-formulas",
        "20261214c-formulas",
        "20261214j",
        "20261214d-formulas",
        "20261214e-formulas",
        "20261214f-formulas",
        "20261214k",
        "20261214g-formulas",
        "20261214l",
        "20261214h-formulas",
        "20261214i-formulas",
        "20261214j-formulas",
        "20261214k-formulas",
        "20261214l-formulas",
        "20261214m-formulas",
        "20261214m",
        "20261214n-formulas",
        "20261214o-formulas",
        "20261214p-formulas",
        "20261214q-formulas",
        "20261214r-formulas",
        "20261214s-formulas",
        "20261214t-formulas",
        "20261214u-formulas",
        "20261214n",
        "20261214-repeats",
        "20261214o",
        "20261214b-repeats",
        "20261214v-formulas",
        "20261214w-formulas",
        "20261214x-formulas",
        "20261214y-formulas",
        "20261214z-formulas",
        "20261214aa-formulas",
        *(k for k in _MECHANISMS if k != "20261214o"),
    )
    if through is not None and through not in batches:
        raise ValueError("Unknown profile batch")
    pinned: dict[str, bytes] = {}
    for key in batches:
        date = key.removesuffix("-formulas")
        if key == "20261214-repeats":
            raw = read_batch("tw_profile_repeats_20261214.json")
            repeats = RepeatBatch.model_validate_json(raw)
            if (
                book.version != "tw-profile/37"
                or repeats.base_sha256 != digest.hexdigest()
                or hashlib.sha256(raw).hexdigest()
                != "d4bd2e364e2038bdc6772caa919f24aa8e5f41396f9e32961f7f861dff27be5c"
            ):
                raise ValueError("Changed repeat evidence or baseline")
            book = book.model_copy(
                update={"repeats": repeats, "version": repeats.version}
            )
        elif key == "20261214b-repeats":
            raw = read_batch("tw_profile_repeats_20261214b.json")
            liquids = SharedLiquidBatch.model_validate_json(raw)
            if (
                book.version != "tw-profile/39"
                or liquids.base_sha256 != digest.hexdigest()
                or hashlib.sha256(raw).hexdigest()
                != "c7d9b7d798466958655a6b5bb8731a7ac2a978a1ff9abd67b4b95192ef346cb8"
            ):
                raise ValueError("Changed shared liquid evidence or baseline")
            book = book.model_copy(
                update={"shared_liquids": liquids, "version": liquids.version}
            )
        elif key == "20261214v-formulas":
            raw = read_batch("tw_profile_formulations_20261214v.json")
            reviews = ReviewBatch.model_validate_json(raw)
            if (
                book.version != "tw-profile/40"
                or not book.strengths
                or reviews.exports != book.strengths.exports
                or reviews.base_sha256 != digest.hexdigest()
                or hashlib.sha256(raw).hexdigest()
                != "70d8ad358920c5d04d2add951aa8e0f52b5666dbc90a8b4a495ae3d7e1f14f9c"
            ):
                raise ValueError("Changed product reviews or baseline")
            book = book.model_copy(
                update={"reviews": reviews, "version": reviews.version}
            )
        elif key == "20261214w-formulas":
            raw = read_batch("tw_profile_formulations_20261214w.json")
            packages = PackageBatch.model_validate_json(raw)
            if (
                book.version != "tw-profile/41"
                or not book.strengths
                or packages.exports != book.strengths.exports
                or packages.base_sha256 != digest.hexdigest()
                or hashlib.sha256(raw).hexdigest()
                != "23bba6c2c950200dc087a3e9869aacc2f680c8abfa39cecbdb8888b15dd7eea8"
            ):
                raise ValueError("Changed package observations or baseline")
            book = book.model_copy(
                update={"packages": packages, "version": packages.version}
            )
        elif key in {
            "20261214x-formulas",
            "20261214y-formulas",
            "20261214z-formulas",
            "20261214aa-formulas",
        }:
            number, fingerprint = {
                "20261214x": (
                    43,
                    "3614a4039b59336daded38124d283b0f27def72aaa9f24e9c87e53732c0e49e7",
                ),
                "20261214aa": (
                    46,
                    "ad09f4898936a036e76a7aa18b3b2155fbc9211d642011359c457d0736e4c028",
                ),
                "20261214z": (
                    45,
                    "de8a689acc4050c61bb0b8f11d682ffac694180b4a615b6917ae5cf6eaf99aab",
                ),
                "20261214y": (
                    44,
                    "3a2caddf90b9aea782fe33e2f0cb608810c47b6c187116834225d7956d4f6a91",
                ),
            }[date]
            raw = read_batch(f"tw_profile_formulations_{date}.json")
            units = UnitBatch.model_validate_json(raw)
            if (
                book.version != f"tw-profile/{number - 1}"
                or units.version != f"tw-profile/{number}"
                or not book.packages
                or units.exports != book.packages.exports
                or any(
                    not units.permits.keys().isdisjoint(batch.permits)
                    for batch in book.package_batches()
                )
                or any(
                    (
                        item.code is not None
                        and (
                            number != 46
                            or item.code != "2824000210"
                            or item.basis != "six_tablets_per_day"
                        )
                    )
                    or not (item.stop or item.basis_boxes)
                    for item in units.permits.values()
                )
                or units.base_sha256 != digest.hexdigest()
                or hashlib.sha256(raw).hexdigest() != fingerprint
            ):
                raise ValueError("Changed unit observations or baseline")
            book = book.model_copy(
                update={
                    "unit_reviews": (*book.unit_reviews, units),
                    "version": units.version,
                }
            )
        elif date != key:
            raw = read_batch(f"tw_profile_formulations_{date}.json")
            models: dict[str, type[FormulationBatch]] = {
                "20261214f-formulas": PageBatch,
                "20261214i-formulas": HtmlBatch,
                "20261214k-formulas": PdfBatch,
                "20261214l-formulas": MultiBatch,
                "20261214m-formulas": ExtractBatch,
                "20261214n-formulas": CoughBatch,
                "20261214o-formulas": ProductNameBatch,
                "20261214p-formulas": ObservedBatch,
                "20261214q-formulas": AluminumBatch,
                "20261214r-formulas": PreparationBatch,
                "20261214s-formulas": PreparationBatch,
                "20261214t-formulas": PortionBatch,
                "20261214u-formulas": LiquidBatch,
            }
            model = models.get(key, FormulationBatch)
            book = book.with_formulas(
                model.model_validate_json(raw), digest.hexdigest()
            )
        else:
            if key in _MECHANISMS:
                if not pinned:
                    pinned = _pinned_mechanisms()
                raw = pinned[key]
            else:
                raw = read_batch(f"tw_profile_mechanisms_{date}.json")
            book = book.extend(
                MechanismBatch.model_validate_json(raw), digest.hexdigest()
            )
        digest.update(raw)
        if through == key:
            break
    book.check_sources(load_graph().reports["labels"])
    return book, digest.hexdigest()


AZOLE_HISTORY_SHA256 = (
    "731867f6f075bf4d8df571940e3313c897bb2f3b6fe8e4a94c9bd748625232e3"
)


def unit_history(
    snapshot: str, permit: str, stop: dict[str, Any]
) -> dict[str, Any] | None:
    """Supplement stopped cases only on their bound source snapshot."""
    raw = read_batch("tw_azole_history_20261214.json")
    if hashlib.sha256(raw).hexdigest() != AZOLE_HISTORY_SHA256:
        raise ValueError("Changed azole history")
    history = json.loads(raw)
    if snapshot != history["snapshot"] or permit not in history["permits"]:
        return None
    row = history["permits"][permit]
    if rows_digest([stop]) != row["stop_sha256"]:
        raise ValueError("Changed azole stop")
    return {
        **{k: v for k, v in history.items() if k != "permits"},
        "sha256": AZOLE_HISTORY_SHA256,
        "permit": permit,
        **row,
    }


class TaiwanProfileProvider:
    descriptor = get_provider_descriptor("tw-profile")

    def __init__(self, path: Path):
        self.path = path

    async def query(self, request: ProviderQuery) -> ProviderResult:
        try:
            return await asyncio.to_thread(self._read, request)
        except (KeyError, ValueError, OSError, sqlite3.DatabaseError):
            return ProviderResult(
                provider_id=self.descriptor.id,
                status=ResponseStatus.ERROR,
                data=None,
                errors=[
                    ErrorDetail(
                        provider=self.descriptor.id,
                        code="invalid_profile",
                        message="Check permits, portion selectors, interactor, evidence versions and tw-graph/2 snapshot.",
                    )
                ],
            )

    def _read(self, request: ProviderQuery) -> ProviderResult:
        filters = ProfileFilters.model_validate(request.context)
        permits = [request.text.strip()]
        if (
            not permits[0]
            or (filters.compare_portion and not filters.compare_permit)
            or (
                permits[0] == filters.compare_permit
                and {filters.portion, filters.compare_portion} != {"day", "night"}
            )
        ):
            raise ValueError("Invalid permits")
        if filters.compare_permit:
            permits.append(filters.compare_permit)
        info, records = profile_inputs(self.path, permits)
        profiles, profile_hash = load_profiles()
        graph = load_graph()
        data = build_profile(records, profiles, graph, filters, request.limit)
        data.update(
            snapshot=info["snapshot"],
            indexed_at=info["indexed_at"],
            mapping_source=profiles.mapping_source,
            profile_sha256=profile_hash,
            profile_observed=profiles.observed,
        )
        warnings = [
            "僅供研究。美國、歐盟與日本成分機制資料不代表整份產品標示，須核對版本、組成及途徑，不能代替台灣標示。台灣途徑候選尚未覆核，不能推定可換藥、調整劑量或判定安全。",
            "未獨立覆核。回收批號、供應公告與註銷不同，不能由單一事件認定停產。",
        ]
        if retained := [s["id"] for s in info["sources"] if "retained_from" in s]:
            data["retained_exports"] = retained
            warnings.append(f"TFDA {retained} 沿用舊快照，不能據此確認最新狀態。")
        sources: dict[tuple[str, str], SourceReference] = {}

        def cite(title: str, url: str, version: str) -> None:
            sources[url, version] = SourceReference(
                provider=self.descriptor.id, title=title, uri=url, version=version
            )

        for s in [*info["sources"], profiles.mapping_source]:
            if s["id"] in {34, 36, 37, 39, 43, 104, 105, 106}:
                cite(f"TFDA export {s['id']}", s["url"], s["sha256"])
        catalog = load_fields(info)
        if catalog is not None:
            data["source_dates"] = {
                "scope": "snapshot_exports_only",
                "schema": catalog["schema"],
                "sha256": FIELDS_SHA256,
                "exports": [
                    {
                        "id": item["id"],
                        "xml_declared_update": item["xml_declared_update"],
                        "csv_retrieved_at": item["csv_retrieved_at"],
                        "xml_observed_at": item["xml"]["observed_at"],
                    }
                    for item in catalog["exports"]
                ],
                "limitation": "XML 表頭更新日期僅適用於該檔。下載、建索引及個別事實生效日期各自獨立。不同格式來自同一資料集。",
            }
            for export in catalog["exports"]:
                for fmt in ("xml", "json"):
                    if receipt := export.get(fmt):
                        cite(
                            f"TFDA {export['id']} · {fmt.upper()}",
                            receipt["url"],
                            receipt["sha256"],
                        )
        else:
            data["source_dates"] = {
                "scope": "unverified",
                "limitation": "未核對這組檔案的 XML 日期與缺欄證據，不可套用別版資料。",
            }
        by_permit = {r["permit"]: r for r in records}
        for p in data["products"]:
            if catalog is not None and (
                plan := review_steps(by_permit[p["permit"]], p)
            ):
                p["follow_up"] = plan
                if package_check := package_conflict(
                    info["snapshot"], p, by_permit[p["permit"]]
                ):
                    p["package_conflict"] = package_check
                    warnings.append(p["permit"] + " " + package_check["limitation"])
                    for doc in package_check["documents"]:
                        cite(
                            p["permit"] + " · " + doc["kind"] + " p.1",
                            doc["url"],
                            doc["sha256"],
                        )
            if catalog is not None and (
                registry := registration_evidence(
                    info["snapshot"], by_permit[p["permit"]]
                )
            ):
                p["registration_evidence"] = registry
                warnings.append(p["permit"] + " " + registry["limitation"])
            if catalog is not None and (
                fields := field_evidence(catalog, p, by_permit[p["permit"]])
            ):
                p["missing_field_evidence"] = fields
                for document in fields["history"]:
                    cite(
                        p["permit"] + " · 歷史仿單 · " + document["locator"],
                        document["url"],
                        document["observations"][0]["sha256"],
                    )
                warnings.append(
                    p["permit"] + " " + fields["finding"] + fields["limitation"]
                )
            if blocked := p.get("unit_stop"):
                warnings.append(blocked["observation"] + blocked["next_step"])
                if history := unit_history(info["snapshot"], p["permit"], blocked):
                    p["unit_history"] = history
                    warnings.append(history["limitation"])
                    for document in [*history["documents"], history["package_panel"]]:
                        printed = document.get("printed_permits", [])
                        title = p["permit"] + " · " + document["locator"]
                        if printed and p["permit"] not in printed:
                            title += " · 異證 " + ", ".join(printed)
                        for capture in document["observations"]:
                            cite(
                                title + " · " + capture["at"],
                                document["url"],
                                capture["sha256"],
                            )
                for ref in blocked["documents"]:
                    cite(
                        ref["printed_permit"] + " · " + ref["locator"],
                        ref["url"],
                        ref["document_sha256"],
                    )
            if solution := p.get("solution_unit"):
                paper = solution["history"]
                cite(
                    p["permit"] + " · " + paper["locator"],
                    paper["url"],
                    paper["document_sha256"],
                )
                for digest in solution["rechecks"]:
                    cite(p["permit"] + " · 10.2", solution["source"]["url"], digest)
                warnings.append(solution["source"]["limitation"])
            if unit := p.get("oral_unit") or p.get("vial_unit"):
                warnings.append(unit["source"]["limitation"])
            if liquid := p.get("shared_liquid"):
                for key in ("prior_sha256", "document_sha256"):
                    cite(p["permit"] + " · 1.1", liquid["url"], liquid[key])
                warnings.append(
                    "僅核對三種口味共通的每毫升有效成分，登記列不加總、不分派口味。包裝由 Agent 逐欄轉錄，未獨立覆核。甘草萃取物不換算甘草酸，不推論分子機轉或交互作用。"
                )
            if common := p.get("shared_tablet"):
                for key in ("prior_sha256", "document_sha256"):
                    cite(p["permit"] + " · 1.1", common["url"], common[key])
                if prior_version := p["prior_repeat_stop"].get("latest_sha256"):
                    cite(p["permit"] + " · 1.1", common["url"], prior_version)
                cite(
                    p["permit"] + " · " + common["package_locator"],
                    common["package_url"],
                    common["package_sha256"],
                )
                warnings.append(
                    "僅確認每錠共通有效成分。各列保留，不加總、不分配至個別外觀。"
                    + common["conflict_or_limit"]
                )
            if strength := p.get("tablet_strength"):
                warnings.append(
                    "每錠鹽重與游離鹼量是同一成分的兩種標示，勿相加或套用微劑量研究換算。"
                )
                tablet = strength["source"]
                cite(tablet["title"], tablet["url"], tablet["version"])
            if discrepancy := p.get("salt_conflict"):
                cite(
                    p["permit"] + " · " + discrepancy["section"],
                    discrepancy["url"],
                    discrepancy["document_sha256"],
                )
                warnings.append(p["permit"] + " 鹽型衝突。" + discrepancy["next_step"])
            if lookup := p.get("alias_check"):
                for key in ("query", "names"):
                    ref = lookup[key]
                    cite(
                        "GSRS · " + lookup["term"] + " · " + key,
                        ref["url"],
                        ref["document_sha256"],
                    )
                warnings.append(lookup["finding"])
            if salt_check := p.get("maleate_check") or p.get("registered_salt"):
                for key, ref in salt_check["references"].items():
                    cite(
                        (
                            "PubChem CID "
                            if key.isdigit()
                            else "GSRS names · UNII "
                            if key.startswith("names-")
                            else "GSRS UNII "
                        )
                        + key.removeprefix("names-"),
                        ref["url"],
                        ref["document_sha256"],
                    )
            if (
                capsule := p.get("capsule_variants")
                or p.get("maleate_check")
                or p.get("grouped_prescription")
            ):
                for panel in [*capsule["documents"], *capsule.get("history", [])]:
                    for key in ("document_sha256", "repeat_sha256"):
                        cite(
                            p["permit"] + " · " + panel["locator"],
                            panel["url"],
                            panel[key],
                        )
                warnings.append(
                    p["permit"]
                    + " "
                    + capsule["finding"]
                    + capsule["next_step"]
                    + "包裝由 Agent 轉錄，未獨立覆核。"
                )
                for panel in p.get("prior_package_review", {}).get("documents", []):
                    cite(
                        p["permit"] + " · " + panel["locator"],
                        panel["url"],
                        panel["document_sha256"],
                    )
            if payment := (
                p.get("panel_comparison") or p.get("prescription_check") or {}
            ).get("payment"):
                cite(
                    "NHI · " + payment["code"],
                    payment["url"],
                    payment["document_sha256"],
                )
            if package := p.get("package_review"):
                for panel in package["documents"]:
                    cite(
                        panel["permit"] + " · " + panel["locator"],
                        panel["url"],
                        panel["document_sha256"],
                    )
                for term, ref in package.get("name_context", {}).items():
                    cite("原料名稱參考 · " + term, ref["url"], ref["document_sha256"])
                if synonym := package.get("equivalent_names"):
                    cite(
                        "PubChem CID " + synonym["cid"],
                        synonym["url"],
                        synonym["document_sha256"],
                    )
                warnings.append(
                    p["permit"]
                    + " "
                    + package["finding"]
                    + package.get("next_step", "")
                    + "包裝由 Agent 逐欄轉錄，未獨立覆核。"
                )
                if package.get("shared"):
                    warnings.append(
                        "各組僅共用有效成分與每單位含量，不推論口味對應、賦形劑、供應或可替代性。"
                    )
                if package.get("code") in {
                    "9200004401",
                    "9200004405",
                } and not package.get("stop"):
                    warnings.append(
                        "僅核對每毫升登記重量。甘草萃取物未確認物種、萃取比例或甘草酸含量，不推論分子標的或交互作用。"
                    )
            if citrate := p.get("citrate_check"):
                for number, export in citrate["name_exports"].items():
                    cite("TFDA export " + number, export["url"], export["sha256"])
                for ref in citrate["identity"]["registry"]:
                    cite(
                        "GSRS · Tipepidine Citrate", ref["url"], ref["document_sha256"]
                    )
                for doc in citrate["documents"]:
                    for key in ("document_sha256", "repeat_sha256"):
                        cite(p["permit"] + " · " + doc["locator"], doc["url"], doc[key])
                warnings.append(
                    p["permit"]
                    + " "
                    + citrate["finding"]
                    + citrate["next_step"]
                    + "轉錄未獨立覆核。"
                )
            if review := p.get("product_review") or p.get("prior_product_review"):
                for panel in review["documents"]:
                    cite(
                        panel["permit"] + " · " + panel["locator"],
                        panel["url"],
                        panel["document_sha256"],
                    )
                warnings.append(
                    p["permit"]
                    + " "
                    + review["finding"]
                    + (
                        ""
                        if p.get("prior_product_review")
                        else review.get("next_step", "")
                    )
                    + "包裝由 Agent 逐欄轉錄，未獨立覆核。"
                )
            if mixture := p.get("mixture_check"):
                for ref in mixture.get("registry", []):
                    cite(
                        "PubChem · " + ref["query"], ref["url"], ref["document_sha256"]
                    )
                for number, export in mixture.get("name_exports", {}).items():
                    cite("TFDA export " + number, export["url"], export["sha256"])
                for key, ref in mixture.get("gsrs", {}).items():
                    cite("GSRS · " + key, ref["url"], ref["document_sha256"])
                if study := mixture.get("hesperidin_study"):
                    cite(
                        study["title"],
                        f"https://pubmed.ncbi.nlm.nih.gov/{study['pmid']}/",
                        study["abstract_sha256"],
                    )
                if mixture.get("prior_sha256"):
                    for k in ("prior_sha256", "recheck_sha256"):
                        cite(
                            p["permit"] + " · 1.1",
                            mixture["documents"][0]["url"],
                            mixture[k],
                        )
                if "inputs" in mixture:
                    warnings.append(
                        p["permit"]
                        + " 每包與三包量不可互推。原藥材投料不計入成品重量。"
                    )
                for doc in [*mixture["documents"], *mixture.get("attachments", [])]:
                    cite(
                        p["permit"] + " · " + doc["locator"],
                        doc["url"],
                        doc["document_sha256"],
                    )
                warnings.append(
                    p["permit"]
                    + (
                        " 仿單轉錄未獨立覆核。"
                        if "material_records" in mixture
                        else " 仿單及包裝轉錄未獨立覆核。"
                        if "label_mcg" in mixture
                        or "panels" in mixture
                        or "printings" in mixture
                        or "flavors" in mixture
                        or "box_flavors" in mixture
                        or "gsrs" in mixture
                        else " 仿單及包裝轉錄未獨立覆核，藥材交互作用未評估。"
                    )
                    + mixture["finding"]
                    + mixture["next_step"]
                )
            if plant := p.get("botanical_check"):
                for doc in [plant["earlier"], *plant["documents"], plant["attachment"]]:
                    if doc:
                        cite(
                            p["permit"] + " · " + doc["locator"],
                            doc["url"],
                            doc["document_sha256"],
                        )
                if plant["site_role_stop"]:
                    warnings.append(
                        p["permit"]
                        + " TFDA 36、37 的製程欄記載不一致，無法確定廠址分工。"
                    )
                warnings.append(
                    p["permit"]
                    + " 仿單及包裝轉錄未獨立覆核。每單位與一日欄數值無法精確互推，停止換算。藥材交互作用未評估。"
                    + plant["next_step"]
                )
            if roles := p.get("composition_check"):
                for doc in [roles["earlier"], *roles["documents"]]:
                    cite(
                        p["permit"] + " · " + doc["locator"],
                        doc["url"],
                        doc["document_sha256"],
                    )
                if names := roles["synonyms"]:
                    cite(
                        f"PubChem CID {names['cid']}",
                        names["url"],
                        names["document_sha256"],
                    )
                warnings.append(
                    p["permit"]
                    + " 包裝逐欄轉錄未獨立覆核。"
                    + roles["finding"]
                    + roles["next_step"]
                )
            if prep := p.get("preparation_check"):
                for source in [prep["insert"], *prep["packages"]]:
                    cite(
                        p["permit"] + " · " + source["locator"],
                        source["url"],
                        source["document_sha256"],
                    )
                for synonym in prep["synonyms"]:
                    cite(
                        f"PubChem CID {synonym['cid']}",
                        synonym["url"],
                        synonym["document_sha256"],
                    )
                warnings.append(
                    p["permit"]
                    + " 仿單與包裝逐欄轉錄未獨立覆核。"
                    + prep["limitation"]
                    + prep["next_step"]
                )
            if pack := p.get("pack_check"):
                cite(
                    p["permit"] + " · " + pack["locator"],
                    pack["url"],
                    pack["document_sha256"],
                )
                names = pack["synonyms"]
                cite(
                    f"PubChem CID {names['cid']}",
                    names["url"],
                    names["document_sha256"],
                )
                warnings.append(
                    "仿單逐欄轉錄未獨立覆核。PubChem 僅供名稱比對。"
                    + pack["limitation"]
                    + pack["next_step"]
                )
            if check := p.get("product_check"):
                for key in ("latest", "indexed"):
                    if key in check:
                        cite(
                            p["permit"] + " · " + check["section"],
                            check["links"][0],
                            check[key]["document_sha256"],
                        )
                if "stop" in check:
                    warnings.append(p["permit"] + " 暫停映射。" + check["next_step"])
                else:
                    warnings.append(
                        "每錠成分已與資料列比對，未獨立覆核。六錠欄如有列出僅供核對，不推論建議劑量。"
                    )
            evidence_set = (
                p.get("formulation")
                or p.get("shared_liquid")
                or p.get("page_stop")
                or {}
            )
            for key, ref in evidence_set.get("references", {}).items():
                cite(
                    ("GSRS · " if ref["version"] else "PubChem · ") + key,
                    ref["url"],
                    ref["document_sha256"],
                )
            for i, box in enumerate(evidence_set.get("boxes", []), 1):
                cite(
                    p["permit"] + " · TFDA 包裝 " + str(i),
                    box["url"],
                    box["document_sha256"],
                )
            if jp := evidence_set.get("nomenclature"):
                cite(jp["version"], jp["url"], jp["document_sha256"])
                warnings.append(
                    "日本藥典只供甘草名稱參照。保留台灣原始成分碼及仿單用字，不推定相同規格、物種、萃取比例或甘草酸含量。交互作用不含該萃取物。"
                )
                if evidence_set["basis"] == "100mL":
                    warnings.append("此證標示量為每 100 mL，不是每毫升含量或建議用量。")
            if documents := evidence_set.get("documents"):
                for document in documents:
                    cite(
                        p["permit"] + " · " + evidence_set["section"],
                        document["url"],
                        document["document_sha256"],
                    )
                warnings.append(
                    "同一藥證有多個連結，順序不代表版本先後。相同檔案不構成獨立證據，未確認生效日期。"
                )
                if p["permit"] == "衛署藥製字第013666號":
                    warnings.append(
                        "仿單品名「銳立」與登記「銳利」用字不同，黃錠與白錠的賦形劑不同。僅依證號核對共通有效成分，不建立品名別名。"
                    )
            if columns := p.get("column_evidence"):
                for doc in columns["documents"]:
                    for hash_field in ("document_sha256", "repeat_sha256"):
                        cite(
                            p["permit"] + " · " + doc["locator"],
                            doc["url"],
                            doc[hash_field],
                        )
                if identity := columns["identity"]:
                    for ref in identity["registry"]:
                        cite(
                            "GSRS · " + identity["salt_unii"],
                            ref["url"],
                            ref["document_sha256"],
                        )
                if experiment := columns["experimental"]:
                    for study in experiment["studies"]:
                        cite(
                            study["title"],
                            f"https://pubmed.ncbi.nlm.nih.gov/{study['pmid']}/",
                            study["abstract_sha256"],
                        )
                warnings.append(
                    p["permit"]
                    + " 僅比較標示欄位。"
                    + columns["finding"]
                    + columns["next_step"]
                )
            if unit := p.get("timed_label"):
                for d in unit["documents"]:
                    for version in ("first", "latest"):
                        cite(
                            p["permit"] + " · " + d["section"],
                            d["url"],
                            d[version]["document_sha256"],
                        )
                warnings.append(
                    "日夜配方依仿單逐欄核對，未獨立覆核，不合計、不推定服用時間。"
                )
                if "portion" in p:
                    warnings.append(
                        p["permit"]
                        + " 僅查指定欄 "
                        + p["portion"]
                        + "。整張藥證仍不可合併推論。"
                    )
                elif "basis_check" not in p:
                    warnings.append(p["permit"] + " " + unit["stop"])
            if (
                spelling := p.get("spelling_check")
                or p.get("permit_imprint")
                or p.get("registered_salt")
                or p.get("prescription_check")
                or p.get("basis_check")
                or p.get("panel_comparison")
            ):
                if page := spelling.get("web_page"):
                    cite(
                        p["permit"] + " · 廠商產品頁（非核定勘誤）",
                        page["url"],
                        page["document_sha256"],
                    )
                for panel in [*spelling["documents"], *spelling.get("history", [])]:
                    for key in ("document_sha256", "repeat_sha256"):
                        cite(
                            p["permit"] + " · " + panel["locator"],
                            panel["url"],
                            panel[key],
                        )
                warnings.append(
                    p["permit"]
                    + " "
                    + spelling["finding"]
                    + spelling["next_step"]
                    + "包裝由 Agent 轉錄，未獨立覆核。"
                )
            if flavors := p.get("flavor_evidence"):
                for flavor_doc in flavors["documents"]:
                    for observation in flavor_doc["observations"]:
                        cite(
                            p["permit"] + " · " + flavor_doc["locator"],
                            flavor_doc["url"],
                            observation["sha256"],
                        )
                warnings.append(
                    p["permit"]
                    + " "
                    + flavors["finding"]
                    + flavors["next_step"]
                    + flavors["limitation"]
                )
            if table_view := p.get("prescription_table"):
                cite(
                    p["permit"] + " · TFDA 詳細處方成分",
                    table_view["url"],
                    table_view["detail"]["sha256"],
                )
                warnings.append(p["permit"] + " " + table_view["limitation"])
            if panel := p.get("label_precautions"):
                for capture in panel["captures"]:
                    cite(
                        p["permit"]
                        + (
                            " · TFDA 3.1–3.3"
                            if panel["scope"] == "whole_label_index_only"
                            else " · TFDA 仿單選段"
                        ),
                        panel["url"],
                        capture["sha256"],
                    )
                warnings.append(p["permit"] + " " + panel["limitation"])
                if context_study := panel.get("external_context"):
                    source = context_study["study"]
                    disposition = context_study["tables"]
                    cite(
                        "PMC8836664 · Tables 2–3",
                        disposition["url"],
                        disposition["document_sha256"],
                    )
                    cite(
                        source["title"],
                        f"https://pubmed.ncbi.nlm.nih.gov/{source['pmid']}/",
                        source["abstract_sha256"],
                    )
                    warnings.append(context_study["limitation"])
            if stop := p.get("page_stop") or p.get("prior_page_stop"):
                if box := stop.get("box"):
                    cite(
                        p["permit"] + " · TFDA 包裝標籤 p.1",
                        box["url"],
                        box["document_sha256"],
                    )
                if stop.get("latest_sha256"):
                    cite(
                        p["permit"] + " · " + stop["section"],
                        stop["url"],
                        stop["latest_sha256"],
                    )
                if stop.get("method") == "agent_page_transcription" and not p.get(
                    "prior_page_stop"
                ):
                    warnings.append(
                        "PDF 第一頁由 Agent 逐欄轉錄，未獨立覆核。停止處方合併及機制推論。"
                    )
                cite(
                    p["permit"] + " · " + stop["section"],
                    stop["url"],
                    stop["document_sha256"],
                )
                if not p.get("prior_page_stop"):
                    warnings.append(p["permit"] + " 暫停映射。" + stop["next_step"])
            if materials := p.get("materials"):
                p["material_follow_up"] = {
                    name: material_review(name, m) for name, m in materials.items()
                }
            for material in p.get("materials", {}).values():
                if material["scope"] == "extract_input":
                    continue
                if material["scope"] == "registered_material_only":
                    warnings.append(
                        "此項僅核對登記用字與標示量，不指派產品 UNII、推定純成分重量或查詢此項交互作用。"
                    )
                    if material["code"] == "8816000152":
                        warnings.append(
                            "包衣維生素 C 的原料比例未確認，不能套用其他產品的當量。"
                        )
                    continue
                if material["scope"] == "registered_salt_only":
                    for key, ref in material["references"].items():
                        cite(
                            "PubChem CID 3032790"
                            if key == "synonyms"
                            else "GSRS · " + key,
                            ref["url"],
                            ref["document_sha256"],
                        )
                    warnings.append(
                        "Aspirin aluminum 僅核對登記鋁鹽。PubChem 異名含不同組成的 UNII，GSRS 分別列出含兩個與三個乙醯水楊酸根的物質。未指派產品 UNII，不換算 aspirin 等重，不自動查詢該鹽或母體交互作用。"
                    )
                    if material["registry_alias_truncated"]:
                        warnings.append(
                            "TFDA 43 括註截斷，只核對完整主名與仿單，不補寫別名。"
                        )
                    continue
                if "label_name" in material:
                    continue
                ctx = material["context_only"]
                cite(
                    "NCCIH · Licorice Root · " + ctx["section"],
                    ctx["url"],
                    ctx["document_sha256"],
                )
                warnings.append(
                    "甘草萃取物僅按登記名稱及標示重量比對，物種、萃取比例與甘草酸含量未確認。NCCIH 僅供背景參照。交互作用查詢不含該萃取物，不得推定安全或等效。"
                )
            if formula := p.get("formulation"):
                if box := formula.get("box"):
                    cite(
                        p["permit"] + " · TFDA 包裝標籤 p.2",
                        box["url"],
                        box["document_sha256"],
                    )
                    warnings.append(
                        "仿單第 6 節與包裝均列每包 5 公克。登記以每克、仿單與包裝以每包列示，僅核對組成。"
                    )
                if formula.get("latest_sha256"):
                    cite(
                        p["permit"] + " · " + formula["section"],
                        formula["url"],
                        formula["latest_sha256"],
                    )
                if "attachment_url" in formula:
                    cite(
                        p["permit"] + " · 有效成分圖",
                        formula["attachment_url"],
                        formula["attachment_sha256"],
                    )
                    warnings.append(
                        "內嵌圖與仿單分別保存觀測指紋，離線查詢不確認線上圖片是否已更新。"
                    )
                if (
                    formula.get("method") in ("html_active_section", "html_table")
                    and formula.get("review") == "unreviewed"
                ):
                    warnings.append(
                        "仿單有效成分欄尚未獨立覆核。只保留標示基準，不推定劑量或替代性。"
                    )
                if formula.get("method") == "agent_page_transcription":
                    warnings.append(
                        "仿單影像由 Agent 逐欄轉錄，尚未獨立覆核。僅支持列示成分，請核對原頁。"
                    )
                if formula.get("name_sources"):
                    for proof in formula["name_sources"]:
                        cite(
                            "PubChem · CID " + proof["cid"],
                            proof["url"],
                            proof["document_sha256"],
                        )
                    warnings.append(
                        "名稱對照只適用本證的已核對處方。PubChem 僅提供異名，不據此推定水合狀態、換算含量或等效性。"
                    )
                    if formula.get("manufacturer_rows"):
                        warnings.append(
                            "此證 TFDA 37 的兩列僅製造商名稱、廠址及國別有別。保留原列，不推定供應或委製關係。"
                        )
                elif formula.get("manufacturer_rows"):
                    warnings.append(
                        "此證 TFDA 37 有三列，僅製造商名稱及廠址有別。保留各列，不據此推定三種配方、委製關係或供應狀態。"
                    )
                if formula.get("heading") == "1粒量中":
                    warnings.append(
                        "只取仿單明列的單粒含量，不從三粒欄推算或建議劑量。"
                    )
                if formula["basis"] == "two_capsules":
                    warnings.append(
                        "此證原件以每兩粒膠囊列示含量，不可視為單粒含量或服用指示。"
                    )
                if "variant_rows" in p:
                    warnings.append(
                        "各處方標示分組核對後只列共通有效成分。禁止將不同組別的含量相加，不推論賦形劑、供應或可替代性。"
                    )
                cite(
                    p["permit"] + " · " + formula["section"],
                    formula["url"],
                    formula["document_sha256"],
                )
                warnings.append(
                    "仿單成分欄支持同一基準的成分組成。成分機制分列，不能據此推論複方療效、劑量或相互作用安全性。"
                )
            for component in p["components"]:
                if evidence := component.get("form_evidence"):
                    if evidence.get("scope") == "salt_identity_only":
                        warnings.append(
                            "PubChem 僅確認登記鹽型與組成。不能證明仿單一致，也不能換算等重、推定吸收、療效或可替代性。"
                        )
                    cite(evidence["title"], evidence["url"], evidence["version"])
                    for key in ("components", "moiety"):
                        if key in evidence:
                            doc = evidence[key]
                            cite("PubChem · " + key, doc["url"], doc["version"])
            for mechanism in p["mechanisms"].values():
                for field in (
                    "experimental_evidence",
                    "receptor_studies",
                    "metabolite_evidence",
                    "isomer_evidence",
                    "endpoint_evidence",
                    "identity_evidence",
                    "regimen_evidence",
                    "glucose_evidence",
                ):
                    if not (evidence := mechanism.get(field)):
                        continue
                    warnings.append(evidence["limitation"])
                    for study in evidence["studies"]:
                        if study.get("scope") == "scanned_pages":
                            for page in study["pages"]:
                                cite(
                                    f"{study['pmcid']} · p. {page['page']}",
                                    page["url"],
                                    page["sha256"],
                                )
                            continue
                        cite(
                            study["title"],
                            f"https://pubmed.ncbi.nlm.nih.gov/{study['pmid']}/",
                            study["abstract_sha256"],
                        )
                if signal := mechanism.get("reporting_evidence"):
                    warnings.append(signal["limitation"])
                    cite(
                        "JADER · " + signal["locator"],
                        signal["url"],
                        signal["document_sha256"],
                    )
                    cite(
                        "JADER · PubMed",
                        f"https://pubmed.ncbi.nlm.nih.gov/{signal['pmid']}/",
                        signal["abstract_sha256"],
                    )
                if other := mechanism.get("additional_source"):
                    cite(other["title"], other["url"], other["version"])
                    warnings.append(
                        "日本與台灣單方仿單描述範圍不同。保留周邊及中樞等可能途徑，不推定主導機轉。"
                        if mechanism["label"] == "pentoxyverine"
                        else "機轉來源為不同單方的台灣仿單，保留各自描述。不得推定待查藥證也載有該機轉。"
                    )
                if study := mechanism.get("contrast"):
                    warnings.append(
                        "仿單機制與特定研究的觀察不同。請保留試驗條件，停止單一標的推論。"
                    )
                    cite(
                        study["title"],
                        f"https://pubmed.ncbi.nlm.nih.gov/{study['pmid']}/",
                        study["abstract_sha256"],
                    )
            if p["mapping"] != "mapped":
                warnings.append("成分映射缺漏、含混或截斷，停止該藥品的機制推論。")
            if p["facts_truncated"]:
                warnings.append("仿單候選有截斷，請用 tw-facts 分頁。")
            for fact in p["taiwan_candidates"]:
                if fact["origin"] == "label":
                    cite(p["permit"], fact["url"], fact["document_sha256"])

        def labels(values: dict[str, Any]) -> None:
            for label in values.values():
                if label.get("source_type") == "biochemical_role":
                    warnings.append(label["limitation"])
                    warnings.append(
                        "生化角色僅支持該成分參與的反應。來源產品不一定含該成分，不推定適應症或療效。"
                    )
                if label.get("source_type") == "manufacturer_component_role":
                    cite("JP · " + label["title"], label["url"], label["version"])
                    warnings.append(
                        "日本原廠成分用途限該複方。分子標的未確立，不推論台灣產品用途、療效或可替代性。"
                    )
                    continue
                cite(
                    label["jurisdiction"] + " label · " + label["title"],
                    label["url"],
                    label["version"],
                )

        labels(data["labels"])
        for lookup in data["ddi"]:
            result = lookup["result"]
            if result["resolution"] == "unknown":
                warnings.append(
                    f"{lookup['permit']} · {lookup['query']}。{UNKNOWN_WARNING}"
                )
            warnings.extend(kinetic_warnings(result))
            if scope := lookup.get("study_scope"):
                warnings.append(
                    lookup["permit"]
                    + " · "
                    + lookup["query"]
                    + "。"
                    + (
                        "標示一日量與所列研究各組用量不同。"
                        if scope["same_daily_amount"] is False
                        else ""
                    )
                    + "研究用量僅描述試驗條件，不能推定特定產品的效應、出血機率或安全劑量。"
                )
            labels(result["labels"])
            for title, url, version in (
                *pk_sources(result, warnings),
                *trial_sources(result, warnings),
                *case_sources(result, warnings),
                *scope_sources(result, warnings),
            ):
                cite(title, url, version)
            for review in result["regulatory_reviews"]:
                cite("FDA · " + review["nda"], review["url"], review["document_sha256"])
                if "dose_conflict" in review:
                    warnings.append(CONFLICT_WARNING)
                    for title, url, version in conflict_sources(review):
                        cite(title, url, version)
                warnings.append(
                    "依 regulatory_update 核對人體試驗及剩餘缺口，限於 FDA 報告所列條件與終點。"
                )
            for claim in result["claims"]:
                for finding in claim.get("studies", []):
                    for proof in finding.get("statin_table", {}).get("sources", []):
                        cite(
                            "PMID 37251310 · " + proof["locator"],
                            proof["url"],
                            proof["sha256"],
                        )
                    if section := finding.get("statin_time_course"):
                        cite(
                            section["pmcid"] + " · " + section["sections"],
                            f"https://pmc.ncbi.nlm.nih.gov/articles/{section['pmcid']}/",
                            section["content_sha256"],
                        )
            for study in result["research"].values():
                cite(
                    study["title"],
                    study["url"],
                    study.get("publisher_pdf", {}).get("sha256")
                    or study.get("html_sha256")
                    or study.get("xml_sha256")
                    or study["abstract_sha256"],
                )
            if table := result["role_source"]:
                cite("FDA · Table 1", table["url"], table["table_sha256"])
            if any(q["scope"] == "endpoint" for q in result["open_questions"]):
                warnings.append(
                    "配對仍缺指定終點。依各成分的 open_questions 核對缺證原因與下一步。"
                )
            if result["uncertainty"] == "unresolved":
                warnings.append("研究差異未解，變因需另行驗證。")
            if result["truncated"]:
                warnings.append("使用 ddi-evidence 搭配原查詢與 next_cursor 續查。")
        return ProviderResult(
            provider_id=self.descriptor.id,
            status=ResponseStatus.PARTIAL,
            data=data,
            sources=list(sources.values()),
            warnings=list(dict.fromkeys(warnings)),
        )
