# 從醫院藥品頁找到可核實的資料

**範圍**　院網只提供找回公開藥證、仿單與規格差異的線索。歷史案例保留作為拒絕誤配的反例。個別醫院藥品管理、院內碼編修、沿革標註及生效期間確認均由該機構負責。

本機維運工具只產生查詢式、重播公開頁及比對試算表。無自動連網、無 FHIR 寫入，也不會更新院內碼表。只有公開藥品目錄或已獲授權的非病人資料能進這條流程。遵守各站使用、重製與存取限制，不上傳原頁或表格。

## 真實案例

第七版搜尋清單由提交 d3f8f5d 重播。第八版再沿同一成分找到 [TFDA 舒得善](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第044086號)和[愛絡舒](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第043038號)兩份單方機轉描述。分別保存反射弧傳導和次皮質作用的描述，不移植為 Melux 或 Doflex 的仿單內容。

[觀測紀錄](architecture/audits/tw-20261214-hospital.json)保存 2026-12-14 七張查詢頁及來源指紋。用完整藥證查 TFDA 37、39、43，另依健保代碼查歷史。36、37 沿用舊檔。觀測日期、頁面異動日、藥證有效期及院內供應期間應各自保存。

| 起點 | 交叉核對 | 停止條件 |
|---|---|---|
| [長庚 guaifenesin](https://www.cgmh.org.tw/tw/Services/DrugSearch?keyword=guaifenesin) 的 PQA041S | [晟德產品](https://www.centerlab.com.tw/business/product_detail/7?product_id=17)列出 A036094157、衛署藥製字第036094號。[TFDA](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第036094號)與健保支持 20 mg/mL 糖漿，排除 048603 緩釋錠 | 健保同碼有四筆歷史。院網未列藥證，院方 PDF 503。不得寫入已核定院內對照或當日給付狀態 |
| [長庚 mephenoxalone](https://www.cgmh.org.tw/tw/Services/DrugSearch?keyword=mephenoxalone) 的 PRA040M | Melux 與 Doflex 同為 200 mg，異動日分別為 2022-07-14 及 2023-03-21。候選藥證分別為 047374 及 042919，排除同名 047399 的 500 mg | 缺院區及生效期間，保留兩筆。三份 TFDA 仿單第 10.1 節都沒有機轉資訊，不能從適應症推定作用標的 |
| [長庚異動訊息](https://www.cgmh.org.tw/tw/News/DrugChangeList) | 列有 2026 年 10 月公告，連結的 PDF 取回時為 HTTP 503 | 只保留文件線索。院內換品、健保異動、回收、註銷或停產須分別查證 |

以五種未解成分試查，只有 mephenoxalone 在當頁命中。chlormezanone、apronalide、phenyltoloxamine、noscapine 未命中，另查 ethenzamide 也無結果。下一步改用品牌、完整藥證、其他醫院藥學部及原廠檢索。沒有任何藥證因院網命中而直接算作補齊。

## 重播與擴充

從[維運指引](curation.md)取得對應的本機資料庫。每次用新檔名。第一個命令依固定 r4 與第三十三版缺口產生 231 張的 2,110 條查詢式，含政府、院校、醫院、藥廠、PDF、XLSX 和 Google Sheets。這是搜尋建議數。第二個命令需先在允許範圍內保存公開查詢結果的 HTML，日期填實際取得日。

```bash
uv run --locked python scripts/tw_leads.py plan .cache/tw/r4.db docs/architecture/audits/tw-profile-gaps-r4-v33.json .cache/search-plan.json
uv run --locked python scripts/tw_leads.py hospital .cache/mephenoxalone.html mephenoxalone .cache/page.json --observed 2026-12-14
```

院網解析限長庚公開查詢格式。比對回顯關鍵字，記錄網頁及品名與學名欄雜湊、列次、異動日及院內碼。僅代表該次擷取的頁面。同碼多列全停，結構不符拒收。內容變化另存新觀測，禁止覆寫。需要另取得經授權、含院區及有效期間的碼表，才能進入[院區查詢](fhir.md)。

### 試算表

搜尋例為 `site:docs.google.com/spreadsheets "衛署藥製字第036094號"`。先核實發行單位、版本、工作表分頁和使用權。沒有公開索引可向資料管理者取得授權副本。本次只用合成表格驗收。禁止把院內資料輸入搜尋引擎。

本機 `.cache/locator.txt` 放一行 `https://docs.google.com/spreadsheets/d/ID/edit#gid=0`，或已發布 CSV 的 `https://docs.google.com/spreadsheets/d/e/ID/pub?gid=0&single=true&output=csv`。保留原始版本及列號對照。僅擷取純值 UTF-8 CSV，標頭嚴格限定為 `permit,form,code,name`，依序是完整藥證、劑型、十碼 TFDA 43 成分碼和原名。代碼按字串保留前導零。不得提供私密欄位或存取權杖。工具無法驗證檔案確實來自所填網址，來源歸屬與授權須另核對。

```bash
uv run --locked python scripts/tw_leads.py sheet .cache/tw/r6.db .cache/values.csv .cache/review-sheet.json --locator-file .cache/locator.txt --observed 2026-12-14
```

結果只含資料庫、定位及內容指紋、日期、匯出列次與狀態。欄位、格式或公式不合就拒收。重複、截斷、缺項或衝突停止。即使碼名劑型吻合，也只產生單一成分候選。仍須核實所有成分、劑量基準、途徑、版本與來源，再依原流程另建資料批次。表格缺碼的線索由人工回查，不自動補值。
