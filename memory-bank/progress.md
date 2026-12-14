# Progress (Updated: 2026-12-14)

## Agent 效益與長期維護

5428fb4 後新增 target_followup。以解析結果建立 48 組成分、45 組原料與投入物的工作清單，逐證比對既有 928 張清單。凍結報告不變，未將多標的、原料或矛盾線索當成新增映射。

8af4faa 後第 71 版。017425 以盒上衛署證號核實仿單衛屬的差異。009495 保留 active_boundary 和 manufacturer_conflict。494 例只變更兩例。固定 1,227/1,402，175 未解，219 項待查，928 張缺單一標的。

6555448 後以第 70 版相同 92 份原件建立 PE3，減少 9,616 bytes，舊版與新版均依原件指紋重播。未改動藥證及交互作用分母。

4957e40 後第 70 版。GSRS 與 PubChem 區分外消旋鹽與 dex 單一異構物。031056、042436、043792 補齊。011879 改列萃取物規格缺口。494 例只變更四例。固定 1,226/1,402，176 未解，927 張缺單一標的。TFDA 十檔與健保檔重取指紋不變。

8420703 後建檔 179 張藥證的 224 項待查，含 26 張缺 39 列與 4 張缺仿單連結。完整度報告逐位元組不變，工作清單不發布。

a804cb7 後第 69 版。037172 由仿單貯存欄下方證號及背標補齊。031698 查到印刷證號，印刷與登記廠名不同，待取得變更核定資料。494 例只變更這兩例。固定 1,223/1,402，179 未解，924 張缺單一標的。

de54d47 後雙向重播 14 組待辦，四組藥審、兩組來源適用範圍、一組病例、兩組人體表格，其餘五組沿用原查證限制。維持 8 個終點、6 組差異及 110/117 組連結。

2176dee 後第 68 版。038624 核對三份電子擷取、歷史仿單與五個包裝檔。新增一例，原 493 例未變。固定 1,222/1,402，180 未解，923 張缺單一標的。TFDA 十檔與健保檔重取同指紋，保留 r11、r2。

da74088 後合併封裝六份台灣對照檔，藥證、針劑及抗生素重播統一讀取。第 67 版證據指紋及群組不變。

38c150c 後第 67 版。042079 同證兩份歷史紙本、三版電子仿單與 026824 空膠囊資料支持每粒六項共用成分。12 列分組追溯。493 例僅此例變更。固定 1,221/1,402，181 未解，922 張缺單一標的。保留 027096 錠與膠囊差異、034818 和 058634 基準缺口。

第 66 版未解 182 張，55 張有歷史清單，97 張僅見 PDF，30 張未列仿單。兩次讀取 109 個歷史連結，86 份相異 PDF、3 筆重複、20 筆電子成分段落。沒有因此改變映射。

d5709f1 後第 66 版。比對 7 張藥證的 18 筆當期連結與 7 筆歷史連結。僅 052586 補足。核對舊版的來源與廠商上傳標記，不作核准日期。固定 1,220/1,402，182 未解，921 張缺單一標的。

3065616 後將隨包證據的重複指紋建表，保留原始批次與驗收上限，更新格式不計藥證進度。

a03ef30 後第 65 版。兩張已註銷原料藥證與 GSRS 支持同碼登記名稱，僅 024045 完整對應。036501 需鉀鹽原料規格或核准更正。固定 1,219/1,402，183 未解，920 張缺單一標的，DDI 待辦不變。

fcbf74a 後第 64 版。051525 同證仿單每粒四項相符，兩張註銷原料藥證及 GSRS 75S19OE56R 核對歷史拼法。原 salt_spelling 留在 prior_product_check。覆蓋 1,218/1,402，未解 184。缺單一標的 919 張，僅新增感平。DDI 待辦不變。

073e429 後重取 TFDA 36、43，兩檔與 r11 相同。新增 tw_material_names.py，核實 295 筆單一原料名稱紀錄。每道製程保留原列號，來源不同或有重複成分列即不採用。成分映射計數未變。

8814c07 後第 63 版。三張日夜藥證的 15 個連結均複取，GSRS 兩項物質與關係另各取兩次。PMID 10326962 限體外機制。493 例僅三例增列證據，185 張缺口與工作清單未變。下次需查核定取位、鹽型當量及第二組空白列，勿把包裝一致當成登記問題已解。

40b9e6b 後第 62 版。七證共 12 份 TFDA 文件複取一致，041470 對應 11 項。其餘六證逐證列明差異與下一步。493 例含原 486 例，無舊例改變。固定群組仍缺 185，已對照但缺單一標的由 917 至 918，僅新增補給液。DDI 未解維持 8 個終點、6 組差異、7 組未連 PMID。

0f8d3ce 後加入建置期無損壓縮，逐檔核對 wheel 並核對來源 tar。第 61 版初驗 wheel 497,970 → 487,135 bytes，未增加映射。

7c039cb 後第 61 版。019401、031051 四項標示相符，GSRS OPI52249ZG、E750O06Y6O 與 PMID 21068346 限定原料及研究範圍。055050 兩頁為賦形劑變更公文，外盒號及拼寫待查。1,216/1,402，90 缺漏、96 含混，917 張未齊單一標的。486 例中 483 不變。甘草 19 張、Hesperidin 5 張仍停查。r11、健保 r2、DDI 配對未變。

7c517e5 後第 60 版。048647 兩份仿單與八份包裝每 mL 三項相符。039977 仿單與包裝只見香檳口味，未解。1,214/1,402，92 缺漏、96 含混，915 張未齊單一標的。486 例中 484 不變。r11、健保 r2、DDI 未變。四張曾因 repeated_rows 停查者已核對兩次來源，兩張可查共通成分，四張仍無登記分組鍵。

c6268cf 後第 59 版。033026 及 052574 的 25 個連結各複取一次，前者確認每毫升五項共通成分，後者有一份不同檔案僅可讀到 .2 mg。兩者均無分組鍵。1,213/1,402，92 缺漏、97 含混，914 張未齊單一標的。486 例中 484 不變。r11、健保 r2、DDI 未變。續查 048647 及 052574 的登記分組、原核定版與清晰含量。

