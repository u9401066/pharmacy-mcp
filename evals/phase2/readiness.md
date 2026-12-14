# 第二期交接與執行就緒報告

2026-12-14，接續 `5d6527f`。[第一期](../phase1/readiness.md)的題目、核對表與指紋保持不變。**可進行來源審閱與離線驗收。尚無可比的四組測量。** 模型回答正確率、改善、退步及增量成本仍未知。

## 本期改變了哪些判斷

| 風險 | 可重播結果 | 仍需停止的地方 |
|---|---|---|
| 多個 MCP 程序各自滿載 | `1b7c5a5` 的[同主機名額](../../docs/fhir.md)可跨程序拒絕超量查詢，取消、逾時或持有程序死亡後可重用。暫存驗收 30 項 | Linux 本機選配。跨主機、每人配額和真實 SMART 權限尚待院方驗收。合成 R4 僅讀第一頁，未知院內碼或跨筆參照無查詢候選 |
| 成分缺漏或誤合併 | `2ee3863` 的 [15 個重播案例](../../docs/architecture/audits/tw-profile-cases-r4-v3.json)使用同一 r4 快照，新增五種成分及四份美國仿單定位。暫存驗收 53 項 | 不將美國複方組成、鹽重或水合數移植到台灣產品。acetaminophen、caffeine 的確切標的仍未知 |
| 引用存在就推論臨床結果 | `ba24c75` 的 [open_questions](../../docs/architecture/ddi-evidence.md)在兩種查詢方向保留 8 個未解終點、6 組研究差異的原因及下一步。暫存驗收 70 項 | 105/112 配對有研究連結，91 篇研究。未增加原始論文或解決缺證，不能用檢驗干擾估算出血率 |
| 誤把候選題當成已審 | [來源審閱程序](../../scripts/evaluation_score.py)可分批產生不含答案的資料，彙整前核對實際審閱檔及逐題來源指紋。暫存驗收 18 項 | 100 題候選，0 題完成獨立審閱。公開題有洩漏風險，合成測例不算獨立審閱或模型結果 |

各批測例有重疊，不相加為總通過數。只使用本機暫存 pre-commit，沒有執行全量、效能基準或院內病歷查詢。

## 固定群組與新增缺口

[同一批 372 張](../../docs/architecture/audits/tw-profile-gaps-r4-v3.json)由 357/372（96.0%）到 372/372（100%）。依 25 組既有碼名選定的藥證集合及來源 SHA-256 不變。完整對應增加 15 張，退步 0 張。這裡的完整只指 TFDA 43 列出的成分均有對應。資料日期仍依原 r4，沒有更新台灣產品核准狀態或仿單覆核。台灣仿單候選仍為 11/22,281 張，23 筆候選事實。

[擴至 32 組碼名](../../docs/architecture/audits/tw-profile-expanded-r4-v3.json)另建下一輪基線。1,402 張中 593 張完整（42.3%），799 張不完整、10 張含混。809 張逐張記錄缺碼及原始列號。超過四個成分或重複對應可能同時出現。新增缺口不能解讀為原群組退步。未解的研究終點與差異另見[逐對清單](../../docs/architecture/audits/ddi-20261213-update.json)。

## 如何完成獨立審閱

1. 以 `prepare-review` 只輸出指定題號的題目、截止日、來源與定位。省略 `--tasks` 會輸出全部 100 題。資料僅交給審閱者，不得提供給作答模型。範例展示複方重量、終點不符各一題。

```bash
uv run --locked python scripts/evaluation_score.py prepare-review --tasks RX-01 UNC-07
```

2. 請獨立審閱者先從原始資料重建答案，保存核對筆記與不可變檔案指紋。TFDA 以 CSV 版本、藥證及列號核對，PubMed 以 PMID 和摘要雜湊核對，美歐仿單限指定版本及章節。封存後才能查看原核對表。若版本變動、證據不足或審閱有爭議，留存差異，不批准該題。禁止以 Pharmacy 回傳值當參考答案。
3. 由管理者彙整一份裁決檔 reviews.json，包含 manifest_sha256 和 items 陣列。每題僅一筆最終裁決。保留個別審閱及爭議原件，不以多筆同題覆蓋結論。欄位如下。

| 欄位 | 填法 |
|---|---|
| task、reviewer、reviewed_on | 題號、去識別審閱者代碼、ISO 日期 |
| decision | approved、disputed 或 unavailable |
| evidence_note_sha256 | 已封存的獨立核對筆記原始位元組 SHA-256 |
| checked_sources | 已實際核對的每個來源定位之 sources[].sha256。這是定位資料與來源資訊的組合指紋，原文內容仍須另查 |
| facts_verified | 依 required 順序逐項填布林值 |
| rejection_verified、stop_verified | 禁止推論與應停條件的定義是否經核實。可答題確認無須停止時，stop_verified 也填 true |

4. 如有執行授權，另依[對照設計](../../docs/agent-evaluation.md)隔離四組和預先登記方案。確認獨立性、筆記真實性、原始來源、簽署權限與是否曾對外曝光須由實驗管理者完成。程式檢查欄位、指紋及完整性，無法認證審閱身分。審閱檔 SHA-256 須與 approval.json 的 review_sha256 相符。核對表或題目需修正時另開新版。
5. 只在已有授權、可比較的作答與遮蔽評分紀錄後，依[第一期欄位](../phase1/readiness.md)輸入以下指令。檔案留在受保護的本機目錄，不進 git。程式不執行任何模型或外部查詢。

```bash
uv run --locked python scripts/evaluation_score.py aggregate .cache/eval/approval.json .cache/eval/reviews.json .cache/eval/grades.jsonl
```

## 下一期優先順序

1. 以 1,402 張固定群組分辨無水咖啡因（538 個缺碼列）與原 caffeine，另查 chlorpheniramine maleate（487 列）。核對重複成分與多層錠的實際標示。不得僅以放寬成分數上限提高涵蓋率。
2. 按指定終點追查未分段肝素同時暴露的出血資料，按口服、靜脈和腎功能分層重查 digoxin 研究差異。未得到可比證據前仍保留原判定。
3. 合成 FHIR 延伸至受控院內碼表和有版本的跨筆參照。跨主機驗收需院方提供測試租戶及授權。先核對入口配額、令牌生命週期和稽核政策。
4. 優先獨立核對複方與衝突題。UNC-07 已用於檢測程式行為，保留作公開回歸，正式盲測另備未曝光題目。未取得授權不啟動四組實驗。
