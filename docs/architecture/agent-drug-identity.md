# 生醫 Agent 的藥品識別與證據查詢層

**討論稿，2026-12-13。** 以下以 `605a068` 為基線。新增的操作、回傳欄位與驗收條件均為提案。執行進度與實際欄位見 [Agent Plugin 與資料快照](../agent-plugin.md)。下方舊投影相容構想已改為直接遷移到獨立來源。現有用法見 [Agent 入口](../agent-harness.md) 與 [QueryResponse v1](response-contract.md)。

## 這個 repo 該替 agent 做哪件事？

讓不同工作流程都能可靠地回答「這個名字或代碼指向哪一種藥、含哪些成分、在指定地區與日期有哪些證據？」下游應能分辨已確認的事實、候選關係與資料缺口。優先解決台灣商品名、許可證與國際成分名稱之間的轉換。第一個可交付成果是一份**能逐筆追溯的成分與產品清單**，可由其他 agent 直接使用。

| 下游工作 | 交給本 repo 的任務 | 交回下游的判斷 |
|---|---|---|
| 醫院藥局與 HIS | 把院內碼、商品名或許可證解析成產品，列出跨品項重複出現的成分與缺失欄位 | 藥師確認實際重複用藥與是否可替換 |
| 藥物安全監視與法規 | 從成分警訊反查單方和複方許可證，附製造商資料、來源與變動紀錄 | 藥安團隊確認批號、因果與通報範圍 |
| 真實世界研究與臨床試驗 | 產生可重播的暴露代碼集，列出納入的鹽型、複方、日期和待覆核映射 | 研究者制定納排條件，受控環境內比對病歷 |
| 醫學事務與文獻研究 | 將台灣商品名展開成已確認成分、英文同義詞與識別碼，交給 PubMed Search MCP | 文獻 agent 設計問題、搜尋研究與評讀證據 |
| 市場准入、採購與供應 | 串接許可證、指定日健保品項與院內庫存，列出來源不一致處 | 給付資格、實際採購與缺藥替代決策由權責方確認 |

**建議先驗證藥安清單與文獻交接。** 兩者共用同一組成分關係，可用公開資料反向驗證，無需先取得病歷或院內系統權限。若要比對病人資料，只在獲授權的院內環境執行。對外文獻查詢僅傳必要的公開藥名或代碼。

## 實測為何需要成分關係

用衛福部食藥署開放資料，以去除首尾空白的許可證字號分組。保留同一藥證的多列處方及主、次 ATC。下表列的是本次下載檔案，日期取自 ZIP 成員時間，並非資料生效日。