faa9772 後分開套件安裝說明與雙語長版。移除兩份首頁過時的 105/112 統計，以 110/117 為準。未改變資料分母或證據。

c5f8524 後第 58 版。核對 4 證、40 個文件連結。006130 更正頁首判讀，060432 分六組，022197 仍缺同版證明，040707 仍缺成分角色與適應症核准版本。1,212/1,402，92 缺漏、98 含混，913 張未齊單一標的。486 例，舊例 482 不變、2 更新。上游快照、r11、健保 r2、DDI 未變。續查同證重複文件 033026 與 052574。

6760ab3 後第 57 版。核對 7 證、13 份文件，032024 每包五項保留鋁鹽與乾膠原料量。003971 兩份同證仿單不合，025742 詳細處方多列效價，035004 含量另見描述，003343、028346 拼字及 003774 增列未解。1,210/1,402，93 缺漏、99 含混，911 張未齊單一標的。484 例，前 477 例逐例不變。本機 r11、健保 r2 和 DDI 不變。續查同證各版本核准起訖與原料規格。

d4934ec 後整理雙語首頁，保留歷史紀錄於文件站。追蹤發行包餘量，維持兩項容量上限及來源逐檔比對。

ff14bb8 後第 56 版。以 TFDA 36、37、39、43、仿單與 PubChem 核對五張複方。內衛藥製字第000050號新增七項對照，PMID 3358888 限研究條件。000141 增列、010317 與 010648 拼字、028248 定量基準均保留差異。固定群組 1,209/1,402，94 缺漏、99 含混，910 張未齊標的。477 例，前 472 例逐例不變。r11 與健保 r2 未更換。DDI 終點範圍指紋納入完整度，7 組未連 PMID、8 個終點、6 組差異仍在。續查同證更正本和每包定量包裝。

2fff7eb 後第 55 版。衛署藥製字第001343號凍結與更新兩組 TFDA 36、37、39、43 及兩輪 PDF 核對一致。九項皆有量與單位。DL-methionine 的兩篇摘要及 cyanocobalamin 美國單方仿單僅補背景。固定群組 1,208/1,402，95 缺漏、99 含混，909 張有未定標的。472 例，先前 471 例逐例不變。16 份處方來源紀錄隨 sdist 無損封裝。續查 010648 的名稱差異及 028248 的標示基準。

8a708dc 後核對四份 EMA 文件與 PMC3716144 原表。5 組配對、11 條查詢路徑。ClinicalTrials.gov 七組查詢為三筆無結果登錄，P08124 另查零筆。12901036 工具回報成功卻僅有存取提示。保留 110/117、8 個終點與 6 個未解差異，台灣維持 1,207/1,402。第 52、53 版完整度舊報表及第 47 至 53 版 DDI 重播收據保留於 Git。

2c78a81 後 tw-profile/54。PubMed Search MCP 核對兩篇人體 PET 摘要。471 例中 251 張回傳兩筆研究指紋，原 469 例的映射及 DDI 結果相同。龍喀散未確認 Borneol 立體化學，止嗽散仿單及包裝多列麝香且甘草身分有疑義。兩張均未解，仍 1,207/1,402，無退步。52 份凍結報告重建至第 54 版。

1bb388b 後兩個 DDI 批次。PubMed Search MCP 核對五篇摘要，排除模型，新增四篇人體試驗與四個配對。原 106/113 維持，擴充後 110/117，七組未連結、八個終點、六組差異仍在。以 025057、025415 驗證可追溯及整證停查。469 例僅 DDI 快照異動。固定藥證仍 1,207/1,402。

50c3ad6 後以唯讀 plan 從舊版索引重算第 52、53 版，分別只解除 048194、025057。51 份報告的 15,779 列保留 2,432 種內容，並驗證舊檔異動、缺版、退步及解壓上限。未改動固定群組或任何原始報告。

cb50a17 後 tw-profile/53。熱龍的 13 列可核對，七項投料均連到同證葛根湯浸膏。風龍僅列三包，保留 missing_sachet_panel。各證兩輪 HTML 和庫內舊頁的可見內容與 1.1 一致，七件包裝兩輪逐件相同。固定 1,206 → 1,207/1,402，零退步。96 張不完整、99 張含混，908 張已映射仍缺單一標的。完整度退出 2。469 例含兩例新增，原 467 例不變。

2b197c4 後將 51 份台灣配方批次與 14 份 DDI 資料一同無損封裝。Git 原件不變。安裝包的共用讀取介面檢查檔名、重複項、缺檔和壓縮格式，發行驗收逐檔核對。

c6e5a06 後 tw-profile/52 以兩輪相同的 12 件 TFDA 原件核對 3 張。048194 保留七項藥材、四項標示浸膏比例及 noscapine 鹽重與當量。032102 因 mL 與 mg 不一致停查，045968 保留 Epherae 拼法疑義。固定分母 1,206/1,402，97 張不完整、99 張含混，907 張已映射仍缺單一標的。完整度退出 2。重播 467 例，原 464 例結果不變。

d508ebd 後重新取得唯一缺碼 9200004401 的 14 張藥證相關 20 件檔案。8 份 PDF 仿單相同，3 份電子頁第 1.1 節未變，7 份包裝、2 份查詢表。034951 外盒品名與電子頁不同。均未解，不改涵蓋率。

81ea981 後，Git 的 49 份缺口原件在建置時產生第 3 至 51 版共用索引。15,388 個列位置共 2,429 筆不同內容，保留 48 組基線差異檢查和原先的發行大小上限。

f50a628 後 tw-profile/51 以 TFDA 36、37、39、43、兩次仿單、錠劑附圖及外盒核對改源兩證 14 列。保留六項跨欄差異，藥材不派送分子交互作用。028241 兩廠址中的一處製程欄不一致，保留異議。固定 1,205/1,402，98 張不完整、99 張含混，906 張已映射仍缺單一標的。完整度退出 2。原 462 例不變，新增兩例。

