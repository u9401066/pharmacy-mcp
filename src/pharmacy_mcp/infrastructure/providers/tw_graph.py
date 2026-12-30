"""Read-only adapter for a locally selected TFDA graph."""

import asyncio
import sqlite3
from pathlib import Path

from pharmacy_mcp.domain.models.appearance import Appearance
from pharmacy_mcp.domain.models.provider import ProviderQuery, ProviderResult
from pharmacy_mcp.domain.models.response import (
    ErrorDetail,
    ResponseStatus,
    SourceReference,
)
from pharmacy_mcp.domain.models.tw_graph import GraphFilters, screening_page
from pharmacy_mcp.domain.models.tw_identity import identity_key, identity_page
from pharmacy_mcp.infrastructure.providers.catalog import get_provider_descriptor
from pharmacy_mcp.infrastructure.storage.appearance import search
from pharmacy_mcp.infrastructure.storage.tw_antibiotic import UnknownAntibiotic
from pharmacy_mcp.infrastructure.storage.tw_graph import query_graph


class TaiwanGraphProvider:
    descriptor = get_provider_descriptor("tw-graph")

    def __init__(self, path: Path):
        self.path = path

    async def query(self, request: ProviderQuery) -> ProviderResult:
        try:
            if "appearance" in request.context:
                if request.text != "appearance" or set(request.context) != {
                    "appearance"
                }:
                    raise ValueError
                criteria = Appearance.model_validate(request.context["appearance"])
                data = await asyncio.to_thread(
                    search, self.path, criteria, request.limit
                )
                refs = [
                    SourceReference(
                        provider=self.descriptor.id,
                        title=f"TFDA export {src['id']}",
                        uri=src["url"],
                        version=src["sha256"],
                    )
                    for src in data.pop("sources")
                ]
                if data["catalog"]:
                    refs.append(
                        SourceReference(
                            provider=self.descriptor.id,
                            title="Local photo catalog",
                            version=data["catalog"]["version"],
                        )
                    )
                alerts = []
                if data["catalog"] and data["catalog"]["similarity_only"]:
                    alerts.append(
                        "圖片僅有畫面相似，沒有相同原檔。即使只剩一筆也可能是其他藥品。"
                        + (
                            "已提供的刻印不代表身分已確認。"
                            if data["catalog"]["imprint_supplied"]
                            else "請獨立核對包裝與實物兩面刻印，不可從候選反填刻印。"
                        )
                    )
                if data["catalog"] and data["catalog"]["same_digest_permits"] > 1:
                    alerts.append(
                        "同一圖檔雜湊對應多張藥證。不得選定其中一張，請核對原包裝。"
                    )
                if data["catalog"] and data["catalog"]["shared_reference_conflicts"]:
                    alerts.append(
                        "共用參照圖的登錄資料相互衝突。停止比對，其他外觀條件不能排除此衝突。"
                    )
                if data["different_listed_mg"]:
                    alerts.append(
                        "同成分代碼的候選錠劑有不同標示毫克數。請以包裝核對規格，不可由照片或刻印推定含量。"
                    )
                if data["ingredient_codes"] == "different":
                    alerts.append(
                        "候選的 TFDA 43 成分代碼集合有差異。禁止由外觀推定成分或沿用其他品項的作用資訊。"
                    )
                if data["missing_code_sets"]:
                    alerts.append("部分候選缺完整成分代碼，差異無法排除。")
                if data["multiple_listed_forms"]:
                    alerts.append(
                        "候選列名有不同劑型。不得由外觀選定劑型、推算釋放方式或推定可替代。"
                    )
                if data["row_only_matches"]:
                    alerts.append(
                        "部分候選僅核對整列外觀。顏色、照片和刻印無逐項關係，不推定正反面、不同顏色同時存在或同一規格。"
                    )
                if data["excluded_with_imprint"]:
                    alerts.append(
                        "另有未對齊列含輸入刻印，未驗證其餘條件。候選不完整。"
                    )
                return ProviderResult(
                    provider_id=self.descriptor.id,
                    status=ResponseStatus.PARTIAL,
                    data=data,
                    sources=refs,
                    warnings=[
                        *alerts,
                        "外觀及相同圖檔只提供候選。勿判定藥品身分、劑量或服用方式。核對原包裝及完整藥證，無法確認時請藥師查證。",
                    ],
                )
            filters = GraphFilters.model_validate(request.context)
            key = request.text
            if filters.view == "identity":
                system, key = identity_key(key)
                if system != filters.system:
                    raise ValueError("Mismatched lookup")
            data = await asyncio.to_thread(
                query_graph, self.path, key, filters, request.limit
            )
        except (OSError, sqlite3.DatabaseError):
            return ProviderResult(
                provider_id=self.descriptor.id,
                status=ResponseStatus.ERROR,
                data=None,
                errors=[
                    ErrorDetail(
                        code="index_unavailable",
                        message="TFDA graph or local photo catalog unavailable. Stop and check the installed snapshot."
                        if "appearance" in request.context
                        else "TFDA graph snapshot unavailable.",
                        provider=self.descriptor.id,
                    )
                ],
            )
        except UnknownAntibiotic:
            return ProviderResult(
                provider_id=self.descriptor.id,
                status=ResponseStatus.ERROR,
                data=None,
                errors=[
                    ErrorDetail(
                        code="antibiotic_name_unresolved",
                        message="No exact antibiotic route on this snapshot. Check the generic name or supply a verified ATC and all expected ingredients. This does not establish absence.",
                        provider=self.descriptor.id,
                        retryable=False,
                    )
                ],
            )
        except ValueError:
            return ProviderResult(
                provider_id=self.descriptor.id,
                status=ResponseStatus.ERROR,
                data=None,
                errors=[
                    ErrorDetail(
                        code="invalid_graph_request",
                        message="Stop. Check appearance fields, photo signature and graph version."
                        if "appearance" in request.context
                        else "Check graph system, scope, snapshot and cursor. For expected_ingredients use supported names, listed scope, full ATC and matching TFDA 43. Recall and organization queries require a rebuilt index and applicant_ubn requires eight digits.",
                        provider=self.descriptor.id,
                    )
                ],
            )
        if filters.view == "identity":
            # Registry names come from 36/37, listing from 37, ingredients from 43.
            data["sources"] = [s for s in data["sources"] if s["id"] in {36, 37, 43}]
        retained = [s["id"] for s in data["sources"] if "retained_from" in s]
        sources = [
            SourceReference(
                provider=self.descriptor.id,
                title=f"TFDA export {r['id']}",
                uri=r["url"],
                version=r["sha256"],
            )
            for r in data.pop("sources")
        ]
        truncated = any(item["edges_truncated"] for item in data["results"])
        warnings = [
            "Listings, cancellation, production, reimbursement, batch recalls and supply are independent. Verify notice text, dates and batches. Missing rows do not establish absence."
        ]
        if filters.system in ("recall_product", "recall_holder"):
            warnings.append(
                "回收公告的名稱或持有者只供查證當時紀錄。依許可證及批號核實，不推定現名、更名、移轉或全部批次回收。"
            )
        if classification := data.get("classification"):
            sources.append(
                SourceReference(
                    provider=self.descriptor.id,
                    title=classification["source"],
                    uri=classification["url"],
                    version=classification["sha256"],
                    retrieved_at=classification["observed_at"],
                )
            )
            warnings.append(classification["limitation"])
            if classification.get("stop"):
                warnings.append("分類僅供參考，停止列名成分比對。")
        if review := data.get("follow_up"):
            history = review["nhi_history"]
            sources.append(
                SourceReference(
                    provider=self.descriptor.id,
                    title="健保歷史 · 僅按 ATC 統計",
                    uri=history["source_url"],
                    version=history["sha256"],
                )
            )
            for label in review["labels"]:
                document = label["document"]
                sources.append(
                    SourceReference(
                        provider=self.descriptor.id,
                        title=f"{label['registry']['permit']} · 仿單 {document['section']}",
                        uri=document["url"],
                        version=document["sha256"],
                        retrieved_at=document["observed_at"],
                    )
                )
            warnings.append(
                "follow_up 另列全庫與列名統計、健保歷史及未覆核仿單。舊證不計為列名候選，未命中不代表未核准。前驅藥與活性實體不可互換，不得解除停止、換算劑量或推定供應及給付。"
            )
        if filters.expected_ingredients or data.get("composition_evidence"):
            warnings.append(
                "僅比對 TFDA 主 ATC 及完整成分列。stop 必須停止。其餘仍須核實鹽類、劑型、途徑、規格與給付，不可據此選藥或替代。"
            )
        has_tablets = False
        for product in data["results"]:
            if tablet := product.get("tablet_evidence"):
                has_tablets = True
                for proof in tablet.get("sources", []):
                    sources.append(
                        SourceReference(
                            provider=self.descriptor.id,
                            title=f"{product['permit']} · {proof['kind']} {proof['section']}",
                            uri=proof["url"],
                            version=proof["sha256"],
                            retrieved_at=proof["observed_at"],
                        )
                    )
        if has_tablets:
            warnings.append(
                "tablet_evidence 僅為該證每錠活性量的仿單與包裝觀測，尚未獨立覆核。不得移用共用仿單的其他規格、把鹽重當活性量、推定劑量或解除成分停止條件。"
            )
        has_vials = False
        for product in data["results"]:
            obs = (
                product.get("vial_check")
                or product.get("vial_evidence")
                or product.get("syringe_evidence")
            )
            if not obs:
                continue
            has_vials = True
            if "syringe_evidence" in product:
                warnings.append(
                    "針筒標示單位與實際充填量不可互換，不得換算每瓶毫克或推定劑量。"
                )
            proofs = [(k, obs[k]) for k in ("document", "prior", "package") if k in obs]
            proofs.extend(("structure", i) for i in obs.get("structure_images", []))
            for group in obs.get("presentations", [obs]):
                proofs.extend(("package", b) for b in group.get("packages", []))
            for field, proof in proofs:
                sources.append(
                    SourceReference(
                        provider=self.descriptor.id,
                        title=product["permit"]
                        + " · "
                        + field
                        + " "
                        + proof["section"],
                        uri=proof["url"],
                        version=proof["sha256"],
                        retrieved_at=proof["observed_at"],
                    )
                )
        if has_vials:
            warnings.append(
                "vial_evidence 只列同證仿單規格或衝突，指定規格只看 vial_check。每瓶活性含量、登記量及配製後濃度分列。外銷專用列另列，不計為另一規格。未獨立覆核，不得跨規格組合、解除整證停止條件、推定劑量、供應或可替代性。"
            )
        if data["organizations"] and filters.view != "identity":
            warnings.append(
                "申請商統編不識別製造廠。名稱、廠別及製程只反映各來源列，異動日不證明更名、移轉或其生效日。"
            )
        if retained:
            data["retained_exports"] = retained
            warnings.append(f"TFDA {retained} 沿用舊快照，不能據此確認最新狀態。")
        if truncated:
            warnings.append(
                "More than 100 evidence rows for a permit. Review the original records."
            )
        if filters.view == "identity":
            data = identity_page(data, request.text, key, filters.cursor is not None)
            warnings.append(
                "僅核對列名藥證。名稱一律為候選。TFDA 43 列依序為列號、代碼、原成分名。不可據以判定規格、成分等同或可替代性。"
            )
        if filters.view == "screen":
            data = screening_page(data)
            warnings.append(
                "僅列本頁成分初篩。依 next_cursor 查完各頁，移除 view 並從首頁重查完整證據。規格與成分分開判定，不得據以替代。"
            )
        return ProviderResult(
            provider_id=self.descriptor.id,
            status=ResponseStatus.PARTIAL
            if filters.view == "identity"
            or truncated
            or retained
            or filters.expected_ingredients
            or classification
            or review
            or has_tablets
            or has_vials
            else ResponseStatus.OK,
            data=data,
            sources=sources,
            warnings=warnings,
        )
