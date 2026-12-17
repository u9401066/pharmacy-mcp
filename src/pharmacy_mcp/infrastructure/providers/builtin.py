"""Adapters that expose existing services through the provider port."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from typing import Any

import httpx

from pharmacy_mcp.application.services.taiwan_drug import TaiwanDrugService
from pharmacy_mcp.config import settings
from pharmacy_mcp.domain.models.provider import (
    ProviderQuery,
    ProviderResult,
    QueryCapability,
)
from pharmacy_mcp.domain.models.response import (
    ErrorDetail,
    ResponseStatus,
    SourceReference,
)
from pharmacy_mcp.infrastructure.api.chembl import ChEMBLClient
from pharmacy_mcp.infrastructure.api.clinical_trials import ClinicalTrialsClient
from pharmacy_mcp.infrastructure.api.dailymed import DailyMedClient
from pharmacy_mcp.infrastructure.api.fda import FDAClient
from pharmacy_mcp.infrastructure.api.fhir import FHIRClient, FHIRSearchBatch
from pharmacy_mcp.infrastructure.api.medlineplus import MedlinePlusClient
from pharmacy_mcp.infrastructure.api.open_targets import OpenTargetsClient
from pharmacy_mcp.infrastructure.api.pubchem import PubChemClient
from pharmacy_mcp.infrastructure.api.pubmed import PubMedClient
from pharmacy_mcp.infrastructure.api.rxnorm import RxNormClient
from pharmacy_mcp.infrastructure.api.tw_core import search_tw_core
from pharmacy_mcp.infrastructure.knowledge.formulary import FormularyKnowledge
from pharmacy_mcp.infrastructure.providers.catalog import get_provider_descriptor


class RxNormKnowledgeProvider:
    """RxNorm concept and class lookup."""

    descriptor = get_provider_descriptor("rxnorm")

    def __init__(self, client: RxNormClient | None = None) -> None:
        self.client = client or RxNormClient()

    async def query(self, request: ProviderQuery) -> ProviderResult:
        concepts = await self.client.search_by_name(
            request.text, min(request.limit, 20)
        )
        data = [
            {
                "rxcui": concept.rxcui,
                "name": concept.name,
                "synonym": concept.synonym,
                "term_type": concept.tty,
            }
            for concept in concepts
        ]
        return ProviderResult(
            provider_id=self.descriptor.id,
            data=data,
            sources=[_source(self.descriptor.id)],
        )


class RxClassKnowledgeProvider:
    """Resolve RxNorm concepts and retrieve their real RxClass memberships."""

    descriptor = get_provider_descriptor("rxclass")

    def __init__(self, client: RxNormClient | None = None) -> None:
        self.client = client or RxNormClient()

    async def query(self, request: ProviderQuery) -> ProviderResult:
        concepts = await self.client.search_by_name(request.text, request.limit)
        class_results = await asyncio.gather(
            *(
                self.client.get_drug_class_memberships(concept.rxcui)
                for concept in concepts
            ),
            return_exceptions=True,
        )
        data: list[dict[str, object]] = []
        warnings: list[str] = []
        for concept, classes in zip(concepts, class_results, strict=True):
            if isinstance(classes, BaseException):
                warnings.append(f"RxClass lookup failed for RxCUI {concept.rxcui}")
                normalized_classes: list[dict[str, str | None]] = []
            else:
                normalized_classes = classes[:50]
            data.append(
                {
                    "rxcui": concept.rxcui,
                    "name": concept.name,
                    "term_type": concept.tty,
                    "classes": normalized_classes,
                }
            )

        return ProviderResult(
            provider_id=self.descriptor.id,
            status=ResponseStatus.PARTIAL if warnings else ResponseStatus.OK,
            data=data,
            sources=[_source(self.descriptor.id)],
            warnings=warnings,
        )


class OpenFDAKnowledgeProvider:
    """Capability-routed openFDA drug endpoints with bounded projections."""

    descriptor = get_provider_descriptor("openfda")

    def __init__(self, client: FDAClient | None = None) -> None:
        self.client = client or FDAClient()

    async def query(self, request: ProviderQuery) -> ProviderResult:
        requested = set(request.capabilities)
        jobs: list[tuple[str, Awaitable[list[dict[str, Any]]]]] = []
        label_capabilities = {
            QueryCapability.SEARCH,
            QueryCapability.LABEL,
            QueryCapability.DOSING,
            QueryCapability.SAFETY,
            QueryCapability.INTERACTION,
        }
        if requested.intersection(label_capabilities):
            jobs.append(
                (
                    "labels",
                    self.client.search_drug_labels(request.text, request.limit),
                )
            )
        if QueryCapability.ADVERSE_EVENT in requested:
            jobs.append(
                (
                    "adverse_events",
                    self.client.get_adverse_events(request.text, request.limit),
                )
            )
        if QueryCapability.NDC in requested:
            jobs.append(("ndc", self.client.search_ndc(request.text, request.limit)))
        if QueryCapability.RECALL in requested:
            jobs.append(
                ("recalls", self.client.search_recalls(request.text, request.limit))
            )
        if QueryCapability.APPROVAL in requested:
            jobs.append(
                (
                    "approvals",
                    self.client.search_approvals(request.text, request.limit),
                )
            )
        if QueryCapability.THERAPEUTIC_EQUIVALENCE in requested:
            jobs.append(
                (
                    "therapeutic_equivalence",
                    self.client.search_orange_book(request.text, request.limit),
                )
            )
        if QueryCapability.SHORTAGE in requested:
            jobs.append(
                (
                    "shortages",
                    self.client.search_shortages(request.text, request.limit),
                )
            )

        results = await asyncio.gather(
            *(job for _, job in jobs),
            return_exceptions=True,
        )
        data: dict[str, object] = {}
        warnings: list[str] = []
        errors: list[ErrorDetail] = []
        sources: list[SourceReference] = []
        for (name, _), result in zip(jobs, results, strict=True):
            if isinstance(result, BaseException):
                warnings.append(f"openFDA {name} endpoint failed")
                errors.append(
                    ErrorDetail(
                        code="openfda_endpoint_error",
                        message=f"The openFDA {name} endpoint was unavailable.",
                        provider=self.descriptor.id,
                        retryable=True,
                    )
                )
                continue
            data[name] = _project_openfda(name, result)
            sources.append(
                SourceReference(
                    provider=self.descriptor.id,
                    title=f"openFDA drug {name}",
                    uri=f"{self.client.base_url}/drug/{_OPENFDA_ENDPOINTS[name]}.json",
                )
            )

        if not jobs:
            warnings.append("No openFDA capability matched this query")
        successful = len(data)
        if errors and not successful:
            status = ResponseStatus.ERROR
        elif errors or warnings:
            status = ResponseStatus.PARTIAL
        else:
            status = ResponseStatus.OK
        return ProviderResult(
            provider_id=self.descriptor.id,
            status=status,
            data=data,
            sources=sources or [_source(self.descriptor.id)],
            warnings=warnings,
            errors=errors,
        )


class DailyMedKnowledgeProvider:
    """DailyMed current Structured Product Label search."""

    descriptor = get_provider_descriptor("dailymed")

    def __init__(self, client: DailyMedClient | None = None) -> None:
        self.client = client or DailyMedClient()

    async def query(self, request: ProviderQuery) -> ProviderResult:
        data = await self.client.search_spls(request.text, request.limit)
        return ProviderResult(
            provider_id=self.descriptor.id,
            data=data,
            sources=[_source(self.descriptor.id)],
        )


class PubChemKnowledgeProvider:
    """PubChem chemical identity and calculated-property lookup."""

    descriptor = get_provider_descriptor("pubchem")

    def __init__(self, client: PubChemClient | None = None) -> None:
        self.client = client or PubChemClient()

    async def query(self, request: ProviderQuery) -> ProviderResult:
        data = await self.client.get_compound_by_name(request.text)
        return ProviderResult(
            provider_id=self.descriptor.id,
            data=data,
            sources=[_source(self.descriptor.id)],
        )


class MedlinePlusKnowledgeProvider:
    """MedlinePlus patient-education lookup by English medication name."""

    descriptor = get_provider_descriptor("medlineplus-connect")

    def __init__(self, client: MedlinePlusClient | None = None) -> None:
        self.client = client or MedlinePlusClient()

    async def query(self, request: ProviderQuery) -> ProviderResult:
        data = await self.client.search_medication(drug_name=request.text)
        return ProviderResult(
            provider_id=self.descriptor.id,
            data=data[: request.limit],
            sources=[_source(self.descriptor.id)],
        )


class PubMedKnowledgeProvider:
    """PubMed citation discovery for explicit literature queries."""

    descriptor = get_provider_descriptor("pubmed")

    def __init__(self, client: PubMedClient | None = None) -> None:
        self.client = client or PubMedClient()

    async def query(self, request: ProviderQuery) -> ProviderResult:
        data = await self.client.search_articles(request.text, request.limit)
        return ProviderResult(
            provider_id=self.descriptor.id,
            data=data,
            sources=[_source(self.descriptor.id)],
        )


class ClinicalTrialsKnowledgeProvider:
    """ClinicalTrials.gov intervention-study discovery."""

    descriptor = get_provider_descriptor("clinical-trials-gov")

    def __init__(self, client: ClinicalTrialsClient | None = None) -> None:
        self.client = client or ClinicalTrialsClient()

    async def query(self, request: ProviderQuery) -> ProviderResult:
        data = await self.client.search_studies(request.text, request.limit)
        return ProviderResult(
            provider_id=self.descriptor.id,
            data=data,
            sources=[_source(self.descriptor.id)],
        )


class ChEMBLKnowledgeProvider:
    """ChEMBL identity, mechanism, target, and bioactivity adapter."""

    descriptor = get_provider_descriptor("chembl")

    def __init__(self, client: ChEMBLClient | None = None) -> None:
        self.client = client or ChEMBLClient()

    async def query(self, request: ProviderQuery) -> ProviderResult:
        molecules = await self.client.search_molecules(request.text, request.limit)
        identifiers = [
            molecule["chembl_id"]
            for molecule in molecules[:3]
            if isinstance(molecule.get("chembl_id"), str)
        ]
        requested = set(request.capabilities)
        jobs: list[tuple[str, str, Awaitable[list[dict[str, Any]]]]] = []
        for identifier in identifiers:
            if requested.intersection(
                {QueryCapability.TARGET, QueryCapability.INDICATION}
            ):
                jobs.append(
                    (
                        "mechanisms",
                        identifier,
                        self.client.get_mechanisms(identifier, min(request.limit, 20)),
                    )
                )
            if QueryCapability.BIOACTIVITY in requested:
                jobs.append(
                    (
                        "activities",
                        identifier,
                        self.client.get_activities(identifier, min(request.limit, 20)),
                    )
                )

        data: dict[str, object] = {"molecules": molecules}
        warnings: list[str] = []
        grouped: dict[str, dict[str, list[dict[str, Any]]]] = {}
        if jobs:
            results = await asyncio.gather(
                *(operation for _, _, operation in jobs),
                return_exceptions=True,
            )
            for (kind, identifier, _), result in zip(jobs, results, strict=True):
                if isinstance(result, BaseException):
                    warnings.append(f"ChEMBL {kind} lookup failed for {identifier}")
                    continue
                grouped.setdefault(kind, {})[identifier] = result
        data.update(grouped)
        return ProviderResult(
            provider_id=self.descriptor.id,
            status=ResponseStatus.PARTIAL if warnings else ResponseStatus.OK,
            data=data,
            sources=[_source(self.descriptor.id)],
            warnings=warnings,
        )


class OpenTargetsKnowledgeProvider:
    """Open Targets drug mechanisms and indication adapter."""

    descriptor = get_provider_descriptor("open-targets")

    def __init__(self, client: OpenTargetsClient | None = None) -> None:
        self.client = client or OpenTargetsClient()

    async def query(self, request: ProviderQuery) -> ProviderResult:
        data = await self.client.search_drugs(request.text, request.limit)
        return ProviderResult(
            provider_id=self.descriptor.id,
            data=data,
            sources=[_source(self.descriptor.id)],
        )


class FHIRKnowledgeProvider:
    """Hospital medication, formulary, patient-order, and inventory adapter."""

    descriptor = get_provider_descriptor("fhir")

    def __init__(self, client: FHIRClient | None = None) -> None:
        self.client = client or FHIRClient()

    async def inspect_capabilities(self) -> dict[str, Any]:
        """Inspect the server contract without exposing authentication material."""

        return await self.client.inspect_capabilities()

    async def query(self, request: ProviderQuery) -> ProviderResult:
        if "patient_id" in request.context or (
            settings.fhir_tw_core_only and "tw_core" not in request.context
        ):
            return _fhir_error("invalid_fhir_context")
        if "tw_core" in request.context:
            try:
                projected = await search_tw_core(
                    self.client, request.context, request.text, request.limit
                )
            except PermissionError:
                return _fhir_error("fhir_access_denied")
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in {401, 403}:
                    return _fhir_error("fhir_access_denied")
                return _fhir_error("fhir_upstream_error")
            except httpx.HTTPError:
                return _fhir_error("fhir_upstream_error")
            except (KeyError, AttributeError, ValueError, TypeError):
                return _fhir_error("fhir_contract_mismatch")
            return ProviderResult(
                provider_id="fhir",
                status=ResponseStatus.PARTIAL,
                data=projected,
                warnings=[
                    "僅列本頁可辨識的代碼候選，須另查本機版本與映射。不能推定實際服藥或可替代性。"
                ],
                sources=[
                    SourceReference(
                        provider="fhir",
                        title="FHIR R4 search",
                        uri=self.client.base_url,
                        version="4.0.1",
                    )
                ],
            )
        requested = set(request.capabilities)
        jobs: list[tuple[str, Awaitable[FHIRSearchBatch]]] = []
        if requested.intersection(
            {
                QueryCapability.SEARCH,
                QueryCapability.IDENTITY,
                QueryCapability.FORMULARY,
            }
        ):
            jobs.append(
                (
                    "medications",
                    self.client.search_medications(request.text, request.limit),
                )
            )
        if QueryCapability.INVENTORY in requested:
            jobs.append(
                ("inventory", self.client.search_inventory(request.text, request.limit))
            )

        data: dict[str, object] = {
            "fhir_version": self.client.fhir_version,
            "server": self.client.base_url,
        }
        warnings: list[str] = []
        if jobs:
            results = await asyncio.gather(
                *(job for _, job in jobs),
                return_exceptions=True,
            )
            for (name, _), result in zip(jobs, results, strict=True):
                if isinstance(result, BaseException):
                    warnings.append(f"{name} query failed ({type(result).__name__})")
                    continue
                batch = result
                if not isinstance(batch, FHIRSearchBatch):
                    warnings.append(f"{name} returned an invalid adapter result")
                    continue
                data[name] = batch.resources
                warnings.extend(batch.warnings)
        else:
            warnings.append("No FHIR capability matched this query")

        return ProviderResult(
            provider_id=self.descriptor.id,
            status=ResponseStatus.PARTIAL if warnings else ResponseStatus.OK,
            data=data,
            sources=[
                SourceReference(
                    provider="fhir",
                    title="Configured hospital FHIR server",
                    uri=self.client.base_url,
                    version=self.client.fhir_version,
                )
            ],
            warnings=warnings,
        )


class TFDAPermitProvider:
    descriptor = get_provider_descriptor("tw-tfda")

    def __init__(self, service: TaiwanDrugService | None = None) -> None:
        self.service = service or TaiwanDrugService()

    async def query(self, request: ProviderQuery) -> ProviderResult:
        data = await self.service.search_tfda_drug(request.text, limit=request.limit)
        return ProviderResult(
            provider_id=self.descriptor.id,
            data=data,
            sources=[_source(self.descriptor.id)],
        )


class NHIProvider:
    descriptor = get_provider_descriptor("tw-nhi")

    def __init__(self, service: TaiwanDrugService | None = None) -> None:
        self.service = service or TaiwanDrugService()

    async def query(self, request: ProviderQuery) -> ProviderResult:
        exact = request.context.get("nhi_exact") is True
        if exact:
            data = await self.service.resolve_nhi_code(request.text)
        else:
            data = await self.service.search_nhi_drugs(
                request.text, limit=request.limit
            )
        info = data["index"]
        info.pop("database_path", None)
        if not info.get("fresh"):
            return ProviderResult(
                provider_id=self.descriptor.id,
                status=ResponseStatus.ERROR,
                data=None,
                errors=[
                    ErrorDetail(
                        code="index_stale"
                        if info.get("ready")
                        else "index_unavailable",
                        provider=self.descriptor.id,
                        message="A fresh NHI snapshot is required.",
                    )
                ],
            )
        source = _source(self.descriptor.id)
        source.version = info["sha256"]
        if (
            exact
            and data["resolution"] == "exact"
            and "expected_atc" in request.context
        ):
            expected = request.context["expected_atc"]
            data["expected_atc"] = expected
            actual = data["results"][0].get("atc_code")
            if not actual or actual != expected:
                data.update(
                    resolution="atc_conflict" if actual else "atc_missing",
                    observed_atc=actual,
                    results=[],
                    result_count=0,
                )
        if exact and data["resolution"] != "exact":
            data["next_action"] = {"type": "verify_coding", "retry_same_query": False}
            return ProviderResult(
                provider_id=self.descriptor.id,
                status=ResponseStatus.PARTIAL,
                data=data,
                sources=[source],
                warnings=[
                    "No unique current NHI record meeting all requested checks. Stop product identification."
                ],
            )
        return ProviderResult(
            provider_id=self.descriptor.id,
            data=data,
            sources=[source],
            warnings=[
                "A listed item does not establish patient eligibility or availability."
            ],
        )


class FormularyKnowledgeProvider:
    """Local hospital-formulary adapter."""

    descriptor = get_provider_descriptor("local-formulary")

    def __init__(self, formulary: FormularyKnowledge | None = None) -> None:
        self.formulary = formulary or FormularyKnowledge()

    async def query(self, request: ProviderQuery) -> ProviderResult:
        items = self.formulary.search(request.text, request.limit)
        return ProviderResult(
            provider_id=self.descriptor.id,
            data=[item.to_dict() for item in items],
            sources=[_source(self.descriptor.id)],
        )


def _source(provider_id: str) -> SourceReference:
    descriptor = get_provider_descriptor(provider_id)
    return SourceReference(
        provider=descriptor.id,
        title=descriptor.title,
        uri=descriptor.documentation_url,
    )


_OPENFDA_ENDPOINTS = {
    "labels": "label",
    "adverse_events": "event",
    "ndc": "ndc",
    "recalls": "enforcement",
    "approvals": "drugsfda",
    "therapeutic_equivalence": "orangebook",
    "shortages": "shortages",
}


def _project_openfda(name: str, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    projectors = {
        "labels": _project_label,
        "adverse_events": _project_adverse_event,
        "ndc": _project_ndc,
        "recalls": _project_recall,
        "approvals": _project_approval,
        "therapeutic_equivalence": _project_orange_book,
        "shortages": _project_shortage,
    }
    return [projectors[name](record) for record in records]


def _openfda(record: dict[str, Any], field: str) -> object:
    values = record.get("openfda", {})
    value = values.get(field, []) if isinstance(values, dict) else []
    return _bounded_values(value, max_items=20, max_chars=500)


def _project_label(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "brand_name": _openfda(record, "brand_name"),
        "generic_name": _openfda(record, "generic_name"),
        "manufacturer": _openfda(record, "manufacturer_name"),
        "route": _openfda(record, "route"),
        "indications_and_usage": _bounded_values(record.get("indications_and_usage")),
        "dosage_and_administration": _bounded_values(
            record.get("dosage_and_administration")
        ),
        "contraindications": _bounded_values(record.get("contraindications")),
        "warnings": _bounded_values(
            record.get("warnings_and_cautions", record.get("warnings", []))
        ),
        "adverse_reactions": _bounded_values(record.get("adverse_reactions")),
        "drug_interactions": _bounded_values(record.get("drug_interactions")),
    }


def _project_adverse_event(record: dict[str, Any]) -> dict[str, Any]:
    patient = record.get("patient", {})
    patient = patient if isinstance(patient, dict) else {}
    reactions = patient.get("reaction", [])
    drugs = patient.get("drug", [])
    reactions = reactions if isinstance(reactions, list) else []
    drugs = drugs if isinstance(drugs, list) else []
    return {
        "safety_report_id": record.get("safetyreportid"),
        "receipt_date": record.get("receiptdate"),
        "serious": record.get("serious"),
        "reactions": [
            item.get("reactionmeddrapt")
            for item in reactions[:20]
            if isinstance(item, dict) and item.get("reactionmeddrapt")
        ],
        "medicinal_products": [
            item.get("medicinalproduct")
            for item in drugs[:20]
            if isinstance(item, dict) and item.get("medicinalproduct")
        ],
    }


def _project_ndc(record: dict[str, Any]) -> dict[str, Any]:
    fields = (
        "product_ndc",
        "generic_name",
        "brand_name",
        "labeler_name",
        "dosage_form",
        "route",
        "active_ingredients",
        "marketing_category",
        "marketing_start_date",
        "marketing_end_date",
        "listing_expiration_date",
    )
    projected = {field: record.get(field) for field in fields}
    projected["active_ingredients"] = _bounded_records(
        record.get("active_ingredients"),
        fields=("name", "strength"),
        max_items=20,
    )
    return projected


def _project_recall(record: dict[str, Any]) -> dict[str, Any]:
    fields = (
        "recall_number",
        "status",
        "classification",
        "product_description",
        "reason_for_recall",
        "recalling_firm",
        "report_date",
        "distribution_pattern",
    )
    return {field: record.get(field) for field in fields}


def _project_approval(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "application_number": record.get("application_number"),
        "sponsor_name": record.get("sponsor_name"),
        "products": _bounded_records(
            record.get("products"),
            fields=(
                "product_number",
                "brand_name",
                "dosage_form",
                "route",
                "marketing_status",
                "reference_drug",
                "reference_standard",
                "te_code",
                "active_ingredients",
            ),
        ),
        "submissions": _bounded_records(
            record.get("submissions"),
            fields=(
                "submission_type",
                "submission_number",
                "submission_status",
                "submission_status_date",
                "review_priority",
                "submission_class_code",
                "submission_class_code_description",
            ),
        ),
        "brand_name": _openfda(record, "brand_name"),
        "generic_name": _openfda(record, "generic_name"),
    }


def _project_orange_book(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "approval_date": record.get("approval_date"),
        "product_number": record.get("product_number"),
        "products": _bounded_records(
            record.get("products"),
            fields=(
                "brand_name",
                "active_ingredients",
                "application_name",
                "application_full_name",
                "application_type",
                "application_number",
                "reference_listed_drug",
                "reference_standard",
                "marketing_status",
                "dosage_form",
                "route",
                "te_code",
            ),
        ),
    }


def _project_shortage(record: dict[str, Any]) -> dict[str, Any]:
    fields = (
        "package_ndc",
        "generic_name",
        "proprietary_name",
        "company_name",
        "presentation",
        "availability",
        "shortage_reason",
        "therapeutic_category",
        "dosage_form",
        "strength",
        "status",
        "update_date",
        "initial_posting_date",
        "related_info",
        "related_info_link",
    )
    projected = {field: record.get(field) for field in fields}
    for field in ("strength", "therapeutic_category"):
        projected[field] = _bounded_values(
            projected[field], max_items=20, max_chars=500
        )
    return projected


def _bounded_values(
    value: object,
    *,
    max_items: int = 3,
    max_chars: int = 4_000,
) -> list[object]:
    values = value if isinstance(value, list) else []
    return [
        item[:max_chars] if isinstance(item, str) else item
        for item in values[:max_items]
    ]


def _bounded_records(
    value: object,
    *,
    fields: tuple[str, ...],
    max_items: int = 10,
) -> list[dict[str, object]]:
    values = value if isinstance(value, list) else []
    return [
        {field: item.get(field) for field in fields}
        for item in values[:max_items]
        if isinstance(item, dict)
    ]


def _fhir_error(code: str) -> ProviderResult:
    return ProviderResult(
        provider_id="fhir",
        status=ResponseStatus.ERROR,
        data=None,
        errors=[
            ErrorDetail(
                provider="fhir",
                code=code,
                message="FHIR search stopped. Verify host authorization, capability and product coding.",
                retryable=code == "fhir_upstream_error",
            )
        ],
    )
