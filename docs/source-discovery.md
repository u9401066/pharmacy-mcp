# 從醫院藥品頁找到可核實的資料

## Missing insert links

2026-12-14 以 [v85 固定群組](architecture/audits/tw-profile-gaps-r4-v85.json)的 171 張未解藥證逐張查 r12。TFDA 39 有 141 張附仿單連結、4 張只有外盒、26 張沒有對應列。後兩類共 30 張，[逐張觀測](architecture/audits/tw-20261214-unlinked-r12-v85.json)保留請求網址、回應指紋與外盒數。固定群組仍為 1,231/1,402，未因本次觀測新增映射。

以[衛署藥製字第049170號](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第049170號)作陽性對照。初次使用 urllib 收到 HTTP 403，對照亦然。依既有 curl 取件方式跟隨 HTTPS 轉址，對照及 30 張最終皆為 HTTP 200。只有對照回傳完整證號及「1 成分」章節。另 30 份均是搜尋頁，證號欄空白，沒有編號章節。即使 HTML 有「有效成分及含量」字串也不能算取得仿單。

- `search_form` 只記這次頁面觀測，不能據此判定未核准、停產、註銷或從未有紙本。
- `stop_unverified` 保留版型差異、錯證或缺章節。缺檔、對照失敗或產品列遭截斷，整批停止。
- `candidate_only` 須另查歷史版、成分段及逐項計量。只有外盒的 4 張先循包裝上的申請商與完整證號追查核定仿單。無列的 26 張循 TFDA 37 查申請商與產品，等新版 39 或同證原件。不得以相近品名移植含量。

### Replay insert pages

從觀測檔的 control 和 records 讀取 requested_url。UTF-8 編碼網址，將原始 HTML 存成「完整藥證號.raw」，包含證別。原件留本機。下列指令只讀原件，使用原觀測日期重播。重新連線時須另存新目錄、當次 UTC 日期及新輸出。動態欄位可能改變指紋。分開檢查每張的 status、sha256 和 TFDA 39 列，先核對資料版本再解讀差異。

```bash
d=docs/architecture/audits
uv run --locked python scripts/tw_leads.py insert-pages .cache/tw/r12.db "$d/tw-profile-gaps-r4-v85.json" .cache/replay-unlinked.json --captures .cache/p85 --observed 2026-12-14 --control 衛署藥製字第049170號
cmp .cache/replay-unlinked.json "$d/tw-20261214-unlinked-r12-v85.json"
```

## NHI title leads

