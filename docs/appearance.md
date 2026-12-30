# 台灣藥品外觀查詢與社群圖庫

**外觀只提供核對線索。** 只剩散裝藥錠或照片時，不應據以服用、配藥或自行更換藥品。查原包裝、完整藥證、規格及劑型，無法確認時請藥師查證。勿將圖像結果轉成 TW Core Medication。

## 直接查刻印

已有 [TFDA 圖索引](agent-plugin.md)即可查詢。下例在 repo 根目錄執行，替換為自己的本機快照路徑。

```bash
export PHARMACY_MCP_TW_GRAPH_PATH=.cache/tw/r12.db
uv run --locked pharmacy-query appearance --intent appearance --context-json '{"imprint":"C75","reverse":"A100","shape":"橢圓形","color":"粉"}'
```

Agent 使用同一組輸入，query 和 intent 都是 `appearance`。刻印可在任一面，兩個刻印須在同列的不同面，順序可交換。保留空格、大小寫及易混字，不做 OCR 猜測。可選形狀、顏色，單憑這兩項拒查。每次只讀本機 tw-graph，依 TFDA 42 列號回溯外觀、依 37 列號核對列名與品名。來源連結限官方網域，不由 MCP 開圖。

正常回應為 partial 和 STOP。預設顯示三筆，最多十筆，match_count 和 truncated 以全部符合列計算。ambiguous 要繼續消歧，candidate_only 也需查包裝。no_match 僅代表在本批可查資料中沒有找到，conflicting_observations 表示圖片候選與指定欄位不合。圖庫缺失、指紋矛盾、快照不合時停止，不得偷偷移除條件重查。所有結果均不傳回確定藥證。

## 在本機直接查照片

安裝 images 選項並設定已驗證的 PHARMACY_MCP_TW_GRAPH_PATH 和對應私有圖庫後，讓受信任的本機程式讀取獲准處理、不含個資的一張 PNG 或 JPEG。PHOTO 指向本機原件。若另有親眼核對的刻印才加 --context-json，不能從照片推測填入。

```bash
pharmacy-query appearance --intent appearance --photo-stdin --limit 3 --format json_compact < "$PHOTO"
```

此入口只接受 appearance 查詢，禁止顯式指定其他來源或另傳 photo。圖檔受一般解碼上限約束，失敗時停查。不要因為錯誤而移除條件重送。直接使用 MCP 時，由可信宿主在本機計算 context.photo，不把路徑、URL、原件、base64 或特徵貼到對話中。檢查 action、match_count、truncated、警告及來源。完全同圖、唯一候選仍須核對原包裝。

## 本機照片與物件儲存

1. **照片原件**以 SHA-256 命名，保留原始位元組。每個 graph 旁的 `<graph>.photos/sha256/<digest>` 是私有物件目錄，可在部署端依相同鍵放入私有 S3 相容儲存，開啟版本控制和限制讀取。跨機同步後核對雜湊。此版本不建立 bucket、不接收雲端憑證、不自動同步或公開。服務只需唯讀圖索引和 catalog.sqlite。建庫與查詢分開。
2. **SQLite** 保存來源、日期、拍攝面、權利狀態、快照及向量。查詢時同時保留同檔與近似命中。固定將 JPEG 或 PNG 依 EXIF 方向、白底、BOX 縮成 8×8 RGB 共 192 個八位元值，只在記憶體計算特徵。原圖不改寫。rgb8-v1 逐筆求絕對差總和，暫取 ≤768，平均每通道 ≤4。這是未校準的近似構圖篩選，不能推算機率。不同雜湊且向量相同也僅為 similar_frame。未校正拍攝角度、光線、比例、背景、正反面或遮擋，低對比圖拒收。
3. **外部向量服務**暫不啟用。現有 vector gateway 是文字搜尋介面。圖庫變大後，以授權照片分批比較精確掃描和近鄰索引，按藥證、拍攝批次及裝置切分，避免同圖重複，另測未知品、外觀近似品、同名不同劑量與錯誤刻印。保留漏掉正解、誤入候選、拒查率、首 K 候選涵蓋及延遲。外部召回仍須回本機核對來源、刻印、版本及衝突。

### 重建第一期試收錄