f07b582 後 tw-profile/50 將 029248 的 11 列全部保留，依兩版仿單及兩份定量包裝分出 6 種有效成分和 5 種膠殼材料。055986 抗壞血酸登記 63.33 mg，仿單及兩種包裝均列 66.33 mg，停查。第 49 版另 18 張逐證重查，12 張只回查詢表，6 張基準仍缺。固定 1,203/1,402，100 張不完整、99 張含混，904 張已映射仍缺單一標的。完整度退出 2。

2794805 後歷史索引延至第 49 版，47 份報告逐位元組還原，檢查 46 組相鄰差異。隨包資料提高 XZ 壓縮等級，維持解碼、檔案大小及證據門檻。

9cbbee5 後 tw-profile/49 補查兩份仿單、七份包裝圖檔及三筆 PubChem 名稱紀錄。024428 以兩次相同的成分段落、三份外盒與 TFDA 43 的分項量接回四個成分。050050 保留每克 10 mg 與相當量 9.75 mg，查包衣規格與版本。固定群組 1,202/1,402，101 張不完整、99 張含混，903 張已映射仍缺單一標的。完整度退出 2。

597f3d8 後 tw-profile/48 重新取得兩份 TFDA PDF，與第十九版同指紋。PubChem CID 14982、14130 僅供名稱核對。033395 四項標示量對應每包，實驗與臨床標的分開。019870 登記四項、仿單五項，查同證核准處方與生效版本。固定群組 1,201/1,402，102 張不完整，99 張含混，902 張已映射仍缺單一標的。完整度退出 2。

71600e8 之後，將原來只用於 wheel 的逐批封裝延伸到 sdist，兩者都以 Git 原始 JSON 核對，拒絕重複來源及不完整封包。保留原發行大小上限。

9148ecc → tw-profile/47。十份 TFDA 及健保重取同版，額外核對 11 份同證 HTML 與兩份 PDF。Voriconazole 新增 9 張逐證映射，固定群組、原 460 例、8 組日夜比較與 34 張額外案例無退步。另列群組的未解數納入門檻，itraconazole 3 張及 voriconazole 3 張。下一步查 023648、026698 裝量原始基準及 050185 仿單修訂日期。

2026-12-14 以 4d7a614 為起點。TFDA 十檔和健保原檔重新取得後均相同。7 組缺 PMID 配對中，新增一組可查 DOI 的原始個案文獻。HTML、PDF、Crossref 核對為一篇，未提交原文或病歷。藥證 043151、兩種配對順序與 DOI 均 partial。仍追蹤 8 個終點與 6 組差異。

9d024da 後由 027129 實查發現 acetaminophen 與 warfarin 無配對。PubMed Search MCP unified_search 取得 12 筆，fetch_article_details 核對四篇完整摘要。建立 INR 配對及三篇補充試驗，98 → 102 篇，固定 105/112，擴充 106/113。完整度依 inr-queue 重算，仍缺 8 個指定終點、6 組差異、7 組未連結，202 張藥證未解。下輪重查低量或間歇暴露及樣本重疊，不合計人數。

c2b770b 後 tw-profile/46 比對 7 證、41 個 TFDA 連結及 47 次文件觀測，另核對 7 份 GSRS 與原料商文件。027129 六錠標示解除映射缺口，仍缺原料分子組成。餘 103 張不完整、99 張含混。已映射缺單一標的 901 張。完整度退出 2。追查 033442 標示精度與包裝版本，029941 與 041729 原料水合規格。批次名稱延長至雙字母，保留歷史檔名。原始碼包歷史索引延伸至 v45，43 份報告與 42 組相鄰差異重播。

90a66fb 後 tw-profile/45 重查 14 張、39 個連結及 46 次觀測。只解除 042650，餘 104 張不完整及 99 張含混，已映射未有單一標的 900 張。完整度退出 2。下一輪查 022117 三色原料相當量、041790 鹽型及 032124 品名版本。sdist 無損壓縮 v3–43 索引，保留 Git 凍結原件與全部相鄰版本驗收。

7d7be01 後 tw-vials/2 新增衛部藥輸字第029036號。兩次 1.1 一致，包裝同證。原 9 組重播不變，另 2 組核對活性量及誤用鹽重。整證仍缺處方標示，抗生素候選維持 52/82，固定群組 1,198/1,402 不變。

2f32533 後 tw-profile/44 比對 11 證、51 個連結、56 次文件觀測。新增 4 張映射，7 張維持停止，餘 104 張不完整及 100 張含混。已映射仍缺單一標的 899 張。重抓 10 份 TFDA 與健保檔，36 首次截斷，重取通過 CRC，全部指紋與 r11、r2 一致。完整度退出 2。優先查 050169 每克含量版本與 024082 包重異動，不取多數決。

c86e1ee 後壓縮 v3 至 v43 的 41 份原報告，建檔與發布驗收逐對驗證來源、固定分母、前版指紋及解決和退步清單。此項不改變藥證映射及臨床證據。

6bd1b7e 後 tw-profile/43 比對 17 證、56 個 TFDA 連結。42 項成分分布於八個新增映射，九證持續停止。TFDA r11、健保 r2 未換版。餘 104 張不完整、104 張含混。映射內未知或多重標的增至 895，完整度仍退出 2。下一步取具單位的登記原件與品名、版本異動資料，不把包裝轉錄當成臨床證據。

5001b1c 後 tw-profile/42 以 TFDA 39 的仿單與包裝補入 018526、032987、033254，兩個甘草登記碼分列。四張無仿單但有包裝的藥證均未升級。012743 保留原拼法衝突。GSRS 未支持 ASTRAZAN 異名，不把未命中當作否定。104 張不完整、112 張含混，病例資料未加入。

