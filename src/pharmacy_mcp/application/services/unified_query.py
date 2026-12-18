"""Concurrent orchestration for the single pharmaceutical query entry point."""

from __future__ import annotations

import asyncio
import logging
import time
from uuid import uuid4

from pharmacy_mcp.application.query_intent import QueryIntent, plan_lookup
from pharmacy_mcp.config import settings
from pharmacy_mcp.domain.models.provider import (
    KnowledgeProvider,
    ProviderQuery,
    ProviderResult,
    QueryCapability,
)
from pharmacy_mcp.domain.models.response import (
    ErrorDetail,
    ResponseStatus,
    ServiceResult,
    SourceReference,
)
from pharmacy_mcp.domain.models.tw_core import CodingIssue, valid_atc, valid_code
from pharmacy_mcp.infrastructure.providers.registry import ProviderRegistry
from pharmacy_mcp.infrastructure.query_slots import host_slot


class UnifiedQueryService:
    """Fan one query out to heterogeneous sources and preserve partial results."""

    def __init__(
        self,
        registry: ProviderRegistry,
        *,
        provider_timeout: float | None = None,
        max_parallel: int | None = None,
        max_providers: int | None = None,
    ) -> None:
        self.registry = registry
        self.slot_dir = settings.query_slot_dir
        self.max_inflight = settings.query_max_inflight
        self._slots = asyncio.BoundedSemaphore(self.max_inflight)
        self.provider_timeout = (
            settings.provider_timeout_seconds
            if provider_timeout is None
            else provider_timeout
        )
        self.max_parallel = (
            settings.provider_max_parallel if max_parallel is None else max_parallel
        )
        self.max_providers = (
            settings.provider_max_per_query if max_providers is None else max_providers
        )
        if self.provider_timeout <= 0:
            raise ValueError("provider_timeout must be greater than zero")
        if self.max_parallel <= 0:
            raise ValueError("max_parallel must be greater than zero")
        if self.max_providers <= 0:
            raise ValueError("max_providers must be greater than zero")

    async def query(
        self,
        *,
        text: str,
        capabilities: list[str] | None = None,
        sources: list[str] | None = None,
        limit: int | None = None,
        intent: QueryIntent | None = None,
        context: dict[str, object] | None = None,
    ) -> ServiceResult:
        """Execute providers concurrently with isolated timeout/error handling."""

        default_limit = 10
        if intent is not None:
            try:
                if sources is not None or capabilities is not None:
                    raise ValueError(
                        "Choose intent or explicit sources and capabilities, not both."
                    )
                plan = plan_lookup(intent, text, context)
                text, context, default_limit = (
                    plan.text,
                    plan.context,
                    plan.default_limit,
                )
                capabilities = [plan.capability.value]
                sources = [plan.source]
            except CodingIssue as exc:
                return ServiceResult(
                    status=ResponseStatus.ERROR,
                    data={
                        "providers_queried": [],
                        "provider_results": {},
                        "resolution": exc.reason,
                        "next_action": {
                            "type": "verify_coding",
                            "retry_same_query": False,
                        },
                    },
                    errors=[
                        ErrorDetail(
                            code=exc.reason,
                            message="Stop. Verify the complete public Medication coding set and version. Never drop a conflicting code or guess from display.",
                        )
                    ],
                )
            except ValueError as exc:
                return ServiceResult(
                    status=ResponseStatus.ERROR,
                    data={"providers_queried": [], "provider_results": {}},
                    errors=[ErrorDetail(code="invalid_lookup", message=str(exc))],
                )
        if limit is None:
            limit = default_limit
        if context and ({"tw_core", "patient_id", "nhi_exact"} & context.keys()):
            started = time.monotonic()
            event_id = uuid4().hex
            outcome = "interrupted"
            try:
                result = await self._admit(text, capabilities, sources, limit, context)
                outcome = str(result.status)
                return result
            finally:
                logging.getLogger("pharmacy_mcp.audit").info(
                    "fhir_query id=%s outcome=%s elapsed_ms=%d",
                    event_id,
                    outcome,
                    int((time.monotonic() - started) * 1000),
                )
        return await self._admit(text, capabilities, sources, limit, context)

    async def _admit(
        self,
        text: str,
        capabilities: list[str] | None,
        sources: list[str] | None,
        limit: int,
        context: dict[str, object] | None,
    ) -> ServiceResult:
        if (
            context
            and ({"appearance", "photo", "imprint"} & context.keys())
            and (
                sources != ["tw-graph"]
                or set(context) != {"appearance"}
                or text != "appearance"
            )
        ):
            return ServiceResult(
                status=ResponseStatus.ERROR,
                data={"providers_queried": [], "provider_results": {}},
                errors=[
                    ErrorDetail(
                        code="invalid_appearance_context",
                        message="Use the local appearance intent only.",
                    )
                ],
            )
        # Never fan out a patient or TW Core context to public providers.
        if context and (
            "patient_id" in context or ("tw_core" in context and sources != ["fhir"])
        ):
            return ServiceResult(
                status=ResponseStatus.ERROR,
                data={"providers_queried": [], "provider_results": {}},
                errors=[
                    ErrorDetail(
                        code="invalid_fhir_context",
                        message="Use only fhir for TW Core. Patient context must come from the trusted host.",
                    )
                ],
            )
        if (
            context
            and ("nhi_exact" in context or "expected_atc" in context)
            and (
                sources != ["tw-nhi"]
                or not set(context) <= {"nhi_exact", "expected_atc"}
                or context.get("nhi_exact") is not True
                or (
                    "expected_atc" in context and not valid_atc(context["expected_atc"])
                )
                or not valid_code("nhi", text)
            )
        ):
            return ServiceResult(
                status=ResponseStatus.ERROR,
                data={"providers_queried": [], "provider_results": {}},
                errors=[
                    ErrorDetail(
                        code="invalid_nhi_context",
                        message="Use one NHI code with only tw-nhi and nhi_exact=true.",
                    )
                ],
            )
        if (
            context
            and ("expected_ingredients" in context or "vial_mg" in context)
            and (sources != ["tw-graph"] or context.get("expected_ingredients") is None)
        ):
            return ServiceResult(
                status=ResponseStatus.ERROR,
                data={"providers_queried": [], "provider_results": {}},
                errors=[
                    ErrorDetail(
                        code="invalid_composition_context",
                        message="Use expected_ingredients only with tw-graph.",
                    )
                ],
            )
        # On this event loop a non-contended acquire completes without yielding.
        # Reject overflow before spawning tasks. No unbounded backlog of agents.
        if self._slots.locked():
            return self._unavailable()
        async with self._slots:
            with host_slot(self.slot_dir) as admitted:
                if admitted is None:
                    return self._unavailable(configuration_error=True)
                if not admitted:
                    return self._unavailable()
                return await self._execute(text, capabilities, sources, limit, context)

    @staticmethod
    def _unavailable(*, configuration_error: bool = False) -> ServiceResult:
        return ServiceResult(
            status=ResponseStatus.ERROR,
            data={"providers_queried": [], "provider_results": {}},
            errors=[
                ErrorDetail(
                    code="query_capacity_unavailable"
                    if configuration_error
                    else "query_busy",
                    message="Shared query capacity unavailable."
                    if configuration_error
                    else "Shared query capacity reached.",
                    retryable=not configuration_error,
                )
            ],
        )

    async def _execute(
        self,
        text: str,
        capabilities: list[str] | None,
        sources: list[str] | None,
        limit: int,
        context: dict[str, object] | None,
    ) -> ServiceResult:
        requested_capabilities = tuple(
            QueryCapability(value)
            for value in (capabilities or [QueryCapability.SEARCH.value])
        )
        request = ProviderQuery(
            text=text,
            capabilities=requested_capabilities,
            limit=limit,
            context=context or {},
        )
        providers, missing = self.registry.resolve(
            source_ids=sources,
            capabilities=requested_capabilities,
        )

        errors = [
            ErrorDetail(
                code="provider_unavailable",
                message=f"Provider '{provider_id}' is not configured or registered.",
                provider=provider_id,
            )
            for provider_id in missing
        ]
        if not providers and not errors:
            errors.append(
                ErrorDetail(
                    code="no_matching_provider",
                    message="No configured provider supports these capabilities.",
                )
            )
        execution = {
            "provider_count": len(providers),
            "max_parallel": self.max_parallel,
            "max_inflight": self.max_inflight,
            "max_providers": self.max_providers,
            "provider_timeout_seconds": self.provider_timeout,
        }
        if len(providers) > self.max_providers:
            errors.append(
                ErrorDetail(
                    code="provider_budget_exceeded",
                    message=(
                        f"Query resolved {len(providers)} providers, exceeding the "
                        f"configured maximum of {self.max_providers}. Select fewer "
                        "sources or narrow the requested capabilities."
                    ),
                )
            )
            return ServiceResult(
                status=ResponseStatus.ERROR,
                data={
                    "query": text,
                    "capabilities": [item.value for item in requested_capabilities],
                    "providers_queried": [],
                    "providers_resolved": [
                        provider.descriptor.id for provider in providers
                    ],
                    "provider_results": {},
                    "execution": execution,
                },
                errors=errors,
            )

        semaphore = asyncio.Semaphore(self.max_parallel)
        results = await asyncio.gather(
            *(
                self._query_provider(provider, request, semaphore)
                for provider in providers
            )
        )
        provider_data: dict[str, object] = {}
        sources_out: list[SourceReference] = []
        warnings: list[str] = []
        saw_partial = False

        for result in results:
            if result.status is ResponseStatus.ERROR:
                errors.extend(result.errors)
                continue
            saw_partial = saw_partial or result.status is ResponseStatus.PARTIAL
            provider_data[result.provider_id] = result.data
            sources_out.extend(result.sources)
            warnings.extend(result.warnings)
            errors.extend(result.errors)

        if provider_data and (errors or saw_partial):
            status = ResponseStatus.PARTIAL
        elif errors:
            status = ResponseStatus.ERROR
        else:
            status = ResponseStatus.OK

        return ServiceResult(
            status=status,
            data={
                "query": text,
                "capabilities": [item.value for item in requested_capabilities],
                "providers_queried": [provider.descriptor.id for provider in providers],
                "provider_results": provider_data,
                "execution": execution,
            },
            sources=_deduplicate_sources(sources_out),
            warnings=warnings,
            errors=errors,
        )

    async def _query_provider(
        self,
        provider: KnowledgeProvider,
        request: ProviderQuery,
        semaphore: asyncio.Semaphore,
    ) -> ProviderResult:
        try:
            async with semaphore:
                return await asyncio.wait_for(
                    provider.query(request),
                    timeout=self.provider_timeout,
                )
        except TimeoutError:
            return ProviderResult(
                provider_id=provider.descriptor.id,
                status=ResponseStatus.ERROR,
                data=None,
                errors=[
                    ErrorDetail(
                        code="provider_timeout",
                        message=(
                            f"Provider exceeded the {self.provider_timeout:g}s timeout."
                        ),
                        provider=provider.descriptor.id,
                        retryable=True,
                    )
                ],
            )
        except Exception as exc:
            return ProviderResult(
                provider_id=provider.descriptor.id,
                status=ResponseStatus.ERROR,
                data=None,
                errors=[
                    ErrorDetail(
                        code="provider_error",
                        message=str(exc),
                        provider=provider.descriptor.id,
                        retryable=True,
                    )
                ],
            )


def _deduplicate_sources(sources: list[SourceReference]) -> list[SourceReference]:
    unique: dict[tuple[str, str | None, str | None], SourceReference] = {}
    for source in sources:
        unique[(source.provider, source.uri, source.version)] = source
    return list(unique.values())