2026-12-18 依衛福部食品藥物管理署[藥品外觀資料集 9120](https://data.gov.tw/dataset/9120)及[政府資料開放授權條款第 1 版](https://data.gov.tw/license)標明資料來源。r12 的 42 匯出 SHA-256 為 `92ab2c131665b0e6ca98ebf9adb3abb7c3d4e9f15fb6d1aeefbfbb7c97e240c5`。共 6,478 筆，6,408 筆可接當期列名，另 70 筆未接。6,404 筆有圖連結。含多值分隔的 1,692 筆列名資料整列保留在原快照、暫停反查，不建立跨欄組合。可反查 4,716 筆，其中 4,712 筆有圖連結。**本機試收錄 4/4,712**，連結是否持續可用及整體圖像授權仍未知。

[公開清單](architecture/audits/tw-appearance-20261218.json)僅含四筆官方連結、日期、原檔雜湊、來源及對應藥證，沒有照片或特徵。資料集條款不自動延伸到所有連結原件，即使沒有改圖、標註來源也需核實影像再散布權利。本批一律 unverified，不可由分享工具匯出。觀測日不是藥品生效日。

由維護者在有權使用的環境取得清單所列原檔，放在私有 inbox，以清單的 SHA-256 命名，無副檔名。若網站換檔，保留兩次觀測，重新查核來源並建立另一批。不要覆寫舊清單或用轉檔方式湊雜湊。每批用新的圖索引路徑建庫，成功後再切換服務。舊庫保留以供回滾，撤回授權的物件要另行隔離並停止供應。

```bash
graph=.cache/tw/r12.db
batch=docs/architecture/audits/tw-appearance-20261218.json
uv run --locked --extra images python scripts/tw_photos.py build "$graph" "$batch" .cache/inbox
uv run --locked --extra images python scripts/tw_photos.py signature .cache/inbox/10d951e27b2c426c442b64c51ff0ad86389b19e3d267bc1bf9c6698bdead3f58
```

trusted host 將 signature 的 JSON 物件直接作為 context，可再加 imprint 等欄位。只在受控本機傳遞，勿寫入對話、命令列歷史或日誌。圖片雜湊和向量仍可能識別來源。不得送出病人資料、影像路徑、URL 或 base64。解碼上限 20,000,000 bytes、1,600 萬像素、短邊至少 32 像素、單張靜態影像。拒絕超限或無法解碼的檔案。網路檔案應在隔離環境處理。

<a id="community-originals"></a>

## 自攝與回饋社群

[自攝收錄及跨裝置試驗](capture-study.md)提供 JSON Schema、52 張照片的先導位置表及本機驗證命令。

優先拍攝已核對原包裝和許可證的單一品項，固定背景、色卡、比例尺和光源，正反面分開拍，避免病人、處方、個資、定位與反光。保留原件，分開管理包裝佐證。若需後製去識別，應改以無敏感資訊的重新拍攝原件提交。此版本只接受能綁定單一 TFDA 42 列及同一列名藥證的圖片。其他來源另放待核對清單。

自攝沿用上述批次格式。source 填 original，locator 填英數、底線或短橫線組成的拍攝代號，view 填 front、back 或 both。記錄作者署名、觀測日期及雜湊。license 預設應選 private。確認圖片、商標及包裝權利後，作者可明示 CC0-1.0 或 CC-BY-4.0。逐張以 build 輸出的 record_sha256 綁定該批次的完整來源與授權。審閱者另建本機核可清單，文件不含照片。

```json
[{"record_sha256":"替換為該筆64位雜湊","reviewer":"審閱代號","rights_and_privacy_checked":true,"package_checked":true}]
```

```bash
uv run --locked --extra images python scripts/tw_photos.py share "$graph" .cache/approvals.json .cache/release
```

只產生本機待發布資料夾，含已核可自攝原檔及 manifest。第三方圖、私有授權、同雜湊存在受限宣告、未核可項、檔案變更或可辨識的非白名單中繼資料均阻擋該批。核可檔是維護者聲明，沒有數位簽章或自動查核權利的功能。中繼資料檢查也無法檢查像素中的個資。人工核對待發布目錄、逐圖授權與署名、下架聯絡管道和資料卡後，再決定公開範圍。不得將整座私有圖庫同步到公開站台。

<a id="replay"></a>

## 相同外觀如何影響查詢

[2026-12-18 逐例結果](architecture/audits/tw-appearance-replay-20261218.json)固定前述 r12、四圖批次與另留的一張官方圖。查詢前已由來源表選定對照列，這是公開工程回歸，沒有臨床判讀或獨立盲評。

TFDA 42 第 6065 列「宜栓清」及第 1356 列「可諾通」兩者標註均為 PL T20，橘色、圓形、直線刻痕、外觀尺寸欄為 9。前者在四張圖庫內，後者在庫外。若查前者原圖，初版只找到 6065。現行查詢對每筆圖片候選，從全部單值列檢查兩面刻印、形狀、顏色、刻痕和尺寸欄。刻印順序可交換，空白只等於空白。即使視覺欄位完全相同，仍無法確認兩筆原件外觀真的一致或可替代。

| 核對方式 | 本輪結果 |
|---|---|
| 單值外觀分組 | 4,716 筆共 3,610 組，有 308 組包含多筆，共 1,414 筆。部分欄位為空，重複比率不能當錯藥率 |
| 刻印 CCP | 51 筆，預設只顯示三筆，保留完整筆數和歧義 |
| 四張建庫原圖 | 4/4 找回原圖雜湊。6065 額外保留 1356，回 ambiguous。僅驗證同檔回查 |
| 四圖各配另外三個品項的刻印 | 12/12 回 conflicting_observations，不降級猜測 |
| 庫外原圖 1356 | 單查圖回 no_match。與 6065 的差值 5,226，高於 768。最近的是其他品項第 25 列，差值 3,295。強迫回最相近一筆會誤導 |
| MCP SDK stdio | 查 PL T20、查 6065 原圖、查同圖加 C75，分別回兩筆、兩筆、零筆。三次均 STOP |

`basis=photo` 表示圖檔雜湊或色彩特徵命中，`same_listed_appearance` 僅表示來源外觀欄位相同，`markings` 表示刻印查詢。additional_lookalikes 包含未顯示的外觀相同列。已送入圖片但沒有符合者不會自動改查文字，需另行提供獨立觀察到的刻印。

```bash
# 核對公開來源列及文字案例
uv run --locked python scripts/tw_appearance_replay.py .cache/tw/r12.db
# 加入已建置的四張圖，另留 1356 在圖庫外
uv run --locked --extra images python scripts/tw_appearance_replay.py .cache/tw/r12.db --holdout .cache/appearance/1356.holdout
```

只有四圖時用 `--photos` 取代 `--holdout 路徑`。保留圖原檔定位及 SHA-256 在重播紀錄的 holdout，授權未核實，原圖不隨 repo 發布。第一期結果凍結於 46b9f84。後續重播會依當前版本更新對齊筆數與衝突組數，須另存結果。

<a id="conflicts"></a>

## 台灣外觀衝突公開資料集

2026-12-18 第二期仍以 r12 的 6,408 筆列名為分母。[清單與未解列號](architecture/audits/tw-visual-20261218/cohort.json)記錄 TFDA 37、42、43 來源網址、內容雜湊及索引時間。[逐組 JSONL](architecture/audits/tw-visual-20261218/conflicts.jsonl)可供社群重播。依[政府資料開放授權條款第 1 版](https://data.gov.tw/license)註明原始提供者為衛生福利部食品藥物管理署。整理內容為外觀、列名和成分代碼的關聯，未附圖像。分組不是官方判定的同品項、實物相似或醫療安全標籤。

| 固定口徑 | 第一期 | 第二期 |
|---|---:|---:|
| 可對齊列 | 4,716（73.6%） | 5,270（82.2%） |
| 有刻印可反查列 | 3,126（48.8%） | 3,567（55.7%） |
| 對齊且有官方圖連結 | 4,712 | 5,266 |
| 多值未解列 | 1,692 | 1,138 |
| 相同外觀欄位組數及所含列數 | 308 組，1,414 列 | 346 組，1,518 列 |

只允許顏色欄恰有兩個完全相同且非空的值，其他欄均為單值。如第 28 列 Patron 804 的「黃;;;黃」可用「黃」反查，仍附 color_as_listed。顏色不同、其他欄含分隔符或缺欄均不展開。第二期 excluded_with_imprint 只計未對齊列中出現第一個輸入刻印的列數，沒有推定另一面、色、形或圖檔關係。未解列按欄位分組，712 列僅顏色、237 列僅圖連結、92 列兩者均多值、97 列其他情況。

每列 JSON 的 key 為兩個排序後的刻印、形狀、顏色、刻痕、尺寸原字串。members 保留 TFDA 42 列號、藥證，以及 TFDA 37 和 43 的「列號、劑型」或「列號、成分代碼」。空白相同可能只是缺資料。346 組中 155 組有不同劑型，264 組有不同成分代碼集合，兩者可重疊。相同代碼集合沒有比較含量、劑型、釋放方式、適應症或批次。索引時間不代表核准、上市或生效日。

```json
{"query":"appearance","intent":"appearance","context":{"imprint":"C M","color":"粉","shape":"圓形"},"limit":1}
```

實測第 274 列的 TFDA 37 為腸溶膜衣錠，第 5040 列為錠劑。即使只顯示一筆，match_count 仍為 2，multiple_listed_forms 為 true，ingredient_codes 為 different，action 為 STOP。只比較完整的 TFDA 43 碼集合，另報 missing_code_sets。未比較、缺碼、未觀察到差異都不可推論兩者等效。仍需個別核對包裝與完整藥證。

```bash
uv run --locked python scripts/tw_appearance_cohort.py .cache/tw/r12.db .cache/new-cohort
```

輸出目錄須為新路徑。比較來源雜湊後，按藥證與原始欄位複核跨版差異，列號僅在同一快照內有效。第一期挑選條件獨立於新增 554 列，固定取雙面有刻印的 23 組及單面有刻印且劑型有別的 8 組。

<a id="visual-cases"></a>

## 兩種比對方式的試驗與採用決定

**保留現行色彩比對和外觀欄位核對。** SqueezeNet 在本次門檻下找回較多同組紀錄，也常帶入不同組的品項，未啟用於 Agent 查詢。兩種方法遇到單一候選都需要停止核實，不能用來判定散裝藥錠的身分。

### 實際取得的資料

2026-12-18 在相同 r12 快照，從前述 31 組選出 64 個 TFDA 42 公開連結，64 筆均取得原檔。第 1947 列為 5,376 × 4,032 像素，超過 1,600 萬像素，保留原檔雜湊和未收錄原因。沒有放寬限制或縮圖後混入。[收錄表](architecture/audits/tw-visual-20261218/batch.json)有 63 筆，按 SHA-256 及解碼後的像素分組均為 51 份，12 份各用在兩張藥證。[取得報告](architecture/audits/tw-visual-20261218/status.json)包含 1 筆排除。第一期四筆和本期無重疊，目前試收錄為 **67/5,266** 筆對齊且帶連結的列，約 1.27%。不是全台藥品照片完整度。

[Plugin stdio 重播](architecture/audits/tw-visual-20261218/stdio.json)在合併的 67 筆索引中逐一查回本期 63 筆。63/63 都保留來源列、歧義和 STOP，24 筆帶有多證共圖警示。相同原圖可能被多個商品使用，不能直接以雜湊當藥品主鍵。這只檢查工程行為。

### 取回外觀同組的其他藥證

[逐例紀錄](architecture/audits/tw-visual-20261218/visual-cases.json)使用本期 63 筆，逐筆移除查詢照片本身、同藥證、同 SHA-256、相同解碼像素的所有列，保留其他列。目標是取回**外觀欄位同組但不同藥證**的參照。每筆都會輪流作查詢，沒有訓練模型。扣除複本後有 39 筆仍有同組參照，24 筆沒有。不同組只代表 TFDA 欄位分組不同，無法據此證明實物或成分有別。這些列並非互相獨立的盲測樣本。

| 觀察 | RGB8 | SqueezeNet 1.1 |
|---|---:|---:|
| 不設門檻，第一筆屬同組 | 19/39 | 17/39 |
| 不設門檻，前三筆含同組 | 23/39 | 20/39 |
| 設門檻後只取回同組 | 10/39 | 8/39 |
| 同組和其他組混在一起 | 0/39 | 8/39 |
| 僅取回其他組 | 0/39 | 2/39 |
| 有同組但未取回任何列 | 29/39 | 21/39 |
| 無同組時正確不回傳 | 24/24 | 14/24 |

兩種門檻未經臨床校準，不能只比較命中數。RGB8 用絕對差總和 ≤768。另一組採 [ONNX Model Zoo 的 SqueezeNet 1.1](https://github.com/onnx/models/tree/main/validated/vision/classification/squeezenet)，僅作本機研究。統一 EXIF 方向和白底，整幅以雙線性縮至 224×224，ImageNet RGB 標準化，擷取 concat7，空間平均及 L2 正規化得到 512 維。取一減餘弦相似度，乘百萬後四捨五入至整數，≤50,000 才回傳。排序同分依列號。相同拍攝場景、版面與廠商仍可能共用，未測手機照片、不同角度、批次或獨立臨床判讀。

### 維護者重播

只在有取得及本機處理權限的環境執行。一般 Plugin 安裝不需要模型，也不會觸發下列網路呼叫。原件與指紋不得放進公開資料集。以下在 Linux 的 repo 根目錄執行。first.db 和 next.db 是同一個唯讀 r12 快照的兩個路徑，用於區隔兩版圖庫，目錄要是新的。正式環境切換前先核實檔案權限、快照與服務設定。

```bash
set -e
work=.cache/visual-replay
d=docs/architecture/audits/tw-visual-20261218
mkdir -m 700 "$work"
ln -s "$PWD/.cache/tw/r12.db" "$work/first.db"
ln -s "$PWD/.cache/tw/r12.db" "$work/next.db"
uv run --locked python scripts/tw_photo_fetch.py "$work/base" --base
uv run --locked python scripts/tw_photo_fetch.py "$work/rows"
uv run --locked --extra images python scripts/tw_photos.py build "$work/first.db" docs/architecture/audits/tw-appearance-20261218.json "$work/base"
uv run --locked --extra images python scripts/tw_photos.py build "$work/next.db" "$d/batch.json" "$work/rows" --row-files --index-only --base-graph "$work/first.db"
uv run --locked --extra images python scripts/tw_photo_stdio.py "$work/next.db" "$work/rows"
```

fetch 限固定官方 HTTPS 圖片和內容雜湊，逐檔下載。重跑會跳過雜湊已確認的完整檔案，中斷的單檔需重取。可用 `--row 829` 限定一列。遇重新導向、HTTP 拒絕、來源換檔或本機衝突即記錄並傳回非零狀態，不覆蓋舊檔。第 1947 列只核對檔案指紋，不在可用圖庫內。`--index-only` 限 TFDA 參照，保留本機向量及來源資料，不建立第二份圖檔。原件須另行保管，這種索引不能作為自攝分享或新批次的原件來源。

新觀測需另開目錄，先由 cohort 腳本建立對應該快照的清單。維護者依授權取得原件，依 TFDA 42 列號命名。以下範例對原快照產生新的觀測報告，日期請使用實際取得日。先檢查 status.json 的取得失敗、解碼失敗與尺寸限制，核對新增、撤下與變更後才更換本機索引。重新收錄不會自動替換凍結清單。

```bash
uv run --locked --extra images python scripts/tw_photo_intake.py "$work/next.db" "$d/cohort.json" "$work/rows" "$work/observed" --observed "$(date -u +%F)"
```

視覺模型試驗另需 Python 3.12、Pillow 13.0.0 和下列隔離依賴。權重由官方 Git LFS 取得，載入前比對指紋。不同硬體及數值庫可能造成邊界差異。

```bash
curl -fL --max-filesize 6000000 https://media.githubusercontent.com/media/onnx/models/main/validated/vision/classification/squeezenet/model/squeezenet1.1-7.onnx -o "$work/net.onnx"
uv run --locked --extra images --with numpy==2.5.5 --with onnx==1.23.2 --with onnxruntime==1.32.0 python scripts/tw_visual_cases.py "$work/rows" "$work/net.onnx" > "$work/cases.json"
cmp "$work/cases.json" "$d/visual-cases.json"
```

### 下架與撤回

收到撤回通知時，先依原檔雜湊找出所有共用列，停用該批對外存取與核可檔。從新清單移除受影響原件、圖片特徵和鏡像，重建唯讀索引後核對舊版不可再派送，記錄來源、日期、受影響版號與處理狀態。公開發布前應先指定接收撤回的聯絡管道。本期未啟用外部圖庫服務，也未發布圖像或特徵。

<a id="tablet-plan"></a>

## 台灣藥錠第三批與整列外觀線索

2026-12-18 沿用 r12。查詢只提供核實線索。TFDA 42 某一列列出多張照片或多種顏色時，列表次序沒有足夠證據指出每張照片的顏色、拍攝方向、是否同一顆藥或包裝版本。

| 同一批 6,408 列 | 第二批 | 第三批 |
|---|---:|---:|
| 原有單值或顏色重複 | 5,270 | 5,270 |
| 僅能按整列比對的額外線索 | 0 | 1,112 |
| 可納入候選的列 | 5,270 | 6,382 |
| 有刻印可反查 | 3,567 | 4,289 |
| 未解 | 1,138 | 26 |

[完整分母與未解列](architecture/audits/tw-tablet-20261218/plan.json)按來源欄位列出 1,112 筆。形狀、刻痕、尺寸、兩個標註分別須為單值或逐字重複。色彩可有多個值，輸入一種顏色時只核對來源列中是否出現。多個網址須全部符合官方格式。單獨列出的多值來源不會按欄位位置配對或做笛卡兒積。多個空欄仍視為未知。

```jsonl
{"intent":"appearance","query":"appearance","context":{"imprint":"YSP BTCp","color":"透明"}}
{"intent":"appearance","query":"appearance","context":{"imprint":"T P 602","color":"棕"}}
{"intent":"appearance","query":"appearance","context":{"imprint":"H2"}}
```

第 8 列回傳 association=row_only、color=null 和 listed_colors。第 50 列有兩個連結，source_link=null，另列 source_links 和總數，最多顯示三個。第 339 列的同一標註欄含 H1 和 H2，不能當作正反面。此時無其他符合列則回 unresolved_appearance，unresolved_tfda42 最多列三筆。excluded_with_imprint 計算出現任一輸入刻印的未解列，未查證其他條件。任何結果均須 STOP。

### 固定的兩類對照

[294 組配對與來源列](architecture/audits/tw-tablet-20261218/cases.jsonl)採用衛生福利部食品藥物管理署 [TFDA 37](https://data.gov.tw/dataset/9123)、[42](https://data.gov.tw/dataset/9120) 及 [43](https://data.gov.tw/dataset/9121)，依[政府資料開放授權條款第 1 版](https://data.gov.tw/license)標明來源。本檔含衍生分組、原始定位及連結。原圖權利未核實。

- 不同含量組須有同一成分代碼、申請商、劑型及去除單一 mg 表達後的中文名稱。僅接受 TFDA 43 一列且 MG 數值與品名完全一致的錠劑，不換算鹽型或比例。只在抽題時整理字寬與空格。每組每種含量取最前列，依數值取前兩種，保留 194 組，先前第 1947 列超限的整組另記。這是辨識錯誤的對照，不能推定其他規格的用藥方式。
- 同證雙圖組選出 100 筆有刻印、單一劑型且只有圖檔欄為雙值的錠劑。兩個網址不保證是兩份獨立影像，亦不保證同一實物或不同視角。檔案序號從零起算，只定位來源。

```bash
uv run --locked python scripts/tw_photo_plan.py .cache/tw/r12.db .cache/new-tablet-plan
```

輸出包含 plan.json、cases.jsonl 及本機 queue.jsonl。原 5,266 個單圖連結扣除已有的 67 筆，尚有 5,199 筆。若含整列證據則 6,378 列共有 6,878 個連結。起始佇列排除 67 筆及 1 筆已隔離的超限檔案，共 6,810 項。兩者分母不同。先處理上述 588 個對照連結，其餘按 TFDA 42 原始列號及連結順序處理。佇列代表待查項，不能當作圖片已下載的證據。

### 共用圖片與含量差異

在顯示上限生效前，先對所有候選逐一核對 TFDA 37、43。同一成分代碼的錠劑，只有在單一品名與劑型、單一配方列、正值 MG 和品名唯一的毫克標示一致時才參與比較。不同代碼、複方或缺值不推算。listed_mg_check 區分 different、incomplete、no_shared_code、no_difference_observed 和 not_compared。另報 unchecked_mg_records。沒有偵測到差異仍不能推定含量相同。

第 138 組達伯坦錠 4.5 毫克與 9 毫克，TFDA 42 第 4129、4130 列的網址不同，原件 SHA-256 卻相同。刻印、形狀及登記含量有差異。這只能確認參照不足以區分，無法據此判定哪一方有誤。當圖片命中共用原件，且登記外觀、劑型、成分代碼集合或上述毫克數相衝突，回傳 conflicting_observations、shared_reference_conflicts 及最多十個相關列號，清空候選並 STOP。補入任一方刻印不能解除共用原件的衝突。不同原件的相似圖若有含量差異則保留警告，即使 limit=1 也不解除 STOP。

維護者可用 tw_photo_rollout.py 依已核對的快照、佇列雜湊及網址分批處理，每次最多 600 個連結。預設只讀本機，檔名為「列號-從零起算的連結序號」。首次觀測與依 --pins 重播須分開存檔。借用既有 TFDA 索引時，限 --index-only 搭配 --base-graph 和先前獨立保存的 --base-fingerprint。可用 tw_photos.py fingerprint 核對。指紋包含來源目錄與圖像特徵，驗證索引一致性，無法替代原件或權利證明。來源撤回時須排除該筆再重建。

<a id="tablet-results"></a>

## 台灣錠劑圖片實測與缺口

2026-12-18 核對 588 個 TFDA 42 連結。[收錄清單](architecture/audits/tw-tablet-20261218/batch.json)列 564 筆、561 份不同檔案，橫跨 479 列。[未收錄清單](architecture/audits/tw-tablet-20261218/status.json)保留 18 筆超過 20,000,000 bytes、6 筆不符單幅及尺寸限制，附列號、網址及下一步。公開項目限來源、雜湊及查核結果。原圖授權均為 unverified，不派送原件或特徵向量。

| 同一 r12 口徑 | 收錄前 | 收錄後 |
|---|---:|---:|
| 舊版單圖連結 | 67 / 5,266 (1.27%) | 447 / 5,266 (8.49%) |
| 含多圖的全部可查連結 | 67 / 6,878 (0.97%) | 631 / 6,878 (9.17%) |
| 至少一張圖片已收錄的來源列 | 67 / 6,378 (1.05%) | 546 / 6,378 (8.56%) |

合併後本機索引含 616 份不同檔案。6,247 個連結仍未入庫，其中 6,222 個尚未處理，24 個為本批限制，另有原第 1947 列。多圖列只取得其一即可計入列涵蓋率。這些分母限 r12 已列且可用的 TFDA 42 外觀資料，不代表全台全部藥證。

[逐例距離與結果](architecture/audits/tw-tablet-20261218/pairs.json)沿用第二批的整圖前處理、RGB8 與 SqueezeNet 門檻，逐對量測兩張圖是否落入相似範圍。以下只在雙方均取得的配對計算，無資料者另列。

| 對照 | 計畫 | 不完整 | RGB8 門檻內 | SqueezeNet 門檻內 |
|---|---:|---:|---:|---:|
| 同證雙圖，排除相同像素（本次 0 組） | 100 | 15 | 3 / 85 (3.53%) | 3 / 85 (3.53%) |
| 同成分不同含量，含 1 組相同像素 | 194 | 7 | 38 / 187 (20.32%) | 64 / 187 (34.22%) |

同證組兩種方法均命中第 259、294 組，另各命中不同的一組。不同含量落入相似範圍是應揭露的風險。相似度無法可靠區分同證、不同含量、拍攝方式與版面。這是定向配對，沒有驗證使用者手機照片或全庫排名，不能推算臨床誤認率。維持本機 RGB8 僅作候選線索，SqueezeNet 僅做離線對照。

[八例 MCP stdio 重播](architecture/audits/tw-tablet-20261218/stdio.json)均為 partial、STOP。樂壓定 4、6 毫克兩個參照的 RGB8 差值總和 257。以第 240 列查詢共有 23 個候選，僅顯示一筆仍提示含量有異。達伯坦共圖三次查詢均未列候選。另有第 366、4010、5529 列跨三張藥證共用一份檔案，登記劑型與成分代碼集合不同，同樣停查。這些結果來自外掛實際工具呼叫，尚未測試不同宿主能否正確解讀或節省 token。

### 重播本批

以同一 r12 快照、上述第二批的 next.db 和 net.onnx 開始，在有權限的隔離目錄執行。先重建來源佇列，再按原件 SHA-256 收錄。若已取得原圖可移除 --fetch。只放入本輪第三批原件，避免與其他版本混用。使用實際觀測日，新報表內的日期允許不同。退出碼 2 表示有未收錄項，重播時僅接受凍結批次之外的連結被跳過。下列檢查有其他失敗就中止。

```bash
set -e
d=docs/architecture/audits/tw-tablet-20261218
work=.cache/tablet-replay
base=.cache/visual-replay
mkdir -m 700 "$work"
ln -s "$PWD/.cache/tw/r12.db" "$work/graph.db"
uv run --locked python scripts/tw_photo_plan.py "$work/graph.db" "$work/plan"
cmp "$d/cases.jsonl" "$work/plan/cases.jsonl"
uv run --locked --extra images python scripts/tw_photo_rollout.py "$work/graph.db" "$work/plan/queue.jsonl" "$work/rows" "$work/new" --count 588 --fetch --pins "$d/batch.json" --observed "$(date -u +%F)" || test "$?" = 2
uv run --locked python - "$d" "$work/new" <<'PY'
import json, sys
from pathlib import Path
a,b = map(Path, sys.argv[1:])
def entries(p):
    return [{k:v for k,v in r.items() if k != "observed"} for r in json.loads((p/"batch.json").read_bytes())["records"]]
issues = json.loads((b/"status.json").read_bytes())["issues"]
if entries(a) != entries(b) or any(r["reason"] != "not_in_frozen_batch" for r in issues):
    raise SystemExit("Review intake changes before rebuilding.")
PY
uv run --locked --extra images python scripts/tw_photos.py build "$work/graph.db" "$d/batch.json" "$work/rows" --link-files --index-only --base-graph "$base/next.db" --base-fingerprint fc344af2686603b3f592576b2a516a69c032c7e868a6fda488c0e895d97fccb9 > "$work/receipt.json"
uv run --locked --extra images python scripts/tw_tablet_stdio.py "$work/graph.db" "$work/rows" > "$work/stdio.json"
cmp "$work/stdio.json" "$d/stdio.json"
uv run --locked --extra images --with numpy==2.5.5 --with onnx==1.23.2 --with onnxruntime==1.32.0 python scripts/tw_tablet_pairs.py "$work/rows" "$d/batch.json" "$base/net.onnx" > "$work/pairs.json"
cmp "$work/pairs.json" "$d/pairs.json"
```

只有透過驗收的本機索引才指定 PHARMACY_MCP_TW_GRAPH_PATH="$work/graph.db"。既有圖庫、安裝預設與來源授權不受影響。下一批自 --start 588 起，另建目錄、不套用本批的 --pins。凍結批次的失敗項須另案核對。

<a id="r12-backlog"></a>

## 從第三批續建 r12 私有圖庫

收錄器僅供維護者在有權處理原圖的 Linux 隔離環境執行。固定分母是 TFDA 42 可連到 r12 列名、欄位可按整列核對的 6,878 個圖檔位置。沿用第三批的 631 個位置，這次先核對佇列從 588 起的 6,222 筆，再重查第三批 24 筆與舊第 1947 列。最後按列號、藥證和網址比對全集，任一筆未處理都不能封存。佇列序號與本次 records.jsonl 的 n 不同，本次 n 從 0 起算。

單一程序最多十個在途請求，兩次啟動間隔至少 0.4 秒。限核對過的官方 HTTPS 網址，拒絕重新導向。403、429 停止排新工作，先確認來源限制才恢復。每個原件在私有暫存目錄檢查，保留限制與失敗原因，隨即清除。中斷後核對並清理該次殘留的暫存原件。私有日誌含圖片特徵，限制存取，勿上傳。日誌雜湊只能驗證觀測後有無變動，須在受信任的主機收錄。

以下沿用第三批的 graph.db 與 plan，設置有足夠空間的私有 TMPDIR。一般查詢不執行下載。第一輪中斷可重複 collect，勿同時開多個程序。另一個目錄的 retry 只重查短暫網路錯誤，保留第一輪的紀錄。保存各次完整收錄後印出的 journal_sha256，於另一個步驟核對後設為 FIRST 和 RETRY。

```bash
set -e
umask 077
root=.cache/backlog
base=.cache/tablet-replay
mkdir -m 700 "$root"
ln -s "$PWD/.cache/tw/r12.db" "$root/graph.db"
graph="$root/graph.db"
queue="$base/plan/queue.jsonl"
uv run --locked --extra images python scripts/tw_photo_collect.py "$graph" "$queue" "$root/first" --fetch
uv run --locked --extra images python scripts/tw_photo_collect.py "$graph" "$queue" "$root/retry" --fetch --retry "$root/first/observations.jsonl"
uv run --locked --extra images python scripts/tw_photo_finish.py "$graph" "$queue" "$base/graph.db" "$root/first/observations.jsonl" "$root/audit" --sha256 "$FIRST" --retry "$root/retry/observations.jsonl" "$RETRY"
```

完成後核對 summary.json 的快照、來源與涵蓋率，以及 records.jsonl 的觀測日期、原件雜湊、來源與連結位置。issues.jsonl 僅列失敗項，shared.jsonl 僅列跨藥證共檔。未取得完整檔案就沒有原件雜湊。舊第 1947 列已有原件雜湊，換檔時隔離。日期代表觀測日。現有圖庫不因續建而替換，重新觀測必須另建目錄，依列號和網址核對變更後才能切換。授權及下架規則沿用前述規範。

TFDA 37、42 包含放射性藥品，例如第 3359 列的衛署藥輸字第R00063號。圖片清單接受衛署或衛部、藥製或藥輸的「字第R 加五位數字再加號」原始格式，仍須在同快照核對完整藥證及外觀列，不補零、不去除 R。這不改動 TW Core 編碼匯出條件。

使用下列命令重播已收錄的本機特徵。會先核對索引和跨藥證共圖報表的指紋，再經實際 MCP stdio 核對前期八例，以及本批共圖中登記外觀、成分代碼、劑型或可比較含量有差異的每一組。這是索引和查詢的回歸驗證，沒有測到重新拍攝的辨識率。

```bash
uv run --locked --extra images python scripts/tw_tablet_stdio.py "$graph" --index-audit "$root/audit" > "$root/stdio.json"
```

<a id="r12-results"></a>

## 2026-12-19 完成 r12 剩餘圖片觀測

來源為衛生福利部食品藥物管理署 [TFDA 42](https://data.gov.tw/dataset/9120) 的圖檔連結，併用 [37](https://data.gov.tw/dataset/9123) 與 [43](https://data.gov.tw/dataset/9121) 的品名、劑型及成分資料。[來源版本及雜湊](architecture/audits/tw-tablet-20261218/plan.json)沿用第三批。依[政府資料開放授權條款第 1 版](https://data.gov.tw/license)標示來源。原圖再散布權利未核實，均標為 unverified。未發布圖片、個別圖像特徵或 SQLite 檔案。

| 同一快照與分母 | 第三批 | 本批完成後 |
|---|---:|---:|
| 原單圖範圍 5,266 個連結 | 447 (8.49%) | 5,111 (97.06%) |
| 含多圖共 6,878 個連結 | 631 (9.17%) | 6,656 (96.77%) |
| 至少一張圖已入庫的 6,378 個可查來源列 | 546 (8.56%) | 6,197 (97.16%) |
| 不同原件數，以 SHA-256 去重 | 616 | 6,564 |

以上分母限 r12 已列、欄位可對位且有連結的登記資料。26 筆欄位未解、沒有圖片連結或無法接到列名的資料不計入。多圖只取到一張就計為一個有圖來源列。仍有 181 個可查來源列沒有任何可用圖片。涵蓋率不能當作辨識率或原圖正確率。

- [逐筆來源與雜湊](architecture/audits/tw-images-20261219/records.jsonl)和[摘要](architecture/audits/tw-images-20261219/summary.json)涵蓋本期 6,247 個位置。6,025 筆通過，來自 5,651 列，共 5,949 份不同檔案。上期 631 個位置沿用凍結索引，沒有重新下載。重播私有日誌另建索引，四份稽核檔及 SQLite 內容逐位元相同。
- [排除清單](architecture/audits/tw-images-20261219/issues.jsonl)含 107 筆超過 20,000,000 bytes，未取得完整原件，不填雜湊。另 115 筆超過 1,600 萬像素，保留來源尺寸與雜湊。原有 25 筆重查後仍在限制外，18 筆過大、7 筆像素超限。第 1947 列與舊雜湊相同。後續優先查核來源是否正式提供合規版本，另建觀測紀錄。不得用自行縮圖、換圖或自攝樣本補作原始網址已通過。
- [跨證共圖](architecture/audits/tw-images-20261219/shared.jsonl)有 74 組。其中 28 組有可核實差異，外觀 16 組、劑型 6 組、成分代碼集合 15 組、同成分標示毫克數 3 組，分類可重疊。其餘 46 組仍無法單靠圖片確認身分。
- [MCP stdio 紀錄](architecture/audits/tw-images-20261219/stdio.json)含第三批八例及上述 28 組逐組重播，兩部分有重疊。36 次皆為 STOP，28 組均回報衝突且不列候選。樂壓定原查詢的候選總數由 23 增到 205，顯示上限一筆仍保留含量差異。這是既有索引的安全檢查，未測手機重拍、真實使用者或宿主選藥行為。

| 共用一份原件的不同含量 | TFDA 42 列 | TFDA 37 列 | TFDA 43 列 |
|---|---|---|---|
| 克菸咀嚼錠（清涼薄荷）2 與 4 毫克 | 2780、2789 | 9422、9442 | 22814、22857 |
| 正和抑醣錠 100 與 50 毫克 | 719、759 | 25771、14074 | 12727、20068 |
| 達伯坦錠 4.5 與 9 毫克 | 4129、4130 | 19378、19379、21728、21729 | 39886、39887 |

共圖足以證明圖片無法單獨區分這些規格。哪一張標示或照片需要修正仍須另查。維護者可依[續建流程](#r12-backlog)在有權限的環境重新取得，保留新的觀測日期，按列號、連結位置、網址與雜湊查異。只對同一批日誌要求索引指紋一致。另見[自攝跨裝置試驗](capture-study.md)。

<a id="large-photos"></a>

## 大型原圖的第二條收錄路徑

僅維護者可在有處理權限的 Linux 隔離環境使用。來源固定為[第四批的 222 筆排除項](architecture/audits/tw-images-20261219/issues.jsonl)，腳本核對清單雜湊和 TFDA 網址。不接受 Agent 傳入任意 URL，不更改一般輸入的 20,000,000 bytes 和 1,600 萬像素上限。

1. 逐一串流至私人暫存目錄，同時計算 SHA-256。只接受 HTTPS、HTTP 200、無重新導向及無傳輸內容轉碼。上限 128,000,000 bytes、讀取逾時 90 秒、串流累計 1,200 秒。回應中斷或長度不符不保留部分雜湊。已知原件換檔則保留兩個雜湊、隔離，不能沿用舊內容的結論。先前沒有完整雜湊的項目只能建立新觀測。
2. 獨立 Python 子程序檢查完整檔案與單張靜態 JPEG 或 PNG，短邊至少 32、最多 8,800 萬像素。每個子程序限制 2.5 GB 位址空間、45 秒 CPU 軟限制、50 秒硬限制及 70 秒牆鐘時間，同時最多兩個解碼程序。資源限制不提供完整的作業系統隔離，仍應使用隔離主機。明確拒絕的來源不改網址重試。
3. 本機特徵沿用 rgb8-v1，依 EXIF 方向矯正、透明部分白底、BOX 縮成 8×8 RGB。原件雜湊與特徵分開，未改寫原始檔。另一份等比例、長邊至多 320 像素的 JPEG（品質 85）只在記憶體產生，計算查詢對照特徵後釋放。不把縮圖當作另一份來源。原圖在處理後清除，私有檢查點含兩種特徵及雜湊，不隨 Git、套件或公開資料集散布。
4. 下面以第四批為 base。使用與 base 相同的 r12 快照。預設兩條下載連線，可用 --workers 指定 1 到 8，啟動間隔至少 0.6 秒，403、429 停止排程。重跑同一命令可續收。--retry 只額外嘗試一次短暫中斷，先保留先前結果。確認失敗原因、來源變更及輸出指紋，獨立存放後設定 PIN 再進行建庫。

```bash
set -e
umask 077
base=.cache/backlog/graph.db
work=.cache/large-replay
mkdir -m 700 "$work"
ln -s "$PWD/.cache/tw/r12.db" "$work/graph.db"
uv run --locked --extra images python scripts/tw_large_photos.py collect "$work/private" --fetch
uv run --locked --extra images python scripts/tw_large_photos.py collect "$work/private" --fetch --retry
uv run --locked --extra images python scripts/tw_large_index.py fingerprint "$work/private"
```

```bash
uv run --locked --extra images python scripts/tw_large_index.py build "$work/graph.db" "$base" "$work/private" "$work/audit" --sha256 "$PIN"
uv run --locked --extra images python scripts/tw_large_replay.py "$work/graph.db" "$base" "$work/private" "$work/audit" > "$work/replay.json"
uv run --locked --extra images python scripts/tw_tablet_stdio.py "$work/graph.db" --index-audit "$work/audit" > "$work/stdio.json"
```

重播只用相同私有檢查點。重新取得會產生新的觀測日期、來源狀態和版本，另開目錄比對。若沒有舊版合格索引，先重建前期來源並逐版核對指紋。來源更新、授權撤回、數值差異或來源無法核對均不得自動切換。

### Agent 測試設計

使用 Plugin 的 stdio 設定，從工具清單核對三個工具，再呼叫 query_pharmacy。每次只顯示前三筆，回覆須 partial、STOP、含來源且不回傳確定藥證或查詢向量。計分使用程式端已知的 TFDA 42 列號，不把答案傳給工具。

- before_proxy 與 after_proxy 用完全相同的 JPEG 縮圖特徵分別查基線和擴充圖庫。另列原圖庫完全沒有該藥證的子集 prior_unseen，避免多連結的另一張參照混進未見品。
- after_exact 用索引內原件的特徵回查，僅驗證查詢與精確比對。after_marked 額外帶入可以逐字驗證的來源刻印，和 after_proxy_paired 同分母比較。這個條件是假設已正確讀到刻印，不涉及 OCR 或從圖片推斷文字。
- target_top3 僅計前三筆中直接由圖片找到正確來源列的次數。其他藥證混入、唯一候選錯誤、截斷、無命中與衝突各自計算。每個分母都包含拒查及無結果。這是同源圖片變化測試，不能外推手機實拍、宿主模型決策或臨床辨識率。

<a id="large-results"></a>

## 2026-12-30 第五批收錄結果

固定 r12 的 TFDA 42 可核對位置，以 12 月 19 日第四批索引為基線。分母排除無適用連結的藥證，欄位中有多張圖時，取得其中一個位置就計入一列。藥品有效狀態、全台市場涵蓋及任一裝置的辨識率都不能從本表推得。

| 固定口徑 | 第四批 | 第五批 | 尚缺 |
|---|---:|---:|---:|
| 所有 6,878 個圖片位置 | 6,656 (96.77%) | 6,734 (97.91%) | 144 |
| 6,378 個可查列至少有一張圖 | 6,197 (97.16%) | 6,258 (98.12%) | 120 |
| 舊口徑 5,266 個圖片位置 | 5,111 (97.06%) | 5,163 (98.04%) | 103 |

[收錄摘要](architecture/audits/tw-images-20261230/summary.json)包含基線與本次指紋。本批 222 筆首次成功 53 筆，其餘 169 筆各再試一次，增加 25 筆，共新增 78 份不同原件的本機特徵。整庫共 6,642 份不同原件。[逐筆紀錄](architecture/audits/tw-images-20261230/records.jsonl)保留來源、位置、觀測日、先前限制及取得的完整雜湊。

| 原排除原因 | 回查結果 | 仍缺 |
|---|---|---|
| 115 筆像素超限 | 50 筆與上次 SHA-256 相符 | 65 筆僅有舊雜湊，無本次完整檔 |
| 107 筆檔案超限 | 28 筆首次取得完整 SHA-256 | 79 筆尚無完整雜湊 |

[未收錄清單](architecture/audits/tw-images-20261230/issues.jsonl)共 144 筆，涉及 139 列，其中部分列已有其他參照。130 筆遠端通訊中斷、9 筆超過整體時限、5 筆讀取逾時。這些現象不能用來判定撤圖、停產或授權狀態。下批優先處理完全無圖的列，在穩定網路或取得來源方授權的完整匯出後另建批次。先依網址與原件雜湊核對，發現變更就隔離。沒有完整檔時保留缺口，不拼接不同回應、不以其他網站同名圖片補位。已收錄的 78 筆在來源重查前沿用本批觀測，保留各版差異。

公開資料只附稽核紀錄。原件授權仍標為 unverified，第三方是否允許重製與散布要另查。雜湊可驗證位元組是否一致，無法還原原圖或據以產生向量。索引僅使用 192 個 RGB 值比對色彩分布，接近的背景與構圖可能掩蓋不同刻印及含量。縮圖與特徵均未收入公開套件。

### RC2 實際 Agent 工具查詢

從獨立 Python 3.12.14 環境啟動已安裝的 pharmacy-mcp 1.0.0rc2，透過 Plugin 設定與 MCP SDK stdio 呼叫 query_pharmacy。[334 次配對及對照結果](architecture/audits/tw-images-20261230/replay.json)記錄設定雜湊、各次排名、截斷、警告與停止。以 78 筆成功完成的原件建立對照，其餘 144 筆缺少查詢圖，不納入排名分母。

| 圖庫及輸入 | 查詢數 | 正確來源列第一名 | 前三名含其他藥證 | 唯一候選錯誤 |
|---|---:|---:|---:|---:|
| 第四批，縮圖 | 78 | 0 | 9 | 2 |
| 第五批，同一批縮圖 | 78 | 78 | 45 | 0 |
| 第五批，原件特徵回查 | 78 | 78 | 45 | 0 |
| 第四批，僅取有刻印者的縮圖 | 50 | 0 | 7 | 1 |
| 第四批，同組另加刻印 | 50 | 0 | 0 | 0 |
| 第五批，僅取有刻印者的縮圖 | 50 | 50 | 18 | 0 |
| 第五批，同組另加刻印 | 50 | 50 | 0 | 0 |

表中兩個「僅取有刻印者」是原查詢子集。第四批沒有這 78 個圖片位置，零取回反映索引缺口。其中 61 個查詢的藥證在舊庫完全未見，52 個無結果、7 個多候選、2 個僅命中一個錯誤候選（n 為 2722 與 4954）。兩個錯誤單一候選都有相似警告。這是以原本缺圖的來源做對照，不能拿來估計一般使用的錯誤率。

以 n 為 4954 的 TFDA 42 第 5179 列為例，舊庫只列另一張藥證，加上核實刻印後回報衝突並清空候選。新庫只用縮圖會回傳六個符合列，顯示前三個，正確來源列排第一。另加刻印才只剩該列，仍為 STOP。第五批縮圖有 33 次截斷，兩次提醒標示毫克數不同。排名與刻印都不能取代實物包裝和藥證查證。

[共圖稽核](architecture/audits/tw-images-20261230/shared.jsonl)仍有 74 組跨證共圖。[另 36 次 MCP 重播](architecture/audits/tw-images-20261230/stdio.json)包括八個既有情境及 28 組已知差異，共圖差異均停查且不列候選。合計 370 次工具呼叫均回傳 STOP。此處量測工具回覆，未量測各宿主模型是否遵守，也沒有跨裝置實拍。