472ef11 後擴充 sdist 索引至 v41，沿用個別原件的順序與雜湊。壓縮未增加任何臨床證據或已解藥證。

64a3f8b 後 tw-profile/41 核對 1212001810 的固定群組四證。僅 035949 新增完整映射。024045 仍待 ASTRAZAN，另兩證未明示立體化學。047884 的 1.2 可辨明膠囊殼角色，與空膠囊 033670 的重量衝突未解。重播 451 項、8 分時、34 其他產品。

e30f5d8 後 tw-profile/40 補入衛署藥製字第025784號。r4、r11 固定 1,402 張由 1,181 增至 1,182，僅一證變動，無退步。108 張不完整、112 張含混。甘草萃取物保留材料層級，未解標的 883 張，研究缺口 8、差異 6、未連結 7 組。

dda22e7 後，缺口歷史索引擴到 v3–38，保留舊索引。wheel 建置從 38 份台灣藥品批次產生 XZ，檔名、數量或還原內容不符時不得交付。藥證固定分母和已知缺口未變。

320439e 後 tw-profile/39 以 r11 兩種成分全體藥證分列，新增 29 張 rivaroxaban 膜衣錠與 2 張 itraconazole 膠囊。代碼核對 125 → 127。另三張缺機轉或仿單跨證，不計入固定 1,402 張。

4c85af2 後 tw-profile/38 以兩版第 1.1 節與 TFDA 包裝確認三證每錠 acetaminophen 500 mg。三張均不分配外觀或推定重複原因。109 不完整、112 含混，882 張已映射但無單一標的。r11、健保 r2、DDI 原研究連結與未解數不變。

a415b41 後 tw-profile/37 以 TFDA 37、39、43 與逐證仿單接上 edoxaban → factor Xa → itraconazole 研究。藥物代碼 124 → 125，三項另列，固定群組零退步，447 例與 8 項日夜比較保持原結果。研究倍數仍未解。

4c3ce22 後重取 PMC1884337、PMC8761715、Springer 三張數值表、出版社正文、附件、EudraCT 及 Crossref。新增獨立 pk_sha256 與來源重建，19/112 組有人體研究表格，2/6 組差異多了原表，仍缺 8 個指定終點、6 個解釋及 7 組原研究連結。未改動台灣 r11/v36 或 NHI r2。

第三十六版後，歷史缺口索引擴至 v17–35。5,152 個列位置對應 557 筆內容。發行包只帶新版索引並核對整體指紋，Git 留存兩版索引及各版原件。v36 可從原始碼套件的 v35 基線重建。

第三十六版核對 10 張單一仿單液劑，4 張補齊登記成分，6 張保留來源差異。447 項重播及 8 組日夜對照。前版 437 項只有 003809 補齊，零退步。109 張未完整、115 張含混、879 張已映射仍有未知或多重標的。完整度退出 2。

第三十五版以仿單第 6 節與包裝標籤確認 057190 每包 5 公克，六項原值精確相符。437 項例案另加 8 項日夜對照。日夜配方僅 047807、048683、050166 可分欄，整證均不計完成。固定分母剩 113 張不完整、115 張含混，875 張已映射仍有未知或多重標的，完整度退出 2。

第三十四版核實 016588、025270，兩項僅限登記原料。三張新增停止，048766 保留既有停止。434 項重播，先前 429 項相同。114 張未完整、115 張含混，874 張已映射仍有未知或多重標的。完整度退出 2。

第三十三版 11 張中 3 張完成登記成分核對、6 張新增停止、2 張維持原缺口。7 份 PDF 與 3 份 HTML 重查，來源版本與停止原因逐張保存。429 項重播，先前 419 項結果相同。116 張未完整、115 張含混，872 張已映射仍有未知或多重標的，完整度退出 2。

隨包歷史報告共用 545 筆不同內容，保留 4,230 個列位置。來源包以 tw_gap_history.py 還原 15 版完整資料，Git 原件不變，映射計數維持 v32。

第三十二版取得 5 份 PDF、2 份 HTML，依 GSRS 名稱、組成與活性部分關係核對鋁鹽。7 張完整成分映射，含 3 張保留舊版停止依據。420 項重播，先前 413 項結果相同。119 張未完整、115 張含混，869 張已映射仍有未知或多重標的。完整度退出 2。

第三十一版兩次觀測 11 份 PDF、14 份 HTML。016501、019847、047047 完成組成核對。22 張附停止理由。416 項重播沿用原請求，391 項結果完全相同。固定群組餘 126 張未完整、115 張含混。862 張映射仍有未知或多重標的，完整度退出 2。

新增 FDA E3810-A001-102 與 CVT 3011 兩項人體藥動學試驗。審查表格涵蓋由 3/8 增至 4/8，試驗 4 → 6。AUC 與 Cmax 分列，保留維持量衝突。009714 實查回傳停止條件，416 個台灣案例重播不變。八組指定終點、六組差異與七組未連結配對仍在追蹤。

第三十版 9 張中補齊 5 張，4 張保留停止原因。成分名稱需與整張處方一起核對。416 項重播保留前 407 項。固定群組尚餘 126 張不完整、118 張含混，859 張已映射仍有未知或多重標的。完整度仍退出 2。

第二十九版以 11 張單一缺碼複方為固定子群。兩庫重建 7 張，4 張停止。實查三組比較，407 項重播保留舊 396 項。剩 131 張未完全對照、118 張含混，854 張已對照但至少一項標的未確定。完整度退出 2，DDI 8、6、7 未解。

第二十八版加入 3 成分 4 代碼，4 份單方仿單。131 張未完全對照、125 張含混，396 項重播不變。11 張由缺碼轉為含混，未計為補齊。保留未知標的和未確認前驅藥狀態。完整度退出 2。

第二十七版重新取得十項 TFDA 及健保來源，36 首次截斷，重取後均與原快照同指紋。32 張僅缺 9200004401，16 張新增映射，13 張附停止依據，3 張缺連結。396 項重播保留舊 364 項。剩 142 張未完全對照、114 張含混、847 張已映射但仍有未知或多重標的。完整度退出 2。

