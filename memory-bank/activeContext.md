# Active Context

Updated: 2026-12-13

本輪版本為 1.0.0a2，兩個 plugin manifest 為 1.0.0-alpha.2。見 docs/release-alpha2.md。

兩條主線為 repo 醫藥能力擴充與內部資料完整性。先讀 ROADMAP.md。
ddi-evidence/3 新增藥理比較與未解差異。20261213-p0 已回查原 70 組，62 組連到相關研究，
39 組有支持終點的紀錄，8 組仍缺。另新增 32 組，累計 107 組，84 篇研究中 2 篇核對指定表格。
6 組差異仍未解，皆未獨立覆核。詳見 docs/architecture/ddi-evidence.md。
20261213-update 已逐一重查 8 個終點缺口與 6 組未解差異。112 組中 105 組有研究，91 篇。抗 Xa 檢測干擾不能補足出血終點。用 plan --scope follow-up 追蹤。

r4 沿用同一批十個來源，11 張藥證、23 筆本機仿單候選，獨立覆核為零。tw-profile 依 15 組代碼名稱對照連結 7 個成分。276 張含已收錄代碼的未註銷藥證中，237 張完整映射、39 張停止。八組實例見 docs/architecture/audits/tw-profile-cases-20261213.json。勿外傳本機候選或原文。

TFDA 39 is integrated into tw-graph/2. The local r2.db includes six
unreviewed observations from one HTML label. tw-facts requires explicit
source selection. Only open permit field mappings may be exported through
indications. See docs/architecture/audits/tw-20261213-r2.json. HTML checks
validate locators only. PDF/OCR, expert review and publication are pending.

Agent plugin manifests now load a common skill and SDK stdio server. Separate
tw-nhi and tw-tfda routing, tw-graph snapshot ingestion, diff, DOT and event
exports and the ddi-evidence pilot are implemented. Follow AGENTS.md for local
selected checks only. No public dataset release. Pending work includes reviewed
NHI-to-permit mappings, independent DDI review, per-host installation trials
and versioned dataset publication. See docs/agent-plugin.md.

## Previous context · 2026-07-20

## Current objective

Finish the 1.0.0a1 modernization as a FastMCP + agent-harness single entry point
for pharmaceutical knowledge. Integrate the latest main-branch PK/DDI simulation
and HTTP deployment work without losing the stable output contract, Taiwan
compound queries, FHIR/inventory, organization connectors, CI, docs, or the
segmented release history.

## Integrated implementation state

- `PharmacyFastMCP` wraps all 33 tools in the strict seven-field
  `QueryResponse` v1.0 schema.
- Every tool accepts `output_format` and `locale`; deterministic text may be
  JSON, compact JSON, or Markdown while `structuredContent` is authoritative.
- The server supports stdio, SSE, Streamable HTTP, mounted ASGI, and lazy
  service/cache initialization.
- `query_pharmacy` routes public APIs, Taiwan sources, FHIR, SQL, vector,
  files, and fixed web sources with timeout and partial-failure isolation.
- Public sources include RxNorm/RxClass, all seven openFDA drug endpoints,
  DailyMed, PubChem, MedlinePlus Connect, PubMed, ClinicalTrials.gov, ChEMBL,
  and Open Targets.
- Taiwan queries combine TFDA permits, the official NHI monthly item index,
  price/ATC/effective dates, and coverage-rule metadata.
- FHIR R4/R5 supports medication/formulary, explicit patient order/dispense
  context, R5 inventory, and R4 supply fallback.
- Operator-bounded connectors cover PDF, DOC/DOCX, CSV, XLS/XLSX, Markdown,
  text, read-only SQLite, vector HTTP gateways, and fixed HTTPS documents.
- Trusted PK/DDI formulas, resources, validation fixtures, mechanism
  explanations, and fail-closed deterministic simulations are integrated.
- MkDocs/GitHub Pages, Python 3.11-3.13 CI, source-health checks, and release
  artifact audits are part of the release gate.

## Validation and release state

- Final integration audit passes 195 tests and 82.97% branch coverage, including
  ResourceWarning/PytestUnraisableExceptionWarning-as-error.
- Ruff format/check, repo-wide strict mypy, Bandit, strict MkDocs, lockfile,
  sdist/wheel, release-artifact audit, and isolated wheel CLI all pass.
- Installed-wheel MCP stdio passes with 33 tools, three prompts, compound query,
  and trusted simulation. A real Streamable HTTP client session also passes.
- All 18 official public API/dataset probes passed on 2026-07-20. A live
  four-provider compound query also returned PubMed literature, intervention
  studies, ChEMBL bioactivity, and Open Targets mechanisms/indications through
  `QueryResponse` v1.0.
- Draft PR #2 targets `main` from
  `agent/modernize-unified-pharmacy-gateway`.
- Remote `main` advanced through 0.9.1 while this work was in progress. Its
  FastMCP/simulation work was integrated in an explicit two-parent merge.
- The two-parent integration and the API/docs expansion are published. Remote
  expansion commit `dc4ef45fcf8eec69c0743d09a8abc8f7ffac4462` points to audited
  tree `b86ad80c7480a3aa94aeb8ef5feb08dafd6305aa`; PR #2 is mergeable and
  CI run `29742857952` completed successfully.
- The local `gh` credential is invalid; the authenticated GitHub connector is
  used for publication without storing credentials in the repository.
- After owner-approved merge, repository Pages must use GitHub Actions.

## Immediate next actions

1. Review and merge PR #2 only with repository-owner approval.
2. Select GitHub Actions as the Pages source and verify the deployed site.
3. Re-authenticate terminal GitHub access before a future terminal-only push.
