# Pharmacy MCP · 給 AI Agent 的藥品證據工具

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/Model_Context_Protocol-server-00695C.svg)](https://modelcontextprotocol.io/)
[![FHIR R4/R5](https://img.shields.io/badge/FHIR-R4%20%7C%20R5-E34A6F.svg)](https://hl7.org/fhir/)
[![License](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Documentation](https://img.shields.io/badge/docs-GitHub_Pages-00897B.svg)](https://u9401066.github.io/pharmacy-mcp/)

![Pharmacy MCP 以單一受控查詢路由至 FHIR、公共 API 與組織知識](docs/assets/pharmacy-mcp-hero.svg)

Pharmacy 協助 Agent 從台灣商品與藥證找到實際成分，沿著作用機制追到原始研究，判斷哪些問題有證據、哪些仍有爭議。Plugin 使用 MCP SDK，與 CLI、Python 共用查詢及證據規則。

**什麼時候值得查？** 一般藥理概念可以直接解釋。涉及特定藥證、指定日期的異動、多藥比對或研究衝突時，應查證來源。成分對照不完整或研究終點不符時，清楚說明還缺什麼。

**目前資料到哪裡？** [第四期交接](evals/phase4/readiness.md)分開列出本機資料庫、套件資料與未解缺口。[完整度檢查](docs/curation.md)目前為 incomplete。安裝套件不會自動取得台灣索引。

**實際改善多少？** 目前尚未驗證。[Agent 效益評測](docs/agent-evaluation.md)規劃用相同問題比較工具可用前後的正確率、遺漏、引用、停止判斷與成本，作為[長期維護](ROADMAP.md)的選題依據。

[台灣 TW Core 與院區部署](docs/fhir.md)說明如何由 FHIR 藥品代碼查藥證、健保和成分，以及多 Agent 共用服務的容量與授權界線。已用合成資料實測本機 HTTP 及健保碼精確查詢。應保留 `context.nhi_exact=true`，同碼多筆有效資料時停止，院區正式授權和吞吐量仍待驗收。
Linux 可啟用[同主機跨程序查詢上限](docs/fhir.md#同主機多程序共用名額)。跨主機總量與個別 Agent 配額需由院區閘道控制。
可信宿主可逐次綁定有版本的院內碼表。跨筆僅選配特定版本的 Medication 讀取，預設不追查。

[第一期評測候選](evals/README.md)已建立九類 100 題。分檔保留 TFDA 原始列、45 篇研究摘要與 10 份仿單定位，尚未獨立審閱或執行 Agent 對照。參閱[評分流程與就緒報告](evals/phase1/readiness.md)。
[第二期交接](evals/phase2/readiness.md)提供分批來源審閱與逐題裁決核對流程。

[益風顆粒與糖衣錠](docs/curation.md#ycole)示範同名產品如何分開查。顆粒可核對七項成分，錠劑因仿單多列一項而停查。固定群組由 1,208 增至 1,209/1,402，193 張仍待釐清。

[補力蒙膠囊](docs/curation.md#supermon)可由藥證逐項查九種成分，分辨微克與毫克。固定群組由 1,207 增至 1,208/1,402，194 張仍停查。

[歐盟仿單與原始研究](docs/architecture/ddi-evidence.md#endpoint-scope)分開查詢類別警語、禁忌和實測終點。五組配對附來源，七組仍缺對應 PMID。

[咖啡因受體研究與龍腦](docs/curation.md#receptor-studies)分開標示 A1 配體置換與 A2A 受體占有率。兩張龍腦複方保留異構物和成分疑義。

[咖啡因與喹諾酮](docs/architecture/ddi-evidence.md#caffeine)可由熱龍藥證追溯四篇人體研究，也可在同一交叉試驗內比較不同抗生素對同一探針的影響。原群組 106/113，擴充後 110/117。

[葛根湯複方](docs/curation.md#nested-extract)區分每包浸膏、七項原藥材及三包標示量。熱龍可查五個成分，風龍缺每包表而停查。固定群組達 1,207/1,402。

[隨包證據](docs/curation.md#profile-archive)合併封裝台灣配方及交互作用資料，保留每份原始位元組和批次順序。

[複方浸膏與標示當量](docs/curation.md#mixed-formulas)核對井田 12 列，七項藥材不外推單一分子。克傷風與友露安分別因單位和拼寫疑義停查。固定群組達 1,206/1,402。

[甘草萃取物複查](docs/curation.md#extract-recheck)逐張核對 14 張藥證，保留同證異名、原料規格、口味及日夜欄位疑義。

[改源兩種製劑](docs/curation.md#botanical-powders)分開顯示藥材與單一成分。兩份仿單各有三項單位量和一日量無法精確互推。固定群組達 1,205/1,402。

[膠囊殼與有效成分](docs/curation.md#capsule-shell)把生達的 11 列登記分成 6 種有效成分及 5 種膠殼材料。固定群組達 1,203/1,402。另有一張複方錠的抗壞血酸含量不符，保留停查。

[歷史重建](docs/curation.md#固定分母驗收)涵蓋第 3 至 56 版共 54 份凍結報告。追加前用 `tw_gap_history.py plan` 核對既有指紋與逐版藥證差異。

[製劑重量與成分量](docs/curation.md#prepared-materials)讓 Agent 分辨衛克感每顆 209.91 mg 原料中的 200 mg 乙醯胺酚。固定群組 1,202/1,402，衛格熱飲的包衣組成仍待核對。

[甘草酸機制與每包成分](docs/curation.md#experimental-binding)新增一張固定群組映射，達 1,201/1,402。保留兩篇實驗研究的適用條件，另對仿單多列咖啡因的藥證停查。

台灣機制與配方批次在[原始碼和 wheel](docs/curation.md#profile-archive)共用無損封裝。每批還原後仍能與 Git 原件逐一比對。

[Voriconazole 藥證反查](docs/curation.md#voriconazole)由 0 增至 9/12 張。七種膜衣錠及兩種注射劑各自核對，兩張含量差異及一張版本未解時停止。固定 1,402 張群組仍為 1,200 張已映射。

用[藥證、成分或 DOI](docs/architecture/ddi-evidence.md#doi)回查同一篇交互作用文獻。下游 Agent 可引用已觀察到的事件，並取得未量測的終點及下一步。

[乙醯胺酚與 warfarin](docs/architecture/ddi-evidence.md#warfarin-inr)接入四篇隨機試驗摘要。Agent 可比較研究組別與藥證標示量，不能由 INR 變化推算個人出血機率。原有 105/112 組連結不變，擴充後 106/113 組。

[一日量與單錠](docs/curation.md#daily-total)由八項登記及七份包裝核對六錠合計。固定群組 1,200/1,402（85.59%）。兩種 Neusilin 標示精度仍待釐清。

[製備量與有效量](docs/curation.md#microcaps)讓 Agent 分辨微膠囊、賦形劑和另外添加的成分。保留兩列原料，只查一次乙醯胺酚。固定群組 1,199/1,402（85.52%）。

[恩必復每瓶規格](docs/antibiotic-handoff.md#salt-equivalence)把 avibactam 活性量、登記鈉鹽重量及配製後濃度分列，保留整證停止。

[共通成分與來源衝突](docs/curation.md#common-actives)讓 Agent 把六種口味的 30 列登記解析為五個成分，遇到同證仿單與包裝含量衝突則停止。固定群組 1,198/1,402（85.45%）。

[含量基準核對](docs/curation.md#unit-evidence)讓 Agent 區分每克與每包，並追溯每毫升、每錠、每粒的依據。17 張中 8 張解除含混，固定群組達 1,194/1,402（85.16%）。

[仿單與包裝交叉核對](docs/curation.md#package-reviews)補入三張液劑，固定群組 1,186/1,402。另五張保留包裝疑義，兩張的 ASTRAZAN 括註仍未解。

[逐證核對立體化學及膠囊殼](docs/curation.md#product-reviews)為四張同碼產品分別判定，只有一張達到完整映射。另保留妥痛膠囊的明膠重量衝突。固定群組 1,183/1,402。

[感熱痛液](docs/curation.md#shared-liquid)逐一核對三種口味的六份包裝與仿單。可查每毫升共通成分，保留 18 列且不加總。固定群組 1,182/1,402。

[發布資料](docs/curation.md)在 wheel 內合併壓縮台灣藥品批次。原始碼包保留各批 JSON，離線查詢不須解壓到磁碟。

[Rivaroxaban 與 itraconazole](docs/curation.md#oral-units)分別核對 29/29、2/5 張藥證。另三證保留仿單機轉缺漏或跨證衝突，不套用同成分其他產品的研究。

[重複列與每錠含量](docs/curation.md#repeated-tablets)逐證比對兩次仿單和官方包裝。固定群組 1,178 → 1,181/1,402，保留十列原始資料與外觀差異。

[里先安三張藥證](docs/curation.md#edoxaban)各自核對鹽重、游離鹼量及第 Xa 因子作用。三證另計 0 → 3/3，固定群組仍為 1,178/1,402。

[原研究終點表](docs/ddi-pk-tables.md)讓台灣藥證與成分查詢共用 19 組配對的 76 筆結果。口服、靜脈與腎清除率保留各自分母，遇正文與表格不一致時停止採用倍數。6 組差異均未解。

[第三十六版](docs/curation.md)新增 4 張口服液及糖漿的成分映射，達 1,178/1,402（84.02%）。保留每 100 mL 與每 mL 的原始基準，不合計不同口味，也不將甘草萃取物重量當成甘草酸含量。

[第三十五版](docs/agent-plugin.md#tw-profile)可分開查詢日夜配方與交互作用。8 張中 3 張可分欄，5 張有缺證。另由包裝和仿單核實每包重量，完整成分映射增至 1,174/1,402（83.74%）。

[第三十四版](docs/curation.md)從 1,402 張中核對 1,173 張完整成分（83.67%）。同一證號的仿單、包裝與登記若有品名或成分用字差異，Agent 可讀取兩側原文、來源與停止原因。

[第三十三版](docs/curation.md)新增 3 張製劑的完整成分映射，達 1,171/1,402（83.52%）。保留 Hesperidin 與 Hesperidine 的結構鍵差異、Senega 糖漿的 mg 與 mL 衝突，不換算包衣維生素 C 純重。

[來源包重建](docs/curation.md)可還原第 3 版擴充群組及第 4 至 43 版缺口報告。41 份原件在 Git 各自保存，發布驗收逐位元核對，並重算 40 次版本差異。

[第三十二版](docs/curation.md)核對 7 張 aspirin aluminum 藥證，達 1,168/1,402（83.31%）。分開鋁鹽標示量與 aspirin 母體，保留 PubChem 異名與 GSRS 組成差異。

[第三十一版](docs/curation.md)重查 25 張含混藥證。3 張核實完整成分，22 張回傳停止原因。固定群組達 1,161/1,402（82.81%）。查詢 048683 可分辨日夜錠，藥證層級停止合併。

[交互作用查證](docs/architecture/ddi-evidence.md)新增 E3810-A001-102 與 CVT 3011。查台灣 digoxin 藥證與 rabeprazole 時，仿單和試驗的維持量差異會觸發 `do_not_infer_dose`。

[第三十版](docs/curation.md)為 5 張複方加入逐證名稱核對，達 1,158/1,402（82.60%）。039056 的每錠 0.84 與 0.83 mg 分欄回傳，停止機轉及交互作用推論。

[第二十九版](docs/curation.md)新增 7 張複方，達 1,153/1,402（82.24%）。可比較 023984 與 055944 各自明列的單位含量，041790 的鹽型待核。

[第二十八版](docs/curation.md)新增咳貝坦、tipepidine、bromhexine 的單方機轉來源。11 張複方仍待整張核對，映射維持 1,146/1,402。

[第二十七版](docs/curation.md)新增 16 張甘草萃取物複方映射，達 1,146/1,402（81.74%）。以 011195 查到的 6 mg/mL 為萃取物重量。甘草酸含量未知，交互作用查詢未涵蓋該萃取物。

[第二十六版](docs/curation.md)逐份比對同一藥證的多份仿單。查 013666 可看黃錠與白錠的共通成分，查 031388 可見品名衝突。新增 9 張組成映射，達 1,130/1,402（80.60%）。

[第二十五版](docs/curation.md)核對 28 張 PDF，新增 7 張完整配方，達 1,121/1,402（79.96%）。查 036487 可見登記與仿單列出不同抗組織胺，查 050166 可分開讀取日夜錠。

[第二十四版](docs/curation.md)取得 032026 的內嵌成分圖，核對每粒六項。完成 1,114/1,402（79.46%），仍缺 288 張。

[第二十三版](docs/curation.md)核對 41 張網頁仿單，補齊 8 張，達 1,113/1,402（79.39%）。查 047807 或 055055 可取得分開的日夜配方，禁止合計。

[第二十二版](docs/curation.md)逐張核對 12 張複方，補齊 5 張，達 1,105/1,402（78.82%）。查 011850 可追溯每毫升五項成分，039645 仍因鹽型衝突停止。

[第二十一版](docs/curation.md)辨識三個鹽型代碼。034273、039645 登記與仿單鹽型相異，保留衝突。完整映射維持 1,100/1,402。

[第二十版](docs/curation.md)補齊 4 張複方，達 1,100/1,402（78.46%）。030564 保留每兩粒膠囊基準。302 張仍未解。

[第十九版](docs/curation.md)新增 7 種成分的藥理或生化資料及 2 個同義詞代碼。1,096/1,402 張完成映射（78.17%），306 張仍未解。查 039645 可見鹽型衝突。

[23 張缺碼藥證核對](docs/curation.md)保留了 039645 的鹽型衝突及 024428 的製粒材料重量差異。

[第十八版](docs/curation.md)新增 27 張影像仿單的結構化配方，固定群組達 1,092/1,402（77.89%）。Agent 能取得轉錄狀態及 11 張未採用的原因。310 張仍未解。

[原頁轉錄](docs/curation.md)記錄 38 份無文字層的 TFDA 連結文件。031762 的作用說明與成分表有出入，暫停映射。

[第十七版](docs/curation.md)核實 10 張複方，固定群組達 1,065/1,402（75.96%）。041827 通過，041828 因含量差異停止。337 張仍未解。

[第十六版複方](docs/curation.md)從補齊缺碼的 32 張中確認 18 張。固定群組 1,055/1,402（75.25%）。查 026510 可回溯六組共 48 列，僅列出每粒共通的八種有效成分。

[第十五版成分對照](docs/curation.md)區分鹽型身分、生化角色與受體作用。固定群組 1,037/1,402（73.97%），365 張未解。以 037317 查 B1、B2 與菸鹼醯胺的證據限制。

[同證多組處方](docs/curation.md)逐組核對仿單。011929 保留四列，回傳兩種共通成分，含量不相加。此批新增 14 張共通成分映射。

[抗生素學名查詢](docs/antibiotic-handoff.md)支援 37 個精確名稱。固定 82 筆啟用項目，沿用下游 ATC 可找到 44 筆候選，選用獨立分類可找到 52 筆。這是候選涵蓋率，未驗證臨床適用性。

[本機 r11](docs/curation.md)納入 4 種完整抗生素適應症表述，保留適用條件。藥證欄位新增 248 張，仿單新增 8 張待覆核。

[第十三版完整複方](docs/curation.md)依台灣仿單再核對 22 張藥證。1,019/1,402 張通過，383 張未解。五、六成分例外累計 60 張，限逐證核對的產品。

[第十二版成分對照](docs/curation.md)將固定群組從 982 推進至 997/1,402 張，405 張仍未解。日本原廠的成分用途以 manufacturer_component_role 區分，未確認標的時維持未知。

[FDA 審查報告](docs/architecture/ddi-evidence.md)涵蓋 4 組配對、6 個人體試驗。查詢 digoxin 與 conivaptan 可分開讀取單次與穩態比較。8 組指定終點及 6 組差異仍待追蹤。

[本機 r10](docs/curation.md)逐字核對正規化後的第二章與藥證適應症，新增 84 列待覆核候選。36 份文字不同，13 份整頁指紋異動另列。

[第十一版複方](docs/curation.md)核對 38 張藥證共 210 列。固定群組 944 → 982/1,402。劑型、單位、版本或數值有衝突即停止。

[抗生素每瓶規格](docs/antibiotic-handoff.md)可另核對 12 張藥證的 34 種標示。保留整證停止狀態，不推定可替代性。

[第十版與 r9](docs/curation.md)把馬來酸鹽同義詞和單一成分機轉分開核對，固定群組 939 → 944/1,402。另收三項抗生素機轉，重複規格仍停止。

[第九版機制與 r8 資料庫](docs/curation.md)新增六種抗生素的台灣單方仿單機制，固定群組另補 19 張至 939/1,402。TFDA 36、37 已重新完整取得，仿單候選 73/22,281，尚未獨立覆核。

[抗生素查詢交接](docs/antibiotic-handoff.md)從下游已就緒的藥物識別查台灣主 ATC 和完整成分。獨立查健保碼時可要求預期 ATC。院內品項、歷史標註與治療決策由外部系統管理。

[藥廠沿革查詢](docs/organization-history.md)可用八碼申請商統編及完整申請商或製造商名稱查藥證。r7 所見 712 個具名八碼統編中有 42 個對應多個名稱寫法，未確認更名日期。

院網追查延伸至 [18 份 TFDA 仿單](docs/architecture/audits/tw-20261214-labels-r6.json)。r6 的仿單候選從 44 增至 56 張。第八版成分映射達 920/1,402，482 張停止。

[多來源檢索](docs/source-discovery.md)由未解藥證產生搜尋式，離線比對長庚藥品頁及授權表格。同一院內碼有多筆商品時保留所有候選。

第七版在固定 1,402 張中由 910 增至 [914 張](docs/architecture/audits/tw-profile-gaps-r4-v7.json)。Guaifenesin 兩種別名以 TFDA 43 碼名及 PubChem CID 3516 核對，未推定劑型等效。

[第三期內部維運](docs/curation.md)可依完整藥證排定收錄順序，並攔下來源變更與映射退步。
[第三期交接](evals/phase3/readiness.md)列出未解清單，以及如何核對載入版本、研究待辦與套件內容。

[第六版資料](docs/architecture/audits/tw-20261214-completeness-v6.json)加入日本仿單與美國成分藥理。查衛署藥製字第013977號可看到 ethenzamide 的仿單與實驗差異，單一標的維持未知。

[台灣候選庫 r5](docs/architecture/audits/tw-20261214-r5.json)更新成分、ATC 及外觀。TFDA 36、37 下載不完整，沿用舊版，查詢回傳 partial。仿單候選 44/22,281，獨立覆核 0。

[研究再查](docs/architecture/audits/ddi-20261214-revisit-queue.json)新增 6 篇原始研究，98 篇研究連結到 105/112 組。8 個終點與 6 組差異仍未解。

[九題公開校準案例](evals/README.md)涵蓋複方漏項、批號回收與研究終點等問題，供開發者核對評分規則。

[English](README.md) · [說明網站](https://u9401066.github.io/pharmacy-mcp/) · [架構](ARCHITECTURE.md) · [連接器指南](docs/connectors.md)

[安裝 Codex／Claude Code Plugin、建立藥品圖譜與追蹤公告](docs/agent-plugin.md)

[1.0.0a2 發布準備](docs/release-alpha2.md)提供移轉步驟、離線案例、資料授權範圍和回滾方式。

[台灣藥證藥理查詢](docs/agent-plugin.md#tw-profile)以 `tw-profile` 精確比對成分碼與名稱，可比較標的、前驅藥、併用研究與異動。需本機 tw-graph/2 快照。美國與歐盟機制來源保留版本及地區限制。

[交互作用機制圖譜](docs/architecture/ddi-evidence.md)支援配對、機制、PMID、未解差異與藥物比較。418 條角色關係、112 組配對，其中 105 組連到原始研究。原先 8 個待補終點與 6 組未解差異均已再查，仍需追蹤。藥理比較限研究用途，尚未獨立覆核。見[兩條長期主線](ROADMAP.md)。
查交互作用時讀取 `open_questions`。即使已有 PMID，仍可能缺少指定終點，回應會標為 `partial`。

[固定 276 張藥證](docs/architecture/audits/tw-profile-gaps-r4-v2.json)的完整成分映射由 237 張增至 276 張。[固定 372 張](docs/architecture/audits/tw-profile-gaps-r4-v3.json)由 357 張增至 372 張完整。[固定 1,402 張](docs/architecture/audits/tw-profile-gaps-r4-v6.json)完整映射由 753 增至 910 張，492 張須停止。這只計算 TFDA 所列成分的映射，不代表全台覆蓋、臨床覆核或交互作用證據充分。

[台灣結構化查詢](docs/agent-plugin.md)可用 `tw-facts` 依藥證、成分碼、ATC 或概念查未覆核候選。[資料完整性報告](docs/architecture/audits/tw-20261214-r5.json)分開統計仿單連結、藥證欄位對照及實際抽取。

> **1.0 prerelease：** 所有內容只供參考，不構成醫療建議，也不能取代藥師、
> 醫師或經驗證的臨床決策支援系統。

## 閘道提供的保證

| 保證 | Runtime 行為 |
|---|---|
| Agent 單一入口 | `query_pharmacy` 依明確來源或 capability 路由不同協議的 provider。 |
| 有界平行查詢 | 管理者控制 provider 數、同時執行數、timeout、payload 與結果上限；caller 不能放寬。 |
| 穩定機器輸出 | 全部 35 tools 回傳嚴格 `QueryResponse` v1.0 `structuredContent`；JSON/Markdown 只是 deterministic view。 |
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
| 醫院互通 | FHIR R4/R5 藥品、醫囑、調劑、庫存與供應；設定式 SOAP/WCF；bundled formulary |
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
| 病人醫囑與調劑 | `MedicationRequest`、`MedicationDispense` | TW Core 模式限可信宿主綁定授權，拒絕工具傳入病人 ID |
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