第二十六版核對 19 張藥證的 46 個連結，兩次觀測各自一致，41 種檔案指紋。9 張新增、10 張停止。364 項重播，345 項原樣，3 項映射、1 項補停止證據、15 項新增。158 張成分未完全對照、114 張含混、831 張已映射但標的未明或多重。完整度退出 2。

第二十五版核對 28 份單一 PDF，兩次下載各自相同。7 張新增配方，21 張保留停止證據，含三組結構化差異及兩組日夜錠。349 項重播保留舊 321 項。158 張缺碼、123 張含混，822 張已映射但有未知或多重標的。完整度退出 2。

第二十四版取得 032026 原圖兩次，指紋一致，與三份 HTML 的內嵌連結相同。逐欄轉錄未獨立覆核。321 項查詢只有這張由影像停止轉映射。158 張缺碼、130 張含混，815 張已映射但有未明或多重標的，完整度仍退出 2。

第二十三版在 41 張未重播的單一網頁仿單核對三次觀測，新增 3 張單一基準及 5 張分組配方。逐張記錄其他 33 張的停止條件，日夜產品只讀取仿單欄。321 項查詢，前版 280 項相同。缺碼 158 張、含混 131 張。814 張已映射產品仍有未明或多重標的。完整度退出 2。

第二十二版固定群組 1,105/1,402。三頁 PDF 和兩份 HTML 的結構化配方與 r4、r11 成分列相符。280 項查詢，前版 270 項相同。剩 158 張缺碼、139 張含混，806 張已映射但有未明或多重標的。完整度退出 2。

第二十一版以 PubChem 的三組別名、組分及母體資料辨識 25 列。12 張轉含混，沒有新增完整映射。270 項查詢中，前版 266 項僅 039645 改為明確鹽型衝突。完整度仍退出 2。

第二十版重查 9 張複方，8 張共 9 份連結文件。兩份 HTML、兩份影像複方進入隨包資料。266 項查詢，舊 257 項相同。170 張缺碼、132 張含混，801 張已映射但有未明或多重標的。完整度仍退出 2。

第十九版補 43 個缺碼列。4 張新增映射，9 張複方轉為含混，170 張缺碼、136 張含混，已映射者 797 張仍有未明或多重標的。257 項重播，舊 234 項相同。TFDA r11、健保 r2、DDI 原始證據未改，完整度仍退出 2。

第十八版僅因缺碼停止的 23 張逐證重查。21 份 TFDA 原件、2 張缺連結，4 張每錠處方可比對，19 張保留下一步。查核本身不計入映射增量。

第十八版成分映射增加 27 張，129 張配方隨包。234 個案例重播，舊 196 個結果相同。183 張缺碼，127 張含混。793 張已映射但標的仍未知或多重。TFDA r11、健保 r2 與 DDI 證據不變，完整度仍退出 2。

固定 38 張第一頁取證清單。逐份重抓與前次檔案相同。獨立讀取頁面後比對 r4、r11，27 張可重建，11 張停止。未經藥師覆核。

第十七版重抓 18 份。14 份 PDF 位元相同，4 份 HTML 第 1.1 節組成與第 2 節正規化內容相符。新增 10 張，8 張停止。102 份配方原件按批次核實，196 項查詢。上游、DDI 和本機索引未更動，完整度仍退出 2。

第十六版以 30 份 TFDA 原件查核 32 張，15 張單一配方和 3 張分組配方通過。38、22、14 張既有配方重新產生後逐檔一致。第十六版共 179 筆查詢。原件指紋與版本衝突分別記錄，未直接採用影像辨識。

第十五版新增 5 成分、9 碼。36 張補齊缺碼，4 張映射完成，32 張轉入含混。157 項查詢、5 份美國標示及 3 份 PubChem 觀測可重播。仍有 738 張已映射藥證未確立全部標的，DDI 的 8 組指定終點和 6 組差異均保留。

第十四版逐張核對 59 張重複列，新增 14 張。r4 與 r11 保持固定分母，零退步。重播 152 項，完整度仍退出 2。重抓 TFDA 十份及健保 225,124 列與原檔相同，不增加來源涵蓋。

470f563 後重播 r11。凍結目錄 83 筆，82 筆啟用。候選 41 → 44 → 52，全部 414 組既有候選保留。優先保留身分、研究終點及產品版本的可驗證關係，治療選擇與院內藥品管理排除在外。

21b35bf 後用同一批十份 TFDA 匯出建 r11。42 份 HTML 有 8 份第二章匹配，17 份欄位異文，17 份無法取得單一完整段落。3,474 張藥證有欄位映射、207 張有 219 列仿單候選。固定 1,402 張成分群組未變。

r10 重播抗生素目錄與 9 組規格。與上批比較僅圖譜指紋改變，41/82 項有候選。沒有拷貝下游資料或修改下游規則。

39ed556 後從第十二版 146 張只有成分數超限的藥證重建，18 份 HTML 和 4 份 PDF 完整核對。第十三版 1,019 張，219 張未全、164 張含混。136 例已重播。720 張已映射藥證至少一項標的未知，不能用原廠用途填入。

e505588 後新增 5 個成分，r4→r10 共 114 項查詢重播。新增 15 張無退步，78 張由缺成分轉為含混，219 張資料不全、186 張含混，698 張已映射藥證仍有標的未知。下批以第十二版為基線，補足第 1.1 節及完整複方基準。

f20f42b 後獨立保存 FDA 審查報告，PubMed Search MCP 重查 14 組。105/112 有 PMID，3/8 待查終點配對另有實測人體資料，048 的 AUC 對得上，血清濃度定義未明。禁止以 PK 取代肌病或臨床結局。

r10 沿用十份 TFDA 匯出。藥證適應症 3,216 → 3,226 張，仿單候選 115 → 199 張。逐列無退步，84 筆逐張查詢與 99 例重播。不能計入成分映射或已覆核資料。

