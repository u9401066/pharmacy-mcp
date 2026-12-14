# 抗生素藥物識別交接

## 責任與資料邊界

下游知識庫維護臨床主張、文獻及發布狀態。搜尋排序只決定閱讀順序。Pharmacy 核對台灣的產品識別、成分及給付資料。院內採購、院內碼、歷史標註、病人處置及治療選擇都在本流程之外。院網資料只供發現公開來源。

下游既有文件列出的舊工具名不適用於現行介面。以 `query_pharmacy` 的明確來源查詢。用三個步驟保留不同層次的證據。

1. 用 `get_drug_details` 查核下游唯一 ID 與學名。決策交接只取 `get_decision_bundle` 的 `decision_status`、`selected_drug_id`、`selected_drug`。必須為 ready，且同版目錄含有相符的 active ID 與完整學名。禁止從排名、品牌或歷史 ID 推斷。宿主須核實來源和版本，工具不驗證身分或臨床判斷。
2. 用主 ATC 取得藥證候選，再核對 TFDA 43 的十碼成分碼及完整原名。保留鹽類、劑型、含量、單位、每劑基準及所有原始列。含未知成分、缺量、重複列、超過四成分、不同基準、只有次 ATC 或列截斷時停止。不同鹽類的歸組限檢索使用。前驅藥不從母藥名稱自動展開。
3. 另有可靠的十碼健保品項時，用 `tw-nhi` 的 `nhi_exact=true` 和 `expected_atc`。當期無唯一紀錄、ATC 缺值或衝突時不回傳產品。相同 ATC 仍無法確認規格、途徑、病人給付資格或供貨狀態。禁止回退到模糊搜尋或拿排名第一筆填值。

## 重播

r10 已用相同目錄與健保 r2 實測。[83 筆目錄的稽核摘要](architecture/audits/tw-20261214-antibiotics-r10.json)與[9 組每瓶規格](architecture/audits/tw-vials-r10.json)和前次比較，只有圖譜指紋異動。82 筆啟用項目中 41 筆有成分候選，另 22 筆 ATC 不全、14 筆名稱未收錄、5 筆全停。第十三版 tw-profile 的 60 張逐證複方例外不適用於此交接。重跑下列命令時使用 r10.db 與新輸出路徑，只保留 audit 的 summary。

### 另查每瓶規格

當下游另有可信的每瓶活性成分標示時，傳入 `vial_mg`，鍵須與 `expected_ingredients` 的小寫學名全集相同，值為各自的正整數毫克。不得使用鹽重、總量、濃度或病人劑量推算。下例均為標示核對，最後一筆故意錯配。

```jsonl
{"query":"J01DD04","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["ceftriaxone"],"vial_mg":{"ceftriaxone":1000}}}
{"query":"J01CR05","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["piperacillin","tazobactam"],"vial_mg":{"piperacillin":2000,"tazobactam":250}}}
{"query":"J01CR05","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["piperacillin","tazobactam"],"vial_mg":{"piperacillin":2000,"tazobactam":500}}}
```

[九組重播](architecture/audits/tw-vials-r9.json)中這三筆分別吻合 4/20、8/16、0/16 張。以衛署藥製字第045704號為例，只有第二筆的成分和規格都符合，`vial_check.status=label_strength_match` 指向 TFDA 43 第 20056、20057 列及原件 1.1。整證的 `composition_check.status=stop` 仍有效。保留 partial，不合併其他列，不由標示推論供應、給付或治療。沒有規格證據時不得用整證候選替補。不要由名稱或 ATC 補造缺失的含量。

