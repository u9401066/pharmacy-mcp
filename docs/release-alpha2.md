# 1.0.0a2 發布準備

2026-12-13 的預發布候選。Python 套件版本為 `1.0.0a2`，Codex 與 Claude Code 的 plugin manifest 使用 `1.0.0-alpha.2`。此頁供本機驗收與移轉。正式標籤、套件倉庫上傳和資料集發布另行處理。

## 這版可以回答什麼

- [台灣藥證查詢](agent-plugin.md#tw-profile) 支援精確成分對照、作用標的及藥效差異、產品事件、美國仿單參考和 P0 文獻。以台灣藥證做比較時，保持原始鹽型、組合與作用實體。
- [交互作用圖譜](architecture/ddi-evidence.md) 有 418 條 FDA 角色、112 組配對、123 則主張與 91 篇原始研究。105 組連到文獻。89 篇僅查摘要，2 篇另查指定表格。文獻查核屬定向檢索。
- [本輪差異報告](architecture/audits/ddi-20261213-update.json) 固定前一版 107 組，99 組有研究連結，本輪增為 100 組。5 組新配對另列。8 個原終點及 6 組差異均持續追蹤。不要把缺證據當成無風險。
- [台灣固定分母](architecture/audits/tw-profile-20261213.json) 使用 22,281 張未註銷藥證。由 [r2](architecture/audits/tw-20261213-r2.json) 經 [r3](architecture/audits/tw-20261213-r3.json) 到 [r4](architecture/audits/tw-20261213-r4.json)，本機候選由 6 筆增至 23 筆。文件雜湊識別觀測內容，無明文生效日時留空。所有候選均待獨立覆核。

## 合併後的介面

共 32 個 MCP 工具。醫囑操作已移出本庫。新增 `inspect_fhir_server` 與 `read_knowledge_document`，並整合選用的 SOAP/WCF 來源。查詢超出來源上限時會回傳 `provider_budget_exceeded`，請先縮小來源範圍。文件引用請改用文件 ID、雜湊與字元區間。搜尋與讀取不再回傳檔案路徑或根目錄清單。詳見[連接器說明](connectors.md)。

藥證查詢已升至 [tw-profile/4](agent-plugin.md#tw-profile)。保留 v1 基線，新增成分層級的美國與歐盟來源。用戶端須接受前驅藥狀態及其差異為 null，並依各成分的章節欄位定位。

## 安裝及移轉

1. 需要 Python 3.11 以上及 uv。從已驗證的工作分支根目錄執行 `uv sync --locked`，在宿主可存取的環境中提供 `pharmacy-mcp` 執行檔，再依[宿主設定](agent-plugin.md)載入 plugin。使用 wheel 時先驗證 SHA256SUMS，再以 `uv tool install ./pharmacy_mcp-1.0.0a2-py3-none-any.whl` 安裝。宿主的 plugin 設定檔位於 repo 或獨立的 plugin 壓縮包。
2. 保留舊快照與設定。依[建置說明](agent-plugin.md)重建 tw-graph/2，設定 PHARMACY_MCP_TW_GRAPH_PATH 並重啟宿主。無授權候選仍能建公開資料索引。NHI 另用 SQLite v3，預設不自動下載。不要沿用舊版價格範例。
3. MCP、CLI、Python 的外層 QueryResponse 維持 v1。讀取 ddi-evidence/3 的配對研究範圍、查核層級及未解變因。tw-profile/4 與 tw-facts 必須明確選用，研究輸出為 partial。缺映射或條件時停止個案推論。
4. 先重播下方離線查詢，再用[八組藥證實例](architecture/audits/tw-profile-cases-20261213.json)檢查實際環境的許可證、成分、版本和事件。新版來源有差異時記錄新指紋，不改寫舊觀測。

```bash
pharmacy-query captopril --source ddi-evidence --context-json '{"partner":"digoxin"}'
pharmacy-query apixaban --source ddi-evidence --context-json '{"system":"compare","axis":"study","partner":"rivaroxaban"}'
pharmacy-query 衛署藥製字第049719號 --source tw-profile --context-json '{"interactor":"esomeprazole"}'
```

## 維運與包裝

依 AGENTS.md 使用暫存變更的本機 hook。版本或包裝腳本已暫存、工作區沒有未暫存變更時可執行下列命令。它會針對本輪變更選測，從 Git 暫存區在新的 .cache 目錄產出 wheel、sdist 和文件網站，核對套件版本、必要資料及禁止路徑。一般提交不建立發行檔。

### Evidence

本機交付包含程式與 `pharmacy-mcp-evidence` 各一組 sdist 和 wheel。Git 根目錄用 `uv sync --locked` 從 evidence 子目錄建置。尚未上傳平台，不從公共索引解析同名套件。離線安裝時，先在可信環境備好鎖檔的其餘相依套件。進入同一批受信任的本機輸出目錄後執行下列步驟。SHA256SUMS 可偵測複製損壞，無法證明來源身分。

```bash
sha256sum -c SHA256SUMS
uv pip install --no-index --no-deps --python "$VIRTUAL_ENV/bin/python" ./*.whl
```

換版或回退時一起更換這兩個套件並重啟。若部署在多個 agent，保留程式、資料與另建的台灣快照版本，避免把不同資料時間的回答當成同一結果。

```bash
git config --local core.hooksPath .githooks
git hook run pre-commit -- --release
```

程式採 Apache-2.0。台灣成分對照與來源統計使用衛生福利部食品藥物管理署[藥品成分資料](https://data.gov.tw/dataset/9121)等[政府資料開放授權條款第 1 版](https://data.gov.tw/license)資料。美國仿單、FDA 角色表及研究各自標示版本和定位。仿單原文、圖檔、文獻摘要、PMC XML、私有候選與資料庫不隨包分發。套件內的證據資料供研究，獨立臨床覆核、各桌面宿主安裝驗收及資料集再散布權利審查尚未完成。

若成分、角色或來源版本出現異常，先停用受影響來源。回復前版程式、plugin 與相容的快照路徑，重啟程序並以舊案例核對，保留異常快照供追查。
