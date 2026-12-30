# Hospital FHIR and inventory

院內藥品管理與歷史標註由宿主負責。此處只規範通用資料交換、權限隔離及停止條件。

The `fhir` provider is shipped but registers only when
`PHARMACY_MCP_FHIR_BASE_URL` is set. This keeps an unconfigured deployment
honest: `list_knowledge_sources` reports `state=ready` and `registered=false`.

## Configuration

```dotenv
PHARMACY_MCP_FHIR_BASE_URL=https://hospital.example/fhir
PHARMACY_MCP_FHIR_BEARER_TOKEN=short-lived-access-token
PHARMACY_MCP_FHIR_VERSION=R4
PHARMACY_MCP_FHIR_VERIFY_TLS=true
PHARMACY_MCP_FHIR_MEDICATION_RESOURCES=MedicationKnowledge,Medication
PHARMACY_MCP_FHIR_INVENTORY_RESOURCES=InventoryItem,InventoryReport,SupplyDelivery
```

Copy `.env.example` to `.env` for local development. Never commit `.env`.

The bearer token is read as a Pydantic `SecretStr`, placed only in the HTTP
`Authorization` header, and never accepted through MCP arguments or returned in
results. Production SMART Backend Services deployments should obtain and rotate
short-lived tokens through the hospital's token broker. The official SMART flow
uses discovery plus private-key JWT client authentication; static long-lived
tokens are not recommended.

## Resource strategy

| Purpose | R4 | R5 |
|---|---|---|
| Drug/formulary knowledge | `MedicationKnowledge`, `Medication` | same |
| Patient orders | `MedicationRequest` | same |
| Dispensing | `MedicationDispense` | same |
| Inventory product | hospital profile / supply resources | `InventoryItem` |
| Inventory event/report | `SupplyDelivery`, `SupplyRequest` | `InventoryReport`, supply resources |

`InventoryItem` and `InventoryReport` are R5 resources. The default list also
queries `SupplyDelivery`, providing an R4-compatible fallback. Unsupported
resource/search combinations produce provider warnings and do not erase results
from supported resources.

Hospitals that represent inventory through `Basic` or custom profiles may set
the resource list to an allowlisted type and adapt server-side search profiles.
Only known read-only resource types are accepted by the client.

Call `inspect_fhir_server` after deployment. It reads `[base]/metadata` and
returns a bounded projection of the server's `CapabilityStatement`: reported
FHIR version, all advertised resource types, pharmacy-resource interactions,
search parameters, profiles, and any configured resource types the server did
not advertise. Authorization headers and tokens are never returned.

FHIR search responses must be `Bundle.type=searchset`. Entries with a missing
resource or a resource type different from the requested type are excluded with
a warning. Valid resources remain raw FHIR JSON: core fields such as `id`,
`meta`, `identifier`, `code`, `status`, form/ingredient structures, as well as
hospital `extension`, `modifierExtension`, profiles, and additional local keys
are preserved rather than flattened into a lossy internal schema.

## Unified query

```json
{
  "query": "warfarin",
  "sources": ["fhir"],
  "capabilities": ["formulary", "inventory"],
  "limit": 10
}
```

## 台灣藥品 API 串接

<a id="identity-export"></a>

### 從列名藥證輸出最小 Medication

`pharmacy-query 衛署藥輸字第025485號 --intent identify` 只查本機。檢查 `data.provider_results["tw-graph"]`。精確列名證才可能得到 `resolution=permit_only`。每個 TFDA 43 成分列依序為來源列號、成分碼、登記原名。保留前導零與鹽型，禁止據此推定標的、活性量或整品可替代。stops 與 partial 仍有效。產品是否列名、是否可轉成資源、是否可用於臨床為三種判斷。