- 逐一閱讀仿單第 1.1 節後，按明載的各成分效價及每瓶分組指定 TFDA 43 列號。核實 39、41、43 版本、唯一主 ATC 和仿單連結、全部列指紋、碼名、單位與含量，包含未選規格。僅做 GM、MG 的十進位換算。任一規格不符時停止。換頁須沿用完整條件。
- 共 36 張藥證，15 件有本批可讀原件，12 件共 34 個規格建檔。衛署藥製字第034329號的鈉鹽效價描述須再確認，衛署藥輸字第024790號的鹽重列與效價規格未一一對應，衛署藥製字第039694號有外銷專用列。其餘 21 張先補成分列或仿單原件。這些缺口不影響 1,402 張固定群組的計數。
- 以[觀測表](architecture/audits/tw-20261214-labels-r9.json)及隨包 tw_vials.json 的指紋定位原件。將同版檔案命名為「完整藥證號.html」放入本機 verify 目錄。原件驗證涵蓋身分、章節和版本，分組語義需獨立覆核。原件與資料庫不隨套件發行。

```bash
uv run --locked python scripts/tw_vial_replay.py .cache/p7/verify .cache/tw/r9.db .cache/vials.json
```

### 成分與交互作用

[50 例重播](architecture/audits/tw-profile-cases-r8-v9.json)包含已核實的台灣單方機制。以藥證查詢 clarithromycin 的仿單第 10.1 節，並查既有 digoxin 研究。

```json
{"query":"衛署藥製字第044479號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥輸字第023181號","interactor":"digoxin"}}
```

兩份單方標示均涉及 50S 核糖體次單元。Linezolid 標示另述 70S 起始複合體形成受阻。僅在此層級比較，不能推定結合位點、抗菌範圍或治療效果一致。digoxin 的研究條件及未解差異見 ddi 各筆 result.open_questions。另以 030058、057842、037004、046634 核對 erythromycin、azithromycin、ciprofloxacin 及 levofloxacin。這些機轉觀測沒有補出新的交互作用終點。


每行為一次獨立請求。最後一筆為合成碼。

```jsonl
{"query":"J01CA04","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["amoxicillin"]}}
{"query":"J01CR02","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["amoxicillin","clavulanate"]}}
{"query":"A000000001","sources":["tw-nhi"],"context":{"nhi_exact":true,"expected_atc":"J01CR02"}}
```

保留 `partial`，用相同條件加入 `context.cursor` 逐頁檢查。r8 上衛署藥製字第042660號在第一項為 stop，在第二項為 ingredient_candidate。第一項 70 張有 18 張成分候選，第二項 33 張有 10 張。J01DD04 的 20 張及 J01CR05 的 16 張均停止。沒有任何結果自動成為可替代產品。成分檢查只接受與隨包字典相同的 TFDA 43 指紋。字典以 105 組指定碼名歸到 50 個檢索詞，與藥理機制的 1,402 張固定分母分別計算。

## 本機交接與稽核

在授權工作區使用有 PyYAML 的環境。輸入目錄是可信版本的下游藥品 YAML，省略 _index.yaml。只讀取目錄做對照，無需啟動搜尋服務。不要傳整份決策、處方或病歷。新檔 `.cache/minimal.json` 只放上述三個欄位。交接輸出中的 lookup 才交給工具。不要把下游庫、工作清單或院內資料發布至套件。

```bash
catalog=../mcp-medicine-recommendation/data/drugs/antibiotics
uv run --locked --extra dev python scripts/tw_antibiotic_handoff.py "$catalog" .cache/handoff.json handoff .cache/minimal.json
uv run --locked --extra dev python scripts/tw_antibiotic_handoff.py "$catalog" .cache/abx.json audit .cache/tw/r8.db .cache/nhi/r2.db
```

[固定版本稽核摘要](architecture/audits/tw-20261214-antibiotics.json)綁定目錄內容、TFDA 與健保雜湊。83 筆含 1 筆非啟用，82 筆中 41 筆有候選、5 筆全停、22 筆缺有效格式 ATC、14 筆名稱未收錄。共 414 個藥物與藥證配對通過成分初篩，504 個配對停止。此統計不衡量療效或臨床正確性。

啟用項目共有 69 個健保欄位，其中，31 欄為占位或格式不符，35 欄在此版資料沒有歷史列，另 3 欄需查 ATC 衝突。此處以欄位為分母，同一藥物可有多欄。稽核檢視所有歷史列，當期查詢另依日期判斷。查無列不代表無給付。衝突先隔離，核對完整藥證、成分、規格、日期與來源版本後由持有該目錄的一方處理。
