# 藥品資料的內部維運

院內查詢只讀已建好的索引。資料團隊與開發 Agent 使用獨立的本機工作流程，透過來源指紋和批次紀錄交接。這些指令不註冊為 MCP 工具，也不把病人查詢記錄轉成收錄待辦。

## 如何決定下一批

2026-12-14 [重新取得十份 TFDA 與健保原檔](architecture/audits/tw-20261214-selection-v46-cases.json)。36、37、39 首次出現 HTTP 503，重取成功。核對 ZIP 完整性和指紋後，與 r11、健保 r2 相同。沿用既有索引。[完整度](architecture/audits/tw-20261214-completeness-r11-v46-cases.json)另列已有個案文獻 DOI 但缺 PMID 的配對，仍列入未解。

用[院網、廠商與試算表](source-discovery.md)找線索。先以固定群組定位缺碼，再核對官方欄位和版本。

```bash
uv run --locked python scripts/curation.py docs/architecture/audits/tw-profile-expanded-r4-v3.json .cache/priorities.json
```

先讀 manual_review，再讀 codes 與 bundles。無水咖啡因在 TFDA 43 的 538 個未映射列只代表 455 張不同藥證。其中 39 張只缺這一碼且未見其他停止原因。Chlorpheniramine maleate 的 487 列對應 416 張，但沒有只缺該碼的產品。可按共同缺碼組合分批核實，避免把每個成分的命中數加總為已完成產品數。

| 工作清單 | 如何使用 |
|---|---|
| manual_review | 先處理重複成分、名稱衝突、缺碼或超過四項的藥證。以原報告的 permit 和 rows 回原檔。各停止原因可重疊 |
| codes | rows 為原始缺碼列數，affected 為涉及的不同藥證，single_gap 為可能只需補一碼的藥證 |
| bundles | 每張僅歸到一個完整缺碼組合。possible_permits 是候選上限，仍須查成分名稱、同義詞衝突、劑型與重複列 |

以衛署藥製字第013666號為例，TFDA 43 第 40599、40600 列分別標註黃色錠與白色錠，同為 acetaminophen。查核時要保留每錠的標示，禁止直接相加，也不能只因名稱相同就去重。映射維持 ambiguous。

## 更新前後怎麼比

固定來源版本，使用 [Agent Plugin 指南](agent-plugin.md)「定位不完整的成分」中的 `tw_profile_gaps.py` 指定 --baseline 及 --compact，另存報告。只有在來源、快照、藥證集合及代碼群組都相同時才可比較映射增量。將新版報告和原報告交給維運工具。

```bash
uv run --locked python scripts/curation.py .cache/candidate.json .cache/review.json --baseline docs/architecture/audits/tw-profile-expanded-r4-v3.json
```

程式重算每張已補與退步的藥證，核對原報告 SHA-256 和數量。先前完整者退步、列號重複、來源改版或差異失配會停止，不建立輸出。這只核對結構與來源關聯。仍須用原始 TFDA 匯出與本機資料庫重新產生候選，核對仿單欄位並保留獨立審閱狀態。來源有更新時另建快照及新群組，不能把版本差異算成補件效果。保留上一版檔案與提交，若有異常可重新選用前一組程式、資料及快照。

## 其他內部能力

### 第三期固定群組驗收

[舊快照](architecture/audits/tw-profile-expanded-r4-v3.json)與[候選報告](architecture/audits/tw-profile-gaps-r4-v4.json)固定同一組 1,402 張許可證，完整映射由 593 增至 657，0 張退步。新增的 64 張中只缺無水咖啡因者 39 張、只缺 codeine phosphate 或 chlorzoxazone 各 12 張、同時缺 chlorpheniramine maleate 和無水咖啡因 1 張。745 張仍須停止，其中 734 張不完整、11 張含混。沒有改變原四成分上限。

```bash
uv run --locked python scripts/tw_profile_gaps.py .cache/tw/r4.db .cache/tw/r2/tfda-43.csv .cache/candidate.json --baseline docs/architecture/audits/tw-profile-expanded-r4-v3.json --compact
```

第四期以第四版為基線，後續請用[第九十四版](architecture/audits/tw-profile-gaps-r4-v94.json)。擴大詞表另計，不能以 22,281 張清單的其他藥證抵銷這個分母的缺口。

### 取證與審閱

[15 組研究待辦](architecture/audits/ddi-20261214-licorice-queue.json)可藉由 ddi_update.py review-queue 重建。若下一批僅新增研究而沒有處理既有缺口，載入與差異稽核均拒絕悄悄移除或重新分類待辦。

- 來源建檔以原始版本、雜湊、章節、司法管轄區及觀測日期為單位。藥證、成分、原始研究、交互作用終點及產品異動各自有分母。維持來源變更、編碼衝突與缺證三種待辦。
- 查核交互作用先看 [研究取證流程](architecture/ddi-evidence.md)。資料收錄與查詢輸出分開。研究命中須確認對象、途徑、對照、時間與終點後才可建立關聯。
- 正式評測沿用[獨立審閱流程](https://github.com/u9401066/pharmacy-mcp/blob/main/evals/phase2/readiness.md)。公開回歸題不得用於宣稱盲測效果。外部發布前另核對可再散布權利。

### 交接前核對執行版本

在專案根目錄執行。輸出檔必須尚未存在，請為每次執行選擇新檔名。

```bash
mkdir -p .cache
uv run --locked python scripts/curation.py docs/architecture/audits/tw-profile-gaps-r4-v94.json .cache/v94-review.json --baseline docs/architecture/audits/tw-profile-gaps-r4-v93.json --bind-current docs/architecture/audits/ddi-20261214-licorice-queue.json
```

輸出中的 `checked_delta` 核對藥證增減，`binding` 保存執行時成分對照、交互作用快照及待辦檔案指紋。預期為 `tw-profile/94`、8 個終點與 7 組差異。若換了版本，即使未解數量不變，仍須對照每組的來源批次、研究關聯、排除線索和下一步。版本不合時重新產生對應報告，不手動改寫指紋。需要重播舊版時使用當時的程式與資料。

`bound_unreviewed` 只表示報告與載入版本及待辦一致。要查出原始列是否抄錯，仍需用相同來源重新建表。當來源內容變動、臨床意義不明或資料權利不清時，保留候選並停止升級。

本機發布準備沿用 `git hook run pre-commit -- --release`，僅在暫存發布相關檔案且無其他未暫存改動時執行。從暫存區分別建立程式及資料的 wheel 和 sdist，逐檔比對資料套件兩者與暫存版 `src/pharmacy_mcp/data` 下的所有 JSON。漏檔、重複、多出或雜湊不同都會阻擋交付。此步驟不會上傳套件。

## 第四期實際更新

[來源選用紀錄](architecture/audits/tw-20261214-selection.json)分開保存下載時間、收到的位元組與採用檔案的 SHA-256。[r5 候選庫](architecture/audits/tw-20261214-r5.json)保留 r4 的 TFDA 36、37。兩份 ZIP 即使回傳 HTTP 200 仍缺結尾。新建置採用完整的 43、41、42，以及內容相同的 34、39、104、105、106。許可證有效性與當日銷售情形不可從本次觀測推論。

在有授權的本機工作區，以新目錄操作。保留輸入及原檔下載時間，仿單 HTML 檔名為完整藥證字號，檔案修改時間須為取得時間。舊版候選 JSONL 及原始文件由維運端保存，不隨套件散布。

```bash
# 正常 fetch 遇到截斷 ZIP 會停止。需要分開處理時才用隔離目錄。
uv run --locked python -m pharmacy_mcp.presentation.tw_snapshot fetch .cache/new-raw --quarantine
# 以下只適用於本次兩檔截斷。完整批次省略 --retain。
uv run --locked python scripts/tw_refresh.py select .cache/tw/r4.db .cache/tw/r2 .cache/new-raw .cache/new-selected --retain 36 37
uv run --locked python scripts/tw_refresh.py extract .cache/new-selected .cache/authorized-pages .cache/tw/goal2/candidates.jsonl .cache/new-facts
uv run --locked python -m pharmacy_mcp.presentation.tw_snapshot build .cache/new-selected .cache/new.db --facts .cache/new-facts/candidates.jsonl
uv run --locked python -m pharmacy_mcp.presentation.tw_snapshot audit .cache/new.db
uv run --locked python -m pharmacy_mcp.presentation.tw_snapshot diff .cache/tw/r4.db .cache/new.db
```

只允許對明列且確實截斷的 ZIP 選用舊檔，雜湊必須符合原快照。其他來源有錯仍須停建。保留 selection.json 與原始檔同目錄。三種台灣圖譜查詢在有沿用來源時均回傳 partial 及 retained_exports。部署前先確認每檔來源差異。切回舊版需一起還原主程式、索引、碼表和套件版本。

此批對 61 份本機 HTML 比對字號、唯一仿單 URL、第二章標題、完整單段詞表及 TFDA 37 同一概念。新增 33 張未覆核候選，21 份無法匹配單段詞表，另 7 份無法從藥證欄位得到同一概念。相同概念不代表兩份標示版本、所有症狀或條件完全相同。沒有標示生效日就留空。頁面有多個連結、內嵌圖片、否定、用量或多段文字時停止自動收錄。已有候選的字號另行比較文件，不能自動覆蓋。

```bash
export PHARMACY_MCP_TW_GRAPH_PATH="$PWD/.cache/tw/r8.db"
export PHARMACY_MCP_NHI_INDEX_PATH="$PWD/.cache/nhi/r2.db"
uv run --locked pharmacy-query 衛部藥輸字第029249號 --source tw-graph
uv run --locked pharmacy-query 衛署藥製字第015346號 --source tw-facts --context-json '{"origin":"label"}'
uv run --locked pharmacy-query 衛署藥製字第003241號 --source tw-profile
uv run --locked pharmacy-query A000015421 --source tw-nhi --context-json '{"nhi_exact":true}'
```

上述為本機路徑示例。新環境需自行建庫，沒有預載資料庫。上游網址會更新，重播歷史批次須持有相同雜湊的來源檔。

## 完整度如何驗收

### r11 抗生素標示範圍

[本機 r11](architecture/audits/tw-20261214-r11.json)與 r10 共用十份匯出。固定 22,281 張清單上，藥證適應症從 3,226 增為 3,474 張，仿單候選從 199 增為 207 張（211 → 219 列）。舊 fact ID 全數保留。詳見[固定分母門檻](architecture/audits/tw-20261214-completeness-r11-v13.json)及[136 筆重播](architecture/audits/tw-profile-cases-r11-v13.json)。成分映射與適應症分開計數。

本批按台灣主 ATC 選定抗生素，依 39 的唯一 exportpdf 連結取得 [42 份原件](architecture/audits/tw-20261214-labels-r11.json)。第 2 節只接受單一完整段落，正規化後必須與 37 全欄相符。17 份異文須核對版本，17 份無法定位須回查完整段落，[8 份可重播](architecture/audits/tw-label-cases-r11.json)。以整段雜湊定位四個本地概念，保存結構化條件及來源，不收錄原文。例查 `{"query":"衛署藥製字第024961號","sources":["tw-facts"],"context":{"origin":"label","section":"2"}}`，同時保留病情嚴重、多重抗藥與一般抗生素無效三項條件。禁止由列舉推論任意菌種與感染部位的配對或病人治療選擇。

用上一版提交 21b35bf 重建 r10 及其候選檔。依觀測表將原件命名為完整藥證號，保留取得時間、逐頁核對指紋，置於新目錄。檔案不同應開新版本。

```bash
uv run --locked python scripts/tw_refresh.py extract .cache/p6/selected .cache/p10/pages .cache/p8/check10/candidates.jsonl .cache/p10/final11
uv run --locked python -m pharmacy_mcp.presentation.tw_snapshot build .cache/p6/selected .cache/tw/r11.db --facts .cache/p10/final11/candidates.jsonl
uv run --locked python scripts/tw_refresh.py replay .cache/tw/r11.db .cache/p10/final11 .cache/replay11.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/profiles11.json
```

### r10 適應症與逐筆重播

[本機 r10](architecture/audits/tw-20261214-r10.json)使用 r8 已取回的十份 TFDA 來源及 r9 的 127 列候選。新增 6 條完整欄位用語，區分有病因限制的咳嗽與喀痰、動暈病及感冒症狀群等。藥證適應症 3,332 → 3,343 列，涉及 3,216 → 3,226 張。仿單候選 127 → 211 列，涉及 115 → 199 張。兩類逐列比對舊資料均無遺失。22,281 張固定清單尚無獨立覆核紀錄。

[觀測表](architecture/audits/tw-20261214-labels-r10.json)涵蓋上批另取的兩頁與其餘未解藥證的 160 頁。tw-section2-v2 限唯一藥證連結及完整單段第二章。統一全半形、大小寫、空白與末尾句號後，文字需與 TFDA 37 欄位一致。症狀清單即使同屬感冒，增減或調換仍停止。36 件文字不同須回查各版內容，29 件段落或詞表未對應須另取證。13 件整頁指紋變動，第二章正規化文字相同，保留前一版並待比其他章節。不得由整頁指紋變動推定醫療內容已改版。

[逐證重播](architecture/audits/tw-section2-replay-r10.json)驗收全部 84 個新增的待覆核候選。[99 個查詢](architecture/audits/tw-profile-cases-r10-v11.json)重驗既有成分與停止條件。以下同一張藥證可查到適應症候選，卻因每包和每克無法核對而維持 ambiguous。

```jsonl
{"query":"衛署藥製字第049630號","sources":["tw-facts"],"context":{"origin":"label","kind":"indication","section":"2"}}
{"query":"衛署藥製字第049630號","sources":["tw-profile"]}
```

重建時以觀測表對應版本、取得時間及完整藥證號命名原件，不加副檔名。pages 放本批 162 份，prior 放符合 previous_sha256 的 13 份舊版。指紋不符另開批次。舊版 r9 及更早擷取使用提交 f5dbc7a 的程式與當時來源。下列輸出路徑必須尚未建立。重播核對詞表加候選檔的合併指紋、每筆原件及 unreviewed 狀態。

```bash
uv run --locked python scripts/tw_refresh.py extract .cache/p6/selected .cache/p8/pages .cache/p7/extract/candidates.jsonl .cache/p8/check10 --previous-pages .cache/p8/prior
uv run --locked python -m pharmacy_mcp.presentation.tw_snapshot build .cache/p6/selected .cache/tw/r10.db --facts .cache/p8/check10/candidates.jsonl
uv run --locked python scripts/tw_refresh.py replay .cache/tw/r10.db .cache/p8/check10 .cache/replay-section2.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r10.db .cache/replay-profiles.json
```

### 第八期單一配方證據

[第十三版](architecture/audits/tw-profile-gaps-r4-v13.json)延續第十二版的 997 張，增加 22 張至 1,019/1,402（72.68%），零退步。219 張缺成分，164 張含混。停止原因可能重疊。345 張超過四成分，59 張重複，不能相加。[逐證核對](architecture/audits/tw-formulations-r10-v13.json)涵蓋第十二版只有成分數超限的 146 張，18 份 HTML 和 4 份 PDF 全部相符，124 張保留停止原因。衛署藥製字第015686號含量不合，第048659號單位未通過，均不以名稱補值。每證標的未知另計，新增 22 張均有未知標的。

[136 項查詢](architecture/audits/tw-profile-cases-r10-v13.json)涵蓋 60 張逐證配方。可用 `{"query":"衛署藥製字第011211號","sources":["tw-profile"]}` 核對 PDF 來源與每毫升組成。明列的配方不擴張抗生素交接條件。原廠成分角色按第十二版規則呈現。重建時在本機 verify 依觀測清單保留原檔與時間，前批證據不覆寫。新增證據的第 37、39、43 號匯出指紋須和前批逐一相同。

```bash
uv run --locked python scripts/tw_formulation_batch.py .cache/verify --extension --build docs/architecture/audits/tw-profile-gaps-r4-v12.json .cache/tw/r4.db .cache/tw/r10.db .cache/rebuilt13
uv run --locked python scripts/tw_formulation_batch.py .cache/verify
```

[第十二版](architecture/audits/tw-profile-gaps-r4-v12.json)對照 1,402 張，第十一版 982 張通過，本版 997 張通過，零退步。新增 apronalide 9 張、noscapine 3 張、phenyltoloxamine 3 張。全組仍有 219 張成分不足，186 張含混。78 張由缺碼轉含混。carbinoxamine 與 potassium guaiacolsulfonate 的收錄不單獨解除多成分限制。[114 筆查詢重播](architecture/audits/tw-profile-cases-r10-v12.json)包括全部新增藥證。可查衛署藥製字第015740號，核對 noscapine 與鹽酸鹽界線。

原廠產品頁 [イブA錠](https://www.ssp.co.jp/eve/products/evea/) 及[新ルル-A錠s](https://www.daiichisankyo-hc.co.jp/products/details/lulu_a_tab_s/) 分別以 evea.html 和 lulu_a_tab_s.html 存在本機驗證目錄。美國兩份標示按英文成分名加 .json 存放。逐一比對 tw_profile_mechanisms_20261214i.json 的來源，執行 `uv run python scripts/tw_profile_verify.py 路徑`。保留原廠的日文名稱、版本雜湊、觀測時間，日期未知時留空。產品頁限成分角色，查詢回傳 evidence_scope，不建立分子標的、適應症或台灣產品組合。歷史美國標示不保證核准或現行供應。

[第十一版](architecture/audits/tw-profile-gaps-r4-v11.json)從第十版唯一停止原因為超過四成分的 113 張逐張回查。[觀測清單](architecture/audits/tw-formulations-r9-v11.json)有 46 份 HTML 及 62 份 PDF，含 4 張多文件、9 張無連結。PDF 中 34 份有文字，28 份無可擷取文字。僅收單一文件、單一配方且來源一致的 28 張 HTML 和 10 張文字 PDF，合計 17 張膠囊、16 張內服液、3 張錠劑、1 張糖漿、1 張顆粒。核對 210 個成分列。固定 1,402 張由 944 增至 982，退步 0，312 張不完整及 108 張含混。683 張已映射藥證仍涉及多重或未知標的。這批增加的是產品組成證據，沒有新增臨床研究或獨立覆核。

原四成分一般規則保留。另建逐證列明的證據，限本版所列五或六項不同成分。要求唯一藥證、TFDA 37 劑型、39 唯一連結、43 全部原始欄位指紋、各碼名及含量單位均相符。HTML 需完整 1.1 節及 1.2 節界線，PDF 需完整證號與第一頁連續成分段，僅讀文字層。含量逐項以十進位比對，不取近似值。r4 及 r9 的三檔版本分別綁定，新增匯出需另批取證。截斷、缺列、重複、已知仿單版本相衝或換版時停止。離線吻合不保證現行有效，也不能當作劑量、複方療效或安全結論。

[99 例](architecture/audits/tw-profile-cases-r9-v11.json)含 38 張新配方、4 張反例及原 57 例。下例以不同劑型做成分層比較，逐成分查 warfarin。查無研究不得視為排除交互作用。

```json
{"query":"衛署藥製字第010588號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第005050號","interactor":"warfarin"}}
```

| 停止原因 | 下一步 |
|---|---|
| no_insert_link、multiple_documents | 找主管機關可核實的藥證連結，逐份確認日期與版次 |
| pdf_permit、pdf_heading | 核對原件證號和完整成分段。掃描影像或多欄交錯暫停，不用推測補字 |
| section_locator、unsupported_markup | 核對舊格式與表格邊界，補整段解析反例 |
| no_explicit_basis、unparsed_component | 另取可確認的每單位基準與完整鹽型。049630 仿單每包，43 每克，不能等同 |
| basis、incompatible_form | 核對每單位基準、劑型與規格，不能由相似品名推斷 |
| unit、split_number、amount | 029862 有單位缺值。032044 有多餘小數點。047481 的 0.2475 與 0.248 mg 須取原廠或主管機關確認 |
| component_set | 033160 的咖啡因形態及含量精度均須回查，不能以相同母成分合併 |

重建使用觀測清單列明的版本與原取得時間，單一文件以完整藥證號加 .html 或 .pdf 存在本機 verify。多份文件不擇一。安裝 Poppler 的 pdftotext，版本見觀測表。輸出至新目錄，核對 stops.json、隨包資料及固定群組差異。本機 hook 可設 PHARMACY_VERIFY_FORMULA_DIR 指向 verify 重驗原件。禁止提交全文和資料庫。

```bash
uv run --locked python scripts/tw_formulation_batch.py .cache/p8/verify --build docs/architecture/audits/tw-profile-gaps-r4-v10.json .cache/tw/r4.db .cache/tw/r9.db .cache/rebuilt11
uv run --locked python scripts/tw_profile_gaps.py .cache/tw/r4.db .cache/tw/r2/tfda-43.csv .cache/gaps11.json --baseline docs/architecture/audits/tw-profile-gaps-r4-v10.json --compact
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r9.db .cache/replay11.json
```

### 第七期同鹽名稱與多規格

[第十版](architecture/audits/tw-profile-gaps-r4-v10.json)以 PubChem CID 5281070 的同鹽兩個名稱核對 d 型，未納入消旋物。另採 openFDA 對 brompheniramine、meclizine、ascorbic acid 的標示。後兩項未指派確定標的。固定 1,402 張補 5 張至 944 張，另 4 張仍含混。剩 312 張不完整及 146 張含混。美國標示另支持 ceftriaxone、piperacillin 與 tazobactam 的成分機制。後兩項分別追到同一標示 12.4，不推定個別產品、菌種或病人適用。[57 例](architecture/audits/tw-profile-cases-r9-v10.json)含兩例重複規格停止。

[r9](architecture/audits/tw-20261214-r9.json)使用 r8 原有十檔與 85 列候選。[105 份仿單](architecture/audits/tw-20261214-labels-r9.json)另增 42 列，49 件段落未對應、5 件藥證欄位無法確認或不符、9 件待比版本。共 127 列涉及 115 張，獨立覆核仍為零。依觀測表將同版本原件存為藥證號，保留取得時間。更版須另建批次。

```bash
uv run --locked python scripts/tw_refresh.py extract .cache/p6/selected .cache/p7/pages .cache/p6/extract/candidates.jsonl .cache/p7/extract
uv run --locked python -m pharmacy_mcp.presentation.tw_snapshot build .cache/p6/selected .cache/tw/r9.db --facts .cache/p7/extract/candidates.jsonl
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r9.db .cache/replay10.json
```

### 第六期完整來源與抗生素

[r8](architecture/audits/tw-20261214-r8.json)的[十份來源](architecture/audits/tw-20261214-selection-r8.json)都通過匯入。TFDA 36、37 下載時以 HTTP/1.1 並預留大型檔案的傳輸時間，分別取回 10,099,624 與 3,836,849 位元組，ZIP 目錄和 CRC 均完整。36 指紋與前版相同，37 的變動涉及 712 張藥證。圖譜的 4,850 筆增減列只在製程不同，按雙分號分割、去除各段首尾空白並保留重複次數排序後差異消失。此為比對提示。原始列與順序保留，不能據此斷定更名、移轉或製程實質相同。兩檔最高異動日期各為 2026-12-07 和 2026-12-11。12 月 14 日為取檔日。

[仿單觀測](architecture/audits/tw-20261214-labels-r8.json)記錄 79 件。53 件交給第二章擷取，17 件通過欄位比對，25 件段落未對應，3 件藥證欄位未對應或有差異，8 件已有候選須另比版本。26 件抗生素另查機轉，未計入這批第二章增量。總計 85 列候選、73 張不同藥證。未將仿單或下游原始檔案隨包提供。

重建時保持原本檔名及取得時間，raw8 放入十份對應原檔和 retrieval.json，pages 只放入觀測表內 section2 非 outside_extraction_batch 的檔案。r7 使用與 r6 相同的候選檔。每次選用新路徑。重取若版本改變就另開批次。

```bash
uv run --locked python scripts/tw_refresh.py select .cache/tw/r7.db .cache/p4/selected .cache/p6/raw8 .cache/p6/selected
uv run --locked python scripts/tw_refresh.py extract .cache/p6/selected .cache/p6/pages .cache/p5/extract/candidates.jsonl .cache/p6/extract
uv run --locked python -m pharmacy_mcp.presentation.tw_snapshot build .cache/p6/selected .cache/tw/r8.db --facts .cache/p6/extract/candidates.jsonl
uv run --locked python -m pharmacy_mcp.presentation.tw_snapshot audit .cache/tw/r8.db
uv run --locked python scripts/tw_duplicate_review.py .cache/tw/r4.db docs/architecture/audits/tw-profile-gaps-r4-v9.json .cache/repetitions.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r8.db .cache/cases.json
```

[固定群組](architecture/audits/tw-profile-gaps-r4-v9.json)增加 18 張含 chlormezanone 及 1 張含 ephedrine 的複方。未減少分母或放寬條件。未解的 321 張不完整、142 張含混，640 張已映射結果仍有未知或多重標的。[59 張重複列](architecture/audits/tw-duplicates-r4-v9.json)中 160 組處方基準欄不同，15 組含量欄不同，17 組欄位完全相同。逐張查仿單的劑型和規格分組，不合併、不相加。同一張可含多組。第九版字典另收 pyridoxine 與六項抗生素機轉，不另外加到固定分母成果。

### 同一藥證的多組處方

第三版起的逐次查詢重播報告及已被後續版本取代的第六、八至十六及二十三版缺口報告、第八至四十三版逐次完整度報告、r6 至 r10 快照報告、第十四版分組及第十六、十七版複方觀測表、r8 至 r10 仿單收錄報告、第十一與十三版配方觀測表及第九版重複列報告保留在 Git 和文件站，從 sdist 排除。Memory Bank、ROADMAP、文件網站的 Markdown、assets 與 mkdocs.yml 保留在 Git，不放入 sdist。程式、隨包知識與測試所需的基線仍收錄，套件大小門檻不變。

[重抓紀錄](architecture/audits/tw-20261214-recheck-r11.json)顯示 TFDA 十份檔案及健保 225,124 列均與 r11、r2 的輸入一致。沿用本機庫，抓取時間不代表資料生效日。[第十四版](architecture/audits/tw-profile-gaps-r4-v14.json)隨包增加 14 張逐證配方，1,019 → 1,033/1,402（73.68%），無退步。219 張缺成分，150 張含混。這是成分映射，734 張已映射藥證仍有標的未定。

[59 張逐證結果](architecture/audits/tw-variants-r11-v14.json)保留 19 張缺碼、7 張缺唯一 HTML，其餘 19 張待檢視段落、劑型、分組或劑量。033257 的 0.1125 與 0.113 mg 不視為相同。015287 缺分組，048683 不將日夜合併。八份整頁指紋改變的文件，分別比較第 1.1 節解析值與第 2 節規範化文字，僅在兩者一致時繼續核對原索引版本，未推定全文等同。PubChem CID 2447 只驗證別名。

以完整藥證號為檔名，保留每次抓取原始時間。pages 放本次 HTML，prior 放與索引相符的舊版。依逐證結果中的 URL 和 SHA-256 核對原件與 PubChem 回應。缺少原件須重查，不能沿用結論。

```bash
uv run --locked python scripts/tw_formulation_variants.py docs/architecture/audits/tw-profile-gaps-r4-v13.json .cache/tw/r4.db .cache/tw/r11.db .cache/pages .cache/prior .cache/bromvalerylurea.json .cache/variants
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases14.json
```

[152 個查詢案例](architecture/audits/tw-profile-cases-r11-v14.json)包含 `{"query":"衛署藥製字第011929號","sources":["tw-profile"]}`。查 `variant_rows` 可分辨兩組膠囊殼原列，均為每粒 chlorzoxazone、acetaminophen 各 150 mg。只輸出共通有效成分。不能推定賦形劑相同、可替代性或特定組別正在供應。新增或缺少組別、碼名或指紋異動均停止。

### 分開驗證鹽型與生化角色

[第十五版缺口與增量](architecture/audits/tw-profile-gaps-r4-v15.json)新增 5 個成分、9 個代碼。缺碼由 219 降至 183 張，其中 4 張通過整證映射，另 32 張超過一般成分上限，含 4 張重複組別。含混由 150 增至 182 張。固定群組 1,033 → 1,037/1,402，無退步。已映射但仍有未知或多重標的的藥證由 734 增至 738 張。未變更本機 TFDA 和健保索引。

[157 項查詢重播](architecture/audits/tw-profile-cases-r11-v15.json)包含 `{"query":"衛署藥製字第037317號","sources":["tw-profile"]}`。此證的咖啡因、硝酸硫胺明、核黃素及菸鹼醯胺均可追溯。讀取 `components[].form_evidence` 核對 PubChem CID 10762 的兩個鹽名、組分 944 與 1130、thiamine 身分 1130。不可由此換算鹽重。內衛藥製字第001450號仍須停止。

- B1、B2、菸鹼醯胺在 `mechanisms` 標明 `evidence_scope=biochemical_role`。B2 的反應出自 B6 注射劑標示，不代表該產品含 B2。B3 的生化說明出自膳食補充品，未採用菸鹼酸降脂效果。
- Triprolidine 的 H1 拮抗來自美國複方中明列的單一成分段落。Dimenhydrinate 的精確作用機轉未明。兩者均不使不完整處方通過映射。
- 依隨包 `tw_profile_mechanisms_20261214j.json` 的網址保存五份 openFDA 回應為成分英文鍵加 `.json`。另依 `salt_identity`、`components`、`moiety` 網址分別保存為 `thiamine%20mononitrate.json`、`parts.json`、`thiamine-cid.json`。連同前批原件以 `PHARMACY_VERIFY_LABEL_DIR` 指定資料夾，暫存對應資料後由本機 pre-commit 核對版本、欄位指紋與 CID。原件不入包。

### 補齊代碼後如何核對複方

[第十六版](architecture/audits/tw-profile-gaps-r4-v16.json)固定分母從 1,037 增至 1,055/1,402（75.25%），無退步。183 張仍缺碼，164 張組成含混。756 張已映射藥證仍有未知或多重標的。此次更新隨包配方，沿用原本的 TFDA r11、健保 r2 與交互作用證據。

[32 張逐證結果與下一步](architecture/audits/tw-combinations-r11-v16.json)來自第十四版缺碼且第十五版轉為含混的交集。3 張缺仿單連結，29 張共取得 30 份原件，15 張單一配方與 3 張分組配方通過。9 份整頁異動已比對兩版的完整成分和適應症，049170 仍因部分列缺基準而停止。另有 041828 的含量描述與仿單同為 0.0625 mg，數值欄卻是 0.063 mg，不自動改寫。052586 須查證原件的 HC1 拼寫和基準。

[179 筆實際查詢](architecture/audits/tw-profile-cases-r11-v16.json)包含 `{"query":"衛署藥製字第026510號","sources":["tw-profile"]}`。六組各八成分，查 `variant_rows` 保留 48 列。027902 的每包 1.2 g 與 032145 的每克基準分開。018831 依核對過的第一頁記錄每包 1 g，含無水咖啡因，使用證上實際代碼。030982 的雙欄 PDF 以原始文字順序抽取，核對呈現頁面後限該文件指紋。未提供證據的產品維持一般四成分限制。

在新目錄依逐證結果下載，保留原件及觀測時間。唯一文件用完整證號加 `.html` 或 `.pdf`，019968 依連結順序加 `-0.pdf` 和 `-1.pdf`。prior 以完整證號為檔名，提供與索引匹配的舊版。需安裝 Poppler 的 pdftotext。新版本指紋不符應重核，不得改寫已凍結報告。

```bash
uv run --locked python scripts/tw_formulation_combinations.py docs/architecture/audits/tw-profile-gaps-r4-v14.json docs/architecture/audits/tw-profile-gaps-r4-v15.json .cache/tw/r4.db .cache/tw/r11.db .cache/pages .cache/prior .cache/combinations
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases16.json
```

### 複方排版與成分型態再查

[第十七版](architecture/audits/tw-profile-gaps-r4-v17.json)從 1,055 增至 1,065/1,402（75.96%），無退步。183 張缺碼，154 張組成含混。766 張已映射藥證仍有未知或多重標的。資料只涵蓋固定群組，不能代表全台藥品。隨包配方累計 102 張。

[18 張再查](architecture/audits/tw-combinations-r11-v17.json)涵蓋前一輪未能定位的 11 個 PDF 標題、詞表或文字順序變動及成分對照反例。14 份 PDF 原件指紋一致，按原始文字順序核對第一頁的完整段落。4 份 HTML 有不同整頁指紋，兩次的第 1.1 節基準與成分量、第 2 節規範化文字相同。10 張通過。4 張 PDF 標題或表格尚不能可靠擷取，3 張型態不一致，011493 的計量欄拼寫未確認。原始列、仿單與證據身分分別保留。

[196 個案例](architecture/audits/tw-profile-cases-r11-v17.json)可用 `{"query":"衛署藥製字第041827號","sources":["tw-profile"]}` 查詢。PubChem CID 3516 核對 Guaiphenesin 別名。041828 仍因數值不符停止。046182 的原件與成分列皆明列無水咖啡因，保留其 2820009450 代碼。033160 只列普通咖啡因而仿單明列無水型，須停。042436、043792 未同時確認立體化學，不能省略 DL 前綴。

依逐證報告保存兩次原件、觀測時間和 SHA-256。new17 用完整證號加 `.pdf` 或 `.html`，prior17 的 PDF 保留副檔名，HTML 以完整證號為檔名，另存 PubChem 原始回應為 `3516.json`。只有對應版本可重播，日後變動須另外核對。

```bash
uv run --locked python scripts/tw_formulation_combinations.py --recheck docs/architecture/audits/tw-profile-gaps-r4-v15.json docs/architecture/audits/tw-profile-gaps-r4-v16.json .cache/tw/r4.db .cache/tw/r11.db .cache/new17 .cache/prior17 .cache/recheck17
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases17.json
```

### 影像仿單如何核對

[38 張原頁紀錄](architecture/audits/tw-scan-pages-r11-v18.json)取自第十七版仍因成分數停止、列數五到六、當地已取得單一 PDF 且無可用文字層的藥證。重抓 38 份，兩次檔案逐一相同。012230 的連結只顯示尚無資料。031762 作用說明提及 Thiamine HCl，成分表未列，即使數值吻合也停止。027207 的咖啡因型態不一致。其他停止原因及下一步見各證號欄位。

原件不入庫。開發 Agent 以文字辨識輔助定位，直接查看第一頁、按成分欄轉錄英文名稱和 mg 數值，統一大小寫與空格。重播驗證檔案指紋、已記錄的結構化轉錄與兩份匯出，無法獨立重讀像素。兩次取得同檔也不能證明生效日期或是最新核准版本。重核時依完整證號保存兩次下載為 prior18 和 current18 下的 `<完整證號>.pdf`，依紀錄另存 PubChem CID 3516 同義詞原始回應到 current18/3516.json。指紋不符另開新版。下列指令從 repo 根目錄執行。

```bash
pdftoppm -f 1 -l 1 -singlefile -scale-to-x 3360 -scale-to-y -1 -png .cache/current18/衛部藥製字第059712號.pdf .cache/page
uv run --locked python scripts/tw_formulation_scans.py .cache/prior18 .cache/current18 .cache/tw/r4.db .cache/tw/r11.db .cache/formulas18.json
```

證號前綴必須一致，只允許明確的五位數補一個前導零。例如第 12816 號對應 012816。Glyceryl guaiacolate 和 Guaiacol glyceryl ether 在 CID 3516 同列，保留證上成分代碼。無水咖啡因限定原件及該證原列均支持的型態。每包 2.5 g、每克、每錠與每膠囊分開，不能推算臨床劑量。

[第十八版](architecture/audits/tw-profile-gaps-r4-v18.json)由 1,065 增至 1,092/1,402（77.89%），無退步。新增 27 張轉錄與 11 張停止紀錄。隨包配方共 129 張。183 張仍缺碼，127 張含混。已映射但有標的未知或多重者由 766 增至 793 張。這是固定群組的成分涵蓋率，不能代表台灣全體藥品或機制完整度。

[234 個查詢](architecture/audits/tw-profile-cases-r11-v18.json)含原 196 個不變的結果。原件及匯出指紋須符合批次，來源不同時停止沿用逐證判斷。比對本機建檔與隨包資料時可執行下列指令。

```bash
cmp .cache/formulas18.json src/pharmacy_mcp/data/tw_profile_formulations_20261214f.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases18.json
cmp .cache/cases18.json docs/architecture/audits/tw-profile-cases-r11-v18.json
```

| tw-profile 查詢 | Agent 能取得的資訊 |
|---|---|
| `{"query":"衛部藥製字第059712號","sources":["tw-profile"]}` | `formulation.method=agent_page_transcription`，`review=unreviewed`，六成分。每克含 12.5 mg Dextromethorphan HBr。保留每包 1.2 g 的欄頭 |
| `{"query":"衛署藥製字第031762號","sources":["tw-profile"]}` | `formulation_stop=narrative`，查看 `page_stop.next_step` 及來源，不產生機制或交互作用查詢 |

### 只因缺碼停止的 23 張藥證

[逐證重查清單](architecture/audits/tw-small-products-r11-v19.json)凍結第十八版僅有 `uncurated_code` 的 23 張。取得 21 份原件，2 張沒有連結。每筆保留 37 劑型、39 連結、43 完整有序列指紋與文件版本。046047 兩版列次序不同，原列各自核實。046047、048766 的 HTML 整頁指紋不同，第 1.1 節可見文字及第 2 節內容相同。只有 4 張符合完整每錠配方檢查，其餘 19 張列出停止原因與下一步。查核本身不增加涵蓋率。

039645 資料列為鹽酸鹽，原件為氫溴酸鹽。024428 的製粒總重含 gelatin 或 glycerol tristearate，不能當作活性成分重量。026027 的每錠及六錠欄分開核對。查核不建立用量建議。依指紋將下載文件放在 pages19，以完整證號加 `.pdf` 或 `.html` 命名，另將兩份已建索引的 HTML 放在 prior19，以完整證號命名，不加副檔名。原件不同須另行建版。重播需 Poppler。

```bash
uv run --locked python scripts/tw_small_products.py .cache/tw/r4.db .cache/tw/r11.db .cache/pages19 .cache/prior19 .cache/checked19.json
```

### 成分與產品證據分開查詢

[第十九版](architecture/audits/tw-profile-gaps-r4-v19.json)從 1,092 增至 1,096/1,402（78.17%），無退步。未對照的成分列從 416 降至 373。13 張補齊缺碼，只有 4 張每錠配方通過，9 張組成含混仍停止。剩餘 170 張缺碼、136 張含混。797 張已映射藥證仍有多重或未知標的，不能以成分命中推定有確定標的。

美國標示分別支持 scopolamine、phenobarbital、dyphylline、quinine、ammonium chloride、methyltestosterone 的藥理敘述與 taurine 的生化角色。後者只見於 ursodiol 代謝反應，未證實補充效果或交互作用。PubChem CID 2519 與 3182 核對 Anhydrous caffeine 與 Dihydroxypropyl theophylline。每個來源保留版本、適用限制、日期與欄位指紋。未提供台灣臨床用藥建議。

[257 個重播案例](architecture/audits/tw-profile-cases-r11-v19.json)中原 234 個結果一致。用 `{"query":"衛署藥製字第013931號","sources":["tw-profile"]}` 查四成分和 `product_check.per_tablet_mg`。衛署藥製字第039645號會回傳 `formulation_stop=salt_conflict` 和 `product_check.next_step`，停止機制與交互作用推論。當資料列、匯出或索引仿單不符時不套用舊判讀。這些都是未獨立覆核的結構化證據。

以先前的驗證目錄為底，按 `tw_profile_mechanisms_20261214k.json` 的來源 URL 取回標示，以成分鍵加 `.json` 儲存，PubChem 以 CID 加 `.json`。使用上節產出的 checked19.json 核對整批產品證據。

```bash
uv run --locked python scripts/tw_profile_verify.py .cache/verify19
uv run --locked python -c 'import json, pathlib; p=pathlib.Path("src/pharmacy_mcp/data/tw_profile_mechanisms_20261214k.json"); assert json.loads(p.read_text())["product_checks"] == json.load(open(".cache/checked19.json"))'
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases19.json
cmp .cache/cases19.json docs/architecture/audits/tw-profile-cases-r11-v19.json
```

### 九張補碼後的複方

[第二十版](architecture/audits/tw-profile-gaps-r4-v20.json)從 1,096 增至 1,100/1,402（78.46%），無退步。剩 170 張缺碼、132 張含混。801 張已映射藥證的標的仍未知或有多個。上游 TFDA r11、健保 r2 及交互作用證據未變更。

[逐證處理](architecture/audits/tw-combinations-r11-v20.json)記錄 9 張藥證、9 份連結文件。010387 無連結，009495 有兩版，先核對成分角色再判斷版本。000727 登記為漱口劑，原件載內服。004730 有多種單位與添加物，013908 原件拼寫有異。這五張均保留含混。三張 HTML 的兩次下載及索引版本第 1.1 節可見文字和第 2 節擷取內容一致，四張單一 PDF 的兩次原檔相同。

[266 項重播](architecture/audits/tw-profile-cases-r11-v20.json)保留前版 257 項結果。內衛藥製字第015313號為每膠囊十一項，衛署藥製字第015112號及第029847號為每毫升九項及六項。查 `{"query":"衛署藥製字第030564號","sources":["tw-profile"]}` 可見第二頁每兩粒的七項含量及 `two_capsules` 基準。兩份 PDF 由 Agent 逐欄轉錄，未獨立覆核。CID 1983 和 3516 分別證實 N-Acetyl-p-aminophenol 及 Guaiacol glycerin ether 別名。不推論用量或臨床等效。

按觀測指紋在獨立的 follow20 目錄保存原件。單一連結的兩次下載使用 `first-<證號>.pdf`、`latest-<證號>.pdf`，HTML 使用相同命名加 `.html` 副檔名，索引版 HTML 不加前綴。009495 依連結順序以完整證號加 `-0.pdf`、`-1.pdf`，另備 1983.json 與 3516.json。指紋或成分欄變動須另外追蹤，重播不會自行判讀像素。

```bash
uv run --locked python scripts/tw_formulation_followup.py .cache/tw/r4.db .cache/tw/r11.db .cache/follow20 .cache/formulas20.json
cmp .cache/formulas20.json src/pharmacy_mcp/data/tw_profile_formulations_20261214g.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases20.json
cmp .cache/cases20.json docs/architecture/audits/tw-profile-cases-r11-v20.json
```

### 鹽型、母體與仿單衝突

[第二十一版](architecture/audits/tw-profile-gaps-r4-v21.json)維持 1,100/1,402。未辨識成分列從 373 降至 348，缺碼 170 → 158 張，含混 132 → 144 張。PubChem CID 9933439、5483943、443753 支持 noscapine hydrochloride、dextromethorphan hydrochloride、calcium pantothenate 的名稱及組分。Dexpanthenol Injection 標示只支持泛酸的生化角色。不得推定實際產品鹽型、有效重量或可替代性。

[270 項重播](architecture/audits/tw-profile-cases-r11-v21.json)中，前版唯一變更是衛署藥製字第039645號由缺碼轉為含混。查 `{"query":"衛署藥製字第039645號","sources":["tw-profile"]}` 可見 TFDA 43 登記 HCl 與 PDF 第一頁 Hydrobromide 的衝突，另有每毫升 0.133 與 0.1334 mg 差異。034273 的 HTML 亦為 Hydrobromide，另有未解成分。兩張均不回傳機制推論。原件或列變動即停止引用舊差異。

依隨包 tw_profile_mechanisms_20261214l.json 所列 URL 與指紋，在前版驗證目錄加入每個鹽型 CID 的 `<CID>-synonyms.json`、`<CID>-components.json`、`<CID>-parent.json`、`pantothenic acid.json` 及完整證號為檔名的 034273 HTML 和 039645 PDF。以 `uv run --locked python scripts/tw_profile_verify.py .cache/verify` 核對。

### 十二張補碼後的鹽類複方

[第二十二版](architecture/audits/tw-profile-gaps-r4-v22.json)由 1,100 增至 1,105/1,402（78.82%），零退步。缺碼 158 張、含混 139 張。新增五張都有至少一個未知或多重標的，該數量從 801 增至 806。不能將配方涵蓋率當作機轉涵蓋率。TFDA r11、健保 r2 及交互作用證據未變更。

[逐證處理](architecture/audits/tw-combinations-r11-v22.json)保留來源、觀測時間、指紋與七張未解原因。006428 有兩版，016501 有原料名稱差異，028994 數值欄空白，031056 未確認立體標記，039645 鹽型衝突，041479 單位分母不符，047047 需確認顆粒原料含量基準。均不得從相近拼法、數值或藥理類別推定同一配方。

[280 項重播](architecture/audits/tw-profile-cases-r11-v22.json)保留前版全部 270 項結果。查 `{"query":"衛署藥製字第011850號","sources":["tw-profile"]}` 可追溯 TFDA 43 第 57271 至 57275 列、仿單 1.1 節每毫升五項及 PubChem CID 9933439。041495 只接受每粒 400 mg 的登記基準。001535、004561、039814 由 Agent 逐欄轉錄 PDF 第一頁，保留前導零差異和證號旁的 GMP 字樣。004561 兩份來源均列 chlorpheniramine maleate 每錠 12.5 mg，僅重現原載數字。所有資料均未經獨立覆核，不提供用量或替代建議。

依第二十版命名保存原件於 follow22 目錄。006428 的兩份 PDF 依連結順序以完整證號加 `-0.pdf`、`-1.pdf` 保存。重播比對單一 PDF 兩次原檔或 HTML 三次觀測的第 1.1 及 2 節，並核對完整配方和兩版登記列。PDF 只驗證固定原件與轉錄資料，無法獨立辨識影像。

```bash
uv run --locked python scripts/tw_formulation_followup.py .cache/tw/r4.db .cache/tw/r11.db .cache/follow22 .cache/formulas22.json --version 22
cmp .cache/formulas22.json src/pharmacy_mcp/data/tw_profile_formulations_20261214h.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases22.json
cmp .cache/cases22.json docs/architecture/audits/tw-profile-cases-r11-v22.json
```

### 網頁仿單的處方分組與日夜欄

[第二十三版](architecture/audits/tw-profile-gaps-r4-v23.json)由 1,105 增至 1,113/1,402（79.39%），零退步。剩 158 張缺碼、131 張含混。已映射但有未知或多重標的的產品由 806 增至 814。上游 TFDA r11、健保 r2 和交互作用證據未變。

前版含混藥證中，55 張只有一份 TFDA HTML 連結。保留已有重播的 14 張，另核對其餘 [41 張的觀測紀錄](architecture/audits/tw-html-r11-v23.json)。032044、040348、061472 分別核對每毫升、每粒及每包的基準，未將每包當成每克。033902、036441、038478、046753、057156 所有組別都與仿單配方一致，保留各列來源。查 `{"query":"衛署藥製字第038478號","sources":["tw-profile"]}` 可讀到六個口味組的 24 列，只列四種共通有效成分。不得推定賦形劑或臨床替代性。

其餘 33 張均保留停止原因與下一步。查 `{"query":"衛署藥製字第047807號","sources":["tw-profile"]}` 會在 `page_stop.separate` 分開列出日夜兩種每包 5 g 的標示成分。055055 的日夜欄來自仿單，登記列沒有標明時段，只核對兩套配方，不指定錠型和時段的關係。兩張的 `formulation_stop` 均為 `day_night`，不合計、不提供整張藥證的機制或交互作用推論。048659 有兩列登記單位空白。050211 先核對兩版本每一列與重複次數，再按匯出版本驗證不同列序的指紋，仍缺分組計量基準。

按觀測紀錄以 `prior-<完整證號>.html`、`first-<完整證號>.html`、`latest-<完整證號>.html` 保存三次原件。017127 一次未回傳仿單的回應另記失敗指紋，不執行腳本，重試取得的仿單用於核對。比對有效成分欄與適應症欄，032026 只記錄有影像，未辨識圖內資料。新觀測與歷史指紋不同時須另立版本。所有結構化紀錄未經獨立覆核。[321 項重播](architecture/audits/tw-profile-cases-r11-v23.json)保留前版 280 項結果。

```bash
uv run --locked python scripts/tw_formulation_html.py .cache/tw/r4.db .cache/tw/r11.db .cache/html23 .cache/formulas23.json
cmp .cache/formulas23.json src/pharmacy_mcp/data/tw_profile_formulations_20261214i.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases23.json
cmp .cache/cases23.json docs/architecture/audits/tw-profile-cases-r11-v23.json
```

### 追溯內嵌成分圖

[第二十四版](architecture/audits/tw-profile-gaps-r4-v24.json)增加 032026 一張，達 1,114/1,402（79.46%），零退步。158 張缺碼、130 張含混。815 張已映射產品仍有未知或多重標的。TFDA r11、健保 r2、交互作用證據未變。[321 項重播](architecture/audits/tw-profile-cases-r11-v24.json)中其餘 320 項結果不變。

以 `{"query":"衛署藥製字第032026號","sources":["tw-profile"]}` 查詢，會同時引用[仿單](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第032026號)和[成分圖](https://mcp.fda.gov.tw/insert/imagedata/9391d613-5afc-4099-8505-2bd7ed6d576c?c=3p)。三份 HTML 有相同的唯一內嵌連結，兩次取得的 JPEG 指紋相同。Agent 逐欄轉錄每粒六項並核對兩份匯出，不採圖中療效描述。未經獨立覆核。離線查詢只確認保存的觀測版本，無法偵測同一網址即時換圖。

保留前版的 image 停止紀錄。僅接受相同證號、網址、原件、列指紋與前版停止紀錄的補件。按[觀測及轉錄紀錄](architecture/audits/tw-embedded-r11-v24.json)在 html23 目錄增加 `first-衛署藥製字第032026號.jpg` 及 `latest-衛署藥製字第032026號.jpg`。重播會核對檔案、連結與結構化配方，並不重新判讀像素。

```bash
uv run --locked python scripts/tw_formulation_embedded.py .cache/tw/r4.db .cache/tw/r11.db .cache/html23 .cache/formulas24.json
cmp .cache/formulas24.json src/pharmacy_mcp/data/tw_profile_formulations_20261214j.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases24.json
cmp .cache/cases24.json docs/architecture/audits/tw-profile-cases-r11-v24.json
```

### 單一 PDF 的成分差異與日夜錠

[第二十五版](architecture/audits/tw-profile-gaps-r4-v25.json)由 1,114 增至 1,121/1,402（79.96%），零退步。剩 158 張缺碼、123 張含混。已映射但有未知或多重標的的產品增至 822 張。沿用 TFDA r11、健保 r2 及既有交互作用證據。

[28 張仿單](architecture/audits/tw-pdf-r11-v25.json)兩次取得的 PDF 各自相同。Agent 逐欄轉錄第一頁，未獨立覆核。011902、012298、021251、048170 以每毫升核對，020682、026203 以每粒核對。016028 保留兩組各四列的每錠配方，僅回傳一次共通成分。其餘 21 張保留原因與下一步。以完整藥證查詢，例如 `{"query":"衛署藥製字第036487號","sources":["tw-profile"]}`。

| 證號末六碼 | 可重播結果 |
|---|---|
| 036487 | `page_stop.difference` 保留登記 carbinoxamine maleate 與仿單 chlorpheniramine maleate。即使數字相同，仍不合併 |
| 016367、047343 | 分別為每糖衣錠無水咖啡因 15 與 5 mg，以及每毫升 dl-methylephedrine hydrochloride 0.248 與 0.2475 mg。未自行選版或捨入 |
| 049524、050166 | `page_stop.separate` 只重現仿單日夜兩欄。049524 保留登記夜錠標記原有的 ?G。兩張均不合計、不推定整張藥證的交互作用 |
| 028219、039977 | 口味標記截斷或原始列重複而缺乏可區分的分組。停止條件不因數值相同解除 |

[349 項重播](architecture/audits/tw-profile-cases-r11-v25.json)保留舊 321 項結果。將兩次原件依指紋存為 `first-<完整證號>.pdf`、`latest-<完整證號>.pdf`，另依第二十版備妥 1983.json、3516.json。重播會核對原件、轉錄、來源版本與兩版登記列，未重新判讀像素。查詢離線使用觀測版本，不保證現行線上版本或產品供應狀態。

```bash
uv run --locked python scripts/tw_formulation_pdf.py .cache/tw/r4.db .cache/tw/r11.db .cache/pdf25 .cache/formulas25.json
cmp .cache/formulas25.json src/pharmacy_mcp/data/tw_profile_formulations_20261214k.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases25.json
cmp .cache/cases25.json docs/architecture/audits/tw-profile-cases-r11-v25.json
```

### 同一藥證有多份仿單時

[第二十六版](architecture/audits/tw-profile-gaps-r4-v26.json)從 1,121 增至 1,130/1,402（80.60%），零退步。剩 158 張成分未完全對照、114 張含混。831 張已映射產品仍有未知或多重標的。沿用 TFDA r11、健保 r2、交互作用證據。此比例只描述固定群組的成分對照。

[19 張藥證的來源記錄](architecture/audits/tw-multi-r11-v26.json)包含 46 個連結及 41 種檔案雜湊，兩次觀測逐檔一致。Agent 逐欄轉錄第一頁，未獨立覆核。只有各份分別具備相同基準、完整成分及精確含量，且與兩版登記列相符，才提供共通成分。不能用其他文件補缺欄。離線查詢綁定已觀測版本，不能確定網站後續是否更新。讀取 `formulation.documents` 或 `page_stop.documents` 全部引文，外層 `url` 為第一筆連結，沒有優先權。

以 `{"query":"衛署藥製字第013666號","sources":["tw-profile"]}` 查詢。下列證號除 009495 為內衛藥製字外，均為衛署藥製字。

| 證號末六碼 | 共通成分或停止原因 |
|---|---|
| 013666 | 登記「銳利」、兩份仿單「銳立」。僅按藥證比對黃、白兩組，均為每錠 acetaminophen 500 mg。保留兩個列號，賦形劑不同，不合計、不當作同義品名或替代藥 |
| 016387、012193、033941、035200、048425 | 每毫升。016387 六個連結只有三種內容，不能當作六份獨立證據 |
| 006428、019968、034828 | 分別按每糖衣錠、每公克、每粒膠囊。019968 兩份各列九項成分 |
| 009495、006130、022197、042367 | 主成分界線、證號、頁面完整性或計量基準不足 |
| 017008、020163、031388、032245 | 拼字、立體型、品名或含量差異。031388 的安速風達感冒液與感風痛友感冒液尚無核定變更日期 |
| 048647、052574 | 同一標記下列重複，不能依賦形劑口味替登記列分組 |

[364 項查詢](architecture/audits/tw-profile-cases-r11-v26.json)核對每份引文。舊 349 項有 345 項不變，006428、013666、019968 新增映射，009495 補上停止原因。新增 15 項。將兩次原件依清單順序從 0 起存為 `first-<完整證號>-<序號>.pdf`、`latest-<完整證號>-<序號>.pdf`。重建會檢查原件指紋與已保存轉錄，未重新判讀像素。歷史版本的查詢範例請在對應 Git 版本執行。

```bash
uv run --locked python scripts/tw_formulation_multi.py .cache/tw/r4.db .cache/tw/r11.db .cache/pdf26 .cache/formulas26.json
cmp .cache/formulas26.json src/pharmacy_mcp/data/tw_profile_formulations_20261214l.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases26.json
cmp .cache/cases26.json docs/architecture/audits/tw-profile-cases-r11-v26.json
```

### 查詢甘草萃取物與單體的界線

[證據包 2026.12.14.95](architecture/ddi-evidence.md#licorice)可查六組研究配對。台灣案例仍為 tw-profile/94。重播第 94 版 495 例時只換 ddi_snapshot，校驗值見[取證紀錄](architecture/audits/ddi-20261214-licorice-sources.json)。

[第二十七版](architecture/audits/tw-profile-gaps-r4-v27.json)在 1,402 張固定藥證中由 1,130 增至 1,146（81.74%），零退步。142 張尚未完全對照、114 張含混。847 張已映射產品仍有至少一項未知或多重標的，包含本批全部 16 張。[396 項重播](architecture/audits/tw-profile-cases-r11-v27.json)保留舊 364 項結果。

[本輪重新下載](architecture/audits/tw-20261214-selection-v27.json)發現 TFDA 36 初次只收到 9,486,336 位元組，捨棄截斷 ZIP，改用 HTTP/1.1 再取 10,099,624 位元組，通過 CRC。十份 TFDA 檔案均與 r11 同指紋，健保 CSV 與 r2 相同，保留兩庫原索引日期。改動在隨包結構化配方與取證紀錄。來源指紋相同不能保證指定日期的法規效力或供應。

以 `{"query":"衛署藥製字第011195號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第012684號","interactor":"warfarin"}}` 查詢。

- `products[].materials["glycyrrhiza extract"]` 的 `extract_mg` 分別為每毫升 6、0.21 mg。其餘成分按原有規則查詢。比較的 `same_registered_material` 須同名、同碼且登記範圍一致，見[原料比較](#material-keys)。兩者的分子組成是否相同仍未知。
- [NCCIH 甘草資料](https://www.nccih.nih.gov/health/licorice-root)列出多種甘草和去甘草酸產品。該頁僅解釋為何要保留未知值，不能辨認台灣產品的物種、萃取比例或甘草酸含量。材料不列入 `mechanisms`、`interaction_queries` 或自動配對。下游須顯示 `ddi_status=not_assessed`。不得推定整張處方安全、劑量或可替換性。
- [逐證來源與下一步](architecture/audits/tw-extract-r11-v27.json)限 v26 僅缺 9200004401 的 32 張。29 張共 31 份連結文件。13 份 HTML 各比對兩次觀測的第 1.1 節與正規化第 2 節。18 份 PDF 各比對兩次原檔及 Agent 第一頁轉錄。所有轉錄均未獨立覆核。重建核對檔案與轉錄指紋，未重新辨識影像。
- 9 張 HTML、7 張 PDF 藥證通過。034303 的三份 PDF 各自列齊七項。041471 六組處方標示各自核對六項，不合計。012684 的 Glyceryl Guaiacolate 經既有 PubChem CID 3516 同義詞比對，保留登記代碼。未對其他藥證套用 9200004401，不合併 9200004405。
- 13 張附停止原因。例如 036457 登記 carbinoxamine maleate，仿單寫 chlorpheniramine maleate。032218 登記含甘草萃取物，仿單第一頁只列其餘五項。011298、022716、031083 缺 TFDA 39 連結，須追查可核實證號的原件。上述 16 張仍列缺口。

原件存為 `bot-first-<證號>.html`、`bot-latest-<證號>.html`，PDF 改用 `.pdf`。034303 在證號後加 `-0`、`-1`、`-2`。另備 `3516.json` 與 `licorice.html`，依來源指紋精確重建。網頁變動需另立新觀測。

```bash
uv run --locked python scripts/tw_formulation_extract.py .cache/tw/r4.db .cache/tw/r11.db .cache/extract27 .cache/formulas27.json
cmp .cache/formulas27.json src/pharmacy_mcp/data/tw_profile_formulations_20261214m.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases27.json
cmp .cache/cases27.json docs/architecture/audits/tw-profile-cases-r11-v27.json
```

### 單方作用與複方證據

[第二十八版](architecture/audits/tw-profile-gaps-r4-v28.json)保留 1,146/1,402，131 張未完全對照、125 張含混。11 張從缺碼轉為含混，仍需核實處方。[396 項重播](architecture/audits/tw-profile-cases-r11-v28.json)結果不變。無新增已確認分子標的或交互作用。

日本單方仿單第 18.1、19 節分別核對作用與化學名稱。以原文件 SHA-256 和改版年月鎖定觀測，不把改版月視為法規生效日。將原件放入既有機轉驗證資料夾，執行 `uv run --locked python scripts/tw_profile_verify.py .cache/verify` 核對版本。結構化摘要由 Agent 閱讀，未經獨立覆核。

- [Pentoxyverine citrate](https://pins.japic.or.jp/pdf/newPINS/00065574.pdf) 存為 `pentoxyverine.pdf`。日本描述中樞作用。[台灣 024236](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第024236號)存為 `衛署藥製字第024236號.html`。第 10.1 節另列周邊等可能途徑。4800000510 的登記全名明列 Carbetapentane citrate 與 Pentoxyverine citrate 的關係，4800000520 依本身全名對照。保留各自代碼及描述，不選定主導機轉。
- [Tipepidine hibenzate](https://pins.japic.or.jp/pdf/newPINS/00050617.pdf) 存為 `tipepidine.pdf`。僅限 4800003320。禁止直接套用 citrate 含量。
- [Bromhexine hydrochloride](https://pins.japic.or.jp/pdf/newPINS/00066792.pdf) 存為 `bromhexine.pdf`。只對照 4800000310。分泌、糖蛋白和纖毛作用不代表單一分子標的。

### 從止咳祛痰成分回到台灣複方

[第二十九版](architecture/audits/tw-profile-gaps-r4-v29.json)對照 v28，1,146 → 1,153/1,402（81.74% → 82.24%）。131 張成分尚未完全對照、118 張含混，無退步。新七張都有至少一個未知或多重標的，該項計數由 847 增至 854。交互作用原始研究缺口、未解差異、未連結配對仍各為 8、6、7。[407 項重播](architecture/audits/tw-profile-cases-r11-v29.json)保留舊 396 項結果。

[逐證觀測與下一步](architecture/audits/tw-cough-r11-v29.json)涵蓋 v27 僅缺這四個代碼之一的 11 張。核對五份 HTML 的兩次第 1.1 節與正規化第 2 節，以及八份 PDF 各兩次原檔。PDF 成分由 Agent 逐欄轉錄，重建驗證原件、轉錄及登記指紋，未獨立覆核。藥證與單方機轉分開引用。

- 查詢 `{"query":"衛署藥輸字第023984號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第055944號"}}`。兩者均含 tipepidine hibenzate，分別為每膠囊 13.33 mg 與每錠 20 mg。只讀「1粒量中」，不由三粒 40 mg 換算。比較限研究用途，不推定替代性。
- 查詢衛部藥輸字第026488號與衛署藥製字第031124號，保留 pentoxyverine citrate 的兩個登記名稱與台日單方機轉。026488 的兩份 TFDA 37 原檔各有三列，逐欄差異僅為製造商名稱、廠址。各版本分別鎖定三筆索引列及順序，保留所有列。缺列、更名或劑型變動停止。不可外推委製關係。另三張通過者為衛署藥製字第 037947、038117、041792 號。
- 衛署藥製字第 041790 號登記 hibenzate 1.107 mg，描述相當於 citrate 1 mg，仿單只列 citrate。033026 的十列沒有分組鍵。[第 59 版](#shared-panels)另核對共通成分，原列歸屬仍未知。比較這兩張回傳 `insufficient_mapping`，不發出交互作用查詢。024082 每包與每克基準不同，028469 口味對應未明，皆保留缺口。

原件依紀錄命名為 `cough-first-<完整證號>.html` 和 `cough-latest-<完整證號>.html`，PDF 改用 `.pdf`，033026 證號後依連結順序加 `-0` 到 `-2`。另備兩版原檔 `cough-r4-37.csv` 與 `cough-r11-37.csv`。原件不隨包。新版本需新增觀測，勿覆寫凍結指紋。

```bash
uv run --locked python scripts/tw_formulation_cough.py .cache/tw/r4.db .cache/tw/r11.db .cache/cough29 .cache/formulas29.json
cmp .cache/formulas29.json src/pharmacy_mcp/data/tw_profile_formulations_20261214n.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases29.json
cmp .cache/cases29.json docs/architecture/audits/tw-profile-cases-r11-v29.json
```

### 只在相符藥證上使用名稱證據

[第三十版](architecture/audits/tw-profile-gaps-r4-v30.json)以相同 1,402 張藥證由 1,153 增至 1,158（82.24% → 82.60%），零退步。126 張未完全對照，118 張含混。新增五張皆有至少一項未知或多重標的，該項由 854 增至 859。交互作用原始研究缺口、未解差異、未連結配對仍各為 8、6、7。[416 項重播](architecture/audits/tw-profile-cases-r11-v30.json)保留前 407 項結果。

[本批原件指紋與下一步](architecture/audits/tw-product-names-r11-v30.json)涵蓋 v29 僅缺 4800001440、8816000102、4800091010、2820000460、8810609300 其中之一的九張。六份 HTML 各核對兩次成分及適應症欄位，三份 PDF 各核對兩次原件與第一頁轉錄。Agent 轉錄未經獨立覆核。新對照只在核對來源版本、完整列、劑型、標示基準與所有含量後啟用，查詢可見 `formulation.scope=verified_product_only`。無法據此判定臨床等效或替代性。

- 以 `{"query":"衛署藥製字第015919號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第057943號"}}` 查詢。兩者登記 GUAIACOL POTASSIUM SULPHONATE。第 1.1 節分別寫 Potassium Guaiacol Sulfonate 與 Potassium Guaiacolsulfonate，單位為每毫升 3.0 mg、每膠囊 70 mg。PubChem CID 102601439 只佐證 sulfonate 與 sulphonate 拼寫，實際登記名稱由兩次台灣資料核對。015919 的兩筆 TFDA 37 僅製造商名稱、廠址與國別有別，兩版分別鎖定完整索引列，缺列即停。
- 038769 每毫升 dextromethorphan HBr 0.75 mg，另有 Glyceryl Guaiacyl Ether 4 mg。保留 CID 5464025 與 3516 的異名依據。010479 每粒 ascorbic acid 16.6 mg（CID 54670067）。033286 的 caffeine hydrate 每毫升 1.5 mg（CID 64119），不換算無水咖啡因。
- 查詢衛署藥製字第039056號，讀取 `page_stop.difference` 中 chlorpheniramine maleate 的登記與仿單數值。每錠 0.84 和 0.83 mg 有差異，不能推定四捨五入。057190 每克、每包基準不同，058175 成分文字 HC1 未釐清，003159 的 Vitmin B6 (HCL) 在本版尚缺明確身分（[後續鹽型核對](#registered-salt)），均不發出成分交互作用查詢。

依來源表保存 `name-<CID>.json`、`name-first-<完整證號>.html` 與 `name-latest-<完整證號>.html`。PDF 改用 `.pdf`，兩版原始 TFDA 37 沿用前批檔名。重建時遇原件變更須新增觀測。

```bash
uv run --locked python scripts/tw_formulation_names.py .cache/tw/r4.db .cache/tw/r11.db .cache/names30 .cache/formulas30.json
cmp .cache/formulas30.json src/pharmacy_mcp/data/tw_profile_formulations_20261214o.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases30.json
cmp .cache/cases30.json docs/architecture/audits/tw-profile-cases-r11-v30.json
```

### 既有含混藥證的仿單重查

[第三十一版](architecture/audits/tw-profile-gaps-r4-v31.json)固定 1,402 張由 1,158 增至 1,161（82.60% → 82.81%），零退步。尚餘 126 張成分不完整、115 張含混。已映射仍有未知或多重標的由 859 增至 862。原始研究缺口、未解差異與未連結交互作用仍有 8、6、7 組。[416 項重播](architecture/audits/tw-profile-cases-r11-v31.json)請求不變，391 項結果相同，3 張完成組成核對，22 張保留含混並新增阻礙與下一步。

[原件指紋與判讀](architecture/audits/tw-replayed-labels-r11-v31.json)記錄逐證兩次觀測。11 份 PDF 各自逐位元相同，僅由 Agent 轉錄，未獨立覆核。14 份 HTML 均比對第 1.1 節，13 份同時核對正規化適應症。052586 用途段未按一般第 2 節編號，且 Thiamine HC1 拼寫存疑。重複觀測無法證明生效日或獨立來源。

| tw-profile 查詢 | 能確認的範圍 |
|---|---|
| 衛署藥製字第016501號 | 讀取 `formulation.basis` 為 `5mL`，其中 acetaminophen 為 50 mg，保留每 5 mL 的原始標示。 |
| 衛署藥製字第019847號 | 同一文件第一頁的「一粒中含」六項與第二頁證號分別定位，`permit_page=2`。 |
| 衛署藥製字第047047號 | 第 1.1 節每膠囊五項，核對 acetaminophen pellets 的限定，無法據此推論釋放動力學。 |
| [衛署藥製字第048683號](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第048683號) | `page_stop.separate` 分開日錠三項與夜錠四項，僅後者列 diphenhydramine HCl 25 mg。停止機制及交互作用推論。 |
| 衛署藥製字第015287號、衛署藥製字第049170號 | 前者三列各 500 mg 不加總，後者八列有七列未載基準，不向下填值。 |

將觀測原件放在本機以 `replay-first-<完整證號>.html` 與 `replay-latest-<完整證號>.html` 命名，PDF 用 `.pdf`。依指紋核對，來源變更應另建觀測。沿用舊版重建所需的來源表，歷史完整度報告 v6 至 v8、v27 至 v30 以及架構和處方整合說明留在 Git，從原始碼發行包排除。

```bash
uv run --locked python scripts/tw_formulation_recheck.py .cache/tw/r4.db .cache/tw/r11.db .cache/recheck31 .cache/formulas31.json
cmp .cache/formulas31.json src/pharmacy_mcp/data/tw_profile_formulations_20261214p.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases31.json
cmp .cache/cases31.json docs/architecture/audits/tw-profile-cases-r11-v31.json
```

### 鋁鹽、活性部分與相衝突的異名

[第三十二版](architecture/audits/tw-profile-gaps-r4-v32.json)由 1,161 增至 1,168/1,402（82.81% → 83.31%），零退步。119 張成分未完整，115 張含混。869 張已映射仍有至少一項未知或多重標的，前次 862 張。原始研究缺口 8 組、未解差異 6 組、未連結配對 7 組。TFDA r11、健保 r2 沿用同一快照。增量來自隨包的逐證成分資料。

[逐證來源](architecture/audits/tw-aspirin-aluminum-r11-v32.json)涵蓋 v31 僅缺 2808600200 或 2808600320 的全部七張。5 份 PDF 兩次取得位元相同，Agent 核對第一頁證號與成分。2 份 HTML 兩次核對第 1.1 節與正規化第 2 節。未獨立覆核。016751、016861、018750、020553、034517 的 2808600200 主名完整，後方括註截斷，僅以 ALUMINUM BIS(ACETYLSALICYLATE) 與同證仿單異名核對，拒絕延伸括註。019260、029243 的 2808600320 為 ASPIRIN ALUMINUM。只在兩版完整登記列、劑型、標示基準、各項含量、仿單與來源版本吻合時啟用。

[PubChem CID 3032790](https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/aspirin%20aluminum/synonyms/JSON) 異名列出兩個 UNII。[GSRS E33TS05V6B 第 16 版](https://gsrs.ncats.nih.gov/api/v1/substances/E33TS05V6B) 列出對應主名及仿單用字，組成為 `2C9H7O4.Al.HO`，活性部分為 aspirin（R16CO5Y76E）。[ED7L5F608H 第 6 版](https://gsrs.ncats.nih.gov/api/v1/substances/ED7L5F608H) 的組成為 `3C9H7O4.Al`。兩者不合併。保留名稱參照及差異，台灣產品的實際 UNII、化驗規格、等效劑量與適用機制仍未知。

以 `{"query":"衛署藥製字第029243號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第019260號","interactor":"warfarin"}}` 查詢。`materials["aspirin aluminum"]` 分別為每包 1 公克中 333 mg、每膠囊 67.50 mg。兩者的 `aspirin_equivalent_mg` 皆為空。僅其餘已建檔成分參與 DDI，不能推定整張處方安全或可替代。[420 項重播](architecture/audits/tw-profile-cases-r11-v32.json)保留 413 項原結果。020553、034517、029243 以相同來源檔及新增身分證據更新，回傳 `prior_product_check`，原版三筆仍可重播。

本機原件依來源表命名為 `unii-<references 鍵>.json`、`unii-first-<完整證號>.pdf` 和 `unii-latest-<完整證號>.pdf`，網頁改用 `.html`。指紋改變須另建觀測。評估說明 Markdown、LangGraph 示例及已取代的 r2、r3、早期來源選擇與 v31 完整度報告隨 Git 保存，原始碼發行包保留評估資料及鎖檔。

```bash
uv run --locked python scripts/tw_formulation_aluminum.py .cache/tw/r4.db .cache/tw/r11.db .cache/aluminum32 .cache/formulas32.json
cmp .cache/formulas32.json src/pharmacy_mcp/data/tw_profile_formulations_20261214q.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases32.json
cmp .cache/cases32.json docs/architecture/audits/tw-profile-cases-r11-v32.json
```

### 製劑標示、異名與單位衝突

[第三十三版](architecture/audits/tw-profile-gaps-r4-v33.json)在 1,402 張中由 1,168 增至 1,171（83.31% → 83.52%），零退步。餘 116 張不完整、115 張含混。已映射仍缺單一標的由 869 增至 872。原始研究缺口、未解差異、未連結配對仍為 8、6、7 組。沿用 TFDA r11 及健保 r2，本批變更為隨包製劑證據。[429 項重播](architecture/audits/tw-profile-cases-r11-v33.json)保留 419 項舊結果，041687 由不完整改為已核對，新增 9 項。

[逐張核對表](architecture/audits/tw-preparations-r11-v33.json)含 v32 僅缺 8832000200、5620000500、8816000152 或 8816000620 之一的全部 11 張。七份 PDF 各兩次完整檔案指紋相同。三份 HTML 各比對兩次第 1.1 節和正規化第 2 節。資料未獨立覆核，觀測日不能代替生效日。

- 內衛藥製字第001097號每膠囊 5 mg、衛署藥製字第041687號每錠 15 mg 的 Hesperidin 與 [GSRS E750O06Y6O](https://gsrs.ncats.nih.gov/api/v1/substances/E750O06Y6O) 名稱相符。不把 Vit P 當成通用別名。衛部藥製字第061804號每錠列包衣維生素 C 60 mg，[GSRS PQ6CK8PD0R](https://gsrs.ncats.nih.gov/api/v1/substances/PQ6CK8PD0R) 只佐證基礎物質名稱。三張的 `materials` 保留標示量，沒有指派產品 UNII、純成分重量、標的或自動 DDI。其他成分分別查詢。
- 內衛藥製字第000977號及衛部藥製字第059659號的 Hesperidine 與登記 Hesperidin 在 [PubChem](https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/10621,53477767/property/InChIKey,MolecularFormula,Title/JSON) 查得相同分子式、不同 InChIKey。這只是名稱解析差異，不能證明實際配方不同。保留兩個結構鍵，待取得原料規格。059659 另有 Noscapine (10%) 100 mg。
- 以 `{"query":"衛署藥製字第013134號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第013445號","interactor":"warfarin"}}` 查詢。讀取 `components[].raw` 與 `page_stop`。013134 每 mL 的 Senega Syrup 登記 0.068 mL、仿單 0.068 mg。013445 登記數值為零，描述欄與仿單為 0.068 mL。009282 的 Senega Extract 登記含量空白，描述及仿單為 0.03 mg。三張皆停止，不以描述填補數值，不推定密度。
- 051595 有兩種口味，文件標有 1st Draft，僅見一組成分。050050 仍保留每克 10 mg 與相當於 9.75 mg 的原始停止，不移植比例。046051 無仿單連結且八列均缺含量單位。

原件檔名依來源表為 `prep-<references 鍵>.json`、`prep-first-<完整證號>.pdf` 與 `prep-latest-<完整證號>.pdf`，網頁改用 `.html`。指紋有變時分開保存。

```bash
uv run --locked python scripts/tw_formulation_preparations.py .cache/tw/r4.db .cache/tw/r11.db .cache/preparations33 .cache/formulas33.json
cmp .cache/formulas33.json src/pharmacy_mcp/data/tw_profile_formulations_20261214r.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases33.json
cmp .cache/cases33.json docs/architecture/audits/tw-profile-cases-r11-v33.json
```

### 比較登記、仿單與包裝標籤

[第三十四版](architecture/audits/tw-profile-gaps-r4-v34.json)沿用 TFDA r11 與健保 r2，更新隨包成分證據。固定 1,402 張由 1,171 增至 1,173（83.52% → 83.67%），零退步。114 張不完整、115 張含混。新映射兩張仍有未知或多重標的，此類由 872 增至 874。原始研究、未解差異與未連結配對仍缺 8、6、7 組。[434 項重播](architecture/audits/tw-profile-cases-r11-v34.json)保留 429 項舊結果。

[來源與差異](architecture/audits/tw-declarations-r11-v34.json)列出 v33 僅缺 4800003250、8810102510、8810181700 或 4800003310 的六張。四張 HTML 分別核對兩次第 1.1 節和正規化第 2 節。兩張 PDF 各核對兩次完整檔案指紋，另從 TFDA 39 取得各一份包裝標籤。PDF 第一頁為 Agent 轉錄，未經獨立覆核，觀測時間不代表生效日。

- 衛署藥製字第016588號每錠 Terpin Hydrate 20 mg，衛署藥輸字第025270號每軟膠囊 Fursultiamine Hydrochloride 1 mg，分別核對全部六項、五項。GSRS S3V868548T、T3557LWB27 作名稱參照。保留原標示量，不指派產品 UNII、不折算母體、不自動對該原料推論標的或 DDI。
- 以 `{"query":"衛署藥製字第043831號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第036501號","interactor":"warfarin"}}` 查詢。兩張都停止。讀取 `page_stop.differences` 每組的登記值、文件值，另有 `box` 來源與 `next_step`。043831 之 TFDA 37 列「約克」，仿單和標籤為「內外」，英文品名亦異。申請商取自 r11 與標籤，r4 索引無該欄。未取得變更生效日，不能推定承接、更名、撤銷或停產。
- 036501 仿單及包裝均列 Potassium Guaiacol Sulfate，登記為 POTASSIUM GUAIACOLSULFONATE。每 mL 同為 4 mg 仍需查原料與核准版本。GSRS IPZ5GQ4MX4 可核對另一成分 Tipepidine Citrate，未解 ASTRAZAN 括註。
- 049596、048766 每膠囊分列 Thiamine Hydrochloride 8、7 mg。GSRS M572600E5P 有 THIAMINE HCL，未核實 BIOTAMINE。前者新增停止，後者沿用既有查核，等待原料規格或核准釋義。

保留原件於本機，依來源表命名 `decl-<references 鍵>.json`、`decl-first-<完整證號>.html`、`decl-latest-<完整證號>.html`，PDF 改副檔名，包裝為 `decl-box-<六碼>.pdf`。原件版本不同請另存，不得覆蓋。

```bash
uv run --locked python scripts/tw_formulation_declarations.py .cache/tw/r4.db .cache/tw/r11.db .cache/declarations34 .cache/formulas34.json
cmp .cache/formulas34.json src/pharmacy_mcp/data/tw_profile_formulations_20261214s.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases34.json
cmp .cache/cases34.json docs/architecture/audits/tw-profile-cases-r11-v34.json
```

### 日夜配方與包重

[第三十五版](architecture/audits/tw-profile-gaps-r4-v35.json)在 TFDA r11 與健保 r2 上更新隨包證據，完整成分由 1,173 增至 1,174/1,402（83.67% → 83.74%），零退步。113 張不完整、115 張含混，已映射中未知或多重標的由 874 增至 875。交互作用的原始研究缺口、未解差異與未連結配對仍有 8、6、7 組。[437 項重播與 8 項分欄對照](architecture/audits/tw-profile-cases-r11-v35.json)中原有 434 項只有 057190 從缺證改為映射。

[逐證來源](architecture/audits/tw-portions-r11-v35.json)收錄 v34 僅缺 8816000102 的一張，以及同一缺口群組中 TFDA 37 中文品名含「日夜」的全部八張。每份仿單核對兩次，HTML 比對成分及適應症，PDF 比對完整指紋，第一頁表格與包裝為 Agent 轉錄，未獨立覆核。觀測時間不代表生效日。

- 衛署藥製字第057190號。第 1.1 節每包 Ascorbic acid 125 mg，第 6 節明載每包 5 公克。另見 TFDA 39 包裝標籤第 2 頁每包 5 g 及六項含量。登記每克 25 mg。逐項比對六個原值與包重，保留兩種基準，不由比值倒推包重。只有此證的 8816000102 對應 ascorbic acid。
- 047807、048683、050166 的兩個完整分組可按[指定欄位](agent-plugin.md#tw-profile)查詢。分欄能力從 0/8 增至 3/8。未指定時八張均停止整證推論。分欄時不套用完整產品的美國參照資料。每張先核對所有原始列、版本和標示，再選取成分及交互作用。
- 049524 夜錠標記有 `?G`（[第 75 版已逐欄核對](#formula-basis)），055055 只標錠型。024438 仿單日錠有無水咖啡因，登記第二組缺標記及含量。這三張都須查回日夜列歸屬，橫線不視為零。
- 055022 兩份仿單每包 12.5 g。每克 0.615 和 1.231 mg 乘包重與仿單 7.7 和 15.4 mg 不完全相符，無日夜標記。057301 三份仿單的 Ascorbic Acid 120 mg 與登記 Sodium Ascorbate Crystalline 135 mg 缺核准當量，保留差異。不得以連結順序推定版本先後。

原件按來源表存於本機。檔名為 `unit-first-<完整證號>.html`、`unit-latest-<完整證號>.html`，PDF 改副檔名，多份時在證號後加 `-0`、`-1` 等序號，包裝為 `unit-box-057190.pdf`。

```bash
uv run --locked python scripts/tw_formulation_portions.py .cache/tw/r4.db .cache/tw/r11.db .cache/portions35 .cache/formulas35.json
cmp .cache/formulas35.json src/pharmacy_mcp/data/tw_profile_formulations_20261214t.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases35.json
cmp .cache/cases35.json docs/architecture/audits/tw-profile-cases-r11-v35.json
```

### 液劑的計量基準與萃取原料

[第三十六版](architecture/audits/tw-profile-gaps-r4-v36.json)沿用 TFDA r11 與健保 r2，更新隨包資料。固定分母由 1,174 增至 1,178/1,402（83.74% → 84.02%），零退步。餘 109 張不完整、115 張含混。已映射中缺單一標的由 875 增至 879。原始研究缺口、未解差異及未連結配對仍有 8、6、7 組。[447 項案例與 8 組日夜對照](architecture/audits/tw-profile-cases-r11-v36.json)保留前版所有案例，003809 從不完整轉為已映射。

[來源與逐證差異](architecture/audits/tw-liquids-r11-v36.json)選入前版缺一至兩碼且含 9200004401、9200004405 或 9200004601 的單一仿單藥證，排除已有分欄或配方停止紀錄者，兩版索引皆得 10 張。四份 PDF 各核對兩次完整指紋，六份 HTML 各核對兩次有效成分及正規化適應症。PDF 及包裝為 Agent 轉錄，未獨立覆核。觀測時間不能代替核准生效日。

以 `{"query":"內衛藥製字第008544號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第003809號","interactor":"warfarin"}}` 核對 `formulation.basis`、`materials` 與 `interaction_queries`。

- 008544 每 100 cc 列 Methoxyphenamine HCl 100 mg、Glycyrrhiza Extract 50 mg，003809 每 mL 分列 2、1 mg，分別核對全部八、九項。008544 的 Guaiacol Glycerin Ether 和 Dihydroxypropyl Theophylline 各按既有 guaifenesin 與 dyphylline 成分對照。GSRS 52V8BVV7FX 僅供鹽型名稱核對。未指派產品 UNII，未查詢該鹽或萃取物的 DDI。
- 010743 每 mL 的香蕉與甜橙標記各六項，含量逐項符合仿單與三份包裝標籤，保留十二列及各組列號。標示量 6 mg 不加總。033287 每 mL 列 Caffeine Hydrate 1.5 mg，GSRS 9T65I06326 佐證名稱，保留水合物重量，不折算無水咖啡因。
- [日本藥典第十八版](https://www.mhlw.go.jp/content/11120000/000904450.pdf)第 2013 頁併列 Glycyrrhiza 與 Glycyrrhizae Radix，第 2015 頁列 Glycyrrhiza Extract。僅作命名背景。003809、010743 的 9200004405 以同證仿單的 Glycyrrhiza Extract 或 Ext. Glycyrrhiza 核對標示量。保留與 9200004401 不同的登記名稱、代碼與標示用字，不能推定物種、萃取比例、規格、甘草酸含量或臨床可替代性。
- 014467 登記每 25 mL 2 mg，仿單每 mL 0.2 mg，換算後為 5 mg，保留兩種原值。003486、032944 仿單分列水合及無水用字，登記未明。011170 仿單及包裝為「倍達」，登記「長安」，不推定沿革。033580 仿單和包裝的 Glycyrrhiza 與登記 Glycyrrhizine 不同。058952 的兩頁包裝所列每毫升八項含量與登記相同，見 `page_stop.box_mg_by_code`。仿單原文有 HC1、HCI 等差異，未自動修字。上述六張保留 `page_stop.differences` 及下一步。

原件限本機，依來源表命名 `liquid-first-<完整證號>.pdf`、`liquid-latest-<完整證號>.pdf`（網頁改用 .html）、`liquid-box-<六碼>-<從零起序號>.pdf`、`liquid-<references 鍵>.json` 與 `liquid-jp.pdf`。

```bash
uv run --locked python scripts/tw_formulation_liquids.py .cache/tw/r4.db .cache/tw/r11.db .cache/liquids36 .cache/formulas36.json
cmp .cache/formulas36.json src/pharmacy_mcp/data/tw_profile_formulations_20261214u.json
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases36.json
cmp .cache/cases36.json docs/architecture/audits/tw-profile-cases-r11-v36.json
```

### Edoxaban

由 TFDA 第 43 項的 9200081910 選取全部三張清單內藥證。逐證核對 37 品名及劑型、39 仿單連結、43 每錠組成和官方頁面第 1.1、10.1 節。成分名稱與登記的兩個量分別保留，不自行換算。三份仿單都列三個規格，須依各藥證成分列區分。有效期限不代表仿單生效日。

| 台灣藥證與官方仿單 | Edoxaban Tosilate 每錠 mg | 所列 edoxaban 游離鹼每錠 mg |
|---|---:|---:|
| [衛部藥輸字第026599號](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第026599號) | 80.820 | 60 |
| [衛部藥輸字第026600號](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第026600號) | 40.410 | 30 |
| [衛部藥輸字第026601號](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第026601號) | 20.205 | 15 |

在 r11 查詢 `{"query":"衛部藥輸字第026599號","sources":["tw-profile"],"context":{"interactor":"itraconazole","compare_permit":"衛部藥輸字第026600號"}}`。兩證各有 `tablet_strength.source`，`labels` 依藥證鍵分列。作用為直接可逆抑制 factor Xa，前驅藥欄未另判定。[微劑量研究](ddi-pk-tables.md)不回答市售劑量的影響幅度。未核對藥證、含量不一致、來源改版或重複列均停止。

固定群組 1,178/1,402 不變，224 張待解。另列 `separate_tablet_cohort`，相同 r11 由 v36 的 0/3 到 v37 的 3/3。代碼核對由 124 增為 125。沒有增加原始研究連結、核准註記或已覆核仿單數。沿用健保 r2。新舊[固定案例](architecture/audits/tw-profile-cases-r11-v37.json)僅 profile_sha256 變更。

原件依法取得後以藥證全名加 .html 放入機制來源目錄。沿用 PHARMACY_VERIFY_LABEL_DIR 暫存驗收。建表時先用下列指令更新固定報告，再跑完整度門檻。若要重播既有報告，另選新輸出路徑。

```bash
uv run --locked python scripts/tw_profile_gaps.py .cache/tw/r4.db .cache/tw/r2/tfda-43.csv .cache/gaps37.json --baseline docs/architecture/audits/tw-profile-gaps-r4-v36.json --compact
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases37.json
```

### Repeated tablets

第 38 版以第 37 版限於錠劑、單一 acetaminophen、仍停在 repeated_rows 的三證為分母。兩版仿單第 1.1 節及同證包裝共同支持每錠 500 mg。只確認共通有效成分與每錠含量。十筆原始列都保留，重複原因及個別列歸屬不明，外觀不能用於識別病人的藥品。

| 衛署藥製字第 | 原列 | 包裝核對與限制 |
|---|---:|---|
| 015287 | 3 | 標籤第 1 頁白、粉紅、黃錠均列相同成分量。600.22 mg 是整錠標示，不能當成有效成分。 |
| 015346 | 4 | 包裝第 1–2 頁有四種錠色。仿單第 1.2 節另列紫紅色，錠色及色素差異保留。 |
| 030759 | 3 | 第 1 頁列共通有效成分及三種外觀的賦形劑。原列冒號有無不能用來分組。 |

用 `{"query":"衛署藥製字第015346號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}` 核對 `shared_tablet`、`prior_repeat_stop` 及四個 `components`。僅觸發一次成分查詢。來源指紋、原列、劑型、包裝連結或前次停止條件變動均停止。022117 與 042650 另有製備量問題，禁止套用。

[固定重播](architecture/audits/tw-profile-cases-r11-v38.json)僅改變上述三證，447 個案例和 8 個分時比較均保留。固定 1,402 張的已映射比例由 84.02% 增至 84.24%，零退步。餘 109 張不完整與 112 張含混。新增三張仍無法指定單一標的，此項由 879 變為 882。

依隨包 tw_profile_repeats_20261214.json 的 URL 和雜湊備妥原件，分別命名為藥證全名加 -prior.html、-current.html、-pack.pdf。PHARMACY_VERIFY_LABEL_DIR 會核對兩次仿單的獨立章節與包裝原件雜湊。包裝採人工可讀頁面轉錄，原件變動須重新核對，尚未獨立覆核。

```bash
uv run --locked python scripts/tw_profile_gaps.py .cache/tw/r4.db .cache/tw/r2/tfda-43.csv .cache/gaps38.json --baseline docs/architecture/audits/tw-profile-gaps-r4-v37.json --compact
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases38.json
```

### Oral units

在 r11 清單上按 TFDA 43 的完整成分代碼另列兩個群組。v38 → v39 的 9200099500 由 0 到 29/29，0812203500 由 0 到 2/5。兩組均不在原有 1,402 張內，固定映射仍為 1,181/1,402。這批沒有增加臨床試驗數。

依藥證核對 TFDA 37、39、43、原仿單品名、成分、第 1.1 節與第 10.1 節。多規格仿單使用本證的成分量，微粒化描述留在原列。以 `{"query":"衛署藥輸字第025647號","sources":["tw-profile"],"context":{"interactor":"itraconazole"}}` 查 `oral_unit`，得到每錠 20 mg 和直接抑制 factor Xa 的依據。反向查 `衛署藥製字第046283號` 併 rivaroxaban，可得每膠囊 100 mg。仿單描述體外抑制麥角脂醇合成，未指定單一標的。兩者僅連到[原研究條件](ddi-pk-tables.md)，不能推論市售產品劑量下的暴露倍數。

| 衛署藥製字第 | 停止原因與下一步 |
|---|---|
| 047443 | 口服液每毫升 10 mg。第 10.1 節未提供機轉，查同證補充資料。 |
| 050129 | 注射濃縮液與混合液含量不同。第 10.1 節未提供機轉，不套用口服膠囊的研究。 |
| 050204 | 第 39 項第一個 PDF 第 1 頁列每膠囊 100 mg，末頁卻印 046283。第二份反面印 050204 並列機轉，仍需同證正面及適用版本。 |

`unit_stop` 保留文件觀測時間、指紋和位置。新原件須重查，不能以許可期限當作仿單生效日。依隨包 tw_profile_mechanisms_20261214o.json 取得同指紋原件，HTML 以藥證全名命名，PDF 檔名加 -0 或 -1。暫存驗收透過 PHARMACY_VERIFY_LABEL_DIR 重播，影像 PDF 僅核對已讀頁面檔案指紋。共用介面[回放 34 張](architecture/audits/tw-profile-cases-r11-v39.json)另存 additional_ingredient_groups。

```bash
uv run --locked python scripts/tw_profile_gaps.py .cache/tw/r4.db .cache/tw/r2/tfda-43.csv .cache/gaps39.json --baseline docs/architecture/audits/tw-profile-gaps-r4-v38.json --compact
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases39.json
```

### Shared liquid

以 `{"query":"衛署藥製字第025784號","sources":["tw-profile"]}` 查感熱痛液。舊版因 18 列僅有兩種處方標示停止。第 39 項的杏仁、香蕉、草莓口味各有一張標籤及一份外盒，逐一核讀每毫升成分，與兩次取得的[仿單第 1.1 節](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第025784號)一致。兩次抓取僅供比對版本。沒有生效日或獨立覆核。

`shared_liquid.mg_by_code` 回傳每毫升標示量。Acetaminophen 為 15 mg，甘草萃取物為 6 mg。其餘四項及來源指紋見隨包紀錄 `tw_profile_repeats_20261214b.json`。18 列不加總，保留 `prior_repeat_stop`。仍不能把重複列逐一分配給口味，不能推論賦形劑、現售規格或臨床替代性。只為五種成分產生交互作用查詢，萃取物未評估。

仿單原件放在 PHARMACY_VERIFY_LABEL_DIR，以藥證全名加 -prior.html、-current.html 命名。依 boxes 順序加 -pack-0.pdf 至 -pack-5.pdf。暫存驗收核對仿單、章節與包裝指紋。影像由 Agent 逐欄轉錄，換檔需重讀。來源版、品名、包裝連結或登記列改變時停止沿用。

[第四十版](architecture/audits/tw-profile-gaps-r4-v40.json)固定群組 1,181 → 1,182/1,402（84.24% → 84.31%），零退步。餘 108 張不完整、112 張含混。已映射但有未知或多重標的由 882 增至 883。研究缺口、未解差異及未連結配對仍為 8、6、7 組。TFDA r11 與健保 r2 不變。[447 個案例](architecture/audits/tw-profile-cases-r11-v40.json)僅此證改變，另 8 項分時比較與 34 張其他成分藥證不變。

```bash
uv run --locked python scripts/tw_profile_gaps.py .cache/tw/r4.db .cache/tw/r2/tfda-43.csv .cache/gaps40.json --baseline docs/architecture/audits/tw-profile-gaps-r4-v39.json --compact
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases40.json
```

### Product reviews

用 `{"query":"衛署藥製字第035949號","sources":["tw-profile"]}` 查治感冒液，讀取 `product_review`。固定群組共有四證使用 1212001810（METHYLEPHEDRINE HCL）。保留原碼與拼法，僅在本證仿單及包裝明列 dl 時指定該成分。包裝圖由 Agent 逐欄核對，尚未獨立覆核。相同指紋不算獨立證據，觀測順序不代表生效順序。

| 藥證 | 核對結果 | 尚待釐清 |
|---|---|---|
| [製 035949](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第035949號) | 仿單第 1.1 節與四個包裝連結均為每毫升 dl 鹽酸鹽 0.48 mg，兩份包裝同檔。六項含量與登記一致 | 不擴及同碼其他產品，不推論替代性 |
| [輸 024045](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第024045號) | 每粒 dl 鹽酸鹽 6.67 mg，另列 Tipepidine Citrate 6.67 mg | 查登記括註 ASTRAZAN 與原料規格，不借用 hibenzate 機轉 |
| 製 026595 | 仿單僅見注意事項及包裝，標籤未列立體化學 | 找同證成分正面與原料規格 |
| 製 037926 | 兩份仿單與標示成分的包裝未指明立體化學 | 查該證核准規格 |

另查[妥痛膠囊 047884](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第047884號)。第 1.1 節每粒 acetaminophen 350 mg、carisoprodol 175 mg。第 1.2 節將明膠列為膠囊殼賦形劑。保留原 `prior_product_check`。比對三張空膠囊藥證的 TFDA 37、39、43 與文件後，`shells` 分列 026824 兩端均 101.98 mg，033670 成品列 85.51 mg、空膠囊登記與兩份標示均 101.98 mg，060449 有 105.193 mg 的空膠囊標籤但無成品對應列。三證均無法據以推定目前供應商。待取得規格及核准異動紀錄，停止映射與交互作用推論。

隨包 `tw_profile_formulations_20261214v.json` 保存來源連結、觀測時間、指紋及定位。依 documents 取得相同指紋原件，以 product- 加 SHA-256 命名，HTML、PDF 分別用 .html、.pdf 副檔名，放入 PHARMACY_VERIFY_LABEL_DIR。暫存驗收核對原件、章節、dl 標示及空膠囊藥證號。批次完整度另驗三張空膠囊原始列，換檔需重讀。

[第四十一版](architecture/audits/tw-profile-gaps-r4-v41.json)由 1,182 增為 1,183/1,402（84.31% → 84.38%），零退步。餘 107 張不完整、112 張含混。已映射但無法指定單一標的由 883 增至 884。原始研究缺口、未解差異、未連結配對仍為 8、6、7 組。TFDA r11、健保 r2 不變。[重播 451 項](architecture/audits/tw-profile-cases-r11-v41.json)新增四證，原有 447 項僅妥痛膠囊變更。另 8 項分時比較及 34 張其他藥證均不變。

```bash
uv run --locked python scripts/tw_profile_gaps.py .cache/tw/r4.db .cache/tw/r2/tfda-43.csv .cache/gaps41.json --baseline docs/architecture/audits/tw-profile-gaps-r4-v40.json --compact
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases41.json
```

### Package reviews

以 `{"query":"衛署藥製字第018526號","sources":["tw-profile"]}` 查 `package_review`。原始列保留在 components，已解除的停止原因保留在 prior_package_stop。TFDA 第 39 項的仿單與包裝連結分別核對。包裝由 Agent 逐欄轉錄，未獨立覆核，不能從連結順序推定生效日期或現售版本。

| 藥證 | 經核對的事實 | 查詢界線 |
|---|---|---|
| 製 018526 | 原列 EAHC，仿單、外盒均為 Each ml contains。甘草萃取物每毫升 0.7 mg。Guaiacol glycerine ether 保留仿單原文，登記與外盒的 glyceryl、glycerin 用字見 [PubChem CID 3516](https://pubchem.ncbi.nlm.nih.gov/compound/3516) | 僅按該證登記與包裝確認每毫升成分，不做全域拼字替換 |
| 製 032987 | 三個仿單連結與六個包裝連結列 Glycyrrhizae Extract 每毫升 6 mg，重複檔案不作獨立證據 | 保留 9200004405，與 9200004401 分列 |
| [製 033254](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第033254號) | 仿單、外盒的 Glycyrrhiza Ext. 與標籤全名 Glycyrrhiza extract 均為每毫升 3.333 mg | 不據此認定物種、萃取比例、甘草酸含量或交互作用 |
| 製 012743 | 標籤與仿單拼法不同，均列 6 mg | 需正式更正本，原 spelling 停止保留 |

v41 固定群組未解清單中，30 張沒有仿單連結。四張有 TFDA 包裝連結，逐一查後仍未通過，其餘 26 張兩類連結皆缺。

| 藥證 | 停止原因與下一步 |
|---|---|
| 內衛藥製 005542 | 每包 0.8 mg 與兩項各 80 mg 不相容。取更正本，不自行改成公克 |
| 衛署藥製 022677 | 成分欄另列兩項未區分角色，需取得分欄原件 |
| 衛署藥製 022716 | 萃取物數值受印章遮擋，咖啡因水合狀態也待確認 |
| 衛署藥製 046051 | 登記 dextromethorphan HCl 與包裝 HBr 均列 8 mg，需查鹽型及核准異動 |

另查製 036501、輸 024045 的 `alias_check`。[GSRS 查詢 ASTRAZAN](https://gsrs.ncats.nih.gov/api/v1/substances/search?q=ASTRAZAN)未命中，[Tipepidine Citrate](https://gsrs.ncats.nih.gov/api/v1/substances/IPZ5GQ4MX4)第 8 版名稱表也未收錄這個詞。PubChem 名稱查詢未取得可用回應。仍需 TFDA 或原廠對應原料資料。未命中不表示不同物質。

隨包 `tw_profile_formulations_20261214w.json` 記錄來源、指紋、位置與觀測時間。重播時依 documents、equivalent_names、alias_check.query 和 alias_check.names 的 URL 尋找同指紋原件。將檔案以 panel- 加 SHA-256、.html、.pdf 或 .json 副檔名存入 PHARMACY_VERIFY_LABEL_DIR。暫存驗收重查指紋、仿單章節與名稱，影像變動須重讀。缺文件不得沿用原轉錄。

[第四十二版](architecture/audits/tw-profile-gaps-r4-v42.json)由 1,183 增至 1,186/1,402（84.38% → 84.59%），零退步。餘 104 張不完整、112 張含混。已映射仍缺單一標的由 884 增至 887，原始研究缺口、未解差異、未連結配對仍有 8、6、7 組。沿用 TFDA r11 與健保 r2。[重播 454 項](architecture/audits/tw-profile-cases-r11-v42.json)新增三項，七項有更新，八項分時比較與 34 張其他產品不變。

```bash
uv run --locked python scripts/tw_profile_gaps.py .cache/tw/r4.db .cache/tw/r2/tfda-43.csv .cache/gaps42.json --baseline docs/architecture/audits/tw-profile-gaps-r4-v41.json --compact
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases42.json
```

### Unit evidence

查 `{"query":"衛署藥製字第049630號","sources":["tw-profile"]}`。讀取 `components[].raw` 的登記每克值和 `package_review` 的每包值。例為 acetaminophen 每克 65 mg、每包 325 mg。第 1.1 節列六項每包含量，第 6 節與包裝另載每包 5 公克。六項逐一精確比對。不能由兩個含量的比值推算包重，也不能將每包解讀為建議劑量。

隨包證據 `tw_profile_formulations_20261214x.json` 保留 17 張製劑許可證的 56 個 TFDA 連結及 68 次文件觀測，包括 12 組前後相同的 1.1 節。檔案同指紋不重複計證。沿用上節的 panel 檔名。每筆綁定兩個快照的 37、39、43 項資料與原先停止原因。basis_boxes 列出明寫含量基準的包裝指紋，weight_box 指向另印包重的那一份。Agent 逐欄轉錄，未獨立覆核，生效日未知。清單、名稱、單位或原列變動都須重審。

| 藥證末六碼 | 結果與依據 |
|---|---|
| 010713、011493、019067、011311 | 保留 CONTIANS 或 OCNTIANS。按各自包裝確認每毫升五項成分，未做通用拼字修正 |
| 045966、019412、050221 | 第 1.1 節列量，包裝分別明列每毫升、每錠、每粒 |
| [049630](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第049630號) | 四份包裝對照每包含量，另保留登記每克值 |
| 034818、衛部製 058634、042367 | 包裝缺基準，042367 兩份仿單只有一份明示每粒。追查適用版本 |
| 044808、049170 | 登記標示全空或僅有一列。前者兩個連結同檔，後者 500 粒裝標籤未列每粒，追查登記原件 |
| 027096、031494 | 追查好安與諾得的品名變更、Caffeiene 的勘誤 |
| 029862、048659 | 三個登記列缺單位，保留仿單和包裝的 mg 值，待主管機關確認 |

[固定分母](architecture/audits/tw-profile-gaps-r4-v43.json)由 1,186 增至 1,194/1,402（84.59% → 85.16%），零退步。餘 104 張不完整、104 張含混。已映射仍缺單一標的由 887 增至 895。原始研究缺口、未解差異與未連結配對仍有 8、6、7 組。[重播 454 例](architecture/audits/tw-profile-cases-r11-v43.json)僅上述 17 例異動，另八項分時比較與 34 張其他產品不變。沿用 TFDA r11、健保 r2。

```bash
uv run --locked python scripts/tw_profile_gaps.py .cache/tw/r4.db .cache/tw/r2/tfda-43.csv .cache/gaps43.json --baseline docs/architecture/audits/tw-profile-gaps-r4-v42.json --compact
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases43.json
```

### Common actives

試查 `{"query":"衛署藥製字第050211號","sources":["tw-profile"]}`。登記的 30 列並非 30 種成分。用 `variant_rows` 回查每個口味的五列，從 `package_review.shared.flavor_boxes` 找到六份標籤指紋，再用 `documents` 定位原件。每組必須各有一次相同的成分碼和每粒含量，並與仿單 1.1 相符。每粒 acetaminophen 300 mg，六種口味不可相加。1.2 列出不同賦形劑，共通結果僅限有效成分，不能據此宣稱臨床可替代。

改查 `衛署藥製字第050169號`。讀取 `package_review.difference`、`next_step` 和文件指紋。即使登記和包裝一致，仿單衝突仍要停止，沒有交互作用查詢也不代表安全。所有案例都是 Agent 逐欄轉錄，未獨立覆核，觀測日不能取代生效日。

| 衛署藥製字末六碼 | 可回答的範圍與限制 |
|---|---|
| [050211](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第050211號) | 人參、草莓、葡萄、香檳、鳳梨、甜橙口味均有每粒成分的標籤，五項各查一次 |
| [039621](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第039621號) | 三組每錠均為 acetaminophen 500 mg、無水咖啡因 65 mg。十二份含量面板一致。編號與口味的對應未知 |
| [031492](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第031492號) | 標籤明示每毫升。無水咖啡因 1.37 mg，另印 caffeine 1.5 mg 等價量。後者只存入 declared_equivalent，不自行換算 |
| 018485 | 仿單 Each capsule canfains 保留原拼法。標籤明示每粒五項，逐項確認登記 |
| 050169、024082 | 前者仿單每克咖啡因 20 mg，登記和包裝 30 mg。後者登記每包 1.2 g，仿單與外盒每包 1.4 g。均停止並追查異動與版本 |
| 028219、028469、045350 | 只有橘子或薑口味的原件，或缺薄荷口味的明確包裝依據。不套用到整證 |
| 042079、046615 | 第二組登記只標註膠囊殼，或發泡錠外盒成分欄未列每錠。查核准處方和含量基準 |

隨包證據 `tw_profile_formulations_20261214y.json` 列出 51 個 TFDA 連結與 56 次文件觀測。沿用 panel 檔名。五份 HTML 兩次觀測的 1.1 都相符。驗證程式另核對共通成分名稱、含量、1.2 口味清單及無水咖啡因等價量。[重新取得來源](architecture/audits/tw-20261214-selection-v44.json)時拒收截斷的 36 號檔，重抓通過 CRC 後，十份 TFDA 及健保匯出檔的指紋均與本機 r11、r2 相同。未變更官方快照。

[固定群組](architecture/audits/tw-profile-gaps-r4-v44.json)由 1,194 增至 1,198/1,402（85.16% → 85.45%），零退步。剩 104 張不完整、100 張含混，已映射仍缺單一標的由 895 增至 899。原始研究缺口、未解差異與未連結配對仍有 8、6、7 組。[重播 454 例](architecture/audits/tw-profile-cases-r11-v44.json)只有上述 11 例異動，八組日夜比較和另列 34 張產品不變。

```bash
uv run --locked python scripts/tw_profile_gaps.py .cache/tw/r4.db .cache/tw/r2/tfda-43.csv .cache/gaps44.json --baseline docs/architecture/audits/tw-profile-gaps-r4-v43.json --compact
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases44.json
```

### Microcaps

用 `{"query":"衛署藥製字第042650號","sources":["tw-profile"]}` 查[小兒普挪痛](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第042650號)。看 `preparation_rows` 與 `package_review.microcaps`。在 r11，82774 列是每克製劑內的 86 mg 微膠囊。仿單 1.1、[標籤一](https://mcp.fda.gov.tw/insert/lablefiles/e02431c0-b183-4406-9e83-b6c105e51090_0?c=2)和[標籤二](https://mcp.fda.gov.tw/insert/lablefiles/e02431c0-b183-4406-9e83-b6c105e51090_1?c=2)都明列相當於乙醯胺酚 80 mg 和乙基纖維素 6 mg。82775 列另有乙醯胺酚 80 mg。中英文品名及包裝明列 160 mg/g，不用 93% 換算，也不能把原料直接加成 166 mg。只發出一次乙醯胺酚交互作用查詢。

反例可查 [022117](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第022117號)。每錠標示 500 mg，但三種顏色登記列所寫的 `(90% 560MG)` 尚無明示相當量，保留 `preparation`。041790 登記鹽型與標籤相當量的差別保留在 `package_review.difference`。013960、015461、015686、018819、019734、027207 須核對咖啡因無水型，032124、033975、042436、043792 缺立體標記依據，031765 登記包衣與仿單及外盒待釐清。032124 的包裝另有兩種品名，未推定更名時間。這 13 張均不產生交互作用查詢。

隨包 `tw_profile_formulations_20261214z.json` 記錄 39 個 TFDA 連結和 46 次文件觀測，七份 HTML 各兩次的 1.1 內容相符。沿用 panel 檔名。PDF 為 Agent 逐欄轉錄，尚未獨立覆核。觀測日期不等於生效日。[固定群組](architecture/audits/tw-profile-gaps-r4-v45.json)從 1,198 升至 1,199/1,402（85.45% → 85.52%），無退步，餘 104 張不完整、99 張含混。已映射但缺單一標的由 899 增至 900。原始研究終點、差異訊號及未連結配對仍有 8、6、7 組。[454 例重播](architecture/audits/tw-profile-cases-r11-v45.json)只變動這 14 張，八組日夜比較及另列 34 張不變。

```bash
uv run --locked python scripts/tw_profile_gaps.py .cache/tw/r4.db .cache/tw/r2/tfda-43.csv .cache/gaps45.json --baseline docs/architecture/audits/tw-profile-gaps-r4-v44.json --compact
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases45.json
```

### Daily total

以 `{"query":"衛部藥輸字第027129號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}` 查[日方綜合感冒糖衣錠](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第027129號)。讀取 `package_review.basis` 的 `six_tablets_per_day`。登記、仿單 1.1 和七份包裝的八項含量都是標示一日量六錠合計，包括 acetaminophen 900 mg。加入 [INR 配對](architecture/ddi-evidence.md#warfarin-inr)後，乙醯胺酚回傳四篇研究，其餘六項仍為 unknown。第七份包裝檔只有 QR 文字，保留連結，未當作含量依據。不要當成單錠強度或個人用量。

`materials["bezoar bovis"]` 保留登記原名與六錠 3 mg。[GSRS 4162LZ0N4O](https://gsrs.ncats.nih.gov/api/v1/substances/4162LZ0N4O) 第 6 版有相近名稱，不能推定產品 UNII、來源、組成或分子標的。只有另外七項各查一次交互作用。回應為 partial，沒有已確認的安全性或臨床可替代性。

| 衛署藥製字末六碼 | 保留的疑點及後續工作 |
|---|---|
| [033442](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第033442號) | 外層 Neusilin 每錠登記、仿單及五份包裝為 33.334 mg，另外兩份印 33.33 mg。`package_review.box_mg` 依文件指紋列量。[Fuji 原料說明](https://www.fujichemical.co.jp/english/medical/medicine/neusilin/)僅供命名參考。查標示精度與修訂，不推定四捨五入 |
| [042248](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第042248號) | 黃層 75 mg 的 mixed gel 與 mixed Dried Gel 尚缺乾凝膠規格及重量基準 |
| 029941、041729 | 登記同為 CAFFEINE DEHYDRATE。每包一克印 Caffeine Dehydrate，每粒印 Caffeine Dehydrated，均 30 mg。[GSRS 咖啡因](https://gsrs.ncats.nih.gov/api/v1/substances/3G6A5W338E)第 141 版和[一水合物](https://gsrs.ncats.nih.gov/api/v1/substances/9T65I06326)第 30 版異名表都未精確匹配。查原料規格，不能由拼法推論水合狀態 |
| 041467、041469 | 登記 METHYLEPHEDRINE DL- 未列鹽，仿單及包裝明列鹽酸鹽每毫升 0.48 mg。查鹽重或游離量基準 |

隨包 `tw_profile_formulations_20261214aa.json` 列出 41 個 TFDA 連結和 47 次文件觀測。六份 HTML 各兩次 1.1 相同。另存七份命名資料的指紋。沿用 panel 檔名，原件只存本機。Agent 逐欄轉錄未經獨立覆核，觀測時間不代表生效日。

[固定群組](architecture/audits/tw-profile-gaps-r4-v46.json)由 1,199 增至 1,200/1,402（85.52% → 85.59%），無退步。餘 103 張不完整、99 張含混。已映射但缺單一標的從 900 增至 901。原始研究終點、差異訊號、未連結配對仍有 8、6、7 組。[460 例重播](architecture/audits/tw-profile-cases-r11-v46.json)新增六例，原有 454 例僅 042248 多了包裝資料。八組日夜比較與另列 34 張結果不變。

```bash
uv run --locked python scripts/tw_profile_gaps.py .cache/tw/r4.db .cache/tw/r2/tfda-43.csv .cache/gaps46.json --baseline docs/architecture/audits/tw-profile-gaps-r4-v45.json --compact
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r11.db .cache/cases46.json
```

### Voriconazole

`{"query":"衛署藥輸字第023646號","sources":["tw-profile"],"context":{"interactor":"simvastatin"}}` 從[黴飛膜衣錠](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第023646號)反查[同一篇交互作用文獻](architecture/ddi-evidence.md#doi)。七張膜衣錠回傳 `oral_unit`，兩張注射劑回傳 `vial_unit`，均保留個別許可證的仿單指紋。讀取第 1.1 節時依品名、劑型、證號和處方表選定規格。第 10.1 節描述抑制真菌 P450 媒介的 14α 去甲基化作用，保留過程層級，單一分子標的留空。人體 CYP3A4 交互作用假說另列，不能把口服併用報告套用至注射劑。

| 藥證末六碼 | 以各自原件支持的範圍 |
|---|---|
| 023647、059743、027758 | 每錠 50 mg |
| 023646、059232、026337、027755 | 每錠 200 mg |
| 060356、027416 | 每瓶 200 mg，不換算配製後濃度 |
| [023648](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第023648號)、[026698](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第026698號) | `unit_stop` 保留登記每瓶 211.3 mg 和仿單 1.1 每瓶 200 mg。查核准處方及裝量基準，不能由差值判定原因 |
| 050185 | 兩份 PDF 首頁均列同證號與 200 毫克，未核實生效版本，暫停自動連結 |

[驗收](architecture/audits/tw-20261214-completeness-r11-v47.json)以 TFDA 43 代碼 0812204300 在 r11 列出的 12 張為分母。v46 → v47 從 0 增至 9 張。另列群組的未解項亦阻止整體通過。[原群組](architecture/audits/tw-profile-gaps-r4-v47.json)維持 1,200/1,402。[實際查詢](architecture/audits/tw-profile-cases-r11-v47.json)包含原 460 例、八組日夜比較及另列 46 張。依 tw_profile_mechanisms_20261214p.json 取得原件，HTML 以完整藥證加 .html 命名。050185 依 documents 順序在完整藥證後加 -0.pdf 及 -1.pdf。以 PHARMACY_VERIFY_LABEL_DIR 指向包含既有原件的目錄，由暫存 pre-commit 核對。生效日期未確認，全批未獨立覆核。

### Experimental binding

`{"query":"衛署藥製字第033395號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}` 可查[大安顆粒劑仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_76e4586c-2278-498f-950e-1e78ccc45733?c=2)第 1 頁。TFDA 43 與仿單均列每包四項，依序為 acetaminophen 300、ethoxybenzamide 500、無水咖啡因 100、甘草酸 50 mg。登記保留原文 `EACH 2.QGRAM/BAG CONTAINS:`。只有仿單明列每包 2.0 g，不修正登記文字，不換算每克或一日量。

[PubChem CID 14982](https://pubchem.ncbi.nlm.nih.gov/compound/14982)可核對 glycyrrhizic acid、glycyrrhizinic acid 和 glycyrrhizin。兩篇原始研究只核對摘要。`mechanisms["glycyrrhizic acid"].experimental_evidence` 分列 [17462578](https://pubmed.ncbi.nlm.nih.gov/17462578/) 的核磁共振與螢光結合觀察，以及 [22266336](https://pubmed.ncbi.nlm.nih.gov/22266336/) 的大鼠及細胞實驗。HMGB1 僅列為實驗標的，臨床標的留空。不得套用至甘草萃取物或甘草次酸。配對查詢中甘草酸與 warfarin 仍未知，另列的 INR 研究只涉及 acetaminophen，不能外推到整包。

反例 `{"query":"衛署藥製字第019870號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}`。TFDA 36、37、43 皆列四項，[治痛單散仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_592ffc7d-968a-4070-904f-d5fad53103fe?c=2)第 1 頁每包另列無水咖啡因 50 mg。保留 `prior_product_check` 和 `pack_check`，以 `extra_label_ingredient` 停查。[CID 14130](https://pubchem.ncbi.nlm.nih.gov/compound/14130)支持 Bucetin 的名稱對應，止痛機制仍需直接研究。先追查同證核准處方與仿單修訂版本。

2026-12-14 經 PubMed Search MCP unified_search 限 PubMed 查 `glycyrrhizin binds HMGB1 Mollica`、`glycyrrhizic acid HMGB1 binding`、`bucetin metabolism analgesic mechanism` 及 `bucetin[Title]`，每次上限 12 筆。後者找到 5 筆，僅憑題名及片段未能核實單一成分的止痛機制。使用 fetch_article_details 依序取得 17462578、22266336。將回傳 JSON 命名 glycyrrhizic-acid-abstracts.json，PubChem 名稱 JSON 命名 glycyrrhizic%20acid.json 和 bucetin.json，PDF 以完整證號加 .pdf 命名，與其他來源放入 PHARMACY_VERIFY_LABEL_DIR。暫存 pre-commit 核對摘要及原件指紋。原件留本機，轉錄與判讀均未獨立覆核。

[固定分母](architecture/audits/tw-profile-gaps-r4-v48.json)由 1,200 增至 1,201/1,402（85.59% → 85.66%），零退步。[460 例重播](architecture/audits/tw-profile-cases-r11-v48.json)只有上述兩證變動。另列 46 張與 8 組日夜比較不變。[本次完整度](architecture/audits/tw-20261214-completeness-r11-v48.json)仍有 201 張未解。新增一張成分已映射、尚無單一臨床標的的藥證，該項從 901 增至 902。

### Prepared materials

`{"query":"衛署藥輸字第024428號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}` 可查[衛克感仿單](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第024428號)第 1.1、1.2 節及[外盒](https://mcp.fda.gov.tw/insert/lablefiles/a013fe91-aef2-4bcb-bc0e-b86e79cc47ab_4?c=2)。`preparation_check.basis` 是每顆，`parts` 按 TFDA 43 代碼分開記錄製劑量、標示量和該原料內的賦形劑。兩項分量均來自登記含量描述，算術僅供驗算。

| 登記製劑 | 每顆製劑量 | 每顆有效成分 | 製劑內另列 |
|---|---:|---|---|
| PARACETAMOL DC | 209.91 mg | paracetamol 200 mg | gelatin 9.91 mg |
| ASCORBIC ACID FC | 157.56 mg | ascorbic acid 150 mg | glycerol tristearate 7.56 mg |

另列 Caffein 25 mg、Chlorpheniramine hydrogen maleate 2.5 mg，後者保留鹽量。名稱參考 PubChem [1983](https://pubchem.ncbi.nlm.nih.gov/compound/1983)、[2519](https://pubchem.ncbi.nlm.nih.gov/compound/2519) 和 [5281068](https://pubchem.ncbi.nlm.nih.gov/compound/5281068)。第三筆用 Chlorphenamine hydrogen maleate 拼法，保留仿單原詞。僅此證四個有效成分分別查詢，不能由某一對的研究推定整顆的交互作用或臨床替代性。

第十九版與本次 HTML 指紋不同，移除標籤及空白後第 1.1、1.2 節一致。TFDA 39 六份包裝中三份外盒列相同成分量，其餘為外觀或鋁箔。部分外盒用 Glycerol tristearin，另有版本列 Water。無法判定版本先後或完整賦形劑配方。保留前次停查，若來源版本、成分列、劑型、藥名或包裝連結變動即停止。

反例 `{"query":"衛署藥製字第050050號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}`。[熱飲散劑仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_fadc6ebd-2f13-4196-ade9-6cbb6ce7551c?c=2)第 1 頁每克標示 10 mg、相當量 9.75 mg，每包 5 g 另列 50 mg 及 48.75 mg。[外盒](https://mcp.fda.gov.tw/insert/lablefiles/4308e1ea-816f-4ea8-b398-3f928331972f_1?c=2)只列 10 和 50 mg。包衣組成仍未知，保留 `equivalent_mass`，不可由差值回推。

2026-12-14 觀測。原件留本機，逐欄轉錄未獨立覆核。依 `tw_profile_mechanisms_20261214r.json` 各證 insert、packages 順序從 0 起命名 prep-六位證號-序號.html 或 .pdf，舊頁 prep-完整證號.html，PubChem 為 prep-網址中原編碼查詢詞.json。置於 PHARMACY_VERIFY_LABEL_DIR 供暫存 pre-commit 核對。原件變動須另建版本。

[固定分母](architecture/audits/tw-profile-gaps-r4-v49.json) 1,201 → 1,202/1,402（85.66% → 85.73%），零退步。[重播](architecture/audits/tw-profile-cases-r11-v49.json) 460 例僅上述兩證改變，另 8 組日夜比較、46 張其他群組不變。[完整度](architecture/audits/tw-20261214-completeness-r11-v49.json)尚有 101 張不完整、99 張含混。已映射仍缺單一標的的藥證由 902 增至 903。

### Capsule shell

`{"query":"衛署藥製字第029248號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}` 查[生達綜合感冒膠囊仿單](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第029248號)與[外盒](https://mcp.fda.gov.tw/insert/lablefiles/88403539-5fb3-47b9-9fa5-4d718282ebf8_1?c=2)。兩次仿單第 1.1、1.2 節及兩件定量包裝內容一致。每顆列 ethoxybenzamide 166、acetaminophen 200、無水咖啡因 30、DL-methylephedrine HCl 8、dextromethorphan HBr 10 及 chlorpheniramine maleate 2.5 mg。

TFDA 43 另五列均明載 capsule shell，與第 1.2 節及包裝的 gelatin、sodium lauryl sulfate、brilliant blue FCF、New Coccin、titanium dioxide 對應。[PubChem 17466](https://pubchem.ncbi.nlm.nih.gov/compound/17466)只支持 New coccine 和 New Coccin 名稱對照。原始 11 列全留，`composition_check.shell_by_code` 記錄膠殼標示名，`shell_excipient` 僅在此證排除於有效成分查詢，量未知，不判定過敏或安全性。成分列、證號、品名、劑型、仿單及包裝連結或快照有變即停止。其他產品不可套用此規則。

反例 `{"query":"衛署藥製字第055986號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}`。[仿單](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第055986號)及[外盒](https://mcp.fda.gov.tw/insert/lablefiles/506b45df-b76b-480c-abfa-8c1b43af0bfc_1?c=2)等兩種定量包裝的每錠抗壞血酸 66.33 mg 與登記 63.33 mg 不同。六個包裝網址只有三份不同檔案。乙醯胺酚登記 120、380 mg，仿單 500 mg，不由合計判定分層。保留 `composition_check.conflict` 及 `amount_conflict`，先查同證核准處方與修訂紀錄，整證不產生配對。

2026-12-14 觀測，生效日未知，轉錄未獨立覆核。以 tw_profile_mechanisms_20261214s.json 的 earlier、documents 和 synonyms 核對來源。舊頁存 roles-完整證號.html，documents 依序存 roles-六位證號-0.html、roles-六位證號-1.pdf 起，名稱檔存 roles-new%20coccine.json，皆放 PHARMACY_VERIFY_LABEL_DIR。暫存 pre-commit 驗證原件指紋、兩次成分段、膠殼欄及色素名稱。原件不隨包發布。

[固定分母](architecture/audits/tw-profile-gaps-r4-v50.json) 1,202 → 1,203/1,402（85.73% → 85.81%），零退步。[462 例](architecture/audits/tw-profile-cases-r11-v50.json)新增上述兩證，原 460 例與 8 組日夜比較、46 張其他藥證不變。[完整度](architecture/audits/tw-20261214-completeness-r11-v50.json)仍有 100 張不完整、99 張含混，已映射仍缺單一標的由 903 增至 904。

[另 18 張重查](architecture/audits/tw-basis-recheck-r11-v50.json)限第四十九版只有成分數超限或另缺基準的兩組。12 張無 TFDA 39 連結，官方電子仿單路徑僅回查詢表，不推定仿單不存在。6 張共 20 個網址，16 件指紋相同，3 件 HTML 第 1.1 節相同。034818 包裝檔改變，兩次用 pdftoppm 26.05.0 的 -r 120 匯出三頁 PPM 指紋相同，保留改版待查。044808 的兩個網址回同一檔。18 張均未計入新增映射。

按清單 url 取得公開頁。查詢表用六位證號.html，其餘按每證順序從 0 起用六位證號-序號.html 或 .pdf。保留取得時間為檔案修改時間。在新路徑執行 `uv run --locked python scripts/tw_basis_recheck.py .cache/tw/r11.db 取件目錄 .cache/basis-recheck.json`。原件未變且時間相同時可逐位元組重播。出現真實仿單時重新審閱，腳本不會自動改寫映射。

### Botanical powders

用 `{"query":"衛部藥輸字第026856號","sources":["tw-profile"],"context":{"compare_permit":"衛部藥輸字第028241號"}}` 比較改源和漢綜合感冒顆粒與改源感冒錠。兩證均列甘草末、桂皮末，顆粒另有桔梗末，錠劑另有生薑末。比較結果只確認同名登記原料。`same_molecular_composition` 未知，無法推定來源物種、純分子含量、治療等效或臨床替代性。甘草末不得套用甘草酸研究。

[顆粒仿單](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第026856號)第 1.1 節與[外盒](https://mcp.fda.gov.tw/insert/lablefiles/318caae0-aee5-40fd-b228-e40a46415afe_0?c=2)列每公克及一日欄（3 包共 6 g）。[錠劑仿單](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第028241號)第 1.1 節[附圖](https://mcp.fda.gov.tw/insert/imagedata/5ec7f7e6-ac63-475d-9c7b-c6212491f551?c=3p)列每錠及 9 錠，[外盒](https://mcp.fda.gov.tw/insert/lablefiles/31fb5c30-6c35-418f-bc80-51f9e3c1e516_1?c=2)核對每錠。各證兩件定量包裝第 1 頁、仿單及 TFDA 43 每單位含量一致。下表列出無法精確互推的原始欄值，單位均為 mg。

| 製劑 | 成分 | 每單位 | 一日欄 |
| --- | --- | ---: | ---: |
| 顆粒 | Chlorpheniramine maleate | 1.3 | 7.5 |
| 顆粒 | 桔梗末 | 166.7 | 1,000 |
| 顆粒 | 桂皮末 | 83.3 | 500 |
| 錠劑 | 無水咖啡因 | 8.33 | 75 |
| 錠劑 | 桂皮末 | 22.22 | 200 |
| 錠劑 | 生薑末 | 16.67 | 150 |

`botanical_check` 保留 unit_mg、daily_mg、daily_units、nonadditive_codes 和 conversion_stop。兩欄分開呈現，不推測四捨五入，不計算給藥量。將 context 換為 `{"interactor":"warfarin"}`，顆粒只查 5 項、錠劑只查 3 項。每種製劑另有 3 項藥材的 ddi_status 為 not_assessed，不能排除交互作用。

028241 在 TFDA 36 和 37 各有兩列，Nishihongo 廠製程在 36 空白、37 列二級包裝廠。Toyama 廠兩者均列二級包裝廠。保留四列及 site_role_stop，不判定廠址分工。r4、r11 的原始匯出均已核對，舊索引未展開廠名，故依各版匯出分別固定 36、37 列指紋。成分、產品列、仿單、包裝連結或來源版本變更即停止映射。等待原處方精度、藥材規格和製程修訂資料。

2026-12-14 觀測，生效日未知，逐欄轉錄未獨立覆核。依 tw_profile_mechanisms_20261214t.json 的 earlier、documents、attachment 取得原件，在 PHARMACY_VERIFY_LABEL_DIR 依序存 plant-完整證號.html、plant-六位證號-0.html、plant-六位證號-1.pdf 起及 plant-table（錠劑 JPEG）。兩次頁面均定位同一附件網址，附件只取證一次。暫存 pre-commit 核對文件、成分段、附圖及顆粒欄值，原件不隨包發布。

[固定群組](architecture/audits/tw-profile-gaps-r4-v51.json) 1,203 → 1,205/1,402（85.81% → 85.95%），無退步。[464 例](architecture/audits/tw-profile-cases-r11-v51.json)新增兩證，原 462 例、8 組日夜比較與 46 張其他藥證不變。[完整度](architecture/audits/tw-20261214-completeness-r11-v51.json)仍有 98 張不完整、99 張含混，已映射仍缺單一標的由 904 增至 906。

### Extract recheck

[第 51 版唯一缺碼為 9200004401 的 14 張藥證](architecture/audits/tw-extract-recheck-r11-v51.json)逐證保留來源、原因與下一步。2026-12-14 重查 8 份 PDF 仿單與先前指紋一致，3 份電子仿單第 1.1 節一致，另查 7 份包裝。011298、031083 的 TFDA 39 缺連結，電子仿單路徑僅回查詢表。14 張全數保留未解，轉錄未獨立覆核。

034951 [電子頁](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第034951號)列抗痛寧加強液、三正貿易有限公司，限制欄有不得製造。[包裝](https://mcp.fda.gov.tw/insert/lablefiles/240cc66c-8e4f-44db-a9bb-a3078fb7a138_1?c=2)第 1 頁同證號列千鶴感冒液。需核實包裝適用期及限制生效資料，不能判定改名順序、停產或撤證。024438 仿單及外盒日夜表一致，登記仍缺第二組處方標示與咖啡因數值，保留橫線與缺值。

按清單 documents 順序由 0 起存為六位證號-序號.pdf，含 exportpdf 的網址用 .html。執行 `uv run --locked python scripts/tw_extract_recheck.py .cache/tw/r11.db 取件目錄 .cache/recheck.json`。固定第 51 版與 r11，取件的檔案時間視為本次觀測時間。任何原件位元組變更均列入 changed 並退出 2，即使只有成分段相同也要重審其他欄位。取件不全即停止。後續版本另立索引。

### Mixed formulas

以 `{"query":"衛署藥製字第048194號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}` 核對井田複方感冒顆粒熱飲。[仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_e7572eb0-07b3-47ab-b177-930c5bfa9d32?c=2)與[包裝](https://mcp.fda.gov.tw/insert/lablefiles/27706aee-6e68-4a6a-9cb2-11e67d9ec19a_4?c=2)第 1 頁上下兩處均列每公克含量。TFDA 43 的 12 列逐一核對。查詢只送出 acetaminophen、ethenzamide、noscapine、chlorpheniramine、caffeine。Noscapine HCl 3.02 mg 和標示當量 noscapine 2.67 mg 同屬一列，保留 `mixture_check.label_mg` 和 `declared_noscapine_mg`，不可相加。

七項原料分列。葛根、大棗、生薑浸膏標 5:1，麻黃浸膏標 3.75:1。芍藥、桂皮、甘草不補浸膏比例。`materials` 只記登記層級的名稱、原料量與比例，不換算原藥材、純分子、物種或療效，交互作用未評估。

換證號可重播兩項反例，均保留原始列，整證停止機制及交互作用查詢。

- 衛署藥製字第032102號克傷風感冒液的桂皮浸膏每毫升登記 0.011 mL，三份[仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_6d844d9e-5197-4796-811f-5c0926bb798e?c=2)與三件定量包裝都列 0.011 mg。數字相同但量綱不同，`unit_conflict` 等待原處方與規格。
- 衛署藥製字第045968號友露安[仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_e5dd2678-cc6c-462f-ae6e-995396020cc0?c=2)及[包裝](https://mcp.fda.gov.tw/insert/lablefiles/e5f0ab4d-5654-4b0b-a96d-8b827c159d48_2?c=2)均作 Epherae herba extract。TFDA 43 作 EPHEDRA HERBA EXTRACT。保留 `herb_spelling`，待查同證拉丁原料名，不套用井田資料。

2026-12-14 兩輪取得 12 件不同的 TFDA PDF，每件兩次位元組相同。生效日未知，逐欄轉錄未獨立覆核。按 tw_profile_mechanisms_20261214u.json 各證 documents 的次序由 0 起，將兩輪原件分別存至 PHARMACY_VERIFY_LABEL_DIR 的 mixed-first-六位證號-序號.pdf 和 mixed-again-六位證號-序號.pdf。暫存 pre-commit 核對 PDF 及原始指紋，實際查詢核對匯出、產品、劑型、成分、標示與文件連結。版本不合則停止，原件不隨包發布。

[第 52 版](architecture/audits/tw-profile-gaps-r4-v52.json)固定 1,205 → 1,206/1,402（85.95% → 86.02%），沒有退步。[467 例](architecture/audits/tw-profile-cases-r11-v52.json)新增三證，原 464 例、8 組日夜比較及 46 張其他藥證不變。[完整度](architecture/audits/tw-20261214-completeness-r11-v52.json)仍有 97 張不完整、99 張含混，已映射仍缺單一標的由 906 增至 907。

### Nested extract

用本機 r11 索引重播 `{"query":"衛署藥輸字第025057號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}`。核對[熱龍](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第025057號)第 1.1 節、同頁處方、TFDA 43 和[包裝](https://mcp.fda.gov.tw/insert/lablefiles/94f6ac53-159c-4548-ad45-f388aeb78c32_0?c=2)兩頁。處方 KAKKONTOO EXTRACT 與標示 Kakkonto Extract 只在同證每包的六項含量、七種原料及各量逐項相符時連結。兩種寫法分存，未新增通用別名。

- 一包 1.1 g，葛根湯萃取物 500 mg。七個 `scope=extract_input` 項目以 `parent_code` 連回浸膏，葛根 0.8 g 等投料不加到成品重量。未確認個別分子、標的及交互作用。
- `mixture_check.per_sachet_mg` 與 `three_sachets_mg` 分別依標示。Ethenzamide 166.67 與 500、chlorpheniramine maleate 2.33 與 7、無水咖啡因 33.33 與 100 的兩欄均無法精確互推。以 `nonadditive_codes` 及 `conversion_stop` 標記，勿估算實際用量。
- 只查 acetaminophen、caffeine、chlorpheniramine、ethenzamide、noscapine。不得以單一成分的研究代替整包的風險結論。
- 改查[衛署藥輸字第025415號風龍](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第025415號)。仿單及四份包裝均為三包量，包含 tipepidine hibenzate，與熱龍不同。即使登記有每包列，仍缺相同基準的獨立核對。`missing_sachet_panel` 保留三包表，整證停止，待查同證單包標示。兩證比較回傳 `insufficient_mapping`。

2026-12-14 兩輪重取上述仿單與七件包裝。各 PDF 兩次雜湊相同。每證 HTML 原始指紋變動，但兩輪與 r11 庫內原頁之可見文字和 1.1 指紋相同。生效日未知，未獨立覆核。依 `tw_profile_mechanisms_20261214v.json` 的 documents 順序，將原頁置於 PHARMACY_VERIFY_LABEL_DIR 下的 nested-prior-完整藥證號，兩輪仿單使用 nested-first-六位證號-0.html 和 nested-again-六位證號-0.html。同前綴下包裝由 1.pdf 起編。暫存 pre-commit 比對原件、段落、欄位與指紋，未列入版本需重新核對。

[第 53 版](architecture/audits/tw-profile-gaps-r4-v53.json)固定 1,206 → 1,207/1,402（86.02% → 86.09%），零退步。[469 例](architecture/audits/tw-profile-cases-r11-v53.json)新增兩證，原 467 例、8 組日夜比較與 46 張其他藥證不變。[完整度](architecture/audits/tw-20261214-completeness-r11-v53.json)仍缺 96 張不完整及 99 張含混，已映射仍缺單一標的由 907 增至 908。

### Receptor studies

查 `{"query":"衛署藥輸字第025057號","sources":["tw-profile"],"context":{"interactor":"ciprofloxacin"}}`。分開讀取 `mechanisms.caffeine.receptor_studies`、產品成分、[合併用藥研究](architecture/ddi-evidence.md#caffeine)。兩篇人體 PET 摘要均經 PubMed Search MCP 的 unified_search 與 fetch_article_details 核對。保留原有仿單，單一臨床標的仍未知。

| 摘要 | 人體量測 | 限制 |
|---|---|---|
| [22966134](https://pubmed.ncbi.nlm.nih.gov/22966134/) | 15 人含一名安慰劑受試者，輸注研究觀察到腦部 A1 的 18F-CPFPX 結合置換 5–44% | 67 µM 為估計半最大置換的血漿濃度 |
| [35001424](https://pubmed.ncbi.nlm.nih.gov/35001424/) | 5 名巴金森病患者飲用咖啡後，11C-preladenant 測得紋狀體 A2A 平均占有率 54.2% 與 65.1% | 各組僅 3 人與 2 人，不能套用於複方藥品 |

兩項研究的量測方式、暴露及族群不同，不可直接比較百分比。未證實感冒複方的治療機制或個人效應。

同樣含咖啡因的兩張散劑均整證停止。2026-12-14 重查 TFDA 36、37、39、43 及兩輪仿單與包裝，原始圖文未獨立覆核，適用日期未知。

- [衛署藥製字第000977號龍喀散](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第000977號)每公克五項與[包裝](https://mcp.fda.gov.tw/insert/lablefiles/a17377d8-755e-443e-bf42-5637a920bdc8_1?c=2)相符。Borneol 33.33 mg 未指定異構物。PubChem 的 [Borneol](https://pubchem.ncbi.nlm.nih.gov/compound/64685)、[正旋](https://pubchem.ncbi.nlm.nih.gov/compound/6552009)、[負旋](https://pubchem.ncbi.nlm.nih.gov/compound/1201518) 查到不同 InChIKey。未取得原料規格或旋光性，不能由名稱查詢指定產品異構物。勿混入內衛藥製字同號產品。
- 衛署藥製字第027415號止嗽散的[仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_83e9d28c-df78-4781-b78e-fc30daa7de3f?c=2)及[包裝](https://mcp.fda.gov.tw/insert/lablefiles/8ef06957-7f7b-4b57-afb0-45dc2fd2d710_0?c=2)均列每 0.3 g 六項。麝香 0.1 mg 缺於五項登記，包裝 Liquorice 16 mg 亦不能當作甘草酸 16 mg。待查同證核准處方、生效版本及原料規格。

依 tw_profile_mechanisms_20261214w.json 的資料順序，把兩筆搜尋原件 caffeine-search-0.json、caffeine-search-1.json、合併詳情 caffeine-pet.json 及 borneol-0.json 至 borneol-2.json 置於 PHARMACY_VERIFY_LABEL_DIR。仿單、包裝依序用 borneol-first-六位證號-0.html 或 0.pdf、1.pdf，複查改用 again，舊頁用 borneol-prior-000977-0.html。暫存 pre-commit 核對原始雜湊及電子仿單成分段落。

[第 54 版](architecture/audits/tw-profile-gaps-r4-v54.json)的 1,207/1,402 張映射維持不變。[471 例](architecture/audits/tw-profile-cases-r11-v54.json)中 251 張回傳兩項 PET 研究。原 469 例映射與交互作用結果、8 組日夜比較及 46 張其他藥證不變。[完整度](architecture/audits/tw-20261214-completeness-r11-v54.json)仍有 195 張未解及 908 張已映射但至少一項缺單一標的。

### Supermon

試查 `{"query":"衛署藥製字第001343號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}`。第 54 版在兩個成分代碼及複方長度停查。第 55 版依 [TFDA 仿單第 1 頁](https://mcp.fda.gov.tw/insert/pdfcasefile/i_7e01bd1a-ef81-4f8e-bb8c-cc0c9fe4e8cd?c=2)核對每粒九項主成分，[鋁箔](https://mcp.fda.gov.tw/insert/lablefiles/8df33fea-9635-44ed-8ce3-69d0c22b06f1_3?c=2)僅核對品名與證號。兩輪文件各自指紋相同。TFDA 36、37、39、43 版本或列、基準、單位、文件不合即整證停止。新增兩碼僅用於此證，沒有放寬其他複方的條件。沒有獨立覆核。

- `mixture_check.label_mcg` 僅含 cyanocobalamin 10 微克。其餘八項使用 `label_mg`。[美國注射劑仿單](https://api.fda.gov/drug/label.json?search=id:5a299d3b-fc7a-44a0-a9bc-fbcd7eb83e19)僅供生化背景。不可移用吸收參數。
- DL-methionine 200 毫克保留 DL 型。PubMed Search MCP 查詢 12 筆、詳讀四筆摘要，依研究條件收錄兩筆。[445853](https://pubmed.ncbi.nlm.nih.gov/445853/) 比較空腹口服 2 g 後不同肝病族群的呼氣二甲硫醚半消失時間。[108991](https://pubmed.ncbi.nlm.nih.gov/108991/) 觀察術後靜脈營養不同配方的尿中異構物。不可解讀成補力蒙的半衰期、療效或肝功能劑量。
- 本機驗證資料夾依 001343-0.pdf、001343-1.pdf 存放仿單、鋁箔，複取檔加 again- 前綴。另用 cyanocobalamin.json、dl-search.json、dl-details.json 保存指定仿單及兩項 MCP 工具輸出。僅提交結構化觀察與指紋。

[固定群組](architecture/audits/tw-profile-gaps-r4-v55.json)由 1,207 增至 1,208/1,402（86.09% → 86.16%），95 張缺漏、99 張含混，零退步。[472 例](architecture/audits/tw-profile-cases-r11-v55.json)增加一例，先前 471 例逐例相同。[完整度](architecture/audits/tw-20261214-completeness-r11-v55.json)仍未過關。已映射中至少一項標的不明者由 908 增至 909，既有 299 張均未失去標的。

### Ycole

以 `{"query":"內衛藥製字第000050號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}` 試查，換下列完整證號可重播四個停止案例。先核對 TFDA 36、37、39、43 和文件指紋，再讀 `mixture_check.panels` 的登記量、實印量和比對狀態。全部為待覆核觀察。核對掃描件時另看頁首證號與劑型。只保存結構化觀察。

[益風顆粒](https://mcp.fda.gov.tw/insert/pdfcasefile/i_13a0cf7b-b255-4e50-a822-f41069ef1508?c=2)第 1 頁每公克七項可逐列核對。N-Acetyl P-Aminophenol 對應 [CID 1983](https://pubchem.ncbi.nlm.nih.gov/compound/1983)。每克 40 mg 的 [quinine ethylcarbonate](https://pubchem.ncbi.nlm.nih.gov/compound/6975516) 保留原形式，不展開為 [quinine](https://pubchem.ncbi.nlm.nih.gov/compound/3034034)。仿單記載輔助退熱作用。標的與前驅藥狀態未定。

PubMed Search MCP 精確命中四筆，查兩筆詳情。[PMID 3358888](https://pubmed.ncbi.nlm.nih.gov/3358888/) 摘要為九名健康男性單次口服交叉研究。三種形式按研究所用 600 mg 奎寧鹼當量比較，血漿濃度曲線差異未達顯著，AUC、Cmax、tmax 均有個體內與個體間變異。未取得可核對的全文。18868213 僅有書目，未採作結果。不得由此換算本品劑量、推定等效或外推交互作用。

| 另查的藥證 | 實際差異 | 還需取得 |
| --- | --- | --- |
| [內衛成製字第000141號](https://mcp.fda.gov.tw/insert/pdfcasefile/i_1ab12548-82ff-4122-b5e5-858d3ea668d1?c=2) | 益風糖衣錠仿單較登記十項多列 chlorpheniramine maleate 0.8 mg | 同證更正處方或適用版本 |
| [內衛藥製字第010317號](https://mcp.fda.gov.tw/insert/pdfcasefile/i_1211aa73-442c-4581-9298-1bb428980b0b?c=2) | D-Acetyl-p-Aminophenol 拼字存疑。咖啡因與苯甲酸鈉合計 20 mg 不能全計為咖啡因 | 確認名稱及分量的原始文件 |
| [衛署藥製字第010648號](https://mcp.fda.gov.tw/insert/pdfcasefile/i_15721f93-979d-4b69-8263-2b836d71ed6f?c=2) | 仿單及瓶標 Chlorphedianol HCl 與登記 CHLOPHEDIANOL HCL 不同。PubChem 未命中前者不足以判定誤植 | 同證更正本或確認同義的官方依據 |
| [衛部藥輸字第028248號](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第028248號) | 處方表每包 1.5 g，第 1.1 節未明示基準，數值同部分外盒與附件所列三包量。83.3 和 8.3 mg 各乘三不等於 250 和 25 mg | 可獨立核對的每包定量標示 |

本機驗證目錄依批次 JSON 內順序，自零編號。`panel-{first,again}-六位證號-序號.pdf` 為兩次取得的文件，網頁用 html，另保留 panel-prior-028248-0.html。附件在序號前加 att-。PubChem 存為 panel-查詢詞.json，空白改成連字號。兩項 MCP 工具輸出為 panel-search.json 與 panel-details.json。驗證檔案雜湊與可見文字，不將圖像轉錄當成自動覆核。

[固定群組](architecture/audits/tw-profile-gaps-r4-v56.json)由 1,208 增至 1,209/1,402（86.16% → 86.23%），94 張缺漏、99 張含混，零退步。[477 例](architecture/audits/tw-profile-cases-r11-v56.json)中前 472 例逐例相同。[完整度](architecture/audits/tw-20261214-completeness-r11-v56.json)仍為 incomplete。新增一張有未定標的的藥證，909 → 910 張，所有成分均有單一標的者維持 299 張。DDI 仍有 7 組未連 PMID、8 個終點與 6 組差異，分母不同不得相加。此版起另存終點範圍證據指紋。

### Printings

試查 `{"query":"衛署藥製字第032024號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}`。改用表中完整證號可重播停止案例。第 57 版將每份文件的有效成分欄依序放在 `mixture_check.printings`，對應同索引的 `documents`。每欄保留基準、單位、原名與標示量。`potency` 指出效價項，整欄為 null 表示僅核對外觀。觀測日不代表生效日，檔案順序不代表版本先後。文件由 Agent 轉錄，未獨立覆核。

[替你痛顆粒仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_94009a2c-77f2-47d4-8928-e751924c8b60?c=2)及[外盒](https://mcp.fda.gov.tw/insert/lablefiles/9723c65b-b9ef-409a-842f-26c8efcebbb3_2?c=2)各列每包五項。TFDA 43 與仿單包裝欄均指每包 1.4 g。acetaminophen 200 mg、bromovalerylurea 100 mg、caffeine anhydrous 30 mg 可分別查詢。另兩項由 `materials` 回傳，沿用第 32 版 GSRS 與 PubChem 對照。aspirin aluminum 600 mg 保留鋁鹽原量，乾燥氫氧化鋁凝膠 250 mg 保留製備物原量。不指派產品 UNII、不換算純物質，不推論兩項交互作用或整體安全。

| 完整證號與來源 | 觀察及下一步 |
| --- | --- |
| 衛署藥製字第003971號 [仿單 A](https://mcp.fda.gov.tw/insert/pdfcasefile/i_83f18b35-0e66-4e22-843d-a214ac0676e5?c=2)、[仿單 B](https://mcp.fda.gov.tw/insert/pdfcasefile/i_a7644878-4663-4028-af63-ddd2ac5a242f?c=2)、[外盒](https://mcp.fda.gov.tw/insert/lablefiles/37532503-384f-496d-aeeb-ce8e9a0595eb_0?c=2) | 兩份仿單都列八項，A 有 Bucetin 30 mg，B 有 Magnesium Trisilicate 100 mg。咖啡因的無水標示亦不同。查核准版本及起訖，不採多數決。 |
| [衛署藥輸字第025742號](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第025742號)、[36 粒盒](https://mcp.fda.gov.tw/insert/lablefiles/cd07b32d-581b-44fc-88c8-96b58af78ffe_3?c=2)、[12 粒盒](https://mcp.fda.gov.tw/insert/lablefiles/cd07b32d-581b-44fc-88c8-96b58af78ffe_4?c=2) | 第 1.1 節與外盒均列五項，同頁詳細處方及 TFDA 43 多列溶菌酶 15 mg 效價。查處方修訂與效價規格。 |
| [衛署藥製字第035004號](https://mcp.fda.gov.tw/insert/pdfcasefile/i_21658746-5bd0-40cc-81fb-fa4e75a8a747?c=2) | 每錠溶菌酶 6.67 mg 為效價。登記數值欄空白，描述欄保留 (POTENCY)6.67。查效價標準與另一項原料識別，不回填質量。 |
| [衛署藥製字第028346號](https://mcp.fda.gov.tw/insert/pdfcasefile/i_38c7a0ac-31e5-46ba-91d2-f83f65998caa?c=2) | METHYLHESPERINE 與 Methyl Hesperidine 待核准全名。另列 Quinine HCL，不沿用益風顆粒的化學形式。 |
| [內衛成製字第003343號](https://mcp.fda.gov.tw/insert/pdfcasefile/i_029457cc-2a61-4ed1-a46e-99565fbea6c6?c=2) | POYGALAE 與 Polygalae 待核准原料名稱、基原與部位。Borneol 在賦形劑欄。 |
| [內衛成製字第003774號](https://mcp.fda.gov.tw/insert/pdfcasefile/i_23f93161-4466-4f68-9db1-3f474f735de8?c=2)、[外盒](https://mcp.fda.gov.tw/insert/lablefiles/89f1b98c-b391-4c19-b7d0-0136bebb7eab_0?c=2) | 每 9 g 成分欄多列 Benzoic Acid 0.5 g。追查角色、麝香來源及龍腦立體化學。 |

本機 `PHARMACY_VERIFY_LABEL_DIR` 依批次文件順序，自零起存為 `edition-{first,again}-六位證號-序號.pdf`。唯克網頁改用 html，並保留舊版 `edition-衛署藥輸字第025742號`。12 份 PDF 複取位元組相同。三次網頁原始指紋分存，可見內容相同。重播同時檢查來源、停止原因和交互作用範圍。原件不隨包發布。

[固定群組](architecture/audits/tw-profile-gaps-r4-v57.json)由 1,209 增至 1,210/1,402（86.23% → 86.31%），93 張缺漏、99 張含混，零退步。[484 例](architecture/audits/tw-profile-cases-r11-v57.json)中原有 477 例逐例不變。[完整度](architecture/audits/tw-20261214-completeness-r11-v57.json)仍為 incomplete。至少一項標的未定者 910 → 911 張，全部具有單一標的者仍為 299 張。上游匯出、本機 r11、健保 r2、交互作用研究均未變更。

### Multiple inserts

試查 `{"query":"衛部藥製字第060432號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}`，或換成下列完整證號。以 TFDA 36、37 的品名與劑型，39 的仿單及包裝連結，43 的完整列集合核對。文件由 Agent 轉錄，未獨立覆核。無法從檔案順序、稿件日期或連結數推斷核准期間與獨立證據數。

| 藥證及文件 | 第 58 版可重播的判讀 |
| --- | --- |
| 衛部藥製字第060432號 [葡萄口味](https://mcp.fda.gov.tw/insert/pdfcasefile/i_26ced59f-b2c1-4026-b73d-1ebbc52e4d5e?c=2) | 依 `variant_rows` 查每口味四列，禁止跨組加總。六份仿單與 18 個包裝連結逐一對照，菠蘿兩個包裝連結同檔。每 mL 三種分子可查交互作用。Cassia Liquid Extract 每 mL 為 0.01 mL，未確認基原、重量與交互作用。 |
| 衛署藥製字第006130號 [仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_7f8b35c7-a775-40d8-90a7-a2f81fcd7c00?c=2)及[瓶標](https://mcp.fda.gov.tw/insert/lablefiles/b7f7a889-6512-4639-99da-56c75cb1494d_4?c=2) | 兩份仿單同檔。放大第一頁正面右上可讀「衛署藥製字第06130號」。瓶標印刷號與每錠六項量相符。保留 `prior_printing_stop` 的舊判讀，限本證更正，不對其他證號自動補零。 |
| 衛署藥製字第022197號 [成分面](https://mcp.fda.gov.tw/insert/pdfcasefile/i_c20571f6-048e-49b5-8ce4-68395e0622d9?c=2)及[另一面](https://mcp.fda.gov.tw/insert/pdfcasefile/i_f703dd7d-d3bc-4aa8-a670-c770b34e187d?c=2) | 每公克七項與包裝相符，第二份未見證號，缺兩面同版證據，保留 `partial_page`。 |
| 衛署藥製字第040707號 [主成分與賦形劑](https://mcp.fda.gov.tw/insert/pdfcasefile/i_5b8030a4-a6c8-4fc9-b946-7a059af92f5e?c=2)及[成份](https://mcp.fda.gov.tw/insert/pdfcasefile/i_697599f3-59e0-4015-8c00-a8e8b01c7fbe?c=2) | 三份中兩份列 Glucuronic Acid 為賦形劑，一份列 100 mg 且未指定角色。適應症的診斷條件亦不同，保留 `role_conflict`。 |

[隨包資料](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214aa.json)依 `mixture_check.documents` 順序，以 `flavors` 或 `glucuronic_acid` 對照各份觀測。兩次取得的 40 個連結逐一比對 SHA-256，原件只留本機 `PHARMACY_VERIFY_LABEL_DIR`，檔名為 `multi-{first,again}-六位證號-序號.pdf`，序號從零開始。掃描件比對指紋並依定位複讀，可選取文字的文件再核對含量或角色。任一來源缺失、換版、單位或分組改變即停止套用。

[固定群組](architecture/audits/tw-profile-gaps-r4-v58.json)由 1,210 增至 1,212/1,402（86.31% → 86.45%），92 張缺漏、98 張含混，零退步。[486 例](architecture/audits/tw-profile-cases-r11-v58.json)中 482 例不變，006130、022197 更新，另增兩例。[完整度](architecture/audits/tw-20261214-completeness-r11-v58.json)仍為 incomplete。至少一項標的未定者 911 → 913 張，全部具有單一標的者仍為 299 張。本批更新隨包知識，上游快照、本機 r11、健保 r2 與交互作用研究未變。

### Shared panels

用 `{"query":"衛署藥製字第033026號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}` 重播賜通感冒液。與[速風中樂液](#multiple-inserts)不同，這批 TFDA 43 各證只有一種處方標示。查詢保留全部列及 `prior_printing_stop`，不產生 `variant_rows`。`mixture_check.box_flavors` 依包裝連結順序排列，不能拿來指定登記列的口味。`row_assignment` 維持 unknown。

- 賜通的[仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_1cce5281-18e6-4c22-ac44-9fcbdaf3e2a8?c=2)、[另一份掃描](https://mcp.fda.gov.tw/insert/pdfcasefile/i_97f67d1a-6290-48b3-b379-860da0494b37?c=2)、[草莓味](https://mcp.fda.gov.tw/insert/lablefiles/c66a35bd-4d1d-4ca3-8939-133e8a0f41ee_0?c=2)及[草莓橘子味](https://mcp.fda.gov.tw/insert/lablefiles/c66a35bd-4d1d-4ca3-8939-133e8a0f41ee_10?c=2)的有效成分欄可逐項比對。三個仿單連結有兩個不同檔案，另有八份包裝。每 mL 含 acetaminophen 10 mg、carbetapentane citrate 0.333 mg、chlorpheniramine maleate 0.083 mg、caffeine anhydrous 0.833 mg、dl-methylephedrine HCl 0.333 mg。兩種香料處方共用五項標示量。十列保留，每項只查一次交互作用。
- 換查衛署藥製字第052574號陽生風安寧感冒液。前兩個連結為[同一檔](https://mcp.fda.gov.tw/insert/pdfcasefile/i_72c0789e-3af7-4a81-b8e2-6f45ec8d7a04?c=2)，咖啡因數字只辨識到末尾 .2 mg。[第三份](https://mcp.fda.gov.tw/insert/pdfcasefile/i_8e0bdc08-c865-4e61-92c1-f121f0c18bcd?c=2)、[人蔘味](https://mcp.fda.gov.tw/insert/lablefiles/ba33f968-08c7-4cf6-a638-f8199fe2c42e_11?c=2)和[香檳味](https://mcp.fda.gov.tw/insert/lablefiles/ba33f968-08c7-4cf6-a638-f8199fe2c42e_17?c=2)都能讀到每 mL 1.2 mg。八列的 `registered_mg` 只表示登記值。保留 `unclear_strength`，不推論缺字、不同劑量或版本先後，不觸發交互作用查詢。待查完整原稿及適用日期。

TFDA 36、37 主成分略述與 43 逐列對照。以 39 的連結順序核對[隨包觀測](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214ab.json)。兩次擷取 25 個連結逐一比對指紋，本機檔案放在 `PHARMACY_VERIFY_LABEL_DIR`，檔名為 `shared-panel-{first,again}-六位證號-序號.pdf`，序號從零起。掃描件由 Agent 依定位轉錄，未獨立覆核。連結、列數、單位、印刷件指紋或登記版本不符時停止套用。

[固定群組](architecture/audits/tw-profile-gaps-r4-v59.json)由 1,212 增至 1,213/1,402（86.45% → 86.52%），92 張缺漏、97 張含混，零退步。[486 例](architecture/audits/tw-profile-cases-r11-v59.json)只有上述兩張變動。[完整度](architecture/audits/tw-20261214-completeness-r11-v59.json)仍為 incomplete。至少一項標的未定者 913 → 914 張，全部具有單一標的者仍為 299 張。上游快照、r11、健保 r2 與交互作用研究未變。

### Flavor coverage

用 `{"query":"衛署藥製字第048647號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}` 查穩治感速風感冒液。[仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_27d54a77-9e7a-4269-ae11-6e9bfc5b8793?c=2)與[掃描件](https://mcp.fda.gov.tw/insert/pdfcasefile/i_34470d40-88b9-4ad8-a99e-c77531810e24?c=2)逐項列出香檳、玉桂的賦形劑。[香檳味](https://mcp.fda.gov.tw/insert/lablefiles/f179c667-9154-4a87-b946-6b6749026f2c_6?c=2)及[玉桂味](https://mcp.fda.gov.tw/insert/lablefiles/f179c667-9154-4a87-b946-6b6749026f2c_13?c=2)等八份包裝與兩份仿單的標示一致。每 mL 為 acetaminophen 10 mg、potassium guaiacol sulfonate 3 mg、caffeine anhydrous 1.65 mg。查詢保留六列，只查三項共通成分。不可依成分列次序推算口味。

改查衛署藥製字第039977號「長安」賜痛安好液。[仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_04552c20-4b57-4569-9085-f82ca15baad4?c=2)只列香檳口味，[包裝](https://mcp.fda.gov.tw/insert/lablefiles/39fa19ac-7c84-46d1-b6da-bb5e5b1f2387_2?c=2)只見相同口味外觀。TFDA 36、37 的主成分略述及 43 都有四項各重複六次。這不能證明有六種口味，也不能把單份標示外推至全部登記列。保留 `single_flavor_only`，查核前不發出交互作用查詢。

[第 60 版觀測](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214ac.json)沿用[共通成分](#shared-panels)原件命名與兩次核對規則。12 個 TFDA 39 連結複取內容逐項相同。轉錄未獨立覆核，核准起訖未確認。以第 58 版四張 repeated_rows 為固定子群，兩張可查共通成分，兩張仍停查，四張的登記列歸屬均未知。

[固定群組](architecture/audits/tw-profile-gaps-r4-v60.json)由 1,213 增至 1,214/1,402（86.52% → 86.59%），92 張缺漏、96 張含混，零退步。[486 例](architecture/audits/tw-profile-cases-r11-v60.json)只有上述兩張變動。[完整度](architecture/audits/tw-20261214-completeness-r11-v60.json)仍為 incomplete。至少一項標的未定者 914 → 915 張，全部具有單一標的者仍為 299 張。上游快照、r11、健保 r2 與交互作用研究未變。

### Tannate

試查 `{"query":"衛署藥製字第019401號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}`。舊判讀見 `prior_product_check`，本批的定位、來源與觀測時間見 `mixture_check`。TFDA 36、37 的主成分略述、39 的仿單及包裝、43 的原始列與每公克標示逐項核對。Agent 轉錄未獨立覆核，核准版本起訖待查。

- [咳熱愛兒康顆粒](https://mcp.fda.gov.tw/insert/pdfcasefile/i_1db94b63-fbe8-4fd6-bba4-3343817a279e?c=2)的[一公克外袋](https://mcp.fda.gov.tw/insert/lablefiles/50fec160-0fb5-476a-8eb2-c17419edcc26_0?c=2)印 19401，仿單明列 019401。依同證連結、品名及四項含量核對，不把補零套到其他藥證。
- [頓風寧顆粒](https://mcp.fda.gov.tw/insert/pdfcasefile/i_fc9e7031-a9db-4ea7-ae78-731f27e6bd29?c=2)與[包裝](https://mcp.fda.gov.tw/insert/lablefiles/6111c06a-2f30-4960-a4ce-9e80d12fc4cb_1?c=2)列每公克，衛署藥製字第031051號登記每包 1 g。兩證每公克同列 acetaminophen 100 mg、diphenhydramine tannate 8 mg、hesperidin 4 mg、caffeine anhydrous 10 mg。只有 acetaminophen 與 caffeine 進入交互作用查詢。其餘兩項列入 `materials`，保留未評估。
- 衛署藥製字第055050號的[兩頁文件](https://mcp.fda.gov.tw/insert/pdfcasefile/i_9def98ac-28e6-4b44-969e-5eb81ee1a469?c=2)為賦形劑變更公文。[外盒樣稿](https://mcp.fda.gov.tw/insert/lablefiles/a38534d4-76ad-44f9-a29a-06742454084c_1?c=2)印 0055050 及 Hesperidine。登記為 055050 與 Hesperidin。保留 `excipient_letter`，查核定成分表、證號與原料規格。不能將賦形劑或包裝拼寫推定為有效成分變更。

[GSRS OPI52249ZG](https://gsrs.ncats.nih.gov/api/v1/substances/OPI52249ZG)第 14 版的[關聯](https://gsrs.ncats.nih.gov/api/v1/substances%2875616266-739f-4690-a618-39fde2bc6f99%29/relationships)列出活性部分 Diphenhydramine 8GTS82S83M。這是物質關係，不據以指派台灣產品 UNII、換算游離鹼量、推定生體可用率或代查母體交互作用。[GSRS E750O06Y6O](https://gsrs.ncats.nih.gov/api/v1/substances/E750O06Y6O)第 27 版只供 Hesperidin 名稱核對。

[PMID 21068346](https://pubmed.ncbi.nlm.nih.gov/21068346/) 為 NCT00983086 隨機交叉試驗。24 名 50 至 65 歲健康過重男性，三期各四週。相較安慰劑飲料，柳橙汁及添加 hesperidin 的對照飲料組四週後舒張壓較低，餐後血中 hesperetin 峰值時微血管反應改善，隔夜空腹測量差異未顯著。保留測量時點，不把飲料研究外推到感冒顆粒、兒童、交互作用或臨床替代性。

[第 61 版](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214ad.json)核對六份 TFDA PDF、三份 GSRS 回應及一篇 PubMed XML。每件複取兩次的指紋一致。原件置於 `PHARMACY_VERIFY_LABEL_DIR`，檔名加 `tannate-` 前綴。PDF 用 `{first,again}-六位證號-{0,1}.pdf`，0 是仿單欄、1 是包裝。物質用 `tannate.json`、`hesperidin.json`，關聯用 `relationships1.json`，文獻用 `study.xml`。複取檔在副檔名前用 2，關聯以 2 代 1。摘要指紋取各 AbstractText 內文依序用換行串接的 UTF-8。檢查舊停查檔案、列、劑型及來源版本，有變動即停。

依[第 60 版](architecture/audits/tw-profile-gaps-r4-v60.json)的 missing_codes 選出 26 張。此次重新取件三張，其他沿用既有紀錄。下列數字為本群組證號末六碼，完整字首見[逐證清單](architecture/audits/tw-profile-gaps-r4-v61.json)。

| 未解成分 | 藥證 | 待取得的證據 |
| --- | --- | --- |
| Hesperidin | 000141、000977、046051、055050、059659 | 依序核對增列項、原料拼寫、鹽型、核定處方、原料拼寫與濃度 |
| 甘草萃取物 | 011298、022716、031083、034861 | 同證清晰成分表與包裝，022716 的印章遮擋需另找原件 |
| 甘草萃取物 | 014467、034297、035790 | 計量基準與核准含量 |
| 甘草萃取物 | 003486、011879、012531、012743、034951、040072、058952 | 逐項查水合、立體化學、萃取物名稱與拼字 |
| 甘草萃取物 | 011170、032218、036457、037560、024438 | 依序查品名異動、缺列、成分衝突、口味及日夜分組 |

固定群組由 1,214 增至 1,216/1,402（86.59% → 86.73%），90 張缺漏、96 張含混，零退步。[486 例](architecture/audits/tw-profile-cases-r11-v61.json)僅三張變動。[完整度](architecture/audits/tw-20261214-completeness-r11-v61.json)仍為 incomplete。至少一項標的未定者 915 → 917 張，全部具有單一標的者仍為 299 張。本批更新隨包資料，r11、健保 r2 及 DDI 配對未變。

### Declarations

試查 `{"query":"衛署藥製字第041470號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}`。補給液的 `mixture_check.printed_mg_per_ml` 保存仿單 11 項名稱及每 mL 標示量。7 項有查詢詞，不代表有 7 個已證實的交互作用。三種萃取物及 L-lysine hydrochloride 僅查到材料，不換算純成分量。改查 `內衛藥製字第013446號` 可重播錯連，`formulation_stop` 為 `foreign_permit`，無交互作用查詢。

[TFDA 43](https://data.gov.tw/dataset/9121) 兩次匯出各有八列原藥材名稱 CNIDIUM RHIZOMA(CNIDII RHIZOMA)，列號與檔案 SHA-256 在 `rhizome_name_rows`。這支持名稱對照。每 mL 0.02 mg 的對應還須同證仿單、TFDA 36、37、39、43 及完整成分表一致。原藥材、不同萃取物代碼、流浸膏分開，無法從名稱判定植物種、製程或臨床可替代性。

| 藥證與原件 | 核對結果 | 需要補的證據 |
| --- | --- | --- |
| [內衛藥製字第013446號](https://mcp.fda.gov.tw/insert/pdfcasefile/i_c73b7629-dc49-439f-82b6-9215fce3cb1b?c=2)、[包裝](https://mcp.fda.gov.tw/insert/lablefiles/3c3466b8-7147-4887-82b8-12bc439dd4a6_0?c=2) | 銀粒保身丹顆粒登記每百粒六項，連結的仿單印衛署成製字第014756號「明通」保身單散，外盒也是散劑。 | 找內衛藥製字第013446號顆粒的核定仿單及包裝，禁止借用散劑。 |
| [內衛藥製字第015650號](https://mcp.fda.gov.tw/insert/pdfcasefile/i_0f415c96-a545-491c-ad01-8615991a8630?c=2)、[包裝](https://mcp.fda.gov.tw/insert/lablefiles/624d17f3-35de-4cb5-bd88-b12780d93cb4_2?c=2) | 每 100 mL 登記 CALCIUM 10 mg，仿單列 Calcium Pantothenate 10 mg，另列 Alcohol 7 gm。 | 核對泛酸鈣與元素鈣的登記基準及酒精角色。 |
| [衛署藥製字第003290號](https://mcp.fda.gov.tw/insert/pdfcasefile/i_768dd9fd-5aaf-411f-9bab-db0f5f90ff47?c=2)、[包裝](https://mcp.fda.gov.tw/insert/lablefiles/54adbabe-1a81-4d1f-b007-bb2512a74841_0?c=2) | 善補液每 mL 印 Pyridoxine HCl 0.01 mg、Lysine L-HCl 0.5 mg 與 Caffeine Hydrate 0.5 mg，登記均未明列該鹽或水合型。 | 取核定處方確認三項型態與計量基準，量杯無法佐證。 |
| [衛署藥製字第033974號](https://mcp.fda.gov.tw/insert/pdfcasefile/i_1330035c-5c51-43cb-98a3-c41b5b637438?c=2)、[包裝](https://mcp.fda.gov.tw/insert/lablefiles/eeed2677-b042-4997-a68f-e42bd3b0b559_1?c=2) | 每 mL 印 Angelical Radix Fluidextract 0.03 mL，登記 ANGELICA RADIX FLUIDEXTRACT。另僅印 Vitamin B6 0.01 mg。 | 取得正名與 B6 型態依據，流浸膏體積不可當作萃取物質量。 |
| [衛署藥製字第040970號](https://mcp.fda.gov.tw/insert/pdfcasefile/i_5d9a5ecb-0f39-49c9-ae73-27257620125a?c=2) | 每包 800 mg 生薑末印 33.33 mg，登記每克 41.67 mg。按登記值換算為 33.336 mg，無原始精度資料。 | 查原處方及取位規則，保留 d-Borneol 和 l-Menthol 的立體標示。 |
| [衛署藥製字第041392號](https://mcp.fda.gov.tw/insert/pdfcasefile/i_c91ffa8d-ccd8-4745-8889-bddf019f3d4c?c=2) | 登記每 100 mL 必需胺基酸及 B6 的數值欄空白，數字在描述欄。仿單每 mL 分別列 30 mg、0.05 mg，另列酒精 0.04 mL。 | 取胺基酸分項定量及 B6 型態，核對酒精角色，不回填空欄。 |
| [衛署藥製字第041470號](https://mcp.fda.gov.tw/insert/pdfcasefile/i_92b069ec-1fd5-43ae-b656-4b055e73e4f0?c=2)、[包裝](https://mcp.fda.gov.tw/insert/lablefiles/fb7a2595-76b9-43df-9bf6-3d0f3feb747c_0?c=2) | 補給液每 mL 十一項對應。TFDA 43 原藥材 9200024910 並列兩種拼法。本證萃取物保留 9200024911，仿單印 Cnidii Rhizoma Extract，不合併另碼 9200024950。外盒只核品名。 | 未見植物種、萃取倍率與游離離胺酸量。查規格及定量依據，勿推定單一標的或替代性。 |

[第 62 版紀錄](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214ae.json)附取件與複取時間、定位及指紋。12 個連結各取兩次。兩份文字仿單另比對證號或逐項定量。掃描件依人工可讀版面由 Agent 判讀，未獨立覆核。重驗時將 PDF 以 `panel62-{first,again}-證號末六碼-從零起文件序號.pdf`、兩份原始 TFDA 43 以 `panel62-完整SHA256.csv` 置於本機 PHARMACY_VERIFY_LABEL_DIR。變更內容需要另立版本，不提交原件。

[固定群組](architecture/audits/tw-profile-gaps-r4-v62.json)由 1,216 增至 1,217/1,402（86.73% → 86.80%）。缺漏 89、含混 96，零退步。[493 例](architecture/audits/tw-profile-cases-r11-v62.json)新增七例，原有 486 例未變。[完整度](architecture/audits/tw-20261214-completeness-r11-v62.json)仍未通過。已映射但缺單一標的由 917 增至 918，僅新增補給液。原有 299 張均具單一標的的計數不變。交互作用仍有 8 個終點缺證、6 組未解差異、7 組未連結 PMID。

### Printed columns

用同一張藥證請求日夜比較，保留 `comparison.status=insufficient_mapping`。兩側產品都附同一份 `column_evidence`，範圍是 `printed_columns_only`。讀取一次即可。原始 `timed_label` 保留兩欄與藥證差異，`selectable=false`。這三張不發送交互作用查詢。

```json
{"query":"衛署藥製字第055022號","sources":["tw-profile"],"context":{"portion":"day","compare_permit":"衛署藥製字第055022號","compare_portion":"night","interactor":"warfarin"}}
```

| 藥證與 TFDA 包裝 | 標示量基準 | 僅見於日欄 | 僅見於夜欄 | 為何停止 |
| --- | --- | --- | --- | --- |
| [衛署藥製字第055022號](https://mcp.fda.gov.tw/insert/lablefiles/38b21346-3cf7-432b-b2fc-de416e4f3201_6?c=2) | 每包 12.5 g | 無 | pheniramine maleate 15.4 mg | TFDA 43 每克無日夜標示，phenylephrine HCl 及 pheniramine maleate 的取位待查 |
| [衛署藥製字第057301號](https://mcp.fda.gov.tw/insert/lablefiles/07aaf8f8-21f7-4dcb-a55d-fc9c59fe97bf_1?c=2) | 每粒 | caffeine anhydrous 50 mg | chlorpheniramine maleate 2 mg | 每欄登記結晶抗壞血酸鈉 135 mg，標示抗壞血酸 120 mg，尚缺核准當量 |
| [衛署藥輸字第024438號](https://mcp.fda.gov.tw/insert/lablefiles/8949f6a7-0a68-4be2-9714-5655254c3349?c=2) | 每錠 | anhydrous caffeine 16.65 mg | 無 | 夜錠橫線及第二組登記空欄均不能當成零，另缺日夜列歸屬 |

`common_mg` 僅列兩欄同名同量，`day_only_mg`、`night_only_mg` 及 `different_mg` 分別保留單欄和同名異量。空集合代表沒有該類標示。不得合計兩欄或以品名猜測服用時段。

[GSRS NYW905655B](https://gsrs.ncats.nih.gov/api/v1/substances/NYW905655B) 第 39 版與 [S033EH8359](https://gsrs.ncats.nih.gov/api/v1/substances/S033EH8359) 第 43 版的 ACTIVE MOIETY 分別指向 pheniramine 134FM9ZZ6M、ascorbic acid PQ6CK8PD0R。這兩項只提供物質關係，不指定產品 UNII、純量或結晶型態。[PMID 10326962](https://pubmed.ncbi.nlm.nih.gov/10326962/) 以原代人類結膜上皮細胞觀察組織胺刺激。Pheniramine maleate 減弱磷脂醯肌醇周轉與 IL-6、IL-8 分泌。三藥 H1 結合親和力相近，功能效力仍有差異。不可用此體外結果比較口服感冒藥療效。PubMed Search MCP 以 pheniramine、H1、binding 或 receptor 檢索後取得摘要，綜述 PMID 22918191 未計為原始研究。

[第 63 版來源](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214af.json)含六個仿單及九個包裝連結，每個取兩次。熱龍 HTML 比對 1.1 與適應症指紋，包裝 PDF 兩份完整雜湊各自固定，僅修改時間和檔案識別碼有差異。其他 13 份逐位元相同。掃描件由 Agent 目視核對，未獨立覆核。離線驗收在 PHARMACY_VERIFY_LABEL_DIR 讀 `columns-{first,again}-證號末六碼-文件序號.{pdf,html}`，序號從零起。GSRS 用 `columns-{first,again}-UNII.json` 與 `-rel.json`，摘要用 `columns-details-0.json`。不提交原件。

[493 例](architecture/audits/tw-profile-cases-r11-v63.json)只有上述三例更新。[固定群組](architecture/audits/tw-profile-gaps-r4-v63.json)仍為 1,217/1,402，89 張缺漏、96 張含混。[完整度](architecture/audits/tw-20261214-completeness-r11-v63.json)未通過。第 62 版與第 63 版的工作清單相同，沒有把分欄或物質身分當成藥證已解。

### Material names

[第 63 版名稱線索](architecture/audits/tw-material-names-r11-v63.json)由 185 張未解藥證中的 125 個缺碼出發。這份清單保留該版的固定範圍。2026-12-14 14:08 UTC 複取 [TFDA 36](https://data.gov.tw/dataset/9122) 和 [43](https://data.gov.tw/dataset/9121)，與 r11 的指紋相同。輸入藥證、原始匯出檔及新輸出路徑，可重建逐碼清單。

```bash
uv run --locked python scripts/tw_material_names.py \
  docs/architecture/audits/tw-profile-gaps-r4-v63.json .cache/tw/r11.db \
  .cache/p39/verified/tfda-36.csv .cache/p39/verified/tfda-43.csv .cache/material-names.json
uv run --locked python -c 'import sys; sys.path.insert(0,"scripts"); import tw_gap_history as h; from pathlib import Path; assert Path(".cache/material-names.json").read_bytes()==h.read_report(h.AUDITS,"tw-material-names-r11-v63.json")'
```

以完整藥證號聯結原料藥紀錄。36 檔按製程重複時，品名、主成分、類別與註銷資訊須一致，保留所有列號。43 檔必須只有一列，且成分名須與 36 主成分完全相同。列號從標頭下第一列起算。複方、重複列、空名和衝突另列於 `withheld`。檔案指紋或行數與本機圖譜不合會中止。

295 筆合格紀錄涵蓋 45 碼。按英文品名和成分名配對計數，12 碼只有一組、33 碼多組，另 80 碼無合格紀錄。前兩類均須進一步核對同證仿單、原料身分和計量基準。無合格紀錄時查核定處方或原廠規格。例如 8810181700 的 BIOTAMINE 無合格紀錄，不與其他藥證的 BIOTAMIN 合併。歷史註銷只描述該原料藥證狀態，不能判定成品停售或原料供應關係。

### Caspin

試查 `{"query":"衛署藥製字第051525號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}`。在 `prior_product_check` 保留先前的 `salt_spelling`。查詢 `mixture_check.material_records` 可追溯名稱，查 `materials` 可讀取標示量與適用範圍。

1. [同證仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_37a63f84-2a18-423e-9192-0a4d7808f86c?c=2)第 1 頁每膠囊 salicylamide 300 mg、acetaminophen 180 mg、caffeine anhydrous 25 mg、Promethazine Methylendisalicylate 13.5 mg。四項與登記相符。兩次取件均與上次指紋相同。
2. [同碼 0400003330](architecture/audits/tw-material-names-r11-v63.json) 的內衛藥輸字第006205號和衛署藥輸字第013829號各只登記一項成分。TFDA 36 第 60552、39266 列的英文品名均為 METHYLENEDISALICYLATE 形式，主成分均為 METHYLENDISALICYLATE 形式。r11 的 TFDA 43 第 102753、14537 列再次確認代碼與主成分。兩證分別於 1985-08-27、2013-12-05 註銷。這些日期只屬原料藥證。
3. [GSRS 75S19OE56R](https://gsrs.ncats.nih.gov/api/v1/substances/75S19OE56R) 第 11 版與[活性部分關係](https://gsrs.ncats.nih.gov/api/v1/substances%28cbf68b83-6df8-4930-b12c-1e95934fa592%29/relationships)支持 Promethazine FF28EJQ494。僅限此證所列鹽名。無供應商對應、產品 UNII、游離鹼量或臨床替代性證據。只有前三項進入交互作用查詢。缺少此鹽的交互作用查詢不能解讀為安全。

[第 64 版來源](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214ag.json)固定四項含量、兩份原料藥證、GSRS 及仿單指紋。保留原始拼法，未全域新增別名。離線驗收在 PHARMACY_VERIFY_LABEL_DIR 讀取 `historical-refresh-{36,43}.csv`、`historical-{first,again}-051525-0.pdf`、`historical-{first,again}-{salt,rel}.json`。原件僅存本機。

[固定群組](architecture/audits/tw-profile-gaps-r4-v64.json)從 1,217 增至 1,218/1,402（86.80% → 86.88%），缺漏 88、含混 96、零退步。[493 例](architecture/audits/tw-profile-cases-r11-v64.json)只有感平變動。[完整度](architecture/audits/tw-20261214-completeness-r11-v64.json)仍未通過，缺單一標的從 918 增到 919，新增感平一張。8 個研究終點、6 組差異、7 組未連 PMID 維持未解。

### Citrate

藥名的括註是否為通用別名、特定藥證標示了什麼、能否查整張處方，三個問題分開回答。先看 [TFDA 同碼原料藥證](architecture/audits/tw-material-names-r11-v63.json)的 4800003310。內衛藥輸字第006358號與衛署藥輸字第018347號分別在 1985、2005 年註銷。英文品名為 ASVERIN (TIPEPIDINE CITRATE) 和 TIPEPIDINE CITRATE，兩證均只列 TIPEPIDINE CITRATE (ASTRAZAN) 一項。[GSRS 第 8 版](https://gsrs.ncats.nih.gov/api/v1/substances/IPZ5GQ4MX4)與關係資料支持鹽名及活性部分 TIPEPIDINE 2260ZP67IT。這只能佐證登記名。未確認通用別名、供應、水合狀態、純量或臨床替代性。

- `{"query":"衛署藥輸字第024045號","sources":["tw-profile"]}` 查熱龍綜合感冒膠囊。仿單 1.1 與兩份外盒共三個成分表相符，dl-Methylephedrine Hydrochloride 與 Tipepidine Citrate 各 6.67 mg/粒。保留 `prior_product_review.stop=alias` 和 `alias_check`。七項成分均可定位。此鹽只記入 `materials`，不產生該鹽交互作用查詢，不移用 hibenzate 研究。其餘六項可延伸查詢，未查到的項目不可解讀為安全。
- `{"query":"衛署藥製字第036501號","sources":["tw-profile"]}` 查天仙感冒液。[仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_711df308-38fa-474b-818e-6c31460e01ab?c=2)和包裝均列 Tipepidine Citrate 1 mg/mL。另列 Potassium Guaiacol Sulfate 4 mg/mL，與登記 POTASSIUM GUAIACOLSULFONATE 名稱有別。保留 `page_stop` 與 `ingredient_name_conflict`。即使數值相同也須另查原料規格或核准更正，整方不產生交互作用查詢。

[第 65 版來源](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214ah.json)在 `citrate_check` 分證保存兩次取件的網址、時間與指紋。藥證、成分、外盒版本、先前判讀任一不合即不套用。PHARMACY_VERIFY_LABEL_DIR 沿用 historical-refresh-{36,43}.csv，另存 citrate-{first,again}- 後接 salt.json、rel.json、024045-0.html、024045-{1,2}.pdf、036501-{0,1}.pdf。逐份驗原件雜湊，再比仿單段落或 PDF 內容。圖像轉錄未經獨立覆核。

[固定群組](architecture/audits/tw-profile-gaps-r4-v65.json)增加熱龍，1,218 → 1,219/1,402（86.88% → 86.95%）。缺漏 87、含混 96、零退步。[493 例](architecture/audits/tw-profile-cases-r11-v65.json)僅兩例改變。[完整度](architecture/audits/tw-20261214-completeness-r11-v65.json)仍未通過。缺單一標的由 919 增至 920，僅新增熱龍。8 個研究終點、6 組差異、7 組未連 PMID 維持未解。

### Printed spelling

[第 66 版](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214ai.json)逐證保留登記、仿單、包裝與可取得的歷史版本。用 `{"query":"衛署藥製字第052586號","sources":["tw-profile"]}` 查龍杏維生素綜合感冒膠囊。讀取 `spelling_check` 的原文、每粒毫克數、來源定位與限制，並保留 `prior_page_stop`。所有圖像均為 Agent 轉錄，未獨立覆核。

[電子仿單](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第052586號) 1.1 寫 Thiamine HC1。[同證包裝](https://mcp.fda.gov.tw/insert/lablefiles/a486f142-4c82-432b-902e-4e7f862be97f_1?c=2)第 1 頁內包裝和紙本仿單、第 2 頁外盒均列 Thiamine HCl 8 mg/粒，與 TFDA 43 的 8810191010 相符。另查[歷史原件](https://mcp.fda.gov.tw/insert/pdfcasefile/i_8279e38b-a298-42b2-8cb5-a0867c321f33)與[廠商自行上傳版](https://mcp.fda.gov.tw/insert/pdfcasefile/i_68c5841f-1239-42a1-bfd2-662073773e08)，兩份亦列 HCl。八項成分、劑型與含量均核對相符，僅此證可延伸查詢。保留 HC1 原文，不建立通用別名。用途未核對，不能推論核准勘誤、生效日期、等效性或臨床安全。

| 未解證號 | 查到的差異與下一步 |
|---|---|
| 005127、015469 | 包裝仍同仿單寫 Metylephedrine、Eethoxybenzamide。005127 另有品名冠字差異。查同證更正和品名版本。 |
| 013908 | 兩個歷史檔案內容相同，三個包裝連結也只有兩份不同原件。印刷仍為 Methylephedring。查核准名稱。 |
| 017127、031494 | 包裝有 HCl、Caffeine，但歷史仿單沿用 HC1、Caffeiene。須查核准勘誤。 |
| 018361 | 標籤印 Anhydrous，仿單印 Aanhydrous。缺可支持登記名的核准仿單或更正。 |

將原件保存在 PHARMACY_VERIFY_LABEL_DIR。檔名採 spelling-{first,again}-證號六碼-序號，0 為仿單（.html 或 .pdf），1 起為包裝（.pdf），h0 起為歷史 PDF，prev.html 為前版電子仿單。每筆連結取件兩次。離線擷取清單可執行

```sh
uv run --locked python scripts/tw_insert_history.py 衛署藥製字第052586號   "$PHARMACY_VERIFY_LABEL_DIR/spelling-first-052586-0.html"   "$PHARMACY_VERIFY_LABEL_DIR/spelling-again-052586-0.html"
```

只有同證歷史視窗的兩次清單一致才列出。保留原始檔名、順序與廠商上傳註記，檔名日期不作生效日。重播時核對每份原件指紋、HTML 成分段落、PDF 兩次取件及登記列。證號、來源或版本不符即停止。

[固定群組](architecture/audits/tw-profile-gaps-r4-v66.json)由 1,219 增至 1,220/1,402（86.95% → 87.02%），缺漏 87、含混 95，零退步。[493 例](architecture/audits/tw-profile-cases-r11-v66.json)僅以上七例變動。[完整度](architecture/audits/tw-20261214-completeness-r11-v66.json)仍未通過。缺單一標的 920 → 921，僅新增龍杏。8 個研究終點、6 組差異、7 組未連 PMID 維持未解。

### History inventory

[第 66 版未解清單的來源盤點](architecture/audits/tw-history-inventory-r11-v66.json)固定 182/1,402 張。r4 與 r11 逐證比對 TFDA 39 與 43，037926、040072 僅成分換序，重複次數相同。內衛與衛署的 000977 分別保留，只有後者有電子仿單。26 張沒有 39 關聯，4 張未列仿單，97 張僅有 PDF，均須另追核准或變更紀錄。

55 張從當期電子仿單比對兩次完整證號及歷史清單。109 個歷史連結中，20 筆電子版兩次成分段落一致，89 筆 PDF 兩次位元相同。013908、015280、055986 各重複一份，同證去重後剩 86 份 PDF。25 個連結標示廠商自行上傳。檔名日期不代表生效日，穩定取件未驗證 PDF 內文或核准狀態。022117 首次未見可驗證證號，清單只記錄重取成功的兩次。017299 舊電子版仍列 dI 和 HCI，舊 PDF 列 dl 和 HCl。036594 歷史 PDF 文字層仍列 HCI。兩張均待查原核准更正。

```sh
uv run python scripts/tw_history_inventory.py .cache/tw/r4.db .cache/tw/r11.db .cache/history .cache/history.json --fetch
uv run python scripts/tw_history_inventory.py .cache/tw/r4.db .cache/tw/r11.db .cache/history .cache/replay.json
```

新觀測需新目錄。`--fetch` 僅補缺件。首份和複取以 first、again 命名，依原檔修改時間記錄觀測順序。例為 `first-042079-0.html`、`again-042079-h2.pdf`，歷史序號從零起算。保留原時間即可離線重播。變更連結或錯證不得沿用舊文件。歷史盤點留在 Git，執行期與發布套件不依賴這份清單。

### Capsule variants

以 `{"query":"衛署藥製字第042079號","sources":["tw-profile"]}` 查[力克感膠囊](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第042079號)。讀取 `capsule_variants.mg_by_code` 的每粒毫克數，`variant_rows` 留存兩組各六列。第二組標記「衛署藥製026824號膠囊殼」，原始處方標示仍缺基準。`prior_package_review` 及 `prior_package_stop` 留存先前停止原因。不可把 12 列相加或填補原始欄位。

[第 67 版來源](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214aj.json)含兩次取件的九個連結。當期與兩版電子仿單第 1.1 節、第 1.2 節分開核對。廣、豐兩份紙本分列不同殼材，均明載每粒 acetaminophen 100 mg、ethenzamide 83.33 mg、codeine phosphate 3 mg、chlorpheniramine maleate 1.25 mg、DL-methylephedrine HCl 6.67 mg 及 caffeine anhydrous 20 mg。兩份外盒和鋁箔與原核對檔案一致。[026824](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第026824號)的 101.98 mg 明膠為空膠囊資料，不能當成力克感實際用量或推論現用供應商。核對範圍僅及共用有效成分，未獨立覆核。

重建時按各份文件的 document_sha256 和 repeat_sha256，以 capsule- 加指紋及 .html 或 .pdf 存在 PHARMACY_VERIFY_LABEL_DIR。暫存驗收核對兩次取件、完整證號、電子段落、歷史連結和紙本六項定量。登記、劑型、殼材註記、版本或重複次數變動即停止。027096 舊仿單標題是膠囊但成分欄印「每錠含」，待查品名與核准更正。034818 和 058634 舊版仍未釐清每粒或每錠基準，維持停止。

[固定群組](architecture/audits/tw-profile-gaps-r4-v67.json)由 1,220 增至 1,221/1,402（87.02% → 87.09%），缺漏 87、含混 94，零退步。[493 例](architecture/audits/tw-profile-cases-r11-v67.json)僅力克感變動。[完整度](architecture/audits/tw-20261214-completeness-r11-v67.json)仍未通過。缺單一標的 921 → 922，僅新增力克感。8 個研究終點、6 組差異、7 組未連 PMID 維持未解。

### Granule materials

用 `{"query":"衛署藥製字第038624號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}` 查[明通治傷風顆粒](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第038624號)。`mixture_check.label_mg` 以每公克為基準。四項查詢為 acetaminophen、caffeine、chlorpheniramine、noscapine。仿單標示 noscapine hydrochloride 5 mg，未換算為游離鹼。八項藥材保留在 `materials`，`ddi_status=not_assessed`，無法據以判斷整個產品的交互作用。

[第 68 版來源](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214ak.json)綁定 r4 與 r11 每列原文、品名、劑型、連結與完整主成分表。兩次重取與先前電子仿單的可見文字及第 1.1 節相符。紙本歷史仿單和包裝按成分核對。桂枝浸膏在同證主成分表的 5610000106 列保留 EXTARCT 及描述 CINNAMONI，第 1.1 節、歷史仿單與包裝均列 Cinnamomi Ramulus Extract 1.5 mg。甘草部位以標示為限。核對只及本品原料，尚未獨立覆核，不建立通用別名。

重播時按文件指紋以 granule- 加 SHA-256、.html 或 .pdf 存至 PHARMACY_VERIFY_LABEL_DIR。保留 prior_sha256、recheck_sha256 及 documents 的當期三次電子擷取，另含五份包裝及 attachments 的一份歷史仿單。暫存驗收核對主成分碼序列、定量、完整文字與歷史連結。錯證、異文變更、重複列、缺列或版本不符時停止，不能依相似名稱自動通過。

[固定群組](architecture/audits/tw-profile-gaps-r4-v68.json)由 1,221 增至 1,222/1,402（87.09% → 87.16%），缺漏 86、含混 94，零退步。[494 例](architecture/audits/tw-profile-cases-r11-v68.json)新增本例，原 493 例不變。[本次重取](architecture/audits/tw-20261214-selection-v68.json)十份 TFDA 及健保檔案皆與 r11、r2 來源相同，不變更快照日期。[完整度](architecture/audits/tw-20261214-completeness-r11-v68.json)仍未通過。缺單一標的 922 → 923，8 個研究終點、6 組差異、7 組未連 PMID 維持未解。

### Permit imprints

以 `{"query":"衛署藥製字第037172號","sources":["tw-profile"],"context":{"interactor":"ciprofloxacin"}}` 查國安愛爾感冒液。[仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_5c252e2e-3fa2-47fe-b9c4-2b25151435d9?c=2)第一頁逆時針轉 90°，左欄貯存下方有完整證號。[背標](https://mcp.fda.gov.tw/insert/lablefiles/165516a4-af53-4ebc-aaa8-33ca7e1b6102_1?c=2)亦有同證號。兩件與登記核對廠名及每毫升五項標示量。`permit_imprint.printed_names` 和 `printed_mg` 依成分碼配對。咖啡因為無水型 0.42 mg/mL，查詢成分層交互作用不代表本劑量的作用強度。舊判讀存於 `prior_page_stop`。

換成衛署藥製字第031698號查滅那通糖漿。仿單和包裝連結是同一張貼表，120 ml 標籤有印刷證號，手寫欄仍不清。保留 `formulation_stop=unclear_permit`。`permit_imprint.stop=manufacturer_conflict` 顯示印刷明仁與登記健康的差異。未取得變更核准文件前不推斷更名、承接、停售或適用版本，不產生機制及交互作用查詢。

[第 69 版資料](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214al.json)保留兩次觀測、位置與先前判讀的指紋。Agent 逐欄轉錄，未獨立覆核。在 PHARMACY_VERIFY_LABEL_DIR 存放 imprint-{first,again}-證號六碼-{0,1}.pdf，0 仿單、1 包裝。r4 未投影製造商，另存兩版 TFDA 37 原始 ZIP 為 imprint-指紋.zip，按 manufacturer_rows 指定的 CSV 紀錄序號（含表頭）核對。暫存驗收核對來源位元組、品名、廠名及劑型，不能自動驗證圖片文字。任一輸入變更需重新核對。

[固定群組](architecture/audits/tw-profile-gaps-r4-v69.json)由 1,222 增至 1,223/1,402（87.16% → 87.23%），缺漏 86、含混 93，零退步。[494 例](architecture/audits/tw-profile-cases-r11-v69.json)只有上述兩例變更。沿用[最近核對的來源](architecture/audits/tw-20261214-selection-v68.json) r11 與健保 r2。[完整度](architecture/audits/tw-20261214-completeness-r11-v69.json)仍未通過。缺單一標的 923 → 924，新增的是 037172，8 個研究終點、6 組差異、7 組未連 PMID 仍未解。

### Maleate names

用 `{"query":"衛署藥製字第031056號","sources":["tw-profile"],"context":{"interactor":"ciprofloxacin"}}` 查永信風咳液。`maleate_check` 以登記碼對照標示量及原文，保留先前的 `prior_page_stop`。有包裝覆查時可再讀 `prior_package_review`。這些舊判讀用於追溯，現行停止原因見 `formulation_stop`。

[GSRS V1Q0O9OJ9Z](https://gsrs.ncats.nih.gov/api/v1/substances/V1Q0O9OJ9Z) 第 41 版明列 RACEMIC。[PubChem 5281068](https://pubchem.ncbi.nlm.nih.gov/compound/5281068) 同列該 UNII 與 dl-Chlorpheniramine maleate。[GSRS B10YD955QW](https://gsrs.ncats.nih.gov/api/v1/substances/B10YD955QW) 第 29 版列 ABSOLUTE、正旋，對應 [PubChem 5281070](https://pubchem.ncbi.nlm.nih.gov/compound/5281070) 的 dexchlorpheniramine maleate，排除於這次對照。只核對登記與印刷鹽名，不指派台灣產品 UNII，不證明批次純度、等效性或可替代性。

| 藥證與同證仿單 | 登記碼 | 印刷鹽名與標示量 | 結果 |
|---|---|---|---|
| [031056 永信風咳液](https://mcp.fda.gov.tw/insert/pdfcasefile/i_4ddec808-679f-439f-b699-665ee9b6c7ed?c=2) | 0400000810 | dl-Chlorpheniramine Maleate 每毫升 0.083 mg | 六項映射 |
| [042436 派感膠囊](https://mcp.fda.gov.tw/insert/pdfcasefile/i_9df0f8a4-ffc6-4f64-84d0-9226eb1b84e4?c=2) | 0400000813 | Chlorpheniramine maleate 每粒 2 mg | 五項映射 |
| [043792 咳精散](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第043792號) | 0400000810 | dl-chlorpheniramine maleate 每克 2 mg | 五項映射 |
| [011879 陽生感冒液](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第011879號) | 0400000813 | Chlorpheniramine Maleate 每毫升 0.12 mg | 甘草萃取物另註 (PURE)，停止整證推論 |

[第 70 版資料](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214am.json)含兩次取件與來源位置。Agent 轉錄，未獨立覆核。PHARMACY_VERIFY_LABEL_DIR 存放 stereo-{first,again}-識別碼.json（兩個 UNII 與兩個 CID）及 stereo-{first,again}-證號六碼-序號，0 為仿單 .pdf 或 .html，其餘為包裝 .pdf。兩份前版電子檔使用 stereo-prev-證號六碼-0.html。驗收比對各原始指紋、電子 1.1 與既有 panel 檔。043792 第一份包裝僅在核對原始指紋後排除 ModDate 及第二個文件 ID 比對。011879 兩次包裝指紋不同，保留版本疑問。異構物、名稱、含量、列數、計量基準或版本異動須重查。

[固定群組](architecture/audits/tw-profile-gaps-r4-v70.json)由 1,223 增至 1,226/1,402（87.23% → 87.45%），缺漏 86、含混 90，零退步。[494 例](architecture/audits/tw-profile-cases-r11-v70.json)只有表列四例變更。[重取紀錄](architecture/audits/tw-20261214-selection-v70.json)十份 TFDA 及健保檔案指紋未變，沿用 r11 與 r2。[完整度](architecture/audits/tw-20261214-completeness-r11-v70.json)仍未通過。新增三證均缺至少一項單一標的，合計 927 張。8 個研究終點、6 組差異、7 組未連 PMID 仍未解。歷史取件與重播報告保留在 Git，發布包沿用現行紀錄與可還原的缺口索引。

### Cross-checked imprints

查 `{"query":"衛署藥製字第017425號","sources":["tw-profile"],"context":{"interactor":"ciprofloxacin"}}`。上讚感冒液[仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_51ab0c22-3b72-41db-b7be-fce47abd27d4?c=2)印「衛屬」，[外盒](https://mcp.fda.gov.tw/insert/lablefiles/f7efa561-fa2c-4729-b6ba-905758937a13_0?c=2)下方 100 ml 展開圖右欄印「衛署藥製字第17425號」。兩份均標「新誠」上讚感冒液及仙台，六項每毫升含量均與 TFDA 43 吻合。保留原判讀 prior_page_stop。只對這張藥證查成分交互作用，不能改寫其他證號或由成分研究推定整瓶效應。

改查 `內衛藥製字第009495號`。免風寧液[三能版](https://mcp.fda.gov.tw/insert/pdfcasefile/i_02a725a6-077b-4736-917c-e7b28cc6397a?c=2)的組成份混列十四項。[詠大版](https://mcp.fda.gov.tw/insert/pdfcasefile/i_797d53a8-c3a7-46e1-8111-841c80e3c940?c=2)及[包裝](https://mcp.fda.gov.tw/insert/lablefiles/f9c7b849-9ff8-4958-9d72-a1390463795d_0?c=2)分列每 30 毫升六項有效成分及八項賦形劑。兩份仿單的六項含量相同。仍缺變更核定文件及適用時期，無法反推三能版的分類或兩廠沿革。保留 formulation_stop 的 active_boundary 及 permit_imprint.stop 的 manufacturer_conflict，整證不送交互作用查詢。

[第 71 版](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214an.json)的 permit_imprint 分開記錄登記鍵 printed_permit、仿單 insert_permits、包裝 label_permit 與逐份廠名。文件順序依 TFDA 39，先仿單再包裝，順序不表示生效日期。Agent 轉錄，未獨立覆核。PHARMACY_VERIFY_LABEL_DIR 以 imprint-{first,again}-六碼-零起序號.pdf 及 imprint-匯出指紋.zip 重驗七份文件各兩次、兩批 TFDA 37 原列。任一廠名、連結、計量、原始列或來源版本變更即須重查。

[固定群組](architecture/audits/tw-profile-gaps-r4-v71.json)由 1,226 增至 1,227/1,402（87.45% → 87.52%），缺漏 86、含混 89，零退步。[494 例](architecture/audits/tw-profile-cases-r11-v71.json)僅上述兩例變更。沿用[上游重取紀錄](architecture/audits/tw-20261214-selection-v70.json)及 r11、健保 r2。[完整度](architecture/audits/tw-20261214-completeness-r11-v71.json)仍未達標。新映射的 017425 也缺至少一項單一標的，合計 928 張。研究終點缺口 8、未解差異 6、未連 PMID 的配對 7。

### Prescription tables

**「頁面標日錠，為何表裡還有夜錠成分？」** 查[衛署藥製字第048683號](https://mcp.fda.gov.tw/im_detail_1/衛署藥製字第048683號)。電子頁「詳細處方成分」只有一個處方標示，寫 Each Day caplet contains。TFDA 43 卻有日錠三列、夜錠四列。第七筆 Diphenhydramine HCl 只對應夜錠第 91723 列。另六筆分三對，每對都能對到日、夜兩列。直接把表頭套用全表會把夜錠的成分帶入日錠。先查整證，再按使用者指定的錠別重查。

```jsonl
{"query":"衛署藥製字第048683號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第022117號","interactor":"warfarin"}}
{"query":"衛署藥製字第048683號","sources":["tw-profile"],"context":{"portion":"day"}}
{"query":"衛署藥製字第048683號","sources":["tw-profile"],"context":{"portion":"night"}}
```

第 94 版的 `prescription_table` 只在整證仍停止時提供。displayed_heading 是網頁唯一的表頭，空字串保留空白。registry_rows_by_mark 依登記處方標示保留全部列號。registry_candidates_by_display_row 依網頁順序列出每一筆可能對應的所有 TFDA 43 列號，可在 components 依 row 讀回原欄位。不可依序配對、加總或推定共用處方。指定日夜的解析仍須依既有分組證據。

- [022117](https://mcp.fda.gov.tw/im_detail_1/衛署藥製字第022117號) 的表頭只列白色。三筆均對到白色、粉紅色、黃色第 18830 至 18832 列。保留製備量差異，不推定為三倍含量。
- [047884](https://mcp.fda.gov.tw/im_detail_1/衛署藥製字第047884號) 的表頭含另一張膠囊藥證，網頁四筆順序與登記不同。不可用單一表頭選定膠囊殼或供應商。
- [029862](https://mcp.fda.gov.tw/im_detail_1/衛署藥製字第029862號) 在 TFDA 43 第 66685 列及網頁均缺少單位。仿單正文每 mL 2.49 mg 的記載仍與登記分開，未用來補值。

[固定 49 張電子仿單](architecture/audits/tw-20261214-tables-r12-v94.json)沿用第 90、91 版兩次觀測，逐證加入一份電子詳情頁。三份同站觀測不能算成三個獨立來源。先核對完整證號、表格結構及主成分欄，再逐列保留重複次數，比對 TFDA 43 的代碼、名稱、含量、含量描述、含量單位。電子頁對應的欄名依序為成分代碼、成分名稱、含量描述、含量、單位。中間兩個欄名次序不同，只作位置比對。只去除首尾空白，未修補拼字、數值或單位。保留整段原始指紋。任何快照指紋、列值、重複次數不符或來源截斷均停止沿用。

[隨包紀錄](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214bk.json)新增 49 份表格共 343 列的對照。14 張登記有多種標示，11 張有非唯一對應，共 102 列。兩張有空白登記含量，另兩張有空白登記單位。[固定 1,402 張](architecture/audits/tw-profile-gaps-r4-v94.json)與第 93 版同為 1,231 完整、85 缺漏、86 含混，無退步。[完整度門檻](architecture/audits/tw-20261214-completeness-r12-v94.json)未通過。[目標差異](architecture/audits/tw-20261214-target-diff-r12-v94.json)、[端點](architecture/audits/tw-20261214-endpoints-r12-v94.json)、[探針](architecture/audits/tw-20261214-probes-r12-v94.json)分開計算。

[495 例差異](architecture/audits/tw-20261214-cases-delta-r12-v94.json)只在 49 例新增對照摘要，446 例未變。還原前版後更新 profile_sha256，依各 index 從零起插入 prescription_table_sha256，值為 sha256，使用 UTF-8、兩格縮排和末尾換行核對 replay_sha256。原件只存本機，沿用 precautions-first-完整證號.html 與 precautions-again-完整證號.html，新增 detail-完整證號.html。無原件時省略 --captures，僅重播隨包與本機資料庫。用 r4.db 或 r12.db 重播，兩者摘要相同。

```sh
d=docs/architecture/audits
uv run --locked python scripts/tw_prescription_tables.py .cache/tw/r12.db --captures "$PHARMACY_VERIFY_LABEL_DIR"
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r12.db .cache/cases94.json
uv run --locked python scripts/tw_endpoint_replay.py .cache/tw/r12.db .cache/p92/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v94.json" .cache/endpoints94.json
uv run --locked python scripts/tw_probe_replay.py .cache/tw/r12.db .cache/p92/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v94.json" .cache/probes94.json
uv run --locked python scripts/tw_target_diff.py .cache/tw/r12.db .cache/p92/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v93.json" "$d/tw-profile-gaps-r4-v94.json" .cache/diff94.json --through 20261214bj 20261214bk
```

### Flavor evidence

[證據包 2026.12.14.93](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214bj.json)讓 agent 回答「哪一份文件這樣寫？哪些版本仍待確認？」。沿用 23:07–23:10 UTC 核實的 TFDA r12 與健保 r2。查詢不必連線，原始仿單與外盒不隨包發布。

```jsonl
{"query":"衛署藥製字第036594號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第051595號","interactor":"warfarin"}}
{"query":"衛署藥製字第039977號","sources":["tw-profile"]}
```

讀取各產品的 `flavor_evidence`。在 documents 依 role、locator、url 及 observations 追查文件。tfda39_position 從 1 起算，僅指該證在 TFDA 39 的外盒連結順序。comparison 只比較選定賦形劑。未提供足夠欄位時不得宣稱成分不存在。draft 為 null 表示沒有判讀稿次。registry_rows_by_mark 依 TFDA 43 原始處方標示分組，每個內層陣列保存屬性完全相同的所有來源列號。不可由列數判斷口味數、相加或平均劑量。

| 衛署藥製字 | 可重播的觀察 | 仍需確認 |
|---|---|---|
| 028219 | 橘子膠囊外盒與仿單品名一致，仿單包裝規格卻以「錠」計 | 六種處方標示中兩種截斷，查完整標示和規格勘誤 |
| 028469 | 文件標薑口味，登記只有首組列每 mL | NO.2 至 NO.4 的基準與各組口味 |
| 037560 | 香檳口味仿單每 mL 列甘草萃取物 6 mg | 尚缺五種口味對照與萃取物規格 |
| 039977 | 同一標示下四個陣列各有六列，仿單與包裝只見香檳 | 須取得原始處方分組鍵 |
| 051595 | 外盒列藍莓果香。box_amounts 核對每克 100、1.66、6.67 mg 乘以 5 g 等於每包 500、8.30、33.35 mg，順序為 acetaminophen、phenylephrine hydrochloride、ascorbic acid (coated) | 仿單標 1st Draft，列 Menthol 與 Blackcurrant 香料。不可指定為藍莓或藍莓薄荷任一登記版本 |
| 036594 | [第 3 與第 4 個外盒連結](#flavor-labels)同標柑橘，選定賦形劑一符一衝突 | 仿單 HCI 拼字及各樣稿適用版本均未解 |

共 22 個連結、51 次觀測，包含第 92 版已核對的 12 個連結。重取相同內容不增加獨立證據。離線覆驗時依 observations.sha256 將原件放到 PHARMACY_VERIFY_LABEL_DIR 下，命名為 `flavor-<sha256>.<format>`。HTML 須保留原始回應。驗證器比對指紋、歷史連結和可讀取的文字，圖像欄位是未獨立覆核的人工可讀轉錄。r4 或 r12 的 TFDA 36、37、39、43 來源與列內容或原停止條件改變時，不沿用舊判讀。六例都保留原 mapping、formulation_stop 和空白的產品機制與交互作用查詢。

[固定 1,402 張](architecture/audits/tw-profile-gaps-r4-v93.json)與前版同為 1,231 完整、85 缺漏、86 含混。新增解決與退步均為零。[完整度門檻](architecture/audits/tw-20261214-completeness-r12-v93.json)仍未通過。[目標差異](architecture/audits/tw-20261214-target-diff-r12-v93.json)、[端點](architecture/audits/tw-20261214-endpoints-r12-v93.json)、[探針](architecture/audits/tw-20261214-probes-r12-v93.json)與[案例差異](architecture/audits/tw-20261214-cases-delta-r12-v93.json)可離線重播。還原第 92 版案例後更新 profile_sha256，依差異檔的 index 從零起插入 flavor_evidence，值取自隨包同證紀錄，末尾加入 registry_rows_by_mark。其餘 489 例不變。使用 UTF-8、兩格縮排及末尾換行，核對 replay_sha256。

```sh
d=docs/architecture/audits
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r12.db .cache/cases93.json
uv run --locked python scripts/tw_endpoint_replay.py .cache/tw/r12.db .cache/p92/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v93.json" .cache/endpoints93.json
uv run --locked python scripts/tw_probe_replay.py .cache/tw/r12.db .cache/p92/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v93.json" .cache/probes93.json
uv run --locked python scripts/tw_target_diff.py .cache/tw/r12.db .cache/p92/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v92.json" "$d/tw-profile-gaps-r4-v93.json" .cache/diff93.json --through 20261214bi 20261214bj
```

### Flavor labels

**同一張藥證、相同口味，能直接回答賦形劑嗎？** 衛署藥製字第036594號安安感冒加強液的[電子仿單](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第036594號)第 1.2 節和[歷史仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_ba38ca4b-9b1f-4be1-8680-ba38d296c165)第 1 頁分別列當歸和柑橘兩組。TFDA 43 第 105652 至 105657 列的計量基準只列當歸口味。限於下列差異項核對，完整配方及實際批次均待查。

| 依 r12 TFDA 39 第 28451 列的包裝連結順序 | 讀到的標示 | 比對結果 |
|---|---|---|
| [第 3 份](https://mcp.fda.gov.tw/insert/lablefiles/66d6fed8-b6e5-4c10-a0e8-b9c22b55f553_12?c=2) | 正面柑橘，側面有 Food Color Yellow No.5、Orange Oil | 與仿單柑橘欄相符 |
| [第 4 份](https://mcp.fda.gov.tw/insert/lablefiles/66d6fed8-b6e5-4c10-a0e8-b9c22b55f553_14?c=2) | 正面柑橘，側面有 Caramel、Cassia Oil、Ginger Oil、Carrot Essence | 這四項出現在仿單當歸欄，保留衝突 |
| [第 6 份](https://mcp.fda.gov.tw/insert/lablefiles/66d6fed8-b6e5-4c10-a0e8-b9c22b55f553_2?c=2)、[第 8 份](https://mcp.fda.gov.tw/insert/lablefiles/66d6fed8-b6e5-4c10-a0e8-b9c22b55f553_7?c=2)、[第 9 份](https://mcp.fda.gov.tw/insert/lablefiles/66d6fed8-b6e5-4c10-a0e8-b9c22b55f553_8?c=2) | 正面或賦形劑欄標明當歸 | 這四項與仿單當歸欄相符 |
| 第 1、2、5、7、10 份 | 標籤未列可比的賦形劑欄 | 不以未列推論無添加，不按顏色指派口味 |

[來源清單與定位](architecture/audits/tw-20261214-anan-flavors-r12-v92.json)保存 12 個連結共 31 次觀測。核對 TFDA 36、37、39、43 的原始指紋、列號及完整證號。依 URL 比對 SHA-256，查電子頁 1.1、1.2 與歷史頁。十份包裝檔均判讀第 1 頁，另重取五份外盒，分別與前兩份觀測的原件相同。異動須新增版本。連結次序不代表生效日。

本項為未經獨立覆核的資料維運紀錄。第 93 版 `tw-profile` 已提供上述口味差異，保留拼字停止。須取得同證核准樣稿、變更日期及批次依據才可判定適用版本。不得認定製造錯誤、實際換料或某批次含有特定賦形劑。

### Manufacturer listing

查詢「廠商網頁的成分和核定仿單有沒有差異？」時，使用完整藥證比對同一劑型與計量基準。第 92 版選了三張每 mL 列出 DL-methylephedrine 的內服液劑。它們的電子仿單都寫 HCI，登記代碼 1212001813 為 DL-METHYLEPHEDRINE HCL。歷史影像無法可靠區分 I 和小寫 l，保留原有停止。每張證的數值均以 mg/mL 表示。

```jsonl
{"query":"衛署藥製字第032043號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第035036號","interactor":"warfarin"}}
{"query":"衛署藥製字第015280號","sources":["tw-profile"]}
```

| 藥證與來源 | 核對結果 | 停止條件 |
|---|---|---|
| [032043](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第032043號) 中美風熱嗽感冒液（無糖） | [中美醫藥](https://syntromed.com/product/風熱嗽感冒液（無糖）/)直接連結同證。兩組頁面清單相同，僅記一筆。五項數值相同，但頁面寫 DL-Methylephedrine Hcl 0.5 和 Acetaminophe 10 | 對照四份包裝與兩份歷史仿單。不得把網頁當成核定勘誤或建立通用別名 |
| [035036](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第035036號) 感冒優無糖感冒液 | 四份包裝與兩份歷史仿單列出的五個數值和 032043 一樣 | 缺少此證的廠商頁核實紀錄。web_page 為 null，不能套用 032043 的資料或推定可替代性 |
| [015280](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第015280號) 理感冒液 | 外盒寫 dl-Methylephedrine Hydrochloride 0.5，六項數值與登記相同 | 兩個包裝連結的內容相同，兩個歷史連結也指向同一內容。外盒不能替代核定處方 |

在 `spelling_check` 查 documents、history、printed_mg 與 web_page。printed_mg 保留按登記碼排列的數值，web_page.listed_mg 保留廠商拼寫，conflicts 指出待核對的文字。三證的 printed_suffix_uncertain 都為真，頁面未確認生效日。外部文字僅供查核，仍須同證核定處方或正式勘誤。這三例都沒有延伸產品機制或交互作用查詢，不能據此排除風險。

[隨包紀錄](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214bi.json)共 20 個來源連結、40 次觀測。影像由 Agent 判讀，尚未獨立覆核。以 [Printed spelling](#printed-spelling) 檔名重播。每個來源按時間先後配對，另以 spelling-{first,again}-032043-web.html 保存產品頁。暫存驗收使用 PHARMACY_VERIFY_LABEL_DIR，逐檔核對 SHA-256，驗證廠商頁標題、藥證連結、每 mL 基準及兩個版面。資料不同就停，另存新觀測。

[固定 1,402 張](architecture/audits/tw-profile-gaps-r4-v92.json)仍為 1,231 張完整、85 張不完整、86 張含混，零退步。[完整度門檻](architecture/audits/tw-20261214-completeness-r12-v92.json)未通過。[495 例](architecture/audits/tw-20261214-cases-delta-r12-v92.json)中 492 例不變，三例僅新增來源。由 v91 差異檔還原基準，更新 profile_sha256，將批次 spellings 的三筆內容分別置於同證案例開頭的 spelling_check，核對重播指紋。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r12.db .cache/cases92.json
sha256sum .cache/cases92.json
uv run --locked python scripts/tw_endpoint_replay.py .cache/tw/r12.db .cache/p92/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v92.json" .cache/endpoints92.json
cmp .cache/endpoints92.json "$d/tw-20261214-endpoints-r12-v92.json"
uv run --locked python scripts/tw_target_diff.py .cache/tw/r12.db .cache/p92/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v91.json" "$d/tw-profile-gaps-r4-v92.json" .cache/diff92.json --through 20261214bh 20261214bi
cmp .cache/diff92.json "$d/tw-20261214-target-diff-r12-v92.json"
```

### Selected sections

第 91 版沿用 TFDA r12、健保 r2 和[第 90 版 49 份電子仿單](architecture/audits/tw-20261214-precautions-r12-v90.json)。在相同的 49 張未解藥證中，至少能查到一項有來源的仿單限制從 43 增至 49。原 518 項保留。[另六張](architecture/audits/tw-20261214-endpoints-r12-v91.json)核對 23 個章節，提供 25 項選段摘要。只代表這個子群組的選段可查。未驗證全部章節、當前核准版本或所有台灣藥品。

```jsonl
{"query":"衛署藥製字第047884號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第033580號"}}
{"query":"衛署藥製字第047807號","sources":["tw-profile"]}
```

各產品的 label_precautions.scope 為 selected_label_sections_only。sections 保留原標題及來源指紋。原文明示缺資訊時 status 為 no_information_stated 且 items 為空。未收錄的節次沒有鍵。兩者均不能推定沒有風險。differences 提供應併讀的章節、待查問題和下一步。

| 藥證 | 原文定位及判讀 |
|---|---|
| [047884](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第047884號) | 第 7 節明示缺資訊，第 5.1.2 節仍有 carisoprodol 併用警語。第 5.1.1 和 10.1 節對蓄積的敘述相反。第 12 節缺資訊，第 10.1(2) 卻提及 120 人試驗。三件事各自列出，見[研究核對](architecture/ddi-evidence.md#psychomotor) |
| [033580](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第033580號) | 保留第 5 節的兒童警語及第 10 節概括安全敘述的範圍差異，禁止以後者抵銷警語 |
| [058952](https://mcp.fda.gov.tw/exportpdf/衛部藥製字第058952號) | 第 4、7、10、11、12 節明示缺資訊。第 5 節另有兒童用藥注意事項 |
| [047807](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第047807號) | unnumbered 代表未編章號，保留 MAOI、末期腎衰竭及洗腎條件。夜間型駕駛警語單獨標為 night。指定日夜包時不載入整證索引 |
| [000977](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第000977號) | 第 3.2 節為其他注意事項，3.2.3 未界定大量。第 5 節是停用及諮詢警語 |
| [016490](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第016490號) | 第 3 節中文數字分項與第 5 節併讀，保留懷孕 20 週的界線及專業人員指示例外 |

產品查詢保留停止原因，不從外部研究回填成分。第 91 版 [1,402 張固定群組](architecture/audits/tw-profile-gaps-r4-v91.json)仍為 1,231 張完整映射，85 缺漏、86 含混、零退步。[完整度](architecture/audits/tw-20261214-completeness-r12-v91.json)未達標，[研究追蹤分母](architecture/audits/tw-20261214-target-diff-r12-v91.json)不含這六張停止產品。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_endpoint_replay.py .cache/tw/r12.db .cache/p89/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v91.json" .cache/endpoints91.json
cmp .cache/endpoints91.json "$d/tw-20261214-endpoints-r12-v91.json"
uv run --locked python scripts/tw_target_diff.py .cache/tw/r12.db .cache/p89/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v90.json" "$d/tw-profile-gaps-r4-v91.json" .cache/diff91.json --through 20261214bg 20261214bh
cmp .cache/diff91.json "$d/tw-20261214-target-diff-r12-v91.json"
```

來源驗收沿用 98 份原 HTML，核對完整證號、目錄界線、標題及兩次取件的可見段落。另於 PHARMACY_VERIFY_LABEL_DIR 放置 PubMed Search MCP 的 get_fulltext 結果 PMC3240720.json 及 EuropePMCClient.get_fulltext_xml 取得的 PMC8836664.xml。tw_profile_verify.py 核對精神動作研究的 content 欄指紋、比較時點與蓄積研究表 2、3。原件只留本機。

### Label precautions

以下第 90 版結果及重播使用 7ea4ec7。

證據包 2026.12.14.90 支援以下雙證查詢。兩張都是停在成分映射的藥證。即使沒有可用的整證交互作用推論，仍能查到原仿單的用藥限制。

```json
{"query":"衛署藥製字第048766號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第015461號"}}
```

| 來源 | products 各自的 label_precautions.sections | 仍須查明 |
|---|---|---|
| [048766](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第048766號) | 3.1 第 3 項列消化性潰瘍史或使用抗凝血劑，標題為請勿使用。3.3 第 3 項另有禁止併服其他藥品的文字 | 登記括註 BIOTAMINE 的原料身分 |
| [015461](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第015461號) | 3.2 第 1 項列消化性潰瘍或使用抗凝血劑，標題為使用前請洽醫師診治 | 咖啡因水合狀態 |

每個 topic 是檢索提示。先核對 heading、原章節與適用條件，再讀同證其他項目。例如同證同時列有懷孕 20 週以上的就醫條件與 28 週以上的禁用條件時，應保留兩項。不得把年齡文字換成推定的數學界線。015280 的中文名稱與縮寫 MA0I 均保留。ordinal 從 1 起算，layout 記錄小節、清單、行內編號或單一段落。查整證才提供這個索引，指定日夜欄時不套用。缺項不能解讀為可用。未覆核、生效日期未知，不做個人判斷或替代建議。

**收錄範圍**　沿用[十份 TFDA 與健保原件](architecture/audits/tw-20261214-selection-v89.json)及 r12、健保 r2。以第 89 版 171 張待辦中 TFDA 39 唯一連結是該證電子仿單的 49 張為分母。[兩次取件](architecture/audits/tw-20261214-precautions-r12-v90.json)逐一核對完整證號、標題、項次及內容。新欄位從 0/49 到 43/49，共 518 項。網頁整檔指紋可因動態內容不同，兩次抽出的項目須完全一致。未收錄的 000977 僅有兩節，016490 缺小節編號，047807 未編章號，033580、047884、058952 的 3.1 指用法用量。後三張應另查第 4、5 節。

[批次](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214bg.json)保存兩次取件時點、網址、原件與逐項指紋、Agent 編碼及 TFDA 來源列指紋。查詢核對 37、39、43 匯出版本及 36、37、39、43 的列內容與次序。未核定的原文與日期不能補猜。原件、資料庫及工作清單留本機。重播先依 [Worklist replay](#worklist-replay) 取得工作清單。兩份原 HTML 依擷取次序命名為 precautions-first-完整證號.html 及 precautions-again-完整證號.html，保留擷取時間作為檔案修改時間。使用原檔比對，不以重新下載的時間冒充原觀測時間。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_profile_precautions.py "$PHARMACY_VERIFY_LABEL_DIR" .cache/readiness/worklist.json .cache/precautions90.json
cmp .cache/precautions90.json "$d/tw-20261214-precautions-r12-v90.json"
uv run --locked python scripts/tw_endpoint_replay.py .cache/tw/r12.db .cache/p89/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v90.json" .cache/endpoints90.json
cmp .cache/endpoints90.json "$d/tw-20261214-endpoints-r12-v90.json"
uv run --locked python scripts/tw_target_diff.py .cache/tw/r12.db .cache/p89/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v89.json" "$d/tw-profile-gaps-r4-v90.json" .cache/diff90.json --through 20261214bf 20261214bg
cmp .cache/diff90.json "$d/tw-20261214-target-diff-r12-v90.json"
```

[662 次查詢](architecture/audits/tw-20261214-endpoints-r12-v90.json)涵蓋全部 171 張停止案例。新欄位獨立於[固定映射](architecture/audits/tw-profile-gaps-r4-v90.json)，仍為 1,231/1,402（87.80%），85 缺漏、86 含混、零退步。[研究差異](architecture/audits/tw-20261214-target-diff-r12-v90.json)不增加任何原始研究或機制配對。[完整度](architecture/audits/tw-20261214-completeness-r12-v90.json)仍未達標。

### Other precaution layouts

[另六份原件](architecture/audits/tw-20261214-other-sections-r12-v90.json)列出兩次取件中相同的 13 個段落。第 90 版只供資料維運，當時工具涵蓋率為 43/49。[第 91 版](#selected-sections)已另行接入。

| 藥證 | 可核對的範圍 | 下次驗收 |
|---|---|---|
| 000977 | 3.2.3 的心臟病與懷孕注意事項，未界定大量 | 不把 3.2 當成使用前就醫 |
| 016490 | 第 3 節以中文數字列項，另有第 5 節警語 | 保留 20 週前後的區別與第七項的條件 |
| 047807 | 未編章號，含 MAOI 停用期間、末期腎衰竭及透析條件 | 夜間型嗜睡與駕駛警語不得套用日間型 |
| 033580、047884、058952 | 交互作用在第 7 節，均明寫目前尚無資訊。047884 第 4 節有過敏禁忌，另兩張第 4 節明寫目前尚無資訊 | 分開標示未提供資訊、段落未取得及明確禁忌。不得判定沒有交互作用 |

在本機保留同一批 98 份原件後，用下列指令核對其中 12 份的章節雜湊。取第一個相同標題到下一個標題之間的可見文字，移除空白並以 UTF-8 計算。雜湊只驗證來源範圍，語義仍待獨立覆核。

```bash
PYTHONPATH=scripts uv run --locked python - <<'PY'
import json, os, re
from hashlib import sha256
from pathlib import Path
from tw_profile_precautions import extract, visible

folder = Path(os.environ["PHARMACY_VERIFY_LABEL_DIR"])
audits = Path("docs/architecture/audits")
report = json.loads((audits / "tw-20261214-other-sections-r12-v90.json").read_bytes())
base = (audits / report["source"]).read_bytes()
assert sha256(base).hexdigest() == report["source_sha256"]
pending = {k: v for k, v in json.loads(base)["permits"].items() if not v["items"]}
assert pending.keys() == report["permits"].keys() and len(pending) == 6
for permit, entry in report["permits"].items():
    assert entry["captures"] == pending[permit]["captures"]
    assert entry["url"] == pending[permit]["url"]
    for tag, capture in zip(("first", "again"), entry["captures"], strict=True):
        raw = (folder / f"precautions-{tag}-{permit}.html").read_bytes()
        assert sha256(raw).hexdigest() == capture["sha256"] and not extract(permit, raw)
        page = raw.decode("utf-8-sig")
        titles = list(re.finditer('<span class="title-name"[^>]*>(.*?)</span>', page))
        for heading, item in entry["sections"].items():
            index = next(i for i, t in enumerate(titles) if t[1].strip() == heading)
            body = visible(page[titles[index].end():titles[index+1].start()])
            assert body and sha256(body.encode()).hexdigest() == item["section_sha256"]
            if item["observations"].get("status") == "no_information_stated":
                assert body.rstrip("。") == "目前尚無資訊"
print(len(pending), sum(len(v["sections"]) for v in report["permits"].values()))
PY
```

### Reporting signals

以下第 89 版重播使用 518086e。

#### Historical case series

[1953 年 Sedormid 紫斑症研究](https://pmc.ncbi.nlm.nih.gov/articles/PMC2029000/)先前僅列書目。PubMed Search MCP 的全文回傳為 partial，另核對同一篇的[四頁公開掃描與彙總紀錄](architecture/audits/tw-20261214-sedormid-r12-v89.json)。第 128 頁明列 Sedormid 的成分為 allylisopropylacetylurea，第 129 頁列出兩年內六例疑似轉介，作者認為其中兩例有明確體外檢驗結果。第 130 至 131 頁討論診斷的不確定性及檢驗時點。兩例是作者的判讀，不能估計檢驗敏感度或用藥者發生率。保留為獨立歷史線索，不與 JADER 皮膚通報合併。未保存個案明細，未計入藥理研究或交互作用圖譜。

#### JADER

第 89 版以 [PubMed 28966270](https://pubmed.ncbi.nlm.nih.gov/28966270/) 核對 [日本藥學會原文](https://www.jstage.jst.go.jp/article/yakushi/137/10/137_17-00120/_pdf)。[上次檢索](architecture/audits/tw-20261214-animal-followup-r12-v88.json)只掌握摘要。這次補入表 4 左半部 AIAU 的十組器官系統分類及表 2 的皮膚事件背景資料。TFDA 43 成分碼 2824800300 明列 APRONALIDE 與 ALLYLISOPROPYLACETYLUREA 的對應。

```json
{"query":"衛署藥製字第016432號","sources":["tw-profile"]}
```

讀取 products[0].mechanisms.apronalide.reporting_evidence。以下均針對日本 JADER 2004 年 4 月至 2016 年 11 月通報。原文第 1303 頁說明按 MedDRA 19.0 的 primary SOC 歸類，同一病例可記錄多個事件。保留 430,587 件整體通報、750 件涉及非處方解熱鎮痛藥、609 件可取得成分資訊等不同分母。

| 皮膚及皮下組織疾病 | 原文數值 | 如何引用 |
|---|---|---|
| 表 2，第 1304 頁，以全部通報為背景 | ROR 7.58（95% CI 6.56–8.76） | 非處方解熱鎮痛藥整類 |
| 表 2，背景限於 OTC 通報 | ROR 1.66（95% CI 1.41–1.96） | 相同類別改用另一背景 |
| 表 4，第 1306 頁，含 AIAU 與不含 AIAU | 132/246（53.7%）與 137/478（28.7%），作者列 Relative risk 1.9，Pearson p < 0.001 | 比較兩組通報事件的構成。表中未列這項比較的 ROR。 |

查 strata 的 soc、with_aiau 與 without_aiau。第九列保留原表拼法 Investivgations。各列 reported_relative_risk 保留作者數字，pearson_p 保留小於符號。表 4 右半部另按 acetaminophen 分層，不能拿來當左半部的對照。研究缺少所有使用者分母，易受共同成分、漏報和報告偏差影響。方向較低亦不能解釋為保護效果。不可推算發生率、因果關係或台灣品項的風險。

[十張藥證](architecture/audits/tw-20261214-endpoints-r12-v89.json)從 0 張連到此通報研究增至 10 張。這是同一篇論文。[固定清單](architecture/audits/tw-20261214-target-diff-r12-v89.json)的 2,472 組及 109 個藥理研究 PMID 不變。apronalide 直接藥理研究仍為動物資料。另列 signal_only_pmids，若混入 study_pmids、遺失通報或錯綁其他成分即停止。保留 [495 個案例](architecture/audits/tw-20261214-cases-delta-r12-v89.json)、[配對與鉀鹽查詢](architecture/audits/tw-20261214-probes-r12-v89.json)和[未解門檻](architecture/audits/tw-20261214-completeness-r12-v89.json)。

驗收時在既有 PHARMACY_VERIFY_LABEL_DIR 目錄放入 jader-28966270-search.json、jader-28966270-details.json、jader-28966270.html、jader-28966270.pdf。前兩者沿用第 88 版 apronalide 原查詢與含該 PMID 的 fetch_article_details 輸出，後兩者來自 DOI 落地頁與該頁 citation_pdf_url。核實精確命中、DOI、摘要及 PDF 指紋，再用 pdftotext -layout 核對表 2 的兩項 ROR、表 4 欄序及十列比較。來源和排版有變動時須另行核對。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_target_diff.py .cache/tw/r12.db .cache/p89/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v88.json" "$d/tw-profile-gaps-r4-v89.json" .cache/diff89.json --through 20261214be 20261214bf
cmp .cache/diff89.json "$d/tw-20261214-target-diff-r12-v89.json"
uv run --locked python scripts/tw_endpoint_replay.py .cache/tw/r12.db .cache/p89/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v89.json" .cache/endpoints89.json
cmp .cache/endpoints89.json "$d/tw-20261214-endpoints-r12-v89.json"
uv run --locked python scripts/tw_probe_replay.py .cache/tw/r12.db .cache/p89/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v89.json" .cache/probes89.json
cmp .cache/probes89.json "$d/tw-20261214-probes-r12-v89.json"
```

### Scanned endpoints

以下第 88 版重播使用 `e6b8b49`。

[動物實驗後續檢索](architecture/audits/tw-20261214-animal-followup-r12-v88.json)保留三次 PubMed Search MCP 查詢。第 223 頁參考文獻 7（Gordonoff 與 Wyss，1934 年，92 卷 169 頁）及 8（Knapp 與 Suter，1903 年，50 卷 332 頁）用作者與舊名檢索，兩次原查詢都沒有結果，每次另回傳 40 筆擴大搜尋結果。未取得兩篇原件，不能引用二手敘述作為獨立研究。後續可按卷頁查歷史期刊館藏。

apronalide 及舊名 Sedormid 原查詢 34 筆，擴大 6 筆另列。34 筆均以 fetch_article_details 核對，8 筆有摘要，26 筆僅有書目。例見 [PMID 1522708](https://pubmed.ncbi.nlm.nih.gov/1522708/)，檢驗使用 allylisopropylacetylurea 當內標，不能推定受試者服用該藥。[PMID 12798177](https://pubmed.ncbi.nlm.nih.gov/12798177/) 涉及解剖檢體，無法由檢驗方法推定人體處置或死因。這批追查沒有增加研究連結數。

[PMID 28966270](https://pubmed.ncbi.nlm.nih.gov/28966270/) 提供日本 JADER 藥物安全訊號。2004 年 4 月至 2016 年 11 月共 430,587 件通報，其中 750 件涉及非處方解熱鎮痛藥。皮膚及皮下組織疾病的通報勝算比 7.58（6.56–8.76）屬整體分類。含 allylisopropylacetylurea 的品項相較不含者有較高通報比例，但摘要未給這項比較的專屬 ROR。不能套用 7.58、推算病例發生率或判定因果。

重查時以紀錄的 query、limit 及 pubmed 來源逐次執行 unified_search。只比對 retrieval.tier 為 exact 且未擴大的 PMID。用 details 中各組 pmids 的順序取回詳細資料，另核對摘要雜湊或缺摘要狀態。檢索索引會變動，新的回傳另存觀測時間及差異。

第 88 版新增一篇無摘要的原始研究。[固定分母差異](architecture/audits/tw-20261214-target-diff-r12-v88.json)沿用 r12、健保 r2，成分研究由 47/48 增至 48/48 群，獨立 PMID 由 108 增至 109。固定 2,472 組配對的研究連結由 2,405 增至 2,472（97.29% → 100%），不含另列的 45 群原料。這個比例只計任何模型的直接研究連結。動物實驗也可能沒有觀察到作用。不能推論全部藥品具有人體證據、唯一標的、有效性或替代性。

```json
{"query":"衛署藥製字第011061號","sources":["tw-profile"]}
```

讀取 products[0].mechanisms 的 potassium guaiacolsulfonate。三類證據分開保存。

| 回傳欄位 | 實際研究及判斷界線 |
|---|---|
| endpoint_evidence | [PMID 20321635](https://pmc.ncbi.nlm.nih.gov/articles/PMC537807/) 第 223 頁的 Potassium guaiacolsulphonate, N.F. 段落。作者未觀察到注射後大鼠呼吸道含水量改變。未報告該組樣本數、對照細節、效應量或 p 值。不能解讀為人體口服排痰無效。 |
| identity_evidence | [原料分析](https://pubmed.ncbi.nlm.nih.gov/6491940/)涉及商業品及標準品組成，不提供作用終點。 |
| regimen_evidence | [兒童 206 人的試驗](https://pubmed.ncbi.nlm.nih.gov/19407945/)同時更動多項治療，仍無法歸因。 |

第 221 頁的 141 隻及 72 隻對照屬於 guaiacol 與 glycerol guaiacolate 實驗。人體部分研究 Resyl。這些分母及結果都不能移用到第 223 頁的鉀鹽。保留 [1903 年 Thiocol 病例與另外三項排除理由](architecture/audits/tw-20261214-scans-r12-v88.json)。下一步另查第 223 頁參考文獻 7、8 及可分離該鉀鹽效果的人體試驗。

[662 次查詢](architecture/audits/tw-20261214-endpoints-r12-v88.json)涵蓋 40 個終點群組的 491 張藥證與 171 張停止案例。491 張中有 409 張至少一項成分連到本批人體研究，其餘 82 張未連到這批人體研究。該分母與 48 群固定研究清單不同。animal_only_followup 另列 apronalide 10 組及該鉀鹽 67 組目前只連到動物研究。保留[固定 495 個案例](architecture/audits/tw-20261214-cases-delta-r12-v88.json)及[全部 67 張鉀鹽逐證引文核對](architecture/audits/tw-20261214-probes-r12-v88.json)。

PubMed Search MCP 的 unified_search 用[補查紀錄](architecture/audits/tw-20261214-scans-r12-v88.json)第二個查詢，sources 選 pubmed、limit 40、輸出 JSON。以 fetch_article_details 單查 20321635。全文工具僅回 partial，另核對已定位的 PMC 掃描原頁。原始輸出依序存為 `endpoint-potassium guaiacolsulfonate-search-0.json` 和 `endpoint-potassium guaiacolsulfonate-details.json`。同一驗收目錄另放 PMC537807.html 和 PMC537807-220.png 至 PMC537807-223.png。沿用既有 PHARMACY_VERIFY_LABEL_DIR 其餘原件。驗收核對 PMID、PMCID、標題、圖像順序、網址及逐頁 SHA-256。藥理判讀需核對原頁，程式只確認來源與結構。歷史重播使用留存原件，新取件有異動時另建版本。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_target_diff.py .cache/tw/r12.db .cache/p86/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v87.json" "$d/tw-profile-gaps-r4-v88.json" .cache/diff88.json --through 20261214bd 20261214be
cmp .cache/diff88.json "$d/tw-20261214-target-diff-r12-v88.json"
uv run --locked python scripts/tw_endpoint_replay.py .cache/tw/r12.db .cache/p86/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v88.json" .cache/endpoints88.json
cmp .cache/endpoints88.json "$d/tw-20261214-endpoints-r12-v88.json"
uv run --locked python scripts/tw_probe_replay.py .cache/tw/r12.db .cache/p86/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v88.json" .cache/probes88.json
cmp .cache/probes88.json "$d/tw-20261214-probes-r12-v88.json"
```

### Regimen attribution

以下第 87 版重播使用 `598606a`。

第 87 版沿用[十份 TFDA 與健保原件](#unchanged-exports)。[固定 2,472 組待查藥證與成分配對](architecture/audits/tw-20261214-target-diff-r12-v87.json)的研究連結由 2,363 增至 2,405（95.59% → 97.29%）。18 個新增成分群補入 27 篇，合計 47/48 群、108 篇，包含動物與模型研究。[交互作用圖譜](architecture/ddi-evidence.md#formulation-arms)重用其中兩篇。這些計數不代表臨床驗證。固定 1,402 張仍有 1,231 張完整映射，85 張不完整、86 張含混。已映射中仍有 932 張至少一項成分缺唯一標的。

以衛署藥製字第011061號查 tw-profile。potassium guaiacolsulfonate 的 identity_evidence 連到[原料分析](https://pubmed.ncbi.nlm.nih.gov/6491940/)，regimen_evidence 連到[兒童呼吸道融合病毒肺炎試驗](https://pubmed.ncbi.nlm.nih.gov/19407945/)。206 人中，98 人口服該鉀鹽並靜脈使用 ribavirin，108 人使用另外兩種藥物。兩組同時改變其他治療，isolated_effect 保持未知。即使摘要明列成分，也不能把方案差異歸給單一成分。

[補查紀錄](architecture/audits/tw-20261214-potassium-r12-v87.json)保留六種拼法、14 筆 PMID 與三項詞組未命中警告。結果僅供追查。剩下 67 組仍需確認同一鉀鹽的單方研究或其餘處置相同的對照，優先找分泌物及清除終點。不把未檢出解讀成無效。其他容易誤用的結果如下。

| 成分與來源 | 查詢時需保留的條件 |
|---|---|
| tipepidine · [動物](https://pubmed.ncbi.nlm.nih.gov/37305902/)及 [PBPK](https://pubmed.ncbi.nlm.nih.gov/38193900/) | 併 quinidine 的 3.2 倍 AUC0–t 來自人源化小鼠，6.6 倍 AUC 為預測值。人體配對維持 unknown。 |
| [scopolamine](https://pubmed.ncbi.nlm.nih.gov/11028944/) | 鼻用 0.4 mg 在 pH 4、7、9 的平均 Tmax 依序是 26.7、15、8.8 分鐘，摘要文字方向相反，待查原表。 |
| [dyphylline](https://pubmed.ncbi.nlm.nih.gov/7229976/) | 4 人透析，2 人另測非透析期。保留報告的 278.6 mg 和 1,000 mg 的 28.34%，待查計算分母。 |
| [pentoxyverine citrate](https://pubmed.ncbi.nlm.nih.gov/20650784/) | 保留作者的生體相等結論與 Cmax 的 90% 信賴區間 81.4% 至 138.4%。須回查預設界值，不能推定可替換。 |
| [niacinamide](https://pubmed.ncbi.nlm.nih.gov/38093631/) | 妊娠與非妊娠組各 6 人。M2PY 的腎清除率差異不能套用到原藥。 |

[627 次重播](architecture/audits/tw-20261214-endpoints-r12-v87.json)對照 39 群研究，涵蓋 456 張有相關資料的藥證及 171 張停止案例。前者 409 張連到至少一項人體研究。內衛藥製字第003159號的 VITAMIN B6 (HCL) 僅在證號與 8810609300 同時符合時採用既有鹽類對照。[495 個固定案例](architecture/audits/tw-20261214-cases-delta-r12-v87.json)保留。以空白輸出路徑執行下列指令。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_target_diff.py .cache/tw/r12.db .cache/p86/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v86.json" "$d/tw-profile-gaps-r4-v87.json" .cache/diff87.json --through 20261214bc 20261214bd
cmp .cache/diff87.json "$d/tw-20261214-target-diff-r12-v87.json"
uv run --locked python scripts/tw_endpoint_replay.py .cache/tw/r12.db .cache/p86/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v87.json" .cache/endpoints87.json
cmp .cache/endpoints87.json "$d/tw-20261214-endpoints-r12-v87.json"
```

### Clinical endpoints

以下第 86 版重播請使用 `de7f0f2`。

第 86 版沿用 TFDA r12 與健保 r2。[固定分母差異](architecture/audits/tw-20261214-target-diff-r12-v86.json)逐組列出 PMID。2,472 組藥證與成分配對中，具原始研究連結的由 2,291 組增至 2,363 組（92.68% → 95.59%），涵蓋 29/48 群，去重後 61 → 81 篇。新增 20 篇含兩篇也用於交互作用。尚缺 19 群、109 組，其中 67 組是 potassium guaiacolsulfonate，原料分析未計入。45 組原料另列。研究連結可包含動物、體外研究。

| 成分與新增配對 | 有哪些研究條件會改變判讀？ |
|---|---|
| ergotamine 10 | [偏頭痛患者](https://pubmed.ncbi.nlm.nih.gov/6419759/)的口服未檢出，檢測靈敏度 0.1 ng/mL。[健康者](https://pubmed.ncbi.nlm.nih.gov/3732370/)用質譜測得平均峰值 21 pg/mL，低於前者的 100 pg/mL。兩研究的生體可用率分母不同。 |
| apronalide 10 | [大鼠肝臟研究](https://pubmed.ncbi.nlm.nih.gov/1213998/)使用 allylisopropylacetylcarbamide，TFDA 43 的 2824800300 列 allylisopropylacetylurea。只收錄催化酶結果，不能判定人體鎮靜機制。 |
| carbinoxamine 9 | [緩釋複方](https://pubmed.ncbi.nlm.nih.gov/7488301/)分開記錄兩成分的吸收。[犬隻藥動學](https://pubmed.ncbi.nlm.nih.gov/30032018/)不併入。 |
| carisoprodol 8 | [清除率與表型](https://pubmed.ncbi.nlm.nih.gov/8946470/)、[基因型及避孕藥](https://pubmed.ncbi.nlm.nih.gov/16021435/)分列。[14 日蓄積](https://pubmed.ncbi.nlm.nih.gov/35160309/)見於活性代謝物 meprobamate，原藥未見蓄積。 |
| orphenadrine 8 | [口服鹽酸鹽](https://pubmed.ncbi.nlm.nih.gov/7056281/)、[靜脈檸檬酸鹽](https://pubmed.ncbi.nlm.nih.gov/15553107/)和[體外 NMDA 電流](https://pubmed.ncbi.nlm.nih.gov/8788072/)不能互推。 |
| tramadol 8 | [兩種併用研究](architecture/ddi-evidence.md#tramadol)與[靜注表型研究](https://pubmed.ncbi.nlm.nih.gov/16368820/)分開。後者慢代謝組的 (+)-M1 低於測定限，仍有部分疼痛反應改變。 |
| diphenhydramine 7 | [口服 30 mg](https://pubmed.ncbi.nlm.nih.gov/18410464/)和[睡前 50 mg](https://pubmed.ncbi.nlm.nih.gov/21105284/)的 PET 時點不同。後者隔日受體占有率有差異，主觀嗜睡未見顯著差異。 |
| mephenoxalone 6 | [骨科術後](https://pubmed.ncbi.nlm.nih.gov/786667/)分開首劑與三日平均效果。另有[尿液研究](https://pubmed.ncbi.nlm.nih.gov/576873/)指出代謝物 VI 可能是分析假象。 |
| taurine 6 | [空腹成人](https://pubmed.ncbi.nlm.nih.gov/22331997/)測量藥動學。[囊性纖維化兒童](https://pubmed.ncbi.nlm.nih.gov/1417050/)補充者 10 人，另 7 人為未補充的健康對照。 |

[取證批次](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214bc.json)按 searches 使用 PubMed Search MCP 0.12.0 的 unified_search，sources 設 pubmed，JSON 輸出，上限 40 筆。排除擴大檢索的命中。按 studies 順序以 fetch_article_details 取摘要，核對標題、年份、PMID、DOI 及摘要 SHA-256。PMID 7488301、576873 兩份回應的 DOI 都是空字串，建檔為 null。禁止自行填入。PMID 4851611、38924567 沒有可核對的摘要，未列入。原件核對將每組兩份 JSON 分別存為 endpoint-成分名-search-0.json 及 endpoint-成分名-details.json，保留空格，交由 tw_profile_verify.py 比對。

[618 次查詢](architecture/audits/tw-20261214-endpoints-r12-v86.json)含 447 張具這 21 組終點資料的已映射藥證及 171 張停止案例。前者 399 張至少一項成分連到人體研究。另有[495 例重播](architecture/audits/tw-20261214-cases-delta-r12-v86.json)，以 v83 案例覆蓋 replace 欄位後核對 replay_sha256。[完整度](architecture/audits/tw-20261214-completeness-r12-v86.json)仍為 incomplete。完整成分映射維持 1,231/1,402，含 932 張至少一項未指定單一標的。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_target_diff.py .cache/tw/r12.db .cache/p82/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v85.json" "$d/tw-profile-gaps-r4-v86.json" .cache/diff86.json --through 20261214bb 20261214bc
cmp .cache/diff86.json "$d/tw-20261214-target-diff-r12-v86.json"
uv run --locked python scripts/tw_endpoint_replay.py .cache/tw/r12.db .cache/p82/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v86.json" .cache/endpoints86.json
cmp .cache/endpoints86.json "$d/tw-20261214-endpoints-r12-v86.json"
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r12.db .cache/cases86.json
sha256sum .cache/cases86.json
```

### Disposition studies

以下重播使用 d1a147f。

第 85 版沿用 r12 和健保 r2。[固定 2,472 組成分與藥證](architecture/audits/tw-20261214-target-diff-r12-v85.json)中，有研究的配對從 2,140 增至 2,291（86.57% → 92.68%），13 → 20/48 群、43 → 61 篇不重複 PMID。其餘 28 群、181 組列在 without_study_links。收錄條件是有對應成分的原始藥理研究，包含體外與動物研究。[完整度](architecture/audits/tw-20261214-completeness-r12-v85.json)仍未達標，1,231/1,402 張已映射，171 張停止，已映射中 932 張至少一項缺單一標的。

```jsonl
{"query":"衛署藥製字第002573號","sources":["tw-profile"],"context":{"interactor":"midazolam"}}
{"query":"內衛藥製字第000050號","sources":["tw-profile"],"context":{"interactor":"trimethoprim"}}
{"query":"衛署藥製字第019260號","sources":["tw-profile"]}
```

| 成分與新增配對 | Agent 應保留的條件 |
|---|---|
| riboflavin 35 | [健康成人口服與靜注](https://pubmed.ncbi.nlm.nih.gov/8604671/)的吸收估值限該模型。[RFVT3](https://pubmed.ncbi.nlm.nih.gov/24264046/) 的證據來自細胞與小鼠。 |
| thiamine 35 | [HCl 試驗](https://pubmed.ncbi.nlm.nih.gov/22305197/)不能推到其他鹽類。[7 人交叉試驗](https://pubmed.ncbi.nlm.nih.gov/37151050/)併用 trimethoprim 時 AUC 上升，p = 0.031，未列倍數。 |
| chlorzoxazone 22 | [探針研究](https://pubmed.ncbi.nlm.nih.gov/9597564/)的 16 人中僅 6 人參與兩劑量比較。另見[併用研究](architecture/ddi-evidence.md#dose-strata)。 |
| salicylamide 22 | [飲食改變結合物比例](https://pubmed.ncbi.nlm.nih.gov/7104464/)時，吸收程度未見顯著差異。摘要的倍數排印不明，未轉錄數值。[發熱與外部加熱](https://pubmed.ncbi.nlm.nih.gov/5080420/)的排泄半衰期變化方向不同。 |
| chlormezanone 18 | [5 名年輕志願者、8 名高齡患者](https://pubmed.ncbi.nlm.nih.gov/1815974/)的單次暴露資料與[重複給藥後停藥](https://pubmed.ncbi.nlm.nih.gov/1936060/)分列。7/10 僅限後者第三組，摘要截短。 |
| ascorbic acid 10 | [9 人口服模型](https://pubmed.ncbi.nlm.nih.gov/8218961/)與[犬隻靜脈試驗](https://pubmed.ncbi.nlm.nih.gov/31819875/)分開。057190 的每包配方及 024428 的製備原料只按該證核對。 |
| thiamine disulfide 9 | [動物](https://pubmed.ncbi.nlm.nih.gov/35725834/)及[體外研究](https://pubmed.ncbi.nlm.nih.gov/39302148/)不能推論人體效果。尚未收錄該成分的人體試驗。 |

取證使用 PubMed Search MCP 0.12.0，按[批次](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214bb.json)的 searches 執行 unified_search，指定 pubmed、JSON、上限 40，按 studies 順序取 fetch_article_details。交互作用的五篇與此批重疊，不重複計數。所有觀察未獨立覆核，不能作為產品效應或處方依據。

另於 2026-12-14 檢索下式，返回 33 項，未找到可直接核實成分及排痰終點的原始研究。PMID 5610819、5129517 題錄均缺摘要，待取原刊核對配方。這 67 組仍待補。

```text
(sulfogaiacol OR sulfoguaiacol OR thiocol OR sulphoguaiacol OR guaiacolsulfonic OR guaiacolsulphonic OR guaiacolsulphonate OR guaiacolsulfonate OR guaiacol sulphonate OR guaiacol sulfonate) AND (sputum OR mucus OR expectorant OR cough OR bronchitis OR airway)
```

[逐證重播](architecture/audits/tw-20261214-endpoints-r12-v85.json)檢查 12 種成分，涵蓋 399 張已映射及 171 張停止藥證。354 張至少一項成分連到這批人體研究，不能推論整個複方都經人體驗證。[495 例](architecture/audits/tw-20261214-cases-delta-r12-v85.json)沿用第 83 版案例，核對輸出 SHA-256 與 replay_sha256。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_target_diff.py .cache/tw/r12.db .cache/p82/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v84.json" "$d/tw-profile-gaps-r4-v85.json" .cache/diff85.json --through 20261214ba 20261214bb
cmp .cache/diff85.json "$d/tw-20261214-target-diff-r12-v85.json"
uv run --locked python scripts/tw_endpoint_replay.py .cache/tw/r12.db .cache/p82/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v85.json" .cache/endpoints85.json
cmp .cache/endpoints85.json "$d/tw-20261214-endpoints-r12-v85.json"
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r12.db .cache/cases85.json
sha256sum .cache/cases85.json
```

### Ingredient endpoints

下列第 84 版重播使用 `009786d`。目前版本請見[第 85 版](#disposition-studies)。

第 84 版以第 83 版為基線，沿用 TFDA r12 和健保 r2。用下列查詢按成分讀取研究，回傳 partial。觀測僅限所引研究，未獨立覆核。

```jsonl
{"query":"衛署藥製字第001535號","sources":["tw-profile"],"context":{"interactor":"losartan"}}
{"query":"內衛藥製字第015313號","sources":["tw-profile"]}
{"query":"衛署藥製字第011061號","sources":["tw-profile"]}
```

| 成分 | 證據與停止條件 |
|---|---|
| noscapine | [18 名健康者](https://pubmed.ncbi.nlm.nih.gov/527635/)的檸檬酸試驗只報告 codeine 優於安慰劑。[ACE 抑制劑相關咳嗽](https://pubmed.ncbi.nlm.nih.gov/16109080/)篩查 611 人，65 人咳嗽，中重度 21 人接受 noscapine，19 人於 4–9 天內緩解。摘要未列同期對照。[天竺鼠研究](https://pubmed.ncbi.nlm.nih.gov/12903913/)不能確立人體標的。另見[液劑與 CYP 探針](architecture/ddi-evidence.md#noscapine)。 |
| bromovalerylurea | TFDA 43 的 2824000300 同列 bromisovalum。[人體研究](https://pubmed.ncbi.nlm.nih.gov/8422741/)觀察 12 名健康男性的異構物清除。[大鼠睡眠與切片電流](https://pubmed.ncbi.nlm.nih.gov/36462491/)支持 GABA-A 參與假說，[小鼠位置偏好](https://pubmed.ncbi.nlm.nih.gov/41621858/)測得合用咖啡因時形成偏好的時間縮短。兩者都不能當作人體療效或依賴發生率。 |
| potassium guaiacolsulfonate | [PMID 6491940](https://pubmed.ncbi.nlm.nih.gov/6491940/)比較受測商業原料與 NF 標準品的異構物。用 identity_evidence 查。67 組仍缺藥理研究，不能移用 guaifenesin 的研究或推論台灣產品中的比例。 |

[藥理研究差異](architecture/audits/tw-20261214-target-diff-r12-v84.json)由 11 增至 13/48 群，33 → 43 篇不重複 PMID，2,040 → 2,140/2,472 組（82.52% → 86.57%）。新增 61 組 bromovalerylurea 及 39 組 noscapine。35 群、332 組待補，ethenzamide 差異保留。[完整度](architecture/audits/tw-20261214-completeness-r12-v84.json)仍有 932 張缺單一標的，成分映射仍為 1,231/1,402。

[新舊五種成分合計重播](architecture/audits/tw-20261214-endpoints-r12-v84.json)涵蓋 327 張藥證及 171 張停止案例。327 張中 271 張至少有一項人體成分研究，不能推論每項成分或整個產品都有人體試驗。另有[495 例重播差異](architecture/audits/tw-20261214-cases-delta-r12-v84.json)，原案例不變，僅替換列明的三個頂層欄位，重播輸出應符合 replay_sha256。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_target_diff.py .cache/tw/r12.db .cache/p82/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v83.json" "$d/tw-profile-gaps-r4-v84.json" .cache/diff84.json --through 20261214az 20261214ba
cmp .cache/diff84.json "$d/tw-20261214-target-diff-r12-v84.json"
uv run --locked python scripts/tw_endpoint_replay.py .cache/tw/r12.db .cache/p82/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v84.json" .cache/endpoints84.json
cmp .cache/endpoints84.json "$d/tw-20261214-endpoints-r12-v84.json"
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r12.db .cache/cases84.json
sha256sum .cache/cases84.json
```

用 PubMed Search MCP 0.12.0 的 unified_search 選 pubmed、JSON、上限 40 筆，檢索式依[第 84 版原件](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214ba.json)中的 searches。依 studies 的 PMID 順序呼叫 fetch_article_details。每組檔名沿用 endpoint-成分名-search-0.json 和 endpoint-成分名-details.json，noscapine 另有 search-1，原料分析改用 identity- 前綴。不得交付原摘要，漂移時保留前版再查。

### Endpoint evidence

```json
{"query":"衛署藥製字第003241號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第003809號"}}
```

第 83 版在 `products[].mechanisms` 的對應成分下提供 `endpoint_evidence`。每個觀察值都要連同研究模型、族群、比較對象及終點閱讀。C5 是誘發至少五聲咳嗽所需的辣椒素濃度。比較結果 `comparison.components[].capsaicin_comparison` 標出測量方式與分組，兩藥來自不同研究，`head_to_head` 為 false，`relative_efficacy` 為 null。

| 成分 | 原始研究摘要 | 能說明及不能外推的範圍 |
|---|---|---|
| dextromethorphan | [14691051](https://pubmed.ncbi.nlm.nih.gov/14691051/)、[8680708](https://pubmed.ncbi.nlm.nih.gov/8680708/) | 天竺鼠誘發咳嗽涉及 sigma 受體的可能性，另有小鼠神經元 NMDA 電流觀察，無法據此確立人體止咳的單一標的 |
| dextromethorphan | [24995954](https://pubmed.ncbi.nlm.nih.gov/24995954/)、[11045895](https://pubmed.ncbi.nlm.nih.gov/11045895/) | 健康志願者 log10 C5 曲線下面積的比較與感染患者自然咳嗽分列。後者 p = 0.019 只屬 90 分鐘聲壓變化，不能轉給頻率或嚴重度 |
| guaifenesin | [14665498](https://pubmed.ncbi.nlm.nih.gov/14665498/)、[19121573](https://pubmed.ncbi.nlm.nih.gov/19121573/) | 辣椒素誘發反射依感染及健康受試者分開，與 benzonatate 合用的結果只限該研究組合 |
| guaifenesin | [22044398](https://pubmed.ncbi.nlm.nih.gov/22044398/)、[24003241](https://pubmed.ncbi.nlm.nih.gov/24003241/)、[26462765](https://pubmed.ncbi.nlm.nih.gov/26462765/) | 細胞培養中黏液運輸增加。兩項人體研究分別測量痰液性質及清除率，未見顯著組間差異。保留收案、完成人數與採痰子群 |
| ethenzamide | [33342935](https://pubmed.ncbi.nlm.nih.gov/33342935/) | 大鼠胃底收縮及胃黏膜損傷模型。無法證實人體胃保護或止痛作用，保留[日本仿單](https://pins.japic.or.jp/pdf/newPINS/00006569.pdf)與 [32147623](https://pubmed.ncbi.nlm.nih.gov/32147623/) 的 COX 差異 |

另查衛署藥製字第005050號可見兩個成分各自的研究。沒有本複方合用試驗推論。衛署藥製字第001887號保留 ethenzamide 的 `contrast.status` 為 unresolved。衛署藥製字第029862號仍停止整證推論。未達統計顯著差異不能推論等效。

[固定群組](architecture/audits/tw-profile-gaps-r4-v83.json)沿用 r12 與健保 r2，1,231/1,402 映射，零增減。[成分研究連結](architecture/audits/tw-20261214-target-diff-r12-v83.json)從 8 增至 11/48 群，18 → 23 → 33 篇不重複 PMID（v81 至 v83）。v82 至 v83 有連結的配對由 1,671 增至 2,040/2,472（67.60% → 82.52%）。新增 152 組 ethenzamide 僅有胃部動物模型，另 118 組 dextromethorphan 與 99 組 guaifenesin 有人體研究。合計涉及 314 張不同藥證，不能當成產品試驗。37 群、432 個配對待連結。[完整度](architecture/audits/tw-20261214-completeness-r12-v83.json)仍有 932 張缺單一標的。[495 例](architecture/audits/tw-profile-cases-r12-v83.json)另含群組以外的 guaifenesin 單方 036094。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_target_diff.py .cache/tw/r12.db .cache/p78/verified/tfda-43.csv \
  "$d/tw-profile-gaps-r4-v82.json" "$d/tw-profile-gaps-r4-v83.json" \
  .cache/target-diff-v83.json --through 20261214ay 20261214az
cmp .cache/target-diff-v83.json "$d/tw-20261214-target-diff-r12-v83.json"
```

2026-12-14 透過 PubMed Search MCP 取得原始研究摘要，未獨立覆核。依[結構化紀錄](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214az.json)各成分 searches 順序使用 unified_search，來源 pubmed、每式上限 20，非窮盡查找。依 studies 順序以 fetch_article_details 取回各組詳細資料。PHARMACY_VERIFY_LABEL_DIR 下檔名用 endpoint-成分名-search-從零開始的序號.json 及 endpoint-成分名-details.json，暫存 hook 查核命中、篇名、年份、DOI 及摘要指紋。

### Endpoint replay

[第 83 版查詢驗收](architecture/audits/tw-20261214-endpoints-r12-v83.json)限定本批十篇研究。請在 `0c7aded` 用以下指令在同一個本機快照上重建。需要本版證據套件、TFDA 43 原件與對應 r12 圖譜。比較前先依[取件紀錄](#unchanged-exports)確認來源。輸出需用新檔名。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_endpoint_replay.py .cache/tw/r12.db .cache/p78/verified/tfda-43.csv \
  "$d/tw-profile-gaps-r4-v83.json" .cache/endpoints-v83.json
cmp .cache/endpoints-v83.json "$d/tw-20261214-endpoints-r12-v83.json"
```

先核對 1,402 張固定群組的原始成分列、映射與未解名單，再由原始碼和限定證號的處方對照找出本批成分。例見[衛署藥製字第038769號仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_091f48e9-e2c5-4940-ae9f-2ad632c5add7?c=2)。單用一般成分碼會得到 117 張，加入此證專屬的 4800091010 對照才得到 118 張 dextromethorphan。換證或換碼不可套用。

程式每次最多四個並行查詢，僅呼叫本機 tw-profile。對 314 張相關藥證和 171 張未解藥證逐一比對查詢結果。證號、版本、成分歸屬、研究內容、指紋或限制缺漏便停止。未解者不能產生機制或交互作用查詢。這 485 次與既有 495 例有重疊，不可相加計算涵蓋率。

| 計算範圍 | 結果 |
|---|---|
| 本批新增研究連結 | 369 組藥證與成分，涉及 314 張不同藥證 |
| 本批至少有一篇人體成分研究 | 182 張。兩種止咳或祛痰成分同時出現的 35 張只計一次 |
| 本批只有非人體研究 | 132 張。人源培養細胞不計入人體試驗 |
| ethenzamide | 152 張，含另有 dextromethorphan 的 19 張及另有 guaifenesin 的 1 張 |

一張藥證可以因其他成分有人體研究而被計入 182 張。不能把該人體研究套到 ethenzamide，也不能推定藥證本身經人體試驗或其複方有合用證據。

### Isomer evidence

```json
{"query":"衛署藥製字第049170號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第003241號"}}
```

049170 的 dl-methylephedrine 與 003241 的 pseudoephedrine 在一項研究中都有資料。看 `comparison.components[].shared_pet`。研究的紋狀體多巴胺轉運體（DAT）占有率，安慰劑為 6.2%，dl-methylephedrine 組為 6.1%（相對安慰劑 p = 0.92），pseudoephedrine 組為 18.4%（相對安慰劑 p = 0.009）。反向查詢時左右組對調，安慰劑仍是同一對照。摘要沒有報告兩藥直接比較的 p 值，`direct_p_value` 保留 null。不能以一項達顯著、另一項未達顯著，推導兩藥差異顯著。

| 原始研究摘要 | 實際測量及限制 |
|---|---|
| [8990487](https://pubmed.ncbi.nlm.nih.gov/8990487/) | 天竺鼠氣管的 d 型抑制組織胺誘發的收縮。β₂ 的描述屬 l-ephedrine，不能移給 methylephedrine |
| [8910253](https://pubmed.ncbi.nlm.nih.gov/8910253/) | 大鼠輸精管的 l 型抑制電刺激收縮，可能部分涉及正腎上腺素釋放。d 型增強收縮並拮抗 clonidine 作用 |
| [8951157](https://pubmed.ncbi.nlm.nih.gov/8951157/) | 大鼠右心房的 l 型作用隨 reserpine 處理改變。d 型使搏動減慢仍不足以判定 β₁ 拮抗 |
| [35711596](https://pubmed.ncbi.nlm.nih.gov/35711596/) | 九位健康男性，單次口服 dl 型 60 mg。分開列尾狀核及殼核，與安慰劑差異均未達顯著 |
| [39242643](https://pubmed.ncbi.nlm.nih.gov/39242643/) | 紋狀體 PET，dl 型 150 mg 和 pseudoephedrine 240 mg，摘要未提供人數。只有此篇含後者 |

`products[].mechanisms` 的 `isomer_evidence` 保留研究模型、測量終點與下一步。研究用量只描述各試驗條件，不能換算複方用量、判定劑量等效或合併兩項 PET 的腦區。離體反應不直接證實人體 dl 混合物的周邊機制。保留原有 [日本仿單](https://pins.japic.or.jp/pdf/newPINS/00069067.pdf) 與 [美國仿單](https://api.fda.gov/drug/label.json?search=id:64c0d4d8-2434-45c4-801e-710026c5b07f)。兩者的單一標的都未知，台灣產品效應與替代性未確立。

2026-12-14 以 PubMed Search MCP 的 unified_search 查 `methylephedrine` 與 `methylephedrine norepinephrine`，來源 pubmed，每式上限 12，未窮盡文獻。依表列順序以 fetch_article_details 取五篇摘要。將兩份搜尋及詳細回應的 JSON 存為 PHARMACY_VERIFY_LABEL_DIR 下的 isomer-search-0.json、isomer-search-1.json、isomer-details.json。本機暫存 hook 重播查詢字串、來源、命中、作者所列篇名、年份、DOI 及摘要指紋。摘要判讀尚未獨立覆核。

[第 82 版](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214ay.json)維持 [1,231/1,402 完整映射](architecture/audits/tw-profile-gaps-r4-v82.json)，[完整度](architecture/audits/tw-20261214-completeness-r12-v82.json)仍有 932 張至少一項缺單一標的。兩組在 target_followup 中的 study_pmids 由 0、0 增至 5、1。分別涉及 239、43 張，兩群無交集，合計 282 張。這些是成分研究，未將 282 張產品算作有臨床研究。[495 例重播](architecture/audits/tw-profile-cases-r12-v82.json)的子集合各有 205、8 張，另重播上述雙向比較。

### Study link delta

[第 82 版至 83 版差異](architecture/audits/tw-20261214-target-diff-r12-v83.json)請見[終點說明](#endpoint-evidence)。

[第 81 版至 82 版差異](architecture/audits/tw-20261214-target-diff-r12-v82.json)限定 r4 的 1,402 張藥證，在同一個 r12 圖譜及 TFDA 43 原件上分別套用 v81、v82。從已完整映射但未指向單一標的的成分，逐張藥證計算一次成分連結。每張複方可有多個待查成分，同一篇研究可支援多個查詢。以下兩欄使用同一組成員。

| 研究連結 | v81 | v82 |
|---|---:|---:|
| 至少有一項連結的藥證 | 932 / 932 | 932 / 932 |
| 有連結的成分群組 | 6 / 48 | 8 / 48 |
| 有連結的藥證與成分配對 | 1,389 / 2,472（56.19%） | 1,671 / 2,472（67.60%） |
| 不重複 PMID | 18 | 23 |

這裡只計 `target_followup` 內的 `study_pmids`。45 組原料另計，不把原料當成已確認的單一成分。40 個待查成分群組仍有 801 個配對未連結。ethenzamide 在該欄為空，另有 [32147623](https://pubmed.ncbi.nlm.nih.gov/32147623/) 的動物研究與標示差異，保留於 `separate_contrasts`。缺連結不能解讀為沒有研究。有連結也不能當作已確認臨床標的、產品效應或交互作用。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_target_diff.py .cache/tw/r12.db .cache/p78/verified/tfda-43.csv \
  "$d/tw-profile-gaps-r4-v81.json" "$d/tw-profile-gaps-r4-v82.json" \
  .cache/target-diff-v82.json --through 20261214ax 20261214ay
cmp .cache/target-diff-v82.json "$d/tw-20261214-target-diff-r12-v82.json"
```

輸出需用新檔名。僅適用於藥證映射與待查成員完全相同的相鄰版本。逐版核對來源、分母、對照版本、未解列及每個群組的藥證集合。即使總數不變，換掉成員、遺失舊 PMID 或變更衝突也會停止。若來源、成分映射或衝突本身改變，須另外做差異分析。

### Target followup

執行下方 tw_completeness.py 後，在本機 worklist.json 讀取 `target_followup`。從所有已映射產品的 mechanisms 和 materials 建立清單，再逐證比對既有按 TFDA 原始碼計算的 unknown_targets。集合不同、重複或證據不一致即停止。v78 固定群組 1,402 張中，172 張產品尚待解析，299 張已映射且各項有單一標的，931 張已映射但至少一項沒有單一標的。三組分開計算。

v78 的 931 張有 320 張僅一個待查項目，611 張有多項。清單按成分或原料、名稱、證據範圍和原料代碼分為 48 組成分、45 組原料或投入物。每組 permits 是涉及的藥證，only_gap_permits 是其中僅有該項待查的藥證。不同組可能重疊。萃取投入物不是另一個已確定的有效成分。這些數字反映核對範圍，不保證能找到唯一標的。

| 成分 | 涉及藥證 | 僅該項待查 | 回查重點 |
|---|---:|---:|---|
| acetaminophen | 775 | 190 | 保留止痛機制尚未確立的限制 |
| caffeine | 476 | 1 | [兩份受體研究](#receptor-studies)依暴露和研究條件分列 |
| dl-methylephedrine | 237 | 0 | 區分直接作用與間接作用 |
| ethenzamide | 151 | 0 | 保留 [PMID 32147623](https://pubmed.ncbi.nlm.nih.gov/32147623/) 的動物研究與標示差異 |
| metformin | 131 | 129 | [人體葡萄糖代謝研究](#glucose-kinetics)保留生成率的方向差異 |

例如前兩組取聯集為 799 張。調查時依 snapshot、profile_sha256 與 cohort_sha256 回查相同版本，以 permits 中的藥證查 tw-profile。label 是機制來源鍵，section 是章節，study_pmids 僅列該項的 receptor_studies、metabolite_evidence、glucose_evidence 或 experimental_evidence 所載研究。contrast 另列衝突及 PMID。空陣列不表示沒有文獻。只在工作清單內保留逐證明細。

```python
import json
from pathlib import Path

queue = json.loads(Path(".cache/readiness/worklist.json").read_text())["target_followup"]
for group in queue["groups"][:5]:
    print(group["name"], len(group["permits"]), len(group["only_gap_permits"]))
    print(group.get("study_pmids"), group.get("contrast"), group["next_step"])
```

### AM404

用 `{"query":"衛署藥製字第017425號","sources":["tw-profile"],"context":{"interactor":"ciprofloxacin"}}` 查詢。讀取 products 內的 `mechanisms.acetaminophen.metabolite_evidence`，另查原有 labels 及 ddi。四篇原始研究只支持成分機制背景。研究對象未指定這張台灣藥證，不能視為產品研究或與 ciprofloxacin 的交互作用證據。改查 `內衛藥製字第009495號` 時，處方含混，停止整證機制推論。

| 研究 | 研究條件與觀察 | 推論限制 |
|---|---|---|
| [PMID 29238213](https://pubmed.ncbi.nlm.nih.gov/29238213/) | 26 位成年男性靜脈給予 paracetamol 1 g 後 10–211 分鐘採樣，17/26 份腦脊髓液檢出 AM404，5–40 nmol/L | 摘要沒有受體占有率或止痛終點。不能直接外推口服製劑 |
| [PMID 20862299](https://pubmed.ncbi.nlm.nih.gov/20862299/) | 小鼠口服研究中，分別缺失 FAAH 或 TRPV1 時未見該抗傷害感受作用 | 僅限該動物模型與測試 |
| [PMID 31734950](https://pubmed.ncbi.nlm.nih.gov/31734950/) | 大鼠中腦導水管周圍灰質研究支持 TRPV1、mGlu5、PLC、DAGL、CB1 訊號途徑 | 節點間有訊號傳遞，不表示每個都直接結合藥物 |
| [PMID 29273526](https://pubmed.ncbi.nlm.nih.gov/29273526/) | 重組人類 TRPV1 細胞研究報告 AM404 在 >1 µmol/L 活化通道 | 不能換算人體有效濃度或劑量 |

[第 72 版結構化資料](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214ao.json)保留摘要 SHA-256、觀測時間、兩個檢索式及待查條件。只核對摘要，未獨立覆核。用 PubMed Search MCP 的 unified_search 依 searches 順序查 PubMed，各限 12 筆。PHARMACY_VERIFY_LABEL_DIR 內存 am404-search-0.json、am404-search-1.json，及 fetch_article_details 依表列 PMID 順序回傳的 am404-details.json。查詢範圍有限，重查若結果或摘要不同須逐一核對。臨床標的保留空值，產品效果未確立。

[494 個案例](architecture/audits/tw-profile-cases-r11-v72.json)的原案例欄位與第 71 版相同，另以 am404.permits 記錄有此研究的 299 個案例。固定群組內已映射且涉及 acetaminophen 的 774 張藥證，代謝物研究由零篇增至四篇。只有該項待查的 190 張仍保留。新增研究不影響[產品映射](architecture/audits/tw-profile-gaps-r4-v72.json)，維持 1,227/1,402，缺漏 86、含混 89、零退步。[上游重取](architecture/audits/tw-20261214-selection-v72.json)十份 TFDA 和健保檔案未變，沿用 r11 與健保 r2。[完整度](architecture/audits/tw-20261214-completeness-r11-v72.json)仍未通過，研究終點缺口 8、未解差異 6、未連 PMID 配對 7。

### Glucose kinetics

以 `{"query":"衛署藥製字第034096號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥輸字第025041號"}}` 比較單方和複方。兩者都有 `mechanisms.metformin.glucose_evidence`。Sitagliptin 雖共用美國複方仿單，不能沿用 Metformin 的研究。action 保留標示概述。回答作用方向時，併讀 egp_status、studies 及 limitation。以下只核對原始研究摘要，未獨立覆核。

| PMID | 族群與比較 | 內生性葡萄糖生成（EGP）與其他觀察 |
|---|---|---|
| [11118008](https://pubmed.ncbi.nlm.nih.gov/11118008/) | 7 位血糖控制不佳的第二型糖尿病患者治療前後 3 個月，另有 7 位配對對照 | 生成下降 24%，空腹血糖下降 30% |
| [30976851](https://pubmed.ncbi.nlm.nih.gov/30976851/) | 24 位近期診斷、血糖控制較好的患者隨機分組 90 天，另有非糖尿病用藥組 | 兩用藥組基礎生成及消失率均約升 30%，只有糖尿病用藥組空腹血糖下降 |
| [42875657](https://pubmed.ncbi.nlm.nih.gov/42875657/) | 16 位男性，有無用藥的重複測量 | 生成未見改變，全身清除率上升 24%，空腹血糖下降 18% |
| [27160898](https://pubmed.ncbi.nlm.nih.gov/27160898/) | 9 位糖尿病前期受試者的交叉研究 | 平均基礎生成未見改變，升糖素 >150 pg/mL 的亞群上升。這個分層不能用作治療切點 |

未見改變時 egp_change_percent 留空。基線血糖、病程、升糖素和示蹤方法是待查變因，研究尚未確立哪一項能解釋差異。不可將相反結果抵銷、由清除率反推生成率或將研究推論指定為人體唯一標的。

另三篇資料各有不同終點。[28778047](https://pubmed.ncbi.nlm.nih.gov/28778047/) 在三組合計 41 人的試驗觀察腸道 FDG 攝取。[32493754](https://pubmed.ncbi.nlm.nih.gov/32493754/) 比較 24 對受試者的腸腔及腸壁 SUVmax。[40033038](https://pubmed.ncbi.nlm.nih.gov/40033038/) 用影像估計進入腸腔的葡萄糖通量，糞便短鏈脂肪酸分析來自小鼠。均不合併至 EGP 或藥物交互作用。

[第 73 版研究資料](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214ap.json)保存三條 PubMed Search MCP 檢索式。依 searches 順序用 unified_search 查 PubMed，各限 12 筆，保留 glucose-search-0.json 至 glucose-search-2.json。用 fetch_article_details 依 studies 順序取得 glucose-details.json，置於 PHARMACY_VERIFY_LABEL_DIR 重播。核對原始命中、識別碼、題名與摘要指紋。當期 [495 例](architecture/audits/tw-profile-cases-r11-v73.json)保留原 494 例，增加 034096。五例含 Metformin。固定群組裏 131 張已映射藥證新增七篇成分研究，並無新增藥證映射。沿用[第 72 版上游](architecture/audits/tw-20261214-selection-v72.json)及 r11、健保 r2。[固定群組](architecture/audits/tw-profile-gaps-r4-v73.json)為 1,227/1,402，缺漏 86、含混 89，零退步。[完整度](architecture/audits/tw-20261214-completeness-r11-v73.json)仍有 928 張缺單一標的、8 個研究終點、6 組差異及 7 組未連 PMID。舊版交互作用待辦 queue、inr-queue 和差異 inr 由 Git 保存，原始碼發布包保留現行待辦與重播所需基線。

### Paper uploads

以原第 66 版未解的 182 張為獨立探索群組。先核對 r4 與 r11 的 39 連結和 43 全列。使用以下命令時，擷取資料夾須使用新路徑。省略 --fetch 即可離線重播。

```bash
uv run --locked python scripts/tw_history_inventory.py .cache/tw/r4.db .cache/tw/r11.db .cache/paper .cache/paper.json --uploads --fetch --compare-history docs/architecture/audits/tw-history-inventory-r11-v66.json
```

同一來源頁的歷史仿單與廠商上傳紙本分開儲存。紙本須兩次來源頁的完整證號、相對路徑、檔名與上傳日期一致。只接受 TFDA 紙本區段和指定 /fileshow/ 路徑。上傳時間空白保留 null。檔名使用 first 或 again、證號數字段、p 與檔案識別碼，防止多份檔案重排後拿到其他版本。同組證號數字段衝突時停止。穩定 PDF 只表示兩次內容一致，不能視為核准或獨立實證。上傳紀錄另存於 Git，sdist 保留重建程式。

指定 --compare-history 時，先驗證 Git [歷史清單](architecture/audits/tw-history-inventory-r11-v66.json)指紋，再將相同藥證、同一 PDF 的歷史索引（從 0 起算）記在 same_bytes_as_history。空陣列僅表示未匹配歷史 PDF。缺檔、重取不一致不會寫入比對結論。此次[紙本檔案清單](architecture/audits/tw-paper-inventory-r11-v66.json)在 55 張電子仿單中找到 33 張列有紙本，共 52 個連結。44 個與同證歷史 PDF 位元相同，另 8 個保留上傳時間，逐一核對如下。

| 藥證數字段 | 紙本確認範圍 | 查詢限制 |
|---|---|---|
| 003159 | 第 1 頁 Vitmin B6(HCL) | 另依詳細處方及物質名核對，見下節 |
| 016490 | Ethenamide 83.33 mg | 與登記 Ethenzamide 拼字不同，待核定勘誤 |
| 029941、041729 | 分別列 Caffeine Dehydrate、Caffeine Dehydrated 30 mg | 需要原料水合狀態 |
| 032124 | Methylephedrine HCl 15 mg | 紙本缺 dl 標記，待核對立體化學 |
| 049596 | Thiamine Hydrochloride 8 mg | 無法解釋登記括註 BIOTAMINE |
| 047807 | 日夜包各 5 g，pseudoephedrine hydrochloride 分別 60 及 30 mg | 保留既有分欄，不合併 |
| 055055 | 日夜錠兩欄，diphenhydramine HCl 日欄橫線、夜欄 25 mg | 未明列登記錠型對應，不能由橫線推定零 |

### Registered salt

查詢 `{"query":"內衛藥製字第003159號","sources":["tw-profile"],"context":{"interactor":"ciprofloxacin"}}`。先讀 registered_salt、prior_page_stop，再讀六項 components 與 mechanisms。逐項查詢不代表整個複方已做安全性評估。

- [TFDA 詳細處方](https://mcp.fda.gov.tw/exportpdf/內衛藥製字第003159號)及 TFDA 43 列 8810609300、VITAMIN B6 (HCL)、每粒 2 mg。[紙本](https://mcp.fda.gov.tw/fileshow/45a735c0-fada-4e2b-bd86-aed79efe659d)第 1 頁與電子版 1.1 都印 Vitmin B6(HCL)，紙本第 2 頁 10.1 第 5 項及[外盒](https://mcp.fda.gov.tw/insert/lablefiles/ec218f82-0e0f-4311-9404-15056fcbda81_0?c=2)只有 Vitamin B6。紙本上傳時間不代表生效日期。
- [GSRS 第 54 版名稱](https://gsrs.ncats.nih.gov/api/v1/substances%2828411f45-8e88-4d49-8ce3-51d9dcc84ba0%29/names)同列 VITAMIN B6 HYDROCHLORIDE、PYRIDOXINE HYDROCHLORIDE，[PubChem 6019](https://pubchem.ncbi.nlm.nih.gov/compound/6019)同列 Vitamin B6 (hydrochloride)、Pyridoxine HCl、68Y4CF58BV。這是鹽名對照，未替台灣產品指定 UNII。未認定核准勘誤、原料純度、游離量或臨床等效。
- 兩份匯出各自鎖定證號、36/37/39/43、成分全列及舊停止紀錄。只在該證保留登記鹽名與六項每粒含量時映射。缺鹽名、改為 pyridoxal、含量改變、截斷或證號不符時停止。040707 同碼仍未解。沒有套用通用錯字規則。
- [隨包批次](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214aq.json)列出網址、觀測時間和指紋。在 PHARMACY_VERIFY_LABEL_DIR 以 b6-prev.html 保存舊快照。兩次取件分別以 b6-first-、b6-again- 為前綴，依 documents 順序保存 003159-0.html、003159-p0.pdf、003159-1.pdf，依 references 鍵保存同名 .json。tw_profile_verify.py 比對原件、重取、成分與登記名稱。包裝經 Agent 轉錄，未獨立覆核。原件僅供本機重播。
- [495 例](architecture/audits/tw-profile-cases-r11-v74.json)只有此證改變。[固定群組](architecture/audits/tw-profile-gaps-r4-v74.json)從 1,227 增至 1,228/1,402（87.52% → 87.59%），85 缺漏、89 含混，零退步。沿用[第 72 版上游](architecture/audits/tw-20261214-selection-v72.json)、r11 和健保 r2。[完整度](architecture/audits/tw-20261214-completeness-r11-v74.json)仍未通過。新映射有多項單一標的未知，待查從 928 增為 929。8 個交互作用終點、6 組差異與 7 組未連 PMID 維持追蹤。

### Formula basis

```jsonl
{"query":"衛署藥製字第020125號","sources":["tw-profile"]}
{"query":"衛署藥製字第049524號","sources":["tw-profile"],"context":{"portion":"day","compare_permit":"衛署藥製字第049524號","compare_portion":"night","interactor":"warfarin"}}
```

**每公克與包裝規格分列。** 020125 的 [TFDA 仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_8a8bf025-27dd-4713-9b7e-50e517b2ddf5?c=2)第 1 頁列完整證號及每 1 公克九項成分，另載所附量匙為 1 公克。第 2 頁列華興化學製藥廠、100／500／1,000 克瓶裝及 1,000 克罐裝。兩版 TFDA 37 包裝均有瓶與罐。TFDA 43 九列的 (1GM) 和各項毫克數與第 1 頁逐項相符。basis_check 保留 PAKAGE 原字與所列規格，package_mg 留空，不推論一克小包、每瓶總量或服用量。健保 A020125109 與 A020125155 的規格分別有 1 KG 和 100 GM，成分欄都只列六項，不能取代九項核對。

**每錠按日夜分欄。** 049524 的[仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_6b88a7b6-c70d-4952-b68f-e881e804d4e1?c=2)、[黃面](https://mcp.fda.gov.tw/insert/lablefiles/6c8ab930-8a9f-4790-a90b-d200977f70d4_0?c=2)和[藍面外盒](https://mcp.fda.gov.tw/insert/lablefiles/6c8ab930-8a9f-4790-a90b-d200977f70d4_2?c=2)均分欄列 acetaminophen 500 mg、pseudoephedrine HCl 30 mg，夜錠另有 chlorpheniramine maleate 2 mg。鋁箔僅核對日夜位置。兩組成分集合不同，分別與 TFDA 43 兩項、三項的完整登記及單位相符，逐字比對 `Each Night Tablet contains?G`，不解讀或移除尾碼。只在指定日錠或夜錠時查成分及交互作用，保留整證停止與原始差異。任一組變更、包裝連結異動或資料截斷時兩欄均停止，不能合併，也不能從時間猜測。

[本批](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214ar.json)保留文件、頁碼、兩次取件時間與指紋。依 documents 順序將原件存入 PHARMACY_VERIFY_LABEL_DIR，使用 imprint-first-020125-0.pdf 和 imprint-again-020125-0.pdf，049524 用同格式編號 0 至 3。兩版 TFDA 37 以 imprint- 加原始 SHA-256 及 .zip 命名。重播核對雜湊、製造商、劑型與包裝。PDF 經 Agent 轉錄，未獨立覆核，未確認生效日或產品可替代性。

另核對 020163 的四份原件。[仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_862aa121-b096-4c92-acb8-f596c5cf9a7e?c=2)英文名 Lin Per Feng An Solution，登記為 LIH DER FENG AN SOLUTION，[瓶標](https://mcp.fda.gov.tw/insert/pdfcasefile/i_ad0a6caa-956c-4ee8-9c56-c19dbfe2afbe?c=2)另印 maleat。保留原立體標記差異，追查英文品名異動及標籤版本，不能只靠同義詞或數值相符解除。

[重取十份 TFDA 與健保](architecture/audits/tw-20261214-selection-v75.json)指紋均未變，沿用本機 r11 和健保 r2，隨包對照更新至第 75 版。[495 例](architecture/audits/tw-profile-cases-r11-v75.json)只有 020125 和 049524 改變。日夜分欄 3/8 → 4/8，八張整證均停止。[固定群組](architecture/audits/tw-profile-gaps-r4-v75.json)1,228 → 1,229/1,402（87.59% → 87.66%），85 張缺漏、88 張含混、零退步。[完整度](architecture/audits/tw-20261214-completeness-r11-v75.json)未達標。至少一項單一標的未明的已映射產品由 929 增至 930。8 個研究終點、6 組差異及 7 組未連 PMID 仍待追查。

### Panel comparisons

```jsonl
{"query":"衛署藥製字第034818號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}
{"query":"衛署藥製字第042367號","sources":["tw-profile"]}
{"query":"衛署藥製字第044808號","sources":["tw-profile"]}
```

`panel_comparison` 只在符合原始停止紀錄及兩版來源之一時回傳。按 documents 順序讀 basis_by_document，null 代表該文件未提供基準。printed_mg 只保留成分欄數字，沒有基準的欄位不可向下填值。三張均保留 missing_basis、空機制及空交互作用查詢。

- **034818 為您好感冒膠囊**。[TFDA 仿單](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第034818號)第 1.1 節 Dextromethorphan Hydrobromide 10 mg，登記 4800001010 為 HBR。[健保](https://info.nhi.gov.tw/api/iode0000s01/Dataset?rId=A21030000I-E41001-001) A034818100 雙語同名且連結 01034818，五期均列 HCL 10 MG。payment.periods 依序為含表頭的 CSV 列號、原始起日及迄日。兩版健保索引與本次來源同指紋，五個期間只算一個檔案。尚未核實鹽名差異的原因或適用版本，不能決定等量、給付或可替代性。
- **042367 易納疼膠囊**。[第一份](https://mcp.fda.gov.tw/insert/pdfcasefile/i_2e31e5f2-e90a-4037-8c51-f5e2724d9812?c=2)明載每粒，[第二份](https://mcp.fda.gov.tw/insert/pdfcasefile/i_72f46e7a-e5e7-499f-8259-46246af3c7f3?c=2)只有五項含量。兩個包裝成分欄也未標基準。待核對第二份適用日期。
- **044808 熱必解感冒液**。[仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_dd826f38-d7d2-4889-b88f-e7ec36bb03bb?c=2)和[包裝](https://mcp.fda.gov.tw/insert/lablefiles/20924a58-e9ef-44e3-a436-35498cdc765f_0?c=2)為同一 PDF。兩頁均標每毫升，登記五列基準仍空白，需核定處方或登記更正。

[第 76 版原件清單](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214as.json)的兩次取件按上一節格式存入 PHARMACY_VERIFY_LABEL_DIR。034818 只用第 0 份 .html，另存 payment.csv。暫存驗收比對兩次第 1.1 節、完整證號、健保檔案指紋、雙語名稱、網址、鹽名與全部給付期間。PDF 比對兩次指紋，頁面為 Agent 轉錄，未獨立覆核。沿用[第 75 版來源](architecture/audits/tw-20261214-selection-v75.json)和本機 r11、健保 r2。

[Aciphex 沿革](architecture/ddi-evidence.md#aciphex)只更新[當時完整度報告](architecture/audits/tw-20261214-completeness-r11-v76-aciphex.json)的 regulatory_sha256。固定分母、未解清單及台灣來源未變。

更新[消融研究](architecture/ddi-evidence.md#ablation)後，[完整度報告](architecture/audits/tw-20261214-completeness-r11-v76-ablation.json)只改變清單指紋和綁定。重跑 tw_profile_replay.py，除 ddi_snapshot 外 495 例逐項不變，新輸出 SHA-256 為 `2ded1d330c81acd7c7d9d61f1b1839925667719663822ea5d0d2452128e6b9c8`。

[495 例重播](architecture/audits/tw-profile-cases-r11-v76.json)僅三例增加對照欄位。[固定群組](architecture/audits/tw-profile-gaps-r4-v76.json)仍為 1,229/1,402，85 張缺漏、88 張含混，無新增映射或退步。[完整度](architecture/audits/tw-20261214-completeness-r11-v76.json)仍未達標。

### Payment comparisons

對同一藥證逐份保存觀測值。藥品知識庫負責核對產品與成分，抗生素檢索等下游可用已核實的成分尋找研究。遇到差異可帶著原名與來源分開查證，不以健保欄位補處方、選定版本或啟動全品項交互作用推論。

```json
{"query":"衛署藥製字第022197號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}
```

查本機 r4 或 r11，讀 products[0].panel_comparison。第 77 版按 documents 順序讀 printed_mg_by_document 和 role_by_document，null 表示該欄未載。payment.components 保留健保原文，periods 是同一檔案的紀錄。期間不能決定仿單生效日。原始資料或停止條件不符就不附對照。

|藥證與健保代碼|仿單及登記|健保成分欄|待查|
|---|---|---|---|
|033209 A033209100|含量數值五列空白，描述與仿單列每毫升 2.66 mg|三期 guaifenesin 2.67 mg/ml|核定處方與申報精度|
|022197 A022197177|第一份仿單與登記列七項，含每公克 acetaminophen 75 mg|五期六項，未列此項|原申報與兩份仿單的版次|
|040707 A040707100|兩份列 Glucuronic Acid 為賦形劑，另一份列 100 mg，角色未明|兩期 GLUCONIC ACID 100 MG，未列登記的人參粉|查核准版與申報，保留不同酸名|

依[第 77 版來源](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214at.json)將兩次原件依序存成 PHARMACY_VERIFY_LABEL_DIR 下的 `imprint-{first,again}-六位證號-從零起算序號.pdf` 及 payment.csv。驗收比對雙次指紋、健保雙語品名、藥證連結、成分及全部期間。頁面為 Agent 轉錄，未獨立覆核。[495 例](architecture/audits/tw-profile-cases-r11-v77.json)只有上述三例增加欄位。[完整度報告](architecture/audits/tw-20261214-completeness-r11-v77.json)仍有 173 張未解，映射零退步。

### Registered formula

```json
{"query":"衛署藥製字第017299號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}
```

**「嘉林」感冒效膠囊**。在 r4 或 r11 讀取 products[0].prescription_check 及 prior_page_stop。只解析登記處方，兩段原文差異仍待核准勘誤與生效日。逐成分交互作用查詢無法評估整個複方是否安全。

- [現行電子頁](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第017299號)與[歷史電子頁](https://mcp.fda.gov.tw/im_detail_1/衛署藥製字第017299號?item=2111)的「有效成分及含量」皆寫 dI-Methylephedrine HCI。兩頁「詳細處方成分」都列 1212001813、DL-METHYLEPHEDRINE HCL，每粒 10 mg，與 TFDA 43 同證五列逐項相符。兩頁可能共用同一登記來源。
- [KMC 1.2 原始 PDF](https://mcp.fda.gov.tw/insert/pdfcasefile/i_962197a9-2b90-4580-913b-d16a7dde061f)第 1 頁文字層可讀完整證號，成分欄為 dl-Methylephedrine HCl 10 mg。另四項為 Acetaminophen 210、Caffeine Anhydrous 25、Ethoxybenzamide 150、Chlorpheniramine Maleate 2.5 mg。[瓶標、鋁箔及外盒](https://mcp.fda.gov.tw/insert/lablefiles/0d004887-0d9f-4f5e-8656-5254079cfde6?c=2)按每粒核對，圖像由 Agent 轉錄，未獨立覆核。健保 A017299100 四期供對照，不能證明版本。
- [第 78 版](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214au.json)鎖定兩版匯出、全列與原停止紀錄。任何一列缺漏、改名、變量、改單位或來源截斷都停用此證的對照。不建立通用別名。於 PHARMACY_VERIFY_LABEL_DIR 保留 rx-prev-017299.html 原快照和 payment.csv。兩次來源按 rx-{first,again}-017299- 加 0.html、1.pdf、h0.html、h1.pdf 存放。暫存驗收逐檔核對指紋、證號、兩份詳細處方、歷史連結、PDF 成分段及全部健保期間。包裝 PDF 兩次指紋不同。驗收保留兩個雜湊，僅比對時排除修改時間和第二識別碼的兩種編碼，再用 pdftoppm 以長邊 1,800 像素逐頁比較。歷史仿單 PDF 則要求整檔相同。
- [495 例](architecture/audits/tw-profile-cases-r11-v78.json)只有本證改變。[固定群組](architecture/audits/tw-profile-gaps-r4-v78.json)由 1,229 增至 1,230/1,402，85 缺漏、87 含混，零退步。[完整度](architecture/audits/tw-20261214-completeness-r11-v78.json)仍未達標。此證多項成分缺單一標的，映射後另外列入研究追查。

### Label conflicts

在 r12 分別執行下列查詢。讀取 products[0] 的 page_stop、package_review 及 panel_comparison。basis_by_document 依文件順序記錄成分段明示的計量基準，null 代表該段未載。printed_mg 僅供對讀。有效日期未確認，兩案均維持 ambiguous、機制與交互作用查詢為空。

```json
{"query":"衛署藥製字第027096號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}
```

[好安電子頁](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第027096號)第 1.1 節未寫計量基準，詳細處方與 TFDA 43（r4 第 56874–56881 列，r12 第 81762–81769 列）均按每粒。[諾得歷史仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_f20b99fa-7115-4411-928c-e0984a3d6ef5)第 1 頁標題為膠囊，成分欄為「每錠含」。八項數字一致仍保留 historical_unit_conflict 和原有 name_conflict。歷史與紙本連結取得相同位元組，只計一份。[兩期回收公告](organization-history.md#recall-names)無法證明品名變更生效日，檔名日期亦然。需核定版與勘誤。

```json
{"query":"衛署藥製字第046615號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}
```

舒坦新林綜合感冒發泡錠的[仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_f70c7fb8-3690-4732-8cdf-a40fa620e710?c=2)及[外盒](https://mcp.fda.gov.tw/insert/lablefiles/53e41c84-1077-4251-a30f-54fffb2b9e53_0?c=2)印歐帕生技醫藥股份有限公司，均見 G-8446 和 046615。兩版匯出檔 36 第 56031 列、37 的 r4 第 19935 與 r12 第 18826 列均列旭能醫藥生技股份有限公司。圖片由 Agent 轉錄，未獨立覆核。保留 manufacturer_conflict 和外盒 missing_basis，待取得製造廠核准異動與同版完整單位，不能推定法人關係。

[版次與指紋](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214av.json)綁定登記、連結、成分及先前停止狀態。PHARMACY_VERIFY_LABEL_DIR 內按 imprint-{first,again}-027096-{0.html,1.pdf}、imprint-{first,again}-046615-{0.pdf,1.pdf} 保存兩批原件，另放 maker-r4-36.zip、maker-r4-37.zip、maker-r12-37.zip。36 兩版指紋相同。由本機暫存驗收重讀 HTML 詳細處方、歷史連結、PDF 文字、圖片檔指紋與製造廠原列。[495 例](architecture/audits/tw-profile-cases-r12-v79.json)僅兩案新增對照。[完整度](architecture/audits/tw-20261214-completeness-r12-v79.json)仍有 172 張未解。

### Itraconazole solutions

```json
{"query":"衛署藥製字第047443號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第050129號","interactor":"rivaroxaban"}}
```

v79 原先停在 10.1「目前尚無資訊」。兩份仿單的 10.2 藥效藥理特性均記載體外試驗觀察到干擾黴菌細胞麥角醇合成。歷史原件也有相同描述，可能沿用同一資料。保留空白標的及未知生效日。

| 藥證 | 第 1.1 節與登記列 | 同證歷史 PDF |
|---|---|---|
| [047443 速克黴](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第047443號) | 內服液每毫升 10 mg，oral_ml | [第 1 頁成份及概述](https://mcp.fda.gov.tw/insert/pdfcasefile/i_2afaddb4-7d5f-452f-9a38-fab65e7ec13d) |
| [050129 宜克黴落](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第050129號) | 濃縮液每毫升 10 mg，concentrate_ml。混合液另列每毫升 3.33 mg | [第 1 頁含量與第 9 頁藥理](https://mcp.fda.gov.tw/insert/pdfcasefile/i_0668bcd1-f5a3-49e8-9fe8-5e5266e8b0f9) |

[第 80 版](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214aw.json)追加 aw 至第 35 個機制檔。solution_unit 中 unit_mg 配合 basis 解讀，mixed_mg_per_ml 僅對應混合液的標示，不能回填至濃縮液或加總。藥理證據僅及於體外作用。PMID 34273071 連至成分層，study_scope.product_effect 為 not_established，不從成分研究預測此產品的效應或用量。

PHARMACY_VERIFY_LABEL_DIR 內使用原完整藥證字號.html、solution-{first,again}-{047443,050129}-{0.html,h0.pdf}。暫存驗收逐證核對三份 HTML 的原始雜湊、品名、詳細處方、1.1、10.1 及 10.2，重查歷史連結與兩次同內容 PDF 的證號、濃度及原文位置。產品、單位、來源或版本漂移即停止。

[同分母重播](architecture/audits/tw-profile-cases-r12-v80.json)的 495 例全部相同，另列 46 例僅此兩張新增。從 [v79](architecture/audits/tw-20261214-completeness-r12-v79.json) 到 [v80](architecture/audits/tw-20261214-completeness-r12-v80.json)，itraconazole 由 2/5 提升至 4/5，固定 1,402 張仍有 172 張未解。050204 保留不同證號的原件，不拼接。三張 voriconazole 亦維持原停止條件。

### Azole history

以 r12 本機圖譜查詢下列公開藥證。程式、資料套件 2026.12.14.80.2、TFDA 快照及每份文件的觀測時間分開記錄。這一版新增 4 張停止案例的來源沿革，沒有新增可映射的藥證。

```json
{"query":"衛部藥輸字第026698號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥輸字第023648號","interactor":"rivaroxaban"}}
```

查看每個產品的 `unit_stop` 和 `unit_history`。兩張針劑都保留 211.3 mg 與 200 mg 差異，未調用產品交互作用推論。未見直接證據說明差額，不推定充填量。查詢其他快照或登記來源變動時，不沿用這批歷史註記。補充檔有獨立 SHA-256，沒有改動第 80 版主表與固定分母。

| 完整藥證與來源 | 另查結果 | 仍須查證 |
|---|---|---|
| [衛部藥輸字第026698號](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第026698號) | [歷史 PDF](https://mcp.fda.gov.tw/insert/pdfcasefile/i_100c9a25-5b14-4ac4-a752-66e5301a306e)首頁列凍晶注射劑，印的卻是衛部藥輸字第026308號。TFDA 36、43 顯示後者是 50 mg 膜衣錠，2022-04-01 自請註銷。兩者成分代碼同為 0812204300 | 查原核准文件與更正紀錄。不得將註銷狀態轉給 026698 |
| [衛署藥輸字第023648號](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第023648號) | [歷史共用仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_5074c23e-d723-49f5-816c-8d68d3634086)首頁另列兩張錠劑證號 | 查同證針劑核准裝量與規格 |
| 衛署藥製字第050204號 | 重取兩份 PDF 均與原先相同，一份印 046283，另一份反面才印 050204 | 查同證核准正面，不拼接 |
| 衛署藥製字第050185號 | 兩份同證 PDF 分別與舊檔一致，仍是兩個不同版本 | 查核准修訂及生效日，不依網址順序選版 |

兩張輸入藥證各保留當期電子頁、五份歷史電子頁、一份歷史 PDF。十二個電子頁皆核對第 1.1 節每瓶含量和頁面所顯示的處方表。動態處方表可能顯示當期登記，不能證明歷史處方。更新時間依同列網址配對，版次字串與生效日分開。共 18 份仿單文件及 4 份包裝、44 次觀測，重取相同文件只供版本比對，不能當成獨立研究。

每證另選一份 TFDA 39 包裝 PDF，以 `package_panel` 獨立記錄原件 URL、位置、兩次觀測及影像判讀。050204 標籤印有每膠囊 itraconazole 100 mg，補充早期仿單缺證。050185 外盒另見 G-10630 字樣。023648 與 026698 外盒均有 200 mg。這些資料未獨立覆核，不據此確認仿單版本、銷售狀態或登記差額。影像內容異動即停用原判讀，重播核對的是原檔指紋。

包裝檔用 first 和 again 兩個前綴。按 r12 仿單再接外盒的 URL 順序從 0 編號，四證分別用 `050204-5.pdf`、`050185-2.pdf`、`023648-1.pdf`、`026698-3.pdf`。

原件留在本機。依 `tw_azole_history_20261214.json` 中的 URL、時間與 SHA-256 還原已授權保存的來源。檔名為 `first-六位證號-0.html`、`first-六位證號-h0.html` 到 `h4.html` 與 `h5.pdf`，第二次觀測用 `again-`。兩張國產證用 `first-六位證號-0.pdf` 與 `-1.pdf`，先前觀測由 v80 已綁定的同雜湊文件提供。保留取得時的檔案時間。使用 Poppler pdftotext 解析 PDF 首頁。下列命令只寫新檔。若重取內容或時間不同，另存新一輪觀測，不更改凍結時間。

```bash
uv run --locked python scripts/tw_azole_history.py .cache/tw/r12.db .cache/azole-captures .cache/azole-replay.json
cmp .cache/azole-replay.json src/pharmacy_mcp/data/tw_azole_history_20261214.json
```

### Grouped prescription

```json
{"query":"衛署藥製字第049170號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}
```

**服舒感朗膠囊**的 TFDA 43 八列只有硝酸硫胺填寫處方標示。保留 `components[].raw` 中的七個空欄。用 `grouped_prescription` 讀取另有來源的每粒含量，限於此證，供逐成分追溯。查詢保留 `prior_package_stop` 和 `prior_package_review`，不由藥品名稱、列序或相同數字補推基準。

- [TFDA 電子仿單](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第049170號)的「詳細處方成分」有獨立表頭 Each capsule contains 及唯一的八列主成分表。含量描述欄、單位欄、完整成分碼及名稱與兩份 43 匯出的同證資料逐項比對。第 1.1 節亦明示每膠囊。四次頁面觀測可能共用同一來源。
- [同證歷史仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_7a8c0888-ec8f-4b5f-86c1-45508975a6ae)第 1 頁明列每膠囊 acetaminophen 300、chlorpheniramine maleate 2.5、dextromethorphan hydrobromide 15、dl-methylephedrine hydrochloride 10、potassium guaiacol sulfonate 60、caffeine anhydrous 30、thiamine nitrate 8、riboflavin 3 mg。三個 10 粒裝外盒也標明每粒。500 粒裝標籤未列基準，適用版本與生效日仍未知。影像由 Agent 判讀，未獨立覆核。
- [第 81 版](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_profile_mechanisms_20261214ax.json)綁定 r4 及 r12 的 36、37、39、43、原始列和先前判讀。新增或重複表頭、單位不明、缺列、複列、文件變更或來源截斷皆停止。029862 和 048659 的詳細處方仍缺單位，不能借用這個規則。
- PHARMACY_VERIFY_LABEL_DIR 保留兩份既有 panel-文件指紋.html。當期頁、按連結順序的五件包裝與歷史原件用 group-{first,again}-049170- 加 0.html、1.pdf 至 5.pdf 及 h0.pdf 存入。暫存 hook 核對兩版處方來源、四份電子頁、五份包裝與歷史檔的兩次指紋。歷史掃描件換版需重新判讀。
- [重取十份 TFDA 與健保](architecture/audits/tw-20261214-selection-v81.json)均與 r12 及健保 r2 相同。只有隨包證據更新至 2026.12.14.81。[495 例](architecture/audits/tw-profile-cases-r12-v81.json)只有此證改變。[固定群組](architecture/audits/tw-profile-gaps-r4-v81.json)從 1,230 增至 1,231/1,402，85 缺漏、86 含混，無退步。[完整度](architecture/audits/tw-20261214-completeness-r12-v81.json)仍有 932 張已映射藥證的部分成分缺單一標的，較前版多此證。

以 warfarin 為查詢對象，八個成分中只有 acetaminophen 命中這版的交互作用圖譜，連至 [15752384](https://pubmed.ncbi.nlm.nih.gov/15752384/)、[17145598](https://pubmed.ncbi.nlm.nih.gov/17145598/)、[17461702](https://pubmed.ncbi.nlm.nih.gov/17461702/)、[21191575](https://pubmed.ncbi.nlm.nih.gov/21191575/)。049170 的 300 mg 是每粒含量。保留研究各組的每日用量，產品的 `label_daily_mg`、`same_daily_amount` 均為 null，`product_effect` 為 `not_established`。其餘七項沒有命中，無法據此排除交互作用。

### Registry names

從[固定未解清單](architecture/audits/tw-profile-gaps-r4-v94.json)扣除有 TFDA 39 列的藥證，剩 26 張。2026-12-15 以完整證號核對[三個公開入口](architecture/audits/tw-20261215-redirects.json)，exportpdf 轉到帶有 export=opendata 的詳情頁，帶與不帶參數的詳情頁均轉回 /im。這次未取到仿單，不能據此判定沒有核准文件。原件在本機，每筆收錄網址模板、時間與回應體指紋。

第 36 與 37 號的主成分略述在這 26 張上的順序都不同。分別按雙分號切分，與第 43 號的 167 筆完整原名逐字比對並保留出現次數，三者名單相同。查 tw-profile 的 products[].registration_evidence 可見登記品名所對應的成分原名、代碼及三份來源列號。這是登記資料內的一致性，不能確認製劑含量、藥理映射或臨床替代性。固定群組仍是 1,231/1,402。

| 查詢藥證 | candidate_history 的舊證候選（同為衛署藥製字） | 觀測與限制 |
|---|---|---|
| 034864 | 012699 | 登記碼有 2820000450 與 2820009450 之別。舊證列廠商移轉，不能據此推論配方未變 |
| 035543 | 031078、029909 | 第一段成分碼相同，舊證註銷理由仍列賦形劑與劑型變更。第二段成分碼有差異 |
| 036463 | 035089、031251、011094 | 三段成分碼相同，分別保存發證與註銷日，不拼接供應期間 |
| 031083、034861、039386 | 分別為 029783、025044、036980 | 前兩段成分碼有差異，末段相同 |
| 011298 | 無 | 舊證欄指向自己。即使仍見於 37，也不可據此斷言有效或已停產 |

只將八位舊證欄與 DHY0 後八碼、末兩碼為數字的通關簽審文件編號作唯一候選比對。六張找到合計九段，皆未見舊證 39 列。每段獨立比對成分碼與重複次數，不能把末段結果套到整條鏈。候選不代表已確認沿革。缺欄、全零、格式異常、無唯一對應、重複列及迴圈均停止。下一步查各證核定版本、原料與變更依據。

```sh
d=docs/architecture/audits
uv run python scripts/tw_registration.py "$RAW" "$d/tw-20261215-source-dates.json" "$d/tw-profile-gaps-r4-v94.json" .cache/registration-copy.json
cmp .cache/registration-copy.json src/pharmacy_mcp/data/tw_registration_20261215.json
PHARMACY_MCP_TW_GRAPH_PATH="$R12" uv run python -m pharmacy_mcp.presentation.cli 衛署藥製字第034864號 --source tw-profile --format json_compact
```

RAW 使用[跨格式核對](#export-dates)的檔案。快照、四個來源、成分列及缺連結條件改變時先重取核對，不轉用這批結果。

### Missing fields

證據包 2026.12.15.1 在 tw-profile/94 的 49 份[處方表](#prescription-tables)中找出全部四張有缺量或缺單位的藥證。加入六個標示欄位，對照五筆登記缺欄，未補寫任何登記值。[完整度報告](architecture/audits/tw-20261214-completeness-r12-licorice.json)和工作清單重跑相同。映射仍為 1,231/1,402。沒有新增 DDI 配對或人體證據。

| 藥證末六碼 | TFDA 43 列 | 電子版 1.1 及歷史 PDF 第 1 頁的共同讀值 | 仍須查明 |
| --- | --- | --- | --- |
| 029862 | 66685 | Guaiacol Glyceryl Ether 每毫升 2.49 mg | 登記單位及賦形劑適用版本 |
| 048659 | 91700、91701 | 每毫升 Potassium Guaiacolsulfonate 3 mg、Caffeine Anhydrous 1.5 mg | 兩列登記單位 |
| 034273 | 11607 | Lysozyme Chloride 每錠 6.67 mg (potency) | 含量欄空白，效價不能換算成原料質量。另有 dextromethorphan 鹽型衝突 |
| 024438 | 126052 | 無水咖啡因日錠 16.65 mg，夜錠橫線 | 舊印德佑，電子版為熱龍。不能把空列指為夜錠或當零 |

歷史 PDF 的印刷讀值由本次逐份讀取，未獨立覆核。四張藥證的五份 PDF 各核對兩次檔案指紋與電子版歷史連結，不能從檔名指定生效日。029862 歷史 PDF 的其他成分列 Glycyrrhiza Extract，電子版 1.2 未列此名稱。即使主成分讀值相符，也不能將[某項甘草研究](architecture/ddi-evidence.md#licorice)移植到本品。需要賦形劑變更核准、批次、萃取規格及暴露資料。

```sh
export PHARMACY_MCP_TW_GRAPH_PATH="$R12"
uv run python -m pharmacy_mcp.presentation.cli 衛署藥製字第029862號 --source tw-profile --format json_compact
uv run python scripts/tw_field_replay.py "$R12" docs/architecture/audits/tw-20261215-source-dates.json "$LABELS" "$HISTORY"
```

LABELS 沿用處方表的三批 HTML。HISTORY 依隨包 tw_fields_20261215.json 保存 first-NNNNNN-hI.pdf 與 again-NNNNNN-hI.pdf，I 為 history_index，NNNNNN 為藥證末六碼。重播檢查 49 份表格、四份電子版文字和歷史連結、十次 PDF 指紋及舊停止條件。PDF 指紋只能驗證所讀檔案，重播不會重新判讀圖像。

### Export dates

[選檔紀錄](architecture/audits/tw-20261215-selection.json)顯示，2026-12-14 23:58 至 15 日 00:00 UTC 收到的十份 TFDA CSV 與健保檔案均與本機 r12、健保 r2 相符，未重建索引。健保檔沒有由此確認的發布日。下載日、建索引日、來源宣告更新日及個別事實生效日應分開查。

[跨格式重播](architecture/audits/tw-20261215-source-dates.json)逐欄核對十份 XML 的 343,653 列，保留順序、重複與 105 的「沒有資料」占位。依 XML 1.0 統一換行。最後更新日期來自相同內容的 XML 表頭。36、39、104、106 標示 12 月 7 日，105 為 8 日，43 為 9 日，37、41、42 為 11 日，34 為 11 月 17 日。這些日期不能斷言產品在當日仍可取得。

43 的 JSON 另逐列核對 126,078 筆。僅允許 JSON 含量 null 對應 CSV 空欄，計 17,061 列，另有 3,792 列單位空白，兩者可重疊。這些是全檔欄位計數，同一資料的三種序列化只算一個來源。不能拿來改動固定群組分母，空白也不能當零。

原件留在本機。RAW 放選檔前的 tfda-N.csv，AUX 依紀錄中的網址保存 N.xml 和 43.json，保留原壓縮格式。首次比對省略 --replay，補充檔觀測時間使用剛下載的檔案寫入時間。重播須有當時原件，核對雜湊後沿用當時觀測時間。選用舊檔、跨期差異或格式變動須停下另核。更新後先建立新基線，不能把舊日期套給新列。

```sh
d=docs/architecture/audits/tw-20261215
uv run python scripts/tw_source_dates.py "$RAW" "$AUX" "$d-selection.json" .cache/dates-copy.json --replay "$d-source-dates.json"
cmp .cache/dates-copy.json "$d-source-dates.json"
```

### Unchanged exports

2026-12-14 23:07–23:10 UTC [第 92 版重取](architecture/audits/tw-20261214-selection-v92.json)確認十份 TFDA 與健保均未變，維持 r12 與 r2。第 36 號第一次回應的壓縮檔截斷，棄用後重取完整檔。用下方第 89 版指令依序將 p89 改為 p92、p86 改為 p89、v89 改為 v92。已保留上一版的原始取件時間。

#### Version 89

2026-12-14 22:16–22:17 UTC [第 89 版重新取件](architecture/audits/tw-20261214-selection-v89.json)。以第 86 版核實的原件為對照，逐項檢查收到的檔案及解壓後的候選指紋。十份 TFDA 匯出和健保 CSV 均相同，沿用 TFDA r12、健保 r2。仿單連結清單相同不能保證每個網址的內容沒有改版。另保留固定群組 171 張未解，不以重取次數計為補齊。將本次原件與 retrieval.json、nhi-retrieval.json 放在 .cache/p89/raw，使用新輸出路徑。

```bash
uv run --locked python scripts/tw_refresh.py select .cache/tw/r12.db .cache/p86/verified .cache/p89/raw .cache/v89-selected
uv run --locked python scripts/tw_refresh.py unchanged .cache/tw/r12.db .cache/p89/raw .cache/v89-selected .cache/nhi/r2.db .cache/v89-receipt.json
cmp .cache/v89-receipt.json docs/architecture/audits/tw-20261214-selection-v89.json
```

#### Earlier receipt

2026-12-14 21:34–21:35 UTC 重取十份 TFDA 及健保 CSV，與[上次](architecture/audits/tw-20261214-selection-tablets.json)相比只有觀測時間變動。健保原件 96,615,781 位元組，r2 共 225,124 列。以新取 TFDA 43 和健保 CSV 重跑[完整度](#worklist-replay)，報告和本機工作清單均與第 86 版使用前次原件的結果相同，嚴格模式仍以 2 結束。

每次下載都保留本次取得的原件與觀測紀錄。以下重播 [v86 的取件結果](architecture/audits/tw-20261214-selection-v86.json)。準備 r12、健保 r2，以及同一批原始目錄的十件 tfda-編號.csv、retrieval.json、nhi.csv、nhi-retrieval.json。前者的 TFDA 觀測清單依匯出順序記錄 source、url、retrieved_at、last_modified。後者記錄健保原件的來源與下載完成時間，本次取件時以本機寫檔完成時間記錄。重播沿用該次觀測，不能改填重播時間。

```json
{"url":"https://info.nhi.gov.tw/api/iode0000s01/Dataset?rId=A21030000I-E41001-001","retrieved_at":"2026-12-14T21:35:40.197543+00:00"}
```

```bash
uv run --locked python scripts/tw_refresh.py select .cache/tw/r12.db .cache/p82/verified .cache/p86/raw .cache/v86-selected
uv run --locked python scripts/tw_refresh.py unchanged .cache/tw/r12.db .cache/p86/raw .cache/v86-selected .cache/nhi/r2.db .cache/v86-receipt.json
cmp .cache/v86-receipt.json docs/architecture/audits/tw-20261214-selection-v86.json
```

- 第二步重新讀取兩庫與原件。TFDA 的十份原件、選用檔與圖譜指紋必須逐一相同，並核對上期快照、固定網址及本次選用紀錄。健保核對官方資料集、索引格式、實際筆數和原始 CSV 指紋。觀測時間必須附時區，輸出檔不得存在。
- 來源重複、舊檔遞補、截斷或內容變動皆停止。變更時另作新快照與差異稽核。這項重播只能證實本機原件與紀錄相符，無法獨立認證取件時間、保證上游已更新或推出生效日。重播成功不增加覆蓋率。

### 原料比較的停止條件 {#material-keys}

以 `4833558` 和本期相同的 r12、1,402 張藥證及第 94 版藥理資料比對。1,231 張已映射，其中 299 張各項有單一標的，932 張至少一項未定。後者分為 48 群成分與 45 群原料。成分已有研究連結，不表示有唯一人體標的。原料另見[逐列清單](architecture/audits/tw-profile-materials-r12.json)，49 張藥證、81 筆藥證與原料配對均已核對，對應 [TFDA 43](https://data.gov.tw/dataset/9121) 的 94 列。010743、025784、041471、060432 各有多列，保留每列原名與計量基準，不加總。沒有增加映射或單一標的。

`comparison.materials` 原先會把三組同名異碼當成共同登記原料。現在三組均回傳 `different_codes`。同一代碼出現不同名稱時，保留各自的 `code_only` 列及對方名稱。名稱、代碼與登記範圍都一致才標示 `same_key`。萃取投入物另列。鍵值有異不表示物質一定不同，鍵值相同也不能證明分子組成或臨床可替代性。

| 比對藥證（衛署藥製字） | 重播時應見 |
| --- | --- |
| 016751 與 019260 | aspirin aluminum 同名，代碼 2808600200 與 2808600320 不同 |
| 048194 與 038624 | puerariae radix extract 及 zizyphi fructus extract 各有兩碼。1212003611 對應 ephedra 與 ephedrae 兩種寫法。zingiberis rhizoma extract 登記鍵一致 |
| 003809 與 038624 | 9200004405 同碼，分列 glycyrrhizae extract 與 glycyrrhizae radix extract |

`products[].material_follow_up` 依原料名稱列出重查所需的產品文件，與 `materials` 的鍵逐項對應。原料紀錄維持凍結格式。81 筆分為萃取規格 39、其他原料規格 16、鹽型或水合狀態 9、鋁鹽組成 8、投入物 7、包衣比例與體積基準各 1。未取得相應核定規格、定量及研究物質對照前，不配對標的或對該原料發出交互作用查詢。

```sh
uv run --locked python -m pharmacy_mcp.presentation.cli 衛署藥製字第048194號 --source tw-profile --context-json '{"compare_permit":"衛署藥製字第038624號"}' --format json_compact
uv run --locked python scripts/tw_profile_materials.py "$PHARMACY_MCP_TW_GRAPH_PATH" "$WORK/worklist.json" "$TFDA43" "$WORK/materials.json"
cmp "$WORK/materials.json" docs/architecture/audits/tw-profile-materials-r12.json
```

`TFDA43` 指 r12 原始下載的壓縮檔。用下方固定分母驗收產生本機工作清單。重播逐證比對未解清單與共用查詢，再從原件按藥證及代碼重新取出全部列。更新時若指紋、登記列或配對變動，另建報告比較，保留舊檔。

### Agent 逐證查核與包裝差異 {#profile-followup}

`tw-profile` 在已核對的 r12 快照回傳 `products[].follow_up`。先讀 `stop_reasons` 與 `unresolved_rows`，再逐一處理 `actions`。即使某一成分已配對，整證仍可能因含量衝突停止。快照不符、資料截斷或缺乏可繫結的查核依據時，不附清單。沒有清單也不能據以判定安全。

以 `4833558` 的 1,402 張為固定分母，已映射維持 1,231 張。另有 85 張不完整與 86 張歧義。[171 次 Agent 查詢](architecture/audits/tw-profile-followup-r12.json)逐證比對本機工作清單，119 張有一項動作、44 張兩項、8 張三項，共 231 項。以 warfarin 為查詢對象，171 次都須回傳 partial，不產生機制或交互作用。下列補查保留在 `package_conflict`，不重算原動作。

| 藥證與 TFDA 43 列 | 登記 | 仿單第 1 頁 | TFDA 39 包裝第 1 頁 | 尚須確認 |
| --- | --- | --- | --- | --- |
| 內衛藥製字第014467號 · 71637 | 甘草萃取物 2 mg/25 mL | 0.2 mg/mL | 外盒、瓶標均 0.2 mg/mL，QR 文稿無該含量 | 核定處方、萃取物規格與計量基準 |
| 衛署藥製字第013134號 · 88693 | 遠志糖漿 0.068 mL/mL | 0.068 mg/mL | 外盒 0.068 ml/mL | 核定單位，體積與質量不能直接換算 |
| 衛署藥製字第016367號 · 80738 | 無水咖啡因 15 mg/錠 | 5 mg/錠 | 外盒 15 mg/錠 | 核定處方及變更版次 |

[逐份紀錄](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_package_conflicts_20261215.json)含原始網址、指紋及觀測時間。三份仿單重取後指紋與上次一致。五份包裝中四份列出該成分含量。包裝與仿單可能同源，生效日未知。逐頁轉錄未經覆核，`resolved_value` 保持 null，不推算現售規格、劑量或替代性。

先依下節產生本機 worklist.json。使用新路徑輸出，原件以證號末六碼搭配 `-insert0.pdf`、`-box0.pdf` 等命名，包裝依 TFDA 39 順序從零編號。不提供 `--captures` 時僅驗查回應和來源引用。原件重播檢查檔案指紋，無法自動校對轉錄。

```sh
uv run --locked python -m pharmacy_mcp.presentation.cli 衛署藥製字第016367號 --source tw-profile --context-json '{"interactor":"warfarin"}' --format json_compact
uv run --locked python scripts/tw_profile_followup.py "$PHARMACY_MCP_TW_GRAPH_PATH" "$WORK/worklist.json" "$WORK/follow.json" --captures "$PDF_DIR"
cmp "$WORK/follow.json" docs/architecture/audits/tw-profile-followup-r12.json
```

### 固定分母驗收

[健保歷史品名線索](source-discovery.md#nhi-title-leads)在同一份本機 worklist.json 的 nhi_title_leads。按 36、37 檔案與前後健保指紋核對，分開比對名稱和處方。

下方 tw_completeness.py 同步寫入本機 worklist.json 的 `profile_followup`。先比對 snapshot、profile_sha256、cohort_sha256 及 TFDA 36、37、39、43 四檔指紋，再按完整藥證字號對照 `profile` 的未配對成分。pending 每證一筆，保留圖中的來源列號、全部仿單與包裝連結、原停止原因及逐項 actions。field 指向 tw-profile 查詢的證據欄位，tfda39 表示待取件。連結無法證明已取得原文，多個連結也可能是同一份文件。

第 83 版 171 張共 222 項來源追查，126 張一項、39 張兩項、6 張三項。141 張有仿單連結，4 張有 39 列但缺仿單連結，26 張沒有 39 列。後兩組需查後續 TFDA 匯出或申請商核准版本。取件後仍須對回藥證、製造商、劑型與計量。031698 同時保留 unclear_permit 和 manufacturer_conflict，不因其中一項取得新材料而消除另一項。凍結報告不合計重疊的待查事項。

例如從本機工作清單列出同時有多項待查的藥證

```bash
jq '.profile_followup.pending[] | select(.actions | length > 1) | {permit, actions}' .cache/readiness/worklist.json
```

缺少來源列、截斷、有仿單連結卻無查證步驟或已停止卻有機制推論時，建檔中止。發布驗收逐一比對四支重建腳本，工作清單只在本機產生。

sdist 以 XZ 無損壓縮歷史索引與 22 份核對紀錄（含小型處方、萃取物複查、16 份處方、原料名稱、仿單、來源重查及頁面觀測）。兩個檔案採 LZMA2 preset 6 extreme、pb=0，歷史索引解壓後即為原始 JSON，核對紀錄另用 PE5 索引與 lc=4，展開後比對原始指紋，沿用 32 MiB 解碼記憶體限制。後者存放在 tw-formulation-ledgers-v4.json.xz，經 tw_gap_history.read_report 以原檔名讀取。讀取時限制解壓大小，核對原始 JSON 的 SHA-256，拒收截斷、附加內容與雙份索引。Git 的凍結報告及原索引均維持原樣。 舊版針劑重播與第 46 版個案選取收據保留在 Git 和文件網站。sdist 保留 r11-v2 針劑重播。

原始碼發行包將第 3 版擴充群組與第 4 至 94 版的 23,069 個缺口列位置指向 2,455 筆不同內容。從 Git 中的凍結原件直接組成索引，整份原始 JSON 的 SHA-256 固定於 scripts/tw_gap_history.py，不再為每一批提交重複的共用列。此表只壓縮相同的歷史紀錄，不改變藥證分母。個別原件存在時優先讀取，內容不符即停止。發行驗收從 sdist 核對整份索引雜湊並還原全部 92 份，按原始順序、SHA-256 與暫存原件逐一核對。建檔與驗收均重算 91 組相鄰版本的固定分母差異，若來源、前一版指紋、已解或退步名單不符則停止。舊版 v17–31、v17–35、v3–38、v3–41、v3–43、v3–45、v3–47、[v3–49](architecture/audits/tw-gap-history-r4-v3-49.json) 索引仍保留在 Git。當 sdist 沒有個別歷史原件時，`curation.py` 和 `tw_profile_gaps.py --baseline` 從同一目錄的索引取回原始位元組。檔名不在索引範圍時停止。使用新輸出路徑。

```bash
# Git 與 sdist 都可還原
uv run --locked python scripts/tw_gap_history.py restore .cache/restored-v3-94
# 由 Git 原件重建索引
uv run --locked python scripts/tw_gap_history.py pack .cache/history-v3-94.json
sha256sum .cache/history-v3-94.json
cmp .cache/restored-v3-94/tw-profile-gaps-r4-v94.json docs/architecture/audits/tw-profile-gaps-r4-v94.json
```

第 94 版索引指紋為 `3757fbb0bd0d80d63296818708f943485877993811e0bdd24e94f6822cd58234`。在 Git 原件目錄執行 `uv run --locked python scripts/tw_gap_history.py plan 94` 可重算本版索引摘要。追加版本時先凍結新報告，再以相同指令指定新末版號。此步驟唯讀，先核對既有整份索引指紋，再重算逐版分母、已解與退步名單，並檢查 2 MiB 解壓上限。缺版、舊檔竄改、基線錯誤或映射退步時停止。核對每筆差異與來源後才更新 LAST_VERSION、HISTORY_SHA256、sdist 個別報告排除範圍和最新案例測試。以本機暫存 pre-commit 發行驗收從 sdist 逐份還原比對。缺檔、內容異動或基線不符時不得重新指定雜湊來跳過問題。

### Release compression

主程式原始碼包保留 r12 第 94 版案例差異與研究終點、24 份電子仿單清單和第 4、5 版逐瓶及抗生素報告。另保留 30 筆抗生素、171 張藥證的追查結果與 45 群原料核對紀錄。驗收逐位元核對這十份檔案與重播程式。第 84–93 版案例差異、第 85–93 版終點和第 3 版逐瓶及抗生素報告仍在 Git 與文件網站，可按提交追溯。資料套件與發行大小上限不變。

Hatch 建置結束後由 `scripts/repack_release.py` 以 Zopfli 0.4.3 產生標準 DEFLATE 及 gzip。只有建置與開發環境需要此依賴。wheel 僅替換當前 CPython ZIP 寫入器的私有 `_compressor`，缺少該介面時沿用原編碼器。已壓縮的 XZ 直接保存，其他 DEFLATE 成員與原始碼 gzip 分別使用 15、8 次壓縮迭代。升級 Python 時要重驗這個介面及套件容量。

標準函式庫重讀候選檔，比對 wheel 路徑、順序、外部屬性、時間和每一項解壓後的位元組，以及 sdist 的整份 tar。差異或損毀中止建置，保留原件。只在縮小時原子置換。仍執行 staged pre-commit 的 `--release`，維持 500,000 與 1,000,000 bytes 上限。壓縮不改變藥證分母、來源或證據等級。

### Mechanism integrity

v79 以 20261214o 起的 34 個機制檔為一組，依 _MECHANISMS 的明列順序，串接每個 ASCII 版號、單一 NUL 位元組及原始 JSON 完整 SHA-256 的 32 個位元組，最後再取 SHA-256。原 34 個檔案的整組指紋是 67d734a470414408ea87e952bc1fe506a148831325052b1bf61dbae130525fab，逐檔原雜湊由離線測試保留。處方批次另循原本驗證。

每次載入受保護批次時，先驗證整組，解析與驗證使用同一份位元組。舊版重播只套用指定版次以前的資料，若安裝內容有任何受保護批次遺失、交換或異動，整組停用。歷史重播請使用完整的同版套件。增補前先核對舊組，逐檔確認新證據與變更清單，再按上述規格追加並鎖定新根。原有逐版 base_sha256 及版本規則仍須通過。

### Profile archive

程式與資料分開發行。程式的兩種發行檔都必須精確指定相同的 `pharmacy-mcp-evidence` 版本。發布檢查限定兩組檔案，每個 wheel 上限 500,000 bytes，每個 sdist 上限 1,000,000 bytes，另報合計。資料 wheel 只允許一個封裝檔和三個標準中繼資料檔。安裝後首次讀取先核對版本，再按檔名排序，串接每個相對路徑的 ASCII、NUL 及其內容的 SHA-256 原始 32 bytes，對整串計算 SHA-256。缺件、混裝或內容不符即停止。Git 開發環境以 SOURCES.md 標記原件目錄。

新增資料時，先核實舊版原件，再同步調整 evidence/pyproject.toml、根目錄精確相依版本、讀取器 EVIDENCE_VERSION 與 EVIDENCE_SHA256，執行 `uv lock --offline`。本機 hook 從各自的 sdist 建立 wheel，核對原件並在隔離目錄離線安裝。[部署方式](release-alpha2.md#evidence)。

藥證基線 tw_profiles、tw_vials、tw_vial_equivalents、tw_antibiotic_names 與其 20261214 增量、antibiotic_atc 六份 JSON 亦由 tw_profile_archive.read_batch 以原檔名讀取。發行檔同時出現散檔和索引即拒收。Git 仍逐檔維護，兩種發行檔都逐一比對 Git 的原始位元組。

Git 保存獨立 JSON。隨包批次採用 XZ preset 6 extreme，維持 32 MiB 解碼記憶體與 8 MiB 還原上限。Hatchling 建置 sdist 和 wheel 時，將 tw_profile_ 開頭的機制、配方與重複列批次、交互作用主表、角色、比較、個案、審查、藥動學及 ddi_batches 內的增量封裝為一個 pharmacy_evidence.v5.xz。載入器以 Python 標準函式庫 lzma 在記憶體還原，沿用原始位元組計算各版本指紋。若壓縮資料截斷、重複、超出還原上限或少了所需版本，停止讀取。安裝 wheel 的 Python 須具備 lzma 模組。

第 5 版索引在 XZ 解碼後以 PE5 開頭。接下來三個四位元組大端整數記錄三個資料區的位元組數。依序存放小寫 64 位十六進位指紋（32 bytes）、小寫 UUID（16 bytes）與六位小數的時分秒數字（5 bytes，保留前置零）。時間表依五個位元組位置分欄儲存，日期與時區保留在原文。檔名與原文以位元組 5 分隔，各檔之間以 4 分隔，原始 UTF-8 內容不得含 0 到 5、14 到 24 或 27 的未跳脫位元組。14 至 24 分別代替換行 LF 加零至十對空格，27 代替 `": `，保留 CR、奇數縮排與超出部分。索引中控制位元組 1、2、3 分別按順序取出各區下一項，0 加兩位元組大端索引重用曾出現的項目。合法 JSON 不含未跳脫的控制字元。讀取時限制每步展開長度、拒絕跳號或未耗盡的資料區，再由還原內容重建索引核對。兩種套件須保存相同封裝，每批還原後與 Git 原件逐一比對。

第 75 版相同原件的 PE4 封裝由 219,548 縮至 217,428 bytes。機制增量以有序檔名及完整雜湊核驗，仍先查第 39 版再載入後續處方核對。前版 PE3 以第 70 版 92 份原件重建，證據封裝由 222,760 縮至 213,144 bytes。舊套件可由原版本讀取。新版遇舊封裝或混裝即停止，請在乾淨目錄安裝同一版本的程式和資料。

由資料 sdist 建立 wheel 時沿用同一個壓縮檔，發布檢查再核對兩者並解碼。同時存在獨立批次和封裝檔時停止。兩種發布包皆以 read_batch 讀取各批。直接依賴安裝路徑內獨立 DDI JSON 的程式需改用[共用介面](architecture/ddi-evidence.md#packaged-evidence)。本機暫存發布檢查分別還原兩包內的各批位元組與 Git 原件比對，並還原 sdist 的缺口歷史報告。歷史報告與執行時資料分開，台灣資料庫仍須另建。

[r7 組織欄位](organization-history.md)沿用 r6 的十份來源及 68 列仿單候選。來源檔與詞表不變。重建時以新路徑保存，舊索引沒有組織欄位，不可直接比較新舊欄位差異。

#### Worklist replay

分兩次核對。第一步在原來的 r4 與相同的 1,402 張藥證上比較成分對照第九十三版、第九十四版。第二步固定第九十四版，用新版原始 TFDA 43 逐列重播 r12。成分來源、列號或藥證集合變動時不得當成機制收錄的增量。[v46 原驗收](architecture/audits/tw-20261214-completeness-r11-v46.json)與[加入 INR 研究後的完整度](architecture/audits/tw-20261214-completeness-r11-v46-inr.json)是兩次核對後的第二步。

```bash
uv run --locked python scripts/tw_completeness.py \
  .cache/tw/r4.db .cache/tw/r12.db .cache/p92/verified/tfda-43.csv \
  docs/architecture/audits/tw-profile-gaps-r4-v94.json \
  docs/architecture/audits/ddi-20261214-licorice-queue.json \
  .cache/nhi/r1.db .cache/nhi/r2.db .cache/p92/raw/nhi.csv \
  .cache/readiness --require-complete
```

- 使用新的輸出目錄。僅在來源可比且結構核對通過後，寫入 report.json 與本機 worklist.json。後者含逐證清單，不放入發布包。健保檢查核實同一資料集、實際列數及 CSV 指紋，不保證個別品項在指定日期有效。
- 藥證集合異動、先前有資料的藥證失去對應、既有仿單候選消失、對照碼名漂移或實際研究待辦不符時停止，須重建或另建新基線。
- 省略 `--require-complete` 可以盤點未解工作。加上後只要仍有缺口就以退出碼 2 結束，本批確實如此。結構錯誤請讀錯誤訊息。無缺口也僅可送審，沒有自動核准或發布。
- 這是保守的全涵蓋檢查。完整覆核目前未接入，計數為零。單一標的空白包括多重作用及機制尚未知，不能為消除警示擅選一個標的。部分藥證可能不適用 ATC 或沒有公開仿單，未具備逐項依據與獨立裁決前仍保留原分母。

### 第五期相同分母重播

[r6](architecture/audits/tw-20261214-r6.json)沿用 r5 的原始匯出。以 [18 份來源定位](architecture/audits/tw-20261214-labels-r6.json)的 HTML 和 r5 已保存的 56 列 candidates.jsonl 重新執行 extract 和 build，取代範例中的舊輸入與輸出路徑。保留取得時間。12 張新候選使總數成為 68 列、56 張藥證。TFDA 37 整欄概念由 3,194 增至 3,216 張。四份多段或長列舉尚無規則。017112 有重複的緩解語句，047374 的欄位涉及脊椎而仿單寫脊髓，均不合併。逐筆核對後才能修訂。

[第八版](architecture/audits/tw-profile-gaps-r4-v8.json)新增 6 張完整成分對照，零退步。[44 項重播](architecture/audits/tw-profile-cases-r6-v8.json)保留兩筆比較。使用 tw_profile_verify.py 時，台灣機制仿單以完整藥證字號加 .html 命名。欄位 SHA-256、版本和文件核對不取代獨立審閱。


第七版 914 張通過，346 張不完整，142 張含混，615 張映射仍缺單一標的。PubChem 同義詞 JSON 以 CID 命名為 3516.json，與下述來源一起由 tw_profile_verify.py 比對。另見 [r5 查詢重播](architecture/audits/tw-profile-cases-r5-v7.json)。

依 [v6 結果](architecture/audits/tw-20261214-completeness-v6.json)，910 張通過碼名及組成檢查，359 張不完整、133 張含混。611 張映射結果仍有至少一項無單一標的，含多重作用及未解證據。新批不變更 r4 與 r5 的原始列。使用 4ca33bd 可回到上期結果。

日本來源在 JAPIC 的 newPINS 以編號提供。依機制資料內的 URL 取得 PDF，保留指紋相同的檔案。機制以英文成分名、別名依 TFDA 代碼命名 PDF。另以 PMID 命名 PubMed Search MCP 取得的 JSON 紀錄。使用 tw_profile_verify.py 比對。來源改版不可覆寫既有檔案。
