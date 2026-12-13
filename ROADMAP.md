# Roadmap

Updated: 2026-12-13

## 兩條長期主線

每輪在同一版本上分開驗收兩項成果。Agent plugin、MCP SDK、CLI 和 Python 共用同一份證據及查詢規則。每輪以一組可重現的藥理問題與一份涵蓋率差異報告結案。此文件記錄目標，不啟動排程。

| 主線 | 已達基線 | 下一輪驗收 |
|---|---|---|
| A · Repo 醫藥能力擴充 | 可查交互作用機制、終點、相同角色、相反調節、同研究 AUC 和三種未解差異 | 由台灣藥證追到成分、作用標的與藥效，再詢問同類或相異藥。至少涵蓋單方、複方、前驅藥及不明映射各一個可重播案例。每個回答可回到來源，缺資料就停在已知層次 |
| B · 內部資料完整性 | DDI 107 組中 99 組連到研究，8 組缺原研究，6 組未解差異。台灣 r2 未註銷檔 22,281 張中 18,981 張有仿單連結，僅 1 張有仿單結構化候選 | 逐一回查 8 組的原始報告及 6 組差異，按同終點、其他條件、未取得或不適用紀錄。台灣先用 A 的案例檢查成分對照、仿單版本和來源。逐批列出新增、仍缺、衝突及來源異動，零筆無來源新增 |

A 的後續題目依序涵蓋作用標的與藥效、適應症和途徑限制、腎肝功能、特殊族群與產品異動。比較結果列出相同處、差異與尚無法比較的項目。ATC 分類、化學結構或共用代謝路徑皆不能獨立確立可替代性。

B 的分母按藥證、成分、藥物配對、終點及文獻分列。連結、擷取、覆核各自計數。新增候選不抵銷原有缺口。資料更新以版本、雜湊及來源差異為準，保留舊觀測。缺乏足夠依據時記錄原因及下一個取證方向，無須強制消除衝突。

## 交付與資料維運

[Retrieval milestones, Taiwan insert coverage and release criteria](docs/architecture/retrieval-roadmap.md)

- [x] Link TFDA 39, index Taiwan structured candidates and report coverage per permit
- [x] [DDI mechanism graph](docs/architecture/ddi-evidence.md) with source-linked reports, pathway roles and PMID lookup
- [x] Trace the 70 initial evidence gaps and expose comparison and uncertainty queries
- [ ] Prioritize direct study links for unresolved mechanisms, high-risk combinations and conflicting endpoints
- [ ] Map verified Taiwan product ingredients to mechanistic evidence without collapsing combinations or metabolites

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
