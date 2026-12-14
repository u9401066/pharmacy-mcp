# Pharmacy MCP · Drug evidence for AI agents

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/Model_Context_Protocol-server-00695C.svg)](https://modelcontextprotocol.io/)
[![FHIR R4/R5](https://img.shields.io/badge/FHIR-R4%20%7C%20R5-E34A6F.svg)](https://hl7.org/fhir/)
[![License](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Documentation](https://img.shields.io/badge/docs-GitHub_Pages-00897B.svg)](https://u9401066.github.io/pharmacy-mcp/)

![Pharmacy MCP Gateway routes one bounded query to FHIR, public APIs, and organization knowledge](docs/assets/pharmacy-mcp-hero.svg)

Pharmacy helps agents trace a Taiwan product to its ingredients, investigate
interaction mechanisms and check what the underlying studies actually measured.
The plugin uses the MCP SDK. CLI, Python and MCP share the same evidence rules.

**When to use it.** A general pharmacology explanation can stand on its own.
Use Pharmacy when the answer depends on an exact permit, a dated product event,
a comparison across drugs or conflicting studies. Preserve uncertainty when
a mapping or endpoint is missing.

**Data readiness.** The [phase 4 handoff](evals/phase4/readiness.md) distinguishes installed evidence from local Taiwan indexes. The [completeness check](docs/curation.md) reports incomplete coverage. Taiwan indexes require a separate local build.

**Does the plugin improve answers?** This is still unverified. Our
[Agent evaluation plan](docs/agent-evaluation.md) compares the same tasks with
and without Pharmacy, tracking accuracy, omissions, citation support, safe
stopping and cost. See the [maintenance roadmap](ROADMAP.md).

[Taiwan FHIR integration](docs/fhir.md) covers TW Core medication codes, host-scoped patient searches and shared query limits. The integration tests use real HTTP on loopback with synthetic records. Preserve `context.nhi_exact=true` for a local read-only NHI lookup. Multiple distinct active records stop identification. Hospital authorization and capacity remain unverified.
Linux workers can share a fixed number of query slots on one host. See [deployment and limits](docs/fhir.md#同主機多程序共用名額).
Trusted hosts can bind a site code map to an individual grant. Version-specific Medication reads require explicit permission and advertised vread support.

[Phase 1](evals/README.md) has 100 candidates across nine categories with separate source locators and scoring criteria. [Scoring and readiness](evals/phase1/readiness.md) document the pending independent review and controlled runs.
See the [phase 2 handoff](evals/phase2/readiness.md) for independent source review and per-task checks.

[Ycole](docs/curation.md#ycole) resolves seven ingredients for the granules and flags an extra ingredient on the tablet label. Coverage rose from 1,208 to 1,209 of 1,402 permits, leaving 193 unresolved.

[Supermon](docs/curation.md#supermon) links nine ingredients to one permit and keeps micrograms separate from milligrams. Coverage rose from 1,207 to 1,208 of 1,402 permits, leaving 194 unresolved.

[EU labels and study endpoints](docs/architecture/ddi-evidence.md#endpoint-scope) distinguish class warnings, historical contraindications and measured results for five pairs. Seven pairs still lack a matching PMID.

[Caffeine receptor studies and borneol](docs/curation.md#receptor-studies) distinguish A1 tracer displacement from A2A occupancy. Two powders stop on unresolved stereochemistry or a conflicting ingredient list.

[Caffeine and quinolones](docs/architecture/ddi-evidence.md#caffeine) link four human studies to a Taiwan combination. Compare antibiotics only within a shared crossover protocol. The original cohort stays at 106/113 linked pairs, with 110/117 after expansion.

[Nested extracts](docs/curation.md#nested-extract) keep seven raw inputs separate from the extract and five molecular queries. A second permit stops at a three-sachet label. Coverage reaches 1,207/1,402.

[Packaged evidence](docs/curation.md#profile-archive) keeps interaction files and Taiwan profiles in one lossless archive. Use read_batch for installed data and ddi_batch_names for the ordered interaction batches.

[Extracts and declared equivalents](docs/curation.md#mixed-formulas) separate seven herbal materials from five molecular queries in a 12-row product. Two other permits stop on a unit conflict or an unresolved spelling. Coverage reaches 1,206/1,402.

[Licorice extract review](docs/curation.md#extract-recheck) records 14 unresolved permits including a packaging name discrepancy and a missing night-tablet amount.

[Two Kaigen products](docs/curation.md#botanical-powders) distinguish botanical powders from individual compounds. Both retain discrepancies between unit and daily amounts. Coverage reaches 1,205/1,402.

[Capsule shell evidence](docs/curation.md#capsule-shell) separates six active ingredients from five shell materials. Coverage reaches 1,203/1,402. A separate caplet stops on conflicting ascorbic acid amounts.

[History restoration](docs/curation.md#固定分母驗收) covers 54 frozen reports from versions 3 through 56. Run `tw_gap_history.py plan` to check the pinned history and individual permit changes before appending batches.

[Prepared materials](docs/curation.md#prepared-materials) separate 209.91 mg of a registered preparation from 200 mg of acetaminophen per capsule. Coverage reaches 1,202/1,402. A powder with an unresolved coating stays on hold.

[Glycyrrhizic acid](docs/curation.md#experimental-binding) adds one verified ingredient mapping to the fixed cohort (1,201/1,402). Two experimental studies retain their scope. A different product stops at an additional ingredient on the insert.

The source distribution and wheel now share a [lossless profile archive](docs/curation.md#profile-archive). Each release checks every reconstructed batch against the staged originals.

[Voriconazole lookup](docs/curation.md#voriconazole) links seven tablet and two vial permits to the interaction graph. Two amount discrepancies and one unresolved version stop the lookup. This separate cohort moved from 0 to 9 of 12.

[Permit, ingredient and DOI lookup](docs/architecture/ddi-evidence.md#doi) returns the same published interaction signal with the limits on causality, incidence and exposure.

[Acetaminophen and warfarin](docs/architecture/ddi-evidence.md#warfarin-inr) now link to four randomized trial abstracts. The tool separates study exposures from product labeling and does not estimate individual bleeding risk. Linked pairs remain 105/112 on the frozen cohort and reach 106/113 overall.

[Daily totals](docs/curation.md#daily-total) preserve the six-tablet basis for eight components and keep a separate record of conflicting Neusilin label values. Fixed coverage reached 1,200/1,402 (85.59%).

[Microcapsules](docs/curation.md#microcaps) preserve both registered rows and distinguish preparation mass from active strength. The agent queries acetaminophen once. Fixed coverage reached 1,199/1,402 (85.52%).

[Emblaveo vial evidence](docs/antibiotic-handoff.md#salt-equivalence) distinguishes active avibactam from its sodium salt and reconstituted concentration. The permit-level stop remains in force.

[Common actives and conflicting strengths](docs/curation.md#common-actives) show how six flavors yield five ingredient queries from 30 rows and why conflicting package and insert strengths stop a lookup. Fixed coverage reached 1,198/1,402 (85.45%).

[Unit evidence](docs/curation.md#unit-evidence) separates per-gram registration from per-pack content and traces per-mL, tablet and capsule amounts. Eight of 17 reviews resolved ambiguity, bringing fixed coverage to 1,194/1,402 (85.16%).

[Package reviews](docs/curation.md#package-reviews) add three liquid formulations, bringing fixed coverage to 1,186/1,402. Five package discrepancies and two unresolved ASTRAZAN annotations remain visible.

[Product reviews](docs/curation.md#product-reviews) resolve one of four products sharing a methylephedrine code and retain a separate gelatin weight discrepancy. Coverage reached 1,183/1,402.

[Kanzeton solution](docs/curation.md#shared-liquid) reports shared strengths per mL across three flavors. Six TFDA panels corroborate the insert. All 18 rows remain separate. Coverage reached 1,182/1,402.

[Release data](docs/curation.md) now stores Taiwan profile batches in one XZ member in the wheel. The source distribution retains individual JSON files and the release audit checks every original byte.

[Rivaroxaban and itraconazole](docs/curation.md#oral-units) add 29/29 and 2/5 permit mappings. Three products retain explicit stops for missing mechanisms or a mismatched insert.

[Repeated tablet rows](docs/curation.md#repeated-tablets) now preserve all ten registrations across three permits and return one shared strength per tablet. The fixed cohort moves from 1,178 to 1,181/1,402.

[Three edoxaban permits](docs/curation.md#edoxaban) now distinguish registered salt mass from free base and link to factor Xa inhibition. The separate series moves from 0 to 3/3. The fixed cohort remains at 1,178/1,402.

[Study tables](docs/ddi-pk-tables.md) add 76 endpoint rows across 19 pairs to ingredient and Taiwan permit queries. Route-specific denominators and disputed estimates stay separate. All six signals remain unresolved.

[Profile v36](docs/curation.md) maps four more oral liquids for 1,178/1,402 permits (84.02%). Queries preserve the labeled volume, keep flavors separate and leave glycyrrhizin content unknown.

[Profile v35](docs/agent-plugin.md#tw-profile) supports separate day and night queries on three of eight combination packs. A verified pack weight brings whole-permit coverage to 1,174/1,402 (83.74%).

[Profile v34](docs/curation.md) maps 1,173/1,402 permits (83.67%). Agents can inspect conflicting product or ingredient names from TFDA registrations, inserts and packaging before comparing medicines.

[Profile v33](docs/curation.md) verifies three more products for 1,171/1,402 permits (83.52%). Queries retain conflicting senega units, different structure keys for two similar names, and the stated weight of coated vitamin C.

[Source distributions](docs/curation.md) can reconstruct the expanded v3 cohort and v4–43 gap reports. Release checks compare all 41 files with their frozen originals and recompute the 40 consecutive changes.

[Profile v32](docs/curation.md) verifies seven aspirin aluminum products for 1,168/1,402 permits (83.31%). Salt mass stays separate from aspirin. Two distinct GSRS records explain a PubChem synonym conflict.

[Profile v31](docs/curation.md) resolves 3 of 25 previously ambiguous products and documents 22 stops. Coverage reaches 1,161/1,402 (82.81%). Permit 048683 keeps day and night tablets separate.

[Interaction evidence](docs/architecture/ddi-evidence.md) adds trials E3810-A001-102 and CVT 3011. A digoxin dose discrepancy between the trial and the Aciphex label triggers `do_not_infer_dose` in both pair and Taiwan permit queries.

[Profile v30](docs/curation.md) verifies five product-specific name mappings for 1,158/1,402 permits (82.60%). Permit 039056 keeps 0.84 and 0.83 mg per tablet separate and stops before mechanism or interaction lookup.

[Profile v29](docs/curation.md) adds seven combinations for 1,153/1,402 permits (82.24%). Compare the labeled unit amounts in 023984 and 055944. The salt in 041790 remains unresolved.

[Profile v28](docs/curation.md) links Japanese and Taiwanese ingredient evidence for three cough medicines. Eleven combinations still need product checks. Coverage remains 1,146/1,402.

[Profile v27](docs/curation.md) adds 16 product mappings, reaching 1,146/1,402 (81.74%). The 6 mg/mL in permit 011195 refers to the extract. Glycyrrhizin content is unknown. Automated interaction queries exclude this material.

[Profile v26](docs/curation.md) compares all indexed inserts for 19 permits. It distinguishes the shared ingredient of two tablet colors (013666) from conflicting product titles (031388). Nine new mappings bring the total to 1,130/1,402 (80.60%).

[Profile v25](docs/curation.md) checks 28 PDFs and adds seven formulations, reaching 1,121/1,402 (79.96%). Permit 036487 flags different antihistamines in the registry and label. Permit 050166 preserves separate day and night tablets.

[Profile v24](docs/curation.md) links the embedded image on permit 032026 to six ingredients per capsule. Coverage reaches 1,114/1,402 (79.46%), leaving 288 unresolved.

[Profile v23](docs/curation.md) checks 41 HTML labels and adds eight verified formulations, reaching 1,113/1,402 (79.39%). Permits 047807 and 055055 return separate day and night columns and stop combined inference.

[Profile v22](docs/curation.md) verifies 5 of 12 combinations, reaching 1,105/1,402 (78.82%). Permit 011850 has five ingredients per mL. Permit 039645 still stops on a salt discrepancy.

[Profile v21](docs/curation.md) identifies three salts and flags registry and label discrepancies for 034273 and 039645. Coverage remains 1,100 of 1,402.

[Profile v20](docs/curation.md) verifies four more combinations, reaching 1,100 of 1,402 permits (78.46%). Permit 030564 preserves the two-capsule basis. 302 remain unresolved.

[Profile v19](docs/curation.md) adds seven ingredient records and two synonym codes. Coverage reached 1,096 of 1,402 permits (78.17%). 306 remain unresolved, including a salt conflict for 039645.

[A review of 23 permits](docs/curation.md) flags a salt conflict for 039645 and separates formulation mass from ingredient mass for 024428.

[Profile v18](docs/curation.md) adds 27 unreviewed image-based formulas, bringing coverage to 1,092 of 1,402 permits (77.89%). Agents can retrieve the reasons for 11 stops. 310 permits remain unresolved.

[Page transcriptions](docs/curation.md) track 38 image-only TFDA files. The narrative and ingredient list disagree for permit 031762, so mapping stops.

[Profile v17](docs/curation.md) verified ten more combinations, reaching 1,065 of 1,402 permits (75.96%). Permit 041827 passes. A strength discrepancy blocks 041828. 337 permits remain unresolved.

[Profile v16](docs/curation.md) resolved 18 of 32 combinations after ingredient identification. Coverage reached 1,055 of 1,402 permits (75.25%). Permit 026510 preserves 48 rows across six groups with eight shared ingredients per capsule.

[Profile v15](docs/curation.md) separates salt identity, biochemical roles and receptor activity. Coverage reached 1,037 of 1,402 permits (73.97%). 365 remain unresolved.

[Grouped formulations](docs/curation.md) preserve all four rows for permit 011929 and return two shared ingredients without adding strengths. This batch resolved 14 permits.

[Antibiotic lookup](docs/antibiotic-handoff.md) supports 37 exact names. Among 82 active entries, 44 yield candidates using catalog ATCs and 52 with independent screening. Clinical suitability is unassessed.

[Local r11](docs/curation.md) adds four whole-field antibiotic indications with their restrictions. Permit mappings increase by 248 and label candidates cover eight additional permits.

[Complete formulas v13](docs/curation.md) add 22 individually verified Taiwan compositions. Profiles cover 1,019 of 1,402 permits with 383 unresolved. The 60 five- or six-ingredient exceptions are permit-specific.

[Ingredient profiles v12](docs/curation.md) map 997 of 1,402 permits, up from 982. Manufacturer component roles retain unknown molecular targets. 405 permits remain unresolved.

[FDA reviews](docs/architecture/ddi-evidence.md) cover six human PK trials for four pairs. The digoxin and conivaptan query separates single-dose and steady-state results. Eight endpoint questions and six discrepancies remain open.

[Local r10](docs/curation.md) adds 84 unreviewed indication candidates after full normalized text checks. It separates 36 text discrepancies and 13 changed page hashes.

[Profile v11](docs/curation.md) verifies 210 rows on 38 combination permits against Taiwan labels. Fixed mappings rise from 944 to 982 of 1,402. Conflicting units, amounts, forms or versions stop inference.

[Antibiotic vial checks](docs/antibiotic-handoff.md) match 34 presentations on 12 permits against TFDA section 1.1. Permit-level stops remain in force.

[Profile v10 and r9](docs/curation.md) verify a maleate synonym, add six ingredient mechanisms including three antibiotics and move fixed mappings from 939 to 944 of 1,402. Multiple strengths still stop.

[Profile v9 and local r8](docs/curation.md) add six Taiwan antibiotic mechanisms. A separate fixed cohort gains 19 complete ingredient mappings to reach 939 of 1,402. TFDA 36 and 37 were retrieved in full. Insert candidates cover 73 permits and remain unreviewed.

[Antibiotic handoff](docs/antibiotic-handoff.md) checks the primary ATC and complete ingredient rows for a downstream lookup. Exact NHI queries can require an expected ATC. Site inventory, internal histories and prescribing decisions stay outside Pharmacy.

[Organization lookup](docs/organization-history.md) supports applicant IDs and exact applicant or manufacturer names. In r7, 42 of 712 named eight-digit IDs have multiple spellings in the TFDA 37 export. Historical changes require independent evidence.

[Hospital leads](docs/source-discovery.md) led to 18 TFDA insert checks. Local r6 covers 56 permits with unreviewed insert candidates, up from 44. Profile v8 maps 920 of 1,402 permits.

[Source discovery](docs/source-discovery.md) generates queries from unresolved permits and checks saved hospital results and authorized spreadsheet exports offline. Reused hospital codes stop matching.

[Profile v7](docs/architecture/audits/tw-profile-gaps-r4-v7.json) maps 914 of 1,402 permits, up from 910. It requires both TFDA code and spelling for two guaifenesin aliases. Neither alias establishes product interchangeability.

[Internal curation](docs/curation.md) ranks ingredient gaps by distinct permits and checks source drift and regressions.
The [phase 3 handoff](evals/phase3/readiness.md) lists remaining gaps and explains how to verify the loaded data, review queue and packaged files.

[Profile v6](docs/architecture/audits/tw-20261214-completeness-v6.json) adds Japanese and US label evidence and retains an unresolved contrast between the ethenzamide label and a preclinical study.

[Taiwan candidate r5](docs/architecture/audits/tw-20261214-r5.json) refreshes ingredients, ATC and appearance records. Two incomplete downloads require retained exports and partial answers. Label candidates cover 44/22,281 listed permits, none independently reviewed.

[Study follow-up](docs/architecture/audits/ddi-20261214-revisit-queue.json) adds six original studies for three pairs. All 14 open questions remain visible.

[Nine public calibration examples](evals/README.md) illustrate failure modes such as missing ingredients, batch recalls and mismatched endpoints. They are excluded from the planned evaluation.

Interaction lookups expose `open_questions` with reasons and next steps. A linked study may still leave an endpoint unanswered.

[繁體中文](README.zh-TW.md) · [Documentation](https://u9401066.github.io/pharmacy-mcp/) · [Architecture](ARCHITECTURE.md) · [Connector guide](docs/connectors.md)

[Agent plugin, local snapshots and lifecycle evidence](docs/agent-plugin.md) · Codex and Claude Code

[Interaction mechanism graph](docs/architecture/ddi-evidence.md) · Use `ddi-evidence` to investigate interactions, conflicting findings and drug comparisons. 105 of 112 pairs link to original studies. Eight original endpoint gaps remain open. Comparisons describe pharmacology and study context. Clinical review is pending. See the [two workstreams](ROADMAP.md).

[Taiwan pharmacology profiles](docs/agent-plugin.md#tw-profile) link exact permits to ingredient mechanisms, P0 interaction studies, local product events and versioned US references. Use the explicit `tw-profile` source with a local tw-graph/2 snapshot. Uncertain product mappings stop interpretation.

[Component mapping](docs/architecture/audits/tw-profile-gaps-r4-v2.json) improved from 237 to 276 complete mappings in a fixed cohort of 276 permits. The [372-permit cohort](docs/architecture/audits/tw-profile-gaps-r4-v3.json) improved from 357 to 372. A [fixed cohort of 1,402](docs/architecture/audits/tw-profile-gaps-r4-v6.json) improved from 753 to 910 complete mappings with 492 unresolved permits. This only counts listed ingredients. It does not measure clinical validation, market coverage or completeness of interaction studies.

[Taiwan structured search](docs/agent-plugin.md) uses the optional `tw-facts` source for indexed, unreviewed permit mappings and label observations. The [coverage report](docs/architecture/audits/tw-20261214-r5.json) separates links from extracted records.

[1.0.0a2 release preparation](docs/release-alpha2.md) · Local wheel and source build, data boundaries and migration steps.

> **1.0 prerelease:** reference data only. It is not medical advice and does not
> replace a pharmacist, physician, or validated clinical decision-support system.

## What the gateway guarantees

| Guarantee | Runtime behavior |
|---|---|
| One agent entry point | `query_pharmacy` routes by explicit source or capability across heterogeneous providers. |
| Bounded parallelism | Operators control provider count, concurrency, timeout, payload size, and result limits; callers cannot widen them. |
| Stable machine output | All 35 tools return strict `QueryResponse` v1.0 `structuredContent`; JSON and Markdown are deterministic views. |
| Partial success | One failed or unsupported provider cannot erase successful results from the others. |
| Evidence provenance | Provider payloads, source references, warnings, typed errors, execution policy, and document locators stay separate. |
| Hospital-safe boundaries | FHIR is read-only; paths, SQL, endpoints, URLs, resources, and projected fields are operator-allowlisted. |

## Architecture at a glance

![Pharmacy MCP clients, gateway layers, providers, response envelope, and trust boundary](docs/assets/pharmacy-mcp-architecture.svg)

The gateway resolves compatible providers before starting work, rejects a
query that exceeds the configured provider budget, then runs accepted providers
through a semaphore. A timeout starts only after a provider obtains an execution
slot, so queue time is not misreported as an upstream timeout.

```mermaid
flowchart LR
    A["MCP client"] --> Q["query_pharmacy"]
    Q --> R{"Resolve sources<br/>and capabilities"}
    R -->|"over budget"| X["Fail closed<br/>no upstream calls"]
    R -->|"accepted"| S["Bounded semaphore"]

    subgraph P["Independent providers"]
        P1["Public APIs"]
        P2["TFDA / NHI"]
        P3["Hospital FHIR"]
        P4["SOAP / WCF"]
        P5["Files / SQL / vector / web"]
    end

    S --> P1
    S --> P2
    S --> P3
    S --> P4
    S --> P5
    P1 --> M["Preserve payloads + provenance"]
    P2 --> M
    P3 --> M
    P4 --> M
    P5 --> M
    M --> O["QueryResponse v1.0<br/>ok · partial · error"]
```

## Knowledge and API coverage

| Surface | Included adapters and behavior |
|---|---|
| Drug identity and labels | RxNorm/RxClass, all seven openFDA drug surfaces, DailyMed, PubChem, MedlinePlus Connect |
| Evidence discovery | PubMed, ClinicalTrials.gov, ChEMBL, Open Targets |
| Taiwan | TFDA permits, official NHI monthly drug items, price/ATC/effective dates, coverage rules, terminology |
| Hospital interoperability | FHIR R4/R5 medication, order, dispense, inventory, and supply; configured SOAP/WCF; bundled formulary |
| Organization knowledge | PDF, DOC/DOCX, CSV, XLS/XLSX, Markdown, text, read-only SQLite, vector gateway, fixed HTTPS pages |
| PK/DDI | Trusted formula catalog, concentration-time estimates, mechanistic CYP inhibition screening, validation fixtures |
| Licensed catalog | DrugBank, FDB, and Micromedex remain discoverable as `license_required`; they are never scraped or presented as enabled without a license |

`list_knowledge_sources` is the runtime source of truth for capabilities,
registration state, credential requirements, and implementation status. The
[coverage matrix](docs/coverage-matrix.md) and [data-source catalog](docs/data-sources.md)
show the executable evidence behind each surface. Source checks are operator-run. Scheduled workflows are disabled.

## FHIR-aligned hospital queries

The FHIR adapter targets common medication workflows without forcing unlike
resources into a lossy universal record. Standard FHIR resources are returned
as their original JSON objects, preserving core fields, `meta.profile`,
`extension`, and hospital-defined keys. The common MCP layer standardizes the
query and response envelope—not the clinical resource itself.

| Intent | FHIR resources | Guardrail |
|---|---|---|
| Identity and formulary | `Medication`, `MedicationKnowledge` | Configurable resource allowlist; bounded search results |
| Patient orders and dispensing | `MedicationRequest`, `MedicationDispense` | TW Core mode requires a trusted host grant. Tool-supplied patient IDs are rejected |
| R5 inventory | `InventoryItem`, `InventoryReport` | Capability-specific query; unsupported resources become warnings |
| R4 supply fallback | `SupplyDelivery`, optionally `SupplyRequest` | Server-advertised support can be compared before rollout |

```mermaid
flowchart TD
    C["inspect_fhir_server"] --> M["GET [base]/metadata"]
    M --> CS["CapabilityStatement"]
    CS --> D["Compare version, resources,<br/>interactions, search params, profiles"]
    D --> G{"Configured resource supported?"}
    G -->|"yes"| Q["Read-only FHIR search"]
    G -->|"no"| W["Compatibility warning"]
    Q --> B{"Bundle.type = searchset<br/>and resourceType matches?"}
    B -->|"yes"| K["Preserve complete FHIR JSON"]
    B -->|"no"| W
    K --> E["QueryResponse + FHIR provenance"]
```

Set `PHARMACY_MCP_FHIR_BASE_URL` to register the adapter, then call
`inspect_fhir_server` to compare the live server contract with the configured
resource set. Bearer credentials are loaded from `SecretStr` settings and are
never accepted as MCP arguments or returned in tool output. See
[FHIR and inventory](docs/fhir.md).

## Citation-ready documents, SQL, and internal APIs

Organization connectors expose a narrow retrieval capability rather than a
general file, database, or network client:

- File search is restricted to configured roots and supported formats. Every
  match includes an opaque stable document ID, extracted-text SHA-256, exact
  half-open character span, line range, and surrounding snippet.
- `read_knowledge_document` resolves only that document ID and returns at most
  50,000 characters. Search and read share the same file limit. Their metadata
  omits local paths. Use the document ID and hash to cite a revision.
- SQLite opens with `mode=ro` and uses administrator-declared tables, search
  columns, output columns, and bound values—never caller SQL.
- Vector gateways receive only the query, limit, and explicit vector filters;
  patient context is not forwarded.
- Web retrieval uses fixed credential-free HTTPS URLs, no redirects, SSRF
  checks, and byte limits.
- SOAP/WCF is a generic configured provider with TLS verification, safe XML
  parsing, snapshot caching, record/byte limits, and search/output field
  allowlists. Real internal contracts stay outside the repository.

```mermaid
sequenceDiagram
    participant A as Agent
    participant M as Pharmacy MCP
    participant F as Allowed document roots
    A->>M: query_pharmacy(source=file, query=...)
    M->>F: bounded scan + text extraction
    F-->>M: matching text
    M-->>A: document_id + SHA-256 + line/char locator
    A->>M: read_knowledge_document(document_id, offset, max_chars)
    M->>F: resolve ID inside configured roots
    F-->>M: exact extracted-text span
    M-->>A: bounded content + revision + locator
```

Start with the [organization connector guide](docs/connectors.md). Private API
archives, real endpoints, actions, credentials, and field contracts must remain
in ignored local configuration and must not be copied into commits or packages.

## Quick start

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/u9401066/pharmacy-mcp.git
cd pharmacy-mcp
uv sync --locked --all-extras
uv run pharmacy-mcp
```

The same catalog can run over stdio, Streamable HTTP, or ASGI:

```bash
uv run pharmacy-mcp --transport streamable-http --host 127.0.0.1 --port 8000
uvicorn pharmacy_mcp.presentation.server:app --host 127.0.0.1 --port 8000
```

Minimal MCP client configuration:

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

Copy `.env.example` to an ignored `.env` and enable only the connectors needed
by the deployment. The checked-in example uses placeholders exclusively.

## Query examples

A compound MCP query:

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

The authoritative top-level contract is always:

```text
schema_version · status · data · sources · warnings · errors · meta
```

For a shell or non-MCP workflow:

```bash
uv run pharmacy-query warfarin \
  --source local-formulary \
  --capability formulary \
  --format json_compact
```

The Python API exposes the same contract through
`pharmacy_mcp.application.harness.PharmacyHarness`. Agents can load the bundled
`pharmacy-query-contract` prompt and must preserve all seven response fields,
never invent missing clinical facts, and never flatten multiple sources into a
single implied authority. See the [agent harness guide](docs/agent-harness.md)
and [response contract](docs/architecture/response-contract.md).

## Taiwan NHI and hospital setup

TFDA and NHI run independently. The [NHI provider](docs/taiwan-nhi.md)
reads an operator-prepared monthly index by default. Configure hospital
sources through [.env.example](.env.example) and the [FHIR guide](docs/fhir.md).

## Security defaults

| Boundary | Default posture |
|---|---|
| Credentials | Environment-backed `SecretStr`; not accepted as tool parameters |
| FHIR | Read-only, TLS verified, resource allowlist, explicit patient context |
| WCF | Credential-free HTTPS URL, no redirects, defused XML, bounded cached snapshot |
| Files | Configured roots only; no symlinks, traversal, arbitrary paths, or oversized files |
| SQL | SQLite URI `mode=ro`, allowlisted schema projection, bound values |
| Vector/web | Fixed endpoints, SSRF restrictions, bounded outbound and inbound payloads |
| Multi-provider execution | Server-owned provider budget, semaphore, timeout, isolated partial failures |

## Development and verification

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
