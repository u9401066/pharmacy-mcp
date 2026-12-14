"""Read-only adapter for a locally selected TFDA graph."""

import asyncio
import sqlite3
from pathlib import Path

from pharmacy_mcp.domain.models.provider import ProviderQuery, ProviderResult
from pharmacy_mcp.domain.models.response import (
    ErrorDetail,
    ResponseStatus,
    SourceReference,
)
from pharmacy_mcp.domain.models.tw_graph import GraphFilters
from pharmacy_mcp.infrastructure.providers.catalog import get_provider_descriptor
from pharmacy_mcp.infrastructure.storage.tw_graph import query_graph


class TaiwanGraphProvider:
    descriptor = get_provider_descriptor("tw-graph")

    def __init__(self, path: Path):
        self.path = path

    async def query(self, request: ProviderQuery) -> ProviderResult:
        try:
            filters = GraphFilters.model_validate(request.context)
            data = await asyncio.to_thread(
                query_graph, self.path, request.text, filters, request.limit
            )
        except (OSError, sqlite3.DatabaseError):
            return ProviderResult(
                provider_id=self.descriptor.id,
                status=ResponseStatus.ERROR,
                data=None,
                errors=[
                    ErrorDetail(
                        code="index_unavailable",
                        message="TFDA graph snapshot unavailable.",
                        provider=self.descriptor.id,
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
                        message="Check graph system, scope, snapshot and cursor. For expected_ingredients use supported names, listed scope, full ATC and matching TFDA 43. Recall and organization queries require a rebuilt index and applicant_ubn requires eight digits.",
                        provider=self.descriptor.id,
                    )
                ],
            )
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
                warnings.append("只列分類參考，停止藥證對照。")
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
        if filters.vial_mg:
            warnings.append(
                "指定規格只看 vial_check。仿單第 1.1 節的每瓶活性含量不代表劑量、鹽重、現貨或可替代性。不得解除整證停止條件。"
            )
            for product in data["results"]:
                if doc := product["vial_check"].get("document"):
                    sources.append(
                        SourceReference(
                            provider=self.descriptor.id,
                            title=product["permit"] + " · 1.1",
                            uri=doc["url"],
                            version=doc["sha256"],
                        )
                    )
                if "salt" in product["vial_check"]:
                    warnings.append(
                        "仿單與包裝由 Agent 核對，未獨立覆核。登記鹽重、每瓶活性量及配製後每毫升濃度分列。"
                    )
                    for field in ("prior", "package"):
                        proof = product["vial_check"][field]
                        sources.append(
                            SourceReference(
                                provider=self.descriptor.id,
                                title=product["permit"] + " · " + proof["section"],
                                uri=proof["url"],
                                version=proof["sha256"],
                                retrieved_at=proof["observed_at"],
                            )
                        )
        if data["organizations"]:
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
        return ProviderResult(
            provider_id=self.descriptor.id,
            status=ResponseStatus.PARTIAL
            if truncated
            or retained
            or filters.expected_ingredients
            or classification
            or has_tablets
            else ResponseStatus.OK,
            data=data,
            sources=sources,
            warnings=warnings,
        )
