# Pharmacy MCP · 給 AI Agent 的藥品證據工具

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/Model_Context_Protocol-server-00695C.svg)](https://modelcontextprotocol.io/)
[![FHIR R4/R5](https://img.shields.io/badge/FHIR-R4%20%7C%20R5-E34A6F.svg)](https://hl7.org/fhir/)
[![License](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Documentation](https://img.shields.io/badge/docs-GitHub_Pages-00897B.svg)](https://u9401066.github.io/pharmacy-mcp/)

![Pharmacy MCP 以單一受控查詢路由至 FHIR、公共 API 與組織知識](docs/assets/pharmacy-mcp-hero.svg)

Pharmacy 協助 Agent 從台灣商品與藥證找到實際成分，沿著作用機制追到原始研究，判斷哪些問題有證據、哪些仍有爭議。Plugin 使用 MCP SDK，與 CLI、Python 共用查詢及證據規則。

**1.0.0 已凍結三工具契約。** 自動交接藥證前須接入[宿主核對](docs/agent-plugin.md)。研究資料包有[獨立散布限制](docs/release-candidate.md#rights)。目前為本機建置。

[四宿主同步實測](docs/agent-evaluation.md#ga-hosts)重跑 24 次交接都符合預期。共用本機模型在圖片反例提出 8 次錯誤選擇，交接程式全數攔下。首輪 Cline 冷啟動達請求上限，紀錄一併保留。安裝 Plugin 不會自動攔截宿主後續回答。

**先查一個問題。** 例如把 `{"intent":"interaction","query":"clopidogrel","context":{"partner":"warfarin"}}` 交給 `query_pharmacy`。[Plugin 操作表](docs/agent-plugin.md#agent-routes)提供[外觀候選](docs/appearance.md)、身分核對、商品、藥證、抗生素初篩、交互作用、健保碼和 [TW Core 藥品編碼](docs/fhir.md#local-coding)八條本機捷徑。Plugin 只列三個工具，進階查詢指定來源。直接啟動伺服器仍提供 32 個工具。

[台灣用藥量調查](docs/atc3.md)以 2025 全年含包裹支付的申報量排序，保留 188 個 ATC 第三級與 459 個候選席次，缺額另列。 C10A 首批核讀 9 篇 PubMed 摘要，加入 10 組可查詢配對。 A10B 與 C01A 另增 12 對，保留 digoxin 峰值矛盾。
[代表品項核對](docs/architecture/atc3/identity-114.json)查得 440 個唯一證號對照，428 席有仿單連結，仍須確認版本與適用性。
查 silodosin 與 ketoconazole 可比較[兩組 FDA 劑量試驗](docs/atc3.md#s35-fda)。六組藥對的審評資料獨立呈現，未加計期刊涵蓋率。

若查詢回傳 `role_scope=endpoint_only`，方向只適用於研究終點，不依藥名順序指定受影響藥。可[重播文獻收件](docs/atc3.md#s44-access)區分權限提示、預覽及另行核實的全文。

[按 PMID 去重核讀研究方法](docs/atc3.md#s45-methods)。可加用[摘要重疊檢查](docs/atc3.md#s46-overlap)，先辨識不同 PMID 可能重複報告同批受試者的情形。離線清單會辨識既有預覽、取文限制及編號衝突。搜尋用詞不會建立成分別名。

查 `pasireotide` 與 `metformin` 可核對[血糖升高效應與 FDA 第 21 表的組間比值](docs/atc3.md#s62b)。用 `lookup AB47003221` 區別靜脈化療和膀胱內灌注。

**322/459 席**已有至少三位研究夥伴，至少一位有 348 席。以藥名、PMID 4555715 或 DOI 查 [stanozolol 與 phenformin](docs/atc3.md#u98)。兩治療組差異未達顯著，不能據此推定等效。

[典藏說明查核](docs/atc3.md#v02)會分開截斷文字、無摘要提示與缺少識別碼的紀錄。

[核對日文檢索席次](docs/atc3.md#v07)。Hymecromone 應歸 A05A-2。

[重播日文期刊檢索](docs/atc3.md#v05)，查閱新增 681 筆識別碼和 12 篇原始研究的保留原因。

查 `bromhexine hcl` 與 `hydroxychloroquine sulfate` 會顯示[實際合用人數未知的原因](docs/atc3.md#v06)。

[核對試驗方案與實際給藥](docs/atc3.md#v04)。表內類別人數不能分配給註腳中的每一種藥。

[方法段檢索增量](docs/atc3.md#v03)獨立核對佇列雜湊及圖譜版本，重用 69 篇已有收件。

[缺 DOI 的原文追查](docs/atc3.md#v01)列出作者、頁次及期刊疑義，避免誤用同頁作者索引。

[重建缺摘要清單](docs/atc3.md#u99)時，分開處理已有 DOI 和需要書目檢索的文獻，保留空結果與限流紀錄。

[補查缺失摘要](docs/atc3.md#u97)時一併核對作者、期刊與卷頁。兩篇 1972 年的相似題名不能直接合併。

[批次比對 DOI](docs/atc3.md#u96) 時一併檢查既有搜尋和另收原刊，區分題名相似、版本疑義和已收書目。

以 `tinidazole` 和 `rifampin` 查[12 人前後比較](docs/atc3.md#u95)，區分前 48 小時和外推至無限時間的暴露量。

[核對原刊摘要](docs/atc3.md#u94)與 DOI 書目，保留摘要雜湊。書目相符仍需判讀實際比較組。

[同一圖譜下追加檢索](docs/atc3.md#u93)。新增 1,155 個 PMID，4,175 個舊搜尋頁只需重讀有交集的 31 頁。保留版本衝突，題名命中不計入涵蓋率。

查 `levocetirizine` 與 `montelukast`，可看[兩篇結果相同且分母待核的原文](docs/atc3.md#u92)。兩個 DOI 均指向同一份核讀，獨立試驗數與合計人數維持未知。

[按完整 PMID 清單處理少回的資料](docs/atc3.md#u91)。三個不完整頁都缺同一筆，分開保留缺證，三個重查頁已逐筆對帳。

[重播日本文獻雙語檢索](docs/atc3.md#u90)。涵蓋 13 席只差一位夥伴的成分。七頁缺可判讀的總數，另有一份 PDF 連到訂閱登入頁，均保留缺口。

[u89](docs/atc3.md#u89) 在凍結 PMID 系列外另加入一篇有 DOI 的人體組織對照。

查 `serratiopeptidase` 與 `cefmenoxime` 或 DOI `10.5631/jibirin.79.1745` 查看[人體對照及採樣時點](docs/atc3.md#u88)。ampicillin 原表待釐清。PMID 3525882 已分開收案和同步採樣人數。

[日本原始研究的跨站核對](docs/atc3.md#u87)用 DOI、卷、首頁及出版者連結確認五篇全文。即使 HTTP 200，逾時截斷的 PDF 仍隔離。

[按 PMID 補查超過單頁上限的搜尋](docs/atc3.md#u86)。8 組原查詢逐一對帳。首批以外的 1,361 個 PMID 中，271 個已收錄，只須補取 1,090 個。

[將 25 個閱讀方向按 17 篇文獻複核](docs/atc3.md#u85)。一篇人體吸收試驗只有題名和掃描版索引，方向仍未知。

查 `serratiopeptidase` 與 `cefotiam` 可看[組織濃度與台灣歷史藥證](docs/atc3.md#u84b)。代表藥證已註銷，成分有兩個直接研究夥伴。至少一位升至 347/459。

[以組織穿透和濃度搜尋](docs/atc3.md#u83)，可找到題名未寫交互作用的人體研究。核對摘要時要回查原表的正負號與人數。

[從 COMPEL 摘要追到原文分組](docs/atc3.md#u82)。18 人開始用 topiramate，研究按基線有無口服預防治療比較效果，無法推論這 18 人的藥對效果。

[核對登錄與論文的試驗編號](docs/atc3.md#u81)。191 篇中有 17 篇只部分重合。即使編號一致，仍要查原始分組是否實際合用。

查 `erlotinib` 與 `fusidic acid` 可看[試驗各組結果](docs/atc3.md#u80)。此例為外用製劑，各組 P 值只檢定固定門檻，兩藥交互作用仍未解。

[從已公布結果的試驗找缺少索引的研究](docs/atc3.md#u79)。13 個名稱命中 478 筆登錄，其中 305 筆未列 RESULT 或 DERIVED 類型的 PMID。引用前須回查實際分組。

[核對 oxytocin 試驗的表格與摘要](docs/atc3.md#u78)。C 組有五人噁心，救援用藥人數未知。

用 `--emit-pending-pages` [按原頁匯出未讀文獻](docs/atc3.md#u77)，保留查詢、PMID 與 PMCID。案例示範為何全組 QTc 變化不能歸給僅列用藥人數的抗生素子組。

[分批續讀同一批文獻](docs/atc3.md#u76)可重複指定 `--screen-plan`，以 `remaining_pmids` 接續。換藥或兩組分用不能證明合用。

查 `ritodrine hcl` 與 `magnesium sulfate` 看[母體隨機研究](docs/atc3.md#u75b)。新生兒世代研究未確認鹽型，另列於 `ritodrine`。合用 betamethasone 的血糖門檻不可當成酮酸中毒發生率。

[在待讀文獻定位方法段檢索詞](docs/atc3.md#u74)。9 批收齊 872 篇，保留所有未命中者。藥名出現只能協助排序。

[核對不同表格的人數](docs/atc3.md#u73)。區分隨機分派及實際分析的人數，僅有用藥人數時保留同時暴露未知。

查 `methylergonovine maleate` 與 `estradiol 17beta` 可見[同一鹽型的兩個名稱與冠脈激發研究](docs/atc3.md#u71b)。改查 `tiapamil` 則只見待核鹽型的線索。固定 459 席中，346 席至少一位夥伴，320 席至少三位。

[八組試驗核對](docs/atc3.md#u70)可重算各組分派、排除及分析人數。即使總數一致，遇到組別或鹽型衝突仍暫停建邊。

[從試驗編號查重](docs/atc3.md#u69)。差一位夥伴的 13 席共找到 40 篇帶有編號的報告，可追查同一試驗的方案、不同終點及樣本重疊。

[核對同篇文章不同段落的藥名](docs/atc3.md#u68)。三篇研究的實際用藥仍有歧義，批次收錄會停下並列出待查項目。

[判斷出版商是否真的回傳 PDF](docs/atc3.md#u67)。即使 HTTP 200，若取得摘要網頁仍保留為缺全文。

查 `chlorambucil` 與 `obinutuzumab` 可[分開讀原刊和登錄追蹤數字](docs/atc3.md#u66b)。CLL11 第一階段兩項分析共用 118 人對照組，不能合計。

[用成組搜尋詞核對 MEDLINE 索引](docs/atc3.md#u65)。164 個 PMID 中，81 個已有收件，只為其餘 83 篇新增索引與出版關聯核對。

查 `acetylcysteine` 與 `diphylline` 可[追到原文對照組與兩種療效定義](docs/atc3.md#u63b)。回傳出版社 PDF 連結及雜湊，區分隨機選取與隨機分派。

[用舊藥名補查文獻](docs/atc3.md#u61)。候選詞只供檢索，不能自動認定藥品身分。同一拼法可能命中礦物或另一成分。

[查試驗方法段的取得狀態](docs/atc3.md#u60)。三筆書目標記開放取用，這次仍未取到原方法段，不能據此認定台灣製劑。

查 `neomycin` 與 `cholestyramine` 可見[原表差額](docs/atc3.md#u59)。合用期糞便類固醇均值與分量均值加總相差 19 mg/日，未確認 neomycin 鹽型。

[從評論追查原試驗](docs/atc3.md#u58)。prednisolone 與 chlorambucil 在試驗中按月交替。批次工具保留兩篇識別碼，也列出勘誤與缺件。

查 `phentolamine` 與 `desipramine` 可[分開讀兩個荷爾蒙終點](docs/atc3.md#u56b)。生長激素反應下降，泌乳素反應差異未達顯著。兩篇研究的受試者可能重疊。

[依 PMID 核對試驗分組](docs/atc3.md#u56)。同一篇可回答多個問題，分期洗脫的兩種單藥不能當成合併使用。

[核對缺摘要文章的 DOI](docs/atc3.md#u55)。即使起始頁相同，題名、年份與期刊都不同時仍須隔離。

[從 MeSH 物質索引篩選研究](docs/atc3.md#u54)。先辨認衍生物、勘誤與缺摘要，再核對兩藥是否同組給予。

[查 fusidic acid 與 levomethadone](docs/atc3.md#u53b)。半衰期來自 antipyrine 探針，不能據此調整替代治療。

[查 rituximab 與 chlorambucil 的人數更正](docs/atc3.md#u52)。正反向查詢都會列出原始研究、勘誤與分析分母限制。

[查 D-xylose 吸收研究](docs/atc3.md#u51b)。分別指定 `neomycin (sulfate)` 與 `neomycin`，核對單次和十天的差異。兩者都不增加達標席次。

批次預檢可加 `--review-hints` [辨認綜述與統合分析](docs/atc3.md#u50)，循引用回查原始試驗後再決定能否收錄。

[查 benzonatate 與 guaifenesin](docs/atc3.md#u49b)。同一篇研究比較合用與兩個單方對辣椒素誘發咳嗽的反應。可一併核對台灣咳治得的三份附件。

[從參考文獻回查正文段落](docs/atc3.md#u47)。確認 PMID、DOI 與引文位置，再判斷該段是否支持原藥名。

[重播超過頁面上限的試驗檢索](docs/atc3.md#u46)。年份區段仍截頁時可再次分割，按原查詢逐層核數並去重。

[查 oxytocin 與 ketamine](docs/atc3.md#u45b) 可看到平均用量的兩版數字與警示。這對藥暫不計入達標夥伴。

[用 17 頁重播 1,644 筆文獻候選](docs/atc3.md#u44)。可追查 oxytocin 用量在正文與表 2 的不同數值。

[查硫酸亞鐵與 mycophenolate mofetil](docs/atc3.md#u43b)。對照兩個基準日、活性代謝物與受試族群。緩釋硫酸亞鐵、多醣鐵各有獨立研究條件，不能據此指定服藥間隔。

[補找試驗標籤漏掉的原始研究](docs/atc3.md#u42)。沿用 58 篇收件，只補抓 4 篇，並檢查全文藥名的用途。鐵劑範例說明為何單一試驗計畫與兩項試驗合併分析都寫 90 人，仍不能當作同一群人。

[查 levocetirizine 與 montelukast](docs/atc3.md#u41b)。查詢區分鼻塞分項與症狀總分，也會提示另一項研究的 P 值矛盾。交換藥品順序仍保留兩項限制。

[按欄位初篩歐盟試驗](docs/atc3.md#u40)。147 份國別方案有 29 份只在納入或排除條件命中。查 neomycin sulfate 的範例可見，登錄和原文一致也未必能分離兩藥效應。

[按國別核對試驗製劑](docs/atc3.md#u39)。兩項試驗都明列 trazodone hydrochloride，分別為口服液與固定複方。複方試驗的修正分析集 236 人，安全性分析集 240 人。

[比對登錄、正文與表格分母](docs/atc3.md#u38)。查 hydralazine 與 isosorbide dinitrate，可看見表二末次訪視、正文六個月及登錄分析人數各不相同。

[查 oxytocin 與 methylergonovine](docs/atc3.md#u37b)。論文寫子宮張力滿意，登錄寫不滿意。兩種定義都保留，另查 maleate 時只顯示該鹽型的研究。

[先比對既有摘要再批次補查](docs/atc3.md#u36)。715 篇候選可沿用 123 篇，八次補齊其餘 592 筆收件。撤稿一篇已隔離。

[試查 midodrine 與 pyridostigmine](docs/atc3.md#u35b)。研究隨機分派 87 人，三個月血壓終點只剩 65 人。改查 `midodrine hcl` 會保留待核線索，不能直接套用。

[缺少 PMID 可先從試驗介入名稱查起](docs/atc3.md#u34)。重播會分開登錄擴展詞和明列名稱，追蹤新增、改列和移除的論文連結。出現在同一份介入清單不代表合用。

[核對論文與登錄的原始終點](docs/atc3.md#u33b)。查 epoetin alfa 與 lenalidomide 可看見試驗編號衝突，查 denosumab 與 teriparatide 可看見劑量單位差異。兩組都保留未解。

[按 139 席缺口反查登錄](docs/atc3.md#u32)。可沿用已核收件，先讀只缺一位的成分。三篇標成結果的論文早於試驗開始，不能套用該登錄的製劑。

[從待核製劑批次反查試驗登錄](docs/atc3.md#u31b)。查 norepinephrine 與 terlipressin 或 arginine vasopressin 可見兩個比較共用的第三組在論文與登錄描述不同。

[核對三種優先藥的原始研究](docs/atc3.md#u30b)。查 `imatinib mesylate` 與 `chlorambucil` 可見單臂研究的單位衝突。兩個方向均未計入直接夥伴。

[批次核對全文與摘要的中位數及區間](docs/atc3.md#u29)。加上 `--numbers` 可定位 PMID 16721369 進展時間的兩個數值，保留 5.1 和 4.2 個月待查。

[確認隨機分派的對象](docs/atc3.md#u28b)。查 `l-hyoscyamine` 和 `glucagon` 可見醫師裁量的救援用量。查 `otilonium bromide` 和 `simethicone` 可見未用藥對照的比例疑義。

[重播 62 篇摘要初篩](docs/atc3.md#u27)。工具重建兩版證據，摘要或成分有變、漏列 PMID 時停止。急救用藥不可當作預先分派的合用組。

[比較 denosumab 和 teriparatide 六篇研究](docs/atc3.md#u26b)。骨切片與不同時點加藥的世代研究仍無法解決 CTX 差異。判讀信賴區間前需先核對骨區域與比較組。

[用新缺口回查舊摘要](docs/atc3.md#u25)。以 `--gaps` 讀取凍結清單或以 `--probes` 指定名稱，同一 PMID 只讀一次。先核對對照、量測值及鹽型。

[查人體激發試驗](docs/atc3.md#u24b)。以 `botulinum toxin type a` 配 `acetylcholine` 可分辨汗率與血流反應。改查 `capsaicin` 則有七篇待釐清。

[核對舊核黃素錠](docs/atc3.md#u23b)。用 `lookup N016796100` 查看註銷警示與三位研究夥伴。此映射不涵蓋核黃素磷酸鈉。

[核對期刊公告](docs/atc3.md#u22)。Permethrin 試驗有讀者來函，另篇頭蝨管理文章收到期刊關切聲明。兩者分開處理，原試驗的成功判準仍待查。

[從差一位的 11 席追查引文](docs/atc3.md#u21b)。查 `ritonavir` 配 `cetirizine` 可看後者暴露量增加 42% 的研究。此比較不適用於 levocetirizine 或低劑量增強療法。

[取全文前先查收件](docs/atc3.md#u20)。依 PMID 整併 18 份回應為 17 組，五篇缺摘要改查館藏。存取提示不計入研究。

[核對 D 型成分](docs/atc3.md#u19b)。用 `penicillamine d-` 查 `zinc`、`hydroxychloroquine` 或 `probenecid`，可取得三篇人體研究。X000210100 的藥證與給藥途徑仍待核。

[估算達標還缺多少證據](docs/atc3.md#u24b)。達 414 席至少需新增 247 筆逐席計算的夥伴紀錄，至少 71 席須從目前零位夥伴補到三位。一篇研究可涉及多席，搜尋命中不計分。

[區分 trazodone 研究族群](docs/atc3.md#u17b)。配 `gabapentin` 查 `trazodone hydrochloride`，可見明列鹽型的口服液加藥研究。查 `trazodone` 則分列鹽型未核的健康人藥動試驗及疼痛複方試驗的分母差異。

[批次補查文獻索引](docs/atc3.md#u16)按 22 個成分的比較與藥動用語篩選。選定頁面共 3,024 篇，這次只需補取 281 篇索引，延後閱讀的文獻仍保留。

[核對藥動對照](docs/atc3.md#u15b)。查 `stanozolol` 加 `cyclosporine` 看群體模型共變項，查 `chlorambucil` 加 `cladribine` 看不同輸注時程的歷史對照。交換查詢順序仍會提示限制。

[核對分母與對照](docs/atc3.md#u14b)。查 `neomycin` 加 `niacin`，25 人只有 14 人持續合用。換查 `cholestyramine` 時核對總膽固醇、HDL 和 LDL 的變化。

[比對登錄與論文的主要終點](docs/atc3.md#u13)。以 `growth hormone` 查 `acipimox`，核對終點排序、時間及製劑限制。

[回查舊文的物質索引](docs/atc3.md#u12)。從類別與關聯 PMID 追查原文，另核對試驗製劑和分組。

[重試缺文收件](docs/atc3.md#u11)。保留兩次回應的雜湊與逐篇下一步。七篇未取到正文，存取提示仍列缺證。

[核對 189 篇新收件](docs/atc3.md#u10)。177 篇有摘要的研究已附篩查紀錄，12 篇仍缺摘要。直接夥伴依原始比較另計。

[續讀待查摘要](docs/atc3.md#u09)。每批增加一個 `--advance`，逐篇核實原始摘要與全部相關健保碼。

[查總量與推算游離量](docs/atc3.md#u08b)。以 `growth hormone` 配 `hydrocortisone`，再換 `cortisone acetate`，核對測量對象與研究條件。

[辨別激素名稱與檢驗值](docs/atc3.md#u07)。查出現位置與給藥組別，避免把同義詞、檢驗或單純合用算成獨立夥伴。

[比較生長激素研究的製劑與途徑](docs/atc3.md#u06b)。查 `growth hormone` 搭配 `testosterone` 或 `testosterone enanthate`，區分口服、經皮和台灣代表品項肌注 cypionate。

[查還缺兩位夥伴的 11 席](docs/atc3.md#u05)。依 PMID 合併待讀項目並回連健保碼，分開 152 篇待讀、12 篇缺摘要及已審讀項目。

[重播缺摘要文獻的全文追查](docs/atc3.md#u04)。同一 PMID 只取一次，保留各健保碼及未取得正文的原因。

[重查還差一位夥伴的 11 席](docs/atc3.md#u03)。重用六頁，新增八頁。422 篇中有 67 篇新收件，九篇缺摘要，均未新增可計分夥伴。

[查示蹤劑攝取的時間差](docs/atc3.md#u02b)。用 `recombinant human thyrotropin` 搭配 `iodine-123`。若指定 `thyrotropin alfa` 且製劑待核，只回傳文獻線索。

[先查研究對象再讀分組](docs/atc3.md#u01)。用 `--species-hints --arm-hints` 把動物詞與索引命中移到人工分流，保留混合研究，不更動收錄資格。

[按 PMID 合併增量審讀](docs/atc3.md#t100)。1,575 個閱讀方向只有 14 個新增，合併成七篇。用 `--archive-pages` 選六頁舊收件，再驗證重疊頁與隔離狀態。

[查 lercanidipine 與 enalapril](docs/atc3.md#t99b)可讀四期交叉結果。指定 `lercanidipine hydrochloride` 時僅回傳待查製劑。三項研究都未確認這個鹽型。

[回查同一試驗的兩份報告](docs/atc3.md#t98)。75 人隨機分派，原研究要求四次有效紀錄而納入 62 人，重分析要求至少三次而納入 66 人。不能加總兩份報告的人數。

[查成分、劑型與途徑](docs/atc3.md#t97b)可用 `lookup-many AC44012329 A020892343 AC00480209`。皮膚研究用 20% 尿素軟膏，台灣代表是 10% 乳膏。另可看青光眼研究與 epinephrine 注射劑警示為何要分開。

[用 `--arm-hints` 定位單用和合用對照](docs/atc3.md#t96)。重播八頁舊收件，63 篇一般閱讀項目可先看十篇。標記不會改變證據等級。

[查 teicoplanin 的兩種研究](docs/atc3.md#t95b)。與 `netilmicin` 合用有兩個單用組可比，與 `posaconazole` 合用僅有觀察關聯。健康受試者的短期耐受性不能證明安全。

[從兩篇統合分析追到七篇研究](docs/atc3.md#t94)。兩頁舊收件即可重播。日間鼻症狀總分與單一鼻塞分項須按人群、劑型和分析集分開閱讀。

[兩個成分為何仍差一位夥伴](docs/atc3.md#t93)。66 篇初篩保留一項鼻腔刺激試驗的鹽型缺口，分開標示 fusidic acid 的嚴重病例訊號與有對照的研究。

[重播六項證據核對](docs/atc3.md#t92)。交叉檢視論文、試驗登錄及主管機關文件。掃描頁須人工閱讀，兩項試驗差異保留待查。

[核對 ivabradine hydrochloride 三位研究夥伴](docs/atc3.md#t91b)。用 `lookup BC26097100` 查看台灣仿單的兩種胃藥，另查 `capsaicin` 的實驗刺激與兩個疼痛終點。

[一次重播四組試驗核對](docs/atc3.md#t90)。批次比對 PubMed 摘要、PMDA 指定頁面與圖譜研究條件，可追到同篇論文中的各項試驗。

[核對皮膚與鼻腔刺激試驗](docs/atc3.md#t89b)。查 `levocetirizine dihydrochloride` 和 `histamine`，兩篇人體研究共用一位夥伴。

[追草酸鹽與兩項交叉試驗](docs/atc3.md#t88b)。用 `escitalopram oxalate` 分別查 `omeprazole`、`cimetidine`，或用健保碼 `AA49629100` 核對仿單與研究條件。

[核對 283 篇去向](docs/atc3.md#t87)。可追台灣 Turner 症候群用藥及製劑疑點。

[補查沒有試驗標籤的研究](docs/atc3.md#t86)。逐一核對新 PMID，分開全文核讀、摘要初篩、隔離與待查。

[查 somatropin 與 pioglitazone 四組試驗](docs/atc3.md#t85b)。第 40 週 CT 結果與停藥洗除後檢測分開呈現。

[查 darbepoetin alfa 合用 aspirin](docs/atc3.md#t84b)。摘要概述與血小板檢測分開讀。Somatropin 加用 leuprorelin 更正為加藥比較，兩對均不計入直接夥伴。

[重用全文快取排定 PubMed 收件](docs/atc3.md#t83)。先核對 PMID、PMCID 和正文，再把新文章每 20 篇排成一頁。首批九篇已逐篇核對。

[比較 somatropin 單用與加用 leuprorelin](docs/atc3.md#t82b)。兩年生長速度僅作描述。試驗提前停藥，無法正式比較近成人身高。

[回查原始研究的分母與比較組](docs/atc3.md#t81)。20 個百分比中有 8 個待釐清，事件數與發生事件的人數分開記。

[逐一回查十個只差一位夥伴的成分](docs/atc3.md#t80)。每個新 PMID 按涉及的健保碼分別記錄判讀。本輪核讀 21 篇新摘要，另有一篇通信待取原文。

[只重讀有變動的 PubMed 收件](docs/atc3.md#t79)。相對 t03b，228 篇隔離紀錄中只有五篇有變動。其餘 223 篇仍保留待查原因。

[查 norepinephrine 酸性酒石酸鹽的四位夥伴](docs/atc3.md#t78b)。用 `lookup AC59737219` 核對台灣仿單，或查 `norepinephrine (as bitartrate)` 與 `venlafaxine`。手背靜脈的局部反應不能用來換算全身輸注劑量。

[比對摘要與正文的試驗編號](docs/atc3.md#t77)。以 `--check-registrations` 一起查可能出自同一試驗的報告，保留各自終點及分析人數。

[按代表健保碼查計分配對與文獻](docs/atc3.md#t77a)。三藥用 `lookup-many BC24027100 BC25413100 AC33873229`，途徑待查用 `pending-routes` 按 PMID 合併。

[比較兩篇 methotrexate 研究](docs/atc3.md#t76b)。分開看穩定劑量下的暴露量與非隨機劑量分層。查台灣品項時另核對製劑及途徑。

[從多批全文筆記續查](docs/atc3.md#t75)。將藥物暴露與心率曲線、模型分類效能分開。重複 PMID 會停止合併。

[雙向查一篇有矛盾的三臂試驗](docs/atc3.md#t74b)。用 `python scripts/atc3_product_evidence.py lookup-many NC062711G0 AC36654477`，可從兩碼追到同一篇研究。漱口液結果不能推及點眼液。

[按試驗類型批次收件](docs/atc3.md#t73)。六組方法段檢索共 1,739 篇，分開處理計畫書、獸醫研究與撤稿。

[達標後仍可追未解研究](docs/atc3.md#t72)。執行 `python scripts/atc3_product_evidence.py lookup-many BC24027100 BC25413100 AC33873229 NC01796100`，看 `ranked_holds` 中未計入的成分配對，與仿單對照分開。

[查甲基睪固酮與酯化雌激素](docs/atc3.md#t71b)。摘要只報三組整體比較。用 `lookup NC01796100` 查合劑研究與台灣 10 mg 單方錠的差別。

[回查 18 篇全文的段落與表格](docs/atc3.md#t70)。四臂麻醉研究分開記錄咽痛發生率、等級與麻醉背景用量。

[重查差一位夥伴的 11 席](docs/atc3.md#t69)。Dantrolene 首頁漏掉 17 篇，分年代收件後已比對 PMID。

[重播八篇混合摘要](docs/atc3.md#t68)。預檢與分流共用已驗證的文獻，逐篇區分人體給藥、內源性指標及共同處置。

[批次查 459 個凍結健保代表碼](docs/atc3.md#t67)。未達標的 139 席可查 `ranked_gap`，分開顯示直接夥伴與未解差異。用 `python scripts/atc3_product_evidence.py ranked-gaps --batch u84b --needed 1` 匯出差一位的 14 席。

[比較三種抗組織胺的 AMP 激發試驗](docs/atc3.md#t66b)。三臂共用 16 人。眼科研究另分人數、預計注射數與實際注射數。

[回查摘要中的人體試驗臂](docs/atc3.md#t65)。同時提到體外實驗時，保留警示與試驗句的位置，供讀者核對。

[重播缺摘要追查](docs/atc3.md#t64)。81 個方向整理為 67 篇，沿用 45 篇的取文紀錄，只需補查 22 篇。此次均未取得可讀正文。

查 `tolvaptan` 與 `rosuvastatin` 可[核對仿單的 54% 與 69%](docs/atc3.md#t63b)。同步給藥數值相符，代謝物代號仍有差異。

[檢視 55 項鈣相關候選](docs/atc3.md#t62)。區分補鈣、血鈣、藥品鹽型及分析材料，再判讀是否合用。

[核對試驗被隔離的原因](docs/atc3.md#t61)。PMID 12700295 同時標為隨機試驗與撤稿，未用來補 dantrolene 的第三位夥伴。

查 `methyltestosterone` 與 `insulin` 可[比較胰島素輸注速率](docs/atc3.md#t60b)。七人正常血糖鉗夾僅在較高速率見明顯下降。另八人內源性分泌試驗分開看。

[找出尚未列入夥伴詞表的刺激試驗](docs/atc3.md#t59)。627 篇先讀 113 篇，定位給藥與反應句，逐一確認是否合用。

[核對交替療程的順序](docs/atc3.md#t56)。PMID 18612156 因嚴重毒性提前停止，四個期別的分母不同，無法單獨歸因於 leucovorin。

[查峰值增加 40% 的出處](docs/atc3.md#t55b)。查 `verapamil` 與 `prazosin`，百分比來自台灣仿單。八人研究摘要對峰值只報方向。

[檢查同一席次的全部品項](docs/atc3.md#t54)。當時 145 席共 1,346 個健保碼。A11H-3 的 15 個品項均標註銷，R05D-2 則同時有 noscapine 及鹽酸鹽的登記寫法。

[先排除檢索造成的零命中](docs/atc3.md#t53)。排除整個動物 MeSH 分支會連人類研究一起排掉，保留被擋的查詢和實際替代查詢。

[查原始研究及產品仿單](docs/atc3.md#t52b)。分別查 `zinc` 和 `zinc acetate dihydrate` 搭配 `trientine`。摘要未指明鋅鹽，指定水合物只回傳仿單資料。

[比較原藥與代謝物](docs/atc3.md#t51b)。查 `trazodone` 與 `haloperidol`。九名病人平均 m-CPP 濃度上升，原藥未顯著上升，摘要未明列鹽型。

[按物質索引排閱讀順序](docs/atc3.md#t50)。索引可能來自衍生物或共同處置，建立藥對前要核對研究實際給藥。

[查給藥途徑差異](docs/atc3.md#t49b)。查 `nicergoline` 與 `metaraminol`，七人研究採靜脈給藥。台灣代表品項為糖衣錠。

[核對出版公告指向](docs/atc3.md#t48)。撤稿公告和被撤文章分開追溯。題名中表示逆轉藥效的用詞另行核讀，保留原警示。

[從引文追到原表](docs/atc3.md#t47)。每日一次的醋酸鋅組，摘要和表二的示蹤測量不同，兩者並列待核。

[查核原表的反應率](docs/atc3.md#t46b)。查 `nifuroxazide` 與 `mesalamine`，可見反應率 P 值待核，另列緩解率與量表分數。

[依題名安排查讀順序](docs/atc3.md#t45)。例如 nicergoline 與另兩種藥合列 21 人，不能將整組藥效歸給單一成分。

[區分換藥與併用](docs/atc3.md#t44)。兩個檢索方向指向同一份 11 人由 nusinersen 轉用 risdiplam 的報告，暴露重疊未明。

[核對摘要的反應人數](docs/atc3.md#t43)。並列作者敘述與獨立雙側 Fisher 檢定，分母損壞時停止。

[分辨自發痛與觸誘發痛面積](docs/atc3.md#t42b)。查 `ivabradine` 與 `capsaicin`。指定鹽酸鹽時只提供研究線索。

[核對 QTc 分母與肌紅蛋白終點](docs/atc3.md#t41b)。區分 20 分鐘升幅及 30 分鐘濃度。

[查碘-131 劑量測定](docs/atc3.md#t40b)。以 `thyrotropin alfa` 和 `radioiodine i-131` 查年齡方向矛盾，分開 51 名患者與 55 次療程。

[以原收件重播補取的全文](docs/atc3.md#t39)。分辨收案時用藥、劑量分層與整套治療策略。

[接續 40 頁待讀摘要](docs/atc3.md#t38)。同批每篇只排一次，保留所有命中檢索式，分開撤稿及待重取全文。

[區分輸注白蛋白與血中濃度](docs/atc3.md#t37b)。查 `human albumin` 與複方 `piperacillin and tazobactam`，用 `lookup KC00197248` 核對研究分母和台灣製劑濃度。

[篩出摘要中的非給藥語境](docs/atc3.md#t36)。核對既往用藥排除、共同背景治療與預定救援用藥。

[查三個用藥比較](docs/atc3.md#t35b)。辨別升壓劑需求量與濃度，保留低血壓定義及憂鬱量表數值差異。

[沿引用追原始研究](docs/atc3.md#t34)。逐一核對全文版本、文獻位置、PMID 和 DOI，保留缺證原因。

[跨批排除重複收件](docs/atc3.md#t33)。核對凍結圖譜後新收錄的頁面，避免重新查詢同一篇文獻。

[重播 85 篇文獻初篩](docs/atc3.md#t32)。依 PMID 檢視停查原因、原文位置及後續動作。

[分辨論文登錄與後續試驗](docs/atc3.md#t31)。分開隨機人數、實際給藥人數及七日結果分母，並比較登錄和論文的低血壓定義。

[核對四篇 norepinephrine 研究](docs/atc3.md#t30)。依原文段落和表格列檢查鹽基、給藥途徑及救援用藥分母。

[重播五批文獻收件](docs/atc3.md#t29)。共用一份查詢與核對計畫，跳過已有收件與識別碼待核者。

[查三組 denosumab 研究](docs/atc3.md#t28b)。比較觀察分組、隨機加藥及分派時序差異。保留骨密度、骨侵蝕與骨代謝各自的終點。

[定位白蛋白在研究中的用途](docs/atc3.md#t27)。辨別氣霧示蹤、蛋白結合與無白蛋白配方，避免從摘要共現推定共同用藥。

[核對論文與試驗登錄](docs/atc3.md#t26b)。查 `human albumin` 與 `phenylephrine` 可見輸注時間與計量單位差異。查 `fusidic acid` 與 `rifampin` 可比較模型估值及不同研究基準。

[分年補查超過 100 筆的文獻檢索](docs/atc3.md#t25)。逐組重播原收件、比對跨年重複與摘要差異，保留未通過的整組頁面。

[追查人白蛋白的三組研究](docs/atc3.md#t24b)。以 `human albumin` 分別查 `tacrolimus`、`furosemide` 與 `terlipressin`，核對輸注時序、事後次群與台灣 25% 製劑的限制。

[重播增量審讀](docs/atc3.md#t23)。從 cefadroxil 與 dicloxacillin 聯用研究看作者報告協同後，仍須查哪些對照與製劑資料。

[同一篇研究的兩種瞳孔反應](docs/atc3.md#t22b)。查 `urea` 與 `pilocarpine hcl` 或 `homatropine hydrobromide`。台灣 A020892343 皮膚乳膏明列不得用於眼內及眼周，兩項研究結果皆不能移用。

[補回被截斷的搜尋頁](docs/atc3.md#t22)。39 頁擴查新增 641 個先前未收的 PMID。通過版本核對後仍須閱讀原始研究，才能計入夥伴。

[區分 bisacodyl 給藥途徑](docs/atc3.md#t21b)。查 `bisacodyl` 與 `misoprostol` 可見灌腸研究。用 `lookup BC256961G0` 對照台灣口服腸溶糖衣錠的限制。

[預填批次閱讀表](docs/atc3.md#t20)。用 `--draft-notes` 將新增 129 筆藥對線索合併成 81 篇，再附上十一個仍差一位夥伴的成分紀錄。判讀及下一步需逐篇填寫。

[比較 reserpine 研究](docs/atc3.md#t19b)。查 `propranolol` 與 `reserpine` 可見胃分泌研究，台灣 AB091021G0 仿單另列心血管警示。查 `sorafenib` 與 `urea` 可比較三篇加用試驗的對照組與追蹤時間。

[按年份重播 epoetin 查詢](docs/atc3.md#t19-years)。五個時段共 170 筆命中，去除兩筆跨期重複後為 168 篇。

[追查 PubMed 頁面缺筆](docs/atc3.md#t19-short)。先對照簡略清單與詳細資料的 PMID，五個後續查詢都保留了原頁文章，另列三個僅有簡略資料的 PMID。

[自動選取增量文獻的檢索頁](docs/atc3.md#t18)。這次回查有 181 篇，其中 160 篇的來源及候選配對未變，三頁舊檢索已涵蓋新增 21 篇。

[按途徑查 mitomycin C](docs/atc3.md#t17b)。查 `mitomycin c` 與 `sodium bicarbonate` 可看到正文和表四對 pH 的分組差異，尿中濃度與降解比例各有獨立結果。用 `lookup BC28315229` 對照台灣仿單。

[重播 97 篇初篩](docs/atc3.md#t17-review)。分開追蹤跨組用藥、缺摘要及全文取得狀態，兩篇進入證據判讀。

[比對歷次檢索詞找回的文獻](docs/atc3.md#t16-delta)。160 篇中 97 篇優先重讀，含一篇摘要相同但夥伴詞變動的研究。

[回顧 t16 的 152 席的缺口](docs/atc3.md#t16)。現有名稱完全相符的候選即使全數成立，仍不足以達標。另以歷次檢索詞從 23 席找回 160 篇候選，尚須核實。

[回查劑量單位衝突](docs/atc3.md#t15b)。查 `cisatracurium` 與 `remifentanil` 可讀原始研究條件。指定 `cisatracurium besylate` 則維持未知，只提示待核的研究來源。

[從缺摘要紀錄產生取文清單](docs/atc3.md#t14-access)。使用 `--missing-requests` 重播可得到 11 項 PubMed Search MCP 請求，取回一篇全文，確認兩種雄性素分屬不同組別。

[查藥名在文中扮演的角色](docs/atc3.md#t14)。批次核讀時在 `--assay-roles` 加上 `--flag-mentions`，可定位受體、血漿蛋白結合及磺胺嘧啶銀的字樣。保留全部 31 筆候選。

[比較兩種鈣鹽](docs/atc3.md#t13b)。查 `zinc gluconate` 分別搭配 `calcium acetate` 和 `calcium carbonate`。同一研究中，醋酸鈣組兩小時血清鋅增量 AUC 下降，碳酸鈣組未見顯著差異。台灣 AC22960100 仿單未提供交互作用資訊。

[先標示重疊藥名](docs/atc3.md#t12)。批次閱讀選用 `--flag-salt-overlap` 時，53 筆候選中七筆先核對鹽型與成分名稱，所有原始方向都保留。

[從指定鹽型回查文獻](docs/atc3.md#t11b)。查 `cisatracurium besylate` 和 `dexamethasone` 仍為未知。可由 `formulation_lead` 追到 PMID 28367286，原文兩組人數有出入。

[查同一試驗的多篇報告](docs/atc3.md#t11)。FIREFISH 前兩部分共 62 人，延伸期追蹤其中 55 人。合併判讀時要保留各時點分母。

[核對藥名出現的原因](docs/atc3.md#t10)。PMID 39582498 的 tinidazole 是內標。批次工具也能辨識名稱後附濃度的寫法，保留原文位置供複核。

查 `zinc gluconate` 和 `vitamin d3` 可[區分主效應與交互項](docs/atc3.md#t09b)。改查 `ferrous sulfate` 則只見加用鋅的結果。葡萄糖酸鋅距門檻差一位夥伴。

[以登錄號連結研究計畫和結果](docs/atc3.md#t09)。NCT04641195 共分派 181 人，期末有資料 156 人，主要終點分析 132 人。同一試驗的兩篇報告不可累加。

[重播 244 份台灣仿單禁忌](docs/atc3.md#t08)。逐筆查詞義，三筆指過敏史，一筆需釐清途徑。這次盤點中僅既有的 AC40042100 警示已接上查詢。

[第 7 節無資訊仍要查第 4 節](docs/atc3.md#t07b)。台灣 AC40042100 的禁忌列服用 warfarin 者不宜使用。另查 `coq10` 與 `l-carnitine` 可對照兩個四組試驗各自的分母。

[分開同成分異名與合用候選](docs/atc3.md#t06)。兩種名稱可能只是在比較同一成分的不同製劑，原始線索仍可追查。

查 `ubidecarenone` 與 `warfarin` 可同看[個案及依 INR 調量的交叉試驗](docs/atc3.md#t05b)。保留個案差異，不能推定固定劑量安全。

用 `--compare-cases` [從病例找其他試驗](docs/atc3.md#t05)。先查有無真正合用，再看對照組。肌肉檢體測到 ubiquinone 不能證明服用 CoQ10。

[比對 PubMed 收件版本](docs/atc3.md#t04)可分出要補摘要和核對格式的紀錄。片段相符仍缺後文，227 筆全數保留隔離。

查 `nystatin` 與 `warfarin` 可比較[三篇 INR 結果](docs/atc3.md#t03b)。差異仍待釐清。查鐵劑與四環黴素時，請逐篇確認測的是哪一方的吸收。

[跨批核對原收件](docs/atc3.md#t02)可列出待查頁面及變動線索，並標出離體研究的檢測標記。保留每個候選藥對，逐一核對是否真的同時給藥。

以 `ambroxol hydrochloride` 分別查 `roxithromycin` 和 `peginterferon alfa-2b`，可比較[口服與霧化研究](docs/atc3.md#t01b)。血中濃度多低於偵測限，無法可靠估算暴露比。台灣錠劑可用 `lookup AB318961G0` 查核。

查 `estazolam` 與 `antipyrine` 可見[從舊收件找到的藥動研究](docs/atc3.md#s99b)。平均半衰期 17 小時屬於 estazolam，探針效應量與台灣藥證仍待核實。

[新增藥名後重查舊收件](docs/atc3.md#s99)。同一個 antipyrine 可能是受試者用藥，也可能只用於實驗檢測，需按原文核對角色。

查 `piracetam` 與 `l-carnitine` 可見[劑量校正後的比值](docs/atc3.md#s98b)。試驗用錠劑強度不同，無法單獨估計 L-carnitine 的影響，也不能直接換算為台灣的 1200 mg 錠。

用 `--listed` [篩出列舉單方與合用的試驗](docs/atc3.md#s97)。先查清楚哪兩個成分真的在同組給藥、各自有無單方對照，候選不計分。

查 `azelaic acid` 與 `clindamycin` 可見[同篇的兩個終點](docs/atc3.md#s96b)。保留兩個單方對照，不重複計入參與者。研究中的 5% 壬二酸和台灣 20% 乳膏分開判讀。

[重播含出版警示的閱讀批次](docs/atc3.md#s95)。保留待核篇目及檢索來源，隔離摘要提示，其餘文獻繼續判讀。

查 `hydralazine` 與 `propranolol` 可見[緩釋製劑與其他口服研究的差異](docs/atc3.md#s94b)。兩個查詢方向都保留未解條件。

[核對試驗組與分母](docs/atc3.md#s94)。Pilocarpine HCl 加 diclofenac sodium 的研究以單用 diclofenac 為對照。兩個 P 值都無法回答加入 diclofenac 是否有額外效益。

[重播 143 筆新增線索](docs/atc3.md#s93)。原文先定義內標縮寫後，才會標記「as IS」，仍需核對實際給藥。

查 `tenapanor` 與 `cefadroxil` 可見[暴露量與峰值的不同區間](docs/atc3.md#s92b)。尚未核實研究使用台灣名單所列的一水合物。

[定位分析內標](docs/atc3.md#s91)後再查給藥組。批次工具保留每項線索及疑點，標出需複核的藥名與摘要位置。

查 `tinidazole` 和 `norfloxacin`，可見[兩項暴露量比值及未解原因](docs/atc3.md#s90b)。作者稱顯著增加，兩項 90% 信賴區間都包含 1，查詢保留 partial。

[比對跨批閱讀筆記](docs/atc3.md#s89)。摘要、收件、警示或夥伴線索改變都需重查。Tinidazole 與 norfloxacin 的暴露量差異仍待查。

查 `alfacalcidol` 與 `raloxifene`，對照[副甲狀腺素和骨密度變化](docs/atc3.md#s88b)。查 `chlorambucil` 與 `fludarabine`，可見停止分派與感染事件的不同分母。

[只重讀有變動的試驗分組](docs/atc3.md#s87)。282 篇中標出 97 篇，含一篇模擬。PMID 9040452 的 nitrendipine 是獨立對照。

查 `fenoterol hbr` 與 `ipratropium bromide`，分開看[急性氣喘和 COPD 的三篇試驗](docs/atc3.md#s86b)。用 `lookup BC23074163` 核對不同裝置，勿換算噴數。

[依閱讀差異選擇歷史收件](docs/atc3.md#s85)，五頁涵蓋八筆新線索。Imatinib 一期研究的 chlorambucil 單位不一致，停止劑量推論。

查 `prednisolone acetate` 與 `ketorolac tromethamine`，重播[應答者總數矛盾](docs/atc3.md#s84b)。摘要報 16/26，三組合計 18/26。正反查詢都保留差異。

[先從試驗分組找線索](docs/atc3.md#s83)，不知道夥伴名稱也可從 49 個名稱查 192 篇候選。需另核對複方與共同背景治療。

查 `acitretin` 與 `etanercept` 的[兩個單方對照](docs/atc3.md#s82b)。先核對前 12 週的劑量差異，再判讀第 24 週反應。夥伴改為 `calcipotriol` 可見不計分的加藥研究。

[重播 11 筆新增線索與 7 成分追查](docs/atc3.md#s81)。膀胱灌注 BCG 期間使用 oxybutynin 的兩篇試驗，評估時點和量表有別，保留差異。

查 `griseofulvin` 與 `clotrimazole`，比較[兩種足癬部位與兩組單方對照](docs/atc3.md#s80b)。用 `lookup AC26563500` 核對台灣陰道錠，不能套用皮膚外用的結果。

[重用 23 席的 38 篇摘要核讀](docs/atc3.md#s80)。換夥伴、換版本或收到出版警示時重新查核。

用 `python scripts/atc3_product_evidence.py lookup-many BC18215500 B001973421` 依雜湊查看[仿單原頁核讀](docs/atc3.md#s79)，包含催產素警示與點眼液途徑。

查 `oxytocin` 與 `dinoprostone` 比較[三篇隨機研究及台灣仿單警示](docs/atc3.md#s78b)。用 `lookup AC29784100` 追查甲基化差異，該席只計成分研究。

查 `growth hormone` 與 `acipimox` 比較[五篇脂解與胰島素阻抗研究](docs/atc3.md#s76b)。另查 `somatropin` 與 `human insulin` 可見同篇鉗夾血糖條件矛盾。

[批次補取指定研究](docs/atc3.md#s76)可比對 PMID 和全文識別碼。回傳筆數相同仍可能取錯文獻，四份缺號預印本另列。

查 `insulin aspart` 與 `dapagliflozin` 可看[14 人靜脈鉗夾配對](docs/atc3.md#s75b)。低血糖期葡萄糖輸注率較低，主要症狀評分差異未達顯著。不能據此換算皮下胰島素劑量。

[從全文定位藥名](docs/atc3.md#s74)，分開方法段和表格。基線用藥分布無法證明特定製劑的效果。

查 `cisatracurium` 與 `magnesium sulfate` 可看[同篇劑量相差十倍的警示](docs/atc3.md#s73b)。改查 `rocuronium` 可比較同時與先後給藥。研究鹽型仍待確認。

[指定歷史搜尋編號重用收件](docs/atc3.md#s73)，收錄前核對版本與撤稿。以 ivabradine 對照三地文件。

查 `pitolisant hydrochloride` 與 `midazolam` 可看 [FDA 表九與給藥衝突](docs/atc3.md#s72)。七個夥伴仍待核對原始論文。

[核對同篇研究的數值衝突](docs/atc3.md#s71)。兩個單藥組和合用組分屬三種診斷，不能用來估計共用藥物的影響。

查 `insulin aspart` 搭配 `metformin` 或 `rosiglitazone`，可見[同一試驗兩項加藥比較](docs/atc3.md#s70b)。兩組共用對照、按血糖調量，均保留 `add_on_only`。

[收錄前先對照歷史版本與撤稿公告](docs/atc3.md#s70)。用 `pack --preflight` 重播新批及重疊的舊收件。

[對照 fusidic acid 與 rifampicin 的三篇研究](docs/atc3.md#s69)，可查各自的比較基準、給藥頻率與代謝物。保留口服研究差異，勿外推至乳膏。

查 `insulin glargine` 與 `mk-0941`，可見[重查舊文獻找回的 587 人試驗](docs/atc3.md#s68b)。部分劑量組低血糖較多，不能套用至台灣特定濃度。

用 `strength_conflicts[].history` 的稿號[回查兩版仿單與 6 g 外盒](docs/atc3.md#s67)。核定含量及生效日仍待確認。

查 `clindamycin (phosphate)` 與 `benzoyl peroxide` 可見[十六週外用試驗](docs/atc3.md#s66b)隨機分組 79 人與分析 70 人。查 AC37622323 的含量衝突時看 `strength_conflicts`，禁止換算。

[依試驗組別篩查 83 篇外用藥研究](docs/atc3.md#s66)，補查重現 56 篇相同題名與摘要，含 4 篇待核對終點。

[重用 PubMed 查詢詞](docs/atc3.md#s65)，在 88 個原無候選的席次中找回 22 席線索。AC37622323 的磷酸酯含量在兩份官方資料不一致，暫停換算。

[依缺少的夥伴安排檢索](docs/atc3.md#s64)。同一藥對有多篇論文也只算一個詞。即使待核別名全數可用，距 414 席仍有至少 58 席需新線索。

[重播 15 席的 83 篇仿單候選](docs/atc3.md#s63)。14 篇保留排除理由，13 篇追研究方法，56 篇待讀摘要。摘要改版或藥對改變時重新判讀。

查 `ropinirole` 與 `levodopa` 可對照[峰值差異](docs/atc3.md#s60b)。原摘要報告增加 16%，美國仿單記載 20%。

[從台灣仿單找文獻檢索詞](docs/atc3.md#s58)。即使中文緊接英文藥名，也能找到第 7 節線索。提及可能只是背景用藥或警示。

用 `duloxetine` 分別查 `desipramine` 和 `paroxetine`，兩組的[受影響藥不同](docs/atc3.md#s57-names)。可從 `name_match` 查看這組研究對應的鹽型。

[逐組核對試驗登錄及 FDA 審查](docs/atc3.md#s57)。Posaconazole 試驗登錄 23 人，論文研究組 17 人，暴露量分析 16 人。

[取回被截短的 PubMed Search MCP 回應](docs/atc3.md#s56)，核對各終點的實際人數與製劑。

[核對疫苗試驗組別](docs/atc3.md#s55)。同款狂犬病疫苗有無合用免疫球蛋白的比較只在次要分析中出現。

[擴查鹽型拼法與未註鹽型的成分名](docs/atc3.md#s54-variants)。先看原始研究給了什麼，再決定能否連結。

[對照試驗登錄與論文](docs/atc3.md#s54-trials)。Cannabidiol 交叉試驗的 24 筆觀察來自 12 人。品牌仍有疑義。

[核對實際給藥製劑](docs/atc3.md#s54)時要區分藥錠與分析標準品。

[依缺少的夥伴數安排核讀](docs/atc3.md#s53-focus)。八個成分各差一位。先辨識檢測內標，避免把試劑當作共同用藥。

[跨批次核讀](docs/atc3.md#s52)以 PMID、標題、摘要及出版狀態連回舊筆記，逐一核實藥對與方向。

[回查摘要、結果與原表](docs/atc3.md#s51-tables)可辨識同一終點不同的標準差和 P 值表達。

[核對出版狀態](docs/atc3.md#s50-status)時先看收件時間。現有 1,456 篇圖譜研究都有 PubMed 收件，其中 [15481 的題名](docs/atc3.md#t49b)命中一項警示。後續撤稿和另刊的勘誤仍需追查。

先把新增與改分類的配對[按 PMID 彙整](docs/atc3.md#s49-reading)。41 筆有方向的候選對應 22 篇報告，其中一篇只有題名。

先核對[登錄、論文收案與分析人數](docs/atc3.md#s49-enrollment)。兩筆登錄均未公布分組結果，無法補出論文缺少的比較。

查台灣仿單時，也要讀[警語及不良反應章節](docs/atc3.md#s48-warnings)。HYDREA 的警語列出 didanosine 與 stavudine，須分開核對雙藥及三藥組合。

[試驗分組核對](docs/atc3.md#s47-arms)比對同一終點的登錄和論文。Naltrexone 與安慰劑組的六週平均不良事件數對調，暫不判定方向。

[PMID 系列追蹤](docs/architecture/atc3/progress-114-u84b.json)按成分名稱達 **320/459 席**。查 `alectinib hcl` 與 `rifampin` 可見[原藥與代謝物的相反變化](docs/atc3.md#s57b)。查 `inactivated rabies virus` 與 `human rabies immunoglobulin` 可核對[同一疫苗的兩組抗體反應](docs/atc3.md#s55b)。用 `lookup BC27080100` 查看[三份 methylphenidate 研究](docs/atc3.md#s54b)與台灣藥證待核原因。[Aflibercept](docs/atc3.md#s53b) 的三個夥伴來自腫瘤靜脈療程。用 `lookup KC00936248` 可見這些資料均不能直接套用到玻璃體內注射。

查 cinnarizine 搭配 betahistine、domperidone 或 dimenhydrinate，可核對[合用與兩個單藥組的劑量](docs/atc3.md#s52b)。聯合反應未確立協同或因果方向。

分別查 trichlormethiazide 與 lisinopril、tolvaptan，[比較血鉀觀察與原表爭議](docs/atc3.md#s51b)。查 betahistine 時可指定 selegiline 看暴露量，或指定 olanzapine 看增重幅度。

前批新增 [torsemide 與 tranexamic acid](docs/atc3.md#s49b)。分別查 torsemide 與 irbesartan、losartan，核對各組前後差異。用 `lookup NC15392100` 查看靜脈試驗與口服膠囊的途徑差異。前批可查 [hydroxyurea 與 didanosine 的胰臟炎差異和台灣警語](docs/atc3.md#s48b)。同研究另一組 zidovudine 分開呈現。前批新增 [atracurium besylate 和 neostigmine methylsulfate](docs/atc3.md#s47b)。靜脈給藥研究不能直接套用到眼藥水。前批提供 [silodosin 與 mirabegron 的分組不良反應](docs/atc3.md#s46b)。區分男性子群和全體分析分母。與 sildenafil 或 tadalafil 配對時，保留台灣仿單與摘要人數差異。前批為 [atomoxetine (hydrochloride)](docs/atc3.md#s45b) 補上第三位夥伴。與 dextroamphetamine 配對可查研究、方法段及美國仿單。台灣仿單兩項命中仍待核。前批新增[adapalene 與 acitretin](docs/atc3.md#s44b)。用 acitretin 查 methotrexate 可同時看到台灣仿單禁忌與回溯研究，查 tetracycline 僅有仿單依據。前批涵蓋[benoxinate、calcipotriol 與 tazarotene](docs/atc3.md#s43b)。用 oxybuprocaine 查 fluorescein 可追眼部探針研究。口服 tazarotene 資料不外推至乳膏。前批涵蓋[riluzole 與 ranibizumab](docs/atc3.md#s42b)。用 ranibizumab 查 acetazolamide 可看注射後立即與三十分鐘眼壓，查 riluzole 和 oxaliplatin 可看化療後四週與十二週的差異。前批涵蓋[entecavir 與 griseofulvin](docs/atc3.md#s41b)。用 entecavir 查 vebicorvir 可看各週分母，查 bepirovirsen 可看歷史對照。開發環境用 `trial-visits` 重播試驗登錄。前批涵蓋[pramipexole、dinoprostone 與 levamisole](docs/atc3.md#s39b)。查 PGE2 與 histamine 可看時相差異，與 methacholine 可查未解結果。研究夥伴含激發物與疫苗抗原。用[跨批差異](docs/architecture/atc3/reading-changes-s53b.json)查看新增待讀組別。前期包括[抗體反應與加藥研究](docs/atc3.md#s38b)。用 `tetanus toxoid` 查 fingolimod 可比較第三週及第六週。批次收錄用 `intake --receipts` 可同步輸出驗證過的檢索收據。前一批為[L-carnitine 三對、四篇](docs/atc3.md#s37b)。用 `CARNITINE L-` 查 insulin 可看靜脈輸注的血漿總肉鹼，不能套用咀嚼錠。另見[hCG 激發與三項差異](docs/atc3.md#s36b)。另有[同一篇皮膚激發試驗的五對研究](docs/atc3.md#s35b)。查 pancreatin 與 omeprazole 可分開[兩個劑量下的結果](docs/atc3.md#s34b)。查 cefixime 與 irinotecan 可看[耐受量與暴露差異](docs/atc3.md#s33b)。查 insulin glargine 與 insulin lispro 可分開[血清峰值和血糖鉗夾時序](docs/atc3.md#s32b)，不可據此混合注射。用 pyridostigmine bromide 分別查 pirenzepine 與 ranitidine，可看[同篇兩組腎清除率比較](docs/atc3.md#s31b)。查 carbimazole 與 theophylline 可見[病況變化及解讀限制](docs/atc3.md#s30b)，有本機原始收件可用 `replay-intake` 重播。查 cyanocobalamin 與 omeprazole 可分開蛋白結合型及游離型，查 sodium cromoglycate 與 histamine 可看[給藥順序及終點](docs/atc3.md#s29b)，兩者均不得轉用點眼液。查 mosapride 與 omeprazole 可看摘要與正文數值差異。Imatinib mesylate、tamsulosin HCl、oxytocin 分別有三、三、四位研究夥伴。另查 imatinib mesylate 與 simvastatin 可見同篇摘要與正文 AUC 倍數差異，這一對暫不計分。436 個不同名稱中 419 個有檢索線索，299 個有至少三位研究夥伴，對應 459 席中的 320 席。額外 10 個高風險成分也都達到三位研究夥伴。產品適用性待核。僅取給付價大於零時有 19 類排序或名單改變。
[逐席待查清單](docs/architecture/atc3/triage-114-u84b.json)涵蓋其餘 139 席，另[逐一回查上批十二個只差一位夥伴的成分](docs/architecture/atc3/last-partner-s42b.json)，依當時缺口保留缺證原因與下一步。清單區分可讀摘要、待取摘要、待查成分名稱及其他來源。[跨批閱讀清單](docs/architecture/atc3/sweep-114-u84b.json)以 PMID、藥對及摘要雜湊區分已讀資料，保留同篇其他組別。[批次收錄](docs/atc3.md#s27b)加上 `--study-details` 可查已讀試驗組的設計、終點、方向與爭議。候選文獻不計入研究涵蓋率。

執行 `python scripts/atc3_product_evidence.py names` 可重播 [459 席名稱稽核](docs/architecture/atc3/name-audit-114.json)。用 `lookup AC13985209` 可查 testosterone 與肌注酯型的差異。成分文字相同也無法證明臨床可替代。

[19 席藥證回查](docs/architecture/atc3/registry-114-s13b.json)新增一筆唯一通關對照，合計 441/459。用 `python scripts/atc3_product_evidence.py lookup BR00091223` 查含 R 的識別碼，或 `lookup BC26421100` 查同名 oxycodone 膠囊。候選仿單的 17 組提及不計入產品對照或研究涵蓋率。

開發環境可用 `python scripts/atc3_product_evidence.py lookup BC21914100` 按健保碼[對照台灣仿單及研究](docs/atc3.md)。用 `python scripts/atc3_product_evidence.py study-delta --batch u84b` 逐一列出變動的研究組別及所有對應健保碼。同一次查多碼可用 `lookup-many N004564321 AC56316100 BC21914100`，只驗證一次歷次資料。可用 `python scripts/atc3_product_evidence.py retry-plan` 查剩餘下載工作，加 `--batch s76b` 重播原先 56 席的逾時清單。[61 個網址均已取得回應](docs/atc3.md#s77)，含一份夾帶 HTML 的 PDF，已隔離。另有已註銷軟膏 N004564321 缺仿單連結，鼻內及吸入研究僅供成分檢索。用 `lookup AA10654277` 可查同證三份附件與先前逾時紀錄。本次審核 320 席，260 份仿單收件（其中 17 份 PDF 無文字、9 份未能從文字核實證號）、290 項對照。`lookup KC00735209` 可依用途分辨 glucagon 的注射途徑。`lookup AC47473421` 可見五篇血管內給藥研究與 atropine 點眼液的途徑差異。`lookup BC27086100` 可區分複方註腳與獨立藥動試驗。`lookup AC46989100` 可查 cimetidine 和 ketoconazole 的兩組未解差異。`lookup BC248774FK` 可查鼻噴劑暫停採用肺部吸入研究的原因。排除 27 項未解來源差異後，38 席有至少三項對照。`lookup BC23986100` 可查新研究使既有配對重新列為待查的原因。`lookup BC22712221` 可查化療輸注順序與 verapamil 的途徑差異。`lookup AB47516100` 可查兩藥相隔兩小時、先後順序卻相反的實例。`lookup BC25289209` 可查注射劑已核對與暫停的研究，`lookup BB26414100` 可查死亡事件歸因差異。`lookup A024390100` 可查已註銷藥證的停止理由。`lookup BC26536100` 可查跨兩節的五項研究，`lookup BC25021100` 可查製劑未確認的停止理由。`lookup BC23346329` 可見 tacrolimus 軟膏的途徑限制。`lookup BC26968100` 可見只在藥物動力學章節找到的五組對照。另用 `lookup AC373441G0` 可查 aspirin 與 methotrexate 的兩項未解研究，未認定臨床適用性。

[證據與模擬交班](docs/simulation-handoff.md)示範如何從原始研究回答交互作用問題，以及何時才需要重播合成模型或引用 Lean 4 定理。宿主已平行執行兩筆合成 PK 查詢，8 個濃度值均在工程容差內。另提供離線重播與反例。

雙面刻印用 `{"intent":"appearance","query":"appearance","context":{"imprint":"C75","reverse":"A100"}}`。可選本機圖片比對。單一候選仍須核對原包裝，不能據此服用。

[台灣 r12 圖片涵蓋率](docs/appearance.md#large-results)由 6,656 提升至 6,734 / 6,878 個連結（97.91%）。222 個超限位置補回 78 筆，144 筆傳輸未完成。圖庫須獨立建置，公開檔只含來源與查核結果。

RC2 的 370 次 MCP 查詢全數停查。新增的 78 張同源縮圖都把來源列排第一，但 45 次前三名含其他藥證。取其中可核對刻印的 50 例，另加刻印後混入其他藥證的次數從 18 降到 0。舊庫有兩個未見品只回傳一個錯誤候選，即使單一命中仍應查原包裝。

[自攝收錄與跨裝置驗證](docs/capture-study.md)提供私有清單、分組規則與三台裝置共 52 張的先導規劃。合成反例已驗證流程，尚無真實裝置辨識率。

[第三批台灣藥錠圖片實測](docs/appearance.md#tablet-results)合併後本機索引有 631 筆參照，涵蓋 546 列。兩種含量共用原圖時，即使刻印符合一方仍停查。公開查核資料與建置方式，原圖與向量未發布。

[台灣藥錠評測與整列外觀線索](docs/appearance.md#tablet-plan)保留多色及多圖的原始關係。1,112 列新增線索不推定照片的正反面或顏色對應。

[圖片比對實測](docs/appearance.md#visual-cases)取得 64 筆、通過 63 筆，去重後為 51 份原件。模型在沒有同組參照時仍可能回傳其他品項，僅供離線重播。

[台灣外觀衝突資料集](docs/appearance.md#conflicts)收錄 346 組。即使只顯示一筆，仍會提示所有候選的劑型或成分代碼差異。

[兩種藥都刻 PL T20](docs/appearance.md#replay)。只收錄一張照片也要保留另一個外觀相同的品項。

核對藥品身分先用 `{"intent":"identify","query":"衛署藥製字第０４９７１９號"}`。名稱只能列出消歧線索，單筆命中也不自選藥證。見 [TW Core 輸出與 HL7 驗證紀錄](docs/fhir.md#identity-export)。

[四宿主身分查詢實測](docs/agent-evaluation.md#identity-replay)用同一本機模型做四題配對，分開記錄有證據的回答、無依據選擇、拒答與 token。尚無臨床錯藥率下降的證據。

[四個宿主實測](docs/agent-evaluation.md#host-replay)記錄 Codex、Cline、OpenCode、OpenClaw 的固定呼叫與快取處理。另見[搜尋和醫療格式規劃](ROADMAP.md#search-path)。

[哪一層知識值得長期維護？](docs/agent-evaluation.md#knowledge-scope) 優先整理能改變判斷、可回查且能跨工具重用的藥品事實。以製劑差異和抗生素目錄示範怎麼決定收錄深度。

[咳嗽反射改變，患者的咳嗽也改善嗎？](docs/curation.md#endpoint-evidence) 比較 003241 和 003809，分開查看誘發咳嗽、自然咳嗽與痰液清除的研究。研究條件不同，無法由此排列兩藥的療效。

[同一筆 INR 7.2，發生在第幾天？](docs/architecture/ddi-evidence.md#registry-signals) 從台灣藥證 001535 查到 noscapine，能分開查瑞典 8 件與挪威 4 件疑似通報。瑞典正文寫第 6 天，表格寫第 5 天。Agent 可分別引用兩處，並停止推算發生時間。

[摘要說兩倍，表格為何是 2.50？](docs/architecture/ddi-evidence.md#dose-strata) 以藥證 002573 和 midazolam 查原文表 4。保留兩組研究劑量、劑型、信賴區間及尚待釐清的時窗。

[活性代謝物變少，止痛作用一定減弱嗎？](docs/architecture/ddi-evidence.md#tramadol) 從藥證 056706 查兩篇 tramadol 併用研究。分開查看原藥、代謝物、冷壓痛與壓痛耐受閾值。

[成分映射卡住，還能查到什麼？](docs/curation.md#label-precautions) 比較衛署藥製字第048766號與第015461號。兩份仿單都提及抗凝血劑，前者列在「請勿使用」，後者列在「使用前請洽醫師診治」。第 90 版收錄 43 份仿單的 518 項警語索引，兩張藥證仍保留成分疑義。[第 91 版](docs/curation.md#selected-sections)接入另外六張的仿單選段。047884 的第 7 節明示缺資訊，第 5 節仍有併用警語。可另查[特定配對研究](docs/architecture/ddi-evidence.md#psychomotor)。[仿單提到的 120 人試驗](docs/architecture/ddi-evidence.md#unnamed-trial)已追查 10 篇候選，原始研究仍未確認。[六份仿單](docs/architecture/ddi-evidence.md#tolton-history)重複同組數字，對積蓄作用的說法也都互相矛盾。

[7.58 和 1.9 都在講 apronalide 嗎？](docs/curation.md#reporting-signals) 查衛署藥製字第016432號。第 89 版將日本 JADER 研究的整類藥品通報勝算比與成分分層比較分開。無法據此估計台灣服藥者的發生率。另見[歷史紫斑症研究](docs/curation.md#historical-case-series)的判讀限制。

[代謝探針](docs/architecture/ddi-evidence.md#noscapine)把實測比值與 warfarin 模型預測分開。[第 88 版](docs/curation.md#scanned-endpoints)固定 2,472 組成分與藥證配對均有原始研究連結。新增的 67 組來自同一篇大鼠實驗，人體排痰效果仍未知。

[同一成分能沿用另一種製劑的數字嗎？](docs/architecture/ddi-evidence.md#formulation-arms) 查 046732，分開讀取兩項 glyburide 試驗。查 011061，辨認多藥對照組並停止推論單一成分療效。這兩種限制可直接傳給下游 Agent。

[逐證查詢驗收](docs/curation.md#scanned-endpoints)涵蓋本批 491 張相關藥證及 171 張停止案例。前者有 409 張至少一項成分連到本批人體研究。

[哪些搜尋結果不能當成人體證據？](docs/architecture/audits/tw-20261214-animal-followup-r12-v88.json) 追查舊文獻時保留零命中的原查詢，分開記錄檢驗用內標及真正的用藥暴露。

[同一篇研究的兩個 p 值，可以直接比較兩藥嗎？](docs/curation.md#isomer-evidence) 用 049170 和 003241 查 dl-methylephedrine、pseudoephedrine。兩個 p 值各自對照安慰劑，Agent 會保留比較對象、研究用量和未知的兩藥直接檢定。

[如何衡量複方研究覆蓋？](docs/curation.md#scanned-endpoints) 固定待查的 2,472 組藥證與成分配對，有研究連結的由 1,671 增至 2,472。另列僅有動物實驗的群組及研究衝突。

[七列處方標示空白，能確認每粒成分嗎？](docs/curation.md#grouped-prescription) 049170 的詳細處方只有一個每膠囊表頭。兩版同證仿單都明列八項含量，查詢保留原始空欄與包裝限制。

以 049170 和 warfarin 實查，八項中只有 acetaminophen 命中四篇研究。每粒 300 mg 無法推得每日用量，其他七項未命中仍屬未知。[重播取件紀錄](docs/curation.md#unchanged-exports)可核對十份 TFDA 與健保原件是否變動。

[同成分且由官方連結的 PDF，能直接引用嗎？](docs/curation.md#azole-history) 026698 是凍晶注射劑，歷史 PDF 首頁卻印著 026308，一張已註銷的膜衣錠藥證。Agent 可查兩份登記、包裝標示、版本與原件指紋，並保留衝突。

[仿單第 10.1 節寫無資訊，還能查到機轉嗎？](docs/curation.md#itraconazole-solutions) 兩張 itraconazole 液劑在第 10.2 節及歷史 PDF 有體外證據。獨立群組從 2/5 增至 4/5。

[八項含量數字都相同，為何還要停？](docs/curation.md#label-conflicts) 027096 的膠囊舊仿單寫「每錠含」。046615 的印刷製造廠與登記名稱相異。兩案都回傳證據及待查事項，停止交互作用推論。

[依回收公告當時的品名或持有者查詢](docs/organization-history.md#recall-names)。本機 r12 索引保留 1,718 筆公告品名，回傳命中列與批號，未連到藥證的 62 列另存。

[仿單拼字不一致，能查到登記處方嗎？](docs/curation.md#registered-formula) 017299 的兩版詳細處方與歷史 PDF 可核對五項成分。查詢保留兩版原文差異。

[健保沒列，就能排除這個成分嗎？](docs/curation.md#payment-comparisons) 022197 的仿單列出 acetaminophen，健保五期都沒列。共用查詢保留兩邊的原文與停止原因，讓下游檢索有據可查。

[追溯 Aciphex 歷版仿單](docs/architecture/ddi-evidence.md#aciphex)可查到 20 份美國文件的原頁及日期。七版沿用同一段研究條件，與原試驗紀錄仍有十倍差異。

[心房顫動消融案例](docs/architecture/ddi-evidence.md#ablation)展示怎樣用藥證追到原文表格。交互作用圖譜可查 128 篇原始研究。[兩篇明示術中使用未分段肝素的研究](docs/architecture/ddi-evidence.md#ufh)分別記錄術後軟顎出血及 30 日重大出血。無法估計加用肝素的額外風險，查詢仍回傳 `partial`。原始碼套件附[原文表 3 核對工具](docs/architecture/ddi-evidence.md#verify-table-3)與[兩篇 UFH 研究分組核對工具](docs/architecture/ddi-evidence.md#verify-ufh-cohorts)。

[機制資料完整性](docs/curation.md#mechanism-integrity)核對整組受保護的批次名稱、順序與完整內容。重播早期版本也使用同一套驗證。

Git 使用 `uv sync --locked`。離線部署需保留[同批驗證的兩個 wheel](docs/release-candidate.md#evidence)。程式鎖定本機 `pharmacy-mcp-evidence` 的版本與全檔指紋。台灣資料庫另建。

模擬藥品檔及公式沿用同一套讀取方式，明確指定的本機檔優先。資料套件的兩種發行檔共用[第 5 版證據索引](docs/curation.md#profile-archive)。原始碼包的 22 份核對紀錄也沿用此索引。藥證基線、針劑、抗生素學名與 ATC 對照也可由同一讀取介面還原原始位元組與來源指紋。原始碼套件另保留可無損還原的歷版缺口與處方核對紀錄。

**什麼時候值得查？** 一般藥理概念可以直接解釋。涉及特定藥證、指定日期的異動、多藥比對或研究衝突時，應查證來源。成分對照不完整或研究終點不符時，清楚說明還缺什麼。

**目前資料到哪裡？** [第四期交接](evals/phase4/readiness.md)分開列出本機資料庫、套件資料與未解缺口。[完整度檢查](docs/curation.md)目前為 incomplete。安裝套件不會自動取得台灣索引。

**實際改善多少？** [四題受控實測](docs/agent-evaluation.md#identity-replay)比較了兩版藥證查詢流程。使用與不使用 Plugin 的差異目前尚未驗證。[Agent 效益評測](docs/agent-evaluation.md)規劃用相同問題比較工具可用前後的正確率、遺漏、引用、停止判斷與成本，作為[長期維護](ROADMAP.md)的選題依據。

[台灣 TW Core 與院區部署](docs/fhir.md)說明如何由 FHIR 藥品代碼查藥證、健保和成分，以及多 Agent 共用服務的容量與授權界線。已用合成資料實測本機 HTTP 及健保碼精確查詢。應保留 `context.nhi_exact=true`，同碼多筆有效資料時停止，院區正式授權和吞吐量仍待驗收。
Linux 可啟用[同主機跨程序查詢上限](docs/fhir.md#同主機多程序共用名額)。跨主機總量與個別 Agent 配額需由院區閘道控制。
可信宿主可逐次綁定有版本的院內碼表。跨筆僅選配特定版本的 Medication 讀取，預設不追查。

[第一期評測候選](evals/README.md)已建立九類 100 題。分檔保留 TFDA 原始列、45 篇研究摘要與 10 份仿單定位，尚未獨立審閱或執行 Agent 對照。參閱[評分流程與就緒報告](evals/phase1/readiness.md)。
[第二期交接](evals/phase2/readiness.md)提供分批來源審閱與逐題裁決核對流程。

[同樣是 10 mg，成分就相同嗎？](docs/curation.md#panel-comparisons) 034818 的 TFDA 登記和仿單寫 HBr，健保五個期間都寫 HCl。查詢保留兩種鹽名和原始計量疑義，停止整證推論。

[日錠和夜錠的成分有何不同？](docs/curation.md#formula-basis) 049524 的夜錠多了 chlorpheniramine maleate。指定日夜欄可比較，未指定時停止。020125 則按每公克核對九項成分，瓶裝與罐裝規格另列。

[健保品名交叉查找](docs/source-discovery.md#nhi-title-leads)會列出同名異證、舊證字號與歷次給付紀錄。名稱相同只作查證線索。

[依成分安排藥理研究](docs/curation.md#target-followup)。932 張至少一項未指定單一標的的藥證中，320 張僅一項待查，612 張有多項。可追查既有受體研究、仿單章節與未解差異。

[交互作用追查](docs/architecture/ddi-evidence.md#current-follow-up)整合 15 組待辦及下一步。九組已有補充來源，仍保留原始問題。[兩次研究編號檢索](docs/architecture/audits/ddi-20261214-study-ids.json)僅在擴大條件後取得 21 筆，兩項終點仍待查。

[成功連線就取得仿單嗎？](docs/source-discovery.md#missing-insert-links) 30 張缺仿單連結的未解藥證都回傳 HTTP 200，實際只有查詢表單。另用 049170 對照完整證號與成分章節。

[歷史仿單清單](docs/curation.md#history-inventory)保留第 66 版全部 182 張未解藥證。89 個歷史 PDF 連結中有 3 個指向同證相同檔案。

[查不到列名候選，還能回答什麼？](docs/antibiotic-handoff.md#antibiotic-follow-up) 證據包 2026.12.15.7 逐筆追查 30 項基線缺口。七張藥證提供五種藥的作用機制，包含三種前驅藥。活化途徑、標的、註銷日與成分候選分列。

[證據包 2026.12.15.6](docs/antibiotic-handoff.md#vials-and-syringes) 新增 11 組每瓶規格，另列三種針筒的標示與充填量。82 筆抗生素中，53 筆有成分候選，7 筆僅有標示，22 筆兩者皆缺。

[證據包 2026.12.15.5](docs/antibiotic-handoff.md#meropenem-hydrate)區分 meropenem 三水合物重量和無水活性量。1 g 包裝證據僅適用該規格。

**如何交給下游 Agent？** [每錠含量案例](docs/antibiotic-handoff.md#tablet-evidence)區分 bedaquiline 的兩種規格、鹽重及活性量。可[重播藥證、學名及錯配案例](docs/antibiotic-handoff.md#tablet-replay)。[證據包 2026.12.15.4](docs/antibiotic-handoff.md#vial-discovery)在 82 筆抗生素中以目錄 ATC 找到 45 筆成分候選，加入獨立分類後有 53 筆。該版另 6 筆僅有仿單規格。可按證號查詢每瓶完整組合與規格衝突。[抗生素辨識](docs/antibiotic-handoff.md)保留成分、劑型、單位與未解欄位。[原始研究](docs/architecture/ddi-evidence.md#azole-statin)目前連結 131/138 組，仍有 [8 個研究終點缺證和 7 組未解差異](docs/architecture/audits/ddi-20261215-actions-azole-statin.json)。配對、終點與差異分開計數。

[原料藥名稱對照](docs/curation.md#material-names)可追查拼法差異。已註銷藥證只供核對歷史名稱，同碼不能證明供應商或劑量當量。

[用學名初篩台灣抗生素藥證](docs/antibiotic-handoff.md#screen)。使用 `tw-graph` 的 `view=screen` 先看每頁候選與停止原因，再查原件。ceftazidime 可找到成分候選，規格仍未確認。

[原料同名就能套用同一份研究嗎？](docs/curation.md#material-keys) 45 群原料中找到三組同名異碼、兩組同碼異名。查詢逐項列出登記差異。`material_follow_up` 按名稱列出須補的規格，保留分子組成未知。

[查到成分，為什麼還要停止？](docs/curation.md#profile-followup) 衛署藥製字第016367號仿單寫每錠無水咖啡因 5 mg，外盒寫 15 mg。查詢保留兩份來源與未解原因。171 張停止藥證均可讀取 `follow_up.actions`。

[併用 voriconazole 後兩種代謝物都下降嗎？](docs/architecture/ddi-evidence.md#statin-table) 原表 0 小時的併用組數值較高，其餘四個時點較低。圖 2 和表 1 對前處理天數說法不同，查詢保留差異。

[16.89 倍指什麼？](docs/architecture/ddi-evidence.md#azole-statin) 證據包 2026.12.15.3 分開三名病人的五個濃度時點與動物 AUC。新增四組抗黴菌藥與 statin 配對，累計 131/138 組有研究連結。原七組重新追查後仍未解。

[查不到仿單，能核實哪些成分？](docs/curation.md#registry-names) 證據包 2026.12.15.2 比對 26 張藥證、167 筆成分列。九筆舊證候選關聯中有四筆的成分碼不同，無法沿用舊處方。

[缺單位還能回答什麼？](docs/curation.md#missing-fields) 衛署藥製字第029862號登記值為 2.49，單位空白。仿單標示每毫升 2.49 mg。歷史版賦形劑另列甘草萃取物，電子版未列該名稱。證據包 2026.12.15.1 保留這項差異和空欄，供下游查證。

[甘草萃取物能套用甘草酸研究嗎？](docs/architecture/ddi-evidence.md#licorice) 證據包 2026.12.14.95 新增三篇人體研究、六組配對。製劑與終點分開列出，保留台灣產品未標示的含量。

[同類抗凝劑能共用研究數值嗎？](docs/architecture/ddi-evidence.md#hypericum) 聖約翰草與 rivaroxaban 有特定製劑的人體試驗，apixaban 仍缺配對測量。可用兩筆查詢檢查 agent 是否保留這個差別。

[12 月 14 日 23:58 至 15 日 00:00 UTC 原件核對](docs/curation.md#export-dates)確認十份 TFDA 與 r12 一致，健保檔與 225,124 列的 r2 一致。[證據包 2026.12.14.94](docs/curation.md#prescription-tables)比對 49 張電子仿單共 343 列。查 048683 可看到詳情頁表頭寫日錠，表內的 diphenhydramine 卻只對應夜錠。可指定日、夜分別查詢。

[版本紀錄](docs/evidence-history.md) · [固定群組未解清單](docs/architecture/audits/tw-profile-gaps-r4-v94.json) · [重建與來源核對](docs/curation.md#固定分母驗收) · [組織異動](docs/organization-history.md) · [公開線索](docs/source-discovery.md)

[建置流程](docs/curation.md#release-compression)逐檔核對 wheel，並比對整份原始碼 tar。安裝端沿用標準 ZIP 與 gzip。

原始碼包保留 r12 第 94 版案例與終點報告及第 4 版抗生素重播基線。較早報告可從 Git 或文件網站取得。

[套件快速入門](PACKAGE.md) · [English](README.md) · [說明網站](https://u9401066.github.io/pharmacy-mcp/) · [架構](ARCHITECTURE.md) · [連接器指南](docs/connectors.md)

[安裝 Codex／Claude Code Plugin、建立藥品圖譜與追蹤公告](docs/agent-plugin.md)

[1.0.0 發布驗收](docs/release-candidate.md)提供移轉步驟、離線案例、資料授權範圍和回滾方式。

[台灣藥證藥理查詢](docs/agent-plugin.md#tw-profile)以 `tw-profile` 精確比對成分碼與名稱，可比較標的、前驅藥、併用研究與異動。需本機 tw-graph/2 快照。美國與歐盟機制來源保留版本及地區限制。

[交互作用機制圖譜](docs/architecture/ddi-evidence.md)支援配對、機制、PMID、未解差異與藥物比較。原先 8 個待補終點與 6 組未解差異均已再查，仍需追蹤。藥理比較限研究用途，尚未獨立覆核。見[兩條長期主線](ROADMAP.md)。
查交互作用時讀取 `open_questions`。即使已有 PMID，仍可能缺少指定終點，回應會標為 `partial`。

[固定 276 張藥證](docs/architecture/audits/tw-profile-gaps-r4-v2.json)的完整成分映射由 237 張增至 276 張。[固定 372 張](docs/architecture/audits/tw-profile-gaps-r4-v3.json)由 357 張增至 372 張完整。[固定 1,402 張](docs/architecture/audits/tw-profile-gaps-r4-v94.json)完整映射由[第 4 版基線](docs/architecture/audits/tw-profile-gaps-r4-v4.json)的 657 張增至 1,231 張（87.80%），171 張須停止。這只計算 TFDA 所列成分的映射，不代表全台覆蓋、臨床覆核或交互作用證據充分。

[台灣結構化查詢](docs/agent-plugin.md)可用 `tw-facts` 依藥證、成分碼、ATC 或概念查未覆核候選。[資料完整性報告](docs/architecture/audits/tw-20261214-r5.json)分開統計仿單連結、藥證欄位對照及實際抽取。

> **1.0 prerelease：** 所有內容只供參考，不構成醫療建議，也不能取代藥師、
> 醫師或經驗證的臨床決策支援系統。

## 閘道提供的保證

| 保證 | Runtime 行為 |
|---|---|
| Agent 單一入口 | `query_pharmacy` 接受一個 intent 或明確來源。完整伺服器另可依能力路由。 |
| 有界平行查詢 | 管理者控制 provider 數、同時執行數、timeout、payload 與結果上限；caller 不能放寬。 |
| 服務範圍 | 醫囑操作已移出本庫。FHIR 僅供讀取，隨附模擬藥品檔，未附舊腎功能調整表。 |
| 穩定機器輸出 | 完整伺服器的 32 個工具與 Plugin 的三個工具均回傳 `QueryResponse` v1.0 `structuredContent`；JSON/Markdown 只是 deterministic view。 |
| 部分成功 | 單一來源失敗或不支援，不會抹除其他來源的成功結果。 |
| 證據可追溯 | Provider payload、來源、警告、typed errors、執行 policy 與文件 locator 分開保留。 |
| 院內安全邊界 | FHIR 唯讀；path、SQL、endpoint、URL、resource 與輸出欄位皆由管理者 allowlist。 |

## 架構總覽

![Pharmacy MCP clients、閘道分層、provider、回應契約與信任邊界](docs/assets/pharmacy-mcp-architecture.svg)

閘道會先解析相容 provider；若超出設定的 provider budget，就在任何 upstream
request 發生前 fail closed。接受的 provider 才會進入 semaphore。Timeout 從取得
execution slot 後才開始，避免把排隊時間錯算成 upstream timeout。

```mermaid
flowchart LR
    A["MCP client"] --> Q["query_pharmacy"]
    Q --> R{"解析來源與<br/>capabilities"}
    R -->|"超出 budget"| X["Fail closed<br/>不呼叫 upstream"]
    R -->|"接受"| S["有界 semaphore"]

    subgraph P["獨立 providers"]
        P1["公共 APIs"]
        P2["TFDA / NHI"]
        P3["醫院 FHIR"]
        P4["SOAP / WCF"]
        P5["文件 / SQL / vector / web"]
    end

    S --> P1
    S --> P2
    S --> P3
    S --> P4
    S --> P5
    P1 --> M["保留 payload 與 provenance"]
    P2 --> M
    P3 --> M
    P4 --> M
    P5 --> M
    M --> O["QueryResponse v1.0<br/>ok · partial · error"]
```

## 知識與 API 覆蓋

| 知識面 | 已整合 adapter 與行為 |
|---|---|
| 藥品識別與標籤 | RxNorm/RxClass、openFDA 全七個藥品端點、DailyMed、PubChem、MedlinePlus Connect |
| 證據探索 | PubMed、ClinicalTrials.gov、ChEMBL、Open Targets |
| 台灣 | TFDA 許可證、健保署官方每月藥品項目、藥價/ATC/有效日期、給付規則、藥名對照 |
| 醫院互通 | FHIR R4/R5 藥品、庫存與供應，另支援授權範圍內的 TW Core 用藥紀錄唯讀查詢 |
| 組織知識 | PDF、DOC/DOCX、CSV、XLS/XLSX、Markdown、text、唯讀 SQLite、vector gateway、固定 HTTPS 文件 |
| PK/DDI | 可信任公式 catalog、濃度時間估算、機轉式 CYP 抑制 screening、驗證 fixtures |
| 商業資料 catalog | DrugBank、FDB、Micromedex 維持 `license_required`；未授權時不抓取也不假裝啟用 |

`list_knowledge_sources` 是 runtime 真實狀態，會列出 capability、註冊狀態、
credential 需求與實作進度。[覆蓋矩陣](docs/coverage-matrix.md)與
[資料來源總覽](docs/data-sources.md)提供每個知識面的可執行證據。來源檢查由維運者執行，已停用自動排程。

## 對齊 FHIR 的院內查詢

FHIR adapter 對準常見藥事 workflow，但不會把不同 resource 強壓成會遺失資料的
共同最小 record。標準 FHIR resource 以原始 JSON object 回傳，保留 core fields、
`meta.profile`、`extension` 與醫院自訂 keys。共同 MCP layer 標準化的是查詢與
回應 envelope，不是臨床 resource 本身。

| 查詢意圖 | FHIR resources | Guardrail |
|---|---|---|
| 藥品識別與 formulary | `Medication`、`MedicationKnowledge` | 可設定 resource allowlist；有界搜尋結果 |
| TW Core 用藥紀錄唯讀查詢 | MedicationRequest、MedicationDispense、MedicationStatement | 需可信宿主授權。禁止工具輸入病人 ID 或寫入醫囑 |
| R5 庫存 | `InventoryItem`、`InventoryReport` | 依 capability 啟動；不支援的 resource 降級為 warning |
| R4 供應 fallback | `SupplyDelivery`，可選 `SupplyRequest` | 上線前可比對 server 宣告的能力 |

```mermaid
flowchart TD
    C["inspect_fhir_server"] --> M["GET [base]/metadata"]
    M --> CS["CapabilityStatement"]
    CS --> D["比對版本、resources、interactions、<br/>search params 與 profiles"]
    D --> G{"設定的 resource<br/>是否受支援？"}
    G -->|"是"| Q["唯讀 FHIR search"]
    G -->|"否"| W["相容性 warning"]
    Q --> B{"Bundle.type = searchset<br/>且 resourceType 相符？"}
    B -->|"是"| K["完整保留 FHIR JSON"]
    B -->|"否"| W
    K --> E["QueryResponse + FHIR provenance"]
```

設定 `PHARMACY_MCP_FHIR_BASE_URL` 才會註冊 adapter，之後呼叫
`inspect_fhir_server`，即可將 live server 契約與設定的 resource 集合比對。
Bearer credential 由 `SecretStr` 設定讀取，不接受 MCP argument，也不會出現在
tool output。詳見 [FHIR 與庫存](docs/fhir.md)。

## 可引用文件、SQL 與院內 API

組織連接器只提供窄化的 retrieval capability，不會暴露通用檔案、資料庫或網路 client：

- File search 只查設定 roots 與支援格式。每筆 match 包含 opaque stable document
  ID、extracted-text SHA-256、精確 half-open 字元 span、行範圍及周邊 snippet。
- `read_knowledge_document` 只接受搜尋取得的文件 ID，最多回傳 50,000 字元。
  搜尋與讀取共用檔案數上限，回應的中繼資料不含本機路徑。引用時請保留 ID 與雜湊。
- SQLite 以 `mode=ro` 開啟，使用管理者宣告的 table、search columns、output
  columns 與 bound values，永不接受 caller SQL。
- Vector gateway 只接收 query、limit 與明確 vector filters，不轉送 patient context。
- Web retrieval 僅使用固定、無 credential 的 HTTPS URLs，不跟 redirect，並設
  SSRF 與 byte limits。
- SOAP/WCF 是泛化設定式 provider，具備 TLS 驗證、安全 XML parser、snapshot
  cache、record/byte limits 與 search/output field allowlists；真實院內契約留在 repo 外。

```mermaid
sequenceDiagram
    participant A as Agent
    participant M as Pharmacy MCP
    participant F as 允許的文件 roots
    A->>M: query_pharmacy(source=file, query=...)
    M->>F: 有界掃描 + 文字抽取
    F-->>M: matching text
    M-->>A: document_id + SHA-256 + 行/字元 locator
    A->>M: read_knowledge_document(document_id, offset, max_chars)
    M->>F: 在設定 roots 內解析 ID
    F-->>M: exact extracted-text span
    M-->>A: bounded content + revision + locator
```

請由[組織連接器指南](docs/connectors.md)開始設定。私有 API archives、真實
endpoint、action、credential 與 field contract 必須留在 ignored 本機設定，
不得複製進 commit 或 package。

## 快速開始

需要 Python 3.11+ 與 [uv](https://docs.astral.sh/uv/)。

```bash
git clone https://github.com/u9401066/pharmacy-mcp.git
cd pharmacy-mcp
uv sync --locked --all-extras
uv run pharmacy-mcp
```

相同 catalog 可透過 stdio、Streamable HTTP 或 ASGI 執行：

```bash
uv run pharmacy-mcp --transport streamable-http --host 127.0.0.1 --port 8000
uvicorn pharmacy_mcp.presentation.server:app --host 127.0.0.1 --port 8000
```

最小 MCP client 設定：

```json
{
  "mcpServers": {
    "pharmacy": {
      "command": "uv",
      "args": ["run", "pharmacy-mcp"],
      "cwd": "/absolute/path/to/pharmacy-mcp"
    }
  }
}
```

將 `.env.example` 複製成 ignored `.env`，只啟用部署需要的 connectors。Repo 內
範例完全使用 placeholder。

## 查詢範例

複合 MCP 查詢：

```json
{
  "query": "warfarin",
  "capabilities": ["identity", "label", "reimbursement", "formulary"],
  "sources": ["rxnorm", "dailymed", "tw-tfda", "tw-nhi", "local-formulary"],
  "limit": 10,
  "output_format": "json_compact",
  "locale": "zh-TW"
}
```

權威 top-level contract 永遠是：

```text
schema_version · status · data · sources · warnings · errors · meta
```

非 MCP workflow 可使用同一份契約：

```bash
uv run pharmacy-query warfarin \
  --source local-formulary \
  --capability formulary \
  --format json_compact
```

Python 可直接使用 `pharmacy_mcp.application.harness.PharmacyHarness`。Agent 可載入
bundled `pharmacy-query-contract` prompt，且必須保留七個 response fields、不得
補造缺失臨床事實，也不得把多來源扁平化成單一虛構權威。詳見
[Agent harness](docs/agent-harness.md)與
[response contract](docs/architecture/response-contract.md)。

## 預設安全邊界

| 邊界 | 預設姿態 |
|---|---|
| Credentials | 環境變數支援的 `SecretStr`；不接受 tool parameters |
| FHIR | 唯讀、驗證 TLS、resource allowlist、明確 patient context |
| WCF | 無 credential HTTPS URL、不跟 redirects、defused XML、有界 cached snapshot |
| Files | 僅設定 roots；拒絕 symlink、traversal、任意 path 與超大檔案 |
| SQL | SQLite URI `mode=ro`、allowlisted schema projection、bound values |
| Vector/web | 固定 endpoints、SSRF 限制、有界 outbound/inbound payloads |
| Multi-provider execution | Server-owned provider budget、semaphore、timeout、隔離 partial failures |

## 台灣健保與院內設定

NHI 預設使用維運方匯入的月資料，依台北日期檢查支付價起迄。TFDA 與 NHI 各自查詢。詳見
[台灣健保複合查詢](docs/taiwan-nhi.md)。

設定 `PHARMACY_MCP_FHIR_BASE_URL` 後才會註冊醫院 adapter。Bearer token 由
`SecretStr` 設定讀取。病人資料另需宿主逐次授權。院內資料連接器也採同樣的 allowlist 原則。請從 [.env.example](.env.example)、
[FHIR 與庫存](docs/fhir.md)及[組織資料連接器](docs/connectors.md)開始。

## 開發

```bash
uv sync --locked --extra dev
git config --local core.hooksPath .githooks
# Stage only the intended changes first
git hook run pre-commit
```

[AGENTS.md](AGENTS.md) · [CONTRIBUTING.md](CONTRIBUTING.md) 與
[SECURITY.md](SECURITY.md)。

## 授權

程式碼採 Apache License 2.0。外部資料集與商業知識庫仍各自適用其授權、
attribution 與臨床使用限制。