第八期 tw-profile/11 新增 28 件 HTML、10 件文字 PDF 的完整配方。固定 1,402 張補 38、退步 0、420 未解。99 例重播，683 張仍含未確立或多重標的。研究終點 8、差異 6 保留。

r9 重播 9 組每瓶含量，J01DD04 收 4/20 張、J01CR05 收 8/16 張。三份有疑義原件保留。不得把規格、整證、給付或供貨互換。

第七期 r9 沿用 r8 十檔，第二章候選 85 → 127 列。v10 固定分母增加 5、退步 0。57 個查詢重播。458 張未解，645 張已映射仍有未定位標的，研究 8+6 保留。

r8 已實建。TFDA 36、37 以 HTTP/1.1 延長等待並通過 CRC，未沿用舊匯出。37 有 712 張製程字串順序或空白異動。檢視 53 份適應症仿單及 26 份抗生素仿單。v9 由 920 至 939，無退步。50 例重播，抗生素連到既有 digoxin 研究，差異未解。

跨庫唯讀盤點 83 筆，1 筆非啟用。41 筆有成分候選，5 筆全停，22 筆 ATC 不完整，14 筆名稱未對照。3 項不同 ATC 的健保碼實查均隱藏品項。無院內建檔或個別藥品推薦。

r7 保留申請商名稱及統編、製造商、製程、國別與回收公告持有者。以 00403405 實測 CLI 完整分頁，TFDA 37 命中 148 證、2 個名稱。r1 至 r7 的 36、37 各僅一版。無法律事件日期，也不可由健保有效日補值。

r6 與 v8 追查 mephenoxalone。第 10.1 節保存兩份不同單方來源，標的未知。原 18 份文件核對第二章，增加 12 張、隔離 6 張。44 個查詢重播，舊版 914 張映射無退步。

實查長庚七頁、晟德、TFDA、健保。PRA040M 對應兩商品，PQA041S 缺直接藥證。保留 503 與無命中。試算表僅測合成匯出，未讀取私人資料。

v7 新增兩碼。20 列受影響，4 張通過、9 張由不完整轉含混。346 張不完整，142 張含混。42 項 r5 查詢保留比較及逐列來源。

第五期第一批以八份日本 PDF 與一份美國標示增加 9 組碼名，1,402 張中 753 → 910。核對 PMID 32147623 摘要，保留不同系統的 COX 差異。

第四期實測 r5、健保 r2、tw-profile/5、DDI 查詢。完整度 gate 如預期回傳 2。來源、逐證停止、獨立審閱及研究缺口分開計。交接見 evals/phase4/readiness.md。

r5 新建候選庫。TFDA 43 增 7 列，41 增 3 列，42 增 60 列、減 37 列。36、37 沿用舊版。61 份仿單新增 33 個候選，21 份不符詞表、7 份與藥證欄位未能核成同一概念。健保 r2 重建 225,124 列，原檔雜湊與 r1 一致。

第四期再查另外 11 對，68 筆檢索結果中納入六篇原始研究摘要。未把未命中當作陰性，也未由不同終點關閉缺證。

第四期追加 11 份美國標示與 3 個同成分碼名，新增 96 張可映射，沒有退步。632 張不完整，17 張含混。保留未知標的與不同水合型。

第三期交接已核對第四版與研究待辦，狀態為 bound_unreviewed。745 張分流為 416 張需先人工核對與 329 張缺碼候選。新增暫存套件資料逐檔稽核。詳見[交接](../evals/phase3/readiness.md)。

第三期合成 R4 串接新增受眾及有效期限定的 SiteCatalog，同一頁最多 4 個不同歷史版本參照。預設禁用，尚未驗證院方授權。

PubMed Search MCP 兩次查詢再查 3 對。PMID 9296239 僅個案訊號，105/112 對有研究連結，92 篇。22 項暫存檢查通過。

第四版成分資料 58 項暫存檢查通過，18 個機制項核對使用欄位或文件。固定群組由 593 增至 657 張完整，734 張不完整、11 張含混。

第三期起點 4560abf。809 張中 416 張需先處理結構或重複問題，其餘按完整缺碼組合分組。

第二期已交付。交互作用 70 項及審閱契約 18 項本機暫存檢查通過。獨立審閱仍為 0/100，未執行模型對照、跨主機負載或醫院授權驗證。

成分增量與來源驗收 53 項通過。新增未解終點及差異的雙向配對反例，未新增文獻或改動凍結研究清單。

同主機與 FHIR 暫存驗收 30 項通過。tw-profile/3 核對 TFDA 43 共 7 個碼名及美國 4 份仿單，補足 15 張。擴大後 799 張不完整、10 張含混。保留前版與各批次指紋。

第二期加入多程序查詢名額、程序死亡與取消回復、院內碼與跨筆參照停止和本機 HTTP 分頁檢查，未連實際醫院。

本機合成 R4 HTTP 已接到健保索引。並行回放檢查有效末日、過期、同價不同成分、混合來源與過期索引停止。未連院內病歷。

已補第一期就緒報告和離線評分契約。16 項暫存檢查通過，包含缺測、超時、重大錯誤及重跑分母等合成反例。未執行實驗。

evidence-1 新增 65 題，45 篇 PubMed 摘要雜湊已和本機來源比對，另有 10 份美歐仿單章節。100 題為公開候選，尚未獨立審閱。

已更新文件、Plugin 取用證據的指引和兩線交付規則。評測規格包含四種工具條件、九類任務、對照與缺測處理。尚未量測 Agent 答案品質或成本差異。

已建立九題公開校準材料及離線來源定位檢查。TFDA 43 的 17425、17426 列為複方校準題，TFDA 34 第 86 列為批號回收題。九題均未獨立覆核，正式題庫已核對 0 / 100。

已完成 tw-1 的 35 題候選與 140 次原檔列定位核對。5 個 TFDA 來源指紋一致。未跑四組實驗，不推定效益。

## 院區共用與 TW Core

