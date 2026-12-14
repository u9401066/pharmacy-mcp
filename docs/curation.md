# 藥品資料的內部維運

院內查詢只讀已建好的索引。資料團隊與開發 Agent 使用獨立的本機工作流程，透過來源指紋和批次紀錄交接。這些指令不註冊為 MCP 工具，也不把病人查詢記錄轉成收錄待辦。

## 如何決定下一批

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

下一輪固定群組請改用第四版作基線。擴大詞表另計，不能拿其他 22,281 張藥證的狀態補這個分母。

### 取證與審閱

[14 組研究待辦](architecture/audits/ddi-20261214-queue.json)可藉由 ddi_update.py review-queue 重建。若下一批僅新增研究而沒有處理既有缺口，載入與差異稽核均拒絕悄悄移除或重新分類待辦。

- 來源建檔以原始版本、雜湊、章節、司法管轄區及觀測日期為單位。藥證、成分、原始研究、交互作用終點及產品異動各自有分母。維持來源變更、編碼衝突與缺證三種待辦。
- 查核交互作用先看 [研究取證流程](architecture/ddi-evidence.md)。資料收錄與查詢輸出分開。研究命中須確認對象、途徑、對照、時間與終點後才可建立關聯。
- 正式評測沿用[獨立審閱流程](https://github.com/u9401066/pharmacy-mcp/blob/main/evals/phase2/readiness.md)。公開回歸題不得用於宣稱盲測效果。外部發布前另核對可再散布權利。

### 交接前核對執行版本

在專案根目錄執行。輸出檔必須尚未存在，請為每次執行選擇新檔名。

```bash
mkdir -p .cache
uv run --locked python scripts/curation.py docs/architecture/audits/tw-profile-gaps-r4-v4.json .cache/phase3-review.json --baseline docs/architecture/audits/tw-profile-expanded-r4-v3.json --bind-current docs/architecture/audits/ddi-20261214-queue.json
```

輸出中的 `checked_delta` 核對藥證增減，`binding` 保存執行時成分對照、交互作用快照及待辦檔案指紋。預期為 `tw-profile/4`、8 個終點與 6 組差異。若換了版本，即使未解數量不變，仍須對照每組的來源批次、研究關聯、排除線索和下一步。版本不合時重新產生對應報告，不手動改寫指紋。需要重播舊版時使用當時的程式與資料。

`bound_unreviewed` 只表示報告與載入版本及待辦一致。要查出原始列是否抄錯，仍需用相同來源重新建表。當來源內容變動、臨床意義不明或資料權利不清時，保留候選並停止升級。

本機發布準備沿用 `git hook run pre-commit -- --release`，僅在暫存發布相關檔案且無其他未暫存改動時執行。從暫存區建立 wheel 和 sdist，逐檔比對兩者與暫存版 `src/pharmacy_mcp/data` 下的所有 JSON。漏檔、重複、多出或雜湊不同都會阻擋交付。此步驟不會上傳套件。
