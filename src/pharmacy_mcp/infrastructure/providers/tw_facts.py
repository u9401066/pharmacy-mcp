"""Explicit, read-only retrieval of unreviewed Taiwan observations."""

import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path

from pharmacy_mcp.domain.models.provider import ProviderQuery, ProviderResult
from pharmacy_mcp.domain.models.response import (
    ErrorDetail,
    ResponseStatus,
    SourceReference,
)
from pharmacy_mcp.domain.models.tw_facts import FactFilters
from pharmacy_mcp.infrastructure.providers.catalog import get_provider_descriptor
from pharmacy_mcp.infrastructure.storage.tw_facts import query_facts
from pharmacy_mcp.infrastructure.storage.tw_graph import connect, metadata


class TaiwanFactsProvider:
    descriptor = get_provider_descriptor("tw-facts")

    def __init__(self, path: Path):
        self.path = path

    async def query(self, request: ProviderQuery) -> ProviderResult:
        try:
            return await asyncio.to_thread(self._read, request)
        except (ValueError, OSError, sqlite3.DatabaseError):
            return ProviderResult(
                provider_id=self.descriptor.id,
                status=ResponseStatus.ERROR,
                data=None,
                errors=[
                    ErrorDetail(
                        code="fact_query_failed",
                        provider=self.descriptor.id,
                        message="Check tw-graph/2 snapshot, fact filters and cursor.",
                    )
                ],
            )

    def _read(self, request: ProviderQuery) -> ProviderResult:
        filters = FactFilters.model_validate(request.context)
        with closing(connect(self.path)) as db:
            info = metadata(db)
            data = query_facts(db, info, request.text, filters, request.limit)
        retained = [s["id"] for s in info["sources"] if "retained_from" in s]
        if retained:
            data["retained_exports"] = retained
        sources = [
            SourceReference(
                provider=self.descriptor.id,
                title=f"TFDA export {r['id']}",
                uri=r["url"],
                version=r["sha256"],
            )
            for r in info["sources"]
            if r["id"] in (37, 39, 41, 43)
        ]
        for row in data["results"]:
            if row["origin"] == "label":
                sources.append(
                    SourceReference(
                        provider=self.descriptor.id,
                        title=row["permit"],
                        uri=row["url"],
                        version=row["document_sha256"],
                        retrieved_at=row["observed_at"],
                    )
                )
        restrictions = []
        if any(r.get("label_scope") for r in data["results"]):
            restrictions.append(
                "抗生素標示須連同所有適應症限制判讀。不可排列組合菌種與感染部位，亦未判斷個別菌株感受性或適用治療。"
            )
        return ProviderResult(
            provider_id=self.descriptor.id,
            status=ResponseStatus.PARTIAL,
            data=data,
            sources=sources,
            warnings=(
                [f"TFDA {retained} 沿用舊快照，不能據此確認最新狀態。"]
                if retained
                else []
            )
            + restrictions
            + [
                "僅供搜尋的未覆核候選。藥證欄位對照與仿單抽取分列。檢查否定、族群、比較條件及版本。未命中代表未知，不能據此判定安全或提供處方。"
            ],
        )
