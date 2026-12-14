# 台灣藥廠名稱與藥證沿革

## Recall names

[r12 同源重建](architecture/audits/tw-recall-names-r12.json)取自 [TFDA 34](https://data.gov.tw/dataset/6947)，[原檔觀測](architecture/audits/tw-20261214-selection-v75.json)為 2026-12-14 16:57 UTC。r11 只保留公告持有者及事件資料，r12 同步保存「產品」欄。兩個系統限查同一公告，不能用持有者指派製造廠或補現行品名。

```jsonl
{"query":"諾得感冒維他命膠囊","sources":["tw-graph"],"context":{"system":"recall_product"}}
{"query":"衛肯生技製藥股份有限公司","sources":["tw-graph"],"context":{"system":"recall_holder"}}
```

品名用片段，持有者用全名，均先正規化。讀取各筆 results 的 recall_match_rows，在 edges 對照 source 34 的 row。回收公告以證號連到產品，其他公告也會列在同證結果。scope=listed 僅篩選未註銷檔內的證號。tw-profile 的 lifecycle 也會顯示公告原名。舊索引缺少 recall_names 時不能使用新查詢，也不能跨索引版本直接 diff。

- 第 545 列諾得、天良生物科技企業股份有限公司（2018/01/12）與第 31 列好安、衛肯生技製藥股份有限公司（2025/10/03）同為衛署藥製字第027096號，須分別核對文號與批號。公告日不能決定更名、移轉或處方生效日。
- 公告品名保留數從 0 增為 1,718。按證號可連 1,656 列至 1,411 證，其中 116 證有多個品名原文，23 證有多個持有者原文。差異可能只是空格、語言或標點。其餘 62 列留在 events 匯出，不以近似名稱連結。
- 沿用 r11 十份匯出、同一候選檔及健保 r2。495 例與[完整度](architecture/audits/tw-20261214-completeness-r12-v78.json)只有快照變化，1,230/1,402 不變。這個數字不衡量召回資訊是否齊全。

```bash
uv run --locked python -m pharmacy_mcp.presentation.tw_snapshot build .cache/p68/verified .cache/tw/r12.db --facts .cache/p10/final11/candidates.jsonl
uv run --locked python scripts/tw_recall_replay.py .cache/tw/r11.db .cache/tw/r12.db .cache/p68/verified/tfda-34.csv .cache/recalls.json
cmp .cache/recalls.json docs/architecture/audits/tw-recall-names-r12.json
```

使用新輸出路徑。重播逐列核對兩版資料庫及原始 CSV，驗證兩個索引、來源雜湊及同證查詢結果。來源不同時須分開重建，不能把上游異動當成索引增量。

## 什麼可以查到

[本機 r7 稽核](architecture/audits/tw-20261214-r7.json)反映各項申報角色。TFDA 36 為藥品許可證資料，37 為未註銷清單。兩者有重疊，不相加。TFDA 34 保留公告中的許可證持有者，需另核對批號與日期。公司名稱、分廠、製程、產品及代理關係分開處理。

| 觀測範圍 | 藥證數 | 每列都有兩種名稱及八碼申請商統編的藥證 | 具名八碼統編中出現多種原始名稱 | 同證多個製造商名稱 |
|---|---:|---:|---:|---:|
| [TFDA 36](https://data.gov.tw/dataset/9122) | 66,580 | 63,812 | 178 / 1,549 | 3,425 |
| [TFDA 37](https://data.gov.tw/dataset/9123) | 22,281 | 22,281 | 42 / 712 | 2,106 |

兩種名稱指申請商名稱與製造商名稱。八碼只檢查格式，不保證公司登記身分。多名可來自台與臺、分廠後綴、資料更正或更名。多製造商可能分工生產、包裝及檢驗。單欄的覆蓋率無法回答過去何時由誰製造。

## 實際查詢

使用[本機建庫流程](curation.md)與新索引。安裝套件不包含資料庫。原始來源與仿單候選相同時，重建仍應寫入新路徑。舊索引仍可查藥證，但要求組織欄位時拒絕，以免誤報零筆。

```bash
export PHARMACY_MCP_TW_GRAPH_PATH="$PWD/.cache/tw/r7.db"
uv run --locked pharmacy-query 00403405 --source tw-graph --limit 15 --context-json '{"system":"applicant_ubn","scope":"listed"}'
uv run --locked pharmacy-query 晟德大藥廠股份有限公司新竹廠 --source tw-graph --context-json '{"system":"manufacturer","scope":"listed"}'
uv run --locked python -m pharmacy_mcp.presentation.tw_snapshot audit .cache/tw/r7.db
```

Agent 使用同一份 query_pharmacy 參數。

```json
{"query":"00403405","sources":["tw-graph"],"context":{"system":"applicant_ubn","scope":"listed"},"limit":15}
```

回傳的 organizations 應為 tw-organizations/1。保留前導零。applicant 與 manufacturer 以 NFKC、大小寫折疊及空白正規化後的全名查詢。listed 限 37 符合查詢的藥證，all 另含 36。每張仍列出跨來源證據，讀取時檢查來源列和角色。使用 next_cursor 翻頁，資料截斷或沿用舊版要保留 partial。查不到不能推論公司歇業。

實測 00403405 共 148 張不同藥證。37 第 1 列內衛成製字第000075號列福元化學製藥股份有限公司，第 5181 列內衛藥製字第004517號列福元醫藥生技股份有限公司。不同藥證的異動日不能排成同一公司的更名史。申請商統編也不能套到同一列的製造商。院內名稱與健保資料只供追查。

## 完整性的邊界

更新至 [r8](architecture/audits/tw-20261214-r8.json) 已重取完整檔案。37 的 712 張製程文字差異詳見[維運說明](curation.md)。先前版本的觀測限制仍保留。

r1 到 r7 的 36、37 各自只有一份相異內容。r7 當時兩個來源下載皆截斷，沿用舊檔。indexed_at 是本地建置時間。藥證異動日未指定個別欄位的變更原因，健保有效起訖僅適用於各筆支付記錄。現有資料無法量化全台歷年更名事件的召回率。

1. **原始記錄**按來源、檔案指紋、列號、實際取得時間保存。每批按固定藥證集合重算有名稱與統編的比例，保留新增、移除、多廠、缺值及衝突。不同角色不得互補空值。
2. **變動線索**以兩份可比原始檔重建相同欄位版本後，使用 `tw_snapshot diff` 對照。保留前後列與增減數。相同來源重建不新增觀測。更換欄位版本時先重建舊來源，防止整批假異動。
3. **法律事件**須有可定位的公司變更登記、藥證移轉核准或製造廠變更文件，分開記載事件類型、生效日、公告日、觀測日及證據版本。缺證維持未知。同一統編異名、異統編同名及同品名新證號均不可自行串接。優先查[經濟部商工登記公示資料](https://findbiz.nat.gov.tw/)與原主管機關核准紀錄。
4. **達標方式**先界定期間與來源，分開揭露已取得的預定快照比例、已解析藥證比例、具證據的變動數及未解清單。只有另有同期間官方事件全集可作分母時，才報事件涵蓋率。早期紙本、失效連結、未公開商業安排與兩次快照間短暫異動都可能缺漏。
