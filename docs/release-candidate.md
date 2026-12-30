# 1.0.0 本機發行包與發布判準

凍結範圍是 Agent 的藥品證據檢索。輸入是可核對的藥證、健保碼、名稱或明示條件，輸出保留來源、版本、候選、缺口、衝突及停查原因。原醫囑操作已移出。臨床替代、個別治療建議、院內病歷存取及從散裝藥照片確認身分均不在發布承諾內。

RC1 的未見品對照曾把另一張藥證列為唯一候選。RC2 保留原始判讀與 STOP，新增 catalog.similarity_only、imprint_supplied 及明確警告，要求 Agent 不得將候選刻印當成輸入證據。升版時應一併更新 Plugin。

<a id="ga-checks"></a>

## 2026-12-30 本機發行包驗收

建置來源為提交 [708790b](https://github.com/u9401066/pharmacy-mcp/commit/708790bdbbae292c4c93054d10b82b1c3fbf7987)。[五個檔案的 SHA-256](architecture/audits/release-1.0.0/SHA256SUMS.txt)及[環境與宿主收據](architecture/audits/release-1.0.0/acceptance.json)供核對。已完成本機發行準備，未建立公開標籤、上架或簽章。

| 檢查 | 結果 |
|---|---|
| 套件建置 | 本機 pre-commit 發布階段 134 項選測通過，完成內容、大小、必要來源、證據指紋及文件嚴格建置 |
| 發行檔 | 主程式 wheel 325,522 bytes，sdist 990,610 bytes。證據 wheel 308,991 bytes，sdist 311,196 bytes。Plugin ZIP 另計。只安裝與驗收同一組校驗值的檔案 |
| 乾淨安裝 | Linux x86_64，CPython 3.11.18、3.12.14、3.13.5，含 Pillow 13.0.0。各環境鎖定依賴後離線安裝兩個 wheel，41 個套件相依性通過。141 份資料可讀，沒有舊腎功能表 |
| 回退 | 每個版本以兩個隔離環境切換 RC2、1.0.0、RC2、1.0.0。各次重啟 stdio 並搭配相符的程式、證據及 Plugin。兩代使用相同 r12 圖庫。每次六個查詢，合計 72 次。回退與起點的檢查摘要相同，重新啟用與第一次升級相同 |
| 宿主 | [四宿主及反例](agent-evaluation.md#ga-hosts)只涵蓋實際 CLI、Plugin 的 stdio 設定與受控本機模型。未驗證各廠牌預設雲端模型、原生商店安裝或無防護的自由回答 |

### 重播安裝與回退

先以可信方式核對兩批發行包與上方雜湊。RC2 的驗收限原有合法本機環境。不要從外部下載未核實的舊包。以下在版本庫根目錄執行，依序將 RUN 和 DIST 切到各自的隔離環境及對應發行目錄。GRAPH 是已驗證的本機 r12 絕對路徑，保留符號連結以使用同目錄的圖片索引。

```bash
set -e
(cd "$DIST" && sha256sum -c SHA256SUMS)
UV_PROJECT_ENVIRONMENT="$RUN" uv sync --offline --locked --no-install-project --no-install-package pharmacy-mcp-evidence --extra images --python "$PYTHON"
uv pip install --python "$RUN/bin/python" --no-index --no-deps "$DIST"/*.whl
uv pip check --python "$RUN/bin/python"
"$RUN/bin/python" -I scripts/release_smoke.py "$DIST"/*.zip "$GRAPH"
```

每個環境只安裝一次，回退及再啟用只重跑最後一行。檢查缺少路徑時拒查、研究缺證保留四個來源、名稱歧義、全形藥證、錯字及外觀停止。裝置、宿主或舊證據授權不同時不得沿用這份收據。

### 發布判定

- 可交付給已核實權利的研究環境。正式版號限查詢契約穩定性。圖片仍僅供候選核對。自動交接需獨立整合 permit_handoff，保留原始來源與警告，禁止將權限交給自由生成文字。
- 公開發布時以明列的五檔為準。核實公開渠道適用[來源限制](#rights)及撤回窗口，避免將資料當作隨程式授權。Git 匯出排除規則不會清除歷史或限制 git clone。不得以 RC2 或未驗證的自動壓縮檔取代當批發行檔。
- 先在目標環境驗證套件、權利及回退，再依維護者授權決定實際上架與標籤。若修改套件來源、設定或發布內容，需要重新建立校驗清單及重播相應驗收。

## 三份交付物

| 項目 | 本機版號 | 使用方式 |
|---|---|---|
| pharmacy-mcp | 1.0.0 | Python 3.11 以上。MCP、CLI 和 Python 共用查詢規則 |
| pharmacy-mcp-evidence | 2026.12.30.1 | 與主程式一起安裝，保留版本與來源。程式更新不代表藥品資料已更新 |
| pharmacy-plugin | 1.0.0 | 解壓縮後的 plugins/pharmacy 目錄含 Codex、Claude Code manifest、技能與 stdio 設定。宿主 PATH 需能找到同批 pharmacy-mcp |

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

## RC2 歷史驗收

2026-12-30 在 Linux 的暫存版本（提交 102d7b5）以本機 pre-commit 選測 183 項通過，完成套件內容與大小檢查、142 個證據成員讀取及文件嚴格建置。對照[本批五檔的 SHA256SUMS](architecture/audits/tw-images-20261230/RC2-SHA256SUMS.txt)全部相符，Plugin 設定與版本庫一致。使用 Python 3.12.14、新的離線環境與鎖定依賴安裝兩個 wheel，檢查套件相依性。以下案例回傳 partial、四個來源，接受保留限制的回應。

```bash
pharmacy-query simvastatin --source ddi-evidence --context-json '{"partner":"boceprevir"}' --format json_compact
```

[圖片查詢實測](appearance.md#large-results)透過已安裝的 RC2 與 Plugin 設定啟動 stdio。圖庫更新與執行結果另外封存，安裝 wheel 不會取得這批圖片。維護者需要保存或重建獲授權的本機索引，先驗證快照與指紋再啟用。

### 從 RC2 到正式版的檢查清單

1. 固定候選提交與依賴。另補 Python 3.11、3.13 等欲支援環境的乾淨安裝與回退紀錄。RC2 首次 3.11 離線快取缺少相容的 Pillow，尚無該環境通過證據。
2. 以 Codex 為對照，在 Cline、OpenCode、OpenClaw 等欲列名的實際宿主，以相同問題記錄工具選擇、來源、用量、棄答及誤判。錯誤單一候選和跨含量共圖都必須停查，任何宿主自行選藥均須先修正或撤下該支援聲明。
3. 逐一列出可散布檔、資料版號與缺口，提供本機更新及回退測試紀錄。核心版可獨立發行。圖片仍屬選用候選檢索，待授權實拍驗證後再評估提升承諾。
4. 通過上述條件並取得發布授權後，核對程式與 Plugin 的正式版號，保留證據的獨立版號。依相同流程重新建置、校驗、離線安裝與重播。從該次提交建立標籤，發布對應發行檔、校驗清單、變更與已知限制。已發布的檔案不可原地抽換。若發現來源或停查錯誤，停止推廣該版，說明受影響的版本範圍與回退方式，以新版本修正。

## 核心功能凍結

1.0 以 102d7b5 的 Agent 三工具和 QueryResponse 1.0 七欄為基線。[契約](https://github.com/u9401066/pharmacy-mcp/blob/main/agent-contract.json)記錄輸入與輸出結構的 SHA-256。以工具名為鍵、輸入及輸出 schema 陣列為值，使用 Python json.dumps 排序物件鍵、預設 ASCII 跳脫、逗號與冒號間不加空白。以 uv.lock 的 SDK 驗證。新增查詢意圖、改變必填欄位或放寬停止條件都要另行審議。資料修正與相容的安全修補仍可進行。

<a id="rights"></a>

## 1.0.0 散布範圍與來源日期

程式採 Apache-2.0。證據包 2026.12.30.1 為研究用途的獨立版本。這次只調整散布範圍，沒有重新抓取全國藥品資料。限制同樣適用於離線轉交。不得將整套發行檔當作可自由商業散布的資料集。

| 來源 | 實際隨包內容 | 散布與停止條件 |
|---|---|---|
| 衛生福利部食品藥物管理署（2026）[藥品詳細處方成分資料集](https://data.gov.tw/dataset/9121)、[全部藥品許可證資料集](https://data.gov.tw/dataset/9122) | 對照、來源列、識別碼與結構化觀測 | 此開放資料依[政府資料開放授權條款第 1 版](https://data.gov.tw/license)釋出。保留機關、年份、資料集與各筆版本。專案自行負責衍生判讀。第三人權利另計 |
| TFDA r12、NHI r2 | 不附查詢資料庫 | [選檔日期](architecture/audits/tw-20261215-selection.json)為 12 月 14 至 15 日 UTC。[TFDA XML 宣告更新](architecture/audits/tw-20261215-source-dates.json)介於 11 月 17 日及 12 月 11 日。查現行供應或給付須另核時效 |
| ATC/DDD Index © WHO Collaborating Centre for Drug Statistics Methodology, Oslo, Norway | 37 筆選定分類參照，含代碼、定位與版本 | [官方條款](https://atcddd.fhi.no/copyright_disclaimer/)要求署名，禁止商業目的複製及散布、禁止修改該中心資料。未取得另外授權前不得商業散布含此內容的組合包 |
| 藥品仿單、FDA 角色表、研究與文獻 | 結構化觀測、版本與引用。例如 DDI 基線取於 12 月 13 日，後續研究與觀測各自保留日期 | 不附原始仿單、文獻摘要全文、原表影像或 PMC 全文。不授予重製原文權利。缺證、衝突與待專業覆核仍保留 |
| 第三方藥圖、向量、私有日誌、宿主及模型 | 無 | 不得從開放資料入口推定圖片授權。實驗環境與資料另行取得 |
| 舊腎功能劑量表 | 由 142 個證據成員中排除一份，保留其餘 141 份 | 來源標示商業指南，缺少再散布許可。完整工具組 get_renal_adjustment 預設回報 renal_reference_unavailable 與 STOP。Python 的 RenalDosingKnowledge 只讀明示的合法本機檔，缺規則拋出 LookupError |

本次不修改既有 Git 歷史或凍結研究。歷史 checkout、候選包及舊下載連結不適用新版散布判定。若要外部散布，僅審核當批五檔，勿以整庫或舊包代替。回退 RC2 限本機驗收，不可將其舊劑量表重新上線。驗收提交後加入 .gitattributes 排除舊表，發布前需在實際渠道核實該規則已生效。權利疑義請在 [issue tracker](https://github.com/u9401066/pharmacy-mcp/issues) 提供公開來源定位、版本和需移除的項目，勿附病例或受限原件。
