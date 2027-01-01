# 交互作用機制圖譜與文獻回查

<a id="trial-reviews"></a>

## 審評試驗

```jsonl
{"intent":"interaction","query":"silodosin","context":{"partner":"ketoconazole"}}
{"intent":"interaction","query":"digoxin","context":{"partner":"silodosin"}}
{"intent":"interaction","query":"atomoxetine (hydrochloride)","context":{"partner":"paroxetine hydrochloride"}}
```

最新圖譜精確藥名或藥對命中時，依 `counts.trial_reviews` 及 `next_cursor` 逐頁讀取。兩個方向查詢均以 `affected` 為觀察對象。`review_table` 有試驗號，`review_summary` 僅有摘要。僅有審評觀察時回傳 `regulatory_only` 及 `partial`。若只有候選期刊，讀取 `publication_check`，勿併入 `research`。有衝突時即使該筆還在下一頁，也標記 `unresolved`。歷史快照、PMID 與比較查詢不加入此層。詳見[來源追溯](../atc3.md#s35-fda)。

## Azole statin

**Voriconazole 併用 atorvastatin，人體 AUC 增加 16.89 倍嗎？** [原文人體結果段](https://pmc.ncbi.nlm.nih.gov/articles/PMC10213937/)將 16.89 倍列在服用 atorvastatin 後 24 小時的母藥血漿濃度。這個時點不能回答整段暴露。摘要所列 AUC 數值來自大鼠。

```jsonl
{"query":"衛署藥輸字第024390號","sources":["tw-profile"],"context":{"interactor":"voriconazole"}}
{"query":"atorvastatin","sources":["ddi-evidence"],"context":{"partner":"voriconazole"}}
{"query":"simvastatin","sources":["ddi-evidence"],"context":{"partner":"voriconazole"}}
{"query":"pravastatin","sources":["ddi-evidence"],"context":{"partner":"fluconazole"}}
```

三名重症病人先用 atorvastatin 三日，再加入靜脈 voriconazole。讀取 claims[].studies[].statin_time_course。以下為人體結果段原報告的倍數，未由圖形估值。兩種代謝物的降幅各只有四個數字卻列出五個時點，暫不配對。未確認對特定台灣藥品的效應，不推定臨床替代性、個人劑量或肌病風險。

| 服藥後小時 | 0 | 1 | 2 | 12 | 24 |
|---|---:|---:|---:|---:|---:|
| 母藥濃度倍數 | 3.89 | 1.60 | 2.79 | 10.07 | 16.89 |

| 已核對來源 | 試驗 | 使用限制 |
|---|---|---|
| [10952477 摘要](https://pubmed.ncbi.nlm.nih.gov/10952477/) | 試驗 I，12 人。fluconazole 併用 fluvastatin 平均 AUC 至無窮增加 84%，Cmax 增加 44%，半衰期延長 80% | CYP2C9 抑制是作者提出的解釋 |
| 同篇試驗 II | 另項 12 人試驗，pravastatin 藥動學未見顯著改變 | 不填入比值 1，不宣告等效，不能當成與試驗 I 的頭對頭比較 |
| [12451430 摘要](https://pubmed.ncbi.nlm.nih.gov/12451430/) | 14 名健康男性，fluconazole 併用 rosuvastatin，AUC0-t 與 Cmax 的幾何最小平方平均值分別增加 14%、9% | AUC 比值的 90% 信賴區間為 0.967–1.341，個體比值範圍為 0.59–2.23，兩者用途不同 |

2026-12-15 以 PubMed Search MCP 追查[原七組缺口](audits/ddi-20261215-azole-statin-queue.json)，七次原查詢共 40 筆、39 個不重複 PMID。試驗代碼詞組 CVT 3011、CVT 3021、INT 4880 未被 PubMed 辨識，保留警告。另查兩種 azole 與五種 statin 題名共 17 筆，兩批合併 55 個 PMID。只採原查詢命中，未將系統加寬搜尋的命中算入。問卷、其他配對、模型和病例不能填補原人體暴露缺口。PMID 10952477 未取得正文，12451430 只回傳存取提示。37251310 另用 read_session 取回完整公開文字，核對人體方法與結果段，後續另查[代謝物原表](#statin-table)。

[固定分母比較](audits/ddi-20261215-azole-statin.json)維持 127/134。新群組 131/138，125 → 128 篇。舊七組未連結、八項終點與七項差異仍列在[工作清單](audits/ddi-20261215-actions-azole-statin.json)。代謝物文字對應的問題留在該研究內，未計入既有跨研究差異。[完整度門檻](audits/tw-20261215-completeness-r12-azole-statin.json)仍未通過。495 個藥證案例除 DDI 快照外均未變。

```sh
uv run python scripts/ddi_statin_replay.py
uv run python scripts/ddi_statin_replay.py --captures "$CAPTURES"
```

第一個指令離線驗證 11 組雙向查詢。第二個指令另比對[原件清單](audits/ddi-20261215-azole-statin-sources.json)中的 lit-0 至 lit-6、azole-0、more-0 至 more-3、statin-0 與 statin-1 的 JSON 及 PMC10213937.json。後者為 read_session 讀取 fulltext.json 的完整回應。新搜尋須另存新批次，不能覆蓋歷史指紋。

### Statin table

**兩個代謝物在五個時點都下降嗎？** [出版社第 6 頁表 1](https://www.frontiersin.org/journals/pharmacology/articles/10.3389/fphar.2023.1165950/pdf)與 [Europe PMC T1](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC10213937/fullTextXML) 的 40 格讀值相同。這是同一篇研究的兩種格式。依各格首值比較，兩個代謝物在 0 小時的併用組都較高，在 1、2、12、24 小時都較低。個別時點的統計顯著性與人體 AUC 未由此確立。

下表依序列出 atorvastatin 單用組與合併 voriconazole 組的首值。表 1 未印濃度單位，欄內以加號分隔兩個數字。統計方法段使用 mean ± SD。圖 2 的母藥和兩個代謝物濃度軸為 ng/mL，voriconazole 軸為 10³ ng/mL，僅記作圖軸資訊。

| 時點（小時） | 2-hydroxy-atorvastatin 單用／併用 | 4-hydroxy-atorvastatin 單用／併用 |
|---:|---:|---:|
| 0 | 3.401／4.239 | 4.073／5.047 |
| 1 | 21.602／5.543 | 15.510／8.150 |
| 2 | 15.196／10.100 | 14.783／6.537 |
| 12 | 10.106／4.475 | 6.863／3.717 |
| 24 | 3.950／2.200 | 6.103／3.563 |

沿用上方查詢或依 PMID 查詢。

```jsonl
{"query":"37251310","sources":["ddi-evidence"],"context":{"system":"pmid"}}
```

證據包 2026.12.15.8 在該篇的 `claims[].studies[].statin_table` 回傳表內原印讀值、兩份文件指紋與圖軸資訊。第 5 頁圖 2 圖說寫 voriconazole 前處理三天，第 6 頁表 1 表題寫六天。`caption_pretreatment_days` 同時保留兩者，`uncertainty` 為 `unresolved`。表列數值能定位時點，正文各四個百分比仍不逐點指派。需取得勘誤或原始紀錄。這是同篇內的疑義，另計於七項既有跨來源差異之外。沿用原批次查詢可重現當時僅有正文的狀態。

下載上方兩份原件，在同一個目錄存成 `publisher.pdf` 和 `pmc.xml`。使用 Poppler 的 pdftotext 與下列命令，依來源指紋、識別碼、欄序、時間、40 格原值與圖表前處理天數驗收。任一版本改變須另存新檔再核對。未獨立覆核，不套用其他 statin、產品或個人。

```sh
uv run --locked python scripts/ddi_statin_replay.py --captures "$CAPTURES" --table "$TABLES"
```

## Licorice

**「藥證寫甘草萃取物，能直接引用 glycyrrhizin 與 midazolam 的研究結果嗎？」** 先看製劑、探針和終點。證據包 2026.12.14.95 將特定低甘草酸萃取物與 glycyrrhizin 分成兩個查詢名稱。查台灣產品時，先看 materials 中的物種、萃取比例及甘草酸含量。沒有成分規格就停止跨製劑推論。

```jsonl
{"query":"glycyrrhizin","sources":["ddi-evidence"],"context":{"partner":"midazolam"}}
{"query":"omeprazole","sources":["ddi-evidence"],"context":{"partner":"glycyrrhizin"}}
{"query":"glycyrrhiza glabra extract (low glycyrrhizic acid)","sources":["ddi-evidence"],"context":{"partner":"caffeine"}}
{"query":"衛署藥製字第011195號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第012684號","interactor":"midazolam"}}
```

| 原始研究 | 研究條件 | 可回答的問題 |
|---|---|---|
| [PMID 36328482](https://pubmed.ncbi.nlm.nih.gov/36328482/) | 14 名健康更年期及停經後女性，標準化 G. glabra 根萃取物，甘草酸低於 1%，每日兩次共兩週 | 同一批受試者補充前後，caffeine、tolbutamide、alprazolam、dextromethorphan 平均血清 AUC 均未見顯著變化。咖啡因達峰時間、tolbutamide 半衰期有小幅變化。不能據此宣稱等效或無風險 |
| [PMID 20393696](https://pubmed.ncbi.nlm.nih.gov/20393696/) | 16 名健康男性，glycyrrhizin 與安慰劑交叉比較，14 日後口服 midazolam | AUC 幾何平均比 0.77，90% CI 0.70–0.89。Cmax 比 0.83，90% CI 0.74–1.01，區間跨 1。摘要未列 glycyrrhizin 劑量 |
| [PMID 20350051](https://pubmed.ncbi.nlm.nih.gov/20350051/) | 18 名健康男性，依 CYP2C19 基因型分組。Glycyrrhizin 鹽錠與安慰劑交叉比較，第 15 日口服 omeprazole | 母藥濃度下降，sulfone 上升，5-hydroxyomeprazole 未見顯著改變。不可把母藥與代謝物的 AUC 比值當成母藥暴露比 |

三篇限摘要，未獨立覆核。製劑、受試者和探針皆不同，無法據此估算成分含量與誘導幅度的關係。台灣 011195 和 012684 分別登記每 mL 6 和 0.21 mg 甘草萃取物，兩者 glycyrrhizin_mg 皆空白。另有 19 張未解藥證共 25 列同碼，全部保留停止。

[隨包紀錄](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/ddi_batches/20261214-z09-licorice.json)保存查詢、PMID、摘要指紋及條件。[取證紀錄](audits/ddi-20261214-licorice-sources.json)記錄 PubMed Search MCP 0.12.0 的 unified_search 查詢，來源 pubmed，29 筆取前 18 筆，無擴展。fetch_article_details 核對 4 篇，排除 1 篇大鼠試驗。get_fulltext 對 36328482 未取得正文，另外兩篇只回傳 API 限制訊息。後續查正文與補充資料，核對製劑分析、劑量及各探針區間。研究條件不提供臨床劑量建議。

[固定分母差異](audits/ddi-20261214-licorice.json)為 121/128 → 121/128，原七組仍未連結。另增六組共三篇，合計 127/134 組，125 篇。[產品重播](audits/ddi-20261214-licorice-replay.json)驗證兩個查詢方向及跨製劑反例。[完整度門檻](audits/tw-20261214-completeness-r12-licorice.json)仍未通過。第 94 版台灣案例只更新頂層 ddi_snapshot，495 個案例均相同。以新指紋重播，[待辦](audits/ddi-20261214-licorice-queue.json)仍有 8 個終點及 7 組差異。

```sh
d=docs/architecture/audits
uv run --locked python scripts/ddi_licorice_replay.py .cache/tw/r12.db "$d/tw-profile-gaps-r4-v94.json"
uv run --locked python scripts/ddi_update.py audit .cache/before-licorice.json --through 20261214-z08-psychomotor
uv run --locked python scripts/ddi_update.py audit .cache/after-licorice.json --through 20261214-z09-licorice
uv run --locked python scripts/ddi_update.py diff .cache/before-licorice.json .cache/after-licorice.json .cache/compare-licorice.json
cmp .cache/compare-licorice.json "$d/ddi-20261214-licorice.json"
```

加上 `--captures .cache/p94` 可用原始 lit-0.json 與 more-0.json 核對第一行的搜尋與摘要。重新取得的結果另存比對。

## Hypericum

同為 Xa 抑制劑，能把 rivaroxaban 的研究數字拿來回答 apixaban 嗎？查詢兩組的 research、endpoint_scope 與 open_questions。兩筆都會列為 reported，只有前者連到特定萃取物的人體試驗。

```jsonl
{"query":"apixaban","sources":["ddi-evidence"],"context":{"partner":"st. john's wort"}}
{"query":"rivaroxaban","sources":["ddi-evidence"],"context":{"partner":"st. john's wort"}}
```

| 證據 | 可確認的範圍 | 不可推論 |
|---|---|---|
| [Eliquis 第 4.5 節](#endpoint-scope) | 聖約翰草列為強誘導劑範例，實測數值屬 rifampicin | 不可將該下降幅度給 apixaban 與聖約翰草 |
| [PMID 32959922](https://pubmed.ncbi.nlm.nih.gov/32959922/) | 12 位健康受試者口服 rivaroxaban 20 mg，特定萃取物兩週後與使用前的 AUC 幾何平均比 0.76，90% CI 0.70–0.82。Xa 抑制作用曲線下面積比 0.80，90% CI 0.71–0.89 | 藥物暴露、藥效與臨床事件各有不同終點，不能將數字轉給 apixaban |
| [PMID 30192025](https://pubmed.ncbi.nlm.nih.gov/30192025/) | 12 人完成序貫試驗，另有 macitentan 背景，摘要報告 rivaroxaban 的 AUC 與 Cmax 均減少 25% | 未合併估算。此研究保留在查核資料，未新增圖譜連結 |
| [PMID 30739325](https://pubmed.ncbi.nlm.nih.gov/30739325/) | 低 hyperforin 製劑 Ze 117 在 20 位健康受試者的探針試驗中未見相同的 CYP3A4 與 P-gp 誘導訊號 | 製劑及受測藥物不同，不能據此排除風險 |
| [PMID 32159869](https://pubmed.ncbi.nlm.nih.gov/32159869/) | 有 apixaban 微劑量，併用藥為 voriconazole、cobicistat 或單次 rifampicin | 單次暴露無法回答聖約翰草的持續誘導 |

[2026-12-14 檢索與逐篇理由](audits/ddi-20261214-hypericum.json)補充既有待辦的歷史說明。三次搜尋各限 40 筆，依工具回傳的 retrieval.tier 分類。120 筆去重後共 113 筆。核對全部 16 筆原查詢命中及 2 筆擴展結果的摘要，另 95 筆未逐篇審讀。這 18 筆中沒有可核對的配對試驗。仍須追查同組 Hypericum 製劑、hyperforin 含量、療程、併用藥、apixaban 劑量及途徑、採樣時間與 AUC、Cmax。保留 121/128 組研究連結、7 組缺口、8 項終點及 7 組差異。

重播使用 Git 工作樹。第一行只讀取凍結紀錄與內部圖譜。第二行另核對留存的五份 PubMed Search MCP 原始 JSON。第三行比較另一次搜尋。用 unified_search 逐一執行 searches 的 query、sources、limit 及 output_format，依次存為 lit-0.json 到 lit-2.json。原件另有兩次 fetch_article_details，PMID 順序及檔名見 details，均使用 JSON。新結果另存，原始回應不入庫。搜尋條件不同或來源失敗會停止。missing_from_window 只表示本次上限內未再出現。新增或排名變動須另審，程式不會修改圖譜。

```sh
uv run --locked python scripts/ddi_hypericum_replay.py
uv run --locked python scripts/ddi_hypericum_replay.py --captures .cache/p93
uv run --locked python scripts/ddi_hypericum_replay.py --compare .cache/new-hypericum
```

## Psychomotor

[047884 仿單選段](../curation.md#selected-sections)第 7 節明示尚無資訊，5.1.2 卻提醒 carisoprodol 與酒精、其他中樞抑制劑或影響精神的藥物併用可能有加成作用。查特定配對時須另讀研究。

```jsonl
{"query":"carisoprodol","sources":["ddi-evidence"],"context":{"partner":"oxycodone"}}
{"query":"21840651","sources":["ddi-evidence"],"context":{"system":"pmid"}}
```

[PMID 21840651](https://pubmed.ncbi.nlm.nih.gov/21840651/) 是 15 名健康受試者的隨機雙盲交叉研究。[原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC3240720/)第 2.1 至 2.4 及 3.1 至 3.2 節記錄安慰劑、兩種單藥與間隔 60 分鐘的合併條件。psychomotor_context 分開記錄先後順序與分析時間。分析採第二藥後 30 至 300 分鐘，排除第一藥後 30 和 60 分鐘。與安慰劑相比，合併條件下部分主觀效應增加，聽覺反應、數字符號替代與邏輯推理測驗表現下降。joint_response 表示合併條件下的觀察，沒有指定受影響藥物、推導協同係數、估計呼吸抑制率或判定個別產品效果。

[PMID 35160309 表 2、3](https://pmc.ncbi.nlm.nih.gov/articles/PMC8836664/)提供另一個問題的證據。047884 的 external_context 連結已收錄的成分研究，補上峰濃度原表。第 1 天 13 人，第 14 天 12 人，不能解讀為 13 組配對差值。

| Cmax 平均值 ± 標準差（ng/mL） | 第 1 天 | 第 14 天 |
|---|---|---|
| carisoprodol | 2579.82 ± 1214.05 | 2503.58 ± 730.08 |
| meprobamate | 2181.38 ± 605.49 | 5758.05 ± 1255.01 |

作者報告代謝物蓄積，原藥未見蓄積。仿單兩段敘述沒有區分這兩個量測對象。外部研究無法代替核准勘誤，也無法辨識仿單所述的 120 人試驗。

[圖譜差異](audits/ddi-20261214-psychomotor.json)原 127 組仍有 120 組連結研究，新增一組後 121/128，121 → 122 篇。原有 7 組未連結、8 項終點及 7 項差異繼續追蹤。用 ddi_update.py audit --through 20261214-z07-formulation 取得舊版，--through 20261214-z08-psychomotor 取得新版，再以 diff 比對。重建批次須使用 [批次](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/ddi_batches/20261214-z08-psychomotor.json)記錄的搜尋式及同版 PMC3240720.json。取件時 PubMed Search MCP 提供可讀全文，另取 Europe PMC XML 未成功。保留實際核對的章節文字指紋。

## Unnamed trial

衛署藥製字第047884號的[電子仿單](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第047884號)第 10.1(2) 節提及 120 人，比較 carisoprodol 與安慰劑。六類病況分別有 18、45、4、35、3、15 人，合計 120。這些是病況人數，不能視為分組人數。仿單稱兩組分別有 2/3 與 1/4 有效，沒有交代各組人數及「有效」的定義。保留原始分數，禁止據此回推有效人數或推論複方效果。

[檢索式、逐篇狀態及下一步](audits/tw-20261214-carisoprodol-trial-r12-v91.json)記錄 2026-12-14 的三次檢索，各取至多 40 筆，實得 40、40、24 筆，合併去重有 100 個 PMID。選出 10 篇追查，尚無一篇能確認，餘 90 筆沒有在此輪逐篇判定。

| 核對結果 | 篇數 | 後續動作 |
|---|---:|---|
| [PMID 4262210](https://pubmed.ncbi.nlm.nih.gov/4262210/) 摘要列 48 人，另有 butabarbital 組 | 1 | 排除這個對應，保留摘要指紋 |
| PMID 14074046、14001807 回報可取全文，實際只回傳存取限制訊息 | 2 | 依期刊與 DOI 尋找合法可讀版本 |
| 無摘要且未取得正文 | 7 | 依作者、刊名、年份及頁碼查原刊與引文 |

重查時將每筆 `searches` 的 query、sources、limit、output_format 交給 PubMed Search MCP 的 `unified_search`，與當日 PMID 清單比對。對選定的 PMID 用 `fetch_article_details` 核對書目及摘要，缺摘要者用 `get_fulltext` 檢視實際內容。新結果另存觀測時間與指紋。兩篇 Turek 署名的文章標題近似，僅憑書目無法判定是否共用受試者。取得可核對的正文後，須比對病況分布、受試人數、分組及終點，並追查仿單的引用關係。未確認前 `label.pmid` 維持空值。

## Tolton history

**六份仿單重述一組數字，能算幾篇原始研究？** 目前可確認的原始研究仍為零。衛署藥製字第047884號[六份文件的逐件紀錄](audits/tw-20261214-tolton-history-r12-v91.json)涵蓋當期頁、兩個歷史電子頁及三份 PDF。六份都有上節所列的六類人數、兩個分數及互相抵觸的積蓄敘述。未辨識出可連結原文的引文。資料庫保留原始研究數未知、未解差異與成分映射停止狀態。

| 文件 | 如何重查 | 劑型、單位與膠囊殼 |
|---|---|---|
| [當期](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第047884號)、[37198](https://mcp.fda.gov.tw/im_detail_1/衛署藥製字第047884號?item=37198)、[8706](https://mcp.fda.gov.tw/im_detail_1/衛署藥製字第047884號?item=8706) | 第 5.1.1(3)、10.1(2–3) 節。歷史連結同列更新時間依序為民國 115/11/02、113/08/19 | 第 1.1 節每粒 acetaminophen 350 mg 和 carisoprodol 175 mg。第 1.2 節將 026824、033670 放在一組，另列 060449。兩組均有明膠 |
| [檔名含 105-08-31](https://mcp.fda.gov.tw/insert/pdfcasefile/i_fe5c3dbc-c975-4517-97f5-83fda26cdd43) | 頁 1、3 可核證號 | 品名是膠囊，成分欄疑似「每碇含有」。保留 350 與 175 mg 的列示值，停止換算。可見硬空膠囊殼及明膠 |
| [檔名含 109-10-12](https://mcp.fda.gov.tw/insert/pdfcasefile/i_719d3b7e-2e29-41fa-9790-b0634d8c2369) | 頁 1、2 可核證號 | 每粒 350 與 175 mg。與前份都列出微晶纖維素 #101 和 #102 |
| [檔名含 110-09-01](https://mcp.fda.gov.tw/insert/pdfcasefile/i_e00d43e3-1121-40bc-8da4-1831b814d3ba) | 頁 2 可核證號 | 每粒 350 與 175 mg。頁 1 可見 Silcron G-100 與 Primojel，未見膠囊殼證號 |

三份 PDF 都按實際頁序查頁 1「作用」第 2、3 點及頁 2「注意事項」第 3 點。檔名和網頁更新時間無法確定核准生效日。僅能確認標示差異，不能指定供應商或認定實際換料。須再查原申請案引文、核准勘誤和空膠囊規格。

**重播方式**　按 [v66 清單](audits/tw-history-inventory-r11-v66.json)比對六份文件的 12 筆觀測，另核[後兩次當期頁](audits/tw-20261214-carisoprodol-trial-r12-v91.json)。逐一比對原件 SHA-256，變動另存。電子頁以 UTF-8 解碼、去掉 HTML 註解與標籤、還原字元實體並移除空白。由「1.1有效成分及含量」起，取至「1.3劑型膠囊劑」之前，再以 UTF-8 計算 SHA-256。八次電子頁觀測的這個區段相同。三份 PDF 各兩次原件指紋相同，共讀七頁影像，未獨立覆核。本表供來源追查，未改寫隨包資料。

## Formulation arms

[第 90 版](../curation.md#label-precautions)按每張藥證分開標示併用警語和原章節。產品仿單提及抗凝血劑，仍須另查特定成分、交互作用配對與原始研究。

[第 89 版驗收](../curation.md#reporting-signals)保留原配對並另查日本通報。自發通報不能當作新的直接交互作用證據。

本節第 87 版重播請用 `598606a`。第 88 版請依[當期指令](../curation.md#scanned-endpoints)核對相同的交互作用配對及新增的動物研究。

```jsonl
{"query":"衛署藥製字第046732號","sources":["tw-profile"],"context":{"interactor":"magnesium hydroxide"}}
{"query":"內衛藥製字第008544號","sources":["tw-profile"],"context":{"interactor":"probenecid"}}
{"query":"glyburide","sources":["ddi-evidence"],"context":{"partner":"magnesium hydroxide"}}
```

[PMID 1931470](https://pubmed.ncbi.nlm.nih.gov/1931470/) 的 formulation_arms 分別記錄兩個交叉試驗，各自對照水。以下數值僅用於辨識研究條件。

| glyburide 試驗 | 併用氫氧化鎂時的結果 |
|---|---|
| 微粒化 1.75 mg，7 人 | 吸收略快，吸收程度未見改變，沒有總 AUC 倍數。 |
| 非微粒化 2.5 mg，6 人 | 0 至 3 小時 AUC 為對照 5 倍，總 AUC 和 Cmax 各 3 倍。 |

台灣成分碼 6820600720 記載微粒化。不能轉用非微粒化研究的 3 倍，亦不能合併兩項試驗估算製劑差異或替代性。

[PMID 6851414](https://pubmed.ncbi.nlm.nih.gov/6851414/) 的 12 人交叉試驗中，併 probenecid 後 dyphylline 全身清除率由 173 降為 95 mL/kg/h，半衰期由 2.57 延長至 4.88 小時。這裡的清除率是全身數值，不能指定腎清除率或特定轉運蛋白。

[圖譜差異](audits/ddi-20261214-formulation.json)原有 118/125 組研究連結全數保留，新增兩組後為 120/127，119 → 121 篇。7 組缺研究連結、8 項終點、7 項差異待查。[重播](audits/tw-20261214-probes-r12-v87.json)包含 24 次直接查詢及 344 次藥證查詢。另見[不可歸因的合併療法](../curation.md#regimen-attribution)。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_probe_replay.py .cache/tw/r12.db .cache/p86/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v87.json" .cache/probes87.json
cmp .cache/probes87.json "$d/tw-20261214-probes-r12-v87.json"
```

## Tramadol

本節凍結重播使用 `de7f0f2`。

```jsonl
{"query":"衛署藥製字第056706號","sources":["tw-profile"],"context":{"interactor":"paroxetine"}}
{"query":"tramadol","sources":["ddi-evidence"],"context":{"partner":"escitalopram"}}
{"query":"衛署藥製字第027902號","sources":["tw-profile"]}
```

兩篇隨機雙盲交叉研究以 tramadol 加安慰劑為對照。讀取 claims[].studies[] 的 measurements，並以成分 endpoint_evidence.studies[] 內同一 PMID 的 observations 核對反應、族群及比較組。

| 併用研究 | 代謝物 (+)-M1 | 實驗性疼痛反應 |
|---|---|---|
| [paroxetine](https://pubmed.ncbi.nlm.nih.gov/15903129/)，研究 16 名健康 sparteine 廣泛代謝者 | AUC 降低 67%，相對地原藥 (+) AUC 上升 37% | 冷壓止痛反應減弱（p = 0.036），壓痛耐受閾值差異未達顯著（p = 0.278） |
| [escitalopram](https://pubmed.ncbi.nlm.nih.gov/19710642/)，15 名健康者完成 | AUC0–∞ 中位數由 2.75 降至 1.95 μmol·h/L（p = 0.0027） | 冷壓效應曲線下面積在 1 至 12 小時的平均數為 4,140 與 4,388 cm·s（p = 0.71） |

兩篇研究的統計量與時間窗不同。不能以 p 值推定哪種併用藥影響更大，亦不能宣稱未見顯著差異就代表安全。臺灣藥證只確認成分，不能推定產品曾受試。027902 另示範舊研究只列 PMID 的情形。

[固定差異](audits/ddi-20261214-tramadol.json)保留 116/123 組原有連結，擴充後 118/125 組，117 → 119 篇。7 組缺研究連結，8 項終點與 7 項差異仍待追查。[重播](audits/tw-20261214-probes-r12-v86.json)核對 20 次雙向配對查詢及 340 次藥證查詢，含 8 張藥證各 2 個新增配對。沿用表 4 與通報原件時可另加下節的 --table 及 --capture。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_probe_replay.py .cache/tw/r12.db .cache/p82/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v86.json" .cache/probes86.json
cmp .cache/probes86.json "$d/tw-20261214-probes-r12-v86.json"
```

## Dose strata

本節的第 85 版重播使用 d1a147f。

```jsonl
{"query":"chlorzoxazone","sources":["ddi-evidence"],"context":{"partner":"midazolam"}}
{"query":"31222796","sources":["ddi-evidence"],"context":{"system":"pmid"}}
{"query":"衛署藥製字第002573號","sources":["tw-profile"],"context":{"interactor":"midazolam"}}
```

[原文 2.1 節、3.3 節及表 4](https://pmc.ncbi.nlm.nih.gov/articles/PMC6783597/#bcp14040-tbl-0004)比較同一批 12 名健康志願者單用口服 midazolam 0.003 mg 與另外兩個條件。先前劑量遞增階段採兩組各 6 人，不能將該分母用於交互作用階段。

| 研究中的 chlorzoxazone | midazolam 觀察期間 AUC 幾何平均比 | 90% 信賴區間 | p |
|---|---:|---|---:|
| 0.1 mg 口服溶液 | 0.97 | 0.77–1.21 | 0.8525 |
| 500 mg 錠劑 | 2.50 | 2.09–2.98 | <0.0001 |

在 claims[].studies[] 按 PMID 取 oral_auc_strata。摘要及討論概述為兩倍，表 4 和 3.3 節為 2.50。保留 source_discrepancy，需核對摘要所指時窗或作者說明。不能自行視為四捨五入，也不能改報為外推至無窮大的 AUC。劑型與劑量同時變動，不推定安全閾值。[另一研究](https://pubmed.ncbi.nlm.nih.gov/11736864/)比較多種探針同時使用時的兩小時代謝物與原藥濃度比，不能用來裁定上述倍數。

同一成分亦可作為受影響的 CYP2E1 探針。[disulfiram 研究](https://pubmed.ncbi.nlm.nih.gov/8513656/)的清除率降至對照的 15%。[aspirin 研究](https://pubmed.ncbi.nlm.nih.gov/16397290/)口服清除率未見顯著差異。與[trimethoprim 和 thiamine](https://pubmed.ncbi.nlm.nih.gov/37151050/)一同建檔。[差異](audits/ddi-20261214-kinetics.json)保留原 112/119 組連結，擴大後 116/123 組，論文 112 → 117 篇，7 組仍無研究連結。原先 8 項終點和 6 項差異全部保留，新增表 4 差異。另列的[通報](#registry-signals)不併入。

[重播](audits/tw-20261214-probes-r12-v85.json)共 16 次直接雙向查詢與 324 次藥證查詢，包括先前 223 次及新增 22 張各三個配對、35 張各一個配對。可選擇加上 `--table /path/to/PMC6783597.html` 核對 2026-12-14 取得的 PMC 原件。程式比對完整指紋、PMID、DOI、表頭、分母、估值及信賴區間。原件變動須另行複核。藥證僅用於確認成分，不代表臺灣產品曾接受該試驗。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_probe_replay.py .cache/tw/r12.db .cache/p82/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v85.json" .cache/probes85.json
cmp .cache/probes85.json "$d/tw-20261214-probes-r12-v85.json"
```

## Registry signals

同一個問題，三種能回答的範圍。先查[臺灣複方的成分](../curation.md#ingredient-endpoints)，再按配對或文獻鍵找直接資料。

```jsonl
{"query":"衛署藥製字第001535號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}
{"query":"noscapine","sources":["ddi-evidence"],"context":{"partner":"warfarin"}}
{"query":"19282895","sources":["ddi-evidence"],"context":{"system":"pmid"}}
{"query":"17875192","sources":["ddi-evidence"],"context":{"system":"pmid"}}
{"query":"10.1111/j.1365-2125.2007.03018.x","sources":["ddi-evidence"],"context":{"system":"doi"}}
{"query":"source_discrepancy","sources":["ddi-evidence"],"context":{"system":"signal"}}
```

| noscapine 配對 | resolution | Agent 可引用的觀察 |
|---|---|---|
| losartan、omeprazole | reported | [人體代謝探針](#noscapine)比值，分開看尿液與血漿。 |
| warfarin | case_signal_only | registry_signals 有疑似通報，沒有相應的定量配對主張。成分欄另有體外模型。 |
| midazolam | unknown | 本版查無相符資料。先核對名稱和條件，再查原文。不能推論安全。 |

後兩列均回傳 partial。查看每個成分的 ddi[].result，不能以空的 claims 或整個複方的狀態判定安全。單藥檢索會分頁，請沿 next_cursor 讀完。DOI 命中通報用 doi_match.registry_pmids。登錄資料另以 registry_sha256 固定版本，舊版 through 查詢不會帶入後補的通報。

### SWEDIS

[PMID 17875192 正文與表 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC2291222/#tbl1)記載截至 2006 年 12 月瑞典 SWEDIS 接獲 8 件疑似併用通報。作者歸為出血 1 件、INR 升高 7 件，只有 4 件有追蹤。表 1 第一列原始指標為 Thrombotest，不可當成直接測量的 INR。PRR 11.9（95% 信賴區間 4.1–34.4）描述通報比例。缺少暴露人口分母，無法計算發生率、風險倍數或推定因果。

同一筆 INR 7.2，正文首段列第 6 天，表 1 第 6 列寫第 5 天。保留 discrepancy 的 narrative 和 table，禁止選擇其一或平均。部分通報另涉及其他用藥或多項處置。需追查原通報或勘誤，以及 [PMID 18303135](https://pubmed.ncbi.nlm.nih.gov/18303135/) 的原文與病例重疊。尚未取得該篇摘要或原文，不能按標題加總。

### RELIS

[挪威期刊原文第 2 段](https://tidsskriftet.no/2009/03/brev-til-redaktoren/noskapin-og-warfarin-en-potensielt-farlig-interaksjon)記載 RELIS Øst 在 2008 年收到 1 件、2009 年另有 3 件。只有首件明列 INR 大於 8，其他三件沒有逐筆數值。第 4 段引述的瑞典研究不列入挪威件數。兩地沒有可用的共同暴露分母。用 PMID 19282895 可單查挪威資料，無法據此解決瑞典的時序差異。

2026-12-14 按 DOI 回查 PMID 18303135 與 19282895，兩次 get_fulltext 都回傳 fulltext_available=true，但 content 是相同的 35 位元組存取限制提示（SHA-256 `91bed26ba5197a0af0bc82f57bfdf9ffc2aec38691a55ad840bf0019ab65d8a0`），沒有正文段落。原刊前者 HTTP 403，須另取合法館藏或作者版本。後者 HTTP 200，核對 DOI、日期及原文後才收錄。遇到缺文或權限提示時停止抽取，保留失敗原因，不能以命中旗標、標題或他文轉述替代原件。

本次由 PubMed Search MCP 0.12.0 找到瑞典研究 PMCID。get_fulltext 取得的 XML 只有書目，依單篇公開頁面取件指引核對正文與表格。僅隨包發送結構化觀察、來源指紋和限制，未獨立覆核。兩篇原始通報及一項時序差異另列，原圖譜的 119 組、112 篇、8 項終點及 6 組差異維持原分母。勿將兩項體外預測當作實測結果。

### Replay registry queries

此段重播使用 `009786d` 與 2026.12.14.84.1 證據包、同版 r12 與 TFDA 43。重播 8 次雙向查詢和 223 次藥證查詢（39 張各 4 次，另 67 張原料分析各 1 次）。只核對原有觀察。另加 `--capture /path/to/PMC2291222.html /path/to/RELIS.html` 可逐項比對本機原件，頁面指紋異動須重新覆核。未提供原件時只重播查詢。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_probe_replay.py .cache/tw/r12.db .cache/p82/verified/tfda-43.csv "$d/tw-profile-gaps-r4-v84.json" .cache/probes84.json
cmp .cache/probes84.json "$d/tw-20261214-probes-r12-v84.json"
```

[重播紀錄](audits/tw-20261214-probes-r12-v84.json)保留群組與資料指紋。藥證查詢命中成分只支持成分層級的資料連結，不能宣稱該複方曾納入研究。

## Noscapine

```jsonl
{"query":"noscapine","sources":["ddi-evidence"],"context":{"partner":"losartan"}}
{"query":"omeprazole","sources":["ddi-evidence"],"context":{"partner":"noscapine"}}
```

兩個配對來自[同一組 12 名健康受試者](https://pubmed.ncbi.nlm.nih.gov/20668444/)。noscapine 期間尿中 losartan/E3174 比值為基線的 4.9 倍，血漿 omeprazole/5-hydroxyomeprazole 比值為 3.6 倍。比值上升支持 CYP2C9、CYP2C19 受抑制。不能當成暴露量、臨床療效或出血風險的倍數。glucosamine 為另一處置期。

[臺灣藥證](../curation.md#ingredient-endpoints)的 endpoint_evidence 可另查[48 人口服液劑比較](https://pubmed.ncbi.nlm.nih.gov/38809387/)，以及 [PMID 24046330](https://pubmed.ncbi.nlm.nih.gov/24046330/) 與 [PMID 20233183](https://pubmed.ncbi.nlm.nih.gov/20233183/) 的 warfarin 外推結果。基因型、抑制模型及總濃度或游離濃度都會改變預測。沒有用模型預測建立人體 warfarin 配對。[瑞典](#swedis)及[挪威通報](#relis)另列。未查得配對不能解讀為沒有交互作用。

[差異](audits/ddi-20261214-probes.json)固定 117 組仍連結 110 組，加入兩個探針配對後共 112/119 組，論文 111 → 112 篇。PMID 20668444 同時支援成分與交互作用，跨表統計需去重。[追查清單](audits/ddi-20261214-actions-probes.json)保留八個終點和六組差異。

## UFH

### Verify UFH cohorts

用 PubMed Search MCP 0.12.0 的 EuropePMCClient.get_fulltext_xml 取得 PMC10054854 和 PMC7280006，將字串原樣寫入本機 .cache/ufh/ 下同名 UTF-8 XML 檔（如 PMC7280006.xml）。原件不入庫。在 Git 或解開的原始碼套件中執行以下指令。

```sh
uv run --locked python scripts/ddi_ufh_replay.py .cache/ufh
```

只核對這兩份已閱原文。工具依 PMID 與 SHA-256 驗證原件，核實兩份表 1、方法與結果段落，再與配對查詢傳回的結構化數值比對。以第一篇三個藥物組加總核對樣本總數，以第二篇配對後的持續用藥組核對原文各藥人數。輸出按 PMID 分列，不能用來自動判定因果或套用至其他論文。原文異動或分母不合時停止，先比對版本再重審。

從[消融案例](#ablation)查到 apixaban 與 heparin 後，按 PMID 比對同一研究的給藥、分母與事件。兩篇都明示術中使用未分段肝素（UFH）。沒有可比較的未加 UFH 組，也沒有足以確認出血當時兩藥仍有作用的資料。

| 原文位置 | 能回答的問題 | 禁止的推論 |
|---|---|---|
| [36983237](https://pmc.ncbi.nlm.nih.gov/articles/PMC10054854/)，表 1、2.1、3.6 | 單中心回溯研究共 40 人，當晨服 apixaban 的 20 人中，1 人術後發生軟顎出血。 | 全麻探查不能直接視為已依 ISTH 分級。 |
| [32528566](https://pmc.ncbi.nlm.nih.gov/articles/PMC7280006/)，表 1、2.4、2.6、3.1、3.4 | 配對後持續用藥組 136 人中 41 人使用 apixaban，30 日追蹤有 1 例穿刺處假性動脈瘤列為重大出血。 | 同組另一例重大出血為 rivaroxaban。六例輕微出血未按藥物列出。手術日換用 dabigatran 的人不計入 41 人。 |

查詢時保留兩種終點，不能合算成 2/61。2026-12-14 用 PubMed Search MCP 擴大檢索，消融式命中 39 筆，重疊式命中 10 筆，可能重複。[批次原件](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/ddi_batches/20261214-z02-ufh.json)保存搜尋式和兩篇原文的指紋。另查到的 [29021846](https://pmc.ncbi.nlm.nih.gov/articles/PMC5634723/) 停當晨劑量，[31624510](https://pmc.ncbi.nlm.nih.gov/articles/PMC6786984/) 間隔至少 24 小時，[34196416](https://pmc.ncbi.nlm.nih.gov/articles/PMC8364723/) 表 3 為凝血時間，均未當成持續用藥的出血資料。

[本批差異](audits/ddi-20261214-ufh.json)為 109 → 111 篇，固定 110/117 組連結。[待追查](audits/ddi-20261214-actions-ufh.json)保留八個終點和六組差異。[完整度](audits/tw-20261214-completeness-r12-v83-ufh.json)仍未達標。台灣藥證成分對照維持 1,231/1,402。[重播指紋](audits/ddi-20261214-ufh-replays.json)記錄 495 個藥證案例及四份交互作用報告的前後 SHA-256。重播與舊版僅差指定欄位中的圖譜指紋，沿用原報告。在 `0c7aded` 用下列指令核對藥證輸出，應符合第一筆 replay_sha256。

```sh
uv run --locked python scripts/tw_profile_replay.py .cache/tw/r12.db .cache/ufh-cases.json
sha256sum .cache/ufh-cases.json
```


```sh
uv run --locked python scripts/ddi_update.py audit .cache/ufh-before.json --through 20261214-z01-ablation
uv run --locked python scripts/ddi_update.py audit .cache/ufh-after.json --through 20261214-z02-ufh
uv run --locked python scripts/ddi_update.py diff .cache/ufh-before.json .cache/ufh-after.json .cache/ufh.json
cmp .cache/ufh.json docs/architecture/audits/ddi-20261214-ufh.json
```

## Ablation

用 `{"query":"衛部藥輸字第026124號","sources":["tw-profile"],"context":{"interactor":"heparin"}}` 查 r12。沒有台灣索引時，用 `{"query":"apixaban","sources":["ddi-evidence"],"context":{"partner":"heparin"}}`。兩路都會找到六篇文獻並保留 `partial`。DOI 指向單篇論文，配對仍會帶回其他研究，請依 PMID 讀取對應的 `studies`。

| 原始研究 | 可引用的結果 | 停止條件 |
|---|---|---|
| [AXAFA-AFNET 5，表 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC6110196/#ehy176-T3) | 持續使用 apixaban 與維生素 K 拮抗劑的消融組分別為 318、315 人。BARC 2–5 出血各 20、25 人，ISTH 重大出血各 10、14 人。 | 分派的是口服抗凝策略，兩組方案均要求房間隔穿刺前或緊接其後給肝素。自隨機分派起算，勿將死亡、中風或出血的複合終點各 22、23 人當成出血人數，勿合計兩套定義。 |
| [31104262，摘要](https://pubmed.ncbi.nlm.nih.gov/31104262/) | 非隨機、持續口服抗凝、術中靜脈肝素、術末逆轉。重大出血在 apixaban 組 1/157，warfarin 組 2/102。 | 無顯著差異不證明等效。61 人是影像子群。兩篇出血研究核對範圍內都未明示肝素類型。 |
| [28735423，摘要](https://pubmed.ncbi.nlm.nih.gov/28735423/) | 明示未分段肝素（UFH）。apixaban 17 人對 rivaroxaban 73 人，抗 Xa 與凝血活化指標方向不同。 | 無分組出血計數。不可移用另兩篇事件數，也不可推定零事件。 |

PubMed Search MCP 0.12.0 於 2026-12-14 執行 `unified_search`，來源 pubmed，各限 12 筆。第一式 20 筆取 12，第二式精確命中 3 筆，排除另 9 筆擴大結果。

```text
(apixaban[tiab] AND (heparin[tiab] OR UFH[tiab]) AND ablation[tiab] AND (bleeding[tiab] OR hemorrhage[tiab]))
(AXAFA-AFNET[tiab] AND apixaban[tiab] AND ablation[tiab])
```

[收錄批次](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/ddi_batches/20261214-z01-ablation.json)保留後續檢索、題名未命中警告、摘要與全文指紋。改以 PMID、DOI 及作者查得結果論文，經 Europe PMC XML 核對 Methods 和 Table 3。28130378 僅為設計，29021846 研究停晨劑後殘餘濃度，28846806 術日中斷，均不併入持續治療組。初次查詢未取得後兩篇可複核的 XML，後續已查到 29021846 原文。

[固定分母差異](audits/ddi-20261214-ablation.json)為 106 → 109 篇，110/117 組有連結，七組仍缺。另有八個終點及六組差異，清單有重疊。下一步查明實際 UFH 重疊時段、期內出血人數及同時暴露分母。估算肝素增加的風險還需要適當對照。

```sh
uv run --locked python scripts/ddi_update.py audit .cache/prior.json --through 20261214-xanthine-trials
uv run --locked python scripts/ddi_update.py audit .cache/next.json --through 20261214-z01-ablation
uv run --locked python scripts/ddi_update.py diff .cache/prior.json .cache/next.json .cache/ablation.json
cmp .cache/ablation.json docs/architecture/audits/ddi-20261214-ablation.json
```

### Verify Table 3

使用 PubMed Search MCP 0.12.0 的 EuropePMCClient.get_fulltext_xml 取得 PMC6110196，將回傳字串以 UTF-8 原樣寫成 .cache/PMC6110196.xml。原文不入庫。於 Git 或解開的原始碼套件執行以下指令。

```sh
uv run --locked python scripts/ddi_ablation_replay.py .cache/PMC6110196.xml
```

程式先比對收錄的 XML SHA-256 與 PMID，再讀取表 3 的組別。只取複合終點分數的分母 318、315。分別檢查兩組樣本數與 633、BARC 2–5 與 45、ISTH 與 24 的加總關係，並比對查詢結果的六項數值。來源更新、欄序改變、重複列或缺少其中一定義均須停止並另版核對。此工具只檢驗表格，暴露時窗仍須查讀研究方法。其他四份案例重播輸出保留在 Git 與文件網站，重播程式隨原始碼發行。

## Aciphex

用 `{"query":"digoxin","sources":["ddi-evidence"],"context":{"partner":"rabeprazole"}}`，或以 r11 查 `{"query":"衛署藥輸字第009714號","sources":["tw-profile"],"context":{"interactor":"rabeprazole"}}`。讀取 `regulatory_reviews[0].dose_conflict.history`。這是美國仿單的研究條件沿革，不能外推台灣仿單、臨床劑量或採樣時間。

2026-12-14 由 [Drugs@FDA](https://api.fda.gov/drug/drugsfda.json?search=application_number:NDA020973) 的 NDA020973 索引重取兩次，資料更新日為 12 月 11 日。33 筆申請中，20 筆附有 Label，13 筆未附。20 份 PDF 兩次指紋均一致。按申請核准日期排序，版本號碼不一定遞增。核准日不能代替實際生效日。

| 核對範圍 | 已確認 | 仍須停止 |
|---|---|---|
| [1999 原版 p.12](https://www.accessdata.fda.gov/drugsatfda_docs/label/1999/20973lbl.pdf)至 [2014 SUPPL-35 p.5](https://www.accessdata.fda.gov/drugsatfda_docs/label/2014/020973s035204736s005lbl.pdf) | 12 份載明 digoxin AUC 和 Cmax 分別增加 19% 和 29%。其中 2001 SUPPL-8 p.4 比對掃描原頁。 | 這些段落未給出 digoxin 維持量。另有 2005 SUPPL-20 病人說明書，不據此判斷研究條件。 |
| [2016 SUPPL-33 p.19](https://www.accessdata.fda.gov/drugsatfda_docs/label/2016/020973s033lbledt.pdf)至 [2023 SUPPL-43 p.21](https://www.accessdata.fda.gov/drugsatfda_docs/label/2023/020973s043lbl.pdf) | 7 份明列 16 名健康成人、穩態、Cmax 與 AUC(0–24) 分別增加 29% 與 19%。研究條件中的維持量與 2026 年 SPL 文字一致。 | 與 FDA 試驗紀錄仍相差十倍。相同數字不能確認同一試驗，重複刊載不能當成七次驗證。 |

第一次在這批文件讀到該維持量是 2016-04-04，無法證明首次變更日。[SUPPL-35 核准函](https://www.accessdata.fda.gov/drugsatfda_docs/appletter/2014/020973Orig1s035,204736Orig1s005ltr.pdf)列維生素 B12 缺乏及 mycophenolate mofetil，[SUPPL-33 核准函](https://www.accessdata.fda.gov/drugsatfda_docs/appletter/2016/020973Orig1s033,204736Orig1s003ltr.pdf)列錠劑與撒劑仿單分拆、重排與禁忌修訂。兩函明示核准於發函日生效，均未解釋維持量。下一步查 SUPPL-33 送審仿單修訂對照、申辦者原報告與 digoxin 濃度測量定義。維持 `same_trial=null`、`unresolved` 和 `do_not_infer_dose`。

[收錄資料](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/ddi_aciphex.json)逐檔記錄提交編號、日期、SHA-256、URL、PDF 頁碼及判讀。將兩次原始索引分別放入本機 .cache/aciphex 下的 first、again 目錄，命名 index.json。同目錄依 URL 最後一段存放該次的 20 份仿單及兩份核准函 PDF，僅用 HTTPS。安裝 Poppler 的 pdftotext 後執行以下命令。掃描件和病人說明依原件指紋辨識，異動須重新讀頁。新批次以另一目錄及觀測日期存檔，使用 `--output` 另存候選，不能覆寫原件。

```sh
uv run --locked python scripts/ddi_label_history.py .cache/aciphex --observed 2026-12-14
```

## Current follow-up

[研究編號追查](audits/ddi-20261214-study-ids.json)記錄 2026-12-14 兩次 PubMed 查詢。P08124 和 E3810-A001-102 的原檢索各回傳零筆。自動擴大後改以 OR 連接詞項，分別回傳 11 筆及 10 筆，只要命中單一藥名也可能入列。這批結果無法確認研究身分，亦無法排除研究存在。

在 PubMed Search MCP 呼叫 `unified_search`，使用紀錄的 `arguments` 和每筆 `query`。分開核對 `broadening.attempts` 的原查詢與擴大查詢，再核對每筆文章的 `retrieval.broadened`。指紋對應當次儲存的 UTF-8 回應，重查結果會隨索引變動。新命中先核對研究編號、受試組、藥物與測量終點，另存日期及差異。

- P08124 須找到 simvastatin 或其酸型實測組，其他 statin 的暴露量不能移用。
- E3810-A001-102 須核對申辦者原報告與標示沿革。維持量相差十倍，採樣點仍不明，保留差異並停止劑量推論。

[本次追查清單](audits/ddi-20261214-actions-licorice.json)以[原始搜尋待辦](audits/ddi-20261214-licorice-queue.json)為基線，逐一重播 15 組配對的雙向查詢。先讀 actions 內的來源、剩餘問題或停止條件及 next_step，再回查同一配對的原始 reason 與搜尋紀錄。九組有補充資料，六組依搜尋紀錄追查。消融研究已計入搜尋紀錄，8 項終點與 7 項差異仍未解。

| 後續證據 | 組數 | 判讀例 |
|---|---:|---|
| 藥審報告 | 4 | conivaptan 與 digoxin 已取得試驗表，仍須確認 048 的採樣與濃度定義 |
| 來源適用範圍 | 2 | boceprevir 與其他 statin 的測量不能替代 simvastatin |
| 病例 | 1 | simvastatin 與 voriconazole 的病例沒有發生率分母 |
| 藥動學表格 | 2 | edoxaban 與 itraconazole 的數值衝突仍在，禁止回填比值 |
| 原始查證紀錄 | 6 | apixaban 與 heparin 仍須確認實際同時暴露與出血事件分母 |

```sh
uv run --locked python scripts/ddi_update.py follow-up docs/architecture/audits/ddi-20261214-licorice-queue.json .cache/actions.json
cmp .cache/actions.json docs/architecture/audits/ddi-20261214-actions-licorice.json
```

輸出使用新檔名。來源清單和本機圖譜不一致、結果截斷、雙向資料不同或衝突消失時停止。新搜尋批次需另行建立 review-queue 並比較差異，保留歷史清單。藥審、表格、病例及範圍資料各自固定來源指紋。這份衍生清單保留在 Git，可由原始碼發行包重建。


## Endpoint scope

以 `{"query":"衛署藥製字第043151號","sources":["tw-profile"],"context":{"interactor":"boceprevir"}}` 或 `{"query":"simvastatin","sources":["ddi-evidence"],"context":{"partner":"boceprevir"}}` 查詢。看 `endpoint_scope.rows` 的 claim、basis、sources 及 stop。來源版本以原件 SHA-256 識別，觀測日 2026-12-14，未確認生效日留空。歷史歐盟文件不代表台灣現行許可或供應。

- [初審第 35 頁](https://www.ema.europa.eu/en/documents/assessment-report/victrelis-epar-public-assessment-report_en.pdf)列出研究承諾。[異動 II/0005 第 14–15 頁](https://www.ema.europa.eu/en/documents/procedural-steps-after/victrelis-epar-procedural-steps-taken-scientific-information-after-authorisation_en.pdf)記載 2012-07-31 決定，新增 simvastatin、lovastatin 禁忌。P08124 所列 statin 為 atorvastatin 及 pravastatin。不可把承諾當作試驗結果，也未據此將論文與 P08124 確認為同一試驗。
- 查 `apixaban` 與 `st. john's wort`。[Eliquis 2.5 mg 第 10–11 頁](https://www.ema.europa.eu/en/documents/product-information/eliquis-epar-product-information_en.pdf)的類別警語無法提供此配對的個別測量。第 4.5 節所述 AUC、Cmax 約降 54%、42% 限 rifampicin，查詢名為 rifampin。另依 PMID 26749408 區分口服及靜脈途徑。
- 查 `{"query":"23529734","sources":["ddi-evidence"],"context":{"system":"pmid"}}`。[表 2 與 5](https://pmc.ncbi.nlm.nih.gov/articles/PMC3716144/)呈現併用與單用的模型幾何平均比及 90% 信賴區間。Atorvastatin AUC∞、Cmax 比為 2.32、2.66，摘要為 2.3、2.7，[Victrelis 第 14 頁](https://www.ema.europa.eu/en/documents/product-information/victrelis-epar-product-information_en.pdf)記載增加 130%、166%。保留各來源精度。Pravastatin 的單用與併用人數在 AUC∞ 各為 6、7 人，在 Cmax 各為 10、9 人。方法段第 2 至 7 天與摘要的 7 至 10 天不一致。未納入反向影響或推算劑量。

[登錄查核](audits/ddi-20261214-registry.json)保存七條完整查詢、指紋與命中組別。NCT07838987、NCT06899061 的 rabeprazole 與 digoxin 分屬不同組，NCT02297126 評估基因檢測方案。三筆均無登錄結果。另查 P08124 零筆。PubMed Search MCP 對 PMID 12901036 回報完成，但正文僅為公開 API 存取提示，未採用。零命中不能否定試驗存在。原待辦保留，優先讀取 `open_questions[].scope_update` 的後續行動。

[11 次重播](audits/ddi-20261214-scope-v80.json)涵蓋五組雙向與台灣藥證。範圍資料從 0 增至 5 組，原圖譜仍有 110/117 組連到 PMID，八項終點與六組差異未解。歷史批次不套用此層。

```bash
uv run --locked python scripts/ddi_scope_replay.py .cache/tw/r12.db .cache/scope.json
cmp .cache/scope.json docs/architecture/audits/ddi-20261214-scope-v80.json
```

加上 `--captures DIR` 時依 `ddi_scope.json` 的 sources.file 存放四份 PDF 與一份 HTML。用 pdftotext 及原表核對，原件變更須重新審閱。

## Caffeine

以 `{"query":"衛署藥輸字第025057號","sources":["tw-profile"],"context":{"interactor":"ciprofloxacin"}}` 重播[熱龍案例](audits/ddi-20261214-caffeine-v80.json)。原先只找到 FDA 的 CYP1A2 抑制劑與受質角色，現在可追溯咖啡因人體研究。既有路徑保留，無法僅由路徑認定個人因果。其餘四項化學成分結果皆為 unknown，七項藥材及浸膏未評估。改用衛署藥輸字第025415號風龍時整證停止。

| 研究 | 觀察 | 解讀限制 |
|---|---|---|
| [3480885](https://pubmed.ncbi.nlm.nih.gov/3480885/) | 12 名健康男性，咖啡因總清除率在 ciprofloxacin 與 enoxacin 期間各降 33%、78%，ofloxacin 期未見明顯改變 | 組內觀察未提供組間顯著性或等效界限 |
| [1319876](https://pubmed.ncbi.nlm.nih.gov/1319876/) | 12 名健康志願者，安慰劑及 ciprofloxacin 期咖啡因 AUC 各 31.8、77.8 mg·h/L。作者報告 temafloxacin 期未見改變 | 未列後者 AUC 估計值，不補零 |
| [2729942](https://pubmed.ncbi.nlm.nih.gov/2729942/) | 10 名男性，咖啡因 AUC 由 16.3 至 25.9 µg·h/mL，轉換成 paraxanthine 延遲 | 反向作用及臨床意義未確定 |
| [12908854](https://pubmed.ncbi.nlm.nih.gov/12908854/) | 24 名志願者，部分量測的性別差異在體重校正後未達顯著 | 不推定體重為唯一原因 |

2026-12-14 透過 PubMed Search MCP 的 unified_search 取得 12 筆，fetch_article_details 核對五篇摘要。[2177401](https://pubmed.ncbi.nlm.nih.gov/2177401/) 彙整實驗與既有報告建立模型，未作為獨立人體組別。摘要與資料轉錄未獨立覆核。研究用量不能作為劑量建議或特定產品的臨床結論。

`{"query":"ciprofloxacin","sources":["ddi-evidence"],"context":{"system":"compare","partner":"ofloxacin","axis":"study"}}` 僅列同研究、同探針、同終點、同對照且雙向指定的組別。換成 ofloxacin 對 temafloxacin 無共同試驗可比。先看 `kinetic_arm.observation`，no_apparent_change 表示摘要未見明顯變化，reported 只表示有研究。不得外推全類藥物、判斷安全或推薦替換。

[差異](audits/ddi-20261214-xanthine.json)維持 106/113，新增四組後 110/117，研究 102 → 106 篇。[14 個待辦](audits/ddi-20261214-xanthine-queue.json)逐項未變，七組未連結見差異檔。[完整度](audits/tw-20261214-completeness-r12-v80.json)仍未通過。批次按完整檔名字典序套用。pack 拒絕排入已發布批次之前的檔名及缺少對應組別的比較。

```bash
uv run --locked python scripts/ddi_caffeine_replay.py .cache/tw/r12.db .cache/caffeine.json
cmp .cache/caffeine.json docs/architecture/audits/ddi-20261214-caffeine-v80.json
uv run --locked python scripts/ddi_update.py audit .cache/caf-old.json --through 20261214-warfarin-trials
uv run --locked python scripts/ddi_update.py audit .cache/caf-new.json --through 20261214-xanthine-trials
uv run --locked python scripts/ddi_update.py diff .cache/caf-old.json .cache/caf-new.json .cache/caf-diff.json
cmp .cache/caf-diff.json docs/architecture/audits/ddi-20261214-xanthine.json
```

可附加 `--captures SEARCH DETAILS` 以本機原始輸出核對查詢、命中順序、文章識別與摘要指紋。僅收錄來源欄位與結構化觀察。

## Packaged evidence

Git 工作區保留獨立 JSON。[資料套件](../release-alpha2.md#evidence)的 sdist 與 wheel 內的 DDI 檔案改存於 pharmacy_evidence.v5.xz。Agent 使用的查詢格式不變。開發工具若原先直接開啟安裝目錄中的資料檔，改用以下介面讀取。原始位元組含換行，計算指紋前不得重排 JSON。

```python
from pharmacy_mcp.infrastructure.storage.tw_profile_archive import (
    ddi_batch_names, read_batch,
)

initial = read_batch("ddi_evidence.json")
for name in ddi_batch_names():
    payload = read_batch(name)
```

ddi_batch_names 按檔名字典序回傳含 ddi_batches/ 的相對路徑，沿用歷史批次指紋順序。路徑、批次 ID 與來源檔名必須一致。禁止未列入的目錄、重複項與壓縮檔外的混合資料。發行時由暫存 Git 原件逐一核對兩包的檔名及 SHA-256。仍須另建台灣產品索引。

## DOI

`{"query":"10.18773/austprescr.2012.040","sources":["ddi-evidence"],"context":{"system":"doi"}}` 以裸 DOI 精確查詢，忽略大小寫。`doi_match` 列出本頁確實命中的 PMID 或個案文獻 DOI。`research` 保留同配對的 PMID 研究脈絡，例如查 10.1007/s00228-010-0975-2 僅 21191575 直接命中。未收錄的 DOI 不能推論沒有研究。

[澳洲期刊原文](https://doi.org/10.18773/austprescr.2012.040)第 88 頁報告 simvastatin 與 voriconazole 併用後出現橫紋肌溶解。作者提出 CYP3A4 假說。單篇個案報告無法確立因果或估計風險，亦未測得 simvastatin 或酸型暴露比值。只收錄公開文獻的結構化訊號。期刊 HTML 與 PDF 核對事件和限制，Crossref 只核書目，合計一篇。尚未獨立覆核。

[實查四個入口](audits/ddi-20261214-case-replay.json)包含 `{"query":"衛署藥製字第043151號","sources":["tw-profile"],"context":{"interactor":"voriconazole"}}`。原配對有仿單警示，現在 `research_status=case_report_only` 並有 `case_reports`。原查核歷史保留，`open_questions[].case_updates` 列出後續問題。此為成分配對證據，不能推定特定台灣產品效應。比對時同時使用主圖譜指紋及 `case_sha256`。

2026-12-14 以 PubMed Search MCP unified_search 限 PubMed 查 `"10.18773/austprescr.2012.040"[AID]`，另以作者 Doran E 和兩個成分標題詞查詢，每次上限 12 筆，未核實此文 PMID。題名跨庫搜尋亦有來源失敗，不推論未收錄。PMID 26502771 的終點方向不同。原有 7 組缺 PMID 中，此次新增的 DOI 個案文獻涵蓋 1 組。PMID 仍為 106/113 組，8 個未解終點和 6 組差異保留。

```bash
uv run --locked python scripts/ddi_case_replay.py .cache/tw/r12.db .cache/case-replay.json
cmp .cache/case-replay.json docs/architecture/audits/ddi-20261214-case-replay-v80.json
```

若有同一版原件，可在第一行末加 `--captures 目錄`。從 ddi_case_reports.json 的 html、pdf、metadata 取得原件，依序命名 aust.html、aust.pdf、crossref.json。使用 pdftotext 核對頁面。檔案指紋變更時停止並重新核實，勿覆寫舊收據。


## Warfarin INR

[實際重播](audits/ddi-20261214-inr-product.json)使用 `{"query":"衛部藥輸字第027129號","sources":["tw-profile"],"context":{"interactor":"warfarin"}}`。七項查詢中，acetaminophen 從 unknown 變為 reported，六項仍未知。Bezoar Bovis 只記錄登記材料。直接查 `{"query":"acetaminophen","sources":["ddi-evidence"],"context":{"partner":"warfarin"}}` 可回查四篇摘要及各自的 SHA-256。

`ddi[].study_scope` 列出每日研究量與可核實的產品標示一日量。六錠共 900 mg，與下列四項試驗的任一研究組別都不同。每錠或每克資料無法確認每日量時回傳 null。同量也不代表相同暴露或已證實的產品效應。研究條件不可當作建議劑量，INR 是凝血指標，不能從這些數字估計出血機率或認定較低劑量安全。

| PMID | 已穩定使用 warfarin 的隨機安慰劑對照研究 | 可核實終點 |
|---|---|---|
| [21191575](https://pubmed.ncbi.nlm.nih.gov/21191575/) | 45 人，平行組，10 日，每日 2 或 3 g | 平均最大 INR 升幅 0.70、0.67，與安慰劑比較各 P=0.01。第 3 日達顯著 |
| [15752384](https://pubmed.ncbi.nlm.nih.gov/15752384/) | 11 人，雙盲交叉，每期 14 日，每日 4 g | 平均最大升幅 1.04 對 0.20，平均最高值 3.47 對 2.61 |
| [17145598](https://pubmed.ncbi.nlm.nih.gov/17145598/) | 20 人，雙盲交叉，14 日，每日 4 g | 平均最高 INR 3.45 對 2.66。因子 II、VII、IX、X 活性降低。干擾合成酵素是研究假說 |
| [17461702](https://pubmed.ncbi.nlm.nih.gov/17461702/) | 36 人，雙盲平行組，每日 2 或 4 g，原訂四週，提前終止 | INR 高於個人治療上限至少 0.3 者，兩組合併為 13/24，安慰劑 2/12 |

兩篇交叉研究是否有樣本重疊尚未核實。不要合併試驗人數。2026-12-14 以 PubMed Search MCP 0.12.0 的 unified_search 限 PubMed 查 `warfarin AND (acetaminophen OR paracetamol) AND INR AND randomized`，上限 12 筆。僅對四筆直接命中以 fetch_article_details 取得完整摘要並核對，未獨立覆核或查核全文。若保有兩份 MCP JSON，可在重播指令末尾加入 `--captures 搜尋檔 詳細資料檔`。摘要原文留在本機。

[新增差異](audits/ddi-20261214-inr.json)保留原有 105/112 組，加入新配對後為 106/113 組，研究由 98 增為 102 篇。[未解待辦](audits/ddi-20261214-inr-queue.json)仍為 8 個終點和 6 組差異。原有 460 例中只有 010588 比較案例的 PMID 清單增加上述四篇。固定的 FDA 與藥動學表格仍以 `load_graph("20261214-revisit", with_layers=True)` 重播。每次載入均以當時的檔案順序重算該版指紋，新圖譜指紋另含後續批次。

```bash
uv run --locked python scripts/ddi_inr_replay.py .cache/tw/r12.db .cache/inr-product.json
cmp .cache/inr-product.json docs/architecture/audits/ddi-20261214-inr-product-v80.json
uv run --locked python scripts/ddi_update.py audit .cache/inr-before.json --through 20261214-revisit
uv run --locked python scripts/ddi_update.py audit .cache/inr-after.json --through 20261214-warfarin-trials
uv run --locked python scripts/ddi_update.py diff .cache/inr-before.json .cache/inr-after.json .cache/inr-diff.json
uv run --locked python scripts/ddi_update.py review-queue .cache/inr-queue.json --through 20261214-warfarin-trials
```

## FDA 審查報告與未解終點

2026-12-14 在 112 組固定配對中，105 組有 PMID，7 組沒有。8 組指定終點仍未全解，其中 4 組有審查報告表格，另 6 組差異保留。[14 組重查式與候選 PMID](audits/ddi-20261214-regulatory-search.json)只供查找。其餘未解原因沿用前次判讀，搜尋命中不構成新的判讀。FDA 摘錄按人工核對的表格建檔，尚未獨立複核，未收錄個人資料或原檔。

| 查詢與試驗 | 可核對的資料 | 停止條件 |
|---|---|---|
| conivaptan + digoxin，011、048 | 表 20 單次試驗用比值，表 21 穩態用對照百分比。048 的 AUC0–24 為 143%（90% CI 135–151%），與仿單增加 43% 相符 | Cmin 和未指明時點的血清濃度分列。未確認同一原試驗，不外推靜脈 conivaptan |
| rabeprazole + digoxin，E3810-A001-102 | 第十冊表 1、2 的原始均值、標準差及變化量，結論列 AUC0–24 增加 19%、Cmax 增加 29% | 仿單與試驗維持量不同，檢體名稱亦有差異，禁止推定劑量 |
| ranolazine + digoxin，CVT 3011 | 健康男性，第 7、14 日原尺度的兩組比值及 90% CI | 僅限血漿終點，不取最接近 150% 的比值回填血清濃度 |
| ranolazine + digoxin，CVT 3021 | 第 14 日對第 8 日，D、E 組內分別比較，未列區間時為 null | 血漿 AUC 與峰值均無法確認仿單血清濃度的來源。不能從組內比值推斷應錯開給藥 |
| dronedarone + simvastatin，INT 4880 | 表 144 分開母藥及酸型的暴露 | 不能推定肌病發生率 |

以 `{"query":"digoxin","sources":["ddi-evidence"],"context":{"partner":"conivaptan"}}` 查詢。先讀 `open_questions[].regulatory_update` 的剩餘問題，再查 `regulatory_reviews[].trials[].contrasts` 和原表。歷史查核保留在 reason 和 trace。`percent_of_reference` 以對照為 100，`increase_percent` 直接記錄增幅，`ratio` 以對照為 1。各比較的 n 為組別人數，實際參數人數依表註。approval_date 是 NDA 核准日，非試驗日期或台灣生效日。保存結果時一起記錄 snapshot 和 regulatory_sha256。

### 查證一個看似吻合的數值

[固定八組指定終點](audits/ddi-20261214-human-pk.json)中，能讀到 FDA 人體藥動學表格的配對由 3/8 增為 4/8，試驗由 4 增為 6。仍有 8 組終點未全解、6 組原研究差異及 7 組未連結 PMID 配對。這次的劑量衝突是另行追蹤的來源差異。未將 FDA 試驗算為新 PMID。保留原始 `reason` 與檢索紀錄，請以 `regulatory_update.remaining` 讀取後續查核。

```jsonl
{"query":"digoxin","sources":["ddi-evidence"],"context":{"partner":"rabeprazole"}}
{"query":"衛署藥輸字第009714號","sources":["tw-profile"],"context":{"interactor":"rabeprazole"}}
{"query":"ranolazine","sources":["ddi-evidence"],"context":{"partner":"digoxin"}}
```

- [Aciphex 審查報告第十冊](https://www.accessdata.fda.gov/drugsatfda_docs/nda/99/20973_Aciphex_clinphrmr_P10.pdf)第 132–136 頁（PDF 8–12），16 名健康男性。第 135 頁表 1、2 依原表收錄為 `trials[].period_results`，每個陣列依序是平均值、標準差。藥物組 9 人、安慰劑組 7 人。兩組變化量的檢定和研究藥組自身的百分比不同。保留原表的變化量，不以已四捨五入的均值相減。
- [Digoxin 仿單第 7.2 節](https://api.fda.gov/drug/label.json?search=id:20347bf0-6858-4d38-b1f6-8ec210d2bb1a)記錄 AUC 增幅 19%，數值可與第 136 頁結論比對。另一欄為血清濃度，未說明採樣點。不能只因 29% 相同便認定為 Cmax。第 133 頁檢測方法寫血清，第 134 頁描述圖表時寫血漿。PMID 12901036 是處方轉換研究，不以此試驗替它補值。
- 第 132 頁試驗條件與 [Aciphex 第 3 版第 12.3 節](https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=1eb38279-0237-4967-be7a-c53a826c1138)的 digoxin 維持量記載相差十倍。`regulatory_reviews[].dose_conflict` 保留原始記載和定位，`open_questions[].regulatory_update.stop` 為 `do_not_infer_dose`。兩個網站呈現同一份 SPL，不能當作獨立佐證。不得用研究數字或台灣產品規格推定用量、療效或給藥安排。
- [Ranexa 審查報告](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2006/021526_s000_Ranexa_BioPharmr.pdf)第 206–210 頁（PDF 257–261）為 CVT 3011。健康男性每組 8 人。第 14 日 Cmax 為對照的 145.5%，AUC0–24 為 159.5%。取原尺度，不混入對數轉換列。CVT 3021 的心衰竭患者按各組前後比較。兩試驗不能合併推算個人暴露或血清濃度。

### 重播原件與增量

執行 `uv run python scripts/ddi_regulatory_replay.py` 離線重播雙向查詢。另可指定私有目錄，從 openFDA `https://api.fda.gov/drug/drugsfda.json?search=products.brand_name:Multaq&limit=5` 依序代入 Multaq、Ranexa、Vaprisol、Aciphex，保存為各品牌名加 `-nda`。按套件 `ddi_regulatory.json` 和 `ddi_regulatory_20261214.json` 的 index_url 與 url 保留 HTML 及 PDF 原檔名。按增量的 `dose_conflict` 取得 openfda 與 dailymed 原件，存為 `Aciphex.json` 和 `Aciphex.xml`，另備上述 digoxin 仿單為 `digoxin.json`。將目錄傳入腳本或設定 PHARMACY_VERIFY_REVIEW_DIR 供 DDI 暫存測例核對核准記錄、目錄及 PDF 雜湊。檔案核對無法替代逐表判讀。結構化資料由 Agent 核對，未獨立覆核。增量綁定原監管檔 SHA-256 及 DDI 快照。新 `regulatory_sha256` 依序雜湊原檔與增量位元組，舊游標須重新查詢。

```bash
uv run --locked python scripts/ddi_regulatory_replay.py .cache/reviews --report .cache/human-pk.json
cmp .cache/human-pk.json docs/architecture/audits/ddi-20261214-human-pk.json
```

藥品查詢層對每個配對回答三件事。哪個成分或代謝物影響哪個路徑、哪個終點在什麼條件下改變，以及資料能支持到哪裡。文獻探索交給 PubMed Search MCP。圖譜保存能檢驗特定主張的來源關係，使用者不必為每次查詢重新搜尋文獻。

## 何時追到原研究

| 問題 | 最適合的來源與處理方式 |
|---|---|
| 特定產品在某地區如何標示 | 保留該地區仿單、版本、生效日與章節。研究不能代替主管機關的標示 |
| 哪些成分是受質、抑制劑、誘導劑 | 保留主管機關的角色分類、註腳、作用實體與來源座標。相同路徑只產生候選 |
| 作用是直接抑制、代謝物介導或藥效加成 | 優先比對原始體外實驗、人體探針試驗和機制研究。模型另列 |
| AUC、Cmax 或 INR 變化多大 | 回查受試族群、給藥途徑、時間、對照、量測對象與單位。仿單明載值可註明來源先收錄，未比對研究時不得稱為已獨立驗證 |
| 臨床結果、矛盾訊號或高風險警示 | 另查相應終點的試驗、觀察研究及系統性回顧。辨別無顯著差異、證據不足與等效性。不得用體外活性或替代終點推算臨床事件 |

若仿單有參考文獻，先比對作者、年份、題名、DOI 或 PMID 與研究條件。只有確認原始引用關係才能稱為「仿單引用」。自行找到的研究標為獨立支持、其他終點或模型。未公開的廠商試驗可能沒有 PMID，保留仿單錨點及未連結狀態。摘要不足時由有權限的維運者回查全文及表格。文獻庫、PDF、OCR、版本核對與審閱屬於內部建檔流程，不要求查詢宿主安裝這些工具。

## Agent 直接查詢

2026-12-14 的[增量](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/ddi_batches/20261214-recheck.json)保留兩個新檢索式、觀測日與候選 PMID。PubMed Search MCP 查 apixaban 與 UFH 同時暴露及出血取得 5 筆，查 digoxin 與兩種巨環類抗生素的途徑及清除取得 13 筆。無截斷，檢索詞仍會限制結果。PMID 41232561 討論轉藥檢驗干擾，42261490 是序貫治療病例，均未作為出血率證據。PMID 9296239 僅查摘要，作為有腎功能不全背景的 clarithromycin 與 digoxin 個案訊號。不能由病例估計發生率或判定腎清除機轉。PMID 12362931 的靜脈總腎清除和 12848773 的口服暴露、非腎絲球腎清除分別保留。未重查的另外 11 對維持原觀測日期。

[差異](audits/ddi-20261214-recheck.json)顯示 112 對中 105 對已連研究，91 → 92 篇。[待辦](audits/ddi-20261214-queue.json)依終點或訊號分類，類內依最後查詢日期升冪排序。linked_pmids 是配對層面的關聯，未必支持待查終點。excluded_or_uncertain_leads 只供查核。原始批次不變。現行批次模型要求後續再查保留同一未解類別，若要正式結案或改類，需另建可追溯的裁決紀錄及相應版本。

```bash
uv run --locked python scripts/ddi_update.py review-queue .cache/review-queue.json --through 20261214-recheck
```


查詢 `{"query":"apixaban","sources":["ddi-evidence"],"context":{"partner":"heparin"}}` 時，PMID 38803134 描述轉換治療時的檢測干擾。它無法提供刻意併用未分段肝素的出血率。即使有研究連結，仍回傳 `partial`。低分子量肝素 enoxaparin 的證據不能補這個缺口。

`open_questions` 列出配對最近一次再查紀錄中的 scope、reason、next_step、批次與觀測日。endpoint 指缺指定終點，signal 指待解研究差異。兩者分開計數。指定配對時每頁保留停止原因，其他查詢只彙整當頁 claims，去除重複配對。清單空白只表示未列待查事項。研究歧異仍以 uncertainty 及各主張的 signals 判讀。台灣藥證查詢保留 `ddi[].result.open_questions`。

明確指定 `ddi-evidence`，使用本機隨套件提供的基線、比較群組與增量 JSON。無外部連線。英文名稱不分大小寫，保留鹽型、組合、立體異構物和代謝物差異。台灣商品名應先經 `tw-graph` 核對實際成分，尚未完成自動跨語言對照。

```jsonl
{"query":"clopidogrel","sources":["ddi-evidence"],"context":{"partner":"repaglinide"}}
{"query":"omeprazole","sources":["ddi-evidence"],"context":{"partner":"clopidogrel"}}
{"query":"CYP2C8","sources":["ddi-evidence"],"context":{"system":"pathway","role":"inhibitor"}}
{"query":"25377242","sources":["ddi-evidence"],"context":{"system":"pmid"}}
```

- 預設 `system=drug`。配對查詢保留原本作用方向，另找同一路徑的調節者與受質。兩者都是受質不建立影響關係。查精確 `pathway` 可跨藥查機制。`role` 限制只查分類，為 `inhibitor`、`inducer` 或 `substrate`，不能和 partner 或 PMID 共用。CYP3A 和 CYP3A4 分列，OATP1B 和其亞型亦分列。
- 讀取 `data.provider_results["ddi-evidence"]`。`claims` 為有來源的配對主張，`labels` 含美國版本，`studies` 依配對連至 `research` 的 PMID、DOI 和查核層級。`research_status=not_linked` 僅說明本庫缺連結。PMID 反查會保留同一主張的其他研究，須按各自的 `relation` 解讀。
- `roles` 為 FDA 表列角色，`paths` 為兩條角色關係構成的假說。讀取 `entity` 與 `role_source.notes` 的適用條件。`reported` 表示此查詢有配對紀錄，其中也含類別列舉、風險或可能性陳述。`mechanism_only` 只表示有路徑或角色，`unknown` 表示本庫未命中。各狀態均不能判定病人安全或直接調整治療。
- `counts` 與 `resolution` 描述整個查詢，來源僅列本頁。按主張、路徑、角色依序分頁。保持原條件，在 `context.cursor` 傳入 `next_cursor`。結果截斷或只有機制時回傳 `partial`。與模擬工具及舊版 28 組本機警示規則各自獨立。

## 例子與反例

1. [Tornio 等人](https://pubmed.ncbi.nlm.nih.gov/24971633/)的研究同時涵蓋健康受試者 repaglinide 的暴露量、clopidogrel 代謝物對 CYP2C8 的體外抑制與 PBPK 推估。這三者分開保存。FDA 表中的原藥分類與代謝物試驗強度不可互換。
2. [OCLA](https://pubmed.ncbi.nlm.nih.gov/18206732/) 的血小板反應指數與 [COGENT](https://pubmed.ncbi.nlm.nih.gov/20925534/) 的心血管複合終點回答不同問題。COGENT 提前結束，心血管事件 HR 0.99，95% CI 0.68–1.44，無法排除有臨床意義的差異。
3. [Rifampin 與 apixaban](https://pubmed.ncbi.nlm.nih.gov/26749408/) 的口服、靜脈結果需分開。[Ketoconazole 和 diltiazem](https://pubmed.ncbi.nlm.nih.gov/25377242/) 在同文不同試驗，不能共用一個比值。Diltiazem 這筆只引研究，未將它歸給 apixaban 仿單。
4. Digoxin 仿單第 7.2 節的濃度與 AUC 分列。特定配對的分子機制若未確立，就不自動填入 P-gp。

## 資料來源及覆蓋率

2026-12-13 建檔，全部待獨立覆核。這份圖譜無法代表市場或所有可能配對。

| 資料單位 | 本批 |
|---|---:|
| [FDA 表 1](https://www.fda.gov/drugs/drug-interactions-labeling/healthcare-professionals-fdas-examples-drugs-interact-cyp-enzymes-and-transporter-systems)，2026-05-29 | 245 列，244 個名稱，含複方和其他物質 |
| 角色關係 | 418 條，涵蓋 17 個路徑名稱，含 203 抑制、56 誘導、159 受質 |
| [openFDA](https://open.fda.gov/apis/drug/label/) 美國仿單 | 6 個指定版本，2021 至 2026，含一份 sitagliptin/metformin 複方 |
| 配對與主張 | 基線 75 組、86 筆。增量後共 107 組、118 筆 |
| 原始論文 | 84 篇，涵蓋 99 組配對。82 篇限摘要，2 篇另核對指定全文表格 |

原始表格的同一名稱可有多列。以不含表頭的資料列及包含名稱欄的欄號定位，皆從 1 起算。註腳 2 排除 bupropion 原藥的敏感受質分類。註腳 19、21 限於 S-warfarin、ACT-333679。保留 rifampin 單次使用對轉運蛋白的限制。使用本機保存之該版 FDA 網頁執行 `python scripts/ddi_roles.py PAGE.html NEW.json`，表格雜湊改變即停止，重新檢查當版註腳及欄位。仿單主張由開發者逐條編碼，文件識別碼、版本與章節保存在 `ddi_evidence.json`。

基線 5 篇的文獻搜尋使用 PubMed Search MCP 0.12.0 的 `unified_search`，PubMed 與 Europe PMC，單次上限 5，部分 Europe PMC 請求逾時。檢索字串為 `clopidogrel repaglinide CYP2C8 Tornio`、`apixaban rifampin pharmacokinetics Vakkalagadda`、`apixaban ketoconazole diltiazem Frost`、`clopidogrel omeprazole OCLA Gilard`。用 `fetch_article_details` 核對入選 PMID 的題名、DOI 與摘要。摘要雜湊取回傳文字 UTF-8 位元組。此為定向查核，沒有進行系統性回顧。未收錄全文。

## 原始研究追溯與衝突

[20261213-p0](https://github.com/u9401066/pharmacy-mcp/blob/089fabb672beaf8495249188f70757649e5b87aa/src/pharmacy_mcp/data/ddi_batches/20261213-p0.json) 收錄 151 筆相關檢索紀錄、79 篇新論文與 113 筆研究觀察。PubMed Search MCP 0.12.0 先以成分標題與摘要欄位搜尋，再用別名、作者、機制、研究設計及類別補查。每筆保留查詢式、日期、上限、命中 PMID、總數與警告。上限以外的結果未窮盡。Europe PMC 補查有逾時，未將失敗視為陰性結果。以 PubMed 摘要及另取的 [PMC8761715 表 1 至 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC8761715/) 和 [PMC8851583 表 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC8851583/) 核對。保留 SHA-256、PMID、可得的 DOI 及表格定位，不隨套件散布摘要和全文。

| 原 70 組的查核結果 | 組數 |
|---|---:|
| 有關聯原始研究，至少一筆支持所查終點 | 39 |
| 有關聯研究，但僅有其他條件、個案、關聯、機制或其他結果 | 23 |
| 原研究尚未核實 | 8 |

[後續批次](https://github.com/u9401066/pharmacy-mcp/blob/089fabb672beaf8495249188f70757649e5b87aa/src/pharmacy_mcp/data/ddi_batches/20261213-study.json) 另補基線已有文獻的 ketoconazole 與 apixaban，分列同向但前處理時間不同的兩次試驗。

另有 32 組新配對，由研究觀察建檔，其中 3 組未見顯著改變。不可據此斷言等效或無風險。原 70 組固定追蹤，後續擴充不改寫這個分母。

| 待補配對 | 下一步 |
|---|---|
| apixaban × heparin | 區分未分段肝素與 enoxaparin，區分抗 Xa 活性與出血 |
| apixaban × St. John’s wort | 查 apixaban 專屬研究，避免外推 rivaroxaban |
| boceprevir × simvastatin | 查監管試驗報告，排除只有其他 statin 的研究 |
| conivaptan × digoxin | 找出原始暴露量表與試驗條件 |
| digoxin × rabeprazole | [PMID 12901036](https://pubmed.ncbi.nlm.nih.gov/12901036/) 缺可核對摘要，待查全文 |
| digoxin × ranolazine | 循二手資料追原始試驗與審查報告 |
| dronedarone × simvastatin | 核對肌肉相關臨床結果的個別藥物與族群 |
| simvastatin × voriconazole | 確認受影響的藥物，排除反向個案 |

`ddi-evidence/3` 的 `trace` 用批次及檢索 ID 回指檢索紀錄。`lead_pmids` 僅供追查。`research_scope=pair` 表示同配對的研究可能與某一則仿單主張的終點或方向不同。依各筆 `relation`、`locator`、`design`、`endpoint` 解讀。`section_checked` 表示至少一篇另核對指定段落，不能外推整個配對均曾全文覆核。新建研究配對以 `coadministered` 與 `affected` 標記併用和量測對象。

```jsonl
{"query":"discordant_results","sources":["ddi-evidence"],"context":{"system":"signal"}}
{"query":"captopril","sources":["ddi-evidence"],"context":{"partner":"digoxin"}}
{"query":"midazolam","sources":["ddi-evidence"],"context":{"system":"compare","axis":"role"}}
{"query":"apixaban","sources":["ddi-evidence"],"context":{"system":"compare","axis":"study","partner":"rivaroxaban"}}
```

定量圖譜的三種 `signal` 共 7 組。結果不一致 `discordant_results` 有 3 組，研究條件有別 `context_difference` 有 2 組，同一來源內的數值待釐清 `source_discrepancy` 有 2 組。查詢有未解差異時回傳 `partial` 和 `uncertainty=unresolved`。其餘標為 `not_assessed`，未宣稱一致。依配對去重，同一訊號可能出現在不同仿單終點。

例如 captopril 與 digoxin 併用七天，[NYHA IV 的 8 人研究](https://pubmed.ncbi.nlm.nih.gov/11471775/) 報告 digoxin 峰濃度增加，[NYHA I–II 的 12 人研究](https://pubmed.ncbi.nlm.nih.gov/1711623/) 未見顯著變化。疾病嚴重度、樣本量與基線暴露是待檢驗的變因。單靠兩篇摘要無法證實效應修飾。另一例 itraconazole 與 edoxaban，表格和結果段的比值疑義仍未解，本批保留方向並暫缺比值。

## 比較能力的界線

`system=compare` 可省略 `partner` 尋找研究候選，指定時只比較這兩個成分。省略 `axis` 時列出兩種依據。`comparisons` 每列保留兩端，按研究優先與名稱排列。同一成分可有多個比較條件。命中回傳 `partial` 和 `comparison_only`，無命中為未知。

- `role` 比對精確路徑。相同角色為 `same_role`，同路徑抑制與誘導為 `opposite_modulation`。兩端的強度、作用實體和註腳分列。midazolam 和 triazolam 都是 CYP3A 敏感受質，單憑這點不能判定彼此有交互作用。
- `study` 限 [明列的試驗組別](https://github.com/u9401066/pharmacy-mcp/blob/089fabb672beaf8495249188f70757649e5b87aa/src/pharmacy_mcp/data/ddi_comparisons.json)，依相同併用藥與試驗條件並列 AUC。首批 3 篇研究，24 個不分順序的比較情境。以 [PMID 34273071](https://pubmed.ncbi.nlm.nih.gov/34273071/) 為例，健康受試者在短期 fluconazole 與微劑量試驗中，rivaroxaban 的 AUC 比值 1.27，apixaban 未見顯著變化。各自與對照比較的顯著性，無法證明兩藥間具統計差異，也不能推算常規劑量的出血風險。
- 未支援療效排序、化學相似度或替代處方。後續須分辨成分、作用標的、作用方式、適應症、劑型、給藥途徑及病人條件。ATC 可供尋找候選。

## 本機增量建檔

用新目錄保存每輪輸出。在 repo 根目錄以 uv 執行，網路依賴只用於維運的收集步驟。沿用 NCBI_EMAIL 及 NCBI_API_KEY，僅送公開藥名與文獻檢索條件。

```bash
uv run --locked python scripts/ddi_update.py audit .cache/ddi/next/before.json
uv run --locked python scripts/ddi_update.py plan .cache/ddi/next/search.json --scope gaps
uv run --no-project --with pubmed-search-mcp==0.12.0 python scripts/ddi_update.py collect .cache/ddi/next/search.json .cache/ddi/next/lit
```

1. `plan` 支援 `gaps`、`signals`、`all`。可用 `--add-pairs pairs.json` 附加二元素陣列清單。新文獻用 `--since YYYY-MM-DD` 篩 PubMed 入庫日期，與前輪重疊取樣。定期不加日期回查補登、更正及撤稿。每式預設 20 篇，上限 100 篇。總數超限時拆分檢索式或時間窗。不得宣稱已搜盡。
2. `collect` 同輪同式可續跑。重試有錯的項目，保留查詢警告。新一輪改用新目錄以免沿用舊快取。查核原始研究設計、途徑、對照、條件和終點。同篇不同試驗要拆開。保留反例及待解變因。不要上傳原文或私有內容。
3. 參照批次的 `decisions` 內容建立 `review.jsonl`，每行一組。指定 `pair`、`searches`、`findings`。無可核實研究時用空陣列與 `gap`，可附 `lead_pmids`。新配對須有 `new=true` 與一筆 `primary_source`，依併用藥、量測藥排列。引用表格時該筆另加 `pmc_file` 如 `PMC8761715`，XML 存在 lit 上層。訊號以 `signal.contexts` 對應本批已查核的 PMID，同時列出變因和仍未解的問題。
4. `pack` 只寫新檔。以下使用示例批號，實作時換成按日期及檔名字典序接續的批號。核對 PMID、文獻類型、表格定位與雜湊，內容與因果解讀仍須獨立核實。若文獻識別或雜湊衝突就停止查核，保留舊版。研究結果不一致時並列觀察。既有訊號持續保留，尚無自動解除機制。
5. 重啟長駐服務以載入新版本。比較兩份 audit 的固定配對、終點關聯、未解訊號及新配對。`pairs_by_relation` 可重疊。檢查變更後暫存本批與必要反例，依 AGENTS.md 跑本機 hook。無自動上架或定時寫入。

```bash
uv run --locked python scripts/ddi_update.py pack .cache/ddi/next/lit .cache/ddi/next/review.jsonl src/pharmacy_mcp/data/ddi_batches/20261214-p0.json
uv run --locked python scripts/ddi_update.py audit .cache/ddi/next/after.json
git hook run pre-commit
```

### 第二輪固定分母稽核

[20261213-update](https://github.com/u9401066/pharmacy-mcp/blob/089fabb672beaf8495249188f70757649e5b87aa/src/pharmacy_mcp/data/ddi_batches/20261213-update.json) 再查全部 8 個原始缺口與 6 組未解差異。14 個查詢各取前 40 篇以內，截斷與零命中均不能排除其他文獻。新增 7 篇研究、5 組配對，共 112 組、123 則主張、91 篇研究。原 107 組的研究連結由 99 變成 100。加上新增配對後共 105 組。仍無研究連結的 7 組與已有研究但缺出血終點的 apixaban × heparin 分列。[更新差異](audits/ddi-20261213-update.json) 保存逐項原因及下一步。

[PMID 38803134](https://pubmed.ncbi.nlm.nih.gov/38803134/) 觀察抗 Xa 檢驗干擾，不推定併用出血風險。另有 [PMID 20724802](https://pubmed.ncbi.nlm.nih.gov/20724802/) 的細胞實驗可區分大環內酯對 digoxin 原藥及代謝物的作用。這也不足以解釋不同給藥途徑的人體差異。回查時同時讀取 trace 的 follow_up、各篇 relation 與 signals。

```bash
uv run --locked python scripts/ddi_update.py audit .cache/old.json --through 20261213-study
uv run --locked python scripts/ddi_update.py audit .cache/current.json --through 20261213-update
uv run --locked python scripts/ddi_update.py diff .cache/old.json .cache/current.json .cache/delta.json
uv run --locked python scripts/ddi_update.py plan .cache/follow.json --scope follow-up
```

## 第四期補查

[逐組差異](audits/ddi-20261214-revisit.json)及[待辦](audits/ddi-20261214-revisit-queue.json)接續 20261214-recheck。PubMed Search MCP 檢索另 11 組，命中 68 筆，未截斷。限定詞仍可能漏掉未索引資料。新增六篇僅核對摘要，研究總數 92 → 98，原 112 組仍有 105 組有研究。新增資料不能用於解除其他終點的停止條件。

| 可重播查詢 | 新增 PMID | 保留的限制 |
|---|---|---|
| captopril + digoxin | 3524169、7971502 | 雙盲濃度、另組開放試驗清除率與 NYHA II 男性資料不合併 |
| clopidogrel + esomeprazole | 25891840、23474843、31660706 | CYP2C19 分層、VASP-PRI、LTA、無 PPI 或 famotidine 對照分列。未顯著不代表等效 |
| rosuvastatin + warfarin | 22149769 | 健康人穩態 INR，不換算一般病人出血率 |

2026-12-14 用 PubMed Search MCP 的 get_fulltext 依 PMID 追查 clopidogrel 與 esomeprazole 的[六份原始研究](audits/ddi-20261214-esomeprazole-access.json)。不使用登入工作階段，六次皆回傳 partial，取得全文段落 0 篇。CORE 兩次限流、四次逾時，其他來源亦有存取限制。這是本輪取件結果，無法判定研究是否提供個別分層表。後續按 DOI 追查合法開放的作者稿或試驗附錄，逐一核對 CYP2C19 分層、對照、採樣時點及檢測方法。保留原研究差異。

2026-12-14 以 PubMed Search MCP 查 `warfarin AND rosuvastatin AND ("INR" OR "international normalized ratio") AND (initiation OR maintenance OR cohort OR randomized)`，限 12 筆。五筆原查詢命中中，32533893、16133549、16027403 已連結。28808886 題名以 obeticholic acid 為研究主體，不能憑兩藥同列認定併用。[40448807](https://pubmed.ncbi.nlm.nih.gov/40448807/) 摘要以 IWPC 資料研究劑量預測，未提供開始 rosuvastatin 前後的個人配對 INR、劑量調整及抗凝穩定度，仍保留差異。

```bash
uv run --locked pharmacy-query warfarin --source ddi-evidence --context-json '{"partner":"rosuvastatin"}'
uv run --locked python scripts/ddi_update.py review-queue .cache/revisit.json --through 20261214-revisit
```

遇到 PubMed 無摘要、僅見綜述或僅有模型，改追仿單的試驗編號、監管審查表與合法原文。來源類型不可互換。例如 PMID 12901036 的處方轉換研究缺可核實摘要，ACIPHEX 的健康人穩態資料不能代替它。
