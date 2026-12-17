"""MCP Server configuration."""

from typing import Any, Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings."""

    model_config = SettingsConfigDict(
        env_prefix="PHARMACY_MCP_",
        env_file=".env",
        extra="ignore",
    )

    toolset: Literal["full", "agent"] = "full"

    # Public medication knowledge APIs
    rxnorm_base_url: str = "https://rxnav.nlm.nih.gov/REST"
    fda_base_url: str = "https://api.fda.gov"
    dailymed_base_url: str = "https://dailymed.nlm.nih.gov/dailymed/services"
    pubchem_base_url: str = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
    medlineplus_service_url: str = "https://connect.medlineplus.gov/service"
    pubmed_base_url: str = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
    ncbi_api_key: SecretStr | None = None
    ncbi_email: str | None = None
    clinical_trials_base_url: str = "https://clinicaltrials.gov/api/v2"
    chembl_base_url: str = "https://www.ebi.ac.uk/chembl/api/data"
    open_targets_graphql_url: str = (
        "https://api.platform.opentargets.org/api/v4/graphql"
    )

    # Hospital FHIR. The adapter is enabled only when a base URL is configured.
    fhir_base_url: str | None = None
    fhir_bearer_token: SecretStr | None = None
    fhir_version: Literal["R4", "R5"] = "R4"
    fhir_verify_tls: bool = True
    fhir_tw_core_only: bool = False
    fhir_timeout_seconds: float = 20.0
    fhir_medication_resources: str = "MedicationKnowledge,Medication"
    fhir_inventory_resources: str = "InventoryItem,InventoryReport,SupplyDelivery"

    # Optional organization SOAP/WCF medication source. Contract values stay in env.
    wcf_service_url: str | None = None
    wcf_soap_action: str | None = None
    wcf_operation: str | None = None
    wcf_namespace: str = "http://tempuri.org/"
    wcf_search_fields: list[str] = Field(default_factory=list)
    wcf_output_fields: list[str] = Field(default_factory=list)
    wcf_verify_tls: bool = True
    wcf_timeout_seconds: float = 60.0
    wcf_cache_ttl_seconds: int = 300
    wcf_max_bytes: int = 25 * 1024 * 1024
    wcf_max_records: int = 100_000

    # Local and organization knowledge connectors
    file_roots: str = "knowledge"
    file_max_bytes: int = 20 * 1024 * 1024
    file_max_files: int = 500
    sql_database_path: str | None = None
    sql_tables: list[dict[str, Any]] = Field(default_factory=list)
    vector_search_url: str | None = None
    vector_api_key: SecretStr | None = None
    vector_verify_tls: bool = True
    web_urls: list[str] = Field(default_factory=list)
    web_max_bytes: int = 2 * 1024 * 1024

    # Cache and upstream request settings
    cache_dir: str = ".cache"
    cache_ttl_seconds: int = 86400
    request_timeout: int = 30
    max_retries: int = 3
    provider_timeout_seconds: float = 20.0
    query_slot_dir: str | None = None
    query_max_inflight: int = Field(default=16, ge=1, le=512)
    fhir_max_parallel: int = Field(default=4, ge=1, le=64)
    provider_max_parallel: int = Field(default=6, ge=1, le=64)
    provider_max_per_query: int = Field(default=24, ge=1, le=100)

    # Taiwan NHI official monthly CSV index
    nhi_index_path: str = ".cache/nhi/drug-items.sqlite3"
    nhi_auto_download: bool = False
    tw_graph_path: str | None = None
    nhi_refresh_days: int = 7
    nhi_download_timeout_seconds: float = 300.0

    # Stable agent-facing response contract
    default_output_format: Literal["json", "json_compact", "markdown"] = "json"
    default_locale: str = "zh-TW"

    # MCP deployment settings
    transport: Literal["stdio", "sse", "streamable-http"] = "stdio"
    host: str = "127.0.0.1"
    port: int = 8000
    mount_path: str = "/"
    streamable_http_path: str = "/mcp"
    stateless_http: bool = False

    disclaimer: str = (
        "本資訊僅供參考、教育與工作流程支援，不構成醫療建議，也不得作為"
        "臨床決策的唯一依據。病人照護請諮詢合格醫療專業人員並使用經驗證的"
        "臨床系統。"
    )


settings = Settings()
