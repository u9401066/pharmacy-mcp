# 藥品證據、模擬與 Lean 4 交班

2026-12-31 · 1.1 研究規劃。1.0 的三個 Agent 工具、QueryResponse 與零執行期跨庫相依維持原樣。宿主已完成合成資料即時對照，並保留[離線驗收測例](https://github.com/u9401066/pharmacy-mcp/blob/7c77fd3c851f5a25496e557840ff5fdaa13b7f70/tests/test_simulation_handoff.py)。Plugin 本身不會自動呼叫其他庫或回寫證明。

## 先判斷問題需要什麼

| Agent 要回答的問題 | 最短路徑 | 何時停下來 |
|---|---|---|
| 文獻實際量到什麼 | 用 `query_pharmacy` 找成分、仿單、研究條件、原始數值與來源 | 已有直接證據就回答。身分未定、條件不符或衝突時列出缺件與分歧 |
| 改變某個假設會怎樣 | 另立合成問題，查[既有公式](simulation.md)及外部模擬器的可用協定，選一個可回答的模型 | 劑型、路徑、單位、濃度定義或參數缺漏時停算，不用平均值補齊 |
| 哪些量能從觀察反推 | 選用 [NSForge 的既有推導與反例](https://github.com/u9401066/nsforge-mcp/blob/48f7ee02c735b6240cdc8e2cbff31232263481af/docs/agent-plugin.md) | 多組參數能產生相同觀察時保留候選，列出還需要的測量 |
| 在明確假設下是否必然成立 | 查 [Lean 清冊](https://github.com/u9401066/nsforge-lean4-bridge/blob/8eaf908232663b8a7d01dd7ce7dabf8fe056c7e1/docs/proofs.tsv)，讀宣告、適用域、公理與審核狀態 | 定義相同仍需核對命題。缺證、版本不符或僅有 pending 時只列研究缺口 |

這四條路可獨立完成。只有明確提出反事實問題才額外模擬。外部庫離線時仍交付原查詢的證據與限制。

### 案例一 · 有觀測值就停在證據

對 `query_pharmacy` 提交以下輸入。

```json
{"intent":"interaction","query":"repaglinide","context":{"partner":"clopidogrel"}}
```

[PMID 24971633](https://pubmed.ncbi.nlm.nih.gov/24971633/) 的受影響藥是 repaglinide。依 clopidogrel 負荷與維持兩個研究條件分列 AUC 比 5.1、3.9。保留[人體觀測、代謝物體外抑制與 PBPK 估算](architecture/ddi-evidence.md)的界線，不用簡化可逆抑制式回填機制或反推 Ki。將 partner 換成 `unknown` 應保留 `partial` 與 `unknown`。測例透過相同的本機 `ddi-evidence` provider 查詢，若建立 SimulationService 便失敗。

### 案例二 · 重用已有的單室模型

先跑合成對照，完全獨立於上一組藥。固定瞬時單次輸入、均勻混合、無背景量、無後續輸入、一階消除。以 [NSForge 輸入](https://github.com/u9401066/nsforge-mcp/blob/48f7ee02c735b6240cdc8e2cbff31232263481af/examples/formal/bolus.json)與 [BolusExport](https://github.com/u9401066/nsforge-lean4-bridge/blob/8eaf908232663b8a7d01dd7ce7dabf8fe056c7e1/lean/Convolution.lean#L150-L207) 對照 Pharmacy 的 `SimulationService.simulate_concentration_time`。

| 物理量 | Pharmacy | 合成案例 |
|---|---|---|
| 已知質量 M、容積 V | `dose`、`vd` | 100 mg、20 L |
| 清除率 CL | `ke = CL / V` | 2 L/h 對應 0.1 /h |
| 經過時間 | `time` | 0、1、4、8 h |
| 濃度 | `outputs.concentration` | 5、4.5242、3.3516、2.2466 mg/L |

要求 M、V、CL 為正且時間非負。模型摘要為 `90cf3955f8201421f7249f11f4fbe0a07eb1a884d95d3268c39974e806de53cf`。清冊中 `BolusExport.as_bolus` 對應方程，`solves_bolus` 涵蓋初值與質量平衡。`identify_two_samples` 需要已知質量、起算時間與兩個不同時點的精確絕對濃度。只有一點、相對值或含噪聲量測時，不能據此聲稱參數唯一。

### 即時合成對照 · 2026-12-31

在同一工作區，由宿主重跑單室推導、查詢兩個已審核的 Lean 宣告、平行提交兩筆合成 PK 查詢，再用 Pharmacy 核對。固定質量 100 mg、容積 20 L、時點 0、1、4、8 小時。每筆有獨立的請求和回應摘要。兩組是不同的工程輸入，均無病患資料。

| CL (L/h) | Pharmacy 濃度 (mg/L) | 符合絕對容差 | 最大差 (mg/L) |
|---|---|---|---|
| 2 | 5、4.5242、3.3516、2.2466 | 4/4 | 0.00004355 |
| 4 | 5、4.0937、2.2466、1.0095 | 4/4 | 0.00005014 |

- 允許的絕對差為 0.00006 mg/L，涵蓋本例輸出四位小數和 FP32 差異。兩個時間序列在零時相同，所以核對單一初值無法發現互換。另以舊版合成封存估計重播 36/36 個保留值，分母與即時查詢分開。
- 推導端的初值與等價檢查通過。形式化輸出仍標記 unchecked。另以 Lean 庫查詢 `BolusExport.as_bolus` 和 `BolusExport.solves_bolus`，比對來源、前提、工具鏈與公理。模擬端鎖定的 Lean 提交較早，指定宣告所在檔案的摘要一致。這次未重編證明或更新鎖檔。
- 外部工具拒絕零容積、時間倒序、字串型質量及多餘欄位。宿主攔下對調的回應、錯誤輸入摘要、時點和版本。Pharmacy 測例確認交換濃度序列及把 L/h 錯標成 L/min 均會失敗。這些結果只涵蓋指定的單室輸入，無法推論醫藥效能、多藥交互作用或全院併發容量。

### 案例三 · 既有定理涵蓋到哪裡

Pharmacy 可逆抑制式取 `R = 1 + I / Ki`，整體 AUC 比為 `1 / ((1 - fm) + fm / R)`。要求基線清除率及 Ki 為正、I 非負、fm 在 [0,1]，所有量有限、清除率分母穩定。I 和 Ki 須同單位且濃度基準相容。對應游離濃度定理還須能證明 I 對應 Iu。

- [CYPInhibition 中的 foldChange_at_Ki](https://github.com/u9401066/nsforge-lean4-bridge/blob/8eaf908232663b8a7d01dd7ce7dabf8fe056c7e1/lean/CYPInhibition.lean#L154) 在清冊為 checked。Iu = Ki > 0 時 R = 2。取合成 CL = 10 L/h、I = Ki = 1 同單位，fm 分別為 0、0.5、1，Pharmacy 給出 1、1.3333、2。僅最後一列能直接把此因子當作總 AUC 比。
- [DDIQuantification](https://github.com/u9401066/nsforge-lean4-bridge/blob/8eaf908232663b8a7d01dd7ce7dabf8fe056c7e1/lean/DDIQuantification.lean#L31-L48) 已定義 `aucRatioCompetitive` 與 `aucRatioFm`。同檔 `competitive_at_Ki` 仍為 pending。既有定義可供後續證明使用。不可把另一模組的 checked 狀態移植到這裡。
- 下一個有用問題是給定 R ≥ 1 時，總比值是否在 [1,R]，以及不同 fm 與 R 能否解釋同一觀測。例子為 (fm,R) = (1/2,2) 及 (1/3,4)，兩者都得到 4/3。此代數反例可阻止從單一比值猜出唯一機制。

## 宿主如何把結果接回來

1. 固定去識別問題、條件與來源版本。將完整 QueryResponse v1 原樣作為 [medication_evidence](https://github.com/u9401066/pharmacy-mcp/blob/212bd39cdccca39dbed525aa2413270dd9adb2be/agent-contract.json) 的 payload，保留來源司法管轄區、生效日、觀測日、快照、警告與錯誤。若輸入無權使用或版本未知，停止交接。
2. 依問題向選定工具發送其原生輸入。各庫共用 `kind, source_commit, input_sha256, limitations, payload` 五欄，但收件類型不同。目前宿主需分別取得成果。不要把藥品查詢改標為 evidence_review，或將其直接塞進模擬器。
3. 以獨立清單關聯問題 ID、映射版本、協定、來源 commit、各自的輸入摘要與完整成果摘要。逐件依產生端規則重算 SHA-256。不同輸入不要求同一雜湊。檔案封存版本、產生端版本與模型摘要分開記錄。並行操作依請求隔離工作目錄，禁止依藥名或最後一筆輸出配對。
4. 回答分列觀測、假設下的數值、推導或反例、已驗命題、未解變因。保留失敗和衝突。數值吻合只支持該輸入的實作對照。禁止把模型輸出寫回研究觀測、建議替代用藥或自動調整劑量。

## 如何重播與交接新命題

本庫依 AGENTS.md 僅以暫存變更觸發本機 pre-commit。下次修改該測例時，在本庫根目錄設定以下選用路徑。缺少的同儕會列為 skipped，設定錯誤則應失敗。測例只讀資料，不執行外部程式。

```bash
export PHARMACY_LEAN_ROOT="$PWD/../nsforge-lean4-bridge"
export PHARMACY_DERIVATION_CONTRACT="$PWD/../nsforge-mcp/agent-contract.json"
# 即時結果另設 PHARMACY_BOLUS_LIVE 與 PHARMACY_BOLUS_LIVE_SHA256
# 有授權的模擬器另設 PHARMACY_SIMULATION_CONTRACT 指向 agent-contract.json
# 重播另設 PHARMACY_BOLUS_REPLAY 及獨立核准的 PHARMACY_BOLUS_SHA256
git add tests/test_simulation_handoff.py
git hook run pre-commit
```

選用重播檔為本機 JSON。欄位為 `scope` 固定 synthetic、`archive_commit`、`archive_sha256`、`model_sha256`、`columns` 固定 `["mg","L","L/h","h","mg/L"]`、`rows` 為同序數值列。宿主先核實封存檔雜湊、模型、參數、時點與分母，再固定重播檔摘要。逐列代回 Pharmacy，工程絕對容差 0.00006 mg/L，含四位小數捨入與本例 FP32 裕度。其他範圍或精度另訂誤差預算。

即時對照的宿主先驗證各端原生輸入、輸出與版本，再匯出獨立的合成 JSON。將 `PHARMACY_BOLUS_LIVE` 指向該檔，`PHARMACY_BOLUS_LIVE_SHA256` 取自已複核的交班清單，避免在驗收時直接信任待測檔自己產生的摘要。

| 欄位 | 固定對照規格 |
|---|---|
| `scope`、`model_sha256` | synthetic、上述單室模型摘要 |
| `commits` | 推導、定理、模擬三個來源的完整提交識別碼，依序保存 |
| `units` | `["mg","L","L/h","h","mg/L"]` |
| `mass`、`volume`、`times` | 100、20、`[0,1,4,8]` |
| `records` | 依清除率 2、4 排列。每筆含 `clearance`、四個 `values`、`request_sha256`、`result_sha256`。同目錄依序保存 `0.request.json`、`0.reply.json`、`1.request.json`、`1.reply.json` |

本機暫存選測啟用全部選用資料後，11 項通過。測例核對已核准的摘要、四份原始檔及數值。原生資料如何對應到欄位由宿主負責，不能僅以雜湊格式判定內容可信。

若研究產生可重用的數學命題，在 Lean 庫依[查重規則](https://github.com/u9401066/nsforge-lean4-bridge/blob/8eaf908232663b8a7d01dd7ce7dabf8fe056c7e1/docs/reuse-review.md)先查清冊、Mathlib 與現有宣告。能直接引用就只補映射。若確有缺口，建議另開 `research/ddi-fm-bounds`，重用上述定義，列出假設、結論、反例及剩餘義務。由該庫驗證模組、共同 import 及公理，再由宿主審核新 commit、Lean 與 Mathlib 版本、來源雜湊及清冊。未完成前保留舊鎖與 pending 狀態，不把私有輸出送進公開證明庫。