以本機合成 HTTP 服務驗證 MCP 查藥證再查成分與 P0 圖譜。共用 Harness 驗證兩個並行病人範圍、過期與越權拒絕、跨病人結果拒收。只測本機串接，未取得院內資料。39 張映射缺口初查集中於 10 種成分碼，尚未變更藥理映射基線。

已將 TFDA 43 原始檔與 r4 逐列核對，237/276 張完整，39 張缺口分布於 10 個碼。新增查詢狀態與停止反例。8 個終點及 6 組未解差異仍開放。

第二版依 TFDA 43 對照十個成分碼與 FDA、EMA 作用機制，原 276 張完整率由 85.87% 增至 100%，擴大群組為 357/372。13 組重播包含新增三成分停止案例及 repaglinide 研究連結。詳見 docs/agent-plugin.md。

## 1.0.0a2 發布候選

整合院內 FHIR 能力檢視、文件讀取、SOAP/WCF 與查詢並行上限。保留台灣藥理查詢及 DDI 圖譜。

本次合併依使用者要求在本機加跑全量驗收。Python 3.11、3.12、3.13 各通過 250 項，含分支覆蓋率 85.13% 至 85.18%。Ruff、mypy、Bandit 與 MkDocs 嚴格建置通過。MCP stdio 取得 35 個工具的輸出結構，CLI 和 MCP 重播同一藥證結果一致。固定 SQL 與文件路徑修正前後，18 項台灣與 DDI 資料回應相同。FHIR 與 WCF 使用離線測例，未連線至真實院內系統。

兩條主線的本輪成果已實作。tw-profile 有 8 組可重播案例，DDI 的 14 個未解問題皆記錄回查結果和下一步。參見 docs/release-alpha2.md。未公開上架。

## Done

### v0.1.x 基礎建設
- ✅ 建立完整專案結構
- ✅ 初始化 pyproject.toml
- ✅ 建立 README (中/英)
- ✅ 建立 CONSTITUTION.md
- ✅ 建立 ARCHITECTURE.md
- ✅ 建立 Memory Bank 結構
- ✅ 建立 Claude Skills 結構
- ✅ Domain Layer: Drug, DrugConcept, DrugType entities
- ✅ Domain Layer: DrugInteraction, InteractionSeverity entities
- ✅ Domain Layer: Dosage, Severity value objects
- ✅ Infrastructure: RxNorm API client
- ✅ Infrastructure: FDA openFDA API client
- ✅ Infrastructure: Disk cache service
- ✅ Application: DrugSearchService
- ✅ Application: DrugInfoService
- ✅ Application: InteractionService (drug-drug + food-drug)
- ✅ Application: DosageService (weight/BSA/CrCl/pediatric)
- ✅ Presentation: MCP Server with 13 tools
- ✅ 修復 RxNorm Drug Interaction API 停用問題
- ✅ 新增本地藥物交互作用資料庫（25+ 種常見交互作用）
- ✅ Git 倉庫初始化

### v0.8.0 台灣健保整合 🇹🇼
- ✅ TFDA 藥品資料 API Client (`TFDAClient`)
- ✅ NHI 健保給付查詢 Client (`NHIClient`)
- ✅ 中文藥名對照功能 (`translate_drug_name`)
- ✅ 藥名對照表 - 120+ 常用藥品
- ✅ 健保給付規則資料庫 - 60+ 藥品
- ✅ TaiwanDrugService 服務層
- ✅ 6 個新 MCP Tools:
  - `search_tfda_drug`
  - `get_nhi_coverage`
  - `get_nhi_drug_price`
  - `translate_drug_name`
  - `list_prior_authorization_drugs`
  - `list_nhi_coverage_rules`
- ✅ 整合至 DrugInfoService（自動加入台灣資訊）
- ✅ 43 個測試全部通過

### v0.8.5 模板整合 + 處方功能 🆕
- ✅ 整合 template-is-all-you-need 模板架構
- ✅ Claude Skills (13 個技能)
- ✅ Bylaws (4 個子法)
- ✅ 合併 AGENTS.md + CLAUDE.md → copilot-instructions.md
- ✅ Domain: Order 實體、OrderStatus
- ✅ Domain: ValidationResult, OrderResult, StopResult, FormularyItem, RenalAdjustment 值物件
- ✅ Infrastructure: FormularyKnowledge (院內藥品檔)
- ✅ Infrastructure: RenalDosingKnowledge (腎功能劑量調整)
- ✅ Infrastructure: HISMockClient (模擬 HIS)
- ✅ Data: formulary.json (15 種院內藥品)
- ✅ Data: renal_adjustments.json (12 種腎功能調整規則)
- ✅ Application: PrescriptionService (原子化處方操作)
- ✅ Presentation: 6 個新 MCP Tools (處方相關)
- ✅ LangGraph 範例模組 (`examples/langgraph_prescription/`)
- ✅ 71 個測試全部通過

## Doing

