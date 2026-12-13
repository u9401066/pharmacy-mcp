# Roadmap

Updated: 2026-12-13

## 兩條長期主線

每輪在同一版本上分開驗收兩項成果。Agent plugin、MCP SDK、CLI 和 Python 共用同一份證據及查詢規則。每輪以一組可重現的藥理問題與一份涵蓋率差異報告結案。此文件記錄目標，不啟動排程。

| 主線 | 已達基線 | 下一輪驗收 |
|---|---|---|
| A · Repo 醫藥能力擴充 | [八組藥證重播](docs/architecture/audits/tw-profile-cases-20261213.json) 涵蓋成分、標的、前驅藥、複方、劑型及途徑、適應症、腎肝功能、兒童標示、產品異動和未知映射 | 擴充未涵蓋的複方與特殊族群，維持來源條件與停止規則 |
| B · 內部資料完整性 | 112 組中 105 組有研究。8 個終點及 6 組差異已再查，仍待釐清。台灣 22,281 張未註銷藥證中 11 張有仿單候選 | 先查原始審查報告，逐批處理 39 張不完整映射。分開報告可追溯性與內容覆核 |

B 的分母按藥證、成分、藥物配對、終點及文獻分列。連結、擷取、覆核各自計數。新增候選不抵銷原有缺口。資料更新以版本、雜湊及來源差異為準，保留舊觀測。缺乏足夠依據時記錄原因及下一個取證方向，無須強制消除衝突。

## 交付與資料維運

[Retrieval milestones, Taiwan insert coverage and release criteria](docs/architecture/retrieval-roadmap.md)

- [x] Link TFDA 39, index Taiwan structured candidates and report coverage per permit
- [x] [DDI mechanism graph](docs/architecture/ddi-evidence.md) with source-linked reports, pathway roles and PMID lookup
- [x] Trace the 70 initial evidence gaps and expose comparison and uncertainty queries
- [ ] Prioritize direct study links for unresolved mechanisms, high-risk combinations and conflicting endpoints
- [x] Map an initial seven ingredients and stop on incomplete product composition

- [x] Local Codex and Claude manifests, skill, SDK stdio and host handoff contract
- [x] TFDA snapshot graph, appearance links, event export, difference and DOT
- [x] Split Taiwan providers and validate effective NHI dates at read time
- [ ] Validate installed plugins in each desktop host
- [ ] Review crosswalks, snapshot completeness, notice semantics and DDI evidence
- [ ] Approve dataset rights and publish a frozen release with a card and checksums

## Internal curation

Handle OCR, source-version conflicts and independent clinical review during data maintenance. Preserve review state and source limits in query results.

## Historical plan · 2026-07-20

The old Actions and release items below are historical. AGENTS.md governs current checks.

## v1.0.0a1 — unified pharmacy gateway

### Complete locally

- [x] Versioned `QueryResponse` schema and deterministic output renderers
- [x] MCP, Python harness, and CLI share one query contract
- [x] Capability/source routing with timeout and partial-failure isolation
- [x] RxNorm and structured RxClass execution
- [x] All seven openFDA drug endpoints with bounded projections
- [x] DailyMed, PubChem, and MedlinePlus Connect adapters
- [x] TFDA permits plus official NHI CSV → atomic SQLite index
- [x] Compound TFDA/NHI item/coverage queries
- [x] Read-only FHIR R4/R5 medication, order, dispense, inventory, and supply
- [x] PDF/DOC/DOCX/CSV/XLS/XLSX/Markdown/text, SQLite, vector, and web connectors
- [x] GitHub Pages documentation, multi-version CI, and weekly source-health probes
- [x] Strict Ruff, mypy, Bandit, branch coverage, package, docs, CLI, and MCP smoke gates
- [x] FastMCP stdio, SSE, Streamable HTTP, and lazy ASGI deployment
- [x] Trusted PK/DDI formula catalog, deterministic simulation, and validation resources

### Release boundary

- [x] Publish the segmented feature branch to GitHub
- [x] Integrate current main and verify a conflict-free PR with passing CI
- [ ] Review and merge through the repository's normal branch policy
- [ ] Select GitHub Actions as the repository Pages source
- [ ] Run the public-source workflow and verify the deployed documentation URL

The branch was published through the installed GitHub connector because the
machine-local `gh` credential was invalid. Re-authenticate `gh` before the next
terminal-only push; no credential was written into the repository.

## v1.0 prerelease — production hardening

- [ ] Add operator-configured SMART Backend Services token acquisition/rotation
- [ ] Add PostgreSQL and organization-specific SQL mapping adapters
- [ ] Add observable metrics/tracing without logging patient context or secrets
- [ ] Add configurable provider concurrency/rate limits and circuit breakers
- [ ] Add signed source snapshots and dataset freshness policies
- [ ] Add institution-specific FHIR conformance fixtures and inventory mappings

## v1.0.0 — stable contract

- [ ] Freeze and publish the v1 response/support policy
- [ ] Reach at least 80% branch coverage without excluding gateway paths
- [ ] Complete independent clinical-safety and threat-model review
- [ ] Publish deployment runbooks and container artifacts
- [ ] Publish the package after release-candidate interoperability testing

## Deliberate boundaries

- Licensed clinical knowledge (DrugBank, FDB, Micromedex) remains catalog-only
  until an operator supplies a valid contract, credentials, and adapter.
- The retired RxNorm interaction API is not emulated as an official service.
- Public/open datasets remain reference material, not a validated clinical
  decision-support engine.
- Write operations against hospital FHIR/HIS remain outside the unified
  knowledge-query provider unless explicitly designed and authorized later.