依[固定分母驗收](curation.md#worklist-replay)重建本機 worklist.json。讀取 nhi_title_leads.permits 的完整證號，before 與 after 保留兩個健保索引的所有命中列。rowid 只在該索引有意義，給付起迄保留原值。TFDA 37 和健保中英文品名各自採 NFKC、大小寫折疊與空白整理後完全比對，忽略空欄。both 要求同一列中英文都符合。other_bilingual_permits 列出同一對名稱在 TFDA 37 的其他許可證。只讀取指定 TFDA 網址中的八碼 licId，比對 TFDA 36 的舊證字號。排除全零與額外參數，不從健保代碼截取證號。

第 76 版 173 張未解藥證，r1、r2 各有 15 張雙語同名，1 張僅中文同名，157 張無名稱線索。各 66 筆給付列、16 個健保代碼。名稱比對沒有確認任何新增映射，也不能確認在售狀態。

- [034818 鹽名差異](curation.md#panel-comparisons)顯示即使雙語同名、連結的許可證編號及標示數值都符合，仍要核對成分欄。

- 衛署藥製字第017127號「感冒錠」只與 A017633100 中文同名。英文名及成分不同。該列雙語對應第017633號，不能移植到第017127號。
- 衛部藥製字第058952號與 N009544118 雙語同名，連結的 12009544 見於舊證欄。r11 的 TFDA 36 列內衛藥製字第009544號於 2015/12/08 以許可證遺失補發註銷。TFDA 43 兩證同列八項，N009544118 四個給付期間的成分欄均只見六項，taurine 為 150 MG/ML，登記每 mL 30 mg。不能自行換算。電子仿單還有 HC1、HCI 等差異。須查舊證核定處方、健保計量及現證勘誤，不能推定停產、在售或直接套用。
- 029862、048659、044808、049170 在兩版健保均未命中。2026-12-14 查 info.fda.gov.tw 舊明細頁回應 403，依健保連結格式試查 lmspiq.fda.gov.tw 回應 404。未取得登記更正本，仍待更新 TFDA 43 或正式核定文件。網址錯誤或存取失敗不能視為撤證。

```python
import json
from pathlib import Path

leads = json.loads(Path(".cache/readiness/worklist.json").read_text())["nhi_title_leads"]
for permit, versions in leads["permits"].items():
    for hit in versions["after"]:
        if hit["other_bilingual_permits"] or hit["appears_in_prior_ids"]:
            print(permit, hit["nhi_code"], hit["link_id"], hit["other_bilingual_permits"])
```

舊院網觀測檔保留於 Git。發布包不含逐張工作清單。

## 公開頁面查證

**範圍**　院網只提供找回公開藥證、仿單與規格差異的線索。歷史案例保留作為拒絕誤配的反例。個別醫院藥品管理、院內碼編修、沿革標註及生效期間確認均由該機構負責。

本機維運工具只產生查詢式、重播公開頁及比對試算表。無自動連網、無 FHIR 寫入，也不會更新院內碼表。只有公開藥品目錄或已獲授權的非病人資料能進這條流程。遵守各站使用、重製與存取限制，不上傳原頁或表格。

## 真實案例

第七版搜尋清單由提交 d3f8f5d 重播。第八版再沿同一成分找到 [TFDA 舒得善](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第044086號)和[愛絡舒](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第043038號)兩份單方機轉描述。分別保存反射弧傳導和次皮質作用的描述，不移植為 Melux 或 Doflex 的仿單內容。

[觀測紀錄](https://github.com/u9401066/pharmacy-mcp/blob/main/docs/architecture/audits/tw-20261214-hospital.json)保存 2026-12-14 七張查詢頁及來源指紋。用完整藥證查 TFDA 37、39、43，另依健保代碼查歷史。36、37 沿用舊檔。觀測日期、頁面異動日、藥證有效期及院內供應期間應各自保存。

| 起點 | 交叉核對 | 停止條件 |
|---|---|---|
| [長庚 guaifenesin](https://www.cgmh.org.tw/tw/Services/DrugSearch?keyword=guaifenesin) 的 PQA041S | [晟德產品](https://www.centerlab.com.tw/business/product_detail/7?product_id=17)列出 A036094157、衛署藥製字第036094號。[TFDA](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第036094號)與健保支持 20 mg/mL 糖漿，排除 048603 緩釋錠 | 健保同碼有四筆歷史。院網未列藥證，院方 PDF 503。不得寫入已核定院內對照或當日給付狀態 |
| [長庚 mephenoxalone](https://www.cgmh.org.tw/tw/Services/DrugSearch?keyword=mephenoxalone) 的 PRA040M | Melux 與 Doflex 同為 200 mg，異動日分別為 2022-07-14 及 2023-03-21。候選藥證分別為 047374 及 042919，排除同名 047399 的 500 mg | 缺院區及生效期間，保留兩筆。三份 TFDA 仿單第 10.1 節都沒有機轉資訊，不能從適應症推定作用標的 |
| [長庚異動訊息](https://www.cgmh.org.tw/tw/News/DrugChangeList) | 列有 2026 年 10 月公告，連結的 PDF 取回時為 HTTP 503 | 只保留文件線索。院內換品、健保異動、回收、註銷或停產須分別查證 |

以五種未解成分試查，只有 mephenoxalone 在當頁命中。chlormezanone、apronalide、phenyltoloxamine、noscapine 未命中，另查 ethenzamide 也無結果。下一步改用品牌、完整藥證、其他醫院藥學部及原廠檢索。沒有任何藥證因院網命中而直接算作補齊。

## 重播與擴充

從[維運指引](curation.md)取得對應的本機資料庫。每次用新檔名。第一個命令依固定 r4 與第三十六版缺口產生 224 張的 2,044 條查詢式，含政府、院校、醫院、藥廠、PDF、XLSX 和 Google Sheets。這是搜尋建議數。第二個命令需先在允許範圍內保存公開查詢結果的 HTML，日期填實際取得日。

```bash
uv run --locked python scripts/tw_leads.py plan .cache/tw/r4.db docs/architecture/audits/tw-profile-gaps-r4-v36.json .cache/search-plan.json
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