- ✅ v1.0.0a1 現代化翻新與 main 整合
- ✅ QueryResponse v1.0 穩定輸出契約
- ✅ 全 MCP tool 共用 outputSchema 與 output_format/locale
- ✅ 修正 `pharmacy-mcp` CLI entry point
- ✅ provider catalog 與 unified query orchestrator
- ✅ `query_pharmacy` / `list_knowledge_sources` MCP tools
- ✅ provider timeout、partial failure、provenance 聚合
- ✅ 台灣 TFDA/NHI 複合查詢與官方 CSV SQLite 索引
- ✅ NHI 真實資料 smoke test（224,455 rows）與 ROC date regression test
- ✅ DailyMed SPL v2 adapter + live smoke test
- ✅ PubChem PUG REST chemical identity adapter + live smoke test
- ✅ MedlinePlus Connect patient education adapter + live smoke test
- ✅ PubMed E-utilities literature citation adapter + live smoke test
- ✅ ClinicalTrials.gov API v2 intervention-study adapter + live smoke test
- ✅ ChEMBL molecule/target/bioactivity adapter + live smoke test
- ✅ Open Targets drug/target/indication GraphQL adapter + live smoke test
- ✅ FHIR R4/R5 medication + explicit patient query adapter
- ✅ FHIR R5 InventoryItem/InventoryReport + R4 SupplyDelivery fallback
- ✅ Bearer secret boundary、resource allowlist、unsupported resource isolation
- ✅ PDF/DOC/DOCX/CSV/XLS/XLSX/Markdown/text file connector
- ✅ read-only allowlisted SQLite connector
- ✅ vendor-neutral vector search gateway connector
- ✅ fixed HTTPS document connector（no redirects / no caller URL）
- ✅ Python agent harness + deterministic CLI
- ✅ MCP agent-contract prompt
- ✅ FastMCP stdio/SSE/Streamable HTTP + lazy ASGI
- ✅ trusted PK/DDI formula catalog、resources、prompts 與 simulation service
- ✅ 全 35 tools 由 transport boundary 套用 QueryResponse v1.0
- ✅ 統一查詢加入 operator-controlled fan-out、平行數與 per-provider timeout
- ✅ query response 回傳可觀測的 provider execution policy metadata
- ✅ 文件搜尋加入 opaque ID、完整 extracted-text SHA-256、行/字元 locator
- ✅ `read_knowledge_document` 提供不接受 path 的 bounded 文件調閱
- ✅ `inspect_fhir_server` 提供 CapabilityStatement 相容性檢查
- ✅ FHIR searchset/resourceType 驗證，保留 core fields、extensions 與院內欄位
- ✅ 私有 SOAP/WCF 契約僅本機盤點，泛化成可設定 `wcf` provider
- ✅ WCF HTTPS/TLS、defused XML、byte/record limits、TTL cache、field allowlists
- ✅ 真實 WCF endpoint/action/欄位只存在 ignored `.env`，repo 僅有 placeholders
- ✅ MkDocs Material GitHub Pages 說明網站
- ✅ GitHub Pages official artifact/deploy workflow
- ✅ Python 3.11/3.12/3.13 test/build CI
- ✅ 雙語 README、architecture/security/contributing/changelog 現代化
- ✅ 雙語 README 重構為大型 MCP 產品入口，補齊 FHIR、文件、SQL、WCF 與安全邊界
- ✅ 新增兩張 accessible repo-native SVG（hero + knowledge-plane architecture）
- ✅ README 新增 bounded fan-out、FHIR 相容性、citation-ready retrieval Mermaid
- ✅ `architect.md` 與 `systemPatterns.md` 從 19-tool 舊模型更新為 35-tool 現況
- ✅ repo-wide Ruff format/check baseline
- ✅ repo-wide strict mypy baseline
- ✅ CI quality gate（format/lint/type）
- ✅ 195 tests / 82.97% branch coverage（gate 70%）
- ✅ SQLite/Cache resources explicit lifecycle，ResourceWarning-as-error 通過
- ✅ Bandit security baseline in CI；legacy cache key 改 SHA-256
- ✅ MkDocs strict build、sdist/wheel build
- ✅ isolated MCP stdio + Streamable HTTP smoke（第一階段 33 tools / 3 prompts / compound query / simulation）
- ✅ isolated wheel CLI smoke
- ✅ RxClass 獨立 provider（class ID/type/relation/source）
- ✅ openFDA 七個 drug endpoints 全部可依 capability 執行
- ✅ bounded openFDA label/regulatory projections
- ✅ provider partial status 正確傳遞到統一回應
- ✅ TFDA current HTTPS ZIP ingestion + plain JSON compatibility
- ✅ 每週 18-surface live health workflow；2026-07-20 全數通過
- ✅ 藥品知識 coverage/evidence matrix（可執行來源、capability、測試與界線）
- ✅ 新增能力後完整 release audit 全綠（quality/security/docs/package/CLI/MCP）
- ✅ PR #2 已合併至 `main`，本階段開始前已同步 `origin/main`
- ✅ 私有內部 API archives 僅本機檢視，保持 exact-ignore、untracked、未複製且不進入 artifact
- ✅ 第二階段 focused tests 41 passed；strict mypy 與 changed-file Ruff 通過
- ✅ 最終 206 tests / 83.46% branch coverage（gate 70%）
- ✅ repo-wide Ruff、strict mypy、Bandit、lock、MkDocs strict 全綠
- ✅ sdist/wheel、artifact/private-contract audit、Python 3.13 isolated 35-tool smoke 全綠
- ⚠️ 院內 WCF 主機可解析但此環境無私網連線；需在院內網路做一次 live query
- ✅ two-parent integration 已發佈；PR #2 mergeable 且 CI run 29741488853 成功
- ✅ API/docs expansion audited tree 已發佈；CI run 29742857952 成功
- ✅ 本機 `gh` 已重新驗證，可透過 HTTPS push publication branch
- ✅ SVG XML 有效且 hero/architecture 皆完成實際 PNG render 視覺檢查
- ✅ README/MEM 後 206 tests、83.46% branch coverage、Ruff、mypy、Bandit、lock、MkDocs 全綠
- ✅ sdist/wheel artifact audit 與 isolated Python 3.13 35-tool smoke 通過
- ✅ tracked range、wheel、sdist 的私有 WCF 契約字串掃描皆為零命中
- ✅ 分段 commits：`01228f8` feature、`36361c4` tests、`024f954` docs、最終 Memory checkpoint
- ✅ 發布分支 `agent/modernize-pharmacy-mcp-readme` 已推至 origin；既有 harness 修改未混入

## Next

### v0.9.0 Agent 增強
- 📋 藥品比較功能 (`compare_drugs`)
- 📋 適應症 ↔ 藥品雙向查詢
- 📋 重複用藥檢查
- 📋 台灣學名藥替代品查詢

### v1.0.0 正式發布
- 📋 完整測試覆蓋（> 80%）
- 📋 文檔完善
- 📋 效能優化
- 📋 PyPI 發布