| 資料集 | 匯出 ID | ZIP 內日期 | 原始列數 | 不重複許可證數 |
|---|---|---|---:|---:|
| [未註銷藥品許可證](https://data.gov.tw/dataset/9123) | 37 | 2026-12-11 | 25,993 | 22,281 |
| [藥品詳細處方成分](https://data.gov.tw/dataset/9121) | 43 | 2026-12-03 | 126,071 | 62,751 |
| [藥品藥理治療分類 ATC 碼](https://data.gov.tw/dataset/9119) | 41 | 2026-12-08 | 80,609 | 38,846 |

在 22,281 張未註銷許可證範圍內，19,696 張能連到詳細成分。其餘 2,585 張應標示「此表無對應紀錄」。本次沒有檢查上市、可供貨、是否為製劑、是否在有效期內或是否給付。三表日期不同，差異須保留到個別版本。

以 acetaminophen（paracetamol）為例，TFDA 成分代碼 `2808000100` 命中 923 張，ATC `N02BE01` 命中 941 張，交集 908 張。以成分結果為參照，僅用這個 ATC 會漏掉 15 張，另外多出 33 張，其中 17 張在詳細成分表找不到任何成分列。**這衡量兩種查法的差集，不能把任一邊當成臨床正解。**

例如「衛署藥製字第012551號」的詳細成分列有 acetaminophen 與 chlormezanone，該次 ATC 檔只列 `M03BB52`。藥安 agent 反查含 acetaminophen 的許可證時，要保留這筆與另一成分。若是要找同治療分類，才改以 ATC 為篩選條件。

### 重算差集

從食藥署 [37](https://data.fda.gov.tw/data/opendata/export/37/csv)、[43](https://data.fda.gov.tw/data/opendata/export/43/csv)、[41](https://data.fda.gov.tw/data/opendata/export/41/csv) 下載 CSV 匯出檔，分別儲存成 `tfda-37.csv`、`tfda-43.csv`、`tfda-41.csv`。本次均為 ZIP 封裝。以下程式只讀這三個檔案，更新後筆數可能變動。

```python
import csv
import io
from zipfile import ZipFile


def permits(export_id, field=None, value=None):
    with ZipFile(f"tfda-{export_id}.csv") as archive:
        member, = archive.namelist()
        with archive.open(member) as raw:
            rows = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig"))
            return {
                row["許可證字號"].strip()
                for row in rows
                if field is None or row[field].strip() == value
            }


base = permits(37)
ingredient = base & permits(43, "成分代碼", "2808000100")
atc = base & permits(41, "代碼", "N02BE01")
print(len(base), len(base - permits(43)))
print(len(ingredient), len(atc), len(ingredient & atc))
print(len(ingredient - atc), len(atc - ingredient))
```

## 用哪個標準回答哪個問題？

| 問題 | 建議的標準或識別碼 | 模型限制 |
|---|---|---|
| 英文通用名怎麼寫？ | [WHO INN](https://www.who.int/teams/health-product-policy-and-standards/inn)，另存 USAN、中文慣用名與來源別名 | 保留原文、語言與地區。商品名可能指向多種配方 |
| 台灣藥品實際列了什麼成分？ | TFDA 許可證字號 → 詳細處方成分代碼 | 保留處方標示、含量描述、數值和單位。無數值時不可猜測或填零 |
| 這個物質是哪種鹽或水合物？ | [FDA UNII](https://precision.fda.gov/uniisearch) 與有來源的物質關係 | 區分原物質、鹽型、活性部分與複方。不能只靠去字尾推論等同 |
| 如何和美國藥品詞彙互通？ | [RxNorm](https://www.nlm.nih.gov/research/umls/rxnorm/overview.html) 的 RxCUI 搭配 TTY | IN、PIN、MIN、SCD、SBD 分別表達成分、精確成分、多成分、臨床藥與品牌藥。台灣產品可沒有 RxCUI |
| 哪些藥屬於同一類？ | [WHO ATC](https://atcddd.fhi.no/atc_ddd_index/?code=N02BE01)，保留階層、主次、來源與版本 | 同一成分可有多種分類。第五層也可代表複方。不可據此推論等效 |
| 誰核准、何時有支付價？ | TFDA 許可證、[NHI 藥品代號](https://data.gov.tw/dataset/23715) 與生效區間 | 分開記錄核准、品項、價格及給付條件。美國 NDC 也要區分產品與包裝 |
| 如何串接其他產業資料？ | 研究化學結構可另掛 PubChem CID／InChIKey，文獻可對接 MeSH，院內交換採 FHIR Coding | 按任務啟用。化學結構、文獻主題與資料交換格式各有用途 |

內部用穩定 ID 表示實體，外部代碼以 `(system, code, version)` 保存，代碼皆為字串。成分、產品、許可證與支付品項分表。關係記錄 `subject, relation, object, source_record, snapshot, valid_from, valid_to, match_basis`，另存原始列。許可證到成分與 ATC 都有多列，先分別彙整再組裝，避免笛卡兒乘積。若成分檔沒有明示活性角色，不自動標為活性成分。

NHI 與 TFDA 之間以來源可驗證的連結或審定對照表建立映射。只有名稱、強度或廠商相近時，輸出候選及差異，缺證據時保持未連結。含某成分、僅含該成分及完整成分集合相同是三種條件。資料不完整時，後兩種條件不能判定為真。

## Agent 只要知道一個入口

沿用 [PubMed Search MCP 的查詢設計](https://github.com/u9401066/pubmed-search-mcp/blob/master/docs/design/QUERY_BROKER_AND_DECISIONS.md) 中的單一入口、共用來源目錄與可檢視的查詢計畫。藥碼的精確比對用確定性規則完成。預設不做語意擴展、深度搜尋、多模型投票或文獻排序。當使用者真正需要研究證據時，才把已確認的名稱和同義詞交給 `unified_search`。

對外保留 `query_pharmacy`。以下是**擬議的選用參數**，以「找出含指定成分的台灣許可證」為例。

```json
{
  "query": "2808000100",
  "intent": "products_containing",
  "system": "tw.tfda.ingredient",
  "jurisdiction": "TW",
  "limit": 20,
  "explain": true
}
```

- `resolve` 將名稱或代碼解析到指定層級的實體。精確代碼先查對應命名空間，再用已驗證別名查名稱。代碼查無結果不得降級為相似名稱。名稱歧義時回傳候選與可區分欄位。
- `products_containing` 沿成分關係反查，預設包含複方。正向查許可證時應列出所有成分與原始處方分組。分類查詢走既有 `drug_class` 能力。
- `reimbursement` 依已確認的健保代號與 `as_of` 查品項和支付價。未指定日期取台北當日並回傳採用值。品項命中不代表特定病人符合給付條件。
- `explain` 揭示選用來源、比對依據與跳過原因。選用的 `dry_run` 只回計畫，禁止發出查詢或更新資料。單純精確查詢可省略兩者。

沿用 `QueryResponse` v1 七個頂層欄位和 `data.provider_results`。新模式在 `data` 內新增有版本的 `resolution`、`relations` 與 `coverage`。下列是**單一關係的節錄**，非完整回應。命名空間是本提案內部約定。

```json
{
  "subject": {"system": "tw.tfda.permit", "code": "衛署藥製字第012551號"},
  "relation": "lists_ingredient",
  "object": {"system": "tw.tfda.ingredient", "code": "2808000100"},
  "match_basis": "source_record",
  "evidence": {
    "dataset": "TFDA/43",
    "snapshot_sha256": "6675e76cf96586d2d38528a62e477093613cb12ed1dc3adca28bbe2003899750",
    "record_key": ["衛署藥製字第012551號", "EACH TABLET (640MG) CONTAINS:", "2808000100"]
  }
}
```

### 讓 agent 知道何時該停

| 回應訊號 | 下游行為 |
|---|---|
| `resolution=resolved` | 使用已確認 ID，限定在被證實的層級。確認成分仍不能指定唯一產品 |
| `ambiguous`／`unresolved` | 要求補充許可證、規格或劑型，或送人工覆核。不得拿首筆當答案 |
| 快照正常且已查完，零命中 | 回 `ok` 並限定資料集、日期與範圍。禁止推出「無此藥」或「不給付」 |
| 缺表、過期、逾時或無可用來源 | 有其他可用結果回 `partial`，全無可用來源回 `error`。保留機器可讀原因，現價不得以舊資料替補 |
| `coverage.truncated=true` | 依同一快照及穩定排序取下一頁，直到結束。未完成時禁止宣稱已找到全部受影響產品 |

## 混合查詢與 plugin 邊界

保留 `PharmacyHarness`、`UnifiedQueryService`、`KnowledgeProvider` 和原有 MCP／CLI。先在同一個 Python 專案內分離下列責任。

| 責任 | 介面提案 | 具體限制 |
|---|---|---|
| 來源更新 | 可選的 `SnapshotBuilder.build`，由維運排程或人工匯入呼叫 | 下載、驗證、建索引、發布與回滾。查詢 agent 無寫入權限 |
| 讀取資料 | 沿用 `KnowledgeProvider.query`，各 plugin 提供 descriptor、工廠及健康狀態 | 支援本地快照、即時 API 或院內唯讀來源。申報支援的系統、地區、能力、資料版本與所需權限 |
| 組合與證據 | 核心負責規劃、比對、效期、來源衝突與分頁 | 每一項事實附來源和依據。衝突並列。新來源不得改寫既有識別規則 |
| 對外整合 | Python、CLI、MCP 共用同一個應用服務；需要跨語言時再加 HTTP | 保留舊工具。通用 plugin 不需匯入 MCP SDK。待第二個外部使用者驗證後再拆套件 |

**選資料路徑。** TFDA 37／43／41 和 NHI 月檔先建本地 SQLite。需要註銷或歷史藥證時再納入 [TFDA 36](https://data.gov.tw/dataset/9122) 與留存快照，不能以目前的未註銷名單回推歷史。國際 ID 需要補充時才呼叫 RxNorm 等 API。院內庫存走受控 SQL 或 FHIR。無公開 API 的資源優先使用授權匯出；只有網頁或文件時，保留原文位置與版本，未核實的擷取結果只做候選。不得把向量相似度當成藥品身分證明。

**管理資料時效。** 每批記錄來源 URL、授權、下載時間、發布日（如有）、雜湊、筆數與解析器版本。區分「取得資料的時間」與「事實有效的時間」。驗證欄位、空檔、筆數異常、關聯覆蓋及日期後，原子切換整批快照清單，失敗沿用前版並警示。每次查詢固定一組版本，避免翻頁跨版。支付價以正規化日期判斷起迄，結束日依官方欄位定義處理，重疊且矛盾時列出衝突。快取鍵納入來源版本和查詢日期。

**控制擴充成本。** 先把內建註冊移到組裝入口，讓應用層只依賴介面。以同一份註冊資料產生來源清單和實際路由。第二個獨立來源可用 Python entry points 載入，由管理者明確允許套件與版本，檢查重複 ID、介面版本及設定。行程內 plugin 擁有主程式權限，只載入信任的實作。將授權、來源範圍和允許傳出的欄位套用到每一個子查詢，禁止廣播病人資訊。未取得授權的商業資料保持停用。

## 改版順序與可否決設計的測試

### 先修正現有查詢語意

在 `605a068` 以預設 registry、暫存 SQLite 和合成資料重現。這些是待修正的基線，價格只用於測試。

| 位置 | 觀察到的行為 | 驗收條件 |
|---|---|---|
| `providers/registry.py`、`providers/builtin.py` | `tw-nhi` 是 `tw-tfda` 別名。只傳 `capabilities=["reimbursement"]` 得到 `ok` 和空的 `providers_queried` | 兩個來源獨立註冊。能力查詢選中 NHI，明確限定來源不得多查。零路由必須有錯誤 |
| `storage/nhi_index.py` | 建索引只檢查迄日。固定民國 1151201，起日 1160101 的 6.20 會蓋過 1150101 的 4.20。精確碼還會取到唯一一筆已過期列 | 查詢時依台北日期檢查起迄。跨日不重建也正確，測六／七碼民國年、未生效、已過期與衝突 |
| `api/nhi.py` | 合成索引中 A022664100 為 4.20，清空快取後仍先回內建 5.50。缺索引時未知名可能回 `is_covered=false` | 官方有效列優先，示例不得產生現價，缺資料回未知。舊工具與新入口共用判斷 |
| `storage/nhi_index.py` | 只有正確表頭的 CSV 可取代有效索引，且回 `ready=true` | 空檔、毀損、結構漂移均不得發布。停用下載且無索引時明示不可用 |

### 依序交付三個可獨立驗收的版本

1. **台灣成分查詢。** 將 TFDA 全檔掃描與 NHI 按需下載移出查詢流程。用 37／43／41 建離線索引，支援雙向查詢。以本文差集建立固定小型測試，驗證複方、不完整欄位、同名不同規格、鹽型與跨頁一致性。斷網查詢不觸發下載。先驗證公開資料價值，再加院內資料。
2. **跨來源與跨 agent。** 加入 NHI 有效日期、審定對照及 RxNorm 選用補充。測試同一成分從台灣許可證到國際別名再交給文獻 agent。切斷國際 API，台灣證據仍可用且明示缺口。人工審定測試集分別報告錯誤連結率、漏列率、未解率與可追溯率，避免靠全部棄答取得低錯誤率。
3. **驗證 plugin 與相容性。** 以獨立套件加入一個模擬院內碼資料源，不改核心或 MCP 工具。測試未授權、版本不符、重複 ID、逾時及敏感欄位外洩。固定資料下，Python、CLI、MCP 的結構化事實與錯誤一致。先以選用模式並行比對，保留舊版 `provider_results.taiwan` 投影。需要改變既有欄位語意時才推新契約版本。

**判斷是否值得繼續投資。** 用相同任務比較直接查 ATC、舊入口及新版流程。記錄人工修正次數、完整取得清單所需呼叫數、錯配與漏列、P95 延遲、外部請求數。固定反例中若出現無依據的自動合併、把缺資料判為不給付、將過期價格列為現價或洩漏院內資訊，阻止發布。只有在可重現案例顯示收益時，才增加模糊搜尋、向量檢索、模型或獨立資料庫服務。
