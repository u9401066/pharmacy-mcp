# 台灣主流用藥與交互作用調查

2026-12-31 首次凍結。這是健保申報計價單位量的研究排序。不同強度、劑型和計價單位不等量，不能據此比較使用人數、處方張數、DDD、市占或治療效果。

## 從哪裡取得用量

衛生福利部中央健康保險署提供以下兩份資料，均依政府資料開放授權條款第 1 版使用。此處已分組、合計與排序。

- [健保藥品申報量 22131](https://data.gov.tw/dataset/22131) 的 114 年資源 A21030000I-E41005-004，費用年月 11401 至 11412。原站回傳維護頁，使用平臺[官方 CSV 轉檔](https://quality.data.gov.tw/dq_download_csv.php?nid=22131&md5_url=0104a240ba45b761dfffb5291a419947)，與同頁 JSON 轉檔逐列相符。兩者同源。115 年轉檔僅至 8 月，未混入年度排行。申報有六個月補報期。
- [健保用藥品項查詢項目檔 23715](https://data.gov.tw/dataset/23715) 的 A21030000I-E41001-001，沿用 2026-12-14 本機 r2 的來源 CSV。按十碼藥品代碼和 114 年給付區間相交聯結。相同代碼跨價格期只計一次，映射衝突或缺失另列。

[凍結排行與來源 SHA-256](architecture/atc3/volume-114.json)包含每一類、候選名稱、量、代碼、品項數、最大量代表品項及成員摘要。共 17,733 個唯一代碼，含包裹支付的醫令量合計 21,596,975,537.5。只加總該欄，計價醫令量與男女分欄不可再加。依原資料說明，部分胰島素及 trastuzumab 品項經健保署按金額及價格校正。來源排除代辦藥品及特定院內自製項目。

## 分母與未解清單

以 1151214 給付日期區間內單方、外形符合 ATC 七碼的 1,769 個代碼作分類框架。前四個字元為 ATC 第三級。日期區間不能證明市場供應。保留 188 類，依每類最多三個 ATC 代碼估算的舊分母為 501。這份估算與成分席次不能直接相除。

| 每類入選名稱數 | 類別數 | 席次 |
|---|---:|---:|
| 3 | 129 | 387 |
| 2 | 23 | 46 |
| 1 | 26 | 26 |
| 0 | 10 | 0 |

14,518 個品項進入排序池。另有 2,923 個非單方、289 個不在框架內、3 個需覆核身分。未入選類別為 A08A、C09D、C09X、D07C、H03C、J04B、P01C、S01K、V01A、V04C。下一步查核代碼沿革、成分、複方標示及有效期間。找不到申報資料不能推定停產或無交互作用。

取品項檔成分，不用藥品分組名稱猜成分。先分離可辨識的規格，再查[版本化名稱對照](architecture/atc3/names-114.tsv)，三欄為 ATC、來源詞、統計名稱。僅以完整對照鍵相符才合併。同類同名合計，不同名稱即使同碼也可分列。依量遞減、同量依名稱排序，邊界同量另作標記。此版共 459 席、436 個不同統計名稱，仍需逐項核對活性成分、製劑、鹽型與實際路徑。A07F 與 J06A 尤其需核實同碼異名。對照只供統計，禁止以此推定製劑等同或直接套用交互作用。

## 重建

使用 `scripts/atc3_volume.py 主檔.csv 年申報量.csv 新檔.json`，以 Python 執行，輸出路徑必須不存在。更新時指定 `--year` 及 `--frame-date`，比較資料摘要、分母、品項去留及排序。另存更新批次，勿改寫舊版。暫存選測可透過 PHARMACY_ATC3_MASTER 與 PHARMACY_ATC3_CLAIMS 指向上述兩份凍結 CSV，比對完整內容。只讀取到維護 HTML、欄位缺失、重複代碼、跨年或不足十二個月時停止。

交互作用以三個不同夥伴為目標。查詢命中、機制角色、個案訊號、直接人體研究及模擬估算需分開。不得為了填滿席次推定交互作用或無風險。

## 首批核讀 C10A

[收件摘要](architecture/atc3/c10a-receipts.json)記錄 PubMed Search MCP 檢索與取回摘要的雜湊。[結構化研究](../src/pharmacy_mcp/data/ddi_batches/20261231-c10a.json)逐筆保存查詢、PMID、方向、測量和限制。只核讀摘要，未做全文核驗。

| 統計名稱 | 新增直接研究的夥伴與 PMID |
|---|---|
| rosuvastatin | erythromycin 12682802、gemfibrozil 15116058、itraconazole 12709722 |
| atorvastatin | erythromycin 10234598、itraconazole 9695720、gemfibrozil 與 fenofibrate 20413454 |
| pitavastatin | rifampin 23831870、itraconazole 27121674、efavirenz 25202920 |

Erythromycin 研究中，rosuvastatin 的 AUC 至末次測量下降 20%，atorvastatin 的抑制活性測定包含活性代謝物，AUC 外推至無窮增加 32.5%。終點不同，不合併。Pitavastatin 併用單次 rifampin 的 AUC 增加 573.5%，不能外推到長期使用。Efavirenz 試驗未見顯著差異也不能推定等效。暫留 PMID 12099384 待拆解雙向終點。

[批次差異](architecture/audits/ddi-20261231-c10a.json)保留原 138 對中的 131 對文獻連結，總計 148 對、159 條主張、137 篇文獻。具 primary_source 關係的配對從 64 增至 74。保留[後續調查](architecture/audits/ddi-20261231-actions-c10a.json)。開發資料版 2026.12.31.1，已發布的 1.0.0 封存不動。原始研究已報告測量值，本批無需推導或四庫模擬。

## A10B、C01A 與研究衝突

[檢索收件](architecture/atc3/glycemia-receipts.json)與[原始資料](../src/pharmacy_mcp/data/ddi_batches/20261231-glycemia-base.json)可由 PMID 回查。以 2026.12.31.2 的開發資料重播，[新增 12 對](architecture/audits/ddi-20261231-glycemia.json)，總計 160 對、171 條主張、149 篇文獻。直接關係 86 對。相同配對跨席或同文獻多臂各自去重。

| 名稱 | 研究夥伴與 PMID |
|---|---|
| metformin | trimethoprim 23305245、pyrimethamine 21544077、cephalexin 12222753、acarbose 7818725 |
| glimepiride | rifampin 11136298、fluconazole 與 fluvoxamine 11309547、gemfibrozil 11719730 |
| acarbose | metformin 7818725、glibenclamide 6437842、rosiglitazone 11417440、digoxin 9702852 與 12389338 |
| digoxin | nitrendipine 2455147、acarbose 同上，另有既存研究 |

例如以 `PharmacyHarness` 呼叫 `await harness.query("digoxin", sources=["ddi-evidence"], context={"partner": "acarbose"})`，反向亦同。查閱 `uncertainty`、`open_questions` 及 `claims[].studies`。[兩個試驗](../src/pharmacy_mcp/data/ddi_batches/20261231-glycemia-contrast.json)分別在間隔 30、60 分鐘觀察到峰值下降、上升。劑量、預處理與間隔同時變化，不能從中指定最佳間隔。未採用摘要疑似有誤的濃度單位或模擬穩態數值。待取全文，核對採血與單位後再決定是否能在四庫做同條件驗算。[16 筆追查](architecture/audits/ddi-20261231-actions-glycemia.json)保留原有 8 項終點問題與 7 項差異，新增此項差異。

## 代表品項身分核對

[逐席核對結果](architecture/atc3/identity-114.json)以每席申報量最大的品項為查核對象。資料來自健保 23715 與 TFDA [36](https://data.fda.gov.tw/data/opendata/export/36/csv)、[39](https://data.fda.gov.tw/data/opendata/export/39/csv)、[41](https://data.fda.gov.tw/data/opendata/export/41/csv)、[43](https://data.fda.gov.tw/data/opendata/export/43/csv) 的 2026-12-14 觀測值。沿用政府資料開放授權條款第 1 版，結果附原始檔摘要、取得時間與登記異動日期。由藥品代碼超連結的 licId 對照通關簽審文件編號中間八碼，僅取唯一許可證。比較至少一種語言的完整品名、劑型、ATC 集合、單一成分文字與註銷狀態。成分保留鹽型，僅容許後接以數字起首的規格。

- 459 席中 440 席找到唯一證號。281 席欄位相符，159 席需查核。後者包含 120 個成分文字差異、39 個 ATC 差異、15 個註銷標示與 9 個品名問題，類別可重疊。2026 年狀態不能否定 2025 年申報。
- 其餘 19 席有 13 席缺唯一對照、6 席缺有效連結。保留雙語名稱線索，不能直接升格。
- 428 席有 TFDA 39 仿單網址，當中 279 席欄位相符。未驗證這些網址的連通、文件版次與內容。數值不代表該席所有品項、強度、途徑或研究條件均已核實。
- 例如 AC470861G0 與衛署藥製字第047086號的 metformin 鹽型文字長度不同，需核對等量記載。Atorvastatin 與 pitavastatin 的含水形式也須分開確認。

使用 Python 執行 `scripts/atc3_identity.py 主檔.csv TFDA目錄 新檔.json`。TFDA 目錄需有 retrieval.json 和四個原始壓縮檔（名稱如 tfda-36.csv）。暫存選測可配合 PHARMACY_ATC3_MASTER 及 PHARMACY_ATC3_TFDA 完整重播。

## 固定分母的文獻調查

[第一輪](architecture/atc3/screen-114.json)依統計名稱去重，436 個名稱均有收件。每個查詢至多 15 筆。主要策略為題名加交互作用、人體與排除綜述，C10A 採特定夥伴查詢。使用 PubMed Search MCP 0.12.0 的 unified_search 與同一套件的 PubMed SDK。保留 PMID、查詢、觀測日與原始檔 SHA-256。12 個不明空結果、4 個自動放寬、1 個深度改寫另查，保留原查詢與原因。不可把搜尋頁總量、關鍵字或 MeSH 標籤直接轉成藥物關係。

[補充清單](architecture/atc3/supplement-114.tsv)另追 10 個高風險議題相關名稱，含抗凝、抗癲癇、移植與代謝探針等。由既有配對和 PMID 指定追查理由，排序外單獨計算。列入清單不代表確立因果或臨床嚴重度。

[前後比較與下一步](architecture/atc3/progress-114.json)以 20261215-azole-statin 為固定對照，同一配對在同一成分只計一次。要求 primary_source 或 supporting_endpoint，且為指定人體 PK、PD 或隨機試驗設計。排除未解差異、模擬、觀察、個案、體外、咖啡因及指定草藥與食物。未解訊號另列 held。沒有顯著改變的直接研究仍提供可追溯資訊，不能推定安全。

- 459 席中至少一個夥伴由 34 增至 38，至少三個由 10 增至 16（2.18% 至 3.49%）。436 個不同名稱中至少三個由 10 增至 15。10 個補充名稱中維持 7 個。
- 名稱比對只供研究導航。例如 J01F、S01A 的 erythromycin 會連到相同文獻，不可將全身給藥結論套到眼用製劑。正式目標至少 414/459 席，每席確認三個不同夥伴並核對產品、給藥途徑、研究終點與版本。尚未完成產品適用性審核。空缺類、查無文獻與爭議皆保留。
- 首輪有 371/436 個名稱取得候選，共 3,898 個不重複 PMID。[二輪](architecture/atc3/follow-114.json)對 65 個空結果改查摘要及部分同義詞，放寬人體條件後有 48 個名稱取得候選，合計 419/436、442/459 席。此輪可能含動物或體外結果，不能自動升格。仍有 17 個名稱無線索。16 席三夥伴中只有 10 席的代表品項通過欄位一致性核對，適用性仍待查。

### 重播與增量

在開發環境以 Python 執行下列命令。新檔必須另存。只做離線重播時執行第一行即可。第二行起示範另一輪獨立檢索，需使用裝有 PubMed Search MCP 0.12.0 的環境執行 collect。原 unified_search 排序與 SDK 不保證相同，依查詢與 PMID 集合另做差異稽核。對空結果再次搜尋前，須按新一輪空清單更新查詢。

```sh
python scripts/atc3_progress.py report docs/architecture/atc3/screen-114.json new-report.json --follow docs/architecture/atc3/follow-114.json --through 20261231-glycemia-review
python scripts/atc3_progress.py plan docs/architecture/atc3/screen-114.json new-plan.json --sdk
python scripts/ddi_update.py collect new-plan.json new-cache/hits
python scripts/atc3_progress.py capture new-plan.json new-screen.json --cache new-cache
python scripts/atc3_progress.py report new-screen.json new-comparison.json
```

查詢 id 的數字為零起算的來源列索引，報告 seats 的名次自一開始。同一名稱跨席共用查詢。原始收件保留於本機，PHARMACY_ATC3_CAPTURE_DIR 指向含 pub 及 hits 的目錄時，暫存選測比對查詢與摘要雜湊。無收件時仍可用已提交的 PMID 與證據批次離線重播。

## 針對二輪空結果的仿單核讀與給付價敏感度

[來源與差異](architecture/atc3/insert-review-114.json)連到[17 筆處置](architecture/atc3/insert-decisions-114.json)。2026-12-31 先以一般用戶端取得 403，再用 curl 跟隨 TFDA 公開連結取得正文。依藥證和第 7 節標題核對。保留本文、章節摘要值及觀測時間，不發布原文。藥證異動日期、網頁觀測日、仿單核准版次必須區分，本輪未獨立證明 2025 年適用版次。

- 首版 identity 的 inserts 保留 TFDA 39 原始欄位。428 指有連結的席次。其中 19 個欄位各有多筆，以分號拆開並去重，共 454 個網址。讀取時用 `scripts/atc3_inserts.py` 的 links，或以 expanded 取代 19 個多值欄。R05D-3 已按三個附件重取，排除未拆分的結果。
- 17 席中，15 席可循證號找到網址，另 1 席有商品名和主成分線索，1 席已註銷且缺附件。合計 18 份收件，10 個 HTML、8 份 PDF。PDF 只能驗證收件或取得部分文字。H01A-2 的候選證號未綁定，P03A-3 的第 7 節是儲存方式且成分疑為複方，均停止外推。
- [衛署藥輸字第016066號](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第016066號)提及四環素類及部分 quinolone 的吸收，鋁螯合為機制線索。Aldioxa 的限詞回查沒有直接命中。[衛部藥製字第058589號](https://mcp.fda.gov.tw/exportpdf/衛部藥製字第058589號)有 phenprobamate 類別警示，查到 PMID 25727392 為依賴個案。兩者均未產生直接人體研究配對。
- [衛部菌疫輸字第001214號](https://mcp.fda.gov.tw/exportpdf/衛部菌疫輸字第001214號)明載未做交互作用試驗，與未提供資訊、未有報告、無可讀文字分開標示。不能推定沒有交互作用。

### 申報排名何時需要停止外推

25 個代表品項至少有一項訊號。21 個在 114 年重疊的價格期支付價均為零，3 個 TFDA 43 列出多個成分，15 個 TFDA 36 標示註銷，彼此可能重疊。13 個在 2025 年前註銷，均只有含包裹量，2 個在 2026 年才註銷。例 B022091448 在 2012-04-20 自請註銷，114 年一般醫令量為 0、含包裹量為 6。應查明代碼與申報用途，禁止當成現售證明。

敏感度分析保持相同 188 類、年度量欄與統計名稱，僅納入所有重疊價格期支付價皆明確大於零的 12,405 碼。缺價 20 碼排除，未假定為零。共 440 席，152 類的量、成員或排行有變化，其中 19 類名次或入選名稱改變。此處 440 席與上方唯一藥證對照數碰巧相同，分母不同。含包裹支付的實際申報即使沒有個別支付價仍可能有意義，因此保留首版 459 席，不因條件改變回寫分母。

以 Python 執行 `scripts/atc3_inserts.py 主檔.csv 年申報量.csv TFDA目錄 收件目錄 新檔.json`。收件目錄的 labels 保存按席次命名的 raw 與 json，hits 保存指定夥伴查詢。設定上述四個 PHARMACY_ATC3 環境變數可在暫存選測核對。人工判讀綁定來源摘要，附件或版本變更需另作新判讀。

## 藥動學追查批次 20261231-pk2

[14 組檢索](architecture/atc3/pk-receipts.json)取自 PubMed Search MCP 0.12.0 SDK。每組至多 25 筆，僅核讀選定摘要。[34 個新配對](../src/pharmacy_mcp/data/ddi_batches/20261231-pk1.json)與[四個補充研究結果](../src/pharmacy_mcp/data/ddi_batches/20261231-pk2.json)共 27 篇不重複文獻。[圖譜差異](architecture/audits/ddi-20261231-pk2.json)由 160 到 194 對、171 到 205 條主張、149 到 176 篇文獻，primary_source 配對從 86 到 120。保留[16 項未解議題](architecture/audits/ddi-20261231-actions-pk2.json)。開發資料版 2026.12.31.3。

| 固定分母指標 | 初始 | 前一批 | 本批 |
|---|---:|---:|---:|
| 459 席至少一位夥伴 | 34 | 38 | 48 |
| 459 席至少三位夥伴 | 10 | 16 | 29 |
| 436 個名稱至少三位夥伴 | 10 | 15 | 28 |
| 10 個補充名稱至少三位夥伴 | 7 | 7 | 7 |

[逐席變更](architecture/atc3/progress-114-pk2.json)記錄跨過三位夥伴門檻的 13 席，沒有跌回門檻以下的席次。29 席中 19 席的代表品項欄位相符。此處按名稱導覽，未認定研究適用於特定製品。單一藥品的陰性研究可供查詢，不保證在其他條件下無交互作用。

- 以 `losartan` 和 `fluconazole` 雙向查詢。PMID 9551703 單次給藥後 E-3174 的 AUC 為對照 47%。PMID 9357393 穩態下母藥 AUC 上升 66%，活性代謝物下降 43%。勿用母藥上升推定降壓效果增加。
- 以 `verapamil` 和 `dabigatran etexilate` 查 PMID 22946890。給予前驅藥，量測總 dabigatran。速放提前一小時與緩釋併用的 AUC 增幅分別是 143%、71%。劑量、釋放方式與時序不同。
- PMID 9114903 各自比較 cimetidine、ciprofloxacin 與 theophylline。清除率下降 25%、32%。三藥組下降 41%，不分派給任一兩藥配對，不線性相加。
- PMID 25060604 的 62.5% 指 metformin 降低最高血糖的效應減弱。血中藥物 AUC 未見顯著變化。沒有可將濃度直接換算為個人血糖的參數，本批不啟動四庫推演。
- 限題名的 chlorzoxazone 檢索無結果，應另查其他探針、同義詞及引用文獻。PMID 2273084 以預測的 amiodarone 濃度作對照，不計作第二組獨立實測對照。反向機制及時序仍待查。

重播增量會先重建前一份完整報告，檢查同一份申報量、品項、席次、證據起點及搜尋收件。若分母或前一份報告不符即停止。下次批次可先不帶 `--prior` 產生最新完整報告，再將它當成比較起點。

```sh
d=docs/architecture/atc3
python scripts/atc3_progress.py report "$d/screen-114.json" pk-delta.json --follow "$d/follow-114.json" --through 20261231-pk2 --prior "$d/progress-114.json"
```

## 逐品項對照 TFDA 仿單與人體研究

2026-12-31 針對上述 29 席，以 20261231-pk2 圖譜逐一核對。[收件索引](architecture/atc3/product-114-pk2.json)綁定申報品項、藥證、劑型、原始網址、觀測時間與 SHA-256。[逐席判讀](architecture/atc3/product-114-pk2-review.json)記錄來源差異與下一步。

- 25 份 HTML 核對唯一證號、第 1、3、7 節及「交互作用」標題。2 份 PDF 核對文字中的字號，另讀藥物交互作用段落。PDF 文字命中可能出自其他章節。Tramadol 與 morphine 兩席欠缺唯一藥證，停止歸戶。
- 精確比對英文完整詞，僅明列 rifampicin 與 rifampin 的同義關係。關鍵字只供定位。例如 esomeprazole 不能算作 omeprazole。判讀另核對藥物方向、試驗終點及限制。
- 37 筆品項與夥伴對照，涉及 33 個不重複配對。其中 18 筆僅支持方向，14 筆需區分試驗條件或終點，5 筆另有數值或來源差異。8 席有至少三筆對照，排除來源差異後為 5 席。這些是研究導航數量，尚未確認全部歷史核准版次及試驗製劑。產品適用性驗收仍開放。新發現的 5 筆差異在品項層另列，未改寫既有 16 項圖譜追查。
- [Mirabegron 50 mg 持續錠](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第026216號)仿單第 7 節記載併用 100 mg 時，digoxin AUC 由 16.7 至 19.3 ng·h/mL。兩數直接相除的增幅約 15.6%，同段與 [PMID 27350625](https://pubmed.ncbi.nlm.nih.gov/27350625/) 均報 27%。平均數、估計量及對照是否一致待查。此處僅重算比值，未以模擬選定某一數字。
- Rosuvastatin 併用 ticagrelor 或 fostamatinib、clarithromycin 併用靜脈 midazolam、itraconazole 併用 digoxin 也保留差異。不同試驗、族群、劑量與終點可能導致不同結果，需取得原表及仿單引用文獻。

在 repo 開發環境用下列維護腳本查詢精確健保碼。下列為首批 29 席的示例，後續擴充至 79 席，未擴大已凍結的 MCP 工具介面。輸出的 study_urls 連回 PubMed，sources 連回 TFDA。回傳 clinical_transfer 為 false，缺配對表示未完成對照。上游網址內容日後可能變化。

```sh
python scripts/atc3_product_evidence.py lookup BC21914100
python scripts/atc3_product_evidence.py lookup BC26216100
python scripts/atc3_product_evidence.py lookup AC47370417
```

第一例可查 losartan 的三項研究對照。第二例保留 AUC 差異。第三例為眼用 erythromycin，停止套用全身性藥品的研究。只給成分或部分代碼時回報錯誤。重播使用 `python scripts/atc3_product_evidence.py capture 收件目錄 新檔.json --batch pk2`。本機收件包括按席次和附件序號命名的 json、raw，PDF 另附 pdftotext 文字。設定 PHARMACY_ATC3_PK_LABELS 可在暫存選測重播。每次更新必須另存並重新核對，禁止單憑詞彙命中發表結論。

## 20261231-q3b 研究進度

[46 份完整收件](architecture/atc3/q3-receipts.json)來自 PubMed Search MCP 0.12.0。另一次 aspirin 標題查詢應有 15 筆但只回 14 筆，已排除。改查 aspirin、celecoxib 和血小板，取得全部 6 筆。查詢涵蓋不等於核讀全文。兩批共 20 筆文獻紀錄，依 PMID 去重後 19 篇，含既收 2 篇，另核對兩份全文表格。新增 23 對，[圖譜](architecture/audits/ddi-20261231-q3b.json)共 217 對、193 篇文獻。原有 8 項端點及 8 項訊號[待追查](architecture/audits/ddi-20261231-actions-q3b.json)。

| 固定分母 | pk2 | q3b |
|---|---:|---:|
| 一個以上直接研究夥伴 / 459 席 | 48 | 56 |
| 三個以上 / 459 席 | 29 (6.32%) | 38 (8.28%) |
| 三個以上且品項欄位相符 / 459 席 | 19 | 27 |
| 三個以上 / 436 個名稱 | 28 | 36 |
| 三個以上 / 額外 10 個高風險名稱 | 7 | 8 |

[累計差異](architecture/atc3/progress-114-q3b.json)自 glycemia-review 起算。新增跨門檻的 9 席中，J01M-3 和 S02A-1 的 ofloxacin 共用成分研究，途徑須分開。距 414 席仍差 376 席。計數包含實測無顯著改變，並不表示存在有害作用、已核對適應症或可安全共用。

- PMID 16758263 的 loperamide 併 itraconazole 或 gemfibrozil，AUC 分別為 3.8、2.2 倍。兩者都用時的 12.6 倍只保留在三藥條件。
- PMID 23647409 的單次 rifampin 合併 levothyroxine 提高六小時 T4 AUC。PMID 28081173 在患者加入 rifampin 後發現 TSH 上升。測量時間、端點和族群不同。
- PMID 16952493 是先有 aspirin 治療的患者試驗。PMID 26456703 先用 celecoxib 再加 aspirin 的結果是模型預測，未計入直接人體證據，未用合成驗算替代來源。

```sh
d=docs/architecture/atc3
python scripts/atc3_progress.py report "$d/screen-114.json" q3b-delta.json --follow "$d/follow-114.json" --through 20261231-q3b --prior "$d/progress-114.json"
```

拿掉最後的 `--prior` 及其參數並換新輸出檔即可重建完整逐席未解清單。後續以完整報告作為比較輸入。

## 品項增量與來源差異回查

保留 pk2 版 29 席，另外[核對新達門檻的九席](architecture/atc3/product-114-q3b-review.json)。兩批共 38 席，35 份仿單收件，40 項仿單與研究對照。仍只有 8 席有三項以上對照，扣除來源差異後 5 席。這些數量不能代表已核准版本或個案適用性。

[新增八份收件](architecture/atc3/product-114-q3b.json)中，三份第七節明列目前尚無資訊，一份第七節是儲存條件，另四份可定位交互作用內容。硫酸亞鐵有證號，查無本批仿單連結。未逐字命中、未取得、未列資訊、途徑不合分別保留。舊版 pk2 仍用原收件範圍重播，J01E-1 缺少具體資訊記於逐席判讀。

| 查詢代碼 | 研究對照或停止條件 |
|---|---|
| BC25533100 | Levothyroxine 併 ciprofloxacin 的吸收下降。Rifampin 的單次結果、治療中 TSH 與仿單酵素誘導描述分列。 |
| BC22823100 | 先給緩釋 morphine，兩小時後 gabapentin 600 mg，不能外推單顆 100 mg。 |
| AC47116421 | Ofloxacin 點耳液，不套用口服研究。 |
| BC26216100 | Mirabegron 的 digoxin AUC 差異保留於 source_followups。 |

```sh
python scripts/atc3_product_evidence.py lookup BC25533100
python scripts/atc3_product_evidence.py lookup AC47116421
python scripts/atc3_product_evidence.py capture 收件目錄 增量.json --batch q3b
```

[五項來源差異](architecture/atc3/source-recheck-q3b.json)均再查，全部保持未解。原判讀與追加證據各有圖譜快照。原五篇的全文工具回傳三筆存取提示、一筆缺正文及一筆預覽，均不直接升級為原表。另按 PMID、PMC、表名及 XML 雜湊核對下列兩份原表。

- [PMID 43189242 表 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC13871064/) 的 rosuvastatin 10 和 20 mg 併 ticagrelor，AUCinf 比為 2.26 和 2.35。不能依四捨五入認定仿單引用。
- [PMID 26748647 表 4](https://pmc.ncbi.nlm.nih.gov/articles/PMC4767723/) 的 rosuvastatin 併 fostamatinib，AUCinf 比 195.6%，即增加 95.6%。信賴區間跨過兩倍，無從確認仿單「超過兩倍」的來源。
- PMID 9728893 提供清除率，PMID 8936563 提供給藥後 12 小時濃度。兩者分別無法替代靜脈 AUC 比和峰值。PMID 27350625 尚缺原始統計表。

## 20261231-r1b 直接研究與追查

[45 份查詢收件](architecture/atc3/r1-receipts.json)由 PubMed Search MCP 0.12.0 保留實際查詢、頁面上限、PMID 及雜湊。選讀原始摘要，非系統性綜述。r1 新建 54 對，r1b 補上兩組異質結果。兩批合計新增 41 篇文獻，[圖譜](architecture/audits/ddi-20261231-r1b.json)共 271 對、234 篇，264 對有研究連結。

| 固定分母 | q3b | r1b |
|---|---:|---:|
| 一個以上直接研究夥伴 / 459 席 | 56 | 70 |
| 三個以上 / 459 席 | 38 (8.28%) | 52 (11.33%) |
| 三個以上且品項欄位相符 / 459 席 | 27 | 32 |
| 三個以上 / 436 個名稱 | 36 | 49 |
| 三個以上 / 額外 10 個高風險名稱 | 8 | 10 |

額外名單本期補上 cyclosporine 與 phenytoin，獨立於 459 席。主名單新增 14 席、13 個不同名稱，距 414 席仍差 362 席。Gentamicin 的局部與全身製劑分開處理。PMID 6462107 研究限末期腎病患者非透析日靜注條件，不轉用於外用產品。Gabapentin 的動物試驗 PMID 29551575 未納入。PMID 20573085 兩臂使用 gabapentin enacarbil，分屬前驅藥的配對。

本批兩組未解差異在同一次判讀加入來源及待辦。只有本次附有查核過的差異或已有差異紀錄才可開立訊號追查。兩組均列於 held，[未解清單](architecture/audits/ddi-20261231-actions-r1b.json)共 8 項端點、10 項訊號。

- Aspirin 與 methotrexate。PMID 1747136 觀察到清除率降低。PMID 2273459 全體比較未見差異，排除一名患者才達顯著。需查 ASA 製劑、腎功能及分析集。
- Sucralfate 與 phenytoin。PMID 3840029、3755676 單次給藥的 AUC 下降，PMID 2489199 穩態血中濃度無顯著差異。需核對時距和穩態 AUC。

[固定分母累計差異](architecture/atc3/progress-114-r1b.json)可離線重建。去掉最後的 --prior 與路徑並另選輸出檔可取得全名單。

```sh
d=docs/architecture/atc3
python scripts/atc3_progress.py report "$d/screen-114.json" r1b-delta.json --follow "$d/follow-114.json" --through 20261231-r1b --prior "$d/progress-114.json"
```

## r1b 台灣品項重播

[52 席完整索引](architecture/atc3/product-114-r1b.json)重讀已保存的 35 份仿單及 12 份新增收件。舊版收件時間與檔案雜湊不變。47 份中有 36 份具第 7 節正文、7 份明列目前尚無資訊、2 份未列交互作用標題、2 份為 PDF 文字擷取。正文仍可能誤植，例如 J01D-1 的交互作用章節實際列出感染適應症，停止引用。

[逐席判讀](architecture/atc3/product-114-r1b-review.json)把已檢索夥伴在指定範圍的 109 個詞彙命中分流。分母限候選詞，不能代表已查完仿單所有藥物。相同研究可在雙方產品各自對照。新圖譜要連舊品項一併重播，才看得見後來加入的研究。

| 輸出 | 數量 | 解讀 |
|---|---:|---|
| pairs | 61 | 33 項方向對照、22 項條件或端點不同、6 項來源差異 |
| withheld.pending | 38 | 有直接研究，品項、途徑或研究條件待核 |
| withheld.unresolved | 8 | 研究有未解差異，保留全部相關 PMID |
| withheld.no_matched_study | 2 | 本輪沒查到相符的原藥人體研究，保留查詢代碼 |

表格的 withheld 分類為各夥伴的 status 值。12 席有三項以上對照，排除來源差異後剩 9 席，皆限研究導航。第六項[來源差異](architecture/atc3/source-recheck-r1b.json)為 aspirin 與 digoxin，仿單記載腎排除減少，PMID 7116757 的 8 人單次試驗未見變化。PMID 3204049 為貓且另有藥物及飲食介入，PMID 19940604 僅為用藥分布，均不能用於裁定。舊五項追查保留原圖譜快照。

```sh
python scripts/atc3_product_evidence.py lookup AC373441G0
python scripts/atc3_product_evidence.py lookup BC22823100
python scripts/atc3_product_evidence.py lookup BC28235100
python scripts/atc3_product_evidence.py capture 收件目錄 新檔.json --batch r1b
```

第一例可查 aspirin 與 probenecid、digoxin 的對照，以及 methotrexate 的兩篇未解研究。第二例 gabapentin 仿單列有 cimetidine 和 probenecid，僅收為待查。第三例 abrocitinib 以游離母藥及兩種活性代謝物的效價調整後總暴露比較四個夥伴。既有研究足以查核端點，無需用合成模型裁定。維護工具的 capture 支援 pk2、q3b 和 r1b，預設 r1b。lookup 採最新完整快照。

## r1b 的 38 項待核對照

[追加判讀](architecture/atc3/product-114-r1b-adjudicated.json)綁定既有索引、原判讀、品項對照與仿單雜湊。lookup 先檢查原始 109 筆分類，再套用本次對照。38 項 pending 已逐一檢視。每項保留所有命中 PMID，首次引用由 pmid 顯示，多篇時查看 pmids。產品層與成分研究層分開計算。

| 產品對照 | 原判讀 | 追加後 |
|---|---:|---:|
| 有研究對照的命中 / 109 | 61 | 99 |
| 有三項對照的品項 / 52 | 12 | 16 |
| 排除來源差異後仍有三項 / 52 | 9 | 14 |
| 未解研究差異及缺證 | 8 + 2 | 8 + 2 |

99 項包括 47 項方向對照、46 項不同條件或端點、6 項來源差異。沒有因此增加研究配對、核准版次或臨床適用性。保留原始「review」欄位，另以 ingredient_review 列出 7 個只在成分文字出現差異的健保碼之登記成分、劑型、鹽型或含量基準。對應僅限特定證號、品項與核對段落。缺證號、劑型不合、其他警示或未列強度均不得沿用。

- `python scripts/atc3_product_evidence.py lookup AC38747100` 可見 ciprofloxacin 水合鹽 291 mg 和成分 250 mg 的標示基準，以及與 theophylline 併用時兩個不同族群的 PMID。
- `python scripts/atc3_product_evidence.py lookup BC09554100` 可見 digoxin 的 14 項新增對照。重播只核對 PDF 藥物交互作用標題至下一個標題的文字與雜湊。既有 acarbose、erythromycin 差異仍在 withheld。
- `python scripts/atc3_product_evidence.py lookup AB46283100` 的 loperamide AUC 為對照 3.8 倍，另加 gemfibrozil 的三藥臂 12.6 倍不歸入雙藥效果。

本機收件重播沿用 PHARMACY_ATC3_PK_LABELS。缺少原件時可驗證版次、來源索引與逐對 PMID，不宣稱再讀過正文。

## 20261231-r2 研究進度

從 [29 組 PubMed 查詢收件](architecture/atc3/r2-receipts.json)核讀選定摘要，[新增 33 對與 26 篇](architecture/audits/ddi-20261231-r2.json)。圖譜 304 對、260 篇、297 對有研究連結。原有 8 項端點與 10 項訊號持續[追查](architecture/audits/ddi-20261231-actions-r2.json)。

| 固定分母 | r1b | r2 |
|---|---:|---:|
| 一個以上直接研究夥伴 / 459 席 | 70 | 77 |
| 三個以上 / 459 席 | 52 (11.33%) | 61 (13.29%) |
| 三個以上且代表欄位相符 / 459 席 | 32 | 36 |
| 三個以上 / 436 名稱 | 49 | 57 |
| 三個以上 / 10 高風險補充名稱 | 10 | 10 |

[逐席累計差異](architecture/atc3/progress-114-r2.json)採相同基線。重播時指定 `--through 20261231-r2`，以 progress-114.json 作為 --prior。距 414 席仍差 353 席。A01A-2 與 H02A-2 同為 dexamethasone，名稱只計一次。含前驅藥 fosaprepitant 與 aprepitant 兩種給藥實體的研究，另有 itraconazole 及 phenytoin。夥伴計數不代表獨立作用路徑數。

- PMID 6499354 的 metoclopramide 併 digoxin，錠劑 24 小時 AUC 下降，膠囊未見顯著差異。劑量也不同，不能只歸因於劑型。
- PMID 10741623 的 diltiazem 併 methylprednisolone，總 AUC 比 2.6，12–23 小時 AUC 比 28.2，時窗不可互換。
- PMID 10935688 的短期 ritonavir 試驗，triazolam 清除率小於對照 4%，zolpidem 為對照 78%。前者為上界，後者為點估計，不能用同類藥替代觀測結果。
- PMID 29381826 分別觀察 itraconazole 及 rifampin 對 osimertinib 的影響，後者的穩態 AUC 為對照 22%。不同試驗、時間及劑量不疊加推算。

## r2 代表品項與藥動學表格

[61 席索引](architecture/atc3/product-114-r2.json)承接原 47 份收件，另取得 8 份。以相同證號、健保碼及原始雜湊核對舊品項。[新增判讀](architecture/atc3/product-114-r2-review.json)接續 r1b 的逐筆覆核。HTML 的 scope 描述第 7 節，section_hits 區分第 7 節及標題為「藥物動力學特性」的第 11 節。同品項同夥伴只計一次。PDF 仍須逐筆查印刷章節。命中不自動升級為證據。

| 指標 | r1b | r2 |
|---|---:|---:|
| 進入仿單調查 / 459 席 | 52 | 61 |
| 有至少三項對照 / 459 席 | 16 (3.49%) | 19 (4.14%) |
| 排除來源差異後仍有三項 / 459 席 | 14 (3.05%) | 17 (3.70%) |
| 命中 / 已對照 / 暫停 | 109 / 99 / 10 | 133 / 123 / 10 |
| 方向對照 / 條件有別 / 來源差異 | 47 / 46 / 6 | 59 / 56 / 8 |

24 項新增對照中，12 項只在第 11 節命中。另有六個新席次沒有具名對照，含藥證不唯一的 zolpidem、僅提 Digitalis 類別的 metoclopramide、口內膏與三個全身用類固醇品項。沒有因此補入其他劑型的結果。19 席與 17 席仍須查核准版次、引用、研究對象及適用性。

```sh
python scripts/atc3_product_evidence.py capture .cache/atc3/pklabels /tmp/product-replay-r2.json --batch r2
python scripts/atc3_product_evidence.py lookup BC26968100
python scripts/atc3_product_evidence.py lookup BC25350100
python scripts/atc3_product_evidence.py lookup BC22543100
```

重建索引需本機原始收件及空白輸出路徑。精確健保碼查詢可直接讀取庫內摘要。BC26968100 查到五個具名夥伴，注意 osimertinib 可能為受影響藥或影響其他藥物的一方。

另兩碼可重播[新增來源差異](architecture/atc3/source-recheck-r2.json)。[兩次定向回查](architecture/atc3/r2-recheck-receipts.json)各取得兩筆，分別排除非人體研究和模型預測。兩篇人體研究的全文回應均為存取通知，只採摘要。無法確認是否同一試驗或翻譯問題，不能以模擬裁決。

- BC25350100 與 itraconazole 的表格列 pitavastatin 峰值上升 22%，[PMID 27121674](https://pubmed.ncbi.nlm.nih.gov/27121674/) 則從 63.8 降至 49.5 ng/mL。核對原廠表格、箭頭與代謝物欄位。
- BC22543100 與 ketoconazole 的仿單寫 quetiapine 峰值上升 335%，[PMID 16390352](https://pubmed.ncbi.nlm.nih.gov/16390352/) 報告比值 3.35，約等於上升 235%。待核對倍數定義及原廠用詞。

## 20261231-r3 研究進度

[五組收件](architecture/atc3/r3-receipts.json)共回傳 66 筆，選讀原始摘要。[八組新增配對](architecture/audits/ddi-20261231-r3.json)來自七篇人體研究。圖譜 312 對、323 條主張、267 篇文獻，305 對有研究連結。[追查清單](architecture/audits/ddi-20261231-actions-r3.json)仍有 8 項端點、10 項訊號。以 `--through 20261231-r3` 和原 progress-114.json 重播[固定分母差異](architecture/atc3/progress-114-r3.json)。

| 指標 | r2 | r3 |
|---|---:|---:|
| 有至少一位研究夥伴 / 459 席 | 77 | 77 |
| 有至少三位 / 459 席 | 61 (13.29%) | 66 (14.38%) |
| 三位以上且代表品項欄位相符 / 459 席 | 36 | 39 |
| 三位以上 / 436 名稱 | 57 | 61 |
| 三位以上 / 10 高風險補充名稱 | 10 | 10 |

- PMID 6488678 與 6822025 研究靜脈 lidocaine。前者同時觀測肝血流及內在清除率。D04A-2 貼片與 N01B-1 注射劑共用一個成分名稱，不能把輸注證據外推到貼片。
- PMID 33962762 口服 roxadustat 併 calcium acetate，AUC 同服降幅 46%，提早一小時降幅 31%，延後一至三小時降幅 14–18%。保留各時距，未推定其他磷結合劑的效應。
- PMID 9695719 以不同族群比較 chlorzoxazone 暴露，保留飲酒史與 CYP2E1 誘導的混雜可能。未改動 midazolam 的差異。
- PMID 2328562、9150070、10606360 研究 methotrexate 與三種 NSAID。短期未見顯著藥動學差異不排除高劑量、長期或腎功能異常時的風險，未解除 aspirin 的未解結果。
- [Noscapine 三筆缺證](architecture/atc3/r3-noscapine-review.json)無摘要且全文只回存取通知。保留兩個探針夥伴。待取得病例時追查 INR、抗凝血藥、時序及其他暴露。

## r3 代表品項增量重播

[差異索引](architecture/atc3/product-114-r3.json)保存新達門檻的五席與研究清單異動的 M01A-3。[判讀](architecture/atc3/product-114-r3-review.json)繫結 r2 判讀及本次索引雜湊。重播會從研究清單重新計算變動席次，舊品項須維持原檔雜湊。此批 capture 僅輸出六席差異，lookup 會合併舊版資料。原件及擷取文字僅留本機。

```sh
python scripts/atc3_product_evidence.py capture .cache/atc3/pklabels /tmp/product-replay-r3.json --batch r3
python scripts/atc3_product_evidence.py lookup AC49320382
python scripts/atc3_product_evidence.py lookup BC23177100
python scripts/atc3_product_evidence.py lookup BC22726100
```

- AC49320382 貼片兩份及 A038279238 注射劑一份 PDF 無擷取文字。AC058131G0 的兩份 PDF 有文字但未核實證號。這五份只保留收件，不提供配對。AC367941G0 第 7 節可讀，未命中本批具名夥伴。
- BC23177100 的 celecoxib 仿單同時記載 NSAID 類別風險及 methotrexate 藥動學，與 PMID 10606360 的短期研究分層呈現。BC22726100 的 methotrexate 仿單列出 aspirin，原兩篇未解研究仍暫停。
- 61 → 66 席，55 → 62 份收件。133 → 135 項具名命中，123 → 124 項對照，10 → 11 項暫停。來源差異維持 8 項。三項對照仍為 19/459 席，扣除來源差異為 17/459 席。以上均未認定臨床適用性。

## 20261231-r4 研究進度

[檢索收件](architecture/atc3/r4-receipts.json)沿用 6 組 r2 查詢，新增 18 組 PubMed Search MCP 查詢。16 組有入選研究，其餘保留檢索紀錄。核讀選定摘要後，[新增 39 組配對與 30 篇文獻](architecture/audits/ddi-20261231-r4.json)。圖譜 351 對、362 條主張、297 篇文獻，344 對有研究連結。原有 [8 個研究端點與 10 項訊號](architecture/audits/ddi-20261231-actions-r4.json)繼續追查。以 `--through 20261231-r4` 與原始 progress-114.json 重播[逐席累計差異](architecture/atc3/progress-114-r4.json)。

| 指標 | r3 | r4 |
|---|---:|---:|
| 一個以上研究夥伴 / 459 席 | 77 | 89 |
| 三個以上 / 459 席 | 66 (14.38%) | 79 (17.21%) |
| 三個以上且代表欄位相符 / 459 席 | 39 | 49 |
| 三個以上 / 436 名稱 | 61 | 72 |
| 三個以上 / 10 補充名稱 | 10 | 10 |

新增名稱為 amlodipine、budesonide、enzalutamide、febuxostat、fentanyl、praziquantel、propranolol、tacrolimus、tamoxifen、topiramate、valsartan。Budesonide 及 tacrolimus 各有兩席。計數依成分，劑型與途徑須另核實。

- PMID 31152598 的 voriconazole 併用研究中，緩釋及速放 tacrolimus 的 AUC 比各為 2.62 及 6.02。PMID 23438946 的 amlodipine 研究依 CYP3A5 表現型分層，不能互換試驗或外推軟膏。
- PMID 25929560 同時報告 enzalutamide 作為受影響藥及誘導劑的兩種研究。抑制試驗報告母藥與活性代謝物的合計，誘導試驗分開記錄受質，包含 S-warfarin。不能合併推導其他併用組合。
- PMID 2459525 血中濃度單位不一致，僅錄腎清除率。PMID 16097365 已有暴露研究，未用它回答肌病終點。PMID 31953533 中 fluconazole 組招募不足，PMID 14652237 的 quinidine 組僅有體外資料，皆未計入直接人體研究。

## r4 品項與來源差異

[差異索引](architecture/atc3/product-114-r4.json)涵蓋 13 個新席次與 12 個研究夥伴清單改變的舊席次。以 r2 完整索引及 r3、r4 差異依序重建。[判讀](architecture/atc3/product-114-r4-review.json)逐版檢查前版雜湊、健保碼、原件及章節。舊版查核僅使用截至該批次的追查。第 7 節尾端的不可見字元不影響「目前尚無資訊」判讀，章節雜湊仍使用原始擷取文字。

| 指標 | r3 | r4 |
|---|---:|---:|
| 品項 / 收件 | 66 / 62 | 79 / 74 |
| 具名命中 / 已對照 / 暫停 | 135 / 124 / 11 | 165 / 153 / 12 |
| 對照中有來源差異 | 8 | 12 |
| 三項對照 / 459 席 | 19 (4.14%) | 24 (5.23%) |
| 排除來源差異後仍有三項 / 459 席 | 17 (3.70%) | 21 (4.58%) |

74 份收件包括 3 份 PDF 沒有擷取文字及 3 份 PDF 未從文字核實證號。12 項暫停包含 9 項研究未解、2 項沒有相符研究及 1 項途徑不符。相同研究在兩個品項的判讀各計一次，研究圖譜仍以不重複配對計數。

```sh
python scripts/atc3_product_evidence.py capture .cache/atc3/pklabels /tmp/product-replay-r4.json --batch r4
python scripts/atc3_product_evidence.py lookup BC23346329
python scripts/atc3_product_evidence.py lookup BC22043100
python scripts/atc3_product_evidence.py lookup BC22509100
```

BC23346329 軟膏雖在仿單提及 ketoconazole，PMID 9246018 只研究口服和靜脈 tacrolimus。查詢會顯示 route_mismatch。BC22043100 膠囊另列研究，不轉用至軟膏。AC44332229 未能唯一對應藥證。BC22049109 吸入用懸浮劑的 PDF 文字無法可靠辨讀。兩者均暫停。

[四項新增來源差異](architecture/atc3/source-recheck-r4.json)分別有[定向檢索收件](architecture/atc3/r4-recheck-receipts.json)。兩次全文請求僅取得存取通知，兩次無本文。皆維持摘要等級，暫無相同條件的完整數值可供四庫驗算。

| 健保碼 | 研究 | 未解項目 |
|---|---|---|
| BC27006100 | [10945311](https://pubmed.ncbi.nlm.nih.gov/10945311/) | Budesonide 合併 ketoconazole 的 AUC，仿單八倍，口服 3 mg 同服研究 6.5 倍。須查仿單引用劑型及時距。 |
| BC23646100 | [17987285](https://pubmed.ncbi.nlm.nih.gov/17987285/) | Voriconazole 併 fentanyl 的 AUC 比 1.34 與 1.4。須查積分時窗、精度與統計量。 |
| BC25427100 | [22541837](https://pubmed.ncbi.nlm.nih.gov/22541837/) | Febuxostat 併 theophylline，仿單列峰值與 AUC 增加 6%、6.5%，摘要中心值比為 1.03、1.04。須查平均方式。 |
| BC22509100 | [25219351](https://pubmed.ncbi.nlm.nih.gov/25219351/) | Metformin 暴露結果相符。反向 topiramate 清除率在仿單下降，在研究依歷史對照略升，缺同期單用對照。 |

## r4 尚缺配對的文獻閱讀清單

[清單](architecture/atc3/triage-114-r4.json)列出 364 個名稱、380 席。其中 370 席仍無直接研究夥伴，10 席已有一或兩個。每個名稱只處理一次，保留所有席次。needed 表示還缺的夥伴數，search 指向初篩或二輪收件代號，不能當作席次編號。重建需要固定版本的本機 PubMed 收件。

```sh
python scripts/atc3_triage.py docs/architecture/atc3/progress-114-r4.json .cache/atc3 /tmp/triage-r4.json
```

| 下一步 | 席次 | 工作方式 |
|---|---:|---|
| 核讀摘要 | 124 | 先看有兩個具名成分的題名，再看摘要共現。確認是否有單藥對照、可歸因的人體端點及藥物實體。 |
| 先取摘要 | 28 | 由 PMID 經 PubMed Search MCP 取詳情。摘要片段不算完整摘要。 |
| 查名稱及其他夥伴 | 211 | 有檢索回應，精確共現規則未選出候選。查鹽型、舊名、仿單引文、其他未收錄夥伴及被過濾的混合研究。 |
| 查其他來源 | 17 | 初篩與追查都無結果，回到原廠、監管文件及其他名稱。 |

本輪以初篩及零命中追查為檢索範圍，研究狀態則取自 r4。先核對圖譜差異、原始收件雜湊及 PMID 順序。字典取自該輪統計名稱及已知研究夥伴，優先完整長名稱，跳過已收錄及待釐清的配對。題名或摘要可能只是列舉比較藥、引用背景或討論測量方法。研究類型與模型詞彙過濾用於安排閱讀順序，可能漏掉同時有人體試驗的研究。原始收件仍可追查。

例如 C02K-2 的 macitentan 可從 C02K-1 收件查 [PMID 22189899](https://pubmed.ncbi.nlm.nih.gov/22189899/)，分開檢視 cyclosporine 及 rifampin。R05D-2 的 noscapine 搜尋結果有人體微粒體研究，不能直接計為病人合用 warfarin 的臨床終點。清單不寫入圖譜，不代表調查完成或合用安全。

## 20261231-r5b 原始研究與衝突

由 r4 閱讀清單選出[十組原始收件](architecture/atc3/r5-receipts.json)，沿用初篩的 PubMed Search MCP 檢索與摘要指紋。以 [r5](../src/pharmacy_mcp/data/ddi_batches/20261231-r5.json) 建立配對，接續 [r5b](../src/pharmacy_mcp/data/ddi_batches/20261231-r5b.json) 逐筆對照衝突。兩者一起發布，重播指定 `--through 20261231-r5b`，對照原 progress-114.json。[圖譜差異](architecture/audits/ddi-20261231-r5b.json)增加 42 對及 34 篇，累計 393 對、404 條主張、331 篇，其中 386 對有研究連結。三組新增差異均不計直接夥伴。

| 固定分母 | r4 | r5b |
|---|---:|---:|
| 至少一位直接研究夥伴 / 459 席 | 89 | 103 |
| 至少三位 / 459 席 | 79 (17.21%) | 92 (20.04%) |
| 三位以上且代表品項欄位相符 / 459 席 | 49 | 57 |
| 三位以上 / 436 名稱 | 72 | 82 |
| 三位以上 / 10 高風險補充名稱 | 10 | 10 |

[逐席差異](architecture/atc3/progress-114-r5b.json)所列 metronidazole 分布於四席，注射、外用及其他途徑不能共用人體試驗的效應量。Flurbiprofen axetil 沒有按母藥登錄，複方制酸劑未拆為單一鹽類證據。PMID 29561515 的 amikacin 單用峰值中位數低於摘要所列四分位距下界，保留疼痛及 AUC，峰值待查。

[未解問題](architecture/audits/ddi-20261231-actions-r5b.json)有 8 個端點及 13 項訊號。本批尚無一致實驗條件，不能用四庫模擬裁決差異。

| 配對 | 原始研究 | 尚待核實 |
|---|---|---|
| Bumetanide 與 probenecid | [6641097](https://pubmed.ncbi.nlm.nih.gov/6641097/) 在持續輸注後加藥，尿流量降至對照 47%。[7338575](https://pubmed.ncbi.nlm.nih.gov/7338575/) 先預處理未見同樣改變。 | 腎小管分泌、時序、尿液收集時窗 |
| Bumetanide 與 metolazone | [4031114](https://pubmed.ncbi.nlm.nih.gov/4031114/) 合用未超過單用日總和，[3981464](https://pubmed.ncbi.nlm.nih.gov/3981464/) 在兩種飲食鈉狀態均見超加成排鈉。 | 基線校正、洗除期、鈉攝取與排出量 |
| Metronidazole 與 phenytoin | [3360972](https://pubmed.ncbi.nlm.nih.gov/3360972/) 靜注清除率降低，[3979002](https://pubmed.ncbi.nlm.nih.gov/3979002/) 口服試驗未見變化。 | 途徑、末次給藥、自由濃度及清除率定義 |

[重排閱讀清單](architecture/atc3/triage-114-r5b.json)尚有 354 名稱、367 席。111 席有候選摘要、29 席需取摘要、210 席需查其他名稱或夥伴、17 席需另查來源。字典隨新增研究夥伴擴展，dextrose 由未匹配轉為待取摘要，沒有增加研究配對。重播使用 `python scripts/atc3_triage.py docs/architecture/atc3/progress-114-r5b.json .cache/atc3 /tmp/triage-r5b.json`。

### r5b 品名核查與產品對照

用相同年度健保主檔與 TFDA 第 36 表重播[九筆品名差異](architecture/atc3/title-114-r5b.json)。五筆僅差中英文引號，一筆 BC26536100 的兩個品名在同一位置分別顯示問號與註冊商標。此例僅限該碼及兩個完整字串。AB318961G0 的 30MG 與 3OMG、AC324951G0 的英文詞序、BC25021100 的單位與成分標示仍待查。原始品項狀態保持不變。只有另核對許可證、單一成分、劑型、含量及仿單第 1、3 節的兩個品項增加對照。

[27 席異動收件](architecture/atc3/product-114-r5b.json)包括重新檢索的 14 席與新增 13 席。比對[本輪逐席結果](architecture/atc3/product-114-r5b-review.json)後，累計 79 → 92 席、74 → 90 份仿單、153 → 159 項對照。至少三項對照從 24 增至 25 席，排除 12 項來源差異後從 21 增至 22 席。另有 15 項暫停，不計入對照。七份 PDF 無法確認證號，其中四份未抽得文字。觀測日與檔案雜湊只識別取得的文件，尚未核定生效版本。

- BC26536100 的第 7 節列出兩項強效 CYP3A4 調節劑警語。第 11 節另有三個研究夥伴，逐對記錄章節雜湊。單次給藥[研究](https://pubmed.ncbi.nlm.nih.gov/23568224/)的劑量討論不解除仿單警語，母藥與活性代謝物也不能合併計算。
- AC50254100 每錠 0.5 mg，合併 furosemide 的[試驗](https://pubmed.ncbi.nlm.nih.gov/3935455/)用了 2.5 mg。不能由排鈉幅度換算單錠事件率。
- BC25021100 兩份 PDF 都有 loperamide，合併為一個待查項。口服 400 µg 的[研究](https://pubmed.ncbi.nlm.nih.gov/10424324/)未核對至這個 60 µg 凍晶口溶錠。AC26817255 與 AC09587100 各保留兩篇 phenytoin 研究。不同途徑或分析物不能以四庫驗算消除差異。

保留本機來源時可重建到新路徑。缺少原件時仍可用最後兩行查閱已封存的研究條件與停止理由。

```sh
python scripts/atc3_identity.py "$PHARMACY_ATC3_MASTER" "$PHARMACY_ATC3_TFDA" /tmp/title-r5b.json --titles
python scripts/atc3_product_evidence.py capture .cache/atc3/pklabels /tmp/product-r5b.json --batch r5b
python scripts/atc3_product_evidence.py lookup BC26536100
python scripts/atc3_product_evidence.py lookup BC25021100
```

### r6 直接研究與代表產品

本輪重用[八份初篩收件](architecture/atc3/r6-receipts.json)，[26 組配對](../src/pharmacy_mcp/data/ddi_batches/20261231-r6.json)來自 19 篇人體研究。[累計](architecture/audits/ddi-20261231-r6.json)419 對、430 條主張、350 篇文獻，412 對附研究連結。[待查清單](architecture/atc3/triage-114-r6.json)尚有 347 個名稱、359 席，含 103 席可讀摘要、29 席待取摘要、210 席待查其他名稱或夥伴、17 席待追其他來源。

| 固定分母與門檻 | r5b | [r6](architecture/atc3/progress-114-r6.json) |
|---|---:|---:|
| 至少一位直接研究夥伴 / 459 | 103 | 112 |
| 至少三位直接研究夥伴 / 459 | 92 | 100 |
| 同時符合凍結身分欄位 / 459 | 57 | 64 |
| 至少三位直接研究夥伴的名稱 / 436 | 82 | 89 |
| 高風險補充 / 10 | 10 | 10 |
| 至少三項產品對照，排除來源差異 / 459 | 22 | 23 |

[18 席研究變動](architecture/atc3/product-114-r6.json)中新增八席，取得七份仿單。累計 97 份收件、164 項對照、12 項來源差異、15 項暫停。[逐席紀錄](architecture/atc3/product-114-r6-review.json)保留研究條件。資料凍結後的品項狀態另行查核。

- 同名不同產品仍分席。Chloramphenicol 膠囊 A024390100 已註銷且無仿單連結，須核對生效日期。點眼液 AC44483421 沒有特定交互作用資訊，需查成分拼字。兩者均不沿用[兒科靜脈研究](https://pubmed.ncbi.nlm.nih.gov/7177912/)推定產品效應。[另一研究](https://pubmed.ncbi.nlm.nih.gov/3789791/)提及 acetaminophen 相關文獻不一致，待找出原始比較研究，未納入本輪。
- BC27029100 的三項對照來自[同一篇文章](https://pubmed.ncbi.nlm.nih.gov/22445438/)中的不同併藥組。台灣單方每錠 2 mg，試驗為 dienogest 3 mg 加 estradiol valerate 2 mg。保留分析物及複方限制，無法以算術比例推定單方劑量反應。
- [Dicloxacillin 研究](https://pubmed.ncbi.nlm.nih.gov/39160000/)中的 amoxicillin 為比較藥，未建立兩者併用的配對。Dabigatran AUC 兩個時間點的區間均跨 1，保留方向未定。[Glipizide 試驗](https://pubmed.ncbi.nlm.nih.gov/1988239/)只有早期暴露升高，不能依此推算全程變化。
- AB46283100 的第 7 節明列 domperidone 併用禁忌。[人體研究](https://pubmed.ncbi.nlm.nih.gov/22418831/)測量藥物暴露與泌乳激素反應，不能據此估算心律不整事件率。AB339471G0 仿單對全身性 azole 的類別警示不重複計為具名研究對照。

沿用前面程序指定 `--through 20261231-r6`。離線重播及精確健保碼查詢如下。

```sh
python scripts/atc3_triage.py docs/architecture/atc3/progress-114-r6.json .cache/atc3 /tmp/triage-r6.json
python scripts/atc3_product_evidence.py capture .cache/atc3/pklabels /tmp/product-r6.json --batch r6
python scripts/atc3_product_evidence.py lookup A024390100
python scripts/atc3_product_evidence.py lookup BC27029100
```

### r7b 部分涵蓋名稱的再檢索

[16 份檢索收件](architecture/atc3/r7-receipts.json)含 11 次追查與五次擴充。依 [r7](../src/pharmacy_mcp/data/ddi_batches/20261231-r7.json) 及 [r7b](../src/pharmacy_mcp/data/ddi_batches/20261231-r7b.json) 順序合併，重播時指定 `--through 20261231-r7b`。本輪[增加 33 對及 34 篇](architecture/audits/ddi-20261231-r7b.json)，累計 452 對、463 條主張、384 篇，445 對有研究連結。[待查](architecture/audits/ddi-20261231-actions-r7b.json)仍有八個端點與 15 項訊號。

| 固定分母 | r6 | [r7b](architecture/atc3/progress-114-r7b.json) |
|---|---:|---:|
| 至少一個直接研究夥伴 / 459 | 112 | 119 |
| 至少三個直接研究夥伴 / 459 | 100 | 111 |
| 同時符合凍結身分欄位 / 459 | 64 | 72 |
| 至少三個直接研究夥伴的名稱 / 436 | 89 | 98 |
| 高風險補充 / 10 | 10 | 10 |

- Chloramphenicol 與 acetaminophen 的[五名兒童前後比較](https://pubmed.ncbi.nlm.nih.gov/3789791/)見清除率增加，[發燒患童組間比較](https://pubmed.ncbi.nlm.nih.gov/4009329/)及[成人口服試驗](https://pubmed.ncbi.nlm.nih.gov/2713219/)未見相應顯著差異。保留途徑、酯類水解及採樣時序待查。
- Docetaxel 與 ketoconazole 的[乳癌試驗間比較](https://pubmed.ncbi.nlm.nih.gov/20430905/)和[前列腺癌劑量遞增試驗](https://pubmed.ncbi.nlm.nih.gov/14584067/)結果不同。[排泄研究](https://pubmed.ncbi.nlm.nih.gov/17256132/)的糞中原形藥比例不能代替全身清除率。兩組差異均暫停計分，未以四庫推算消除異質性。
- Spironolactone 與 digoxin 增列[血漿濃度研究](https://pubmed.ncbi.nlm.nih.gov/679595/)，不能驗證特定百分比。[檢測平台偏差](https://pubmed.ncbi.nlm.nih.gov/11861441/)與[腎清除率](https://pubmed.ncbi.nlm.nih.gov/1606994/)各列不同端點。[PATENT PLUS](https://pubmed.ncbi.nlm.nih.gov/25657022/)的短期血壓結果不能抵銷延長期低血壓停藥訊號及論文明列的併用禁忌。

[348 席閱讀清單](architecture/atc3/triage-114-r7b.json)有 338 個名稱。Dyphylline 相關研究須排除同一 probenecid 夥伴及非人體結論。Thiamine 須區分內生性排泄與實際併用。Pramipexole 與 amisulpride 的摘要未分列合併組效應。Zinc sulfate 與 penicillamine 的比較組不能當併藥。這些檢索不自動增加涵蓋率。

```sh
python scripts/atc3_triage.py docs/architecture/atc3/progress-114-r7b.json .cache/atc3 /tmp/triage-r7b.json
```

### r7c 核查注射劑、中文夥伴與死亡歸因

本輪[兩份檢索收件](architecture/atc3/r7c-receipts.json)補上[四篇研究](../src/pharmacy_mcp/data/ddi_batches/20261231-r7c.json)。[累計 388 篇、452 對](architecture/audits/ddi-20261231-r7c.json)。七篇 docetaxel 與 ketoconazole 研究仍有條件差異，[直接證據](architecture/atc3/progress-114-r7c.json)維持 111/459，[待查名單](architecture/atc3/triage-114-r7c.json)維持 348 席。重播請指定 `--through 20261231-r7c`。

[20 席異動](architecture/atc3/product-114-r7c.json)涵蓋 11 席新代表及九席舊代表。[逐席審查](architecture/atc3/product-114-r7c-review.json)使仿單收件 97 → 110 份，對照 164 → 174 項，來源差異 12 → 13 項，另有 19 項暫停。至少三項對照 26 → 27 席，排除來源差異後 23 → 24 席。七份 PDF 無可讀文字，另四份未核實證號。重播會重新核對過往採用的 PMID，研究被撤出直接證據或差異清單改變時須重新審查。

| 健保碼 | 可重播的查核結果 | 停止條件 |
|---|---|---|
| BC25289209 | 注射劑以第 1、3、7 節核對。台灣仿單記載七人清除率降 49%，與 [200 mg 抑制劑組研究](https://pubmed.ncbi.nlm.nih.gov/15116057/)相符。[另七人試驗](https://pubmed.ncbi.nlm.nih.gov/16775418/)以較高劑量得到 50%。 | 未證實原始引用。另有[歷史對照](https://pubmed.ncbi.nlm.nih.gov/17909805/)及[每週療程](https://pubmed.ncbi.nlm.nih.gov/20399458/)，不可合併為固定劑量調整。保留 prednisone、carboplatin 的獨立結果。 |
| BB26414100 | 第 7 節同時有乙醯水楊酸和阿斯匹靈，兩名稱只算一項。氫氧化鋁與氫氧化鎂合劑也只算一項。中文對應限定許可證及該節雜湊。 | [死亡事件追查](architecture/atc3/source-recheck-r7c.json)保留仿單一例可能相關、延長期三例研究者未歸因。無逐例對照，不能加總。全文請求只得到存取通知。兩邊均保留 sildenafil 併用禁忌。 |
| AC415451G0、BC23518100 | 前者三份 PDF 僅一份可讀，後者已註銷且第二份 PDF 未核實證號。 | 不選擇性採用可讀檔案當成現行仿單。 |
| BC225015FR | 52 mg 子宮內避孕器與口服或皮下植入的暴露條件不同。 | 不換算其他途徑的濃度或避孕效果。 |

```sh
python scripts/atc3_triage.py docs/architecture/atc3/progress-114-r7c.json .cache/atc3 /tmp/triage-r7c.json
python scripts/atc3_product_evidence.py capture .cache/atc3/pklabels /tmp/product-r7c.json --batch r7c
python scripts/atc3_product_evidence.py lookup BC25289209
python scripts/atc3_product_evidence.py lookup BB26414100
```

## 20261231-r8b 直接研究與暫停條件

[28 份 PubMed Search MCP 收件](architecture/atc3/r8-receipts.json)共 503 筆、495 個不同 PMID。首輪 dipyridamole 回收不足，另以臨床條件檢索，不採缺頁結果。[第一批](../src/pharmacy_mcp/data/ddi_batches/20261231-r8.json)與[追查批](../src/pharmacy_mcp/data/ddi_batches/20261231-r8b.json)共涉及 65 篇，含既有 PMID 2911842。[圖譜變化](architecture/audits/ddi-20261231-r8b.json)為 452 → 533 對、388 → 452 篇，原來 445 對有文獻者均保留。

| [同分母重播](architecture/atc3/progress-114-r8b.json) | r7c | r8b |
|---|---:|---:|
| 至少一位直接研究夥伴 | 119/459 | 135/459 |
| 至少三位直接研究夥伴 | 111/459（24.18%） | 128/459（27.89%） |
| 同時符合代表品項欄位 | 72/459 | 85/459 |
| 依名稱去重後至少三位 | 98/436 | 115/436 |

同一篇可含多個配對，同一對可含多篇。例見 [PMID 21480191](https://pubmed.ncbi.nlm.nih.gov/21480191/)，六項獨立併用試驗僅記錄摘要報告的比值下界，未從例外組 azithromycin 推定安全。[PMID 16007523](https://pubmed.ncbi.nlm.nih.gov/16007523/) 的 RR 9.1 比較同期用藥組內有無基線腎功能受損，無法當作兩藥合用的風險倍數。兒童和成人、分時和同服、總濃度和臨床事件均須分讀。無顯著差異只表示該條件下有直接研究。

[差異待查](architecture/audits/ddi-20261231-actions-r8b.json)增加五組。Propafenone 與 digoxin 的腎清除率、famotidine 與 theophylline 的排除速度有研究差異。Doxazosin 與 tadalafil 分開單次高劑量及較低日劑量。Levofloxacin 與 warfarin 的維持治療病例、與 theophylline 的三藥病例均與健康人研究分開，兩對都暫停。未採模擬消除差異，也未以模型值填補原始測量。

[331 席待查](architecture/atc3/triage-114-r8b.json)含 silodosin，現僅 sildenafil 與 tadalafil 兩個夥伴。Eplerenone 併含 ritonavir 的多藥病例 [PMID 33629924](https://pubmed.ncbi.nlm.nih.gov/33629924/) 無法分離共同用藥。續查主管機關仿單引文與獨立試驗。Torsemide 續查 warfarin 劑量需求與 INR 的時間差。重播時以同一份 114 年基線做差異。

```sh
python scripts/atc3_progress.py report docs/architecture/atc3/screen-114.json /tmp/atc3-r8b.json --through 20261231-r8b --follow docs/architecture/atc3/follow-114.json --prior docs/architecture/atc3/progress-114.json
python scripts/atc3_triage.py docs/architecture/atc3/progress-114-r8b.json .cache/atc3 /tmp/triage-r8b.json
```

### r8b 台灣產品、用藥順序與缺資料

[40 席增量](architecture/atc3/product-114-r8b.json)含新達門檻 17 席、既有研究夥伴或差異改變 23 席。[逐席對照](architecture/atc3/product-114-r8b-review.json)由 174 增至 200 項，來源差異 13 → 14 項，另有 23 項暫停。以全體 459 席計算，有三項對照者 27 → 30 席，排除來源差異後 24 → 28 席（6.10%）。仍含研究條件不同的對照。126 件收件中有 23 件交互作用欄無資訊，另有 11 份 PDF 無文字或未核對到證號。

| 健保碼 | 對照結果與停止條件 |
|---|---|
| AB47516100 | 半水合物 512.46 mg 相當於 levofloxacin 500 mg。仿單先用 sucralfate，[研究](https://pubmed.ncbi.nlm.nih.gov/9333047/)先用 levofloxacin，相隔兩小時也無法互證。另兩位夥伴保留病例與試驗的條件差異。 |
| BC09554100、BC19918100 | Digoxin 與 propafenone 的腎清除率差異在兩端均暫停。既有 PDF 的新命中須核對同一交互作用段落。另見 [lidocaine 回查](architecture/atc3/source-recheck-r8b.json)，小幅藥動差異達統計顯著，臨床意義仍待核實。 |
| AC44061100 | 依第 1、3 節核實 rifampicin 效價及口服膠囊。Isoniazid 的藥動研究不能排除仿單的肝毒性警訊。保留原有名稱旗標。 |
| NC062711G0、AC44366100 | 前者未提供交互作用資料，後者明列 clarithromycin 與 colchicine 禁止併用。各自保存，不用另一張藥證回填空欄。 |
| BC26700100、BC030771G0 | 前者的 cimetine 不自動改成 cimetidine，後者未唯一對應藥證。 |

```sh
python scripts/atc3_product_evidence.py capture .cache/atc3/pklabels /tmp/product-r8b.json --batch r8b
python scripts/atc3_product_evidence.py lookup AB47516100
python scripts/atc3_product_evidence.py lookup BC19918100
```

## 20261231-r9b 研究終點、時序及製劑

[36 組新檢索與沿用的 r8-doxycycline](architecture/atc3/r9-receipts.json)合計 527 筆、496 個不同 PMID。新檢索中 22 組初查收 311 筆，14 組縮小條件後再取 191 筆。[首次收錄](../src/pharmacy_mcp/data/ddi_batches/20261231-r9.json)及[追查](../src/pharmacy_mcp/data/ddi_batches/20261231-r9b.json)合計引用 49 篇，扣除舊文後增加 46 篇。[圖譜差異](architecture/audits/ddi-20261231-r9b.json)顯示 533 → 592 對、452 → 498 篇，先前有文獻的 526 對均保留。

| [固定分母](architecture/atc3/progress-114-r9b.json) | r8b | r9b |
|---|---:|---:|
| 至少一位直接研究夥伴 | 135/459 | 152/459 |
| 至少三位直接研究夥伴 | 128/459（27.89%） | 140/459（30.50%） |
| 同時符合代表品項欄位 | 85/459 | 90/459 |
| 依名稱去重後至少三位 | 115/436 | 126/436 |

每對只計不同夥伴。直接比較可以有無顯著差異或方向未明的結果。例如 [PMID 21130977](https://pubmed.ncbi.nlm.nih.gov/21130977/) 報告單用及合用的安慰劑校正值，沒有提供兩者間的顯著性，不據此宣稱有或無加成。

- [Olmesartan medoxomil 與 colesevelam](https://pubmed.ncbi.nlm.nih.gov/24019110/) 記錄同服時活性 olmesartan 暴露減少 39%，以及前驅藥先服四小時的不同結果。不得推定相反順序。[Cyclophosphamide 與 aprepitant](https://pubmed.ncbi.nlm.nih.gov/22245954/) 的原形與活性代謝物 AUC 比分別為 1.23 及 0.98。
- [Doxorubicin 輸注順序](https://pubmed.ncbi.nlm.nih.gov/8874332/)和[脂質體單用與合用](https://pubmed.ncbi.nlm.nih.gov/14749894/)各自保存。Estradiol valerate 複方的研究不算入 estradiol 單方。Medroxyprogesterone acetate 的長效注射研究不能直接套用於口服品項。
- [待核差異](architecture/audits/ddi-20261231-actions-r9b.json)新增 amoxicillin 與 ranitidine。250 mg 研究的血漿峰值、1000 mg 的生體可用率及 500 mg 的胃黏膜結果須追查各自原表。另兩篇 vancomycin 與 piperacillin/tazobactam 的腎損傷研究只列關聯，不拆分歸因。
- [319 席待查](architecture/atc3/triage-114-r9b.json)仍含 pseudoephedrine HCl。比較複方錠與分開同服的 [PMID 15969876](https://pubmed.ncbi.nlm.nih.gov/15969876/) 沒有單藥組。單方比較的 [PMID 1600261](https://pubmed.ncbi.nlm.nih.gov/1600261/) 沒有合用組。兩者均不能回答加藥前後的差異。

```sh
python scripts/atc3_progress.py report docs/architecture/atc3/screen-114.json /tmp/atc3-r9b.json --through 20261231-r9b --follow docs/architecture/atc3/follow-114.json --prior docs/architecture/atc3/progress-114.json
python scripts/atc3_triage.py docs/architecture/atc3/progress-114-r9b.json .cache/atc3 /tmp/triage-r9b.json
```

### r9c 由台灣仿單追回研究差異

[回查 19 筆](architecture/atc3/r9c-receipts.json)補入 [PMID 3026675](https://pubmed.ncbi.nlm.nih.gov/3026675/)。五名小細胞肺癌患者合用口服 verapamil 後 doxorubicin 峰值升高、清除率降低。[PMID 7819028](https://pubmed.ncbi.nlm.nih.gov/7819028/) 比較 17 名難治腫瘤患者和既有單藥資料，未見顯著改變。台灣 verapamil 仿單按口服及靜注分開描述，不能由此確認論文的途徑。兩篇均僅依摘要核讀。[全文請求](architecture/atc3/r9c-access.json)分別取得存取限制通知與參考文獻清單，均未核實方法或數值原表。

[圖譜](architecture/audits/ddi-20261231-r9c.json)維持 592 對，498 → 499 篇。此對由直接研究轉為待查，兩名代表仍有至少三位其他夥伴。[140/459 席](architecture/atc3/progress-114-r9c.json)與[未達標 319 席](architecture/atc3/triage-114-r9c.json)不變。額外十名仍達門檻。模擬無法補上未核實的途徑，故未啟動四庫推算。

[37 席異動](architecture/atc3/product-114-r9c.json)含 12 席新代表及 25 席既有代表。137 份仿單收件有 28 件交互作用欄無資訊。[仿單與研究對照](architecture/atc3/product-114-r9c-review.json)由 200 增至 209 項，其中 14 項來源差異，另有 25 項命中暫停。有至少三項對照者 30 → 33 席，排除來源差異後 28 → 31 席（31/459，6.75%），仍須核對研究條件。

| 健保碼 | 可重播判讀 |
|---|---|
| BC22712221、BC19953100 | 兩端均在 `withheld` 保留兩篇研究，`withheld_access` 區分全文回應。Doxorubicin 鹽酸鹽注射劑另對照 paclitaxel 的輸注順序，保留成分旗標。 |
| BC25005100 | 仿單第 11 節分列同服與前驅藥先服四小時。原始摘要僅核實同服暴露降 39% 及先服時影響減弱。 |
| AC49153100 | 口服緩釋 oxybutynin 依成分及用法兩節核對，未確認 itraconazole 研究的受試劑型。 |
| AC455521G0、AC47788100 | 5 mg 與 500 mg 口服錠均不套用長效注射研究。 |
| BC22868238、AC27456238 | Propofol 未唯一對應藥證，碳酸氫鈉注射劑的 ATC 及成分待核，不套用口服研究。 |

```sh
python scripts/atc3_progress.py report docs/architecture/atc3/screen-114.json /tmp/atc3-r9c.json --through 20261231-r9c --follow docs/architecture/atc3/follow-114.json --prior docs/architecture/atc3/progress-114.json
python scripts/atc3_triage.py docs/architecture/atc3/progress-114-r9c.json .cache/atc3 /tmp/triage-r9c.json
python scripts/atc3_product_evidence.py capture .cache/atc3/pklabels /tmp/product-r9c.json --batch r9c
python scripts/atc3_product_evidence.py lookup BC22712221
```

### s10b 腫瘤、心血管與呼吸藥物

[23 組查詢](architecture/atc3/s10-receipts.json)取得 309 個不同 PMID。依原始研究摘要核對 53 篇，含一篇前版研究。[圖譜差異](architecture/audits/ddi-20261231-s10b.json)由 592 增至 643 對，499 增至 551 篇。保留研究條件下未見改變的結果，回溯觀察、不同對照或模型外推均不能補足直接證據。

[凍結分母](architecture/atc3/progress-114-s10b.json)中，至少一位研究夥伴 152 → 172 席，至少三位由 140 升至 148/459（30.50% → 32.24%），其中身分欄位相符 90 → 96 席。新增 epinephrine、methyldopa、paclitaxel、trastuzumab、olaparib、letrozole、amantadine 與 salbutamol。高風險補充仍為 10/10。距 414 席尚差 266 席。[未達三位](architecture/atc3/triage-114-s10b.json)共 302 個名稱、311 席，產品層暫沿用 r9c，不將新研究自動套用於品項。

| 配對及 PMID | 解讀限制與下一步 |
|---|---|
| paclitaxel 與 gemcitabine [10561275](https://pubmed.ncbi.nlm.nih.gov/10561275/) 和 [12721761](https://pubmed.ncbi.nlm.nih.gov/12721761/) | 肺癌兩試驗分別輸注 gemcitabine 30 與 80 分鐘，血漿結果有別。比對同週次清除率、輸注速率與細胞內活性物。 |
| aprepitant 與 cyclophosphamide [22245954](https://pubmed.ncbi.nlm.nih.gov/22245954/) 和 [21415280](https://pubmed.ncbi.nlm.nih.gov/21415280/) | 原列直接研究，新增移植前處理試驗後暫停。回查乳癌與移植組的止吐療程、母藥及代謝物區間。 |
| amiloride 與 lithium [3138131](https://pubmed.ncbi.nlm.nih.gov/3138131/) 和 [3690979](https://pubmed.ncbi.nlm.nih.gov/3690979/) | 低鹽下未見改變與微小變化並存。查鈉攝取、容量和觀測時段，不推定長期鋰治療安全。 |
| rifampin 與 tenofovir alafenamide [30815689](https://pubmed.ncbi.nlm.nih.gov/30815689/) 和 [41328799](https://pubmed.ncbi.nlm.nih.gov/41328799/) | 相對相同複方，細胞內 TFV-DP 比為 0.64。與 TDF 加 rifampin 比為 5.46，後者不能估計加入 rifampin 的獨立效應。 |

前三對均列入[追查清單](architecture/audits/ddi-20261231-actions-s10b.json)，待原表釐清。四庫驗算無法補足對照組或未知的給藥條件。Risdiplam 與 midazolam 只採 [34347881](https://pubmed.ncbi.nlm.nih.gov/34347881/) 的成人實測 AUC 比 1.11。Azathioprine 與 allopurinol 的[移植回溯研究](https://pubmed.ncbi.nlm.nih.gov/8669118/)保留血球減少警訊，不計入直接配對。

```sh
python scripts/atc3_progress.py report docs/architecture/atc3/screen-114.json /tmp/atc3-s10b.json --through 20261231-s10b --follow docs/architecture/atc3/follow-114.json --prior docs/architecture/atc3/progress-114.json
python scripts/atc3_triage.py docs/architecture/atc3/progress-114-s10b.json .cache/atc3 /tmp/triage-s10b.json
```

### s10b 仿單配對重新列為待查

[23 席異動](architecture/atc3/product-114-s10b.json)包含八席新代表與十五席舊代表。148 席共 145 份收件，其中 29 份第 7 節未提供資訊。[對照紀錄](architecture/atc3/product-114-s10b-review.json)新增十二項，舊對照一項轉入待查，209 → 220 項。來源差異 14 → 17 項，另有 26 項命中暫停。至少三項對照仍為 33 席，排除差異後從 31 降至 30/459（6.54%）。

- `BC23986100` 的前版配對在 [r9c](architecture/atc3/product-114-r9c-review.json) 仍可重播。新研究使 cyclophosphamide 轉為爭議，保留兩個 PMID 及[全文回應紀錄](architecture/atc3/s10b-access.json)，從目前的配對與連結清單移除。重開時必須綁定相同產品、相同仿單第 7 節雜湊及原 PMID。無法核對時停止重播。
- `KC009612B5` 依第 1、3 節核對 440 mg 凍晶注射劑與靜脈輸注，不能套用皮下注射製劑。JP19959 的 capecitabine 數值描述與研究顯著性分列，另保留 cisplatin 結果。第 11 節 paclitaxel 濃度與反向抗體谷值分開比較。
- `BC27446100` 的 olaparib 併 itraconazole 時，仿單與摘要的 AUC 比同為 2.70。仿單列 57 人，摘要收案 59 人，單用與合用分別分析 56 及 53 人，分析分母待核。
- `BC21779100` 提醒併 cyclophosphamide 時膽紅素及肌酸酐可能升高，移植研究的肝腎毒性比較有不同方向。先核對族群、時段及毒性定義。
- `AC00480209` 依該證號成分及給藥節次核對 epinephrine 與登記別名，保留成分警示。口服 propranolol 不能直接套用靜注試驗。

[三項來源追查](architecture/atc3/source-recheck-s10b.json)和另兩篇暫停研究均僅核讀摘要。兩篇取得 API 權限通知，三篇未取得內文，另請求 PMC3690587 的 XML 回應 HTTP 500。查無全文不代表研究結果為陰性。

```sh
python scripts/atc3_product_evidence.py capture .cache/atc3/pklabels /tmp/product-s10b.json --batch s10b
python scripts/atc3_product_evidence.py lookup BC23986100
python scripts/atc3_product_evidence.py lookup KC009612B5
python scripts/atc3_product_evidence.py lookup BC27446100
```

### s11b 追查第三位夥伴

[63 組 PubMed 查詢](architecture/atc3/s11-receipts.json)取回 586 筆、544 個不同 PMID，四組零命中。每組有回傳上限，未逐篇排除全部命中。[圖譜差異](architecture/audits/ddi-20261231-s11b.json)由 643 增至 680 對，551 增至 589 篇。依原始摘要核讀，尚未確認各研究全文表格。

[同一分母](architecture/atc3/progress-114-s11b.json)至少一位夥伴由 172 增至 180 席，三位由 148 增至 157/459（32.24% → 34.20%），其中 103 席身分欄位相符。補充十名均有三位。[待查](architecture/atc3/triage-114-s11b.json)剩 302 席，距 414 席差 257 席。每位夥伴只算一次，同一研究可有不同藥物分組，並非獨立重複驗證。

[前版僅缺一位的九名](architecture/atc3/last-partner-s11b.json)中，amiloride、cyclophosphamide、fluticasone furoate 達到成分門檻。其餘六名保留病例、體外研究、未確認鹽型或零命中的查詢及下一步。另有活性碳、葉酸、ethambutol、fluorouracil、ipratropium bromide、acetazolamide 達標。重播逐一檢查舊版分母、收件雜湊與新夥伴的直接研究 PMID，不從命中數推定結果。

- [葉酸補充的四人研究](https://pubmed.ncbi.nlm.nih.gov/6659012/)和[六人交叉研究](https://pubmed.ncbi.nlm.nih.gov/7860949/)的 phenytoin 濃度結果不同，須比對基線葉酸狀態及穩態。
- [同次化療](https://pubmed.ncbi.nlm.nih.gov/15229463/)未見 oxaliplatin 改變 fluorouracil 暴露，[每週追查](https://pubmed.ncbi.nlm.nih.gov/11935216/)見第 8 及 15 天清除率降低。保留兩對[待查差異](architecture/audits/ddi-20261231-actions-s11b.json)，驗算無法補上對照及採樣。
- [Cimetidine 研究](https://pubmed.ncbi.nlm.nih.gov/6487480/)的靜注 AUC 百分比與摘要所列均值不一致，僅收四週後口服端的量化結果，不以自行重算替代原表。

```sh
d=docs/architecture/atc3
python scripts/atc3_progress.py report "$d/screen-114.json" /tmp/progress-s11b.json --through 20261231-s11b --follow "$d/follow-114.json" --prior "$d/progress-114.json"
python scripts/atc3_triage.py "$d/progress-114-s11b.json" .cache/atc3 /tmp/triage-s11b.json --last-partner "$d/progress-114-s10b.json" "$d/s11-receipts.json" "$d/last-partner-s11b.json"
```

### s11c 從仿單回查背景用藥及給藥途徑

[三組查詢](architecture/atc3/s11c-receipts.json)取得十筆。併 amiloride 後加 enalapril 的兩篇研究背景不同。[Furosemide 組](https://pubmed.ncbi.nlm.nih.gov/2824540/)未見血鉀改變，[hydrochlorothiazide 組](https://pubmed.ncbi.nlm.nih.gov/2831788/)平均血鉀升高 0.3 mmol/L。均值與高血鉀風險分開。此對雙向暫停，前版四位夥伴的 amiloride 仍有三位。[680 對、590 篇](architecture/audits/ddi-20261231-s11c.json)，[157 席達標](architecture/atc3/progress-114-s11c.json)，[302 席待查](architecture/atc3/triage-114-s11c.json)。

[22 席仿單異動](architecture/atc3/product-114-s11c.json)含九席新代表。共 156 份收件，九份 PDF 無文字，四份未核實證號，三十份第 7 節未提供資訊。[225 項對照](architecture/atc3/product-114-s11c-review.json)中有 18 項來源差異，另有 31 項暫停。有三項以上對照者 34 席，排除差異後 30/459（6.54%）。

- `BC248774FK` 鼻用懸液劑第 7 節載鼻內試驗血中可測得者為 6/20 對 1/20，未見皮質醇顯著差異。該次鼻用原始文獻檢索零命中，肺部吸入複方的皮質醇結果不得套用。第 11 節的 vilanterol 涉及肝功能與吸入途徑，另列待查。兩筆皆綁定成分、用法及實際節次。
- `BC12601100` 糖衣錠的 [busulfan 追查](architecture/atc3/source-recheck-s11c.json)依研究預覽區分 75 人藥動歷史對照與 271 人臨床對照。原表單位未核實，保留順序與途徑差異。aprepitant 仍有兩篇待查。
- `AC425841G0` 保留血鉀警示與[存取通知](architecture/atc3/s11c-access.json)。`B0215491CC` 的第 7 節是儲存條件，不能當成交互作用欄。

```sh
python scripts/atc3_product_evidence.py capture .cache/atc3/pklabels /tmp/product-s11c.json --batch s11c
python scripts/atc3_product_evidence.py lookup BC248774FK
python scripts/atc3_product_evidence.py lookup BC12601100
python scripts/atc3_product_evidence.py lookup AC425841G0
```

### s12 核實研究鹽型與雙向終點

[39 次檢索](architecture/atc3/s12-receipts.json)取得 317 筆、315 個不同 PMID，一次零命中。以題名及可得摘要核對個別配對。[新增 30 對、29 篇](architecture/audits/ddi-20261231-s12.json)，累計 710 對與 619 篇。[固定 459 席](architecture/atc3/progress-114-s12.json)有一位直接研究夥伴以上者從 180 增至 195，三位以上由 157 增至 161（35.08%）。新增 alendronate、donepezil HCl、mexiletine HCl、pseudoephedrine HCl。身分欄位一致且達三位者 103 → 106 席。[其餘 298 席](architecture/atc3/triage-114-s12.json)仍需追查，含十個僅差一位的名稱。鹽型未核、病例、模型推估及不計分的草藥或咖啡因夥伴均不可補數。

[核對 11 席](architecture/atc3/product-114-s12.json)，新增四份仿單收件。[231 項對照](architecture/atc3/product-114-s12-review.json)有 19 項未解來源差異，另有 31 項暫停。35 席有三項以上對照，排除來源差異後 31/459（6.75%），仍包括劑量和情境不同的比較。未判定臨床適用或安全。

- `AC46989100` 與 [cimetidine 研究](https://pubmed.ncbi.nlm.nih.gov/9839762/)用藥方向相反時結果不同。[原表追查](architecture/atc3/source-recheck-s12.json)暫無全文，Europe PMC 重試後回報 500。不能以仿單的概括結論抹去首日峰值或把統計差異等同臨床風險。
- `AC169321G0` 第 7 節無資訊。[Linezolid 合用研究](https://pubmed.ncbi.nlm.nih.gov/11361053/)題名明列鹽型，摘要顯示升壓但無幅度。[全文回應](architecture/atc3/s12-access.json)僅存取通知，另有 raloxifene 單例留作線索。
- `AC43632100` PDF 無文字，保留證號核對停點。`AC57366100` 的 D3 出現在賦形劑欄，不能直接套用含 D3 複方試驗。靜脈 ranitidine 研究不代表口服效果。

```sh
d=docs/architecture/atc3
python scripts/atc3_progress.py report "$d/screen-114.json" /tmp/progress-s12.json --through 20261231-s12 --follow "$d/follow-114.json" --prior "$d/progress-114.json"
python scripts/atc3_triage.py "$d/progress-114-s12.json" .cache/atc3 /tmp/triage-s12.json
python scripts/atc3_product_evidence.py capture .cache/atc3/pklabels /tmp/product-s12.json --batch s12
python scripts/atc3_product_evidence.py lookup AC46989100
python scripts/atc3_product_evidence.py lookup AC169321G0
```

### s13b 查詢缺頁、劑型與療程

[47 組有效檢索](architecture/atc3/s13-receipts.json)包含兩組先前檢索，466 筆、458 個不同 PMID，一次零命中。[兩筆回傳不足](architecture/atc3/s13-partial.json)分別為 19/20 與 10/11，另查口含劑及 ketoconazole。新檢索範圍較窄，無法證明舊查詢已完整。另查 alendronate 併 prednisone 或 prednisolone 的吸收或生體可用率未命中。

[新增 20 對和 26 篇](architecture/audits/ddi-20261231-s13b.json)，共 730 對、645 篇。[固定 459 席](architecture/atc3/progress-114-s13b.json)有至少一位直接研究夥伴者 195 → 200，至少三位 161 → 164（35.73%），身分欄位一致且達三位 106 → 107。[差一位的十個名稱](architecture/atc3/last-partner-s13b.json)中 oxycodone HCl、pentoxifylline、silymarin 新達標，其餘七個保留待查原因。[未滿三位](architecture/atc3/triage-114-s13b.json)共 286 個名稱、295 席。

- [Benzbromarone](https://pubmed.ncbi.nlm.nih.gov/3780828/) 併 allopurinol 後，代謝物在七天與單次試驗結果不同。Indomethacin 對 torsemide 排鈉的影響可能隨[鈉攝取量](https://pubmed.ncbi.nlm.nih.gov/2703968/)而變。
- Acetylcysteine 併 nitroglycerin 的貼片和靜脈研究測量不同血管反應。併 isosorbide dinitrate 的[靜脈試驗](https://pubmed.ncbi.nlm.nih.gov/1728443/)與[緩釋試驗](https://pubmed.ncbi.nlm.nih.gov/1714011/)對運動至心絞痛時間的結果也不同。四組均列入[待查](architecture/audits/ddi-20261231-actions-s13b.json)，雙向暫停計入。
- [16 席產品異動](architecture/atc3/product-114-s13b.json)含兩份新收件。164 席共 162 份收件，[232 項對照](architecture/atc3/product-114-s13b-review.json)中有 20 項來源差異。35 席有三項以上對照，排除差異後 31 席。另有 31 項暫停。
- `AC46989100` 仍保留 cimetidine 差異。[Ketoconazole 追查](architecture/atc3/source-recheck-s13b.json)發現仿單記載 18 人、增幅 36%，[摘要](https://pubmed.ncbi.nlm.nih.gov/9839763/)列 21 人、第七天 AUC 增 26.4%、峰值增 26.8%。Europe PMC 取原表重試後回傳 500。分析人數及百分比分母須查原表，四庫模擬無法還原研究分母。
- `BC26421100` 的健保連結回傳 404，通關編號未對應。保留同名線索，不計入仿單對照。`AC414881G0` 第 7 節警示 warfarin，需另查原始文獻。

```sh
d=docs/architecture/atc3
python scripts/atc3_progress.py plan "$d/s13-receipts.json" /tmp/plan-s13.json
python scripts/atc3_progress.py capture /tmp/plan-s13.json /tmp/replay-s13.json --cache .cache/atc3 --excluded "$d/s13-partial.json"
python scripts/atc3_progress.py report "$d/screen-114.json" /tmp/progress-s13b.json --through 20261231-s13b --follow "$d/follow-114.json" --prior "$d/progress-114.json"
python scripts/atc3_triage.py "$d/progress-114-s13b.json" .cache/atc3 /tmp/triage-s13b.json --last-partner "$d/progress-114-s12.json" "$d/s13-receipts.json" "$d/last-partner-s13b.json"
python scripts/atc3_product_evidence.py capture .cache/atc3/pklabels /tmp/product-s13b.json --batch s13b
python scripts/atc3_product_evidence.py lookup AC46989100
```

### s13b 回查 19 席證號

[逐筆回查](architecture/atc3/registry-114-s13b.json)沿用 114 年內給付資料及原 TFDA 36、39、41、43 四份指紋。以相同的 459 席比較，新增一筆唯一通關編號對照，440 → 441（96.08%）。此處只計識別碼關聯。原版身分旗標、仿單版次及研究涵蓋率保持不變。

| 回查結果 | 席次 | 下一步 |
|---|---:|---|
| 健保鍵與通關文件鍵唯一對應，雙語名、劑型、成分、強度與 ATC 一致 | 1 | 核對核准版次及參照日 |
| 雙語品名一致，缺通關鍵 | 11 | 查主管機關的正式關聯表 |
| 包裝品名或劑量基準有差異 | 2 | 查包裝版本與核准處方 |
| 六位來源碼且無同名對照 | 5 | 查專案給付及輸入公告，禁止補零 |

[14 份仿單的分開紀錄](architecture/atc3/registry-114-s13b-review.json)核實來源頁的證號及段落，六個品項共 17 組具名夥伴。每對只算一次。此表只提供回查線索，不增加原產品對照、研究配對或已確認安全的數目。查詢結果的 `registry_follow_up` 保留 s13b 快照，和主查詢的圖譜版本分開。

- `BR00091223` 的 `52R00091` 與通關文件 `DHA052R0009101` 唯一對應。保留大小寫與每 mL 單位。仿單載參照日 1100 kBq/mL，並述尚無臨床交互作用研究。不能因此推定安全。
- `BC26421100` 同名候選仿單第 11 節與 PMID 19417618 口服試驗 AUC 降低 86% 相符。摘要未提供仿單的峰值降幅。第 7 節另列 ritonavir。通關鍵未核實，主查詢的研究連結仍為空。
- `AC44332229` 仿單每 mL 的 fentanyl citrate 0.0785 mg 相當於 fentanyl 0.05 mg，處方欄的鹽重為 0.079 mg。不可自動等量合併。`BC211401G0` 的包裝註記差異限該品名，未擴大為通用字尾刪除規則。

原始檔只留本機。重播時使用有來源與雜湊的仿單收件目錄，每一候選以健保碼加 `-1.raw` 及 `-1.json` 配對。輸出必須是新檔。

```sh
python scripts/atc3_registry.py "$PHARMACY_ATC3_MASTER" "$PHARMACY_ATC3_TFDA" "$PHARMACY_ATC3_REGISTRY_LABELS" /tmp/registry-s13b.json --through s13b
python scripts/atc3_product_evidence.py lookup BR00091223
python scripts/atc3_product_evidence.py lookup BC26421100
python scripts/atc3_product_evidence.py lookup X000214545
```

## s14b 聯合療效與交互作用

[65 組檢索](architecture/atc3/s14-receipts.json)共 693 筆、676 個不同 PMID。另排除一組 PubMed 回報 without 詞項未命中的查詢，改由 s14-palonosetron-detail 追查。這是有筆數上限的檢索。[圖譜差異](architecture/audits/ddi-20261231-s14b.json)由 730 對、645 篇增至 761 對、675 篇。新增 31 對含 18 對直接研究、12 對僅有聯合療效、1 對保留研究條件差異。來源為摘要，另存[五次全文請求及限制](architecture/atc3/s14-access.json)。觀察性 cefixime 研究的 INR 數值取自 PMC6843472 結果段預覽，七天內變化未達顯著，不能用來認定替換抗生素安全。ERA 223 的骨折訊號涉及背景療程，保留兩組分母，未歸因單一夥伴。

[固定分母](architecture/atc3/progress-114-s14b.json)中至少一組直接研究由 200 增至 204 席，至少三組由 164 增至 169 席（36.82%）。其中 111 席品項欄位一致，仍須核實製劑與途徑。達標新增 cabergoline、octreotide、teriparatide、tenofovir alafenamide、flunitrazepam。對應 155/436 個不同名稱，額外名單 10/10。[未滿三組的 290 席](architecture/atc3/triage-114-s14b.json)仍需查證。

| 共用查詢的兩個名稱 | 研究範圍與停止條件 |
|---|---|
| adapalene、lymecycline | [12963898](https://pubmed.ncbi.nlm.nih.gov/12963898/) 的隨機試驗比較外用加藥與基劑。只有這類研究時回傳 partial、add_on_only 及 joint_response。不得指定受影響藥物或推論協同。 |
| flumazenil、flunitrazepam | [3137026](https://pubmed.ncbi.nlm.nih.gov/3137026/) 描述短暫逆轉後再鎮靜，[3140561](https://pubmed.ncbi.nlm.nih.gov/3140561/) 另報失憶時間。兩篇只算一個夥伴。 |
| denosumab、teriparatide | [25933031](https://pubmed.ncbi.nlm.nih.gov/25933031/) 單次刺激四小時的 CTX 與[27250971](https://pubmed.ncbi.nlm.nih.gov/27250971/) 加藥三個月的方向不同。[23683600](https://pubmed.ncbi.nlm.nih.gov/23683600/) 的骨密度不能代替骨折或 CTX。保留未解訊號，未用模擬推定缺失時程。 |

[九席產品異動](architecture/atc3/product-114-s14b.json)補四份仿單收件和[四項對照](architecture/atc3/product-114-s14b-review.json)，合計 166 份、236 項。用 `python scripts/atc3_product_evidence.py lookup BC27086100` 查 TAF 25 mg。第 11 節表 9 的 cobicistat 參數來自 TAF 8 mg，與 [29649076](https://pubmed.ncbi.nlm.nih.gov/29649076/) 多臂合報範圍分開。rilpivirine 僅列於複方註腳，標記 background_regimen，封存章節雜湊，排除產品對照。用 `lookup KC00787216` 查單次 teriparatide 研究，第 11 節收縮時間未變與第 7 節高血鈣警示並列。

## s15b 成分研究與產品途徑

[64 次檢索](architecture/atc3/s15-receipts.json)在筆數上限內取得 688 筆、676 個不同 PMID。[圖譜](architecture/audits/ddi-20261231-s15b.json)從 761 對、675 篇增至 789 對、705 篇。新增 24 對直接研究，涵蓋未見顯著變化的結果。另 3 對人體機制研究與 1 對聯合療效不計分。病例報告只可登記為病例訊號。[18657132](https://pubmed.ncbi.nlm.nih.gov/18657132/) 的八例全血球減少另存[取得限制及後續](architecture/atc3/s15-access.json)，不能估計發生率。

[固定分母](architecture/atc3/progress-114-s15b.json)至少一組由 204 增至 212 席，至少三組由 169 增至 175 席（38.13%），其中品項欄位一致由 111 增至 116 席。不同名稱達標 161/436，額外名單 10/10。[回查九個只差一組的名稱](architecture/atc3/last-partner-s15b.json)後 bimatoprost 和 minoxidil 達標。另有 isotretinoin、atropine、tropicamide 和 ketotifen 達標。[待查 284 席](architecture/atc3/triage-114-s15b.json)中還需要 239 席才能達到 90%。

[本批產品審核](architecture/atc3/product-114-s15b-review.json)新增六席，逐一以代表成分本身的給藥途徑核對 20 筆研究。以席位和 PMID 去重。七筆相同、九筆不同、四筆未明，僅 bimatoprost、tropicamide 各有三個同途徑夥伴。相同途徑仍須查劑量、劑型、用藥順序和產品。累計 172 份收件、238 項對照、22 項未解來源差異，另有 32 項暫停。排除來源差異後仍僅 31 席有三項對照。

| 健保碼 | 研究及停止條件 |
|---|---|
| BC07538100 | [2328551](https://pubmed.ncbi.nlm.nih.gov/2328551/) 研究外用 tretinoin 和外用 minoxidil，不能套用口服錠。 |
| AC47473421 | 五篇 atropine 研究均為血管內給藥，無法回答點眼液的作用。 |
| BC14967100 | [15116059](https://pubmed.ncbi.nlm.nih.gov/15116059/) 摘要 26 人，第六天 ethinyl estradiol AUC 下降 9%，第二十天 norethindrone 峰值下降 11%。仿單列 31 人，臨床意義與統計差異分開。[兩項未解](architecture/atc3/source-recheck-s15b.json)同出一篇，尚無法確認分析分母、途徑與試驗是否相同。不能推定避孕效果。 |

開發環境可用下列查詢。最後一行需本機原始收件，驗證查詢與雜湊後只在終端顯示，保留統計不等號及中間數據。缺資料或途徑不明時停止產品轉用，四庫驗算無法補足原始方法與分析人數。

```sh
python scripts/atc3_product_evidence.py lookup AC47473421
python scripts/atc3_product_evidence.py lookup BC07538100
python scripts/atc3_product_evidence.py lookup BC14967100
python scripts/atc3_progress.py abstract docs/architecture/atc3/s15-receipts.json --cache .cache/atc3 --search s15-isotretinoin --pmid 15116059
```

## s16b 藥證成分與研究途徑

[59 次檢索](architecture/atc3/s16-receipts.json)在筆數上限內取得 861 筆、814 個不同 PMID。[圖譜差異](architecture/audits/ddi-20261231-s16b.json)從 789 對、705 篇增至 824 對、733 篇。新增 35 對中 28 對計分，另有 3 對觀察或模型資料、2 對聯合療效、1 對機制研究及 1 對 caffeine 探針不計分。保留既有 allopurinol 與 azathioprine 研究，另收低劑量不同療程。

[固定分母](architecture/atc3/progress-114-s16b.json)至少一組由 212 增至 218 席，至少三組由 175 增至 182 席（39.65%），對應 168/436 個名稱。額外名單 10/10。新增 methoxsalen、testosterone、clindamycin、vancomycin、azathioprine、baclofen 和 ivermectin。[前批只差一組的 11 個名稱](architecture/atc3/last-partner-s16b.json)有 2 個達標，[未達三組的 277 席](architecture/atc3/triage-114-s16b.json)仍需 232 席達標才有 90%。直接研究包含顯著、未顯著與方向未報結果，不能解讀成三種已確認的臨床危害。

[逐字稽核](architecture/atc3/name-audit-114.json)按席位比對凍結名稱與登記成分，277 席單一文字相同、160 席不同、3 席多項、19 席缺登記名稱。列出 222 席待核，其中 40 席即使文字相同仍有其他身分疑點。先前欄位一致的 281 席中仍有 44 席文字不同。舊口徑的欄位一致且三組達標 121 席不等於成分已核實。未改名、合併或重排。19 席仍用凍結身分，另查 [19 席後續回查](architecture/atc3/registry-114-s13b-review.json)。

[七席途徑審核](architecture/atc3/product-114-s16b-review.json)按席位與 PMID 去重共 20 筆，同途徑 6、不同 3、混合 1、未明 10。多份 PDF 一併綁定，注射途徑另核第 3 節。累計仿單收件 181 份，241 項對照，36 席有三項對照，排除 23 項來源差異後剩 31 席。另有 32 項暫停。對照只描述研究與仿單內容，不推定相同劑量、途徑或核准版次。

| 重播入口 | 證據與停止條件 |
|---|---|
| AC13985209 | 第 1、3 節是肌注 testosterone cypionate。研究為[口服油劑](https://pubmed.ncbi.nlm.nih.gov/16400081/)及[經皮母藥](https://pubmed.ncbi.nlm.nih.gov/11397860/)，不得轉用。 |
| AC439911G0 | [33915288](https://pubmed.ncbi.nlm.nih.gov/33915288/) 含靜脈與口服兩期，標記 mixed_routes。另篇[陰道環研究](https://pubmed.ncbi.nlm.nih.gov/28783867/)不能當口服膠囊資料。 |
| BC09147100 | 只在該藥證第 7 節雜湊一致時把 trimethoprim/sulfamethoxazole 視為一個 co-trimoxazole 夥伴。[94 人隨機比較](https://pubmed.ncbi.nlm.nih.gov/4609544/)的白血球減少 10.6% 對 23.6%，未達顯著。對照為其他抗生素，不能消除仿單記載的[血液異常爭議](architecture/atc3/source-recheck-s16b.json)。 |
| BC27134100 | 第 7 節稱尚無臨床交互作用研究，另提 warfarin 上市後報告。現有人體試驗涵蓋不同背景藥與終點，須查核准版本。加 praziquantel 的[三期交叉試驗](https://pubmed.ncbi.nlm.nih.gov/16271272/)未列 ivermectin AUC 變化方向，保留 undetermined。 |
| dutasteride、tadalafil | [41667130](https://pubmed.ncbi.nlm.nih.gov/41667130/) 僅聯合療效。探索性 IIEF-EF 差值 4.03 的區間在摘要為 2.35 至 −5.71，結果段預覽為 2.35 至 5.71。[取得紀錄](architecture/atc3/s16-access.json)保留兩段及後續，與主要 IPSS 終點分開。四庫計算不能確認原表或修正出版內容。 |

開發環境離線重播可執行

```sh
python scripts/atc3_product_evidence.py names
python scripts/atc3_product_evidence.py lookup AC13985209
python scripts/atc3_product_evidence.py lookup AC439911G0
python scripts/atc3_product_evidence.py lookup BC09147100
python scripts/atc3_product_evidence.py lookup BC27134100
```

眼用 atropine 及口服 minoxidil 再查仍未解。[20362846](https://pubmed.ncbi.nlm.nih.gov/20362846/) 的眼部試驗含三種背景散瞳藥，無法指派給個別配對。[1173832](https://pubmed.ncbi.nlm.nih.gov/1173832/) 僅載三人需加 guanethidine，未提供獨立作用比較。保留原警示，不能由限縮檢索零命中推定安全。

## s17b 抗體名稱、銀杏與代謝物

[57 次有效查詢](architecture/atc3/s17-receipts.json)取得 556 筆、544 個不同 PMID，四次零命中。另一次查詢有缺詞警告，替代查詢與 14 篇全文取得狀態見[回查紀錄](architecture/atc3/s17-access.json)。兩篇另取得 Europe PMC XML。僅保留雜湊、定位和結構化結果。

[圖譜](architecture/audits/ddi-20261231-s17b.json)從 824 對、733 篇增至 845 對、752 篇。新增 21 對中的 20 對符合研究設計門檻。排除跨試驗估計的 RO5323441 清除率。另兩篇不同療程未重複計分。原有 8 組終點缺口、33 項訊號仍待查。

[固定分母](architecture/atc3/progress-114-s17b.json)至少一組由 218 增至 221 席，至少三組由 182 增至 188 席（40.96%），對應 174/436 個名稱，126 席同時符合原欄位核對條件。高風險補充清單另計 10/10。距 414 席尚差 226 席。[上輪 11 個僅差一組的成分](architecture/atc3/last-partner-s17b.json)中，dutasteride、sulpiride、rivastigmine 達標。另新增 bevacizumab、cetuximab 和銀杏萃取物。[271 席閱讀清單](architecture/atc3/triage-114-s17b.json)保留待查原因。

[新增仿單對照](architecture/atc3/product-114-s17b-review.json)涵蓋六個新席及既有 capecitabine。全體共 187 份收件、249 項對照，排除 23 項來源差異後有 31 席達三項對照。給藥途徑核對只針對達標所採用的研究，不代表適用於該產品。

- 對 `query_pharmacy` 傳入 `{"intent":"interaction","query":"cetuximab","context":{"partner":"irinotecan"}}`。藥證 KC00877238 第 1 節與 [PMID 31788317](https://pmc.ncbi.nlm.nih.gov/articles/PMC6875703/) 支持短名對照。母藥 AUC、內酯及 SN-38 結合物依時程分讀。含鉑療法感染警示不能由藥動結果排除。
- [PMC5111629](https://pmc.ncbi.nlm.nih.gov/articles/PMC5111629/) 在 prednisone 背景加入 dutasteride。正文與補表三逐列 16 人重算的母藥濃度分別為 191.2、372.4 和 191.49、372.98 nM，原因未解。第 3 至第 4 週期 5α-Abi 下降、D4A 上升，不能推論存活效益。這次僅依原表重算平均值，無須推算未觀察到的療效。
- 銀杏 AC406991G0 仿單第 7 節的 acetylsalicylic acid 對應 aspirin，僅限該版。短期血小板試驗不能排除出血。warfarin 暴露、凝血及觀察性出血研究另列，未核製劑者不合併。口服 sulpiride AC365061G0 與三篇注射研究均不同途徑。

```sh
python scripts/atc3_product_evidence.py lookup KC00877238
python scripts/atc3_product_evidence.py lookup AC406991G0
python scripts/atc3_product_evidence.py lookup AC365061G0
```

## s18b 健保長名、原文短名與途徑

[51 次檢索](architecture/atc3/s18-receipts.json)取得 430 筆，423 個不同 PMID，5 次零命中。[圖譜差異](architecture/audits/ddi-20261231-s18b.json)由 845 對、752 篇增至 863 對、766 篇。兩篇補入既有配對，包含 clotrimazole、tacrolimus 與 sirolimus 同用的腎毒性病例。無法分開個別貢獻，未計為第三個直接夥伴。

[固定分母](architecture/atc3/progress-114-s18b.json)至少一組由 221 增至 225 席，至少三組由 188 增至 192 席（41.83%），對應 178/436 名稱。127 席也符合原始欄位核對條件。高風險補充清單 10/10。距 414 席尚差 222 席。[前輪十個差一組者](architecture/atc3/last-partner-s18b.json)均保留停止原因，另有 sulfamethoxazole 達兩組。[未達標清單](architecture/atc3/triage-114-s18b.json)仍有 267 席。

### 重播名稱對照

在 `query_pharmacy` 使用 `{"intent":"interaction","query":"mesalamine","context":{"partner":"metronidazole"}}`。查詢與配對欄都能解析經核對的名稱，同藥不同名組合會停止。若兩端均有對照，第二筆記在 `partner_name_match`。比對限精確文字、登錄成分與特定研究版本，遇到已有獨立紀錄的名稱不覆蓋。原始排名和舊批次不改。成分層達標不能證明該藥證、處方或病人適用。

| 健保碼 | 成分與[仿單限制](architecture/atc3/product-114-s18b-review.json) | 原始研究 |
|---|---|---|
| AB43929100 | Sulfasalazine 登錄為錠劑，仿單載腸溶錠。第 7 節提及 digoxin 吸收下降。 | [十人交叉試驗](https://pubmed.ncbi.nlm.nih.gov/10123/)與 [BCRP 探針](https://pmc.ncbi.nlm.nih.gov/articles/PMC11739741/)分列。 |
| BC24962112 | Mesalazine 登錄併列 mesalamine。台灣為持續性藥效顆粒，研究另用 MMX。 | [四項交叉試驗表二至五](https://pmc.ncbi.nlm.nih.gov/articles/PMC4029757/)中 metronidazole 穩態 AUC 比 0.979（90% CI 0.961–0.998），在預設範圍內。sulfamethoxazole 比值 1.15（1.12–1.18），有 trimethoprim 背景。 |
| NC06513212 | Ascorbic acid 仿單列 vitamin C，皮下、肌肉、靜脈注射均須保留。 | [口服試驗](https://pubmed.ncbi.nlm.nih.gov/24601693/)途徑不符，[預處理研究](https://pubmed.ncbi.nlm.nih.gov/7589058/)未明列維生素 C 途徑。 |
| AC427541G0 | Benzbromarone 只列 Coumarin 類警示，不作具名仿單對照。 | [UREX](https://pubmed.ncbi.nlm.nih.gov/35322793/)十人交叉比較，與同篇 RED 分開。合用 allopurinol 的單次和七日研究仍有差異，維持暫停。 |

共 191 份仿單收件、252 項對照，排除 23 項來源差異後 31 席達三項對照。[全文紀錄](architecture/atc3/s18-access.json)分開列出摘要、全文取得限制及核讀的 XML 表格。保留 8 個終點缺口、33 項訊號。原表觀察與個案未用於模擬推論。

```sh
python scripts/atc3_product_evidence.py lookup BC24962112
python scripts/atc3_product_evidence.py lookup NC06513212
python scripts/atc3_product_evidence.py lookup AC427541G0
```

<a id="s19b"></a>

## s19b 母藥、代謝物及適應症

[61 次檢索](architecture/atc3/s19-receipts.json)取得 596 筆，560 個不同 PMID，5 次零命中。[圖譜差異](architecture/audits/ddi-20261231-s19b.json)由 863 對、766 篇增加到 877 對、778 篇。另兩筆補充觀察沿用既有藥對。髖關節手術後鞘內加藥與氣喘合併吸入試驗保留隨機加藥結果，不把組間差異當成協同作用。

[固定分母](architecture/atc3/progress-114-s19b.json)至少一組由 225 增至 230 席，至少三組由 192 增至 195 席（42.48%），對應 180/436 個名稱。129 席同時符合原始欄位核對條件。高風險補充清單 10/10。距 414 席差 219 席。[回查十一個差一組的名稱](architecture/atc3/last-partner-s19b.json)後仍有十個只達兩組。[逐席清單](architecture/atc3/triage-114-s19b.json)收錄 264 席的下一步。

在 `ddi_update.py pack` 加上 `--conditions` 可傳入與 [s19b](../src/pharmacy_mcp/data/ddi_batches/20261231-s19b.json) 中 `conditions` 相同結構的 JSON 陣列。每筆須唯一對應藥對、PMID、終點、位置及摘要或 XML 雜湊，不能覆寫既有註記。舊版仍依原始批次重播。查詢回傳的 `studies[].study_condition` 只列有記錄的背景用藥，欄位缺少時維持未知。

| 查詢 | 研究能支持的範圍 | 停止條件 |
|---|---|---|
| sulfamethoxazole 與 fluconazole | [六位健康人](https://pubmed.ncbi.nlm.nih.gov/8653996/)的母藥總清除率降 26%，羥胺 AUC 降 94%。[AACTG 283](https://pubmed.ncbi.nlm.nih.gov/15470330/) A 部九人固定合用 trimethoprim，加入 fluconazole 後羥胺 AUC 降 37%。 | 不合併不同族群或共用藥的百分比，不推算毒性。 |
| AC26205100 與 AC45960435 | 兩席共用成分證據，包含[孕期預防試驗](https://pubmed.ncbi.nlm.nih.gov/26732683/)與[口服複方研究表 5](https://pubmed.ncbi.nlm.nih.gov/24868146/)。 | 單方錠劑及點眼液第 7 節均缺資料。不得套用複方結果。 |
| KC00735209 | 第 3 節按用途分列昇糖素途徑。靜脈給藥僅與診斷途徑相符。第 7 節保留 beta-blocker 類警示。[負荷試驗](https://pubmed.ncbi.nlm.nih.gov/11079278/)與[健康人試驗](https://pubmed.ncbi.nlm.nih.gov/33103603/)皆用靜脈途徑。 | 嚴重低血糖段落靜脈給的是葡萄糖。[透析後輸注研究](https://pubmed.ncbi.nlm.nih.gov/3019152/)摘要途徑未明。不能據此推論急救成效。 |

執行 `python scripts/atc3_product_evidence.py lookup KC00735209` 查看 `route_status_by_indication`。[產品核對](architecture/atc3/product-114-s19b-review.json)累計 194 份收件、253 項對照。BC21779100 新增 azithromycin 雙向藥動對照，未確認仿單與摘要來自同一試驗。排除 23 項來源差異後 31 席達三項產品對照。[鹽型追溯](architecture/atc3/s19-access.json)的 13 篇有兩篇取得 XML，均缺明示鹽型，另 11 篇需重試。8 個終點缺口、33 項訊號續列。未以模型補證，本輪無新增需四庫驗算的公式。

<a id="s20b"></a>

## s20b 三種優先藥物與跨批閱讀清單

[50 次檢索](architecture/atc3/s20-receipts.json)取得 561 筆，553 個不同 PMID，3 次零命中。[圖譜差異](architecture/audits/ddi-20261231-s20b.json)由 877 對、778 篇增至 883 對、784 篇。[固定分母](architecture/atc3/progress-114-s20b.json)至少一組由 230 增至 231 席，至少三組由 195 增至 198 席（43.14%），183/436 名稱。131 席同時符合原欄位核對。補充清單 10/10。距 414 席差 216 席。

| 健保品項 | 三組原始研究 | 產品與研究限制 |
|---|---|---|
| BC24027100 imatinib mesylate | [rifampin](https://pubmed.ncbi.nlm.nih.gov/14605865/) 使母藥外推 AUC 降 74%，CGP74588 的 24 小時及外推 AUC 方向不同。[ketoconazole](https://pubmed.ncbi.nlm.nih.gov/15138710/) 使母藥外推 AUC 增 40%。[acetaminophen](https://pubmed.ncbi.nlm.nih.gov/21219400/) 限每期單次給藥。 | 仿單與研究對清除率變化的表述、imatinib 給藥天數有差異。保留各自的數字。 |
| BC25413100 tamsulosin HCl | [finasteride](https://pubmed.ncbi.nlm.nih.gov/25465944/)、[paroxetine](https://pubmed.ncbi.nlm.nih.gov/21496064/)、[mirabegron](https://pubmed.ncbi.nlm.nih.gov/24755125/)。最後一篇的兩臂各 24 人，單次 tamsulosin 與單次 mirabegron 的外推 AUC 比各為 1.61 和 0.84。 | 研究膠囊與本品持續性藥效膜衣錠分開。另篇 ketoconazole 組缺鹽型核對。 |
| AC33873229 oxytocin | [dexmedetomidine](https://pubmed.ncbi.nlm.nih.gov/35524415/)、[phenylephrine](https://pubmed.ncbi.nlm.nih.gov/19741494/) 的 20 人亞組、[calcium chloride](https://pubmed.ncbi.nlm.nih.gov/25935422/) 剖腹產試驗。 | 兩份掃描 PDF 第 1 頁可見同一藥證與 10 IU/mL，包裝記載不同。保留文字擷取限制。判讀途徑需分清一般用法與誘發或刺激分娩，核准版次仍待查。 |

以 `query_pharmacy` 查詢 `{"intent":"interaction","query":"imatinib mesylate","context":{"partner":"simvastatin"}}`。[同一篇研究](https://pmc.ncbi.nlm.nih.gov/articles/PMC2394453/)摘要報告母藥外推 AUC 3.5 倍，正文討論約 3 倍。表 2 合用與單用的平均 AUC 分別為 137.7 與 47.2 ng·h/mL，表 3 量測羥酸代謝物。彙總方法待查。這一對暫不計入，保留[全文追溯與兩份 XML 取件失敗](architecture/atc3/s20-access.json)。[另兩項仿單差異](architecture/atc3/source-recheck-s20b.json)的全文查詢僅回傳存取提示，保留摘要限制。無法用模型決定作者的統計方法，本輪未用四庫推算替代原文。

執行 `python scripts/atc3_product_evidence.py lookup AC33873229` 可見兩份文件雜湊與頁碼。[產品核對](architecture/atc3/product-114-s20b-review.json)累計 198 份收件、257 項對照，排除 25 項來源差異後 31 席達三項產品對照。[待查終點與訊號](architecture/audits/ddi-20261231-s20b-queue.json)分別為 8 與 34 項。

### 重播跨批閱讀清單

在開發環境以 Bash 執行下列命令。輸出須為新路徑，原始 PubMed Search MCP 收件留在本機。固定重播使用本批清單的檔名，新增批次則另傳新版進度及收件清單。

```bash
a=docs/architecture/atc3
python scripts/atc3_triage.py "$a/progress-114-s20b.json" .cache/atc3 .cache/atc3/s20-replay.json --sweep \
  "$a"/{follow-114,pk-receipts,q3-receipts,r1-receipts,r2-receipts,r2-recheck-receipts,r3-receipts,r4-receipts,r4-recheck-receipts,r5-receipts,r6-receipts,r7-receipts,r7c-receipts,r8-receipts,r9-receipts,r9c-receipts,s10-receipts,s11-receipts,s11c-receipts,s12-receipts,s13-receipts,s14-receipts,s15-receipts,s16-receipts,s17-receipts,s18-receipts,s19-receipts,s20-receipts,screen-114}.json
```

[跨批清單](architecture/atc3/sweep-114-s20b.json)重用 29 份清單的 1,337 次檢索，14,142 筆命中對應 11,359 個 PMID。先核對檔案雜湊及 PMID 順序。相同 PMID 若標題、摘要、文章類型或 MeSH 不一致，另列收件差異（223 個），不直接判為臨床矛盾。其餘以未滿三組的代表名稱交叉搜尋，排除已有或暫停的夥伴。709 篇候選涉及 98 個名稱，優先核讀僅差一位夥伴的 43 篇。相互比較、安慰劑及背景用藥也可能同時出現。只有核對實際併用、終點及人體證據後才可收錄。

[逐一追查](architecture/atc3/last-partner-s20b.json)十個原本只有兩位夥伴的名稱後，八個仍未補足。其餘工作依[逐席清單](architecture/atc3/triage-114-s20b.json)持續。

<a id="s21b"></a>

## s21b 研究條件與仿單重試

2027-01-01 核對前一日的[查詢收據](architecture/atc3/s21-receipts.json)。29 次新檢索加上一次 temozolomide 舊檢索，共 336 筆命中、321 個 PMID。依原始研究摘要新增 14 對，另兩篇補充既有配對。累計 897 對、798 篇。[凍結差異](architecture/audits/ddi-20261231-s21b.json)保留原有 883 對，原先 876 對有研究連結的仍可追溯。[未解](architecture/audits/ddi-20261231-actions-s21b.json)維持 8 項終點缺口與 34 項訊號。

[固定分母](architecture/atc3/progress-114-s21b.json)達三位研究夥伴者由 198 增至 202/459（44.0%），名稱由 183 增至 187/436，原登記欄位一致由 131 增至 134 席。高風險補充清單仍為 10/10。離 414 席還差 212 席。分開檢查四個新增名稱。

- Temozolomide 與 oxcarbazepine、topiramate 同出 [PMID 18612799](https://pubmed.ncbi.nlm.nih.gov/18612799/)。15 人納入，10 人可分析。前者測 MHD，兩段分別 5、8 筆比較，早期基準單位待核。後者各 14 筆，多療程不能重計人數。未達顯著不能證實等效。
- Estradiol 與 progesterone 的[挑戰研究](https://pubmed.ncbi.nlm.nih.gov/39184322/)限認知作業條件。另篇 [PMID 22266175](https://pubmed.ncbi.nlm.nih.gov/22266175/) 的兩種挑戰共用 24 人，腦區活化不能推論長期療效。AC39822100 第 1 節為 estradiol valerate 2 mg，口服途徑相同仍須核對酯型。
- Minocycline 與 [oxycodone](https://pubmed.ncbi.nlm.nih.gov/34298029/) 或 [dextroamphetamine](https://pubmed.ncbi.nlm.nih.gov/20838775/) 的主觀反應，分別與止痛及實際選擇行為分開。補充的 [progesterone 試驗](https://pubmed.ncbi.nlm.nih.gov/21350928/) 不重計 triazolam。[心絞痛試驗](https://pubmed.ncbi.nlm.nih.gov/3127076/) 未解決 acetylcysteine 與 nitroglycerin 的耐受性差異。

[產品增量](architecture/atc3/product-114-s21b-review.json)共 199 份收件，257 項對照，含 25 項來源差異。排除這些差異後有 31 席達三項。另有 33 項暫停。三席 TFDA 逾時為零位元組，僅存[取得失敗紀錄](architecture/atc3/insert-retry-s21b.json)，未確認核准版本、途徑或適用性。下一批對原網址重取，新增獨立收件與途徑核對，不回填舊批。

```bash
a=docs/architecture/atc3
python scripts/atc3_product_evidence.py retry-plan --batch s21b
python scripts/atc3_product_evidence.py lookup AC56316100
python scripts/atc3_triage.py "$a/progress-114-s21b.json" .cache/atc3 .cache/atc3/s21-replay.json --sweep \
  "$a"/{screen-114,follow-114}.json "$a"/{pk,q3,r*,s1*,s20,s21}-receipts.json
```

末行需本機原始檢索快取與未占用的輸出檔。[跨批清單](architecture/atc3/sweep-114-s21b.json)去重至 1,366 次檢索、14,467 筆命中、11,548 個 PMID。隔離 223 個收件差異，582 篇為待讀候選。[八個原先差一位的名稱](architecture/atc3/last-partner-s21b.json)仍缺直接研究。[剩餘 257 席](architecture/atc3/triage-114-s21b.json)中另有 calcium gluconate、mosapride、neomycin 現在差一組。先逐一核對同時給藥、劑型與獨立終點。

<a id="s22b"></a>

## s22b 正文段落、重複收件與產品重試

2027-01-01。以 114 年 459 席為[固定分母](architecture/atc3/progress-114-s22b.json)，具三位研究夥伴由 202 增至 204 席（44.4%），距 414 席差 210 席。登記欄位一致且滿三位由 134 增至 136 席。不同名稱由 187 增至 189/436，另列高風險 10/10。累計 908 對、813 篇。[新增 11 對及 15 篇](architecture/audits/ddi-20270101-s22b.json)，原 897 對中有研究連結的 890 對仍可追查。保留 [8 項終點缺口與 36 項訊號](architecture/audits/ddi-20270101-actions-s22b.json)。

- Eplerenone 的 [CKD 交叉試驗](https://pubmed.ncbi.nlm.nih.gov/35440501/)有 ACE 抑制劑或 ARB 背景，尿白蛋白為次要終點。高血鉀的整體檢定不能代表個別組間比較。另查 [ramipril](https://pubmed.ncbi.nlm.nih.gov/32998143/) 與 [cinacalcet](https://pubmed.ncbi.nlm.nih.gov/36316798/)。BC24306100 的類別警示未計為直接指名。
- [Neomycin 與 metronidazole](https://pubmed.ncbi.nlm.nih.gov/115830/) 的志願者糞便菌群研究，未核實給藥途徑，不能套用 N011122342 軟膏。另列 [neomycin sulfate 與 spironolactone](https://pubmed.ncbi.nlm.nih.gov/525647/)，只測 canrenone。
- [Mosapride 與 omeprazole](https://pmc.ncbi.nlm.nih.gov/articles/PMC3342890/) 摘要列 3.22、4.21，正文 Results 下 Average pH 首段反向排列。保留未解，追圖一及勘誤。[Rabeprazole 試驗](https://pmc.ncbi.nlm.nih.gov/articles/PMC5479994/) 兩併用組直接比較 P=0.116。原文統計量標示仍待核對。
- Calcium gluconate 與 verapamil 的[先補鈣](https://pubmed.ncbi.nlm.nih.gov/3662276/)、[長期治療後](https://pubmed.ncbi.nlm.nih.gov/3615342/)及[單次口服後](https://pubmed.ncbi.nlm.nih.gov/3438222/)研究，給藥時序與族群不同，血壓、心率及傳導分開解讀。此對及前述 omeprazole 均不計第三位夥伴。
- [Denosumab 與 midazolam](https://pmc.ncbi.nlm.nih.gov/articles/PMC4184705/) 表 2 分析 17 人，峰值幾何平均比 1.04，90% CI 0.93–1.17。表 3 的算術平均不代替原比值。

[本批 26 份收據](architecture/atc3/s22-receipts.json)含一次重用，184 筆命中、183 個 PMID、一項零命中。[十一個原本差一位的名稱](architecture/atc3/last-partner-s22b.json)十個仍缺，另新增 neomycin sulfate。[九項全文請求](architecture/atc3/s22-access.json)分開標示預覽、存取提示與無法取得。Atomoxetine 試驗方法預覽記載 18 mg 及廠商，鹽型仍未核實。

[產品增量](architecture/atc3/product-114-s22b-review.json)累計 200 份仿單收件，257 項對照，25 項來源差異，另 33 項暫停。排除差異後 31 席有三項對照。[六次逾時](architecture/atc3/insert-retry-s22b.json)中三席再試、一席新增，另兩席僅為候選。重試須綁定原收據、網址、證號及較晚觀測時間。

```bash
a=docs/architecture/atc3
python scripts/atc3_product_evidence.py lookup N011122342
python scripts/atc3_product_evidence.py retry-plan --batch s22b
python scripts/atc3_triage.py "$a/progress-114-s22b.json" .cache/atc3 .cache/atc3/s22-replay.json --split-reviewed --sweep \
  "$a"/{screen-114,follow-114}.json "$a"/{pk,q3,r*,s1*,s20,s21,s22}-receipts.json
```

末行需原始快取及未占用輸出路徑。[跨批結果](architecture/atc3/sweep-114-s22b.json)共 1,391 次檢索，14,649 筆命中，11,650 個 PMID，隔離 223 個版本差異。按 PMID、雙向藥對及摘要雜湊分離十項已讀，同篇其他藥對仍待審。摘要不同或缺失時標記 recheck_capture。570 篇待讀，優先核對 55 篇只差一位的候選。逐席工作見[剩餘 255 席](architecture/atc3/triage-114-s22b.json)。

<a id="s23b"></a>

## s23b 檢索收件與多組研究

2027-01-01。[固定分母](architecture/atc3/progress-114-s23b.json)滿三位研究夥伴由 204 增至 210/459（45.8%），距 414 席差 204 席。登記欄位一致且滿三位由 136 增至 141 席，不同名稱由 189 增至 194/436。另列高風險 10/10。[新增 17 對](architecture/audits/ddi-20270101-s23b.json)及 14 篇，累計 925 對與 827 篇。舊 908 對中有研究連結的 901 對仍可追溯。保留 [8 項終點缺口及 36 項未解訊號](architecture/audits/ddi-20270101-actions-s23b.json)。

| 成分與研究 | 核對結果及停止條件 |
|---|---|
| Potassium chloride [6101508](https://pubmed.ncbi.nlm.nih.gov/6101508/) | Propranolol 九人，epinephrine 五人，分開計算。不可將 0.6 mEq/L 當作另一實驗的對照值。A12B-1 緩釋錠與 B05X-3 注射劑共用成分名稱，靜脈負荷不能直接套用至產品。 |
| Human insulin [19459762](https://pubmed.ncbi.nlm.nih.gov/19459762/) | 兩隊列合計 26 人。普通胰島素與 lispro 各搭配 240 與 300 U rHuPH20。早期及晚期暴露方向相反，不推論總暴露。另核 K000739299 成分異文。 |
| Nicorandil [15772515](https://pubmed.ncbi.nlm.nih.gov/15772515/) | 24 名健康男性的前臂血流研究。Glibenclamide（glyburide）、miconazole、indomethacin 共用一篇，未取得各臂人數。局部動脈內試驗不能代替口服錠劑資料。 |
| Tiotropium [17890476](https://pubmed.ncbi.nlm.nih.gov/17890476/) | 60 人在維持治療後分別加用不同短效支氣管擴張劑。兩個加藥組不計為彼此併用。另查 [25956072](https://pubmed.ncbi.nlm.nih.gov/25956072/) 的吸入裝置、單方劑量及固定複方。 |
| Palonosetron [28040235](https://pubmed.ncbi.nlm.nih.gov/28040235/) | Rocuronium 注射後退縮動作發生率 38%，生理食鹽水對照 75%。疼痛分級文字與數字方向不符，待查原表。另篇 [27712113](https://pubmed.ncbi.nlm.nih.gov/27712113/) 評估誘發戒斷症狀，背景及量表不同。 |

[六席新逾時](architecture/atc3/insert-retry-s23b.json)均未取得仿單，累計十席待重試。[產品審查](architecture/atc3/product-114-s23b-review.json)仍為 200 份收件、257 項對照，含 25 項來源差異。排除差異後 31 席達三項對照。另有 33 項暫停。

### 從本機檢索快取分批收錄

使用 Bash，保留原始檢索計畫及未占用輸出路徑。前兩行指令以本批開發機的暫存檔為例。未持有快取可讀取版控中的[收件結果](architecture/atc3/s23-intake.json)、[有效收據](architecture/atc3/s23-receipts.json)及產品查詢。

```bash
c=.cache/atc3
a=docs/architecture/atc3
python scripts/ddi_update.py intake "$c/hits" "$c/intake.json" "$c"/s23{plan,more,fixed,last}.json \
  --replace s23-tiotropium-rescue s23-tiotropium-rescue-fixed --ready "$c/accepted.json"
python scripts/atc3_progress.py capture "$c/accepted.json" "$c/receipts.json" --cache "$c"
python scripts/atc3_triage.py "$a/progress-114-s23b.json" "$c" "$c/sweep.json" --split-reviewed --sweep \
  "$a"/{screen-114,follow-114}.json "$a"/{pk,q3,r*,s1*,s20,s21,s22,s23}-receipts.json
python scripts/atc3_product_evidence.py lookup AC60560100
python scripts/atc3_product_evidence.py retry-plan --batch s23b
```

45 次查詢中一次帶欄位警告，兩筆命中均隔離。人工移除 FEV(1) 欄位寫法後以新 ID 重查，取得 15 筆。有效 44 次共 344 筆、336 個 PMID，兩次確認零命中。警告、頁面不完整、總數未知或 PMID 異常皆停止封裝。同一決策引用多次檢索，若同一 PMID 內容不同也須回查。收件成功仍須逐篇核對。

[跨批結果](architecture/atc3/sweep-114-s23b.json)共 1,435 次查詢、14,993 筆命中、11,856 個 PMID。隔離 223 個版本差異、分離八項已收，483 篇待讀，優先核對 57 篇只差一位的候選。[前批差一位的十一個名稱](architecture/atc3/last-partner-s23b.json)仍未補足。其餘工作見[249 席清單](architecture/atc3/triage-114-s23b.json)。

<a id="s24b"></a>

## s24b 甲狀腺、血管反應與已收文獻核對

2027-01-01。[固定分母](architecture/atc3/progress-114-s24b.json)由 210 增至 213/459（46.4%），距 414 席差 201 席。登記欄位一致且滿三位由 141 增至 144 席，不同名稱由 194 增至 197/436，高風險另列 10/10。[新增十對](architecture/audits/ddi-20270101-s24b.json)及十篇，累計 935 對、837 篇，舊 925 對中 918 對的研究連結仍可追溯。保留 [8 項終點缺口與 36 項未解訊號](architecture/audits/ddi-20270101-actions-s24b.json)。

| 成分及原始研究 | 可重播的觀察與停止條件 |
|---|---|
| Methimazole [3168311](https://pubmed.ncbi.nlm.nih.gov/3168311/) | Sodium ipodate 臂七人第四日 T3 均回正常。不可把人數套到 potassium iodide 臂。兩組結果相近也不能證明等效。 |
| Propylthiouracil（PTU）[805160](https://pubmed.ncbi.nlm.nih.gov/805160/) | 無甲狀腺者共 15 次研究。每日 100 μg L-T4 組加 PTU 後 T3 由 120 降至 83 ng/dL，停後回升到 113。與 BC25533100 第 7 節的轉換抑制方向一致。不可將次數當人數或據此推算個人劑量。 |
| 碘 131 [16735487](https://pubmed.ncbi.nlm.nih.gov/16735487/)、[15356044](https://pubmed.ncbi.nlm.nih.gov/15356044/) | 前者比較持續和中斷 methimazole 的攝取率。後者 PTU 在治療前四天已停用。分開預處理、攝取率與治癒終點，保留調整模型和未調整結果差異。 |
| Acetylcysteine（NAC）[9676716](https://pubmed.ncbi.nlm.nih.gov/9676716/)、[11153725](https://pubmed.ncbi.nlm.nih.gov/11153725/) | 靜脈和局部動脈內 NAC 的 nitroglycerin 反應不同，未計入此配對。Nicorandil 的直徑與血流反應分開。Acetylcholine 與 sodium nitroprusside 分別為血管刺激試驗，不能外推至口服製劑。 |
| Calcium gluconate [6642762](https://pubmed.ncbi.nlm.nih.gov/6642762/) | 31 位患者，摘要列先給 verapamil 21 次及先給鈣 13 次，追查重複給藥和分組，原爭議繼續暫停。 |

[仿單收件](architecture/atc3/insert-retry-s24b.json)有四筆新逾時，其中 A12A-3 尚未達三位夥伴。其餘三席加入待重試，累計十三席。C01D-1 新增冠脈研究時沿用原逾時收據，未增加下載次數。[產品對照](architecture/atc3/product-114-s24b-review.json)共 200 份收件、258 項對照。38 席有三項以上對照，排除 25 項來源差異後為 32 席。另有 33 項暫停。

### 在核讀前標出舊配對

使用開發機的原始檢索快取及未占用輸出檔。先指定本批開始前的圖譜，避免用新增研究回頭標示自己。沒有快取可直接查[收件結果](architecture/atc3/s24-intake.json)及[檢索式與 PMID](architecture/atc3/s24-receipts.json)。

```bash
c=.cache/atc3
python scripts/ddi_update.py intake "$c/hits" "$c/replay-intake.json" "$c/s24plan.json" "$c/s24thy.json" --through 20270101-s23b --ready "$c/replay-ready.json"
python scripts/atc3_progress.py capture "$c/replay-ready.json" "$c/replay-receipts.json" --cache "$c"
python scripts/atc3_product_evidence.py lookup BC25533100
python scripts/atc3_product_evidence.py retry-plan --batch s24b
```

29 組查詢含 3 次零命中，218 筆命中共 210 個 PMID。13 篇已有相同摘要，9 篇涉及帶訊號的配對。既有研究依 PMID 展列各藥對和訊號，摘要不同或缺少雜湊時須重新核讀。保留其他試驗組與全部有效查詢，不能由舊配對推定其他臂已審。[跨批清單](architecture/atc3/sweep-114-s24b.json)累計 1,464 次檢索、15,211 筆命中、12,000 個 PMID。隔離 223 個版本差異，491 篇候選待讀。追查[十一個尚差一位的成分](architecture/atc3/last-partner-s24b.json)與[全數 246 席缺口](architecture/atc3/triage-114-s24b.json)。

<a id="s25b"></a>

## s25b 刺激試驗、名稱核對與仿單重試

2027-01-01。[固定分母](architecture/atc3/progress-114-s25b.json)由 213 增至 218/459（47.5%），距 414 席還差 196 席。登記欄位一致且滿三位由 144 增至 146 席，不同名稱由 197 增至 202/436，高風險清單另列 10/10。[新增 16 對](architecture/audits/ddi-20270101-s25b.json)與 14 篇，累計 951 對、851 篇。舊 935 對中有研究連結的 928 對仍可追溯。[8 項終點缺口與 36 項訊號](architecture/audits/ddi-20270101-actions-s25b.json)繼續追查。

用 `query_pharmacy` 查 `{"intent":"interaction","query":"montelukast sodium","context":{"partner":"mannitol"}}`，會回傳 [11371412](https://pubmed.ncbi.nlm.nih.gov/11371412/) 的研究結果和 [15776131](https://pubmed.ncbi.nlm.nih.gov/15776131/) 的名稱依據。後者只支持對應圖譜中的 `montelukast (sodium)`。檢查題名、摘要雜湊及配對連結，未指定鈉鹽時停止。這筆名稱對照沒有仿單佐證。把夥伴改成 loratadine 會回傳 `add_on_only`，[10979060](https://pubmed.ncbi.nlm.nih.gov/10979060/) 僅比較加藥療效，不增加第三位夥伴。

| 席次及原始文獻 | 觀察範圍與停止條件 |
|---|---|
| B05B-3 mannitol [11371412](https://pubmed.ncbi.nlm.nih.gov/11371412/)、[16135166](https://pubmed.ncbi.nlm.nih.gov/16135166/) | 吸入激發後，fexofenadine 降低敏感度，montelukast 加快恢復。兩藥分別比較安慰劑。咳嗽與支氣管收縮分開，不能直接套用至注射劑。 |
| A11H-1 pyridoxine [6801073](https://pubmed.ncbi.nlm.nih.gov/6801073/) | 六名閉經患者中五人分日接受刺激。TRH 與 chlorpromazine 的泌乳素反應未見顯著變化，不推論等效。 |
| C02A-1 clonidine HCl [2015177](https://pubmed.ncbi.nlm.nih.gov/2015177/) | Yohimbine 逆轉對光反射、血壓及警醒度變化。另測汗腺對 carbachol 的反應，未見改變。 |
| R03A-1 terbutaline sulfate [6148733](https://pubmed.ncbi.nlm.nih.gov/6148733/)、[8131528](https://pubmed.ncbi.nlm.nih.gov/8131528/) | 兩種 β 阻斷劑是分期比較。靜脈或皮下試驗不能直接套用至吸入液。 |
| S01F-3 phenylephrine HCl [39815060](https://pubmed.ncbi.nlm.nih.gov/39815060/)、[9241098](https://pubmed.ncbi.nlm.nih.gov/9241098/) | 全身升壓與手背靜脈反應分開。保留 ATC 欄位差異，不套用至點眼液。 |

另有兩項結果暫不採計。[Mannitol 與 cisplatin](https://pmc.ncbi.nlm.nih.gov/articles/PMC9302254/) 的摘要及正文將 7/23 列為 37.4%，表二在 XML 中僅有圖檔連結，須核對原圖與更正紀錄。[Terbutaline 與 ipratropium](https://pubmed.ncbi.nlm.nih.gov/30156361/) 的入院百分比與分組人數不合，ICU 風險比信賴區間與 P 值也須回查。

### 批次重播

[檢索紀錄](architecture/atc3/s25-receipts.json)含 41 組查詢、4 次零命中，273 筆共 262 個 PMID。[收件核對](architecture/atc3/s25-intake.json)標出 12 篇既有研究，含 D-thyroxine 的 [7094972](https://pubmed.ncbi.nlm.nih.gov/7094972/)，排除異名重收。[前批差一位的十一個名稱](architecture/atc3/last-partner-s25b.json)仍待補。[跨批清單](architecture/atc3/sweep-114-s25b.json)共 1,505 次查詢、15,484 筆、12,173 個 PMID，隔離 224 個版本差異，467 篇待核讀。[241 席待查清單](architecture/atc3/triage-114-s25b.json)含 234 個名稱。

以下指令使用本機原始收件與未占用輸出檔。先確認健保碼、證號、唯一來源、帶時區時間、逾時狀態及零位元組。拒收重複、非逾時及額外欄位，僅保存公開欄位與原始列雜湊。新批人工核對後將輸出 SHA-256 登記於 `RETRY_LOGS`，再執行產品收件與路徑核對。若已有收件，不可改記為逾時。

```bash
c=.cache/atc3
python scripts/ddi_update.py intake "$c/hits" "$c/replay25.json" "$c/s25plan.json" "$c/s25more.json" "$c/s25last.json" --through 20270101-s24b
python scripts/atc3_product_evidence.py timeout-ledger "$c/s25retry-fail.jsonl" "$c/retry25.json" --batch s25b
python scripts/atc3_product_evidence.py retry-plan --batch s25b
python scripts/atc3_product_evidence.py lookup AC30859421
```

[六筆新逾時](architecture/atc3/insert-retry-s25b.json)中的 R03D-2 僅列候選，其餘五席使待重試累計十八席。[產品審查](architecture/atc3/product-114-s25b-review.json)仍為 200 份收件、258 項對照、33 項暫停。38 席有三項以上對照，扣除 25 項來源差異後為 32 席。

<a id="s26b"></a>

## s26b 局部給藥的證據邊界與同證多檔

2027-01-01。[固定分母](architecture/atc3/progress-114-s26b.json)由 218 增至 224/459（48.8%），距 414 席差 190 席。登記欄位一致且達三位夥伴由 146 增至 148 席，按名稱則由 202 增至 205/436。額外高風險清單 10/10。三種成分跨六席，僅代表成分有研究。[新增 9 對、10 篇](architecture/audits/ddi-20270101-s26b.json)，累計 960 對、861 篇。舊 951 對中的 944 對研究連結保留。[8 項終點缺口及 36 項訊號](architecture/audits/ddi-20270101-actions-s26b.json)仍待釐清。

| 席次與人體研究 | 判讀與停止條件 |
|---|---|
| B05B-2、B05C-1、B05X-1 氯化鈉 | [nedocromil sodium](https://pubmed.ncbi.nlm.nih.gov/1359818/) 及 [furosemide](https://pubmed.ncbi.nlm.nih.gov/8497817/) 提高吸入高張氣霧造成 FEV1 降低 20% 的劑量。[salbutamol](https://pubmed.ncbi.nlm.nih.gov/10231333/) 減輕誘痰時支氣管收縮。三項都不支持推論注射或外用。 |
| D07X-1、R01A-2 mometasone furoate | [formoterol fumarate](https://pubmed.ncbi.nlm.nih.gov/27128612/) 分開吸入對單方的 AUC 比 0.98。[indacaterol acetate](https://pubmed.ncbi.nlm.nih.gov/26845343/) 固定複方峰值比 1.19，上限 1.26。作者認為無臨床相關作用，無法分離配方影響。AMP [鼻內](https://pubmed.ncbi.nlm.nih.gov/17002709/)及[下氣道](https://pubmed.ncbi.nlm.nih.gov/10808170/)激發的終點不同，只計一位夥伴。不得轉用到乳膏。 |
| C01E-3 alprostadil | [prazosin](https://pubmed.ncbi.nlm.nih.gov/9554347/) 尿道內組合反應按給藥次數計，高劑量組合低血壓最常見。[procaine](https://pubmed.ncbi.nlm.nih.gov/8072075/) 和 [lidocaine](https://pubmed.ncbi.nlm.nih.gov/7771004/) 分別研究海綿體內注射疼痛。不能轉用至其他注射途徑。 |

查 `query_pharmacy` 的 `{"intent":"interaction","query":"sodium chloride","context":{"partner":"furosemide"}}` 取得吸入警示。更換夥伴為 mannitol 時回傳未知，不能排除交互作用。

[47 組檢索](architecture/atc3/s26-receipts.json)共 320 筆、301 個 PMID，2 次零命中。[收件核對](architecture/atc3/s26-intake.json)標出 6 篇已讀研究。[十二個只差一位夥伴的成分](architecture/atc3/last-partner-s26b.json)皆保留下一步。[26360835](https://pubmed.ncbi.nlm.nih.gov/26360835/) 的細胞運輸結果無法代替 pramipexole 人體清除率比較，參考文獻工具未回傳清單。[21169002](https://pubmed.ncbi.nlm.nih.gov/21169002/) 全文有商品名，[14680080](https://pubmed.ncbi.nlm.nih.gov/14680080/) 未取得正文，未確認研究用 montelukast 鹽型。[跨批重播](architecture/atc3/sweep-114-s26b.json)彙整 12,425 個 PMID，隔離 224 個版本差異，485 個待讀。詞典按首字分組，同組優先完整長名稱，保留詞界及連字號限制。

[仿單逾時](architecture/atc3/insert-retry-s26b.json)新增六席、八個網址。AA10654277 原欄位含分號，串接網址的失敗紀錄已排除。用 `atc3_inserts.links` 拆分、去重及排序。每個網址均須獨立回傳逾時且零位元組。多檔依網址排序記錄於 `receipts`，逐筆保留觀測時間及原始列 SHA-256，串接摘要的原始位元組再取 SHA-256。缺檔、重複、混入成功或錯誤證號即停止，不能視為全數逾時。[產品審查](architecture/atc3/product-114-s26b-review.json)累計 24 席待重試，未增加仿單證據。200 份收件、258 項對照中 25 項來源差異，38 席有至少三項對照，排除來源差異後 32 席。另有 33 項暫停。

在開發環境重播，前兩項需保留原始本機收件及新的輸出路徑。後兩項可直接讀取已提交的紀錄。

```sh
c=.cache/atc3
python scripts/ddi_update.py intake "$c/hits" "$c/replay26.json" "$c/s26plan.json" "$c/s26more.json" "$c/s26last.json" --through 20270101-s25b
python scripts/atc3_product_evidence.py timeout-ledger "$c/s26retry-fail.jsonl" "$c/retry26.json" --batch s26b
python scripts/atc3_product_evidence.py retry-plan --batch s26b
python scripts/atc3_product_evidence.py lookup AA10654277
```

<a id="s27b"></a>

## s27b 重播試驗組、激發終點及時間差異

2027-01-01。[固定分母](architecture/atc3/progress-114-s27b.json)由 224 增至 230/459（50.1%），距 414 席差 184 席。欄位一致且至少三位夥伴由 148 增至 152 席，按名稱則由 205 增至 211/436。另列高風險清單 10/10。[新增 15 對及 15 篇](architecture/audits/ddi-20270101-s27b.json)，合計 975 對、876 篇。舊 960 對中的 953 對研究連結仍在。[8 項終點缺口與 36 項訊號](architecture/audits/ddi-20270101-actions-s27b.json)保留。以成分為單位計數，尚未確認台灣品項的劑量、途徑和版本適用性。

| 席次與人體研究 | 可追溯的結果與停止條件 |
|---|---|
| R03D-2 montelukast (sodium) | [14650101](https://pubmed.ncbi.nlm.nih.gov/14650101/) 明載口服鈉鹽。20 名氣喘患者開放試驗，六週後腺苷單磷酸激發 PC20 未變。運動耐受度及呼氣 NO 改善不能代替該終點。[10979060](https://pubmed.ncbi.nlm.nih.gov/10979060/) 的 loratadine 加藥結果仍不計。 |
| N04A-2 biperiden | [citalopram](https://pubmed.ncbi.nlm.nih.gov/25466702/) 未逆轉記憶障礙。[remoxipride](https://pubmed.ncbi.nlm.nih.gov/7870930/) 相互血中濃度未變，作者總結單劑無交互作用，仍保留泌乳素 AUC 小幅上升（P=0.04）。[bromocriptine](https://pubmed.ncbi.nlm.nih.gov/2375243/) 合用組五人，另臂 levodopa 濃度單位待查。[rivastigmine](https://pubmed.ncbi.nlm.nih.gov/16041534/) 只有分開用藥組。 |
| C03B-1 indapamide | [6869204](https://pubmed.ncbi.nlm.nih.gov/6869204/) 同一升壓目標所需 phenylephrine 由 5.03 增至 10.72 μg/kg，angiotensin II 由 16.7 增至 31.7 ng/kg，代表敏感度降低。[3341390](https://pubmed.ncbi.nlm.nih.gov/3341390/) 區分外源 norepinephrine 升壓反應與內源濃度。 |
| G03C-2 estrogen conjugated | acetylcholine 激發分[男性冠脈](https://pubmed.ncbi.nlm.nih.gov/9352971/)與[停經後女性前臂](https://pubmed.ncbi.nlm.nih.gov/9335408/)血流，不能與[口服雌激素後的腺苷輸注](https://pubmed.ncbi.nlm.nih.gov/11579354/)併算。 |
| G03G-1 clomiphene citrate | [2209876](https://pubmed.ncbi.nlm.nih.gov/2209876/) 在反覆出現子宮頸黏液不良者比較口服微粒化 estradiol、結合型雌激素和安慰劑。12 人共 36 週期，三組總體 P=0.96，未報成對檢定。按各組相對安慰劑的實測評分記錄，無法確立等效。[1730327](https://pubmed.ncbi.nlm.nih.gov/1730327/) 觀察 ethinyl estradiol 逆轉內膜增長減少，不推論妊娠。 |
| G03H-1 cyproterone acetate | [合成 TRH](https://pubmed.ncbi.nlm.nih.gov/6233752/) 治療前後只有五人可比較。[dexamethasone](https://pubmed.ncbi.nlm.nih.gov/2421511/) 抑制試驗與基礎皮質醇分開。insulin 低血糖刺激的 ACTH 反應[兩週相近](https://pubmed.ncbi.nlm.nih.gov/204140/)，[第六個月起增強](https://pubmed.ncbi.nlm.nih.gov/2998129/)，未指明胰島素製劑。 |

以 `query_pharmacy` 查 `{"intent":"interaction","query":"montelukast sodium","context":{"partner":"adenosine monophosphate"}}`。換成 adenosine 即停止。查 biperiden 和 rivastigmine 也回傳未知。陰性結果及未命中都不能證明安全。

[收件檢查](architecture/atc3/s27-intake.json)隔離 s27-zinc-pk 的片語警告，保留替換紀錄。[有效檢索](architecture/atc3/s27-receipts.json)共 46 組，6 次零命中，220 筆共 215 個 PMID。指定 `--through` 和 `--study-details` 可在收件時檢視七篇已讀研究各組的設計、關係、終點、方向及可用的段落位置。摘要雜湊有異仍須回讀，舊組別不代表同篇其他組已審過。[跨批清單](architecture/atc3/sweep-114-s27b.json)彙整 12,575 個 PMID，224 個版本差異另列，502 個候選待讀。

[十二個差一位夥伴的成分](architecture/atc3/last-partner-s27b.json)有十一個仍待追查。[31243774](https://pubmed.ncbi.nlm.nih.gov/31243774/) 及 [30809820](https://pubmed.ncbi.nlm.nih.gov/30809820/) 來函未取得正文，追 PMC6710514、PMC6475677 和完整併用時序。[26839321](https://pubmed.ncbi.nlm.nih.gov/26839321/) 報告嗜睡評分增幅降低 60%，按 1.82 與 3.57 直接換算約 49%。全文工具未取得正文，須核對分母、調整模型及勘誤，未列入圖譜。

[新增六席逾時](architecture/atc3/insert-retry-s27b.json)，R03D-2 使用新觀測，保留 s25b 候選紀錄。[產品審查](architecture/atc3/product-114-s27b-review.json)更新 G03C-1 口服途徑。累計 30 席 32 網址待重試，200 份仿單收件、258 項對照、25 項來源差異，另有 33 項暫停。38 席至少三項對照，排除差異後 32 席。

前兩項重播需本機原始收件及未占用的輸出路徑。最後一項直接讀取已提交資料。

```sh
c=.cache/atc3
python scripts/ddi_update.py intake "$c/hits" "$c/replay27.json" "$c/s27plan.json" "$c/s27more.json" "$c/s27last.json" --through 20270101-s26b --study-details --replace s27-zinc-pk s27-zinc-pk2
python scripts/atc3_product_evidence.py timeout-ledger "$c/s27retry-fail.jsonl" "$c/retry27.json" --batch s27b
python scripts/atc3_product_evidence.py lookup BC22778100
```

<a id="s28b"></a>

## s28b 同成分跨劑型的研究與名稱對照

2027-01-01。[達三位夥伴的席次](architecture/atc3/progress-114-s28b.json)由 230 增至 236/459（51.4%），距 414 席差 178 席。登記欄位一致且達三位由 152 增至 154 席，按名稱由 211 增至 215/436。另列高風險清單 10/10。[新增 10 對及 13 篇](architecture/audits/ddi-20270101-s28b.json)，累計 985 對、889 篇。舊 975 對中 968 對仍有研究連結。[8 項終點缺口與 36 項訊號](architecture/audits/ddi-20270101-actions-s28b.json)保留。

查 `query_pharmacy` 的 `{"intent":"interaction","query":"CALCITRIOL (=DIHYDROXYCHOLECALCIFEROL 1-ALPHA， 25-)","context":{"partner":"sevelamer carbonate"}}`。回傳 [20921291](https://pubmed.ncbi.nlm.nih.gov/20921291/) 的健康志願者口服研究，和 [3131152](https://pubmed.ncbi.nlm.nih.gov/3131152/) 的名稱依據。前一篇已在 s16 收錄，兩種磷結合劑分開試驗。後一篇探討口服四天後的 TRH 刺激反應，每日 1.5 和 3 μg 結果不同。

[登記對照](architecture/atc3/identity-114.json)中的 A11C-1 AC40864100 為軟膠囊，D05A-2 BC23403343 為軟膏。查核兩席的健保碼、唯一成分、劑型、證號、註銷欄及凍結檔雜湊，再核對研究題名、摘要雜湊與圖譜連結。任一身分條件改變即停止重播。兩席均保留原欄位差異。查詢回傳 `registry_spelling` 與 `clinical_transfer=false`，兩份仿單尚待取得，不能將口服研究外推至軟膏。

| 席次與研究 | 觀察範圍與限制 |
|---|---|
| H05B-1 calcitonin salmon | 靜脈鮭魚降鈣素與 calcitriol 在 TRH 激發後的 [TSH](https://pubmed.ncbi.nlm.nih.gov/3150956/) 和[泌乳素](https://pubmed.ncbi.nlm.nih.gov/2855317/)反應不同。胃酸分泌的[壁細胞](https://pubmed.ncbi.nlm.nih.gov/7457018/)與[胃泌素](https://pubmed.ncbi.nlm.nih.gov/569355/)機制均為假說。另見 arginine 刺激的[糖尿病](https://pubmed.ncbi.nlm.nih.gov/7029989/)及[健康](https://pubmed.ncbi.nlm.nih.gov/672618/)受試者。 |
| D04A-1 doxepin (HCl) | [前臂溶液](https://pubmed.ncbi.nlm.nih.gov/7298924/)提高 histamine phosphate 癢感閾值。[capsaicin 合劑](https://pubmed.ncbi.nlm.nih.gov/10848721/)起效較快，不能推論協同。[合用 triamcinolone acetonide](https://pubmed.ncbi.nlm.nih.gov/10426891/)的藥動結果只來自 24 人中可測濃度的 9 人。 |
| A01A-1、R01A-3 triamcinolone acetonide | [兒童鼻噴六週](https://pubmed.ncbi.nlm.nih.gov/9500747/)後的 cosyntropin 刺激不能證明長期安全。Methacholine 反應分開列[成人吸入](https://pubmed.ncbi.nlm.nih.gov/11136260/)及[兒童鼻噴](https://pubmed.ncbi.nlm.nih.gov/15236886/)，不得轉用口內膏。 |

可查 `salmon calcitonin` 與 `doxepin hydrochloride`，各自限定研究題名及摘要雜湊。查 doxepin 與 capsaicin，或 triamcinolone 與 methacholine，未指定鹽型或酯型時回傳未知。

[收件](architecture/atc3/s28-intake.json)隔離兩筆片語或用詞警告，保留替換查詢。[50 組有效檢索](architecture/atc3/s28-receipts.json)含 4 次零命中，252 筆共 237 個 PMID。其中一組重用 s26-triamcinolone-challenge。[跨批彙整](architecture/atc3/sweep-114-s28b.json)驗證同 ID 收件一致後僅算一次，累計 1,647 組、12,762 個 PMID，保留 224 個版本差異，514 個候選待讀。

[十一個只差一位的成分](architecture/atc3/last-partner-s28b.json)仍待查。PMC6710514 及 PMC6475677 在 Europe PMC 重試後仍回應 HTTP 500。[527635](https://pubmed.ncbi.nlm.nih.gov/527635/) 未報 noscapine 臂效應量，另篇 [16109080](https://pubmed.ncbi.nlm.nih.gov/16109080/) 未列特定 ACE 抑制劑，暫不計入。

[新增六席八筆逾時](architecture/atc3/insert-retry-s28b.json)包含 D04A-1 三個網址。[產品審查](architecture/atc3/product-114-s28b-review.json)累計 36 席 40 個網址待重試，200 份仿單收件、258 項對照中 25 項來源差異，另有 33 項暫停。38 席至少三項對照，排除差異後 32 席。

前兩項重播需本機原始收件及未占用的輸出路徑。最後一項可直接讀取已提交的紀錄。

```sh
c=.cache/atc3
python scripts/ddi_update.py intake "$c/hits" "$c/replay28.json" "$c/s28plan.json" "$c/s28more.json" "$c/s28extra.json" "$c/s28reuse.json" "$c/s28last.json" "$c/s28fixed.json" --through 20270101-s27b --study-details --replace s28-calcitriol-load s28-calcitriol-load-fixed --replace s28-triamcinolone-lidocaine s28-triamcinolone-lidocaine-fixed
python scripts/atc3_product_evidence.py timeout-ledger "$c/s28retry-fail.jsonl" "$c/retry28.json" --batch s28b
python scripts/atc3_product_evidence.py lookup BC23403343
```

共用查詢的主藥與夥伴欄位均保留 calcitriol 兩個完整登記寫法中定位數字間的逗號。附加成分、逗號分隔的清單或未核實的名稱都不能藉此擴充配對。

<a id="s29b"></a>

## s29b 前置用藥、刺激試驗與結合狀態

2027-01-01。[固定名單重播](architecture/atc3/progress-114-s29b.json)由 236 增至 241/459 席（52.5%），距 414 席差 173 席。達標名稱由 215 增至 220/436。登記欄位一致且達三位仍為 154 席，高風險補充清單維持 10/10。[增量](architecture/audits/ddi-20270101-s29b.json)增加 12 對及 15 篇，累計 997 對與 904 篇。個案與同一對的其他終點不另加夥伴。

### 先查臨床問題

- A12A-3 [calcium gluconate 與 succinylcholine](https://pubmed.ncbi.nlm.nih.gov/6849511/) 在相同 thiopental 誘導背景比較插管後肌痛。80 名手術患者，預處理組 5%，對照組 45%。[另一研究](https://pubmed.ncbi.nlm.nih.gov/1566986/)的氯化鈣不能合併，與 verapamil 的四篇爭議仍保留。
- A03F-1 [mosapride 與 morphine](https://pubmed.ncbi.nlm.nih.gov/16153398/) 的直接比較在 naloxone 前。12 名健康成人未見解除呼吸抑制，不能推論安全。與 omeprazole 的兩項研究仍有差異，台灣產品登記為枸櫞酸鹽二水合物，須核對製劑。
- S01G-1 [先用 histamine](https://pubmed.ncbi.nlm.nih.gov/1576060/)後吸入 sodium cromoglycate，初期吸收加快但總量未變。[先用 sodium cromoglycate](https://pubmed.ncbi.nlm.nih.gov/6421918/) 後做 histamine 激發，PC20 未見顯著差異。重用 [mannitol](https://pubmed.ncbi.nlm.nih.gov/20528598/) 原研究，另收 [adenosine](https://pubmed.ncbi.nlm.nih.gov/2455927/)、[bradykinin](https://pubmed.ncbi.nlm.nih.gov/2547408/) 和 [methacholine](https://pubmed.ncbi.nlm.nih.gov/3105472/) 激發。終點、次序與族群各自保留。
- S01X-3 [omeprazole 兩週](https://pubmed.ncbi.nlm.nih.gov/8273984/)及[九天](https://pubmed.ncbi.nlm.nih.gov/8853757/)研究分開吸收與尿回收率。[cimetidine](https://pubmed.ncbi.nlm.nih.gov/6768534/) 也需區分蛋白結合型及游離型。[metformin](https://pubmed.ncbi.nlm.nih.gov/38901951/) 的口服示蹤試驗只有七人完成，另加鈣一臂未標明鈣鹽。兩張眼用藥證都不能從口服或氣道研究認定產品效果。
- G03X-2 [danazol 期間六人血中 carbamazepine 濃度接近兩倍](https://pubmed.ncbi.nlm.nih.gov/3107168/)。[同位素個案](https://pubmed.ncbi.nlm.nih.gov/3824425/)提示代謝受抑，人員可能重疊。另有 [TRH](https://pubmed.ncbi.nlm.nih.gov/2515206/) 與 [insulin](https://pubmed.ncbi.nlm.nih.gov/9478307/) 刺激研究，不推定臨床劑量或類似物反應。

### 批次收件與重播

[十一項差一位的成分](architecture/atc3/last-partner-s29b.json)用共同的前置、同用及反應詞回查。兩項獲得新夥伴，再查不同鹽型、動物與後續解救藥，九項保留下一步。[收件](architecture/atc3/s29-intake.json)核對 14 個已知 PMID，逐臂保留舊結果。[37 組檢索](architecture/atc3/s29-receipts.json)有 307 筆、298 個 PMID，3 組零命中。後續由[去重清單](architecture/atc3/sweep-114-s29b.json)找新配對。跨批累計 1,684 組檢索、12,982 個 PMID。224 個版本差異仍保留，513 個候選待讀。

[五張藥證皆逾時](architecture/atc3/insert-retry-s29b.json)。[產品審查](architecture/atc3/product-114-s29b-review.json)共 41 席 45 個網址待重試，200 份仿單、258 項對照、25 項來源差異與 33 項暫停。38 席至少三項對照，排除差異後 32 席。登記全名只在凍結代表、證號、劑型、單成分、未註銷狀態及研究來源核實後用於導航。

前兩項需本機原始收件及未占用的輸出路徑，第三項可讀已提交紀錄。

```sh
c=.cache/atc3
python scripts/ddi_update.py intake "$c/hits" "$c/replay29.json" "$c/s29plan.json" "$c/s29more.json" "$c/s29last.json" "$c/s29check.json" --through 20270101-s28b --study-details
python scripts/atc3_product_evidence.py timeout-ledger "$c/s29retry-fail.jsonl" "$c/retry29.json" --batch s29b
python scripts/atc3_product_evidence.py lookup B001973421
```

<a id="s30b"></a>

## s30b 內分泌試驗與批次重播

2027-01-01。[重播固定名單](architecture/atc3/progress-114-s30b.json)從 241 增至 244/459（53.2%），距 414 差 170 席。達三位研究夥伴的名稱由 220 增至 223/436，登記欄位相符且達三位者由 154 增至 156 席，高風險補充清單維持 10/10。[增量](architecture/audits/ddi-20270101-s30b.json)新增 10 對及 8 篇，累計 1,007 對與 912 篇。

- G03X-1 [raloxifene hydrochloride 與 TRH](https://pubmed.ncbi.nlm.nih.gov/12370106/)按骨密度分組，泌乳素峰值降低。另[同一研究](https://pubmed.ncbi.nlm.nih.gov/12737677/)分開 CRF 激發與 dexamethasone 抑制，前者未見變化，後者依激素及時間而異。後續 ACTH 刺激沒有獨立計分。
- N07C-2 flunarizine 研究中，[青少年](https://pubmed.ncbi.nlm.nih.gov/3133923/)與[偏頭痛女性](https://pubmed.ncbi.nlm.nih.gov/3139830/)受 TRH 刺激的泌乳素反應都增強，基礎值結果有別。另列 arginine、GnRH 及[靜脈 domperidone](https://pubmed.ncbi.nlm.nih.gov/3113975/)，不推論口服 domperidone 或台灣鹽型。
- H03B-3 carbimazole 的 [TRH 試驗](https://pubmed.ncbi.nlm.nih.gov/413302/)限 T4 治療背景。[人類 CRH 試驗](https://pubmed.ncbi.nlm.nih.gov/18505442/)有甲狀腺功能正常化，[theophylline 清除率](https://pubmed.ncbi.nlm.nih.gov/6488685/)隨 thyroxine 下降。這些治療前後比較不能將變化歸因於直接藥物作用。

[九個差一位的名稱](architecture/atc3/last-partner-s30b.json)仍待補。[移植後腎毒性個案](https://pubmed.ncbi.nlm.nih.gov/26684920/)同時涉及多種免疫抑制劑，不計為新夥伴。Europe PMC 取 PMC371298、PMC2417346、PMC1884771 原文失敗，不能補足鹽型。[三張證號逾時](architecture/atc3/insert-retry-s30b.json)後，[產品稽核](architecture/atc3/product-114-s30b-review.json)有 44 席 48 個網址待重試，200 份收件、258 項對照、25 項來源差異與 33 項暫停。38 席至少三項對照，排除差異後 32 席。

### 離線核對收件

[原查詢](architecture/atc3/s30-intake.json)有 14 組忽略 before 一詞的警告及 3 組無有效收件，移除該詞逐一替換，前後比較須查摘要。[33 組有效查詢](architecture/atc3/s30-receipts.json)共 280 筆、276 個 PMID，已收 10 個。3 組確認零命中，不能將原先缺件當作零命中。

第一行重播須有原始 SDK 頁面，只讀本機資料。以版本庫中的報告為準，接受清單、收件雜湊、PMID 次序或已知研究與凍結紀錄不同即中止。重播只檢查替換是否從排除項指向不同的有效查詢，兩段查詢的語義仍需人工核對。若原缺件後來補得，另存新批次。可用同一命令回查 s29 收件。最後一行可直接查看已提交的品項審查。

```sh
python scripts/ddi_update.py replay-intake .cache/atc3/hits docs/architecture/atc3/s30-intake.json docs/architecture/atc3/s30-receipts.json
python scripts/atc3_product_evidence.py lookup BB24023100
```

<a id="s31b"></a>

## s31b 腎清除、膽鹼能作用與刺激順序

2027-01-01。[固定分母重播](architecture/atc3/progress-114-s31b.json)從 244 增至 246/459（53.6%），距 414 差 168 席。達三位研究夥伴的名稱由 223 增至 225/436，登記欄位相符且達三位者由 156 增至 157 席，高風險補充清單維持 10/10。[增量](architecture/audits/ddi-20270101-s31b.json)新增 8 對及 9 篇，累計 1,015 對與 921 篇。

- N07A-3 pyridostigmine bromide 的[腎清除研究](https://pubmed.ncbi.nlm.nih.gov/8310710/)包含志願者與重症肌無力患者。pirenzepine 臂有 9 名患者，平均腎清除下降，血中濃度未見顯著變化。ranitidine 臂有 10 名患者，清除率略降未達顯著。全體平均數不能當作配對效應量。
- [GHRH-44](https://pubmed.ncbi.nlm.nih.gov/3093909/)刺激後生長激素反應增強。[重複激發](https://pubmed.ncbi.nlm.nih.gov/3020850/)的第二及第三次反應不同，[腎病兒童](https://pubmed.ncbi.nlm.nih.gov/1680365/)依原反應分層。各研究的激發製劑及人群不能互換，同類刺激只計一個夥伴。[人類 galanin](https://pubmed.ncbi.nlm.nih.gov/8930940/)限實驗性輸注。
- A03B-2 hyoscine butylbromide [先於 propofol](https://pubmed.ncbi.nlm.nih.gov/29402789/)時評估注射疼痛，[隨後給 esmolol](https://pubmed.ncbi.nlm.nih.gov/16296368/)則看心率。背景麻醉藥不能另計。[膽囊收縮素激發](https://pubmed.ncbi.nlm.nih.gov/6464523/)分開口服與靜脈給藥。[glucagon 合用](https://pubmed.ncbi.nlm.nih.gov/22270141/)限 MRI 觀察腸蠕動。台灣 KC00735209 仿單第 3 節的診斷用途包含靜脈途徑，嚴重低血糖用途不含此途徑。不能由途徑相符推論合用適用性。

[九個差一位的名稱](architecture/atc3/last-partner-s31b.json)仍待補。[升壓試驗](https://pubmed.ncbi.nlm.nih.gov/30571543/)方法曾確認 pyridostigmine bromide，未列 atomoxetine 鹽型，PMC6309809 XML 再取 HTTP 500。[腎小管分泌實驗](https://pubmed.ncbi.nlm.nih.gov/26360835/)提及 cimetidine 與 pramipexole 在人體的結果，原實驗使用細胞。兩篇均不增加達標席次。

[收件](architecture/atc3/s31-intake.json)及[33 組檢索](architecture/atc3/s31-receipts.json)共 336 筆、298 個 PMID，已知 4 個，4 組零命中。重用 s30-hyoscine-response，[跨批合併](architecture/atc3/sweep-114-s31b.json)只計一次。[兩張證號共三次逾時](architecture/atc3/insert-retry-s31b.json)後，[產品稽核](architecture/atc3/product-114-s31b-review.json)有 46 席 51 個網址待重試，200 份收件、258 項對照、25 項來源差異與 33 項暫停。38 席至少三項對照，排除差異後 32 席。

第一行需要本機 SDK 收件。其餘查詢可讀已提交紀錄。

```sh
python scripts/ddi_update.py replay-intake .cache/atc3/hits docs/architecture/atc3/s31-intake.json docs/architecture/atc3/s31-receipts.json
python scripts/atc3_product_evidence.py lookup AC36008100
python scripts/atc3_product_evidence.py lookup BC257091G0
```

<a id="s32b"></a>

## s32b 藥動峰值、局部激發及缺仿單連結

2027-01-01。[固定分母重播](architecture/atc3/progress-114-s32b.json)從 246 增至 247/459（53.8%），距 414 差 167 席。達三位研究夥伴的名稱由 225 增至 226/436，登記欄位相符且達三位者維持 157 席，額外高風險清單為 10/10。[增量](architecture/audits/ddi-20270101-s32b.json)新增 9 對及 10 篇，累計 1,024 對與 931 篇。

本輪只有 D04A-3 新達三位夥伴。A10A-3 及 D07A-1 各有兩位直接研究夥伴，另兩組隨機加藥比較只回傳 `add_on_only`，不指定受影響藥物。合計十一個名稱仍差一位夥伴。

- A10A-3 insulin glargine 和 insulin lispro 混合注射相對分開注射，[血清峰值降低](https://pubmed.ncbi.nlm.nih.gov/22564116/)，另篇[血糖鉗夾](https://pubmed.ncbi.nlm.nih.gov/20150302/)顯示早晚時窗方向不同。長期血糖指標無明顯改變不能證明相容，不可據此混合注射。加用 exenatide 的[每日兩次](https://pubmed.ncbi.nlm.nih.gov/21138825/)及[每週一次](https://pubmed.ncbi.nlm.nih.gov/29473704/)試驗均有基礎胰島素劑量變動。
- D04A-3 chlorpheniramine maleate 在[鼻內試驗](https://pubmed.ncbi.nlm.nih.gov/6179976/)有 H1 單用及合併 H2 阻斷比較。[支氣管激發](https://pubmed.ncbi.nlm.nih.gov/6354023/)的 histamine 及 methacholine PC20 分別為 14.2 和 1.85 倍。另篇 [149804](https://pubmed.ncbi.nlm.nih.gov/149804/)同列預防收縮及曲線無顯著變化，全文工具只取得 DOI，未採入。須核對原表、斜率與激發濃度。[吸收速率](https://pubmed.ncbi.nlm.nih.gov/10716040/)有鐘點差異，未明 phenylpropanolamine 鹽型。
- D07A-1 clobetasol propionate 的[前臂激發](https://pubmed.ncbi.nlm.nih.gov/11156588/)區分風團與紅暈。[封包研究](https://pubmed.ncbi.nlm.nih.gov/8884147/)的風團體積在第 12 或 14 天回到對照，保留皮膚狀態與時程差異。[交替洗髮](https://pubmed.ncbi.nlm.nih.gov/21707573/)限與 ketoconazole 單用的療程比較，不能推論混用或協同。

[收件](architecture/atc3/s32-intake.json)隔離 1 組警告並另查，40 組可重播，10 組零命中，284 次命中共 265 個 PMID，4 篇已建檔。另查[九個只差一位的名稱](architecture/atc3/last-partner-s32b.json)，仍未補齊。[仿單](architecture/atc3/product-114-s32b-review.json)重試清單維持 46 席 51 個網址。另有兩個未滿三位夥伴的候選品項下載逾時，另存[原始嘗試](architecture/atc3/insert-retry-s32b.json)。已註銷複方軟膏 N004564321 的凍結登記無網址，保留登記雜湊及研究途徑，產品適用性未知，不加入重試。200 份仿單、258 項對照、25 項來源差異、33 項暫停。38 席至少三項對照，排除差異後 32 席。

首行需要本機原始收件，產品查詢可離線重播。多碼查詢只驗證一次歷次資料，依首次出現順序按健保碼去重。任何代碼不符或不唯一時整批停止。AC29279329 的登記成分寫作 CLOBETASOL-17-PROPIONATE，須核對劑型與原版本。

```sh
python scripts/ddi_update.py replay-intake .cache/atc3/hits docs/architecture/atc3/s32-intake.json docs/architecture/atc3/s32-receipts.json
python scripts/atc3_product_evidence.py lookup-many N004564321 AC56316100 BC21914100
```

<a id="s33b"></a>

## s33b 分開耐受量、激素反應及分時暴露

2027-01-01。[重播](architecture/atc3/progress-114-s33b.json)由 247 增至 250/459（54.5%），距 414 差 164 席。226 增至 229/436 個名稱，登記欄位相符且達標者由 157 增至 160 席，額外高風險 10/10。[增量](architecture/audits/ddi-20270101-s33b.json)新增 11 對、11 篇，累計 1,035 對與 942 篇。

- J01D-2 cefixime 的[兒童第一期研究](https://pubmed.ncbi.nlm.nih.gov/16446328/)比較分開遞增隊列，口服 irinotecan 最大耐受量 40 與 60 mg/m²/日。兩組 SN-38 AUC 在不同劑量測得，不能據此推論相同劑量的交互作用或調整劑量。追兩組均有的 45 mg/m²/日階段。全文工具只回傳權限限制。[後續回顧](https://pubmed.ncbi.nlm.nih.gov/42492490/)多為靜脈療程，短期與原預防療程均有用藥。
- L02A-3 leuprorelin acetate 與 leuprolide acetate 的[名稱依據](architecture/atc3/s33-ingredient.json)只供核對同鹽異名。動物研究未用於人體效應。[兩個前置組](https://pubmed.ncbi.nlm.nih.gov/11019371/)共用 16 名對照。[Flutamide](https://pubmed.ncbi.nlm.nih.gov/11316974/)的睪固酮驟升與 PSA 分開判讀。[Tibolone](https://pubmed.ncbi.nlm.nih.gov/15631865/)的熱潮紅比較不能推論腫瘤反應。
- G03C-3 estriol 的[骨代謝](https://pubmed.ncbi.nlm.nih.gov/10685331/)與[肝蛋白](https://pubmed.ncbi.nlm.nih.gov/2972159/)研究限口服與各自的背景治療，固定 desogestrel 不另計。phenylpropanolamine 配合[口服](https://pubmed.ncbi.nlm.nih.gov/2227611/)及[陰道栓劑](https://pubmed.ncbi.nlm.nih.gov/6541387/)的結果不轉用陰道錠。[Glatiramer acetate](https://pubmed.ncbi.nlm.nih.gov/26621682/)的復發率比較只列聯合療效，95% 信賴區間跨 1。
- A10A-2 insulin aspart [全文](https://pmc.ncbi.nlm.nih.gov/articles/PMC3554283/) RESULTS 第 2、3 段依第三組讀取，合用 rHuPH20 時首小時暴露比 266%，兩小時後 41%，總暴露比 101%。[另篇](https://pmc.ncbi.nlm.nih.gov/articles/PMC2909056/)的招募 18 人與分析 14 人分開。未見顯著差異不證明相容，不可據此混合注射。仍缺第三夥伴。[30972995](https://pubmed.ncbi.nlm.nih.gov/30972995/)未核實幫浦所用胰島素，HOMA-IR 文字和 P 值有疑問。[32795167](https://pubmed.ncbi.nlm.nih.gov/32795167/)多項降糖藥改變，缺分組劑量。兩篇未取回全文。

[收件](architecture/atc3/s33-intake.json)45 組含 2 組重用、1 組零命中，552 筆命中共 487 個 PMID，13 篇已收。保留 denosumab 與 teriparatide 的既有終點差異。[前批差一位的十一個名稱](architecture/atc3/last-partner-s33b.json)仍缺十個，另加 insulin aspart。[產品](architecture/atc3/product-114-s33b-review.json)的 AC48892100 第 7 節僅提示 warfarin 可能增效，不能算作已確認原始研究。201 份仿單、258 項對照、25 項來源差異、33 項暫停。38 席至少三項對照，排除差異後 32 席。48 席 53 個網址待重試，一席缺網址。[逾時紀錄](architecture/atc3/insert-retry-s33b.json)另保留兩席未達標的候選。第一行需本機收件。

```sh
python scripts/ddi_update.py replay-intake .cache/atc3/hits docs/architecture/atc3/s33-intake.json docs/architecture/atc3/s33-receipts.json
python scripts/atc3_product_evidence.py lookup-many AC48892100 BC259342AA AC59868500
```

<a id="s34b"></a>

## s34b 胰酶劑量、溶媒與電解質

2027-01-01。[重播](architecture/atc3/progress-114-s34b.json)由 250 增至 252/459（54.9%），距 414 差 162 席。229 增至 231/436 個名稱，登記欄位相符且達標由 160 增至 161 席，額外高風險 10/10。[圖譜差異](architecture/audits/ddi-20270101-s34b.json)新增 11 對、13 篇，累計 1,046 對與 955 篇。

- A09A-1 BC27421100 的 PANCREATIN (PANCREAS POWDER) 僅以完整登記名稱、單成分、證號、劑型及[文獻](https://pubmed.ncbi.nlm.nih.gov/1984743/)綁定。Omeprazole 試驗中，較低胰酶量下糞脂排泄變化未達顯著，較高量下與兩個單用療程相比均下降。沒有劑量交互項檢定。[另一試驗](https://pubmed.ncbi.nlm.nih.gov/8174440/)未列酵素量。Cimetidine 的[空腸](https://pubmed.ncbi.nlm.nih.gov/3849459/)與[十二指腸](https://pubmed.ncbi.nlm.nih.gov/20572/)試驗分開。[二價鐵](https://pubmed.ncbi.nlm.nih.gov/407393/)限診斷示蹤量，不推定治療量或鹽型。
- B05B-1 NC06067238 登記為 GLUCOSE MONOHYDRATE。Dextrose 研究分開神經周圍的[lidocaine](https://pubmed.ncbi.nlm.nih.gov/32122834/)及[ropivacaine](https://pubmed.ncbi.nlm.nih.gov/27343781/)，鞘內的[2-chloroprocaine](https://pubmed.ncbi.nlm.nih.gov/14693594/)及[tetracaine](https://pubmed.ncbi.nlm.nih.gov/8182872/)。比重、鈉含量與溶媒差異未分離。保留水合物警示，不推論靜脈輸液產品相容性或配製方式。
- [Torsemide 別名](https://pubmed.ncbi.nlm.nih.gov/15592327/)僅用於[健康志願者尿鉀與排鈉研究](https://pubmed.ncbi.nlm.nih.gov/19229529/)。與 indomethacin 合用的未解方向仍保留。[Butizid](https://pubmed.ncbi.nlm.nih.gov/7967362/)合用結果被截斷，不能用題名補數據。[Trichlormethiazide](https://pubmed.ncbi.nlm.nih.gov/8338977/)加用前後尿鈣及腸鈣吸收不同步。與[amiloride](https://pubmed.ncbi.nlm.nih.gov/2609140/)比較的兩組噻嗪量不同，暫不計。
- [B12 示蹤劑](https://pubmed.ncbi.nlm.nih.gov/7215391/)的型別與酵素單位未明，[didanosine](https://pubmed.ncbi.nlm.nih.gov/18184078/)限細胞內指標。兩組只供機制追查。

[收件](architecture/atc3/s34-intake.json)78 組含 1 組重用、5 組零命中，1,274 筆命中共 1,160 個 PMID，20 篇已收。另隔離並重查兩組帶詞項警告的檢索。[名稱與原文追查](architecture/atc3/s34-access.json)的權限通知不能當作全文。[前期十一個名稱](architecture/atc3/last-partner-s34b.json)與兩個新利尿劑都差一位。[產品](architecture/atc3/product-114-s34b-review.json)201 份仿單、258 項對照、25 項來源差異、33 項暫停。38 席至少三項對照，排除差異後 32 席。50 席 55 個網址待重試，一席缺網址。[逾時紀錄](architecture/atc3/insert-retry-s34b.json)另保留四席未達標候選。

`study-delta` 比較相鄰兩批固定名單的計分與暫停紀錄，先核對產品索引中的摘要值和快照。一列對應一個名單成分、夥伴與 PMID，列出全部代表碼。前後值 `counted` 表示已計入，`held` 表示暫停，空值表示該側未列此組。本批 14 列涵蓋 16 個品項與研究的關聯。貼片 AC49320382 和注射劑 A038279238 共用 lidocaine 的研究線索，兩者的 PDF 皆未抽得文字，不能推定可用於神經周圍。只供分派查核工作，包含尚未滿三個夥伴的成分。產品登錄、代表碼或版本不符時停查。單次重播共用基線與已讀批次，下一次呼叫重新驗證。第一行需本機收件。

```sh
python scripts/ddi_update.py replay-intake .cache/atc3/hits docs/architecture/atc3/s34-intake.json docs/architecture/atc3/s34-receipts.json
python scripts/atc3_product_evidence.py study-delta --batch s34b
python scripts/atc3_product_evidence.py lookup-many BC27421100 NC06067238
```

<a id="s35-fda"></a>

## 2027-01-01 美國審評試驗補查

最新圖譜加上三份 FDA 臨床藥理審評，共六組、七筆。固定文獻分母維持 252/459，距 414 席差 162 席。以下均限審評所列條件，未確認對應期刊，不計入三夥伴門檻。申請核准日不能代替仿單生效日。

| 原件與頁次 | 可查到的結果 | 仍需核實 |
| --- | --- | --- |
| [RAPAFLO](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2008/022206s000_ClinPharmR.pdf) 29–35、77 | ketoconazole 400 mg 配 silodosin 8 mg 及 200 mg 配 4 mg，母藥 AUC 比各為 3.18、2.91。另有 silodosin 4 mg 每日兩次對 digoxin 的觀察 | KMD-307-UK 設計列安慰劑 6 人，表 27 列 8 人。追原試驗流程，不合併劑量 |
| [MIRAPEX](https://www.accessdata.fda.gov/drugsatfda_docs/nda/98/020667a_clinpharm.pdf) 3、5、11、22 | cimetidine 併用時 pramipexole AUC 增 50%。probenecid 清除率下降 10% 與未見明顯影響並列。selegiline 缺數值 | 追未遮蔽附錄、試驗號、AUC 時窗與分析集 |
| [STRATTERA 第三冊](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2002/21-411_Strattera_biopharmr_P3.pdf) 18–19 | HFBL 目的 3 明載兩種鹽酸鹽。22 人參加，單用穩態 21 人，合用穩態 14 人。atomoxetine 的 AUC₀₋₁₂ 比 6.50，90% CI 5.57–7.58 | FDA 表列第 12–16 日合用，[PMID 12412820](https://pubmed.ncbi.nlm.nih.gov/12412820/) 摘要列第 12–17 日。追方法與試驗號，勿把近似結果當成同一試驗證明 |

使用 [interaction 範例](architecture/ddi-evidence.md#trial-reviews) 逐頁查詢。[結構化紀錄](../src/pharmacy_mcp/data/ddi_regulatory_20270101.json) 保存申請、目錄與 PDF 的網址、觀測時間、位元組數及 SHA-256。設定 `PHARMACY_ATC3_CAPTURE_DIR` 時，暫存選測可比對本機 `agency35/{NDA號.json,六位號-toc.html,六位號-PDF原檔名}` 與 `hits/s35-atom-parox-recheck.json` 的來源鏈。未附原檔時僅可重播結構化紀錄。

<a id="s35b"></a>

## 2027-01-01 皮膚血流激發

[固定席次](architecture/atc3/progress-114-s35b.json)從 252 增至 253/459（55.1%），距 414 差 161 席。231 增至 232/436 個名稱，另高風險 10/10。欄位相符且至少三個研究夥伴仍為 161 席。[十三項回查](architecture/atc3/last-partner-s35b.json)仍有十二個差一組。[未滿三組](architecture/atc3/triage-114-s35b.json)共 206 席、204 個名稱。

[PMID 2364573](https://pubmed.ncbi.nlm.nih.gov/2364573/) 的 16 名健康男性參與同一項試驗。以 methyl nicotinate 激發前臂血流，封包預處理藥物不同。查 clobetasol propionate 可見 30 分鐘未見可測效果，44 小時顯著抑制。不能據此判定兩時點間差異顯著。hydrocortisone 與丁酸酯分列，44 小時的合併描述不能指定哪一種完全無效。另兩組為 diclofenac 與 indomethacin。未取只有組別名稱而無個別結果的同篇其他藥。[五對增量](architecture/audits/ddi-20270101-s35b.json)只使 D07A-1 跨過門檻。

```json
{"intent":"interaction","query":"clobetasol propionate","context":{"partner":"methyl nicotinate"}}
```

[產品途徑](architecture/atc3/product-114-s35b-review.json)另核對 M01A-1 的糖衣錠，皮膚觀察不可套用口服。D07A-1 仿單逾時，產品適用性未知。[逾時紀錄](architecture/atc3/insert-retry-s35b.json)另保留尚未達門檻的 N06B-3 兩個網址。已達門檻者共 201 份收件，51 席待重試，另有一席無連結。未移除 torsemide 與 indomethacin 的鈉攝取條件差異。

[收件](architecture/atc3/s35-intake.json)隔離三項警告及一次缺收，四組均有替代查詢。[22 組有效檢索](architecture/atc3/s35-receipts.json)有 655 筆、646 個 PMID，14 個已讀。[跨批清單](architecture/atc3/sweep-114-s35b.json)比對 1,931 組檢索、15,201 個 PMID，隔離 225 個版本衝突。可在 `--split-reviewed` 之外加 `--challenges`，補看同一句出現兩種藥、激發與反應詞的摘要。本輪標出 8 篇共 15 個候選配對。例見 [18838500](https://pubmed.ncbi.nlm.nih.gov/18838500/) 的兩次測試相隔一週、[19288975](https://pubmed.ncbi.nlm.nih.gov/19288975/) 的前處理與後續試驗、[625583](https://pubmed.ncbi.nlm.nih.gov/625583/) 的血漿實驗，均不能直接當成人體合用。

```bash
a=docs/architecture/atc3
python scripts/ddi_update.py replay-intake .cache/atc3/hits "$a/s35-intake.json" "$a/s35-receipts.json"
python scripts/atc3_product_evidence.py study-delta --batch s35b
python scripts/atc3_product_evidence.py lookup-many AC29279329 BC201571G0
python scripts/atc3_triage.py "$a/progress-114-s35b.json" .cache/atc3 .cache/atc3/s35-sweep-replay.json --split-reviewed --challenges --sweep "$a"/{screen-114,follow-114}.json "$a"/{pk,q3,r*,s1*,s20,s21,s22,s23,s24,s25,s26,s27,s28,s29,s30,s31,s32,s33,s34,s35}-receipts.json
```

<a id="s36b"></a>

## 2027-01-01 hCG 激發、白蛋白前輸注與升壓試驗

[固定分母](architecture/atc3/progress-114-s36b.json)從 253 增至 254/459（55.3%），距 414 差 160。至少一個夥伴由 275 增至 277 席，至少三個夥伴由 232 增至 233/436 個名稱。登記欄位一致且三夥伴維持 161 席，高風險 10/10。[圖譜增量](architecture/audits/ddi-20270101-s36b.json)共 10 對、15 篇，累計 1,061 對、971 篇。

用 `gonadotropin chorionic` 查原始研究的刺激反應。文獻主題詞為 Chorionic Gonadotropin，沒有據此判定相同生產來源。四對列入成分調查，三對保留未解差異。[台灣代表品項](architecture/atc3/product-114-s36b-review.json) B015458221 登記已註銷，仿單逾時。不能從成分計數推論可供應、療效或替代性。

| 夥伴與來源 | 研究判讀 |
| --- | --- |
| [aspirin](https://pubmed.ncbi.nlm.nih.gov/10600792/) | 部分類固醇積分反應下降，雌二醇反應未見改變。不能當作 hCG 藥動 AUC。 |
| [metformin](https://pubmed.ncbi.nlm.nih.gov/10611182/) | 11 人，肌注激發至 24 小時，17OH 黃體素反應降低。[另篇](https://pubmed.ncbi.nlm.nih.gov/11726572/)測至第 4 日，分開兩個雄性素指標。 |
| [clomiphene citrate](https://pubmed.ncbi.nlm.nih.gov/4079381/) | 五人治療前後組內顯著性不同，未證實組間交互作用。 |
| [tamoxifen](https://pubmed.ncbi.nlm.nih.gov/2595319/) | 基礎濃度變化與刺激反應分開。型態相似不能當作等效。 |
| testolactone 暫停 | [九人](https://pubmed.ncbi.nlm.nih.gov/3923019/)睪固酮反應近乎減半，[五人](https://pubmed.ncbi.nlm.nih.gov/3922804/)未改變。核對劑量、時點及基線。 |
| sulpiride、bromocriptine 暫停 | [時間差](https://pubmed.ncbi.nlm.nih.gov/6643949/)、[基礎濃度與積分反應](https://pubmed.ncbi.nlm.nih.gov/3182393/)、[峰值](https://pubmed.ncbi.nlm.nih.gov/1899397/)和[三組趨勢](https://pubmed.ncbi.nlm.nih.gov/7074975/)無法直接合併。保留缺少的個別組間對照。 |

[白蛋白前輸注](https://pubmed.ncbi.nlm.nih.gov/11511790/)在七人交叉試驗中增加 furosemide 的尿量反應，未見排鈉增幅差異。AUC 單位待查。B05A-1 仍低於三組門檻。[逾時收據](architecture/atc3/insert-retry-s36b.json)與 G03G-2 分列。達門檻者有 201 份收件，52 席逾時，另有一席無連結。

[升壓研究](https://pubmed.ncbi.nlm.nih.gov/30571543/)方法預覽列 Lilly atomoxetine 18 mg 與 pyridostigmine bromide 60 mg。[試驗登錄](https://clinicaltrials.gov/study/NCT00223691)列 Strattera 別名。[2015 年仿單](https://www.accessdata.fda.gov/drugsatfda_docs/label/2015/021411s046lbl.pdf)第 3 及 16.1 節確認市售膠囊為鹽酸鹽、按鹼基量標示。未確認該臂發藥規格，[保留來源鏈](architecture/atc3/s36-access.json)並分開[另一篇 yohimbine 研究](https://pubmed.ncbi.nlm.nih.gov/22311903/)。兩組均不增加 N06B-3 的鹽型夥伴。

```jsonl
{"intent":"interaction","query":"gonadotropin chorionic","context":{"partner":"testolactone"}}
{"intent":"interaction","query":"atomoxetine","context":{"partner":"pyridostigmine bromide"}}
{"intent":"interaction","query":"atomoxetine (hydrochloride)","context":{"partner":"pyridostigmine bromide"}}
```

[41 組檢索](architecture/atc3/s36-receipts.json)共 1,195 筆、1,127 個 PMID，[兩項警告](architecture/atc3/s36-intake.json)已保留替代檢索。[跨批](architecture/atc3/sweep-114-s36b.json)共 1,972 組，16,118 個 PMID 中 225 個版本差異隔離。[205 席待查](architecture/atc3/triage-114-s36b.json)，含[十二個差一位的名稱](architecture/atc3/last-partner-s36b.json)。使用 `python scripts/atc3_product_evidence.py study-delta --batch s36b` 重播變動。依上批指令改用 s36 收件、s36b 進度，並在跨批收據末尾加 s36。

[後續處理清單](architecture/audits/ddi-20270101-actions-s36b.json)保留 8 組指定終點缺口。未解訊號由 36 增至 39 組，三個新增項目均為 hCG 激發差異，未刪除舊項。

<a id="s37b"></a>

## s37b 肉鹼的三種研究條件

[固定分母](architecture/atc3/progress-114-s37b.json)從 254 增至 255/459（55.6%），距 414 差 159。至少一個夥伴由 277 增至 278 席，至少三個夥伴由 233 增至 234/436 個名稱。登記欄位一致且滿三位維持 161 席，高風險 10/10。[新增三對、四篇](architecture/audits/ddi-20270101-s37b.json)，累計 1,064 對、975 篇。[未解清單](architecture/audits/ddi-20270101-actions-s37b.json)保留 8 組指定終點缺口、39 組未解訊號。

以 `CARNITINE L-` 作為查詢詞，使用 `intent="interaction"` 和 `context={"partner":"insulin"}`，再依下表替換夥伴。代表品項 VC00006100 登記 L-CARNITINE INNER SALT，綁定凍結品項與研究標題作名稱對照。[仿單逾時](architecture/atc3/insert-retry-s37b.json)，[產品紀錄](architecture/atc3/product-114-s37b-review.json)仍待核。達標席次共 201 份收件，53 席共 58 個網址逾時，另有一席無連結。

| 夥伴 | 原始研究及限制 |
|---|---|
| valproate | [11 名兒童](https://pubmed.ncbi.nlm.nih.gov/9258962/)補充七天前後，45 g 蛋白質餐後兩小時血氨較各期基線上升 86% 和 38%，谷濃度未見顯著變化。[另 12 人](https://pubmed.ncbi.nlm.nih.gov/8232957/)補充一個月後，部分代謝異常持續。兩篇只計一名夥伴，不能推論預防肝毒性。 |
| insulin | [8 人四次鉗夾](https://pubmed.ncbi.nlm.nih.gov/17047160/)，兩個較高胰島素組靜脈輸注末的血漿總肉鹼較低。肌肉蓄積屬作者解讀，未證實特定胰島素製劑或口服咀嚼錠。 |
| levothyroxine | [50 人雙盲研究](https://pubmed.ncbi.nlm.nih.gov/11502782/)，固定抑制 TSH 劑量六個月。補充期多項症狀及敏感生化指標趨穩或改善，兩項骨代謝指標例外。不能推論改變吸收或普遍安全。 |

[30 組檢索](architecture/atc3/s37-receipts.json)共 622 筆、617 個 PMID，[一組警告](architecture/atc3/s37-intake.json)有替代收據。[跨批](architecture/atc3/sweep-114-s37b.json)共 2,002 組，16,528 個 PMID 中隔離 225 個版本差異，留下 752 個閱讀候選。[204 席待查](architecture/atc3/triage-114-s37b.json)，含[十二個差一位的名稱](architecture/atc3/last-partner-s37b.json)。

使用 `python scripts/atc3_product_evidence.py study-delta --batch s37b` 重播兩端產品變化。以 `python scripts/ddi_update.py replay-intake .cache/atc3/hits docs/architecture/atc3/s37-intake.json docs/architecture/atc3/s37-receipts.json` 重播本機收件。處理 PubMed Search MCP 回覆時用 `fulltext_receipt(path, pmid, detail=True)` 區分存取提示、缺章及僅有 PDF 指標。舊收據沿用原模式。[兩篇追查](architecture/atc3/s37-access.json)均未讀到原表。兩個 PDF 網址回傳 HTTP 200 的 HTML，不能作為可讀 PDF，暫停推算合用臂效果及白蛋白研究的 AUC 單位。

<a id="s38b"></a>

## s38b 抗原特異反應與加藥試驗

[固定分母](architecture/atc3/progress-114-s38b.json)由 255 增至 256/459（55.8%），距 414 差 158。至少一位研究夥伴從 278 增至 280 席，至少三位由 234 增至 235/436 個名稱。登記欄位一致且滿三位有 162 席，高風險 10/10。[新增 11 對、11 篇](architecture/audits/ddi-20270101-s38b.json)，合計 1,075 對、986 篇。[未解清單](architecture/audits/ddi-20270101-actions-s38b.json)保留 8 組指定終點缺口，未解訊號由 39 增至 42 對。兩個來源問題影響三對，暫停整對計分。

查 `query_pharmacy` 的 `{"query":"tetanus toxoid","intent":"interaction","context":{"partner":"fingolimod"}}`，再替換夥伴。抗體反應不可推論感染防護、替代性或單價產品適用性。

| 夥伴 | 原始研究與限制 |
|---|---|
| [fingolimod](https://pubmed.ncbi.nlm.nih.gov/25636714/) | 追加接種後第三週 40% 對 61%，OR 0.43（95% CI 0.20 至 0.92）。第六週 38% 對 49%，OR 0.62（0.29 至 1.33），區間跨 1。 |
| [ocrelizumab](https://pubmed.ncbi.nlm.nih.gov/32727835/) | 八週陽性反應率 23.9% 對 54.5%。基礎治療及接種時間不同。 |
| [dupilumab](https://pubmed.ncbi.nlm.nih.gov/30092324/) | Tdap 中破傷風特異 IgG 反應率 83.3% 對 83.7%，先前接種史不明。 |
| [tocilizumab](https://pubmed.ncbi.nlm.nih.gov/24448345/) | methotrexate 背景下第八週次要終點 42.0% 對 39.1%，不能借用另一抗原的區間。 |
| abatacept 暫停 | [80 位健康成人](https://pubmed.ncbi.nlm.nih.gov/17425783/)單次輸注研究與[糖尿病研究](https://pubmed.ncbi.nlm.nih.gov/23962535/)療程不同。後者摘要報 115，兩組人數加總 105。正文母試驗 112，免疫分析 105，須查 Table 4 的破傷風分母。 |

查 `inactivated rabies virus` 與 `japanese encephalitis vaccine` 可見[同時程比較](https://pubmed.ncbi.nlm.nih.gov/26005163/)及[一年追蹤](https://pubmed.ncbi.nlm.nih.gov/26994987/)，同屬 NCT01662440，只計一名夥伴。改查 chloroquine 或 doxycycline 時回傳未解。[論文](https://pubmed.ncbi.nlm.nih.gov/31743394/)所列 chloroquine 和對照組 2.30 及 6.87 IU/mL 對應[登錄](https://clinicaltrials.gov/study/NCT02564471)第四劑後 28 天次要終點。摘要稱第二劑後均達標，第三劑前各組幾何平均值僅 0.11 至 0.17 IU/mL。追查採血時點與分母，不由組平均回推個人結果，不拆分複方。另查 [NCT03965962](https://clinicaltrials.gov/study/NCT03965962)，主要不劣性分析各組均有 HRIG，暫停藥對推論。[來源、版本、缺口及下一步](architecture/atc3/s38-access.json)含美國 DailyMed 第 9 版，不能據此核實試驗批號。

查 `epoetin alfa` 與 [ferrous sulfate 或 sodium ferric gluconate complex](https://pubmed.ncbi.nlm.nih.gov/17296819/) 可見兩個加鐵組共用對照。另查 [polaprezinc](https://pmc.ncbi.nlm.nih.gov/articles/PMC4446779/) 的 2.3、3.1、3.2 節，兩組各 33 人納入分析。第十至十二月反應指數組間有差異，藥量組間未達顯著差異。三者均為 `add_on_only`，不計直接夥伴。

[四席仿單逾時](architecture/atc3/insert-retry-s38b.json)中 J07A-1 新達門檻。[產品對照](architecture/atc3/product-114-s38b-review.json)保留 201 份收件，54 席共 59 個網址逾時，另有一席缺連結。接種途徑不沿用免疫調節藥的給藥途徑。

### 批次收據重播

[25 組有效查詢](architecture/atc3/s38-receipts.json)共 467 筆、423 個 PMID。[一組警告](architecture/atc3/s38-intake.json)保留原查詢及替代收據。新增 `--receipts` 後同一輪讀取可產生報告、可用清單及收據。輸出須使用不同且未使用的路徑。下列命令需有本機原始收件及計畫檔。重跑第一條前換用新的輸出路徑。

```sh
c=.cache/atc3
a=docs/architecture/atc3
python scripts/ddi_update.py intake "$c/hits" "$c/check38.json" "$c/s38plan.json" "$c/s38extra.json" "$c/s38redo.json" --replace s38-tt-tet s38-tt-tet-redo --through 20270101-s37b --study-details --ready "$c/check38-ready.json" --receipts "$c/check38-receipts.json"
python scripts/ddi_update.py replay-intake "$c/hits" "$a/s38-intake.json" "$a/s38-receipts.json"
python scripts/atc3_product_evidence.py study-delta --batch s38b
```

[跨批清單](architecture/atc3/sweep-114-s38b.json)共 2,027 次檢索、16,915 個 PMID。隔離 225 個版本差異，771 個候選待讀。[203 席待查](architecture/atc3/triage-114-s38b.json)，上批十二個只差一位的名稱仍未解。

<a id="s39b"></a>

## s39b 如何區分人體激發反應、臨床風險和待讀線索

[固定分母](architecture/atc3/progress-114-s39b.json)從 256 增至 **259/459（56.4%）**，距 414 差 155。至少一位研究夥伴從 280 增至 282 席，至少三位由 235 增至 238/436 個名稱。登記欄位一致且滿三位有 165 席，高風險 10/10 另列。研究夥伴包含直接測試的激發物、抗原與未觀察到差異的比較，不能解讀成三項臨床交互作用警示。

[圖譜增量](architecture/audits/ddi-20270101-s39b.json)新增 12 對與 18 篇，共 1,087 對、1,004 篇。[追查清單](architecture/audits/ddi-20270101-actions-s39b.json)保留 8 組終點缺證、45 組未解差異。[來源紀錄](architecture/atc3/s39-access.json)區分成分定義、MCP 正文預覽及未取得原表的原因。

- [Pramipexole](https://pmc.ncbi.nlm.nih.gov/articles/PMC4584195/) 與 cocaine hydrochloride 的人體試驗有 10 人完成。第 2.1、2.2 節可核對製劑，第 3.2、3.3 節心率、收縮壓與舒張壓交互項 p 值為 0.375、0.781、0.415。舒張壓事後比較 p = 0.018 不能取代交互項。原表與各分析分母仍待查。另有 levodopa（PMID 12011296）、domperidone（17578485）。
- [DailyMed CERVIDIL 第 10 版第 11 節](https://dailymed.nlm.nih.gov/dailymed/services/v2/spls/f3bc9031-0620-4a50-b440-f661cadfeb1d.xml)僅核對 dinoprostone 和 PGE2 名稱。吸入研究含 propranolol（7332739、7135277）、salbutamol（7135277）。查 histamine 需區分氣道時相（6753224）及皮膚反應（925375）。methacholine（1948791、6753224、9872814）及 lysine acetylsalicylate（8564100、8564099）均暫停計入，需核對激發時相與 PD20 原表。勿轉用台灣陰道錠。
- Levamisole 分別對照兩篇 Td 試驗的破傷風抗原（24341659）和白喉抗原（863523），不得把聯合疫苗算成兩份獨立單方試驗。DNCB（6985836、7051958）是皮膚激發物。B 肝疫苗（18518938、28732435、21876312、12072104）結果不同，依透析族群與時點追查。ivermectin、albendazole（15324466）僅有歷史單用對照，不計分。

[產品對照](architecture/atc3/product-114-s39b-review.json)有 202 份收件、259 項對照。排除 25 項來源差異後，32 席至少三項對照。BC25258100 持續性藥效錠[衛署藥輸字第025258號](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第025258號)僅以第 7 節雜湊綁定「左多巴」。總吸收或清除與研究生體可用率結果方向相符，藥效加成另論。第 5.2 節為動物資料。[本批兩席逾時](architecture/atc3/insert-retry-s39b.json)，合計 56 席 61 個網址待重試，另有一席缺連結。

[十二個只差一位的成分](architecture/atc3/last-partner-s39b.json)均回查，pramipexole 補足。共 40 組檢索通過，7 組隔離並附替代查詢。[跨批清單](architecture/atc3/sweep-114-s39b.json)涵蓋 2,067 次檢索、17,197 個 PMID，隔離 225 個版本差異。733 篇候選待讀。[差異](architecture/atc3/reading-changes-s39b.json)按 PMID、成分及夥伴比較，新增 11 組、移出 64 組、1,173 組未變。已達門檻的成分也會移出，不能當成已逐篇核讀。

在有本機收件的開發環境使用空白輸出路徑。舊檢索收據雜湊變動或閱讀規則不同即停止。下一輪增加新收據，將基準清單指向 s39b。

```bash
a=docs/architecture/atc3
c=.cache/atc3
python scripts/ddi_update.py replay-intake "$c/hits" "$a/s39-intake.json" "$a/s39-receipts.json"
python scripts/atc3_triage.py "$a/progress-114-s39b.json" "$c" "$c/replay39.json" \
  --changes-from "$a/sweep-114-s38b.json" "$c/changes39.json" --split-reviewed --challenges \
  --sweep "$a"/{screen-114,follow-114}.json "$a"/{pk,q3,r*,s1*,s2[0-9],s3[0-9]}-receipts.json
python scripts/atc3_product_evidence.py study-delta --batch s39b
python scripts/atc3_product_evidence.py lookup BC25258100
```

<a id="s41b"></a>

## s41b 用登錄結果核對谷濃度與分母

[固定分母](architecture/atc3/progress-114-s41b.json)從 259 增至 **260/459（56.6%）**，距 414 差 154。至少一位研究夥伴維持 282 席，至少三位由 238 增至 239/436 個名稱，登記欄位一致且滿三位仍為 165 席。額外高風險成分 10/10。[新增四對四篇](architecture/audits/ddi-20270101-s41b.json)後共 1,091 對、1,008 篇。[待追清單](architecture/audits/ddi-20270101-actions-s41b.json)保留 8 組終點缺證與 45 組未解差異。

以 `intent="interaction"` 查 entecavir，逐一更換 `context={"partner":"vebicorvir"}` 的夥伴。[研究追溯](architecture/atc3/s41-access.json)列出原文取得狀況、排除原因及下一步。

|夥伴|研究與判讀|
|---|---|
|vebicorvir|[PMID 35697332](https://pubmed.ncbi.nlm.nih.gov/35697332/) 為隨機雙盲試驗，兩組均有 entecavir。作者未觀察到藥物交互作用。病毒量下降的 p 值不能用來判定藥動等效。|
|hydronidone|[PMID 36477590](https://pubmed.ncbi.nlm.nih.gov/36477590/) 12 位健康男性固定順序自身對照。穩態 AUC 0–t 幾何平均比 103.85%（90% CI 100.94–106.83%），外推至無窮大為 110.81%（97.19–126.33%）。保留作者「無交互作用」與仍可能提高暴露的提醒。|
|adefovir|[PMID 17675455](https://pubmed.ncbi.nlm.nih.gov/17675455/) 健康受試者固定順序交叉研究，研究藥動指標落在預設區間內。台灣產品仍待核。|
|bepirovirsen|[PMC11975176](https://pmc.ncbi.nlm.nih.gov/articles/PMC11975176/) 表二合併 ETV 或 TFV，表三的 ETV 使用歷史對照。AUC、峰值及谷值各有 12、16、12 人，不計直接夥伴。|

[NCT03577171](https://clinicaltrials.gov/study/NCT03577171) 於 2021-01-28 更新。[逐週資料](architecture/atc3/s41-visits.json)以組別 ID 對應人數。合用與安慰劑兩組的 entecavir 平均谷濃度在第 12 週為 0.378、0.666 ng/mL（12、11 人），第 24 週為 0.411、0.408 ng/mL（13、12 人）。因選擇性採集的峰值樣本不足，兩組均未計算谷峰比。零位可分析者不能填成比值為零。

[BA24469100](architecture/atc3/product-114-s41b-review.json) 對照[衛署藥輸字第024469號](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第024469號)（版次 USPI Nov 2019，CCDS 18-OCT-2019）。第 1、3 節支持一水合物與口服途徑。第 7、11 節的 adefovir dipivoxil 與摘要的 adefovir 仍需用研究製劑確認。保留前驅藥停止條件。203 份仿單收件、259 項對照，排除 25 項來源差異後仍為 32 席至少三項。另 56 席共 61 個網址逾時，一席無連結。

Griseofulvin 與 liraglutide 的[兩期交叉試驗](https://pubmed.ncbi.nlm.nih.gov/26426736/)觀察到峰濃度增加 37%，達峰時間相近，總暴露變化小。同篇其他受試藥的峰值下降不能套用。這個成分與上批十一項各差一位研究夥伴。

本輪 33 組檢索、399 個不同 PMID，另隔離並替換兩組警告。[跨批](architecture/atc3/sweep-114-s41b.json)共 2,100 次檢索、17,418 個 PMID、225 個版本衝突與 757 篇待讀。[待讀差異](architecture/atc3/reading-changes-s41b.json)新增 52 組、移出 13 組、1,171 組未變動。候選與登錄摘要都不自動計分。

開發環境使用本機原件及未使用的輸出路徑。工具只擷取指定完整標題下逐週平均值與標準差，或有明確原因的零人結果。組別不明、分母缺失或重複時停止。

```bash
c=.cache/atc3
a=docs/architecture/atc3
python scripts/ddi_update.py replay-intake "$c/hits" "$a/s41-intake.json" "$a/s41-receipts.json"
python scripts/ddi_update.py trial-visits "$c/s41-NCT03577171.json" NCT03577171 "$c/visits41.json" \
  --title "Trough Levels of ETV on ABI-H0731 + ETV Therapy as Compared With Placebo + ETV Therapy" \
  --title "Trough to Peak Ratios of ETV on ABI-H0731 + ETV Therapy as Compared With Placebo + ETV Therapy"
python scripts/atc3_product_evidence.py lookup BA24469100
python scripts/atc3_product_evidence.py study-delta --batch s41b
```

<a id="s42b"></a>

## s42b 追蹤眼壓、運動反應與神經毒性的時間差

[固定分母](architecture/atc3/progress-114-s42b.json)從 260 增至 **262/459（57.1%）**，距 414 差 152。至少一位研究夥伴從 282 增至 284 席，至少三位由 239 增至 241/436 個名稱，登記欄位一致且滿三位有 167 席。高風險 10/10 另列。納入人體直接比較的反應終點，包含沒有顯著差異者，不能當作臨床警示數。

[圖譜增量](architecture/audits/ddi-20270101-s42b.json)新增八對八篇，共 1,099 對、1,016 篇。[行動清單](architecture/audits/ddi-20270101-actions-s42b.json)仍有 8 組終點缺證、45 組未解差異。另將候選研究的分母差異與試驗計畫記在[來源核對](architecture/atc3/s42-access.json)。

用 `intent="interaction"` 與 `context={"partner":"acetazolamide"}` 查 ranibizumab，再代換下表的成分與夥伴。

|成分與夥伴|可重播結果及限制|
|---|---|
|ranibizumab × acetazolamide|[24 人隨機試驗](https://pubmed.ncbi.nlm.nih.gov/25081290/) 注射後立即眼壓 42.2 與 44.5 mmHg（校正 p=0.440），30 分鐘為 15.7 與 20.6（p=0.013）。不能以稍後差異代替主要終點。|
|ranibizumab × brinzolamide|[352 人各一眼](https://pmc.ncbi.nlm.nih.gov/articles/PMC5168919/) 比較 149 人預處置與 203 人對照，10、30、120 分鐘眼壓較低，隔日不顯著。研究自稱前瞻性病例對照，也提到隨機分組，分派程序待核。|
|ranibizumab × brimonidine and timolol|[固定複方與人工淚液各 44 人](https://pubmed.ncbi.nlm.nih.gov/20408074/)，注射後五分鐘眼壓 28.4 與 34.1 mmHg。單查任一成分停在未知。|
|riluzole × levodopa|[15 人三週試驗](https://pubmed.ncbi.nlm.nih.gov/16758479/) 未見運動併發症嚴重度改變，無法排除小差異。|
|riluzole × apomorphine|[16 人激發試驗](https://pubmed.ncbi.nlm.nih.gov/15090933/) 維持既有用藥，七天後 ON 時間延長 33.5% 與 28%，組間差異未達顯著。|
|riluzole × oxaliplatin|[52 人隨機試驗](https://pubmed.ncbi.nlm.nih.gov/32607598/) 未達招募目標。化療後四週的神經病變評分較高（p=0.032），十二週 p=0.089。另一篇 [RILUZOX-01](https://pubmed.ncbi.nlm.nih.gov/31182448/) 是預計收案 210 人的計畫。|

[衛部菌疫輸字第000990號](https://mcp.fda.gov.tw/exportpdf/衛部菌疫輸字第000990號)第 3 節支持玻璃體內注射。壓力變化可能與注射程序有關，不能推論代謝交互作用或建議常規預防。另有 [250 次](https://pubmed.ncbi.nlm.nih.gov/23161177/)與 [210 次](https://pubmed.ncbi.nlm.nih.gov/22832030/)注射的兩篇摘要，三次對照均值與 acetazolamide 的 p 值相同，藥品範圍、離散量及分母不同。兩篇均暫停採用，追中心、期間及個別藥品分組。

[衛署藥輸字第021905號](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第021905號)第 7 節列 CYP1A2 體外推論。[兒少血清濃度](https://pmc.ncbi.nlm.nih.gov/articles/PMC5679444/)中 fluvoxamine 合用與否未隨機分派。[Sorafenib 合用](https://pmc.ncbi.nlm.nih.gov/articles/PMC10085060/)則為歷史對照。兩項可查，均不計直接研究夥伴。[產品對照](architecture/atc3/product-114-s42b-review.json)收件增至 205 份，仍有 259 項對照，排除來源差異後 32 席至少三項，版次及產品適用性待查。

[十二個只差一位的成分](architecture/atc3/last-partner-s42b.json)逐一回查，均保留缺口。53 組檢索、634 個不同 PMID，另兩組有警告已重查。[跨批](architecture/atc3/sweep-114-s42b.json)共 2,153 次檢索、17,865 個 PMID、225 個版本差異、774 篇候選。[待讀差異](architecture/atc3/reading-changes-s42b.json)新增 38 組、移出 5 組、1,218 組未變。

```bash
a=docs/architecture/atc3
python scripts/ddi_update.py replay-intake .cache/atc3/hits "$a/s42-intake.json" "$a/s42-receipts.json"
python scripts/atc3_product_evidence.py lookup-many BC21905100 KC00990288 NC07548100
python scripts/atc3_product_evidence.py study-delta --batch s42b
```

<a id="s43b"></a>

## s43b 眼部探針與皮膚反應

[固定分母](architecture/atc3/progress-114-s43b.json)從 262 增至 **265/459（57.7%）**，距 414 差 149。至少一位研究夥伴從 284 增至 287 席，至少三位由 241 增至 244/436 個名稱，登記欄位一致且達標 169 席。高風險 10/10 另列。[圖譜](architecture/audits/ddi-20270101-s43b.json)新增十對九篇，共 1,109 對、1,025 篇。[八組終點缺證及 45 組未解差異](architecture/audits/ddi-20270101-actions-s43b.json)均保留。計數包含探針及人體反應比較，不表示有臨床危害或可轉用至特定產品。

| 成分 | 直接比較及限制 |
| --- | --- |
| Benoxinate | [散瞳](https://pubmed.ncbi.nlm.nih.gov/900246/)、[睫狀肌麻痺](https://pubmed.ncbi.nlm.nih.gov/10672874/)與[螢光素通透性](https://pubmed.ncbi.nlm.nih.gov/2318583/)。後兩篇分別核對同義詞及標題。查 oxybuprocaine 與 fluorescein 可見糖尿病分組差異，加 hydrochloride 則停止。 |
| Tazarotene | [皮膚萎縮](https://pubmed.ncbi.nlm.nih.gov/11679006/)只見減緩。[療效比值](https://pubmed.ncbi.nlm.nih.gov/30909333/)來自事後分析。[口服複方](https://pubmed.ncbi.nlm.nih.gov/15244497/)計一位，部分內分泌指標在界外，不推定外用效果、避孕或妊娠安全。 |
| Calcipotriol | [兩個類固醇組](https://pubmed.ncbi.nlm.nih.gov/9892908/)共用 174 人載體對照，單篇兩對。[Hydrocortisone](https://pubmed.ncbi.nlm.nih.gov/20732849/)分臉部與整體。[泡沫劑](https://pmc.ncbi.nlm.nih.gov/articles/PMC5108427/)的皮膚蒼白目測 AUC 差 −35，p=0.83，色度 a* 差 469，p=0.020。不可解讀為血中濃度或等效。保留不同酯類，另追 PMID 12920367 所列 0.05 與 0.5 mg/g。 |

[產品核對](architecture/atc3/product-114-s43b-review.json)共 208 份收件。BC20230343 仿單列未進行交互作用試驗。AC49670343、BC04405421 的 PDF 文字不足以確認完整證號。途徑只比對研究條件，無新增產品對照。仍有 259 項，排除 25 項來源差異後 32 席至少三項。

[收件](architecture/atc3/s43-intake.json)通過 49 組檢索、507 個不同 PMID，兩組警告已另查。[核讀紀錄](architecture/atc3/s43-access.json)保留 17 篇取得狀態與下一步。[跨批](architecture/atc3/sweep-114-s43b.json)共 2,202 組檢索、18,286 個 PMID、225 個版本差異、797 篇候選。[待讀差異](architecture/atc3/reading-changes-s43b.json)新增 51 組、移出 15 組、1,241 組未變。開發環境可重播下列查詢。

```sh
python scripts/atc3_product_evidence.py lookup-many BC20230343 AC49670343 BC04405421
python scripts/atc3_product_evidence.py study-delta --batch s43b
```

<a id="s44-access"></a>

## s44 研究收件、查詢方向與停止條件

用 `query_pharmacy` 查 `{"intent":"interaction","query":"griseofulvin","context":{"partner":"liraglutide"}}`。研究觀察的是 griseofulvin 的峰濃度。當自動建立的藥對順序與研究索引藥不一致時，`role_scope=endpoint_only` 取代依順序指定的 `affected`、`coadministered`。查 `studies[].study_condition` 取得研究對象與測量種類。反向查、PMID 查與原查詢一致。s43b 有 37 筆這類紀錄，原始配對與研究內容未變。生理指標改變不能推定某藥改變另一藥的血中濃度。

[40 份檢索收據](architecture/atc3/s44-receipts.json)有 577 筆命中，依 PMID 去重後 515 篇，[兩篇先前已入圖](architecture/atc3/s44-intake.json)。[17 篇核讀紀錄](architecture/atc3/s44-access.json)中，九篇只有權限提示，七篇未取得內文，一篇有預覽。這一階段不增加達標席次。

- [PMID 17921613](https://pubmed.ncbi.nlm.nih.gov/17921613/) 人體手部皮膚與離體大鼠數值分開。台灣 [adapalene 第 7 節](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第046314號)列早晚分用，無法直接對照五分鐘預處理。核對單一試驗、合併分析和青少年次群重疊後再計數。
- [Acitretin 第 4、7 節](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第022118號)列 methotrexate 禁忌。小型研究未見顯著肝功能變化，無法排除風險。應追查實際暴露、肝纖維化指標與追蹤期間。
- [高齡男性](https://pubmed.ncbi.nlm.nih.gov/11907490/)與[兒童四週](https://pubmed.ncbi.nlm.nih.gov/16408225/)、[三至六個月](https://pubmed.ncbi.nlm.nih.gov/18840375/)的咖啡因代謝比結果不同。未核實生長激素製劑，不指定 somatropin。另有融合蛋白體外試驗，不替代人體比較。

### 重播批次核讀

先以 `replay-intake` 核實查詢收據，再以 `study-access` 對應人工核讀結果。以下使用本機取得的 PubMed Search MCP 回應。每篇只需一筆筆記，格式為 JSON 陣列，每筆必填字串 `pmid`、`basis`、`next_step`。另有完整 XML 時加上 `pmc`。重播已發布批次時可從收件紀錄取回筆記。

```sh
c=.cache/atc3
d=docs/architecture/atc3
out=$(mktemp -d)
python scripts/ddi_update.py replay-intake "$c/hits" "$d/s44-intake.json" "$d/s44-receipts.json"
python - "$d/s44-access.json" "$out/notes.json" <<'PY'
import json, sys
studies = json.load(open(sys.argv[1]))["studies"]
notes = [dict(pmid=p, **{k:r[k] for k in ("basis","next_step","pmc") if k in r}) for p,r in studies.items()]
with open(sys.argv[2], "x") as f:
    json.dump(notes, f)
PY
python scripts/ddi_update.py study-access "$c/review" "$d/s44-receipts.json" "$out/notes.json" "$out/access.json" --tag s44
```

每個 `s44-full-<PMID>.json` 須與請求和回應的編號相同。即使 API 回報成功，僅有權限通知仍標為 `notice`。未取得內容為 `unavailable`，可讀內容只記 `preview`。另行指定的 `PMC<數字>.xml` 須核對 PMCID、PMID 與非空內文。重複 PMID、未命中或來源不符均停止。僅輸出研究核讀資料和雜湊。時間欄位取本機檔案修改時間，複製時可能改變，重播以來源雜湊比對。收件成功不代表原文支持判斷。

<a id="s44b"></a>

## s44b 外用時程與台灣併用禁忌

[固定分母](architecture/atc3/progress-114-s44b.json)從 265 增至 **266/459（58.0%）**，距 414 差 148。至少一位由 287 增至 289 席，至少三位由 244 增至 245/436 個名稱，登記欄位一致且達標 170 席。額外高風險 10/10。[圖譜](architecture/audits/ddi-20270101-s44b.json)新收六篇，新增五個配對及一個既有配對的終點，共 1,114 對、1,031 篇。[八組終點缺證及 45 組未解差異](architecture/audits/ddi-20270101-actions-s44b.json)仍保留。

| 查詢 | 可重播的證據和界線 |
| --- | --- |
| adapalene 與 clindamycin phosphate | [17921613](https://pubmed.ncbi.nlm.nih.gov/17921613/) 五分鐘預處理後人體手部皮膚報告值為 19%，不能解讀為增幅或全身吸收率。大鼠皮膚數值分開。 |
| adapalene 與 benzoyl peroxide | [19466959](https://pubmed.ncbi.nlm.nih.gov/19466959/) 四組共 1,670 人，固定凝膠與單方的耐受性及短暫乾燥分列。[台灣仿單](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第046314號)第 7 節列早晚分用，這兩項研究皆不能直接套用。 |
| adapalene 與 nadifloxacin | [23724808](https://pubmed.ncbi.nlm.nih.gov/23724808/) 比較 184 人第 2、4 週乾燥，未控制乳膏基劑。計入耐受性對照，不推定成分協同。[22007904](https://pubmed.ncbi.nlm.nih.gov/22007904/) 原有病灶改善仍列加藥療效。 |
| acitretin 與 gemfibrozil | [8615057](https://pubmed.ncbi.nlm.nih.gov/8615057/) 血脂反應的交叉比較有 14 人，不能沿用 22 人為分析分母。 |
| acitretin 與 ethanol 或 methotrexate | [11122016](https://pubmed.ncbi.nlm.nih.gov/11122016/) 為問卷分層的 etretinate 谷濃度觀察。[18273721](https://pubmed.ncbi.nlm.nih.gov/18273721/) 為無同期對照的回溯病例系列。兩者皆未計入直接夥伴，詳見[來源差異](#s44-access)。 |

用 `query_pharmacy` 查 `{"intent":"interaction","query":"acitretin","context":{"partner":"methotrexate"}}`。回傳 `partial`，優先查看 `label_stops` 的台灣藥證、原檔雜湊、節次與禁忌。換成 `tetracycline`、`vitamin a` 或 `retinoids` 只取得 `regulatory_only`，不會建立研究配對。範圍限[衛署藥輸字第022118號](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第022118號)第 4、7 節。未核實核准版次，不自動展開類別，未命中仍須核查所屬類別。產品收件分母僅含已達三位夥伴的席次，此證號不併入該分母。

[產品對照](architecture/atc3/product-114-s44b-review.json)收件 209 份，對照 261 項，排除 25 項來源差異後有 32 席至少三項。可用 `python scripts/atc3_product_evidence.py lookup AC46314321` 或 `python scripts/atc3_product_evidence.py study-delta --batch s44b`。本次沿用 [s44 收件](#s44-access)。[跨批](architecture/atc3/sweep-114-s44b.json)共 2,242 次檢索、18,670 個不同 PMID、225 個版本差異及 803 篇候選。[待讀差異](architecture/atc3/reading-changes-s44b.json)新增 33 組、移出 23 組、1,269 組未變。

<a id="s45-methods"></a>

## s45 按 PMID 核讀研究方法

[檢索詞清單](architecture/atc3/methods-s45-plan.json)的鍵限凍結名稱，`search` 及 `partners` 為小寫字面詞。對照 [s44b 跨批收據](architecture/atc3/sweep-114-s44b.json)的原始搜尋頁與本機取文回應，依 PMID 合併重複命中。版本或識別碼衝突優先隔離。名稱只作閱讀提示，題名或摘要同時出現兩藥不代表同組投藥，也不保證為人體試驗。

[本輪清單](architecture/atc3/methods-s45.json)將 86 筆命中整理為 47 篇，避免逐筆重讀 39 次。四篇已有預覽，七篇先查取文障礙，六篇有 PMC 編號待追，三十篇需另找原件。這是閱讀工作量，不能換算成研究涵蓋率或網路請求節省量。

```sh
d=docs/architecture/atc3
out=$(mktemp -d)
python scripts/atc3_methods.py "$d/sweep-114-s44b.json" "$d/methods-s45-plan.json" .cache/atc3 "$out/replay.json" --replay "$d/methods-s45.json"
```

移除 `--replay` 及其參數可在不同輸出路徑納入後續取得的回應。重播模式只讀當時的取文檔，驗證收據及雜湊，結果不符會停止。保留原始回應於本機。

另有 [18 次檢索](architecture/atc3/s45-receipts.json)，211 筆命中，207 篇不同 PMID，[兩次零命中、七篇已入圖](architecture/atc3/s45-intake.json)。[四篇存取核對](architecture/atc3/s45-access.json)中兩篇有預覽，兩篇未取得內文。

[身分與歧異](architecture/atc3/s45-identity.json)記錄七次 Europe PMC XML 回應 500，不能解讀為研究不存在。[PMID 20014909](https://pmc.ncbi.nlm.nih.gov/articles/PMC2796580/) 方法段 Drugs 明列 Eli Lilly 的 Strattera。依 Drugs@FDA 索引核對 [2009 年仿單](https://www.accessdata.fda.gov/drugsatfda_docs/label/2009/021411s029s030lbl.pdf)第 3、11 節，40 mg 以 atomoxetine 計，膠囊含鹽酸鹽。此資料無法確認實際批號。研究設計段列 dextroamphetamine 20 mg，摘要及 Drugs 列 20 mg/70 kg，不能推定每位參與者實際用量。另篇 PMID 22311903 只確認廠名，不能移用本篇商品名。查核階段不新增研究計數。

<a id="s45b"></a>

## s45b 核實 atomoxetine 鹽型與研究限制

[固定分母](architecture/atc3/progress-114-s45b.json)中至少一個研究夥伴維持 289 席，至少三個由 266 增至 267／459（58.2%），距 414 差 147。不同名稱為 246／436，額外高風險清單 10／10。欄位一致且有三位夥伴仍為 170 席。[圖譜差異](architecture/audits/ddi-20270101-s45b.json)新增一對一篇，共 1,115 對、1,032 篇，仍有 8 個終點缺口與 45 項未解差異。[跨批閱讀差異](architecture/atc3/reading-changes-s45b.json)另有 14 項新線索。

[PMID 20014909](https://pubmed.ncbi.nlm.nih.gov/20014909/) 以 [方法段與當年美國仿單](#s45-methods)核實 Strattera。10 位健康受試者完成交叉試驗，另 3 人未完成。各期四天，atomoxetine 40 mg／日或安慰劑，第四天合用 dextroamphetamine。前者血壓升幅及 cortisol 反應較小。研究中另有壓力刺激，無法從此結果推估一般治療的風險、因果機制或安全劑量。20 mg 與 20 mg/70 kg 並存。查詢時保留原文記法，不能回推個人給藥量。鹽型證明只適用本篇研究。

[台灣產品 AC56738100](architecture/atc3/product-114-s45b.json) 的兩份 PDF 可讀，累計 211 份收件。兩項[暫停對照](architecture/atc3/product-114-s45b-review.json)均保留來源，未加入 261 項產品對照。兩份均記載 midazolam AUC 增加 15%，[PMID 14610241](https://pubmed.ncbi.nlm.nih.gov/14610241/) 的 CYP2D6 緩慢代謝者血漿藥動學約變動 16%，摘要未明指方向和指標。desipramine 的研究在廣泛代謝者未見藥動學改變。需查試驗編號、參數原表和核准版本，不能假定兩份仿單引自同一試驗。

```python
from pharmacy_mcp.application.harness import PharmacyHarness
import asyncio

result = asyncio.run(PharmacyHarness().query(
    "atomoxetine (hydrochloride)", intent="interaction",
    context={"partner": "dextroamphetamine"},
))
print(result.warnings, [source.title for source in result.sources])
```

正反向均列三份依據。查 atomoxetine 未指定鹽型或將夥伴改為 amphetamine 時維持未知。以 `python scripts/atc3_product_evidence.py study-delta --batch s45b` 重播單一增量，另用 `lookup AC56738100` 查兩項暫停。下一步見[未達標的 192 席](architecture/atc3/triage-114-s45b.json)。

<a id="s46-overlap"></a>

## s46 不同 PMID 的重複報告風險

對[只差一位研究夥伴的 11 個成分](architecture/atc3/methods-s46-plan.json)重播 2,260 次舊檢索。1,364 筆命中依 PMID 整理為 [595 篇](architecture/atc3/methods-s46.json)，其中 582 篇有足夠摘要文字，13 篇缺摘要或過短。這些是候選清單，涵蓋率維持 267／459。

```sh
d=docs/architecture/atc3
out=$(mktemp -d)
python scripts/atc3_methods.py "$d/sweep-114-s45b.json" "$d/methods-s46-plan.json" .cache/atc3 "$out/replay.json" --replay "$d/methods-s46.json"
```

新收件移除 `--replay` 及其檔名，改用 `--overlap`。摘要統一大小寫，依連續五詞建立索引。略過編號衝突、摘要版本歧異及少於 50 個相異五詞片段的紀錄。兩篇片段集合的交集除以聯集達 0.8 時列出 PMID 和計數。這是人工複核用的起始門檻，未經敏感度驗證。共用文字可能來自相同試驗方法，改寫或翻譯則可能逃過檢查。保留每篇資料，須查試驗編號、招募日期、分組及分母再判斷是否為獨立受試者。

| PMID | 相同片段／聯集 | 判讀 |
| --- | --- | --- |
| [21109344](https://pubmed.ncbi.nlm.nih.gov/21109344/) 與 [23342615](https://pubmed.ncbi.nlm.nih.gov/23342615/) | 550／629 | silodosin、tamsulosin 與安慰劑分組比較，不能視為同時給藥。 |
| [3725002](https://pubmed.ncbi.nlm.nih.gov/3725002/) 與 [6487494](https://pubmed.ncbi.nlm.nih.gov/6487494/) | 177／209 | 六人交叉試驗，劑量及測試相近。尚未證明 trazodone 鹽型，也未證明為兩批獨立受試者。 |

另有[20 次補查](architecture/atc3/s46-receipts.json)，182 筆命中共 169 篇，一次零命中，[七篇已有圖譜紀錄](architecture/atc3/s46-intake.json)。[六篇核讀](architecture/atc3/s46-access.json)取得一份預覽，三份權限提示，兩份無內文。PMID 38041752 報告無射精 17／23 與 21／25，須核對表 2 的比較組及討論段不同藥名。PMID 39792210 摘要前後互換兩組排石率，保留兩種記載。PMID 7054022 已以 neomycin 建檔，不能從其他資料套入硫酸鹽。

### 出版社原表補查

[Abdel-Kader 等人原文](https://doi.org/10.1007/s11255-023-03880-y)依 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 摘錄部分數值並加註中文說明。[結構化原表對照](architecture/atc3/s46-table.json)記載圖 1 的隨機分組共 110 人，失訪 5 人。摘要及方法以 105 人敘述分組。表 1、2 分析每組 35 人。

僅限男性的無射精紀錄為 silodosin 組 17／23、mirabegron 組 4／22、合用組 21／25。表 2 列合用與前兩組比較分別為 p＝0.435、0.001。姿勢性低血壓在 silodosin 與合用組皆為 11／35，兩者之間的 p 值留空。未重算統計量，不推定等效或安全。討論段一處寫 tamsulosin，與題名、方法及流程圖不同，保留待查。這一階段只更新原表核讀紀錄。

### 台灣仿單預查

[11 席的回應與查詢詞](architecture/atc3/s46-screening.json)獨立於已達標的產品清單。七份可擷取第 7 節，兩份顯示無資料，一份未辨識到交互作用標題，另一份 PDF 未取到文字。這些是文件讀取狀態，未增加產品對照數。clotrimazole 代表品為陰道錠，皮膚乳膏研究無法直接套用。torsemide 的藥名字面命中也不能解除 indomethacin 研究差異。

<a id="s46b"></a>

## s46b 分開看單藥與合用的安全性

[固定清單](architecture/atc3/progress-114-s46b.json)中至少三個研究夥伴由 267 增至 268／459（58.4%），距 414 差 146。至少一個維持 289 席。不同名稱 247／436，欄位一致且有三位夥伴 171 席，另有高風險清單 10／10。[圖譜](architecture/audits/ddi-20270101-s46b.json)新增一篇一對，共 1,116 對、1,033 篇，仍有 8 個終點缺口及 45 項未解差異。[閱讀差異](architecture/atc3/reading-changes-s46b.json)新增 12 項，移出 37 項。移出的是待讀項目，不代表已證明無交互作用。

用下列查詢核對[原表](#s46-overlap)。[PMID 38041752](https://pubmed.ncbi.nlm.nih.gov/38041752/) 在遠端輸尿管結石患者比較 silodosin、mirabegron 與合用。圖 1、表 1、表 2 支持三組次要安全性終點的直接比較。主清單中只有 silodosin 因此達標。未檢定藥物交互項，不指定受影響藥或推定因果機制。原文的人數與討論段藥名歧異仍列在 `unresolved`。

```python
import asyncio
from pharmacy_mcp.application.harness import PharmacyHarness

r = asyncio.run(PharmacyHarness().query(
    "silodosin", intent="interaction", context={"partner": "mirabegron"},
))
claim = r.data["provider_results"]["ddi-evidence"]["claims"][0]
table = claim["studies"][0]["silodosin_safety"]
print(table["arms"], table["reported_p"], table["unresolved"])
```

合用組 C 與 silodosin 組 A 的男性無射精比較 p＝0.435，與 mirabegron 組 B 比較 p＝0.001。前一比較的全體姿勢性低血壓 p 值為空白。保留作者報告值。未達顯著及空白都不能推論等效或安全。查詢反向亦可重播。以 `python scripts/atc3_product_evidence.py study-delta --batch s46b` 看兩個代表產品的研究變化。

[台灣 silodosin 仿單](architecture/atc3/product-114-s46b.json)第 7 節列 24 人，[PMID 20080287](https://pubmed.ncbi.nlm.nih.gov/20080287/) 摘要列 22 人。sildenafil、tadalafil、安慰劑的陽性姿勢測試各為 57、59、53 **次**。[兩項追查](architecture/atc3/source-recheck-s46b.json)保留原始分母，全文回覆只有權限提示，尚未確認是否同試驗或不同分析人群。用 `python scripts/atc3_product_evidence.py lookup AC58393100` 讀取。共 212 份仿單收件、263 項對照，含 27 項來源差異。排除來源差異後仍有 32 席各達三項產品對照。

另查 [PMID 6383734](https://pubmed.ncbi.nlm.nih.gov/6383734/) 為皮膚乳膏與兩單方的試驗。摘要列症狀、真菌學療效及未見非預期或嚴重不良反應，無可分組對照的事件數。不能用於陰道錠，未計入。下一步見[191 席未解清單](architecture/atc3/triage-114-s46b.json)。

<a id="s47-arms"></a>
## s47 跨批取文與試驗分組核對

[初查和補查](architecture/atc3/s47-intake.json)共 41 次，收回 [593 個命中、497 個不同 PMID](architecture/atc3/s47-receipts.json)。同一 PMID 跨查詢只取一次，保留所有命中路徑。例如 1139387 出現四次。[18 份取文紀錄](architecture/atc3/s47-access.json)中，11 份未取得、4 份只收到提示、3 份有預覽。逐筆列出實際可讀範圍與下一步。取文回應不代表已核對全文。

[登錄 NCT01673594](https://clinicaltrials.gov/study/NCT01673594) 的 Safety 終點為六週平均不良事件數。登錄的最後更新日期標為估計值 2016-11-30。[論文 28640990](https://pmc.ncbi.nlm.nih.gov/articles/PMC6438372/) 的 Adverse Events 段落報告 P = 0.18，兩組平均數的歸屬與登錄相反。

| 加用組別 | 登錄 ID | 登錄人數 | 登錄平均數（標準差） | 論文平均數 |
|---|---|---:|---:|---:|
| Naltrexone | OG000 | 15 | 6.73（4.7） | 4.75 |
| 安慰劑 | OG001 | 16 | 4.75（3.4） | 6.73 |

[來源、雜湊與未決事項](architecture/atc3/s47-mph.json)保留兩組值，待查原表、分析分母、分組代碼與勘誤。事件數不能解作患者百分比。未釐清前不指定方向、不推定安全、不加計夥伴。登錄兩組皆用 Ritalin LA，[美國 FDA 2013 年仿單第 1 頁](https://www.accessdata.fda.gov/drugsatfda_docs/label/2013/021284s023lbl.pdf)確認長效製劑為 methylphenidate hydrochloride。同試驗 [29617066](https://pubmed.ncbi.nlm.nih.gov/29617066/) 的速放測試藥仍須另查，兩報告不算獨立試驗。

有本機收件時，以全新輸出路徑重播。notes.json 使用 s47-access.json 的 studies 各項鍵作 pmid，連同 basis、next_step 組成陣列。未列明的批次、重複組別或不明分母均停止。跨來源比對限這一組已核對過的終點，其他試驗須先核定組名、時間與單位。

```sh
python scripts/ddi_update.py study-access .cache/atc3/review docs/architecture/atc3/s47-receipts.json notes.json access.json --tag s47 --also-tag s47x
python scripts/atc3_trial_arms.py .cache/atc3/review arms.json
```

<a id="s47b"></a>
## s47b 麻醉研究與眼用製劑

[固定分母](architecture/atc3/progress-114-s47b.json)由基線 10 席、上批 268 席至 270／459（58.8%），距 414 差 144 席。291 席有至少一位夥伴，173 席兼具欄位一致與三位夥伴。不同名稱 249／436，另列高風險 10／10。這些都是研究夥伴數。台灣產品有至少三項仿單對照的仍為 38 席，排除來源差異後為 32 席。

| 研究 | 可重播的發現 | 停止條件 |
|---|---|---|
| [6305381](https://pubmed.ncbi.nlm.nih.gov/6305381/) | 11 人肌電圖研究，neostigmine 拮抗 atracurium besylate 阻斷 | 未說明反轉劑鹽型或反轉時間 |
| [1467071](https://pubmed.ncbi.nlm.nih.gov/1467071/) | 41 人，isoflurane 組 atracurium 清除率高於另兩種麻醉方案 | 年齡、性別及共同麻醉背景須保留，無未麻醉對照 |
| [484693](https://pubmed.ncbi.nlm.nih.gov/484693/) | 靜脈 neostigmine methylsulfate 減弱高劑量 atropine 或 glycopyrrolate 引起的散瞳 | 同一篇的兩位夥伴，不能外推眼藥水 |
| [2537588](https://pubmed.ncbi.nlm.nih.gov/2537588/) | neostigmine methylsulphate 反轉 pipecuronium bromide 的殘留阻斷 | 未列反轉途徑與分組人數 |
| [10680107](https://pubmed.ncbi.nlm.nih.gov/10680107/) | 相同 cisatracurium besylate 劑量，isoflurane 與 propofol 組的作用時間分別為 24.5 ± 10 與 21.3 ± 9 分鐘 | 摘要未載該組間比較的顯著性，succinylcholine 是共同前處置 |
| [9930158](https://pubmed.ncbi.nlm.nih.gov/9930158/) | 白內障術後同用 fluorometholone，latanoprost 相對安慰劑組的房水閃輝與血管攝影囊樣黃斑水腫較多 | 開放性抗炎藥分組，僅回傳 add_on_only，不加直接夥伴 |

用共用介面查 interaction，atracurium besylate 與 neostigmine 回傳 6305381，換成 neostigmine methylsulfate 則為 unknown。以後者查 atropine 正反向都回傳 484693。使用下列命令對照[台灣仿單](architecture/atc3/product-114-s47b.json)與[逐篇途徑](architecture/atc3/product-114-s47b-review.json)。AC42879214 第 7 節有藥名連寫，須核准原件確認，且阻斷強度與清除率不能互換。AC29343429 未取得可用交互作用段落，與 AC47473421 同為點眼液。

```sh
python scripts/atc3_product_evidence.py study-delta --batch s47b
python scripts/atc3_product_evidence.py lookup-many AC42879214 AC29343429 AC47473421
```

[圖譜增量](architecture/audits/ddi-20270101-s47b.json)共 1,123 對、1,039 篇，另列 [8 個終點缺口及 45 項訊號](architecture/audits/ddi-20270101-s47b-queue.json)。[閱讀差異](architecture/atc3/reading-changes-s47b.json)新增 13 組、移出 12 組。[189 席缺口](architecture/atc3/triage-114-s47b.json)對應 187 名稱，先讀 28 席摘要，另 6 席取摘要、138 席擴查名稱及其他夥伴、17 席追其他來源。跨批 225 個版本差異仍保留。論文、登錄與仿單差異須回到原件，無法靠算式判定哪個來源正確。

<a id="s48-warnings"></a>
## s48 從仿單警語找出漏讀的用藥組合

先查[三份 TFDA 原件的章節雜湊和命中項目](architecture/atc3/s48-warnings.json)，再看研究怎麼分組。以下比較只適用於本次收件和[指定藥名](architecture/atc3/s48-warning-plan.json)。

| 健保碼 | 章節核讀結果 | 要追查的問題 |
|---|---|---|
| BC23135100 HYDREA 膠囊 | 第 5 節警語及第 8 節副作用均列 didanosine、stavudine，第 7、11 節未匹配這兩個名稱 | 警語記載與 didanosine 合用、伴或不伴 stavudine 的致命及非致命胰臟炎。另列多藥組合的肝毒性與神經病變。不可把每組結果都歸給雙藥 |
| NC15392100 tranexamic acid 膠囊 | 第 7 節列 thrombin，警語及副作用章節未新增指定名稱 | 須分開口服、靜脈與手術局部使用條件 |
| AC49339321 fusidic acid 乳膏 | 第 7 節明載目前尚無資訊 | 不能套用口服研究，也不能推定沒有交互作用 |

[Johns Hopkins 觀察研究 11316999](https://pubmed.ncbi.nlm.nih.gov/11316999/) 的 2,613 人共發生 33 件胰臟炎。相對於 didanosine 單用，合用 hydroxyurea 的調整 RR 為 8.56（95% CI 1.85–35.59），再含 stavudine 的三藥組為 2.35（0.46–11.89）。[20 項 ACTG 試驗的彙整分析 15905731](https://pubmed.ncbi.nlm.nih.gov/15905731/) 共 8,451 人，兩藥組與 didanosine 單用未見顯著差異。兩者未解，不能由此推定安全。下一步核對各組人年、事件的臨床和檢驗定義、didanosine 劑量、CD4、胰臟炎病史和背景藥。台灣仿單另述 ACTG 5025 的四藥組，不能拆成雙藥證據。

[48 組檢索](architecture/atc3/s48-intake.json)有一組零命中。[1,012 筆結果](architecture/atc3/s48-receipts.json)涉及 861 個不同 PMID，其中 6 篇已在前批圖譜出現。[取文收件及缺證下一步](architecture/atc3/s48-access.json)有 17 筆，其中 10 筆未取得、6 筆僅收到提示、1 筆有預覽。例如 [35484175](https://pmc.ncbi.nlm.nih.gov/articles/PMC9051209/) 方法指出 thiamine 使用靜脈 Pabrinex 複方，不能分離單一維生素的效果。

有本機原件時可重播下列指令。只接受凍結代表品項、單一連結及證號相符的結構化 HTML。證號或雜湊不符、缺章、重複章節或標題異動即停止。清單只掃指定英文字詞，沿用既有 rifampicin 與 rifampin 對照。未命中可能來自拼法、中文名稱或非文字資料。產品紀錄異動日不能充當仿單核准日。章節命中只供人工核讀，不計入夥伴或產品對照。

```sh
python scripts/atc3_warning_sections.py .cache/atc3/pklabels docs/architecture/atc3/s48-warning-plan.json warning-replay.json
```

<a id="s48b"></a>
## s48b 查詢台灣警語及研究差異

以共用介面呼叫 `query_pharmacy`，輸入 `{"query":"hydroxyurea","intent":"interaction","context":{"partner":"didanosine"}}`。反向也回傳 partial、unresolved，五篇研究和一份台灣仿單。研究配對有資料，安全性仍未釐清。

- [11322264](https://pubmed.ncbi.nlm.nih.gov/11322264/) 五組共 29 人。病毒量結果不能抵銷[兩項胰臟炎分析的差異](#s48-warnings)。改查 zidovudine，保留合用組兩人有骨髓毒性的觀察，該組分母未知。這一組不繼承 didanosine 警語。
- [10716503](https://pubmed.ncbi.nlm.nih.gov/10716503/) 感覺神經病變的雙藥調整 RR 為 2.35（95% CI 0.69–8.07），三藥另加 stavudine 為 7.80（3.92–15.5）。不得把三藥風險歸給一對。單查 hydroxyurea 與 stavudine 回傳 unknown。
- [11707669](https://pubmed.ncbi.nlm.nih.gov/11707669/) 以歷史單藥組比較 tenofovir disoproxil fumarate 的 28 日反應，P＝0.90 不代表等效。
- Tranexamic acid 與 aspirin 的[一年臨床終點](https://pubmed.ncbi.nlm.nih.gov/30459103/)交互項 P＝0.073，和術後 16 小時出血是不同研究。另篇 [clopidogrel 分層研究](https://pubmed.ncbi.nlm.nih.gov/23426385/)有 570 人隨機、552 人分析。依術前暴露分層，不能移用整體效果。未計入先後使用 rivaroxaban 的組間結果。

收錄時 `scripts/ddi_update.py pack` 的人工審查項目可在 signal 內附 taiwan_warning，須同時提供 `--warning-receipts docs/architecture/atc3/s48-warnings.json`。輸入順序為仿單成分、夥伴。核對健保碼、藥證、時間、來源及章節雜湊與夥伴命中。只綁定該未解配對，人工核讀的摘要與追查步驟須另附。章節提及不能自動產生結論。

[研究變動](architecture/audits/ddi-20270101-s48b.json)含七篇、三個新配對及兩個既有配對，累積 1,126 對、1,046 篇。[8 個終點缺口與 46 項訊號](architecture/audits/ddi-20270101-s48b-queue.json)仍待查。[固定 459 席](architecture/atc3/progress-114-s48b.json)至少一位夥伴由 291 增至 293，至少三位維持 270（58.8%），其中 173 席欄位一致。高風險 10／10。兩份[產品途徑核對](architecture/atc3/product-114-s48b-review.json)共 20 筆，兩筆途徑相同、一筆胃內灌注與口服腸溶膠囊不同、17 筆未知。[閱讀清單變動](architecture/atc3/reading-changes-s48b.json)新增 120 組、移出 10 組，保留跨批 225 個版本差異。

<a id="s49-enrollment"></a>
## s49 不同階段的試驗分母

[66 組有效檢索](architecture/atc3/s49-intake.json)有 [831 筆結果](architecture/atc3/s49-receipts.json)，756 個 PMID，10 個已在庫。三次診斷回應沒有當作零命中。aspart-fast、hy-adjust、glarg-gly 分別改查 aspart-niacin、hy-adjust2、glarg-gly2。以 [17 篇核讀紀錄](architecture/atc3/s49-access.json)追全文，3 份提示、14 份未取得，均無全文 XML。下列兩項不增加夥伴。

| 原始論文與登錄 | 登錄人數 | 論文收案 | 分析 | 停止原因 |
|---|---|---|---|---|
| [38906614](https://pubmed.ncbi.nlm.nih.gov/38906614/) 與 [NCT04163874](https://clinicaltrials.gov/study/NCT04163874) | 實收 36 | 32 | 30 | 兩人退出可解釋 32 到 30 的差距，另四人差距待查。固定 faster insulin aspart 的主要比較同時改變 pramlintide 與報餐方式。缺同為簡化報餐時的分組數值。 |
| [23927461](https://pubmed.ncbi.nlm.nih.gov/23927461/) 與 [NCT01624038](https://clinicaltrials.gov/study/NCT01624038) | 預估 40 | 各組 40，共 80 | 未另列 | 追修訂版本和實收。預估值不足以判定衝突。兒少中間型 β 地中海貧血與鐮刀型疾病的 EPO 反應分開核對。 |

重播時由人工在[計畫](architecture/atc3/s49-enrollment-plan.json)登錄論文人數及摘要雜湊。程式逐篇核對雙向識別碼、組名、摘要、檢索收件與[登錄狀態](architecture/atc3/s49-enrollment.json)。已公布結果、組別變更或身分不符就停止重審。需有本機 hits 及 review 原件，無須重新搜尋。

```sh
python scripts/atc3_trial_enrollment.py .cache/atc3 s49 > enrollment-replay.json
diff docs/architecture/atc3/s49-enrollment.json enrollment-replay.json
```

<a id="s49b"></a>
## s49b 兩種 ARB 分組與靜脈逆轉研究

2027-01-01。[固定 459 席](architecture/atc3/progress-114-s49b.json)有三位直接研究夥伴的席次由 270 增至 272（59.3%），離 414 差 142。至少一位仍為 293，登記欄位一致且有三位由 173 增至 175。不同名稱由 249 增至 251/436。高風險另計 10/10。下表以 agent 的 `intent=interaction` 和 `context.partner` 重播，研究涵蓋不推定臨床可用性。

| 查詢成分 | 夥伴 | 原始研究與限制 |
|---|---|---|
| torsemide | irbesartan | [18399713](https://pubmed.ncbi.nlm.nih.gov/18399713/) 加用三天，12 人劑量校正穩態 24 小時 AUC 增加 13%，P＝0.002。CYP2C9、SLCO1B1 和性別另有影響，不能據此證明抑制機制。 |
| torsemide | losartan | 同篇另 12 人與自身加藥前比較，未觀察到影響。未載區間。台灣錠劑第 7.10 節仍列同經 CYP2C9 代謝的可能交互作用。兩組間沒有直接比較。[15592327](https://pubmed.ncbi.nlm.nih.gov/15592327/) 只核對 torasemide 名稱。 |
| tranexamic acid | rivaroxaban | [29106076](https://pubmed.ncbi.nlm.nih.gov/29106076/) 三組共 147 位健康人。靜脈給藥較食鹽水未見逆轉 PT 或 ETP，切片出血未減。另一組 4F-PCC 的結果不能挪用。不同於 [32676780](https://pubmed.ncbi.nlm.nih.gov/32676780/) 的序列用藥。 |
| tranexamic acid | desmopressin | [11882828](https://pubmed.ncbi.nlm.nih.gov/11882828/) 手術加用組引流量較低，缺獨立交互項。回傳 add_on_only，不計入三位。 |

另實查 losartan 和 rivaroxaban 的反向查詢。Torsemide 與 indomethacin 仍 unresolved，tranexamic acid 與 apixaban 回傳 unknown。[台灣對照](architecture/atc3/product-114-s49b-review.json)核對六筆研究途徑，五筆未知，一筆靜脈不同於口服膠囊。用 `python scripts/atc3_product_evidence.py lookup-many AC49816100 NC15392100` 查看原件雜湊和停止理由。

[本次差異](architecture/audits/ddi-20270101-s49b.json)新增三篇四對，累積 1,130 對、1,049 篇。[八項終點與 46 項訊號](architecture/audits/ddi-20270101-actions-s49b.json)仍待追查。[跨批去重](architecture/atc3/sweep-114-s49b.json)有 20,256 個 PMID，225 個版本差異。[閱讀變動](architecture/atc3/reading-changes-s49b.json)新增 41、移出 74、保留 1,328 項，移出可能因成分已達標。[待查 187 席](architecture/atc3/triage-114-s49b.json)逐席列下一步。

<a id="s49-reading"></a>
## s49 按篇核讀增量

[41 筆新增配對](architecture/atc3/reading-changes-s49b.json)整理成 [22 份核讀紀錄](architecture/atc3/s49-reading-review.json)，少開 19 次重複報告，仍保留每個檢索方向。這是閱讀份數的差異，未量測節省時間或 token。21 篇有摘要，18762540 只有題名，先核對是否與 18299307 重疊。40790485 的七個配對只反映用藥調查中的名稱。25537835 的 B28Asp human insulin 是 insulin aspart 本身，39863397 的物理相容性不能當成人體交互作用。每篇均已記錄停止理由與下一步，沒有新夥伴。

以本機原收件重播。第一次產生工作清單時省略 `--review`，人工在每篇補上 `stop`、`next_step` 再重播。只收新增或改分類的項目，移出清單不等於解決。程式先核對前後清單及增量，再依檢索憑證讀取候選文章，核對題名、摘要雜湊、檢索來源與雙向配對。這份紀錄不會自動加入證據庫。

```sh
d=docs/architecture/atc3
python scripts/atc3_reading_batch.py "$d/sweep-114-s48b.json" "$d/sweep-114-s49b.json" "$d/reading-changes-s49b.json" .cache/atc3 --review "$d/s49-reading-review.json" > reading-replay.json
diff "$d/s49-reading-review.json" reading-replay.json
```

<a id="s50-status"></a>
## s50 出版狀態與精確 PMID 補查

[66 組收件](architecture/atc3/s50-receipts.json)包含 1,081 筆結果、1,006 個 PMID。三組零命中。[隔離三次收件](architecture/atc3/s50-intake.json)包括一次查詢警告和兩次不完整頁，帶警告的一組另有有效替代。[本批三筆標記](architecture/atc3/s50-status.json)先逐筆暫停。

- [29532287](https://pubmed.ncbi.nlm.nih.gov/29532287/) 已撤稿，保留 [32189109](https://pubmed.ncbi.nlm.nih.gov/32189109/) 公告。獨立的 [37920833](https://pubmed.ncbi.nlm.nih.gov/37920833/) 只描述人體暴露變化，不沿用撤稿論文的眩暈療效。
- 生長激素研究 [17339748](https://pubmed.ncbi.nlm.nih.gov/17339748/) 亦標撤稿。另篇 [35482910](https://pubmed.ncbi.nlm.nih.gov/35482910/) 題名描述患者停藥，沒有因此標成撤稿。
- [13 篇核讀紀錄](architecture/atc3/s50-access.json)含一篇預覽、五份提示與七份未取得。Teicoplanin 與 warfarin 的 49 人回溯研究和一封只有題名的病例來函方向可能不同。先追個案數值，不由題名判定衝突。兩篇動物資料均不計入人體研究。

併入歷次收件後，[954/1,049](architecture/atc3/s50-status-history.json) 篇圖譜研究可回查。把缺少的 95 個 PMID 分成[五次精確查詢](architecture/atc3/s50index-receipts.json)，[摘要雜湊全部一致](architecture/atc3/s50index-intake.json)。[補查後](architecture/atc3/s50-status-complete.json)共 2,506 次不同檢索、21,063 個 PMID。31 篇撤稿、1 份撤稿公告、2 份勘誤、5 個題名待核。圖譜 1,049 篇均有收件，沒有直接命中這 39 個 PMID。不同收件時間的標記取聯集，沒有展開所有公告和原文的關係，亦不能排除後續異動。出版狀態核對不增加研究夥伴。

```sh
c=.cache/atc3
d=docs/architecture/atc3
python scripts/atc3_publication_status.py "$c" "$d/s50-receipts.json" --sweep "$d/sweep-114-s49b.json" --plan-missing s50 > missing-plan.json
python scripts/atc3_publication_status.py "$c" "$d/s50-receipts.json" "$d/s50index-receipts.json" --sweep "$d/sweep-114-s49b.json" > status-replay.json
diff "$d/s50-status-complete.json" status-replay.json
```

<a id="s51-tables"></a>
## s51 摘要、結果段與原表

[48 組有效檢索](architecture/atc3/s51-receipts.json)回傳 865 筆資料，共 772 個不同 PMID。四次收件少於應有筆數，[留在隔離清單](architecture/atc3/s51-intake.json)。[出版狀態](architecture/atc3/s51-status.json)當次無標記。[逐篇追查](architecture/atc3/s51-access.json)有 15 篇。另回查 s50 一篇的全文表格。

| 來源 | 資料 | 審查限制 |
|---|---|---|
| [34480075 表 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC8417075/) | 合用時尿液滲透濃度平均 182.5 mOsm。SD 在摘要和正文為 38.1，表 2 為 27.4。摘要寫 P＝0.001，正文和表格寫 P＜0.001。 | 保留三處表達。未取得原始分析前不選定 SD。24 小時尿量另列，不能用它解決另一終點的差異。 |
| [37920833 表 4](https://pmc.ncbi.nlm.nih.gov/articles/PMC10619746/) | Betahistine 24、48、96 mg 三劑量各有合用 selegiline 和單用的 AUC 平均、SD 與筆數。48 mg 單用平均 0.6406，摘要四捨五入至 0.64。 | 15 位受試者重複接受試驗。不能加總各欄人數，亦不從藥動資料推論療效。 |

以 PubMed Search MCP 的 Europe PMC 用戶端取得兩份 CC BY 4.0 全文。保留[數值、原件雜湊和欄名](architecture/atc3/s51-tables.json)。重播要求 PMID、PMCID、表號、欄序及列名都相符，複雜跨欄或重複列停止。需本機原件。

```sh
python scripts/atc3_jats_rows.py .cache/atc3 > jats-replay.json
diff docs/architecture/atc3/s51-tables.json jats-replay.json
```

<a id="s51b"></a>
## s50b 與 s51b 分開核對藥效、暴露及來源差異

2027-01-01。[固定分母](architecture/atc3/progress-114-s51b.json)三位研究夥伴由 272 增至 273/459（59.5%），距 414 席還差 141。至少一位由 293 增至 294，登記欄位一致且有三位為 176 席。不同名稱由 251 增至 252/436。額外高風險清單維持 10/10。

用 `query_pharmacy` 查 `{"intent":"interaction","query":"trichlormethiazide","context":{"partner":"tolvaptan"}}`，換成下列夥伴可重播。

| 查詢 | 夥伴 | 研究和限制 |
|---|---|---|
| trichlormethiazide | lisinopril | [9486936](https://pubmed.ncbi.nlm.nih.gov/9486936/) 一年開放臨床試驗，單用 360 人，合用 106 人。報告單用時血鉀升高在合用時逆轉。兩組 lisinopril 維持量不同，缺血鉀數值。只計成分層的藥效比較。 |
| trichlormethiazide | tolvaptan | [34480075](https://pubmed.ncbi.nlm.nih.gov/34480075/) 兩方向都回傳 partial，保留 [SD 和 P 值差異](#s51-tables)。交叉期間可調降壓藥，不能推斷長期安全，雙方均不計分。 |
| betahistine | selegiline | [37920833](https://pubmed.ncbi.nlm.nih.gov/37920833/) 表 4 核對三個劑量的 0 至 240 分鐘 AUC。兩方向只連到這篇試驗，不收已撤稿的療效報告。 |
| betahistine | olanzapine | [26839321](https://pubmed.ncbi.nlm.nih.gov/26839321/) 健康女性兩組均增重，平均 1.24 與 1.93 kg。不能改稱減重。另查 clozapine，混合子群未拆分，仍為 unknown。 |
| teicoplanin | warfarin | 沿用 [28674307](https://pubmed.ncbi.nlm.nih.gov/28674307/) 回溯研究。[9407741](https://pubmed.ncbi.nlm.nih.gov/9407741/) 題名提示反向訊號，僅列 open_questions。Vancomycin 為另一組，查 teicoplanin 與 vancomycin 為 unknown。 |

[新增四篇四對](architecture/audits/ddi-20270101-s51b.json)，累計 1,134 對、1,053 篇。[九項終點及 47 項訊號](architecture/audits/ddi-20270101-actions-s51b.json)保留下一步。[出版狀態](architecture/atc3/s51b-status.json)涵蓋庫內 1,053 篇，依各次收件時間核對，未展開所有另刊公告。

`python scripts/atc3_product_evidence.py lookup AC460281G0` 可看[三項途徑與台灣仿單](architecture/atc3/product-114-s51b-review.json)。只有 magnesium oxide 試驗明列口服。第 7 節的 ACE 抑制劑類別提醒不能直接核實 lisinopril 的血鉀變化。另列特定 desmopressin 製劑及用途，不適用於判定 tolvaptan。

[閱讀差異](architecture/atc3/reading-changes-s51b.json)新增 226 筆，移出 14 筆，保留 1,355 筆。[尚未達標 186 席](architecture/atc3/triage-114-s51b.json)中有 26 席須讀摘要、5 席須尋摘要、138 席須擴充名稱與夥伴、17 席須另查來源。

## s52

2027-01-01。[27 組查詢](architecture/atc3/s52-intake.json)中一組含未識別字詞，以新檢索替換後有 [26 組有效收件](architecture/atc3/s52-receipts.json)，含一組零命中。326 篇中，[29532287 已撤稿](architecture/atc3/s52-status.json)，不沿用其結論。[核讀 18 篇](architecture/atc3/s52-access.json)，取得一份可讀片段，八份回傳存取告示，九份無可讀內容。其餘依原研究摘要記錄，不能稱已讀全文。

[跨批結果](architecture/atc3/s52-crosscheck.json)將上批新增的 226 筆藥對方向按 PMID 整理為 104 篇，四篇缺摘要。本批五篇筆記可供六筆線索核讀。須同時核對兩批標題與摘要雜湊。缺摘要、文字異動與出版警訊各自停止沿用。相同論文的不同藥對仍要逐一判讀，不會自動加分。

```bash
d=docs/architecture/atc3
python scripts/atc3_reading_batch.py "$d/sweep-114-s49b.json" "$d/sweep-114-s51b.json" "$d/reading-changes-s51b.json" .cache/atc3 --crosscheck "$d/s52-receipts.json" "$d/s52-access.json" "$d/s52-status.json"
```

需有本機 PubMed Search MCP 收件。只用同批次的出版檢查與閱讀筆記。核讀時保留 [31420703](https://pubmed.ncbi.nlm.nih.gov/31420703/) 的單藥組序號矛盾、[7741369](https://pubmed.ncbi.nlm.nih.gov/7741369/) 的單位問題與 [16257818](https://pubmed.ncbi.nlm.nih.gov/16257818/) 的事後分析來源，不能從試驗准入條件、相同背景用藥或複用樣本增加夥伴。

## s52b

2027-01-01。[固定 459 席](architecture/atc3/progress-114-s52b.json)中，至少一位夥伴從 294 增至 295，至少三位從 273 增至 277（60.35%），距 414 差 137。欄位一致且有三位從 176 增至 180。436 個名稱中有三位從 252 增至 256，另列高風險仍為 10/10。此處計直接人體研究夥伴，包含未見顯著改變及有雙單藥對照的聯合反應，不能解讀為已確認的臨床交互作用數。

| 藥對與原始研究 | 觀察與限制 |
|---|---|
| hydroxyurea、[arginine](https://pubmed.ncbi.nlm.nih.gov/12902916/) | 同一批穩定期患者合用兩小時內血清 NOx 均升，單用四升一降。無法據此指定 NOS 機制。與 didanosine 的五篇研究仍列未解。 |
| cinnarizine、[betahistine](https://pubmed.ncbi.nlm.nih.gov/31420703/) | 每次各 25 與 8 mg，一週眩暈評分較低。摘要兩處單藥組序號矛盾，保留具名組間結果，待查原表。 |
| cinnarizine、[domperidone](https://pubmed.ncbi.nlm.nih.gov/3495259/) | 各 40 和 30 mg，25 名志願者的眼震刺激試驗。不能外推暈車療效。 |
| cinnarizine、[dimenhydrinate](https://pubmed.ncbi.nlm.nih.gov/21401214/) | 各 20 和 40 mg，四週平均眩暈分數變化 −1.44，單用分別 −1.04 和 −1.06。177 人可評估療效。 |
| cinnarizine、[histamine](https://pubmed.ncbi.nlm.nih.gov/3236940/) | 單次口服 75 mg，皮內刺激風疹塊面積未見顯著減少。不能視為等效。 |
| megestrol acetate、[tamoxifen](https://pubmed.ncbi.nlm.nih.gov/6434315/) | 六名先有反應者加藥後 TRH 刺激下泌乳激素過度反應消失。基礎值未變。 |
| megestrol acetate、[thyrotropin-releasing hormone](https://pubmed.ncbi.nlm.nih.gov/6363095/) | 18 名停經後乳癌患者，基礎與刺激後泌乳激素均升，缺基礎校正差值。不能據此判斷腫瘤療效。 |

以 `query_pharmacy` 傳入 `{"intent":"interaction","query":"cinnarizine","context":{"partner":"betahistine"}}`。七對雙向共 14 次查詢各回一篇。三個合用與兩個等量單藥比較的試驗回傳 `partial`、`joint_response`、每次劑量 `matched_monotherapy_mg`。不指派受影響成分，無法由組間差異推定協同。另查 hydroxyurea 配 didanosine 為 `unresolved`，betahistine 配 clozapine 為 `unknown`。

[七篇增量](architecture/audits/ddi-20270101-s52b.json)共 1,141 對、1,060 篇，[出版檢查](architecture/atc3/s52b-status.json)均有收件。[仿單與途徑](architecture/atc3/product-114-s52b-review.json)可用 `python scripts/atc3_product_evidence.py lookup AC47232100` 回看。第 7 節稱無已知之交互作用，與人體研究分列，不能保證安全。AC34727100 和 AB016731G0 入口無內容。BC23135100 的骨髓抑制警語未指明這三個配對。

[閱讀差異](architecture/atc3/reading-changes-s52b.json)新增 3 筆、移出 123 筆、維持 1,458 筆。[182 席待查](architecture/atc3/triage-114-s52b.json)中 24 席須讀摘要、5 席須取摘要、136 席須核名與擴充夥伴、17 席須另查來源。

## s53b

2027-01-01。[固定 459 席](architecture/atc3/progress-114-s53b.json)至少一位從 295 到 296，至少三位從 277 到 278（60.57%），距 414 差 136。欄位一致且達三位為 181 席。436 個名稱中達三位由 256 至 257，另列高風險 10/10。新增一席僅滿足成分名稱層的研究門檻。

### 查詢與停止條件

把 `{"intent":"interaction","query":"aflibercept","context":{"partner":"irinotecan"}}` 傳入 `query_pharmacy`，也可將夥伴換為 fluorouracil 或 docetaxel。三組正反向均回傳 `partial`，以 `study_condition.historical_comparison` 核對藥名、途徑、引文及同期對照缺口。另查 warfarin 和 cisplatin 各回傳 `unknown`，不推定安全。下列研究使用靜脈注射，藥動比較均採歷史資料。不可將「與先前報告相近」解讀為等效、無風險或可換藥。

| 研究 | 可核對的清除率 | 限制 |
|---|---|---|
| [30657223 表 4 及註 a](https://pmc.ncbi.nlm.nih.gov/articles/PMC6398889/#cas13943-tbl-0004) | Irinotecan 11.1±3.2，5-FU 穩態 72.6±40.4 L/h/m² | FOLFIRI 首十人共用同一批次，62 人是 aflibercept 分母。Irinotecan 暴露相較不同來源重疊或略高。5-FU 變異係數 56%。 |
| [22790797 藥動結果第 2 段](https://pmc.ncbi.nlm.nih.gov/articles/PMC3419955/) | Docetaxel 24.3±7.09 L/h/m² | 另有 cisplatin，其參照為未展示的廠商資料，暫不計為夥伴。保留[另篇試驗](https://pmc.ncbi.nlm.nih.gov/articles/PMC9395466/)的劑量限制毒性。 |

執行 `python scripts/atc3_product_evidence.py lookup KC00936248` 核對[代表品項](architecture/atc3/product-114-s53b-review.json)。衛署菌疫輸字第000936號第 3 節為玻璃體內注射，第 7 節稱不曾進行交互作用試驗。兩篇靜脈研究均標為 `different_route`。另有[眼內給藥後 INR 下降個案](https://pubmed.ncbi.nlm.nih.gov/25930164/)，未查明維生素 K 拮抗劑，不能指定 warfarin。

### 重播範圍

[檢索](architecture/atc3/s53-intake.json)62 組中 60 組有效，含四組零命中。保留不完整頁與錯詞，另存修正檢索。[744 篇出版狀態](architecture/atc3/s53-status.json)隔離撤稿 32385711、34888378。[核讀九篇](architecture/atc3/s53-access.json)，三篇取得 JATS 全文。合用速效類似物未列成分與多重背景調藥均未計分。

[新增兩篇三對](architecture/audits/ddi-20270101-s53b.json)，累計 1,144 對，1,062 篇均有[出版收件](architecture/atc3/s53b-status.json)。[跨批閱讀差異](architecture/atc3/reading-changes-s53b.json)新增 61 筆，移出 13 筆，重分 0 筆，維持 1448 筆。[未滿三位的 181 席與下一步](architecture/atc3/triage-114-s53b.json)保留全部名稱。

## s53-focus

2027-01-01。[61 筆新增方向](architecture/atc3/s53-reading-review.json)按 PMID 核讀 41 篇，保留每個方向的停止理由與下一步。[八次全文回查](architecture/atc3/s53-reading-access.json)中，五篇缺摘要者有三篇只有存取告示、兩篇沒有可讀內容。另核 [29159123](https://pmc.ncbi.nlm.nih.gov/articles/PMC5680437/) 全文，兩個療程改變基礎和餐時方案，無法分離 glulisine。這些紀錄不增減研究夥伴。

[只差一位的八個名稱](architecture/atc3/s53-focus.json)涵蓋 555 筆方向、321 篇。依名稱列出的篇數會重疊。查詢線索未經核讀前不計分。

| 成分 | 篇數 | 先查什麼 |
|---|---:|---|
| insulin aspart | 153 | [26592732](https://pubmed.ncbi.nlm.nih.gov/26592732/) 的合劑及分開注射組給藥頻率與總劑量不同，未證實非劣性。 |
| insulin glargine | 147 | [33299890](https://pubmed.ncbi.nlm.nih.gov/33299890/) 有背景口服降糖藥，追調藥紀錄及可分離的交互作用。 |
| clotrimazole | 19 | [23307542](https://pubmed.ncbi.nlm.nih.gov/23307542/) 的 nystatin 是另一組，不能算為合用。 |
| noscapine | 10 | [15899371](https://pubmed.ncbi.nlm.nih.gov/15899371/) 中 diphenhydramine 為檢測內標，另有四成分口服製劑，未見單藥對照。 |
| griseofulvin | 9 | [9029748](https://pubmed.ncbi.nlm.nih.gov/9029748/) 中 fluvoxamine 為另一期陽性對照。 |
| risdiplam | 8 | [41540943](https://pubmed.ncbi.nlm.nih.gov/41540943/) 報告腎功能，未核實和 nusinersen 同時給藥。 |
| trazodone hydrochloride | 1 | [24291719](https://pubmed.ncbi.nlm.nih.gov/24291719/) 的 prazosin 只作內標。 |
| neomycin (sulfate) | 0 | 本輪未讀藥對佇列為空。另查明示鹽型及給藥途徑的人體研究。 |

在有原始收件的開發環境，用 Bash 重播本次整理。加上 `--needed 1`、`--needed 2` 或 `--needed 3` 可只看指定缺口。若資料版本、收件、藥對或出版紀錄不符，先重建差異。

```bash
d=docs/architecture/atc3
python scripts/atc3_reading_focus.py "$d/progress-114-s53b.json" "$d/sweep-114-s53b.json" "$d/s53b-status.json" .cache/atc3 --extra "$d/s50index-receipts.json" --access "$d"/s{42..53}-access.json "$d/s53-reading-access.json"
```

先看出版警訊、缺摘要與已讀紀錄。若有核讀筆記，須回原檢索核實是否為同一配對。這裡有 9 篇可回查筆記、5 篇待取摘要、2 篇有檢測內標詞、8 篇有對照和暴露量詞、4 篇只有對照詞、137 篇只有暴露量詞，另外 156 篇仍待判讀。文字提示只用於安排順序，不會剔除候選或證實分組。出版警訊優先於其他提示。

### 90% 還需要哪些資料

s53 當時 278/459，門檻 414，還差 136 席。下表一律按席次計算。兩個不同名稱各出現兩席，故 179 個名稱對應 181 席。

| 每席缺少的研究夥伴 | 未達席次 | 清單無候選席次 | 核讀方向 | 篇數 |
|---|---:|---:|---:|---:|
| 1 | 8 | 1 | 555 | 321 |
| 2 | 10 | 2 | 167 | 119 |
| 3 | 163 | 113 | 787 | 438 |
| 合計 | 181 | 116 | 1,509 | 861（去重） |

17 篇跨組，重播時按 PMID 共讀，保留各自的藥對。15322325 有題名警訊，先核對出版狀態。清單非空的 65 席即使全數補齊，合計也僅 343 席。至少另有 **71 席**需要找出清單外的藥對線索。現有文章中未被辨識的藥名也可能提供新線索，無候選不能解讀成缺少研究。

下一輪先依 `groups` 的 `names` 中空的 `pmids` 分派搜尋。先查差一位的 neomycin (sulfate)，再查差兩位而無候選的 inactivated rabies virus 與 methylphenidate HCl。保留完整登記鹽型、各途徑與原研究分組。未核實同成分、單藥對照或人體暴露時，不自動增加夥伴。

## s54

2027-01-01。針對[前批無候選](#s53-focus)且已經有一或兩名夥伴的三個名稱補查。[19 組檢索](architecture/atc3/s54-intake.json)保留兩個不完整頁及一筆字詞警告，修正後 [16 組有效收件](architecture/atc3/s54-receipts.json)含一組零命中。[209 個 PMID](architecture/atc3/s54-status.json)當次無直接出版警訊。[核讀 12 篇](architecture/atc3/s54-access.json)，四份可讀片段中有一份另取得全文 XML，七份不可讀，一份只有存取告示。本次收件不計分。

- [17353373](https://pubmed.ncbi.nlm.nih.gov/17353373/) 明列 methylphenidate hydrochloride 與 levodopa。12 人完成交叉試驗，主要敲擊終點 P＝0.09。先查 NCT00359723 的調藥期和其他治療背景。另篇 [36467779](https://pmc.ncbi.nlm.nih.gov/articles/PMC9710314/) 列錠劑來源與分析標準品，只有後者明載 HCl。不能代填實際藥錠鹽型。
- [34547486](https://pubmed.ncbi.nlm.nih.gov/34547486/) 的 A、C 組可核對相同時程下有無合用流感疫苗，B 組時程不同。尚待確認製劑和分組分母。另有研究依暴露分類給免疫球蛋白，不能視為同條件隨機比較。
- Neomycin (sulfate) 的 [吸收、合劑與阻斷檢索](architecture/atc3/s54-receipts.json)仍未核實可計分的第三組。續追明列鹽型的給藥紀錄與單一變因對照。未命中不能推定安全。

## s54-trials

2027-01-01。以 [s54 文獻收件](architecture/atc3/s54-access.json)核對[三份美國試驗登錄與藥品標示](architecture/atc3/s54-trials.json)。本表不直接計分。若有當時的 PubMed Search MCP 收件、全文及公開來源快取，用 `python scripts/atc3_trial_check.py .cache/atc3` 輸出後和凍結表比較。公開收件為 `s55-<來源鍵>.raw` 和同名 `.log`，後者記請求、狀態、時間、大小與雜湊。來源改版另存，不覆蓋。

- [NCT00359723](https://clinicaltrials.gov/study/NCT00359723) 登錄 13 人，論文排除一位未達敲擊反應門檻者。登錄列四種盲化角色，摘要稱雙盲。可核對主要終點，沒有登錄結果可作第二組估計。
- [NCT04603391](https://clinicaltrials.gov/study/NCT04603391) 登錄 14 人，首期兩組分別從 8、6 人開始，6、6 人完成兩期。兩個主要終點的分母欄標 24 人，但分析說明明載每人兩期。兩個比值及其 90% 區間與摘要相符。論文列 American Health Packaging 的單批 10 mg 錠，研究期間前後適用的 DailyMed 第 6、7 版列 68084-823，登錄別名 Ritalin 對照 FDA NDA 010187 品項 006。兩條線索支持相同鹽型。沒有發藥記錄，研究品號、品牌及批號不能確定。美國標示不能確認台灣產品。
- [NCT01465685](https://clinicaltrials.gov/study/NCT01465685) 列單組、Ritalin 和 Concerta 別名。未釐清釋放型式、研究分期與終點前，MDMA 不計分。

## s54b

2027-01-01。[固定分母](architecture/atc3/progress-114-s54b.json)至少三位夥伴由 278 增至 **279/459（60.78%）**，距 414 差 135。至少一位維持 296 席，欄位吻合且有三位維持 181 席。按名稱為 258/436，額外高風險仍 10/10。[兩篇兩對](architecture/audits/ddi-20270101-s54b.json)使圖譜達 1,146 對，[1,064 篇](architecture/atc3/s54b-status.json)有收件且未直接命中出版警訊。撤稿及更正仍須另查。

N06B-2 methylphenidate HCl 原有 [guanfacine](https://pubmed.ncbi.nlm.nih.gov/23519656/) 長效研究。依[試驗核對表](#s54-trials)增加兩個研究夥伴。

- [Levodopa](https://pubmed.ncbi.nlm.nih.gov/17353373/) 的敲擊開期時間 P＝0.09。先在開放期調藥，再比較兩個盲測日，保留其他口服治療背景。多巴胺轉運體抑制是試驗理據。次要顫抖差異不能取代主要終點。
- [Cannabidiol](https://pmc.ncbi.nlm.nih.gov/articles/PMC9710314/) 合用相對安慰劑的 methylphenidate AUC∞ 及 Cmax 幾何平均比分別為 1.09（90% CI 0.89 至 1.32）、1.08（0.85 至 1.37）。CES1 抑制仍是體外假說。不能推定等效、長效製劑效果或安全。

用 `python scripts/atc3_product_evidence.py study-delta --batch s54b` 列兩個增量，用 `python scripts/atc3_product_evidence.py lookup BC27080100` 重播[品項停止條件](architecture/atc3/product-114-s54b-review.json)。凍結來源僅有 52027080 及雙語品名線索，沒有唯一藥證。三篇口服研究的品項途徑對照均為未知，不套入候選藥證、不列為取檔逾時。

[閱讀差異](architecture/atc3/reading-changes-s54b.json)保留 1,509 項，新增 PMID 40456820 一項待查。[180 席待辦](architecture/atc3/triage-114-s54b.json)中 24 席待讀摘要、5 席待取摘要、134 席擴查名稱與夥伴、17 席追其他來源。

## s54-variants

2027-01-01。從 s54b 的 2,651 組檢索、22,173 個 PMID 重用收件，排除 225 組版本衝突及出版警訊。只對未滿三個夥伴的席次產生檢索詞。限定單一成分及列明的鹽型字尾，分開記錄完整鹽型的拼法變體和未註鹽型的名稱，詞界與已知較長成分優先。[擴查清單](architecture/atc3/s54-variants.json)不修改藥名、分母、舊收件或證據圖譜。

- 32 個名稱，386 個名稱與論文組合，按 PMID 合併成 363 筆核讀任務。同篇跨藥名只需取文一次。19 組為鹽型拼法，367 組只找到未限定名稱。原本沒有候選的 25 席現在有線索。這些線索沒有增加已達標的席次。
- 先看 10 筆兼有暴露及對照用語的紀錄，另有 5 筆須查試劑角色、70 筆標有製劑風險。這些分類只影響閱讀順序。看[內標例子](https://pubmed.ncbi.nlm.nih.gov/10604827/)及[複方與另一療程比較](https://pubmed.ncbi.nlm.nih.gov/16968576/)時，都不能用字詞共現推定同時給藥。
- [26706627](https://pubmed.ncbi.nlm.nih.gov/26706627/) 明列 pilocarpine hydrochloride。九名患者依序接受不預處理、口腔濕潤、給予 pilocarpine 後的舌下 fentanyl。追各期數值與順序效應，不能將濕潤與藥物兩組合併。

本機需有指定批次的原始收件。下次更換批號並附加 `--changes-from "$d/s54-variants.json"`，按論文、原名稱、夥伴列出新增、移出與重分類。離開清單不能解讀為交互作用消失。

```sh
d=docs/architecture/atc3
python scripts/atc3_variants.py "$d/progress-114-s54b.json" "$d/sweep-114-s54b.json" "$d/s54b-status.json" .cache/atc3 --extra "$d/s50index-receipts.json"
```

## s55

2027-01-01。[14 組有效搜尋](architecture/atc3/s55-intake.json)中兩組命中超出取回上限，僅涵蓋實際收件。[129 個 PMID](architecture/atc3/s55-status.json)當次未直接命中出版警訊。[核讀 13 篇](architecture/atc3/s55-access.json)。PubMed Search MCP 取文結果中，七篇只回存取告示，五篇無內容，一篇可核實方法段。保留兩篇既有圖譜研究的關聯，不重複計分。

[試驗核對表](architecture/atc3/s55-trials.json)按組名取回各期人數及區間。本機以 `python scripts/atc3_vaccine_trials.py .cache/atc3` 重播。舊版 [s38](architecture/atc3/s38-access.json)保留暫停原因。此表不直接變更圖譜。

| 問題 | 可支持的比較 | 限制 |
| --- | --- | --- |
| [38478634](https://pubmed.ncbi.nlm.nih.gov/38478634/) 的 HRIG | 方法段明列各劑含不活化狂犬病病毒，PVRV-NG2 為 S4497 批。[NCT03965962](https://clinicaltrials.gov/study/NCT03965962) 第 1 組與第 4 組都是同款疫苗。兩組第 14、28、42 天中和抗體幾何平均效價依序為 2.40 對 5.41、6.49 對 12.4、13.6 對 19.8 IU/mL。 | 第 0 日另加人類狂犬病免疫球蛋白或單用疫苗。依各時點有檢體者為 213 對 69、239 對 77、226 對 76。限次要終點描述，主要不劣性比較沒有單用組。不能推定感染風險或據此省略免疫球蛋白。 |
| [24873986](https://pubmed.ncbi.nlm.nih.gov/24873986/) 的 MenACWY-CRM | [NCT01466387](https://clinicaltrials.gov/study/NCT01466387) 固定日本腦炎及狂犬病疫苗。第 57 天加打對未加打的抗體濃度幾何平均比 0.91，95% CI 0.71 至 1.17，下限大於界值 0.5。 | 主要分析 97 對 96 人。達 0.5 IU/mL 比例皆為 100% 的次要分析則是 99 對 98 人。論文只述四組，登錄另有傷寒和黃熱病組。依 [CDC 對 PCECV 的說明](https://www.cdc.gov/mmwr/preview/mmwrhtml/rr5703a1.htm)核對不活化類別，試驗批號未明。 |

皮內疫苗加 chloroquine 的 [3510393](https://pubmed.ncbi.nlm.nih.gov/3510393/) 有獨立訊號。不能據此釐清 31743394。另篇兒童追蹤 [18048461](https://pubmed.ncbi.nlm.nih.gov/18048461/) 稱 72 人，兩組 30 與 32 人合計 62，待追原始分母。Rizatriptan 的 β 阻斷劑交叉研究可讀摘要，但須追實際服用的鹽型才能連到 benzoate 席次。

## s55b

2027-01-01。[固定 459 席](architecture/atc3/progress-114-s55b.json)至少三位研究夥伴從 279 至 **280（61.00%）**，距 414 差 134。至少一位維持 296，欄位相符且三位從 181 至 182。按名稱為 259/436，額外高風險維持 10/10。[兩篇兩對](architecture/audits/ddi-20270101-s55b.json)使圖譜達 1,148 對。[1,066 篇有收件](architecture/atc3/s55b-status.json)，當次未直接命中警訊，後續更正仍須追查。

以 `interaction` 查 `inactivated rabies virus`，在 `context.partner` 依序指定下列名稱。[試驗登錄、分析分母與限制](#s55)保留在各自研究條件。查到研究不能推定安全。

| 夥伴 | 實際查詢結果 |
| --- | --- |
| `human rabies immunoglobulin` | 38478634，固定 PVRV-NG2，限次要抗體終點。 |
| `menacwy-crm vaccine` | 24873986，固定日本腦炎和狂犬病疫苗，合用與未合用 MenACWY-CRM。 |
| `japanese encephalitis vaccine` | 26005163、26994987。同一試驗只算一位夥伴。 |
| `chloroquine`、`doxycycline` 各查一次 | 31743394，均維持未解。 |
| `atovaquone`、`proguanil` 各查一次 | 均未知，不拆複方。 |

用 `python scripts/atc3_product_evidence.py lookup KC00969214` 重播[代表品項](architecture/atc3/product-114-s55b-review.json)。衛部菌疫輸字第000969號 Verorab 的第 3 節列肌肉及皮內注射。第 7 節警示狂犬病免疫球蛋白的干擾及不得混合或同部位注射，但未指明人源。仍須核對製劑及版次。不能把研究 PVRV-NG2 直接套入該品項。

[待查 179 席](architecture/atc3/triage-114-s55b.json)中 24 席待讀摘要、5 席待取摘要、133 席擴查名稱與夥伴、17 席追其他來源。[原名佇列](architecture/atc3/reading-changes-s55b.json)新增 4 條、維持 1,510 條。[鹽型擴查差異](architecture/atc3/s55-variant-changes.json)新增 167 條、維持 750 條。兩份清單可能重疊，按 PMID 合併核讀，均不計分。

## s56

2027-01-01。PubMed Search MCP 的 `get_fulltext` 可能在對話只顯示前段。[28 份截短回應](architecture/atc3/s56-artifacts.json)對應 27 份不同的本機存檔。用 `read_session` 一次讀取每份保存的 JSON。核對位移、截短標記、檔名、位元組數、雜湊、標題及文獻識別碼，再對應 s55b 收件。完整檔案只表示收到工具保存的內容，不能保證附錄、表格或原始版面均已取得。庫內不提交原文、工作階段代碼及存取憑證。

```sh
d=docs/architecture/atc3
python scripts/atc3_artifacts.py .cache/atc3/review "$d/sweep-114-s55b.json" --existing "$d/s56-artifacts.json"
```

重播需要同批本機封存檔。受權使用原 MCP 工作階段且尚有原回應時，可於具 MCP SDK 的環境加 `--retrieve`，只讀缺少的檔案。下一批省略 `--existing` 後另存新清單。工作階段失效、內容仍截短、PMID 多版本或雜湊不合即停止。讀取時間取自首次本機檔案時間，複製後重播保留原紀錄。

[PMID 40456820](https://doi.org/10.1038/s41598-025-04573-5) 是三組平行試驗，36 人完成。[表 9 的六個原藥估計](architecture/atc3/s56-formulation.json)以 IHL-675 A 比各自單方參照，保留每個終點的分析人數及 90% 區間。Hydroxychloroquine 的 Cmax 比為 96.5%，但區間為 69.83% 至 133.43%。AUC∞ 僅能用複方組 5 人及參照組 10 人估計，不能代入原先每組 12 人。作者在討論提出配方差異的可能性。因產品組成及劑型同時改變，維持未計分，續尋同配方有無另一成分的比較。

## s57

2027-01-01。[檢索差異](architecture/atc3/s57-intake.json)排除兩組帶警告的查詢，改用可重播查詢。[15 組收件](architecture/atc3/s57-receipts.json)共 [142 個 PMID](architecture/atc3/s57-status.json)，三篇已有研究組別。[七次全文請求](architecture/atc3/s57-access.json)中四次只得到通知，三次未取得內容。暫以原研究摘要、審查資料及登錄分層核對，未變動 280/459。

[人工核讀表](architecture/atc3/s57-protocols.json)列出審查頁次、試驗組、文獻和待解差異。[重播結果](architecture/atc3/s57-replay.json)保存抓取時間、網址和 SHA-256。在原收件目錄執行 `python scripts/atc3_protocols.py .cache/atc3`，與結果逐欄比較。程式核對來源檔及摘要關鍵字，PDF 讀表和方案對照仍需人工核閱。新版本另存，不能覆寫舊收件。

- FDA 3842065 圖 1、表 15–17 與登錄的 12 個估計相符。每列依次為合用相對單用的幾何平均比百分數、雙側 90% 信賴區間下限和上限。分別比較原藥及 M4 的峰值和無限時間 AUC。合併暴露六個估計只出自 FDA，不能把兩個比值直接相加。
- NP28990 排除低劑量組六人。NP28991 依食物與抑酸劑兩部分設計和人數對照，摘要未列方案號。表 17 標題與方法對患者及穩態的描述有異，限定健康人單劑條件。NP28673 全試驗 138 人無法說明 midazolam 子研究的 10 與 15 人落差。
- 核對 benzoate 審查 019、038 和鹽酸 duloxetine 的 HMAZ、SBAG。保留 moclobemide 頻次、rizatriptan 劑量、paroxetine 穩態、theophylline 研究歸屬、warfarin 分母及 INR 符號差異。方案相符不能證明台灣特定製劑或批次，也不能推定安全。

## s57b

2027-01-01。[固定 459 席](architecture/atc3/progress-114-s57b.json)中三位以上證據夥伴由 280 至 **283（61.66%）**，距 414 差 131。至少一位從 296 至 299，欄位相符且至少三位從 182 至 183，按名稱從 259 至 262/436，另列高風險維持 10/10。首批凍結基線分別為 10、34 席。[五篇九對](architecture/audits/ddi-20270101-s57b.json)使圖譜達 1,157 對，[1,071 個 PMID](architecture/atc3/s57b-status.json)均有收件，未直接命中當次出版警訊。研究覆蓋包括未見顯著變化的直接比較。

用 `interaction` 及 `context.partner` 逐對查，或交換兩個查詢名稱。作用方向由測量對象決定。審查表提供的數值和分組見[核讀與保留差異](#s57)。

| 查詢名稱 | 夥伴 | 可回答的問題 |
| --- | --- | --- |
| `alectinib hcl` | posaconazole、rifampin | [27545757](https://pubmed.ncbi.nlm.nih.gov/27545757/) 的兩組 CYP3A 作用相反。合用 rifampin 時原藥 AUC 為單用的 26.8%，M4 為 179%，合併為 81.6%。依 FDA 審查表 15，不能以合併值代替原藥。 |
| `alectinib hcl` | esomeprazole | [27545320](https://pubmed.ncbi.nlm.nih.gov/27545320/) 只用第 2 組，排除食物試驗。 |
| `rizatriptan (benzoate)` | propranolol、nadolol、metoprolol | [11453892](https://pubmed.ncbi.nlm.nih.gov/11453892/) 前者使 rizatriptan AUC 約增 67%，後兩者未見顯著改變。MAO-A 機制有體外支持。研究用 10 mg，不能代入代表品項的 5 mg。 |
| `duloxetine( hydrochloride)` | desipramine、paroxetine | [12621382](https://pubmed.ncbi.nlm.nih.gov/12621382/) 第一組測 desipramine，第二組測 duloxetine。保留 paroxetine 是否達穩態的兩種說法。 |
| `duloxetine( hydrochloride)` | fluvoxamine | [18307373](https://pubmed.ncbi.nlm.nih.gov/18307373/) 只取單劑口服 60 mg，AUC 增加 460%，非變成 460%。排除靜注及另一劑量慢代謝組。 |

`python scripts/atc3_product_evidence.py lookup-many BC27028100 AC52537100 AA56776100` 一次重播[仿單](architecture/atc3/product-114-s57b.json)及[逐項審查](architecture/atc3/product-114-s57b-review.json)。三份均核證號及第 1、3、7 節，登錄與健保欄位有差異的兩席維持人工判讀。區分原藥等量與鹽重量，保留共同仿單多規格限制。收件雜湊僅識別當次內容。非同批次證明，亦不推定可替代性或安全。

[尚餘 176 席](architecture/atc3/triage-114-s57b.json)，24 席待讀摘要、5 席待取摘要、130 席擴查、17 席追其他來源。Alectinib 與 midazolam、rizatriptan 與 moclobemide 或 paroxetine、duloxetine 與 warfarin 或 theophylline 暫不入圖。[原名清單](architecture/atc3/reading-changes-s57b.json)維持 1,514 條，20642546 在 A02B-2 未附摘要、s57-esc-np 有摘要，須比對原件。[鹽型擴查](architecture/atc3/s57-variant-changes.json)相對 s54 新增 93、移出 48、維持 702。移出可能源於席次達標，不表示研究失效。

## s57-names

2027-01-01。在 `interaction` 指定 [s57b](#s57b) 的夥伴時，以下寫法可雙向查研究。未指定夥伴、角色或比較查詢、已有直接記錄、對應不唯一、摘要雜湊或版本不合時，不走這條路徑。未新增研究或變動分母。

| 輸入 | 核對後的研究索引 |
| --- | --- |
| `alectinib`、`alectinib hydrochloride` | `alectinib hcl` |
| `rizatriptan`、`rizatriptan benzoate` | `rizatriptan (benzoate)` |
| `duloxetine`、`duloxetine hcl`、`duloxetine hydrochloride`、`duloxetine (hydrochloride)` | `duloxetine( hydrochloride)` |

`name_match` 記錄輸入欄位、對應研究、台灣藥證、第 1 節雜湊及 `clinical_transfer=false`。例如 `duloxetine` 加 `desipramine` 查後者暴露，加 `paroxetine` 查前者暴露，原先的 CYP 路徑保留。加 `warfarin` 時不套用此規則。不得據此確認使用者的產品、規格或將鹽型換算成劑量。

## s58

2027-01-01。先[核對八席代表仿單](architecture/atc3/s58-labels.json)，再用第 7 節提及的藥名擴查試驗。未達標的 176 席可提前安排取文，不必等每席已有三位夥伴。這批七份可定位交互作用章節，其中六份有詞彙命中。R05C-3 章節待核，R05C-2 沒有命中已知詞，均不能推定安全。

```sh
d=docs/architecture/atc3
python scripts/atc3_label_leads.py "$d/progress-114-s57b.json" .cache/atc3/pklabels N06A-2 C01E-2 M03A-2 N04B-3 N07A-2 L01X-2 R05C-2 R05C-3
```

原件檔名按席次與排序後第幾份連結組合，例如 `N04B-3-1.raw` 和同名 `.json` 收件。核對網址、證號、收件時間、內容雜湊及第 1、3、7 節。英文詞兩側可緊接中文。詞表取自凍結圖譜及本批三個補充名稱，排除本身、既有及爭議夥伴。類別、受體、複方成分與同時用藥可能被命中，必須人工確認兩藥實際給藥、有無對照及方向。PDF 只記雜湊，錯誤頁及逾時另列。

[本批收件](architecture/atc3/s58-receipts.json)有 23 組查詢，依指定上限取頁，不宣稱窮盡。[四篇已有研究紀錄](architecture/atc3/s58-intake.json)，共 466 個不同 PMID。[出版核對](architecture/atc3/s58-status.json)隔離 32205204 和 36034961 兩篇撤稿。保留[九篇摘要與取文限制](architecture/atc3/s58-access.json)，未變動 283/459。

- 9849281 的等效線分析和 14693597 的序列給藥研究不能混算。16988209 與 22765768 的 ivabradine 鹽型及製劑仍待核。
- 7196243 為大鼠、22050700 為犬。1342582 使用固定比例眼藥水，不能外推至 BC23548100 口服錠。4066084 的支氣管及血清濃度比不能代替臨床療效。
- BC22882100 仿單列 digoxin、theophylline 和 domperidone，須分開評估藥動、姿勢症狀與泌乳素。1683559 的研究用藥代號未完整對上，不憑仿單提及計分。

## s60b

[固定 459 席](architecture/atc3/progress-114-s60b.json)有三位夥伴者從 283 增至 284（61.87%），有一位者從 299 增至 301。436 個名稱中 263 個達三位，另列高風險 10/10。圖譜共 1,161 對，[1,075 篇出版紀錄](architecture/atc3/s60b-status.json)在觀測版本未命中警示。三位夥伴且品項匹配者為 184 席，另按仿單逐對核對者中僅 36 席有至少三項排除來源差異的對照。皆不可當作產品可直接適用或可安全併用的保證。

[25 組檢索](architecture/atc3/s60-intake.json)有 367 個相異 PMID。[警訊清單](architecture/atc3/s60-status.json)隔離 17250745、30631289 兩篇撤稿和 42529512 公告。[取文紀錄](architecture/atc3/s60-access.json)保留未取得內容的結果。[原始資料對照](architecture/atc3/s60-protocols.json)列版本、頁次、檔案雜湊與待查事項。

- 查 `ropinirole` 與 `levodopa`，PMID 10030765 共 30 人，兩藥可分析人數分別 28 與 23。左多巴峰值摘要增加 16%，FDA Requip 仿單第 22 頁為 20%。未確認統計量，兩者並列。Carbidopa 只列背景治療。
- PMID 10190658 共 10 人，digoxin 峰值降低 25%，谷值比 0.99。保留與仿單穩態概述的差異。PMID 10424323 分開記錄靜脈 theophylline 探針及反向口服研究，摘要 AUC 單位待核。用 `python scripts/atc3_product_evidence.py lookup BC22882100` 可核對台灣品項和第 7 節「左多巴」。Domperidone 試驗 1683559 的代號後綴待核，ciprofloxacin 僅有仿單線索。
- 查 `escitalopram` 與 `ritonavir`，PMID 12809966 對照 FDA SCT PK 02 表 23。21 人納入、18 人完成，單次口服 20 mg 與 600 mg。Vz/F 的 P 值分別寫成小於 0.001 與 0.001。未將消旋品項或未核鹽型的 16120067 移入 N06A-2。

[待辦](architecture/atc3/triage-114-s60b.json)剩 175 席，23 席讀摘要、5 席取摘要、130 席核名稱與其他夥伴、17 席另尋來源。[跨批差異](architecture/atc3/reading-changes-s60b.json)新增九項，移出一項。未解項不靠模擬補證。

## s60-labels

先比對同一批 TFDA 收件與兩個圖譜版本，再決定要重抓哪些資料。[s57b 未達三位的 176 席](architecture/atc3/s59-labels.json)有 160 席附連結，取得 167 份相異檔案。[s60b 尚待查的 175 席](architecture/atc3/s60-labels.json)沿用其中 166 份，僅 N04B-3 移出，N06A-2 從差三位改為差兩位。這是研究進度差異，未重新觀測仿單改版。

- 按檔案計，第 7 節可篩詞 77 份，明載無資料 41 份，PDF 待核 35 份，章節待核 13 份。按席計，有 16 席無連結，28 席需核 PDF。同一席可有多份檔案。
- [逐席待辦](architecture/atc3/s60-label-queue.json)涵蓋 175 席。37 席有夥伴詞，共 247 組。和既有 22,871 個 PMID 比對後，18 席有 106 篇候選，共 152 個藥對與 PMID 組合，其中 12 席須核對研究用藥的名稱或鹽型。搜尋識別碼可回查原收件。排除出版警訊與 226 個版本衝突，兩者都保留在各自的稽核清單。
- 空的夥伴清單要求補查來源或人工讀原文。夥伴詞下空的 PMID 清單要求先核對檢索歷史。命中不表示實際合用，沒有命中也不能排除交互作用。不得以本清單計分。

從保有授權收件的開發環境重播。兩次仿單輸出可先與各自的凍結檔比對。每個輸入的版本與雜湊見輸出，原件不入庫。

```bash
d=docs/architecture/atc3
c=.cache/atc3
python scripts/atc3_label_leads.py "$d/progress-114-s57b.json" "$c/s59labels"
python scripts/atc3_label_leads.py "$d/progress-114-s60b.json" "$c/s59labels"
python scripts/atc3_label_queue.py "$d/s59-labels.json" "$d/s60-labels.json" \
  "$d/progress-114-s60b.json" "$d/sweep-114-s60b.json" "$d/s60b-status.json" \
  "$c" --extra "$d/s50index-receipts.json"
```

## s62b

[固定 459 席](architecture/atc3/progress-114-s62b.json)三夥伴涵蓋從 284 增至 287（62.53%），至少一位從 301 增至 304。436 個名稱有 266 個達三位，另列高風險 10/10。品項欄位匹配且有三位的 186 席，另按台灣仿單比對的 284 項中，排除 27 項來源差異後有 38 席達三項。剩餘 172 席與達標還差的 127 席須分開理解。

[15 組有效檢索](architecture/atc3/s62-intake.json)含 259 個 PMID。兩次檢索的鹽型詞出現警告，隔離原收件後另查。[五次取文](architecture/atc3/s62-access.json)三份權限提示、兩份無內容。原始研究依摘要及[監管文件](architecture/atc3/s62-protocols.json)逐臂核對。新入六篇、十一對，達 1,172 對。[圖譜 1,081 個 PMID](architecture/atc3/s62b-status.json)收件時未命中出版警訊。

用 `python scripts/atc3_product_evidence.py lookup-many AC32942100 BC26095208 AB47003221` 查[仿單對照](architecture/atc3/product-114-s62b-review.json)。結果均禁止推定臨床適用。

- **Bromocriptine mesylate** 的 erythromycin 組 AUC 增 268%，同篇 PMID 2357864 的 caffeine 組檢力不足，依凍結規則不計分。Metoclopramide 組 1814735 的 7.5 mg 單次量與 FDA 2.5 mg 錠另核。Octreotide 組 8045964 已見於 s11，僅依 Parlodel 引文 4 將該研究對應至鹽型，未複製藥對。保留生體可用率約增 40% 與 AUC 約增 38%。
- **Epirubicin HCl** 的 cimetidine 組 9543613 原藥 AUC 中位增幅 50%，95% CI 為 −18% 至 193%。FDA 報平均值。10561171 的 paclitaxel 和 docetaxel 兩組共用四人對照。先給 epirubicin 後給 taxane，代謝物改變但原藥未見顯著交互作用。FDA 另彙整雙向時序，保留原藥差異。限靜脈化療，膀胱內灌注另列。
- **Pasireotide diaspartate** 的 24461109 共 90 名健康男性。Metformin、nateglinide、vildagliptin、liraglutide 四組共用一組對照。摘要報告血糖升高效應減弱 13%、29%、45%、72%。FDA B2124 表 21 第七日 AUC 組間比依序為 0.98、0.90、0.85、0.71。保留不同估計方式，勿當作藥物濃度變化。台灣第 10 節有拼法及腸泌素敘述待核，未擴張第 11 節的三個命中。24788408 另測 verapamil，反向結果只供探索。

[待查 170 個名稱](architecture/atc3/triage-114-s62b.json)按席分為 23 席讀摘要、5 席取摘要、127 席查名稱和其他夥伴、17 席尋其他來源。跨批 23,081 個 PMID，保留 226 個版本衝突。[閱讀差異](architecture/atc3/reading-changes-s62b.json)新增 11 項。

與 `paclitaxel` 配對時，`epirubicin` 保留原來的 PMID 12123338（每組六人），`epirubicin hcl` 取得 PMID 10561171（共用四人對照）。查詢會提示另一個入口，兩篇數值分開。

## s63

[上批仿單清單](architecture/atc3/s60-label-queue.json)106 篇、152 組命中，三席完成後移出 25 篇。新增 2 篇，[現有 83 篇](architecture/atc3/s62-label-queue.json)共 120 組，對應 15 席。這是依仿單和摘要共同線索建立的子集。全部 172 席的缺口仍以[固定分母](architecture/atc3/triage-114-s62b.json)為準。

[32 篇摘要判讀](architecture/atc3/s63-abstracts.json)綁定原始題名、摘要雜湊、席次、名稱、夥伴及名稱匹配方式。移出的五篇判讀留在原清單。其餘 27 篇約佔當期 83 篇的 33%，14 篇保留排除原因，13 篇要追製劑、分層或研究方法。另有 56 篇待讀。十次取文有八份權限提示及兩份無內容。

- PMID 24057153 的 epinephrine 和 37836548 的 insulin 都是受試者體內測量的反應。兩者均未作為第二種給藥。
- PMID 34491372 的實際給藥是 deutetrabenazine。不能將代謝物暴露倍數套入 tetrabenazine。
- PMID 15673889 的慢性抗癲癇治療組未分開報告兩藥，不能同時算成兩個夥伴。2582838 與 3533455 分別評估心血管與呼吸道，保留不同結果。
- 版本或任一組藥對改變時，整篇重新審查。保留排除意指目前所查的組別缺少可採用的比較，不能推定無風險。

用原收件重播[差異和逐篇下一步](architecture/atc3/s63-followup.json)。先按上節仿單命令以 s62b 重建最新清單，前一份改用 s60-labels.json。

```bash
d=docs/architecture/atc3
python scripts/atc3_label_reading.py "$d/s60-label-queue.json" "$d/s62-label-queue.json" \
  "$d/s63-abstracts.json" .cache/atc3
```

優先三藥的離線回歸見 [test_atc3_priorities.py](../tests/test_atc3_priorities.py)。暫存該測例後以本機 pre-commit 重播共 20 次查詢，逐一核對原始 PMID、來源網址、正反向研究組與未解狀態。

| 凍結成分 | 已核對的三個夥伴及 PMID | 尚須留意 |
| --- | --- | --- |
| Imatinib mesylate | Acetaminophen 21219400、ketoconazole 15138710、rifampin 14605865 | Simvastatin 14612892 有未解差異，排除計分 |
| Tamsulosin HCl | Finasteride 25465944、mirabegron 24755125、paroxetine 21496064 | 劑型與給藥條件，兩方向暴露分列 |
| Oxytocin | Calcium chloride 25935422、dexmedetomidine 35524415、phenylephrine 19741494 | 引產與產後情境、途徑及速率不可互換 |

## s64

2027-01-01。以 s62b 的 287/459 為準，還需 127 席。[172 席](architecture/atc3/s64-focus.json)中有 8、9、155 席各差一、二、三個已核實夥伴。[別名線索](architecture/atc3/s64-variants.json)增加 19 席有候選，包含未指明鹽型的名稱。每個名稱按夥伴詞合併 PMID，排除已計、待決、自身、非計分詞、出版警示與摘要版本衝突。相同成分若代表兩席仍各佔一席。

| 假設所有剩餘詞都成立 | 詞數夠的席 | 仍差一詞 | 差二詞 | 差三詞 | 要達 414 至少需擴查幾席 | 這些席合計最少缺幾詞 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 原名 | 52 | 4 | 11 | 105 | 75 | 206 |
| 加入待核別名 | 69 | 5 | 10 | 88 | 58 | 154 |

[逐名清單](architecture/atc3/s64-gaps.json)將各席缺詞數由小到大排列，取前 127 席加總。154 是這份候選表的樂觀估計，按席次計算。不同詞可能是同一分子，單篇可含多個藥對，未收錄的夥伴也可能出現在已讀研究。不可據此推算所需論文數或替臨床證據加分。

重播缺詞表只需庫內檔案。原始摘要與仿單可在保有本機收件時另行核對。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_partner_gap.py "$d/progress-114-s62b.json" "$d/sweep-114-s62b.json" \
  "$d/s62b-status.json" "$d/s64-focus.json" "$d/s64-variants.json"
```

[八席 18 篇重查](architecture/atc3/s64-rechecks.json)逐篇保留搜尋、摘要雜湊與下一步。以 [25345953](https://pubmed.ncbi.nlm.nih.gov/25345953/) 為例，insulin aspart 兩組分別加 vildagliptin 或 acarbose，未辨明調量前不能拆成兩個獨立交互作用。[7017122](https://pubmed.ncbi.nlm.nih.gov/7017122/) 有口服合用對照，但未核實 neomycin 鹽型。兩者皆不加分。

[8721280](https://pubmed.ncbi.nlm.nih.gov/8721280/) 六名患者合用 carbamazepine 四週後 trazodone 及 m-CPP 濃度餘 24% 和 40%，與美國兩份標示的減幅相符。論文下限 150 mg/day，標示為 100 mg/day。台灣代表仿單第七節未見該藥對，日本兩版仿單可支持機制線索，未指認試驗用藥。兩份訪談資料回傳 503，兩次全文查詢（8721280 與 25345953）均未取得內容。保留劑量差異，待查研究製劑，不以計算補證。

## s65

2027-01-01。對 s64 中連待核別名都沒有夥伴詞的 88 席，取原先兩輪 PubMed 收件的題名或摘要檢索詞，另查單一括號限定詞與 D-penicillamine 的詞序。排除不具辨識力的大類詞、同根名稱互配、摘要版本衝突及出版警示。45 席可再查，[22 席找回 208 個 PMID](architecture/atc3/s65-terms.json)，66 席仍無候選。全程重用原收件，維持 287/459。

按席次和 PMID 分派閱讀工作。83 筆有摘要且檢索詞符合單一登記成分的文字（只處理單字括號及 as），優先檢查研究組別。140 筆先核名稱，12 筆追摘要。跨席重疊，三項不能相加當作論文數。即使詞形一致，仍可能只出現在對照組。[19439881](https://pubmed.ncbi.nlm.nih.gov/19439881/) 的兩種合劑使用頻率不同，[22395582](https://pubmed.ncbi.nlm.nih.gov/22395582/) 的題名簡稱仍需核對摘要中的製劑。單看加藥後療效不能推論協同作用。

[兩席優先核對](architecture/atc3/s65-strength.json)引用[健保主檔](architecture/atc3/volume-114.json)、[TFDA 成分表 43](architecture/atc3/identity-114.json)及[仿單第 1 節](architecture/atc3/s62-labels.json)。不自動換算當量或套用到個別產品。

| 代表藥品 | 查核結果 | 停止與下一步 |
| --- | --- | --- |
| [AC37622323](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第037622號) 外用凝膠 | 每克 clindamycin phosphate 在成分表列 12 mg，電子仿單 1.1 列 120 mg，另列相當於 clindamycin base 10 mg。健保成分欄列 10 mg/g。 | 磷酸酯數值互異。核對同證號原核准版、外盒與更正公告，未確認前不改小數點。 |
| [AC19616321](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第019616號) 軟膏 | 四筆處方標示各列 0.5 mg/g。仿單按 betamethasone 當量標示。 | 不加總各列或當作 dipropionate 質量。續核試驗基劑、部位、給藥期間。 |

以原始收件重播。缺檔或版本改變時停止，不更新凍結基線。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_term_recovery.py "$d/progress-114-s62b.json" "$d/sweep-114-s62b.json" \
  "$d/s62b-status.json" "$d/s64-focus.json" "$d/s64-variants.json" "$d/s64-gaps.json" \
  .cache/atc3 --extra "$d/s50index-receipts.json"
```

## s66

2027-01-01。依 [s65 的 83 篇](#s65)逐篇初篩，記錄[各組的 PMID、判斷理由和下一步](architecture/atc3/s66-arms.json)。57 篇分開保留，含合劑次群分析、共同第三藥與不同劑型。22 篇追查方法，4 篇進入終點核對。篩選本身不增加涵蓋率。

[補查收件](architecture/atc3/s66-receipts.json)共 16 組、255 篇，部分僅擷取首頁。[另一次查詢](architecture/atc3/s66-intake.json)有未辨認詞，保留原警示和改查紀錄。[出版狀態](architecture/atc3/s66-status.json)未見警示。[全文請求](architecture/atc3/s66-access.json)有六份存取提示和兩份空回應，均未取得正文。以原始收件重播以下比對。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_arm_review.py "$d/s65-terms.json" "$d/s66-arms.json" \
  "$d/s66-receipts.json" "$d/s66-status.json" .cache/atc3
```

[重播結果](architecture/atc3/s66-replay.json)有 56 篇重現相同題名及摘要，包含全部四篇終點候選。另 27 篇未在這批結果中，仍保留原紀錄。遇到版本變更重新審查，出版警示或同批版本衝突先隔離。不得單憑 PMID 沿用判讀。

[21284283](https://pubmed.ncbi.nlm.nih.gov/21284283/) 題名與方法段的 clindamycin phosphate 濃度為 1.2% 與 7.2%，另有 tretinoin 背景。[19706084](https://pubmed.ncbi.nlm.nih.gov/19706084/) 的 tretinoin 題名 0.25% 與內文 0.025% 也須核對。這兩項差異與台灣電子仿單的含量衝突各自追查，不用其中一方訂正另一方。

## s66b

2027-01-01。[固定名單](architecture/atc3/progress-114-s66b.json)至少三位夥伴由 287 增至 **288/459（62.75%）**，距 414 差 126。至少一位從 304 增至 306，達三位的不同名稱從 266 增至 267/436，登記欄位一致且達標維持 186 席。另有高風險 10/10。[未滿三位的 171 席](architecture/atc3/triage-114-s66b.json)有 23 席可讀摘要、5 席先取摘要、126 席檢查名稱與夥伴、17 席找其他來源。

[圖譜差異](architecture/audits/ddi-20270101-s66b.json)新增兩個藥對、四篇原始研究，合計 1174 對。[出版檢查](architecture/atc3/s66b-status.json)涵蓋 1085/1085 篇。[跨批收件](architecture/atc3/sweep-114-s66b.json)共 2759 組查詢、23221 個 PMID，226 筆版本衝突繼續隔離。[產品審查](architecture/atc3/product-114-s66b-review.json)累計 288 席、231 份仿單，284 項對照仍有 27 項來源差異。

| 健保登記與夥伴 | 可核對的原始研究 | 停止條件 |
| --- | --- | --- |
| D10A-1 clindamycin (phosphate) 與 adapalene | [17921613](https://pubmed.ncbi.nlm.nih.gov/17921613/) 沿用 s44b 人體皮膚前處置研究 | 19% 不當作增幅或全身吸收率 |
| 與 tretinoin | [9883434](https://pubmed.ncbi.nlm.nih.gov/9883434/) 合劑 72 人、單方 73 人，合劑組灼熱感較少。[6219964](https://pubmed.ncbi.nlm.nih.gov/6219964/) 64 人，合用較單用 clindamycin 刺激，較單用 tretinoin 主訴少 | 比較組與終點不同，不能推論整體安全。未檢出不代表零吸收 |
| 與 benzoyl peroxide | [12182256](https://pubmed.ncbi.nlm.nih.gov/12182256/) 79 人隨機分組，70 人納入意向分析。16 週合用組耐藥菌數較低 | 菌數與耐藥發生率分開。逾 1600% 是單藥組相較基線的增幅 |
| D07A-2 betamethasone (dipropionate) 與 calcipotriol | [12444337](https://pubmed.ncbi.nlm.nih.gov/12444337/) 1603 人，四週軟膏局部反應率合劑 6.0%、類固醇 4.9%、calcipotriol 11.4%、基劑 13.6% | 不能套用 PASI 檢定。[27306589](https://pubmed.ncbi.nlm.nih.gov/27306589/) 為泡沫褪色終點。同一夥伴只計一次 |

用 `query_pharmacy` 查 `{"intent":"interaction","query":"clindamycin (phosphate)","context":{"partner":"benzoyl peroxide"}}`。看 `strength_conflicts` 的台灣代表品項與兩份官方來源。[含量衝突](#s65)未解，保留部分結果，禁止換算。用 `python scripts/atc3_product_evidence.py lookup AC37622323` 追查皮膚途徑。第七節沒有可比對內容。達標限研究名稱層級，不表示個別產品可併用或互換。

## s67

### AC37622323 的含量差異能用包裝圖檔釐清嗎？

[同證號 18 份文件](architecture/atc3/s67-history.json)提供了差異的位置。兩個電子頁的 1.1 節都列每克 clindamycin phosphate 120 mg，兩頁成分表「含量描述」卻是 12.000000 MG，「含量」欄為空。另列的 10 mg 是 clindamycin 當量。

| 廠商上傳檔案 | 每克磷酸酯 | 可重播位置 |
| --- | ---: | --- |
| [檔名民國 104 年](https://mcp.fda.gov.tw/insert/pdfcasefile/i_1c58d2df-79f1-46d2-8304-3b177a3f01eb) | 120 mg | 第 1 頁 DP236A01IN |
| [檔名 2020 年](https://mcp.fda.gov.tw/insert/pdfcasefile/i_e98898d4-8bd0-463a-a082-30982fa121f0) | 12.0 mg | 第 1 頁 DP236A01IN02 |
| 14 份包裝，含 [6 g](https://mcp.fda.gov.tw/insert/lablefiles/0a5424c4-efc1-47be-abc8-5f887f57b0f5_3?c=2) | 12.0 mg | 6 g 第 1 頁 DP236A06AT00 |

查上節藥對可從 `strength_conflicts[0].history` 取得三個稿號，從 `sources` 回查檔案、雜湊與觀測時間。各檔名和上傳時間不能證明核定生效日期。須追主管機關核定本、版次與更正公告，不能據此推定配方異動、逕改小數點或換算劑量。維持 288/459。

附檔依凍結電子頁連結順序存於本機 `.cache/atc3/s67history/{0..17}.raw`，同序號 JSON 保存取得紀錄。核對 TFDA 39 外盒清單、[逐頁判讀](architecture/atc3/s67-pages.json)及原檔 SHA-256。兩份 2 lb 圖檔的文字辨識漏掉小數點，放大原頁可讀 12.0，保留遭排除的讀值。缺檔、換版或表格欄位改變時停止套用舊記錄。離線重建時將輸出另存新檔。

```sh
uv run python scripts/atc3_strength_history.py .cache/atc3 .cache/p11/raw
```

## s68b

### 重查既有 PMID，保留每次檢索的脈絡

[固定 459 席](architecture/atc3/progress-114-s68b.json)中有三位直接研究夥伴的席次從 288 增至 **289（62.96%）**，距 414 差 125。至少一位仍為 306 席。達標名稱 268/436，登記欄位一致且達標 187 席。另有高風險 10/10。[待查 170 席](architecture/atc3/triage-114-s68b.json)中 23 席讀摘要、5 席取摘要、125 席查名稱與其他夥伴、17 席找其他來源。442/459 席的檢索有線索，不能把已查過當作證據完整。

[新收 12 組](architecture/atc3/s68-intake.json)，266 筆命中去重為 257 篇。[跨批重查](architecture/atc3/s68-recheck.json)列出 98 篇新文獻和 159 篇舊命中。先讀有對照與終點字詞的 83 篇，66 篇先查物種，5 篇缺摘要，102 篇另閱。30120865 在本批只有一個版本，合併舊批有兩版，仍隔離。字詞只用來分流。每篇保留前後檢索代碼，即使達標後退出[待讀差異](architecture/atc3/reading-changes-s68b.json)仍可追查。

[圖譜增量](architecture/audits/ddi-20270101-s68b.json)一對一篇，合計 1175 對、[1086/1086 篇有收件](architecture/atc3/s68b-status.json)。跨批 2771 組、23319 篇，226 項版本差異仍保留。從凍結收件索引取歷史搜尋代碼，只載入新批原始頁面。以相同原始暫存重播時執行

```sh
d=docs/architecture/atc3
uv run python scripts/atc3_recheck_delta.py "$d/sweep-114-s66b.json" "$d/sweep-114-s68b.json" "$d/s68b-status.json" .cache/atc3
```

### Insulin glargine 的第三位研究夥伴

用 `query_pharmacy` 查 `{"intent":"interaction","query":"insulin glargine","context":{"partner":"mk-0941"}}`。原檢索 s32-glargine-adj 和新檢索 s68-gl-acute 都找到 [21994424](https://pubmed.ncbi.nlm.nih.gov/21994424/)。雙盲試驗隨機分派 587 名第二型糖尿病患者，在穩定 glargine 背景加試驗性 glucokinase 活化劑 MK-0941 或安慰劑。部分劑量組低血糖較多。第 14 週降糖效果未持續至第 30 週。無單用 MK-0941 組，不能判定協同或藥動機制。

[原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC3220852/)方法與安全性結果的[核對紀錄](architecture/atc3/s68-access.json)另記 62% 合用 metformin。排除救援調藥後資料，14 週整體低血糖發生率在 20 及 40 mg 組高於安慰劑（P ≤ 0.01）。另計低血糖且同時血糖 ≤50 mg/dL 的受試者比例，安慰劑、10、20、30、40 mg 依序為 8%、15%、16%、15%、14%。不得沿用整體檢定。圖譜採摘要可重播的結論。

[KC01011272](architecture/atc3/product-114-s68b-review.json) 第 3 節僅皮下注射，靜脈給藥為警語。第 7、11 節未命中三位研究夥伴。21994424 記載夜間注射，未確認相同途徑、濃度或品牌。累計 289 席產品核對、232 份仿單、284 項對照，仍有 27 項來源差異。不可由此推定混合注射或產品可互換。

- [38906614](https://pubmed.ncbi.nlm.nih.gov/38906614/) 的主比較同時更動 pramlintide 與餐食計算方法。追查同為簡化餐食的兩組與胰島素調量。
- [6388585](https://pubmed.ncbi.nlm.nih.gov/6388585/) 未取得正文，需分組局部事件。摘要所述合劑療效不能代替風險比較。
- [641749](https://pubmed.ncbi.nlm.nih.gov/641749/) 的 griseofulvin 變化依大鼠試驗製劑而異。[10599028](https://pubmed.ncbi.nlm.nih.gov/10599028/) 的單次與重複處理可能有不同方向，含大鼠肝微粒體資料。另找人體直接研究。

## s69

### 口服 fusidic acid 與 rifampicin 的結果為何不同？

[逐項紀錄](architecture/atc3/s69-endpoints.json)保留三種不同的比較方式。結果仍未解，未新增計分藥對。D06A-1 的 AC49339321 是乳膏，台灣第 7 節缺資訊，不從口服研究推論。

| 研究 | 比較基準 | 發現與限制 |
| --- | --- | --- |
| [27682068](https://pubmed.ncbi.nlm.nih.gov/27682068/) | 口服合用組藥動子集 6 人，第六週對預期值 | Fusidic acid 暴露低 40–45%。未取得原始 PK 表，缺隨機單藥藥動對照，追預期值來源。 |
| [27813241](https://pubmed.ncbi.nlm.nih.gov/27813241/) | 回溯 62 人，rifampicin 300 mg 每日三次，有無合用 fusidic acid | 模型中 rifampicin 表觀清除率分別為 5.1 和 13.7。摘要單位有歧義，待核原表。取文工具回傳可取得旗標，實際正文只有存取限制通知。 |
| [42708226](https://pmc.ncbi.nlm.nih.gov/articles/PMC13550937/) | 10 人隨機分先後，4 人先用 fusidic acid，6 人先用 rifampicin。首日另有靜脈 β-內醯胺，24 小時後停靜脈並加入第二藥。口服分別為 500 mg 每日三次、300 mg 每日兩次 | 相對第一天，模型估計 fusidic acid 穩態 AUCτ 比 1.76（95% CI 0.049–34.918）。自我抑制可能抵銷誘導。Rifampicin 清除率未見顯著改變，25-desacetyl rifampicin 清除率降低。模型假設原藥全數轉為此代謝物。 |

首藥次序、劑量頻率、合用背景、模型與分析物均影響解讀。十人試驗的 96、101、96 是三種分析物的採樣數，不能當作人數。不能推定合用安全。臨床條件與原始表仍有缺口，本輪未用模型補值。

[兩份完整文字收件](architecture/atc3/s69-artifacts.json)以 PubMed Search MCP 的 read_session 從截短的預覽取回。另含 [21994424](#s68b) 的研究方法與低血糖結果。僅保存雜湊、行號及結構化讀值，無新增論文計數。以下示範從已有本機收件選取新批，或按凍結清單重播。

```sh
c=.cache/atc3/review
d=docs/architecture/atc3
uv run python scripts/atc3_artifacts.py "$c" "$d/sweep-114-s68b.json" --preview s68-full-21994424.json --preview s69-full-42708226.json
uv run python scripts/atc3_artifacts.py "$c" "$d/sweep-114-s68b.json" --existing "$d/s69-artifacts.json"
```

## s70

### 七個缺一位研究夥伴的成分

[35 組查詢](architecture/atc3/s70-intake.json)有三組回傳頁不完整、一組片語警告。保留失敗頁與縮小範圍的後續查詢，不能將其視為完整替代。31 組可用，392 筆命中合併成 354 個 PMID，193 篇曾命中。[22 篇核對與十筆取文](architecture/atc3/s70-review.json)中，六筆僅有限制通知，兩筆無正文，兩筆有內容。289/459 不變。

| 成分 | 核對與停止條件 |
| --- | --- |
| Insulin aspart | [35845580](https://pubmed.ncbi.nlm.nih.gov/35845580/) 已撤稿，[37387906](https://pubmed.ncbi.nlm.nih.gov/37387906/) 為獨立公告。兩者禁止收錄。另查丹麥試驗的調量背景。 |
| Risdiplam | [40818473](https://pubmed.ncbi.nlm.nih.gov/40818473/) 與 [NCT05156320](https://clinicaltrials.gov/study/NCT05156320) 均為 188 人。允許 nusinersen 或 risdiplam，後者篩檢前至少六個月。未見依背景藥拆分的效果，不能將主要年齡群 156 人整組歸給 risdiplam。 |
| Neomycin sulfate | 18606053 是在兩種抗生素背景加類固醇，7017122 仍缺鹽型。 |
| Trazodone hydrochloride | 9766695 未證實與 imipramine 同時給藥。17484772 需核實鹽型。 |
| Clotrimazole | 23307542 的 nystatin 是另一組，2960577 同時改變多藥。 |
| Griseofulvin | 16946514 與 6726615 均不能證明人體合用效應。 |
| Noscapine | 20668444 的 glucosamine 分期給藥，16109080 只有 ACEI 類別。 |

### 包裝前重播

[收件核對](architecture/atc3/s70-preflight.json)以 PMID 篩出 196/2771 份舊頁，檢查其雜湊、版本及[出版狀態](architecture/atc3/s70-status.json)。原文和公告各自有撤稿標記。同題名比對只提示人工核對。範圍限本批、相同 PMID 的舊頁與歷史警示，無法保證發現其他題名或未收錄的更正。

```sh
c=.cache/atc3
d=docs/architecture/atc3
uv run python scripts/atc3_preflight.py "$c" "$d/sweep-114-s68b.json" "$d/s68b-status.json" "$d/s70-receipts.json"
```

在 `scripts/ddi_update.py pack` 加上 `--preflight docs/architecture/atc3/s70-preflight.json` 會先重播對照。來源變更、缺摘要、查詢不符及隔離項目都停止產出。未隔離的項目仍需人工核對物種、比較組、終點及劑型。

## s70b

### 同一個試驗，兩組加藥比較，共用一組對照

用 `query_pharmacy` 查 `{"query":"insulin aspart","intent":"interaction","context":{"partner":"metformin"}}`。將夥伴換成 `rosiglitazone` 或反向查詢，均回傳 `partial`、`add_on_only` 與 `joint_response`，沒有指定受影響藥物。

[丹麥糖尿病研究 20929990](https://pmc.ncbi.nlm.nih.gov/articles/PMC3005476/) 隨機分派 371 人，意向分析 369 人，依計畫分析 251 人。八組中僅列下列三組。表一有兩欄小計，表二沒有，因此按欄名核對，保留表中報告值。

| 餐前 insulin aspart 組別 | 表一基線人數 | 表二兩年時胰島素劑量，平均 ± 標準差（IU） | 表二曾有低血糖人數（%） |
| --- | ---: | ---: | ---: |
| 共用安慰劑 | 48 | 89.6 ± 58.9 | 43（91%） |
| 加 metformin | 45 | 61.2 ± 38.6 | 36（82%） |
| 加 rosiglitazone | 47 | 53.6 ± 41.3 | 39（85%） |

劑量依餐後血糖調整。表二百分比與表一基線人數不能直接互算，需核對安全性分析分母。主效應合併了其他組，沒有這兩項單獨比較的檢定。不可推論固定劑量的交互作用、協同、安全性或調藥方向。KC00823266 仍只有兩個直接研究夥伴。

[新批](architecture/audits/ddi-20270101-s70b.json)透過收錄前檢查加入兩對及一篇原始研究，共 1177 對、[1087/1087 篇有收件](architecture/atc3/s70b-status.json)。[直接研究](architecture/atc3/progress-114-s70b.json)仍為至少一位 306 席、至少三位 **289/459（62.96%）**，距離 414 差 125。登記欄位一致且達標 187 席，額外高風險 10/10。[台灣產品增量為空](architecture/atc3/product-114-s70b.json)。[170 席待辦](architecture/atc3/triage-114-s70b.json)仍保留。[跨批](architecture/atc3/sweep-114-s70b.json)共 2802 組、23480 篇，226 個版本衝突。[新增 17 個閱讀線索](architecture/atc3/reading-changes-s70b.json)需再核對。

## s71

[逐一閱讀](architecture/atc3/s71-reading-review.json) s70b 新增的 17 個方向，合併為 14 篇核讀。PMID 37898509 和 38705943 各保留兩個方向，經濟分析與間接比較都不能證明同時給藥。[追加全文紀錄](architecture/atc3/s71-access.json)中，3074152 無摘要且未取得全文，題名不足以確認合用。35111536 的治療組同時改變胰島素與搭配藥，不能單獨歸因。沒有新增達標席次，仍為 289/459。

[PMID 34104249](https://pmc.ncbi.nlm.nih.gov/articles/PMC8169144/) 的終點為滿意度 VAS。各診斷內以陰道 chlorhexidine 為參照，[原表與敘述逐欄對照](architecture/atc3/s71-conflicts.json)如下。

|診斷|比較組|參照組均值|比較組均值及未解問題|
|---|---|---|---|
|外陰陰道念珠菌感染|clotrimazole|9.06|8.29。摘要與結果寫未顯著卻列 P=0.027，方法門檻為 0.05，表二列 P>0.05|
|細菌性陰道病|口服 metronidazole|8.91|摘要與表二為 8.72，正文為 8.27|
|非特異性陰道炎|metronidazole 合用 clotrimazole|8.83|9.17。正文列 P=0.401|

不可將前兩列當作第三列的單藥對照。待核勘誤、原表與乳膏或凝膠用詞，保留衝突，不由滿意度推論療效或交互作用。保有原始收件的工作區可重播閱讀佇列，缺原文則維持待查。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_reading_batch.py "$d/sweep-114-s68b.json" "$d/sweep-114-s70b.json" "$d/reading-changes-s70b.json" .cache/atc3 --review "$d/s71-reading-review.json"
```

## s72

在共用查詢以 `await PharmacyHarness().query("pitolisant hydrochloride", intent="interaction", context={"partner":"midazolam"})` 取得回應，檢視 `data["provider_results"]["ddi-evidence"]["trial_reviews"]`。反查仍以 `affected` 指明測量對象。單查藥名可分頁。鹽型不可省略。

來源是 [FDA NDA 211150 Orig 1](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2019/211150Orig1s000ClinPharmR.pdf)，Reference ID 4465684，依 PDF 頁序定位。[給藥組與方向](../src/pharmacy_mcp/data/ddi_regulatory_20270101_wakix.json)保存 2019 年首件核准、審查目錄及報告雜湊，與 2020 年另一核准案分開。美國試驗不能指認台灣產品。

|試驗及 PDF 頁碼|觀察與限制|
|---|---|
|P11-03 III，24、67、69|paroxetine 合用時 pitolisant 峰值和 AUC 分別為單用的 1.5、2.2 倍。母藥 AUC 至無窮的算術均值 396、802 ng·h/mL 不用來回推審查摘要的估計值。|
|P11-10，25、75、77|以 `rifampin` 查詢，原表也寫 rifampicin。pitolisant 峰值下降 39%，AUC 下降 48%。|
|P11-03 II，26、94、96|合用 itraconazole，母藥峰值平均 23.20 變 21.79 ng/mL，AUC 至無窮平均 289 變 329 ng·h/mL，未據此推定等效。|
|P15-15，29、79–80、85–86|midazolam 第 13 日對第 1 日 AUC 至無窮比值 0.8330，90% CI 0.7412–0.9362。表九兩日各 19 人，試驗完成 18 人。另有 bupropion 第 15 日對第 3 日，未核配對分母。摘要列 pitolisant 17.8 mg 七天，給藥表列 40 mg 第 7–18 日，兩筆均停止劑量推論。|
|P14-07 I、II，27–29|sodium oxybate 與 modafinil 各有兩個測量方向，不能累加人數。前者正文列 40 mg 鹽重，圖 10 列 20 mg，待查原始給藥紀錄。|

[PubMed 再查](architecture/atc3/s72-literature.json)沿用 s57 五篇的收件。另以藥名、試驗編號和研究設計補查，兩個編號有查詢警告，保存原收件後縮小範圍。三次有效查詢的六篇仍無法核實期刊對應。回傳 `partial`、`regulatory_only`、`pmid=null`，禁止以未見影響推定安全。原始論文涵蓋率維持 289/459。重播時以 PHARMACY_ATC3_CAPTURE_DIR 指向保有 s57 原件及 hits 的工作區，暫存 DDI 測例會比對檔案和收件。表格由 agent 逐欄讀取，雜湊只能驗證原件一致。

## s73

[歷史搜尋選單](architecture/atc3/s73-selection.json)只列 `reuse_searches`。從既有凍結收件取回搜尋內容，拒收未知、空白及重複編號。遇到相同 PMID 時回查重疊頁面，沿用撤稿與版本隔離。新搜尋仍走原流程，不能把舊編號複製成新收件。這次五個編號涵蓋 79 個 PMID，實際讀取 2,802 頁中的 25 頁，包括原來五頁。[預檢](architecture/atc3/s73-preflight.json)不表示已審完 79 篇。使用本機原件重播，再將同一預檢檔傳給 `ddi_update.py pack --preflight`。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-s70b.json" "$d/s70b-status.json" "$d/s73-selection.json"
```

### Ivabradine 的產品與試驗限制

[C01E-2 核對紀錄](architecture/atc3/s73-ivabradine.json)保留三地文件與三次擴展取文結果。[台灣第 1、7 節](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第026097號)列 5 mg 對應 5.390 mg 鹽酸鹽。[EMA 科學審查](https://www.ema.europa.eu/en/documents/scientific-discussion/procoralan-epar-scientific-discussion_en.pdf)第 5 頁說明研發期間使用多種配方。三篇研究都還缺試驗製劑證明，不能從成分或相似結果補推鹽型。

[美國審查 PDF](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2015/206143Orig1s000ClinPharmR.pdf)第 30–33 頁與核准函申請號一致，目錄回傳 404。Ketoconazole 合用時母藥 AUC 至無窮為 7.7 倍，峰值 3.6 倍。不可移用到 josamycin。Diltiazem 的母藥峰值比為 2.5，EMA 第 18 頁合述兩種中度抑制劑的健康組範圍為 1.9–2.4，另列病人組約三倍。保留族群、點估計與範圍差異，未確認相同試驗或同一分析集。台灣仿單對四種抑制劑均列禁止併用，不能用研究均值自行推算劑量。

## s73b

沿用 s73 預檢的公開研究收件。[新藥對](../src/pharmacy_mcp/data/ddi_batches/20270101-s73a.json)及[另一給藥順序](../src/pharmacy_mcp/data/ddi_batches/20270101-s73b.json)共六篇、九對、十筆觀察。於共用查詢指定 `intent="interaction"`，以第一欄的藥名和夥伴查詢。每對可反查。這些原始研究支持成分層觀察，還不能確認 C01E-2 或 M03A-2 的鹽型。

|成分與夥伴|原始研究|可核對的差異與限制|
|---|---|---|
|ivabradine 與 omeprazole、lansoprazole|[16988209](https://pubmed.ncbi.nlm.nih.gov/16988209/)|交叉試驗共用單藥參照，未見顯著差異。保留 AUC 原數字，不修補摘要單位。|
|ivabradine 與 carbamazepine、phenytoin|[21366652](https://pubmed.ncbi.nlm.nih.gov/21366652/)、[22765768](https://pubmed.ncbi.nlm.nih.gov/22765768/)|前處理分別為 15、5 日。AUC 至無窮分別從 52.49 降至 10.33、62.3 降至 19.2 ng·h/mL。|
|cisatracurium 與 atracurium、mivacurium、vecuronium、rocuronium|[9849281](https://pubmed.ncbi.nlm.nih.gov/9849281/)|180 人為整體研究人數。等效線分析對第一種為相加，其餘三種為協同。以 `joint_response` 表示共同效應，`isobole` 記錄判讀。單藥 ED50 與 ED95 不可當作合用劑量。|
|cisatracurium 與 rocuronium|[14693597](https://pubmed.ncbi.nlm.nih.gov/14693597/)|另一試驗 60 人，先用 rocuronium，再用 cisatracurium。前兩次維持阻斷時間延長，分列為 `different_regimen`。|
|cisatracurium 與 magnesium sulfate|[22778886 原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC3384788/)|Results 第 1–3 段列 48 人，起效中位數 101.5 對 150 秒。摘要列 0.15 mg/kg，方法段列 1.5 mg/kg。兩者差十倍，依未解訊號停止劑量推論。|

[前後差異](architecture/audits/ddi-20270101-s73b.json)與[後續查核](architecture/audits/ddi-20270101-actions-s73b.json)保留劑量衝突。[出版狀態](architecture/atc3/s73b-status.json)涵蓋 1,093 篇。未增加搜尋或[新閱讀方向](architecture/atc3/reading-changes-s73b.json)。[原分母](architecture/atc3/progress-114-s73b.json)仍有 306 席至少一個直接夥伴，289 席至少三個，高風險清單另計 10/10。[170 席仍待補](architecture/atc3/triage-114-s73b.json)。

## s74

以胰島素的合用藥和試驗設計反查，避免漏掉只在方法段列出製劑的研究。原先含 `pmc[sb]` 的查詢沒有可驗證的回傳頁，保留診斷，移除該條件後再按 PMCID 篩選。[七份收件](architecture/atc3/s74-receipts.json)共 256 個不同 PMID，其中 15 個已有紀錄。兩次搜尋各只取前 60 筆。從中選出 12 篇查製劑，沒有把 256 篇視為已讀全文。

[方法段與表格分開定位](architecture/atc3/s74-xml.json)。先重播[歷史版本及撤稿檢查](architecture/atc3/s74-preflight.json)，再以 PMID、PMCID 綁定本機 JATS XML。只輸出詞表命中、位置與原件雜湊。位置以 body 下的表格和一級章節各自從 1 開始編號，段落序號依該章節內所有 p 元素排列。表格中的段落不重複算入正文。標題未歸類的章節列為 other。未命中可能因拼寫、圖檔或未收錄詞彙，不能斷言原文沒提到藥名。

- [PMID 40629004](https://pmc.ncbi.nlm.nih.gov/articles/PMC12423202/) 表一列 NovoRapid 5 人、Fiasp 7 人、Humalog 1 人。表二無各製劑獨立比較。不可將 13 人整體結果歸給 insulin aspart。
- [PMID 32704555](https://pmc.ncbi.nlm.nih.gov/articles/PMC7375047/) 方法段列 Actrapid 用於鉗夾試驗，其他期間沿用日常胰島素。不能把兩個時段視為同一製劑。
- 四份 XML 未命中指定名稱，另六篇未取得可核對的正文。[逐篇原因與後續](architecture/atc3/s74-review.json)保留限制通知、暫時性錯誤與待核分層。A10A-2 維持兩個直接夥伴，總計 289/459。

保有原收件及原始 XML 的工作區可執行下列指令。換批時另存新計畫和輸出，勿覆寫既有檔案。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_xml_terms.py .cache/atc3 "$d/s74-preflight.json" "$d/s74-xml-plan.json"
```

## s75b

[固定分母](architecture/atc3/progress-114-s75b.json)達三個直接夥伴從凍結基線 10 席、上批 289 席增至 **290/459（63.18%）**。距 414 差 124。至少一個夥伴仍為 306 席，登錄欄位相符且達三位者由 187 增至 188。額外高風險 10/10 另計。[169 席待查](architecture/atc3/triage-114-s75b.json)，涉及 167 個名稱。

### 從方法段回到原始試驗

透過 PubMed Search SDK 的 Europe PMC 來源，用 METHODS 查成分或品牌，TITLE_ABS 限制研究問題。2027-01-01 [三份公開全文檢索與精確查詢式](architecture/atc3/s75-methods.json)分別回傳 4、36、22 筆。這次只對原始的 62 筆線索做識別碼比對，未通讀全部原文。對照已有收件，6 筆有 PMID 及 PMCID 可進入版本檢查，56 筆須先查 PubMed。未匹配不代表無研究。若頁面不完整或識別碼重複則停止，跨來源 PMCID 不一致須隔離。另取 PMID 30582774 並重試 40828947 時達到來源重試上限，待重取方法與分層結果。

[原始研究 34338413](https://pmc.ncbi.nlm.nih.gov/articles/PMC9292159/) 已在 s74-all-sglt 收件，先前選讀的 12 篇未含此篇。Study procedure 第 3 段明列靜脈 insulin aspart 60 mU/m²/min。第一型糖尿病且低血糖察覺受損者交叉接受 dapagliflozin 或安慰劑各八週，洗脫兩週。Results 首段說明 15 人完成研究，其中 14 人完成成對鉗夾。Hypoglycaemic glucose clamps 第 1、2 段報告下列結果，誤差為平均值標準誤。

| 終點 | Dapagliflozin | 安慰劑 | P |
|---|---:|---:|---:|
| 症狀評分較正常血糖期變化，主要終點 | 8.0 ± 3.4 | 5.2 ± 1.6 | 0.31 |
| 正常血糖期葡萄糖輸注率 mg/kg/min | 3.0 ± 0.4 | 3.6 ± 0.4 | 0.14 |
| 低血糖期葡萄糖輸注率 mg/kg/min | 3.2 ± 0.3 | 4.1 ± 0.4 | 0.022 |

鉗夾前血糖與最低點有差異，胰島素濃度相近，反調節荷爾蒙反應未見顯著差異。只記錄固定胰島素刺激下的生理反應。不能由葡萄糖輸注率反推胰島素劑量或宣稱察覺改善。平日處方可調量，未歸因至特定製劑。

[台灣代表品項 KC00823266](architecture/atc3/product-114-s75b-review.json) 第 3 節明列皮下注射、連續皮下輸注及必要時由醫護人員靜脈給藥。幫浦禁止混合其他胰島素。PMID 20504899 混合與分開注射未核實途徑，23043164 為皮下，34338413 為靜脈。三項研究僅增加成分涵蓋，未新增仿單夥伴對照。

[原始研究 8932545](https://pubmed.ncbi.nlm.nih.gov/8932545/) 由 [M03C-0 重新核對](architecture/atc3/s75-preflight.json)。脊髓損傷組 13 人依序單用口服 dantrolene 與併靜脈 metoclopramide，AUC 增幅中位數 57%，平均滯留時間未變。六名神經功能正常受試者未接受合用。吸收增加是可能解釋，固定順序與疾病限制外推。M03C-1 仍缺一個夥伴，無台灣仿單定位，不得套用到口服 metoclopramide。

[增量](architecture/audits/ddi-20270101-s75b.json)兩對兩篇，累計 1,188 對。[出版狀態](architecture/atc3/s75b-status.json)涵蓋 1,095 篇，當次未命中出版警告。[閱讀清單變動](architecture/atc3/reading-changes-s75b.json)中 255 項離開待補清單，不等於取得 255 項證據。2,809 份查詢共 23,721 個不同 PMID，保留 226 個版本衝突及[待查訊號](architecture/audits/ddi-20270101-actions-s75b.json)。

下列為保有當次 SDK 正規化回應的工作區重播方式。新查詢另存新檔。對照時只讀相交的原始頁，僅產生閱讀清單。打包 s75a 使用 s74-preflight.json，s75b 使用 s75-preflight.json。

```bash
c=.cache/atc3
d=docs/architecture/atc3
uv run python scripts/atc3_method_leads.py "$c" "$d/sweep-114-s75b.json" "$c"/s75epmc-*.json
uv run python scripts/atc3_product_evidence.py lookup KC00823266
```

## s76

以 PubMed Search MCP 0.12.0 的 Europe PMC 來源搜尋方法段。七個只差一個直接夥伴的成分共回傳 329 筆，另五項延伸檢索 152 筆。[查詢與識別碼](architecture/atc3/s76-methods.json)保留 477 組 PMID 與 PMCID，其中 49 組已有 PubMed 收件。另 4 筆只有 PPR 編號，保留缺號原因待追正式出版，不憑相同題名併入。缺頁、號碼重複或其他缺號仍停止。

從 428 筆未匹配候選中[選出 13 筆](architecture/atc3/s76-selection.json)，共兩頁。每頁上限 20 筆，可改變回傳順序，須核對整組 PMID、逐篇 PMCID 及[版本檢查](architecture/atc3/s76-preflight.json)。[逐篇核對](architecture/atc3/s76-reconcile.json)只許進入閱讀。再加三次延伸查詢，[五個 PubMed 收件](architecture/atc3/s76-receipts.json)共 72 個不同 PMID，7 個已見，僅讀 2,809 份歷史收件中相交的 9 頁。未將所有候選當作已讀研究。

| 成分 | [逐篇來源與下一步](architecture/atc3/s76-review.json) |
|---|---|
| Dantrolene | [25955245](https://pmc.ncbi.nlm.nih.gov/articles/PMC4425399/) 六人維持不同 β 阻斷劑。[28808649](https://pmc.ncbi.nlm.nih.gov/articles/PMC5539667/) 兩組各 16 人，同時有多項常規治療。原文列 Nifedipine，藥名及給藥條件待核。 |
| Clotrimazole | [40144236](https://pmc.ncbi.nlm.nih.gov/articles/PMC11935520/) 基線表 23 人分在兩種抗凝治療組，不可當作按 clotrimazole 分層的結果。 |
| Trazodone hydrochloride | [32488885](https://pmc.ncbi.nlm.nih.gov/articles/PMC7586935/) 6% 滴劑可核實，moxifloxacin 為另期陽性對照。 |
| Noscapine | [25874051](https://pmc.ncbi.nlm.nih.gov/articles/PMC4395801/) 兩組皆未用 rtPA。[36873992](https://pmc.ncbi.nlm.nih.gov/articles/PMC9981666/) 的 diphenhydramine 是對照組。 |
| Neomycin sulfate | [37704832](https://pubmed.ncbi.nlm.nih.gov/37704832/) 是人白蛋白的體外實驗。 |
| Griseofulvin | [35526121](https://pubmed.ncbi.nlm.nih.gov/35526121/) 主要比較 risedronate 劑型與進食，未確認合用。 |
| Risdiplam | [41964328](https://pubmed.ncbi.nlm.nih.gov/41964328/) 前治療後加藥，仍須分離年齡、病程與用藥時序。 |

### 保留不同版本與不同分母

[鋅補充試驗 27957023](https://pmc.ncbi.nlm.nih.gov/articles/PMC5139861/) 的 Europe PMC XML 請求達重試上限，改由同一 SDK 的 NCBI PMC 取回。摘要列元素鋅每次 26.2 mg、每日兩次，方法列每錠 13.3 mg、每日四錠、每日共 53.2 mg。第二部分方法段列 PPI 組納入 5 人，結果段列 6 人、1 人退出。分析兩組各 5 人。不能自行改正劑量或推定特定 PPI 成分。以上差異保留在調查紀錄，未新增圖譜主張。維持 290/459，距 414 差 124。

下列指令從同一組 SDK 本機回應產出補取計畫，接著核對已取回的原始收件。新增時以新代號建立計畫，經 `ddi_update.py collect`、`intake --receipts` 和 `atc3_preflight.py` 另存新檔。

```bash
c=.cache/atc3
d=docs/architecture/atc3
uv run python scripts/atc3_method_leads.py "$c" "$d/sweep-114-s75b.json" "$c"/s76epmc-*.json "$c"/s77epmc-*.json --selection "$d/s76-selection.json"
uv run python scripts/atc3_method_leads.py "$c" "$d/sweep-114-s75b.json" "$c"/s76epmc-*.json "$c"/s77epmc-*.json --selection "$d/s76-selection.json" --receipts "$d/s76-receipts.json" --preflight "$d/s76-preflight.json"
```

## s76b

下列查詢均回傳未解。藥品身分、研究分組和量測單位限制了能比較的範圍。沒有以模型推算缺失條件。

### 同一研究的鉗夾條件

`query_pharmacy` 使用 `{"intent":"interaction","query":"somatropin","context":{"partner":"human insulin"}}`。

[23781325 原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC3682232/) 研究二納入九位健康男性。Norditropin SimpleXx 或安慰劑八日後以 Actrapid 做鉗夾。方法段的目標為 5.0 mmol/L，結果段稱高血糖，圖 3D 圖說稱高胰島素。血糖和胰島素是兩種不同量測。M 值分別為 4.1 ± 0.6 和 6.2 ± 0.7 mg/kg/min，P＜0.0001。未確認實際血糖前停止條件推論。研究一用 ghrelin，不合併。

[EMA 生長激素品名](https://www.ema.europa.eu/en/medicines/human/referrals/somatropin)及 [Actrapid 成分](https://www.ema.europa.eu/en/medicines/human/EPAR/actrapid)支持成分核對。[台灣兩份仿單與收件雜湊](architecture/atc3/s76b-labels.json)另存。K000739299 為 Actrapid 100 IU/mL，第 7 節列 growth hormone 可能增加胰島素需求。KC00932244 帥健為 somatropin 8 mg/mL，不能當作研究的 Norditropin。保留[先前逾時收件](architecture/atc3/product-114-s76b.json)，本次核讀尚未納入舊仿單統計。

### 不同研究的脂解與胰島素阻抗

查 `growth hormone` 和 `acipimox`。保留原報告的 GH 介入名稱，製劑未逐篇核實，禁止自動代入特定 somatropin 品項。

| 研究 | 合用條件與限制 |
|---|---|
| [32945898](https://pubmed.ncbi.nlm.nih.gov/32945898/) | GH 缺乏男性九人，兩人共三次訪視因給藥錯誤排除。GH 與合用的葡萄糖輸注率曲線下面積 468 和 654，P＝0.004。摘要單位待核。 |
| [11574412](https://pubmed.ncbi.nlm.nih.gov/11574412/) | GH 缺乏七人，M 值從 GH 組 2.55 到合用組 3.96。P＝0.19 比較的是合用與單用 acipimox。 |
| [15191347](https://pubmed.ncbi.nlm.nih.gov/15191347/) | 七人禁食四十小時，多種激素共同輸注，M 值 1.66 與 2.47。不可套用正常進食。 |
| [19567515](https://pubmed.ncbi.nlm.nih.gov/19567515/) | 七位第一型糖尿病患者在 octreotide 背景接受脈衝處理，作者報告反應逆轉。未取到逆轉幅度。 |
| [17132823](https://pubmed.ncbi.nlm.nih.gov/17132823/) | 九位健康男性，八日合用後仍見阻抗與脂肪酸周轉反彈。23781325 方法段引用此文，不得重複計人。 |

[圖譜差異](architecture/audits/ddi-20270101-s76b.json)新增兩組六篇，現有 1,190 對。[50 個訊號及 9 個終點缺口](architecture/audits/ddi-20270101-actions-s76b.json)保留下一步。[出版狀態](architecture/atc3/s76b-status.json)核對 1,101 篇，收件時未直接命中警告。2,814 次 PubMed 搜尋合計 23,786 個不同 PMID，保留 226 個版本衝突與[兩個新增閱讀方向](architecture/atc3/reading-changes-s76b.json)。[進度](architecture/atc3/progress-114-s76b.json)仍 290/459，另有[169 席待查](architecture/atc3/triage-114-s76b.json)，高風險另計 10/10。

## s77

### 重取台灣仿單

2027-01-01 依 s76b 的 56 席、61 個逾時網址逐項重取。[後續回應](architecture/atc3/s77-recovery.json)由 0/61 增至 61/61，含一份隔離回應。下載完成無法確定適用版次。原本 233 份收件、284 項人工對照及 290/459 席成分涵蓋率維持原口徑。N004564321 原本就缺仿單連結，不在重試分母。

| 回應 | 份數 | 下一步 |
|---|---:|---|
| HTML 第 7 節有文字 | 30 | 逐一核對途徑、用量、試驗條件和版本 |
| 第 7 節明列目前無資訊 | 14 | 追其他原始文獻，不推定安全 |
| 未設交互作用章節 | 2 | 核實警語、標示版型及其他來源 |
| PDF 文字中有證號 | 5 | 核對印刷版章節，不將全文命中當作交互作用 |
| PDF 無可讀文字 | 5 | 保留影像原件位置與雜湊 |
| PDF 文字未能對上證號 | 3 | 追同證核准附件 |
| PDF 結尾另有 HTML | 1 | S01F-3 結尾標記後仍有 605 位元組，隔離且不輸出命中 |
| 紙本附件索引頁 | 1 | S01X-3 的歷史與紙本連結內容雜湊相同，保留兩份收件，證號待查 |

A03B-2 的第二份附件曾在 4,158,134 位元組處逾時，HTTP 200 仍不收件。延長時限後重新取得，保留第一次不完整下載的時間與紀錄雜湊。每個網址綁定原證號、代碼、前次收件與時間順序，多附件不能只取第一份。

### 如何判讀

`lookup` 與 `lookup-many` 的 `prior_timeout` 為歷史紀錄，`download_follow_up` 顯示本次結果。新收件不會自動解鎖研究途徑、核准版本或產品層的藥對。[五項研究與兩項限制](architecture/atc3/s77-reading.json)另依章節雜湊保存。

- AC476561G0 的 mosapride 與 erythromycin 數字來自第 11 節，不能誤標為第 7 節。AC56316100 的 temozolomide 及 MTIC 未見差異仍須分開合用先後。
- AC27940100 口服 pyridoxine 標示列有 carbidopa 例外，PMID 20170 的 pyridoxine 為靜脈給藥。BB24023100 的 warfarin 監測要求不能由濃度推算抗凝強度。BC259342AA 的性荷爾蒙警語不能由骨密度推論肌瘤體積。
- N011122342 的 neomycin sulfate 每克 5 mg 限外用，第 7 節為類別。K000739299 列 growth hormone 類別警語，無法解開鉗夾條件矛盾。

```bash
uv run python scripts/atc3_product_evidence.py retry-plan --batch s76b
uv run python scripts/atc3_product_evidence.py retry-plan
uv run python scripts/atc3_product_evidence.py lookup-many AC27940100 AC56316100 N011122342
# 需當次本機原件、收件及不完整下載紀錄
uv run python scripts/atc3_recovery.py .cache/atc3/s76tw .cache/atc3/s77retry-fail.jsonl --batch s76b
```

## s78b

2027-01-01。四次 [PubMed Search MCP 檢索](architecture/atc3/s78-receipts.json)共 122 筆，120 個 PMID，7 個曾見。[預檢](architecture/atc3/s78-preflight.json)保留同文獻其他組別。原始研究均核對摘要。九次全文追查中 26449959、3626009、11810086、19384121 只得到存取提示，另五次未取得正文。不能把回傳狀態 complete 當成讀過全文。3817369 摘要遭截斷，未提供各鈣拮抗劑反應。Nicorandil 與 PDE5 抑制劑檢索未得到可用人體比較，11890904 是離體豬冠脈。

[第一批](../src/pharmacy_mcp/data/ddi_batches/20270101-s78a.json)與[補充研究](../src/pharmacy_mcp/data/ddi_batches/20270101-s78b.json)增加六對十篇。[固定分母](architecture/atc3/progress-114-s78b.json)從 10 經 290 到 **291/459（63.40%）**，至少一個夥伴 307 席，欄位相符且有三個夥伴仍 188 席。另 10/10 高風險成分。距 414 差 123。[未足三位 168 席](architecture/atc3/triage-114-s78b.json)有 123 席需查名稱或其他夥伴、23 席可讀摘要、5 席待取摘要及 17 席另找來源。[跨批重播](architecture/atc3/sweep-114-s78b.json)有 2,818 次搜尋、23,899 個 PMID 和 226 項版本衝突。[研究變化](architecture/audits/ddi-20270101-s78b.json)與[閱讀清單差異](architecture/atc3/reading-changes-s78b.json)分開計算，後者只追尚待閱讀的候選。

- G02A-1 的 ergonovine maleate 在冠脈誘發試驗有三個夥伴。Nitroglycerin 兩篇（3126638、910712）只算一次，另有 magnesium sulfate（1888691）及試驗用 TXA2 合成酶抑制劑 OKY-1581（3626009）。未確認誘發途徑，子組小，未推定研究藥可取得。用 `python scripts/atc3_product_evidence.py lookup AC29784100` 可見[成分差異](architecture/atc3/product-114-s78b-review.json)。健保寫 ERGONOVINE MALEATE，藥證欄寫 METHYLERGOMETRINE HYDROGEN MALEATE，同證仿單第 1 節寫 Ergometrine Maleate。甲基化差異未解，不指派至產品。保留 18333937 的原研究用語 ergometrine maleate，未重複給該席計分。
- 用 `await harness.query("oxytocin", sources=["ddi-evidence"], context={"partner":"dinoprostone"})` 比較 11810086 的緩釋製劑時序、17506788 的胎膜完整與 19384121 的胎膜早破試驗。後兩者對照藥和終點也不同。台灣 [BC18215500 陰道錠仿單](architecture/atc3/s77-recovery.json)第 7 節不建議併用，試驗不足以推翻警示。
- 換查 `methylergonovine maleate`。26449959 摘要術後血紅素降幅較大與出血減少結論有疑義。1033698 為給藥後高血壓個案，不能確定歸因。兩組爭議均不計分。查[未決問題](architecture/audits/ddi-20270101-actions-s78b.json)追輸液、組別及原始數值。沒有足夠同條件資料供四庫驗算。

重跑可用上節的批次流程，輸入 s78-receipts、s76b 的 sweep 和 status，再以 `study-delta --batch s78b` 查藥證異動。保留 `--batch s76b` 重播原逾時清單。兩份麥角產品第 7 節皆有 CYP3A4 類別警語且提及直接研究不足，不能指定某個抑制劑為已證實夥伴。

## s79

[原頁核讀](architecture/atc3/s79-pages.json)附在 [s77 收件](architecture/atc3/s77-recovery.json)之上。重取的 14 份直接 PDF 有 1 份夾帶網頁仍隔離。其餘 13 份加上附件索引連出的 1 份不重複 PDF，共 9 個品項、14 份紀錄。逐份記錄可見證號、頁碼、標示成分、途徑、版面識別和判讀限制。版面編號或日期不能證明核准效期，原始檔只留本機。先前 233 份基線與這批分開。

執行 `python scripts/atc3_product_evidence.py lookup-many BC18215500 B001973421 AC42214335 AC30859421`。查看 `download_follow_up.printed_sections.by_sha256`，以雜湊對照同一收件的檔案或附件。兩個連結指向同一份點眼液，只核讀一次。陰道錠第 7 節保留催產素間隔警示。乳膏的包裝稿不可作為完整仿單。最後一個代碼沒有可用頁面，仍須取得不含異常尾段的原檔。早期文字解析結果保持原狀，印刷頁面也不會自動變成研究證據或有效版本。分母及涵蓋率沿用 s78b。

## s80

2027-01-01。重用 [22 個歷史搜尋](architecture/atc3/s80-archive.json)，[預檢 259 篇](architecture/atc3/s80-archive-preflight.json)。s78b 的 23 席可讀摘要涵蓋 22 名稱，nystatin 跨兩席。[逐篇核讀 38 篇](architecture/atc3/s80-reading.json)以名稱、席次、夥伴集合、PMID、原收件與摘要雜湊綁定。13 篇非臨床，10 篇命中詞不代表實際給藥。三篇進一步核對直接研究，勿直接計分。其餘保留分組、未控制變因、先後及衝突。原始清單維持不變。

例如 21332566 回溯資料中使用 nystatin 溶液的 8 人有 4 人出血，27416928 再評估未找到足夠支持資料，不能將 miconazole 的風險直接套用。28674307 的兩種抗生素分屬不同組，均併用 warfarin。7054022 的尿素為內源指標。上述判讀不保證安全。

用以下指令列出新增、移出、變更或暫停的項目。重播同版應得到 38 筆未變。換新版本時同步換掉 q、sweep 與 status。只追蹤單輪閱讀工作的差異，跨批探索仍看完整 sweep。

```bash
d=docs/architecture/atc3
c=.cache/atc3
q=$d/triage-114-s78b.json
python scripts/atc3_reading_review.py "$q"
python scripts/atc3_reading_review.py "$q" --cache "$c" --preflight "$d/s80-archive-preflight.json" --previous "$d/s80-reading.json"
```

新的搜尋選單存為新檔。將它作為 `scripts/atc3_preflight.py` 第四個輸入，和來源清單放在同一資料夾。重用前比對新版本、候選及狀態，找不到相符收件或出現警示就暫停。移出清單不代表已取得證據。

## s80b

[新檢索](architecture/atc3/s80-preflight.json)共 14 頁、261 筆、260 個 PMID，其中 89 篇已有收件。保留 15481 的題名警示。以[新收件](../src/pharmacy_mcp/data/ddi_batches/20270101-s80a.json)及[歷史摘要](../src/pharmacy_mcp/data/ddi_batches/20270101-s80b.json)補 13 對、14 篇原始研究，合計 1,209 對、1,220 項結果、[1,125 篇](architecture/atc3/s80b-status.json)。依摘要核讀，未取得可驗算的同條件模型輸入。28674307 既已登錄同一組，9407741 缺可核對內文，均不重計。

[固定分母](architecture/atc3/progress-114-s80b.json)從 10 經 291 到 **295/459（64.27%）**，距 414 差 119。至少一個夥伴 311 席，欄位相符且有三個夥伴 190 席。按名稱達三個夥伴 274/436，額外高風險 10/10 分開計。[164 席待查](architecture/atc3/triage-114-s80b.json)，[跨批清單](architecture/atc3/sweep-114-s80b.json)保留 226 項版本差異。[未決清單](architecture/audits/ddi-20270101-actions-s80b.json)仍有 52 組。

- D01B-2 griseofulvin 與 G01A-2 clotrimazole 共用 688767，73 人三組，足底型聯用未優於 griseofulvin，趾間型結果不同。6383734 與 betamethasone dipropionate 合用，早期症狀改善與末期真菌學結果分列。6388585 的 hydrocortisone 另計。10361264 只追加 prednisolone，兩組治癒率均 100% 仍不算兩個單方對照。
- A05A-3 chenodeoxycholic acid 與 phenobarbital 的肝酵素及溶石結果分開（1245792、352139），另有 pravastatin（7964884）及 ursodeoxycholic acid（7076116）。後者單方各每日 10 mg/kg，聯用各 5 mg/kg，只比較膽汁成分及飽和度。兩種單方均有對照仍須看劑量，不能推出協同作用。
- L03A-3 膀胱灌注 BCG 與 levofloxacin、ofloxacin、mirabegron（35717522、16890660、34547193）有耐受性或症狀研究，不推定腫瘤效果或疫苗適用性。
- Nicergoline 與 propranolol、acenocoumarol（6876944、395954）仍差一組。Digoxin 與 bisacodyl 同服濃度 0.58 對 0.66 ng/mL，間隔兩小時的比較未達顯著（1981783），不據此建議通用間隔。

用 `python scripts/atc3_product_evidence.py lookup-many AC26563500 AC28054100 X000214545 X000231100` 查[產品核對](architecture/atc3/product-114-s80b-review.json)。陰道錠第 7 節缺資訊，口腔與皮膚研究不能套用。掃描件第 1 頁並列 028054（125 mg）與 028055（500 mg），第 2 頁列交互作用，按證號區分。末兩碼缺藥證定位，停止產品推論。用 `study-delta --batch s80b` 追變動的試驗組，[閱讀差異](architecture/atc3/reading-changes-s80b.json)保留新增線索。

## s81

[版本差異](architecture/atc3/s81-delta.json)顯示上一批 38 筆摘要判讀中 33 筆可沿用，5 筆離開目前閱讀清單。離開清單不代表解決問題。再由[11 頁歷史收件](architecture/atc3/s81-follow-preflight.json)逐一檢視新增 11 筆藥對線索（9 篇），另核對只差一位的七個成分與 BCG 試驗差異。[合計 17 篇](architecture/atc3/s81-screen.json)，14 篇讀到摘要、2 篇缺摘要、1 篇保留警示。十份原文請求中八份新取、兩份重用，只有 23123375 取得可讀內文。收件檔僅留在本機。以下問題均未計分，仍為 295/459。

- [23123375](https://pmc.ncbi.nlm.nih.gov/articles/PMC4150693/) 逐日評估，緩釋 oxybutynin 10 mg 在 BCG 灌注當晚灼痛增加較大，尿急差異未達顯著。[32981029](https://pubmed.ncbi.nlm.nih.gov/32981029/) 每週評估，報告尿急及排尿疼痛較少。待比對製劑、量表與記錄時間，不將兩篇合算為一個效應。
- [1657803](https://pubmed.ncbi.nlm.nih.gov/1657803/) 摘要列 6/15 為 42.8%、7/15 為 46.1%，與按分母計算的 40%、約 46.7% 有異。原文回應只有存取通知，不修正分母。追查原表與失訪者。
- 追查 noscapine 的通信、nicergoline 的法文原刊、risdiplam 分層與 dantrolene 對照。另三席分別涉及 betamethasone dipropionate 的重複夥伴、neomycin 同加類固醇及 trazodone 的比較組。各自的 PMID、收件與下一步見[判讀](architecture/atc3/s81-notes.json)。

開發環境有原始收件時，可用以下兩個命令重播。更動摘要、頁面雜湊、未解警示、夥伴、原文回應或遺漏目標會重開判讀或停止。沒有收件時由離線測例對照固定輸入與預期結果。

```sh
d=docs/architecture/atc3
python scripts/atc3_reading_review.py "$d/triage-114-s80b.json" --cache .cache/atc3 --preflight "$d/s81-archive-preflight.json" --previous "$d/s80-reading.json"
python scripts/atc3_reading_review.py "$d/triage-114-s80b.json" --cache .cache/atc3 --preflight "$d/s81-follow-preflight.json" --changes "$d/reading-changes-s80b.json" --notes "$d/s81-notes.json"
```

## s82b

[23 組可重播檢索](architecture/atc3/s82-receipts.json)新增 629 筆命中，625 個 PMID 中有 244 篇先前已取。[預檢](architecture/atc3/s82-preflight.json)比對 207 頁相關收件。原 dyphylline 查詢有未辨認詞 diprofillina，另以 dyphylline 和 diprophylline 完成檢索。保留這次查詢的範圍限制。

[七對七篇](../src/pharmacy_mcp/data/ddi_batches/20270101-s82b.json)按摘要建檔，累計 1,216 對、[1,132 篇](architecture/atc3/s82b-status.json)。[固定分母](architecture/atc3/progress-114-s82b.json)達三位研究夥伴從 10 經 295 到 **297/459（64.71%）**，差 117 席。至少一位 312 席，欄位相符且達三位仍為 190 席。按名稱達三位 276/436。另 10/10 高風險名稱分列。[未滿三位的 162 席](architecture/atc3/triage-114-s82b.json)涵蓋 160 個名稱。[40 筆新增線索](architecture/atc3/reading-changes-s82b.json)只供閱讀。[未解爭議](architecture/audits/ddi-20270101-actions-s82b.json)仍有 52 組。

用共用查詢 `{"query":"acitretin","intent":"interaction","context":{"partner":"etanercept"}}`，再更換下列藥對。兩個單方都有對照時，回傳 `joint_response` 與 `component_controls.dose_basis`。沒有獨立交互項，不能由組間百分比外推協同作用或臨床可替代性。

- D05B-1 的 acitretin 已有 gemfibrozil。另有 [etanercept](https://pubmed.ncbi.nlm.nih.gov/27455955/) 前十二週單用與合用劑量不同，第 24 週 PASI 75 依序 52.4% 與 57.9%，單用 acitretin 22.2%。另一篇 [cyclosporine](https://pubmed.ncbi.nlm.nih.gov/41080965/) 試驗 345 人隨機、305 人完成，合用平均劑量較低。第四週只記原文門檻，未取界值當點估計。
- D07A-2 的 betamethasone dipropionate 新增 [tazarotene](https://pubmed.ncbi.nlm.nih.gov/32346959/)，另有 clotrimazole 和 calcipotriol。六週 PASI 75 和追蹤復發率分開，P=0.0269 只適用於合用與類固醇單用的復發比較。
- D10A-3 的 [azelaic acid 與 erythromycin](https://pubmed.ncbi.nlm.nih.gov/20394495/) 為面部痤瘡外用試驗，前者由單方 20% 改為複方 5%。不能套用 erythromycin 口服膠囊或眼用軟膏。
- [12814339](https://pubmed.ncbi.nlm.nih.gov/12814339/) 只追加 calcipotriol。另兩組操作疼痛比較（17286630、18281786）同樣回傳 `add_on_only`。三者均不計分。42164973 的摘要稱隨機試驗，PubMed 另標病例報告，暫不收錄。

用 `python scripts/atc3_product_evidence.py lookup-many BC22118100 AC19616321 AC49670343` 查[途徑對照](architecture/atc3/product-114-s82b-review.json)。膠囊第 1 節同列兩個含量，三篇摘要均未確認 acitretin 途徑。軟膏第 1 節列每克相當於 betamethasone 0.5 mg，第 7 節尚無資訊。Tazarotene 舊口服試驗仍標記途徑不符。用 `study-delta --batch s82b` 查五個代表品項。沒有新增核准版次或同條件驗算依據。

## s83

當夥伴名稱尚未進入詞表，仍能從摘要的聯用、分組或單方對照描述安排核讀。依 [s82b 跨批清單](architecture/atc3/sweep-114-s82b.json)先核對 2,855 次搜尋的檔案指紋、出版狀態與固定名單，略過版本衝突和待查出版警示。保留完整名稱及已列的鹽型拼法。每個 PMID 只列一次，各席分開保存命中詞和既有夥伴。只憑文字線索可能讀到共同背景治療、複方或不同試驗組。

[192 篇候選](architecture/atc3/s83-arms.json)有 49 個成分名稱。按成分與 PMID 分，150 筆尚無同一組閱讀線索，45 筆已有線索，3 筆有已收錄夥伴。同篇可有其他對照，不能據此認定整篇已讀。候選均不加分。重播需要本機 PubMed Search MCP 收件，以下指令只讀取快取。

```sh
d=docs/architecture/atc3
python scripts/atc3_control_arms.py "$d/progress-114-s82b.json" "$d/sweep-114-s82b.json" "$d/s82b-status.json" .cache/atc3 --extra "$d/s50index-receipts.json"
python scripts/atc3_artifacts.py .cache/atc3/review "$d/sweep-114-s82b.json" --existing "$d/s83-artifacts.json"
```

[九席回查](architecture/atc3/s83-nine.json)以 s80b 時差兩位的名單為準。Acitretin 達標已計入 s82b，另八席仍缺兩位。本輪增加 azelaic acid 到差兩位的清單。原始收件僅在本機，另有[三份截斷預覽的完整回應核對](architecture/atc3/s83-artifacts.json)。

- [PMC9051209](https://pmc.ncbi.nlm.nih.gov/articles/PMC9051209/) 的實際介入為 Pabrinex 綜合維生素。不能將試驗結果歸給單方 thiamine。
- [PMC11344320](https://pmc.ncbi.nlm.nih.gov/articles/PMC11344320/) 方法段的 estazolam 為睡前口服，摘要的靜注句同列兩藥。保留差異，勿套用於其他術式。[PMC11837291](https://pmc.ncbi.nlm.nih.gov/articles/PMC11837291/) 與 [39912572](https://pubmed.ncbi.nlm.nih.gov/39912572/) 另分膽囊切除和婦科手術。三篇最多同一位 remimazolam 夥伴。
- [11054327](https://pubmed.ncbi.nlm.nih.gov/11054327/) 提到視力改善至少兩行的總數 16/26，但分組為 4/8、6/9 和 8/9。分子合計 18，保留原數字。待追原表、隨訪時間和另一項急慢性混合研究，不以加總覆蓋原文。

## s84b

[新檢索](architecture/atc3/s84-preflight.json)五次共 58 筆、52 個 PMID，18 篇先前見過。另重用[三頁歷史收件](architecture/atc3/s84-archive-preflight.json)。依摘要建立[新查詢的兩對](../src/pharmacy_mcp/data/ddi_batches/20270101-s84a.json)與[原收件的四對](../src/pharmacy_mcp/data/ddi_batches/20270101-s84b.json)，累計 1,222 對、[1,138 篇](architecture/atc3/s84b-status.json)。[固定分母](architecture/atc3/progress-114-s84b.json)至少一位夥伴從 34 經 312 到 314，至少三位從 10 到 **297/459**，欄位相符且至少三位 190。額外高風險 10/10。仍有 [162 席待查](architecture/atc3/triage-114-s84b.json)，八席僅差一位。[未解訊號](architecture/audits/ddi-20270101-actions-s84b.json)由 52 增至 53。

1. 用 `{"intent":"interaction","query":"prednisolone acetate","context":{"partner":"ketorolac tromethamine"}}` 或反查。11054327 的 16/26 和各組合計 18/26 同時保留，結果為 `partial`、`unresolved`。15180141 只有十人，包含急慢性病例，無法解決分母問題。先查勘誤與訪視時間，不作跨研究重算。
2. 同成分改查 nepafenac（31801388）比較第 28 天與第三月的黃斑厚度。換成 bromfenac（32590482）看不同劑次與療程。每組 150 眼，受試者人數不能由眼數推定。[台灣 BC18654421 預先核讀](architecture/atc3/s84-follow-up.json)第 1、3、7 節確認點眼用途及 CYP3A 抑制劑類別警示。未因此增加 NSAID 藥對或變動達標品項版本。
3. 查 estazolam 與 remimazolam（39912572），婦科手術後八小時與兩個單方比較，24 小時只明載相較 estazolam 的差異。未報的比較保持未知。另兩種手術見上節。
4. 查 chlorambucil 與 rituximab（28355112），五年無事件存活率合用 68%，兩單方 51% 與 50%，各組五年總存活率約 90%。另一疾病的 theophylline（15370247）僅有加藥對照，不算第二位夥伴。

[閱讀差異](architecture/atc3/reading-changes-s84b.json)與[達標品項差異](architecture/atc3/product-114-s84b.json)分開處理。本輪沒有新增達三位的產品，亦無足夠參數進行四庫驗算。

## s85

由[前後批差異](architecture/atc3/reading-changes-s84b.json)找出仍需閱讀的新增或改分類藥對，將同一 PMID 的多組比較排在一起。每次選出包含最多尚未涵蓋 PMID 的收件頁，平手依查詢代碼排序。[五頁](architecture/atc3/s85-plan.json)已可重播本批八筆新增線索的七篇來源，無須重送查詢。演算法未保證最少頁數。收件的重疊版本與出版警示仍需[預檢](architecture/atc3/s85-plan-preflight.json)。空清單表示這次沒有新增或改分類可讀項目，停止取件。

[逐項複查](architecture/atc3/s85-screen.json)另含八個只差一位的成分。實際判讀使用[擴充頁面清單](architecture/atc3/s85-follow.json)，12678152 採既有眼科檢索頁，與五頁計畫的同篇摘要雜湊相同。合計 15 篇，13 篇取得摘要、30809820 缺摘要、15481 保留待核題名。未新增夥伴或解除警示。

[Imatinib mesylate 與 chlorambucil 的第一期研究](https://pubmed.ncbi.nlm.nih.gov/21120481/)只有 11 人。摘要前後分別出現 mg/m² 和 mg/m³，不能任選單位。原文收件只含存取通知，需追 [原刊](https://doi.org/10.1007/s00280-010-1530-7)、試驗登錄及更正。缺少人體單方對照，體外結果不能確立臨床協同。保留在追查層，未納入 53 組圖譜訊號，也未改動 imatinib 已核對的三位研究夥伴。

```sh
d=docs/architecture/atc3
python scripts/atc3_reading_review.py "$d/sweep-114-s84b.json" --changes-from "$d/sweep-114-s82b.json"
python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-s84b.json" "$d/s84b-status.json" "$d/s85-plan.json"
python scripts/atc3_reading_review.py "$d/triage-114-s84b.json" --cache .cache/atc3 --preflight "$d/s85-follow-preflight.json" --changes "$d/reading-changes-s84b.json" --notes "$d/s85-notes.json"
```

## s86b

[健保固定名單](architecture/atc3/progress-114-s86b.json)從最初 10 席、前批 297 席增至 **298/459（64.92%）** 達三位研究夥伴，距 414 差 116。至少一位由 314 增至 316。436 個名稱中 295 個至少一位、277 個至少三位。登記欄位一致且達三位維持 190 席，額外高風險 10/10。[161 席未達](architecture/atc3/triage-114-s86b.json)中 9 席差一位、9 席差兩位。優先三藥仍為 imatinib mesylate 3、tamsulosin HCl 3、oxytocin 4。研究合用對照可檢索，不能由此推定交互作用機制或可替代性。

[26 組搜尋](architecture/atc3/s86-receipts.json)取得 215 個 PMID，[78 篇重見](architecture/atc3/s86-preflight.json)。另有 terlipressin acetate 引號檢索警告，改以 s86-gly 查找，警告頁未採用。[新增五對](architecture/audits/ddi-20270101-s86b.json)，共 1,227 對、[1,145 篇](architecture/atc3/s86b-status.json)。以下依原始研究摘要，保留 53 組未解訊號及九項端點追查。[21 筆新線索](architecture/atc3/reading-changes-s86b.json)不計分。

以 `{"intent":"interaction","query":"fenoterol hbr","context":{"partner":"ipratropium bromide"}}` 查詢。三篇只計同一夥伴。另有未指明鹽型的 fenoterol 研究，不自動套用。

| PMID | 試驗條件 | 判讀界線 |
|---|---|---|
| [2879458](https://pubmed.ncbi.nlm.nih.gov/2879458/) | 霧化，148 人氣喘、51 人 COPD 急性惡化 | 氣喘合用組 45、90 分鐘 FEV₁ 增加 0.53、0.57 L，優於各單方。COPD 組間差異未達顯著。 |
| [2974463](https://pubmed.ncbi.nlm.nih.gov/2974463/) | 47 名兒童，面罩霧化 | 相對 fenoterol 單用，僅基線變化百分比達顯著。絕對變化及預測值百分比變化未達。摘要截斷，追原表。 |
| [1530836](https://pubmed.ncbi.nlm.nih.gov/1530836/) | 穩定 COPD，22 人乾粉吸入 | 合用時 fenoterol 由 200 減至 100 微克，不能由 38% 和 34% 推定合用優於單用。 |
| [3563116](https://pubmed.ncbi.nlm.nih.gov/3563116/) | 24 人合用 oxitropium bromide | 與 fenoterol 單方相比，接近峰值的持續時間由 60 到 180 分鐘，不能推定提高峰值。 |
| [2105675](https://pubmed.ncbi.nlm.nih.gov/2105675/) | 20 人合用 sodium cromoglycate | 單用或合用增幅最高 25%，缺組間差值與途徑。不可轉用點眼製劑。 |

開發環境執行 `python scripts/atc3_product_evidence.py lookup BC23074163`。由[台灣藥證](architecture/atc3/product-114-s86b.json)及 PMID 2105675 核對鹽型。每噴 100 微克加壓定量噴霧，三篇裝置相異、兩篇裝置未明。[第 7 節列出類別](architecture/atc3/product-114-s86b-review.json)，未具名對應這三個夥伴。不由共同途徑換算劑量。累計 239 份仿單收件，284 項具名對照含 27 項來源差異，排除差異後 38 席至少三項對照。

另查 [azelaic acid 與 nadifloxacin](https://pubmed.ncbi.nlm.nih.gov/22103435/) 的局部刺激。四個比較只提供共同敘述，待核個別分數。[Ambroxol hydrochloride 與 loratadine](https://pubmed.ncbi.nlm.nih.gov/14512130/) 的三期交叉試驗，母藥和代謝物峰值方向不同。缺區間與明確合方錠數，不推定等效。

## s87

[分組閱讀差異](architecture/atc3/s87-arms.json)比對 s83 的索引。按 PMID、摘要雜湊、成分寫法、已有線索及已審夥伴找出 97/282 篇有變動的候選。185 篇無須因重複收件或席次缺額改變重讀。另有一篇離開篩選範圍，保留其 PMID。97 篇中有八篇需先分辨單方、合用及對照，一篇先核對是否為模擬，其餘 88 篇需人工查看分組。62 篇帶有比較語句，屬重疊提示。提示不能自動決定合用關係。

[五頁歷史收件](architecture/atc3/s87-plan.json)涵蓋 21 筆新藥對線索的 18 篇研究。[逐篇追查](architecture/atc3/s87-screen.json)另含九個只差一位的成分、模擬與維生素試驗。29 篇中 26 篇有判讀、兩篇缺摘要、一篇保留警示。298/459 不變。

- [9040452](https://pubmed.ncbi.nlm.nih.gov/9040452/) 的 nitrendipine 是另一組，用 reserpine 和 clopamid 的組別才是合用。第七週起有選擇性調整劑量。
- [42534727](https://pubmed.ncbi.nlm.nih.gov/42534727/) 未分析 CATS 的實際結局。[31142242](https://pubmed.ncbi.nlm.nih.gov/31142242/) 為試驗方案。不能用模擬或方案補臨床分母。
- [19060462](https://pubmed.ncbi.nlm.nih.gov/19060462/) 的 colchicine 劑量單位可疑。未取得原表，停止劑量推論。[822985](https://pubmed.ncbi.nlm.nih.gov/822985/) 只有題名線索。
- [36204393](https://pubmed.ncbi.nlm.nih.gov/36204393/) 有兩單方及合用組，但 147 人中 53 人死亡、八份檢體損壞，86 人進入最終分析。需區分組內標記變化、組間差異和存活結果。

在具有本機原始收件的開發環境重播，保留原始檔於暫存區。

```sh
d=docs/architecture/atc3
python scripts/atc3_control_arms.py "$d/progress-114-s86b.json" "$d/sweep-114-s86b.json" "$d/s86b-status.json" .cache/atc3 --extra "$d/s50index-receipts.json" --previous "$d/s83-arms.json"
python scripts/atc3_reading_review.py "$d/triage-114-s86b.json" --cache .cache/atc3 --preflight "$d/s87-follow-preflight.json" --changes "$d/reading-changes-s86b.json" --notes "$d/s87-notes.json"
```

## s88b

[固定分母](architecture/atc3/progress-114-s88b.json)由初始 10 經 298 到 **299/459（65.14%）** 達三位研究夥伴，距 414 差 115。至少一位從 316 到 321。436 個名稱中 300 個至少一位、278 個至少三位。登記欄位一致且達三位從 190 增至 191 席。高風險 10/10 分列。[其餘 160 席](architecture/atc3/triage-114-s88b.json)中 11 席差一位、11 席差兩位、138 席尚無。Imatinib mesylate、tamsulosin HCl、oxytocin 分別維持三、三、四位，保留既有衝突。研究夥伴數不等同臨床風險數。

[37 組搜尋](architecture/atc3/s88-receipts.json)取得 523 筆，495 個 PMID，109 篇重見。七個原查詢有引號警示或空頁不明，重寫後收件。[預檢](architecture/atc3/s88-preflight.json)隔離兩篇撤稿 15465502、19718394。Mitomycin C、filgrastim、botulinum toxin type A 各只收前 45 筆，總命中 217、50、58，不視為查盡。[歷史五頁](architecture/atc3/s88-archive-preflight.json)另核對 77 個 PMID。[圖譜增量](architecture/audits/ddi-20270101-s88b.json)九對十篇，總計 1,236 對、[1,155 篇](architecture/atc3/s88b-status.json)，53 組訊號與九項端點待追。[閱讀差異](architecture/atc3/reading-changes-s88b.json)新增 57 筆，20 筆離開清單，沒有新增版本衝突。

用 `{"query":"alfacalcidol","intent":"interaction","context":{"partner":"raloxifene"}}` 比較條件，再用 `python scripts/atc3_product_evidence.py lookup BC21175100` 核對代表品項。[台灣軟膠囊](architecture/atc3/product-114-s88b.json)每粒 0.5 微克，仿單第 3 節口服。三篇摘要未載途徑，第 7 節未點名三個夥伴。[產品核對](architecture/atc3/product-114-s88b-review.json)累計 240 份收件，具名對照仍為 284 項，含 27 項來源差異，排除差異後 38 席至少三項。

| 研究 | 可重播結果 | 停止條件 |
|---|---|---|
| [Raloxifene](https://pubmed.ncbi.nlm.nih.gov/22130786/) | 169 人三組，六個月 i-PTH 在 raloxifene 單用上升、合用下降 | 兩年腰椎骨密度變化，合用與 raloxifene 組間未達顯著。 |
| [Risedronate](https://pubmed.ncbi.nlm.nih.gov/17041001/) | 38 人皆用高劑量類固醇。合用一年腰椎骨密度增加 2.0% | 為組內變化，不推算骨折風險。 |
| [Menatetrenone](https://pubmed.ncbi.nlm.nih.gov/14712427/) | 60 人四組，均用 prednisolone。合用時血鈣上升較緩 | 缺血鈣差值，不能推定預防高血鈣。 |

查 chlorambucil 和 fludarabine。[509 人隨機報告](https://pubmed.ncbi.nlm.nih.gov/11114313/)在期中分析因毒性過高且反應率未勝過 fludarabine 而停止分派至合用組。[感染分析](https://pubmed.ncbi.nlm.nih.gov/11504743/)收案 554 人，518 人可分析，1,107 次感染含 241 次重大感染。兩報告分母不同，未確認重疊程度。不可將事件當作人數或累加兩批樣本。

- [Reserpine 和 clopamid](https://pubmed.ncbi.nlm.nih.gov/9040452/) 分開六週固定量與其後調量，排除獨立對照 nitrendipine。[Pilocarpine HCl 和 metipranolol HCl](https://pubmed.ncbi.nlm.nih.gov/7916025/) 的兩單方來自另外兩群受試者。
- [Permethrin 和 albendazole](https://pubmed.ncbi.nlm.nih.gov/16650232/) 是兒童頭蝨試驗，不能轉至疥瘡乳膏。[Zinc gluconate 和 ascorbic acid](https://pubmed.ncbi.nlm.nih.gov/33576820/) 的四組整體檢定不能證明等效。[Thiamine 和 ascorbic acid](https://pubmed.ncbi.nlm.nih.gov/36204393/) 僅 86 人進入生物標記分析。兩篇均未核實可套用台灣 NC06513212 注射途徑。
- 未計分的 [31837640](https://pubmed.ncbi.nlm.nih.gov/31837640/) 僅列 vitamin D，待查 D₂ 或 D₃。[25758370](https://pubmed.ncbi.nlm.nih.gov/25758370/) 為富硒酵母，待查硒形態。[19894330](https://pubmed.ncbi.nlm.nih.gov/19894330/) 的鈣與 alfacalcidol 單位可疑，查原刊與勘誤，禁止自行修正。

## s89

[十五頁歷史收件](architecture/atc3/s89-plan.json)涵蓋 s88b 新增 57 筆配對線索的 43 篇文獻。[擴充回查](architecture/atc3/s89-screen.json)包含全部十一個只差一位夥伴的成分及相關研究，共 67 篇，63 篇有判讀、一篇缺摘要、三篇有警示。保留相關原文回應雜湊、取不到的原因及下一步。仍為 299/459。

[跨批比對](architecture/atc3/s89-carry.json)只標出七份來源未變的筆記供人工核對。四個名稱須重讀，包含新進的 chlorambucil、thiamine，以及有出版警示的 nicergoline 和缺摘要的 noscapine。比對排除批次不符、摘要或收件雜湊改變、出現警示、藥對或 PMID 有變動的情況。仍須另外重播原文回應及本批完整筆記，不能直接晉升為研究證據。

```sh
d=docs/architecture/atc3
python scripts/atc3_reading_review.py "$d/triage-114-s88b.json" --cache .cache/atc3 --changes "$d/reading-changes-s88b.json" --preflight "$d/s89-follow-preflight.json" --carry-from "$d/s87-screen.json"
python scripts/atc3_reading_review.py "$d/triage-114-s88b.json" --cache .cache/atc3 --changes "$d/reading-changes-s88b.json" --preflight "$d/s89-follow-preflight.json" --notes "$d/s89-notes.json"
```

- [Norfloxacin 與 tinidazole](https://pmc.ncbi.nlm.nih.gov/articles/PMC5843319/) 的十二人交叉試驗，AUC 幾何平均比 1.197（90% CI 0.941–1.522）、Cmax 1.087（0.807–1.463）。作者稱兩者顯著增加，但兩區間都包含 1。原文預覽結果段確認區間，統計方法中段缺頁。待核原表、轉換尺度、檢定與預設等效界線，不能推論有顯著差異、等效或無風險。
- [Permethrin 與 TMP/SMX](https://pubmed.ncbi.nlm.nih.gov/11230611/) 的兒童頭蝨研究對僅餘蟲卵的治療成功定義待查。兩項複方成分不可分別計數。另有[疥瘡四組試驗](https://pubmed.ncbi.nlm.nih.gov/35686900/)及[家庭自選療程](https://pubmed.ncbi.nlm.nih.gov/41219692/)，分開濃度、疾病與研究設計。
- [Prednimustine](https://pubmed.ncbi.nlm.nih.gov/1855277/) 的酯劑與兩藥合用比較不足以建立 prednisolone 及 chlorambucil 的獨立交互作用。[另一篇動物研究](https://pubmed.ncbi.nlm.nih.gov/37873519/) 的 tinidazole 僅為分析內標，排除共同暴露。

## s90b

[健保固定名單](architecture/atc3/progress-114-s90b.json)由初始 10 經 299 到 **300/459（65.36%）** 有至少三位研究夥伴，距 414 差 114。至少一位仍為 321 席。原欄位一致且達三位 192 席。去重後 279/436 個名稱達三位，另列高風險 10/10。[剩餘 159 席](architecture/atc3/triage-114-s90b.json)有 12 席差一位、9 席差兩位、138 席尚無合格夥伴。241 份仿單收件，284 項對照中的 27 項來源差異仍未解。

[42 組檢索](architecture/atc3/s90-receipts.json)共 1,492 筆、1,378 篇，550 篇曾出現。排除 thiamine 一頁未滿及 denosumab、reserpine 各一組搜尋詞警示，另擬查詢收件。[兩頁舊收件](architecture/atc3/s90-archive-preflight.json)重播 31 篇。兩批合計新增六對六篇。[閱讀差異](architecture/atc3/reading-changes-s90b.json)新增 88、移出 10，移出不代表核准或安全。全圖譜 1,242 對、1,161 篇，[待查](architecture/audits/ddi-20270101-actions-s90b.json)有 55 項訊號及 9 項終點問題。

- [14609909](https://pubmed.ncbi.nlm.nih.gov/14609909/) 的 136 人眼壓刺激試驗讓 prednisolone acetate 達三位。只在 0.06% ISV-205 對載體報眼壓最高增幅差異。退出與反應者用不同分母。台灣 BC18654421 為 10 mg/mL 點眼懸液，仿單第七節 CYP3A 警示不足以支持該專用載體配對。Ketorolac 前批 16 與 18 的差異仍保留。
- [26706627](https://pubmed.ncbi.nlm.nih.gov/26706627/) 是九人舌下 fentanyl 藥動研究。先濕潤口腔與先給 pilocarpine HCl 的數值相似，不能推定等效。AC44332229 為注射劑且藥證未唯一對應。
- [35686900](https://pubmed.ncbi.nlm.nih.gov/35686900/) 的外用 permethrin 和口服 ivermectin 具雙單方對照，作者偏好合用，但檢定對象及分母待核。[35797300](https://pubmed.ncbi.nlm.nih.gov/35797300/) 加 fusidic acid 僅是加藥結果。[11230611](https://pubmed.ncbi.nlm.nih.gov/11230611/) 的頭蝨判準待核，TMP/SMX 整體暫停。
- [29552066](https://pubmed.ncbi.nlm.nih.gov/29552066/) 的兩項比值用 `ratio_intervals` 保留區間、信賴水準、是否包含 1 和作者判讀。收錄時檢查正值、界限與點估計。宣稱顯著但區間含 1 時須保留原述、來源疑點及追查步驟，不自動判定論文有誤。兩個新增訊號不計入涵蓋。

以 `{"query":"norfloxacin","intent":"interaction","context":{"partner":"tinidazole"}}` 或反向查詢核對未解原因。在開發環境重播產品與增量可用下列指令。

```sh
python scripts/atc3_product_evidence.py lookup BC18654421
python scripts/atc3_product_evidence.py study-delta --batch s90b
```

## s91

用[19 頁歷史收件](architecture/atc3/s91-plan.json)重播 88 筆新增線索，按 PMID 合併成 68 篇，少開 20 次重複報告。四篇缺摘要。加入十二個只差一位的名稱及出版警示後，[共回查 86 篇](architecture/atc3/s91-screen.json)，75 篇有判讀、6 篇暫停、5 篇缺摘要。[四個既有筆記](architecture/atc3/s91-carry.json)來源不變，其餘八個名稱須重讀。仍為 300/459。

[分析內標提示](architecture/atc3/s91-assays.json)按每篇各個藥名查找直接相連的角色詞，保留原摘要 SHA-256 和字元起訖位置（從零起算，不含結尾）。[12227192](https://pubmed.ncbi.nlm.nih.gov/12227192/) 以 metronidazole 為內標，[12602792](https://pubmed.ncbi.nlm.nih.gov/12602792/) 則反向。另三篇為 17520832、20166437、26577375。辨認 I.S. 與原文拼字 standared，單獨的 is 不觸發。沒有提示仍須查實給藥，有提示時也須檢查是否另有給藥組。保留所有線索及出版狀態。

```sh
d=docs/architecture/atc3
python scripts/atc3_reading_batch.py "$d/sweep-114-s88b.json" "$d/sweep-114-s90b.json" "$d/reading-changes-s90b.json" .cache/atc3 --assay-roles "$d/s91-plan-preflight.json"
python scripts/atc3_reading_review.py "$d/triage-114-s90b.json" --cache .cache/atc3 --changes "$d/reading-changes-s90b.json" --preflight "$d/s91-follow-preflight.json" --notes "$d/s91-notes.json"
```

[24624274](https://pubmed.ncbi.nlm.nih.gov/24624274/) 的摘要提到末劑 rocuronium 後 40 分鐘內 TOF 比值恢復至 0.9 以上。[PMC3948443](https://pmc.ncbi.nlm.nih.gov/articles/PMC3948443/) 同一病例兩次手術中，第一次用了逆轉藥，約 55 分鐘時維持在 0.9 以上，第二次是 22 分 30 秒。首次達標與維持不能互換，缺獨立對照。不能從這一病例推定口服 dantrolene 對肌鬆時間沒有影響。另四篇 reserpine 文獻 1142626、4628678、603983、6493145 缺摘要，回查未取得正文，保留題名和追查步驟。

## s92b

[固定分母](architecture/atc3/progress-114-s92b.json)有一位以上夥伴由 321 至 322 席，三位以上仍為 **300/459（65.36%）**，距 414 差 114。去重名稱為 301 與 279 個（共 436 個）。[未滿三位](architecture/atc3/triage-114-s92b.json)分別有 12、10、137 席差一、二、三位。高風險補充名單仍為 10/10。三位以上且原欄位一致 192 席。已達標席次的產品審核範圍不變。

[71 組查詢](architecture/atc3/s92-receipts.json)共 1,973 筆、1,881 篇，383 篇曾出現。兩次未取得收件，兩頁不完整，另有一組詞警示，均未併入。[預檢](architecture/atc3/s92-preflight.json)隔離撤稿 10553822、16790652、30740297。[七項配對](../src/pharmacy_mcp/data/ddi_batches/20270101-s92b.json)有六篇新增原始研究，累計 1,249 對和 1,167 篇。55 項訊號及 9 項終點問題仍開放。[新增 143 筆線索](architecture/atc3/reading-changes-s92b.json)共 89 篇，須逐一核對。

[六個代表品項](architecture/atc3/s92-follow-up.json)各附 TFDA 收件、證號、章節或無文字原因。只保存結構化紀錄，不重複加入達標席次的仿單數。

- [Fusidic acid 與 oxytetracycline](https://pubmed.ncbi.nlm.nih.gov/7880791/) 的慢性眼瞼炎部分交叉試驗，伴酒糟者兩單方及合用症狀改善率依序為 75%、50%、35%。其他病因者的方向不同，缺各層分母和組間檢定。D06A-1 是 20 mg/g 乳膏，不能代入眼部凝膠。保留與 rifampicin 的模型差異，見 [s69](#s69)。
- 查 `{"query":"tenapanor","intent":"interaction","context":{"partner":"cefadroxil"}}`。[28 人交叉試驗](https://pubmed.ncbi.nlm.nih.gov/28432691/) 的 AUC 比值 90% CI 0.906–0.960 不含 1，不能據此斷言臨床重要性。Cmax 上限按摘要保留 103%，[正文](https://pmc.ncbi.nlm.nih.gov/articles/PMC5582369/) 列 102.5%。未能核對一水合型，J01D-3 仿單 PDF 無文字。
- [11361053](https://pubmed.ncbi.nlm.nih.gov/11361053/) 的 linezolid 研究分開 pseudoephedrine HCl 及 phenylpropanolamine HCl。[2653555](https://pubmed.ncbi.nlm.nih.gov/2653555/) 的後者與 oxybutynin chloride 研究有雙單方及合用，但未列各臂變化值。R01B-2 的 DL 標記未核，例品已註銷，PDF 無文字。未指明鹽型的 [10716040](https://pubmed.ncbi.nlm.nih.gov/10716040/) 仍保留在原成分名下。
- [胃酸試驗](https://pubmed.ncbi.nlm.nih.gov/395627/) 的 methscopolamine bromide 與 A03B-3 登記的甲基硫酸鹽分開。[冠脈刺激研究](https://pubmed.ncbi.nlm.nih.gov/16412806/) 依原題收為 methylergometrine maleate，待核異名與途徑。G02A-2 與 oxytocin 的出血指標差異仍未解。
- [牙科加藥](https://pubmed.ncbi.nlm.nih.gov/26325640/) 比較局部 hydralazine HCl 與假注射，麻醉背景含 lidocaine 與 epinephrine。C02D-1 的 031534 證號對應 25 mg 錠，同頁 10 mg 另有證號。第 7.2 節點名 diazoxide，須另查共同暴露，不能將牙科結果用於降壓。

## s93

[依缺少的夥伴數盤點](architecture/atc3/s93-focus.json)，候選指目前檢索規則留下的待判讀篇目。782 篇只涉及 71 個未達標席次。即使這些席次全都補足，也只到 371 席。要達到 414，至少另有 43 席需要新線索。既有候選可能全部不適用，這只是下限。無候選也不能解讀為沒有研究或沒有交互作用。

| 還缺幾位夥伴 | 席次 | 其中沒有待判篇目 |
|---|---:|---:|
| 一 | 12 | 2 |
| 二 | 10 | 1 |
| 三 | 137 | 85 |

[28 頁](architecture/atc3/s93-plan.json)帶來 143 筆新增線索，按 PMID 合併成 89 篇，減少重複開啟 54 次。[十二個差一位的名稱](architecture/atc3/s93-carry.json)有八個可重用原筆記。擴及出版警示後[共回查 103 篇](architecture/atc3/s93-screen.json)，99 篇判讀，15481 與撤稿 30740297 暫停，30809820、39611895 缺摘要。後者為對 38918684 的來函，保留未盲化和主觀終點疑點。[四筆內標](architecture/atc3/s93-assays.json)保留原文位置，僅原文先定義縮寫才辨認「as IS」，避免將動詞當成試驗角色。

- [15823768](https://pubmed.ncbi.nlm.nih.gov/15823768/) 觀察 indinavir 使用者的離體尿液結晶時間。14.7 與 9.9 分鐘相差 4.8 分鐘，摘要報 5.5 分鐘（95% CI 1.5 至 9.5）。須查估計方法、退出者與 escin 製劑，不外推至臨床結石。
- [14976449](https://pubmed.ncbi.nlm.nih.gov/14976449/) 需查 gabexate 介入前後達 ACT 480 秒的 heparin 290 與 260 IU/kg 是儀器估計或實際給藥。[10499652](https://pubmed.ncbi.nlm.nih.gov/10499652/) 同時改變 heparin 方案。兩篇均保留為追查線索。

使用本機留存頁面重播。每次盤點均不改動配對分數。

```sh
d=docs/architecture/atc3
python scripts/atc3_reading_focus.py "$d/progress-114-s92b.json" "$d/sweep-114-s92b.json" "$d/s92b-status.json" .cache/atc3 --extra "$d/s50index-receipts.json"
python scripts/atc3_reading_batch.py "$d/sweep-114-s90b.json" "$d/sweep-114-s92b.json" "$d/reading-changes-s92b.json" .cache/atc3 --assay-roles "$d/s93-plan-preflight.json"
python scripts/atc3_reading_review.py "$d/triage-114-s92b.json" --cache .cache/atc3 --changes "$d/reading-changes-s92b.json" --preflight "$d/s93-follow-preflight.json" --notes "$d/s93-notes.json"
```

## s94

[53 頁完整收件](architecture/atc3/s94-receipts.json)共 1,522 筆，去重後 1,411 篇，464 篇見於舊收件。查詢詞警示或不足應回傳筆數的頁面未採用。[預查](architecture/atc3/s94-preflight.json)加上 `--case-trials` 可找出同時有病例、試驗索引的文獻，也會提示只在摘要提及隨機試驗的病例。後者包括 16921410 尚在進行的另一試驗、40787531 和 42961161 提到欠缺試驗。提示不改變出版狀態和收錄門檻。

[回查 16 篇](architecture/atc3/s94-review.json)，七篇只有存取提示，七篇未取到正文，兩篇從 PubMed Search MCP 的完整檔案讀到末段，另核三筆 ClinicalTrials.gov 登錄。均不加分。

[39606177](https://pubmed.ncbi.nlm.nih.gov/39606177/) 同時有病例和試驗索引。[原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC11600938/)方法和圖二、[NCT03885011](https://clinicaltrials.gov/study/NCT03885011?tab=results) 列出三組隨機試驗。166 人隨機，依試驗計畫分析 160 人，分組人數 52、52、56。終點為給藥一小時後、40 cm 距離近視力改善至少三行。按登錄各時點組別代碼取得達標人數和分母。

| 時點 | Pilocarpine HCl 加 diclofenac sodium | Pilocarpine HCl | Diclofenac sodium 0.006% | 合計分母 |
|---|---:|---:|---:|---:|
| 第 8 天，pilocarpine 0.2% | 10/51 | 12/50 | 10/56 | 157 |
| 第 15 天，pilocarpine 0.4% | 22/51 | 23/49 | 9/56 | 156 |

第 15 天兩個比較分別為複方對 diclofenac（OR 3.664，95% CI 1.646–8.154）和 pilocarpine 對 diclofenac（OR 4.745，95% CI 2.088–10.786）。沒有列出複方對 pilocarpine 的直接檢定。保留分類衝突，追查缺值與各時點可評估分母，勿套用至台灣口服錠。

[36246939](https://pmc.ncbi.nlm.nih.gov/articles/PMC9562347/) 的短期與延長試驗分別登錄 [163 人](https://clinicaltrials.gov/study/NCT02595528) 和 [151 人](https://clinicaltrials.gov/study/NCT02780115)。短期研究未見 oxymetazoline 對近視力字母增益有顯著影響（P=0.4797）。仍須核對開發代號、遮盲和試驗製劑鹽型。不能用後續 1.25% 配方補入前期試驗。

```sh
d=docs/architecture/atc3
python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-s92b.json" "$d/s92b-status.json" "$d/s94-receipts.json" --case-trials
```

試驗重播讀取本機保存的 ClinicalTrials.gov v2 登錄結果。將單一時點的 outcome 交給 `scripts.atc3_preflight.participant_counts`，只接受已公布、單一分層和類別的參與者人數。分母缺漏、重複代碼、事件人數超出分母、未知或相同的比較組別均停止。原始登錄、論文及摘要留在本機。

## s94b

[兩筆初始配對](../src/pharmacy_mcp/data/ddi_batches/20270101-s94a.json)及[同批其餘研究](../src/pharmacy_mcp/data/ddi_batches/20270101-s94b.json)共新增 15 對、15 篇。有些論文含多個研究臂，有些配對含多篇研究。圖譜共 1,264 對，[出版狀態](architecture/atc3/s94b-status.json)可回查 1,182/1,182 篇，未直接命中警示。[待查清單](architecture/audits/ddi-20270101-actions-s94b.json)含 57 組未解訊號與 9 項終點問題。[席次](architecture/atc3/progress-114-s94b.json)至少一位夥伴 322/459，至少三位 300/459，較 s92b 無增減。另有 10/10 個補充名稱至少三位。能逐節對照台灣仿單的三夥伴席次仍為 44，排除來源差異後為 38。

### 兩個雙向查詢都應停止合併結論

- 查 `hydralazine` 與 `propranolol`。[七人研究](https://pubmed.ncbi.nlm.nih.gov/7379440/)的峰值和曲線下面積上升。[六人研究](https://pubmed.ncbi.nlm.nih.gov/6743474/)使用緩釋劑型未見改變，其中三人另試一般劑型時曾觀察到交互作用。須追查劑量、首渡代謝及受試者重疊。[五人試驗](https://pubmed.ncbi.nlm.nih.gov/6849740/)的站立心率反應屬藥效終點。
- 查 `bromhexine` 與 `erythromycin`。[支氣管鏡研究](https://pubmed.ncbi.nlm.nih.gov/4066084/)量得分泌物對血清濃度比上升，[另一研究](https://pubmed.ncbi.nlm.nih.gov/6981522/)的痰液和血中濃度則未見明顯差別。採樣部位、分母和酯型不同。另查[初步報告](https://pubmed.ncbi.nlm.nih.gov/7049878/)是否共用收案。不可由濃度比推論抗生素的臨床療效。

[七項代表品](architecture/atc3/s94-follow-up.json)分開記錄證號、製劑和待查步驟。Prazosin 的四位夥伴仍欠研究用藥鹽型，不能移至 C02C-2。H01B-3 每安瓿含 terlipressin acetate 1 mg，[研究](https://pubmed.ncbi.nlm.nih.gov/1426824/)提及 Glypressin，但劑量標示基準待核。[兩種預處理](https://pubmed.ncbi.nlm.nih.gov/2035442/)在同一批十二人分期使用，不能視作兩藥互相合用。[Thiamine 試驗](https://pubmed.ncbi.nlm.nih.gov/7733128/)的 30 人均在既有 furosemide 治療上隨機加藥，查詢僅回傳 `add_on_only`。另兩篇 [10482308](https://pubmed.ncbi.nlm.nih.gov/10482308/) 與 [23907530](https://pubmed.ncbi.nlm.nih.gov/23907530/)觀察內生性 thiamine 排泄，缺外源合用對照。

[閱讀差異](architecture/atc3/reading-changes-s94b.json)新增 17 筆、移出 1 筆、保留 1,301 筆。重播時以 s92b 為前版，對照 s94b 的 sweep 和 status。兩包研究共用 [s94 預查](architecture/atc3/s94-preflight.json)，依 a、b 順序載入。用 `python scripts/atc3_product_evidence.py study-delta --batch s94b` 核對已達標代表品受影響的研究臂。

## s95

[10 頁](architecture/atc3/s95-plan.json)合併 17 筆新增線索為 [15 篇](architecture/atc3/s95-assays.json)。四篇缺摘要，另有一篇題名警示。舊流程遇到 15322325 的原始摘要與預查刻意留空的摘要雜湊便中止。現在先依收件雜湊與 PMID 驗證各頁，保留題名雜湊、來源和雙向線索，再將警示文章的摘要雜湊和內標提示留空。來源不相符、同一 PMID 版本不一、隔離狀態和預查不一致仍停止。

擴及十二個差一位的名稱後，[共回查 28 篇](architecture/atc3/s95-screen.json)。21 篇完成判讀、兩篇待查題名、五篇缺摘要。[九個既有筆記](architecture/atc3/s95-carry.json)的來源仍相符。重新核對 nicergoline、noscapine 和 thiamine。7733128 由候選移入加藥研究，沒有增加夥伴。38074827 是回溯比較，22707819 和 36929845 是製劑定量。不得由藥名共現推定交互作用。

```sh
d=docs/architecture/atc3
python scripts/atc3_reading_batch.py "$d/sweep-114-s92b.json" "$d/sweep-114-s94b.json" "$d/reading-changes-s94b.json" .cache/atc3 --assay-roles "$d/s95-plan-preflight.json"
python scripts/atc3_reading_review.py "$d/triage-114-s94b.json" --cache .cache/atc3 --changes "$d/reading-changes-s94b.json" --preflight "$d/s95-follow-preflight.json" --notes "$d/s95-notes.json"
```

## s96b

[26 頁以藥名限定標題的完整收件](architecture/atc3/s96-receipts.json)有 1,009 筆，[去重 951 篇](architecture/atc3/s96-preflight.json)，其中 498 篇曾出現。另有四頁詞警示或筆數不全，未採用。[新增四組配對、四篇文獻及一個同篇終點](../src/pharmacy_mcp/data/ddi_batches/20270101-s96b.json)。[圖譜 1,186 篇](architecture/atc3/s96b-status.json)全有收件，當次未命中出版狀態警示。全文回查 21612319 僅取得存取提示，7318177、27500896、26472098 未取得正文。下列結果以 PubMed 摘要為限。

| 固定分母 | 凍結對照 | s94b | [s96b](architecture/atc3/progress-114-s96b.json) |
|---|---:|---:|---:|
| 459 席至少一位 | 34 | 322 | 322 |
| 459 席至少三位 | 10 | 300 | 302 |
| 436 名稱至少三位 | 10 | 279 | 281 |
| 10 個額外高風險名稱至少三位 | 7 | 10 | 10 |

302/459 為 65.80%，距 414 席差 112 席。其中 193 席品項欄位一致。[產品差異](architecture/atc3/product-114-s96b-review.json)包含兩個新增席次和一種原有膠囊的途徑複核。累計 244 份仿單收件，16 份 PDF 無文字，9 份未能由文字核實證號。能逐節比對至少三位夥伴的仍有 44 席，排除未解來源差異後 38 席。

- [21612319](https://pubmed.ncbi.nlm.nih.gov/21612319/) 的 150 人隨機雙盲試驗同時有 azelaic acid 5%、clindamycin 2% 與合用組。舊批保留痤瘡嚴重度指數的初次分類。這次補入十二週總病灶數對兩個單方的比較。兩個方向均回傳同一個 `shared_control_pmid`，不重複計算人數，也無法據此判定協同。七人有不良反應，所報 22% 的分母待查。[27500896](https://pubmed.ncbi.nlm.nih.gov/27500896/) 缺單用 glycolic acid 組，僅列加藥結果。
- [7318177](https://pubmed.ncbi.nlm.nih.gov/7318177/) 共 20 人，研究分別合用多種維生素。作者報告 thiamine 同時給予時未見血漿 vitamin E 變化。未確認該臂人數、途徑、劑量、鹽型及 vitamin E 形式。不能推論反向影響、無交互作用或可安全合用。
- [33161105](https://pubmed.ncbi.nlm.nih.gov/33161105/) 和 [20430500](https://pubmed.ncbi.nlm.nih.gov/20430500/) 只有單一背景治療上加藥的比較。保留原文命名、給藥途徑和比較組，不增加直接夥伴。

在開發環境重播下列查詢。D10A-3 為 200 mg/g 乳膏，仿單第 7 節無資訊。J01F-1 是口服膠囊，不能套用外用研究。A11D-1 兩份 PDF 第一頁均目視確認證號及用法位置，第一份為 100 mg/2 mL，第二份列 thiamine hydrochloride 50 mg/mL。綁定兩份雜湊及頁碼，保留文字抽取的停止狀態。歷史標示不能作為現行用藥指示。

```sh
python scripts/atc3_product_evidence.py lookup-many AC44649321 AC439911G0 NC10004212
python scripts/atc3_product_evidence.py study-delta --batch s96b
```

[閱讀增量](architecture/atc3/reading-changes-s96b.json)新增 51 筆、移出 90 筆。[157 個未達標席次](architecture/atc3/triage-114-s96b.json)按 155 個名稱追查，10 席差一位、10 席差兩位、137 席仍缺三位。

## s97

[15 頁舊檢索](architecture/atc3/s97-plan.json)的 51 筆新增線索依 PMID 合併成 [40 篇](architecture/atc3/s97-assays.json)。加入尚差一位的十個名稱後，[共回查 50 篇](architecture/atc3/s97-screen.json)，46 篇有摘要判讀、15481 保持隔離、三篇缺摘要。[六個既有筆記](architecture/atc3/s97-carry.json)可按雜湊核對，另重看 chlorambucil、dantrolene、nicergoline 和 noscapine。移出本輪的 90 筆仍留在歷史資料。

- 3899033、13248943、34930660 回傳存取提示，13425383 回應不完整。未取得這四篇正文。34930660 的疼痛分數在兩組均列治療後低於治療前，文字卻稱升高。需查時間欄、量尺與勘誤。對照為另一療法，缺兩個單方組。
- 3899033 是 80 位長者的 28 週四組研究，摘要稱 piracetam 與 pentoxifylline 合用組改善最明顯。缺組間估計，尚不能判定協同。3510944 的首次進展與最終進展要分開讀。
- 選用 `--listed` 可檢出文中直接列舉 A、B 與合用的試驗。保留原有出版警示、成分、試驗及共同用藥篩選，提示改變時重開判讀。[對照 s87 的閱讀清單](architecture/atc3/s97-arms.json)共 449 篇、63 個名稱，211 篇無須重讀，238 篇有變化，其中 21 篇優先查單方，另 63 篇移出。此清單與上述 50 篇可能重疊。11489570 的 fluorometholone 是先前用藥，實際比較 timolol maleate、dorzolamide 及兩者合用。24074291 用兩種合併療法和對側眼安慰劑，不能當作雙單方對照。任何提示均不直接計入 302/459。

```sh
d=docs/architecture/atc3
python scripts/atc3_reading_batch.py "$d/sweep-114-s94b.json" "$d/sweep-114-s96b.json" "$d/reading-changes-s96b.json" .cache/atc3 --assay-roles "$d/s97-plan-preflight.json"
python scripts/atc3_reading_review.py "$d/triage-114-s96b.json" --cache .cache/atc3 --changes "$d/reading-changes-s96b.json" --preflight "$d/s97-follow-preflight.json" --notes "$d/s97-notes.json"
python scripts/atc3_control_arms.py "$d/progress-114-s96b.json" "$d/sweep-114-s96b.json" "$d/s96b-status.json" .cache/atc3 --extra "$d/s50index-receipts.json" --previous "$d/s87-arms.json" --listed
```

## s98b

[固定名單](architecture/atc3/progress-114-s98b.json)由 302 升至 303/459（66.01%），距 414 尚差 111 席。至少一位夥伴由 322 升至 324，至少三位且代表品欄位一致由 193 升至 194。另列高風險 10/10。新研究計入成分層，未核准任何產品互換或安全結論。

| Piracetam 夥伴 | 原始研究及可重播結果 | 查詢限制 |
|---|---|---|
| Pentoxifylline | [3899033](https://pubmed.ncbi.nlm.nih.gov/3899033/) 隨機四組，80 人，28 週，合用組認知改善最明顯，伴全血過濾值上升 | 未提供各組差值或合用劑量，不能推論協同 |
| L-carnitine | [26248695](https://pubmed.ncbi.nlm.nih.gov/26248695/) 複方相對單方，劑量校正的 Cmax 比 0.8849（90% CI 0.8119–0.9646），AUC∞ 比 1.0255（1.0062–1.0451） | 每錠強度為 270/330 mg 與 800 mg，未列服用錠數，不能分離製劑和合用成分的效果 |
| Phosphatidylcholine | [3528889](https://pubmed.ncbi.nlm.nih.gov/3528889/) 18 人，三種雙盲交叉方案及重複研究。單用和合用均未見認知顯著改善，合用時血漿膽鹼上升 | Piracetam 每日 2.4 至 9.9 g，未報直接差值，不推論等效或一般卵磷脂的作用 |

以 `query_pharmacy` 查 `{"intent":"interaction","query":"piracetam","context":{"partner":"l-carnitine"}}`，對調兩個名稱亦回傳 `partial`。檢視 `comparison_basis` 和 `ratio_intervals`，比值不是百分數，分母是單方校正值。用 `python scripts/atc3_product_evidence.py lookup AC466811G0` 查[仿單與途徑](architecture/atc3/product-114-s98b-review.json)。台灣 1200 mg 膜衣錠第 7 節無上述三個夥伴的詞彙命中。台灣 L-carnitine 咀嚼錠的舊收件逾時仍保留。

- [6468473](https://pubmed.ncbi.nlm.nih.gov/6468473/) 九位健康男性的 stanozolol 療程，作者報告 antipyrine 動力學未變，缺區間，限人體部分。[16382002](https://pubmed.ncbi.nlm.nih.gov/16382002/) 和 [16645534](https://pubmed.ncbi.nlm.nih.gov/16645534/) 為加藥研究，不計分。後者第 3 組 CGI 列 44.45% 及 P=0.08，但稱顯著，須追回原表、退出者與檢定門檻。[保留 58 組訊號及 9 組終點](architecture/audits/ddi-20270101-actions-s98b.json)。
- [27 頁](architecture/atc3/s98-receipts.json)共 899 筆，[去重 891 篇，454 篇曾見](architecture/atc3/s98-preflight.json)。[1,192 篇圖譜文獻](architecture/atc3/s98b-status.json)在收件時無直接出版警示，不能排除另刊更正。[閱讀增量](architecture/atc3/reading-changes-s98b.json)新增 68 筆、移出 33 筆。新夥伴促使舊收件重新進入清單。
- [原文回查](architecture/atc3/s98-access.json)只收到兩篇存取提示及三篇不完整回應，未將其當作原文。另見 [s97](#s97) 的 3899033。282/436 個名稱有至少三個夥伴。245 份仿單收件形成 284 項比較，27 項來源差異未解，仍僅 38 席在排除差異後有三項比較。

## s99

[16 頁](architecture/atc3/s99-plan.json)合併 68 筆為 [61 篇](architecture/atc3/s99-assays.json)。加上只差一位的十個名稱後，[共核 71 篇](architecture/atc3/s99-screen.json)，69 篇有判讀，15481 保持隔離，30809820 缺摘要。未改變 303/459。

[新舊詞表差異](architecture/atc3/s99-vocabulary.json)使用和配對搜尋相同的名稱集合。先驗證兩次的圖譜、進度與頁面雜湊，再從新增配對找出已在先前收件、夥伴名稱才進入詞表的 PMID。保留兼有新頁與舊頁的文章，不把待核或內標提示算入直接證據。兩個新增名稱為 antipyrine 和 phosphatidylcholine。前者找回五篇。

| PMID | 研究中的角色與下一步 |
|---|---|
| 43552 | 多次 estazolam 後的單次探針。勿把 estazolam 半衰期當成探針數據 |
| 10584978 | Fusidic acid 的 14 天、28 天及對照組，分開探針清除率與代謝物 |
| 11910567 | 肝移植後第七天測肝代謝，四組接受不同液體與免疫抑制劑。未查清分層前不歸因白蛋白 |
| 31408460 | 離體研究的檢測標記，未證明人體合用 |
| 6489432 | Thyroid 描述甲狀腺功能，不能視為甲狀腺製劑 |

```sh
d=docs/architecture/atc3
python scripts/atc3_reading_batch.py "$d/sweep-114-s96b.json" "$d/sweep-114-s98b.json" "$d/reading-changes-s98b.json" .cache/atc3 --assay-roles "$d/s99-plan-preflight.json" --progress "$d/progress-114-s96b.json" "$d/progress-114-s98b.json"
python scripts/atc3_reading_review.py "$d/triage-114-s98b.json" --cache .cache/atc3 --changes "$d/reading-changes-s98b.json" --preflight "$d/s99-follow-preflight.json" --notes "$d/s99-notes.json"
```

第一個命令的 `vocabulary_delta` 另存為 s99-vocabulary，其餘欄位為 s99-assays。輸出只決定閱讀次序。未提供兩份進度時，歷史重播保持原格式。

## s99b

[進度](architecture/atc3/progress-114-s99b.json)從 303 到 304/459（66.23%），至少一位仍為 324 席，至少三位且代表品欄位一致仍為 194 席。436 個成分名稱中有 283 個達三位夥伴。另一份高風險名單仍為 10/10。[剩餘 155 席](architecture/atc3/triage-114-s99b.json)中，10 席只差一位、10 席差兩位、135 席缺首位。距 414 席還差 110 席。

沿用 [s99 的預查](architecture/atc3/s99-follow-preflight.json)，[本批無新檢索頁](architecture/atc3/reading-changes-s99b.json)，移出 38 筆，保留 1,276 筆線索。用同一個 `query_pharmacy` 介面重播 `{"intent":"interaction","query":"estazolam","context":{"partner":"antipyrine"}}`。查 `python scripts/atc3_product_evidence.py lookup AC124581G0` 可見[品項停止條件](architecture/atc3/product-114-s99b-review.json)。

- [43552](https://pubmed.ncbi.nlm.nih.gov/43552/) 只報告多次 estazolam 對單次 antipyrine 動力學沒有顯著影響。17 小時半衰期及 1.84 累積比屬於 estazolam，未填入探針測量。連同 [itraconazole](https://pubmed.ncbi.nlm.nih.gov/12021628/) 與 [remimazolam](https://pubmed.ncbi.nlm.nih.gov/39912572/) 達三位。健保 2 mg 錠在凍結通關資料缺唯一藥證，雙語索引列衛署藥製字第012458號，核實前停止產品對照。
- [10584978](https://pubmed.ncbi.nlm.nih.gov/10584978/) 30 人隨機三組。Fusidic acid 14 天組未見探針變化，28 天組總清除率從 43.0 增至 51.0 mL/min，半衰期從 12.3 降至 9.4 小時。不能把兩組當作相同受試者的時間曲線。酵素活化是作者提出的解釋，不能外推台灣外用製劑或指定同功酵素。
- [35004986](https://pubmed.ncbi.nlm.nih.gov/35004986/) 只比較 vancomycin 與加用 teicoplanin，無獨立 teicoplanin 組，保留 `add_on_only`，不計分。另查 [16645534 和 6468473](architecture/atc3/s99b-access.json) 只收到存取提示，[58 組訊號與九組終點](architecture/audits/ddi-20270101-actions-s99b.json)仍待核對。

## t01b

[固定名單](architecture/atc3/progress-114-t01b.json)從 304 增至 305/459（66.45%），距 414 差 109。至少一位從 324 增至 326，代表品欄位一致且達三位仍為 194。436 個名稱中 284 個達三位，額外高風險名單維持 10/10。[其餘 154 席](architecture/atc3/triage-114-t01b.json)中有 10 席差一位，11 席差兩位，133 席缺第一位。這些數量描述研究涵蓋，不表示已證實有交互作用。

[42 頁收件](architecture/atc3/t01all-receipts.json)經[預查](architecture/atc3/t01all-preflight.json)合併成 1,045 篇，557 篇曾收件，四篇隔離。新出現 [6897933 的版本差異](architecture/atc3/reading-changes-t01b.json)，需對照 N02B-0 和 t01-pharm-r。閱讀清單增加 103 筆、移出 10 筆。檢索式 t01-antother 有 914 字，原先收件後才因敘述欄的長度上限無法封裝。現在 collect 在請求前檢查整批長度，Search.query 可保存至 2,048 字，超過時應在詞組邊界拆查並各留收件。不可截斷查詢或改寫舊頁。研究敘述仍限 800 字。

用 `query_pharmacy` 重播 `{"intent":"interaction","query":"ambroxol hydrochloride","context":{"partner":"peginterferon alfa-2b"}}`，再換成 `roxithromycin`。對照[原始研究條件](../src/pharmacy_mcp/data/ddi_batches/20270101-t01b.json)、[七篇取文結果](architecture/atc3/t01-access.json)及 `python scripts/atc3_product_evidence.py lookup AB318961G0`。

- [17462615](https://pubmed.ncbi.nlm.nih.gov/17462615/) 的 12 人口服四期試驗有兩個單方、分錠合用與複方。摘要未見主要藥動參數顯著差異。等效區間待核。連同 [14512130](https://pubmed.ncbi.nlm.nih.gov/14512130/) 的 loratadine 及下一篇霧化研究共三個夥伴。
- [40355915](https://pmc.ncbi.nlm.nih.gov/articles/PMC12070635/) 量測單次霧化 PegIFNα-2b 的血中濃度與 neopterin，含 180 微克單藥及同量配 ambroxol hydrochloride 15 mg。18 人中 17 人血中藥物低於偵測限。兩組溶液不同，不能分離成分效應或以零值計算暴露比。雙向查詢都保留 `partial`、共同觀察及警示。[台灣品項](architecture/atc3/product-114-t01b-review.json)是 30 mg 口服錠，英文名有 30MG 與 3OMG 的差異。仿單第 7 節僅提類別，未核實具名夥伴。另篇 [39208656](https://pmc.ncbi.nlm.nih.gov/articles/PMC11399695/) 的分組敘述有疑義，保留待核，不計入。
- [6153210](https://pubmed.ncbi.nlm.nih.gov/6153210/) 外用 lindane 後 antipyrine 清除率升高，摘要單位首字元仍待查。[2498398](https://pubmed.ncbi.nlm.nih.gov/2498398/) 的 mitomycin C 組六人平均增加 15.2%（P=0.033），doxorubicin 組五人增加 11.2%（未達顯著）。分別與探針配對，不建立兩種化療藥的合用關係。兩篇都不能直接推算其他受質的變化。

[全圖譜 1,199 篇](architecture/atc3/t01b-status.json)有收件，當次未命中出版警示，後續公告須重查。[差異](architecture/audits/ddi-20270101-t01b.json)新增五對、四篇，[待查清單](architecture/audits/ddi-20270101-actions-t01b.json)保留 58 組訊號和九組終點。無需用模型或四庫模擬補值。

## t02

[12 頁](architecture/atc3/t02-plan.json)涵蓋 t01b 新增的 103 筆線索，對應 [51 篇](architecture/atc3/t02-assays.json)。為重查十個尚缺一位夥伴的名稱，另取 15 頁既有收件，合併後不用再發現同一批 PMID。[逐篇核讀](architecture/atc3/t02-screen.json)共 60 篇，有判讀 57 篇，14050968 和 30809820 缺摘要，15481 的題名警示未解除。五筆新取文回應中，21918658、21931583 和 12666731 未取到正文，14050968 和 15256242 只回存取提示。進度仍為 305/459。

- [21918658](https://pubmed.ncbi.nlm.nih.gov/21918658/) 和 [21931583](https://pubmed.ncbi.nlm.nih.gov/21931583/) 分別有 fusidic acid 配 atorvastatin、simvastatin 的橫紋肌溶解個案。前者亦使用 linezolid，後者仍須查有無直接藥動測量。僅保留個案線索，不能估計發生率。
- [32796211](https://pubmed.ncbi.nlm.nih.gov/32796211/) 及 [34151361](https://pubmed.ncbi.nlm.nih.gov/34151361/) 為離體胎盤灌流。只標出明列為組織狀態標記的 antipyrine 及摘要位置，保留兩個閱讀候選，不計為人體合用。[15256242](https://pubmed.ncbi.nlm.nih.gov/15256242/) 的比值比較不同採樣區室，不能當合用和單用的比值。
- [12666731](https://pubmed.ncbi.nlm.nih.gov/12666731/) 同時加用 trimethoprim/sulfamethoxazole，未見顯著協同。兩個成分的獨立效果均不明。

前次成批核讀以 s98b 為準，中間的 s99b 未增收檢索頁。從兩份凍結清單直接算[跨批差異](architecture/atc3/t02-window.json)，保留移出的 48 筆和新增的 103 筆。可用下列指令重播選頁、核查來源與[待複核名單](architecture/atc3/t02-carry.json)。前三行僅需專案檔案，最後一步需要原收件。四個名稱的舊筆記可重核，另六個須重讀。舊判讀不會自動升為證據。

```sh
d=docs/architecture/atc3
python scripts/atc3_reading_review.py "$d/sweep-114-t01b.json" --changes-from "$d/sweep-114-s98b.json" --delta-only
python scripts/atc3_reading_review.py "$d/sweep-114-t01b.json" --changes-from "$d/sweep-114-s98b.json" --follow-pages "$d/s99-screen.json" "$d/triage-114-t01b.json"
python scripts/atc3_reading_review.py "$d/triage-114-t01b.json" --cache .cache/atc3 --changes "$d/t02-window.json" --preflight "$d/t02-follow-preflight.json" --carry-from "$d/s99-screen.json"
```

離體標記需顯式啟用 `--viability-markers`。未指定時維持早期批次的內標辨識規則，讓 s99 重播仍得到凍結結果。使用本機原收件重播 t02 時執行下列指令。

```sh
python scripts/atc3_reading_batch.py "$d/sweep-114-s99b.json" "$d/sweep-114-t01b.json" "$d/reading-changes-t01b.json" .cache/atc3 --assay-roles "$d/t02-plan-preflight.json" --viability-markers --progress "$d/progress-114-s99b.json" "$d/progress-114-t01b.json"
```

## t03b

[固定 459 席](architecture/atc3/progress-114-t03b.json)中，有夥伴的席次從 326 增至 329，三夥伴仍為 305（66.45%），距 414 差 109。原欄位相符且達三個的有 194 席。以 436 個名稱計，有一個以上的從 305 增至 308，有三個以上的仍為 284。高風險 10/10 另計。[154 席](architecture/atc3/triage-114-t03b.json)中 11 席差一個、13 席差兩個、130 席尚無第一個夥伴。[台灣品項覆核](architecture/atc3/product-114-t03b-review.json)沿用 246 份仿單與 56 席重查，44 席有三項台灣核對，排除未決後有 38 席。284 項比較中保留 27 項差異。

用 `query_pharmacy` 重播 `{"intent":"interaction","query":"nystatin","context":{"partner":"warfarin"}}`，反向亦保留衝突。對照[第一批研究](../src/pharmacy_mcp/data/ddi_batches/20270101-t03a.json)及[第二批研究](../src/pharmacy_mcp/data/ddi_batches/20270101-t03b.json)。

- [21332566](https://pubmed.ncbi.nlm.nih.gov/21332566/) 的 8 人 INR 平均 2.5 升至 10.6，[27901310](https://pubmed.ncbi.nlm.nih.gov/27901310/) 的 30 人由 2.7 至 2.5，[33176127](https://pubmed.ncbi.nlm.nih.gov/33176127/) 的 399 人改變 +0.08（95% CI −0.10 至 +0.25）。選案、調劑、採血時點及族群重疊待查。保留差異，暫不計分。
- 鐵劑 IPC 與 tetracycline HCl 500 mg，[17691587](https://pubmed.ncbi.nlm.nih.gov/17691587/) 測紅血球鐵攝取，[17691588](https://pubmed.ncbi.nlm.nih.gov/17691588/) 測四環黴素吸收速率。各 22 人，不能逕加總。以 `role_scope=endpoint_only` 分開方向。另有 [17691589](https://pubmed.ncbi.nlm.nih.gov/17691589/) 的氫氧化鋁對照。AC46166100 健保 B03AB04 與登錄 B03AB05 並存。兩個夥伴，未見顯著差異不代表安全。
- [17723081](https://pubmed.ncbi.nlm.nih.gov/17723081/) 共 12 名腎移植者。多醣鐵複合物與緩釋硫酸亞鐵分組，各用自己的對照。前者與 mycophenolate mofetil 合用測活性代謝物 mycophenolic acid 的劑量校正 AUC 0–12，對照 43.80，同時給鐵 48.46（p=.065），延後兩小時 53.41（p=.012）。不能由此指定間隔。台灣品項 AC45855100 另核。
- [7352851](https://pubmed.ncbi.nlm.nih.gov/7352851/) 明列 trihexyphenidyl hydrochloride 與 chlorpromazine，21 人雙盲交叉，血中濃度未見差異。AC395971G0 登錄鹽型可核。8730980、1248506、9108644 缺鹽型，未自動對應。[33439748](https://pubmed.ncbi.nlm.nih.gov/33439748/) 和 [23873823](https://pubmed.ncbi.nlm.nih.gov/23873823/) 保留隨機加藥設計，後者 24/25/23 與 50/46 分母分開，均未加分。

[50 次檢索](architecture/atc3/t03all-receipts.json)有 44 頁通過[預查](architecture/atc3/t03all-preflight.json)，排除四頁不全及兩頁警告。1,104 筆中有 992 個 PMID，448 個有舊收件，四個隔離。[跨批](architecture/atc3/sweep-114-t03b.json)共 3,228 頁、45,260 筆、30,203 個 PMID，保留 227 筆版本衝突。[線索](architecture/atc3/reading-changes-t03b.json)增 29、移出兩筆。[圖譜](architecture/audits/ddi-20270101-actions-t03b.json)增七對至 1,289 對，增九篇至 1,208 篇。保留 59 組未決訊號與九組終點。[出版狀態](architecture/atc3/t03b-status.json)在收件時均無直接警示。用 `python scripts/atc3_product_evidence.py study-delta --batch t03b` 查差異。

[15 次全文回應](architecture/atc3/t03-access.json)有四次權利提示、十次不可得，僅 [30618488](https://pmc.ncbi.nlm.nih.gov/articles/PMC6299330/) 可核正文。47 例對 3,871 對照，摘要稱獨立因子，但對照組無 fusidic acid 暴露，原多變項模型無法估計。另算的 OR 1,002（95% CI 54.55 至 18,410）仍有 clindamycin 共用問題，不能套到單一 statin 或台灣乳膏。21918658 與 21931583 仍缺正文。缺分組與混雜資料時停止，模擬無法填補。

## t04

[版本差異](architecture/atc3/t04-conflicts.json)追溯[跨批清單](architecture/atc3/sweep-114-t03b.json)和[出版狀態](architecture/atc3/t03b-status.json)。按收件識別碼回查原頁，核對每個 PMID 的題名、摘要、出版類型和 MeSH 指紋。只讀涉及衝突的頁面，來源清單或雜湊改變即停止。227 篇均保持隔離。

- 179 篇先核收件格式。其中 176 篇的截短片段與完整摘要開頭逐字相符，三篇片段等於摘要。以 [6897933](https://pubmed.ncbi.nlm.nih.gov/6897933/) 為例，N02B-0 和 t01-pharm-r 的題名及出版類型相符，前次只有片段，後次有摘要及 MeSH。不能由相符的開頭推定後文內容。
- 八篇需統一空白字元才符合前段。保留原文指紋，任何數字、大小寫或符號改變均不視為空白差異。另 40 篇缺可比文字，需重新取文。若出現出版警示，先核警示，再查身分、正文與索引。
- 原始版本差異獨立於臨床研究的結果衝突。這份清單不變更圖譜、夥伴數或可適用產品。

[11 頁](architecture/atc3/t04-plan.json)涵蓋[20 篇、29 筆新增候選](architecture/atc3/t04-assays.json)。[追查](architecture/atc3/t04-follow.json)另帶入仍差一位的舊來源，並用 `--extra-page t03-iron` 補入 IPC 的 [17691589](https://pubmed.ncbi.nlm.nih.gov/17691589/)。新增頁只能從凍結清單選取，重複指定或未知識別碼即停止。[五個名稱可比對舊筆記，六個須重查](architecture/atc3/t04-carry.json)。[逐篇判讀](architecture/atc3/t04-screen.json)共 31 篇，29 篇已核讀，30809820 缺摘要，15481 題名警示仍隔離。三夥伴維持 305/459。

[17914310](https://pubmed.ncbi.nlm.nih.gov/17914310/) 的 103 名新生兒分為 50 與 53 人，封管感染相對風險 0.28，摘要未列對照液，無法歸因到單一成分。[1962651](https://pubmed.ncbi.nlm.nih.gov/1962651/) 的尿素為透析指標，另查 epoetin beta 與 heparin 需求的分母。[38540986](https://pubmed.ncbi.nlm.nih.gov/38540986/) 只確認序貫用藥。[27901310](https://pubmed.ncbi.nlm.nih.gov/27901310/) 分開分析兩種抗黴菌藥各自與 warfarin 的關係，無法由此認定兩者合用。詳見[逐篇下一步](architecture/atc3/t04-notes.json)。

在有原收件的環境重播。先對照 [預查](architecture/atc3/t04-plan-preflight.json) 與 [追查預檢](architecture/atc3/t04-follow-preflight.json)，原始文字只存放在本機。

```sh
d=docs/architecture/atc3
c=.cache/atc3
python scripts/atc3_conflict_review.py "$c" "$d/sweep-114-t03b.json" "$d/t03b-status.json"
python scripts/atc3_reading_review.py "$d/sweep-114-t03b.json" --changes-from "$d/sweep-114-t01b.json" --follow-pages "$d/t02-screen.json" "$d/triage-114-t03b.json" --extra-page t03-iron
python scripts/atc3_preflight.py "$c" "$d/sweep-114-t03b.json" "$d/t03b-status.json" "$d/t04-follow.json"
python scripts/atc3_reading_review.py "$d/triage-114-t03b.json" --cache "$c" --changes "$d/reading-changes-t03b.json" --preflight "$d/t04-follow-preflight.json" --notes "$d/t04-notes.json"
```

## t05

[收件](architecture/atc3/t05all-receipts.json)有 43 頁，另兩頁 t05-pena、t05-penb 各僅收到預期 55 筆中的 54 筆，排除。1,364 筆共 1,274 個 PMID，323 個與舊頁重疊，只重讀 3,228 頁中的 207 頁。[預查](architecture/atc3/t05all-preflight.json)隔離四篇。這是核讀清單，三夥伴維持 305/459。

原有 `--case-trials` 只查同一篇病例內的試驗線索。`--compare-cases` 另將同批不同 PMID 依 MeSH 反向索引。兩篇均須有 Humans 標記、可核摘要且未隔離。病例需有 Drug Interactions，試驗需有臨床試驗類型，排除兼具病例標記者。略過常見人口及設計詞後，至少兩項共同索引，其中至少一項要在雙方題名或摘要中以完整詞出現。缺乏索引可能漏查，共同詞可能只是指標。三個病例各查一次即可分流 21 組候選，不因符合條件新增藥對。

|病例與試驗|判讀與下一步|
|---|---|
|[9621803](https://pubmed.ncbi.nlm.nih.gov/9621803/) 與 [12772396](https://pubmed.ncbi.nlm.nih.gov/12772396/)|72 歲病例合用 CoQ10 後 warfarin 反應較弱，停用後恢復。隨機交叉試驗 24 人入組、三人退出，可依 INR 2–4 調整 warfarin。CoQ10 100 mg/day 與安慰劑期幾何平均每週 36.5 與 36.0 mg。保留不一致，查原始調劑、採血與產品。Ginkgo 是另一時段。|
|[19778232](https://pubmed.ncbi.nlm.nih.gov/19778232/) 對 19 篇試驗|兩例同用 simvastatin，分別合用 cyclosporin 或 itraconazole。Ubiquinone 是肌肉檢體指標，不能當作補充劑。另查 [17950797](https://pubmed.ncbi.nlm.nih.gov/17950797/) 實際補充組與遞增 statin 的劑量。|
|[26968599](https://pubmed.ncbi.nlm.nih.gov/26968599/) 與 [19366850](https://pubmed.ncbi.nlm.nih.gov/19366850/)|慢性腎病病例合用 denosumab 和靜脈鐵。另一篇研究靜脈鐵與磷代謝，缺 denosumab 獨立對照，不能推定同一鐵劑或套用口服製劑。|

[九次取文及下一步](architecture/atc3/t05-access.json)有三次可讀正文、三次權利提示、三次不可得。保留摘要和原文的分母及終點。

- [18487480 摘要](https://pubmed.ncbi.nlm.nih.gov/18487480/)與 [PMC2494652 結果 ABP and HR](https://pmc.ncbi.nlm.nih.gov/articles/PMC2494652/)的 24 小時收縮壓變化均為 −3.4 mmHg，但分別報 ±0.09 和 ±0.9。交互項 P=.001，合用與安慰劑比較 P=.010。74 人隨機、69 人完成，八人拒絕監測、七人讀值不足。停止換算區間，查表四與勘誤。
- [41261512](https://pmc.ncbi.nlm.nih.gov/articles/PMC12638730/) 的 doxorubicin 與 cyclophosphamide 療程中，六人完成 300 mg/day CoQ10 交叉比較，未能推及高劑量或心臟保護。[34854403](https://pmc.ncbi.nlm.nih.gov/articles/PMC8641739/) 的 methylcobalamin 試驗從 100 人到 84 人，三組完成數為 26、29、29，缺 pregabalin 和 duloxetine 各自單用的對照。

```sh
d=docs/architecture/atc3
python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-t03b.json" "$d/t03b-status.json" "$d/t05all-receipts.json" --case-trials --compare-cases
```

## t05b

[首批](../src/pharmacy_mcp/data/ddi_batches/20270101-t05a.json)與[第二批](../src/pharmacy_mcp/data/ddi_batches/20270101-t05b.json)連結上節的凍結收件。用 `query_pharmacy` 查 `{"intent":"interaction","query":"ubidecarenone","context":{"partner":"warfarin"}}` 或反查 `warfarin` 和 `coq10`。兩個方向均提示未解條件。新配對可一次帶入隨機試驗及一篇病例，須以試驗為主、來源相異、訊號列出雙方且有追查步驟。病例無法單獨通過這個入口。

[AC40042100](architecture/atc3/identity-114.json) 依 [9621803](https://pubmed.ncbi.nlm.nih.gov/9621803/) 核對 ubidecarenone 和 coenzyme Q10 名稱，[41261512](https://pubmed.ncbi.nlm.nih.gov/41261512/) 核對縮寫。僅適用成分名稱，未逐篇證實氧化還原型態或台灣品項。另查 [10220205](https://pubmed.ncbi.nlm.nih.gov/10220205/) 的可調量 insulin 試驗，不指定胰島素種類。Doxorubicin 與 insulin 各計一位。Warfarin、fenofibrate 兩組未決。[17950797](https://pubmed.ncbi.nlm.nih.gov/17950797/) 的 simvastatin 為加藥研究，[9816194](https://pubmed.ncbi.nlm.nih.gov/9816194/) 的 lovastatin 缺對應隨機對照，均未計分。

[3899678](https://pubmed.ncbi.nlm.nih.gov/3899678/) 分開記錄 smectite 與 diazepam、phenylbutazone。前者峰值降至對照的 91%，達峰時間延長的百分比定義待查，未核礦物型態。[7066165](https://pubmed.ncbi.nlm.nih.gov/7066165/) 分開 activated dimethicone 與制酸複方。[34854403](https://pubmed.ncbi.nlm.nih.gov/34854403/) 的兩個加藥臂共用 methylcobalamin 組，不能將分母加總。

[進度](architecture/atc3/progress-114-t05b.json)從 329 到 330 席有至少一位，至少三位維持 305/459（66.45%），其中 194 席原欄位相符，距 414 差 109。436 名稱中 309 有至少一位，284 有至少三位，另列高風險 10/10。[154 席待查](architecture/atc3/triage-114-t05b.json)中 12 席差一位、13 席差兩位、129 席差三位。[台灣品項](architecture/atc3/product-114-t05b-review.json)仍有 44 席三項核對，排除未決後 38 席。[跨批](architecture/atc3/sweep-114-t05b.json)3,271 頁共 46,624 筆，31,154 篇中 227 篇版本差異維持隔離。[新增 15 筆線索](architecture/atc3/reading-changes-t05b.json)待分流。[出版狀態](architecture/atc3/t05b-status.json)1,219 篇收件未直接命中警示，[1,300 對](architecture/audits/ddi-20270101-actions-t05b.json)中保留 61 組訊號及九組終點。用 `python scripts/atc3_product_evidence.py study-delta --batch t05b` 查差異。

## t06

[十篇、15 筆候選](architecture/atc3/t06-assays.json)用已核對的藥證名稱，比對本輪目標成分。僅將完整吻合的夥伴詞另列在 `alias_review.check_formulation`。不移除鹽型、數字或原候選。其餘 13 筆保留於 `other_leads`。兩組都保留隔離理由且不計分。

[19281730](https://pubmed.ncbi.nlm.nih.gov/19281730/) 比較兩種膠囊，[42278649](https://pubmed.ncbi.nlm.nih.gov/42278649/) 依序比較傳統製劑與特殊醫療用途食品。Ubidecarenone 和 CoQ10 在這兩篇均不構成獨立用藥。[40827177](https://pubmed.ncbi.nlm.nih.gov/40827177/) 同時加入三個成分，不能將差異歸因到其中之一。[逐項核讀](architecture/atc3/t06-screen.json)含十二個差一位的名稱，22 篇中 20 篇有判讀，30809820 缺摘要，15481 仍隔離。[九個名稱可沿用舊筆記，三個須重查](architecture/atc3/t06-carry.json)。無新增計分。

```sh
d=docs/architecture/atc3
python scripts/atc3_reading_batch.py "$d/sweep-114-t03b.json" "$d/sweep-114-t05b.json" "$d/reading-changes-t05b.json" .cache/atc3 --assay-roles "$d/t06-plan-preflight.json" --viability-markers --progress "$d/progress-114-t03b.json" "$d/progress-114-t05b.json" --split-aliases
```

## t07b

**台灣 AC40042100 的第 4 節禁忌列服用 warfarin 者不宜使用。** [衛署藥製字第040042號仿單](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第040042號)第 1 節為 ubidecarenone 10 mg 糖衣錠，第 7 節無資訊。印載 NEQ-PI-J200708-v02，未確認核准版次。2027-01-01 取得的[第 4、5、7、8、11 節指紋](architecture/atc3/t07-warnings.json)與[品項](architecture/atc3/product-114-t07b.json)使用相同原件。文字命中先供核讀，經核對的產品限制另列在 `label_stops`。用 `query_pharmacy` 查 `{"intent":"interaction","query":"warfarin","context":{"partner":"coq10"}}` 或反查。原試驗與病例仍未解，不能解除產品限制，不能擴大至所有抗凝血藥。

查 `{"intent":"interaction","query":"ubidecarenone","context":{"partner":"l-carnitine"}}` 得兩篇四組研究。分開兩種單用、合用與各自對照。這一對只計一次，未推定協同、臨床可替代性或台灣製劑等效。

- [30157357](https://pubmed.ncbi.nlm.nih.gov/30157357/) 的 262 人分派至 CoQ10、L-carnitine、合用及維生素 B1 組，依序 63、62、63、74 人。合用後活動力及前向運動比例高於其餘各組。懷孕率 30.0% 和 6.8% 僅比較合用與 B1，未核分析分母。僅取得摘要。見[第一批](../src/pharmacy_mcp/data/ddi_batches/20270101-t07a.json)。
- [41509099 原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC12777869/)表一列 200 人分派、174 人完成。依上述順序，末組為安慰劑，分別完成 43、42、44、45 人。表二前向運動比例治療後均值為 34.91%、29.43%、38.52%、25.84%。不能從組內前後差異或整體檢定推定每個成對比較成立。精液量的組內 P 值均大於 .05。見[第二批](../src/pharmacy_mcp/data/ddi_batches/20270101-t07b.json)及[取文紀錄](architecture/atc3/t07-access.json)。
- [兩席的研究途徑](architecture/atc3/product-114-t07b-review.json)分開核對。A16A-1 咀嚼錠原仿單逾時保留，不能從 10 mL 反推強度。另一篇雖列每日用量，未確認途徑。

[17 次搜尋](architecture/atc3/t07all-receipts.json)中 12 頁通過[預查](architecture/atc3/t07all-preflight.json)，一頁有檢索詞警示，四頁回傳數不足。453 筆、403 個 PMID，151 篇重見，重讀 63 頁。[合併清單](architecture/atc3/sweep-114-t07b.json)共 3,283 頁、47,077 筆、31,406 篇，保留 227 篇版本差異。[線索](architecture/atc3/reading-changes-t07b.json)增三筆、移出八筆，移出不代表已解。[出版狀態](architecture/atc3/t07b-status.json)1,221 篇都有收件且當次未直接命中警示。[1,301 對](architecture/audits/ddi-20270101-actions-t07b.json)保留 61 組訊號及九組終點。

[固定分母](architecture/atc3/progress-114-t07b.json)至少三位由 305 至 306/459（66.67%），其中原欄位相符由 194 至 195。至少一位維持 330 席。436 個名稱中 285 個達三位，另列高風險 10/10。距 414 席尚差 108。[153 席](architecture/atc3/triage-114-t07b.json)中 11 席差一位、13 席差兩位、129 席差三位。仿單收件 247 份，284 項比較保留 27 項差異。44 席有三項台灣核對，排除未決後 38 席。

```sh
d=docs/architecture/atc3
python scripts/atc3_warning_sections.py .cache/atc3/pklabels "$d/t07-warning-plan.json" .cache/atc3/t07-replay.json --contraindications
python scripts/atc3_product_evidence.py lookup AC40042100
python scripts/atc3_product_evidence.py study-delta --batch t07b
```

## t08

[第 4 節盤點](architecture/atc3/t08-section4.json)以 t07b 的 306 個達三位夥伴席次為範圍，搜尋各席已收及待釐清的夥伴。232 席用原收件，56 席按最後一次待重取紀錄、來源及藥證比對重取檔，18 席無收件。308 份檔案中 64 份其他格式待查。244 份可核禁忌標題、原檔雜湊、藥證及第 7 節雜湊，234 份未命中夥伴名稱，10 份命中 13 筆。搜尋可能漏掉類別、別名或不同語言，無命中不表示可併用。A16A-1 的 VC00006100 原逾時仍留存，重取後第 7 節為未知，第 4 節未命中 CoQ10，無從核實試驗製劑對應性。

[逐筆核對](architecture/atc3/t08-section4-review.json)含七筆具名限制、三筆過敏史，及下列三種必須保留條件的案例。

- AC373441G0 的 aspirin 與 methotrexate 限每週至少 15 mg 的 methotrexate，不能去掉週劑量。
- BC23374100 的 valsartan 與 aliskiren 限糖尿病或 GFR 低於 60 mL/min/1.73 m²。不可換成 CrCl。
- AC44366100 的 clarithromycin 與 midazolam，第 4.4 節禁止合用且未分途徑，第 7 節另述靜脈給藥監測。保留差異，查版本與途徑前不做放行判斷。

三筆夥伴名只在第 4 節命中。其中 AC40042100 的 warfarin 已有產品警示。AC30466100 的 aspirin 和 AC414881G0 的 theophylline 都是過敏史。收錄檔只存指標、摘要判讀及下一步，這批沒有新增執行期規則。以下需有對應的本機收件及未使用的輸出路徑。

```sh
PYTHONPATH=src python scripts/atc3_contraindications.py t07b .cache/atc3/pklabels .cache/atc3/s76tw .cache/atc3/t08-replay.json
```

[沿用清單](architecture/atc3/t08-carry.json)比較 t05b 至 t07b，移出八筆，另有[三筆新線索](architecture/atc3/t08-assays.json)。[判讀](architecture/atc3/t08-notes.json)保留 PMID 20655118 水環境、2592737 甲狀腺功能、2732119 離體比較的排除依據。[閱讀佇列](architecture/atc3/t08-screen.json)追蹤 11 個僅差一位的名稱及 14 篇文章，12 篇已讀，15481 暫緩，30809820 缺摘要。無新增可計分藥對，維持 306/459。

## t09

[30 次查詢中的 27 頁](architecture/atc3/t09all-receipts.json)共 1,142 筆，1,102 個 PMID，623 個重見。[三頁回傳不足](architecture/atc3/t09-incomplete.json)另存來源與下一步。[預查](architecture/atc3/t09all-preflight.json)對照前批 3,283 頁，重讀 418 頁。29804469 標示撤稿，不能用來補鋅和維生素 E 的缺口。

[登錄號分組](architecture/atc3/t09-links.json)只看已核摘要的完整 NCT 編號。同一篇同一編號重複出現只保留一次。九個編號連到多篇，25 個僅一篇。七篇提到多個編號，五篇隔離，28 篇缺摘要。共用編號只提示可能有關，仍應逐一核對計畫、主要分析與次分析的受試者是否重疊。

例見 [NCT04641195](https://clinicaltrials.gov/study/NCT04641195)。[研究計畫](https://pubmed.ncbi.nlm.nih.gov/36038172/)與[結果](https://pmc.ncbi.nlm.nih.gov/articles/PMC10407567/)的登錄號一致，兩篇均列於登錄文獻，可用[核對輸入](architecture/atc3/t09-link-plan.json)重播[登錄比對](architecture/atc3/t09-registered.json)。計畫與登錄列 zinc gluconate，論文結果列 zinc，40 mg 的標示基準待查。研究目標 700 人，實際 181 人，合用 44、單用 D₃ 46、單用鋅 48、安慰劑 43 人。期末有資料 156 人，表二與表三主要終點各 132 人。登錄收案數只能核總數。論文的分組與各終點仍須看原表。

[六筆取文判讀](architecture/atc3/t09-access.json)包含 pilocarpine HCl 的 8524578。摘要在報告縮瞳劑效果前截斷，原文未取得。另見 39351495 的硒酵母未確認單一硒化合物，10102147 的醋酸鋅不能轉給葡萄糖酸鋅。分組與取文不增加涵蓋率。

本機需有對應的 PubMed 收件與登錄回應。省略最後的 `--plan` 及其參數可只列跨篇候選。收件變更、藥名或分組不符就停止。

```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/atc3_registration_links.py .cache/atc3 "$d/t09all-receipts.json" "$d/t09all-preflight.json" --plan "$d/t09-link-plan.json"
```

## t09b

以 `query_pharmacy` 查 `{"intent":"interaction","query":"zinc gluconate","context":{"partner":"vitamin d3"}}`，反向查詢亦可。對照[原文結果第 1–5 段與表二、三](https://pmc.ncbi.nlm.nih.gov/articles/PMC10407567/)及[結構化資料](../src/pharmacy_mcp/data/ddi_batches/20270101-t09a.json)。

- 181 人隨機分組，133 人基線有症狀，主要終點分析 132 人。保留差一人的原因待核。鋅相對無鋅的緩解時間 HR 為 0.94（95% CI 0.67–1.33），D₃ 相對無 D₃ 為 0.92（0.66–1.30）。兩者皆為主效應。作者稱未見交互作用，補充表 8、9 的交互項估計待核。未達預定 700 人，不推定等效或安全。
- 改查 `ferrous sulfate` 得 `add_on_only`。[23661841](https://pubmed.ncbi.nlm.nih.gov/23661841/) 中兩組孕婦均補鐵，初期 ferritin ≤20 μg/L 者加鋅的血色素調整後平均增幅多 0.6 g/dL，P=.039。[原始研究摘要](../src/pharmacy_mcp/data/ddi_batches/20270101-t09b.json)未提供各亞組人數。PMC3645177 未取得可核正文。缺鋅單用對照，不計入獨立夥伴。

[圖譜差異](architecture/audits/ddi-20270101-t09b.json)新增兩對和兩篇，累計 1,303 對、1,223 篇。[出版狀態](architecture/atc3/t09b-status.json)當次均有收件且未直接命中警示。保留 61 組訊號與九組待核終點。[台灣仿單差異](architecture/atc3/product-114-t09b-review.json)無新增核定對照，原 27 項差異保留。

[固定 459 席](architecture/atc3/progress-114-t09b.json)中至少一位 330，至少三位 306（66.67%），其中原欄位一致 195。A12C-1 從一位至兩位，不外推至 A12C-2 硫酸鋅。[153 席未達](architecture/atc3/triage-114-t09b.json)中差一位與差兩位各 12 席，129 席尚無夥伴。距 414 席差 108。[跨批合併](architecture/atc3/sweep-114-t09b.json)共 3,310 頁、48,219 筆、31,885 個 PMID，227 篇有版本差異。[增量](architecture/atc3/reading-changes-t09b.json)44 筆候選不計分。

## t10

[本次 44 筆新候選](architecture/atc3/t10-assays.json)按 PMID 合併為 24 篇，少讀 20 次，仍保留每組方向。[前批筆記](architecture/atc3/t10-carry.json)中七筆可逐一對照摘要雜湊，五個名稱需重看。[全部判讀](architecture/atc3/t10-notes.json)涵蓋 12 個缺一位的名稱及新增線索，共 36 篇。34 篇有摘要判讀，15481 暫緩，30809820 缺摘要。[追查清單](architecture/atc3/t10-screen.json)不改變 306/459。

- [39582498](https://pubmed.ncbi.nlm.nih.gov/39582498/) 以 tinidazole 作分析內標。加上辨識括號內單一藥名、逗號和質量濃度的條件後，從漏判變為標出原摘要字元區間 [632, 671)。單有藥名及濃度、並列第二藥名或每日用量都不觸發。標記只供核讀，仍要查是否另有臨床暴露。
- [6987521](https://pubmed.ncbi.nlm.nih.gov/6987521/) 的 59 名兒童有 65 個合用療程。既往 prednisone 治療與後續合用無法直接視為同期獨立對照。
- [42682735](https://pubmed.ncbi.nlm.nih.gov/42682735/) 中 epoetin alfa 與碳酸鈣出現十筆潛在交互作用。尚缺病人實際結果及各藥對原始研究，不能當成十件傷害事件。
- [28343659](https://pubmed.ncbi.nlm.nih.gov/28343659/) 的 NCT02346188 為氧化鋅及富馬酸亞鐵四組試驗。即使有兩個單方和合用組，鹽型不同，不能補 A12C-1。

使用 `scripts/atc3_reading_batch.py` 的 `--assay-roles` 加上 [t10-plan-preflight](architecture/atc3/t10-plan-preflight.json)、`--viability-markers --split-aliases` 和 t07b、t09b 兩份進度。以 `t08-screen.json` 生成後續追查時附 `--extra-page t09-nct`，用於追蹤已核對的葡萄糖酸鋅試驗。

## t11

[九組登錄與 20 篇報告](architecture/atc3/t11-registry.json)都能在登錄關聯文獻找到。這些連結標示 DERIVED，只作報告定位。四組有公布結果，第一期間起始人數加總均與實收總數相符。五組沒有公布結果，其中 NCT01629550 列 2400 人卻未填收案類型。[逐篇判讀](architecture/atc3/t11-registry-plan.json)另記下一步。各組均不另計夥伴或累加人數。

| 試驗 | 研究報告核對 | 停止條件 |
| --- | --- | --- |
| [FIREFISH](https://clinicaltrials.gov/study/NCT02913482) | [第一部分](https://pubmed.ncbi.nlm.nih.gov/33626251/) 4 與 17 人，[第二部分](https://pubmed.ncbi.nlm.nih.gov/36244364/) 41 人。[五年報告](https://pubmed.ncbi.nlm.nih.gov/42385757/) 回顧 62 人，55 人進入延伸期，52 人完成。 | 樞紐劑量分析 58 人。無從推定 risdiplam 與另一藥合用效果。 |
| [ELEVATE-TN](https://clinicaltrials.gov/study/NCT02475681) | [28.3 個月](https://pubmed.ncbi.nlm.nih.gov/32305093/)和[74.5 個月](https://pubmed.ncbi.nlm.nih.gov/40198878/)兩次追蹤均列 535 人。177 人接受 chlorambucil 加 obinutuzumab，另兩組各 179 人。 | 其餘為 acalabrutinib 單用或加 obinutuzumab。不能從三組數目推斷有 chlorambucil 和 obinutuzumab 各自的單用組。 |
| [CLEAN](https://clinicaltrials.gov/study/NCT01629550) | [計畫](https://pubmed.ncbi.nlm.nih.gov/23782845/) 2400 人、4800 支導管。[分派](https://pubmed.ncbi.nlm.nih.gov/26388532/) 1181 與 1168 人，導管 2547 與 2612 支。 | 人數、器材數和預定人數各有不同意義。 |

有本機登錄與 PubMed 收件時可重播。登錄號、來源雜湊、文獻清單或起始組別不符須重核，不能把缺報當零人。

```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/atc3_registry_reports.py .cache/atc3 "$d/t09all-receipts.json" "$d/t09all-preflight.json" "$d/t11-registry-plan.json"
```

## t11b

`query_pharmacy` 試用 `{"intent":"interaction","query":"cisatracurium besylate","context":{"partner":"dexamethasone"}}`。藥名和夥伴可互換。回傳 `resolution=unknown`、空的 `claims` 與 `research`。僅下列五個明列的配對可在沒有既有結果時取得 `formulation_lead`。依 `pmid` 對照研究原名與給藥途徑，不得將其當作鹽型已核實。其他鹽型、單藥、機制和比較查詢不自動展開。

| 指定藥名與夥伴 | 研究結果 | 限制 |
| --- | --- | --- |
| cisatracurium besylate 與 dexamethasone | [28367286](https://pmc.ncbi.nlm.nih.gov/articles/PMC5370301/) 117 人分組，37 人排除。早給、誘導前及手術結束三組起效中位數依序為 520、562.5、586.5 秒。 | 摘要及結果第三段人數為 30、22、28，表一、表二和結果第六段為 30、28、22。保留分母與排除偏差，停止加權推算。 |
| cisatracurium besylate 與 nitrous oxide | [20718983](https://pmc.ncbi.nlm.nih.gov/articles/PMC2931508/) 表一兩組各 35 人，笑氣相對空氣的穩態輸注速率均差 −0.005 mg/kg/h，95% CI −0.014 至 0.003。 | 理想體重、閉環 90% 阻斷，未見顯著差異不推定等效。 |
| pilocarpine HCl 與 dapiprazole | [7557512](https://pubmed.ncbi.nlm.nih.gov/7557512/) 60 位健康志願者各一眼，合用較各單方快縮瞳。 | 未列絕對時間。背景另有兩種散瞳藥。 |
| pilocarpine HCl 與 UF-021 | [8109466](https://pubmed.ncbi.nlm.nih.gov/8109466/) 10 人 20 眼，各時點未見顯著差異，合併測量值後顯著。 | 先單用後合用，不能當 20 個獨立受試者。 |
| trazodone hydrochloride 與 viloxazine | [40360261](https://pmc.ncbi.nlm.nih.gov/articles/PMC12951733/) 25 人隨機，24 人至少完成一期。相對 viloxazine，合用總睡眠時間差 22.3 分鐘，95% CI −1.4 至 46.0。 | 缺 trazodone 單用。P 值摘要 <.065、正文 =.065，對安慰劑的 AHI4 差值分別 10.5 和 10.4。保留差異，不拿安慰劑比較代替加藥效果。 |

[取文紀錄](architecture/atc3/t11-access.json)另列 25960848 使用 prednisolone 的回溯資料，與 6987521 的 prednisone 不可合併。[28 頁收件](architecture/atc3/t11all-receipts.json)1,079 筆，[預查](architecture/atc3/t11all-preflight.json)共 1,027 篇、559 篇重見，[另兩頁](architecture/atc3/t11-incomplete.json)分別有警示或收件不足。合併 3,338 頁、49,298 筆、32,353 篇，227 筆版本差異。[53 筆新候選](architecture/atc3/reading-changes-t11b.json)另查。

[圖譜](architecture/audits/ddi-20270101-t11b.json)新增五對和五篇，共 1,308 對、1,228 篇，[出版狀態](architecture/atc3/t11b-status.json)均有收件且當次無直接警示。未解訊號由 61 增至 62，九組終點及 27 項仿單差異保留。[代表品項](architecture/atc3/progress-114-t11b.json)的 M03A-2、N07A-2 和 N06A-1 各維持一、二、二位夥伴。至少三位 306/459（66.67%），其中 195 席原欄位一致，距 414 尚差 108。[153 席待查](architecture/atc3/triage-114-t11b.json)，差一位及差兩位各 12 席，其餘 129 席尚無夥伴。

## t12

[新增 53 筆方向](architecture/atc3/t12-assays.json)依 PMID 合併為 41 篇。七筆同時列 cisatracurium besylate 和 cisatracurium，先核明成分名稱與鹽型，另外 46 筆續看比較組。原始 53 筆仍在 records，含原有方向及警示。相同成分名與特定鹽型不算兩個獨立夥伴。這項閱讀提示不更動別名表、查詢鍵或配對分數。

[逐篇判讀](architecture/atc3/t12-notes.json)包括 336116 三種時程都有 prednisone，1102806 與 6897633 涉及酯劑，15652374 為製劑檢測，均不能取得獨立夥伴。[沿用紀錄](architecture/atc3/t12-carry.json)標出九筆可核對筆記。加上僅差一位的 12 個名稱，[追查 53 篇](architecture/atc3/t12-screen.json)共 48 篇有摘要判讀、15481 保持隔離，四篇缺摘要。達標維持 306/459。

- [498163](https://doi.org/10.1016/s0305-7372%2879%2980024-9) 和 [498164](https://doi.org/10.1016/s0305-7372%2879%2980025-0) 取文只有存取提示。[6658243](https://pubmed.ncbi.nlm.nih.gov/6658243/) 未取得可核正文或 DOI。追原刊的各組處方與分母。
- [30809820](https://pubmed.ncbi.nlm.nih.gov/30809820/) 為 noscapine 相關通信。兩次收件均為權限提示。PubMed Search SDK 的 NCBI PMC 回應也未提供可用正文。待核通信及所引病例的共同用藥、INR 和停藥經過。

本機重播需具備相應 PubMed 收件。使用 `--flag-salt-overlap` 時須同時提供已核對的進度及別名分流。只比對明列的名稱形式。其他鹽、複方和類別名不由這項提示確認身分。

```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/atc3_reading_batch.py \
  "$d/sweep-114-t09b.json" "$d/sweep-114-t11b.json" \
  "$d/reading-changes-t11b.json" .cache/atc3 \
  --assay-roles "$d/t12-plan-preflight.json" --viability-markers \
  --split-aliases --flag-salt-overlap \
  --progress "$d/progress-114-t09b.json" "$d/progress-114-t11b.json"
```

## t13b

[凍結 459 席重算](architecture/atc3/progress-114-t13b.json)從初始 10 席、上批 306 席到 307 席（66.88%）有至少三位獨立研究夥伴，距 414 差 107。331 席至少一位，196 席兼具登記欄位相符和三位夥伴。436 個名稱中 286 個達三位。另列的高風險 10 個皆達標。[152 席待查](architecture/atc3/triage-114-t13b.json)中 11 席差一位、13 席差兩位、128 席尚無直接夥伴。分類和檢索完成度不代表個別藥證或仿單已確認。

[32 頁檢索](architecture/atc3/t13all-receipts.json)經[增量比對](architecture/atc3/t13all-preflight.json)取得 1,355 個 PMID，其中 570 個曾收件，3 個隔離。另存[四頁查詢警示](architecture/atc3/t13-incomplete.json)。[12 項取文紀錄及下一步](architecture/atc3/t13-access.json)以雜湊綁定回應，含無法取得全文者。[圖譜差異](architecture/audits/ddi-20270101-t13b.json)新增四篇五對，累計 1,313 對。[出版狀態](architecture/atc3/t13b-status.json)涵蓋圖譜 1,232 篇，當次收件無標記，後續勘誤仍須追查。保留 [62 組未解訊號](architecture/audits/ddi-20270101-actions-t13b.json)。

以共用查詢 `intent=interaction` 查 `zinc gluconate`，依次傳入下表的 `context.partner`。[PMID 1739083](https://pubmed.ncbi.nlm.nih.gov/1739083/) 的同一批 9 名透析者和 11 名對照口服元素鋅 50 mg，測一、二小時血清鋅增量。兩組內均呈下列結果，摘要無 AUC 原值。

| 夥伴 | 試驗條件 | 相對單用鋅的兩小時增量 AUC |
|---|---|---|
| calcium acetate | 3 g，元素鈣 750 mg | 顯著降低 |
| calcium carbonate | 2 g，元素鈣 800 mg | 未見顯著差異 |

[研究條件](../src/pharmacy_mcp/data/ddi_batches/20270101-t13a.json)共用一篇 PMID，不能重複計算受試者、外推所有鈣鹽或推算間隔時間。用 `python scripts/atc3_product_evidence.py lookup AC22960100` 回查[代表品項](architecture/atc3/product-114-t13b-review.json)。每錠葡萄糖酸鋅三水合物 78 mg 相當於鋅 10 mg，第 4、7 節無資訊。A033686100 缺獨立交互作用章節，AC367941G0 第 7 節提及毛地黃及四環素，未核對到鋅。累計 248 份初始仿單收件，另有 61 份重取。284 項產品對照含 27 項來源差異，44 席達三項，排除差異後 38 席。缺載和未顯著均不能證明安全。

[另三篇](../src/pharmacy_mcp/data/ddi_batches/20270101-t13b.json)保留原文身分與終點。1871327 的 methyltestosterone 預處理未顯著改變 apomorphine 誘發的 GH 峰值，dopamine 是受體名稱的一部分。6831825 的硫酸亞鐵後 penicillamine 濃度為空腹的 35%，未確定對映體或具體百分比終點。6481720 則明列 D 型與 probenecid 的排泄結果，併用亞群人數待查。代表碼 X000210100 缺定位，M01C-1 仍為零。模擬無法補足這些身分及來源缺口。

用 `python scripts/atc3_product_evidence.py study-delta --batch t13b` 查各受影響健保碼。[閱讀差異](architecture/atc3/reading-changes-t13b.json)新增 31 筆方向候選並移出 7 筆，保留原批供回查。

## t14

[閱讀批次](architecture/atc3/t14-assays.json)把 31 筆新增方向候選合為 25 篇，不必對六筆重複方向另取原文。[續查紀錄](architecture/atc3/t14-carry.json)另列 11 個只缺一位夥伴的成分，九筆可依來源摘要核實，15481 的出版警示和 30809820 的權限提示仍需追查。[36 篇逐項原因和下一步](architecture/atc3/t14-notes.json)及[結果](architecture/atc3/t14-screen.json)含 23 篇已核讀、12 篇缺摘要、1 篇暫停。無新增計分，維持 307/459。

以下指令在原收件快取可用時重播。保留來源雜湊和題名或摘要的字元位置，從零起算，終點不含。以相同文獻的其他段落另有給藥為反例，標記不能刪除候選、解除隔離或證明未併用。

```sh
d=docs/architecture/atc3
python scripts/atc3_reading_batch.py "$d/sweep-114-t11b.json" "$d/sweep-114-t13b.json" \
  "$d/reading-changes-t13b.json" "$PHARMACY_ATC3_CAPTURE_DIR" \
  --assay-roles "$d/t14-plan-preflight.json" --viability-markers \
  --split-aliases --flag-salt-overlap --flag-mentions \
  --progress "$d/progress-114-t11b.json" "$d/progress-114-t13b.json"
```

三篇出現提示。1871327 的 dopamine 在受體名稱內，實際給藥為 apomorphine。1425889 的 plasma protein 屬結合試驗，兩個藥名都保留，但未證明輸入血漿蛋白。11302598 的銀鹽乳膏不能直接掛到 sulfadiazine 單方。14048552 尚無摘要，四筆方向線索共用同一篇，先查 desipramine 各搭配哪一種藥和對照組。4595634 須核實不同劑量下的單方與合用資料。

## t14-access

[取文清單](architecture/atc3/t14-requests.json)根據已驗證的 t14-screen 產生。12 篇缺摘要中，30809820 已有兩次權限提示，另 11 篇各取一次。15481 有警示，暫停處理。清單本身不連網，供 PubMed Search MCP 的 `get_fulltext` 使用。初次追查後要先比對[補取紀錄](architecture/atc3/t14-recovery.json)，避免重送同一份歷史清單。

```sh
d=docs/architecture/atc3
python scripts/atc3_reading_review.py "$d/triage-114-t13b.json" \
  --cache "$PHARMACY_ATC3_CAPTURE_DIR" --changes "$d/reading-changes-t13b.json" \
  --preflight "$d/t14-follow-preflight.json" --notes "$d/t14-notes.json" --missing-requests
```

七篇未取得正文。14048552、14345228、4595634 回傳存取提示，不能用成功狀態當全文。[35381679 的全文](https://pmc.ncbi.nlm.nih.gov/articles/PMC8980652/)可從病例與方法第 2 項及結果第 1 項核對。74 人回溯研究中，20 人單用 cyclosporine A，40 人加 stanozolol，14 人加 danazol。兩種雄性素分屬不同組，不能列為彼此的併用夥伴。保留首次缺摘要狀態和後續 XML 雜湊。其餘 11 篇仍待原刊，未增加涵蓋率。

## t15b

[37 頁收件](architecture/atc3/t15all-receipts.json)包含移除未辨識詞後的四頁重查。[比對](architecture/atc3/t15all-preflight.json)共 1,476 個 PMID，489 個曾收件，3 個隔離。[九頁缺筆或警示](architecture/atc3/t15-incomplete.json)未用於計分。[十項取文結果](architecture/atc3/t15-access.json)中，六項加入[研究圖譜](architecture/audits/ddi-20270101-t15b.json)。五項綁定 XML 結果段落，24573971 僅核摘要。

| PMID | 研究條件與觀察 | 保留限制 |
|---|---|---|
| 25097735 | ephedrine 預處理後 cisatracurium 平均起效 151.2–155.4 秒，對照 224.6 秒 | 摘要另稱 70 秒，待核是否指時間差 |
| 23115682 | ketamine 預處理組 84.9 秒，對照 112.7 秒 | 另兩組有分次給予肌鬆劑，須分開解讀 |
| 40295922 | esketamine 試驗四組起效時間整體 P＝0.068 | 四個數值僅列三個組名，不依序分配 |
| 22977750 | remifentanil 組插管條件改善，肌鬆起效差異未顯著 | 背景 propofol 單位在摘要與方法分別為 μg/kg 和 mg/kg |
| 24573971 | 特定預處理條件下 propofol 注射疼痛較少 | 無絕對發生率，lidocaine 為另一組 |
| 25729623 | 鼻噴 ciclesonide 加 levocetirizine 未見額外療效 | 方法同列三臂與四組，實列三組。一人用藥分派錯誤，分開療效與安全分析 |

核對 [t15a](../src/pharmacy_mcp/data/ddi_batches/20270101-t15a.json)、[t15b](../src/pharmacy_mcp/data/ddi_batches/20270101-t15b.json) 及[逐項後續查核](architecture/audits/ddi-20270101-actions-t15b.json)。查 `cisatracurium besylate` 與 `remifentanil` 時，`formulation_lead.source_disputed` 為真，`resolution` 維持 `unknown`。查 `levocetirizine dihydrochloride` 與 `ciclesonide` 也保留此界線。研究提及 Xyzal，仍需核實相同地區和期間的製劑。四個新疑義均不能以模擬或常見劑量代替原始紀錄。

[固定分母](architecture/atc3/progress-114-t15b.json)維持 307/459，距 414 差 107。N01A-2 有七位夥伴，BC22868238 仍缺唯一藥證。M03A-2、R06A-2 未增加指定鹽型夥伴。[閱讀差異](architecture/atc3/reading-changes-t15b.json)新增 32 筆。[1,238 篇圖譜文獻](architecture/atc3/t15b-status.json)均有收件，當次無出版標記。全圖譜 1,319 對保留 66 組未決訊號和九項待查終點。

## t16

[32 筆新方向合為 24 篇](architecture/atc3/t16-assays.json)，另覆查 11 個僅差一位夥伴的名稱。[逐篇判讀](architecture/atc3/t16-notes.json)和[重播結果](architecture/atc3/t16-screen.json)保留 31 篇已核讀、3 篇缺摘要及 1 篇暫停。13666023 與 30809820 只有存取提示，14351853 未取得正文，15481 的警示未解除。27889883 中 bromelain 與 chymotrypsin 在不同複方組，不能把兩個方向當共同給藥。

### 下一輪該往哪裡找

[固定 459 席](architecture/atc3/progress-114-t15b.json)有 307 席達三位夥伴，距 414 差 107。[152 席分組](architecture/atc3/t16-focus.json)及[未核實的名稱變體](architecture/atc3/t16-variants.json)使用同一版檢索清單。[夥伴缺詞數](architecture/atc3/t16-gaps.json)排除已查夥伴、衝突及出版警示後，對各席按不同夥伴詞計數。假設每個候選詞都可對應獨立且有證據的夥伴，取所需詞數最少的 107 席，可估計最低搜尋缺口。

| 檢索範圍 | 已有足夠候選詞的未達標席 | 至少須補新詞的席數 | 至少須補的席次與夥伴詞組合 |
|---|---:|---:|---:|
| 原名 | 52 | 55 | 132 |
| 原名與未核實變體 | 71 | 36 | 81 |

這是限定詞表下的樂觀估計，無法推算尚需多少篇論文。3,407 頁共有 34,125 個不同 PMID，227 個有版本歧異。在尚缺三位且兩種詞表均無候選的 63 席，另以[歷次檢索詞](architecture/atc3/t16-terms.json)找回 23 席的 160 篇候選。須核對實際暴露。以 1962651 為例，urea 是透析清除指標，heparin 需求另有九人分析，和清除研究重疊四人，不能把兩項都計為夥伴。

```sh
d=docs/architecture/atc3
python scripts/atc3_partner_gap.py "$d/progress-114-t15b.json" "$d/sweep-114-t15b.json" \
  "$d/t15b-status.json" "$d/t16-focus.json" "$d/t16-variants.json"
python scripts/atc3_term_recovery.py "$d/progress-114-t15b.json" "$d/sweep-114-t15b.json" \
  "$d/t15b-status.json" "$d/t16-focus.json" "$d/t16-variants.json" "$d/t16-gaps.json" \
  "$PHARMACY_ATC3_CAPTURE_DIR" --extra "$d/s50index-receipts.json"
```

## t16-delta

從 repo 根目錄執行下列指令，利用已凍結的兩次回查結果產生[逐篇差異](architecture/atc3/t16-term-delta.json)，無須重取摘要。兩次的代表品項身分基線不同時停止。

```sh
d=docs/architecture/atc3
python scripts/atc3_term_delta.py "$d/s65-terms.json" "$d/t16-terms.json"
```

160 篇中有 96 篇新進這份回查清單，一篇既有文獻因配對改變而重開。其餘 63 篇的題名、摘要雜湊及候選相同，即使命中不同檢索頁也不重排，減少 39.4% 的本輪待讀筆數。這個比例只衡量候選量，未量測工時或 token。待讀的 97 篇含 34 篇 riboflavin 線索。前批另有 144 篇移出此範圍，不能推定已解決。若原文版本與候選同時改變，先核實來源。

[17309451](https://pubmed.ncbi.nlm.nih.gov/17309451/) 新出現 clindamycin 與 zinc acetate 的詞彙配對。摘要的 73 人組用 clindamycin phosphate 加 benzoyl peroxide，75 人組用 erythromycin 加 zinc acetate。即使摘要未改，也必須重新判讀新配對，不能把這兩組合併為共同給藥。

## t17-review

[逐篇判讀](architecture/atc3/t17-review.json)將 97 篇增量連回[原檢索頁](architecture/atc3/t17-archive.json)。兩篇進入證據判讀，18 篇需查方法，十篇缺摘要，24 篇須區分治療組或時序，42 篇屬背景資料，一篇已收錄。這些是人工初篩決定，不計入 459 席。從根目錄用本機收件重播，缺判讀、來源異動、前置攔截或不同基線都會停止。重播確認資料對應，醫學解讀仍須覆核。

```sh
d=docs/architecture/atc3
python scripts/atc3_term_review.py "$d/t16-term-delta.json" "$d/t17-archive-preflight.json" \
  "$d/t17-review.json" "$PHARMACY_ATC3_CAPTURE_DIR"
```

14 次全文請求中七次只有存取提示，六次無正文。唯一可讀片段為 [25582578](https://pubmed.ncbi.nlm.nih.gov/25582578/)，兩組各 60 人均用 mesalazine。另給 diosmectite 或安慰劑，八週緩解人數 41 對 30，26 週為 38 對 26。這個設計缺少單用 diosmectite 組，無法由緩解人數判定吸收機制。另見 [1962651](https://pubmed.ncbi.nlm.nih.gov/1962651/)，兩組各九人有四人重疊，七人 heparin 需求上升，平均增幅 24.3% 的分母待查。

## t17b

[固定名單](architecture/atc3/progress-114-t17b.json)由初始 10 席、前批 307 席增至 308/459（67.10%），距 414 席還差 106。331 席有至少一組，197 席同時有三組及相符的登錄欄位。按名稱為 287/436，另列高風險 10/10。[未滿三組的 151 席](architecture/atc3/triage-114-t17b.json)中，11 席缺一、12 席缺二、128 席缺三。先追 11 席的第三個夥伴，同時擴充零證據項。

| 優先成分 | 直接研究夥伴及 PMID |
|---|---|
| Imatinib mesylate | acetaminophen 21219400、ketoconazole 15138710、rifampin 14605865 |
| Tamsulosin HCl | finasteride 25465944、mirabegron 24755125、paroxetine 21496064 |
| Oxytocin | calcium chloride 25935422、dexmedetomidine 35524415、ergometrine maleate 18333937、phenylephrine 19741494 |

[歷史回查四篇](../src/pharmacy_mcp/data/ddi_batches/20270101-t17a.json)與[本輪六篇](../src/pharmacy_mcp/data/ddi_batches/20270101-t17b.json)共新增十對。查詢時使用 `intent="interaction"` 及 `context={"partner": "sodium bicarbonate"}` 配 `mitomycin c`。反向查詢保留相同疑義。開發環境可重播以下查詢。

```sh
python scripts/atc3_product_evidence.py lookup BC28315229
python scripts/atc3_product_evidence.py study-delta --batch t17b
```

- L01D-3 保留 antipyrine [2498398](https://pubmed.ncbi.nlm.nih.gov/2498398/)，新增 Futraful [3929692](https://pubmed.ncbi.nlm.nih.gov/3929692/)、glycylpressine [1907826](https://pubmed.ncbi.nlm.nih.gov/1907826/) 與 hyaluronidase [3083122](https://pubmed.ncbi.nlm.nih.gov/3083122/)。胃癌術後追蹤年期不同，不重複計人。後者為 20 人膀胱灌注研究，30 及 60 分鐘血清吸收未見差異，無法解答局部復發率。台灣[衛部藥輸字第028315號](architecture/atc3/product-114-t17b-review.json)第 3 節須區分一般注射和膀胱灌注，第 7 節類別警語不能直接指派給這四對。產品層維持 284 項對照，排除來源差異後有 38 席達三項。
- [PMC5707085 表四](https://pmc.ncbi.nlm.nih.gov/articles/PMC5707085/#T4)口服 sodium bicarbonate 與未服的尿中 MMC 為 305.3 對 285.3 μg/mL（P＝0.6057），降解物與活性藥物比值為 0.06 對 0.10（P＝0.0005）。本文及表四對 6.46 和 6.50 的 pH 分組不同，收案 26 人而表四兩欄各標 23。另有 [38721511](https://pubmed.ncbi.nlm.nih.gov/38721511/) 的回溯與隨機分組描述並存。這兩對均保留待核。
- [15230343](https://pubmed.ncbi.nlm.nih.gov/15230343/) 的注射疼痛改善不能取代 48 小時尿排泄結果。四水合物身分待核。[18806105](https://pubmed.ncbi.nlm.nih.gov/18806105/) 的 retinol 和 riboflavin 合用組只報相對共同背景的血紅素增幅，不能由此證明協同。[16391577](https://pubmed.ncbi.nlm.nih.gov/16391577/) 的葉酸單用及合用之間未見顯著差異，保留作者對減弱效果的假說。

[32 頁合格檢索](architecture/atc3/t17all-receipts.json)及[五頁不完整紀錄](architecture/atc3/t17-incomplete.json)分開保存。[17 次取全文](architecture/atc3/t17-access.json)中十次不可得、六次存取提示，一篇取得可核 XML。[跨批差異](architecture/atc3/reading-changes-t17b.json)新增 38、移出 96、未變 1,463 筆閱讀方向。[出版狀態](architecture/atc3/t17b-status.json)可追至 1,248/1,248 篇的收件，僅代表當時版本。[待查清單](architecture/audits/ddi-20270101-actions-t17b.json)保留 68 組訊號及九項終點。

## t18

[151 席缺口](architecture/atc3/t18-gaps.json)中，即使原名的候選都能通過，仍至少 55 席需要其他線索。加上未核實名稱的樂觀情境，仍需為至少 36 席找到合計 81 個新的席次與夥伴組合。此為檢索缺口的下限，尚未驗證的名稱不計分。實際仍為 308/459，距 414 席差 106。

[38 筆新方向](architecture/atc3/t18-assays.json)去重為 26 篇，另核對 11 席僅差一位的既有研究。[合計 37 篇](architecture/atc3/t18-screen.json)中，29 篇有摘要判讀、七篇缺摘要，一篇保留攔截。[檢索詞回查](architecture/atc3/t18-terms.json)的 181 篇有 160 篇與前批同版且同候選，減少 88.4% 的本輪待讀篇數。[新增 21 篇](architecture/atc3/t18-review.json)分為 12 篇背景、七篇不同組別或治療時段、兩篇缺摘要。兩條查詢路徑各自去重。這次 11 次全文請求均未取得可用正文。

- [8285198](https://pubmed.ncbi.nlm.nih.gov/8285198/) 依透析器使用史分 14 人及 10 人，使用 EPO 前後的 heparin 平均需求分別從 6,693 到 7,659 和 5,538 到 6,918 IU/次。
- [2688711](https://pubmed.ncbi.nlm.nih.gov/2688711/) 的 20 人以透析方式隨機分派，九個月後高通量及一般組的 heparin 需求分別增加 10% 和 16%。兩篇都未確認 EPO 亞型，不能拿來補 [1962651](https://pubmed.ncbi.nlm.nih.gov/1962651/) 的分母，亦不能據此推定抗凝調整量。

從根目錄重播。每一步先選可涵蓋最多剩餘篇目的歷史頁，並列時依頁面代碼排序，不保證最少頁數。產生空清單時略過前置檢查。前置檢查仍會查重疊收件的版本差異，本次[三頁](architecture/atc3/t18-archive.json)覆蓋全部 21 篇。

```sh
d=docs/architecture/atc3
python scripts/atc3_term_delta.py "$d/t16-terms.json" "$d/t18-terms.json" --pages
python scripts/atc3_preflight.py "$PHARMACY_ATC3_CAPTURE_DIR" "$d/sweep-114-t17b.json" \
  "$d/t17b-status.json" "$d/t18-archive.json"
python scripts/atc3_term_review.py "$d/t18-term-delta.json" "$d/t18-archive-preflight.json" \
  "$d/t18-review.json" "$PHARMACY_ATC3_CAPTURE_DIR"
```

## t19-short

[五頁詳細結果缺筆](architecture/atc3/t17-incomplete.json)都有對應的 PubMed 簡略清單。[重查紀錄](architecture/atc3/t19-short.json)保留原頁及窄查的雜湊、觀測時間、排除 PMID 與收件。簡略清單多出的 [32119434](https://pubmed.ncbi.nlm.nih.gov/32119434/) 及 [32809438](https://pubmed.ncbi.nlm.nih.gov/32809438/) 符合 PubMed 書籍篩選。[32491699](https://pubmed.ncbi.nlm.nih.gov/32491699/) 題名標註 Archived，書籍篩選未命中，出版類型仍待核。

每頁僅排除該頁缺筆的 PMID，五頁保留原 245 筆命中（含跨頁重複），題名與摘要均相同。另取得 [19143877](https://pubmed.ncbi.nlm.nih.gov/19143877/)，為化療貧血患者接受 epoetin alfa 的開放研究，未核實可分離的單一夥伴。epoetin 窄查取得 80/168，仍受筆數上限限制。原頁維持不完整，所有窄查另存，不直接加入圖譜。

從根目錄執行，第一步及第三步使用安裝 PubMed Search MCP 0.12.0 的 Python。離線已有收件時直接執行最後一步。更新時使用新批號與獨立的本機暫存。若簡略清單缺少原 PMID、來源總筆數異動、縮小查詢後漏掉舊文或題名及摘要不同，停止並查版本。

```sh
c="$PHARMACY_ATC3_CAPTURE_DIR"
source_file=docs/architecture/atc3/t17-incomplete.json
python scripts/atc3_short_page.py summaries "$source_file" "$c" t19
python scripts/atc3_short_page.py plan "$source_file" "$c" t19 > "$c/t19-replay-plan.json"
python scripts/ddi_update.py collect "$c/t19-replay-plan.json" "$c/hits"
python scripts/atc3_short_page.py report "$source_file" "$c" t19
```

## t19-years

[原查詢](architecture/atc3/t19-short.json)的 epoetin 窄查回傳 80/168。用相同查詢加上發表日期條件，分成五頁，各取得 23、66、56、13 和 12 筆。[重播紀錄](architecture/atc3/t19-years.json)共 170 筆，21450214 與 28203295 各出現兩次。按 PMID 合併並逐一核對重複篇目的題名及摘要雜湊後，保留原頁 80 篇及另外 88 篇。總數相符只代表本次查詢對帳結果，仍須核對各研究的實際給藥、研究設計和獨立性。

年份參數依序為每個時段首年及最後一個時段的結束界線，結束界線當年不包含在內。任一子頁達不到總數時再細分。如已經是單年，須按研究條件另立查詢。若原頁篇目消失、重複文獻版本不一致或去重筆數與原總數不符就停止。不覆寫前批收件。從根目錄用包含 PubMed Search MCP 0.12.0 的 Python 收件，離線時只需最後一行。

```sh
c="$PHARMACY_ATC3_CAPTURE_DIR"
set -- docs/architecture/atc3/t19-short.json t19-epo-listed t19-epoy 1900 2000 2006 2011 2017 2028
python scripts/atc3_year_pages.py "$@" > "$c/epo-year-plan.json"
python scripts/ddi_update.py collect "$c/epo-year-plan.json" "$c/hits"
python scripts/atc3_year_pages.py "$@" --cache "$c"
```

[另兩頁缺筆](architecture/atc3/t19-partial.json)以相同的簡略清單流程[分開追查](architecture/atc3/t19s-short.json)，兩頁窄查均保留原詳細回應。30969664 符合書籍篩選，32491699 仍待核。此處不計入三夥伴門檻。

## t19b

[固定分母](architecture/atc3/progress-114-t19b.json)起始 10/459，上批 308/459，本批 **309/459（67.32%）**。至少一位研究夥伴 332 席，額外高風險 10/10 另計。三位夥伴且登錄欄位相符 197 席。[尚未達標](architecture/atc3/triage-114-t19b.json)的 150 席共 148 名稱，其中 11 席差一位、12 席差兩位、127 席差三位。達到 414 席至少還要讓 105 席達標。研究數、產品對照及可臨床適用性須分開解讀。

- C02A-3 保留 [9040452](https://pubmed.ncbi.nlm.nih.gov/9040452/) 的 clopamid 對照。[7951520](https://pubmed.ncbi.nlm.nih.gov/7951520/) 短期組 36 人接受 reserpine 兩週後，metyrapone 引發的三日尿中 17-OHCS 增量由 58.4 降至 45.9 mg/m²。[1264468](https://pubmed.ncbi.nlm.nih.gov/1264468/) 報告 propranolol 預處理後的胃酸及胃液量下降，未給該組人數。[台灣品項](architecture/atc3/product-114-t19b-review.json) A012836100 已註銷，無仿單連結。反向查 AB091021G0 第 7 節可見心搏過緩及低血壓警示，胃分泌研究無法量化此風險。產品對照共 285 項，27 項未解來源差異，排除後 38 席達三項。
- Sorafenib 合用外用尿素的三篇加用試驗一併保存。[25667293](https://pubmed.ncbi.nlm.nih.gov/25667293/) 相對不使用乳膏的支持照護，十二週任一級手足皮膚反應較少。[33039810](https://pubmed.ncbi.nlm.nih.gov/33039810/) 使用安慰乳膏對照，第二週重症比例較低，累積比較未達顯著。[34910380](https://pmc.ncbi.nlm.nih.gov/articles/PMC9327657/) 八週發生密度 HR 1.03（95% CI 0.55–1.95）。批次須逐篇綁定不同 PMID、終點、原文位置與研究條件，保留差異及追查步驟。不合併效果量或計為直接夥伴。
- [頭皮光動力治療](https://pmc.ncbi.nlm.nih.gov/articles/PMC13211894/) 的摘要及正文對螢光、疼痛及皮膚反應的 P 值歸屬不同。[臉部試驗](https://pmc.ncbi.nlm.nih.gov/articles/PMC12585119/) 使用不同配方，不能代為裁決。[Capecitabine 研究](https://pmc.ncbi.nlm.nih.gov/articles/PMC11831840/) 的摘要、正文與表二人數不合，保留三版本。另收 [sunitinib 14 人濃度比較](https://pubmed.ncbi.nlm.nih.gov/38626661/) 及 [epoetin beta 加用試驗](https://pubmed.ncbi.nlm.nih.gov/27229713/)，前者的皮膚反應 P 值不能指派給血漿濃度，後者未分離兩成分作用。

[61 頁檢索](architecture/atc3/t19all-receipts.json)去重後共 1,997 篇，904 篇曾收件。[五頁不完整](architecture/atc3/t19-incomplete.json)另存。[19 次全文追查](architecture/atc3/t19-access.json)十篇不可得、五篇存取提示、四篇另核 XML。[跨批閱讀差異](architecture/atc3/reading-changes-t19b.json)新增 129、移出 70、未變 1,431 筆，30704023 出現版本差異。[出版狀態](architecture/atc3/t19b-status.json)涵蓋圖譜 1,258 篇，僅限收件當時。[待查](architecture/audits/ddi-20270101-actions-t19b.json)保留 71 組訊號及九項終點。

```sh
d=docs/architecture/atc3
python scripts/atc3_preflight.py "$PHARMACY_ATC3_CAPTURE_DIR" "$d/sweep-114-t17b.json" "$d/t17b-status.json" "$d/t19all-receipts.json" --case-trials --compare-cases
python scripts/atc3_product_evidence.py lookup-many A012836100 AB091021G0
python scripts/atc3_product_evidence.py study-delta --batch t19b
```

## t20

[新線索](architecture/atc3/t20-assays.json)包含 129 個藥對方向、81 個 PMID。另回查十一個只差一位夥伴的成分。[92 篇的閱讀紀錄](architecture/atc3/t20-screen.json)中 79 篇有初篩判讀、11 篇缺摘要、兩篇暫停。18 次新取文有十次不可得、六次存取提示、兩次預覽。缺摘要的十一篇均保留取得結果及追查方式。此次沒有新增計分，仍為 309/459。

用 `--draft-notes` 一次帶入各 PMID 的全部新增方向、摘要雜湊、各來源頁指紋，附上次仍差一位夥伴的研究。舊摘要指紋變更時清除舊的全文取得紀錄連結，舊檔保留。新研究若要代替舊案，須逐項對照當批 preflight 收件與成分。未填的判讀及下一步會阻止驗收。閱讀後才將 `pending_review` 改為 `reviewed`。有警示及缺摘要者分別維持 `hold` 或 `missing_abstract`。任何狀態都不直接建立交互作用。

```sh
d=docs/architecture/atc3
set -- "$d/triage-114-t19b.json" --cache "$PHARMACY_ATC3_CAPTURE_DIR" \
  --changes "$d/reading-changes-t19b.json" --preflight "$d/t20-follow-preflight.json"
python scripts/atc3_reading_review.py "$@" --carry-from "$d/t18-screen.json" --draft-notes
python scripts/atc3_reading_review.py "$@" --notes "$d/t20-notes.json"
python scripts/atc3_reading_review.py "$@" --notes "$d/t20-notes.json" --missing-requests
```

- [1843801](https://pubmed.ncbi.nlm.nih.gov/1843801/) 的 20 人中 dantrolene 與 bromocriptine 各單用兩人、合用四人。摘要未列各組獨立結果，須核對起始嚴重度及事件原表。[36721808](https://pubmed.ncbi.nlm.nih.gov/36721808/) 的皮膚穿透試驗使用大鼠。[43088807](https://pubmed.ncbi.nlm.nih.gov/43088807/) 對照帕金森病背景治療，無法確認合併藥物隨時間變化及依從性。
- [缺口重算](architecture/atc3/t20-gaps.json)顯示，即使採用所有未核實的名稱，也至少還要為 36 席找出 81 個新的席次與夥伴組合，才能到 414。這是樂觀下界。對缺三個新名稱的 63 席另行[查找名稱](architecture/atc3/t20-terms.json)，23 席查到線索。182 篇中 181 篇的來源及候選配對不變。[唯一新增的 26900268](architecture/atc3/t20-review.json) 將 terlipressin 和 dopamine 加 furosemide 分置兩臂，albumin 兩臂均用，不能將不同臂藥物配對。

## t21b

[固定分母](architecture/atc3/progress-114-t21b.json)由基線 10/459、上批 309/459 增至 **310/459（67.54%）**，其中 198 席登錄欄位相符。至少一位夥伴 332 席，額外高風險 10/10 分列。[餘下 149 席](architecture/atc3/triage-114-t21b.json)中 11 席差一位、11 席差兩位、127 席差三位。離 414 席仍差 104 席。

重讀[七頁既有檢索](architecture/atc3/t21-archive.json)，從摘要中的預處理及有無合用條件找出兩篇原始人體試驗。兩篇全文取得結果都是存取提示，以下依摘要判讀。[追查紀錄](architecture/atc3/t21-review.json)列出另外五篇未增計原因，包括分屬不同臂、歷史對照、劑量與時序不一致。

| A06A-3 研究 | 可重播的結果 | 停止條件 |
| --- | --- | --- |
| [loperamide，7766747](https://pubmed.ncbi.nlm.nih.gov/7766747/) | 30 名健康受試者的研究。10 mg bisacodyl 在一般及 loperamide 減慢通過的兩階段，結腸通過時間縮短至各自對照的 23% 及 31%。 | 分母基準不同。未核實兩階段差異檢定、各臂人數或途徑。 |
| [misoprostol，2335275](https://pubmed.ncbi.nlm.nih.gov/2335275/) | 平行試驗 30 人接受 10 mg bisacodyl 灌腸。事先以 400 μg misoprostol 灌腸未防止深部隱窩損傷。 | 未取得深部損傷分組數。四人時程子組不能加到總人數，不推論口服作用。 |
| [digoxin，1981783](https://pubmed.ncbi.nlm.nih.gov/1981783/) | 既有研究，11 人同時給藥與先給 digoxin 兩小時的結果不同。 | 摘要未核實台灣品項。仿單強心配醣體警示涉及電解質狀態，不能代替血中濃度比較。 |

[台灣 BC256961G0](architecture/atc3/product-114-t21b-review.json) 為 5 mg 腸溶糖衣錠，第 7 節沒有逐一列出上述三個名稱。產品層仍有 285 項對照，其中 27 項來源差異，排除後 38 席達三項。[閱讀清單異動](architecture/atc3/reading-changes-t21b.json)移出 11 筆、未變 1,549 筆，未刪除歷史紀錄。[出版標記回查](architecture/atc3/t21b-status.json)涵蓋 1,260 篇收件，後續更正仍需追蹤。

```sh
d=docs/architecture/atc3
python scripts/atc3_preflight.py "$PHARMACY_ATC3_CAPTURE_DIR" "$d/sweep-114-t19b.json" "$d/t19b-status.json" "$d/t21-archive.json"
python scripts/atc3_product_evidence.py lookup BC256961G0
python scripts/atc3_product_evidence.py study-delta --batch t21b
```

## t22

[39 個先前有上限的查詢](architecture/atc3/t22-extension.json)沿用原式，將 SDK 回傳上限增加到 100。每一頁都找回原來的 PMID，且其題名與摘要均相同。相對各自原頁多出的 PMID 去重後為 1,141 個，其中 500 個已在其他搜尋收件。相對完整舊檔新增 **641** 個。[重新收件](architecture/atc3/t22-receipts.json)合計去重 2,419 篇，[預檢](architecture/atc3/t22-preflight.json)另查歷史版本、出版標記及病例重疊。此步無臨床計分。

從專案根目錄以本機收件重播。前兩個位置參數為基線及新批號，其後為原查詢 ID。只產生收件計畫時移除 `--cache`，另選新批號，交由 PubMed Search MCP 的 `ddi_update.py collect` 收件。要送交預檢時加上 `--receipts`，僅匯出已重現的頁面。

```sh
d=docs/architecture/atc3
set -- $(python -c 'import json,sys; print(*json.load(open(sys.argv[1]))["parents"])' "$d/t22-extension.json")
python scripts/atc3_page_extension.py "$d/sweep-114-t21b.json" t22 "$@" --cache "$PHARMACY_ATC3_CAPTURE_DIR"
python scripts/atc3_preflight.py "$PHARMACY_ATC3_CAPTURE_DIR" "$d/sweep-114-t21b.json" "$d/t21b-status.json" "$d/t22-receipts.json" --case-trials --compare-cases
```

原收件被更動或查詢式不符時停止。新頁有缺筆、警告、原文更版、同數換篇或總數改變時，分開保留該頁指紋及原因，其他完整頁可繼續。原查詢超過 100 篇則[分年重查](#t19-years)。

## t22b

[固定分母](architecture/atc3/progress-114-t22b.json)從起始 10/459、上批 310/459 增至 **312/459（67.97%）**。332 席至少有一位研究夥伴，200 席達三位且登錄欄位相符。額外高風險 10/10 另計。[未達三位](architecture/atc3/triage-114-t22b.json)的 147 席共 145 個名稱，差一位與兩位各十席，另 127 席仍缺三位。離 414 席尚差 102 席。

[6689446](https://pubmed.ncbi.nlm.nih.gov/6689446/) 在人體眼部比較 2–10% 尿素溶液。兩個夥伴共用一篇原始研究。取得的摘要未報分母、逐臂數值及統計檢定，無法證明等效或安全。

| 查詢 `urea` 搭配 | 摘要所述反應 | 對照台灣產品時的限制 |
| --- | --- | --- |
| `pilocarpine hcl` | 不同尿素濃度下未觀察到縮瞳作用改變 | BC23548100 是口服錠，不能套用眼部試驗 |
| `homatropine hydrobromide` | 散瞳反應受負向影響，最大反應與尿素濃度的關係較明顯 | AUC 是瞳孔直徑隨時間的積分，並非血藥濃度 |

**A020892343 為皮膚用乳膏，禁止用於眼內、眼周或黏膜。** [仿單第 3.4.7–3.4.8 節的核對](architecture/atc3/product-114-t22b-review.json)綁定品項、證號、劑型、含量和原件雜湊。兩對均停止外推。產品層仍為 285 項對照，排除 27 項來源差異後有 38 席達三項。

[韓國四臂研究](https://pmc.ncbi.nlm.nih.gov/articles/PMC6832362/)的十味方與 otilonium bromide 合用、兩單方和雙安慰劑各分派 20 人。表四分析 75 人，主要症狀分數第八週 P=0.867、第十二週 P=0.265。第十二週腹痛為次要終點。合用組欄頭 20 人但緩解 8 人標為 44.44%，不自行更正。[計畫表一](https://pmc.ncbi.nlm.nih.gov/articles/PMC5719308/)的蓮子部位為 Fruit，結果表二列 Seed。每日原料克數與每包萃取用量分開保留。查 `otilonium bromide` 與 `samryungbaekchul-san` 可見未解訊號，整對不計分，不將單味藥拆成夥伴。

[13 篇追查](architecture/atc3/t22-review.json)逐篇保存回應指紋、取得狀態與後續工作。[3406237](https://pubmed.ncbi.nlm.nih.gov/3406237/) 的九名患者接受靜脈 L-tryptophan，trazodone 未見增強泌乳激素反應，鹽型不明，不能補入 N06A-1。[新舊閱讀方向](architecture/atc3/reading-changes-t22b.json)增加 45、移出 136、未變 1,413 筆。[1,263 篇出版標記回查](architecture/atc3/t22b-status.json)僅反映收件當時。[未解清單](architecture/audits/ddi-20270101-actions-t22b.json)含 72 組訊號及九項終點。

```sh
d=docs/architecture/atc3
python scripts/atc3_preflight.py "$PHARMACY_ATC3_CAPTURE_DIR" "$d/sweep-114-t21b.json" "$d/t21b-status.json" "$d/t22-archive.json"
python scripts/atc3_product_evidence.py lookup-many A020892343 BC23548100
python scripts/atc3_product_evidence.py study-delta --batch t22b
```

## t23

[增量審讀](architecture/atc3/t23-screen.json)比較上一次逐篇閱讀的 t19b 和 t22b。45 筆新增方向按 PMID 合成 28 份來源，保留舊頁、摘要雜湊及每個方向。再帶回十筆差一位夥伴的個案。[審讀註記](architecture/atc3/t23-notes.json)共 38 篇，其中三篇缺摘要，15481 仍須查原刊。七次新取文回應無可判讀正文，權限訊息不作證據。肝移植後補充人白蛋白對 tacrolimus 的[隨機研究](https://pubmed.ncbi.nlm.nih.gov/18089356/)須再核對劑量與濃度，未見顯著差異不能判定等效。

[詞彙追查](architecture/atc3/t23-review.json)比對 190 篇，182 篇不變，只重讀八篇新線索。[7470183](https://pubmed.ncbi.nlm.nih.gov/7470183/) 報告 20 人合用 cefadroxil 和 dicloxacillin。摘要稱有協同，未提供單藥組與水合型，須取原文。[缺口估計](architecture/atc3/t23-gaps.json)維持 312/459，尚缺 102 席。即使現有字面候選全部成立，仍至少有 54 席須找新詞。納入未確認名稱的樂觀假設下仍缺至少 36 席、81 個席次與夥伴的組合。詞彙數無法預測實際通過數。

以下用相同收件快取重建待審稿。只有通過來源核對的審讀紀錄才能用於後續建檔。

```sh
d=docs/architecture/atc3
python scripts/atc3_reading_review.py "$d/triage-114-t22b.json" --cache "$PHARMACY_ATC3_CAPTURE_DIR" --changes "$d/t23-changes.json" --preflight "$d/t23-follow-preflight.json" --carry-from "$d/t20-screen.json" --draft-notes
python scripts/atc3_term_delta.py "$d/t20-terms.json" "$d/t23-terms.json"
```

## t24b

[進度](architecture/atc3/progress-114-t24b.json)按研究成分名稱計算。基線 10/459，本批維持 312/459（67.97%），仍差 102 席。200 席同時有一致的登記欄位。另列高風險 10/10 不抵分母。[147 席待查](architecture/atc3/triage-114-t24b.json)中 11 席缺一位夥伴，九席缺兩位，127 席缺三位。新增兩對、五篇，其中 terlipressin 僅列次群關聯。人白蛋白由一位增至兩位直接夥伴。圖譜共 1,344 對、1,268 篇。[72 組訊號、九項終點](architecture/audits/ddi-20270101-t24b-queue.json)仍開放。研究席次不代表可臨床套用或產品已驗證。

### 人白蛋白 B05A-1

- [18089356](https://pubmed.ncbi.nlm.nih.gov/18089356/) 活體肝移植後 40 人隨機分組，20% 人白蛋白矯正與對照組的 tacrolimus 濃度及維持劑量未見顯著差異，缺效應量與區間，無法確定等效。
- Furosemide 只計一位夥伴。[預先輸注](https://pubmed.ncbi.nlm.nih.gov/11511790/)與[同時輸注](https://pubmed.ncbi.nlm.nih.gov/9987087/)得到不同的排鈉結果。[兒童交叉研究](https://pubmed.ncbi.nlm.nih.gov/19142668/)尿量增加，作者稱排鈉改善但每日排鈉 P=0.08，須追原表。[心衰合併肝功能異常](https://pubmed.ncbi.nlm.nih.gov/42413681/)評估 72 小時症狀及肌酐，不能合併不同族群的終點。
- [ATTIRE 事後分析](https://pubmed.ncbi.nlm.nih.gov/40609902/)以隨機時使用 terlipressin 的 83 人比較兩種白蛋白策略。15 日死亡與體液相關併發症複合終點在目標組較多（P=0.011），靜脈曲張出血次群為 7 對 2 例（P=0.064）。隨機分派的是白蛋白策略，標準照護亦可能給白蛋白。只保留次群關聯，不計入直接夥伴，無法推論死亡單項、因果交互作用或 terlipressin acetate 的產品效果。
- [KC00197248](architecture/atc3/t24-albumin.json)為靜脈注射用 25% 人白蛋白。第 7 節列混合限制，未具名核實三組研究。不能將 20% 的研究直接套用，亦不推論混合相容性。

### 以兩個登錄號縮小回查範圍

[九頁收件](architecture/atc3/t24-receipts.json)共 438 個不同 PMID，228 個曾收錄。t24-alb 只取得 100/133，缺頁須續查。[逐篇註記](architecture/atc3/t24-review.json)列出證據與追查工作。保留未取得正文及版本差異。39828116 的 plasma protein 是親和力測量，不能視為給藥。

```sh
d=docs/architecture/atc3
python scripts/atc3_registration_links.py "$PHARMACY_ATC3_CAPTURE_DIR" "$d/t24-receipts.json" "$d/t24-preflight.json" --paired-registrations
python scripts/atc3_product_evidence.py lookup KC00197248
python scripts/atc3_product_evidence.py study-delta --batch t24b
```

[雙登錄號清單](architecture/atc3/t24-registrations.json)要求已核摘要中的 EudraCT 和 ISRCTN 同時相符。僅識別特定標記及數字分隔格式，不猜缺碼。歧義、相反映射及來源暫停均不合併。此分組只供審讀，尚無登錄站確認。ATTIRE 的[可行性計畫](https://pubmed.ncbi.nlm.nih.gov/26810999/)和[第二階段計畫](https://pmc.ncbi.nlm.nih.gov/articles/PMC6196858/)共用編號。後者正文區分維持至少 30 g/L 與低於 35 g/L 時的給藥門檻。[主報告](https://pubmed.ncbi.nlm.nih.gov/33657293/)共 777 人。計畫人數、主報告及事後次群不得相加。

### 續查時不要拆算的組合

- [7540363](https://pubmed.ncbi.nlm.nih.gov/7540363/) 與 [9222229](https://pubmed.ncbi.nlm.nih.gov/9222229/) 都列 42 眼，分別來自 40 人與 35 人。術後抗生素複方和 povidone-iodine 分屬不同臂，不能建立 neomycin sulfate 與 povidone-iodine 聯用邊。檢查原始試驗是否另有分組及病例重疊。
- [2021473](https://pubmed.ncbi.nlm.nih.gov/2021473/) 60 人以兩耳比較四成分滴劑和對照。[6703529](https://pubmed.ncbi.nlm.nih.gov/6703529/) 用歷史系列對照。兩者皆未分離 neomycin sulfate 與另一成分的交互作用，續查固定背景及單成分對照。

[新舊閱讀差異](architecture/atc3/reading-changes-t24b.json)新增五個方向，共四篇。除了 39828116 的兩個結合測量，[15810908](https://pubmed.ncbi.nlm.nih.gov/15810908/) 的重組凝血因子配方明示不含人白蛋白，氯化鈉用於復溶。[3353875](https://pubmed.ncbi.nlm.nih.gov/3353875/) 用放射標記人白蛋白微粒追蹤清除。[39597850](https://pubmed.ncbi.nlm.nih.gov/39597850/) 取十名志願者血液後才加藥及稀釋。這些命中各自缺少人體共同治療暴露。後續可把「不含成分、示蹤物、離體加入、蛋白結合」作為人工審讀提示，保留原文指紋，不自動刪除。

## t25

[15 組跨年檢索](architecture/atc3/t25-windows.json)覆蓋 t24-alb 截頁與另外 14 個超過 100 筆的查詢。出版年份的起始年包含在內，末端年不包含在內。以 50 段取得 2,260 筆，組內去除 19 筆跨年重複後共 2,241 筆，跨組去重後 1,898 篇。比對原有 3,548 次查詢，有 722 個新 PMID。[預檢](architecture/atc3/t25-preflight.json)保留八篇隔離項目及 113 篇缺摘要。所有收件均無臨床計分。

將下列輸出計畫交給既有 PubMed Search MCP 收件程序。已有原始收件時，直接加上快取路徑重播，另用 `--receipts` 產生供預檢的收件清單。

```sh
d=docs/architecture/atc3
python -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["boundaries"]))' "$d/t25-windows.json" > /tmp/t25-years.json
python scripts/atc3_page_extension.py "$d/sweep-114-t24b.json" t25 --windows /tmp/t25-years.json
python scripts/atc3_page_extension.py "$d/sweep-114-t24b.json" t25 --windows /tmp/t25-years.json --cache "$PHARMACY_ATC3_CAPTURE_DIR" --receipts
```

每一組必須核回原有 PMID、去重總數及重見的題名與摘要。若有漏頁、子頁再次截斷或同一 PMID 版本不同，保留該組收件指紋與待辦，其他組可以先審。原始收件遭更換或使用不同的查詢字串時停止整批。重複的 PMID 仍可對應不同研究終點，不能直接相加受試者。

## t26b

[固定 459 席](architecture/atc3/progress-114-t26b.json)有 312 席達三位直接夥伴（67.97%），離 414 席還差 102 席。兩個新配對與一對舊資料均有待核事項，未增加達標席次。圖譜共 1,346 對、[1,272 個 PMID](architecture/atc3/t26b-status.json)。[75 組訊號與九項終點](architecture/audits/ddi-20270101-t26b-queue.json)仍待釐清。

| 供 agent 重播的藥對 | 研究資料與停止原因 |
| --- | --- |
| human albumin + phenylephrine | [41814182 表二](https://pmc.ncbi.nlm.nih.gov/articles/PMC13094117/) 兩臂各 81 人。對照與白蛋白組的 phenylephrine 總量中位數為 666、600 µg，正文 P=0.142。兩組晶體液輸注時間在[登錄](https://clinicaltrials.gov/study/NCT06654687)為 15 分鐘，論文方法為 5 分鐘。登錄總量欄標 mg，未張貼結果。保留原單位，勿換算臆補。不能由改變液體組成與時序的次要終點推定 5% 白蛋白的獨立效果，亦不能移用至台灣 KC00197248 的 25% 製劑。 |
| fusidic acid + diltiazem | [43150982](https://pmc.ncbi.nlm.nih.gov/articles/PMC13841373/) 外用加藥與單用乳膏共 100 人，第三天傷口 REEDA 分數為 3.2 與 4.5。缺獨立 diltiazem 組。論文稱 2025 年四月登錄，[登錄站](https://clinicaltrials.gov/study/NCT07545187)首次提交日 2026-04-15，晚於 2025-06-01 開始收案。須追原計畫及登錄歷程。 |
| fusidic acid + rifampin | [42708226](https://pmc.ncbi.nlm.nih.gov/articles/PMC13550937/) 十人前瞻研究。模型估計穩態對首日 AUCτ 比 1.76，95% 區間 0.049–34.918。與 [27682068](https://pubmed.ncbi.nlm.nih.gov/27682068/) 六人子集相對預期值、[27813241](https://pubmed.ncbi.nlm.nih.gov/27813241/) 62 人回溯分析另一種原藥的表觀清除率分列。後者 XML 重取未成功，仍待確認單位。自我抑制與誘導的時間差可能影響結果。不能對不同參照值取平均或外推至皮膚乳膏。 |

[方法段檢索](architecture/atc3/t26-methods.json)共 105 篇，42 篇已有頁面，63 篇列為可回查。選七篇核對 PubMed 與 PMC 識別碼。用下列指令核回登錄的提交、公開與收案日。原文身分、登錄檔雜湊或論文版本不符時停止。只有實際且精確到日的日期可做先後比較，同日不推論先後。登錄日期本身不能證明研究品質。

```sh
d=docs/architecture/atc3
python scripts/atc3_registry_reports.py "$PHARMACY_ATC3_CAPTURE_DIR" "$d/t26-receipts.json" "$d/t26-preflight.json" "$d/t26-timing-plan.json" --dates
python scripts/atc3_registry_reports.py "$PHARMACY_ATC3_CAPTURE_DIR" "$d/t26-archive.json" "$d/t26-archive-preflight.json" "$d/t26-archive-timing-plan.json" --dates
python scripts/atc3_product_evidence.py lookup KC00197248
```

## t27

[跨批差異](architecture/atc3/t27-changes.json)從 t22b 重算至 t26b。新增 58 個方向，按 PMID 讀 38 篇，少重讀 20 次。另帶入十筆舊線索，新增人白蛋白在本批選定示蹤研究作為反例。[48 筆審讀](architecture/atc3/t27-screen.json)含 11 個差一位的名稱。40 筆初篩、七筆缺摘要、一筆暫停。未增加直接夥伴，仍為 312/459。七份全文查詢中，[13545590](https://pubmed.ncbi.nlm.nih.gov/13545590/) 和 [4616209](https://pubmed.ncbi.nlm.nih.gov/4616209/) 回報完成卻只有權限提示，保留缺證。

[逐字位置](architecture/atc3/t27-assays.json)從題名或摘要各自起算，零起點，終點不含。五篇有提示。每筆仍須審讀，其他段落可能同時有治療用途。調查 [3353875](https://pubmed.ncbi.nlm.nih.gov/3353875/) 的氣霧示蹤、[15810908](https://pubmed.ncbi.nlm.nih.gov/15810908/) 的無白蛋白配方、[8462231](https://pubmed.ncbi.nlm.nih.gov/8462231/) 的蛋白結合時，均不能推定靜脈白蛋白併用。[39597850](https://pubmed.ncbi.nlm.nih.gov/39597850/) 需另讀方法，人體來源血液的離體試驗不等於病人體內暴露。

有凍結收件時可重播。保留前輪摘要版本及所有配對，未審草稿不能當作已核對資料。

```sh
d=docs/architecture/atc3
python scripts/atc3_reading_batch.py "$d/sweep-114-t22b.json" "$d/sweep-114-t26b.json" "$d/t27-changes.json" "$PHARMACY_ATC3_CAPTURE_DIR" --assay-roles "$d/t27-plan-preflight.json" --viability-markers --split-aliases --flag-salt-overlap --flag-mentions --flag-context --progress "$d/progress-114-t22b.json" "$d/progress-114-t26b.json"
python scripts/atc3_reading_review.py "$d/triage-114-t26b.json" --cache "$PHARMACY_ATC3_CAPTURE_DIR" --changes "$d/t27-changes.json" --preflight "$d/t27-follow-preflight.json" --notes "$d/t27-notes.json"
```

## t28b

[459 席](architecture/atc3/progress-114-t28b.json)由基線 10 席達三位直接夥伴，至本批 312 席（67.97%），距 414 席差 102 席。與 t26b 相同。至少一位 332 席。未滿三位的 [147 席](architecture/atc3/triage-114-t28b.json)有 11 席差一位、9 席差兩位、127 席差三位。高風險另列 10/10。圖譜 [1,348 個配對](architecture/audits/ddi-20270101-t28b.json)，[出版資訊](architecture/atc3/t28b-status.json) 1,275/1,275，當次無警示。仍須追查後續更正。[75 組訊號和九項終點](architecture/audits/ddi-20270101-actions-t28b.json)依配對計數，同對可有多個待解問題。

用 `query_pharmacy` 輸入 `{"intent":"interaction","query":"denosumab","context":{"partner":"romosozumab"}}`，再換下列夥伴。三種查詢均回傳 `partial`。Denosumab 目前只有 midazolam 計入直接夥伴。

| 夥伴與原文 | 試驗條件和結果 | 停止條件 |
| --- | --- | --- |
| [romosozumab](https://pmc.ncbi.nlm.nih.gov/articles/PMC10972672/) | 52 名停經後女性。合用 11 人、續用 denosumab 22 人、單用 romosozumab 19 人。六個月腰椎骨密度增幅 7.2%、1.5%、7.9%。前兩組比較 P=0.041。 | 觀察性分組。合用組有既往椎體骨折，基線及治療史不平衡。只回傳共同反應，不能推論因果方向。 |
| [methotrexate](https://pmc.ncbi.nlm.nih.gov/articles/PMC4893103/) | 類風濕性關節炎隨機加藥。背景劑量可調。十二個月骨侵蝕分數變化在安慰劑及每六、三、二個月給藥組為 0.99、0.27、0.14、0.09。 | 缺無 methotrexate 組，保留 `add_on_only`。未測得該藥暴露變化。 |
| [teriparatide](https://pmc.ncbi.nlm.nih.gov/articles/PMC5494185/) | 二十四個月合用與單用 denosumab 腰椎骨密度增幅 17.2% 與 9.6%。髖部組間差未達顯著。 | 摘要稱隨機分派 30 人，方法段從 39 人排除六人資料不足及三名男性。追分派與排除時序。保留[急性和長期 CTX 差異](#s14b-聯合療效與交互作用)，不能由骨密度推知骨折率。 |

[六組方法段檢索](architecture/atc3/t28-methods.json)共 128 篇，43 篇命中舊收件，85 篇待取得 PubMed 收件。上述三篇均已[核對原頁版本](architecture/atc3/t28-archive-preflight.json)。另查 [43134731](https://pmc.ncbi.nlm.nih.gov/articles/PMC13830830/) 的 stanozolol 與 avatrombopag，作者明列無對照組。保留為缺證，續查同期比較。

## t29

[方法段查詢](architecture/atc3/t28-methods.json)的 128 篇中 43 篇已有收件，僅為 85 篇產生[五批](architecture/atc3/t29-selection.json)，每批最多 20 篇。依 PMID 數字排序，識別碼衝突或待核者不自動重取。[收件](architecture/atc3/t29-receipts.json)、[版本檢查](architecture/atc3/t29-preflight.json)及[核對表](architecture/atc3/t29-selected.json)綁定相同 t26b 基準。85 篇都通過身分核對，待逐篇查方法與結果。未增加直接夥伴。

在 Bash 以原始快取重播以下步驟。收錄新批時使用新前綴，先檢視選單。空選單不送查。將同一份 plan 交給 PubMed Search MCP 環境的 `scripts/ddi_update.py collect` 及 `scripts/atc3_progress.py capture`。既有凍結收件只重播。遇到重複、缺件、異版或識別碼差異，停止升級證據。

```bash
d=docs/architecture/atc3
c="${PHARMACY_ATC3_CAPTURE_DIR:?}"
work=$(mktemp -d)
source_args=("$c" "$d/sweep-114-t26b.json" "$c"/t28epmc-{den,esc,cis,epi,lev,som}.json)
python scripts/atc3_method_leads.py "${source_args[@]}" --novel-prefix t29-new > "$work/selection.json"
python scripts/atc3_method_leads.py "${source_args[@]}" --selection "$work/selection.json" --capture-plan > "$work/plan.json"
python scripts/atc3_progress.py capture "$work/plan.json" "$work/receipts.json" --cache "$c"
python scripts/atc3_method_leads.py "${source_args[@]}" --selection "$work/selection.json" --receipts "$work/receipts.json" --preflight "$d/t29-preflight.json"
```

## t30

[四篇全文](architecture/atc3/t30-sources.json)由 t29 的 85 個新候選選出。每筆均有[原文定位、限制與下一步](architecture/atc3/t30-notes.json)。仍有 81 篇待分流。四篇均不計入 312/459 的直接涵蓋率。

- [28807037](https://pmc.ncbi.nlm.nih.gov/articles/PMC5557574/) 的七日累積量依血壓調整，須釐清不同地區的鹽基換算、停藥及死亡後分母。
- [39391505 表四](https://pmc.ncbi.nlm.nih.gov/articles/PMC11466613/) 比較兩套麻醉策略，先有其他救援藥物。原文重複鹽名，不能據以拆為兩個直接夥伴。
- [41965525 表二](https://pmc.ncbi.nlm.nih.gov/articles/PMC13081447/) 預防輸注與對照組低血壓各 4/40、18/40。結論卻以 noradrenaline 及 norepinephrine 區分兩組。追查登錄及 ephedrine 需求量的分母。
- [36415239 表一](https://pmc.ncbi.nlm.nih.gov/articles/PMC9676592/) 以鼻胃管給藥，另加 cimetidine，無法分離成分效應或轉用於靜脈給藥。

沿用 [t29](#t29) 的 Bash 變數重播。先核全文雜湊和 PMID、PMCID。body 是正文所有後代 p 節點，表格取指定標籤下的 tr，均由一開始並包含表頭。文字雜湊僅供定位。文獻有警示、表格不唯一或定位失效時停止。

```bash
python scripts/atc3_method_leads.py "${source_args[@]}" --selection "$d/t29-selection.json" --receipts "$d/t29-receipts.json" --preflight "$d/t29-preflight.json" --source-notes "$d/t30-notes.json"
```

## t31

[登錄重播](architecture/atc3/t31-timing.json)沿用 t29 收件及 t30 原文。摘要登錄與正文試驗編號不同時，必須逐筆說明其他試驗，並由登錄站 RESULT 反向核對 PMID。缺少任一條件就停止。此表不增加直接夥伴。

- [28807037](https://pmc.ncbi.nlm.nih.gov/articles/PMC5557574/) 的試驗為 [NCT01000649](https://clinicaltrials.gov/study/NCT01000649?tab=results)。正文另提後續 SEPSIS-ACT。53 人隨機分派，52 人給藥，七日累積量所列分母共 50 人。最高劑量兩人早停，沒有該組可分析結果。Selepressin 2.5 ng/kg/min 組與安慰劑組登錄平均為 245 和 824 µg/kg，論文以基線速率校正後為 249 和 761 µg/kg。保留兩套估計，續核退出及死亡後的處理。登錄開始日期只有年月，日序判斷維持未知。
- [41965525](https://pmc.ncbi.nlm.nih.gov/articles/PMC13081447/) 與 [NCT07022730](https://clinicaltrials.gov/study/NCT07022730) 都觀察誘導後十分鐘。論文的平均動脈壓下降至少 20% 與登錄的低於 65 mmHg 可將同一人分類為不同結果。登錄在收案前已公開，未貼結果。追修訂版和分母，不合併兩個終點。

```bash
d=docs/architecture/atc3
python scripts/atc3_registry_reports.py "$PHARMACY_ATC3_CAPTURE_DIR" "$d/t29-receipts.json" "$d/t29-preflight.json" "$d/t31-timing-plan.json" --dates
```

## t32

[全批分流](architecture/atc3/t32-screen.json)納入 t29 的 85 篇，八篇核對全文段落或表列，另 77 篇依題名及摘要初篩。每個 PMID 只歸入一個分流結果。缺漏、重複、來源不符或覆寫待查狀態時停止。每類保留下一步，初篩本身不增加直接夥伴。

- [43229610 表二](https://pmc.ncbi.nlm.nih.gov/articles/PMC13916054/) 為回溯研究，兩組均使用 escitalopram oxalate，各 60 人。加 celecoxib 組及對照組第八週 HAMD 平均為 9.50、12.50。表面差為 −3.00，正文組間差為 −3.24，ANCOVA 校正後為 −3.02。保留三值，追分析集與勘誤，不推定交互作用。
- [41094655](https://pmc.ncbi.nlm.nih.gov/articles/PMC12522893/) 的 escitalopram oxalate 是另一組的對照。[42206234](https://pmc.ncbi.nlm.nih.gov/articles/PMC13207853/) 兩組均用 cisatracurium besylate 和 fentanyl，無法分離肌鬆劑效應。[37789969](https://pmc.ncbi.nlm.nih.gov/articles/PMC10544162/) 在模型文獻檢索詞提及鹽名，不能用來核對製劑。

沿用 [t29](#t29) 的 Bash 變數，以凍結收件重播人工判讀。程式只核來源和清單完整性。

```bash
python scripts/atc3_method_leads.py "${source_args[@]}" --selection "$d/t29-selection.json" --receipts "$d/t29-receipts.json" --preflight "$d/t29-preflight.json" --screen-plan "$d/t32-plan.json"
```

## t33

[17 組方法段檢索](architecture/atc3/t33-methods.json)取回 491 個不同 PMID。以 t28b 為基準有 65 篇舊資料。加查尚未納入圖譜的 [t29 收件](architecture/atc3/t29-receipts.json)找到另外八篇。由 426 降為 [418 個新識別碼](architecture/atc3/t33-selection.json)，分 [21 批收件](architecture/atc3/t33-receipts.json)。[418 篇均核對成功](architecture/atc3/t33-selected.json)，待審讀。無法由收件推論存在交互作用。

附加的收件清單必須在同一資料目錄，頁面編號不得與舊收件衝突。逐頁核對雜湊及 PMID 順序，避免錯誤排除新文章。附加清單限用於識別碼核對，不改寫凍結快照。以 Bash 重播本輪選件。

```bash
d=docs/architecture/atc3
c="${PHARMACY_ATC3_CAPTURE_DIR:?}"
python scripts/atc3_method_leads.py "$c" "$d/sweep-114-t28b.json" "$c"/t33epmc-*.json --additional-receipt "$d/t29-receipts.json" --selection "$d/t33-selection.json" --receipts "$d/t33-receipts.json" --preflight "$d/t33-preflight.json"
```

## t34

從 [13 篇原文](architecture/atc3/t34-sources.json)中挑選[十篇的 27 筆引用](architecture/atc3/t34-refs.json)。只讀一份參考文獻清單，位置從 1 起算。核對 XML 雜湊、PMID、PMCID，從 pub-id 或 ext-link 的識別碼欄位取值，忽略正文和搜尋網址。只接受明確的來源關係，不能沿引用傳遞臨床結論。

[識別碼合併](architecture/atc3/t34-citations.json)留下一筆缺 PMID 的引用（17551496 第一筆）。其餘 26 筆對應 24 篇，其中五篇已有收件。[新查 19 篇](architecture/atc3/t34-checked.json)有 18 篇 DOI 相符，18974579 的來源和回傳均缺 DOI，待從原刊核對。引用頁衝突、一個 DOI 對多個 PMID 或成分不符時停止。此批不增加直接夥伴。

- [37374275](https://pmc.ncbi.nlm.nih.gov/articles/PMC10305135/) 實際使用 epoetin zeta，文中以 epoetin alfa 說明參照藥。不同製劑的效果不能合併。[23098625](https://pmc.ncbi.nlm.nih.gov/articles/PMC3495895/) 允許兩種 G-CSF 製劑，無法分離各自效果。
- [19500405](https://pmc.ncbi.nlm.nih.gov/articles/PMC2708129/) 的細胞研究第 17 筆引用回到已收錄的[患者藥動研究 12721761](https://pubmed.ncbi.nlm.nih.gov/12721761/)。保留兩者的證據層次。

有既有快取時以 Bash 重播。另加 `--prefix t34-ref` 可重建選單。僅給 `--pages` 產生 SDK 計畫，另給收件及版本檢查則核對回傳。

```bash
c="${PHARMACY_ATC3_CAPTURE_DIR:?}"
d=docs/architecture/atc3
python scripts/atc3_method_leads.py "$c" "$d/sweep-114-t28b.json" "$c"/t33epmc-*.json --additional-receipt "$d/t29-receipts.json" --selection "$d/t33-selection.json" --receipts "$d/t33-receipts.json" --preflight "$d/t33-preflight.json" --source-notes "$d/t34-notes.json"
refs=("$c" "$d/sweep-114-t28b.json" "$d/t34-sources.json" "$d/t34-refs.json" "$d"/t{29,33}-receipts.json)
python scripts/atc3_citation_queue.py "${refs[@]}"
python scripts/atc3_citation_queue.py "${refs[@]}" --pages "$d/t34-selection.json" --receipts "$d/t34-receipts.json" --preflight "$d/t34-preflight.json"
```

## t35b

[固定分母](architecture/atc3/progress-114-t35b.json)由基線 10 席至 312/459（67.97%），仍差 102 席到 414。332 席至少一位，200 席兼具三位與品項欄位一致。高風險另列 10/10。與 t28b 相同。[147 席待補](architecture/atc3/triage-114-t35b.json)含 11 席差一位、9 席差兩位、127 席差三位。按名稱 291/436 達標。圖譜[新增三對](architecture/audits/ddi-20270101-t35b.json)至 1,351 對。[出版紀錄](architecture/atc3/t35b-status.json)1,278/1,278，當次無警示。[77 組訊號及九項終點](architecture/audits/ddi-20270101-actions-t35b.json)保留原始資料、未解原因與下一步。

用 `query_pharmacy` 查 `{"intent":"interaction","query":"norepinephrine","context":{"partner":"selepressin"}}`，也可交換兩個藥名。三例均回傳 `partial`。目前資料不提供任何個別劑量建議。

| 查詢配對 | 原始研究 | 可解讀範圍 |
| --- | --- | --- |
| norepinephrine 和 selepressin | [28807037](https://pmc.ncbi.nlm.nih.gov/articles/PMC5557574/) | 2.5 ng/kg/min 組與安慰劑組七日校正平均累積量 249 和 761 µg/kg。用量依血壓調整，不能推定血中暴露或外推至單一鹽型。參見[登錄分母](#t31)。 |
| norepinephrine (as bitartrate) 和 ephedrine | [41965525](https://pmc.ncbi.nlm.nih.gov/articles/PMC13081447/) | `titrated_rescue` 保留預防性輸注策略下的救援量。登錄和論文低血壓定義不一致，分母待核。 |
| escitalopram (as oxalate) 和 celecoxib | [43229610](https://pmc.ncbi.nlm.nih.gov/articles/PMC13916054/) | `observational_add_on` 保留回溯加藥結果和[表二差異](#t32)。兩個有衝突的配對均標示 `unresolved`，不指定因果方向。 |

## t36

以 t26b 至 t35b 的 [增刪](architecture/atc3/t36-changes.json)核對六篇新增，一篇已納入 t28b 的 PMID 26585988 移出。用 t27-screen 接續 11 席的[追查清單](architecture/atc3/t36-screen.json)，17 篇中 15 篇已查、一篇待判、一篇缺摘要。保留[逐篇原因與下一步](architecture/atc3/t36-notes.json)。

重播時在 `scripts/atc3_reading_batch.py --assay-roles` 搭配 `--viability-markers --split-aliases --flag-salt-overlap --flag-mentions --flag-context`。以 [t36-plan-preflight](architecture/atc3/t36-plan-preflight.json) 核對摘要，依[位置](architecture/atc3/t36-assays.json)回讀 PMID 37873516 的 pioglitazone 既往用藥排除、38205220 的共同 vitamin D3、43106968 的計畫救援 zoledronic acid。僅憑這些提及無法確認可比較的實際併用暴露。保留原始候選，不自動加邊或排除。

## t37b

[固定分母進度](architecture/atc3/progress-114-t37b.json)從基線 10/459、上批 312/459 到本批 **313/459（68.19%）**。距 414 還差 101。332 席至少一位，201 席兼具三位與身分欄位吻合，292/436 個名稱至少三位，額外高風險清單維持 10/10。[未滿三位的 146 席](architecture/atc3/triage-114-t37b.json)中 10 席差一位、9 席差兩位、127 席差三位。直接研究夥伴可包含無顯著差異的比較，不能解讀成已證實有害或安全的交互作用。

[PMID 38069908](https://pubmed.ncbi.nlm.nih.gov/38069908/) 的燒傷病人先輸注 20% 人白蛋白 200 mL，後給穩態 piperacillin/tazobactam 4.5 g。微透析導管失效及補充指徵使分析從七人降至四人。[全文第 12、27、40、47 段](architecture/atc3/t37-sources.json)保留時序、分母、暴露量和作者判讀。總量與游離 AUC₀–₈ 均值上升，作者報告未達顯著。不能由組平均當作個人配對比值，亦不能確認蛋白結合機制。僅依濃度分組的 PMID 30643812 未列直接夥伴，方法與結果有 g/L 和 g/dL 單位差異。

以 `intent=interaction` 雙向查 `human albumin` 與 `piperacillin and tazobactam`，應回傳 partial 和單篇研究。拆查兩成分或查 esomeprazole 不應命中此研究。開發環境執行 `python scripts/atc3_product_evidence.py lookup KC00197248`，對照 [25% 台灣注射劑](architecture/atc3/product-114-t37b.json)及[研究途徑](architecture/atc3/product-114-t37b-review.json)。第 7 節為配伍限制，不能推論同袋混合、臨床效益或濃度可互換。terlipressin 事後分析及 phenylephrine 時序爭議仍列 context_only。全庫仿單具名對照維持 285 項，27 項來源差異未解，排除後有 38 席達三項。

[七條方法與結果檢索](architecture/atc3/t37-methods.json)合併 190 個 PMID。31 筆重用，29258218 為體外結合研究，舊收件缺 PMCID，不自動合併。[八頁新增 158 篇](architecture/atc3/t37-selected.json)中隔離撤稿 34707666，[六篇逐段註記](architecture/atc3/t37-notes.json)，151 篇待判。31138247、40606931、35065599 的全文取得逾時，重試前核對收件和識別碼。圖譜共 1,352 對，[1,279 篇均有 PubMed 收件](architecture/atc3/t37b-status.json)，[未解清單](architecture/audits/ddi-20270101-actions-t37b.json)保留 77 組訊號和九項終點。出版狀態限當次觀測。

保有原始收件時可用下列命令重播，對照 t37-sources，檢查 XML 內 PMID、PMCID 和段落雜湊。缺件先停，勿以同名摘要補代。

```bash
d=docs/architecture/atc3
c=.cache/atc3
PYTHONPATH=src python scripts/atc3_method_leads.py "$c" "$d/sweep-114-t35b.json" "$c"/t37epmc-*.json \
  --selection "$d/t37-selection.json" --receipts "$d/t37-receipts.json" \
  --preflight "$d/t37-preflight.json" --source-notes "$d/t37-notes.json"
python scripts/atc3_product_evidence.py study-delta --batch t37b
```

## t38

在 t37b 的重播命令加 `--reading-pages --retry-notes "$d/t38-retry.json"` 產生 [t37 的十頁](architecture/atc3/t38-t37.json)。重播 [t33 的三十頁](architecture/atc3/t38-t33.json) 改用下列命令。

```bash
d=docs/architecture/atc3
c=.cache/atc3
PYTHONPATH=src python scripts/atc3_method_leads.py "$c" "$d/sweep-114-t28b.json" "$c"/t33epmc-*.json \
  --additional-receipt "$d/t29-receipts.json" --selection "$d/t33-selection.json" \
  --receipts "$d/t33-receipts.json" --preflight "$d/t33-preflight.json" \
  --source-notes "$d/t34-notes.json" --reading-pages
```

576 筆收件中 19 篇已有全文判讀、撤稿 34707666 保留停查、31138247 [逾時待重取](architecture/atc3/t38-retry.json)。另有 405 加 150 篇摘要待審。依首個排序後的檢索式分頁，每頁至多 20 篇，同批只排一次，12 篇跨檢索式命中的紀錄保留所有來源。查詢序號不代表證據品質。已讀、撤稿或識別碼不符不得改列逾時。另兩篇逾時 40606931、35065599 已見於 [舊收件](architecture/atc3/t37-archive-preflight.json)，不重複加入新批。

讀完後以新的 notes 和剩餘 retry 清單重播，待所有摘要都有判讀後再用 `--screen-plan` 結案。分頁本身不給涵蓋率分數。先查 PMID 36241872 的 ivabradine 製劑和挑戰終點，以及 42374267 單臂研究是否能分辨 darbepoetin 用量與時序。

## t39

t38 的 [31138247](architecture/atc3/t39-t37-sources.json) 已重取。表一 norepinephrine 人數 3 與 1 是基線狀態，研究比較白蛋白輸注速度。另 [42374267](architecture/atc3/t39-t33-sources.json) 的 30 人單臂試驗僅 22 人使用 darbepoetin alfa。每週 18 µg 為分層界值，兩組 7 和 15 人，各自四週血紅素變化不能直接相減推論交互作用。36241872 兩次取得 XML 逾時，仍待查。

[五篇舊收件](architecture/atc3/t39-archive-sources.json)中 40606931、35065599 均已取回，分別為統合分析與負荷劑量研究。32166286 兩臂皆補充白蛋白。26945358 為輸液比較。36894877 在同一臂改變凝血管理並使用 5% 白蛋白，不能將最高升壓劑用量差單獨歸因於白蛋白。均不增加直接夥伴。每篇[原文定位及下一步](architecture/atc3/t39-archive-notes.json)保留收件代碼。

```bash
d=docs/architecture/atc3
c=.cache/atc3
PYTHONPATH=src python scripts/atc3_method_leads.py "$c" "$d/sweep-114-t35b.json" "$c"/t37epmc-*.json \
  --archive-preflight "$d/t37-archive-preflight.json" --source-notes "$d/t39-archive-notes.json"
```

依歷史收件核對頁面、摘要與 XML 及段落雜湊。缺誌、來源變更、識別碼不符或已有警示即停止。t38 原始清單不回寫，續讀時把補取的全文註記併入並移除對應重試。t33 原 405 篇待讀摘要中 42374267 已核，t37 的 150 篇待讀摘要不變。

## t40b

`query_pharmacy` 輸入 `{"intent":"interaction","query":"thyrotropin alfa","context":{"partner":"radioiodine i-131"}}`。兩藥互換查詢均應取得 partial 與 unresolved。勿改成 thyrotropin-releasing hormone。

[PMID 40182185](https://pubmed.ncbi.nlm.nih.gov/40182185/) 回溯 51 人 55 次療程，四人各兩次。Thyrogen 準備組 22 次，停藥準備組 33 次。第 0 及 1 日各肌注 0.9 mg。全身 24–48 小時終末有效半衰期中位數 21.9 對 17.1 小時（P=0.014）。遠端轉移 37 次的全身比較 P=0.046，紅骨髓 P=0.078。摘要稱 rhTSH 組年齡較低，正文及表二中位數為 69 對 49.13 歲。年齡方向、分期和重複療程尚待核實，[暫停因果推論](architecture/audits/ddi-20270101-actions-t40b.json)。有效半衰期包含物理衰變與生物排除，不能轉推血中濃度、處方活度或個人療效。

[20 篇判讀](architecture/atc3/t40-screen.json)中兩篇有 XML 定位、18 篇依摘要分流。25191114 的前 48 小時治療後全身估計方向不同，保留觀測窗與準備方案，須另核製劑。41668709 是轉換治療，42365388 是統合分析。兩者均不計新增直接配對。[九條檢索](architecture/atc3/t40-methods.json)中 teico 首次只取回 200/298，改以完整 298 筆重查。合併共 1,092 個 PMID，128 已有收件，964 個新識別碼中人工[選取 20 篇](architecture/atc3/t40-selection.json)優先查藥動、給藥準備及共同用藥。餘 944 篇尚未判讀。

```bash
d=docs/architecture/atc3
c=.cache/atc3
PYTHONPATH=src python scripts/atc3_method_leads.py "$c" "$d/sweep-114-t37b.json" \
  "$c"/t40epmc-{one,two,three,thy,soma,teicofull,salt,neuro,epo}.json \
  --selection "$d/t40-selection.json" --receipts "$d/t40-receipts.json" \
  --preflight "$d/t40-preflight.json" --screen-plan "$d/t40-plan.json"
```

[固定分母](architecture/atc3/progress-114-t40b.json)從 10/459 到 313/459（68.19%），本批未增加直接夥伴，距 414 差 101。高風險 10/10。[圖譜出版狀態](architecture/atc3/t40b-status.json)為 1,280/1,280 有收件，1,353 對，78 組訊號與九項終點未解。續查[未滿三位的 146 席](architecture/atc3/triage-114-t40b.json)及[跨批差異](architecture/atc3/reading-changes-t40b.json)。

## t41b

查 `hydroxychloroquine sulfate` 與 `azithromycin`。[PMID 33688374](https://pmc.ncbi.nlm.nih.gov/articles/PMC7924072/) 為住院回溯研究。方法段寫 141 人開始併用，結果與表二為 143。QTc 增加超過 60 ms 或治療後至少 500 ms 的比例為合併組 35/143、單藥組 3/29（P=0.094）。兩組各一例尖端扭轉型心室頻脈。另有 14 人因 QTc 延長未繼續用藥。基線 QTc ≥450 ms 的 P 值在正文為 0.43，表四未調整為 0.043，調整後為 0.208。這三個數字不得代替用藥組比較。保留分母與統計量差異，未證明因果或安全性。

查 `dantrolene` 與 `succinylcholine`。[PMID 4051157](https://pubmed.ncbi.nlm.nih.gov/4051157/) 40 人隨機比較，術前四小時口服 dantrolene 的 20 人於 suxamethonium 後 20 分鐘平均肌紅蛋白升幅 10.6 µg/L，對照 54.8 µg/L。肌束顫動總分未顯著降低。[PMID 4073445](https://pubmed.ncbi.nlm.nih.gov/4073445/) 測量兒童 30 分鐘濃度。兩篇研究的夥伴相同，不能重計或合併終點。

[重用五頁](architecture/atc3/t41-archive.json)經[收件核驗](architecture/atc3/t41-preflight.json)。t40b 命令最後一項改用 `--source-notes "$d/t41-notes.json"` 重播[三篇全文](architecture/atc3/t41-sources.json)。表格在正文外時以 `floats-group / Table 4` 指定位置，缺表或重名時停止。另查到 24400077 的鉗夾研究和 31696666 的五人依序加藥，均不據此確認獨立交互作用。

[固定分母](architecture/atc3/progress-114-t41b.json)由 10 至 313/459，維持 68.19%，尚差 101。高風險 10/10。[收件](architecture/atc3/t41b-status.json)涵蓋 1,282/1,282，圖譜 1,354 對。[待查](architecture/audits/ddi-20270101-actions-t41b.json)保留 79 組訊號及九項終點。

## t42b

- 查 `ivabradine` 與 `capsaicin`。[PMID 36241872](https://pmc.ncbi.nlm.nih.gov/articles/PMC9568658/) 的 20 名健康人接受交叉試驗。外用 0.5% capsaicin 溶液 30 分鐘，主要自發痛量表 33.5 對 34.4 mm（P=0.7479）。次要刷觸誘發痛面積 24.5 對 40.0 cm²（P<0.001）。這兩項不能合併為鎮痛效果。[方法段](architecture/atc3/t42-t33-sources.json)記載進口 Procoralan 5 及 7.5 mg。改查 `ivabradine hydrochloride` 僅可取得 formulation_lead，不能套用至未核實鹽型或台灣品項。
- 查 `thyrotropin alfa` 與 `radioiodine i-131`。[PMID 30740336](https://pmc.ncbi.nlm.nih.gov/articles/PMC6351326/) 消融回溯研究 32 人，Thyrogen 組 22 人、停藥組 10 人。距頸部 20 cm、劍突 100 與 200 cm 測得洗出半衰期分別為 10.9、12.3、13.1 小時及 12.8、14.9、17.7 小時。P 值為組內測距檢定。與 [40182185](#t40b) 的 24–48 小時示蹤終末期方向不同，不能解決原先年齡矛盾，也不作劑量換算。

[兩篇均已取回](architecture/atc3/t42-preflight.json)。t38 的 t33 命令移除 `--reading-pages` 並改用 t42-t33-notes.json。另以 t40b 的九份檢索檔與 sweep-114-t41b.json 取代原始輸入，僅加 `--archive-preflight "$d/t42-preflight.json" --source-notes "$d/t42-archive-notes.json"`，重播[消融研究](architecture/atc3/t42-archive-sources.json)。兩批皆保留舊結果。

[固定分母](architecture/atc3/progress-114-t42b.json)從 10 到 313/459（68.19%），距 414 差 101。高風險仍 10/10。[來源收件](architecture/atc3/t42b-status.json)為 1,284/1,284，1,355 對。[待查](architecture/audits/ddi-20270101-actions-t42b.json)有 79 組訊號及九項終點。

## t43

以[人工核讀計畫](architecture/atc3/t43-plan.json)指定獨立兩組的反應終點、先後順序與分析分母。[核算](architecture/atc3/t43-audit.json)核對原收件及摘要雜湊、數字位置及印刷精度。雙側 Fisher 精確檢定固定邊際，累加機率不大於觀測表的所有表格。0.05 僅用於標記待查。此處未重建校正模型或原始統計計畫，結果不得替代作者報告或當成藥品交互作用證據。

| PMID | 摘要反應分母 | 核算及下一步 |
|---|---|---|
| [22574377](https://pubmed.ncbi.nlm.nih.gov/22574377/) | Yimusake 18/32、加 trazodone hydrochloride 25/36 | 作者報告 P<0.05，二元計數核算 P≈0.318。查原表、反應等級與校正方法，缺單用 trazodone 組。 |
| [1799473](https://pubmed.ncbi.nlm.nih.gov/1799473/) | chlorambucil 42/59、加 interferon alfa-2b 27/49 | P≈0.108，摘要列未達顯著。124 人隨機、108 人可評估。緩解期間另有 P=0.02。 |
| [17107904](https://pubmed.ncbi.nlm.nih.gov/17107904/) | 三藥 87/91、兩藥 86/92 | P≈0.747。原報告未列整體反應率的 P 值，治療失敗時間 P=0.03 不可移用。 |
| [30650266](https://pubmed.ncbi.nlm.nih.gov/30650266/) | fusidic acid 組分隔符損壞 | 停止計算。回查原表，不以百分比猜測。 |

```bash
d=docs/architecture/atc3
python scripts/atc3_response_audit.py .cache/atc3 "$d/t43-preflight.json" "$d/t43-plan.json"
```

只支援兩組明列反應人數與百分比的特定摘要格式。交叉、配對、僅百分比或無法定位時停止。臨床與產品結論維持待查。與 t42b 的 79 組圖譜訊號分開追蹤。

## t44

從 t35b 到 t42b，[閱讀差異](architecture/atc3/t44-changes.json)保留 1,478 個方向，新增 4 個。HUMAN ALBUMIN 已達三夥伴，37 個方向退出待查佇列，歷史收件仍保留。[十個尚差一位夥伴的成分](architecture/atc3/t44-carry.json)有七份舊筆記可供核對。另查 PMID 15481 的法文原文與出版類型、30809820 的通訊及 40818473 的背景治療分層。缺摘要及警示均不解除。

[十三篇逐筆判讀與下一步](architecture/atc3/t44-screen.json)中，新增 PMID 41668709 的兩個方向共用一份摘要。十一人從 nusinersen 轉為 risdiplam，須查末次給藥及暴露重疊。28662033 的 thyroid cancer 是疾病，先前碘掃描無法確認同期給藥。38069908 的 plasma protein binding 是測量項目，研究中的人類白蛋白與抗生素組合已計入。標記只供閱讀排序，不能據此排除交互作用。維持 313/459。

以既有收件目錄及已鎖定的環境重播[語境位置](architecture/atc3/t44-assays.json)。

```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/atc3_reading_batch.py \
  "$d/sweep-114-t35b.json" "$d/sweep-114-t42b.json" "$d/t44-changes.json" .cache/atc3 \
  --assay-roles "$d/t44-plan-preflight.json" --viability-markers --split-aliases \
  --flag-salt-overlap --flag-mentions --flag-context \
  --progress "$d/progress-114-t35b.json" "$d/progress-114-t42b.json"
```

## t45

[四組新增方法檢索](architecture/atc3/t45-methods.json)分別取得 58、52、60、19 筆。連同 t40 的九組，去重後 1,243 篇，196 篇有 t42b 或更早收件。[分頁](architecture/atc3/t45-queue.json)覆蓋其餘 1,047 篇。先檢查題名是否缺失或版本不一，再標示需辨研究設計者 186 篇，其餘按題名出現的 METHODS 詞及併用提示分成兩者皆有 8、只有藥名線索 50、只有併用提示 56、其他 747。位置以該次原始題名的 Unicode 字元計，從零起算，終點不含。題名不能確認物種、劑型或共同暴露，沒有命中也不刪除。

[選讀](architecture/atc3/t45-selection.json)含第一組八篇與人工另選十二篇。逐一比對 [PubMed 收件](architecture/atc3/t45-receipts.json)、PMCID 與出版警示後，[六篇原表或正文、十四篇摘要](architecture/atc3/t45-screen.json)各有來源雜湊、處置與後續查證方向。仍有 1,027 篇未選。收件不直接改變 313/459。

- [36012898](https://pmc.ncbi.nlm.nih.gov/articles/PMC9409895/) 合列三種益智劑，不能把 21 人視為全部使用 nicergoline。[34018029](https://pmc.ncbi.nlm.nih.gov/articles/PMC8195966/) 的兩臂都有 obinutuzumab 和預防性用藥，細胞激素分析為 95/113 與 88/115 人，不能分離 chlorambucil 效果。
- [29535527](https://pmc.ncbi.nlm.nih.gov/articles/PMC5840187/) 回溯髖部與腰椎結果不同，沒有 denosumab 單用組。[33042202](https://pmc.ncbi.nlm.nih.gov/articles/PMC7537098/) 中兩種芳香化酶抑制劑出現在對其他研究的討論，不能分配至本組 142 名男童。
- [36183860](https://pmc.ncbi.nlm.nih.gov/articles/PMC10240218/) 和 [40620467](https://pmc.ncbi.nlm.nih.gov/articles/PMC12226995/) 分別核對排除後分母及意向治療母數。後續須查加藥設計、失訪和表二。

用原始收件重播。要接續下輪，使用已含 t45 收件的新 sweep，或於下列原基線命令附加 `--additional-receipt "$d/t45-receipts.json"` 並換新頁名前綴，避免重複收件。

```bash
d=docs/architecture/atc3
c=.cache/atc3
PYTHONPATH=src python scripts/atc3_method_leads.py "$c" "$d/sweep-114-t42b.json" \
  "$c"/t40epmc-{one,two,three,thy,soma,teicofull,salt,neuro,epo}.json \
  "$c"/t45epmc-{close,other,pk,gh}.json --title-prefix t45-new
```

## t46b

[圖譜增量](architecture/audits/ddi-20270101-t46b.json)為四組藥對、三篇原始文獻。累計 1,359 對，[1,287 篇均有 PubMed 收件](architecture/atc3/t46b-status.json)，當次圖譜文章未命中出版警示。較廣的檢索池仍有 86 筆出版標記，與[圖譜待核清單](architecture/audits/ddi-20270101-actions-t46b.json)的 82 個訊號和九個終點分開。

| 用 `query_pharmacy` 查詢，意圖為 `interaction` | 已核原表 | 停止條件 |
| --- | --- | --- |
| `nifuroxazide` 與 `mesalamine` 或 `mesalazine` | [40620467 表二](https://pmc.ncbi.nlm.nih.gov/articles/PMC12226995/) 兩組皆用 mesalamine。六個月後對照及加藥組 partial Mayo score 中位數 2、1，組間 P＝0.005。 | 反應率檢定待核。量表採意向治療，生物標記依方案分析。缺 nifuroxazide 單用，無法判定協同。 |
| `esketamine` 與 `midazolam` | [36183860 表二](https://pmc.ncbi.nlm.nih.gov/articles/PMC10240218/) 口服後 30 分鐘 Ramsay ≥3，單用 midazolam 5/32，另加 S(+)-ketamine 14/28，RR 3.2，95% CI 1.32–7.76。 | 64 人隨機，合用組四人未服藥排除。沒有 S(+) 單用組，不外推至消旋體、其他途徑或安全性。 |
| `d-penicillamine` 或 `trientine tetrahydrochloride` 與 `copper-64 chloride` | [38088886 表二](https://pmc.ncbi.nlm.nih.gov/articles/PMC11019997/) 十六名健康人分兩組，七日前後分別口服示蹤劑，十五小時肝 SUV 中位數依序從 16.30 至 12.17、14.24 至 6.19。 | [重取成功的原表與段落](architecture/atc3/t46-archive-sources.json)註明秩和檢定，方法另列符號秩。待核同人配對處理。肝影像不能代替血中濃度，各組十五小時靜脈資料缺一人。 |

`ddi_update.py pack` 遇到會遮住既有已核同義詞的配對時停止並提示索引名稱。須核對後使用標準名稱建檔，保留論文用詞。查詢端仍可用兩種拼法，不能讓同一藥品成為自己的夥伴。

[表二反應率核算](architecture/atc3/t46-audit.json)只作資料稽核。每組 25 人，依獨立兩組、未校正 Pearson 卡方與一個自由度計算。反應 14 對 19 人得到 P≈0.135515，未重現表列 0.037。緩解 6 對 14 人得到 P≈0.020921，符合表列 0.02 的小數精度。保留作者原值及兩種檢定終點，待追缺失值與統計程式。XML、組名、分母、百分比或檢定註記變動即停止，期望次數小於五不自動換檢定。

```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/atc3_response_audit.py .cache/atc3 "$d/t45-preflight.json" "$d/t46-plan.json"
```

[固定分母](architecture/atc3/progress-114-t46b.json)的至少一個夥伴從 34 至 332 席，至少三個從 10 至 313 席（68.19%），與 t42b 相同。成分名 292/436、另核產品欄位一致 201 席、高風險補充 10/10。距 414 席差 101 席。[146 席待辦](architecture/atc3/triage-114-t46b.json)含十席差一、九席差二及 127 席差三。下一輪用 [t46b 收件](architecture/atc3/sweep-114-t46b.json)接續。[兩個新增閱讀方向](architecture/atc3/reading-changes-t46b.json)均已於 t45 查讀 29535527。

## t47

[三篇文獻的四筆引文](architecture/atc3/t47-citations.json)各有明確 PMID 和 DOI。兩篇重用先前收件，兩篇新增，[四筆處置](architecture/atc3/t47-screen.json)各自核對摘要、版本與來源。下批收件須加入 [t47-receipts](architecture/atc3/t47-receipts.json)。本批為查讀，保留 t46b 圖譜和 313/459。

- [36038585，表二](https://pmc.ncbi.nlm.nih.gov/articles/PMC9424214/) 40 人隨機，38 人完成，37 人分析。四週後口服銅-64，13 小時肝內活度占給入量，醋酸鋅 150 mg 每日一次組在摘要為 17.4 ± 7.5%，表二為 17.8 ± 10.3%。前者亦為葡萄糖酸鋅 50 mg 每日三次組的數字，待確認是否誤植。不能把百分比和標準攝取值混用，亦不外推到台灣特定水合物。
- [27710241](https://pubmed.ncbi.nlm.nih.gov/27710241/) 三臂試驗 76 人，24 個月身高增加依芳香化酶抑制劑、GH、合用分別為 14.0、17.1、18.9 cm。接近終身高時的標準差分數另有 71 人，P＝0.06。XML 回傳 500，備援僅取得書目。摘要未按抑制劑拆分身高變化，不分配給兩個藥對。
- [29568940](https://pubmed.ncbi.nlm.nih.gov/29568940/) 是小鼠研究。[27519492](https://pubmed.ncbi.nlm.nih.gov/27519492/) 比較 nicergoline 與安慰劑，各 54 人。兩者均不能補出特定膽鹼酯酶抑制劑的合用效果。

以原收件重播。檢索頁、DOI、出版警示、全文指紋或失敗收件不符即停。後續若取得原文，另建新收件，保留首次失敗紀錄。

```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/atc3_citation_queue.py .cache/atc3 "$d/sweep-114-t46b.json" \
  "$d/t47-sources.json" "$d/t47-refs.json" --pages "$d/t47-selection.json" \
  --receipts "$d/t47-receipts.json" --preflight "$d/t47-receipts-preflight.json" \
  --archive-preflight "$d/t47-archive-preflight.json" --review-plan "$d/t47-notes.json"
```

## t48

從 [t46b 出版警示](architecture/atc3/t46b-status.json)選出全部 86 個 PMID，透過 PubMed Search MCP 0.12.0 取得 NLM XML 解析紀錄與 Europe PMC 的 MED 核心欄位。[公告關聯](architecture/atc3/t48-links.json)保留方向、缺號、版本、題名指紋與原警示。兩處 MED 關聯的種類與 PMID 一致，均源自 MEDLINE，不當成兩個獨立試驗。

- 67 條 RetractionIn 從文章指向撤稿公告，5 條 RetractionOf 反向。例如 29532287 及 32189109。另有勘誤、關切聲明及評論，關聯數不可相加為文章數。
- 9 篇只命中題名，9678430 另有 9832655 評論。其餘 8 篇可回頭讀題意，另 78 篇保持暫停。沒有公告關聯不能單獨證明研究可信，狀態查核不計入藥對或解除歷史警示。

用原有本機收件重播。更新時在獨立的 PubMed Search MCP 環境加上 `--fetch` 並指定新收件檔，原始內容僅留本機。缺件、重複、快照不合或錯誤識別碼即停。

```sh
python scripts/atc3_notice_links.py docs/architecture/atc3/t46b-status.json .cache/atc3/t48-index.json
```

## t49b

[PMID 15481](https://pubmed.ncbi.nlm.nih.gov/15481/) 的法文原題用 Correction 描述逆轉擬交感效應。NLM 編目為期刊文章、有英文摘要，兩處均未列公告關聯。[題意判讀](architecture/atc3/t49-review.json)只適用於這一對與這個終點。[七筆歷次收件](architecture/atc3/t49-preflight.json)保留題名警示與原隔離狀態。[圖譜](architecture/atc3/t49b-status.json)的 1,288 篇均有收件，其中這一篇仍有警示。若版次、公告、摘要或歷史警示改變即停查。

用 `query_pharmacy` 傳入 `{"query":"nicergoline","intent":"interaction","context":{"partner":"metaraminol"}}`，對調也回傳 `partial`。七名昏迷患者持續輸注 metaraminol 後再靜注 nicergoline 10 mg，血管阻力降低、血壓中度下降，心輸出量未變。與 α 受體拮抗相符。無平行對照，需查法文原表的降幅及時程。[BC15290100](architecture/atc3/product-114-t49b-review.json) 是糖衣錠，第 7 節有類別警語，三位研究夥伴均未具名。另兩篇未確認途徑。不能判定產品適用性或安全。

[固定分母](architecture/atc3/progress-114-t49b.json)從最初 10 席、上批 313 席增至 314/459（68.41%）。至少一位夥伴有 332 席，欄位相符且至少三位有 202 席。名稱 293/436，高風險另列 10/10。[缺口](architecture/atc3/triage-114-t49b.json)有 9 席缺一位、9 席缺兩位、127 席缺三位。[收件差異](architecture/atc3/reading-changes-t49b.json)移出八筆候選，沒有新增版本衝突。保留 82 組未解訊號和九個終點。

```sh
d=docs/architecture/atc3
python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-t46b.json" "$d/t46b-status.json" "$d/t49-review.json"
python scripts/atc3_product_evidence.py lookup BC15290100
python scripts/atc3_product_evidence.py study-delta --batch t49b
```

## t50

[17 頁 PubMed 收件](architecture/atc3/t50-receipts.json)補查物質索引、交互作用及協同或拮抗。保留[四筆失敗或警告](architecture/atc3/t50-retries.json)，改查可用物質名稱或篇名摘要，範圍不同，不把失敗視為零篇。鐵複合物的縮限式為零。這輪沒有重查缺兩位夥伴的 polysaccharide iron complex。

[313 篇預檢](architecture/atc3/t50-preflight.json)有 154 篇重複，其中 37042928 版本衝突保留。[159 篇新線索](architecture/atc3/t50-index.json)以 PubMed Search MCP 分 90 和 69 篇讀取 NLM 編目，保留版本、物質、限定詞和原文題名雜湊。99 篇需取原文，7 篇有關聯紀錄或摘要不能逐字對上，27 篇待辨識研究對象，20 篇另讀。這些分流不計分也不表示陰性。

[逐篇核讀六篇](architecture/atc3/t50-notes.json)有至少兩個物質及血液或藥動學限定詞的優先線索。1589410 用的是衍生物，2386487 和 2728713 研究細胞反應或攝取。2743706 和 7836548 以兩藥共同阻斷腸肝循環。僅 9029745 能抽出具名兩藥與濃度比較。索引無法確定鹽型。

```sh
d=docs/architecture/atc3
python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-t49b.json" "$d/t49b-status.json" "$d/t50-receipts.json"
python scripts/atc3_index_terms.py "$d/t50-preflight.json" .cache/atc3/t50-index.json
```

新查詢在 PubMed Search MCP 0.12.0 環境加 `--fetch` 並用新檔名。既有收件只在本機重播。缺頁、重複識別碼、預檢雜湊改變即停。

## t51b

[三組新配對](architecture/audits/ddi-20270101-t51b.json)，用 `query_pharmacy` 傳入 `{"intent":"interaction","query":"trazodone","context":{"partner":"haloperidol"}}`。兩方向均回傳 `partial`。[PMID 9029745](https://pubmed.ncbi.nlm.nih.gov/9029745/) 九名憂鬱症住院病人加藥一週。原藥平均血漿濃度 810±382 至 856±357 ng/mL，未顯著增加。活性代謝物 m-CPP 由 78±31 至 92±34 ng/mL，P<0.01。CYP2D6 抑制是研究假說，未直接測酵素。鹽型、抽血時點與個別變化待核。

另查 `copper-64 chloride` 與 `zinc acetate` 或 `zinc gluconate`。[PMID 36038585](https://pmc.ncbi.nlm.nih.gov/articles/PMC9424214/) 的健康成人 40 人隨機、38 人完成、37 人分析。治療四週前後比較口服示蹤後約十三小時肝活度占給入量的百分比。表二的平均值與摘要差異如下。

| 研究組 | 分析人數 | 表二，治療前 → 後 | 需核對處 |
|---|---:|---|---|
| 醋酸鋅 50 mg 每日三次 | 10 | 26.9 → 13.3 | 方法註明 Wilzin。未證實台灣品項。 |
| 醋酸鋅 150 mg 每日一次 | 9 | 33.1 → 17.8 | 基線標準差摘要 9.9、表二 9.0。末值摘要 17.4±7.5、表二 17.8±10.3。 |
| 葡萄糖酸鋅 50 mg 每日三次 | 9 | 35.8 → 17.4 | 基線標準差摘要 9.0、表二 4.4。 |
| 葡萄糖酸鋅 150 mg 每日一次 | 9 | 28.1 → 22.0 | 另一指標為基線的 85%（95% CI 54–116），未顯著低於 100%。 |

不可從平均值變小推定各組顯著或臨床療效。兩種鹽都保留[待查訊號](architecture/audits/ddi-20270101-actions-t51b.json)，需調原始統計與勘誤。[跨批重播](architecture/atc3/sweep-114-t51b.json)累計 3,654 次檢索、38,644 篇，228 個版本衝突保留。[固定分母](architecture/atc3/progress-114-t51b.json)維持 314/459，未將未明鹽型或示蹤差異計入代表品項。

## t52b

以 `query_pharmacy` 查 `{"intent":"interaction","query":"zinc","context":{"partner":"trientine"}}`，再把 query 改成 `zinc acetate dihydrate`。兩方向均可查。

| 來源 | 查詢結果與限制 |
|---|---|
| [PMID 8440814](https://pubmed.ncbi.nlm.nih.gov/8440814/) | Wilson 病維持期。鋅與 penicillamine 或 trientine 合用的銅平衡和單用鋅相近，作者仍提及可能有交互作用。每日 1 g 維生素 C 未檢出銅平衡交互作用。摘要無分組數值、信賴區間或鋅鹽，三對方向未定。 |
| [台灣威爾鋅](https://mcp.fda.gov.tw/exportpdf/衛署罕藥製字第000009號) | [W000009100 第 7 節](architecture/atc3/t52-tw.json)列維生素 C 與 trientine，交互作用與安全均未獲證實。查水合物回傳 `regulatory_only`，不帶入原研究。第 5 節提及青黴胺，不把它補進第 7 節。 |
| [EMA Wilzin 法文仿單](https://www.ema.europa.eu/fr/documents/product-information/wilzin-epar-product-information_fr.pdf) | EU/1/04/286/002 第 4.5 節未見整體銅平衡顯著改變，合用螯合劑的糞銅減少、尿銅增加。形成複合物是推測。不能從整體結果排除分項差異。 |

[收件與缺口](architecture/atc3/t52-sources.json)保留 EMA 英文文件及科學審查報告限流。登記頁與法文第 9 節初許日期相差一天。台灣含量描述 168 mg，成分段同列 84、168 mg。歐盟第 2 節列 167.84 mg 二水合物對應 50 mg 鋅。未核實兩地產品一致或與原研究同批。另用 `python scripts/atc3_product_evidence.py lookup NC06513212`，摘要口服指銅示蹤劑，維生素 C 途徑未明，暫停外推至注射劑。

[三頁收件](architecture/atc3/t52-receipts.json)中一頁限前 100/105。[預檢](architecture/atc3/t52-preflight.json)129 篇有 24 篇重複，22138653、39653981 有撤稿警示。8440814 先前已讀，本輪從三組檢索核對並連回兩地仿單。[差異](architecture/atc3/reading-changes-t52b.json)多 13 筆閱讀工作，[覆蓋](architecture/atc3/progress-114-t52b.json)仍為 314/459。用本機收件執行下列重播。

```sh
d=docs/architecture/atc3
python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-t51b.json" "$d/t51b-status.json" "$d/t52-receipts.json"
python scripts/atc3_product_evidence.py study-delta --batch t52b
```

## t53

以 PubMed 物質名稱、交互作用、人體研究及藥動學或試驗條件檢索。原式要求 `humans[mh]`，末尾又排除 `animals[mh]`。MeSH 自動展開會連同下位的人類詞一起排除。[原始紀錄](architecture/atc3/t53-intake.json)有 44 次零篇，均無警告，另三次未取得有效頁。不能作為查無研究的證明。

對 44 組只改用 `animals[mh:noexp]` 排除該節點，另三組同時換成題名摘要字段，未視為同範圍比較。[替代檢索](architecture/atc3/t53-receipts.json)有 38/47 組命中，391 筆、379 篇，leucovorin 僅收前 100/109。[預檢](architecture/atc3/t53-preflight.json)有 129 篇重複，21118175 版本衝突。[250 篇新增索引](architecture/atc3/t53-index.json)分三批核對，82 篇先讀藥動學、81 篇另讀、56 篇追原文、25 篇核對研究對象、6 篇重查來源。沒有增加臨床證據。

新檢查只識別明確要求 Humans 且末端直接或用單層 OR 排除 Animals 的形式。保留 `NOT (animals[mh] NOT humans[mh])` 等不同策略。不自動改寫，不保證任意布林式或零命中正確。重播需本機原始收件。

```sh
d=docs/architecture/atc3
python scripts/ddi_update.py replay-intake .cache/atc3/hits "$d/t53-intake.json" "$d/t53-receipts.json"
python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-t52b.json" "$d/t52b-status.json" "$d/t53-receipts.json"
python scripts/atc3_index_terms.py "$d/t53-preflight.json" .cache/atc3/t53-index.json
```

## t54

從原始 114 年申報量、23715 及四份 TFDA 資料重建 [145 席全部品項](architecture/atc3/t54-members.json)。先核對排名、各席成員雜湊、申報量與代表品項，再逐碼核對許可證、名稱、成分、劑型、ATC 和註銷欄。重建結果或檔案雜湊不同即停止。未改動原排名與歷史分母。

- 共 1,346 碼。713 碼欄位相符、602 碼待查、15 碼缺可用定位、16 碼無法從定位取得唯一證號。另有 240 碼帶註銷標記，包含在待查項，不能加總兩次。
- 9 席的代表品項有註銷標記，8 席全體品項均帶標記。核黃素 A11H-3 的 15 碼登記均寫 RIBOFLAVIN (VIT B2)，含量不同，均已標註銷。沒有以其他品項替換 N016796100，登記狀態不能解釋當年申報日期或證明停產。
- 34 席含多種登記文字。R05D-2 的 37 碼有 NOSCAPINE 及 NOSCAPINE HCL，V03A-3 的 7 碼有四種成分文字。逐一核實鹽型、含量基準與方法段，不能以同席當成同一研究用藥。

[八筆全文追查](architecture/atc3/t54-access.json)連回 t53 收件。六次雖標示成功卻只回存取提示，另兩筆無全文，逐篇保留摘要可核處、下一步及回應雜湊。模型斜率、不同給藥時序和共同背景需分開。

```sh
d=docs/architecture/atc3
python scripts/atc3_members.py "$PHARMACY_ATC3_MASTER" "$PHARMACY_ATC3_CLAIMS" "$PHARMACY_ATC3_TFDA" "$d/triage-114-t52b.json" /tmp/t54-replay.json
```

三個環境變數依序指向原始健保主檔、申報量 CSV 及含 retrieval.json 的 TFDA 原始檔目錄。重播使用新的輸出檔。

## t55b

[圖譜差異](architecture/audits/ddi-20270101-t55b.json)新增八對並補一對的比較條件，原始報告新增八篇。[1,299 篇](architecture/atc3/t55b-status.json)皆有 PubMed 收件，15481 的舊警示仍在。[跨批差異](architecture/atc3/reading-changes-t55b.json)新增四筆閱讀工作，版本衝突維持 228 筆。

用 `query_pharmacy` 傳入 `{"intent":"interaction","query":"verapamil","context":{"partner":"prazosin"}}`。對調也可查。用 `python scripts/atc3_product_evidence.py lookup BC19953100` 比較[台灣代表品項](architecture/atc3/product-114-t55b-review.json)。第 7 節列 prazosin 峰值約增 40%、半衰期不變及降壓作用增強。[八人急性研究](https://pubmed.ncbi.nlm.nih.gov/6499353/) 的摘要只說峰值與 AUC 上升，單用 prazosin 最低站姿收縮壓 98 mmHg，合用後四小時為 89。未確認 160 mg 研究製劑與台灣 240 mg 持續性藥效錠相同。[1611809](https://pubmed.ncbi.nlm.nih.gov/1611809/) 的臥姿舒張壓模型斜率另留待查，不合併量測。

| 原始研究 | 可核實的內容與限制 |
|---|---|
| [2664169](https://pubmed.ncbi.nlm.nih.gov/2664169/) | Indomethacin、chloroquine 期間 penicillamine 平均血漿濃度分別增加 26%、34%。對映體未確認。 |
| [10777036](https://pubmed.ncbi.nlm.nih.gov/10777036/) | 十名男性的飲酒挑戰，prazosin 治療前後兩到四小時舒張壓降幅 11.8、17.8 mmHg。P<0.05 不套用到收縮壓。 |
| [9098843](https://pubmed.ncbi.nlm.nih.gov/9098843/) | 核黃素速放與緩放錠合用 triethanolamine myristate，間隔 30 分鐘與同服未見顯著差異。未確認單用對照，未連回已註銷的 A11H-3。 |
| [17075318](https://pubmed.ncbi.nlm.nih.gov/17075318/) | Gemcitabine 第一與第八天比較，後者另接 oxaliplatin，平均峰值 13.57 與 10.23 mg/L，P=0.28。保留固定順序與摘要劑量單位疑點。 |
| [19383850](https://pubmed.ncbi.nlm.nih.gov/19383850/) | 兩組均有 cisplatin，加 bortezomib 後 90 分鐘病人周邊血單核細胞內 gemcitabine 總磷酸化物低 82.2%。未當作單一代謝物。 |
| [12855261](https://pubmed.ncbi.nlm.nih.gov/12855261/) | 在 folinic acid 背景加 gemcitabine，fluorouracil 全身暴露與毒性較高，摘要未報增幅。 |
| [10483607](https://pubmed.ncbi.nlm.nih.gov/10483607/) | 兩組皆合用 calcium folinate，劑量不同。未見 fluorouracil 藥動學改變，6S 暴露與黏膜炎相關。不能據此解除 AA58033238 第 7 節的毒性警語。 |

[固定分母](architecture/atc3/progress-114-t55b.json)維持 314/459。Imatinib mesylate、tamsulosin HCl、oxytocin 分別有 3、3、4 位計分夥伴。Simvastatin、dinoprostone、methylergonovine maleate 的未解差異分開保留。[未滿三位的 145 席](architecture/atc3/triage-114-t55b.json)仍有 100 席需達門檻。新資料不能推定產品適用性或合用安全。

## t56

按出版年拆開 t52-wz-1 與 t53-human-24，核對每篇原始頁面的題名、摘要與分頁聯集。[105/105 和 109/109](architecture/atc3/t56-windows.json)均已收齊。[預檢](architecture/atc3/t56-preflight.json)有 200 篇重複，保留 22138653 及 39653981 的撤稿警示。[14 筆新增判讀與下一步](architecture/atc3/t56-notes.json)逐一核對，沒有直接計入藥對。

[PMID 18612156](https://pubmed.ncbi.nlm.nih.gov/18612156/) 以病人偏好為主要終點，預計 74 人，40 人隨機後因毒性提前停止。第 3 級以上毒性分母依實際療程及先後分列。

| 療程 | 先用 | 後用 |
|---|---:|---:|
| Capecitabine | 5/18 | 11/14 |
| Fluorouracil 加 leucovorin | 0/16 | 0/12 |

同一人可進入兩個期別，不合計人數。要核實退出、期別效應與先前暴露。殘留葉酸是機制假說，不能將後用 capecitabine 的風險歸給單一先前用藥。[PMID 10752655](https://pubmed.ncbi.nlm.nih.gov/10752655/) 有 55 人起始，僅 5 人依方案達 interferon 12 MU，22 人因 fluorouracil 減量無法分析，不能把最高劑量的峰值和 AUC 結果當成全組估計。

```sh
d=docs/architecture/atc3
python -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["boundaries"]))' "$d/t56-windows.json" > /tmp/t56-years.json
python scripts/atc3_page_extension.py "$d/sweep-114-t55b.json" t56 --windows /tmp/t56-years.json --cache .cache/atc3
python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-t55b.json" "$d/t55b-status.json" "$d/t56-receipts.json"
```

## t59

如何在夥伴名單未建立時找出人體刺激試驗？[方法與結果段檢索](architecture/atc3/t57-methods.json)以 PubMed Search MCP 的 Europe PMC 介面查六組開放全文。304 個不同 PMID 中，67 篇已有檢索收件，237 篇待查 PubMed。方法提及的成分也可能是分析內標、對照或賦形劑。

另查刺激、輸注及拮抗。[20 個完整查詢](architecture/atc3/t59-receipts.json)收齊 647 筆，包含換寫 terlipressin 加 acetate 及分開查肉毒桿菌素和抗膽鹼藥的年代窗。[收件](architecture/atc3/t59-intake.json)經[預檢](architecture/atc3/t59-preflight.json)合併為 627 篇，264 篇先前看過。按摘要原始 Unicode 字元定位刺激詞及反應句，左含右不含。以 PMID 分派一次，[113 篇先讀](architecture/atc3/t59-challenges.json)，其中 108 篇原分在 read_other。另 40 篇缺摘要，474 篇未命中規則。這是工作排序，未量測節省時間或漏失率。

- [9851788](https://pubmed.ncbi.nlm.nih.gov/9851788/) 要區分外加 insulin 與內源性分泌，依鉗夾方法、劑量和分母拆讀。
- [463446](https://pubmed.ncbi.nlm.nih.gov/463446/) 的 22 人中 20 人用 testosterone propionate，只有兩人用 methyltestosterone。向原表追查個別刺激反應，不能把整組 arginine 反應歸給兩人。
- [14706012](https://pubmed.ncbi.nlm.nih.gov/14706012/) 的三組包含兩種可選膽鹼藥，需分開 bethanechol chloride 與 distigmine bromide。
- [7733281](https://pubmed.ncbi.nlm.nih.gov/7733281/) 的刺激來自視覺運動。不同藥物分開試驗，摘要同現不代表合用。

使用既有收件重播。輸出只存位置與雜湊，原文留在本機。若摘要或版本改變，重新預檢。未入列及無顯著差異均不能解讀成安全。

```sh
c=.cache/atc3
d=docs/architecture/atc3
python scripts/atc3_method_leads.py "$c" "$d/sweep-114-t55b.json" "$c"/t57epmc-*.json
python scripts/atc3_challenges.py "$c" "$d/sweep-114-t55b.json" "$d/t55b-status.json" "$d/t59-receipts.json" "$d/t59-preflight.json"
```

## t60b

[七篇原始研究](../src/pharmacy_mcp/data/ddi_batches/20270101-t60a.json)分[兩批](../src/pharmacy_mcp/data/ddi_batches/20270101-t60b.json)保留六個新藥對。收件版本 2027.1.1.80。查詢範例如下，交換兩藥順序仍須讀限制。

```json
{"intent":"interaction","query":"methyltestosterone","context":{"partner":"insulin"}}
```

| PMID | 觀測與判讀界線 |
|---|---|
| [9851788](https://pubmed.ncbi.nlm.nih.gov/9851788/) | 正常血糖鉗夾七人，insulin 1.0 mU/kg/min 時全身葡萄糖攝取由 6.11 降至 4.93 mg/kg/min，P<0.05。0.25 mU/kg/min 時影響很小。不能外推處方。 |
| [3333017](https://pubmed.ncbi.nlm.nih.gov/3333017/) | 20 位女性分兩組。十二週 stanozolol 後，未見十分鐘輸注鈣的降鈣素反應增強。口服鈣在另一組，未列輸注鈣鹽、分母或反應量，保留 reported。 |
| [1988776](https://pubmed.ncbi.nlm.nih.gov/1988776/) | 六名男性四次試驗。methscopolamine 後的 arginine 刺激胰島素分泌降低，早晚差異仍存在。內源性 insulin 不計夥伴。 |
| [659621](https://pubmed.ncbi.nlm.nih.gov/659621/) | 12 人 insulin 耐受試驗，肌注 methscopolamine bromide 後生長激素九個時間點均未達顯著，整體變異數分析平均低 31.7% 且達顯著。保留 mixed，查原表模型與多重比較。 |
| [3391341](https://pubmed.ncbi.nlm.nih.gov/3391341/) | 另八人固定 insulin 輸注，口服溴鹽後夜間生長激素峰值 4.7 對 23.0 ng/mL。血糖曲線 P<0.02 來自對照夜前後段。不能用來推翻前篇。 |
| [3018822](https://pubmed.ncbi.nlm.nih.gov/3018822/) | 15 人在兩種前處理後測 physostigmine 刺激。scopolamine 相對 methscopolamine 減弱多項荷爾蒙反應。無法將比較臂當獨立效果。 |
| [323025](https://pubmed.ncbi.nlm.nih.gov/323025/) | 14 人兩天都用 methscopolamine，另加 physostigmine 或安慰劑，比較電刺激誘發的 P100，維持 add_on_only。 |

[固定分母](architecture/atc3/progress-114-t60b.json)至少一位夥伴由 332 增至 333 席，三位仍 314/459。A03B-3 只在健保原名層級出現第一位，登記為甲基硫酸鹽，未確認 Pamine 與該藥證相符。另兩篇溴鹽試驗單獨查，不轉給甲基硫酸鹽。G03B-2、A14A-1 各由一增至二。[未達標 145 席](architecture/atc3/triage-114-t60b.json)中 11 席缺一位、8 席缺兩位、126 席缺三位。

[圖譜差異](architecture/audits/ddi-20270101-t60b.json)有 1,380 對，1,306 篇皆有[檢索收件](architecture/atc3/t60b-status.json)，保留 15481 題名警示。[未解追查](architecture/audits/ddi-20270101-actions-t60b.json)仍有 84 組訊號及九組終點。重播[品項](architecture/atc3/product-114-t60b.json)與[仿單對照](architecture/atc3/product-114-t60b-review.json)後仍有 286 項，含 27 項來源差異。

[跨批檢索](architecture/atc3/sweep-114-t60b.json)含 t56、t59，共 3,728 頁、39,376 篇，隔離 228 篇版本差異。[閱讀異動](architecture/atc3/reading-changes-t60b.json)新增 78 項，其中 55 項涉及 calcium。應先找明確給藥。血鈣、細胞內鈣離子、鹽名及給藥需分開。例如 [10780986](https://pubmed.ncbi.nlm.nih.gov/10780986/) 在離體神經末梢研究，不當作人體聯用。

## t61

對尚缺一位夥伴的成分加查凝血、內分泌與藥物刺激。[八組檢索](architecture/atc3/t61-receipts.json)包含 dantrolene 的三個完整年代窗。[收件](architecture/atc3/t61-intake.json)共 260 筆，[預檢](architecture/atc3/t61-preflight.json)有 259 篇，191 篇重見。[優先閱讀 12 篇](architecture/atc3/t61-challenges.json)，另 53 篇缺摘要、193 篇在篩選條件外、一篇撤稿。

- [12700295](https://pubmed.ncbi.nlm.nih.gov/12700295/) 同時標示隨機試驗及撤稿，隔離。即使忽略撤稿，兩組同用三種藥也無法確認 dantrolene 的獨立影響。
- [15105208](https://pubmed.ncbi.nlm.nih.gov/15105208/) 的冷乳酸林格液用於降溫。未分離液溫與成分效果。[39106541](https://pubmed.ncbi.nlm.nih.gov/39106541/) 允許三種背景抗痙攣藥，不能把整組結果歸於 dantrolene。
- [9360530](https://pubmed.ncbi.nlm.nih.gov/9360530/) 第一方案五人，第二方案從中選三人給 stanozolol。未確認三人均接受 GRF 刺激與個別反應，不計第三位。[9371526](https://pubmed.ncbi.nlm.nih.gov/9371526/) 的胰島素是血中檢驗值。
- 用 PubMed Search MCP 取[四篇前批試驗](architecture/atc3/t61-t59-access.json)與[四篇新一輪追查](architecture/atc3/t61-t61-access.json)全文，五份僅回存取通知、三份無可讀內容。分列雜湊及下一步，保留既有摘要判讀。無法以模型推回缺失的對照資料。

## t62

[逐篇判讀 calcium](architecture/atc3/t62-roles.json)。55 項新增閱讀方向共 54 篇。17 篇涉及鈣離子或通道，11 篇是量測，15 篇合併維生素 D，4 篇為建議或一般給藥背景，3 篇缺摘要。另 4 篇各有不同角色。

| 原始來源 | 原候選應如何處理 |
|---|---|
| [19269903](https://pubmed.ncbi.nlm.nih.gov/19269903/) | teicoplanin 是層析柱。calcium 在 leucovorin 鹽名。兩個方向共用一次閱讀。 |
| [11716045](https://pubmed.ncbi.nlm.nih.gov/11716045/) | thyroid 是疾病用語。核對的是 levothyroxine 與碳酸鈣。 |
| [33742787 表四](https://pmc.ncbi.nlm.nih.gov/articles/PMC8301576/) | calcium 是 rosuvastatin 的鹽名。plasma protein binding 為結合率。不同段落將代謝物寫為 DM-4013 與 DM-4103，暫停代謝物歸因。 |
| [37959369 第 3.2 節](https://pmc.ncbi.nlm.nih.gov/articles/PMC10649665/) | 189 人分三組，補鈣兩組維生素 D 每日給，未補鈣組每週給。回溯比較不作直接交互作用。 |

[沿用四組檢索](architecture/atc3/t62-reuse.json)，[重新預檢](architecture/atc3/t62-preflight.json)後回讀[三篇原文](architecture/atc3/t62-tables.json)。[41444308](https://pmc.ncbi.nlm.nih.gov/articles/PMC12738674/) 表一 344 人中有 328 位女性，表四以 92 對 252 人分析兩年腰椎骨密度變化。不得將兩種補充劑拆成兩個藥對。

重播使用先前的兩份 sweep、後一份的出版狀態與人工決定。新增、遺漏、重複及有版本警示的 PMID 都要重新核對，未改變原閱讀清單或藥對分數。

```sh
d=docs/architecture/atc3
python scripts/atc3_partner_roles.py .cache/atc3 "$d/sweep-114-t55b.json" "$d/sweep-114-t60b.json" "$d/t60b-status.json" "$d/t62-roles.json"
```

## t63b

[原始研究資料包](../src/pharmacy_mcp/data/ddi_batches/20270101-t63b.json)與[固定分母](architecture/atc3/progress-114-t63b.json)按證據版本 2027.1.1.81 重播。可用以下查詢核對藥品身分、臨床試驗和台灣藥證。

```json
{"intent":"interaction","query":"tolvaptan","context":{"partner":"rosuvastatin"}}
```

[PMID 33742787 表四](https://pmc.ncbi.nlm.nih.gov/articles/PMC8301576/)第 1 試驗 16 人入組、14 人完成。rosuvastatin calcium 5 mg 與 tolvaptan 90 mg 同步給藥相對探針單用，BCRP 抑制是研究假說。下表保留不同的分析分母。

| 終點 | 人數 | 幾何平均比 | 90% 信賴區間 | 台灣仿單第 7 節 |
|---|---:|---:|---:|---|
| 峰值 | 14 | 1.538 | 1.255–1.883 | 增加 54% |
| 至末次可測值的 AUC | 14 | 1.691 | 1.335–2.141 | 增加 69% |
| 外推至無限時間的 AUC | 6 | 1.281 | 1.148–1.429 | 不代入上述 69% |

用 `python scripts/atc3_product_evidence.py lookup BC27342100` 回查[台灣收件](architecture/atc3/product-114-t63b.json)與[停止原因](architecture/atc3/product-114-t63b-review.json)。兩個百分比四捨五入相符。作者引用當時仿單門檻認為未達臨床顯著，台灣仿單保留監測警語。另段代謝物有 DM-4013 與 DM-4103 兩種編號，回傳 unresolved，查標準品與勘誤。未將序貫的 furosemide 結果當成同步用藥。

- [11716045](https://pubmed.ncbi.nlm.nih.gov/11716045/) 七人單次比較，碳酸鈣形式的鈣 2 g。levothyroxine 最大平均估計吸收量單用為 837 µg，同服為 579 µg，分別出現在 120、240 分鐘。[21595516](https://pubmed.ncbi.nlm.nih.gov/21595516/) 的元素鈣為 500 mg，保留不同療程，未建立最佳給藥間隔。
- [37959369](https://pmc.ncbi.nlm.nih.gov/articles/PMC10649665/) 三組 denosumab 治療者的腰椎骨密度平均變化分別為 6.4%、7.0%、6.7%。補鈣與維生素 D 時程可能混雜，保留觀察性共同反應，不計直接夥伴。

[本批差異](architecture/audits/ddi-20270101-t63b.json)新增兩對與一個既有配對的另一療程，合計 1,382 對。[出版狀態](architecture/atc3/t63b-status.json)已見全部 1,309 篇，保留一項題名警示。[追查清單](architecture/audits/ddi-20270101-actions-t63b.json)共 85 組未解訊號、九組終點。[仿單判讀](architecture/atc3/product-114-t63b-review.json)累計 286 項對照及 38 項暫停。另見[檢索彙整](architecture/atc3/sweep-114-t63b.json)、[閱讀異動](architecture/atc3/reading-changes-t63b.json)和[145 席追查](architecture/atc3/triage-114-t63b.json)。

| 健保固定分母 | 最早基線 | t55b | t63b |
|---|---:|---:|---:|
| 至少一位 | 34 | 332 | 333 |
| 至少三位 | 10 | 314 | 314 |
| 三位涵蓋率 | 2.18% | 68.41% | 68.41% |

距 414 仍差 100 席。三個優先成分的計分夥伴維持 imatinib mesylate 3、tamsulosin HCl 3、oxytocin 4。不同鹽型、試驗衝突、已撤稿或單純合用皆不能消除未解清單。

## t64

[凍結 t63b 的缺摘要線索](architecture/atc3/sweep-114-t63b.json)，按 PMID 合併 81 個方向，保留各自的名稱、夥伴及檢索頁。[重用原頁](architecture/atc3/t64-reuse.json)並[核對版本](architecture/atc3/t64-preflight.json)。比起每篇重取一次，[既有 50 份回應](architecture/atc3/t64-before.json)涵蓋 45/67 篇，故[只送 22 篇](architecture/atc3/t64-requests.json)。這是取文需求數，未量測執行時間。

[補查後共 72 份回應](architecture/atc3/t64-after.json)。新查 18 篇無法取得，4 篇僅有存取提示。[逐篇結果](architecture/atc3/t64-access.json)中 65 篇須另尋來源，28247221 是勘誤，仍隔離。曾讀到的 [35381679](https://pmc.ncbi.nlm.nih.gov/articles/PMC8980652/) 將兩種雄性素分在不同組，不能算兩者併用。針對 noscapine 的 14320867、30809820 另試公開連結，取文端安全限制未放行。

[22 篇題名判讀與下一步](architecture/atc3/t64-notes.json)。先追 [7377749](https://pubmed.ncbi.nlm.nih.gov/7377749/) 的 sulfadiazine 單用及合用 trimethoprim 原表、腎功能及採樣時間，再找 [5630743](https://pubmed.ncbi.nlm.nih.gov/5630743/) 中 desipramine HCl 與 guanethidine sulfate 的降壓反應、時序及分母。不得從題名推算或補分。維持 314/459。

以原始收件快取重播，第一個命令列出要沿用的檢索頁，第二個輸出補查清單，第三個核對新增回應。日後新回應另凍結清單，避免舊批漂移。

```sh
d=docs/architecture/atc3
set -- .cache/atc3 "$d/sweep-114-t63b.json"
PYTHONPATH=src python scripts/atc3_missing_text.py "$@"
set -- "$@" --preflight "$d/t64-preflight.json"
PYTHONPATH=src python scripts/atc3_missing_text.py "$@" --captures "$d/t64-before.json" --requests
PYTHONPATH=src python scripts/atc3_missing_text.py "$@" --captures "$d/t64-after.json"
```

## t65

眼科與抗組織胺[七組收件](architecture/atc3/t65all-receipts.json)共 220 篇，46 篇重見。兩組[檢索警示](architecture/atc3/t65all-intake.json)的 chlorpheniramine-d、dexchlorphenamine 未獲辨識，保留原歸檔，改用文獻可定位的名稱查詢。只用沒有警示的頁面。[版本核對](architecture/atc3/t65all-preflight.json)後啟用 `--mixed`，保留物種警示，按人體、設計、刺激、反應與實驗用詞在摘要內的位置[另外分派複核](architecture/atc3/t65all-mixed.json)。12 篇缺摘要，207 篇在此篩選範圍外，一篇待核。分流不改變圖譜或 314/459 的分數。

- [12589354](https://pubmed.ncbi.nlm.nih.gov/12589354/) 在背景與結論提到體外親和力，摘要也載有 16 名患者的交叉試驗。需核對各臂、安慰劑、刺激時間與 PC20，不把三種抗組織胺視為彼此合用。
- [2873107](https://pubmed.ncbi.nlm.nih.gov/2873107/) 的血漿 histamine 是量測值，[2972549](https://pubmed.ncbi.nlm.nih.gov/2972549/) 則以 histamine 作皮膚刺激。兩者不能互換。
- [8951684](https://pubmed.ncbi.nlm.nih.gov/8951684/) 的示蹤殘留百分比只列參考液、xanthan gum 和 Gelrite，另查 hypromellose 的分別資料。[42087126](https://pubmed.ncbi.nlm.nih.gov/42087126/) 是試驗計畫。[21366185](https://pubmed.ncbi.nlm.nih.gov/21366185/) 是體外試驗，禁止以人體結果建檔。

```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/atc3_challenges.py .cache/atc3 "$d/sweep-114-t63b.json" "$d/t63b-status.json" "$d/t65all-receipts.json" "$d/t65all-preflight.json" --mixed
```

## t66b

用共用 `query_pharmacy` 介面，將第一組的成分換成 desloratadine 或 fexofenadine hydrochloride 可比較同一試驗的三個臂。回應均為 partial。

```json
{"intent":"interaction","query":"levocetirizine dihydrochloride","context":{"partner":"adenosine monophosphate"}}
```

| 研究 | 觀察 | 查詢限制 |
|---|---|---|
| [12589354](https://pubmed.ncbi.nlm.nih.gov/12589354/) | 同一組 16 人。給藥 12 小時後 AMP PC20 幾何平均值 ± SEM，安慰劑 86 ± 29、levocetirizine dihydrochloride 163 ± 48、desloratadine 189 ± 54、fexofenadine hydrochloride 176 ± 57 mg/mL。 | 相對安慰劑均升高，代表達相同反應所需刺激濃度較高。未見藥物間顯著差異。不表示合用或等效。 |
| [2972549](https://pubmed.ncbi.nlm.nih.gov/2972549/) | 同一組 12 名女性，給藥後 2–24 小時 cetirizine di-HCl 對組織胺誘發風疹塊的抑制較緩釋 dexchlorpheniramine maleate 強。 | 只有活性對照的相對結果。待查風疹塊原值及刺激劑量。 |
| [19501409](https://pubmed.ncbi.nlm.nih.gov/19501409/) | 129 人預計注射 273 次。先用 gatifloxacin 與未預處置者的培養陽性率在消毒前為 21% 與 48%，用 povidone-iodine 後為 8% 與 4%。 | 兩時點分開比較，未見交互作用檢定。 |
| [19969216](https://pubmed.ncbi.nlm.nih.gov/19969216/) | 兩組均用 povidone-iodine。加 moxifloxacin 或生理食鹽水後培養陽性 10/237 與 6/227。 | 組間差未達顯著。兩篇加藥研究均不計直接夥伴。 |
| [37642415](https://pubmed.ncbi.nlm.nih.gov/37642415/) | lidocaine gel 先用時眼內炎 59/65,307 次，改為 povidone-iodine 先用後 13/37,601 次。 | 回溯研究以注射為分母。時期和流程同變，不證明因果。 |

[五篇研究與試驗條件](../src/pharmacy_mcp/data/ddi_batches/20270101-t66b.json)帶來[八組增量](architecture/audits/ddi-20270101-t66b.json)，共 1,390 對、1,314 篇，[出版標記](architecture/atc3/t66b-status.json)仍需核對 15481。[研究進度](architecture/atc3/progress-114-t66b.json)固定 459 席，至少一位夥伴 333 → 335，至少三位 314 → 314，尚差 100 席。R06A-2、R06A-3 各增一位。[品項](architecture/atc3/product-114-t66b.json)及[複核](architecture/atc3/product-114-t66b-review.json)維持三位門檻，欄位相符且達三位的有 202 席。未推定台灣製劑相同。

[檢索](architecture/atc3/sweep-114-t66b.json)3,743 頁、39,618 篇，保留 228 篇版本差異。[閱讀方向](architecture/atc3/reading-changes-t66b.json)增加一筆，1,570 筆不變。[逐席下一步](architecture/atc3/triage-114-t66b.json)分別有 11、10、124 席差一、二、三位。[未解項目](architecture/audits/ddi-20270101-actions-t66b.json)另外追查。此批採用原始觀測值，沒有用模擬補缺少的比較組。

## t67

`lookup` 和 `lookup-many` 是開發環境的稽核工具，限[凍結名單](architecture/atc3/progress-114.json)中完整、精確的代表碼。原本 BC23792100、A027040100 都會因尚無產品複核而報錯。現在批次讀取同一份快照，區分 314 席產品紀錄及 145 席成分缺口。後者有 140 席只有名稱層級結果，另 5 席保留登記追查。未知代碼、空白變體、截短碼及無法唯一定位時仍停止。

```sh
python scripts/atc3_product_evidence.py lookup-many BC23792100 A027040100 KC00918209
python scripts/atc3_product_evidence.py ranked-gaps --batch t66b --needed 1
```

| 代表碼 | 成分層級的 `ranked_gap` | 停止條件 |
|---|---|---|
| BC23792100 | R06A-2，AMP 刺激 12589354 | 登記另附 EQ TO LEVOCETIRIZINE 2HCL，文字有別，保留 review。 |
| A027040100 | R06A-3，histamine 刺激 2972549 | 登記與排行字串相符，仍未核實研究製劑與台灣產品一致。 |
| KC00918209 | M05B-1，midazolam 25505582 | teriparatide 的四篇研究列於 held_by_name，仍缺兩位。 |

`direct_by_name` 與 `held_by_name` 各列夥伴和 PMID，`partners_needed` 僅扣直接研究。三例皆不代表已查核特定仿單版本。不可因缺證認定安全、同藥或可替代。未達三位的代表碼不自動新增仿單配對。

[差一位的 11 席](architecture/atc3/t67-one-short.json)與[原佇列](architecture/atc3/triage-114-t66b.json)綁定。把 `--needed` 改成 2 或 3 分別輸出 10 席、124 席。三組須互斥且合計 145 席。換批次時核對快照、進度檔雜湊、席次、缺口數和衝突，異常時停止。每次正式查詢重新讀取來源。離線測例只對固定的正例共用一次批次讀取，逐例複製，另驗證單碼查詢、無效輸入與變更過的優先順序。

## t68

[重用七組歷史檢索](architecture/atc3/t68-reuse.json)且不重發搜尋。預檢直接交給分流器本次已核實的文獻，不再重新彙整當批文章。為核對歷次版本仍須讀取相交頁。本次[預檢](architecture/atc3/t68-preflight.json)共讀 100 頁、選定 307 篇，四篇隔離、六篇缺摘要、289 篇不符此篩選，另[八篇保留實驗用詞的位置](architecture/atc3/t68-mixed.json)。

[逐篇條件、來源指紋、取得狀態和下一步](architecture/atc3/t68-review.json)僅供回查，不當成已收錄的藥品配對。

- [10848718](https://pubmed.ncbi.nlm.nih.gov/10848718/) 七人交叉。hydroxychloroquine 後 metoprolol AUC、峰值分別增加 65% 和 72%。dextromethorphan 代謝比整體未見顯著變化，一人表型改變。摘要未列鹽型。取文回傳部分資料，Europe PMC 的 PMC2015042 XML 重試後仍為 HTTP 500，須查製劑、實際採樣與表型判準。
- [19878101](https://pubmed.ncbi.nlm.nih.gov/19878101/) 六人交叉。naproxen 後輸注 20% albumin，游離比例短暫升高。兩種安定劑的出現時間重疊，不足以拆成兩組藥物因果關係。取文僅得到存取提示。追安定劑、來源與實際游離濃度。
- [38445365](https://pubmed.ncbi.nlm.nih.gov/38445365/) 比較兩款 dantrolene sodium，不是第三位夥伴。[23870287](https://pubmed.ncbi.nlm.nih.gov/23870287/) 為造血刺激劑四期交叉，[8723584](https://pubmed.ncbi.nlm.nih.gov/8723584/) 全員口服鐵。分別追換藥時序與無鐵對照。
- [2529543](https://pubmed.ncbi.nlm.nih.gov/2529543/) 和 [2163851](https://pubmed.ncbi.nlm.nih.gov/2163851/) 的動物示蹤不能代表人體給藥。[39039844](https://pubmed.ncbi.nlm.nih.gov/39039844/) 測得核黃素濃度變化，未確認另給核黃素。均保留指標與實際給藥的區別。

```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/atc3_challenges.py .cache/atc3 "$d/sweep-114-t66b.json" "$d/t66b-status.json" "$d/t68-reuse.json" "$d/t68-preflight.json" --mixed
```

證據版維持 2027.1.1.82。335/459 席至少一位夥伴，314/459 席至少三位，距 414 席差 100 席。若 11 席差一位和 10 席差兩位均能補完，仍須至少 79 席從零補到三位，合計至少補 268 個席次與夥伴的關係。這是席次需求下限，不能直接換算所需篇數。

## t69

[差一位的 11 席](architecture/atc3/t67-one-short.json)逐碼綁定[檢索範圍與閱讀理由](architecture/atc3/t69-notes.json)。[四頁警示](architecture/atc3/t69all-intake.json)未納入，[16 頁有效收件](architecture/atc3/t69all-receipts.json)有 445 筆，[核對歷史](architecture/atc3/t69all-preflight.json)後為 338 篇，294 篇重見、44 篇新見。重見者仍可因新增比較問題重開。

[逐席差異](architecture/atc3/t69-recheck.json)保留每席新見的 PMID 和實際核讀的摘要指紋。同一頁可有多種成分，不能由某頁命中數推算該成分可用篇數。原 dantrolene 查詢只取得 100/117，改按 1800–1999 與 2000–2027 切分，取回 43 與 74 篇。兩組不交疊，聯集包含原頁全部，補 17 篇。例如 [3574693](https://pubmed.ncbi.nlm.nih.gov/3574693/) 是單一病例，[4051157](https://pubmed.ncbi.nlm.nih.gov/4051157/) 已收於 succinylcholine。都未補足第三位。

- [1497051](https://pubmed.ncbi.nlm.nih.gov/1497051/) 另查等量酯化雌激素與加藥組的分時血漿濃度。與 [11449079](https://pubmed.ncbi.nlm.nih.gov/11449079/) 合劑對安慰劑比較分開。前者未能取回全文，後者回傳存取通知。
- [6413814](https://pubmed.ncbi.nlm.nih.gov/6413814/) 留下 postheparin 肝脂酶活性，須查 heparin 的施用與採樣。不能當作抗凝交互作用。[31189356](https://pubmed.ncbi.nlm.nih.gov/31189356/) 鐵劑分屬兩個治療組，不能視為併用。

```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/atc3_gap_recheck.py .cache/atc3 "$d/t67-one-short.json" "$d/t69all-receipts.json" "$d/t69all-preflight.json" "$d/t69-notes.json"
```

整批只記錄檢索與待查理由。頁面遺漏、研究換置、查詢重疊導致重計、收件雜湊改變或複核未覆蓋 11 席時停止。

## t70

[七組 Europe PMC 方法與結果檢索](architecture/atc3/t70-methods.json)共 176 篇，57 篇已有收件、119 篇待查。從中[選出 13 篇](architecture/atc3/t70-selection.json)取得 [PubMed 收件](architecture/atc3/t70-receipts.json)，核對[版本](architecture/atc3/t70-receipts-preflight.json)及[雙重識別碼](architecture/atc3/t70-checked.json)。另[重用五頁](architecture/atc3/t70-archive.json)，[驗證歷史來源](architecture/atc3/t70-archive-preflight.json)。合計核對 18 篇全文，保留 [13 篇新收件](architecture/atc3/t70-sources.json)及[五篇歷史收件](architecture/atc3/t70-archive-sources.json)的 XML、段落與表格列指紋。

[35568822 表二](https://pmc.ncbi.nlm.nih.gov/articles/PMC9107121/) 每組 50 人。術後兩小時咽痛，鹽水 22 人、dexmedetomidine 20 人、ropivacaine 17 人、合併 8 人。作者對合併與兩單方標 P<0.01。只用發生人數，按[雙側 Fisher](#t43)重算合併對兩單方分別約 0.01348 和 0.06342。原表也列嚴重度，二元檢定不能還原作者的統計方法。追原分析計畫、分級、時點及校正，暫不推定協同或計入直接夥伴。

- [37732030 表七](https://pmc.ncbi.nlm.nih.gov/articles/PMC10507749/) 兩臂各 60 人，dexmedetomidine 或鹽水下 cisatracurium 平均用量 29.8、33.2 mg。需核視需要追加的依據、表列 P=0.000 與其他藥物單位。[40415064 表一](https://pmc.ncbi.nlm.nih.gov/articles/PMC12104370/) 原手術時間欄列 1146.50、1122.00 分鐘，不自行改寫或回推輸注速率。
- [40229541](https://pmc.ncbi.nlm.nih.gov/articles/PMC12170893/) 的 GHB 與 trazodone HCl 是不同試驗期的活性對照。[42495190](https://pmc.ncbi.nlm.nih.gov/articles/PMC13392507/) 術後可按需使用兩種止痛藥，不能推定每人都用過。[40545597](https://pmc.ncbi.nlm.nih.gov/articles/PMC12183111/) 的救援藥計分段落列兩種及三種，保留原文差異。

用本機快取重播[新頁筆記](architecture/atc3/t70-notes.json)與[舊頁筆記](architecture/atc3/t70-old-notes.json)。

```sh
d=docs/architecture/atc3
c=.cache/atc3
set -- "$c" "$d/sweep-114-t66b.json" "$c"/t70epmc-*.json
PYTHONPATH=src python scripts/atc3_method_leads.py "$@" --selection "$d/t70-selection.json" --receipts "$d/t70-receipts.json" --preflight "$d/t70-receipts-preflight.json" --source-notes "$d/t70-notes.json"
PYTHONPATH=src python scripts/atc3_method_leads.py "$@" --archive-preflight "$d/t70-archive-preflight.json" --source-notes "$d/t70-old-notes.json"
```

## t71b

[固定分母進度](architecture/atc3/progress-114-t71b.json)從 314/459（68.41%）增至 315/459（68.63%），距 414 尚差 99。至少一位仍為 335 席。去重後 294/436 名稱達三位，額外高風險 10/10 另計。欄位相符且有三位研究夥伴 202 → 203 席。[讀取清單](architecture/atc3/triage-114-t71b.json)剩 144 席、142 名稱，10 席缺一位、10 席缺兩位、124 席缺三位。

- [PMID 1497051](https://pubmed.ncbi.nlm.nih.gov/1497051/) 隨機 17 人、完成 16 人。[三組比較](../src/pharmacy_mcp/data/ddi_batches/20270101-t71b.json)直接測量血漿 estrone 和 estradiol，包含同為 0.625 mg 酯化雌激素的單用和加 1.25 mg methyltestosterone 兩臂。第三臂是結合型雌激素。摘要只報三組間未達顯著，不能推出兩兩差值、等效或安全。[11449079](https://pubmed.ncbi.nlm.nih.gov/11449079/) 比較合劑與安慰劑，17β-estradiol 上升，無同量酯化雌激素單用組，不能據此分離加藥效應或判為衝突。G03B-2 另有 apomorphine 1871327、insulin 9851788，venlafaxine 16645534 維持未解。
- [兩種探針與蛋白結合](../src/pharmacy_mcp/data/ddi_batches/20270101-t71a.json)。10848718 同七人中 metoprolol 暴露上升，另一探針代謝比整體未達顯著但一人表型轉換。19878101 僅見 naproxen 游離比例短暫升高。未從摘要補填 hydroxychloroquine 鹽型或 albumin 來源。
- [兩項術中用量](../src/pharmacy_mcp/data/ddi_batches/20270101-t71ab.json)對應[全文表列](architecture/atc3/t70-sources.json)。40415064 表 1 第 15 列與 37732030 表 VII 第 3 列均未固定肌鬆深度，保留為加藥背景，兩者均不計直接夥伴。

[藥證收件](architecture/atc3/product-114-t71b.json)增加兩份同證 10 mg 單方錠 PDF，未核定適用版次。[途徑複核](architecture/atc3/product-114-t71b-review.json)不把研究夥伴的給藥途徑移用給代表藥。原收件累計 256 份，另保留逾時後重取記錄。286 項仿單對照、27 項來源差異及 38 項暫停均未變。

[圖譜差異](architecture/audits/ddi-20270101-t71b.json)增加六對，共 1,396 對。[出版狀態](architecture/atc3/t71b-status.json)可追溯 1,319/1,319 個 PMID，15481 保留標記。這是書目收件率。全文、撤稿與最新更正須另核。[未解清單](architecture/audits/ddi-20270101-t71b-queue.json)維持 85 組訊號及九組終點。[合併檢索](architecture/atc3/sweep-114-t71b.json)納入 t69all 與 t70，39,675 個 PMID、228 項版本衝突。[閱讀差異](architecture/atc3/reading-changes-t71b.json)新增八項、移出 21 項、保留 1,550 項，移出不表示獲得直接證據。

```sh
python scripts/atc3_product_evidence.py lookup-many NC01796100 AC27528100
python scripts/atc3_product_evidence.py study-delta --batch t71b
python scripts/atc3_product_evidence.py ranked-gaps --batch t71b --needed 1
```

## t72

`lookup` 和 `lookup-many` 對未達三位的席次保留 `ranked_gap.held_by_name`。進入產品審核後，仍有未解研究才會回傳 `ranked_holds.held_by_name`、下一步及兩個否定旗標。查詢以成分分組，和仿單詞彙命中後暫停的 `withheld` 分開。同一夥伴不可以同時計入和保留。缺少此欄位只表示這一版沒有列出未解配對。

在 [t71b](#t71b) 以席次和研究夥伴計數，315 席中 74 席有 98 項未解配對，其餘 144 席中 14 席有 15 項。跨席可能重複，不能當作不同研究或圖譜訊號數。[仍差一位的十席](architecture/atc3/t72-one-short.json)保留來源雜湊，可按指定版本重播。

```sh
python scripts/atc3_product_evidence.py lookup-many BC24027100 BC25413100 AC33873229 NC01796100 AC27528100
python scripts/atc3_product_evidence.py ranked-gaps --batch t71b --needed 1
```

| 代表碼 | 查詢結果與限制 |
| --- | --- |
| BC24027100 imatinib mesylate | 三位直接夥伴，另列 simvastatin [14612892](https://pubmed.ncbi.nlm.nih.gov/14612892/) 的 AUC 差異。 |
| BC25413100 tamsulosin HCl | 三位直接夥伴。產品層有 paroxetine 對照，不能把另兩位自動當作仿單命中。 |
| AC33873229 oxytocin | 四位直接夥伴。另列 dinoprostone 三篇、methylergonovine maleate 兩篇。 |
| NC01796100 methyltestosterone | 第三位夥伴出現後，仍可查 venlafaxine [16645534](https://pubmed.ncbi.nlm.nih.gov/16645534/)，不移入直接途徑或產品配對。 |
| AC27528100 dextromethorphan | 10848718 的給藥途徑不明。未把另一探針的口服途徑或本品的鹽型補入研究。 |

## t73

[六組開放全文方法段檢索](architecture/atc3/t73-methods.json)依次追尚缺一位的成分、藥物刺激反應、濃度及吸收、肌鬆、合劑與單方及鹽型。合計 1,825 筆，按 PMID 去重後 1,739 篇。重用 252 篇已知收件，1,487 篇尚未收件。[類型分流](architecture/atc3/t73-trials.json)排出 302 篇帶試驗標記的文獻，另 1,185 篇留待其他路徑追查。試驗類型有衝突時另列，不自動選用任一版本。

- [16 頁固定清單](architecture/atc3/t73-selection.json)以 PMID 數值排序，每頁最多 20 篇，逐一核對[PubMed 回應](architecture/atc3/t73-receipts.json)、[書目版本](architecture/atc3/t73-preflight.json)與[PMCID](architecture/atc3/t73-checked.json)。試驗類型分成計畫書 21 篇、獸醫標記 5 篇、待核族群與試驗臂 276 篇。[34545997](https://pubmed.ncbi.nlm.nih.gov/34545997/) 在最後一組，撤稿標記優先，停止採用。沒有獸醫標記也須核實族群。
- 收件與核讀分開。若 PMC 回傳文章集合，僅在恰有一篇、PMID 和 PMCID 都符合，且原始檔雜湊及段落定位可重播時接受。原文不隨庫發布。
- 這批不計入研究夥伴。沿用 315/459，重播需本機原始快取。對照輸出中的 `pages` 與固定清單，再以 `--selection` 驗收實際收件。

```sh
d=docs/architecture/atc3
c=.cache/atc3
set -- "$c" "$d/sweep-114-t71b.json" "$c"/t73epmc-*.json
PYTHONPATH=src python scripts/atc3_method_leads.py "$@" --trial-prefix t73-trial
PYTHONPATH=src python scripts/atc3_method_leads.py "$@" --selection "$d/t73-selection.json" --receipts "$d/t73-receipts.json" --preflight "$d/t73-preflight.json"
```

## t74b

[原始研究](../src/pharmacy_mcp/data/ddi_batches/20270101-t74b.json)與[本批差異](architecture/audits/ddi-20270101-t74b.json)新增四組配對，合計 1,400 對。[出版狀態](architecture/atc3/t74b-status.json)收件 1,322/1,322 篇，15481 仍有標記。[固定分母](architecture/atc3/progress-114-t74b.json)至少一位 335/459、三位 315/459（68.63%）、欄位相符且有三位 203 席，均不變。距離 414 尚差 99。[未解清單](architecture/audits/ddi-20270101-t74b-queue.json)由 85 增至 86 組訊號，另九組終點。

| 研究 | 原文與限制 |
| --- | --- |
| [37789351](https://pubmed.ncbi.nlm.nih.gov/37789351/) | 106 人隨機，86 人完成。表二中漱口液、colchicine、合用組十二個月的平均潰瘍嚴重度分數為 15.7、17.7、19.2。正文另列 74 人。低於 20 分者共 54 人，54/86 約 63%，54/74 約 73%。摘要稱無顯著差異卻列 p<0.05。表二標記是對基線或前次的比較。單用漱口液組在間歇期仍漱口，合用組只在發作時漱口。待核組間檢定與分母。 |
| [26764413](https://pubmed.ncbi.nlm.nih.gov/26764413/) | 同 21 人完成兩次交叉訪視。表一中 phenylephrine 負荷時心率 47.3 對 52.7 次/分，P<0.002。對 phenylephrine 及 sodium nitroprusside 的收縮壓敏感度 P 分別為 0.073、0.158。勿把心率差異套給血壓或另一刺激藥，未明列 ivabradine 鹽型。 |
| [34240455](https://pubmed.ncbi.nlm.nih.gov/34240455/) | 表四的 donepezil AUCτ 第 21 日對第 −1 日幾何均值比分別為 1.155、1.055、1.106。TAK-071 各隊列在方法列活性藥六人、安慰劑兩人，表列各八人。保留 90% 區間，待核分析集。hypromellose 為賦形劑。 |

[按碼核對](architecture/atc3/product-114-t74b.json)時，colchicine 錠 NC062711G0 從 `ranked_holds`、點眼液 AC36654477 從 `ranked_gap` 都可找到未計分的 37789351。[藥證資料](architecture/atc3/identity-114.json)標示點眼液，試驗用的是溶錠漱口後吐掉。產品層仍有 286 項對照、27 項來源差異、38 項暫停。

[全文定位](architecture/atc3/t74-sources.json)九篇與[歷史收件](architecture/atc3/t74-archive-sources.json)一篇分開，對應[審讀筆記](architecture/atc3/t74-notes.json)和[舊頁筆記](architecture/atc3/t74-old-notes.json)。37789351 經 Europe PMC 逾時，改由 PubMed Search MCP 取得 PMC 單篇集合，雜湊涵蓋原始 XML。[閱讀工作表](architecture/atc3/t74-reading.json)保留 292 篇待讀與一篇撤稿。[合併收件](architecture/atc3/sweep-114-t74b.json)共 39,977 個 PMID、228 項版本衝突。[新增共現線索](architecture/atc3/reading-changes-t74b.json)僅一筆，[19395457](https://pubmed.ncbi.nlm.nih.gov/19395457/) 的 calcium 出現在受體名稱、human immunoglobulin 是融合蛋白的一部分。研究比較 atacicept 與安慰劑，未建立這兩項的共同給藥。

```sh
python scripts/atc3_product_evidence.py lookup-many NC062711G0 AC36654477
d=docs/architecture/atc3
c=.cache/atc3
set -- "$c" "$d/sweep-114-t71b.json" "$c"/t73epmc-*.json
PYTHONPATH=src python scripts/atc3_method_leads.py "$@" --selection "$d/t73-selection.json" --receipts "$d/t73-receipts.json" --preflight "$d/t73-preflight.json" --source-notes "$d/t74-notes.json" --reading-pages
PYTHONPATH=src python scripts/atc3_method_leads.py "$@" --archive-preflight "$d/t74-archive-preflight.json" --source-notes "$d/t74-old-notes.json"
```

## t75

[重播 302 篇的閱讀順序](architecture/atc3/t75-priority.json)時，先保留已核對的九篇及一篇撤稿。其餘 292 篇依書目類型、題名及摘要第一次命中的字元位置分流。14 篇查物種、27 篇查試驗計畫、12 篇查詞彙角色、9 篇查分組、15 篇查暴露，另 215 篇未命中特定詞，保留待讀。優先順序不等於研究排除或確認。重跑會核對原始頁、PMID、PMCID、摘要版本和已核對的 XML。

[比較組別](architecture/atc3/t75-arms.json)九篇、[暴露線索](architecture/atc3/t75-exposure.json)十五篇均已核摘要。40111362 的 AUC 是分類效能，41039299 的 AUC 是心率變化，39259072 的 clearance 是病毒清除。[19395457 的成分共現](architecture/atc3/t75-roles.json)源於融合蛋白的描述，沒有證實鈣與免疫球蛋白分別給藥。

[追加五篇筆記](architecture/atc3/t75-notes.json)與[段落及表列雜湊](architecture/atc3/t75-sources.json)都不計入圖譜。合併後全文 14 篇、隔離 1 篇、待全文 287 篇。上批另讀的歷史文獻 27536443 不在這 302 篇內。分數維持 315/459。

| 研究 | 判讀 |
| --- | --- |
| [19549737](https://pubmed.ncbi.nlm.nih.gov/19549737/) | 摘要低鹽層句列 P=0.004，正文將此數字用於補鹽整體比較，與飲食交互作用 P=0.02，低鹽層另列 P=0.02。保留表三各療程資料，不把不同檢定互換。 |
| [29985978](https://pubmed.ncbi.nlm.nih.gov/29985978/) | 群體給藥時，不能使用 ivermectin 者可改用外用 permethrin。無法分離此亞組的合用結果，仍缺第三位夥伴。 |
| [38552276](https://pubmed.ncbi.nlm.nih.gov/38552276/) | 睪固酮與維生素 D3 兩因子試驗，37 人跌倒 72 次。合用對安慰劑的跌倒率比 1.01，95% CI 0.39–2.64。作者稱交互作用未達顯著，此比值不能用作交互作用係數。 |
| [22251436](https://pubmed.ncbi.nlm.nih.gov/22251436/) | 16 人藥動部分，maraviroc 兩劑量下 methotrexate 的 AUC0–4 比為 0.96、1.18。110 人療效部分是另一批人。 |
| [31621054](https://pubmed.ncbi.nlm.nih.gov/31621054/) | methotrexate 劑量較高時 vidofludimus 谷濃度較低，P=0.023。背景劑量依原療程分層，未隨機分派，BCRP 競爭仍是假說。 |

以原始快取重播分流，再加入第二批筆記。新增筆記若有重複 PMID 或來源內容變動，先停止並查明版本。

```sh
d=docs/architecture/atc3
set -- .cache/atc3 "$d/sweep-114-t71b.json" "$d/t71b-status.json" "$d/t73-receipts.json" "$d/t73-methods.json" "$d/t74-notes.json" --prefix t73-trial
PYTHONPATH=src python scripts/atc3_trial_priority.py "$@"
PYTHONPATH=src python scripts/atc3_trial_priority.py "$@" --additional-notes "$d/t75-notes.json"
```

## t76b

從 [t75 全文定位與雜湊](architecture/atc3/t75-sources.json)回查[四組配對](../src/pharmacy_mcp/data/ddi_batches/20270101-t76b.json)。[文獻收件核對](architecture/atc3/t76b-status.json)涵蓋 1,326 篇。[未解清單](architecture/audits/ddi-20270101-t76b-queue.json)保留 87 組訊號及九組終點。

- [22251436](https://pubmed.ncbi.nlm.nih.gov/22251436/) 的藥動學部分收 16 人，一人退出，另有 110 人療效部分。穩定 methotrexate 下加入每日兩次 maraviroc 150 或 300 mg，第一週相對篩檢期的 AUC₀₋₄ 比為 0.96、1.18。沒有區間可判等效，口服描述須核對指的是哪一藥。
- [31621054](https://pubmed.ncbi.nlm.nih.gov/31621054/) 依原有 methotrexate 劑量分層，vidofludimus 谷濃度呈反向關聯（P＝0.023）。劑量未隨機分派，BCRP 仍是假說，不計分。
- [19549737](https://pubmed.ncbi.nlm.nih.gov/19549737/) 表三所列 telmisartan 下尿白蛋白排泄量降幅，低鹽飲食組安慰劑與補鹽為 42.3% 與 9.5%，高鹽組為 30.9% 與 28.1%。摘要把 P＝0.004 放在低鹽層，正文將它列在整體分析，飲食交互項與低鹽段落各見 P＝0.02。待核原分析與更正，三席都暫緩。固定順序加入的利尿劑不另計。
- [38552276](https://pubmed.ncbi.nlm.nih.gov/38552276/) 的 2×2 試驗有 91 名男性，37 人跌倒共 72 次。未見顯著交互作用。1.01（95% CI 0.39–2.64）是合併給藥對安慰劑的比值，不能當成交互項。經皮 testosterone 與 AC13985209 肌注酯劑途徑不同。

重播 `python scripts/atc3_product_evidence.py lookup-many BC22726100 AC13985209 NA15737209 AC35639312 AA10654277`，對照[品項覆核](architecture/atc3/product-114-t76b-review.json)及[閱讀差異](architecture/atc3/reading-changes-t76b.json)。五碼均不可直接移用於臨床。[固定分母](architecture/atc3/progress-114-t76b.json)中 methotrexate 8 → 9、testosterone 3 → 4。至少一夥伴 335/459，至少三夥伴仍為 315/459（68.63%）。距 414 尚差 99。

## t77a

在開發環境從代表健保碼核對研究。只接受凍結清單內的完整碼，批次中有未知碼就中止。

```sh
python scripts/atc3_product_evidence.py lookup-many BC24027100 BC25413100 AC33873229 BC22726100
python scripts/atc3_product_evidence.py pending-routes
```

低於三位夥伴的 144 席仍用 `ranked_gap`。其餘 315 席查 `ranked_evidence.direct_by_name` 可取得完整計分夥伴及 PMID，爭議另看 `ranked_holds`。以 t76b 實查，三藥依序 3、3、4 位。[21219400](https://pubmed.ncbi.nlm.nih.gov/21219400/) 的摘要明載 acetaminophen 口服，imatinib 途徑仍待查。[19741494](https://pubmed.ncbi.nlm.nih.gov/19741494/) 產後 20 人亞組的 oxytocin 途徑待查。BC22726100 的九位夥伴包含 maraviroc，aspirin 留在爭議欄。

`pending_routes` 逐一核對當前代表碼、夥伴與 PMID。批次輸出按受影響的代表碼數排序，先看能同時核對多碼的原文。t76b 的 1,428 筆待辦合併為 795 篇。

| 狀態 | 筆數 | 下一步 |
|---|---:|---|
| arm_not_screened | 1,052 | 本碼此夥伴尚無途徑紀錄，不能借同篇另一組的資料 |
| study_route_unknown | 245 | 核原文方法、劑型及研究對象 |
| product_comparison_pending | 131 | 研究途徑已記錄，續核台灣品項身分與仿單 |

同篇可含多種藥物或方向，不能整篇一併放行。已知途徑不同的紀錄仍在 `route_screen`，不重列為缺失。待辦為空不代表產品相符或可安全併用。這份工作表不更動三夥伴計分。

## t77

[五組方法段查詢](architecture/atc3/t77-methods.json)針對 stanozolol、neomycin sulfate、trazodone hydrochloride、noscapine 與 dantrolene。291 筆命中合併為 290 個 PMID，81 個已有收件。209 個新線索中有十個符合試驗類型篩選，合成[一頁 PubMed 收件](architecture/atc3/t77-receipts.json)。[十篇全文定位](architecture/atc3/t77-sources.json)及[完成狀態](architecture/atc3/t77-reading.json)只涵蓋這一頁。其他 199 個新線索未做逐篇判定。t76b 計分仍為 315/459。

| PMID | 為何不能新增夥伴 |
|---|---|
| [29326296](https://pubmed.ncbi.nlm.nih.gov/29326296/)、[30354975](https://pubmed.ncbi.nlm.nih.gov/30354975/) | 同屬 SISTERS（NCT01032239），常規治療組可選 dantrolene，未分離合用效果。另保留次要終點。 |
| 31078139、32085529、40344664、42327813 | 排除正在或近期服藥者，或研究期間禁用。 |
| 35133630、40056908 | trazodone 是篩選或問卷選項，無法核實共同用藥時序。 |
| 38950995、40371642 | 前者計畫收集背景用藥。後者將六種療法合為比較組，42 人有 63 個療程斜率，不能當作 63 人或六藥合用。 |

重播[本批](architecture/atc3/t77-priority.json)和[前兩批](architecture/atc3/t77-prior.json)時，使用原始收件與經雜湊核對的 XML。只搜尋完整 NCT 八位編號，分開列 PubMed 摘要、JATS 各段摘要與正文，不掃文末參考書目。正文可能引述他人研究。僅有同一個編號的文章先共讀，沒有編號也保留。40371642、31621054、32222912 摘要各出現一個，正文各出現五、五、兩個，須核對試驗用途。不得據此相加人數、合併結果、認定試驗衝突或提高分數。

```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/atc3_trial_priority.py .cache/atc3 "$d/sweep-114-t76b.json" "$d/t76b-status.json" "$d/t77-receipts.json" "$d/t77-methods.json" "$d/t77-notes.json" --prefix t77-trial --check-registrations
PYTHONPATH=src python scripts/atc3_trial_priority.py .cache/atc3 "$d/sweep-114-t71b.json" "$d/t71b-status.json" "$d/t73-receipts.json" "$d/t73-methods.json" "$d/t74-notes.json" --prefix t73-trial --additional-notes "$d/t75-notes.json" --check-registrations
```

### 優先品項來源追查

2027-01-01 以 PubMed Search MCP 查 [PMC3040540](https://pmc.ncbi.nlm.nih.gov/articles/PMC3040540/)。Europe PMC 重試後仍失敗，NCBI PMC 回傳前置資料與出版方限制下載 XML 正文的提示（SHA-256 `5e56328896877c602f16e7263e27c629c16f7be6da2f213068f1aebc4eee2216`）。待以獲授權的原文核對 imatinib 途徑，以及[仿單與摘要](architecture/atc3/product-114-s20b-review.json)連續八天和第 2 至 8 天的差異。另重讀 [19741494](https://doi.org/10.1097/ALN.0b013e3181b437e0) 的 s17-oxytocin-anaesthesia 收件，無 PMCID，產後亞組仍待方法全文。不得由 phenylephrine 的給藥方式代填。

## t78b

[凍結進度](architecture/atc3/progress-114-t78b.json)中 C01C-2 從零增至四位夥伴。至少一位 335 → 336/459，至少三位 315 → 316/459（68.85%），[剩餘 143 席](architecture/atc3/triage-114-t78b.json)中還須 98 席達到三位才滿 414。按名稱 294 → 295/436，額外高風險 10/10。原始欄位一致且達三位仍為 203 席。不得將名稱層的增量視為產品驗證。

[兩頁收件](architecture/atc3/t78-receipts.json)按 PMID 合為 76 篇，八篇曾收件。[預檢](architecture/atc3/t78-preflight.json)隔離 9241098 版本差異，舊版 phenylephrine 記錄不覆寫。下列三篇按摘要建檔，未核完整方法。[第一筆 desipramine](../src/pharmacy_mcp/data/ddi_batches/20270101-t78a.json)及[其餘四筆觀察](../src/pharmacy_mcp/data/ddi_batches/20270101-t78b.json)依研究終點保存，不將同一人的不同試驗期視為不同個案。

| 健康男性手背靜脈研究 | 結果與限制 |
|---|---|
| [8703648](https://pubmed.ncbi.nlm.nih.gov/8703648/) 8 人 | desipramine 100 mg 後 noradrenaline 劑量反應曲線左移，劑量比 0.26。methoxamine 未見顯著位移，支持再攝取抑制假說。 |
| [10510145](https://pubmed.ncbi.nlm.nih.gov/10510145/) 15 人 | venlafaxine 150 mg 與 desipramine 100 mg 相對安慰劑的 log ED50 差為 −0.49、−0.34，局部收縮反應增強。不能代入 75 mg。paroxetine 20 mg 未見影響，區間未列，無法據此排除作用。 |
| [9517371](https://pubmed.ncbi.nlm.nih.gov/9517371/) 12 人 | nadolol 40 mg 的 log ED50 差 0.06，95% CI −0.35 至 0.46。另一臂 bisoprolol 的收縮反應檢定 P<0.01，log ED50 差的區間跨零。先分別核對統計方法及終點，不計該臂。 |

[鹽名判讀與雜湊](architecture/atc3/t78-salt.json)保留原文位置。三篇明載 noradrenaline acid tartrate。[PubChem 25127519](https://pubchem.ncbi.nlm.nih.gov/compound/25127519) 同列該名與 (−)-norepinephrine (+)-bitartrate。[一水合物 3047796](https://pubchem.ncbi.nlm.nih.gov/compound/3047796) 的兩個非水組分立體化學相符。[71311448](https://pubchem.ncbi.nlm.nih.gov/compound/71311448) 雖有 hydrogen tartrate 名稱，胺的立體化學不同，排除。只對照至排名所列的 bitartrate 鹽名，不指定試驗製劑的 CID、結晶水或效價基準。

[AC59737219 收件](architecture/atc3/product-114-t78b.json)與[途徑覆核](architecture/atc3/product-114-t78b-review.json)保留衛部藥製字第059737號的版本雜湊。性狀及第 1 節列 1:1 酸性酒石酸鹽含一個結晶水，每毫升相當於游離鹼 1 mg。第 3 節稀釋後大靜脈輸注與研究同為靜脈，但局部手背試驗無法預測全身血壓或指導用量。第 7 節的 Imipramine 類警語不能代填四個具名配對。ephedrine 仍保留爭議。待查核准版、試驗用製劑和全身作用。

```sh
python scripts/atc3_product_evidence.py lookup AC59737219
python scripts/atc3_product_evidence.py study-delta --batch t78b
```

以 `query_pharmacy` 執行 `{"intent":"interaction","query":"norepinephrine (as bitartrate)","context":{"partner":"venlafaxine"}}`。交換查詢順序仍由 venlafaxine 影響局部收縮反應。未指明鹽型的 norepinephrine 不自動套用此研究。

[跨批盤點](architecture/atc3/sweep-114-t78b.json) 3,779 頁、40,055 篇，228 篇版本差異。[閱讀差異](architecture/atc3/reading-changes-t78b.json)保留 1,559 項。[出版追蹤](architecture/atc3/t78b-status.json)涵蓋圖譜 1,329 篇，15481 題名警示仍在。[未解清單](architecture/audits/ddi-20270101-t78b-queue.json)有 87 組訊號、九組待核終點。

### 三藥雙向回放

同一批以 [t77a 的三個健保碼](#t77a)讀取十個計分夥伴，透過共用查詢介面正反各查一次。二十次均可取得結果，正反向的 PMID 及方向相符。以 oxytocin 和 phenylephrine 為例，[19741494](https://pubmed.ncbi.nlm.nih.gov/19741494/) 的 80 μg 亞組及 [26421702](https://pubmed.ncbi.nlm.nih.gov/26421702/) 的 50 μg 預處置為不同療程，後者保留峰值及時間平均反應。兩篇只算一個夥伴。查詢成功不表示已排除風險。

```python
import asyncio
from pharmacy_mcp.application.harness import PharmacyHarness

async def replay():
    harness = PharmacyHarness()
    for drug, partners in {
        "imatinib mesylate": ["acetaminophen", "ketoconazole", "rifampin"],
        "tamsulosin hcl": ["finasteride", "mirabegron", "paroxetine"],
        "oxytocin": ["calcium chloride", "dexmedetomidine", "ergometrine maleate", "phenylephrine"],
    }.items():
        for partner in partners:
            for left, right in [(drug, partner), (partner, drug)]:
                result = await harness.query(left, intent="interaction", context={"partner": right})
                page = result.data["provider_results"]["ddi-evidence"]
                print(left, right, result.status, list(page["research"]))
                for claim in page["claims"]:
                    for study in claim["studies"]:
                        print(study["pmid"], study["direction"], study["endpoint"])

asyncio.run(replay())
```

## t79

以原始快取重播兩批收件，逐一核對搜尋頁雜湊、PMID 順序及版本。輸出只列變動，適合交班時先決定重讀順序。

```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/atc3_conflict_review.py .cache/atc3 "$d/sweep-114-t78b.json" "$d/t78b-status.json" --changes-from "$d/sweep-114-t03b.json" "$d/t03b-status.json"
```

省略 `--changes-from` 及後方兩個檔名會輸出[完整 228 篇](architecture/atc3/t79-conflicts.json)。180 篇待查收件格式，八篇待查空白差異，40 篇待取文字。[前後差異](architecture/atc3/t79-changes.json)列出新增的 30704023，以及只變更收件來源的 21118175、33478218、37042928、9241098。其餘 223 篇免於本次重讀，減少 97.8% 的人工重讀項目。這個比例不代表節省同等時間或提高證據涵蓋率。

[9241098](https://pubmed.ncbi.nlm.nih.gov/9241098/) 的 C07A-0 只收摘要前綴，MeSH 也有差異。s25-phenylephrine-vaso、t78-acid 和 t78-hand 的完整摘要相同。這是收件格式差異，無從認定研究結論矛盾。仍須查原文的研究用藥、順序及終點。保留隔離，不以多數決放行。

若同一 PMID 同時有多種異動，依序列新增或消失、版本集合改變、判讀改變、收件來源改變。每列保留前後的判讀與來源。原本隔離的項目從新版消失也要追查，不能據此自動解決。

## t80

[凍結十席](architecture/atc3/t80-one-short.json)逐碼再查，涵蓋 stanozolol、iron hydroxide polymaltose complex、fusidic acid、neomycin sulfate、chlorambucil、dantrolene、risdiplam、trazodone hydrochloride、permethrin 與 noscapine。[七頁有檢索警示](architecture/atc3/t80-intake.json)，改查精確詞與鄰近詞並保留原警示。[11 頁有效收件](architecture/atc3/t80-receipts.json)含一次零命中，經[歷史核對](architecture/atc3/t80-preflight.json)共 231 篇，209 篇曾收件。新增 22 篇逐碼記錄原因和下一步，21 篇有可核對的摘要。這十席仍各有兩位計分夥伴，總計 316/459。

- [7974947](https://pubmed.ncbi.nlm.nih.gov/7974947/) 的 63 人中 55 人完成。yohimbine 加 trazodone 比較安慰劑，缺兩種單方對照，鹽型也待核。
- [3902374](https://pubmed.ncbi.nlm.nih.gov/3902374/) 有 5 人單用 fusidic acid，15 人合併其他抗生素。摘要未明列夥伴與分層反應。
- [29170253](https://pubmed.ncbi.nlm.nih.gov/29170253/) 通信無摘要。Europe PMC 取文失敗，NCBI PMC6058772 XML 僅提供前置資料。取得合法全文後先查轉組時序，不從題名推算合用。
- [40894163](https://pubmed.ncbi.nlm.nih.gov/40894163/) 是先前收件的預印本。需追正式論文及 NCT04134845 的誘發方式。不能把靜脈給藥後的反應視為兩藥交互作用。

[閱讀筆記](architecture/atc3/t80-notes.json)提供 `decisions` 時，每個新 PMID 在每個相關健保碼都須恰有一次處置。隔離、缺摘要及已讀摘要不可互換。重複收件仍可重讀，不能充作新增。重播[逐席差異](architecture/atc3/t80-recheck.json)須有同版原始快取。

```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/ddi_update.py replay-intake .cache/atc3/hits "$d/t80-intake.json" "$d/t80-receipts.json"
PYTHONPATH=src python scripts/atc3_gap_recheck.py .cache/atc3 "$d/t80-one-short.json" "$d/t80-receipts.json" "$d/t80-preflight.json" "$d/t80-notes.json"
```

## t81

以 [t80 收件判讀](architecture/atc3/t81-notes.json) 的 PMID、原始 XML 雜湊及段落、表列重播[逐格核對](architecture/atc3/t81-sources.json)。本機須有同版全文快取。

```sh
PYTHONPATH=src python scripts/atc3_cohort_rows.py .cache/atc3 docs/architecture/atc3/t80-preflight.json docs/architecture/atc3/t81-notes.json
```

- [日本眼膏處方研究](https://pmc.ncbi.nlm.nih.gov/articles/PMC5825390/)表一與本文的 12 個月接觸性皮膚炎診斷可追溯。兩個含 fradiomycin sulfate 複方的比較組用了其他抗生素或類固醇，無法分離複方中單一成分的影響。
- [兒童疥瘡研究](https://pmc.ncbi.nlm.nih.gov/articles/PMC12606935/)依支付能力等因素選擇療程。表五先列 permethrin 單用，再列加 ivermectin。全組分母 150、80，配對後各 70。用表頭人數計算粗比例並四捨五入至小數一位，第 2 至 4 週治癒率 12 格相符。全組單用復發 26/150 算得 17.3%，刊載 17.1%。復發與任一不良事件共八格均保留雙值，待查有效分母、失訪及加權。無法據此判定原文錯誤。表六先列合用組，18 與 4 是事件件數，不能換成人數。

兩篇均不新增可計分夥伴。316/459，距 414 席仍差 98。

## t82b

用 `query_pharmacy` 傳入 `{"intent":"interaction","query":"somatropin","context":{"partner":"leuprorelin"}}`。反查仍以 somatropin 為觀察對象，回傳 partial 和提前停藥警語。

[PMID 29669803](https://pmc.ncbi.nlm.nih.gov/articles/PMC5952247/) 方法段列 Humatrope 及 Enantone 三個月劑型。[EMA](https://www.ema.europa.eu/en/medicines/human/referrals/somatropin) 的 somatropin 名單包含 Humatrope，沿用[歐盟收件的 nordiEU 雜湊](architecture/atc3/s76b-labels.json)。此處只對照成分。台灣 KC00932244 不能據此認定與試驗品相同。

| 研究群體或終點 | 加 leuprorelin | 單用 somatropin | 判讀範圍 |
|---|---:|---:|---|
| 隨機分派 | 45 | 44 | 一人未治療，生長分析共 88 人 |
| 兩年生長速度，平均值（SD）cm/年 | 4.9（1.3） | 7.8（3.4） | 各訪視觀察值，分母待核。停用 leuprorelin 後見追趕現象 |
| 治療中骨折人數／安全性群體 | 7/46 | 3/45 | 摘要人數與此一致。按實際給藥重分一人，另納三人只做安全性分析 |
| 可評估近成人身高 | 19 | 16 | 提前停藥，無法正式比較 |

[圖譜](../src/pharmacy_mcp/data/ddi_batches/20270101-t82b.json)只將兩年描述性次要終點列為觀察方向。不可推論分子拮抗、最終身高、因果風險或劑量調整。[方法段檢索](architecture/atc3/t82-methods.json)的 408 篇中，116 篇已有收件，292 篇待查。重用 t40-new-1，依[筆記](architecture/atc3/t82-notes.json)鎖定[段落](architecture/atc3/t82-sources.json)。用同一批本機快取重播。

```sh
export PYTHONPATH=src
c=.cache/atc3
d=docs/architecture/atc3
python scripts/atc3_method_leads.py "$c" "$d/sweep-114-t78b.json" "$c"/t82epmc-*.json "$c"/t83epmc-*.json --additional-receipt "$d/t80-receipts.json"
python scripts/atc3_preflight.py "$c" "$d/sweep-114-t78b.json" "$d/t78b-status.json" "$d/t82-archive.json"
python scripts/atc3_method_leads.py "$c" "$d/sweep-114-t78b.json" "$c/t83epmc-co.json" --archive-preflight "$d/t82-preflight.json" --source-notes "$d/t82-notes.json"
```

[圖譜差異](architecture/audits/ddi-20270101-t82b.json)新增一對一篇，共 1,409 對、[1,330 篇](architecture/atc3/t82b-status.json)，保留 15481 題名警示。[固定分母](architecture/atc3/progress-114-t82b.json)至少一位由 336 增至 337，至少三位維持 316/459，距 414 差 98。另列高風險 10/10。加入 t80 收件後累計 3,790 頁、40,077 篇、228 項版本衝突，[待讀變動](architecture/atc3/reading-changes-t82b.json)為零，仍有 1,559 項。

## t83

用已在 review 目錄的全文排定 PubMed 收件。只納入前次 sweep 未見且身分無歧義的 PMID。缺檔留在原待查清單。檔案內 PMID 或 PMCID 不符、多篇共檔、缺正文均停止。每頁最多 20 篇，先以整數 PMID 排序。新增快取後產生的頁面可能不同，核對歷史批次時沿用[凍結選取](architecture/atc3/t83-selection.json)。

從 t82 的 292 篇新線索中取得[一頁九篇](architecture/atc3/t83-receipts.json)，[收件身分](architecture/atc3/t83-checked.json)及[原文段落與表格](architecture/atc3/t83-sources.json)皆可重播。另 283 篇未在此批核讀。九篇均未增加可計分夥伴。

- [31529094 表三](https://pmc.ncbi.nlm.nih.gov/articles/PMC6802569/) 中，pitolisant 試驗曾合用 sodium oxybate 的 11 人有 9 人納入未填補缺值的比較。嗜睡量表變化 −3.8（95% CI −7.69 至 0.14），單用 29 人為 −5.4（−7.73 至 −3.10）。兩者均為組內變化。不能推算兩藥交互作用，亦不能替代 P14-07 的原始論文。
- [37008942](https://pmc.ncbi.nlm.nih.gov/articles/PMC10064858/) 合用 Zomacton 與 triptorelin acetate，缺單用臂。[37964949](https://pmc.ncbi.nlm.nih.gov/articles/PMC10641280/) 的品名、廠商及觸發劑單位待核，保留原記載。[其餘逐篇筆記](architecture/atc3/t83-notes.json)列出不同隊列、安慰劑、刺激方案和麻醉總用量的判讀限制。

```sh
export PYTHONPATH=src
c=.cache/atc3
d=docs/architecture/atc3
replay_cached_methods() {
  python scripts/atc3_method_leads.py "$c" "$d/sweep-114-t82b.json" "$c"/t82epmc-*.json "$c"/t83epmc-*.json "$@"
}
replay_cached_methods --cached-prefix t83-new
replay_cached_methods --selection "$d/t83-selection.json" --capture-plan
python scripts/atc3_preflight.py "$c" "$d/sweep-114-t82b.json" "$d/t82b-status.json" "$d/t83-receipts.json"
replay_cached_methods --selection "$d/t83-selection.json" --receipts "$d/t83-receipts.json" --preflight "$d/t83-preflight.json" --source-notes "$d/t83-notes.json"
```

## t84b

### 更正前批的加藥分類

[29669803](https://pmc.ncbi.nlm.nih.gov/articles/PMC5952247/) 只有 somatropin 單用及加用 leuprorelin 的生長比較，缺 leuprorelin 單用組及獨立交互作用估計。t82b 把生長速度下降當成直接作用，超過原始證據。最新版雙向查詢為 `add_on_only`、`joint_response`，不指定受影響藥物。舊版可重播，兩年觀察值和原方向保留。批次打包可用 `--add-on-reviews docs/architecture/atc3/t84-add-on.json` 套用[限縮紀錄](architecture/atc3/t84-add-on.json)。限單一未爭議的已定位隨機試驗，逐一比對藥對順序、原始批次、終點、位置和全文雜湊。重複套用或來源改變即停止。

### 分開血小板反應與臨床血栓

查 `{"intent":"interaction","query":"aspirin","context":{"partner":"darbepoetin alfa"}}`。結果為未解。[43121410 表二](https://pmc.ncbi.nlm.nih.gov/articles/PMC13819979/) 的晚期腎病試驗採固定順序。V3 單用期、V4 每日加 aspirin 75 mg 期間、V5 洗除期各 23、20、15 人。花生四烯酸誘發的聚集中位數依序為 118、29、118 U。表註 c 比較 V3 與 V4，P 刊為 0.000，不能當成零。ADP 的 P=0.032 與 V2 比較。摘要概述 ASA 未引起可量測的止血變化，正文討論另列預期 COX-1 抑制例外。仍缺配對分母及獨立 aspirin 組。不得由此推論血栓預防或安全性。

### 收件及差異

[283 篇選取](architecture/atc3/t84-selection.json)全部經 15 頁 [PubMed 收件](architecture/atc3/t84-receipts.json)、[預查](architecture/atc3/t84-preflight.json)與[身分核對](architecture/atc3/t84-checked.json)。[已讀 13 篇原文](architecture/atc3/t84-sources.json)，含缺摘要的 [36542478](https://pmc.ncbi.nlm.nih.gov/articles/PMC9770039/)，暴露為社區水質。33732976 撤稿，另有 [269 篇待讀摘要](architecture/atc3/t84-reading.json)。重播需保有相同收件及 XML。

```sh
export PYTHONPATH=src
c=.cache/atc3
d=docs/architecture/atc3
python scripts/atc3_preflight.py "$c" "$d/sweep-114-t82b.json" "$d/t82b-status.json" "$d/t84-receipts.json"
python scripts/atc3_method_leads.py "$c" "$d/sweep-114-t82b.json" "$c"/t82epmc-*.json "$c"/t83epmc-*.json --additional-receipt "$d/t83-receipts.json" --selection "$d/t84-selection.json" --receipts "$d/t84-receipts.json" --preflight "$d/t84-preflight.json" --source-notes "$d/t84-notes.json" --reading-pages
```

[圖譜差異](architecture/audits/ddi-20270101-t84b.json)增加一對一篇，累計 1,410 對、1,331 篇，88 個訊號與 9 個終點待查。[固定分母](architecture/atc3/progress-114-t84b.json)至少一位 337 → 336，至少三位維持 316/459，距 414 差 98。高風險另計 10/10。合併 t83、t84 後共 3,806 頁、40,369 個 PMID，228 個版本衝突，原[跨批待讀項](architecture/atc3/reading-changes-t84b.json)仍為 1,559。

## t85b

[17479164](https://pmc.ncbi.nlm.nih.gov/articles/PMC1865086/) 直接比較兩種單方、合用與雙安慰劑。使用 `{"intent":"interaction","query":"somatropin","context":{"partner":"pioglitazone"}}` 或反查，回傳聯合反應及各單方觀察。雙盲 2×2 試驗隨機分派 81 人，76 人接受分派治療，62 人有追蹤並納入分析，允許調整劑量。試驗在美國進行，對象為腹部肥胖合併葡萄糖耐受不良成人。

| 主要終點 | 時點 | 觀察 |
|---|---|---|
| CT 內臟脂肪面積 | 治療第 40 週 | GH、pioglitazone、合用分別下降 13.1%、6.4%、16.6%。合用相對雙安慰劑的平均變化差 −31.4 cm²（95% CI −56.5 至 −6.3）。 |
| 胰島素抑制試驗 | 方法段明列洗除 3 至 4 週後 | 合用相對安慰劑的穩態血糖變化差 −55.3 mg/dL（95% CI −103.9 至 −6.7）。不當成投藥中反應。 |

[圖譜](../src/pharmacy_mcp/data/ddi_batches/20270101-t85b.json)只採 CT 終點。沒有把合用相對安慰劑的結果解讀成交互作用係數、協同或臨床建議。另保留第 12 週 GH 組內空腹血糖次要比較，正文列 P＜0.01，圖說列 P＝0.01，待查未四捨五入數值。

- [美國製劑核對](architecture/atc3/t85-identity.json)依方法段第六段的廠牌，對照 [Nutropin AQ](https://api.fda.gov/drug/drugsfda.json?search=products.brand_name:%22NUTROPIN%20AQ%22&limit=5) 的 BLA020522 產品 001 及 [Actos](https://api.fda.gov/drug/drugsfda.json?search=products.brand_name:ACTOS&limit=2) 的 NDA021073 產品 002。前者登錄 Discontinued 僅限該美國品項，後者以 pioglitazone 鹼基當量標示。未據此認定實際批號、其他規格或台灣產品狀態。
- 重播 [t84b](#t84b) 的方法段命令，將筆記改為 [t85-notes.json](architecture/atc3/t85-notes.json) 並去掉 `--reading-pages`，可比對[正文位置及雜湊](architecture/atc3/t85-sources.json)。巢狀結果標題逐層唯一才接受。
- [差異](architecture/audits/ddi-20270101-t85b.json)新增一對一篇。[覆蓋](architecture/atc3/progress-114-t85b.json)至少一位 336 → 337，至少三位維持 316/459，仍差 98 席。t84b 的加藥更正不變。

## t86

[283 篇](architecture/atc3/t86-methods.json)中 240 篇在方法段檢索缺明確試驗標籤。[17479164](#t85b) 在三頁均標為 research-article 及 journal article，題名的 factorial 讓它進入[比較組待查](architecture/atc3/t86-before.json)。核讀原文後從 12 個提示移去一個，留 [11 個](architecture/atc3/t86-after.json)。標籤只決定閱讀順序。

[初篩 29 篇](architecture/atc3/t86-notes.json)涵蓋比較組、暴露、其他角色和研究方案。另看[物種提示 42 篇](architecture/atc3/t86-species.json)。例如 32073221 同時有人體和小鼠資料。不能以動物關鍵字直接排除整篇。[進度](architecture/atc3/t86-screen.json)分四類，14 篇核讀全文、71 篇摘要初篩、1 篇撤稿隔離、197 篇待讀。初篩只記判讀依據和下一步，不代表無交互作用。

以相同快取及原始收件重播。先排除 t83 已收九篇。新筆記需綁定 PMCID 與摘要雜湊，重複、變更、已核全文或隔離的 PMID 均停止。追加其他摘要判讀可重複使用 `--abstract-notes`。依 `abstract_progress.pending` 續讀。初篩結果保留原來的閱讀提示。

```sh
export PYTHONPATH=src
c=.cache/atc3
d=docs/architecture/atc3
python scripts/atc3_trial_priority.py "$c" "$d/sweep-114-t82b.json" "$d/t82b-status.json" "$d/t84-receipts.json" "$d/t86-methods.json" "$d/t84-notes.json" --prefix t84 --additional-receipt "$d/t83-receipts.json" --all-novel --check-registrations --additional-notes "$d/t85-notes.json" --abstract-notes "$d/t86-notes.json" --abstract-notes "$d/t86-species.json"
```

## t87

[逐篇對帳](architecture/atc3/t87-screen.json)涵蓋 t86 待查的 197 篇。新增 [7 篇全文相關段落](architecture/atc3/t87-sources.json)及 [190 篇題名及摘要線索初篩](architecture/atc3/t87-notes.json)。總計 21 篇核讀正文、261 篇初篩、1 篇撤稿隔離。待初篩清零只表示已分流。仍須依各篇下一步調查，不能推論無交互作用。無新增計分，仍為 [316/459](architecture/atc3/progress-114-t85b.json)。

| 原始研究 | 本次查證 | 停止條件 |
|---|---|---|
| [台灣 Turner 症候群](https://pmc.ncbi.nlm.nih.gov/articles/PMC12582916/) | 第 21、22、79 段列三種 rhGH 品牌及口服 estradiol valerate，平均 15.1 歲開始雌激素治療。 | 分組依染色體，調量紀錄不完整。不可併入 ethinyl estradiol 研究。 |
| [兒童生長回顧](https://pmc.ncbi.nlm.nih.gov/articles/PMC5348856/) | 第 17 段單用 GH 和加 triptorelin 身高增加 4.21 與 3.55 cm，P＝0.16。 | 缺 triptorelin 單用臂，無法排除療程與青春期混雜。 |
| [卵巢刺激](https://pmc.ncbi.nlm.nih.gov/articles/PMC9600645/) | 第 11 段在同一成分下列出 Cetrotide 與 Orgalutran。 | 需查各品牌對應成分及實際用藥，不自行改正文。 |
| [透析患者](https://pmc.ncbi.nlm.nih.gov/articles/PMC13602310/) | 不同 ESA 均換成 Mircera 等效量，起用 GLP-1RA 者也不只一種藥。 | 不可用換算單位認定產品，亦不能用最常見的成分代表全組。 |

重播時以 [t84b](#t84b) 的正文命令改用 `--source-notes "$d/t87-full.json"`，移除 `--reading-pages` 及其參數。再於 [t86](#t86) 的指令尾端加上 `--additional-notes "$d/t87-full.json" --abstract-notes "$d/t87-notes.json"`。核對完整來源雜湊和互斥分組。無相同快取時只可離線查檔，不宣稱重取相符。

## t88b

[固定分母](architecture/atc3/progress-114-t88b.json)三位夥伴 316 → 317/459（69.06%），至少一位維持 337。需再補 97 席。按名稱為 296/436。登記欄位完全符合且達三位者仍為 203 席。[142 席待查](architecture/atc3/triage-114-t88b.json)中 10 席差一位、10 席差兩位、122 席尚未計入夥伴。額外高風險名單 10/10。

### 兩次交叉試驗共用一篇論文

[PMID 16120067](https://pubmed.ncbi.nlm.nih.gov/16120067/) 的兩個研究各有 16 人。[PMDA 審查](https://www.pmda.go.jp/drugs/2011/P201100076/79000500_22300AMX00517_A100_1.pdf) PDF 第 4、5 頁核對草酸鹽及歐洲製劑，第 45、46 頁核對健康成人 CYP2C19 EM，皆為歐洲上市 20 mg 錠單次口服。依成分、時序、母藥暴露及半衰期逐一比對。只對應這兩組既有觀察，未直接取得批號或原論文全文。

| 合用藥與時序 | 母藥 AUC 比與論文 95% CI | 審查 90% CI | 半衰期（小時） |
|---|---|---|---|
| omeprazole 30 mg 每日一次 6 天，第 5 天給研究藥 | 1.51（1.39–1.64） | 1.41–1.62 | 26.5 → 34.8 |
| cimetidine 400 mg 每日兩次 5 天，第 4 天給研究藥 | 1.72（1.34–2.21） | 1.41–2.11 | 23.7 → 29.0 |

[日本仿單](https://www.pmda.go.jp/PmdaSearch/iyakuDetail/ResultDataSetPDF/790005_1179054F1022_1_21)第 16.7.1 節稱無峰值影響。審查報告的 Cmax 比及 90% CI 依序為 1.09（1.02–1.16）、1.22（1.03–1.45）。[保留兩份來源及判讀限制](architecture/atc3/t88-protocols.json)，待查判讀界值。不同信賴水準不合併。

[台灣衛署藥製字第049629號](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第049629號)為 10 mg 膜衣錠。[第 7 節](architecture/atc3/product-114-t88b-review.json)分別列約增加 50%、70% 的血中濃度，只對照方向。不能視為相同 AUC、等效產品或三藥試驗。N06A-2 另有 ritonavir，celecoxib 仍保留差異。仿單收件 258 份、比較 288 項，其中 27 項有來源差異。38 項命中仍暫停。

使用 `{"intent":"interaction","query":"escitalopram oxalate","context":{"partner":"omeprazole"}}`。反查可交換兩個名稱。以 `cimetidine` 取代夥伴可核對另一臂。不可依字尾將其他試驗移至草酸鹽。離線可重播下列查詢。

```sh
PYTHONPATH=src python scripts/atc3_product_evidence.py lookup AA49629100
PYTHONPATH=src python scripts/atc3_product_evidence.py study-delta --batch t88b
```

### 交叉試驗有比較組，鹽型仍缺證

[PMID 24281730](https://pmc.ncbi.nlm.nih.gov/articles/PMC3921455/) 表二 A 組 20 人，四期交叉。六週後組織胺點刺紅暈平均值為安慰劑 11.30、levocetirizine 2.05、montelukast 8.95、合用 2.75。作者報告合用相對抗組織胺單用差異未達顯著。表二未指明單位，另有兩人失訪，待查逐期分母。查 `levocetirizine` 加 `montelukast` 回傳共同反應，改查 `levocetirizine dihydrochloride` 不應帶入此篇。組織胺為試驗刺激，未作第三項治療用藥。

[圖譜差異](architecture/audits/ddi-20270101-t88b.json)新增一對一篇。[出版註記](architecture/atc3/t88b-status.json)覆核 1,333 篇，15481 題名警示仍保留。沿用既有收件，[檢索差異](architecture/atc3/reading-changes-t88b.json)與證據進度分開。

## t89b

[進度](architecture/atc3/progress-114-t89b.json)中 R06A-2 由一位增至兩位。組織胺與原有的 AMP 分開，兩項組織胺研究只有一位夥伴。[待查 142 席](architecture/atc3/triage-114-t89b.json)現有 11 席缺一位、9 席缺兩位、122 席尚未計分。317/459 未變，距目標差 97 席。

`{"intent":"interaction","query":"levocetirizine dihydrochloride","context":{"partner":"histamine"}}` 有兩個人體藥效觀察。組織胺用於誘發試驗反應，不能推定為常規合併治療。反查相同，改查 `dextrocetirizine` 不能命中這兩篇。

| 研究 | 給藥與觀察 | 仍須核對 |
|---|---|---|
| [A184／11167352](https://pubmed.ncbi.nlm.nih.gov/11167352/) | 三期交叉，19 人納入、18 人完成。口服 2.5 mg 後，皮膚膨疹與紅暈最大抑制率為 83.8% 及 83.6%。 | 論文約 6 小時達峰，審查列 6 至 8 小時。不要把最大值當作整段曲線下面積。 |
| [A190／11284803](https://pubmed.ncbi.nlm.nih.gov/11284803/) | 四期交叉，30 人納入、24 人完成。口服 5 mg 後 4 小時鼻腔刺激，最高刺激濃度下鼻阻力中位數由安慰劑期 2.51 降至 1.29 Pa/(cm³/s)，閾值由 8 增至 32 mg/mL。 | 安全表另列 28 人。申請摘要目的將對照 dextrocetirizine 寫為 2.5 mg，方法及原文為 5 mg。追原始計畫及分析集。 |

[PMDA 審查](https://www.pmda.go.jp/drugs/2010/P201000063/34027800_22200AMX00949_A100_1.pdf) PDF 第 2 頁明列二鹽酸鹽與化學式，第 24 頁對應兩項試驗。[申請資料](https://www.pmda.go.jp/drugs/2010/P201000063/34027800_22200AMX00949_K100_1.pdf)第 21 頁列早期膠囊。[個別試驗表](https://www.pmda.go.jp/drugs/2010/P201000063/34027800_22200AMX00949_K101_1.pdf)第 71、78–79 頁核給藥與分母。[核讀結果](architecture/atc3/t89-protocols.json)不外推到其他試驗及台灣錠劑。阻力與壓力分開，未用換算推估療效。

[收件](architecture/atc3/t89-intake.json)保留兩個未命中代碼的檢索警示，以去掉這兩個代碼的查詢替換。[三頁](architecture/atc3/t89-receipts.json)共 61 筆，[去重](architecture/atc3/t89-preflight.json)40 篇、7 篇曾收件。[圖譜增量](architecture/audits/ddi-20270101-t89b.json)新增一對兩篇。檢索累計 40,402 個 PMID，原有 228 項版本差異未變。

## t90

[規格](architecture/atc3/t90-protocols.json)把試驗識別碼連到 PMID、成分對、終點及批次內的研究條件。兩項 escitalopram 研究共用一篇文章，另兩項 levocetirizine 研究共用一個夥伴。[重播結果](architecture/atc3/t90-replay.json)共核對四項試驗、三篇論文、五份 PMDA 文件與十三個指定頁面。每份 PDF 一次取出所需頁面範圍，每頁 PubMed 收件只讀一次。

重播需有 `pdftotext` 與同版原始收件。PMDA 使用 `t88-esR`、`t88-esL`、`t88-leR`、`t88-leK0`、`t88-leK1` 各自的 `.raw` 與 `.log`。[來源](architecture/atc3/t88-protocols.json)及[申請資料](architecture/atc3/t89-protocols.json)含原址、版本雜湊和觀測時間。PubMed 使用 `hits/pk-omeprazole.json`、`hits/t89-l3.json`。只在本機保留原始檔，缺檔時可查已提交結果，不能視為已重跑。

```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/atc3_protocol_replay.py .cache/atc3 "$d/t90-protocols.json" | diff -u "$d/t90-replay.json" -
PYTHONPATH=src python scripts/atc3_product_evidence.py ranked-gaps --batch t89b --needed 1
```

新版本另建檔。先確認原文的成分、劑量、比較組、分母與時點，再指定 PDF 實體頁序（從 1 起算）及各頁應有的字詞或數值。文件雜湊、回應網址、摘要、藥對、終點、頁面或指定內容不符即停止。數字不得落在另一數值中，例如 2.5 mg 不能通過 5 mg 的檢查。此步只能確認指定內容仍存在，無法判讀表格欄位、證實等效或自動計分。

[11 席](architecture/atc3/t90-one-short.json)各已有兩位直接研究夥伴。即使這 11 席全部補齊，距 414 席仍差 86 席，須同時擴及其餘名單。下一輪先分開製劑待核、缺單用對照及研究間未解差異。凍結原始收件與缺口，不以同一夥伴多篇研究重複計數。

## t91b

[固定 459 席](architecture/atc3/progress-114-t91b.json)從 317 到 318 席有至少三個直接研究夥伴（69.28%），至少一位從 337 到 338。436 個名稱中 297 個達三位。距 414 還差 96 席，額外高風險維持 10/10。[未達 141 席](architecture/atc3/triage-114-t91b.json)有 11 席缺一位、9 席缺兩位、121 席零位。研究夥伴可包括刺激試驗及未見顯著影響的對照，不代表三項有害交互作用。

`{"intent":"interaction","query":"ivabradine hydrochloride","context":{"partner":"omeprazole"}}` 可反查。另試 `lansoprazole` 和 `capsaicin`。[製劑覆核批次](../src/pharmacy_mcp/data/ddi_batches/20270102-t91b.json)綁舊版、摘要或全文雜湊、夥伴與每個終點，保留舊限制。缺一終點、來源改動或有爭議即停止。後續若加入未核實的新研究，停用該對名稱連結。新批次不重送搜尋、不新增論文。[差異](architecture/audits/ddi-20270102-t91b.json)仍有 1,413 對、1,335 篇。

- [16988209](https://pubmed.ncbi.nlm.nih.gov/16988209/) 的兩個抑酸劑組與 PMDA PKH-16257-009 表 2.7.2.2-47 原藥 Cmax、AUC 及標準差逐項相符。表 2.7.6.12-1 印刷頁 279–280 明列鹽酸鹽錠（原藥 10 mg），公表文獻欄為無，依設計和結果交叉核對。抑酸劑分別為 40 與 60 mg，末日併用。摘要描述五日後第六日，AUC 單位缺時間或未列。CTD 列 D2–6、D15–19，AUCinf 用 ng·h/mL。CTD 用非房室分析，日版仿單第 16.7.11 節另提 PPK，不能以摘要反推模型。
- [36241872](https://pubmed.ncbi.nlm.nih.gov/36241872/) 方法段載許可 36011 與歐洲核准進口 Procoralan 兩規格。EMA §2 確認 5 及 7.5 mg 皆用鹽酸鹽。UMIN000023022 登錄兩日 5–15 mg，論文列三次共 20 mg。前臂 0.5% capsaicin 刺激，主要自發痛未見顯著差異，次要動態機械觸誘發痛面積 24.5 對 40 cm²。不可推論臨床鎮痛或台灣產品相同。
- [台灣衛部藥輸字第026097號](architecture/atc3/product-114-t91b.json) 第 7 節列兩種抑酸劑。[品項覆核](architecture/atc3/product-114-t91b-review.json)只對照方向，不換算劑量。318 席累計 259 份收件，290 項對照中 27 項來源差異，另外 38 項暫停。44 席有至少三項對照，排除差異剩 38 席。

[閱讀差異](architecture/atc3/reading-changes-t91b.json)新增四個 tinidazole 線索、移出兩個 ivabradine 線索，合計 1,561 項。3,809 頁、40,402 個 PMID 及 228 個版本衝突不變。用 `python scripts/atc3_product_evidence.py ranked-gaps --batch t91b --needed 1` 匯出下一輪。追 NCT00865917 與 26764413 的登錄範圍及膠囊製劑，另核 10848718 分析分母及劑量。兩者均未增加鹽型夥伴。

## t92

[重播規格](architecture/atc3/t92-protocols.json)逐一綁定 4 篇論文的 6 個核對項目。[重播結果](architecture/atc3/t92-replay.json)包含 4 筆 PubMed 收件、2 篇 JATS 全文、2 筆試驗登錄及 6 份 PDF 共 9 頁。相同收件及全文只解析一次，頁面取聯集。數字分欄保留界線，避免把相鄰欄的數值接成一個劑量。只新增條件的歷史批次沿用該條件的摘要雜湊。全文另查 PMID、PMCID、雜湊及指定段落。重播不授予任何夥伴計分。

使用同版 PubMed Search MCP 收件、`review/PMC9568658.xml`、`review/PMC4859385.xml` 及[來源清單](architecture/atc3/t92-sources.json)各代號對應的 `.raw`、`.log`，需安裝 Poppler 的 `pdftotext`。無原始收件只可查已凍結結果。若官方版本變更須建立新批次，不得替換舊檔。

```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/atc3_protocol_replay.py .cache/atc3 "$d/t92-protocols.json"
PYTHONPATH=src python scripts/atc3_product_evidence.py lookup BC26097100
```

- EMA 科學討論 PDF 第 3 頁列 5.390、8.085 mg 對應兩個原藥規格，第 4 頁說明原料鹽型。PMDA K105 第 1、2 頁（印刷頁 279、280）是影像。重播核原檔雜湊、頁序和文字層狀態，標明 `text_verified=false`。試驗編號、錠劑和劑量由人工讀表，換版須重讀。
- [26764413](https://pubmed.ncbi.nlm.nih.gov/26764413/) 明列 [NCT00865917](https://clinicaltrials.gov/study/NCT00865917)。登錄列三臂，ivabradine 7.5 mg 每日一次。論文的盲性膠囊於試驗前 13 及 1 小時給予，兩期交叉。尚不能確定登錄與子研究範圍，續追配藥紀錄、歷次修改與原計畫。
- [10848718](https://pubmed.ncbi.nlm.nih.gov/10848718/) 摘要為 7 人每日 400 mg，PMDA 2015 年報告 4.3-133 PDF 第 28 頁列 6 人、硫酸鹽 400 mg 每日兩次。不能假定差一人就是表型改變者。保留摘要增幅和審查表達的原始濃度及暴露量，另查原文方法與分組。PMDA 此段僅列 metoprolol，不可移植至 dextromethorphan。

後兩組均不增加鹽型計分。分母及進度沿用 [t91b](#t91b)。

## t93

[四頁 PubMed Search MCP 收件](architecture/atc3/t93-receipts.json)均完整，67 筆合併為 66 篇。[預檢](architecture/atc3/t93-preflight.json)依前批索引比對，從 3,809 頁舊收件中只需重讀 51 頁，找出 45 篇重複與 21 篇新線索。[初篩清單](architecture/atc3/t93-screen.json)每個 PMID 一個去向，五篇無摘要。這批尚未併入 t91b 的累積檢索數，亦未新增圖譜夥伴。

**BC23792100** 仍有兩位夥伴。[24499312](https://pmc.ncbi.nlm.nih.gov/articles/PMC4029526/) 正文第 8、10、11、13、16、19 段，健康與季節性過敏性鼻炎各 10 人。levocetirizine、rupatadine 與安慰劑在不同試驗期間給予。鼻腔 PAF 刺激後 60 分鐘，過敏組症狀分數相對安慰劑抑制 23% 與 73%，各單一時點未達顯著。30 至 240 分鐘曲線下面積只有 rupatadine 達顯著。4% 乙醇是溶媒，未核 levocetirizine 鹽型。另兩篇 [30021691](https://pubmed.ncbi.nlm.nih.gov/30021691/) 與 [32271144](https://pubmed.ncbi.nlm.nih.gov/32271144/) 兩臂都有兩種成分，無法隔離併用效應。

**AC49339321** 仍有兩位夥伴。保留 rifampin、diltiazem 兩組未解結果。[3903779](https://pubmed.ncbi.nlm.nih.gov/3903779/) 比較左右側皮膚的細菌清除，不能用作病人治癒率。[15901972](https://pubmed.ncbi.nlm.nih.gov/15901972/) 有 18 名兒童、31 個療程，復發會換組。[20888103](https://pubmed.ncbi.nlm.nih.gov/20888103/) 的 atorvastatin 併用橫紋肌溶解病例系列有四例、三人死亡。病例系列缺乏暴露分母，不能推算發生率、確認機制或推至外用產品。

重播需保留 `hits/t93-*.json` 與 `review/PMC4029526.xml`。用 `scripts/atc3_preflight.py` 依序帶入本機收件目錄、`sweep-114-t91b.json`、`t91b-status.json`、`t93-receipts.json`。依據 [t93-intake](architecture/atc3/t93-intake.json) 核對搜尋參數與回應雜湊。新研究優先由 [40961985](https://pubmed.ncbi.nlm.nih.gov/40961985/) 及 [41330702](https://pubmed.ncbi.nlm.nih.gov/41330702/) 的引用回查試驗分臂、劑型與製造廠。

## t94

[40961985](https://pubmed.ncbi.nlm.nih.gov/40961985/) 與 [41330702](https://pubmed.ncbi.nlm.nih.gov/41330702/) 的參考文獻中，選取題名同時含 montelukast 及 levocetirizine 的 [17 筆](architecture/atc3/t94-selection.json)。範圍限指定題名，並非收全所有試驗。[引文對照](architecture/atc3/t94-citations.json)中 11 筆對應 7 個 PMID，6 筆無明列 PMID。Panchal 同題引文的年份分別為 2020 與 2021，待核線上發表日與卷期。18973097 及 30182671 無已核實 DOI。不得憑題名合併試驗或把不同報告的患者數相加。

```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/atc3_citation_queue.py .cache/atc3 "$d/sweep-114-t91b.json" "$d/t94-sources.json" "$d/t94-selection.json" "$d/t93-receipts.json" --archive-pages
PYTHONPATH=src python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-t91b.json" "$d/t91b-status.json" "$d/t94-archive.json"
```

選頁每次取能涵蓋最多剩餘 PMID 的舊收件，同數按代號排序，略過身分衝突及尚未收件的文章。這是減少重讀的啟發式方法，沒有保證全域最少頁數。[本次兩頁](architecture/atc3/t94-archive.json)涵蓋七篇，無須重抓摘要。只接受單篇或只含一篇的 PMC 回應，全文識別碼與雜湊均須相符。

[七篇核對紀錄](architecture/atc3/t94-review.json)保留不同終點與未解變因。

- [17165277](https://pubmed.ncbi.nlm.nih.gov/17165277/) 六週交叉研究鼻症狀分數合用較低。[30182671](https://pubmed.ncbi.nlm.nih.gov/30182671/) 75 人兩週研究未見三組明顯差異。兩者期間與設計不同，缺研究鹽型，不推定等效或矛盾已解。
- [29945738](https://pubmed.ncbi.nlm.nih.gov/29945738/) 與 [NCT02552667](https://clinicaltrials.gov/study/NCT02552667) 均為 228 人。四週日間鼻症狀總分變化最小平方法平均值，合用 −0.98，montelukast 單用 −0.81，P＝0.045。登錄為膠囊，兩組均無 levocetirizine 獨立單方對照。
- [39622689](https://pmc.ncbi.nlm.nih.gov/articles/PMC11621474/) 第 7、28–30 段，6 至 14 歲咀嚼錠試驗。四週總分變化，完整分析集 147 人，合用 −1.27，單用 −1.13，P＝0.0905。依計畫分析 117 人，P＝0.1113。鼻塞分項 P 值各為 0.0341、0.0882。不能用分項取代總分，也不能把兒童咀嚼錠製劑套到成人研究。

上述文獻只供補證。BC23792100 仍有兩個直接研究夥伴，固定進度 318/459。

## t95b

用 `python scripts/atc3_product_evidence.py lookup BC21848263` 查 J01X-1 研究缺口。在 agent 用 `intent=interaction` 查 `teicoplanin`，依序指定 `context.partner` 為 `netilmicin`、`posaconazole`。兩個方向查詢均須看研究條件和警示。不可外推至台灣特定產品。

- [2971498](https://pubmed.ncbi.nlm.nih.gov/2971498/) 有兩個單用組與合用組。30 名健康男性肌注七天，作者未見合用毒性更高，未檢出耳毒性。缺逐臂分母、合用劑量明細和差值區間，追全文。只計直接比較，不推定無交互作用。
- [43132324](https://pubmed.ncbi.nlm.nih.gov/43132324/) 移植後回溯分析，靜脈製劑與較低的 teicoplanin 總濃度劑量比相關，口服結果未達顯著。兩者各與未使用比較。賦形劑結合機制來自體外與動物，待人體游離濃度。
- 加藥研究 6988946、6665837、40943119、9129016 保留各組結果。分別待追傷口感染分母、治癒人數、組間差值及重度治療亞組。四組均不能分離交互作用，不計分。見[逐篇條件](../src/pharmacy_mcp/data/ddi_batches/20270102-t95b.json)。

[收件](architecture/atc3/t95-intake.json)保留四次查詢警示與改寫，八頁 94 個 PMID 有 46 個重複。[預查](architecture/atc3/t95-preflight.json)只重讀 53 頁歷史。2971498 曾在兩頁的普通閱讀區。合併 t93 和 t95 的[差異](architecture/atc3/reading-changes-t95b.json)增加 11 條閱讀線索，累計 3,821 頁、40,471 個 PMID、228 個版本衝突。[出版狀態](architecture/atc3/t95b-status.json)另含五頁，15481 題名警示保留。

[凍結分母](architecture/atc3/progress-114-t95b.json)至少一位從 338 到 339，至少三位仍 318/459，高風險補充 10/10。[未達標](architecture/atc3/triage-114-t95b.json)中 11 席缺一位、10 席缺兩位、120 席仍零位。[仿單覆核](architecture/atc3/product-114-t95b-review.json)維持 290 個比較、27 個來源差異。 [圖譜待辦](architecture/audits/ddi-20270102-actions-t95b.json)仍有 88 個訊號及 9 個指定終點。

## t96

用[八頁既有搜尋](architecture/atc3/t96-archive.json)和本機原收件重播[比較組提示](architecture/atc3/t96-preflight.json)。

```sh
d=docs/architecture/atc3
python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-t95b.json" "$d/t95b-status.json" "$d/t96-archive.json" --arm-hints
```

預查讀取 61 頁含重疊歷史，無新網路請求。94 篇的 records 與 t95 相同。16 篇先核物種，15 篇已有對照與終點提示。在其餘 63 篇中，先看有單用與合用語句的六篇，另四篇有分組和合用詞。這是閱讀順序，尚未估計召回率，餘下 53 篇仍保留。

`field` 指原收件的 title 或 abstract，`cue` 和 `joint` 為 Unicode 字元位置，從零起算且不含右界。2971498 有兩個單方對照，6665837 只有一個單方，9523740 使用另一篇研究的歷史對照，32812129 含雷射介入。標記不保證為雙藥比較、等劑量或同一試驗。遇到隔離、摘要不符、動物索引或綜述不產生提示，原本收件雜湊與衝突檢查照常執行。

## t97b

```sh
python scripts/atc3_product_evidence.py lookup-many AC44012329 A020892343 AC00480209
python scripts/atc3_product_evidence.py study-delta --batch t97b
d=docs/architecture/atc3
python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-t95b.json" "$d/t95b-status.json" "$d/t97-archive.json" --arm-hints
```

[預查](architecture/atc3/t97-preflight.json)取六頁 165 篇，含交疊共讀 54 頁。五篇來自比較組提示，另兩篇來自 lercanidipine 既有搜尋。[七篇原研究](../src/pharmacy_mcp/data/ddi_batches/20270102-t97b.json)均以摘要雜湊約束。收件觀測日至 2027-01-01，整理日 2027-01-02。

- [11714064](https://pubmed.ncbi.nlm.nih.gov/11714064/) 與 D01A-2 登記成分均明列 butenafine hydrochloride。用 agent 查 `butenafine hcl` 配 `urea`，健康組角質層濃度由單用約 100 至合用約 70 ng/mg。健康組無人數，足癬病人 45 人另列。D02A-1 雖同為皮膚給藥，研究用 20% 軟膏，本地為 100 mg/g 乳膏。
- [352088](https://pubmed.ncbi.nlm.nih.gov/352088/) 青光眼交叉試驗的眼壓與副作用不回答台灣 epinephrine 注射後的降壓作用減弱、高血壓和心律不整警示。[產品差異](architecture/atc3/product-114-t97b-review.json)中保留 propranolol 原比較，guanethidine 等待相同途徑的研究。仿單比較 290 個，其中 27 個來源差異，另有 39 個暫緩連結。
- [19033449](https://pubmed.ncbi.nlm.nih.gov/19033449/) 的兩種 lercanidipine 對映體與 [31353479](https://pubmed.ncbi.nlm.nih.gov/31353479/) 的腎功能分層分開。用 `lercanidipine hydrochloride` 查 `carvedilol` 只給來源線索，改查未限定鹽型的成分才讀研究。R 型 carvedilol 的合用變化與 S 型的組間差異不可混用。
- 另查 1336784 給藥順序、11949773 第五日酒精暴露、17554106 升壓反應。以上與 352088、兩篇 lercanidipine 合計六組需再核指定鹽型，不能轉成代表藥的直接夥伴。

[固定分母](architecture/atc3/progress-114-t97b.json)至少一位 339 → 340，至少三位 318/459，補充 10/10。[141 席未達標](architecture/atc3/triage-114-t97b.json)中 11 席有兩位、11 席有一位、119 席零位。[閱讀差異](architecture/atc3/reading-changes-t97b.json)新增 1104667 名稱共現，須排除同成分異名，不能列為夥伴。[出版狀態](architecture/atc3/t97b-status.json)圖譜 1,348 篇均可追溯，15481 警示仍在，跨頁版本衝突 228 筆留存。

## t98

以 PubMed Search MCP 的 Europe PMC 來源檢索[十二組全文方法段](architecture/atc3/t98-methods.json)，包含商品名及鹽名。Fusidic acid 初頁上限 200，擴到 500 後才採用 303 筆完整結果。742 個相異 PMID 中，134 個有舊收件，608 個待取。[試驗標籤](architecture/atc3/t98-queue.json)選出 22 個，其中兩個明列獸醫類型，另加一篇血壓重分析。586 個未帶試驗標籤的候選仍待篩，不能當作陰性。

[23 個 PMID 與 PMCID 均可對帳](architecture/atc3/t98-checked.json)。[閱讀分流](architecture/atc3/t98-reading.json)保留 13 篇待讀，兩篇撤稿 37308871、27567670 隔離。八篇[逐段核對](architecture/atc3/t98-sources.json)保留全文與段落雜湊，不保存原文。

- 43094989、38279808、33335388、20955600 列可能追加的子宮收縮劑。36837424 於出血後追加，給藥途徑敘述待核。42082941 術中與術後處置的時段不同。35287618 全組背景用藥將 ergometrine 與 Methergine 並列，原始製劑未明。不可把救援選項當作實際合用，亦不能以救援前的出血推論合用效果。
- 30213981 第 26 段的品牌屬第一項單藥研究。第二項老年試驗的[第 20 筆引文](architecture/atc3/t98-citations.json)對應 [17581601](https://doi.org/10.1038/sj.jhh.1002248)。[原研究摘要](architecture/atc3/t98ref-review.json)報告 75 人隨機、62 人四期均有效。重分析 66 人至少三期有效。不能跨試驗搬移品牌、以人數差判定資料衝突或加總樣本。

以本機原收件重播，先比對分析集和製劑，再決定是否可進圖譜。

```bash
c=.cache/atc3
d=docs/architecture/atc3
python scripts/atc3_method_leads.py "$c" "$d/sweep-114-t97b.json" "$c"/t98epmc-{gem,vino,ler,epin,meth,hcq,tra,neo,perm,fus500,dant,risi}.json --selection "$d/t98-selection.json" --receipts "$d/t98-receipts.json" --preflight "$d/t98-preflight.json" --source-notes "$d/t98-notes.json" --reading-pages
python scripts/atc3_citation_queue.py "$c" "$d/sweep-114-t97b.json" "$d/t98-sources.json" "$d/t98-refs.json" "$d/t98-receipts.json" --pages "$d/t98-pages.json" --receipts "$d/t98ref-receipts.json" --preflight "$d/t98ref-preflight.json" --review-plan "$d/t98ref-plan.json" --archive-preflight "$d/t98-preflight.json"
```

## t99b

查詢 `intent=interaction`、`lercanidipine` 和 `context.partner=enalapril`。兩個方向均回傳 [17581601](https://pubmed.ncbi.nlm.nih.gov/17581601/) 的共同反應。平均 24 小時收縮壓在安慰劑、兩個單方及合用下分別為 144、137、133、127 mmHg。沒有正式交互項，不能據此判定協同或安全。[對應分析集](#t98)為完成四期有效監測的 62 人，安慰劑及合用各有兩人因不良事件退出。

改查 `lercanidipine hydrochloride`，分別指定 `enalapril`、`carvedilol`、`fluvastatin`。三組均只提供 `formulation_lead`，不能推定同一鹽型或替代。用 `python scripts/atc3_product_evidence.py study-delta --batch t99b` 核對 [C09A-2 的來源](architecture/atc3/product-114-t99b.json)，新增通名研究沒有增加台灣仿單配對。

[凍結進度](architecture/atc3/progress-114-t99b.json)三位 318/459、至少一位 340/459、高風險 10/10。[圖譜](architecture/audits/ddi-20270102-t99b-queue.json)1,427 組，88 個訊號與 9 個終點待查。[出版狀態](architecture/atc3/t99b-status.json)已核 1,349 個 PMID 收件，仍留 15481 題名警示。[閱讀差異](architecture/atc3/reading-changes-t99b.json)合併四頁 24 個新 PMID，累計 3,825 頁、40,495 個 PMID、228 個版本衝突。兩筆新增方向都是鹽名和通名共同出現，待分流。

## t100

### 優先藥物複核

[固定分母與研究索引](architecture/atc3/progress-114-t99b.json)中，三藥各達至少三位。下表的 PMID 對應直接研究，暫緩的夥伴不計入。研究設計、終點和未解變因需從各別配對查詢。未列出不能視為安全。

| 健保成分 | 直接研究夥伴及 PMID | 另待核對 |
| --- | --- | --- |
| imatinib mesylate | acetaminophen 21219400、ketoconazole 15138710、rifampin 14605865 | simvastatin 14612892 |
| tamsulosin HCl | finasteride 25465944、mirabegron 24755125、paroxetine 21496064 | 此快照沒有暫緩夥伴 |
| oxytocin | calcium chloride 25935422、dexmedetomidine 35524415、ergometrine maleate 18333937、phenylephrine 19741494 | dinoprostone 11810086、17506788、19384121 及 methylergonovine maleate 1033698、26449959 |

從 t91b 到 t99b，圖譜 1,413 → 1,427 組，已收件 PMID 1,335 → 1,349。至少一位 338 → 340 席，至少三位維持 318/459（69.28%）。[缺口](architecture/atc3/triage-114-t99b.json)中有 11 席缺一位、11 席缺兩位、119 席缺三位。即使前兩組全數補齊，仍要讓至少 74 個零位席次取得三位直接夥伴。保留[訊號與終點](architecture/audits/ddi-20270102-actions-t99b.json)及 228 筆跨頁版本衝突。

### 從變更選出需要的收件

[差異](architecture/atc3/t100-changes.json)有 1,561 個方向未變、14 個新增。先按 PMID 合併為七篇，每輪選擇涵蓋最多未處理文章的舊搜尋，同數按搜尋代號排序。[選六頁](architecture/atc3/t100-archive.json)，[預查](architecture/atc3/t100-preflight.json)含重疊歷史實讀 51 頁。審讀仍核對全部關聯收件。隔離文章只留來源與原因，清除分析方法和文字位置提示，合用提示也只保留本批未隔離文章。

[分流](architecture/atc3/t100-screen.json)與[逐篇結論](architecture/atc3/t100-review.json)保留三個通名和鹽名重疊方向。37144212 同時測定多藥，佔七個方向。2287773 為共同背景治療，43039988 的預防與後續治療階段不同，8295245 比較三個單藥組及未預防組。均未補入直接夥伴。

```bash
d=docs/architecture/atc3
c=.cache/atc3
set -- "$d/sweep-114-t91b.json" "$d/sweep-114-t99b.json" "$d/t100-changes.json" "$c"
python scripts/atc3_reading_batch.py "$@" --archive-pages
python scripts/atc3_preflight.py "$c" "$d/sweep-114-t99b.json" "$d/t99b-status.json" "$d/t100-archive.json" --arm-hints
python scripts/atc3_reading_batch.py "$@" --assay-roles "$d/t100-preflight.json" --viability-markers --split-aliases --flag-salt-overlap --flag-mentions --flag-context --progress "$d/progress-114-t91b.json" "$d/progress-114-t99b.json"
python scripts/atc3_reading_batch.py "$@" --review "$d/t100-review.json"
```

## u01

[方法段檢索](architecture/atc3/u01-methods.json) 12 組共 178 篇，29 篇已有收件。從新文章選三篇有試驗索引者及另外 48 篇，分四頁核對。[預查](architecture/atc3/u01-preflight.json)保留全部 51 篇的原始分類，無隔離。開啟物種提示時，含動物索引或命中詞的十篇先查研究對象，含 25794276 仔豬及 39023205 犬。字元位置以原始字串從零起算，右端不含。背景敘述也可能命中，人工須區分混合研究。無命中不代表人體研究。

[十篇新全文](architecture/atc3/u01-notes.json)及[段落雜湊](architecture/atc3/u01-sources.json)區分固定背景、替換治療、僅列商品名作搜尋詞、示蹤劑改變與實際有無刺激。[41 篇](architecture/atc3/u01-reading.json)仍待摘要審讀。[舊頁重查](architecture/atc3/u01-archive-sources.json)另含 [41121365](https://pmc.ncbi.nlm.nih.gov/articles/PMC12538821/)，第 19 段 5/66 與 15.6%、3/64 與 9.4% 不符。第 26 段 22.7% 對 9.4% 的粗比與報告 RR 1.53 不同，追估計方法和勘誤。不得把合併兒茶酚胺終點拆成個別配對。[原值和下一步](architecture/atc3/u01-archive-notes.json)保留。三夥伴仍為 318/459。

有原始收件、方法段查詢回應及 XML 時可離線重播。移除最後的 `--reading-pages` 可得全文定位。舊頁以 `u01-archive.json` 代收件清單，另傳 `--archive-preflight` 與 `--source-notes` 核對。

```sh
d=docs/architecture/atc3
c=.cache/atc3
export PYTHONPATH=src
.venv/bin/python scripts/atc3_preflight.py "$c" "$d/sweep-114-t99b.json" "$d/t99b-status.json" "$d/u01-receipts.json" --species-hints --arm-hints
.venv/bin/python scripts/atc3_method_leads.py "$c" "$d/sweep-114-t99b.json" "$c"/u01epmc-*.json --selection "$d/u01-selection.json" --receipts "$d/u01-receipts.json" --preflight "$d/u01-preflight.json" --source-notes "$d/u01-notes.json" --reading-pages
```

## u02b

[11 組查詢](architecture/atc3/u02-receipts.json)共 190 筆、184 篇，103 篇見於 t99b。[預查](architecture/atc3/u02-preflight.json)將 23 篇列為物種待核，保留 33478218 版本衝突。兩批併入後[掃描](architecture/atc3/sweep-114-u02b.json)從 3,825 至 3,840 頁、40,495 至 40,626 個 PMID，版本衝突 228。[1,575 個閱讀方向](architecture/atc3/reading-changes-u02b.json)沒有變動。[圖譜差異](architecture/audits/ddi-20270102-u02b.json)為 1,427 → 1,431 組，1,349 → 1,354 篇。[出版狀態](architecture/atc3/u02b-status.json)全有收件，保留 15481 題名警示。

以 `query_pharmacy` 傳入以下查詢，交換兩種藥名也應保留作用方向。

```json
{"intent":"interaction","query":"recombinant human thyrotropin","context":{"partner":"iodine-123"}}
```

- [16317054](https://pubmed.ncbi.nlm.nih.gov/16317054/) 的間隔 24、48、72 小時各自對應給予示蹤劑的時間。實際量測窗為給藥後 24 小時。第一組攝取率由 25% 至 47%，第三組未變。[11232037](https://pubmed.ncbi.nlm.nih.gov/11232037/) 在另給碘化物的低基線下測 16 小時攝取，報相對增幅 88%，不能合併或外推碘 131。
- 換 `fludeoxyglucose f 18`。[14715833](https://pubmed.ncbi.nlm.nih.gov/14715833/) 七人一週內比較病灶背景比。[11976802](https://pubmed.ncbi.nlm.nih.gov/11976802/) 三十人平均間隔 9.3 週，分開記錄焦點與受試者。指定 `thyrotropin alfa` 時為 `product_unverified`，只給原文線索。[20017617](https://pubmed.ncbi.nlm.nih.gov/20017617/) 有 Thyrogen 名稱，缺同人未刺激的 FDG 對照，不能移用品牌。
- 查 `norepinephrine` 搭配 `terlipressin` 或 `arginine vasopressin`。[21929764](https://pmc.ncbi.nlm.nih.gov/articles/PMC3334762/) 正文第 20 段和圖二顯示維持目標血壓的六小時輸注速率中位數，分別自 0.57 至 0.16、0.40 至 0.23 μg/kg/min。兩個比較共用一個安慰劑組。主要微循環終點未見組間差異。指定 acetate 時為 `salt_unverified`。[18308741](https://pubmed.ncbi.nlm.nih.gov/18308741/) 使用可調量 dobutamine，缺獨立單方組。[37145232](https://pubmed.ncbi.nlm.nih.gov/37145232/) 缺 noradrenaline 單方，兩者均待補對照。

[主研究](../src/pharmacy_mcp/data/ddi_batches/20270102-u02a.json)與[補充終點](../src/pharmacy_mcp/data/ddi_batches/20270102-u02b.json)均留摘要雜湊，無機制或療效推算。[凍結進度](architecture/atc3/progress-114-u02b.json)至少一位 340，至少三位 318/459，另列高風險 10/10。[未達標的 141 席](architecture/atc3/triage-114-u02b.json)分別有 11、11、119 席缺一、二、三位。距 414 還差 96 席。imatinib mesylate、tamsulosin HCl、oxytocin 仍為 3、3、4，保留既有爭議。持有本機收件時依下列指令重播。

```sh
d=docs/architecture/atc3
export PYTHONPATH=src
.venv/bin/python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-t99b.json" "$d/t99b-status.json" "$d/u02-receipts.json" --arm-hints --species-hints
.venv/bin/python scripts/atc3_product_evidence.py ranked-gaps --batch u02b --needed 1
```

## u03

[本次固定名單](architecture/atc3/u03-one-short.json)包含 11 個只差一位的代表健保碼。[六個既有查詢](architecture/atc3/u03-archive.json)取自 u02b 已收頁，含 80 篇。另有[八頁](architecture/atc3/u03-receipts.json)共 342 個不同 PMID，275 個曾收。[逐碼核對](architecture/atc3/u03-recheck.json)合計 522 筆命中，422 篇，新增 67 篇。摘要初篩新增 58 篇及舊收件 12 篇。其餘舊文章未標為已讀。九篇缺摘要，見[處置與下一步](architecture/atc3/u03-notes.json)的 `missing`。保留 33478218 版本衝突及當前 318/459，不由未取得證據推定安全。

- Permethrin 母查詢只列前 100/196。原先 2018–2022 與 2023 年起兩頁重複 36097258、36244573。改用 1800–2005、2006–2017、2018–3000 三窗，各 59、54、83 篇，互斥且包含原頁全部 PMID。[1377757](https://pubmed.ncbi.nlm.nih.gov/1377757/) 是雲林學童不同除蝨劑比較。[20539068](https://pubmed.ncbi.nlm.nih.gov/20539068/) 是三種藥的病例。[24738222](https://pubmed.ncbi.nlm.nih.gov/24738222/) 的增效比來自蝨體，均不能建立新的人體配對。
- Chlorambucil [原查詢警告](architecture/atc3/u03-intake.json)已保留。移除兩個未辨識片語重收。[2662086](https://pubmed.ncbi.nlm.nih.gov/2662086/) 的 prednimustine 是單一酯，不能拆為兩藥合用。
- Risdiplam、trazodone hydrochloride、noscapine 未見新 PMID。[34347881](https://pubmed.ncbi.nlm.nih.gov/34347881/) 的成人實測與兒童模型須分開。[20668444](https://pubmed.ncbi.nlm.nih.gov/20668444/) 摘要明列兩個探針變化，warfarin 屬機制解釋。
- Stanozolol、iron (hydroxide polymaltose complex)、fusidic acid、neomycin sulfate、dantrolene、levocetirizine dihydrochloride 依舊收件逐席記錄。保留 X000014238 缺登記名與 BC23792100 登記文字不同。不能從細胞、動物、共同背景或替換療法轉入直接證據。

重播要求兩個預查共用凍結掃描及出版狀態。跨組若有同一查詢代碼或 PMID，先停止合併，另做重疊收件的版本核對。下一輪掃描僅追加 u03-receipts。

```sh
d=docs/architecture/atc3
export PYTHONPATH=src
.venv/bin/python scripts/atc3_gap_recheck.py .cache/atc3 "$d/u03-one-short.json" "$d/u03-receipts.json" "$d/u03-preflight.json" "$d/u03-notes.json"
```

## u04

按 [u03 缺摘要的九篇](architecture/atc3/u03-recheck.json)呼叫 PubMed Search MCP `get_fulltext`，按 PMID 取一次並回連所有相關健保碼。重播前先核對舊基線、新舊頁、缺摘要決策和隔離狀態。[收件雜湊與下一步](architecture/atc3/u04-access.json)不含原文。可讀預覽仍須查正文、製劑與獨立對照。

| PMID | 本次狀態 | 下一步 |
|---|---|---|
| 10809890、1375206、35188996、8712847 | 工具回報完整，實際只收到公開 API 的權限提示 | 另找可授權的副本 |
| 35385179、37339092、37844694 | 部分來源逾時或限流，回傳連結只到出版商入口 | 另存下次結果，檢查是否取得正文 |
| 11362602、91446 | 回應不完整，未取得正文 | 依書目查期刊或圖書館 |

此批無法確認 permethrin 的新夥伴，三位門檻維持 318/459。用本機原始收件重播，`--access-tag` 指向 `review/u04-full-<PMID>.json`。

```sh
d=docs/architecture/atc3
PYTHONPATH=src .venv/bin/python scripts/atc3_gap_recheck.py .cache/atc3 "$d/u03-one-short.json" "$d/u03-receipts.json" "$d/u03-preflight.json" "$d/u03-notes.json" --access-tag u04
```

## u05

[按 u02b 固定的 11 席](architecture/atc3/u05-two-short.json)各有一位直接夥伴。以 `needed=2` 核對每一碼，缺席、換分母或漏列新 PMID 均停止。以後可指定 1、2、3，保留歷史單缺口批次。每筆新文章須有處置。`abstract_pending` 限有摘要且尚未讀、無隔離的文章，依 PMID 合併，保留全部健保碼、摘要雜湊、物種與分組提示。

[11 個無警告的查詢](architecture/atc3/u05-receipts.json)共 489 篇，另[隔離原查詢警告](architecture/atc3/u05-intake.json)。對 u02b 已有 300 篇，新增 189 篇。[逐碼審讀](architecture/atc3/u05-recheck.json)新 25 篇、舊 10 篇。[待讀](architecture/atc3/u05-notes.json)152 篇，其中 58 篇另有物種提示。[缺摘要 12 篇](architecture/atc3/u05-access.json)全文重查得到五筆權限提示、七筆無正文，其中四筆有逾時或限流。以下均保留缺口。

- [30463816](https://pubmed.ncbi.nlm.nih.gov/30463816/) 分列 Caulis、Niferex 與合用恢復率 41.6%、46.6%、58.3%。另追全文未取得。藥材身分、配方、分母、劑量與分配未核，不猜成分、不判協同。
- [10357864](https://pubmed.ncbi.nlm.nih.gov/10357864/) 外用 butenafine hydrochloride 和茶樹油合方對安慰劑，缺兩單方。[8368456](https://pubmed.ncbi.nlm.nih.gov/8368456/) 合用 phenylephrine 的組別使用 chlorpheniramine，另一組才是 dexchlorpheniramine。
- [2959197](https://pubmed.ncbi.nlm.nih.gov/2959197/) 與 [2956228](https://pubmed.ncbi.nlm.nih.gov/2956228/) 未在摘要分列 teicoplanin 單用與合用濃度，採血後的離體反應不能替代人體臨床結果。
- [1619004](https://pubmed.ncbi.nlm.nih.gov/1619004/) 受試者使用 Humatrope，後續刺激是體外測量。[33074066](https://pubmed.ncbi.nlm.nih.gov/33074066/) 合併多種骨保護藥，不能推給單一成分。

三位夥伴維持 318/459。以下重播另加 `--access-tag u05` 可得缺摘要的取文紀錄。

```sh
d=docs/architecture/atc3
PYTHONPATH=src .venv/bin/python scripts/atc3_gap_recheck.py .cache/atc3 "$d/u05-two-short.json" "$d/u05-receipts.json" "$d/u05-preflight.json" "$d/u05-notes.json"
```

## u06b

[五組查詢](architecture/atc3/u06-receipts.json)112 筆合併為 111 篇，33 篇曾收。[四項原始研究](../src/pharmacy_mcp/data/ddi_batches/20270102-u06b.json)以兩單方和合用結果建檔。用下例或交換藥名查詢，取 `joint_response` 及 `component_controls`。共同反應不提供個人劑量建議、臨床可替代性或已證實的協同機制。

```json
{"intent":"interaction","query":"growth hormone","context":{"partner":"testosterone"}}
```

| 原文 | 核對與停止條件 |
|---|---|
| [21239519](https://pubmed.ncbi.nlm.nih.gov/21239519/) | 11 人交叉研究。口服 40 mg 與經皮 10 mg testosterone 合用 GH 時 leucine 氧化減少。全身周轉不能證明肝臟機制或兩途徑等效。 |
| [15827107](https://pubmed.ncbi.nlm.nih.gov/15827107/) | 改查 testosterone enanthate。12 人，兩項交叉研究，細胞外水分相對 GH 單用 P=0.07，相對 testosterone enanthate 單用 P<0.01，對照不可互換。 |
| [7350294](https://pubmed.ncbi.nlm.nih.gov/7350294/) | 改查 oxandrolone，六位女孩、六個三月期。摘要報協同但未列交互項估計值。製劑待核。 |
| [3537249](https://pubmed.ncbi.nlm.nih.gov/3537249/) | 指定 methionyl human growth hormone 和 oxandrolone。70 人隨機、67 人至少參與一年。對照、兩單方及合用生長速率依序 3.8、6.6、7.9、9.8 cm/年。另核 [3397807](https://pubmed.ncbi.nlm.nih.gov/3397807/) 轉組及調量，不累加人數或當作最終成年身高。 |

[台灣 AC13985209](architecture/atc3/product-114-u06b-review.json)為肌注 cypionate。[途徑核對](architecture/atc3/product-114-u06b.json)將 21239519 的兩條途徑完整保留，均與代表品不同。指定 somatropin 僅給待查製劑線索。[7010995](https://pubmed.ncbi.nlm.nih.gov/7010995/) 雖列 somatropin，摘要未交代獨立 oxandrolone 組，不把別篇試驗的製劑補入。Europe PMC 六篇取文失敗（PMC2846959、PMC3032430、PMC3930448、PMC2266949、PMC11294979、PMC13326008），保留待查。

[本批差異](architecture/audits/ddi-20270102-u06b.json)1,431 → 1,435 對。[研究收件](architecture/atc3/u06b-status.json)1,354 → 1,358 篇，保留 15481 題名警示。[掃描](architecture/atc3/sweep-114-u06b.json)併入 u03、u05、u06，共 3,864 頁、40,960 個 PMID，版本衝突 228。[新增 77 個閱讀方向](architecture/atc3/reading-changes-u06b.json)。[進度](architecture/atc3/progress-114-u06b.json)至少一位維持 340，三位維持 318/459，高風險另計 10/10。距 414 差 96 席。

```sh
PYTHONPATH=src .venv/bin/python scripts/atc3_product_evidence.py study-delta --batch u06b
```

## u07

[19 個歷史檢索](architecture/atc3/u07-archive.json)可重播 [77 個方向](architecture/atc3/u07-review.json)，共 61 篇。[定位結果](architecture/atc3/u07-screen.json)有 43 篇帶提示，32 篇須辨別 somatropin 和 growth hormone 是否指同一種治療。以題名或摘要的字元區間定位，保留原配對。功能、濃度、結合蛋白及替代治療用詞均不能單獨證明特定 thyroid 製劑給藥。缺摘要的 13595588、1375206、23541567、8712847 仍待取文。

Stanozolol 尚缺可分辨兩單方效應的比較。[12840880](https://pubmed.ncbi.nlm.nih.gov/12840880/) 為 10 名女孩合用前後觀察，報告生長速率 9.0 ± 1.9 cm/年。[25824243](https://pubmed.ncbi.nlm.nih.gov/25824243/) 比較 44 名合用和 22 名未治療者，成年或近成年身高 151.42 對 137.75 cm。兩者均不增加第三位夥伴。另轉查類固醇試驗 8796136、9440482，保留原方向的停止紀錄。

使用原始收件目錄重播下列各步，依序對照 archive、[preflight](architecture/atc3/u07-preflight.json)、screen 和 review。提示只供閱讀排序，預設關閉。

```sh
export PYTHONPATH=src
d=docs/architecture/atc3
c=.cache/atc3
p=.venv/bin/python
set -- "$d/sweep-114-u02b.json" "$d/sweep-114-u06b.json" "$d/reading-changes-u06b.json" "$c"
$p scripts/atc3_reading_batch.py "$@" --archive-pages
$p scripts/atc3_preflight.py "$c" "$d/sweep-114-u06b.json" "$d/u06b-status.json" "$d/u07-archive.json" --arm-hints --species-hints
$p scripts/atc3_reading_batch.py "$@" --assay-roles "$d/u07-preflight.json" --viability-markers --split-aliases --flag-salt-overlap --flag-mentions --flag-context --flag-hormones --progress "$d/progress-114-u02b.json" "$d/progress-114-u06b.json"
$p scripts/atc3_reading_batch.py "$@" --review "$d/u07-review.json"
```

## u08b

以 `{"intent":"interaction","query":"growth hormone","context":{"partner":"hydrocortisone"}}` 或反查，對照 [研究條件](../src/pharmacy_mcp/data/ddi_batches/20270102-u08b.json)。改查 `somatropin` 僅有製劑待核線索。三篇均依原始人體研究摘要，保留 [來源檢查](architecture/atc3/u08-preflight.json)。

| 夥伴與研究 | 比較與限制 |
|---|---|
| [hydrocortisone，8796136](https://pubmed.ncbi.nlm.nih.gov/8796136/) | 14 人固定口服，用 GH 與停 GH 後的總 cortisol 峰值為 662.2 對 848.0 nmol/L。結合蛋白也下降。推算游離值 2.87 對 2.90 nmol/L，未見顯著差異。保留摘要 AUC 單位待核。 |
| [cortisone acetate，14616886](https://pubmed.ncbi.nlm.nih.gov/14616886/) | 10 人各用兩種替代製劑。加 GH 後平均循環 cortisol 在 cortisone acetate 期降 18.7%，hydrocortisone 期降 10.9%。記錄同一研究兩期，僅計一篇。測的是代謝物，11β-HSD1 假說來自尿代謝物比值，不能據此推算補充劑量。 |
| [prednisolone，9440482](https://pubmed.ncbi.nlm.nih.gov/9440482/) | 8 人隨機四期。雙安慰劑、GH、合用的靜息能量消耗為 1861、1996、2068 kcal/日。prednisolone 單用未報數值，合用 P 值符號為 ±，待核原表。不推定協同。 |

[差異](architecture/audits/ddi-20270102-u08b.json) 1,435 → 1,438 對。[來源](architecture/atc3/u08b-status.json) 1,358 → 1,361 篇。沿用 [兩個歷史檢索](architecture/atc3/u08-archive.json)，[1,652 個閱讀方向](architecture/atc3/reading-changes-u08b.json)不變。保留 228 項版本衝突、27 項仿單差異與 39 項暫停。台灣 prednisolone 代表品 AC316761G0 的品名差異與仿單仍待查。[459 席](architecture/atc3/progress-114-u08b.json)至少一位 340，三位 318，距 414 差 96。高風險另計 10/10。

```sh
export PYTHONPATH=src
d=docs/architecture/atc3
.venv/bin/python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-u06b.json" "$d/u06b-status.json" "$d/u08-archive.json" --arm-hints --species-hints
.venv/bin/python scripts/atc3_product_evidence.py study-delta --batch u08b
```

## u09

[第一批 24 篇](architecture/atc3/u09-readings.json)依 [u05 固定分母](architecture/atc3/u05-recheck.json)逐篇核對。[差異與剩餘清單](architecture/atc3/u09-delta.json)中 189 個新增 PMID 已讀 25 → 49、待讀 152 → 128、缺摘要 12。另有 10 篇舊文重讀，不列入新增。研究核對不能直接增加夥伴。

- [15864944](https://pubmed.ncbi.nlm.nih.gov/15864944/) 的 33 人同用 r-HuEPO 和口服多醣鐵，排除輸血 3 人及失訪 1 人。29 人的血紅素升幅中位數 1.9 g/dL，無法分辨單方作用。
- [24347774](https://pubmed.ncbi.nlm.nih.gov/24347774/) 合用的是 Whitfield 軟膏與口服 fluconazole。外用 butenafine 為另一組。
- [41253009](https://pubmed.ncbi.nlm.nih.gov/41253009/) 比較 25 人用 zoledronic acid 和 42 人用 denosumab，血鈣為測量值。

重播時沿用 u05 的原收件及預檢版本。每個新檔保留相同的 `inputs`，`readings` 各項從待讀清單複製 PMID、全部代碼和摘要雜湊，附核對理由與下一步。依序追加 `--advance 檔案`。跨批重複、摘要異動、漏碼、缺文或已讀均會停止。輸出以 u05 所用的 u02b 為資料基準，獨立於後續圖譜版本。

```sh
d=docs/architecture/atc3
PYTHONPATH=src .venv/bin/python scripts/atc3_gap_recheck.py .cache/atc3 "$d/u05-two-short.json" "$d/u05-receipts.json" "$d/u05-preflight.json" "$d/u05-notes.json" --advance "$d/u09-readings.json"
```

## u10

在 u09 後增列 [受體與試驗對象 50 篇](architecture/atc3/u10-receptors.json)、[給藥與暴露 40 篇](architecture/atc3/u10-exposure.json)、[比較組 38 篇](architecture/atc3/u10-comparators.json)。逐篇篩查摘要相關段落，保留待核方法、不同鹽型、病例及模型限制。[差異](architecture/atc3/u10-delta.json)可重播 152 → 128 → 78 → 38 → 0。此處的零限有摘要待篩的新增 PMID。累計 177/189 已篩，尚有 [12 篇缺摘要](architecture/atc3/u05-access.json)，其中 5 篇只有存取提示，7 篇未取得。沒有新增直接配對。u08b 的 318/459 不變。

| 研究 | 為何停在閱讀紀錄 |
|---|---|
| [6621852](https://pubmed.ncbi.nlm.nih.gov/6621852/) | Scopolamine 與 methscopolamine 的警覺表現取自不同試驗。 |
| [35114759](https://pubmed.ncbi.nlm.nih.gov/35114759/) | 單用 zoledronic acid、單用 denosumab、前者轉後者的顎骨壞死事件依序 14/113、8/24、2/6。第三組為換藥，需核對累積暴露。 |
| [41031569](https://pubmed.ncbi.nlm.nih.gov/41031569/) | 20 人中 17 人 PSA 下降至少 90%。這是單臂、多重治療的期中結果，無法拆出 enzalutamide 與 denosumab 的效果。 |

```sh
d=docs/architecture/atc3
PYTHONPATH=src .venv/bin/python scripts/atc3_gap_recheck.py .cache/atc3 "$d/u05-two-short.json" "$d/u05-receipts.json" "$d/u05-preflight.json" "$d/u05-notes.json" --advance "$d/u09-readings.json" --advance "$d/u10-receptors.json" --advance "$d/u10-exposure.json" --advance "$d/u10-comparators.json"
```

## u11

u03、u05 中缺摘要的 9 與 12 篇各有首次收件。只重試有逾時或限流且未取得正文的 7 篇。依原 PMID、請求識別碼與所有健保碼重播，保留原雜湊、各次回應雜湊與新錯誤碼。每次追加不同的 `--retry-tag`，遇存取提示或已收到候選正文就停止自動重試。候選正文仍需人工核實。

| 來源 | 首次提示 / 未取得 | 重試後提示 / 未取得 | 下一步 |
|---|---|---|---|
| [差一位的缺文](architecture/atc3/u11-one.json) | 4 / 5 | 5 / 4 | 35385179 轉查授權本。37339092 受限流、37844694 逾時，待來源恢復。 |
| [差兩位的缺文](architecture/atc3/u11-two.json) | 5 / 7 | 7 / 5 | 4390073、445812 轉查授權本。23541567 受限流。5506119 上游連線重試耗盡，另查 [PMC1930547](https://pmc.ncbi.nlm.nih.gov/articles/PMC1930547/) 的 Europe PMC XML 亦回 HTTP 500，待核館藏。 |

合計仍為 21 篇缺文。三篇回報完成但內文只有存取提示，不能算取得證據。沒有更動 u08b 直接配對、衝突、基線或進度。

```sh
export PYTHONPATH=src
d=docs/architecture/atc3
p=.venv/bin/python
$p scripts/atc3_gap_recheck.py .cache/atc3 "$d/u03-one-short.json" "$d/u03-receipts.json" "$d/u03-preflight.json" "$d/u03-notes.json" --access-tag u04 --retry-tag u11
$p scripts/atc3_gap_recheck.py .cache/atc3 "$d/u05-two-short.json" "$d/u05-receipts.json" "$d/u05-preflight.json" "$d/u05-notes.json" --access-tag u05 --retry-tag u11
```

## u12

[差一位夥伴的 11 席](architecture/atc3/u12-one-short.json)中，先追 AC11518100、X000014238 與 AC46403100。重用[五頁檢索](architecture/atc3/u12-archive.json)，核對 [194 個不同 PMID](architecture/atc3/u12-preflight.json)，以每批最多 90 篇取回 [PubMed 物質與出版關聯](architecture/atc3/u12-index.json)。全部都是先前檢索已有的文獻，沒有新增進度。預設仍只查新文。指定 `--archive` 時只接受全由歷史頁組成的收件，繼續隔離版本與題名警示。

[逐篇紀錄](architecture/atc3/u12-review.json)包括 28 篇藥動或血液指標線索、6 篇關聯紀錄及 5 篇指定追查。關聯 PMID 供回查，不能直接判為更正或撤稿。七份全文回應中五份只含存取提示，兩份未取得。原始收件與全文不入庫。

- [378580](https://pubmed.ncbi.nlm.nih.gov/378580/) 的 21 名兒童在 dantrolene 期間未見持續的血中抗癲癇藥濃度變化。Hydantoins、Anticonvulsants 的索引登記號都是 0，不能認定其中使用了哪個成分。
- [527635](https://pubmed.ncbi.nlm.nih.gov/527635/) 的 18 人誘發試驗沒有 noscapine 與安慰劑的分臂估計。保留 30 mg、1.25 和 2.5 小時，不能從 codeine 結果推斷。
- [6388897](https://pubmed.ncbi.nlm.nih.gov/6388897/) 及 [2935163](https://pubmed.ncbi.nlm.nih.gov/2935163/) 都有 14 人合用 neomycin 和 niacin，前一篇入組 25 人。未確認兩文群體是否重疊。另有 [14020544](https://pubmed.ncbi.nlm.nih.gov/14020544/) 題名含 penicillin V，未取得摘要與原文。Neomycin 索引不足以證明指定鹽型。

重播需要原始收件。新取書目須改用新檔名並加 `--fetch`，先比較差異再採用。

```sh
export PYTHONPATH=src
p=.venv/bin/python
d=docs/architecture/atc3
c=.cache/atc3
$p scripts/atc3_product_evidence.py ranked-gaps --batch u08b --needed 1
$p scripts/atc3_preflight.py "$c" "$d/sweep-114-u08b.json" "$d/u08b-status.json" "$d/u12-archive.json" --arm-hints --species-hints
$p scripts/atc3_index_terms.py "$d/u12-preflight.json" "$c/u12-index.json" --archive
```

## u13

以 `{"intent":"interaction","query":"growth hormone","context":{"partner":"acipimox"}}` 或反查。檢視警語與來源中的 [NCT02782208](https://clinicaltrials.gov/study/NCT02782208)。指定 `somatropin` 時，只提供製劑未確認、有爭議的文獻方向。沒有增加直接夥伴。

| 核對項目 | [登錄資料](architecture/atc3/u13-report.json) | [原始研究摘要](https://pubmed.ncbi.nlm.nih.gov/32945898/) |
|---|---|---|
| 主要終點 | 脂解活性，鉗夾前及期間游離脂肪酸曲線下面積（FFA AUC） | 胰島素敏感性，以葡萄糖輸注率曲線下面積（GIR AUC）表示 |
| 胰島素敏感性 | 次要終點，使用 M 值與 GIR，時框六個月 | GH 與合用的 GIR AUC 分別 468、654，P＝0.004，單位待查 |
| 分母 | 實收 9 人，未在登錄站張貼結果 | 隨機分派 9 人。兩人共三次訪視因 GH 給藥錯誤排除，不推算每組完整人數 |

登錄註明沿用平常的 GH 替代療程，未指明特定品項。實際開始日 2016-02-10、首次提交 2016-05-18，首次公開日期標為估計值。核對的是 2020-03-26 更新版。歷史版本清單本次回 HTTP 403，仍需原始方案、修訂及統計分析計畫。終點定義和排序的差異不能證明選擇性報告。

[指定核對詞](architecture/atc3/u13-outcomes.json)由人工配對。重播要求原摘要只有同一 NCT 編號、登錄反向列出研究 PMID 且為結果或衍生文章、摘要定位唯一、登錄量測項亦唯一。背景引文、多編號、不能唯一定位或來源變動均停止。不同版本不得覆寫。重播使用本機原始收件。

```sh
export PYTHONPATH=src
d=docs/architecture/atc3
.venv/bin/python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-u08b.json" "$d/u08b-status.json" "$d/u13-archive.json" --arm-hints --species-hints
.venv/bin/python scripts/atc3_registry_reports.py .cache/atc3 "$d/u13-archive.json" "$d/u13-preflight.json" "$d/u13-outcomes.json" --outcomes
```

## u14b

用 `{"intent":"interaction","query":"neomycin","context":{"partner":"niacin"}}` 或反查。結果維持 `add_on_only`，補充機制終點不會變成直接證據。改查 `neomycin (sulfate)` 配 `niacin` 或 `cholestyramine` 只有待核鹽型線索。若原始紀錄有矛盾，`formulation_lead.source_discrepancies` 僅列該 PMID 的原文差異。其他研究的結果分歧另行提示。

| 原始研究 | 對照、終點與停止條件 |
|---|---|
| [6388897](https://pubmed.ncbi.nlm.nih.gov/6388897/) | 25 人交叉試驗，11 人因不良反應不能持續 niacin。14 人合用，相對 neomycin 加安慰劑，LDL 再降 25%、HDL 升 32%。相對飲食治療則降 45%、升 24%。摘要截斷，缺獨立 niacin 期的可比較數據。 |
| [2935163](https://pubmed.ncbi.nlm.nih.gov/2935163/) | 14 人，neomycin 及合用的 Lp(a) 降幅為 24%、45%。與前文人數及用量相符，未證實是否同一群體，不能相加。 |
| [7134802](https://pubmed.ncbi.nlm.nih.gov/7134802/) | Cholestyramine 單用及加 neomycin，糞便類固醇增加 171% 與 206%。總膽固醇降幅 25% 與 38%，同 [387820](https://pubmed.ncbi.nlm.nih.gov/387820/)，不推定獨立重複驗證。 |
| [3887883](https://pubmed.ncbi.nlm.nih.gov/3887883/) | 18 人九個月，合用後總膽固醇再降 20 mg/dL。作者歸於 HDL 降低，不能推定 LDL 額外下降。 |
| [32084431](https://pubmed.ncbi.nlm.nih.gov/32084431/) | 研究二九位男性，acipimox 抵消 GH 對 ANGPTL4 與脂蛋白脂酶的反應。分子終點未能化解胰島素敏感性差異。與 32945898 的試驗關係待查。 |

[收件與未採納原因](architecture/atc3/u14-access.json)保存七筆全文請求與一份無正文 XML 的雜湊。對照 [u14a](../src/pharmacy_mcp/data/ddi_batches/20270102-u14a.json)、[u14b](../src/pharmacy_mcp/data/ddi_batches/20270102-u14b.json) 的研究條件。沿用 u13 的三個歷史檢索頁。[圖譜差異](architecture/audits/ddi-20270102-u14b.json) 1,438 → 1,439 對，[來源](architecture/atc3/u14b-status.json) 1,361 → 1,366 篇。保留 228 處版本衝突、27 項仿單差異及 39 項暫停。[固定進度](architecture/atc3/progress-114-u14b.json)至少一位 340/459、三位 318/459，高風險另計 10/10。距 414 尚差 96。

```sh
PYTHONPATH=src .venv/bin/python scripts/atc3_product_evidence.py study-delta --batch u14b
```

## u15b

查 `{"intent":"interaction","query":"stanozolol","context":{"partner":"cyclosporine"}}`，也可交換兩藥。看 `claims[].studies[].comparison_basis` 和 `study_condition`。兩組都保留 `joint_response`，不指定受影響藥物或因果方向。

| 原始研究 | 可核實的觀察與停止條件 |
|---|---|
| [23624757](https://pubmed.ncbi.nlm.nih.gov/23624757/) | `population_pk_covariate`。再生不良性貧血兒童 102 人，體重、肌酸酐及合用 stanozolol 為 ciclosporin 清除率共變項。0.45 L/h/kg 是全體估計，無合用係數及實測組間差。全文介面為存取提示，XML 無正文。 |
| [38074827](https://pubmed.ncbi.nlm.nih.gov/38074827/) | 六個月回溯比較，各 45 人，合用與單用 stanozolol 反應率 91.11% 與 71.11%。沒有 cyclosporine 單方或清除率對照。 |
| [8120555](https://pubmed.ncbi.nlm.nih.gov/8120555/) | 改查 `chlorambucil` 和 `cladribine`。第一期計畫 15 人，`historical_pk_control`。作者認為 2-CdA 清除率不受影響，但合用連續輸注七天，其他試驗給藥五天。需同時程對照。 |
| [10521069](https://pubmed.ncbi.nlm.nih.gov/10521069/) | 第二期未治療患者 30 人，嚴重嗜中性球減少 33%。單臂觀察不能判定毒性歸因。 |
| [8946937](https://pubmed.ncbi.nlm.nih.gov/8946937/)、[9793266](https://pubmed.ncbi.nlm.nih.gov/9793266/)、[10194131](https://pubmed.ncbi.nlm.nih.gov/10194131/) | 先 chlorambucil 後 2-CdA 時，12 份患者細胞有十份呈協同。另一研究以濃度組合為分母，34.8% 呈協同。兩株淋巴瘤細胞試驗未報此組顯著增強。細胞、濃度、給藥順序與算法待查，保留差異，不能推論臨床協同或安全。 |

[三頁收件](architecture/atc3/u15all-receipts.json) 76 筆去重成 [67 篇](architecture/atc3/u15all-preflight.json)，37 篇已見，[差異](architecture/atc3/reading-changes-u15b.json)移出一條已建檔題名，1,651 條未變。見[存取與排除](architecture/atc3/u15-access.json)、[原始條件](../src/pharmacy_mcp/data/ddi_batches/20270102-u15a.json)、[延伸研究](../src/pharmacy_mcp/data/ddi_batches/20270102-u15b.json)與[未解清單](architecture/audits/ddi-20270102-actions-u15b.json)。[圖譜](architecture/audits/ddi-20270102-u15b.json) 1,439 → 1,441 對、[文獻](architecture/atc3/u15b-status.json) 1,366 → 1,373 篇。保留 228 處版本衝突、27 項仿單差異、39 項產品暫停。[固定席次](architecture/atc3/progress-114-u15b.json)至少一位 340/459、三位 318/459，高風險另計 10/10。距 414 尚差 96。

```sh
d=docs/architecture/atc3
PYTHONPATH=src .venv/bin/python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-u14b.json" "$d/u14b-status.json" "$d/u15all-receipts.json" --arm-hints --species-hints
PYTHONPATH=src .venv/bin/python scripts/atc3_product_evidence.py ranked-gaps --batch u15b --needed 1
```

## u16

固定 459 席中 11 席缺一位、11 席缺兩位。[22 個名稱](architecture/atc3/u16-plan.json)以製劑用語及比較線索掃過 3,867 頁。此處 `partners` 欄位只供搜尋方法用語，未指認任何合用藥物。[3,551 次命中](architecture/atc3/u16-queue.json)合併成 884 篇。[分流](architecture/atc3/u16-focus.json)先處理版本或已有全文請求的 40 篇，再去除已入圖 11 篇、已查索引 22 篇。餘下有比較用語或至少三個不同提示者 281 篇，另 530 篇延後。此排序可能漏掉措辭簡短的早期試驗，保留延後清單供下一輪反查。

[選取 99 頁](architecture/atc3/u16-archive.json)後完整[預查 3,024 篇](architecture/atc3/u16-preflight.json)。[索引](architecture/atc3/u16-index.json)只向 PubMed Search MCP SDK 要求 281 篇，比全頁篇數少 90.7%，未量測 token、耗時或召回率。64 篇有藥動索引、140 篇需核物種或缺人類索引、69 篇其他、八篇需核來源。見[四篇判讀與存取狀態](architecture/atc3/u16-access.json)。研究條件與鹽型查核仍需原文。此處不計入席次，仍為 318/459。

以本機收件重播，輸出寫入新目錄。若需新收件，最後一步改用安裝 PubMed Search MCP 0.12.0 的環境並指定新的擷取檔及 `--fetch`。舊收件與舊頁面保留。

```sh
d=docs/architecture/atc3
c=.cache/atc3
out=$(mktemp -d)
export PYTHONPATH=src
.venv/bin/python scripts/atc3_methods.py "$d/sweep-114-u15b.json" "$d/u16-plan.json" "$c" "$out/queue.json" --replay "$d/u16-queue.json"
.venv/bin/python scripts/atc3_index_focus.py "$d/sweep-114-u15b.json" "$d/u16-queue.json" "$out/focus.json" "$out/archive.json" --prior "$d/t50-index.json" "$d/t53-index.json" "$d/u12-index.json"
.venv/bin/python scripts/atc3_preflight.py "$c" "$d/sweep-114-u15b.json" "$d/u15b-status.json" "$d/u16-archive.json" > "$out/preflight.json"
.venv/bin/python scripts/atc3_index_terms.py "$out/preflight.json" "$c/u16-index.json" --archive --focus "$out/focus.json" > "$out/index.json"
```

## u17b

同一夥伴用 `{"intent":"interaction","query":"trazodone hydrochloride","context":{"partner":"gabapentin"}}` 和 `query=trazodone` 分別查詢。製劑明確的加藥比較維持 `add_on_only`。健康人單次藥動與糖尿病神經痛的固定複方研究另列。兩個試驗登錄均未貼出結果，交叉核對登錄引用的 PMID 和論文所列 NCT 編號，分析人數依原文保留。

| 來源 | 對照與未解問題 |
|---|---|
| [32936427](https://pmc.ncbi.nlm.nih.gov/articles/PMC7658082/) · [NCT03202979](https://clinicaltrials.gov/study/NCT03202979) | 登錄列 6% trazodone hydrochloride 口服液，各組均用 gabapentin。142 人隨機，60 mg 組一人缺基線後評估，ITT 141。第八週 BPI-SF 第五題未達顯著，第六題為次要終點。 |
| [33040841](https://pubmed.ncbi.nlm.nih.gov/33040841/) | 30 人中 29 人完成，空腹五期交叉。10/100 mg 複方與單方比較，作者依生體相等性準則未見藥動交互作用。需查原始比值、區間及製劑。不能從其他試驗轉入鹽型。 |
| [38914876](https://pmc.ncbi.nlm.nih.gov/articles/PMC11255147/) · [NCT03749642](https://clinicaltrials.gov/study/NCT03749642) | 文獻 17 引用前述一期研究。摘要列 m-ITT 240 人，正文列安全性 240 人、m-ITT 236 人。安慰劑及單方分別排除三人和一人。最低劑量第六週 P=0.0116，第八週 P=0.1539。保留分母差異，不推論原因。 |
| [19242403](https://pubmed.ncbi.nlm.nih.gov/19242403/) | 同十人分別查 `clarithromycin` 搭配 `trazodone` 和 `zolpidem`。前者暴露與鎮靜增加，後者未見顯著藥動變化。不視為三藥合用、等效、可替代或安全。指定 trazodone hydrochloride 時只給鹽型待核線索。 |

[登錄、原表分組及勘誤收件](architecture/atc3/u17-sources.json)綁定來源雜湊。兩篇勘誤均保留隔離。[30245118](https://pmc.ncbi.nlm.nih.gov/articles/PMC7024985/)把登錄號更正為 ACTRN12615001199505。[31806934](https://pubmed.ncbi.nlm.nih.gov/31806934/) 的 XML 未取得正文。登錄查無命中不能排除研究存在。

[三次檢索](architecture/atc3/u17-receipts.json)共 28 筆，去重 [26 篇](architecture/atc3/u17-preflight.json)，其中六篇已見。[閱讀差異](architecture/atc3/reading-changes-u17b.json)新增八條，七條同時提及 trazodone 和鹽型，不能把同一成分當成自己的夥伴。參考[第一批](../src/pharmacy_mcp/data/ddi_batches/20270102-u17a.json)、[第二批](../src/pharmacy_mcp/data/ddi_batches/20270102-u17b.json)、[圖譜差異](architecture/audits/ddi-20270102-u17b.json)與[來源](architecture/atc3/u17b-status.json)。1,441 → 1,445 對，1,373 → 1,377 篇。保留 228 處版本衝突、[90 項訊號與九項終點問題](architecture/audits/ddi-20270102-actions-u17b.json)。

[台灣代表品項](architecture/atc3/product-114-u17b.json)的 AC44366100、BC22823100 第七節未命中本批新增配對，BC215311G0 藥證非唯一。仍有 27 項仿單差異及 39 項產品暫停。[直接夥伴](architecture/atc3/progress-114-u17b.json)按成分名 J01F-2 由八增至十，N05C-1 由四增至五，N02B-3 維持四。至少一位 340/459、三位 318/459，距 414 尚差 96。高風險另計 10/10。

```sh
PYTHONPATH=src .venv/bin/python scripts/atc3_product_evidence.py study-delta --batch u17b
```

## u18

[固定分母](architecture/atc3/progress-114-u17b.json) 459 席，318 席已有至少三位直接夥伴。要到 414 席，最樂觀的補法為 11 席各補一位、11 席各補兩位、另 74 席各補三位。合計 **255 筆逐席夥伴紀錄**。這是假設既有證據都能保留的下限。同一研究可以涵蓋多個夥伴，同一成分也可能占多席。

[重算缺口](architecture/atc3/u18-gaps.json)時，原有夥伴、未解差異、同成分及已識別的名稱變體不當新夥伴。就算所有字面候選都成立，要達 90% 仍有 46 席需額外檢索。連未核實的名稱變體都納入樂觀情境，仍有 30 席需新增線索。這兩個情境不改實績。

- 零夥伴的 119 席有 851 筆成分、候選夥伴和 PMID 組合，按 PMID 合併為 524 篇。[多個候選夥伴](architecture/atc3/u18-gaps.json)共 165 篇。例 [1781807](https://pubmed.ncbi.nlm.nih.gov/1781807/) 提及 thiamphenicol 的前期背景，實際交叉比較是 cefadroxil 與 acetylcysteine。[31366830](https://pubmed.ncbi.nlm.nih.gov/31366830/) 為酵素試驗。[42192522](https://pubmed.ncbi.nlm.nih.gov/42192522/) 為三藥回溯分析，校正後關聯未達顯著。
- [直接詞](architecture/atc3/u18-focus.json)與[變體](architecture/atc3/u18-variants.json)均無命中的 59 席，重用[舊檢索詞](architecture/atc3/u18-terms.json)在 25 席找到 248 篇候選。[與 t23 相比](architecture/atc3/u18-term-delta.json)有 188 篇未變、58 篇新進本清單、兩篇命中不同，均非新增證據數。
- [預查 21 頁](architecture/atc3/u18-preflight.json)後，[優先判讀九篇](architecture/atc3/u18-access.json)，另 46 篇一般閱讀，五篇缺摘要。[6367750](https://pubmed.ncbi.nlm.nih.gov/6367750/) 有兩單方和合用組，需核實組別人數、療效與製劑。[18308741](https://pubmed.ncbi.nlm.nih.gov/18308741/) 有滴定 dobutamine、norepinephrine 背景和四小時混合靜脈血氧觀察，不能推論長期效果。兩份全文回應均為存取提示。

以凍結的收件與分組重播，不更動基線。以後建立新批次時，使用同一版進度、搜尋與出版狀態，並用 `--with-workload` 輸出逐席下限及待讀清單。

```sh
d=docs/architecture/atc3
.venv/bin/python scripts/atc3_partner_gap.py "$d/progress-114-u17b.json" "$d/sweep-114-u17b.json" "$d/u17b-status.json" "$d/u18-focus.json" "$d/u18-variants.json" --with-workload
.venv/bin/python scripts/atc3_term_delta.py "$d/t23-terms.json" "$d/u18-terms.json"
```

## u19b

M01C-1 從零位變為三位直接研究夥伴，**318 → 319/459**，至少一位由 340 增至 341。共 436 個名稱，其中 298 個有至少三位夥伴。達到 414 席還需 95 席。缺一位與兩位各 11 席，零位有 118 席，最少還需 11 + 22 + 73 × 3 = 252 筆逐席夥伴紀錄。另列高風險 10/10。藥證欄位相符且三位以上仍為 204 席。

用 `{"intent":"interaction","query":"PENICILLAMINE D-","context":{"partner":"zinc"}}` 或交換順序。查 `name_match`、`component_controls` 和 `study_condition`。D 型拼法僅適用於成分。L 型、DL、未指定構型、商品名、不同鋅鹽與 hydroxychloroquine sulfate 均不由此規則轉接。

| 原始資料 | 核實與停止條件 |
|---|---|
| [健保 23715](https://data.gov.tw/dataset/23715) · [同席三碼](architecture/atc3/t54-members.json) | X000268100 英文品名含 D-PENICILLAMINE 300MG，同列成分為 PENICILLAMINE D- 300 MG。代表碼 X000210100 的成分及強度相同，品名 TROLOVOL。不能借用已註銷的 BC17283100 藥證。 |
| [結構與來源雜湊](architecture/atc3/u19-stereo.json) | PubChem 分別查 Trolovol、D-penicillamine 都對應 [CID 5852](https://pubchem.ncbi.nlm.nih.gov/compound/5852)。L 型 CID 92863、DL 查詢 CID 4727 的 InChIKey 不同。保留反序查詢 404 及同義詞混有其他構型的限制，不做通用字串移位。 |
| [795022](https://pubmed.ncbi.nlm.nih.gov/795022/) | 66 人，三個 penicillamine 劑量含安慰劑，每組另分鋅或安慰劑。作者報告補鋅削弱臨床效果，未避免副作用。摘要未列交互項、分組數及鋅鹽。不能推論吸收機制或 Wilson 病效果。 |
| [6367750](https://pubmed.ncbi.nlm.nih.gov/6367750/) | 兩年雙盲對照。兩單方和合用皆有，合用未及 D-penicillamine 單方，後者效果隨時間下降。未報組間差、顯著性、樣本數和 hydroxychloroquine 鹽型。兩篇試驗均依 PubMed 出版類型標為隨機，隨機化方法待原文核對。 |
| [6481720](https://pubmed.ncbi.nlm.nih.gov/6481720/) | 沿用已核讀的 probenecid 研究，保留尿中胱胺酸與二硫化物的不同方向。[38088886](https://pubmed.ncbi.nlm.nih.gov/38088886/) 的示蹤資料仍暫停。 |

見[研究增量](../src/pharmacy_mcp/data/ddi_batches/20270102-u19b.json)、[差異](architecture/audits/ddi-20270102-u19b.json)、[來源盤點](architecture/atc3/u19b-status.json)、[進度](architecture/atc3/progress-114-u19b.json)與[剩餘 140 席](architecture/atc3/triage-114-u19b.json)。圖譜 1,445 → 1,447 對，1,377 → 1,379 篇。保留 228 處版本衝突、27 項仿單差異及 39 項暫停。[代表品項](architecture/atc3/product-114-u19b-review.json)維持藥證未定位，三篇均未核途徑。舊文獻已在凍結檢索頁中，沒有把重讀計成新增 PubMed 命中。

```sh
.venv/bin/python scripts/atc3_stereochemistry.py "$PHARMACY_ATC3_MASTER" .cache/atc3
PYTHONPATH=src .venv/bin/python scripts/atc3_product_evidence.py lookup X000210100
```

## u20

[入列清單](architecture/atc3/u20-intake.json)與[逐篇判讀](architecture/atc3/u20-review.json)對應 u18 的 58 篇新候選與兩篇改配對。檢索頁凍結於 u17b，判讀時已知道 u19b 的兩篇新收錄。圖譜維持 319/459。

1. 先重播來源頁，核對摘要、既有閱讀紀錄和收件雜湊。按 PMID 分組，保留 2664169 的兩次回應。不同版本或來源暫停時停止重用。
2. 60 篇分成 45 篇讀摘要、9 篇確認既有筆記、1 篇核對內文、5 篇換取得途徑。18 份回應涉及 17 個 PMID，9 份存取提示、8 份無內容、1 份可讀。五篇未取得摘要的 PMID 為 7974638、646842、1444035、4769338、28666288。優先查館藏，避免原條件重複送出。
3. 逐篇記錄 17 篇背景、17 篇分組或先後用藥、16 篇待核方法、5 篇待取得、3 篇已收錄、2 篇優先評估。這些分類均不自動增加夥伴數。

| 來源 | 判讀限制 |
|---|---|
| [18308741](https://pubmed.ncbi.nlm.nih.gov/18308741/) | DOBUPRESS 有背景升壓劑。查清四小時血氧比較的組序與滴定差異。 |
| [19562272](https://pubmed.ncbi.nlm.nih.gov/19562272/) | 三組各 8 人。不能把各組尿銅增加的顯著性當作組間檢定。構型未確認。 |
| [38695602](https://pubmed.ncbi.nlm.nih.gov/38695602/) 與 [17765927](https://pubmed.ncbi.nlm.nih.gov/17765927/) | 前者收案 45 人、復發 14 人、摘要列 31.8%。14/45 約為 31.1%，實際分析分母待核。後者因費用停藥，族群和終點不同，保留兩筆。 |
| [30971593](https://pmc.ncbi.nlm.nih.gov/articles/PMC6489405/) | 方法與結果顯示每組 20 人，milrinone 負荷後加不同升壓劑，無持續單用組。兩種升壓劑互為對照。原文 SVR 一組起值 14557±311 待核，未自行改位數。 |

在開發環境先列出目前收件，再重播凍結時的檔案清單。第一行會隨本機新增收件而改變。第二行只讀判讀時列明的檔案。原始回應留在本機。

```sh
export PYTHONPATH=src
d=docs/architecture/atc3
.venv/bin/python scripts/atc3_term_review.py --intake "$d/u18-term-delta.json" "$d/u18-preflight.json" "$d/u18-access.json" .cache/atc3
.venv/bin/python scripts/atc3_term_review.py "$d/u18-term-delta.json" "$d/u18-preflight.json" "$d/u20-review.json" .cache/atc3
```

## u21b

[11 個差一位的席次](architecture/atc3/u21-limits.json)各選一篇出發，保留 11230611 判準不明的暫停狀態。用 PubMed Search MCP 0.12.0 的 `find_citing_articles` 與 `find_related_articles` 各取最多 50 筆。兩種關係分開記錄，相關排序沒有引用方向。[22 頁索引](architecture/atc3/u21-neighbors.json)含 695 筆，686 個 PMID，扣除 133 個既有收件，剩 553 個交給 7 次批次查詢。原 10801241 有不同版本，沒有覆蓋或解除。比起按命中逐筆查，減少的是收件請求，未量測 token 或工時。

[收件](architecture/atc3/u21-receipts.json)按每頁至多 80 個 PMID 查詢。逐頁比對查詢、命中數及回傳 ID 集合。[入列](architecture/atc3/u21-intake.json)另發現兩篇在圖譜有紀錄，搜尋庫新命中不表示首次收錄。[初篩](architecture/atc3/u21-preflight.json)的 73 篇先核對照及終點、99 篇先核物種、48 篇缺摘要、333 篇其他。這是待讀分流。每個起點的片段匹配只用來選讀，可能漏掉異名或全文記載。六次全文查詢為三份提示與三份無內容，以下依原研究摘要記錄。

| 原研究 | 查詢與證據範圍 |
|---|---|
| [31702486](https://pubmed.ncbi.nlm.nih.gov/31702486/) | 查 cilostazol 與 metoclopramide。12 人交叉，後者達峰延後、峰值增加 6%、AUC 增加 27%。摘要稱隨機但方法敘述呈固定順序，半衰期 0.79% 待核。 |
| [9505990](https://pubmed.ncbi.nlm.nih.gov/9505990/) | 查 butorphanol 與 metoclopramide。24 名健康女性，鼻噴與口服。同用時後者達峰延後，前者各列藥動參數未見顯著差異。 |
| [15889300](https://pubmed.ncbi.nlm.nih.gov/15889300/) | 查 ritonavir 與 cetirizine。17 人收案、16 人完成。後者 AUC 增加 42%，比值 90% CI 為 128–158%。峰值使用不同界限。不可推至 levocetirizine。 |
| [37801707](https://pubmed.ncbi.nlm.nih.gov/37801707/) | 查 rituximab 與 chlorambucil。[原試驗](https://pubmed.ncbi.nlm.nih.gov/28355112/)的次級分析，401 人，24 個月內完全反應 264 人，其中 222 人第 24 個月仍完全反應。反應與總存活分列。 |
| [38040488](https://pubmed.ncbi.nlm.nih.gov/38040488/) | [新舊差異](architecture/atc3/reading-changes-u21b.json)的兩個新增方向指同一篇。14 人從 nusinersen 轉至 risdiplam，78.6% 認同換藥決定。不能視為合用或比較療效。 |

[圖譜增量](../src/pharmacy_mcp/data/ddi_batches/20270102-u21b.json)由 1,447 增到 1,450 對，[出版核對](architecture/atc3/u21b-status.json)為 1,383/1,383，15481 警示保留。[彙整](architecture/atc3/sweep-114-u21b.json)為 41,563 個 PMID、228 項版本差異。[三夥伴](architecture/atc3/progress-114-u21b.json)仍為 319/459，距 414 席差 95。產品欄位相符且達三位仍為 204 席。補充清單 10/10。新研究未增加仿單對照。

在開發環境以當時的本機收件重播。查詢新批次時用新標籤，保存兩類工具各自的回應到 `.cache/atc3/review/<標籤>-<citing 或 related>-<PMID>.txt`。先產出 plan，取回標準 SDK 收件後再帶 `--receipts` 比對。空頁、回應格式變更、排名缺號和 PMID 不一致均停止。原文與原始收件不隨套件發行。

```sh
export PYTHONPATH=src
d=docs/architecture/atc3
.venv/bin/python scripts/atc3_neighbors.py "$d/sweep-114-u19b.json" "$d/progress-114-u19b.json" .cache/atc3 u21 11230611 20668444 34347881 8932545 10584978 3333017 17691589 12589354 12723462 28355112 950089 --receipts "$d/u21-receipts.json"
.venv/bin/python scripts/atc3_product_evidence.py study-delta --batch u21b
```

## u22

[553 篇索引](architecture/atc3/u22-index.json)有 45 篇帶關聯。PubMed Search MCP 讀回 96 筆相異紀錄，用 NLM 原始關係名稱、方向、版本和對方 PMID [雙向核對](architecture/atc3/u22-links.json)。原 45 篇共列 61 項，含 39 個 CommentIn、3 個 CommentOn、16 個 ErratumIn、2 個 UpdateOf 和 1 個 ExpressionOfConcernIn。其中 51 項找到反向紀錄，10 項只有卷頁等書目資料。未遞迴擴展其他關聯。

| 來源 | 判讀及下一步 |
|---|---|
| [11230611](https://pubmed.ncbi.nlm.nih.gov/11230611/) 與 [11731678](https://pubmed.ncbi.nlm.nih.gov/11731678/) | 原試驗與來函雙向相符，另有一筆 ACP J Club 連結未列 PMID。未取得信件內文。核對原文如何處理只有蟲卵和再次治療的個案，維持判準差異。 |
| [27529073](https://pubmed.ncbi.nlm.nih.gov/27529073/) 與 [42231610](https://pubmed.ncbi.nlm.nih.gov/42231610/) | 關切聲明指向另一篇人蝨管理文章。原文與聲明均暫停，不推定撤稿，不能轉給 11230611。 |
| [37801707](https://pubmed.ncbi.nlm.nih.gov/37801707/) 與 [38300612](https://pubmed.ncbi.nlm.nih.gov/38300612/) | 淋巴瘤次級分析連到評論。保留替代終點及母試驗重疊限制。 |
| [20233197](https://pubmed.ncbi.nlm.nih.gov/20233197/) | Ritonavir 與 quinine 藥動研究列勘誤，缺勘誤 PMID。須依卷頁核查受影響的數值。 |

執行 `ddi_update.py pack --preflight` 時，`check_selection` 會讀取凍結的公告清單。索引中 19 篇及延伸核對的 10 篇含勘誤、版本更新或關切等非評論連結，均停止採用，待確認內容和版本。單有評論不會自動撤銷研究，也不解除既有衝突。此檢查只涵蓋已鎖定的清單，新批次需建立新紀錄並審查差異。

[缺摘要追查](architecture/atc3/u22-followup.json)選查 48 篇中的 11 篇，四筆僅存取提示、七筆無內容，另 37 篇列明尚未請求。索引詞或來函不能證明合用、交互作用或安全性。圖譜維持 319/459。

```sh
d=docs/architecture/atc3
c=.cache/atc3
.venv/bin/python scripts/atc3_index_links.py "$d/u21-preflight.json" "$d/u22-index.json" "$c/u22raw.json" "$c/u22links.json"
```

重播需要原始本機收件。新批次在鎖定 PubMed Search MCP 0.12.0 的獨立環境使用 `--fetch` 和新檔名。若回傳 ID 缺漏、重複、版本改變或關係型別與紀錄數量不同，停止產出。

## u23b

[固定分母](architecture/atc3/progress-114-u23b.json)中至少一位研究夥伴由 341 增至 342 席，三位由 319 增至 320 席（69.72%）。[缺口](architecture/atc3/triage-114-u23b.json)中 11 席缺一位、11 席缺兩位、117 席缺三位。到 414 席至少要再補 11 + 22 + 72 × 3 = 249 筆逐席夥伴紀錄，並非 249 篇論文。TFDA 欄位相符且有三位的仍為 204 席。

[歷史身分](architecture/atc3/u23-name.json)依 [TFDA 掃描仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_6454f139-55db-4ac4-9af0-92396f7bcb91?c=2)第 1 頁目視核對內衛藥製字第016796號、英文品名和每錠 riboflavin 10 mg。[WHO A11HA04](https://atcddd.fhi.no/atc_ddd_index/?code=A11HA04) 與 PubChem CID 493570 支持兩種括號拼法。不得擴及磷酸鈉鹽。A11H-3 共 15 個健保碼，5 mg 五個、10 mg 十個，均標示已註銷。2016/09/07 是異動欄，無法確認註銷日或仿單版本日期。掃描檔仍計在 17 份無文字 PDF 中，未據此認定產品適用或仍有供貨。

| 原始研究 PMID | 條件與限制 | 計入夥伴 |
| --- | --- | --- |
| [16391577](https://pubmed.ncbi.nlm.nih.gov/16391577/) | 32 位日本男性、四組兩週，葉酸與合併組的總同半胱胺酸及血清葉酸變化無顯著組間差異 | 葉酸 |
| [18806105](https://pubmed.ncbi.nlm.nih.gov/18806105/) | 中國 366 位貧血孕婦，合併組相較共同鐵與葉酸背景，血紅素多增 5.4 ± 1.1 g/L，未確認兩種加藥的獨立差異 | retinol |
| [9098843](https://pubmed.ncbi.nlm.nih.gov/9098843/) | 快慢溶出錠，提前 30 分鐘或同服，條件間無顯著差異，單用對照未確認 | triethanolamine myristate |
| [1590670](https://pubmed.ncbi.nlm.nih.gov/1590670/) | 甘比亞男性以 3.38 mg 鐵-58 測吸收，屬示蹤機制研究 | 不計 |
| [12495257](https://pubmed.ncbi.nlm.nih.gov/12495257/) | 印尼 103 位孕婦、排除 19 位，60 天。索引列隨機分派，摘要寫交替分派，FR 未對應已定義組別，需查方法和表格 | 不計 |

前三項來自既有研究，後兩項為[新增判讀](../src/pharmacy_mcp/data/ddi_batches/20270102-u23b.json)。計入表示有人體合用研究，不能據以認定有害、無害或可替代。用原收件重播身分並查凍結代表碼。

```sh
.venv/bin/python scripts/atc3_historical_name.py .cache/atc3
PYTHONPATH=src .venv/bin/python scripts/atc3_product_evidence.py lookup N016796100
```

## u24b

[三頁 PubMed 收件](architecture/atc3/u24-receipts.json)共 61 筆，[去重預檢](architecture/atc3/u24-preflight.json)56 篇，兩篇重見。短頁 25/26 先用 [PubMed 簡目](architecture/atc3/u24-short.json)核對，29083676 命中書籍篩選，排除此號後逐一比對原 25 筆。跨批累計 3,880 頁、68,343 筆、41,617 個 PMID，228 個版本差異仍隔離。

以 `query_pharmacy` 傳入 `{"query":"botulinum toxin type a","intent":"interaction","context":{"partner":"capsaicin"}}`。反向也可查。只用 [u24b 進度](architecture/atc3/progress-114-u24b.json)結算，[第一批](../src/pharmacy_mcp/data/ddi_batches/20270102-u24a.json)建邊後須連同[第二批](../src/pharmacy_mcp/data/ddi_batches/20270102-u24b.json)差異解讀。三種刺激皆為研究情境，不推定 KC00525299 產品適用或合用安全。

| 原始研究 PMID | 人類研究判讀 |
| --- | --- |
| [19624547](https://pubmed.ncbi.nlm.nih.gov/19624547/) | 組織胺點刺，14 人。搔癢強度及面積較對照低，不能轉推慢性搔癢療效。 |
| [19538183](https://pubmed.ncbi.nlm.nih.gov/19538183/) | 外加乙醯膽鹼，兩方案各 8 人，重疊未知。汗率較低，皮膚血管傳導度增幅相近。 |
| [17194546](https://pubmed.ncbi.nlm.nih.gov/17194546/)、[16677761](https://pubmed.ncbi.nlm.nih.gov/16677761/)、[19004549](https://pubmed.ncbi.nlm.nih.gov/19004549/) | 辣椒素誘發疼痛在部分區域下降，鄰區可未變。最後一篇熱痛閾值在結果與結語方向相反，待核原表。 |
| [14557564](https://pubmed.ncbi.nlm.nih.gov/14557564/)、[17481662](https://pubmed.ncbi.nlm.nih.gov/17481662/)、[28440002](https://pubmed.ncbi.nlm.nih.gov/28440002/) | 分別有紅暈、疼痛感知或兩者未見差異。17481662 摘要提及 mouse units，核實為人體試驗，保留物種提示。 |
| [24851237](https://pubmed.ncbi.nlm.nih.gov/24851237/) | 有共同熱刺激。麩胺酸是內源性量測，不可另計。 |

M03A-1 由零至兩位。七篇辣椒素研究共一個未解藥對，均不計。至少一位夥伴 343/459，三位 320/459。依[逐席缺口](architecture/atc3/triage-114-u24b.json)，到 414 至少還需 12 + 11 × 2 + 71 × 3 = 247 筆，另有 45 席未涵蓋的餘裕。這個下限沒有預設每席都存在足夠證據。

## u25

如何讓多個缺口共用一次判讀？`atc3_challenges.py` 先以舊收件的條件重播預檢，保留當時物種及分臂提示，另存新缺口清單的版本與雜湊。預檢不同、摘要改變即停止。名稱比對忽略大小寫並限制字元邊界，不自動擴充同義字、鹽型或製劑。摘要須同時有受試者、對照、刺激及反應詞。未要求這些詞在同一句，故仍須逐案核實。只輸出 PMID、摘要雜湊及 Unicode 字元位置，左含右不含。

- [指定七個名稱](architecture/atc3/u25-probes.json)回查 56 篇，22 筆名稱與 PMID 的對應合併成 19 篇。例見 [24851237](https://pubmed.ncbi.nlm.nih.gov/24851237/)，同時列於 capsaicin、glutamate，後者是量測值。
- [改用現有 137 個缺口名稱](architecture/atc3/u25-gaps.json)重讀 t59 的 627 筆，40 篇無摘要，477 篇未通過文字篩選，19 個名稱提及 110 篇。與先前 113 篇名單重疊 39 篇，舊清單另有 74 篇保留。未量測工時、token 節省或召回率。
- [差異與判讀](architecture/atc3/u25-limits.json)列出新清單獨有的 71 篇，本輪 9 篇已核、62 篇待核。舊批次曾讀過的藥對與摘要仍可重用。例見 [6425892](https://pubmed.ncbi.nlm.nih.gov/6425892/)，兩個實驗分開用藥。[14678375](https://pubmed.ncbi.nlm.nih.gov/14678375/) 的合用組與雙安慰劑組各自報告組內 P 值，不可當成組間檢定。未新增計分夥伴。

在 repo 根目錄以封存的 PubMed Search MCP 原始收件離線重播，兩個模式分開執行。

```sh
c=.cache/atc3
d=docs/architecture/atc3
.venv/bin/python scripts/atc3_challenges.py "$c" "$d/sweep-114-u23b.json" "$d/u23b-status.json" "$d/u24-receipts.json" "$d/u24-preflight.json" --probes histamine acetylcholine capsaicin glutamate pilocarpine methacholine nicotine
.venv/bin/python scripts/atc3_challenges.py "$c" "$d/sweep-114-t55b.json" "$d/t55b-status.json" "$d/t59-receipts.json" "$d/t59-preflight.json" --gaps "$d/triage-114-u24b.json"
```

## u26b

用 `query_pharmacy` 傳入 `{"intent":"interaction","query":"denosumab","context":{"partner":"teriparatide"}}`，亦可反向查詢。[本批兩篇](../src/pharmacy_mcp/data/ddi_batches/20270102-u26b.json)取自 [t59 的原收件](architecture/atc3/t59-receipts.json)，[六篇研究](architecture/atc3/progress-114-u26b.json)共用一個未解藥對，M05B-1 仍只有 midazolam 計入。未新增檢索頁或計分夥伴。

- [PMID 41128757](https://pmc.ncbi.nlm.nih.gov/articles/PMC13202730/) 為 NCT04026256 三臂隨機試驗。正文 Results 的基線段記載隨機分派 34 人、完成並接受切片 27 人、26 份可評估，其中一份鬆質骨不足。Histomorphometry 前兩段分開記錄三個月鬆質骨與骨內膜 BFR/BS。前者的 teriparatide 單方減合用為 +0.077 mm³/mm²/年（95% CI 0.047 至 0.107），後者合用組組內變化 +0.038（−0.022 至 0.053），同段列 P<0.001，待查區間、檢定方法與圖四。另一個 P=0.106 屬合用相對 denosumab 的組間差，不可代填。
- [PMID 42823542](https://pubmed.ncbi.nlm.nih.gov/42823542/) 為回溯世代，六個月內加藥 54 人，超過六個月後加藥 25 人。十二個月全髖骨密度分別變化 +6.0%、−5.1%，前組區間跨零。PubMed Search MCP 取全文只回存取提示，摘要的 P=0.009 比較對象待核。
- [早期 CTX 差異](#s14b-聯合療效與交互作用)與 [28690911](https://pmc.ncbi.nlm.nih.gov/articles/PMC5494185/) 分派時點問題仍保留。兩項新結果不能推論骨折率或臨床可替代性。

## u27

[62 篇初篩與逐項後續](architecture/atc3/u27-screen.json)補齊 [u25 差異名單](architecture/atc3/u25-limits.json)的 71 篇。依 PMID 合併，名稱集合與原始摘要雜湊一併核對。進度檔只含相對凍結基線的差異，先以 `verified_cohort` 重建兩版圖譜，再比對對應名稱的夥伴與暫停狀態。重複鍵、缺筆、來源異動、查不到原先夥伴或暫停狀態改變時停止。純閱讀結果無計分權限。

[19624547](https://pubmed.ncbi.nlm.nih.gov/19624547/) 已計入 histamine，兩篇骨質疏鬆研究保留於[未解清單](#u26b)。餘 59 篇未確認符合計分的獨立夥伴。例見 [8827744](https://pubmed.ncbi.nlm.nih.gov/8827744/) 的 dantrolene 是發生惡性高熱後的救援，[17905018](https://pubmed.ncbi.nlm.nih.gov/17905018/) 的 glucagon 補用量由醫師裁量，[38602262](https://pubmed.ncbi.nlm.nih.gov/38602262/) 使用 minoxidil 的過敏史是入選條件。未取得正式藥對不能推論安全。

```sh
d=docs/architecture/atc3
PYTHONPATH=src .venv/bin/python scripts/atc3_probe_review.py "$d/u25-gaps.json" "$d/u25-limits.json" "$d/progress-114-u24b.json" "$d/progress-114-u26b.json" "$d/u27-screen.json"
```

新批次末參數可改用以 PMID 為鍵的判讀檔，每列包含 `abstract_sha256`、`terms`、`status`、`reason`。以新檔名保存結果，保留上批輸入。此步只重播摘要初篩與圖譜連結，不能證明全文取得或臨床適用。

## u28b

[五次收件](architecture/atc3/u28-receipts.json) 142 筆，[預檢](architecture/atc3/u28-preflight.json) 128 篇，71 篇為新收件。四次原查詢有未識別詞，去除後逐頁比對 PMID。[短頁](architecture/atc3/u28-short.json)的缺號 30844190 命中書籍索引，排除後核對原 24 筆。跨批 3,885 頁、68,485 筆、41,688 個 PMID，仍有 228 個版本差異。原始研究只採已取得的摘要。[12 次取文](architecture/atc3/u28-access.json)有六份存取提示、六份無內容，PMC12261174 另取 XML 無正文段落。不能以 API 的可取得旗標判定已讀全文。

以 `query_pharmacy` 傳入 `{"query":"otilonium bromide","intent":"interaction","context":{"partner":"simethicone"}}` 或反查。[新增五對](../src/pharmacy_mcp/data/ddi_batches/20270102-u28b.json)均保留比較限制，不賦予因果方向。共同反應不等於交互作用，五對皆未計入直接夥伴。

| 查詢藥對 | 研究條件與停止點 |
| --- | --- |
| otilonium bromide 和 simethicone | [30768493](https://pubmed.ncbi.nlm.nih.gov/30768493/) 每組 60 人，合用對未用藥，無單方對照。滿意度對照組 15%、65%、25% 合計 105%，暫停並追原表。 |
| l-hyoscyamine 和 glucagon | [17905018](https://pubmed.ncbi.nlm.nih.gov/17905018/) 隨機分派的是術前給藥或安慰劑。救援由醫師裁量，補用量的差異不顯著，不能推定所有人均接受或效果等同。 |
| otilonium bromide 和 trimebutine maleate | [40672632](https://pubmed.ncbi.nlm.nih.gov/40672632/) 105 人回溯加藥比較，合用與單方不良反應為 7.27% 及 6%，未能推定安全。 |
| hyoscyamine 和 doxazosin | [9453690](https://pubmed.ncbi.nlm.nih.gov/9453690/) 34 人開放研究，可換用或合用，各臂完成數未核。 |
| bethanechol chloride 和 bunazosin hydrochloride | [1981126](https://pubmed.ncbi.nlm.nih.gov/1981126/) 28 人先單方後合用，分組背景不同，無法分離時序和藥物效果。 |

[新舊閱讀差異](architecture/atc3/reading-changes-u28b.json)移出已建檔的 9453690，另有八條新方向。[逐項初篩](architecture/atc3/u28-leads.json)合併為五篇，屬分析方法、歷史配方估算或非人體試驗。[進度](architecture/atc3/progress-114-u28b.json)仍為 320/459，距 414 席尚差 94 席。

## u29

[十組方法檢索](architecture/atc3/u29-methods.json)涵蓋 levocetirizine、cisatracurium、prazosin、hydralazine、neomycin、gemcitabine、vinorelbine、trazodone、midodrine 及另外四種藥的鹽型或商品名。267 筆共 258 篇。107 篇已有收件，151 篇新線索中有[五篇帶試驗標籤](architecture/atc3/u29-trials.json)，合成[一頁收件](architecture/atc3/u29-receipts.json)。另 146 篇尚未逐篇判讀。Europe PMC 全文請求逾時後改以 PubMed Search MCP 的 PMC XML 核對五篇，僅存[位置和雜湊](architecture/atc3/u29-sources.json)及摘要判讀。仍為 320/459，未增加直接夥伴。未通過篩選不能解讀為沒有交互作用。

- [16721369](https://pmc.ncbi.nlm.nih.gov/articles/PMC2361302/) 胰臟癌 40 人。gemcitabine 第 1、8 天給予，第 8 天先用 epirubicin。缺分日配對效應或獨立對照，不能從反應率認定協同，也不從商品名轉入 hydrochloride 席。摘要進展時間中位數 5.1 個月，正文第 14 段 4.2 個月。第 15 段整體存活 7.4 個月的區間下限也為 5.1，不能據此推定誤植。第 14 段整體反應 9/40 列 23%，第 16 段臨床效益反應 18/37 列 49%，均列 95% CI 0.29–0.62。查勘誤、分母和分析方法前保留兩組原值。
- [36569463](https://pmc.ncbi.nlm.nih.gov/articles/PMC9779996/)、[40098902](https://pmc.ncbi.nlm.nih.gov/articles/PMC11911234/)、[42375149](https://pmc.ncbi.nlm.nih.gov/articles/PMC13312050/) 的 cisatracurium besylate 均用於誘導。分派的是阻滯、操作方式或局部麻醉藥，沒有分離肌鬆藥反應。
- [40081971](https://pmc.ncbi.nlm.nih.gov/articles/PMC11907038/) 第 18 段與表三第 3 列只允許特定時間使用救援藥。待查 trazodone 實際暴露與正式結果。

有原始收件快取時，在 repo 根目錄重播[數值提示](architecture/atc3/u29-numbers.json)。

```sh
c=.cache/atc3
d=docs/architecture/atc3
PYTHONPATH=src .venv/bin/python scripts/atc3_method_leads.py "$c" "$d/sweep-114-u28b.json" "$c"/u29epmc-*.json --selection "$d/u29-selection.json" --receipts "$d/u29-receipts.json" --preflight "$d/u29-preflight.json" --source-notes "$d/u29-notes.json" --numbers
```

只檢視已核 XML 的摘要與指定段落或表列。字元區間依空白正規化後的文字，起點包含、終點不含。限英文進展時間、無進展存活及整體存活中位數的部分寫法，以及百分比後括號內的 95% CI。比對同單位的數值集合，可能混有不同組別，未標單位的界限須回查量尺。提示不裁決正誤，不改動原值或覆蓋率。未命中不代表數值一致。

## u30b

[固定分母與逐篇清單](architecture/atc3/progress-114-u30b.json)。三個優先成分均有至少三位夥伴。下表列原始研究 PMID，計數按不同夥伴，不能把同一夥伴的多篇論文累加。未解項另列。

| 成分 | 合格夥伴及 PMID | 未解夥伴及 PMID |
| --- | --- | --- |
| imatinib mesylate | acetaminophen 21219400、ketoconazole 15138710、rifampin 14605865 | simvastatin 14612892、chlorambucil 21120481 |
| tamsulosin HCl | finasteride 25465944、mirabegron 24755125、paroxetine 21496064 | 本批無保留對，不代表排除其他交互作用 |
| oxytocin | calcium chloride 25935422、dexmedetomidine 35524415、ergometrine maleate 18333937、phenylephrine 19741494 | dinoprostone 11810086、17506788、19384121 及 methylergonovine maleate 1033698、26449959 |

以 `query_pharmacy` 傳入 `{"intent":"interaction","query":"imatinib mesylate","context":{"partner":"chlorambucil"}}`，兩藥對調亦同。核對 [2027.1.2.17](../src/pharmacy_mcp/data/ddi_batches/20270102-u30b.json) 的 `single_arm_trial`、`joint_response` 和 `unresolved`。單臂試驗有臨床觀察，沒有單方比較或因果方向。此處不使用四庫模擬填補對照或推斷給藥量。

- [21120481](https://pubmed.ncbi.nlm.nih.gov/21120481/) 一期試驗 11 人，摘要報告反應率 45%，兩例未確認完全反應、三例部分反應。第 15 天淋巴球變化與體外測量的相關不能證明臨床協同。摘要的 chlorambucil 單位先後為 mg/m² 和 mg/m³。原文收件只有存取提示，保留疑義，待查[原刊](https://doi.org/10.1007/s00280-010-1530-7)與勘誤。
- [候選登錄](https://clinicaltrials.gov/study/NCT00558961) 於 2023-03-27 更新，跨一期及二期，單組 13 人，招募不足終止，未刊登結果。登錄列 mg/m2/d，無論文互引，不能代改單位或推斷兩人退出。[14712290](https://pubmed.ncbi.nlm.nih.gov/14712290/) 僅為體外背景研究，提出 c-Abl 和 DNA 修復假說。追查試驗編號及分期人數。[來源紀錄](architecture/atc3/u30-registry.json)保留檢索失敗與未收件原因。
- [兩頁收件](architecture/atc3/u30-receipts.json)共 16 筆、13 篇，4 篇重見。檢索識別碼 u30-cml-listed 沿用原查詢代號，研究疾病為慢性淋巴性白血病。原查詢[短頁](architecture/atc3/u30-short.json)另見 33232037，只有索引資料且未命中書籍過濾，待另核來源。不能聲稱已查盡所有勘誤。

[閱讀增量](architecture/atc3/reading-changes-u30b.json)把 21120481 從待讀標題移入[未解追查](architecture/audits/ddi-20270102-actions-u30b.json)，尚有 1,667 個閱讀方向。併入 u29 後共 3,888 頁、68,506 筆、41,702 個 PMID、228 個版本衝突。[圖譜出版狀態](architecture/atc3/u30b-status.json)涵蓋全部 1,402 篇。1,461 對中 94 對有開放訊號，另追 9 個終點。

[分席清單](architecture/atc3/triage-114-u30b.json)由凍結起點 10/459 到 u28b 和本批同為 320/459（69.72%）。至少一位 343/459，健保欄位吻合且達三位 204/459。高風險補充 10/10 分開計。尚差 94 席，依目前分布到 414 席至少需再增加 247 筆合格的席次與夥伴關係。缺證、衝突和沒有實際比較的研究不能補數。

## u31b

[查詢清單](architecture/atc3/u31-manifest.json)按 u30b 共用查詢的待核製劑逐一指定成分、夥伴、論文與摘要雜湊。32 篇一次反查 ClinicalTrials.gov 的 ReferencePMID，完整讀取四份有衍生論文的試驗紀錄。[結果](architecture/atc3/u31-references.json)另有 27 篇未命中，一篇 14715833 只在 NCT00181168 列為背景。未命中不能推定未登錄，背景引用不能證明受試者相同。查詢端不接受以商品名、相似字或研究編號自動補鹽型。

| 原始研究及登錄 | 核對與下一步 |
| --- | --- |
| [21929764](https://pmc.ncbi.nlm.nih.gov/articles/PMC3334762/) · [NCT00995839](https://clinicaltrials.gov/study/NCT00995839) | 兩者互引，60 人分三組。正文第 12 段第三組是等張生理食鹽水，登錄介入和詳細說明列 terlipressin 單次注射。登錄所列更新日 2010-02-04 為估計值。歷史版本請求回傳 403，查原始計畫、修訂與實際分派。 |
| [20718983](https://pubmed.ncbi.nlm.nih.gov/20718983/) · [NCT01152905](https://clinicaltrials.gov/study/NCT01152905) | 登錄 70 人，兩種氣體組，未核 cisatracurium 鹽型。追麻醉用藥文件。 |
| [32945898](https://pubmed.ncbi.nlm.nih.gov/32945898/) · [NCT02782208](https://clinicaltrials.gov/study/NCT02782208) | 登錄九人，繼續或暫停 GH 替代。仍需核實際製劑與訪視排除。 |
| [40360261](https://pubmed.ncbi.nlm.nih.gov/40360261/) · [NCT05793684](https://clinicaltrials.gov/study/NCT05793684) | 登錄 25 人，B 期列 AD816，不能由引用的文章題名確認 trazodone 鹽型，需查製劑與各期分母。 |

使用 `{"intent":"interaction","query":"norepinephrine","context":{"partner":"terlipressin"}}`，再把夥伴改為 `arginine vasopressin`。[本批](../src/pharmacy_mcp/data/ddi_batches/20270102-u31b.json)在原有六小時輸注需求外加上微循環終點。論文小血管微血流指數等三組均較基線上升，但組間差異未達顯著。兩對共用第三組，均回傳 `unresolved`。不可將調量當成微循環改善、存活獲益或劑量換算。查 `terlipressin acetate` 只有待核且存在疑義的製劑線索。

產生查詢網址，以及在有收件快取的環境重播本批，可分別執行下列命令。

```sh
PYTHONPATH=src .venv/bin/python scripts/atc3_reference_scan.py --through 20270102-u30b
PYTHONPATH=src .venv/bin/python scripts/atc3_reference_scan.py --manifest docs/architecture/atc3/u31-manifest.json --cache .cache/atc3
```

規劃下一輪時可在 `--through` 命令加 `--previous docs/architecture/atc3/u31-manifest.json`。對照指定的一批，分列新增或變動、移除及不變的 PMID。沒有變更時網址為空，若要查登錄本身是否更新，省略 `--previous`。超過 50 個 PMID 或回應超過一頁時可重複使用 `--pmid` 分批指定待查編號。新收件使用新標記。將網址的完整回應存為 `review/<tag>-trials.json`，非背景引用另按 `review/<tag>-<NCT>.raw` 及同名 `.log` 保存原回應與時間、網址、狀態、大小和雜湊。清單記錄每份來源的限制與下一步。超過單頁、缺少審閱、跨版的介入名稱或引用角色差異均停止。原圖譜與凍結檔不覆寫。

[圖譜追查](architecture/audits/ddi-20270102-actions-u31b.json) 1,461 對、1,402 篇，未解訊號由 94 增至 96 對，另有 9 項終點。[固定分母](architecture/atc3/progress-114-u31b.json)逐席證據與 u30b 相同，320/459，距 414 差 94 席。本次爭議不影響三種優先藥已計分的夥伴。

## u32

[139 席](architecture/atc3/u32-pages.json)逐席保留預計補足的夥伴數。按圖譜原名、已核對的名稱和[只供檢索的詞](architecture/atc3/u32-terms.json)找到 53 個名稱、55 席有論文可追，含所有缺一位或兩位的席次。其餘 84 席未由這組詞對上圖譜研究，要另尋原始來源。搜尋時保留不同鹽型及不明映射，不能據此增加席次或變更用藥判讀。

197 篇中 29 篇可沿用 u31 同 PMID 與摘要雜湊的收件。另查四頁 50、50、50、18 篇。[逐篇記錄](architecture/atc3/u32-references.json)有 142 篇未命中，14 篇只有背景引用，12 篇列為結果或衍生論文，共 13 條待核連結。跨頁合計 33 個登錄，12 個須核完整紀錄，其中五個未貼結果。未命中不表示沒有試驗。

- [22778886](https://pubmed.ncbi.nlm.nih.gov/22778886/) 於 2012 年發表，[NCT02483611](https://clinicaltrials.gov/study/NCT02483611) 於 2015 年啟動。[9849281](https://pubmed.ncbi.nlm.nih.gov/9849281/) 及 [14693597](https://pubmed.ncbi.nlm.nih.gov/14693597/) 分別於 1998、2004 年發表，[NCT02495038](https://clinicaltrials.gov/study/NCT02495038) 於 2014 年啟動。三篇均在登錄列為 RESULT，不能把後來研究的商品名補給早期試驗。
- [33439748](https://pubmed.ncbi.nlm.nih.gov/33439748/) 同時被兩個試驗引用。須核對 E2905、E1912、病種、分組與終點。試驗開始早於出版只是初步檢查，不能證明是同一研究。
- [兩頁補查](architecture/atc3/u32-receipts.json)共 11 篇，[預檢](architecture/atc3/u32-preflight.json)六篇曾收件。NCT00843882 未被 PubMed 識別，移除該詞重查，PMID 集合相同。[清單](architecture/atc3/u32-manifest.json)記錄原查詢警示及各試驗待核項目。

```sh
d=docs/architecture/atc3
PYTHONPATH=src .venv/bin/python scripts/atc3_reference_scan.py --gaps "$d/triage-114-u31b.json" --terms "$d/u32-terms.json" --reuse "$d/u31-manifest.json"
PYTHONPATH=src .venv/bin/python scripts/atc3_reference_scan.py --gap-plan "$d/u32-pages.json" --manifest "$d/u32-manifest.json" --cache .cache/atc3
```

第一行產生查詢頁面，依缺少夥伴數排序，同篇多個藥對只查一次。可重複指定 `--reuse`，只沿用有核對結果的實查頁面，跳過的項目仍需原收件。若要查登錄本身異動，移除沿用選項。第二行依本機 `review/<tag>p<頁碼>-trials.json` 和各 NCT 快取重播。缺頁、重複編號、跨頁版本不同及未審的結果連結都會中止。與 u31b 同為 320/459。

## u33b

[六篇原始研究](../src/pharmacy_mcp/data/ddi_batches/20270102-u33b.json)補七筆、六對。[登錄對照](architecture/atc3/u33-outcomes.json)保留五個登錄的觀測時間、版本與雜湊，其中五項結果按組別代碼比對人數、估計與單位。可用下列共用查詢重現警示。

```json
{"intent":"interaction","query":"epoetin alfa","context":{"partner":"lenalidomide"}}
```

| PMID 與藥對 | 來源差異及停止條件 |
| --- | --- |
| [33439748](https://pubmed.ncbi.nlm.nih.gov/33439748/) epoetin alfa、lenalidomide | 摘要列 E2905 及 NCT02048813，後者是 E1912。候選 NCT00843882 列 ECOG-E2905。單用與合用的反應分母為 96、99，持續時間為 11、28，中位 13、23.8 個月，後者 95% 區間上限無法計算。保留 NA，追勘誤與交叉分析。不合併兩個登錄。 |
| [33773580](https://pmc.ncbi.nlm.nih.gov/articles/PMC8004390/) cisatracurium、lidocaine 或 magnesium sulfate | NCT02483611 登錄 48 人三組，完全恢復平均值分母為 16、16、15。論文結果段 64 人四組，表二報中位數。追缺少的單用 lidocaine 組和排除原因。另保留 22778886 劑量疑義。 |
| [29517695](https://pubmed.ncbi.nlm.nih.gov/29517695/) rocuronium、cisatracurium | NCT02495038 的 S 組起效時間 230.1 秒，摘要 230.7 秒。I 組持續時間 SD 8.4 與 8.47 分鐘。三組均合用，追原表，不能判定單藥協同或轉計其他鹽型。 |
| [26144908](https://pmc.ncbi.nlm.nih.gov/articles/PMC4620731/) 與 [26964731](https://pubmed.ncbi.nlm.nih.gov/26964731/) denosumab、teriparatide | 先後換藥與同期合用分開。前篇 PubMed 摘要 20 mg，PMC 方法及 NCT00926380 為 20 μg，待追原刊勘誤。後篇為 DATA 骨微結構終點，不推導骨折效果。 |
| [23295789](https://pubmed.ncbi.nlm.nih.gov/23295789/) chlorambucil、rituximab | IELSG-19 早期兩臂 227 人與後續三臂、次分析人員重疊。保留五年終點，不再增加一個夥伴。 |

[差異](architecture/audits/ddi-20270102-u33b.json)由 1,461 對、1,402 篇至 1,462 對、1,407 篇。[追查](architecture/audits/ddi-20270102-actions-u33b.json)未解訊號 96 → 99 對，另有 9 項終點。[讀取差異](architecture/atc3/reading-changes-u33b.json)新增三個方向，不能以同篇出現的比較組視為共同暴露。累積 3,890 次搜尋、68,517 筆、41,707 個 PMID，保留 228 項版本衝突。[出版狀態](architecture/atc3/u33b-status.json)涵蓋全部圖譜研究，仍有 15481 題名警示。

[固定席次](architecture/atc3/progress-114-u33b.json)由 u31b 至本批皆為 320/459（69.72%），343 席至少一個夥伴，204 席另有成分欄位符合。尚缺 94 席達標。[139 席清單](architecture/atc3/triage-114-u33b.json)有 12 席缺一、11 席缺二、116 席缺三。以 u32 原始登錄及收件啟用 PHARMACY_ATC3_CAPTURE_DIR，暫存選測會核對登錄 ID、組別與每個終點。缺證不代表安全。

## u34

從[31 席、32 個檢索詞](architecture/atc3/u34-selection.json)直接找 ClinicalTrials.gov 介入及 RESULT、DERIVED 引用，不依賴已入圖的論文。noscapine 查兩個詞。搜尋名稱不作學名或鹽型映射。[逐頁查核](architecture/atc3/u34-scan.json)保留 503 筆回傳，251 筆只命中擴展詞，1 筆無對應 PMID，另 251 筆具明列名稱及論文識別碼，涉及 25 席。806 筆詞、試驗及論文連結合併成 715 個 PMID。這些數字未去除跨詞重複試驗，亦未確認同時給藥。缺少命中不證明沒有交互作用。

```sh
d=docs/architecture/atc3
p=.venv/bin/python
$p scripts/atc3_intervention_scan.py "$d/triage-114-u33b.json" "$d/u34-selection.json"
$p scripts/atc3_intervention_scan.py "$d/triage-114-u33b.json" "$d/u34-selection.json" --cache .cache/atc3 --previous "$d/u34-scan.json"
```

第一行查詢指令離線產生每個 request 及 path。第二行需本機原收件，各頁另有同名 .log 記錄 term、request、observed（含時區）和 sha256。若要更新，換 tag 另存頁面與日誌。若有下一頁或筆數不符，停止判讀。保留不同登錄及引用類型，同一 PMID 變更連結會重新排入。用原頁重播 715 個連結集合不變。新增條件或移除檢索詞也會改變差異，不能解讀為撤稿。

[PubMed Search MCP 收件](architecture/atc3/u34-receipts.json)22 篇有[預檢](architecture/atc3/u34-preflight.json)，[七組登錄核對](architecture/atc3/u34-review.json)另存版本、分母及下步。

- [NCT02308124](https://clinicaltrials.gov/study/NCT02308124)隨機分派 87 人，三個月血壓結果 65 人。[NCT02173288](https://clinicaltrials.gov/study/NCT02173288)組別說明各 15 人，實收 50 人。兩試驗均待確認 midodrine 鹽型。
- [NCT00322465](https://clinicaltrials.gov/study/NCT00322465)的 azithromycin 組登錄治癒率 39%，上下限 49.3、72.0。[21288838](https://pubmed.ncbi.nlm.nih.gov/21288838/)摘要合併有無 tinidazole 的組別，不能據此修改單組數值。
- 29980535 研究 mirabegron，24745306 按年齡分組，32271144 比較兩種合用製劑，40946347 同時有兩個背景藥。均不能由登錄清單拆成可計分的藥對。320/459 不變。

## u35b

[新收兩篇](../src/pharmacy_mcp/data/ddi_batches/20270102-u35b.json)原始研究，使用同一查詢比較學名和待核鹽型。

```json
{"intent":"interaction","query":"midodrine","context":{"partner":"pyridostigmine"}}
```

- [28794253](https://pubmed.ncbi.nlm.nih.gov/28794253/) 開放隨機試驗有兩個單用組與合用組。87 人隨機分派，[三個月收縮壓和舒張壓](architecture/atc3/u34-review.json)僅有 23、21、21 人。各組較基線改善與症狀排名不能證明合用更好或等效。
- 改查 `tolvaptan` 可見 [27614145](https://pubmed.ncbi.nlm.nih.gov/27614145/)。四組登錄說明各列 15 人，實收及摘要為 50 人。常規治療背景下，合用於一個月與加 midodrine 比，三個月則與常規治療比。保留時點及對照差異。
- 查 `midodrine hcl` 搭配上述任一藥或 `octreotide`（[9467537](https://pubmed.ncbi.nlm.nih.gov/9467537/)），僅回傳 `formulation_lead` 待核線索。三篇尚未確認 HCl，C01C-1 不計分。另查 `cisatracurium besylate` 搭配 `rocuronium` 會見到 u33b 來源差異。搭配 `lidocaine` 仍只見已核對的加用試驗 40415064，不能由 33773580 補定鹽型。
- 重播 `PYTHONPATH=src .venv/bin/python scripts/atc3_reference_scan.py --through 20270102-u35b --previous docs/architecture/atc3/u31-manifest.json`，舊 32 篇不變，僅四篇新製劑線索。以 u33b 重播不出現這四項。

[圖譜差異](architecture/audits/ddi-20270102-u35b.json)由 1,462 對、1,407 篇至 1,464 對、1,409 篇。[出版狀態](architecture/atc3/u35b-status.json)逐篇有收件。[閱讀差異](architecture/atc3/reading-changes-u35b.json)保留 1,670 個原有方向。累積 3,891 次搜尋、68,539 筆、41,720 個 PMID，228 項版本衝突。[待追](architecture/audits/ddi-20270102-actions-u35b.json)仍有 99 對訊號及 9 項終點。[覆蓋率](architecture/atc3/progress-114-u35b.json)與 u33b 同為 320/459，缺一、二、三位夥伴各為 12、11、116 席。沒有找到對應鹽型不能判定安全。

## u36

[分流結果](architecture/atc3/u36-queue.json)逐頁驗證舊收件。715 篇候選中 123 篇已有無版本衝突的摘要，本批少查 17.2%。其餘 592 篇按所缺夥伴數及引用類型排序，產生七頁各 75 篇和末頁 67 篇。比對範圍限 u35b sweep，未將版本衝突或只有書目的紀錄當成可用摘要。

```sh
d=docs/architecture/atc3
.venv/bin/python scripts/atc3_intervention_queue.py "$d/u34-scan.json" "$d/sweep-114-u35b.json" .cache/atc3 u36 --plan-only
```

移除 `--plan-only` 可重播完整分流。產生新計畫時改用未使用的批號，用 PubMed Search MCP 0.12.0 環境執行 `scripts/ddi_update.py collect`，凍結原始回應與 [receipts](architecture/atc3/u36-receipts.json)。暫存選測比對每頁要求與實際返回的 PMID 集合，再重播 [intake](architecture/atc3/u36-intake.json) 和 [preflight](architecture/atc3/u36-preflight.json)。

八頁收件皆完整，16 筆缺摘要，18 筆先查物種，101 筆優先核對對照和終點，456 筆待讀，另有一篇 [30857410](https://pubmed.ncbi.nlm.nih.gov/30857410/) 被 PubMed 標為 Retracted Publication 而隔離。以上合計 592，沒有增加任何達標席次。先追額外子宮收縮劑、血壓與鼻吸氣流量等原始終點。僅靠自動分流可能漏掉原始研究。

## u37b

```json
{"intent":"interaction","query":"oxytocin","context":{"partner":"methylergonovine"}}
```

[PubMed 35852267](https://pubmed.ncbi.nlm.nih.gov/35852267/) 兩組都使用 oxytocin，各 80 人。摘要列需要額外子宮收縮劑的比例為加藥 20%、對照 55%，[NCT03904446](https://clinicaltrials.gov/study/NCT03904446)主要終點兩欄皆 80，恰與人數相同。論文列張力滿意 80%、41%，登錄的「不滿意」項下為 64、33 人。平均失血量 967 與 1315 mL 則可對上。追原始事件表、四分鐘評估及分母，勿倒算百分比或推估個人用藥。另查 `methylergonovine maleate` 保留 1033698 和 26449959，不能拿新文獻解決該鹽型的差異。

[七份登錄對照](architecture/atc3/u37-comparisons.json)及[五篇入圖](../src/pharmacy_mcp/data/ddi_batches/20270102-u37b.json)保留各自的計量方式。

| 研究 | 判讀與下一步 |
| --- | --- |
| [20203244](https://pubmed.ncbi.nlm.nih.gov/20203244/) | NCT00487032 明列 prazosin hydrochloride，19 人接受鼻用 oxymetazoline 及口服挑戰。首日區間逆序，第十四日單位及符號可疑，追圖表，不用區間中心修正點估計。 |
| [26630216](https://pubmed.ncbi.nlm.nih.gov/26630216/) | 854 人居家血壓分析文字稱降低，合用收縮壓變化列 11.6。保留原值，追原表。另案 17581601 的動態血壓不能填補符號。 |
| [26164786](https://pubmed.ncbi.nlm.nih.gov/26164786/) | lercanidipine 加用 valsartan，摘要三組 497 人，NCT01928628 登錄實收 449 人，核對分派及分析流程。 |
| [28219917](https://pubmed.ncbi.nlm.nih.gov/28219917/) | isosorbide dinitrate 加用 hydralazine。分派 13、15、16 人，24 週主要終點分母 13、14、15。追失訪原因，組內變化不能當組間差。 |
| 38597214、27271310 | 前者同時調整兩藥用量，後者比較加壓裝置。均不能由登錄的介入清單拆出獨立藥對。 |

[閱讀差異](architecture/atc3/reading-changes-u37b.json)新增六個方向。17517949 中 sulfadiazine 搭配 pyrimethamine 另有 folinic acid，無單藥對照，trimethoprim 與 sulfamethoxazole 屬另一療程。21546629 比較 fusidic acid 和 linezolid，沒有共同暴露證據。27999035 的 plasma protein 指結合現象，不能推定使用血漿製劑。28140392 題名是 lenalidomide 對 chlorambucil，收件無摘要，需回查正文。上述均不增加夥伴。

[圖譜差異](architecture/audits/ddi-20270102-u37b.json)由 1,464 對、1,409 篇至 1,468 對、1,414 篇。[待追](architecture/audits/ddi-20270102-actions-u37b.json)訊號由 99 增至 103 對，另 9 項終點。[出版狀態](architecture/atc3/u37b-status.json)涵蓋全部圖譜研究，15481 仍有題名警示。累積 3,899 次搜尋、69,131 筆、42,312 個 PMID、228 項版本衝突。[固定分母](architecture/atc3/progress-114-u37b.json)與 u35b 同為 320/459（69.72%），343 席至少一位夥伴，204 席另有成分欄位符合。imatinib mesylate、tamsulosin HCl、oxytocin 保持 3、3、4 位。[未解清單](architecture/atc3/triage-114-u37b.json)139 席，距離達標還差 94 席。

## u38

[四次補查](architecture/atc3/u38-receipts.json)共八個 PMID。[舊頁](architecture/atc3/u38-warning.json)保留 NCT00487032 查無此詞的原始警示。改查數字段同時取得 20203244 和 22289724，後者報告 oxymetazoline 鼻血流與通氣，不能回填前者的 prazosin 反應。35852267 只回到原摘要，未核實登錄的事件方向。26164786 另兩筆未解決 449 和 497 人的差異。這些查詢未排除另有勘誤。

[原表欄位](architecture/atc3/u38-tables.json)逐篇保留來源雜湊和表號。以本機 PubMed Search MCP 收件執行 `.venv/bin/python scripts/atc3_jats_rows.py .cache/atc3 --grouped-endpoints`。多段表格須對上指定段數、欄寬、跨列及跨欄設定。分段或表頭改變即停止，不自動填補。

- [PMC4166043 表三](https://pmc.ncbi.nlm.nih.gov/articles/PMC4166043/#T3)分兩段。診間 1,025 人，居家 854 人。居家四個合用劑量組收縮壓改變為 −11.2、−10.6、−9.6、−13.2 mmHg。不能用分組數值代替 26630216 的合併估計，也不能只因人數吻合就認定分析完全相同。
- [PMC5523746 表二](https://pmc.ncbi.nlm.nih.gov/articles/PMC5523746/#jah32008-tbl-0002)是混合效應模型估得的邊際平均。依 isosorbide dinitrate、合用 hydralazine、安慰劑的順序，分派 13、15、16 人，登錄反射幅度分析分母 13、14、15，正文六個月中央動脈血流動力學資料為 7、9、11，表二末次為 7、5、10。三個月正文為 9、9、12，表二為 8、7、11。未核各終點缺測原因，不能把所有分母視為完成追蹤人數。

以上補充來源核對，沒有新藥對或計分變動。[凍結進度](architecture/atc3/progress-114-u37b.json)仍為 320/459。

## u39

從 [12 個檢索詞](architecture/atc3/u39-selection.json)查歐盟 [Clinical Trials Register](https://www.clinicaltrialsregister.eu/ctr-search/search)。涵蓋 11 個缺一位夥伴的名稱，另加 lercanidipine。13 頁共 152 個試驗，chlorambucil 兩頁共 38 個，stanozolol 未命中。查不到不排除有研究。[三試驗逐國對照](architecture/atc3/u39-registrations.json)保留 11 份方案首次登錄日、原始成分名、濃度、單位、結果版本、觀測時間及雜湊。

```sh
.venv/bin/python scripts/atc3_eu_trials.py .cache/atc3 docs/architecture/atc3/u39-selection.json
```

僅從本機收件重播。每一國分開解析 D.IMP 產品段落，不用表格順序認定跨國產品相同。按角色、劑型、途徑、成分及強度欄位分組。頁數不全、登錄識別衝突、藥品欄位錯位或分析集人數超過收案人數都需停止。完整欄位相符也不代表實際給藥相同。

| 查詢與來源 | 核對結果 |
| --- | --- |
| trazodone hydrochloride、gabapentin · [NCT03202979](https://clinicaltrials.gov/study/NCT03202979) · [2016-002772-27](https://www.clinicaltrialsregister.eu/ctr-search/trial/2016-002772-27/results) | 捷克、匈牙利、波蘭方案均列 60 mg/ml 鹽酸鹽口服液。歐盟結果頁美國編號為空標記，反向由美國登錄的 EudraCT 及方案碼對照。安全性 142、ITT 141、PP 96。32936427 仍是加用比較。 |
| trazodone、gabapentin · [NCT03749642](https://clinicaltrials.gov/study/NCT03749642) · [2018-000133-12](https://www.clinicaltrialsregister.eu/ctr-search/trial/2018-000133-12/results) | 捷克、英國、波蘭均列三組固定複方的 trazodone hydrochloride 和 gabapentin。結果頁 v1 列 m-ITT 236、PP 201、安全性 240。支持 38914876 正文，保留摘要的 240。不能將此製劑轉套至 33040841 的健康人藥動試驗。 |
| lercanidipine、enalapril · [NCT01093807](https://clinicaltrials.gov/study/NCT01093807) · [2009-015988-13](https://www.clinicaltrialsregister.eu/ctr-search/trial/2009-015988-13/results) | 美國登錄未列歐盟編號，以方案碼去空格比對，限候選。[波蘭第六項](https://www.clinicaltrialsregister.eu/ctr-search/trial/2009-015988-13/PL)名稱列 20/20 mg，成分欄列 10/20 mg。義大利部分名稱拼法及鹽型未明，德國劑型與其他紀錄不同。待核原始藥品清單及修訂，不按多數決填補。 |

以上證據補充製劑與分析集警示，保留原始衝突。未新計夥伴，[固定分母](architecture/atc3/progress-114-u37b.json)維持 320/459。

## u40

### 用欄位縮小閱讀範圍

[分流結果](architecture/atc3/u40-screen.json)依 u39 的 152 個試驗編號逐一記錄。略過已跨國核對的 3 項，2 項只有第三國連結。其餘依 GB、IE、第一個可用國別的順序，各讀一份。研究用藥成分欄 D.3.8 有 84 份命中，另 11 份在產品名稱、代碼或其他描述名命中。29 份僅在 E.3 或 E.4 出現，16 份在其他欄位，7 份未命中字面詞。分類保留全部命中欄位。國別、譯名與鹽型會影響命中，不能據此判定未用藥。背景用藥、比較組或實際暴露仍須按臂讀原文。A.5.2 原樣保留，包括疑似占位的 NCT00000000，禁止僅憑格式自動合併。

```sh
.venv/bin/python scripts/atc3_eu_trials.py .cache/atc3 docs/architecture/atc3/u39-selection.json --screen
```

### 逐案核對

[九組收件](architecture/atc3/u40-receipts.json)合併為 73 個 PMID，[與 u37b 比對](architecture/atc3/u40-preflight.json)有 48 個重複。另存[未成功搜尋、原文雜湊與五案下一步](architecture/atc3/u40-audit.json)。過濾兩個查無索引的商品名後 noscapine 同樣取得 34 篇。neomycin 首查失敗，改查所得 7 篇不能替代原查詢。

- [2014-003727-22](https://www.clinicaltrialsregister.eu/ctr-search/trial/2014-003727-22/NL)、[NCT02472600](https://clinicaltrials.gov/study/NCT02472600) 與 [30616014](https://pubmed.ncbi.nlm.nih.gov/30616014/) 對上。口服兩種抗生素後還有移植，無介入對照不能分離 neomycin sulfate 和 colistin sulfate 的效應。第 35–48 天陰性 9/22 與 5/17，OR 1.7（95% CI 0.4–6.4），不能用作兩藥機制或安全結論。
- [25955245](https://pmc.ncbi.nlm.nih.gov/articles/PMC4425399/) 只有六名受試者，背景 β 阻斷劑不同。[26230682](https://pmc.ncbi.nlm.nih.gov/articles/PMC4521935/) 明指更正圖 2 和圖說。保留兩篇警示，不能把細胞中的比較套用到人。
- [2018-003139-31](https://www.clinicaltrialsregister.eu/ctr-search/trial/2018-003139-31/FR) 的合用組與單用組 levocetirizine 分別為每日 10、20 mg。另查到的 [27696447](https://pubmed.ncbi.nlm.nih.gov/27696447/) 是不同試驗，三組分別使用鼻噴劑或口服藥。不能推定合用效果。

本批不新增計分夥伴。固定基線 320/459，距 414 尚差 94 席。

## u41b

在 `query_pharmacy` 分別傳入以下參數，也可交換 query 和 partner。查 `claims[].studies[]`、`signals` 及 `warnings`，兩組皆回傳 partial。研究的加用設計沒有提供兩個單方比較，不得從同一藥對的其他試驗借用對照組。

```json
{"intent":"interaction","query":"levocetirizine","context":{"partner":"montelukast"}}
```

- [23972320](https://pubmed.ncbi.nlm.nih.gov/23972320/) 中耳積液試驗，120 名兒童。合用組耳鏡結果比其他組改善，鼓室圖組間未達顯著。另有兩處組內變化文字稱顯著卻列 P＞0.05。保留兩種說法，追原表及勘誤。
- [39622689](https://pmc.ncbi.nlm.nih.gov/articles/PMC11621474/) 鼻炎試驗，完整分析集與依計畫分析集的日間總分 P 值為 0.0905、0.1113，鼻塞分項 0.0341、0.0882。摘要分項進入 measurements，正文總分以警示分開。不能據此判定協同、等效或鹽型。改查 levocetirizine dihydrochloride 不應取得上述兩篇作為已確認研究。

```json
{"intent":"interaction","query":"lercanidipine","context":{"partner":"enalapril"}}
```

- [24906174](https://pmc.ncbi.nlm.nih.gov/articles/PMC4166043/) 的各 20 mg 組坐姿診間與居家收縮壓變化為 −19.2、−13.2 mmHg。與[表三分析分母](#u38)一起讀取。[26630216](https://pubmed.ncbi.nlm.nih.gov/26630216/) 的合併估計符號仍未解。
- [16331117](https://pubmed.ncbi.nlm.nih.gov/16331117/) 在 enalapril 背景下分別加用 lercanidipine 或 hydrochlorothiazide，69 人和 66 人的舒張壓變化為 −9.3 和 −7.4 mmHg。兩種加用藥分屬不同組。不能推成三藥共同使用。指定 lercanidipine hydrochloride 仍需另核鹽型。

[圖譜增量](architecture/audits/ddi-20270102-u41b.json)為四篇研究、零新藥對。1,468 對、[1,418 個 PMID](architecture/atc3/u41b-status.json)，[104 對訊號與 9 項終點](architecture/audits/ddi-20270102-actions-u41b.json)待追。相較 u37b，[檢索](architecture/atc3/sweep-114-u41b.json)新增 13 組、81 筆命中、27 個相異 PMID，共 3,912 組、69,212 筆、42,339 個 PMID。228 個版本衝突全保留，[1,676 個閱讀方向未變](architecture/atc3/reading-changes-u41b.json)。[達標席次](architecture/atc3/progress-114-u41b.json)仍為 320/459，缺 94 席。三個優先成分的已計夥伴未改變。

## u42

### 增量收件與段落定位

PubMed Search MCP 的 Europe PMC 方法段[12 組查詢](architecture/atc3/u42-methods.json)有 2,005 筆命中、1,990 個 PMID。283 個與舊收件有可核的 PMC 編號，31889141 的舊收件缺號，先隔離。1,706 個新 PMID 中，[合併清單](architecture/atc3/u42-queue.json)沿用 58 個有臨床試驗標籤的 PMID，含 9 份方案及一份獸醫資料。題名同時含查詢名稱與合用等提示的 5 篇中，37861479 已在試驗頁，只加查 4 篇。共 [4 頁、62 個 PMID](architecture/atc3/u42-receipts.json)。另有 1,644 個待選，不能視為查無證據。

[全文定位](architecture/atc3/u42-locations.json)均須核對 PMID、PMCID、XML 雜湊與收件。43 篇在方法段命中，19 篇僅在其他段落或表格命中。39 篇同段出現提示詞，涵蓋 21 篇排除或資格條件、18 篇背景、15 篇比較及 4 篇分析用語，可重疊。位置為段落內合併空白、大小寫正規化後的字元區間，不把段落提示自動歸給藥名。[13 篇核對筆記](architecture/atc3/u42-sources.json)與[待讀 49 篇](architecture/atc3/u42-reading.json)分開保存。

```sh
c=.cache/atc3
d=docs/architecture/atc3
export PYTHONPATH=src
.venv/bin/python scripts/atc3_method_leads.py "$c" "$d/sweep-114-u41b.json" "$c"/u42epmc-*.json --combined-prefix u42
.venv/bin/python scripts/atc3_xml_terms.py "$c" "$d/u42-preflight.json" "$d/u42-xml-plan.json"
.venv/bin/python scripts/atc3_eu_trials.py "$c" "$d/u42-iron-selection.json"
```

以上指令需原始本機收件。新頁選取讀取第一個指令的 pages。更換查詢或同一 PMID 的來源識別碼不符時，停止合併。重跑不可覆寫凍結頁。

- 題名補查找到 [40195960](https://pmc.ncbi.nlm.nih.gov/articles/PMC11972966/)。牙周炎回溯研究，兩組同有局部 minocycline hydrochloride 與清潔。加用 tinidazole 組有效 43/47，對照 34/46，表二 P=0.024。缺 tinidazole 單用及隨機分派，不判定協同。
- [29749718](https://pmc.ncbi.nlm.nih.gov/articles/PMC6667897/) 的 diprophylline、[22418828](https://pmc.ncbi.nlm.nih.gov/articles/PMC3419350/) 及 [35610318](https://pmc.ncbi.nlm.nih.gov/articles/PMC9283351/) 的 tinidazole 為內標。[33860411](https://pmc.ncbi.nlm.nih.gov/articles/PMC8473328/) 同一段提及 sulfadiazine，實際內標是 sulfadimidine，研究對象為土壤。
- [34402959](https://pmc.ncbi.nlm.nih.gov/articles/PMC8369141/) 有術後建議使用 ferric hydroxide polymaltose、葉酸及 pantoprazole。未核實共同暴露及分組差異。

### 鐵劑同名誤判與分母

[38296290](https://pmc.ncbi.nlm.nih.gov/articles/PMC10828887/) 的 PRIme 方案正文第 42 段同時寫 polymaltose 及 ferric maltol。[荷蘭登錄](https://www.clinicaltrialsregister.eu/ctr-search/trial/2022-000894-16/NL)與 [NCT05456932](https://clinicaltrials.gov/study/NCT05456932) 的方案碼均為 NL79105.058.22。[製劑欄位](architecture/atc3/u42-iron-registrations.json)載 Feraccru、FERRIC MALTOL 30 mg。保留原文差異，追勘誤及配藥紀錄。

[42261111](https://pmc.ncbi.nlm.nih.gov/articles/PMC13309206/) 第 6–8、18、49、53 段明列合併 PRIme 和 [OVI-IBD](https://clinicaltrials.gov/study/NCT05581420)。[兩份登錄](architecture/atc3/u42-iron-pool.json)預計分別 90、152 人。實際合併 90 人，靜脈鐵 39、口服 ferrous fumarate 38、口服 ferric maltol 13 人，最後一組只來自 PRIme。15 人失訪或撤回，分析採最後可得資料。不能把合併人數當作單項試驗的實收或完成數，亦不新增 polymaltose 夥伴。固定 320/459，距 414 尚差 94 席。

## u43b

```json
{"intent":"interaction","query":"ferrous sulfate","context":{"partner":"mycophenolate mofetil"}}
```

雙向查詢都回傳 partial。看 `study_condition.metabolite`、`measurements` 與警示。[15168391](https://pubmed.ncbi.nlm.nih.gov/15168391/) 為長期腎移植者 10 人交叉試驗。活性代謝物 mycophenolic acid（MPA）的 0–12 小時 AUC，兩個對照日為 89.5 和 87.6，同服和延後四小時為 91.9 和 96.0 mg·h/L。未核釋放形式。作者未觀察到生體可用率受影響，沒有提供等效界限，不能指定間隔或推論安全。

[分製劑紀錄、取得狀態與下一步](architecture/atc3/u43-iron.json)保留以下分歧。

- [11180021](https://pubmed.ncbi.nlm.nih.gov/11180021/) 報告同時給鐵後 MPA 暴露降低。[16995871](https://pubmed.ncbi.nlm.nih.gov/16995871/) 16 名健康空腹男性的 0–24 小時 AUC 為 42.5 與 44.7，相對生體可用率 90% CI 0.92–1.19。[14742982](https://pubmed.ncbi.nlm.nih.gov/14742982/) 40 名新移植患者第五日無鐵、同服與錯開四小時的平均 AUC 依序為 34.5、33.7、32.1，P=0.82。三篇摘要不足以核實同一鐵劑，族群與採樣窗不同，不能合併。
- 改查 `slow-release ferrous sulfate` 或 `iron (polysaccharide complex)`，可見 [17723081](https://pubmed.ncbi.nlm.nih.gov/17723081/) 的個別劑量校正 AUC。12 人為兩製劑合計。改查 `iron (hydroxide polymaltose complex)` 仍沒有此藥對的直接結果。
- [19500381](https://pmc.ncbi.nlm.nih.gov/articles/PMC2701932/) 第 5 段寫 ferrous gluconate，第 9 段寫 iron polymaltose。[22290270](https://pubmed.ncbi.nlm.nih.gov/22290270/) 隨機分派 104 人，摘要列靜脈 iron polymaltose 與口服 ferrous sulfate 分屬不同組。貧血改善時間中位數 12 與 21 日，HR 1.22（95% CI 0.82–1.83）。沒有共同試驗碼可確認同一群體，不回填方案內容。
- 14742982、22290270 的全文介面只回傳存取通知，16995871 的 PMC XML 缺正文。保留雜湊，限用 PubMed 摘要。首次搜尋的 Ferrosig 無索引警示另存，移除該詞重查仍為同兩個 PMID。

### 批次驗收

[49 篇新增段落](architecture/atc3/u43-sources.json)與 u42 先前 13 篇合計 [62/62](architecture/atc3/u43-reading.json)。[分類](architecture/atc3/u43-groups.json)含 13 篇背景、13 篇資格條件、5 篇非人體、3 篇計畫、2 篇分組、1 篇名稱衝突、12 篇其他用途。另有 1,644 個未選取的 PMID，不能計入已審篇數。

[本批差異](architecture/atc3/reading-changes-u43b.json)新增三個閱讀方向。22534709 的 azithromycin 在另一組，pyrimethamine 合併 sulfadiazine 時還有 folinic acid 與 prednisone。40195960 的 tinidazole 加用比較為回溯研究。三者均不計分。[新圖譜](architecture/audits/ddi-20270102-u43b.json)有 1,469 對與 [1,419 個已收件 PMID](architecture/atc3/u43b-status.json)，[104 對訊號、9 項終點](architecture/audits/ddi-20270102-actions-u43b.json)未解。共 [3,920 組檢索](architecture/atc3/sweep-114-u43b.json)、69,288 筆命中、42,407 個不同 PMID，228 個版本衝突。固定[達標 320/459](architecture/atc3/progress-114-u43b.json)，仍差 94 席。優先三成分的計分夥伴與 u41b 相同。

## u44

[方法段候選](architecture/atc3/u44-methods.json) 按 PMID 排序後，與 [u42 暫緩清單](architecture/atc3/u42-queue.json) 的 1,644 筆逐一相符。PubMed Search MCP 0.12.0 每頁從 20 筆調到上限 100 筆，查詢長度仍須在 2,048 字元內。同一清單從 83 頁減到 17 頁，減少 79.5%。這個數字只量查詢頁數。預設仍為 20，適合需要較短查詢的來源。

以本機收件目錄為第一個參數執行 `scripts/atc3_method_leads.py`，接著傳入 `sweep-114-u43b.json` 與原始的 `u42epmc-*.json`，加 `--novel-prefix u44-bulk --batch-size 100` 重建分頁。使用 `scripts/atc3_trial_priority.py` 時加 `--prefix u44-bulk --all-novel --batch-size 100 --check-registrations`。對照 [收據](architecture/atc3/u44-receipts.json)、[預檢](architecture/atc3/u44-preflight.json) 與 [閱讀順序](architecture/atc3/u44-priority.json)。無法對應頁名、PMID、PMCID 或原檔雜湊即停止。23508064、28565829、32886690 撤稿隔離。63 篇有比較線索，仍需確認分組及給藥。

`--experiment-context` 把 483 筆物種警示細分為 326 筆動物提示、153 筆其他實驗用語及 4 筆體外受精用語。所有警示照舊保留。[15 篇全文紀錄](architecture/atc3/u44-notes.json) 及 [逐段來源](architecture/atc3/u44-sources.json) 包含以下案例。

- 29445356 的 GH 與 DHEA 四組回溯研究，與 28993395 在同一中心、時段與部分分母重疊。先追獨立性。
- 37223287 正文第 10 段的 oxytocin 平均用量是 34.61，表 2 第 3 列是 36.61 單位。兩者均保留。
- 34778037 的納入與分析人數不同。40169808 明列未用 risdiplam，不能依提及建立夥伴。

[31889141](architecture/atc3/u44-id.json) 另用 [單篇收件](architecture/atc3/u44id-receipts.json) 核對。題名、DOI 相同，全文確認 PMC6937279。M04A-1 缺摘要，新版有 1,449 字元，[版本警示](architecture/atc3/u44id-preflight.json) 持續隔離。此次收件未改圖譜或 320/459 的分子。

## u45b

2027.1.2.24 的 [圖譜差異](architecture/audits/ddi-20270102-u45b.json) 增加三組比較。可透過共用查詢指定 `intent="interaction"` 與 `context={"partner":"oxytocin"}`，查詢 `ketamine`，再交換兩個藥名。兩個方向均須顯示限制。原始研究與 [u44 段落及表格](architecture/atc3/u44-notes.json) 可逐一對照。

| 查詢組合 | 觀察結果 | 暫停推論的理由 |
|---|---|---|
| ketamine ＋ oxytocin [37223287](https://pubmed.ncbi.nlm.nih.gov/37223287/) | 剖腹產加用研究的 oxytocin 平均用量，摘要與正文 34.61、表 2 為 36.61，對照組 48.47 單位 | 不選定其中一版。Hb 降幅組間 P=0.094。不可據此推定出血量或給藥量 |
| stanozolol ＋ recombinant human thrombopoietin [34778037](https://pubmed.ncbi.nlm.nih.gov/34778037/) | 低風險 MDS 加用組前兩個月血小板反應較高 | 摘要 35 人，正文 40 人且對照組退出 5 人。無法分離單一藥物作用 |
| growth hormone ＋ dehydroepiandrosterone [29445356](https://pubmed.ncbi.nlm.nih.gov/29445356/) | GH 單獨輔助與併用活產率 18.6% 和 13.0%，組間 P=0.181 | 回溯且非隨機，另一項調整分析 P＜0.000 無法解讀 |

[後續清單](architecture/audits/ddi-20270102-actions-u45b.json) 保留 107 對訊號與 9 項終點。沒有可由數學驗算消除的來源差異。[查詢差異](architecture/atc3/reading-changes-u45b.json) 涵蓋 u44 與 u44id，累計 3,938 次搜尋、70,933 筆回傳、44,051 個 PMID、229 個版本衝突。[出版狀態](architecture/atc3/u45b-status.json) 核對 1,422/1,422 篇的收件，15481 保留警示。

[固定分母](architecture/atc3/progress-114-u45b.json) 對照 u43b，三位夥伴仍為 320/459（69.72%），一位以上 343/459，另有 204 席符合台灣欄位比對且滿三位。高風險補充清單 10/10。[139 席待查](architecture/atc3/triage-114-u45b.json) 分別有 12、11、116 席差一、二、三名。目標 414 席，差 94 席。

## u46

先用藥名與臨床試驗類型查 19 組，再以研究者、營養配方及候選共同用藥追查 5 組。PubMed Search MCP 0.12.0 [共 35 頁收件](architecture/atc3/u46-receipts.json)，包括原查詢和分頁。每頁上限 100 筆。[日期設定](architecture/atc3/u46-splits.json)採起年含、迄年不含，依 `scripts/atc3_year_pages.py` 產生每一層查詢。

| 原查詢 | 覆核結果 |
|---|---|
| chlorambucil | 2003 年起仍有 119 筆，再分 63、56 筆，全部區間共 349 個 PMID |
| permethrin | 四段 242 筆，27982546 跨年重複且標題與摘要相同，去重得 241 個 PMID |

合計 24 個原查詢，32 個最終頁面。[逐層核對](architecture/atc3/u46-windows.json)後有 1,125 個不重複 PMID。對照 u45b，717 個過去收過，408 個新收件，其中 189 個來自分頁補查。這只保證凍結查詢的回傳數與分頁一致。[預檢](architecture/atc3/u46-preflight.json)仍隔離兩篇撤稿與一項相關通知。以含有原始收件的本機目錄重播。

```bash
d=docs/architecture/atc3
python scripts/atc3_trial_windows.py "$d/u46-receipts.json" "$d/u46-splits.json" "$d/u46-preflight.json" .cache/atc3
```

[51 筆判讀](architecture/atc3/u46-notes.json)含 39 筆新對照提示的全部，另有 357 筆新收件待查。下列情況均停止計分。

- [8722937](https://pubmed.ncbi.nlm.nih.gov/8722937/) 比較四種口服藥，受試者分屬四組。不能由此產生六對交互作用。
- [2506371](https://pubmed.ncbi.nlm.nih.gov/2506371/) 手術病人 60 人先隨機分為 stanozolol 或對照，再隨機分三種營養療程。單純胺基酸輸注組氮平衡改善，混合輸注組未見相同結果。未核實配方或交互作用檢定。[16837304](https://pubmed.ncbi.nlm.nih.gov/16837304/) 的 42 人營養比較及 [16829432](https://pubmed.ncbi.nlm.nih.gov/16829432/) 的 36 人禁食研究不可補成原試驗。
- [29798120](https://pubmed.ncbi.nlm.nih.gov/29798120/) 的題名與方法分別寫 cetirizine 和 levocetirizine，待查原文及製劑。4906766、15446162、6061929、9507294 只有題名線索。維持 320/459，不從題名推定效果。

## u47

[來源存取紀錄](architecture/atc3/u47-access.json)保留 PubMed Search MCP 0.12.0 對 Europe PMC、Crossref、OpenAlex 及 Semantic Scholar 的查找。u46 新收件中 52 筆缺摘要，Europe PMC 仍無摘要。其中一筆有 PMC 編號，XML 僅含書目，改從[期刊公開正文](https://haematologica.org/article/view/9357)核實。第 7、9 段比較來自兩個試驗的 136 人與 98 人。HR 0.184（95% CI 0.111–0.306）不能解讀成 chlorambucil 與 obinutuzumab 的交互作用。

- Crossref 比對 3905324、804674、4580210、14158494 四個候選 DOI。出版年、卷頁吻合。最後一篇的副標文字不同。3905324 的 Crossref 摘要有背景描述，未取得兩藥原始比較。出版社分別回應 429、403、403、402。
- 八篇的引用查詢回傳 16 條 Europe PMC 線索，去除既有 2506371 後有 [15 個新 PMID](architecture/atc3/u47-receipts.json)。[預檢](architecture/atc3/u47-preflight.json)提示 16437447，但該綜述摘要未釐清 noscapine 配方對照。OpenAlex 與 Semantic Scholar 部分請求失敗。限流及空清單均不能排除其他引用。
- [35628700](https://pmc.ncbi.nlm.nih.gov/articles/PMC9147304/) 第 73 筆書目確實指向 [29798120](https://pubmed.ncbi.nlm.nih.gov/29798120/)，正文第 28 段卻在談另一情境下的 IgA，不能解決鼻炎研究題名與方法的成分差異。中文出版頁要求驗證，待查授權原文。

重播時使用相同的本機 JATS 原檔。下列指令回傳書目序號、正文段落位置與雜湊。若 DOI 或 PMID 不符、找不到唯一書目 ID 就停止。缺正文指標時保留待定位狀態。此批沒有新增達標夥伴。

```bash
python scripts/atc3_citation_context.py .cache/atc3/review/PMC9147304.xml 35628700 PMC9147304 29798120 10.13201/j.issn.1001-1781.2017.21.007
```

## u49b

[PMID 19121573](https://pubmed.ncbi.nlm.nih.gov/19121573/) 在 [u48 收據](architecture/atc3/u48-receipts.json) 四條路徑出現，[預檢](architecture/atc3/u48-preflight.json) 的單用與合用提示指向同一份摘要。30 名急性上呼吸道感染的不吸菸成人接受隨機雙盲比較。七日內三次，每人只接受四種條件中的三種。口服一小時後測量誘發至少五次咳嗽所需的辣椒素濃度 C5。

| 共用查詢的 query 與 partner | 誘發試驗結果 |
|---|---|
| benzonatate、guaifenesin | 合用抑制誘發咳嗽較兩單方強。對 benzonatate 單方 P＜0.001，對 guaifenesin 單方 P=0.008 |
| benzonatate、capsaicin | 對安慰劑的 log C5 比較未顯著，原文 P=NS，無精確值 |
| guaifenesin、capsaicin | 對安慰劑的 log C5 比較有較強抑制，P=0.01 |

用 `await PharmacyHarness().query("benzonatate", intent="interaction", context={"partner":"guaifenesin"})`，依表換藥名或對調。六個方向都應回傳 partial。辣椒素是試驗刺激物。三個比較共用一篇研究，缺各對照分母與絕對變化，作用機制未明。不能推定協同、對自發性咳嗽的效果、臨床替代性或安全性。

[AC58202100 附件判讀](architecture/atc3/u49-attachment.json)分開記錄衛部藥製字第058202號三份標仿與瓶貼。兩輪收件的各檔雜湊相符。第一頁均顯示咳治得軟膠囊每粒 benzonatate 100 mg，第二份的委託者地址及標記與其餘兩份不同。現行版次及獨立交互作用章節待核。不得由校稿日期認定核准日期或由研究劑量換算台灣用法。

[批次核對](architecture/atc3/u48-windows.json)共 25 頁、742 個 PMID，較 u45b 新增 482 個。兩頁有詞彙警告，[保留後重新檢索](architecture/atc3/u48-intake.json)。tinidazole 分年 178 筆，28984385 重疊，實為 177 篇。另查 [4009445](https://pubmed.ncbi.nlm.nih.gov/4009445/) 的 [舊判讀](architecture/atc3/u16-access.json)，本次 DOI 連至出版社時連線回應 403，仍不能把六種製劑間的差異歸給 guaifenesin。5067652 只有題名，待查原表。

[圖譜](architecture/audits/ddi-20270102-u49b.json)共 1,475 對、[1,423 篇收件](architecture/atc3/u49b-status.json)，107 對訊號、9 項終點待查。[增量](architecture/atc3/reading-changes-u49b.json)涵蓋 u46、u47、u48，總計 3,999 次搜尋、73,332 筆回傳、44,956 個 PMID、229 個版本衝突。[前後涵蓋](architecture/atc3/progress-114-u49b.json)從 u45b 的至少一位 343/459 增至 344/459，滿三位維持 320/459（69.72%），差 94 席。符合台灣欄位且達三位仍 204 席，補充清單 10/10。[未達標](architecture/atc3/triage-114-u49b.json)各缺一、二、三位的席次分別為 13、11、115。

## u50

[逐筆存取紀錄](architecture/atc3/u50-access.json)延續 u48 的 84 個新缺摘要 PMID。Europe PMC 均未補到摘要。另連同三篇既有研究核對 87 個識別碼。以下結果均不增加人體藥物夥伴。

- [13928673](https://link.springer.com/article/10.1007/BF00259328) 由 Europe PMC 補到 DOI，Crossref 有德文題名編碼問題，Springer 對到第 245 卷第 427–439 頁，公開摘要明列犬與貓。
- [13629069](https://www.bmj.com/content/1/5122/622) 和 [3567779](https://www.cmaj.ca/content/136/11/1179) 的 PMC XML 都只有書目。前者 PDF 連結回傳 HTTP 200，內容為 HTML 登入頁，後者出版社回應 403。保留缺文狀態。
- 4009445 查得的引用 2052532 是錠劑溶離題名，不能補出原試驗六種製劑的對照。5067652 在本批沒有查到引用，仍待追原表。

12 個查找起點共回傳 44 個不重複的引用文章，扣除 7 篇已收件，[另取 37 篇](architecture/atc3/u50-receipts.json)。在 `scripts/atc3_preflight.py` 加 `--review-hints` 可重播[閱讀提示](architecture/atc3/u50-preflight.json)。23 篇帶有綜述、系統性綜述或統合分析標籤，另有 23146824 的題名以 Review 開頭。4 篇對照提示全都需要先回查原始文獻。即使沒有提示仍須核對，33430841 是另一種止咳糖漿的安慰劑試驗。原有隔離與分類不變。

## u51b

以 `await PharmacyHarness().query("d-xylose", intent="interaction", context={"partner":"neomycin (sulfate)"})` 查單次試驗，改用 `neomycin` 查十天試驗。正反向均為 partial。[MedlinePlus](https://medlineplus.gov/lab-tests/xylose-testing/) 說明 D-xylose 作為吸收試驗探針的用法，不能代替原試驗方法。

| 原始研究 | 可查結果 | 停止條件 |
| --- | --- | --- |
| [950089](https://pubmed.ncbi.nlm.nih.gov/950089/) | 單次 neomycin 未見干擾 D-xylose 吸收程度。離體研究測的是 digoxin | 文首描述硫酸鹽，探針組未重列製劑、對照、分母或效量。保留機制線索，不能挪用 digoxin 的 1、3 g |
| [7809530](https://pubmed.ncbi.nlm.nih.gov/7809530/) | 肝硬化病人十天治療前後，30 分鐘血漿 D-xylose 從 19 降至 9 mg/dL，五小時尿排出量從 4.9 降至 2.6 g。乳糖負荷後血糖增幅從 38.8 降至 22 mg/dL。三者報 P＜0.05 | 鹽型未列，38 人與三組各 8 加 4 人不符。劑量、尿排出量與血糖的離散度文字有缺漏。待查原表，不估組間差 |
| 同篇呼氣試驗 | D-xylose、lactose、lactulose 發酵未見降低 | 發酵不同於吸收。lactulose 的 [7054022](https://pubmed.ncbi.nlm.nih.gov/7054022/) 研究測尿素代謝，兩終點分列 |

[七頁](architecture/atc3/u51-receipts.json) 共 94 個 PMID，[預檢](architecture/atc3/u51-preflight.json) 找到 40 個重複。u50 與 u51 [併入歷史](architecture/atc3/sweep-114-u51b.json) 後累計 4,007 次檢索，73,472 筆、45,047 個 PMID，229 個版本差異。[新增一條候選](architecture/atc3/reading-changes-u51b.json) 的 [3275861](https://pubmed.ncbi.nlm.nih.gov/3275861/) 用乳糖作安慰劑，不能當成 THYROID 合用。

[圖譜差異](architecture/audits/ddi-20270102-u51b.json) 新增三組並補一組，合計 1,478 對、[1,424 篇有收件](architecture/atc3/u51b-status.json)。[109 組訊號與 11 項終點](architecture/audits/ddi-20270102-actions-u51b.json) 待查。[固定分母](architecture/atc3/progress-114-u51b.json) 仍有 320/459 席至少三位，204 席同時符合產品欄位。J01G-3 僅計 digoxin、spironolactone。

## u52

[24 席](architecture/atc3/u52-focus.json)已有一至兩個夥伴。同一篇研究可能有多個終點。從直接證據反查，[重用 33 頁](architecture/atc3/u52-pages.json)，[304 篇](architecture/atc3/u52-preflight.json) 中只須擷取 [39 篇索引](architecture/atc3/u52-index.json)，少取 265 篇。未拿到原文不能從物質索引補作用方向。八篇需辨識物種或混合實驗，三篇需追來源連結。這些索引不改變 u51b 的 320/459。

[關聯](architecture/atc3/u52-links.json)有六則評論、一則勘誤，七則均雙向相符。原研究和勘誤先同時隔離。[Crossref](https://api.crossref.org/works/10.1200/JCO.2017.74.4441) 確認出版商的更正對象。ASCO 直接連結回傳 403，XML 僅有書目，循 Europe PMC 索引取得 [PMC 上的更正全文](https://pmc.ncbi.nlm.nih.gov/articles/PMC6162013/)。[核對紀錄](architecture/atc3/u52-correction.json)列出各來源雜湊。

- [IELSG-19](https://pubmed.ncbi.nlm.nih.gov/28355112/) 圖一隨機分派人數 452 改 454，合用 B 組 151 改 152，灰框 A 改 C，補回 C 組 144 至分析 138 的箭頭。另更正作者及圖 A1 圖說。庫內既有總數為 454。勘誤未列存活率異動，不能從流程圖換算事件數。
- `await PharmacyHarness().query("rituximab", intent="interaction", context={"partner":"chlorambucil"})` 和反查保留三份同一試驗的報告。勘誤只列來源與警語，不能當新試驗。再有版本差異時停止套用本次核對。
- [10584978](https://pubmed.ncbi.nlm.nih.gov/10584978/) 提及 L-methadone 用量不足的臨床徵象，但測量清除率的是 antipyrine。[6380447](https://pubmed.ncbi.nlm.nih.gov/6380447/) 的兒茶酚胺是量測值。[35686900](https://pubmed.ncbi.nlm.nih.gov/35686900/) 的 gamma benzene hexachloride 屬另一組。

在獨立輸出目錄重建選頁與索引。先用含本庫的環境，取件用已安裝 PubMed Search MCP 0.12.0 的獨立環境。已有收件時省略兩個 `--fetch`，不得覆寫基線。

```bash
d=docs/architecture/atc3
c=.cache/atc3
out=$(mktemp -d)
PYTHONPATH=src .venv/bin/python scripts/atc3_secondary_index.py "$c" "$d/progress-114-u51b.json" "$d/sweep-114-u51b.json" "$d/u51b-status.json" "$out"/u52-{pages,preflight,focus}.json
python scripts/atc3_index_terms.py "$out/u52-preflight.json" "$c/u52-medline.json" --archive --focus "$out/u52-focus.json" --fetch > "$out/u52-index.json"
python scripts/atc3_index_links.py "$out/u52-preflight.json" "$out/u52-index.json" "$c/u52-medline.json" "$c/u52-comments.json" --focus "$out/u52-focus.json" --fetch > "$out/u52-links.json"
```

## u53b

`await PharmacyHarness().query("fusidic acid", intent="interaction", context={"partner":"levomethadone"})` 和反向查詢均保留未解訊號。[1999 年隨機研究](https://pubmed.ncbi.nlm.nih.gov/10584978/) 共 30 人，部分人出現替代治療效果不足的徵象，未列各組人數。量測的是 antipyrine。[1991 年病例](https://pubmed.ncbi.nlm.nih.gov/2016843/) 的四人中僅第三例與摘要所寫 fucidic acid 有關，MeSH 標引為 Fusidic Acid。其 antipyrine 半衰期由 12.2 降至 8.6 小時。兩文有共同作者，受試者是否重疊待核。不能推算 levomethadone 清除率，也不套用到台灣 AC49339321 乳膏。

- [15916866](https://pubmed.ncbi.nlm.nih.gov/15916866/) 使用 L-methadone 和 levomethadone 指稱左旋組。分層數 15 與 43 無法對上完整資料 68 人，僅用於辨名，不採換算。
- [6286317](https://pubmed.ncbi.nlm.nih.gov/6286317/) 使用消旋鹽酸鹽。查 `dl-methadone hydrochloride` 與 `sodium bicarbonate`。五人交叉比較氯化銨與碳酸氫鈉前處理，β 相半衰期 19.5 及 42.1 小時。沒有未處理組。
- [38763761](https://pubmed.ncbi.nlm.nih.gov/38763761/) 查 `teicoplanin` 與 `piperacillin and tazobactam`。176 人回溯世代，配對後急性腎損傷 OR 2.133（95% CI 0.503–9.043），不能排除風險或分拆複方。
- [1350404](https://pubmed.ncbi.nlm.nih.gov/1350404/) 三人合用鋅與口服、外用 fusidic acid，缺對照。[9069545](https://pubmed.ncbi.nlm.nih.gov/9069545/) 的 ofloxacin 在另一組。[26017400](https://pubmed.ncbi.nlm.nih.gov/26017400/) 屬理論推算。均不增加夥伴。

[收件](architecture/atc3/u53-intake.json) 保留五條警告與替代查詢。被忽略停用詞的 u53-fcon 原頁只含 100/271 筆，已排除，改寫查詢的 98 筆不代表補完原集合。對可用的 u53-teitr [按年份分四頁](architecture/atc3/u53-windows.json)，142 筆去重為 141，新增 41 個首頁以外的 PMID。[18 頁](architecture/atc3/u53-receipts.json) 共有 358 個 PMID，130 個新收件，33478218 因版本差異隔離。

[本期增量](architecture/audits/ddi-20270102-u53b.json) 三對，圖譜 1,481 對、[1,427 篇有收件](architecture/atc3/u53b-status.json)。[110 組訊號與 11 項終點](architecture/audits/ddi-20270102-actions-u53b.json) 待查。[最新進度](architecture/atc3/progress-114-u53b.json) 仍為 320/459，至少一位 344 席，產品欄位吻合且有三位 204 席。[閱讀差異](architecture/atc3/reading-changes-u53b.json) 新增 18 條，共 11 篇。

## u54

[29 條物質查詢](architecture/atc3/u54-receipts.json) 分成 49 頁。[按年份拆分](architecture/atc3/u54-windows.json) 找回首頁以外的 396 個 PMID，其中 333 個未出現在 u53b。去重 1,610 篇，[預檢](architecture/atc3/u54-preflight.json) 後取 1,053 篇新索引，433 篇沒有摘要。未經核對的研究不改變 320/459。

[物質角色](architecture/atc3/u54-roles.json) 依 PMID 和查詢物質去重，共 1,060 個閱讀方向。保留同一篇涉及不同物質的情形。只把具註冊號、不同於目標的物質列為線索，核對給藥、藥理、藥動、治療或拮抗的索引限定詞。單篇若有多個候選，仍須逐項確認拼字和暴露。

| 優先工作 | 方向數 | 核對例 |
| --- | ---: | --- |
| 查實際分組 | 120 | [18155054](https://pubmed.ncbi.nlm.nih.gov/18155054/) 將 neomycin 和 EMLA 分在兩組，不能拆出兩組交互作用 |
| 補原文 | 263 | [4670729](https://pubmed.ncbi.nlm.nih.gov/4670729/) 有 stanozolol、phenformin 和 theophylline 索引，未證實共同給藥 |
| 查拼寫或角色 | 110 | 摘要未逐字出現目標和至少一位候選，保留缺口 |
| 查衍生物 | 49 | [2807621](https://pubmed.ncbi.nlm.nih.gov/2807621/) 實際研究 ambroxol 與 clenbuterol。Bromhexine 只有類似物與衍生物標記 |

其餘 518 個方向分別保留研究設計、物種、物質角色和出版連結等判斷。[58 筆關聯](architecture/atc3/u54-links.json) 有 55 筆雙向相符。六篇有勘誤的原文全數暫停，三則勘誤具 PMID 也一併暫停。未列 PMID 的三則需按期刊卷頁追查，不能推定撤稿。

以下從本機留存的收件重播。先核對原查詢與交疊版本，再驗證 MEDLINE 索引及雙向關聯。內容或雜湊不同即停止。比對結果見 [分流清單](architecture/atc3/u54-roles.json)。

```bash
d=docs/architecture/atc3
c=.cache/atc3
PYTHONPATH=src .venv/bin/python scripts/atc3_index_roles.py "$d"/u54-{receipts,preflight,index}.json "$c/u54-medline.json" "$d/u54-links.json" "$c/u54-comments.json" "$c" | diff - "$d/u54-roles.json"
```

## u55

[260 篇缺摘要書目](architecture/atc3/u55-recovery.json)來自 u54 的 263 個方向。依 PMID 去重，PubMed Search MCP 0.12.0 分四批查 Europe PMC。未取回新摘要。兩邊的 DOI 有 92 筆一致、154 筆皆缺，餘 14 筆於 2027 年 1 月 2 日逐筆查 Crossref。題名、出版年、ISSN 和起始頁全符合才標記書目吻合，仍需確認正文。六筆吻合、七筆待核、一筆隔離。

- [6178244](https://pubmed.ncbi.nlm.nih.gov/6178244/) 是 1981 年兒科皮膚科文章。候選 [DOI 登錄](https://api.crossref.org/works/10.2340/00015555-1859) 指向 2015 年另一篇論文。兩文都從第 91 頁起，不能依起始頁合併。
- PubMed 給出 12 個 PMC 編號。XML 核對 PMID、PMCID 後，十份不含正文，兩份有掃描文字。[4102924](https://pubmed.ncbi.nlm.nih.gov/4102924/) 的 PMC 編號只在其中一邊出現，待核。[4670729](https://pubmed.ncbi.nlm.nih.gov/4670729/) 沒有補回 DOI、摘要或引用，續按 1972 年原刊卷頁查。
- [25115](https://pubmed.ncbi.nlm.nih.gov/25115/)、[4583705](https://pubmed.ncbi.nlm.nih.gov/4583705/)、[6160241](https://pubmed.ncbi.nlm.nih.gov/6160241/) 共 [28 筆引用](architecture/atc3/u55-references.json)。[14263095](https://pubmed.ncbi.nlm.nih.gov/14263095/) 已有題名，仍需確認 vinblastine 與 chlorambucil 是否有適當對照。扣除三筆舊文後，[另收 25 篇](architecture/atc3/u55-receipts.json)，[預檢](architecture/atc3/u55-preflight.json) 有 15 篇缺摘要。[1159627](https://pubmed.ncbi.nlm.nih.gov/1159627/) 為貓實驗，不能當人體證據。u53b 的分母與分子不變。

離線重播使用本機既有原始收件。新增或續收時使用 PubMed Search MCP 0.12.0 環境並加 `--fetch`，每批至多 70 筆。新版本另用前綴，原始書目頁與 XML 只留本機。既有檔案不覆寫。比對雜湊不符時另查來源版本。

```bash
d=docs/architecture/atc3
PYTHONPATH=src .venv/bin/python scripts/atc3_index_recovery.py "$d"/u54-{roles,receipts}.json .cache/atc3 u55 | diff - "$d/u55-recovery.json"
```

## u56

[分組索引](architecture/atc3/u56-arms.json)以 PMID 對應[審查理由和下一步](architecture/atc3/u56-notes.json)的陣列位置，從 0 起算。u54 共 120 個雙方皆出現在摘要的方向。41035301 同時涉及 teicoplanin 和 fusidic acid，只讀一次，兩個方向都保留。119 篇中 6 篇進入擷取，113 篇保留待查。這一層不授予席次。

[6177963](https://pubmed.ncbi.nlm.nih.gov/6177963/) 兩期各八週，中間洗脫四至六週，不能把換藥後血脂變化解作兩藥合用。[705227](https://pubmed.ncbi.nlm.nih.gov/705227/) 才有加藥前後的容積量測。兩篇都涉及相同成分，僅字詞共現無法判斷設計。

2027 年 1 月 2 日由 PubMed Search MCP 取得八份 XML。只有 21798674、29370836 含正文，餘六份保留書目與檔案雜湊。重播需原始收件及本機 review 目錄。下列指令輸出供比對，不覆寫凍結檔。缺漏、重複、其他批次的 PMID 或正文識別碼不合即停止。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_index_arms.py "$d/u54-roles.json" "$d/u56-notes.json" "$d/u54-receipts.json" "$d/u54-preflight.json" .cache/atc3
```

## u56b

查 `{"intent":"interaction","query":"phentolamine","context":{"partner":"desipramine"}}`。交換兩藥，仍以靜脈 desimipramine（索引名 desipramine）刺激後的分泌為終點。健康男性的[泌乳素研究](https://pubmed.ncbi.nlm.nih.gov/3031717/)與[生長激素研究](https://pubmed.ncbi.nlm.nih.gov/3031716/)可能共用受試者。合併用藥與 DMI 單用的結果分列如下。

| 拮抗劑 | 泌乳素 | 生長激素 |
| --- | --- | --- |
| phentolamine | 未達顯著 | 降低，p＜0.01 |
| yohimbine | 未達顯著 | 降低，p＜0.05 |
| methysergide | 降低，p＜0.01 | 未達顯著，前處理三天，兩組各 12 人 |
| propranolol | 高於單用 DMI 50 mg，p＜0.01 | 報告刺激增加，25 mg 的 p＜0.05 不外推到 50 mg |
| prazosin | 未達顯著 | 作者描述相近 |

受體機轉是研究假說。各激素差異不能當作同一終點的矛盾，未達顯著也不能證明等效。

- [1671008](https://pubmed.ncbi.nlm.nih.gov/1671008/) 的 p＝0.465 比較自主神經阻斷前後 prazosin 對 phenylephrine 升壓反應的劑量比 5.2 和 5.0。未分離兩種背景藥。
- [705227](https://pubmed.ncbi.nlm.nih.gov/705227/) 加 prazosin 三個月後，15 人血漿與細胞外液容積平均增加 8% 及 5%。[3560617](https://pubmed.ncbi.nlm.nih.gov/3560617/) 先用 prazosin，反應不佳才加 propranolol，42 人是研究總數。
- [21798674](https://pmc.ncbi.nlm.nih.gov/articles/PMC3214692/) 的 methadone 維持治療下加 trazodone 試驗納入 137 人，一個月 121 人完成睡眠多項生理檢查。六個月平均 PSQI 比較 p＝0.10。缺 trazodone 單用組，未證實鹽型，不能判定沒有交互作用。

[原收件](architecture/atc3/u56-intake.json)保留兩條警告及一頁缺錄。2027 年 1 月 2 日經 PubMed Search MCP 0.12.0 [按出版年回查](architecture/atc3/u57-intake.json)。第一段 24/24，第二段明細 31/32，摘要書目模式取得 32 筆。差集只有 [29262060](https://pubmed.ncbi.nlm.nih.gov/29262060/)。[明細重播](architecture/atc3/u57-gap.json)另查排除該 PMID 的第二段與全年份，逐欄相同。該篇保留書目，不能據此推斷研究設計。原頁均維持不完整。需本機保留的明細與書目回應。

```bash
d=docs/architecture/atc3
c=.cache/atc3
uv run python scripts/atc3_page_gap.py "$d/u56-intake.json" u56-tr2 "$d/u57-intake.json" "$d/u57-receipts.json" u57-tra u57-trb u57-barticle u57-fullarticle "$c/u57metadata.json" "$c"
```

[新增七對](architecture/audits/ddi-20270102-u56b.json)，共 1,488 對、[1,433 篇有收件](architecture/atc3/u56b-status.json)。[110 組訊號及 11 項終點](architecture/audits/ddi-20270102-actions-u56b.json)仍未解。[四批合併](architecture/atc3/sweep-114-u56b.json)累計 4,084 次檢索、76,411 筆命中、46,381 個 PMID，保留 229 個版本差異。[閱讀清單](architecture/atc3/reading-changes-u56b.json)新增 21 個方向。[固定分母](architecture/atc3/progress-114-u56b.json)至少三位從凍結基線 10/459 到 320/459（69.72%），本批未變。至少一位 344 席，三位且仿單欄位相符 204 席。距 414 差 94 席。[逐席下一步](architecture/atc3/triage-114-u56b.json)保留缺一、二、三位各 13、11、115 席。

## u58

[21 個新方向](architecture/atc3/reading-changes-u56b.json)按 PMID 合併成[16 篇審查](architecture/atc3/u58-review.json)，保留各方向及後續行動。11 頁既有檢索足以重播預檢。八篇缺摘要，其中四篇先前的來源頁、題名核對及缺文狀態未變，可沿用書目結果。另四篇和關聯紀錄分兩批查 Europe PMC，合計 15 筆、四份 XML 有正文。[批次對帳](architecture/atc3/u58-followup.json)保留九個出版鎖定。

- [23689788](https://pubmed.ncbi.nlm.nih.gov/23689788/) 為評論。[23312808 原試驗](https://pmc.ncbi.nlm.nih.gov/articles/PMC3590447/) 的六個月療程按月交替 prednisolone 和 chlorambucil，不支持同時用藥的比較。
- [41484582](https://pmc.ncbi.nlm.nih.gov/articles/PMC12764637/) 在 101 人中配成 24 對，分用 risdiplam 或 nusinersen，換藥屬追蹤資料缺失的原因之一。[41902985](https://pmc.ncbi.nlm.nih.gov/articles/PMC13032986/) 更正作者姓名欄位，沒有提供新用藥組別。
- [33542523 更正](https://www.nature.com/articles/s41587-021-00841-7) 指出停課是部分家長的做法，不能列為 nusinersen 治療前提。另一次勘誤 26995708 僅核對書目，尚缺正文。11303303、18640497、22630103 的更正須追期刊卷頁。
- [20668444](https://doi.org/10.1038/clpt.2010.107) 的摘要報告 12 人在 noscapine 期間尿中 losartan/E3174 比值上升至 4.9 倍，血中 omeprazole 及其代謝物比值上升至 3.6 倍。glucosamine 分期給藥，warfarin 為可能的解釋，仍須核其他探針原表。[12 份網頁收件](architecture/atc3/u58-access.json)保留出版商、DOI、典藏與未取得原因。9950297 僅見訂閱預覽。

使用本機收件重播下列流程。省略 `--cache` 只產生清單。用獨立的 PubMed Search MCP 0.12.0 環境加上 `--fetch` 才會查缺少的書目及 XML，原始資料只存本機。每批至多 70 篇，識別碼重複、來源雜湊或關聯不符即停止。來源頁改版的舊核對退回重查。書目或正文取得狀態均不計分。

```bash
d=docs/architecture/atc3
c=.cache/atc3
export PYTHONPATH=src
uv run python scripts/atc3_reading_batch.py "$d/sweep-114-u53b.json" "$d/sweep-114-u56b.json" "$d/reading-changes-u56b.json" "$c" --review "$d/u58-review.json"
uv run python scripts/atc3_reading_followup.py "$d/u58-review.json" "$d/u58-preflight.json" "$d/u54-preflight.json" "$d/u54-roles.json" "$d/u55-recovery.json" "$d/u54-links.json" --probes 20668444 --cache "$c"
```

## u59

用 `{"intent":"interaction","query":"neomycin","context":{"partner":"cholestyramine"}}` 或反向查詢可見原表警語。指定 `neomycin (sulfate)` 則仍停在製劑待核，不能認定 AC11518100 的第三位夥伴。

2027 年 1 月 2 日經 PubMed Search MCP 0.12.0 核對四篇缺正文的 XML，Europe PMC 與 PMC 均未取回 PDF。387820 另從 [JCI 出版社公開 PDF](https://content-assets.jci.org/manuscripts/109000/109607/JCI79109607.pdf) 取得九頁原文，核對 [DOI](https://doi.org/10.1172/JCI109607)、題名及卷頁。第 1486 頁研究共 17 人，第 1490 頁表三只涉及 9 人。下表列出糞便類固醇均值及標準誤，單位為 mg/日。

| 時期 | 酸性 | 中性 | 原表總量 | 分量均值加總減原表總量 |
| --- | --- | --- | --- | --- |
| 對照 | 203 ± 20 | 635 ± 68 | 838 ± 83 | 0 |
| cholestyramine | 1,497 ± 170 | 708 ± 103 | 2,205 ± 230 | 0 |
| 加 neomycin | 1,641 ± 261 | 961 ± 96 | 2,583 ± 307 | +19 |

若各欄為同一分母與權重下的算術均值，且都四捨五入至整數，兩項與總量的捨入誤差上限合計 1.5 mg/日。表註記有多次採集。須查各欄權重及勘誤，不能自行修正任一欄或加總標準誤。這項差異不改寫血清膽固醇終點，也不計入文獻版本差異。[7134802](https://pubmed.ncbi.nlm.nih.gov/7134802/) 是否重複收案仍待核。

[人工核讀資料及來源雜湊](architecture/atc3/u59-table.json)與[可重播計算](architecture/atc3/u59-result.json)分存。下列指令僅重算表內差額。原文及逐人資料未入庫。6849740、7397054、10848718 尚待方法段，禁止由藥名補推鹽型。

```bash
uv run python scripts/atc3_table_totals.py docs/architecture/atc3/u59-table.json
```

## u60

[十篇原始試驗](architecture/atc3/u60-plan.json)分別涉及 gemcitabine、midodrine 及 prazosin。台灣清單要求核實鹽酸鹽。本次從凍結圖譜取 DOI 查 [OpenAIRE](architecture/atc3/u60-meta.json)。2027 年 1 月 2 日取得十筆，其中九筆 DOI、PMID 及題名一致。開放取用三筆、關閉五筆、受限及未知各一筆。另記[十次期刊與九次典藏等來源取文](architecture/atc3/u60-access.json)，其中三次為訂閱預覽，三次沒有取回 HTTP 回應，餘十三次未取得文章。

| 研究 | 這次能確認的範圍 | 仍需的證據 |
| --- | --- | --- |
| [19383850](https://doi.org/10.1158/1535-7163.MCT-08-0700) | OpenAIRE 標為開放，出版頁及機構連結未取得原表 | 核對 cisplatin 背景下的 gemcitabine 製劑及各組分母 |
| [17075318](https://doi.org/10.1097/01.cad.0000236303.97467.49) | 典藏回應逾時 | 查原文劑量單位與實際製劑，不補寫摘要單位 |
| [9467537](https://doi.org/10.1210/jcem.83.2.4534) | OpenAIRE 缺 PMID，題名末尾多 1。[Crossref](https://api.crossref.org/works/10.1210/jcem.83.2.4534) 也有尾碼，作者姓氏、ISSN、年、卷期與起始頁相符 | 保留人工核對，查標題註腳與 midodrine 鹽型 |

書目吻合只供追索。未核實試驗藥品，不轉計鹽型，固定分母仍為 320/459。預設離線讀取原回應。另用新目錄加 `--fetch` 可按 DOI 逐筆查缺並重算。工具不會開啟回應內的外部連結。回傳多篇、空頁或凍結批次改變時停止。

```bash
uv run python scripts/atc3_repository_access.py docs/architecture/atc3/u60-plan.json .cache/atc3/u60meta
```

## u61

2027 年 1 月 2 日用 [PubChem PUG REST](https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest) 補查[87 個名稱](architecture/atc3/u61-selection.json)，對應 88 席。包含差一位的 11 個名稱、差兩位的 8 個名稱和零夥伴的 68 個名稱。查詢文字含人工選定的鹽型拼法，不能作為身分映射。

[發現清單](architecture/atc3/u61-terms.json)保留 78 個單一 CID、6 個多重 CID 與 3 個查無 CID 的結果。只從單一 CID 擷取 5 至 22 個英文字母的單詞，扣除 u56b 全部 4,084 個檢索式出現過的字，得到 957 個候選詞。未選取的 50 個名稱仍列在 not_selected。PubChem 收錄的化學別名、品牌、拼寫差異等不保證是同一臨床製劑。

| 檢索批次 | 初選詞數 | 取得有效頁 | 有警告另查 | 缺收件 | 未見於前次檢索的 PMID |
| --- | ---: | ---: | ---: | ---: | ---: |
| [u61](architecture/atc3/u61-query.json) | 78 | 8 | 6 | 3 | [175](architecture/atc3/u61-index.json) |
| [u62](architecture/atc3/u62-query.json) | 126 | 19 | 14 | 1 | [178](architecture/atc3/u62-index.json) |

PubMed Search MCP 僅對明列查無結果的正向 OR 詞項重建查詢，保留其他條件。原警告與重查頁都要保存，缺收件不計零命中。[u62 的七個雙向書目關係](architecture/atc3/u62-links.json)為評論。不得把新索引筆數換算為藥品覆蓋率。

- [35744428](https://pubmed.ncbi.nlm.nih.gov/35744428/) 的 Ye’elimite 是水泥礦物。[3396620](https://pubmed.ncbi.nlm.nih.gov/3396620/) 的 terodiline 也不能套給 bethanechol chloride。
- [3906995](https://pubmed.ncbi.nlm.nih.gov/3906995/) 比較不同治療，不能由題名推定 chlorbutin 與其他三種藥同時給予。[18476419](https://pubmed.ncbi.nlm.nih.gov/18476419/) 有多重介入，未隔離 stanozolol 夥伴。
- [131917](https://pubmed.ncbi.nlm.nih.gov/131917/) 的 tetrabenazine 加 pimozide 起初改善，83 週期間未維持，未取得分組原表。[4564565](https://pubmed.ncbi.nlm.nih.gov/4564565/) 僅有題名與索引，人體與動物須分開，glyphylline 未核實。
- [1015115](https://pubmed.ncbi.nlm.nih.gov/1015115/) 的 42 人接受不同單方和合用療程，須核 cyclodol 鹽型、伴隨藥及次群分母。[9343478](https://pubmed.ncbi.nlm.nih.gov/9343478/) 療程按症狀調整，不可把整組改善歸給其中兩藥。

本機重播使用凍結目錄。新批次另設目錄，將 `--observed` 設成實際取得日期，加入 `--fetch` 查缺。CID 回應混亂、來源變更、其他警告或移除後無剩餘詞項皆停止。下列第二條指令可將標籤換為 u62。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_pubchem_terms.py "$d/u61-selection.json" "$d/triage-114-u56b.json" "$d/sweep-114-u56b.json" .cache/atc3/u61 --observed 2027-01-02
uv run python scripts/atc3_synonym_queries.py audit "$d/u61-terms.json" "$d/u61-intake.json" "$d/u61-receipts.json"
```

## u63b

2027 年 1 月 2 日回查三篇原始研究。用 `{"intent":"interaction","query":"acetylcysteine","context":{"partner":"diphylline"}}` 或對調兩藥。回傳共同反應，不能指定哪一種藥改變另一種藥的血中濃度。

* [40761046](https://pubmed.ncbi.nlm.nih.gov/40761046/) 摘要未寫清對照用藥。[出版社全文](https://pjps.pk/uploads/2025/07/1752905276.pdf) 第 1117–1118 頁說明兩組各 45 名支氣管肺炎兒童，均用靜脈 diphylline，研究組加用霧化 acetylcysteine。隨機選取無法確認隨機分派。第 1120 頁表 2 對照與加用組治癒分別 18 與 28 人（p＝0.035），總有效率 86.67% 與 93.33%（p＝0.292）。表 3 不良反應率 11.11% 與 15.56%（p＝0.535），不能推定安全。查核中國產品 H20046691 前不計入台灣 dyphylline。
* [1486070](https://doi.org/10.1136/bjo.76.12.711) 使用 acyclovir 眼膏並加用 betamethasone 或安慰劑。摘要稱隨機分派 30 人，癒合結果 14/15 與 8/13。出版社回傳網頁，PMC 僅取到無正文 XML。兩人去向、當時 Betnesol 鹽型仍待核。
* [359890](https://pubmed.ncbi.nlm.nih.gov/359890/) 報告 44 名高血壓患者，區分加用與預先使用 Obsidan。藥名依索引及 [6732937](https://pubmed.ncbi.nlm.nih.gov/6732937/) 的 Apressine 與 Obsidan 對照。後者只供核名。血流動力資料不能解決 hydralazine 與 propranolol 的劑型和暴露差異。

[取得紀錄](architecture/atc3/u63-access.json)含 HTTP 拒絕與下一步。PDF 僅供本機查核。重建時把同一版本放在收件目錄上一層的 `review/40761046.pdf`，將[批次](../src/pharmacy_mcp/data/ddi_batches/20270102-u63b.json)中的 `papers["40761046"].publisher_pdf` 帶入該篇 finding，再用 `ddi_update.py pack`。檔案、表格值、對照或來源版本不符就停止。[分母與差異](architecture/audits/ddi-20270102-actions-u63b.json)保留 111 組訊號、11 組終點。新增兩對與三篇研究，現有 1,490 對、1,436 篇。出版狀態仍需追查 15481。

[閱讀差異](architecture/atc3/reading-changes-u63b.json)整合 u61、u62 共 27 組有效收件，累計 4,111 組、76,801 筆、46,734 個 PMID，229 筆版本差異沒有新增。新增 14 個閱讀方向可能包含舊文。[固定分母](architecture/atc3/progress-114-u63b.json)至少一位夥伴維持 344/459，至少三位由凍結時 10/459 增至 320/459，本批持平。產品欄位也吻合的有 204 席。尚差一、二、三位的各有 13、11、115 席。

## u65

2027 年 1 月 2 日從[七頁收件](architecture/atc3/u64-archive.json)重播 14 個新增方向。[判讀表](architecture/atc3/u64-review.json)逐筆保留題名及摘要雜湊、分組、停止理由與下一步。三篇只有題名。[23716800](https://pubmed.ncbi.nlm.nih.gov/23716800/) 的兩款複方分別含 halometasone 與 fusidic acid、betamethasone 與 neomycin sulfate。跨組不能連邊。[27695531](https://pubmed.ncbi.nlm.nih.gov/27695531/) 的 prednisolone 是檢驗內標。

[九組新檢索](architecture/atc3/u65-receipts.json)由 PubMed Search MCP 0.12.0 收到 165 筆，去重成 164 個 PMID。與 4,111 組舊收件交叉核對，重播 117 頁，81 篇已有紀錄。僅為另外 83 篇取得[索引](architecture/atc3/u65-index.json)，[三筆評論關聯](architecture/atc3/u65-links.json)雙向相符。收件待下版合併。固定 459 席仍有 320 席達三位夥伴。

`atc3_index_roles.py --targets` 接受[人工指定的查詢詞組](architecture/atc3/u65-targets.json)。每頁起始的正向標題摘要詞組須逐詞吻合，缺頁、重複或順序改變即停。索引名只用來[排列查核順序](architecture/atc3/u65-roles.json)，不能當成別名或確認成分。42 篇須核索引名稱。餘下也沒有可自動認列的結果。

| 原始研究 | 停止理由與追查 |
| --- | --- |
| [27079589](https://pubmed.ncbi.nlm.nih.gov/27079589/) | 55 名成人，部分合用，27 人接受第二次處置。摘要的 56% 是總體成功比例。查分組、追加處置與原始偏斜程度。 |
| [9100185](https://pubmed.ncbi.nlm.nih.gov/9100185/) | 一位病人兩次麻醉，與 24 人比較。單一病例與泛稱索引不能證實特定產品的交互作用。 |
| [16793901](https://pubmed.ncbi.nlm.nih.gov/16793901/) | isoproterenol 用來匹配皮膚血流。原始刺激為下半身負壓，不能歸因於單一藥物。 |
| [6134603](https://pubmed.ncbi.nlm.nih.gov/6134603/) | 觀察葡萄糖負荷後的內源性免疫反應，未確認外加 somatostatin acetate。 |
| [2519061](https://pubmed.ncbi.nlm.nih.gov/2519061/) | 僅有題名及索引，查原刊的製劑、對照、時序和數值後再議。 |

在本機收件目錄保留 u65-medline.json、u65-comments.json 及原始查詢回應，依序重播。

```bash
d=docs/architecture/atc3
c=.cache/atc3
export PYTHONPATH=src
uv run python scripts/atc3_reading_batch.py "$d/sweep-114-u56b.json" "$d/sweep-114-u63b.json" "$d/reading-changes-u63b.json" "$c" --review "$d/u64-review.json" | diff - "$d/u64-review.json"
uv run python scripts/atc3_index_roles.py "$d"/u65-{receipts,preflight,index}.json "$c/u65-medline.json" "$d/u65-links.json" "$c/u65-comments.json" "$c" --targets "$d/u65-targets.json" | diff - "$d/u65-roles.json"
```

## u66b

2027 年 1 月 2 日回查 [CLL11](https://pubmed.ncbi.nlm.nih.gov/24401022/) 與 [COMPLEMENT 1](https://pubmed.ncbi.nlm.nih.gov/25882396/)。用 `{"intent":"interaction","query":"chlorambucil","context":{"partner":"obinutuzumab"}}` 或交換順序。看 `claims[].studies[]` 的 `measurements` 原刊數字和 `pfs_registry` 登錄數字。各列依序列出加用抗體組與單用 chlorambucil 組的無惡化存活期中位數（月），以及疾病惡化或死亡的風險比。

| 加用抗體 | 原刊中位數與 HR | 登錄中位數與 HR | 登錄分析人數 |
| --- | --- | --- | --- |
| obinutuzumab | 26.7、11.1，0.18 | [31.1、11.1，0.21](https://clinicaltrials.gov/study/NCT01010061) | 238、118 |
| rituximab | 16.3、11.1，0.44 | [16.5、11.1，0.46](https://clinicaltrials.gov/study/NCT01998880) | 233、118 |
| ofatumumab | 22.4、13.1，0.57 | [22.4、13.1，0.57](https://clinicaltrials.gov/study/NCT00748189) | 221、226 |

CLL11 收案 787 人，6 人參加前導安全性觀察，781 人隨機分派。第一階段的 589 人包括兩組加藥者和同一組 118 名對照者。兩份登錄的追蹤中位數分別為 62.5、57.7 個月。[第二階段](https://clinicaltrials.gov/study/NCT02053610)分析含前兩組加藥者和新增 192 人，共 663 人，比較兩種含 chlorambucil 的方案。沒有兩種抗體一起給藥的證據。第二階段不能與第一階段相加。COMPLEMENT 1 由獨立委員會評估，原刊及登錄分列 p＜0.0001 和 p＜0.001，兩者都是上界。

這三項加藥分析不能證實藥動交互作用、協同或合用安全。查 rituximab 時仍可讀不同疾病與分組的 IELSG-19，勿合併。兩個新藥對只回傳 `add_on_only`。chlorambucil 仍計 fludarabine、rituximab 兩位直接夥伴。

[來源版本](architecture/atc3/u66-trials.json)固定 ClinicalTrials.gov 四個 API 回應。將原始 JSON 放入本機收件目錄的 `review/u66-NCT編號.json`，例如 `review/u66-NCT01010061.json`。重播時核對版本、分組、隨機人數、分析人數、追蹤時間、信賴區間和共用對照。若內容更新，保留原收件並另建差異。

```bash
d=docs/architecture/atc3
c=.cache/atc3
PYTHONPATH=src uv run python scripts/atc3_shared_controls.py "$c/review" "$d/u66-trials.json" | diff - "$d/u66-controls.json"
```

[其他查核](architecture/atc3/u66-access.json)分開記載無命中、HTTP 拒絕、限流和只有書目等狀態。2519061 刊於增刊，未見相符 DOI。27079589 原文依初始嚴重程度調整治療，55 人的成功比例不能套用到合用子集。9360530 尚未核實第二方案是否逐人接受激發。24499312 缺鹽型。均不新增直接夥伴。

[圖譜差異](architecture/audits/ddi-20270102-u66b.json)新增兩對、兩篇，累計 1,492 對、1,438 篇。[固定分母](architecture/atc3/progress-114-u66b.json)至少一位為 344/459，至少三位 320/459，另有 10/10 高風險補充名稱達三位。產品欄位吻合且有三位夥伴的仍為 204 席。[閱讀差異](architecture/atc3/reading-changes-u66b.json)納入 u65 九組收件，累計 4,120 組、76,966 筆、46,817 個 PMID，229 個版本差異，1,816 項既有閱讀方向未變。

## u67

2027 年 1 月 2 日在[八頁舊收件](architecture/atc3/u67-archive.json)選十篇回查。39 次新嘗試，加兩份 u58 已核雜湊的回應，見[逐筆網址、狀態及版本](architecture/atc3/u67-public.json)。[可重播結果](architecture/atc3/u67-findings.json)以 PMID 分組。六篇書目吻合，兩篇待複核，另兩篇沒有取得唯一相符的 Crossref 紀錄。

- [378580](https://doi.org/10.1159/000119837) 的 PubMed ISSN 為 [0302-2803](https://portal.issn.org/resource/ISSN/0302-2803)，Crossref 則列 [1016-2291](https://portal.issn.org/resource/ISSN/1016-2291) 及 [1423-0305](https://portal.issn.org/resource/ISSN/1423-0305)。ISSN Portal 分列 Child's Brain 和 Pediatric Neurosurgery。需原刊確認實際用藥與分析分母，不能從藥物類別指定 phenytoin。
- [1843801](https://doi.org/10.1192/bjp.159.5.709) 的 PDF 連結回到摘要頁，雖回傳 HTTP 200，仍分類為 `not_pdf`。需原始分組結果與治療前嚴重程度。
- [30182671](https://pubmed.ncbi.nlm.nih.gov/30182671/) 的題名、第一作者、ISSN、卷及起頁符合[候選 DOI](https://doi.org/10.5005/ijcdas-58-2-103)。OpenAIRE 同列兩個識別碼，但 PubMed 為 2016 年，Crossref 紙本、線上均列 2022 年。該次 Crossref 結果有九筆第 58 卷，皆列 2022 年。保留年份差異，待查 103–105 頁原刊與製劑。23972320、17165277 也缺足以確立鹽型的原始資料。
- 19242403 需 trazodone 製劑資訊，7974947 仍缺單方對照。20668444 沿用兩份書目，須取原表才能判讀其他探針。29798120 的 Crossref 回傳 404，先核 cetirizine 與 levocetirizine 的題名及方法差異。4670729 請依原卷頁核共同給藥，不採近似題名。

41 筆中有 19 筆書目、4 筆目錄、2 個待讀網頁、1 個 PDF 連結實為其他格式、11 個 HTTP 錯誤、4 次未取得 HTTP 回應。未取得可核讀 PDF。檔頭與結尾相符時也僅列待查，仍須核實內文。以本機保留的收件重播，原檔或頁面雜湊異動即停。

```bash
d=docs/architecture/atc3
PYTHONPATH=src uv run python scripts/atc3_public_retrieval.py .cache/atc3 "$d/u67-preflight.json" "$d/u67-public.json" | diff - "$d/u67-findings.json"
```

## u68

2027 年 1 月 2 日把[44 組待核藥名](architecture/atc3/u68-watch.json)套用到 u66b 凍結的 4,120 組搜尋。這份詞表供檢索稽核使用，沒有官方易混淆藥名清單的涵蓋保證。每筆先核收件雜湊與 PMID 順序，再就同一文字版本的題名、摘要與有明確標記的方法段比對完整詞。對另外指定的 PMC 原文核對 PMID、PMCID、正文方法段和表格註腳。沒有把不同版本的欄位拼成一篇，也未將同篇出現的兩個藥名直接當作併用。

[重播結果](architecture/atc3/u68-names.json)覆蓋 76,966 筆收件、46,817 個 PMID。八篇觸發人工閱讀，見[逐篇理由及下一步](architecture/atc3/u68-review.json)。其中三篇保留用藥身分未解。即使省略 `--preflight`，`ddi_update.py pack` 仍會拒收這三篇的 finding。文獻可繼續作為追查線索，待核實後另存新版判讀及原始來源。這三篇尚未進入圖譜，與已建邊的 111 組未解訊號分開統計。

| PMID | 需核對的差異 |
| --- | --- |
| [36926434](https://pmc.ncbi.nlm.nih.gov/articles/PMC10012019/) | 題名、正文方法第五段寫 epinephrine，摘要、表一和表二 E 組註腳寫 ephedrine。查原試驗登錄、分組紀錄或勘誤。 |
| [29798120](https://pubmed.ncbi.nlm.nih.gov/29798120/) | 題名及目的寫 cetirizine，方法寫 levocetirizine。須核原製劑。 |
| [2021542](https://pubmed.ncbi.nlm.nih.gov/2021542/) | MOPP 題名寫 prednisolone，摘要寫 prednisone。先核方案與實際用藥。 |

其餘五篇分別出現既往治療、換算單位、研究背景、交替療程或未來試驗建議。保留其他收錄門檻，不自動核可。單篇衝突與 229 個跨版本差異分開追蹤。固定三夥伴涵蓋率維持 320/459。

```bash
d=docs/architecture/atc3
PYTHONPATH=src uv run python scripts/atc3_section_names.py .cache/atc3 "$d/sweep-114-u66b.json" "$d/u66b-status.json" "$d/u68-watch.json" "$d/u68-xml.json" | diff - "$d/u68-names.json"
```

## u69

2027 年 1 月 2 日從 [u66b 缺口清單](architecture/atc3/triage-114-u66b.json)選取僅差一位的 13 席。進度差異檔只列有變動的席次，直接從差異檔篩選會遺漏 R05D-2 noscapine。沿用 4,120 組查詢的 76,966 筆回應與 46,817 個 PMID，逐版找題名或摘要明列的登錄編號，補充既有美國及歐盟索引。收錄範圍限程式中列出的格式及搜尋詞，無法代表所有地區或同義詞。

[37 個編號與 40 篇報告](architecture/atc3/u69-mentions.json)涵蓋九席。35 個是格式相符的候選。另保留 ANZCTRN12617001603303 原字串及荷蘭計畫號 NL72562.041.20 待核。後者對應 37095427、40028690，需先確認樣本重疊。ISRCTN78533119、ISRCTN21853394 也各有兩篇，分開保留研究方案和結果。Benzonatate、dantrolene、neomycin sulfate、stanozolol 未命中，應續查原文用藥表。

[逐篇判讀、下一步及 48 份公開回應雜湊](architecture/atc3/u69-review.json)包含 13 個 ISRCTN 網頁與 13 個 DOI 轉址回應，均為 404 並顯示服務暫停。改查 Crossref 後，13 個 DOI 皆與預期編號相符，無法從書目確定實際給藥。另核德國登錄及八次公開查詢。以下案例說明何時停止。

- [DRKS00017760](https://drks.de/search/en/trial/DRKS00017760) 連到 [2019-002012-12](https://www.clinicaltrialsregister.eu/ctr-search/trial/2019-002012-12/DE)。計畫 96 人、實收 48 人，與[原刊](https://pubmed.ncbi.nlm.nih.gov/38809387/)人數一致。兩款 5 mg/mL 懸液各給 50 mg，洗脫 6 至 14 日。試驗與對照製劑的 Cmax 比值 0.784、AUC 比值 0.827，原刊 94.12% 信賴區間分別為 0.662–0.929 和 0.762–0.925。不可用製劑或基因型差異補入 noscapine 的第三位夥伴。
- [CREAM](https://pubmed.ncbi.nlm.nih.gov/26938214/) 有效口服與有效外用抗生素分屬不同組，各搭配另一劑型的安慰劑。[36452711](https://pubmed.ncbi.nlm.nih.gov/36452711/) 比較單藥與兩藥合併，沒有合併組各成分的單藥對照。

本批未增加直接夥伴。固定 320/459，距 414 席仍差 94。以下命令需保留原始本機快取。缺頁、雜湊不合或快照混用時停止。

```bash
d=docs/architecture/atc3
PYTHONPATH=src uv run python scripts/atc3_trial_mentions.py .cache/atc3 "$d/sweep-114-u66b.json" "$d/u66b-status.json" "$d/triage-114-u66b.json" | diff - "$d/u69-mentions.json"
```

## u70

2027 年 1 月 2 日從缺三位夥伴的藥名出發，用 PubMed Search MCP 的 Europe PMC 來源查[13 組方法段](architecture/atc3/u70-methods.json)。1,231 筆合併為 1,222 個 PMID，309 篇已有收件，913 篇新線索。[試驗類型篩選](architecture/atc3/u70-trials.json)選出 36 篇，含兩篇方案。另人工選五篇追查製劑與實際分組。[三頁新收件](architecture/atc3/u70-receipts.json)共 41 篇，經[預檢](architecture/atc3/u70-preflight.json)及 [PMCID 對帳](architecture/atc3/u70-checked.json)後取七篇 PMC 全文。[閱讀清單](architecture/atc3/u70-reading.json)保留 34 篇待讀摘要，方法段其餘 872 篇尚未轉取。搜尋詞、試驗索引或同篇共現均不計分。

[七篇位置與下一步](architecture/atc3/u70-sources.json)以正文段落及表列雜湊重播。重點如下。

- [八組試驗](https://pmc.ncbi.nlm.nih.gov/articles/PMC5215753/)表四可核回分派 2,308 人、估計排除或缺失 709 人及分析 1,599 人。[逐組結果](architecture/atc3/u70-factorial.json)保留摘要與表四的兩處拼字差異。摘要第 3 個有效療程寫 dicylomine/pyridoxine，另列 dicyclomine/pyridoxine，表四另有 dicyclomine/doxylamine。方法第 11 段對 pyridoxine 並列兩種鹽。原報作者亦指出資料品質疑慮，表四是各組對安慰劑，不能從比例差斷言交互作用。pack 攔截此 PMID，連同 u68 共四篇待核實用藥身分。
- [22577544](https://pubmed.ncbi.nlm.nih.gov/22577544/) 的兩組均使用 dicyclomine。[37800559](https://pubmed.ncbi.nlm.nih.gov/37800559/) 和 [43144193](https://pubmed.ncbi.nlm.nih.gov/43144193/) 的 betamethasone 是複方，無法分離磷酸鹽的作用。[35201475](https://pubmed.ncbi.nlm.nih.gov/35201475/) 的 32 個治療期不能視為 32 人。
- [37895453](https://pubmed.ncbi.nlm.nih.gov/37895453/) 僅部分人接受 methylergometrine maleate，表二序列激發分母待查。[39047141](https://pubmed.ncbi.nlm.nih.gov/39047141/) 兩次檢查均用 Thyrogen，無獨立刺激對照。

固定 320/459。重播須用此批從 PubMed Search MCP 取得的 PMC XML，存放在專屬子目錄，避免混用匯出版次。

```bash
d=docs/architecture/atc3
c=.cache/atc3
PYTHONPATH=src uv run python scripts/atc3_method_leads.py "$c" "$d/sweep-114-u66b.json" "$c"/u70epmc-*.json | diff - "$d/u70-methods.json"
PYTHONPATH=src uv run python scripts/atc3_factorial.py "$c" "$d" | diff - "$d/u70-factorial.json"
```

## u71b

2027 年 1 月 2 日。開發資料 2027.1.2.31。[新舊差異](architecture/audits/ddi-20270102-u71b.json)保留 1,485 組舊文獻連結，新增 3 對及 5 篇原始研究，共 1,495 對、1,443 篇。所有圖譜 PMID 均有[收件](architecture/atc3/u71b-status.json)，15481 保留警示。[待查清單](architecture/audits/ddi-20270102-actions-u71b.json)包括 113 組訊號和 11 項終點。

| 固定 459 席 | u66b | u71b |
| --- | ---: | ---: |
| 零位夥伴 | 115 | 114 |
| 一位 | 11 | 12 |
| 兩位 | 13 | 13 |
| 三位以上 | 320 | 320 |

[進度](architecture/atc3/progress-114-u71b.json)中至少一位由 344 升至 345。三位門檻為 69.72%，距 414 席仍差 94。即使補完一位和兩位的 25 席，仍需至少 69 個零夥伴席次達標。逐席見[缺口](architecture/atc3/triage-114-u71b.json)。

### G02A-2 異名與救援分母

[物質核對](architecture/atc3/u72-salt.json)與[收件雜湊](architecture/atc3/u72-access.json)保留 NCATS GSRS 第 24 版、PubChem 和 TFDA 代表品。AC21893209 的登記成分 methylergonovine maleate 和研究的 methylergometrine maleate 同列 [UNII IR84JPZ1RK](https://gsrs.ncats.nih.gov/api/v1/substances(d84891fd-fa2b-4759-a0b2-7c923636299e)/names)，兩種名稱各自查得 [CID 5281072](https://pubchem.ncbi.nlm.nih.gov/compound/5281072) 及同一立體結構鍵。排除游離分子 8226 及 ergonovine maleate 6437065。僅限兩篇指定研究，在單一藥對雙向查詢中使用。既有直接藥對優先，若研究增加、雜湊變動或發現衝突則停止映射。這項核對不證明產品、強度、途徑或臨床可替代性。

```json
{"intent":"interaction","query":"methylergonovine maleate","context":{"partner":"estradiol 17beta"}}
```

- [16412806](https://pubmed.ncbi.nlm.nih.gov/16412806/) 的 16 人冠脈激發試驗，最大刺激時直徑和面積反應有差異，較低刺激未見顯著差異。只計此夥伴。換成 `nitroglycerin` 可見 [107881](https://pubmed.ncbi.nlm.nih.gov/107881/) 的救援觀察，誘發者 16 人不能當救援分母，故保留在 held。另查 `oxytocin` 仍有原始衝突。
- 改查 `tiapamil`、`nifedipine`、`molsidomine` 或 `diltiazem` 只給未核實鹽型的線索。用 `methylergometrine` 與 `tiapamil` 可看[11 人交叉試驗](https://pubmed.ncbi.nlm.nih.gov/3885699/)，陽性分別為 tiapamil 後 3 人與安慰劑後 10 人，安慰劑期有一人因心室二聯律接受救援，原作者歸為陰性。未見完整配對統計，不能據此推定安全。

### 次序和分母

- 查 `acetylcholine` 與 `ergonovine`。[10952150](https://pubmed.ncbi.nlm.nih.gov/10952150/) 的靜息心絞痛患者有 12 人前兩次陰性，其中 11 人追加後陽性。[25974266](https://pubmed.ncbi.nlm.nih.gov/25974266/) 在 240 人次群寫 48 人及 10.4%，48/240 是 20%，48/461 約 10.4%。保留原值和分母疑義。[38396350](https://pubmed.ncbi.nlm.nih.gov/38396350/) 追加藥不同，3 人心因性休克。勿合併人數或推論協同。
- 查 `digoxin` 與 `sodium iodide i-123`。[39047141](https://pmc.ncbi.nlm.nih.gov/articles/PMC11378125/) 與 [NCT05507775](https://clinicaltrials.gov/study/NCT05507775) 計畫 10 人、實收 8 人、可評估 7 人，三週後 0 人恢復具臨床意義的攝取。原文第 6 段與登錄的首日給藥次數不同。刺激日序、第 6 與 15 段濃度單位亦待核。不得用作給藥依據。

[五組檢索](architecture/atc3/u71-receipts.json)去重 50 篇，相對 u66b 有 20 篇重複。與 u70 合計實增 69 篇。[其他查核與檢索警示](architecture/atc3/u71-access.json)保留 10848718 未得原文及原查詢的一個未命中詞。[重播](architecture/atc3/sweep-114-u71b.json)共 4,128 組、77,058 筆、46,886 個 PMID、229 個跨版本差異。重跑 u68 跨段落檢測，八篇記錄均未變。[四項新增閱讀線索](architecture/atc3/reading-changes-u71b.json)中 28052111 仍攔截，39047141 的 thyroid 是疾病用語，[32729888](https://pubmed.ncbi.nlm.nih.gov/32729888/) 第五臂先 ranibizumab 再換 faricimab，[32729897](https://pubmed.ncbi.nlm.nih.gov/32729897/) 為分臂比較。均不計為題名藥對的共同暴露。

```bash
d=docs/architecture/atc3
c=.cache/atc3
uv run python scripts/atc3_salt_identity.py "$c" | diff - "$d/u72-salt.json"
PYTHONPATH=src uv run python scripts/atc3_preflight.py "$c" "$d/sweep-114-u66b.json" "$d/u66b-status.json" "$d/u71-receipts.json" | diff - "$d/u71-preflight.json"
```

## u73

2027 年 1 月 2 日補讀 u70 的 34 篇待查摘要，另從 PubMed Search MCP 取得八篇 PMC 原文。原收件與原閱讀清單不動。[最新判讀](architecture/atc3/u73-screen.json)共 41 篇，15 篇核至全文，26 篇僅做摘要初篩。依[分組理由](architecture/atc3/u73-plan.json)保留下一步，未涵蓋其餘 872 篇方法段候選。

[跨表核對](architecture/atc3/u73-margins.json)只檢查表格首列明列 n 或 N 的同名欄位。不同分母需依研究設計解釋，不自動判成錯誤，也不更正來源。

| 來源 | 可核回的資料 | 停止條件 |
| --- | --- | --- |
| [43144193](https://pmc.ncbi.nlm.nih.gov/articles/PMC13840170/) | 表一三組各 35 人。正文第 26 段說明依方案排除 3、3、2 人，表三分別 32、32、33 人。 | 分派與分析集分列，不改算單酯效果。 |
| [32062671](https://pmc.ncbi.nlm.nih.gov/articles/PMC7043334/) | 摘要 41 和 55，方法第六段各 48，表一及二各 55，表三 41 和 55。表四依線別 26 和 29。 | 表四 ORR、DCR 的 P 值依次為 0.001、0.119，正文第 16 段順序相反。先核原始分組、治療線別與欄位，不抽取為 calcium leucovorin 的獨立效應。 |
| [33152450](https://pmc.ncbi.nlm.nih.gov/articles/PMC7605811/) | 表二對照組 18 人中，hydroxychloroquine 5 人、Arbidol 15 人。若均為同一批人的不重複計數，交集最少 max(0, 5 + 15 − 18) = 2 人，最多 min(5, 15) = 5 人。 | 只限制同一群體內曾用過兩者的人數。未取得給藥時間與配對結果，不推定同時使用或交互作用。 |

另查 [41499296](https://pmc.ncbi.nlm.nih.gov/articles/PMC13396419/) 第七段把 tetrabenazine 列在排除條件。[37851092](https://pmc.ncbi.nlm.nih.gov/articles/PMC10756887/) 第八段的 phenazopyridine hydrochloride 在對照臂。[30350178](https://pmc.ncbi.nlm.nih.gov/articles/PMC6267664/) 第 38 段以歷史隊列比較藥動資料，表一的止瀉處置不代表實際用藥。均未增加計分夥伴。沿用 u71b 的固定 320/459 席。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_arm_margins.py .cache/atc3/u70 "$d" | diff - "$d/u73-margins.json"
```

## u74

2027 年 1 月 2 日沿用 u70 的 13 個方法段查詢。原有 913 個新 PMID 扣除先前核對的 41 個，[剩餘 872 篇](architecture/atc3/u74-selection.json)以 PubMed Search MCP 每批最多 100 筆收件，8 批各 100 筆及最後 72 筆。若用原本的 20 筆上限需 44 批。這是分頁數比較，沒有量測網路耗時。

[閱讀索引](architecture/atc3/u74-priority.json)在每篇所屬查詢內找 METHODS 字串，標題優先，紀錄首次命中的欄位與從零起算的半開區間。待讀 862 篇中 91 篇有位置，771 篇仍須核對方法、別名與藥物角色。不得因藥名出現就視為合用，或因未命中就排除。此步不變更 320/459。

[十篇原文定位](architecture/atc3/u74-sources.json)含表格、段落及雜湊。PMID 23533796 的表一以 ≥120 分組，正文寫 above。第 1 天 34/37 對 4/8 的 OR 11.3 是血糖門檻，並非酮酸中毒發生率。PMID 35962336 的肺水腫 HR 恰巧也是 11.3，但暴露是安胎藥類別與 betamethasone，無法歸到單一成分。

[3885699 六項追查](architecture/atc3/u74-3885699.json)中 Crossref 及 OpenAIRE 只有書目可核，HAL 該 DOI 無命中，另三條路徑未建立連線。待合法館藏確認 maleate，不從書目推回鹽型。

以保留收件的工作區重播，舊快照維持不變。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_trial_priority.py .cache/atc3 "$d"/{sweep-114-u71b,u71b-status,u74-receipts,u74-methods,u74-notes}.json --prefix u74-method --batch-size 100 --all-novel --check-registrations --index-names | diff - "$d/u74-priority.json"
```

## u75b

2027 年 1 月 2 日以 [u71b](architecture/atc3/progress-114-u71b.json) 為前一版，[u75b](architecture/atc3/progress-114-u75b.json) 固定 459 席。G02C-1 的 AB37196100 從零增至一個直接夥伴。至少一位由 345 增至 346 席，至少三位仍為 320 席（69.72%），其中 204 席同時符合指定欄位。距 414 尚差 94 席。[待查清單](architecture/atc3/triage-114-u75b.json)有 13 席差一位、13 席差兩位、113 席差三位。

[三次定向檢索](architecture/atc3/u75-receipts.json)回傳 154 筆共 129 個 PMID。[預檢](architecture/atc3/u75-preflight.json)保留 27609401 的版本衝突，另五篇缺摘要。連同 u74，[新一輪差異](architecture/atc3/reading-changes-u75b.json)新增四個閱讀方向，既有 1,820 個不變。[出版狀態](architecture/atc3/u75b-status.json)核到全部 1,452 個圖譜 PMID，15481 題名警示仍在。[圖譜差異](architecture/audits/ddi-20270102-u75b.json)增加六對與九篇，合計 1,501 對，114 組訊號與 11 個終點待核。

用 `await PharmacyHarness().query("ritodrine hcl", intent="interaction", context={"partner":"magnesium sulfate"})` 或反查。依序換下列夥伴即可重播。研究中的觀察不可直接移用到台灣產品，未見差異也不能推定安全。

| 查詢與原始研究 | 可回答的問題 | 停止條件 |
| --- | --- | --- |
| magnesium sulfate [3541613](https://pubmed.ncbi.nlm.nih.gov/3541613/)、[2222631](https://pubmed.ncbi.nlm.nih.gov/2222631/) | 前者盲性隨機比較加鎂與安慰劑，母體代謝變化相似。後者 95 人中 61 人曾停用，41 人恢復 | 只計前者。後者沒有單藥對照。另查未指明鹽型的 ritodrine，[32385354](https://pubmed.ncbi.nlm.nih.gov/32385354/) 高血鉀與低血糖分母各 3,732、4,501，不能與母體終點合併 |
| betamethasone [23533796](https://pmc.ncbi.nlm.nih.gov/articles/PMC3603405/)、[26510662](https://pubmed.ncbi.nlm.nih.gov/26510662/)、[7095243](https://pubmed.ncbi.nlm.nih.gov/7095243/) | 無糖尿病者血糖門檻、妊娠糖尿病者胰島素需求及高血壓危象個案分列 | [原表與正文](architecture/atc3/u74-sources.json)門檻不一致。沒有可算酮酸中毒率的分母，不換算個人劑量 |
| verapamil [18679011](https://pubmed.ncbi.nlm.nih.gov/18679011/) | 三種方案共 23 人，報告其中一組臍血微核頻率 | 無單藥組。另篇 [6119263](https://pubmed.ncbi.nlm.nih.gov/6119263/) 描述心血管反應，尚需原文核對分組與人數 |
| indomethacin [400862](https://pubmed.ncbi.nlm.nih.gov/400862/)、hydrocortisone [6846409](https://pubmed.ncbi.nlm.nih.gov/6846409/) | HCl 查詢只給待核線索，改以 ritodrine 查隨機試驗或乳酸觀察 | 分別追方法段鹽型與實際天數、各臂人數與組間差。組內顯著性不同不等同組間有差 |
| potassium chloride [6731517](https://pubmed.ncbi.nlm.nih.gov/6731517/) | 犬隻研究 | 不納入人體配對 |

[未解問題](architecture/audits/ddi-20270102-actions-u75b.json)包含血糖、基線與其他安胎藥的分層。模擬無法補回漏列的分母或鹽型，未用推算代替原文。

## u76

2027 年 1 月 2 日以 [u74 索引](architecture/atc3/u74-priority.json)命中的 91 篇做首個[追加批次](architecture/atc3/u76-plan.json)。[結果](architecture/atc3/u76-priority.json)含 10 篇原文及 81 篇初篩。加上原先 10 篇全文，872 篇中 101 篇有判讀，771 篇保留。批次不改圖譜或計分。

| 原始研究 | 判讀 |
| --- | --- |
| [39250120](https://pmc.ncbi.nlm.nih.gov/articles/PMC11385661/) | 第 5、9 段，54 人各一眼由 aflibercept 換成 faricimab |
| [41010841](https://pmc.ncbi.nlm.nih.gov/articles/PMC12470574/)、[41081892](https://pmc.ncbi.nlm.nih.gov/articles/PMC12906574/)、[42005909](https://pmc.ncbi.nlm.nih.gov/articles/PMC13084404/) | 分別看第 6、6、10 段。每一研究分用兩種藥。[四個新增閱讀方向](architecture/atc3/reading-changes-u75b.json)均未建立合用對照 |
| [27247780](https://pmc.ncbi.nlm.nih.gov/articles/PMC4884440/) | 表五 acetaminophen 使用為 14/41 對 22/41，p=0.07。第 12 段允許依疼痛自行救援。隨機的是 bromelain 與安慰劑，不能證實兩藥交互作用或等效 |
| [39767869](https://pmc.ncbi.nlm.nih.gov/articles/PMC11675012/) | 第九段確認 fluticasone 與高張鹽水背景。回溯加用 bromelain，無單藥組，不能從討論中的協同假設直接建立藥對 |

追加批次綁定原收件雜湊，逐一核對是否未讀、是否重複分派、全文身分、段落與表格。原始分組維持不變，續讀請用 `remaining_pmids`。在同一指令後追加另一個 `--screen-plan`，保留先前批次順序。來源版本變更需另開新收件。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_trial_priority.py .cache/atc3 "$d"/{sweep-114-u71b,u71b-status,u74-receipts,u74-methods,u74-notes}.json --prefix u74-method --batch-size 100 --all-novel --check-registrations --index-names --screen-plan "$d/u76-plan.json" | diff - "$d/u76-priority.json"
```

## u77

2027 年 1 月 2 日在 u76 未讀清單中核完 27 篇有分組字樣及 31 篇有暴露字樣的候選。[本批](architecture/atc3/u77-plan.json) 25 篇核到原文、33 篇初篩。872 篇累計 45 篇全文、114 篇初篩、713 篇未讀。這些是候選處理數，未新增直接夥伴。[目前圖譜](architecture/atc3/progress-114-u75b.json)的 imatinib mesylate、tamsulosin HCl、oxytocin 仍分別有 3、3、4 位直接夥伴，另有 2、0、4 位待釐清，不納入直接計數。

| 來源 | 可確認內容與缺口 |
| --- | --- |
| [33134417](https://pmc.ncbi.nlm.nih.gov/articles/PMC7543602/) | 第 9 段為 hydroxychloroquine sulfate 與 calcium citrate 安慰劑。第 33 段 QTc 平均變化為 16 與 2.1 ms。表三 azithromycin 13/67 與 17/61、ceftriaxone 19/67 與 12/61 是使用人數。未報各合用子組的 QTc，不能推算加藥效應 |
| [23372432](https://pmc.ncbi.nlm.nih.gov/articles/PMC3558714/)、[24204905](https://pmc.ncbi.nlm.nih.gov/articles/PMC3810263/)、[41464622](https://pmc.ncbi.nlm.nih.gov/articles/PMC12733685/) | Methergin 冠脈激發前後的 nitroglycerin 有參照及終止試驗角色，待查鹽型、實際逆轉人數及世代重疊 |
| [30128946](https://pmc.ncbi.nlm.nih.gov/articles/PMC6102162/)、[40375814](https://pmc.ncbi.nlm.nih.gov/articles/PMC12082268/) | 枕神經阻斷確實合用 betamethasone sodium phosphate 與 xylocaine。缺成分單用對照，不能分離各自貢獻 |
| [29090085](https://pmc.ncbi.nlm.nih.gov/articles/PMC5638173/)、[34982784](https://pmc.ncbi.nlm.nih.gov/articles/PMC8726487/) | 前者表一為不同藥物分數，後者第 13 段為分裝檢體加藥。均無法證明病人合用 |

[未讀頁](architecture/atc3/u77-priority.json)的 `pending_pages` 沿用 u74-reading 頁次（從 1 起算），只保留未處理的 PMID 與 PMCID。48 頁不可重新連號，否則無法回查原分頁。已有處置的記錄從待讀清單移除，保留原分組。相同 PMID 若在不同頁重複分派、原查詢不相符或有暫停原因，需先釐清。工具不會自行下載或依檢索詞判定交互作用。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_trial_priority.py .cache/atc3 "$d"/{sweep-114-u71b,u71b-status,u74-receipts,u74-methods,u74-notes}.json --prefix u74-method --batch-size 100 --all-novel --check-registrations --index-names --emit-pending-pages --screen-plan "$d/u76-plan.json" --screen-plan "$d/u77-plan.json" | diff - "$d/u77-priority.json"
```

## u78

2027 年 1 月 2 日再查優先成分 oxytocin。[33487681 全文](https://pmc.ncbi.nlm.nih.gov/articles/PMC7815013/)為 90 人剖腹產試驗，隨機分派的是 oxytocin 的三種劑量，每組 30 人。[結構化結果](architecture/atc3/u78-oxytocin.json)保留以下差異。

| 指標 | A | B | C |
| --- | ---: | ---: | ---: |
| 兩分鐘時子宮張力足夠人數 | 20 | 25 | 30 |
| 表一失血量平均值 mL | 1030.9 | 770.6 | 608.6 |
| 正文第七段失血量平均值 mL | 1030.9 | 770.1 | 608.6 |
| 表二噁心人數 | 4 | 6 | 5 |

正文合計 15 人噁心，摘要卻稱第三組未見副作用。B 組平均失血量及 C 組副作用均需查核。研究允許張力不足時用 Methergine 救援，正文給出 P=0.002，不能以張力足夠人數的補數填入救援人數。未合併到其他 oxytocin 研究，未推定安全。

[本批讀 25 篇全文](architecture/atc3/u78-plan.json)，[累計](architecture/atc3/u78-priority.json)在原 872 篇中核 70 篇全文、114 篇初篩、688 篇待讀。包括用藥排除條件、固定複方或其他試驗回顧，均不因名稱命中計分。以 u77 指令在管線前加 `--screen-plan "$d/u78-plan.json"` 並比對 `u78-priority.json`。

## u79

2027 年 1 月 2 日對 [u75b](architecture/atc3/triage-114-u75b.json) 僅差一位的 13 席，以 [13 個詞](architecture/atc3/u79-selection.json)查 ClinicalTrials.gov 介入項目與已公布結果。`posted` 模式不要求已列出結果論文。舊 `references` 模式仍以引用類型檢索。不同模式的結果不能直接相減。

[478 個登錄號](architecture/atc3/u79-scan.json)中 305 個沒有標為 RESULT 或 DERIVED 的 PMID，不能解讀成未發表。介入名稱或別名有字面命中的 258 個當中，106 個有此類 PMID，152 個沒有。另 220 個只被登錄搜尋擴展命中，保留為待查。重跑時以 `--previous` 比較同模式快照，`trial_delta` 追蹤登錄號、搜尋欄位與版本變動。結果表的細項仍須另取該版原始登錄。

[191 篇明列名稱的關聯論文](architecture/atc3/u79-queue.json)與 u75b 比對，已有摘要 99 篇、僅書目 1 篇、餘 91 篇以 PubMed Search MCP 一批收回。另以五次定向搜尋收 32 篇。[預檢](architecture/atc3/u79-preflight.json)共 123 個 PMID，7 篇在舊庫出現。語法未通過及警示頁與有效收件分開，不以空頁證明無研究。維持 320/459。

[九個登錄與來源雜湊](architecture/atc3/u79-review.json)含下列停止條件。

- [NCT05071612](https://clinicaltrials.gov/study/NCT05071612) 用 AD504 代碼，在簡略頁未直接命中 trazodone。[PMID 37812772](https://pmc.ncbi.nlm.nih.gov/articles/PMC10765395/) 正文第六段另述 AD504 將單獨報告，不能從 AD109 推算其療效。
- [NCT01638429](https://clinicaltrials.gov/study/NCT01638429) 收案欄 11、首期開始 12。[NCT02458469](https://clinicaltrials.gov/study/NCT02458469) 分別 15、11。要核對篩選及退出時間，不能直接視為資料錯誤。
- [33040841 出版頁](https://doi.org/10.5414/CP203845)可讀摘要，未見試驗鹽型。另一條出版社路徑回傳 404，不能以其他 gabapentin 試驗替代。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_intervention_scan.py "$d/triage-114-u75b.json" "$d/u79-selection.json" --cache .cache/atc3 | diff - "$d/u79-scan.json"
uv run python scripts/atc3_intervention_queue.py "$d/u79-scan.json" "$d/sweep-114-u75b.json" .cache/atc3 u79r --size 100 | diff - "$d/u79-queue.json"
```

## u80

2027 年 1 月 2 日把 [u79 的登錄與計畫書](architecture/atc3/u79-review.json)整理成[可查詢的分組觀察值](../src/pharmacy_mcp/data/ddi_posted.json)。在共用查詢使用 `intent="interaction"`，以表中左欄作為 query，右欄放在 `context.partner`，兩者可對調。只在第一頁 `provider_results["ddi-evidence"].posted_result` 提供。未指定另藥、經別名轉換或使用 compare 時均不展開。

|query|partner|可核實的觀察與停止條件|
|---|---|---|
|atomoxetine hydrochloride|trazodone hydrochloride|[NCT05071612](https://clinicaltrials.gov/study/NCT05071612) 的 AD504 合併組 76 人已含兩組各 38 人。與安慰劑的 AHI4 差 −7.68 次/小時，單方另對安慰劑 −5.19。兩個模型的安慰劑估計各為 −0.33、−0.21。不能相減。PMID 37812772 明載另報，須追直接比較。|
|erlotinib|fusidic acid|[NCT00718315](https://clinicaltrials.gov/study/NCT00718315) 收案 201，30 日皮疹終點共 197。外用 Verutex 組 67 人中 73.1% 有皮疹。各組單側檢定對 61% 門檻。計畫 Eritex 與結果 Stiemicyn 名稱有別，須追 ML21450。|
|neomycin|rifaximin|[NCT00945334](https://clinicaltrials.gov/study/NCT00945334) 收案 37，分析 16 與 15 人。便祕量表標題指療程後一週，時間欄記一年。PMID 24788320 摘要數值相符，仍缺明確連結、六人差額及鹽型核對。|

逐終點依組別識別碼連接人數、測量及分析，不跨終點合併。回傳 `partial`，每筆保留來源版本雜湊、更新日、觀測時間和追查步驟。`credit=false`、`clinical_transfer=false`，不列為交互作用主張、通報訊號或安全證據。沿用 u75b，至少一個夥伴 346/459，三個以上 320/459（69.72%），距 414 尚差 94。

使用保留的 u79 登錄、計畫書和 PMC 全文快取重播，缺檔或來源有變即停止。

```sh
uv run python scripts/atc3_posted_results.py .cache/atc3 | diff - src/pharmacy_mcp/data/ddi_posted.json
```

## u81

[登錄文獻分流](architecture/atc3/u81-links.json)整合原有 100 篇與 u79 補取的 91 篇。依 PMID 索引只讀有關聯的 91 份搜尋結果，每份仍按收件雜湊和完整 PMID 順序查核。文獻有多版本或出版警示即保留待查。重跑可帶 `--previous`，分列需要再讀與已移除的 PMID，不能用移除表示研究被撤回。

191 篇中 28 篇連到多個登錄號。逐篇比對題名與摘要中明列的 NCT 號，115 篇與本批登錄集合相同，17 篇部分重合，57 篇未見編號，2 篇缺摘要（[28140392](https://pubmed.ncbi.nlm.nih.gov/28140392/)、[33955921](https://pubmed.ncbi.nlm.nih.gov/33955921/)）。此比對無法確認研究分組。

[10 篇摘要複核](architecture/atc3/u81-notes.json)涵蓋全部 7 篇藥動學用語命中。例見 [37148485](https://pubmed.ncbi.nlm.nih.gov/37148485/)，本批連到四個登錄，摘要列五個。525 人的資料用於建模，不能當成兒童藥對實測。另外核對同時治療[上下肢](https://pubmed.ncbi.nlm.nih.gov/31529136/)、[居家運動](https://pubmed.ncbi.nlm.nih.gov/33206382/)與 [COMPEL](https://pubmed.ncbi.nlm.nih.gov/29404713/) 的口服預防用藥分組。前兩篇的 plus 沒有指向第二種藥，後者須找個別藥物及合用分期。未增加夥伴，三位門檻仍為 320/459。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_registry_links.py "$d/u79-scan.json" "$d/sweep-114-u75b.json" .cache/atc3 "$d"/u79-{queue,receipts,preflight}.json "$d/u75b-status.json" | diff - "$d/u81-links.json"
```

## u82

[七份全文及一筆海報的核對紀錄](architecture/atc3/u82-review.json)沿用 u81 文獻版本。保留全文、正文段落與來源雜湊。未新增可計分夥伴。

- [COMPEL](https://pmc.ncbi.nlm.nih.gov/articles/PMC5799088/) 第 10、33、48、57、64 段。716 人中基線口服預防用藥 348 人。第 24 週後可新增，正文對 44 人分別用開始及新增或修改描述。18 人開始 topiramate。第 108 週 HIT-6 變化 −8.0 對 −6.1（P<0.001）依基線無、有口服預防治療區分，不能轉給個別藥物。
- [ORIGIN](https://pmc.ncbi.nlm.nih.gov/articles/PMC5420789/) 第 2、3 段補上 PMID 28140392 的缺摘要線索。450 人隨機接受 lenalidomide 或 chlorambucil。兩組有死亡不平衡，無合用組。
- [PMID 33955921](https://doi.org/10.1097/SPV.0000000000000936) 出版頁 HTTP 402。[NCT03052764](https://clinicaltrials.gov/study/NCT03052764) 列 DERIVED 並註明無摘要。Crossref 頁碼 S89–S189，尚缺個別海報編號，不能引用整份合刊作為藥對證據。
- [Obinutuzumab 模型](https://pmc.ncbi.nlm.nih.gov/articles/PMC6710522/) 第 22 段的 20.4 天屬於時間相依清除率衰減，疾病與療程同時變動，不能解讀為 chlorambucil 對消除半衰期的獨立效果。

設定 `PHARMACY_ATC3_CAPTURE_DIR` 指向保留快取，暫存選測會重讀 PMC XML 的 PMID、PMCID、全文與逐段雜湊，以及三份海報相關來源。

## u83

從人體研究的終點回找夥伴。以組織穿透、滲出液、吸收和分泌物濃度等詞在 PubMed Search MCP [29 次收件](architecture/atc3/u83all-receipts.json)，每頁最多 100 筆。1,515 筆去重後 1,404 篇，[與 u75b 比對](architecture/atc3/u83all-preflight.json)只重讀有交集的 160 頁，363 篇已見。84 篇缺摘要、10 篇隔離。部分查詢仍有後頁，不能當成完整系統性回顧。[9 次未命中詞警示](architecture/atc3/u83-warnings.json)保留原頁，改寫後逐頁比對，原頁 PMID 均保留。

[來源核對表](architecture/atc3/u83-review.json)列舉七個停止案例。[35711596](https://pmc.ncbi.nlm.nih.gov/articles/PMC9193582/) 的安慰劑尾狀核 DAT 佔有率，摘要 1.2%，正文及表一 −1.2%。10 人參加、9 人分析。保留符號差異，不推算藥對效果。[6236943](https://pubmed.ncbi.nlm.nih.gov/6236943/) 的 1984 年雙盲研究也不能借用 [1992 年 121 人開放研究](https://doi.org/10.1016/S0011-393X%2805%2980409-6)的截斷摘要。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_preflight.py .cache/atc3 "$d/sweep-114-u75b.json" "$d/u75b-status.json" "$d/u83all-receipts.json" | diff - "$d/u83all-preflight.json"
```

## u84b

2027 年 1 月 2 日。[四組研究](../src/pharmacy_mcp/data/ddi_batches/20270102-u84b.json)在共用介面雙向可查。下列查詢回傳歷史對照、來源及限制。

```json
{"intent":"interaction","query":"SERRAPEPTASE (=SERRATIOPEPTIDASE)","context":{"partner":"cefotiam"}}
```

|夥伴與原文|條件、結果與限制|
|---|---|
|[cefotiam](https://pubmed.ncbi.nlm.nih.gov/3525882/)|肺癌手術 35 人。單用 17 人、加用鋸齒酵素 18 人。肺組織對血液濃度百分比 29.1 ± 2.5% 與 44.2 ± 6.0%（P<0.05）。摘要未定義離散量，不能推論感染療效。|
|[sulbenicillin](https://pubmed.ncbi.nlm.nih.gov/853579/)|8 人的滲出液研究，合用六天。僅報告移行增加趨勢，未報量差與顯著性。保留直接藥動研究，方向未確定。|
|[acetaminophen](https://pubmed.ncbi.nlm.nih.gov/18272344/)|24 人拔牙交叉試驗。共同使用 paracetamol，另加鋸齒酵素或安慰劑。只算加藥研究，不能確認交互作用。|
|[seaprose 與 erythromycin](https://pubmed.ncbi.nlm.nih.gov/1425205/)|兩組各 20 人。報告分泌物濃度增加，不能推定血清同向變化。查 seaprose，不將結果轉給 B06A-1 的 seaprose S。|

[兩份台灣仿單](architecture/atc3/u84-name.json)皆提示抗凝血劑類別，未指定個別成分。[AC39719100](https://mcp.fda.gov.tw/insert/pdfcasefile/i_dce7f45d-a100-4b8e-80cc-179a794ded0a?c=2) 已註銷，健保 B06AA91 與藥證 V03AX 有別。只用歷史品名、成份與兩個研究拼法對照，不證明產品供應、臨床可替代性或個別抗凝血劑交互作用。

[進度](architecture/atc3/progress-114-u84b.json)以 459 席為分母，至少一位由 346 升至 347。三位仍為 320（69.72%），其中 204 席的代表品項欄位一致。距 414 差 94。[139 席清單](architecture/atc3/triage-114-u84b.json)中 14 席差一位、13 席差兩位、112 席差三位。[圖譜差異](architecture/audits/ddi-20270102-u84b.json)共增 4 對至 1,505 對。[出版核對](architecture/atc3/u84b-status.json)涵蓋 1,456 篇，保留 15481 警示。[跨批次掃描](architecture/atc3/sweep-114-u84b.json)共 4,175 次、79,722 筆、49,030 個 PMID、229 個版本衝突。[閱讀差異](architecture/atc3/reading-changes-u84b.json)新增 25 個方向，1,824 個不變。

```bash
uv run python scripts/atc3_product_evidence.py ranked-gaps --batch u84b --needed 1
uv run python scripts/atc3_product_evidence.py lookup AC39719100
```

## u85

[25 個新增方向](architecture/atc3/reading-changes-u84b.json)按 PMID 合併為 [17 篇判讀](architecture/atc3/u85-review.json)，摘要與題名分開保留。[舊頁重讀](architecture/atc3/u85-archive.json)與[出版警示預檢](architecture/atc3/u85-preflight.json)沿用 u84b。17 篇均保留停止理由與下一步。例如 [18083074](https://pubmed.ncbi.nlm.nih.gov/18083074/) 的 nevirapine 為分析內標，[28561421](https://pubmed.ncbi.nlm.nih.gov/28561421/) 比較兩組各 12 人的貼片，[9055137](https://pubmed.ncbi.nlm.nih.gov/9055137/) 量測麻黃混合物。這些研究均不能證明個別藥對效果。

[728330](https://doi.org/10.1111/j.1365-2125.1978.tb00888.x) 題名涉及口服 tetracycline 吸收與 bromelain，沒有摘要。[PMC1429694](https://pmc.ncbi.nlm.nih.gov/articles/PMC1429694/) 的 XML 是掃描索引，PubMed Search MCP 未成功取得 PMC、Europe PMC 或 OpenAIRE 所列的 PDF。Wiley 兩頁回傳 403，OpenAIRE 和 Crossref 只有書目可核。保留取得限制，方向未知。

[登錄後續查核](architecture/atc3/u85-followup.json)另涵蓋 u81 中試驗編號部分重合的 17 篇，扣除 u82 已核的 3 篇後共 14 篇。9 篇有正文段落定位，2 篇的 XML 沒有正文，3 篇只有摘要。逐筆列出下一步。三位夥伴涵蓋率仍為 320/459。

```bash
d=docs/architecture/atc3
uv run python scripts/atc3_reading_batch.py "$d/sweep-114-u75b.json" "$d/sweep-114-u84b.json" "$d/reading-changes-u84b.json" .cache/atc3 --review "$d/u85-review.json" | diff - "$d/u85-review.json"
```

## u86

[八個超過 100 筆的原查詢](architecture/atc3/u83all-receipts.json)以 PubMed Search MCP 0.12.0 的 `esearch_snapshot` 重取完整編號，保留觀測時間、翻譯雜湊與查詢診斷。每個查詢只取一次編號，不寫入歷史工作階段金鑰。每組上限 9,999 筆。總數、原始查詢、首批歸屬、警示或重複編號任一異常，先隔離該組。首批以外的舊編號無完整快照，總數一致也不能排除等量增刪。

[對帳](architecture/atc3/u86-index.json)共 2,194 個命中，扣除 8 組各 100 筆與跨組重複後，剩 1,361 個不同 PMID。排除 u84b 已有 271 篇，分 [11 頁](architecture/atc3/u86-receipts.json)收回 1,090 篇，每頁強制比對完整編號集合。[預檢](architecture/atc3/u86-preflight.json)未發現重複。26 篇缺摘要、1 篇隔離，判讀前不計夥伴。

使用已留存的快取重播。首次擷取用獨立 SDK 環境執行相同腳本，傳入來源收件檔、新目錄與 `--fetch`。以 `--plan-only` 匯出計畫供 `scripts/ddi_update.py collect` 執行。更新時使用新批號與新目錄，分開保留變動的搜尋。

```bash
d=docs/architecture/atc3
c=.cache/atc3
set -- "$d/u83all-receipts.json" "$c/u86-index" --sweep "$d/sweep-114-u84b.json" --tag u86
uv run python scripts/atc3_capped_index.py "$@" | diff - "$d/u86-index.json"
uv run python scripts/atc3_capped_index.py "$@" --capture "$c" | diff - "$d/u86-receipts.json"
```

## u87

B06A-2 的英文摘要未列完整分析分母。由 [J-STAGE、JaLC、Crossref、OpenAIRE 的 70 次取件紀錄](architecture/atc3/u87-japan.json)定位日文全文，沿 cefotiam hexetil 研究文獻 7 與 11 回查。該文引用 9 為已有的 cefotiam。搜尋中的日文長音符與橫線分開留存。PubMed Search MCP 未加引號的 DOI 查詢被拆詞，873 個命中全部排除。加引號重試有 6 個詞未匹配，改用作者、年份及成分。[五組有效查詢](architecture/atc3/u87-receipts.json)共 58 篇，[預檢](architecture/atc3/u87-preflight.json)有 1 篇與 u84b 重複。檢索未命中不等於未編入 PubMed。

在有原取件的環境執行 `python scripts/atc3_jstage.py .cache/atc3 docs/architecture/atc3/u87-japan.json`，對照[五篇來源](architecture/atc3/u87-bindings.json)。只使用未被排除的本機回應，核對位元組、SHA-256、DOI、卷、首頁、出版者 PDF 連結及檔尾。第一次 hexpdf 逾時，雖回傳 200 仍只有 4,306,088 位元組，改以完整 6,596,965 位元組的 hexretry 核讀。此關只確認來源，無法僅靠檔尾證實內容完整。原文及摘要未封裝。

- JaLC 明列 DOI 10.11553/antibiotics1968b.39.761 對應 PMID 3525882。其餘四篇未列 PMID，禁止借用相鄰研究的編號。
- DOI 10.11277/stomatology1952.25.12 與 10.11553/antibiotics1968b.33.623 為非人體資料。PMID 4436946 的書目符合 1974 年 27 卷 271 頁的 sulfobenzylpenicillin 研究，缺可判讀的人體比較，不能與 1977 年 PMID 853579 合併。
- 10.2468/jbes.55.43 由 OpenAIRE 摘要核得 rebamipide 合用 9 例，5 例病灶消失，缺單藥對照。10.5631/jibirin.77.1021 比較兩種酵素，不能當作合用研究。後續查原文或另找單藥對照。

## u88

[日本原文的四筆結構化核讀](../src/pharmacy_mcp/data/ddi_jstage_20270102.json)以出版者 DOI 與 PDF 雜湊追溯。以 `intent="interaction"` 查正反向藥對。單藥分頁及 DOI 使用 `sources=["ddi-evidence"]`。例如以 `serratiopeptidase` 查 `{"partner":"cefmenoxime"}` 或以 `10.5631/jibirin.79.1745` 查 `{"system":"doi"}`。查看 `journal_studies`、`limitations` 和 `next_step`。未核得 PMID 者不填入 PubMed 研究欄。每筆均為部分證據，不能推定臨床安全、療效、可替代性或適用已註銷的 AC39719100。

| 配對 | 人群與測量 | 解讀限制 |
|---|---|---|
| [cefotiam](https://doi.org/10.11553/antibiotics1968b.39.761) | 圖 5、6。開胸 35 人中肺癌 25 人。60–90 分鐘同步採樣，發炎肺組織與血清比為 29.1% 對 44.2%，單用 6 人、合用 10 人，P=0.0397 | 絕對濃度 38.2 對 42.6 μg/g 無顯著差異。正常肺為 6 對 9 人。PMID 3525882 以 journal_review 補充，舊版摘要保留 |
| [cefmenoxime](https://doi.org/10.5631/jibirin.79.1745) | 圖 1、2 僅取慢性副鼻竇炎手術病人。對照、一週及兩週為 10、11、7 人。兩週與對照的上顎竇黏膜對血清濃度比在 30–45 分鐘較高 | 30–35 分鐘未達顯著，40–45 分鐘子組 5、3、3 人。時點不相加。未確認隨機分派 |
| [ampicillin](https://doi.org/10.5631/jibirin.66.557) | 表 4 單次差異不顯著。表 5 連用組均數 2.29 對 6.52 μg/g | 表列標準差 0.68、1.02 與重算不合。暫停計入 |
| [cefotiam hexetil hydrochloride](https://doi.org/10.11334/jibi1954.39.4_577) | 21 人口服前驅藥，測得 cefotiam，唾液腺子群 7 對 6 人 | 血清差異不顯著。相關係數不能解作濃度比，不另算新夥伴 |

研究只支持特定採樣條件的分布觀察。跨組織、時點、給藥途徑或前驅藥的數據無法直接合併，未據此建立劑量模型。當前查詢以 `journal_sha256` 追溯期刊補充層，原 `snapshot` 對應既有圖譜。指定歷史批次時不套用此補充層。

## u89

[期刊增量與 138 席缺口](architecture/atc3/u89-delta.json)將 u84b 差異套回 459 席完整基線，另用原始收件及圖譜核對。只認既有人體設計和直接對照，按成分夥伴去重，排除未解、前驅藥及重複來源。DOI 與 PMID 分開存放，未將 DOI 轉成 PMID。若後續同一夥伴進入 PMID 系列，增量會歸零。若新增衝突涉及已計入的夥伴則停止重播，回頭重審。

| 至少三位研究夥伴 | 席數 | 比率 | 距 414 席 |
|---|---:|---:|---:|
| u84b 僅 PMID | 320/459 | 69.72% | 94 |
| 加入 DOI 原文去重 | 321/459 | 69.93% | 93 |

B06A-2 既有 cefotiam、sulbenicillin，加上 [cefmenoxime](https://doi.org/10.5631/jibirin.79.1745)。僅限成分名稱的研究追蹤。產品仿單核對沿用 u84b，沒有提升臨床適用程度。剩 13 席差一位，13 席差兩位，112 席沒有可計入夥伴。

在開發環境以 `PYTHONPATH=src python scripts/atc3_journal_delta.py docs/architecture/atc3/progress-114-u84b.json` 重播。表 5 重算僅保留分組人數、總和與平方和。用樣本變異數分母 n−1，兩組標準差 1.7322 與 3.4960，均不符原表。此檢查無法確定印刷、計算或欄位定義何者有誤，不重算顯著性或替換原值。

## u90

以上一輪僅差一位夥伴的 13 席加上 G02C-1、J01X-1、R03D-3、G02A-2、B06A-1 進行 [34 組題名檢索與逐篇核讀](architecture/atc3/u90-japan.json)。[原頁對帳](architecture/atc3/u90-index.json)列出各篇出現的查詢，27 組可核總數，共 292 筆，依 DOI 或無 DOI 時的出版頁網址去重後為 242 筆。其餘七組 ERR_001 沒有總數，不作零篇或安全結論。題名檢索有遺漏風險，僅追查其中 11 篇，五份 PDF 可核。

- [1976 年雙盲外用藥研究](https://doi.org/10.2336/nishinihonhifu.38.317)全文連結回傳訂戶登入頁。另有 50 人導尿研究只比較兩藥軟膏與對照。未確認單獨的 neomycin sulfate 作用。
- [P-217](https://doi.org/10.15036/arerugi.63.597_1) 的 37 人只有 pranlukast 單方及兩個加藥組。另查到 120 人的術後噁心嘔吐研究，用複方與未用複方為 10% 與 38%，缺各單方。
- trazodone 加用與 clomipramine 給藥途徑改變同時發生。dantrolene 的拮抗研究及 hydrocortisone 配合研究均非人體比較。保留其他待查條件，未提升 321/459。

重播指令為 `python scripts/atc3_jstage_index.py .cache/atc3 docs/architecture/atc3/u90-japan.json`。需相同本機收件，僅追溯公開出處與雜湊，無法以資料庫題名或 DOI 認定試驗結果。

## u91

R06A-2 的 [三個原頁](architecture/atc3/u91-partial.json)分別回傳 21/22、13/14、8/9。PubMed Search MCP 0.12.0 以原查詢核對完整編號，[三次均缺 30000658](architecture/atc3/u91-recovery.json)。年段搜尋也可能有重疊，逐年筆數不可直接相加。單一 PMID 取明細未成功，quick_fetch_summary 僅取得 [Levocetirizine. 的書目](architecture/atc3/u91-held.json)，缺 DOI 和研究內文，保持隔離。每組另查原條件排除該編號，完整結果和原頁已得的編號逐一相同。即使總數一樣，換掉一篇也停止。

[六組有效查詢](architecture/atc3/u91-receipts.json)包含三組替代頁和三組延伸搜尋。[與 u84b 比對](architecture/atc3/u91-preflight.json)，58 篇有 50 篇重複。新增八篇中，12068317、12187365 的睡眠研究沒有可核的兩藥合用對照。36213484 比較 25 人手術與 25 人接受三種藥物，不能分離單一成分。21121394、39171880、39394937、40664175、41170705 為綜述或統合分析，僅追原始文獻。

```sh
d=docs/architecture/atc3
c=.cache/atc3
python scripts/atc3_short_index.py "$d/u91-partial.json" "$c" "$c/u91-index" --verify
```

新批次先用 collect 收件，只有無警示、總數未超出頁面上限且至少有一筆的少回頁可進此路徑。以獨立 SDK 環境對新目錄使用 `--fetch` 取得編號，再用 `--plan-only` 輸出替代查詢交 collect。原頁及缺失識別碼各自保留，不將補查視為陰性。明細查詢按唯一缺件每百篇一組列在 `detail_queries`，須另行查核。

## u92

兩篇印度季節性鼻炎報告都比較 montelukast 加 levocetirizine 與兩種單方。用 `{"intent":"interaction","query":"levocetirizine","context":{"partner":"montelukast"}}` 查詢，或以 `sources=["ddi-evidence"]`、`context={"system":"doi"}` 輸入下列任一 DOI。單藥結果跨頁時須讀取後續頁面。兩份出版者 PDF 各有獨立來源雜湊，合為一份 [journal_studies 核讀](../src/pharmacy_mcp/data/ddi_overlap_20270102.json)。以 `overlap_sha256` 核對補充層。未確認鹽型，不套用到 levocetirizine dihydrochloride。

| 出處 | 原始資料核讀 |
|---|---|
| [Bylappa 等，2018 年，第 469 頁表 1](https://doi.org/10.18203/issn.2454-5929.ijohns20180708) | 依複方、montelukast、levocetirizine 順序，三組為 92、92、90 人。第 1 至 14 日的日間鼻症狀分數變化最小平方法平均為 −1.10、−0.93、−0.98，標準誤 0.056、0.053、0.057。整體 P=0.0159，複方分別對兩單方 P=0.0054、0.0425 |
| [Panchal 等，2020 年線上、2021 年卷期，第 85–86 頁表 1、2 及圖 2](https://doi.org/10.18203/issn.2454-5929.ijohns20205625) | 依圖 2 的意向治療分析組別與上述人數、結果相符。依計畫分析另為 82、82、84 人，整體 P=0.0483。表 2 欄標與列標混雜，不能把兩組分析分母互換 |
| [Hwang 等，PMID 41170705](https://doi.org/10.23822/EurAnnACI.1764-1489.420) | 文獻 19 引用 Panchal，表中列 186。不能當作原試驗三組總數。[PMID 40664175](https://pubmed.ncbi.nlm.nih.gov/40664175/) 的 Crossref 參考文獻 14 也連到 Panchal |

Panchal 摘要寫 279，結果文字及流程圖頂端寫 273。圖中三組各 93，合計 279，完成 263 人，退出 16 人。意向治療共 274、依計畫共 248。可重播分組算術，仍需試驗方案與勘誤確認。相符數值只提示可能共用資料，不能確定兩篇為同一試驗。獨立試驗數及合併人數均回傳 null。不得據此推定協同作用或改變固定分母進度。

[89 份取件紀錄](architecture/atc3/u92-sources.json)包括 Crossref 的 33 頁有限搜尋結果，共 2,220 筆，依 DOI 去重後 1,843 筆，僅篩選部分候選核讀。初始請求含不支援的欄位，移除後重試，tinidazole 仍遇 HTTP 429。沒有把轉向網頁的四個 PDF 連結當作正文。ClinicalTrials.gov 的兩個印度或廠商條件未命中，尚須查印度試驗登錄及收案日期。另一研究 [NCT01430260](https://clinicaltrials.gov/study/NCT01430260) 登錄 349 人，與 PMID 25729623 篩選數相符，隨機分派為 260 人。該研究是 ciclesonide 的比較，不能借用其商品名為本組核對鹽型。

## u93

[追加差異](architecture/atc3/u93-intake.json)將 u86、u87、u91 併入 [PMID 閱讀佇列](architecture/atc3/sweep-114-u93.json)。固定圖譜與名單，先核對全部收件索引的雜湊、筆數及查詢識別碼。新頁和舊頁一旦共用 PMID，重讀涉及的舊頁並核對題名、摘要、文獻類別及主題詞。不同版本的文章移入隔離，不保留原本的閱讀提示。切換圖譜、變更基線或重複使用查詢識別碼時停止增量處理。

| 收件指標 | 原 u84b | 追加後 |
|---|---:|---:|
| 搜尋頁 | 4,175 | 4,197 |
| 命中 | 79,722 | 80,958 |
| 去重 PMID | 49,030 | 50,185 |
| 跨頁版本差異 | 229 | 229 |

增量只重開 31 個有交集的舊搜尋頁。新頁涉及 1,206 個 PMID，其中 51 個已有收件。[出版狀態](architecture/atc3/u93-status.json)另行重建。新增六個題名線索均不提升涵蓋率。

- 27667096 的 plasma protein 是檢測描述。28548677 是蛋白纖維研究，39581434 為牙本質研究。均未核得兩藥人體交互作用。
- 31679953 為合用 bromelain 與 acetylcysteine 的初步觀察，缺可分離兩者的單方比較。
- 308156 和 4623701 缺摘要，須另查原刊的實際分組、採樣時點和劑型。不能由 doxycycline 出現在題名就推定與 bromelain 合用。

在有原始收件的開發環境執行下列指令。追加 `--sweep` 可輸出佇列，另存新檔。
```sh
d=docs/architecture/atc3
PYTHONPATH=src python scripts/atc3_intake_delta.py "$d/sweep-114-u84b.json" "$d/progress-114-u84b.json" .cache/atc3 "$d/u86-receipts.json" "$d/u87-receipts.json" "$d/u91-receipts.json"
```

## u94

[原刊查核收件](architecture/atc3/u94-sources.json)保存請求、狀態碼、大小與雜湊。重查先前限流的 Crossref 查詢後，以 Alapati 等人 2001 年的 [原刊摘要](https://link.springer.com/article/10.2165/00044011-200121110-00006) 和 [Crossref](https://api.crossref.org/works/10.2165/00044011-200121110-00006) 核對 DOI、題名、作者姓氏順序、期刊、年份、卷、起迄頁。摘要取 HTML 解析後的 dc.description，去前後空白再以 UTF-8 計算 SHA-256。頁面本身可能變動，需另存新版，不能改寫舊收件。這一步不增加涵蓋率。

以已保存的回應重建[核對結果](architecture/atc3/u94-bindings.json)。不公開原文。HTTP 失敗、修訂通知、欄位重複、來源或雜湊不符都停止。

```sh
uv run --frozen python scripts/atc3_publisher.py .cache/atc3 docs/architecture/atc3/u94-sources.json
```

Bromelain 仍缺原始數據。OpenAIRE 的 308156、4623701 只確認書目，7434888 在這輪未匹配，728330 的 Wiley 原刊回 403。下次查館藏時需確認四環素組的劑量、比較分母、痰液與血中濃度的採樣時點。

## u95

[Alapati 等，2001 年，783–787 頁](https://doi.org/10.2165/00044011-200121110-00006)的原刊摘要有 12 名健康男性。比較空腹口服 tinidazole 500 mg 與先給 rifampicin 600 mg 每日一次、共五日後再給 tinidazole。這是非盲的同人前後研究。收案人數不能替代各終點實際配對人數。

| tinidazole 終點 | 預處理前 | 預處理後 | 以摘要兩值計算的變化 |
|---|---:|---:|---:|
| AUC 0–48 h | 254.77 | 208.07 | −18.3% |
| AUC 0–∞ | 299.86 | 231.54 | −22.8% |
| 半衰期 h | 16.98 | 13.93 | −18.0% |
| 清除率 ml/h/kg | 27.62 | 35.82 | +29.7% |

摘要概述清除率增加 29%，AUC 印作 mg/h/L，均保留原文數值，待核原表、量綱與離散量定義。Cmax、Tmax 和表觀分布容積未達顯著差異。CYP、P-gp 機制是作者假說。沒有等效、臨床安全性或調整用藥的結論。此處無須四庫模擬，算術差異無法代替缺少的原始統計。

```python
await PharmacyHarness().query("tinidazole", intent="interaction", context={"partner":"rifampin"})
await PharmacyHarness().query("10.2165/00044011-200121110-00006", sources=["ddi-evidence"], context={"system":"doi"})
```

回應為 partial。查看 ddi-evidence 的 journal_studies，反查仍以 affected 標示 tinidazole。publisher_sha256 對應[結構化收錄](../src/pharmacy_mcp/data/ddi_publisher_20270102.json)，來源版本使用 u94 的摘要雜湊，無虛構 PMID。norfloxacin（29552066）仍隔離。

```sh
uv run --frozen python scripts/atc3_journal_delta.py docs/architecture/atc3/progress-114-u84b.json --publisher
```

[固定分母差異](architecture/atc3/u95-delta.json)由 u89 的 347 席至少一位增為 348/459。P01A-2 從零增為一位，J04A-3 已有三位以上。差一、二、三位的席次各為 13、14、111。達三位維持 321/459，距 414 席還差 93。未變更台灣仿單或產品核對結果。

## u96

[35 次 Crossref 搜尋及後續查核](architecture/atc3/u96-sources.json)各取前 80 筆，並非完整文獻母體。以 DOI 去重 2,800 筆成 2,297 個，再與 u93 的 50,185 個 PMID 和三份原刊補充資料一次比對。題名做 Unicode NFKC、大小寫與標點整理，這項整理不套用到成分名。重播需有本機保存的搜尋及 Crossref 原件。

```sh
uv run --frozen python scripts/atc3_crossref.py docs/architecture/atc3/sweep-114-u93.json docs/architecture/atc3/u96-sources.json .cache/atc3
```

[摘要與須查版本清單](architecture/atc3/u96-crossref.json)可加 `--details` 逐 DOI 查看對應。272 個 DOI 與題名均相符，另 1 個為 u95 已收錄原刊。119 個只有題名相符，40 個有版本、識別碼或題名疑義，1,865 個在這次索引未匹配。版本疑義不代表臨床結果衝突。不得從任何分流結果自動建立證據。

- [Dexchlorpheniramine](https://doi.org/10.5694/j.1326-5377.1978.tb141938.x) 僅由題名連到 351355。摘要的 13 人交叉研究未確定鹽型，出版頁回 403。暫不轉入 maleate。
- [Teicoplanin](https://doi.org/10.1093/jac/32.1.101) 的 morphine 和 phenobarbital 試驗用大鼠。[Prazosin 與 clonidine](https://doi.org/10.1042/cs055259s) 使用大鼠和貓。兩者都不轉入人體。
- Levocetirizine 和 [atenolol](https://doi.org/10.17265/2328-2150/2017.03.002) 是溶離試驗，和 [gliquidone](https://doi.org/10.1007/s00044-009-9252-2) 是體外研究。不能據此補足第三位人體夥伴。
- Dantrolene 的會議增刊回 402，lercanidipine 的 HTTP 200 只有等待頁。仍待取得原表。u95 達標數不變。

## u97

追查 u96 的同題名時，另以 phenformin 和 stanozolol 檢索，找到 [Davidson 等人原刊](https://doi.org/10.1111/j.1365-2141.1972.tb05701.x) 的[出版者存入摘要](https://api.crossref.org/works/10.1111/j.1365-2141.1972.tb05701.x)。[收件](architecture/atc3/u97-sources.json)記錄 Wiley 回 403。PubMed Search MCP 的兩次舊收件都沒有摘要或 DOI，未改寫。

[核對結果](architecture/atc3/u97-bindings.json)要求 OpenAlex 和 OpenAIRE 同時指向 4555715，四位作者姓氏順序、ISSN、年卷期、題名及頁碼 543–59 對應 543–559。摘要雜湊使用 Crossref 回應內的 abstract 欄原始字串含 JATS 標記。另一篇 [4560843](https://doi.org/10.1136/jcp.25.7.639) 只有三位作者，刊在另一期刊第 639 頁。是否同批受試者未知。

```sh
uv run --frozen python scripts/atc3_abstract_bridge.py .cache/atc3 docs/architecture/atc3/u97-sources.json
```

u96 的版本疑義中，追查不同 DOI 的 26 份 Crossref 書目。[原文](https://doi.org/10.1177/156482651303400207) 和[譯文](https://doi.org/10.18370/2309-4117.2017.37.89-96) 有雙向翻譯關係，不重計。BMJ 同題 [428.1](https://www.bmj.com/content/1/5693/428.1) 與 [693.4](https://www.bmj.com/content/1/5697/693.4) 作者不同。693.3 雖回 200，實為別篇。另保留摘要重刊、近似題名與同卷頁不同 DOI 的疑義。只核書目不改涵蓋率。

## u98

[PMID 4555715](https://pubmed.ncbi.nlm.nih.gov/4555715/) 的[結構化資料](../src/pharmacy_mcp/data/ddi_deposit_20270102.json)來自 u97 已比對的出版者摘要。34 位缺血性心臟病男性隨機雙盲分成每日 stanozolol 10 mg、每日 stanozolol 10 mg 加 phenformin 100 mg 和安慰劑三組。追蹤十二個月，每月檢驗。兩治療組相對各自基線及安慰劑，血漿纖溶活性顯著增加。**合用與單用的差異未達顯著**。未提供各組分母、效應值或確切 P 值，不把兩個與安慰劑的比較視為兩個夥伴。不能推定等效、安全或血栓預防效果。

```python
await PharmacyHarness().query("stanozolol", intent="interaction", context={"partner":"phenformin"})
await PharmacyHarness().query("4555715", sources=["ddi-evidence"], context={"system":"pmid"})
await PharmacyHarness().query("10.1111/j.1365-2141.1972.tb05701.x", sources=["ddi-evidence"], context={"system":"doi"})
```

三種查法和反向藥對均回傳 ddi-evidence 的 journal_studies。來源版本綁定摘要雜湊，deposit_sha256 對應證據檔。保留 partial 及 unresolved。另一篇 4560843 不帶入。既有 u84b 快照保持不變。

```sh
uv run --frozen python scripts/atc3_journal_delta.py docs/architecture/atc3/progress-114-u84b.json --deposit
```

[增量與未解席次](architecture/atc3/u98-delta.json)含先前兩次期刊補充。A14A-1 原有 antipyrine（6468473）、calcium（3333017），新增 phenformin。這是成分層級的直接對照，未新增台灣仿單或產品驗證。

| 固定 459 席 | u95 | u98 |
|---|---:|---:|
| 至少一位 | 348 | 348 |
| 至少三位 | 321（69.93%） | 322（70.15%） |
| 距 414 席 | 93 | 92 |
| 差一位 | 13 | 12 |
| 差兩位 | 14 | 14 |
| 尚無直接夥伴 | 111 | 111 |

後續需核對全文及另一報告受試者重疊。缺少組別數據時不以模擬推補。

## u99

用 [30 個詞及收件](architecture/atc3/u99-sources.json)篩 u93 的題名，保留尚無摘要且帶有合用、影響或抑制等線索的文獻。排除版本衝突與題名明示的部分非人體或綜述線索。iron 等寬詞不能直接對應成分。這是選讀範圍，不能當作查全率。

[91 筆清單](architecture/atc3/u99-queue.json)包含 42 筆可直接以 DOI 查詢者。三筆首次限流，重試後均為 200，全部缺 Crossref 摘要。另 47 筆無 DOI，需依題名、期刊、年卷頁找原刊。728330 沿用 u94，29271368 為來函。無新增涵蓋，不推論安全。

```sh
uv run --frozen python scripts/atc3_deposit_queue.py .cache/atc3 docs/architecture/atc3/u99-sources.json
```

在指令末端加 `--plan` 列出有 DOI 的請求，加 `--missing` 只列缺 DOI 的書目搜尋 URL。兩者不連網。重播需指定原搜尋及 Crossref 回應的保存位置。回傳 HTTP 失敗保留 retry，來源或 DOI 不一致時停止。找到摘要應依 u97 另核作者與頁次，不能以排名第一筆代替。

## v01

依 u99 的 `--missing` 結果完成 [47 次查詢](architecture/atc3/v01-sources.json)，每筆最多五項。[逐篇清單](architecture/atc3/v01-queue.json)保留排名與未符合的欄位。235 筆結果中，41 組未見候選，5 組有一個部分符合的候選，1 組有三個候選。保留 47 個 DOI 缺口。即使全欄符合也要另核識別碼。

- 13975961 命中同年同首頁的作者索引，不能連結。2261122 需核作者與末頁，326284 的 ISSN 和頁次不合。
- 4209332 的候選摘要為玉米餐加抗壞血酸，沒有確認 iron polymaltose。4951469 有三筆候選，須核副標與原表。7169121 待釐清題名、卷及出版年。

使用原搜尋與 Crossref 本機回應重播，變更收件、查詢或版本衝突時停止。

```sh
uv run --frozen python scripts/atc3_bibliography.py .cache/atc3 docs/architecture/atc3/v01-sources.json
```

## v02

對 u99 有 DOI 而 Crossref 未列摘要的 42 篇，保存 [OpenAIRE 查詢與判讀](architecture/atc3/v02-sources.json)。[分流](architecture/atc3/v02-queue.json)有 32 筆只有書目，7 筆有可讀說明並核對 DOI 與 PMID，另有截斷、無摘要提示、缺 PMID 各一筆。說明欄可取自片段，不能自動當成全文或完整摘要。

- [4779250](https://doi.org/10.1185/03007997309111718) 的 8 位受試者先用 clofibrate 十二週，再加 neomycin 十二週，未見進一步降膽固醇。固定順序、未列鹽型和效量。不能轉計至 neomycin sulfate。
- [4213690](https://doi.org/10.1007/BF00558206) 為六人雙盲交叉試驗，給予 40 mg 元素鐵配 500 mg tetracycline。試驗中的六種鐵劑均無法確認為目標鐵複合物。
- [14020544](https://doi.org/10.1056/NEJM196212202672506) 只有吸收不良的文首，缺 penicillin V 的實際結果。28406539 只有無摘要提示。其餘可讀說明的排除理由見收件。三次 OpenAlex 限流及出版頁限制亦留存。

```sh
uv run --frozen python scripts/atc3_openaire.py .cache/atc3 docs/architecture/atc3/v02-sources.json
```

## v03

[13 組方法段或題名摘要查詢](architecture/atc3/v03-methods.json)由 PubMed Search MCP 執行。168 個 PMID 內，69 個已有收件。其餘 99 個分成 50 和 49 筆取回，兩頁均無警示。[識別碼對帳](architecture/atc3/v03-checked.json)逐筆確認 PMID 與 PMC 配對。[依研究類型分流](architecture/atc3/v03-trials.json)優先查 35 篇，5 篇屬方案，59 篇其他或資料不足。藥名出現在方法段可能只是背景麻醉或對照組，不能視為交互作用。

[追加結果](architecture/atc3/v03-intake.json)由 50,185 增為 50,284 個 PMID，搜尋 4,199 頁共 81,057 筆，保留 229 組版本差異。[出版狀態](architecture/atc3/v03-status.json)另列 104 筆警示。新增的題名配對 [29988925](https://pubmed.ncbi.nlm.nih.gov/29988925/) 為近視手術後 150 人、300 眼的三組試驗，各組只用一種眼藥，不能據此建立 fluorometholone 與 betamethasone 合用關係。

原對帳程式依圖譜版本拼出閱讀佇列檔名，導致只追加搜尋的 u93 無法驗收。改為要求預檢只有一份符合命名規則的佇列，雜湊須與收件相同，並獨立確認圖譜版本。多份佇列、不同雜湊或圖譜版本改變仍停止。以下以 u93 原始收件重播。

```sh
c=.cache/atc3
d=docs/architecture/atc3
uv run --frozen python scripts/atc3_method_leads.py "$c" "$d/sweep-114-u93.json" "$c"/v03epmc-*.json --selection "$d/v03-selection.json" --receipts "$d/v03-receipts.json" --preflight "$d/v03-preflight.json"
uv run --frozen python scripts/atc3_intake_delta.py "$d/sweep-114-u93.json" "$d/progress-114-u84b.json" "$c" "$d/v03-receipts.json"
```

## v04

[35 篇逐篇核讀](architecture/atc3/v04-notes.json)以 [PMC、段落及表列雜湊](architecture/atc3/v04-trace.json)重播。不保存全文。18 篇列出 cisatracurium 鹽型的麻醉方案，未提供對肌鬆反應的獨立兩藥比較。另有眼用賦形劑、不同單方組、排除條件及可選預處理。這些研究不新增交互作用夥伴。

[32881359](https://pmc.ncbi.nlm.nih.gov/articles/PMC7719397/) 表三與 [NCT04273763](https://clinicaltrials.gov/study/NCT04273763) 同為 18 人，登錄最後更新為 2020-05-01，未貼結果。方案列 arbidol 可選。論文表三另列 interferon，抗病毒藥註腳列出 arbidol hydrochloride 和 hydroxychloroquine sulfate。下表區分實際可知的數量。

| 原文表三 | Bromhexine HCl 組 | 對照組 |
|---|---:|---:|
| 收案 | 12 | 6 |
| 抗病毒藥類別 | 12 | 6 |
| Interferon | 10 | 4 |
| Arbidol、hydroxychloroquine 各別及重疊人數 | 未知 | 未知 |

[分組核對](architecture/atc3/v04-exposure.json)未估交互作用，需實際用藥交叉表及分層終點。重播時若組別倒置、登錄變動、出現新結果或表內人數超過分母，需另行核讀。

```sh
uv run --frozen python scripts/atc3_trial_exposure.py .cache/atc3
```

## v06

[來源與限制](../src/pharmacy_mcp/data/ddi_exposure_20270102.json)採用 v04 原表和登錄，適用於精確藥名查詢。可用 `bromhexine hcl` 或 `bromhexine hydrochloride` 搭配 `arbidol hydrochloride` 或 `hydroxychloroquine sulfate`。例示如下。

```python
await PharmacyHarness().query("bromhexine hcl", intent="interaction", context={"partner":"hydroxychloroquine sulfate"})
```

查看 ddi-evidence 的 exposure_review。回應 partial，保留未知的實際合用人數和作用量，列出兩個來源版本。反向查詢相同，未指明鹽型、只列兩個抗病毒藥或使用 compare 均不套用。這個提示不建立交互作用邊。不得推論無風險。

## v05

2027-01-02 補查日本期刊。從 20 席發出 43 個題名檢索，40 個成功，收到 799 筆，按 DOI 或無 DOI 時的期刊網址去重為 682 筆。比對 u90 的 242 筆，重見 1 筆，新增 681 筆，合計 923 筆。這是書目識別碼數，不能當作獨立試驗數。[收件及逐篇理由](architecture/atc3/v05-japan.json)保留首輪失敗和重試的雜湊、來源網址與下一步。[索引](architecture/atc3/v05-index.json)保留每筆命中哪些檢索。R06A-3 的兩次檢索及 [A05A-2 的英文檢索](#v07)為 ERR_001，不能解讀成無文獻。

有原始收件的環境可離線重播。以 `--prior` 多次指定舊批次，可比對舊識別碼的聯集。遇到缺頁、頁次錯置、重複文章或總數變化就停止合併。Cefadroxil 的 100 筆與續頁 27 筆均核對成功。合刊號只在數字間接受逗號。

```sh
python scripts/atc3_jstage_index.py .cache/atc3 docs/architecture/atc3/v05-japan.json --prior docs/architecture/atc3/u90-japan.json
```

核對 11 份 PDF 及 1 篇動物研究摘要，未變更 322/459。以下兩個例子說明為何仍需追查。

- [第 709 頁摘要 238](https://doi.org/10.15036/arerugi.33.709_2)比較 9 人口服 procaterol、aminophylline 及合用。另一次分析為 14 人共 20 次合用，不能當作 20 位獨立受試者。未確認半水合形式，也沒有足以重算交互作用的各組效量。
- [第 423 頁](https://doi.org/10.3999/jscpt.28.423)的 20 人比較沒有洗出期。加 trihexyphenidyl 前後的 bromperidol 平均濃度為 7.3 和 7.2 ng/mL。差異未達顯著，不能推定等效或安全，HCl 仍待確認。

## v07

對照 [77 個查詢識別碼](architecture/atc3/v07-japan-routes.json)與[人工核對的題名檢索詞](architecture/atc3/v07-japan-terms.json)，按統計成分全名、代表健保碼在 114 年凍結量表中唯一匹配 38 席。重播指令為 `python scripts/atc3_jstage_routes.py`。未核對的檢索詞、缺少相符成分與健保碼或同時符合多席均停止。廣義檢索詞只決定待查席次，不能確認鹽型、製劑或研究暴露。

原始 v05 查詢鍵 A05A-1-0 與 A05A-1-1 查的是ヒメクロモン及 Hymecromone，應對應 A05A-2（AC55889100）。A05A-1 是 ursodeoxycholic acid。保留原始收件代號，使用上表的批次及查詢鍵連結結果，勿從檔名判定席次。未計分，未變更任何研究配對。