| 公開代碼或案例 | r12 結果 | 判讀界線 |
|---|---|---|
| 衛署藥輸字第025485號 | TFDA 37 第 1319 列阿立批挫，與官方名稱相符 | 許可證種類是原料藥，停止推定成品及含量 |
| 衛署藥輸字第005728號 | 37 第 20137 列每瞳令－普益點眼液，官方為半形連字號 | 先有同一張證才允許此差異。43 第 92163、92164 列兩成分分開 |
| 衛署藥製字第049719號 | 43 第 114937 列 CLOPIDOGREL HYDROGEN SULPHATE | 鹽型及前驅藥需用 permit 另查，保留原始成分 |
| 衛署藥輸字第025326號 | 兩筆成分，未收於本版交換子集 | 不能只取複方的第一筆 |
| 衛署藥製字第041013號 | 43 第 19528 列。規格有 presentation_scope 停止 | 身分成立不能解除規格衝突 |

**交換邊界。** 2026-12-17 以 r12 快照 `824cb66134a8e8fa4a614faa4b79fe3b8646cdf78adea113552355115a43f0c3`、[TW Core 1.0.0 package](https://twcore.mohw.gov.tw/ig/twcore/package.tgz) 固定重播。套件內 CodeSystem-medication-fda-tw 的 content 為 complete，但說明明載只擷取部分資料。第一次試送四張本機藥證，官方範例通過，其餘三張回 Unknown code。改為先核對套件收錄的 34 碼及藥名指紋。本機列名命中 6/34，精確名稱 5 筆、連字號寬度 1 筆。另 28 筆列名未命中，未判定停產、撤銷或失效。這個分母只代表該套件子集。

`tw_core.label_check` 為 exact 或 hyphen_width 才產生 `medication`。outside_ig_subset 保留可核實的台灣身分但不輸出 FHIR，display_conflict 停止。輸出只有 R4 Medication、Profile、藥證及生成的 XHTML 敘述。未映射的劑型、途徑、成分配比、單位與日期不補值。先核對能力與授權才可交換。未寫入任何外部服務。

#### 離線重播

準備未改動的官方套件及公開 [Medication 範例](https://twcore.mohw.gov.tw/ig/twcore/Medication-med-example.json)。腳本固定檢查兩份檔案與碼表的 SHA-256，並拒絕覆寫既有輸出目錄。使用 Java 21 和 [HL7 Validator 7.0.10](https://github.com/hapifhir/org.hl7.fhir.core/releases/tag/7.0.10)，jar SHA-256 為 `ffbde7e60e6a949a0bc6f73461732f06f47fad96e2df13bd95094c83e5143e37`。將相依套件放入隔離使用者的 FHIR cache。網路隔離另由執行環境提供，`-tx n/a` 僅停用外部術語服務。

```bash
cases="$PWD/.cache/tw-core-replay-01"
uv run --locked python scripts/tw_core_replay.py "$cases" --package package.tgz --example Medication-med-example.json --graph .cache/tw/r12.db
java -jar validator_cli.jar "$cases"/*.json -version 4.0.1 -ig 'tw.gov.mohw.twcore#1.0.0' -tx n/a -output "$cases-outcome.json"
uv run --locked python scripts/tw_core_replay.py "$cases" --outcome "$cases-outcome.json"
```

驗證器包含刻意錯誤，須閱讀 OperationOutcome。首版六筆皆有 dom-6 警告。補上藥證敘述後，六份新資源與一份官方正例皆為零錯誤、零警告。三個反例各有一項預期錯誤，分別是重複藥證切片、錯置劑型系統及將顯示名改成 Warfarin。反例共四項警告，來自刻意缺少敘述及未載入的 ATC 系統。此驗證不代表完整病歷、所有藥品或院端互通認證。

本次載入套件清單包含 `hl7.fhir.r4.core#4.0.1`、`hl7.fhir.xver-extensions#0.1.0`、`hl7.fhir.uv.extensions.r4#5.2.0`、`hl7.fhir.uv.extensions.r5#5.2.0`、`hl7.fhir.uv.extensions#5.2.0`、`hl7.terminology.r4` 的 5.0.0、6.2.0 和 7.0.0、`hl7.terminology#7.0.0`、`hl7.terminology.r5#6.2.0`、`fhir.dicom#2022.4.20221006`、`hl7.fhir.uv.ips#1.1.0`、`hl7.fhir.r4.examples#4.0.1`、`hl7.fhir.uv.sdc#3.0.0` 與 `tw.gov.mohw.twcore#1.0.0`。

請參閱[分層驗收計畫](https://github.com/u9401066/pharmacy-mcp/blob/main/ROADMAP.md#tw-core-path)。本機識別、完整資源驗證與實際伺服器互通各自需要獨立證據。

### 衛福部規格涵蓋多少病歷？

[衛福部 TW Core IG](https://twcore.mohw.gov.tw/ig/twcore/) 本次核對為 `tw.gov.mohw.twcore#1.0.0`，依據 FHIR R4.0.1，頁面生成日為 2025-12-10。它定義核心資料的交換方式，無法保證院方已提供全部病歷。實際可讀範圍取決於院方建檔、支援的 Profile、查詢參數、期間、同意及授權。缺資料不可解讀成未用藥。

[SMART App Launch 2.2.0](https://hl7.org/fhir/smart-app-launch/) 說明應用程式如何啟動與取得授權。`[base]/.well-known/smart-configuration` 用於查詢 SMART 端點，`[base]/metadata` 提供 FHIR 能力。這次查核的是衛福部公開 IG 與 HL7 規格，沒有登入衛福部或院方授權服務。Token 簽發、驗證、更新與撤銷由可信宿主處理。

| [TW Core 資源](https://twcore.mohw.gov.tw/ig/twcore/artifacts.html) | 本版唯讀路徑 | 能支持的結論 |
|---|---|---|
| [Medication](https://twcore.mohw.gov.tw/ig/twcore/StructureDefinition-Medication-twcore.html) | GET，`code=system\|code` | 藥品目錄中的識別候選 |
| [MedicationRequest](https://twcore.mohw.gov.tw/ig/twcore/StructureDefinition-MedicationRequest-twcore.html) | POST `_search`，`subject=Patient/{id}` | 醫囑中的藥品，不能推定已領用 |
| [MedicationDispense](https://twcore.mohw.gov.tw/ig/twcore/StructureDefinition-MedicationDispense-twcore.html) | 同上 | 調劑紀錄中的藥品，不能推定已服用 |
| [MedicationStatement](https://twcore.mohw.gov.tw/ig/twcore/StructureDefinition-MedicationStatement-twcore.html) | 同上 | 用藥陳述中的藥品，須另核對時間與狀態 |

<a id="local-coding"></a>

### 直接查公開的 Medication 編碼

已有藥品編碼時可在本機查證，不需 FHIR 伺服器或 SMART 權杖。以衛福部 [Medication 範例](https://twcore.mohw.gov.tw/ig/twcore/Medication-med-example.json) 的公開 `code.coding` 為例，將整組編碼交給 `query_pharmacy`。不接受病歷、完整資源、參照或院內碼。需要設定本機 TFDA 快照或健保索引。

```json
{"intent":"tw_core","query":"Medication","context":{"coding":[{"system":"https://twcore.mohw.gov.tw/ig/twcore/CodeSystem/medication-fda-tw","code":"衛署藥輸字第025485號"}]}}
```

CLI 的等價查詢如下。

```bash
pharmacy-query Medication --intent tw_core --context-json '{"coding":[{"system":"https://twcore.mohw.gov.tw/ig/twcore/CodeSystem/medication-fda-tw","code":"衛署藥輸字第025485號"}]}'
```

`query` 固定為 `Medication`。本機介面僅收 1 至 6 筆公開 Coding，每筆含 system 及 code，可附 display 和 version。不要自行刪掉不支援的編碼來取得結果。display 不做代碼推測，也不轉交下游。對已核對的 34 碼，若提供 display 就核對名稱指紋，矛盾時停止。其他碼無法驗證顯示名，不能把 display 當成證據。目前只有這 34 碼可核對 Coding.version=2024-06-20，其餘指定版本一律停止。IG 版本、術語版本、健保生效日與本機快照時間彼此獨立。未帶版本只查本機資料，不能推定歷史狀態。

| 輸入 | 本機結果 |
|---|---|
| 一個完整 TFDA 藥品許可證碼 | 精確送 tw-profile。r12 核對上述官方範例回 partial，20 項來源。不能推定相同劑型或適用性 |
| 一個十碼健保碼，可另有一個完整 ATC | 精確送 tw-nhi，ATC 系統須為 `http://www.whocc.no/atc`。核對當日有效列與分類 |
| 只有 ATC，或藥證加 ATC | `atc_requires_nhi`。此版本僅支援健保碼與 ATC 一起核對 |
| 同時有兩種產品碼 | `multiple_product_systems`。需要可核實的跨系統對照，不自動任選 |
| 重複的同系統產品碼、未知系統或帶入未核實版本 | `duplicate_product_system`、`unknown_system` 或 `unverified_coding_version`。不從名稱、字形或順序推定 |

派送前的編碼停止會回傳 `status=error`，`data.providers_queried=[]`，`data.next_action.retry_same_query=false`。健保精確檢查未通過時，讀取 `data.provider_results["tw-nhi"].resolution` 與同層 next_action。實例在 r2 查 A000015421 為 S01AB91，刻意並列 J01DD04 時回 partial、atc_conflict 及空結果。此例僅驗證衝突處理。若索引過期須另行更新，不把當日結果當永久映射。

#### 規格依據與限制

2026-12-17 核對[官方版本清單](https://twcore.mohw.gov.tw/ig/twcore/package-list.json)及 [Medication StructureDefinition](https://twcore.mohw.gov.tw/ig/twcore/StructureDefinition-Medication-twcore.json)。TW Core 1.0.0 基於 R4.0.1。Medication.code.coding 的六個具名切片各為 0..1，包含 TFDA、健保、中藥健保、RxNorm、ATC、SNOMED CT。每筆資料不必同時具有六碼。本機上限與停止規則是應用限制。未實作所有切片、擴充欄位、劑型或完整資源驗證。官方 [TFDA 值集](https://twcore.mohw.gov.tw/ig/twcore/ValueSet-medication-fda-tw.json)還包括醫療器材系統，本庫不將器材當藥品。另見[健保值集](https://twcore.mohw.gov.tw/ig/twcore/ValueSet-medication-nhi-tw.json)與 [ATC 值集](https://twcore.mohw.gov.tw/ig/twcore/ValueSet-medcation-atc-tw.json)。

核對用 SHA-256 以官方檔案原始位元組計算。範例為 `4b1a673864fc6933de4f6277bf461cefdaf981cb75817e72b92efa915a84d751`，Medication 定義為 `c2e1b4c3329a6fc1dc771afbf0429a6bd37b723dee98f6a5be65da97f7c32aeb`。內容變動需先檢查差異。

### 透過已授權的 FHIR 伺服器查詢產品

先用 `inspect_fhir_server` 檢查設定。此模式每次查詢會再次核對 FHIR 4.0.1、`search-type` 及對應的 token 或 reference 搜尋能力。這是有限的相容性檢查，不包含完整 Profile 驗證。請單獨指定來源。

```json
{"query":"衛署藥製字第049719號","sources":["fhir"],"limit":2,"context":{"tw_core":"Medication","system":"fda"}}
```

只從 `data.provider_results.fhir.results[].lookups[]` 取出 `query`、`sources` 和有提供的 `context` 另做本機查詢。保留 `system` 供核對，不要將完整回應轉交外部服務。

- [TFDA 藥證](https://twcore.mohw.gov.tw/ig/twcore/CodeSystem-medication-fda-tw.html)採 `https://twcore.mohw.gov.tw/ig/twcore/CodeSystem/medication-fda-tw`。目前接受中文「字第」及六位數「號」格式，再由 `tw-profile` 核對成分和機制。官方 [Medication 範例](https://twcore.mohw.gov.tw/ig/twcore/Medication-med-example.json)也使用此系統。
- [健保碼](https://twcore.mohw.gov.tw/ig/twcore/CodeSystem-medication-nhi-tw.html)採 `https://twcore.mohw.gov.tw/ig/twcore/CodeSystem/medication-nhi-tw`。目前接受十位大寫英數碼，對應 `system=nhi`。後續查詢須保留 `context.nhi_exact=true`，限定 `tw-nhi` 單一來源。不可從健保碼猜藥證。
- 遠端模式可保留兩種代碼的獨立候選，不據此建立跨表映射或自動選碼。未知系統與已知碼並存時停止。遇未核實的官方版本或重複產品碼會拒絕該頁。健保碼若同時附 ATC，後續必須保留 expected_atc。只有 ATC、未授權對照的院內碼或文字時停止。支援直接編碼及同筆內嵌的 `#id` Medication。拒絕外部連結。跨筆參照預設不追查，僅在下列條件下可讀特定版本。衝突的同系統代碼、錯置病人、無效搜尋集合或授權拒絕均停止。
- TW Core 模式只輸出識別候選，維持 `partial`。只處理第一頁，`has_next` 為真時不可宣稱完整。每個 HTTP 回應上限 2 MiB。院區端請設定 `PHARMACY_MCP_FHIR_TW_CORE_ONLY=true`，拒絕一般 FHIR 查詢。未指定時保留一般模式，仍可能回傳院內自訂欄位，不得對院區共用 Agent 開放未經篩選的一般模式。

### 健保碼如何接上成分

以下用合成碼示範第二次查詢。只有本機測例的索引具備對應測試列。

```json
{"query":"A000015421","sources":["tw-nhi"],"context":{"nhi_exact":true}}
```

程式以唯讀交易查同一份 SQLite 內的來源指紋及台灣查詢當日有效資料。精確模式不自動下載，不用商品名、成分或 ATC 欄位回填。多來源、非十位大寫英數碼或額外 context 欄位在派送前即拒絕。一般搜尋保留關鍵字查詢語義，不能當作識別碼解析。

| 結果 | Agent 可採取的下一步 |
|---|---|
| `resolution=exact` | 核對 `results[0].nhi_code`、`ingredient`、規格、起迄日、`as_of_roc` 及 `index.sha256`。只代表當日的一筆品項，不能回推歷史處方、個人給付、藥證或庫存 |
| `partial`，`no_current_match` | 無當日相符列。核對代碼及給付時間，不能推定停產 |
| `partial`，`ambiguous` | 同碼多筆不同有效列，即使同價或 limit 為 1 也停止，不選第一筆 |
| `index_stale` 或 `index_unavailable` | 請資料管理端先查核來源及版本。查詢流程不觸發更新 |

### 病人範圍與多 Agent

#### 可信宿主選配院內碼與跨筆版本

院方在受保護環境中核定碼表，不得從 Agent 的 context 載入。以下範例為合成資料，假定 `grant` 是院方已核准讀取該次藥品歷史版本及搜尋該病人醫囑的短期授權，resources 已包含 Medication 與 MedicationRequest。未具備這些權限時不可自行擴權。

```python
from dataclasses import replace
from time import time
from pharmacy_mcp.domain.models.tw_core import SiteCatalog, SiteEntry
from pharmacy_mcp.infrastructure.api.tw_core import patient_scope

now = time()
catalog = SiteCatalog(
    audience=grant.audience, system="urn:example:hospital", version="v2",
    valid_from=now - 60, expires_at=now + 120,
    entries=(SiteEntry(local="internal-88", target="nhi", code="A000015421"),),
)
with patient_scope(replace(grant, catalog=catalog, allow_medication_vread=True)):
    result = await shared_harness.query(
        "medications", sources=["fhir"], context={"tw_core": "MedicationRequest"}
    )
```

- 可信宿主先驗證碼表來源、版本、機構、期限及適用範圍，依請求綁定。有效期用 Unix 秒，自起點到終點前。受眾須與 FHIR 基底 URL 完全一致，包含結尾斜線。每個院內碼只允許一個目標。遇到不同版本、未知院內碼或與官方編碼不一致時停止。時間有效只表示碼表可用，不能反推處方當時的給付情形。
- 只從病人查詢結果採用 `Medication/{id}/_history/{version}` 的相對參照。須允許 Medication、獲得額外授權且能力聲明明列 vread。整頁主體與結構核對後才發請求。至多四個不同參照，超量拒絕整頁。相同參照只在該請求內共用讀取結果。拒絕絕對 URL、未指定版本、額外查詢參數與路徑跳脫。核對回傳 resourceType、id 和 meta.versionId，不回退至最新版。
- `version_checked` 只確認參照指向指定版本，`site_catalog_sha256` 是 SiteCatalog.model_dump_json() 的 UTF-8 指紋，用於核對本次碼表。兩者都不能證明藥證、臨床有效性或實際服用。僅向 Agent 輸出官方識別候選與有限的核對欄位。院方仍須限制 HTTP 路徑紀錄，保護伺服器端存取軌跡。
- 依 [R4 vread](https://hl7.org/fhir/R4/http.html#vread) 實作有限支援。上線前核對真實伺服器歷史保留政策、同意、授權及版本可讀性。此選配只在可信 Python 宿主提供，獨立 stdio Agent 無法啟用。

#### 請求授權

已移除由工具參數指定 `context.patient_id` 的做法。獨立 MCP 程序沒有病人授權，預設拒絕。可信宿主必須在同一 Python 程序驗證 SMART 發行者、受眾、期限、主體、資源讀取與搜尋權限、操作者和同意，再將結果轉成單次 `PatientGrant`。下例中的 `grant` 必須由受信任的院方元件提供，不能由模型填寫。

```python
from pharmacy_mcp.infrastructure.api.tw_core import patient_scope

with patient_scope(grant):
    result = await shared_harness.query(
        "medications", sources=["fhir"], context={"tw_core": "MedicationRequest"}
    )
```

同一授權範圍內不得啟動脫離請求生命週期的背景任務。令牌不放入參數或快取。上游以 POST `_search` 執行唯讀搜尋，病人 ID 不進 URL。禁止轉送病人、自由文字或完整 Bundle。即使只有藥碼，個人用藥組合仍須受保護。

| 設定 | 預設值與邊界 |
|---|---|
| `PHARMACY_MCP_QUERY_MAX_INFLIGHT` | 每個共用 UnifiedQueryService 同時 16 個查詢，額滿回傳可重試的 `query_busy`，不排無界佇列 |
| `PHARMACY_MCP_PROVIDER_MAX_PARALLEL` | 每個查詢同時最多 6 個來源，另有單次來源總數上限 |
| `PHARMACY_MCP_FHIR_MAX_PARALLEL` | 同一 FHIRClient 最多 4 個 HTTP 請求，含 metadata。取消時釋放名額 |
| `PHARMACY_MCP_PROVIDER_TIMEOUT_SECONDS` | 每個來源預設 20 秒，涵蓋該來源等待 HTTP 名額的時間 |

部署時在同一事件迴圈重用一個 Harness。MCP 的共用查詢服務使用相同限制。不同 stdio、worker、pod 及其他工具各有自己的邊界，院區總量不能直接套用單程序數字。

### 同主機多程序共用名額

Linux 可選設 `PHARMACY_MCP_QUERY_SLOT_DIR`。由部署者在受信任的本機檔案系統預先建立唯讀名額檔。下例在服務啟動前，為同一帳號的程序配置四個名額。請在所有程序沿用相同的絕對路徑及同一組實體檔案。

```bash
install -d -m 700 /run/pharmacy/query-slots
for n in 0 1 2 3; do
  install -m 600 /dev/null "/run/pharmacy/query-slots/$n.slot"
done
export PHARMACY_MCP_QUERY_SLOT_DIR=/run/pharmacy/query-slots
```

- 只在停機且目錄為空時建立。從 0 連號，第一個缺號即截止，最多 512 個。執行中不可移除、替換檔案或改掛載，避免不同程序鎖到不同 inode。先建立 worker 再受理查詢，持鎖時禁止 fork。
- 統一查詢先取單實例名額，再以非阻塞 flock 取一個主機名額。請求完成、取消、逾時或持有程序死亡時釋放。檔案不寫入請求內容。額滿回傳可重試的 `query_busy`，宿主應限制重試並退避。目錄不存在、缺第 0 格、權限不安全或平台不支援時回傳 `query_capacity_unavailable`。未設定時只套用實例限制。
- 此限制計算統一查詢，無法限制單次查詢的全部下游請求或已在背景執行的同步工作。僅適用同主機可信程序，禁止使用網路檔案系統。多主機總量、每個 Agent 的公平配額、未經此入口的工具和上游 HTTP 都需另設閘道。
- `tests/test_unified_query.py` 使用另一個程序占用名額，驗證拒絕、程序終止後回復、不同實例取消和逾時。合成 HTTP 另驗證預設模式下僅有院內碼、跨筆 Medication 參照均停止，分頁只保留本頁及 has_next，禁止轉交游標。分頁連結缺欄位時拒絕整筆回應。


### 實測與上線前清單

本機 `tests/test_tw_core.py` 以隨機埠啟動合成 R4 伺服器，僅監聽 127.0.0.1。MCP SDK stdio 客戶端經 HTTP 讀 metadata 和 Medication，另以本機圖譜核對成分及未解終點。病人情境以共用 Python Harness 並行重播。固定測試日為民國 115 年 12 月 13 日。兩筆合成病人授權分別查醫囑及調劑，再以回傳的 context 查本機健保索引。A 碼恰為有效末日，回傳 SYNTHETIC-A。B 碼過期且僅於其他產品成分欄命中，回傳 no_current_match。另驗證同碼同價不同成分停止。HTTP 明文僅供本機合成測例，院內必須驗證 HTTPS。只依暫存 pre-commit 驗收。測例無須外部帳密或真實病歷。

院區正式導入前尚需完成下列驗收。

- [ ] 由院方驗證授權流程、最小權限、撤銷、緊急權限、存取目的與跨病人拒絕規則。依用途隔離目錄與病人服務帳號。
- [ ] 在入口驗證每個 Agent 的身分，按院區與呼叫者設定公平配額、總併發、逾時、退避與重試上限。只開放核准工具、來源和欄位，隔離院內網路與外部檢索。
- [ ] 核對實際 Profile、院內碼、停用藥品、相對參照、分頁、搜尋期間及資料新鮮度。用核准的測試租戶執行端對端驗收。
- [ ] 將 `pharmacy_mcp.audit` 的 TW Core 事件與院方受保護的身分及授權稽核整合。應用僅記錄事件 ID、狀態與耗時。停用會記錄請求內容的代理與 HTTP 日誌。
- [ ] 另行授權多程序壓力與故障測試，確認服務目標、隔離與回復。合成測例不能證明全院吞吐、完整病歷、SMART 相容認證或正式上線就緒。

Official references:

- <https://hl7.org/fhir/http.html>
- <https://hl7.org/fhir/R4/capabilitystatement.html>
- <https://hl7.org/fhir/R4/bundle.html>
- <https://hl7.org/fhir/R4/medication.html>
- <https://hl7.org/fhir/medicationknowledge.html>
- <https://hl7.org/fhir/R4/medicationrequest.html>
- <https://fhir.hl7.org/fhir/inventoryitem.html>
- <https://fhir.hl7.org/fhir/inventoryreport.html>
- <https://hl7.org/fhir/smart-app-launch/STU2.2/backend-services.html>
