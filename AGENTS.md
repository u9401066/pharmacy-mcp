# Pharmacy Agent Harness

## 開發與提交規則

本庫依 u9401066/nsforge-mcp 的開發方式，以下規則優先於舊文件、範例與內附助手設定。

- 早期開發直接改寫，移除被取代的 API、別名和分支，同步呼叫端、測例、契約與文件。禁止覆寫已凍結的資料、來源及結果。
- 僅使用本機 pre-commit。先設定 `git config --local core.hooksPath .githooks`，暫存本次變更，執行 `git hook run pre-commit`。依暫存檔案選必要測例，限制輸出並報告範圍。禁跑全量測試、全庫檢查、基準、pre-push 和 GitHub Actions（含定時、手動）。
- 使用 uv 及各專案獨立環境。升級核對穩定版與共用依賴鎖檔，不強行覆寫衝突。變更同步 README、CHANGELOG、Memory Bank。保留使用者自訂助手規則。
- Domain 僅做純規則，資料存取經 repository，Application 編排，Infrastructure 實作，MCP、CLI、Python 共用語義。變更行為在 tests/ 加入最小離線反例。
- 明列輸入、前提、證據、限制和停止條件。保留來源版本、司法管轄區、生效日及觀測時間。區分未知、衝突與已確認。數學驗算、推測和未審資料不可當作臨床證據。
- 不提交金鑰、病例、產出資料庫或受限資料。跨專案傳遞經授權、去識別的成果，附來源版本與雜湊。使用繁體中文。

## 內附文獻工作流

These are the workspace instructions for Codex when using Zotero Keeper and
PubMed Search MCP through the VS Code extension.

## Goal

Help the user search biomedical literature, inspect papers, and import selected
articles into Zotero without losing provenance or overwriting user choices.

## Working Style

- Use Traditional Chinese unless the user asks otherwise.
- Explain search/import steps briefly.
- Ask before importing anything into Zotero.
- Keep PubMed search/discovery/export work in PubMed Search MCP.
- Keep persistence, collection selection, and Zotero inspection in Zotero Keeper.

## Core Workflow

1. Start broad literature discovery with `unified_search`.
2. Use `parse_pico` and `generate_search_queries` for clinical or comparison questions.
3. Reuse session state with `get_session_pmids`, `get_cached_article`, and `get_session_summary`.
4. Use related/citing/reference/fulltext tools for follow-up instead of rerunning the same search.
5. Before saving to Zotero, call `list_collections` unless the destination is already confirmed.
6. Check duplicates with `check_articles_owned`.
7. Use `import_articles` as the default PubMed-to-Zotero handoff.

## Repository Work

- Treat `.codex/skills`, `.claude/skills`, `.cline/skills`, and `.clinerules` as bundled assistant harness assets.
- This repository is a Python package, not the Zotero Keeper VS Code extension.
- Do not run VSIX, `npm run sync-assets`, or `vscode-extension/**` release steps unless an external extension repository is explicitly opened.
- Preserve custom user `AGENTS.md`, Copilot instructions, and Cline settings during assistant harness updates.

## Guardrails

- Do not import into the Zotero root collection without explicit confirmation.
- Do not assume the target collection.
- Do not repeat searches when session state already contains the relevant PMIDs.
- Distinguish peer-reviewed articles, preprints, and metadata-only records.
- Keep NCBI email/API-key and institutional access settings intact.

## Related Files

- `.codex/skills/zotero-keeper-harness/SKILL.md`
- `.codex/skills/pubmed-search-mcp-harness/SKILL.md`
- `.github/zotero-research-workflow.md`
- `.github/agents/research.agent.md`
- `.claude/skills/pubmed-*`
