# 1.0.0rc2 發布候選與正式版判準

候選範圍是 Agent 的藥品證據檢索。輸入是可核對的藥證、健保碼、名稱或明示條件，輸出保留來源、版本、候選、缺口、衝突及停查原因。原醫囑操作已移出。臨床替代、個別治療建議、院內病歷存取及從散裝藥照片確認身分均不在發布承諾內。

RC1 的未見品對照曾把另一張藥證列為唯一候選。RC2 保留原始判讀與 STOP，新增 catalog.similarity_only、imprint_supplied 及明確警告，要求 Agent 不得將候選刻印當成輸入證據。升版時應一併更新 Plugin。

## 三份交付物

| 項目 | 本機版號 | 使用方式 |
|---|---|---|
| pharmacy-mcp | 1.0.0rc2 | Python 3.11 以上。MCP、CLI 和 Python 共用查詢規則 |
| pharmacy-mcp-evidence | 2026.12.15.9 | 與主程式一起安裝，保留版本與來源。程式更新不代表藥品資料已更新 |
| pharmacy-plugin | 1.0.0-rc.2 | 解壓縮後的 plugins/pharmacy 目錄含 Codex、Claude Code manifest、技能與 stdio 設定。宿主 PATH 需能找到同批 pharmacy-mcp |

兩個 Python 專案各提供 wheel 和 sdist，另有 Plugin ZIP，五檔共用 SHA256SUMS。Plugin 採明列檔案清單。台灣 TFDA 與 NHI 快照、圖片、特徵、日誌、臨床資料和部署憑證均不隨包提供。圖片維護腳本、完整稽核與開發測例需從對應 Git 版本重播。發行包的 Apache-2.0 授權不涵蓋連結的第三方圖片。

<a id="evidence"></a>

## 安裝與切換

1. 在全新環境用可信管道核對版本與雜湊來源。SHA256SUMS 只能檢測內容變更。從 Git 使用 `uv sync --locked --extra images`。若採本機離線交付，先備妥鎖檔內的第三方相依套件，圖片入口需 Pillow。不要從公共索引補裝同名證據套件。
2. 在獨立的發行目錄核對五個檔案。以下使用已啟動、備妥依賴的新虛擬環境。執行資料來源例時只使用公開藥名，不需病歷或金鑰。

```bash
set -e
sha256sum -c SHA256SUMS
uv pip install --no-index --no-deps --python "$VIRTUAL_ENV/bin/python" ./*.whl
uv pip check --python "$VIRTUAL_ENV/bin/python"
pharmacy-query simvastatin --source ddi-evidence --context-json '{"partner":"boceprevir"}' --format json_compact
```

3. 這個研究例預期 partial，須保留缺少配對量測端點的說明。解壓縮同批 Plugin，按[宿主設定](agent-plugin.md)啟動。預設 Agent 只列三個工具。不要因為直接啟動的完整工具面不同而擴大宿主權限。
4. 在獨立路徑重建[台灣資料](agent-plugin.md#tw-profile)與[本機圖庫](appearance.md)。保留快照、索引指紋、收錄日及使用權利。先用一個隔離的 Agent 驗證，再讓各 Agent 讀取同一份唯讀快照。查無來源、快照錯誤、索引缺失或證據衝突要停查。不要捨棄輸入條件改查其他來源。
5. 保留舊環境及快照路徑。若工具契約、安裝或來源核對失敗，停用新版本，切回前一整組程式、證據、Plugin 和索引，重啟宿主，重播同一批案例並記下原因。權利撤回的資料另行隔離，回退不得重新啟用。

## 發布決策

- **核心查詢**。正式版前須在乾淨環境核對兩個套件可一起安裝、工具探索與輸出契約穩定。保留已知正例、缺證、錯字、多重候選、直屬官網共圖及未見品反例。錯誤單一候選也要 STOP。若發生自動選藥、身分外洩、來源失配或忽略停查，禁止升版。
- **宿主**。使用同一份案例在 Codex 及實際要宣稱支援的每個宿主完成安裝、工具選擇、引用與停止行為的紀錄。MCP SDK 的成功不代表宿主模型採用了結果。未完成者只列為待驗。
- **證據與時效**。版本說明分列 TFDA、NHI、仿單與研究觀測日及缺證，不以發布時間替代。若主張臨床效能或藥學建議，另須獨立專業審查。外觀維持選用研究功能，先完成[自攝先導與跨裝置驗證](capture-study.md)才考慮影像辨識主張。正式核心可不附外觀圖庫。
- **交付與回退**。需核對第三方來源授權、撤回聯絡方式、安裝與回退紀錄。確認版本、變更清單、提交雜湊與發行檔一一對應，評估 API 相容性後另建正式版。RC 不得改檔名充當正式版。未經發布授權不建立正式標籤、上傳套件或發布資料集。

維護者依 AGENTS.md 暫存發布中繼資料和相關變更，使用 `git hook run pre-commit -- --release`。預設輸出至 .cache 的新目錄，亦可用 PHARMACY_RELEASE_ROOT 指定可信的私人暫存目錄。只從 Git 暫存內容建置，檢查程式與證據版本、必要來源、禁入檔案和大小上限，再產出 Plugin、校驗清單與文件站。此流程不觸發遠端發布。
