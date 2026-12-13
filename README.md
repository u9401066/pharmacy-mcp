# Pharmacy MCP Gateway

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/Model_Context_Protocol-server-00695C.svg)](https://modelcontextprotocol.io/)
[![License](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Documentation](https://img.shields.io/badge/docs-GitHub_Pages-00897B.svg)](https://u9401066.github.io/pharmacy-mcp/)

An MCP server and agent harness that makes pharmaceutical knowledge available
through one traceable query contract. It combines public drug APIs, Taiwan
TFDA/NHI data, hospital FHIR and inventory, organization databases, vector
search, files, fixed web documents, and a trusted PK/DDI simulation catalog.

[繁體中文](README.zh-TW.md) · [Documentation](https://u9401066.github.io/pharmacy-mcp/) · [Architecture](ARCHITECTURE.md)

> Version 1.0 prerelease. Reference data only; not medical advice or a replacement for
> a pharmacist, physician, or validated clinical decision-support system.

[Agent plugin, local snapshots and lifecycle evidence](docs/agent-plugin.md) · Codex and Claude Code

[Interaction mechanism graph](docs/architecture/ddi-evidence.md) · Use `ddi-evidence` to investigate interactions, conflicting findings and drug comparisons. 105 of 112 pairs link to original studies. Eight original endpoint gaps remain open. Comparisons describe pharmacology and study context. Clinical review is pending. See the [two workstreams](ROADMAP.md).

[Taiwan pharmacology profiles](docs/agent-plugin.md#tw-profile) link exact permits to ingredient mechanisms, P0 interaction studies, local product events and versioned US references. Use the explicit `tw-profile` source with a local tw-graph/2 snapshot. Uncertain product mappings stop interpretation.

[Taiwan structured search](docs/agent-plugin.md) uses the optional `tw-facts` source for indexed, unreviewed permit mappings and label observations. The [coverage report](docs/architecture/audits/tw-20261213-r4.json) separates links from extracted records.

[1.0.0a2 release preparation](docs/release-alpha2.md) · Local wheel and source build, data boundaries and migration steps.

## Why this gateway

- **One agent entry point:** `query_pharmacy` routes by capability or explicit
  source and isolates provider timeouts and failures.
- **Stable output:** every MCP tool returns `QueryResponse` v1.0 through a
  shared JSON Schema. Text is a deterministic `json`, `json_compact`, or
  `markdown` rendering; MCP `structuredContent` remains authoritative.
- **Agent constraint:** every tool carries forwarding rules and clients can load
  the `pharmacy-query-contract` MCP prompt.
- **Traceable compound results:** provider payloads, provenance, warnings, and
  errors remain distinct. Successful data survives as `partial` if another
  source fails.
- **Hospital-ready boundaries:** FHIR is read-only; file, SQL, vector, and web
  connectors are configured by operators instead of accepting arbitrary agent
  paths, SQL, endpoints, or URLs.
- **Drift detection:** an operator tool can probe 18 official API and
  dataset surfaces without downloading the large Taiwan datasets.
- **Deployable FastMCP:** use stdio locally or mount the same tool catalog over
  SSE/Streamable HTTP; service creation and the ASGI export remain lazy.
- **Auditable simulation:** trusted formulas include units, assumptions,
  limitations, provenance, fixtures, and fail-closed numerical validation.

## Quick start

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/u9401066/pharmacy-mcp.git
cd pharmacy-mcp
uv sync --all-extras
uv run pharmacy-mcp
```

Streamable HTTP and ASGI deployments use the same tools and output contract:

```bash
uv run pharmacy-mcp --transport streamable-http --host 127.0.0.1 --port 8000
uvicorn pharmacy_mcp.presentation.server:app --host 127.0.0.1 --port 8000
```

MCP client configuration:

```json
{
  "mcpServers": {
    "pharmacy": {
      "command": "uv",
      "args": ["run", "pharmacy-mcp"],
      "cwd": "/absolute/path/to/pharmacy-mcp"
    }
  }
}
```

Recommended tool call:

```json
{
  "query": "warfarin",
  "capabilities": ["identity", "label", "reimbursement", "formulary"],
  "sources": ["rxnorm", "dailymed", "tw-tfda", "tw-nhi", "local-formulary"],
  "limit": 10,
  "output_format": "json_compact",
  "locale": "zh-TW"
}
```

For a shell or non-MCP workflow:

```bash
uv run pharmacy-query warfarin \
  --source local-formulary \
  --capability formulary \
  --format json_compact
```

The Python API exposes the same contract through
`pharmacy_mcp.application.harness.PharmacyHarness`.

## Integrated knowledge

| Area | Shipped adapters |
|---|---|
| Public drug knowledge | RxNorm/RxClass; all seven openFDA drug endpoints; DailyMed; PubChem; MedlinePlus Connect; PubMed; ClinicalTrials.gov; ChEMBL; Open Targets |
| Taiwan | TFDA permits, official NHI monthly drug items, coverage rules and terminology |
| Hospital | FHIR R4/R5 medication, order, dispense, inventory and supply; bundled formulary |
| Organization data | PDF, DOC/DOCX, CSV, XLS/XLSX, Markdown, text, read-only SQLite, vector gateway, fixed HTTPS pages |
| PK/DDI simulation | Trusted formula catalog, concentration-time estimates, mechanistic CYP inhibition screening, formula resources and validation fixtures |
| Licensed catalog | DrugBank, FDB and Micromedex are discoverable but never scraped or presented as enabled without a license |

Call `list_knowledge_sources` for the runtime source of truth: capabilities,
implementation state, credential needs, and whether an adapter is registered.
See the [complete data-source catalog](docs/data-sources.md).

## Taiwan NHI and hospital setup

The NHI provider reads an operator-prepared monthly CSV index by default. TFDA and NHI execute independently. See
[Taiwan NHI compound queries](docs/taiwan-nhi.md).

Set `PHARMACY_MCP_FHIR_BASE_URL` to register the hospital adapter. Bearer tokens
are read from `SecretStr` settings, and patient resources are queried only when
an authorized caller explicitly supplies `context.patient_id`. Organization
connectors use similarly explicit allowlists. Start with [.env.example](.env.example),
[FHIR and inventory](docs/fhir.md), and [organization connectors](docs/connectors.md).

## Output and agent rules

The canonical top-level fields are:

```text
schema_version · status · data · sources · warnings · errors · meta
```

Unknown top-level fields are rejected. All 33 current tools, including
calculation and simulation tools, use this envelope. Agents must preserve all seven fields,
must not infer absent clinical facts, and must not flatten multiple providers
into one implied authority. See the [agent harness guide](docs/agent-harness.md)
and [response contract](docs/architecture/response-contract.md).

## Development

```bash
uv sync --locked --extra dev
git config --local core.hooksPath .githooks
# Stage only the intended changes first
git hook run pre-commit
```

[AGENTS.md](AGENTS.md) · [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

Apache License 2.0. Upstream datasets and commercial knowledge bases retain
their own terms, attribution requirements, and clinical-use restrictions.
