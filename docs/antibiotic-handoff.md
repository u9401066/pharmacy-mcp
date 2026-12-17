# 抗生素藥物識別交接

## 依學名初篩 {#screen}

在台灣快照 r12 查 ceftazidime，列名的 13 張藥證只有一張成分候選。每頁五筆時，第一頁沒有候選，第二頁的衛署藥製字第041013號符合成分條件，規格卻仍有衝突。查詢先看 `page.has_more` 與 `next_cursor`，不可用第一頁的零筆候選回答整個問題。

```json
{"query":"ceftazidime","sources":["tw-graph"],"limit":100,"context":{"system":"antibiotic","scope":"listed","view":"screen"}}
```

- `view=screen` 僅適用於列名抗生素，或列名 ATC 搭配完整 `expected_ingredients`。保留來源、版本、限制、分類與後續查核，省略逐列關聯及文件細節。不可與指定規格的 `vial_mg` 同用。
- `page.ingredient_candidates` 只計本頁。保留查詢條件，以 `context.cursor` 傳回下一頁游標直至沒有下一頁。依 `results[].composition`、`reasons`、`tfda43_rows` 核對成分。另查 `vial_evidence`、`syringe_evidence`、`tablet_evidence` 的狀態與原因。缺少欄位不能當成通過。
- 詳讀時移除 `view` 和 `cursor`，從第一頁開始核對同一快照的 `composition_check` 與完整文件。成分候選無法證明規格、適應症、庫存或可替代性。041013 仍為 `presentation_scope` 停止。
- 下表五項直接採用[已核對的查詢紀錄](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_antibiotic_followup_20261215.json)，`follow_up.atc_query` 回傳比對條件。名稱只正規化字寬、大小寫與空白。名稱表、快照或匯出指紋不同就不套用這些映射。沒有可用的學名路徑時回傳 `antibiotic_name_unresolved`，請查完整名稱或已核實的 ATC 與成分。這個錯誤無法判斷市場狀態。

| 輸入學名 | ATC | 列名證 | 成分候選 | 完整 JSON | 初篩 JSON | 初篩 TOON |
|---|---|---:|---:|---:|---:|---:|
| ceftazidime | J01DD02 | 13 | 1 | 15,535 | 3,990 | 3,999 |
| ceftriaxone | J01DD04 | 20 | 0 | 20,401 | 4,030 | 4,115 |
| ampicillin-sulbactam | J01CR01 | 14 | 0 | 16,712 | 3,990 | 4,009 |
| meropenem | J01DH02 | 18 | 0 | 24,166 | 4,993 | 5,002 |
| piperacillin/tazobactam | J01CR05 | 16 | 0 | 21,678 | 4,687 | 4,692 |

### 格式與成本

2026-12-17 使用本機 MCP stdio，五次學名查詢各採 `limit=100` 和 `output_format=json_compact`，分別取預設完整結果與初篩結果。比較的是同一批公開查詢回應的 `structuredContent`，排除工具定義、傳輸包裝與模型回覆。以 `js-tiktoken@1.0.21` 的 `o200k_base` 計數，實際宿主帳單與其他查詢可能不同。

完整 JSON 共 98,492 tokens，初篩 JSON 共 21,690。兩者提供不同深度，初篩後若需要原文應另計詳讀成本。將相同初篩物件以 `@toon-format/toon@4.4.0` 預設編碼並解碼核對後，共 21,817 tokens。另取 ceftazidime 的 13 筆成分列，只保留證號、狀態、以豎線串接的原因代碼及截斷旗標，JSON 427、TOON 319。此扁平表缺證據和規格限制，不可單獨交接。

宿主如已使用上述 Node 套件，可用下列函式檢查公開查詢的格式成本。保留原始結構作為核對依據。正式 MCP 與 CLI 未新增格式或套件依賴。

```js
import { encode, decode } from "@toon-format/toon"
import { getEncoding } from "js-tiktoken"
import { isDeepStrictEqual } from "node:util"

const tokenizer = getEncoding("o200k_base")
function compareFormats(structuredContent) {
  const json = JSON.stringify(structuredContent)
  const toon = encode(structuredContent)
  if (!isDeepStrictEqual(decode(toon), structuredContent)) {
    throw new Error("TOON round trip changed the response")
  }
  return {
    json: tokenizer.encode(json, [], []).length,
    toon: tokenizer.encode(toon, [], []).length
  }
}
```

### 搜尋引擎的分工

下一步可從藥品主檔與已核實異名建立可重建的索引。參考下游 Meilisearch 的分工，名稱拼寫、中文商品名及異名用來召回候選。藥證、ATC、健保碼、數字與單位採精確匹配。候選需回到相同快照，核對完整成分、鹽型、劑型、規格與文件版本後再查機制。索引版本不合時停用該索引，仍允許查詢已核實的精確識別碼。發布前以同名異碼、同碼異名、前驅藥、複方缺成分和分頁遺漏驗收。現行初篩直接讀取本機 SQLite，沒有啟動額外搜尋服務。

## Antibiotic follow-up

**查詢 cefpodoxime 沒有列名候選，還能回答什麼？** TFDA 43 有兩列英文名稱含 cefpodoxime，實際登記為 cefpodoxime proxetil。第 019396 號仿單記載口服後水解成活性實體，藥證在 2007 年 3 月 28 日註銷。此證不進入列名候選。另一列 019397 的登記不沿用本證仿單。

下列請求可交給 `query_pharmacy`。讀取 `data.provider_results["tw-graph"].follow_up`，原本的 `results`、`classification.stop` 與 `composition_check` 各自保留。依學名查詢可以看到含歷史觀測的補充資料。依證號查歷史時明確使用 `scope=all`，只回傳本證的標示。

```jsonl
{"query":"cefpodoxime","sources":["tw-graph"],"context":{"system":"antibiotic","scope":"listed"}}
{"query":"ceftaroline","sources":["tw-graph"],"context":{"system":"antibiotic","scope":"listed"}}
{"query":"tedizolid","sources":["tw-graph"],"context":{"system":"antibiotic","scope":"listed"}}
{"query":"衛部藥輸字第027161號","sources":["tw-graph"],"context":{"system":"permit","scope":"all"}}
{"query":"J01CR01","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["ampicillin","sulbactam"]}}
```

| 查詢 | 同證標示與機制 | 查詢邊界 |
|---|---|---|
| cefpodoxime | [019396](https://mcp.fda.gov.tw/insert/pdfcasefile/i_9296ece7-3ad9-4946-a5d1-46140b49e5f9?c=2) 第 1、2 頁記載腸管壁酯酶水解、PBP1 和 PBP3 親和性與細胞壁合成抑制 | 依菌種而異。登記含量空白，不從描述補值 |
| ceftaroline | [026611](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第026611號) 第 1.1、10.1、11 節記載血漿磷酸酶轉化 fosamil 及體外 PBP 結合 | 每瓶 fosamil 600 mg 與 ceftaroline 530 mg 依標示分列，不能加總 |
| tedizolid | [062404](https://mcp.fda.gov.tw/exportpdf/衛部藥製字第062404號) 第 1.1、10.1.1 節記載磷酸酶轉化及 50S 結合 | 200 mg 屬 phosphate。已註銷的 027161 膜衣錠與 027162 注射劑原件指紋相同，依各證限定劑型 |
| eravacycline | [028576](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第028576號) 第 1.1、10.1 節記載 30S 結合及抑制蛋白質合成 | 2024 年註銷。50 mg 與二鹽酸鹽 63.5 mg 為不同基準 |
| rifapentine | [027203](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第027203號) 第 1.1、10.1 節記載對 DNA 依賴型 RNA 聚合酶的作用 | 2025 年註銷。保留仿單的感受性條件 |

### 讀取缺口

[30 筆固定清單](architecture/audits/tw-antibiotic-followup-r12.json)逐項列出查詢結果。從 4833558 到本版，成分候選 52 → 53/82，配對 451 → 452，無遺失。唯一增加的是先前已核對的 ceftazidime。證據包 2026.12.15.7 將這 30 筆的查核條件交給 Agent，補入五種藥、七張藥證的仿單機制，兩張列名、五張已註銷。這些觀測獨立於 v5 的列名規格計數。

- 11 筆待查學名中，除 cefpodoxime 之外，其餘十筆的指定成分或複方中的一項在 TFDA 43 的英文片語計數為零。只比對正規化後的連續字串，未涵蓋所有異名。即使一項成分命中，也不能組成複方。
- 五筆只有相關分類，須確認化學型、抑制劑或給藥方式。四筆無同碼列名證，其中 clofazimine 有健保歷史，不能推定現行給付。
- 九筆有同碼列名證但整證皆停止。按 `recheck` 回查指定成分、單位、規格或主碼。既有查詢仍須檢查每張藥證的停止原因。
- `observations` 的 ATC 計數含主次碼並按證去重，健保只計同碼歷史藥品代碼數。各自有不同分母，未命中不能判定未核准、停產或缺貨。仿單的取件日不當作生效日。機制未經獨立覆核，不能推定可替代性、用量或個案療效。

### 來源重播

使用下節的 r12、健保 r2、TFDA 43 及 national 兩版報告。依隨證據包的 `tw_antibiotic_followup_20261215.json` 中 `entries.*.labels[].document.url` 另存七份原件至 `LABELS`，檔名為完整證號加上 `.pdf` 或 `.html`。歷史 PDF 按證號分存，共用內容仍各驗網址。重新取件若指紋改變，須另建批次核讀。工具核實原件指紋、電子仿單證號、登記列、查詢回應及來源，醫學內容需按表中頁節核讀。

```sh
catalog=../mcp-medicine-recommendation/data/drugs/antibiotics
uv run --locked python scripts/tw_antibiotic_followup.py .cache/tw/r12.db .cache/nhi/r2.db .cache/p78/verified/tfda-43.csv "$LABELS" .cache/follow.json --cohort "$catalog" "$PRIOR_NATIONAL" .cache/national-v5.json
cmp .cache/follow.json docs/architecture/audits/tw-antibiotic-followup-r12.json
```

沒有本機目錄時可省略 `--cohort` 與其三個參數，只重播公開資料與 Agent 查詢，無法獨立驗證原始目錄分母。資料快照或必要匯出版本不符時不附加舊批次。原始仿單、逐筆目錄與健保檔留在本機。

## Vials and syringes

**同證的兩種複方規格可以拆開重組嗎？** 第 020144 號的仿單只支持兩組活性量。下游 Agent 應保留整組成分、列號及各自的包裝頁碼。第 026966 號按每支針筒標示，不能傳入每瓶毫克查詢。

```jsonl
{"query":"衛署藥輸字第020144號","sources":["tw-graph"],"context":{"system":"permit","scope":"listed"}}
{"query":"J01CR01","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["ampicillin","sulbactam"],"vial_mg":{"ampicillin":500,"sulbactam":250}}}
{"query":"衛部藥輸字第026966號","sources":["tw-graph"],"context":{"system":"permit","scope":"listed"}}
{"query":"衛署藥輸字第024790號","sources":["tw-graph"],"context":{"system":"permit","scope":"listed"}}
```

| TFDA 第 1.1 節 | 對照 TFDA 43 的結果 | 停止或限制 |
|---|---|---|
| [020144](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第020144號) | 依 sulbactam、ampicillin 順序，70360–61 登記鈉鹽 274、532 mg 對應活性量 250、500 mg。70362–63 登記 547、1,063 mg 對應 500、1,000 mg | 兩份外盒第 2 頁均只佐證 1.5 g。0.75 g 缺同規格外盒。輸入鹽重或跨規格配對均停止 |
| [039694](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第039694號) | piperacillin 與 tazobactam 為 4,000 + 500 或 2,000 + 250 mg | 98193–94 是外銷專用列，另列於 `export_only_rows`。不新增規格、不推定供應 |
| [038854](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第038854號) | ceftazidime 500、1,000、2,000 mg | 三種規格各自成立，不能加總 |
| [047979](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第047979號) | meropenem 三水合物 285、570 mg 對應 250、500 mg | 外盒第 4、3 頁分別佐證，不沿用至其他藥證 |
| [022115](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第022115號) | meropenem 仿單明列 0.25、0.5 g 效價 | 不推算水合物質量 |
| [026966](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第026966號) | benzathine penicillin G 每支標示 60、120、240 萬單位，實際充填 620,100、1,240,200、2,475,100 單位 | `syringe_evidence.presentations` 分列標示和充填體積及單位。不可互換或據此換算劑量 |
| [024790](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第024790號) | ceftriaxone 三種標示效價，登記只有兩筆含水合鹽說明的重量 | `unconfirmed_strength`。取得逐列明示鹽重及活性量的核准資料或更正登記後重查 |

查詢以 `partial` 回傳未獨立覆核的標示。按證讀 `vial_evidence.presentations`，指定活性量則讀各頁的 `vial_check`。新批次 `packages` 空陣列表示沒有收錄該規格的外盒佐證。不得解除 `composition_check` 的停止條件或推定可替代性。

### 重播 2026.12.15.6

[固定 24 份清單](architecture/audits/tw-20261215-vial-selection.json)原有七份待核。追查後共 18 份每瓶觀測、一份針筒、一份錠劑、四份衝突。另有一份 PDF 衝突。[全批逐證重播](architecture/audits/tw-vials-r12-v5.json)共 37 張藥證、28 個查詢條件，31 張可列每瓶成分，規格由 74 增至 85 組。三組針筒另計。[82 筆固定目錄](architecture/audits/tw-antibiotics-r12-v5.json)中成分候選仍為 53，僅有標示 6 → 7，兩者皆缺 23 → 22。與 4833558 相比新增一組候選配對，未遺失配對。

使用下節的 v4 原件與相同的 PRIOR_NATIONAL。依 `tw_vials_panels_20261215.json` 的 URL 將六份結構圖依序存為「證號末六碼-i索引.raw」，三份包裝存為「證號末六碼-b索引.pdf」，索引從 0 起，包裝用 `box_index`。先比對完整原件 SHA-256，第 1.1 節的圖文指紋另將 CRLF 統一為 LF，逐一核對圖片位置、網址及內容。來源變更時保留舊版、另批核讀，不能自行略過圖片。下游目錄與原件留在本機。

```sh
d=docs/architecture/audits
catalog=../mcp-medicine-recommendation/data/drugs/antibiotics
uv run --locked python scripts/tw_vial_replay.py "$VERIFY" .cache/tw/r12.db .cache/vials-v5.json --selection "$d/tw-20261215-vial-selection.json" "$PRIOR_NATIONAL"
uv run --locked python scripts/tw_antibiotic_handoff.py "$catalog" .cache/strict-v5.json audit .cache/tw/r12.db .cache/nhi/r2.db
uv run --locked python scripts/tw_antibiotic_handoff.py "$catalog" .cache/national-v5.json --national audit .cache/tw/r12.db .cache/nhi/r2.db
uv run --locked python scripts/tw_antibiotic_replay.py .cache/p10/atc .cache/p78/verified/tfda-43.csv .cache/tw/r12.db .cache/abx-v5.json --compare-modes .cache/strict-v5.json .cache/national-v5.json --prior-national "$PRIOR_NATIONAL"
cmp .cache/vials-v5.json "$d/tw-vials-r12-v5.json"
cmp .cache/abx-v5.json "$d/tw-antibiotics-r12-v5.json"
```

## Meropenem hydrate

**登記的 570 mg 能當成 570 mg 的 meropenem 規格嗎？** 衛部藥輸字第026737號的 TFDA 43 含量描述與[電子仿單第 1.1 節](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第026737號)明列相當的無水活性量。依原件逐列連結，不從分子量或比例推算。

| TFDA 43 列號 | 每瓶三水合物登記量 | 每瓶無水活性量 | [這份包裝](https://mcp.fda.gov.tw/insert/lablefiles/dbca29c8-dc0c-454d-b1d9-e77e21464408_2?c=2)可支持的規格 |
|---|---:|---:|---|
| 110894 | 570 mg | 500 mg | 未確認，package_match 為 null |
| 110895 | 1,140 mg | 1,000 mg | 首頁標示 1 g，package_match 為 true |

```jsonl
{"query":"衛部藥輸字第026737號","sources":["tw-graph"],"context":{"system":"permit","scope":"listed"}}
{"query":"J01DH02","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["meropenem"],"vial_mg":{"meropenem":500}}}
{"query":"J01DH02","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["meropenem"],"vial_mg":{"meropenem":570}}}
```

讀取 `vial_evidence.presentations` 或分頁找到本證的 `vial_check`。核對 `registered_mg_per_vial`、`active_mg_per_vial` 和 `declaration`。570 與 1,140 都會得到 `no_exact_strength`。只在 1,000 mg 的精確比對附包裝佐證。這些是未獨立覆核的標示觀測，不能解除整證停止、推定現貨或當成劑量建議。

### 重播 2026.12.15.5

從基線 4833558 的 national 本機報告，選出所有藥證都停止的項目。排除已收錄的 13 張逐瓶藥證、非唯一主碼、無成分列或缺有效含量者。保留唯一連結為同證電子仿單者並按證號去重。[24 份原件清單](architecture/audits/tw-20261215-vial-selection.json)包含 13 份每瓶觀測、3 份衝突、1 份既有錠劑與 7 份待核對，逐項附取件時間、指紋與未解原因。另查的第 041013 號為 PDF，單獨計入第四項衝突。

[逐瓶資料](architecture/audits/tw-vials-r12-v4.json)涵蓋 26 張、74 組規格與四張衝突，重播 30 張藥證及 24 組規格查詢。[抗生素目錄](architecture/audits/tw-antibiotics-r12-v4.json)仍為 53/82 筆有成分候選，6 筆僅有標示，23 筆兩者皆缺。

以下 v4 指令以提交 9153806 執行。使用下方 v3 的原件目錄，依清單補齊全部 24 份「完整證號.html」和 `mem-box_urls.pdf`。PRIOR_NATIONAL 指向基線 4833558 的 national 本機報告。使用最新程式重新產生兩種目錄模式的本機結果。保留所有舊版檔案。

```sh
d=docs/architecture/audits
uv run --locked python scripts/tw_vial_replay.py "$VERIFY" .cache/tw/r12.db .cache/vials-v4.json --selection "$d/tw-20261215-vial-selection.json" "$PRIOR_NATIONAL"
uv run --locked python scripts/tw_antibiotic_replay.py .cache/p10/atc .cache/p78/verified/tfda-43.csv .cache/tw/r12.db .cache/abx-v4.json --compare-modes .cache/strict-r12.json .cache/national-r12.json --prior-national "$PRIOR_NATIONAL"
cmp .cache/vials-v4.json "$d/tw-vials-r12-v4.json"
cmp .cache/abx-v4.json "$d/tw-antibiotics-r12-v4.json"
```

## Vial discovery

**同張藥證列出六筆成分，能把任兩筆組成一瓶嗎？** 衛署藥製字第057762號的[電子仿單](https://mcp.fda.gov.tw/exportpdf/衛署藥製字第057762號)第 1.1 節按規格分欄。TFDA 43 有六列。以下兩個數字均為每瓶活性量，供辨識規格，不代表給藥劑量。

| 登記列號 | ampicillin (mg) | sulbactam (mg) |
|---|---:|---:|
| 75925、75926 | 500 | 250 |
| 75927、75928 | 1,000 | 500 |
| 75929、75930 | 2,000 | 1,000 |

```jsonl
{"query":"衛署藥製字第057762號","sources":["tw-graph"],"context":{"system":"permit","scope":"listed"}}
{"query":"J01CR01","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["ampicillin","sulbactam"],"vial_mg":{"ampicillin":500,"sulbactam":250}}}
{"query":"J01CR01","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["ampicillin","sulbactam"],"vial_mg":{"ampicillin":500,"sulbactam":500}}}
{"query":"衛署藥製字第041013號","sources":["tw-graph"],"context":{"system":"permit","scope":"listed"}}
```

1. 藥證、指定成分的 ATC 或已收錄的獨立學名查詢可讀 `vial_evidence`。只有 `label_presentations` 才逐組列出仿單規格。找不到欄位表示本次未提供觀測，不代表沒有該規格。
2. 有獨立規格時傳入全組 `vial_mg`。逐頁查看 `vial_check`，第二例在第 057762 號回傳 `label_strength_match`，第三例跨欄組合無法吻合。核對時連未指定的規格也要重驗。保留 `composition_check` 原判定及 `partial`，不作臨床替代推論。
3. 第 041013 號與第 041754 號共用 TFDA 43 成分碼 0812302320。核對四列原名及兩證仿單後，新增 ceftazidime 檢索詞對照，保留含 sodium carbonate 的原名。第 041013 號可列為成分候選，仍須停止規格判斷。

| 停止案例 | 觀測 | 再查條件 |
|---|---|---|
| 衛署藥製字第046544號 | 四列登記單位 MG，仿單同數字用 gm | 取得更正紀錄或核定單位 |
| 衛署藥製字第049655號 | 登記多一組 2 g 與 1 g，仿單第 1.1 節只列兩組較小規格 | 查同證較大規格的核定版本 |
| 衛部藥製字第058266號 | 第 24415 列含量描述寫 250g，仿單列 250mg 效價 | 核對原始等價量及單位 |
| 衛署藥製字第041013號 | 第 19528 列 0.5 GM，[仿單](https://mcp.fda.gov.tw/insert/pdfcasefile/i_6b548c3d-12db-43e0-a80b-4e8851b38567?c=2)首頁列三種規格，[包裝](https://mcp.fda.gov.tw/insert/lablefiles/3794771a-868d-4466-a496-04ff207d3b9a_0?c=2)首頁為 1 Gm | 逐一核實各規格適用的登記與包裝版本 |

### 固定分母與重播

2026.12.15.4 沿用 TFDA r12、健保 r2 及下游 73ff72ac。[同版目錄比較](architecture/audits/tw-antibiotics-r12-v3.json)保留 83 列中的 1 列未啟用。以 82 筆啟用項目為分母，原分類模式 44 → 45 筆，獨立分類模式 52 → 53 筆（63.41% → 64.63%），原 451 組成分候選配對全部保留，新增一組。其餘 29 筆中有 6 筆只取得每錠或每瓶標示，23 筆兩者皆缺。未獲候選的原因為 11 筆學名待核、9 筆逐證停止、5 筆只具相關分類、4 筆無對應 ATC 列。與 1,402 張藥證整證映射分開計數。

[逐瓶重播](architecture/audits/tw-vials-r12-v3.json)涵蓋 22 組指定規格查詢和 29 張藥證查詢。可列每瓶含量的藥證由 13 增至 25 張，規格由 35 增至 72 組，另保留四張衝突。結構化讀值由 Agent 核對，未獨立覆核。原件指紋僅能驗證所用版本。沒有把不同時間的取件視為同時生效。

以下 v3 指令以提交 46eb0f1 執行。保留基線提交 4833558 在同一份下游目錄產生的 national 稽核於本機。依下節準備 ATC 原頁、TFDA 43 匯出與兩種新模式的本機結果。沿用原逐瓶驗收目錄，依 `tw_vials_20261215.json` 新增 15 份「完整證號.html」，另存第 041013 號仿單為 `caz-insert_urls.pdf`、包裝為 `caz-box_urls.pdf`。若原件改版，另存新批次再核對。目錄資料及 PDF 不進 Git。

```sh
uv run --locked python scripts/tw_vial_replay.py "$VERIFY" .cache/tw/r12.db .cache/vials-v3.json
uv run --locked python scripts/tw_antibiotic_replay.py .cache/p10/atc .cache/p78/verified/tfda-43.csv .cache/tw/r12.db .cache/abx-v3.json --compare-modes .cache/strict-r12.json .cache/national-r12.json --prior-national "$PRIOR_NATIONAL"
cmp .cache/vials-v3.json docs/architecture/audits/tw-vials-r12-v3.json
cmp .cache/abx-v3.json docs/architecture/audits/tw-antibiotics-r12-v3.json
```

## Tablet evidence

三張藥證的仿單可回答每錠活性量。先按證號查看 `tablet_evidence.status`，只有 `label_observation` 帶回仿單與包裝的觀測值。`active_mg` 限該證每錠，`registered_mg` 保留 TFDA 43 原始重量，`label_strengths_mg` 是同一份仿單提到的規格，不能全數歸到這張藥證。

| 藥證與仿單第 1.1 節 | TFDA 43 列 | 登記量 | 該證每錠活性量 | 成分比對 |
|---|---:|---|---|---|
| [鼎腹欣 025757](https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第025757號) | 78053 | fidaxomicin 200 mg | 200 mg | 缺處方標示，停止 |
| [斯耐瑞 028210](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第028210號) | 40044 | bedaquiline fumarate 24.18 mg | bedaquiline 20 mg | 缺處方標示，停止 |
| [斯耐瑞 026692](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第026692號) | 110856 | bedaquiline fumarate 120.89 mg | bedaquiline 100 mg | 成分候選 |

```jsonl
{"query":"fidaxomicin","sources":["tw-graph"],"context":{"system":"antibiotic","scope":"listed"}}
{"query":"bedaquiline","sources":["tw-graph"],"context":{"system":"antibiotic","scope":"listed"}}
{"query":"衛部藥輸字第028210號","sources":["tw-graph"]}
{"query":"J04AK05","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["fidaxomicin"]}}
```

最後一筆故意把 fidaxomicin 配上另一個 ATC，必須停止，不能夾帶其他成分的規格。若 TFDA 37、39、41、43 的來源、列或文件連結變動，原有規格觀測不得沿用。未收錄的藥證不附 tablet_evidence，不代表沒有仿單。每錠含量不提供療程劑量、調劑或替代建議。

[取件紀錄](architecture/audits/tw-20261214-selection-tablets.json)所列十份 TFDA 匯出及健保資料與 r12 和健保 r2 相符。證據包 2026.12.14.83.2 收錄三份電子仿單各兩次取件的指紋、十一份包裝首頁及一份鼎腹欣歷史仿單首頁的結構化觀測。來源位置及時間在每筆 sources。歷史檔名與上傳日不證明核准生效日。包裝以人工可讀畫面由 Agent 轉錄，尚未獨立覆核。觀測不補寫登記欄位，也不改變 52/82 或 1,231/1,402 的分母與命中數。

### Tablet replay

[重播紀錄](architecture/audits/tw-tablets-r12.json)涵蓋三張藥證、兩項學名、兩個正確 ATC 與一次錯配。最後一筆查詢必須在兩張藥證上都停止。只需要本機 r12 與證據包即可重播查詢。

```sh
uv run --locked python scripts/tw_tablets_replay.py .cache/tw/r12.db .cache/tablets-query.json
cmp .cache/tablets-query.json docs/architecture/audits/tw-tablets-r12.json
```

有同版取件原檔時，可另加 `--captures .cache/tablets`。這一步需要 pdftotext。兩次取件各用 first、second 開頭，例如 first-025757-0.html、second-025757-0.html。數字用六位證號，0 為電子仿單，1 起依 TFDA 39 外盒連結原順序保存 PDF（例如 first-025757-1.pdf）。鼎腹欣歷史檔用 prior-025757.pdf。可從[隨包結構化觀測](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/tw_tablets_20261214.json)取得各檔網址及版本指紋。原件只在本機保留。

完整驗收核對兩次電子仿單原檔與第 1.1 節指紋、核准證號、成對的鹽量與活性量。斯耐瑞的分子結構圖位於數值段落之後，未用圖估算。包裝的逐份圖面判讀由 Agent 完成，重播只核實兩次取件與該版 PDF 位元組相同。歷史 PDF 另核對原頁證號與每錠含量。重取網頁即使只有動態內容改變也可能無法通過原件驗收，應另建批次核對，勿用新指紋改寫舊版。

## Compare modes

以下為 4833558 的重播指令和預期結果。新版本依上方對應版本的說明加入舊版報告並比對。

如果下游學名已知，但分類碼缺漏，獨立核對分類能找回多少台灣成分候選？[r12 實測](architecture/audits/tw-antibiotics-r12-modes.json)使用同一份下游目錄、139 筆 TFDA 成分對照、37 筆 ATC 來源及健保 r2。兩種模式都檢查藥證成分。差異在於是否允許已收錄的精確學名使用獨立分類來源。

| 觀察項目 | 目錄 ATC | 允許獨立分類 |
|---|---:|---:|
| 啟用中且有成分候選的目錄項目 | 44/82（53.66%） | 52/82（63.41%） |
| 目錄項目與藥證的候選配對 | 422 | 451 |
| 原有配對流失 | 基線 | 0 |

目錄共 83 筆，兩邊均保留 1 筆未啟用紀錄。22 筆原本缺碼或待查的啟用項目中，8 筆取得候選，另 3 筆全部停止、3 筆查無分類對應列、4 筆只有相關分類、4 筆學名待核。完整的 82 筆仍有 30 筆無候選。配對增加 29 組，同一學名可對應多張藥證。這是同一版資料的兩種查詢比較，未測量治療建議正確率或下游搜尋引擎的回答品質。

用下游 mcp-medicine-recommendation 的 73ff72ac 版目錄，以內容指紋確認版本。依下節說明準備 ATC 原頁。僅需本次兩份本機結果，以新路徑執行。不得公開含 local_only 的目錄明細。舊的三檔比較仍可用於歷史版本差異。

```bash
catalog=../mcp-medicine-recommendation/data/drugs/antibiotics
uv run --locked --extra dev python scripts/tw_antibiotic_handoff.py "$catalog" .cache/strict-r12.json audit .cache/tw/r12.db .cache/nhi/r2.db
uv run --locked --extra dev python scripts/tw_antibiotic_handoff.py "$catalog" .cache/national-r12.json --national audit .cache/tw/r12.db .cache/nhi/r2.db
uv run --locked python scripts/tw_antibiotic_replay.py .cache/p10/atc .cache/p78/verified/tfda-43.csv .cache/tw/r12.db .cache/abx-r12.json --compare-modes .cache/strict-r12.json .cache/national-r12.json
cmp .cache/abx-r12.json docs/architecture/audits/tw-antibiotics-r12-modes.json
```

[咖啡因與喹諾酮](architecture/ddi-evidence.md#caffeine)可由藥證及抗生素成分查詢人體藥動學，再以 study 比較共同試驗內的合併用藥。保留未觀察到明顯改變的結果，不作抗生素替換或劑量建議。

## 由精確學名獨立核對分類

使用本機 r11 和隨包對照。新增 34 個十碼成分碼，共 139 碼，逐碼核對 TFDA 43 完整原名。WHO 藥品統計方法合作中心的 [ATC/DDD Index](https://atcddd.fhi.no/atc_ddd_index/) 標示更新日為 2026-01-20。37 筆查詢使用 35 張分類頁，保留更新日、雜湊及取得時間。國際分類與台灣許可分列。下列查詢可直接用於 query_pharmacy。

```jsonl
{"query":"cefiderocol","sources":["tw-graph"],"context":{"system":"antibiotic","scope":"listed"}}
{"query":"aztreonam","sources":["tw-graph"],"context":{"system":"antibiotic","scope":"listed"}}
{"query":"aztreonam-avibactam","sources":["tw-graph"],"context":{"system":"antibiotic","scope":"listed"}}
{"query":"tedizolid","sources":["tw-graph"],"context":{"system":"antibiotic","scope":"listed"}}
```

- 先讀 classification。name_screen 表示可用學名查核。class_screen 代表分類較寬，須逐證比對特定成分。related_only 只提供相近分類參考。stop 有值時沒有篩藥證，稽核表的 listed 為 null，不能解讀成台灣沒有產品。
- cefiderocol 可追到衛部藥輸字第028637號。衛部藥輸字第029036號的主碼為 J01DF51，次碼 J01DF01。單方 aztreonam 查詢因次碼及組成不同停止，複方因 TFDA 43 的基準缺值仍停止。tedizolid 與 phosphate 前驅藥不相互代入。
- 原交接預設仍要求完整 ATC。選用 `--national` 會在有獨立來源的學名上明列原始 catalog_atc 和 classification。原碼衝突或只具相關分類就停止。未收錄的新名稱仍須原交接條件。直接查學名不代表下游決策已就緒。

[固定目錄結果](architecture/audits/tw-antibiotics-r11-v2.json)含 83 筆，啟用 82 筆。原候選 41 筆，擴充成分碼後只用原始 ATC 有 44 筆，另用獨立分類有 52 筆。按目錄列與藥證配對為 414 → 422 → 451，未遺失原候選。其餘 30 筆中，11 筆缺台灣成分對照、5 筆僅有相關分類、4 筆在指定清單未命中 ATC、10 筆所有藥證均停止。分別回查精確成分、前驅藥或特定劑型、主管機關版本、逐證重複及含量基準。原先 22 筆 ATC 欄位不完整仍保留，不回填下游。[9 筆規格](architecture/audits/tw-vials-r11.json)與 r10 一致。未以候選計入 1,402 張藥證成分映射或療效驗證。

重播時使用同版目錄、TFDA 匯出及健保索引。從套件 antibiotic_atc.json 按 url 取得原頁，存為「分類碼.html」。目錄與稽核的 local_only 僅留本機。舊基線由提交 21b35bf 配合 r10 產生，三份報告須是不同檔案。

```bash
catalog=../mcp-medicine-recommendation/data/drugs/antibiotics
uv run --locked --extra dev python scripts/tw_antibiotic_handoff.py "$catalog" .cache/strict.json audit .cache/tw/r11.db .cache/nhi/r2.db
uv run --locked --extra dev python scripts/tw_antibiotic_handoff.py "$catalog" .cache/national.json --national audit .cache/tw/r11.db .cache/nhi/r2.db
uv run --locked python scripts/tw_antibiotic_replay.py .cache/p10/atc .cache/p6/selected/tfda-43.csv .cache/tw/r11.db .cache/replay-abx.json --compare .cache/p9/abx10.json .cache/strict.json .cache/national.json
```


## 責任與資料邊界

下游知識庫維護臨床主張、文獻及發布狀態。搜尋排序只決定閱讀順序。Pharmacy 核對台灣的產品識別、成分及給付資料。院內採購、院內碼、歷史標註、病人處置及治療選擇都在本流程之外。院網資料只供發現公開來源。

下游 73ff72ac 的 README 所列六個工具仍在本機 MCP 的 `tools/list` 中。清單只證明工具已註冊。跨專案交接使用 `query_pharmacy`，明確選擇來源，以保留快照、候選和停止原因。若另用 `get_nhi_drug_price`，參數是 `nhi_code`，不能傳下游的藥品名稱。`list_nhi_coverage_rules` 不接受藥品參數。以下三步各自核對證據。

1. 用 `get_drug_details` 查核下游唯一 ID 與學名。決策交接只取 `get_decision_bundle` 的 `decision_status`、`selected_drug_id`、`selected_drug`。必須為 ready，且同版目錄含有相符的 active ID 與完整學名。禁止從排名、品牌或歷史 ID 推斷。宿主須核實來源和版本，工具不驗證身分或臨床判斷。
2. 用主 ATC 取得藥證候選，再核對 TFDA 43 的十碼成分碼及完整原名。保留鹽類、劑型、含量、單位、每劑基準及所有原始列。含未知成分、缺量、重複列、超過四成分、不同基準、只有次 ATC 或列截斷時停止。不同鹽類的歸組限檢索使用。前驅藥不從母藥名稱自動展開。
3. 另有可靠的十碼健保品項時，用 `tw-nhi` 的 `nhi_exact=true` 和 `expected_atc`。當期無唯一紀錄、ATC 缺值或衝突時不回傳產品。相同 ATC 仍無法確認規格、途徑、病人給付資格或供貨狀態。禁止回退到模糊搜尋或拿排名第一筆填值。

## 重播

r10 已用相同目錄與健保 r2 實測。[83 筆目錄的稽核摘要](architecture/audits/tw-20261214-antibiotics-r10.json)與[9 組每瓶規格](architecture/audits/tw-vials-r10.json)和前次比較，只有圖譜指紋異動。82 筆啟用項目中 41 筆有成分候選，另 22 筆 ATC 不全、14 筆名稱未收錄、5 筆全停。第十三版 tw-profile 的 60 張逐證複方例外不適用於此交接。重跑下列命令時使用 r10.db 與新輸出路徑，只保留 audit 的 summary。

### 另查每瓶規格

#### Salt equivalence

恩必復的主 ATC 是 J01DF51。下游已掌握每瓶兩項活性量時，可以用以下查詢核實。第二筆故意把鈉鹽重量放入活性量欄位。

```jsonl
{"query":"J01DF51","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["aztreonam","avibactam"],"vial_mg":{"aztreonam":1500,"avibactam":500}}}
{"query":"J01DF51","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["aztreonam","avibactam"],"vial_mg":{"aztreonam":1500,"avibactam":542}}}
```

[TFDA 1.1](https://mcp.fda.gov.tw/exportpdf/衛部藥輸字第029036號)及[包裝第 1、2 頁](https://mcp.fda.gov.tw/insert/lablefiles/1988d3cc-4f77-4357-a9b7-3242e5f4efdd?c=2)標示每瓶 aztreonam 1,500 mg、avibactam 500 mg。TFDA 43 第 56564 列的 542 mg 指 avibactam sodium，含量描述另明載相當於 avibactam 500 mg。配製後每 mL 分別為 131.2、43.7 mg，僅列在 `reconstituted_mg_per_ml`。沒有以分子量或濃度推算每瓶含量。

Git 與文件網站保存的[11 組重播](architecture/audits/tw-vials-r11-v2.json)保留原來九組結果。新增兩筆分別得到 label_strength_match 和 no_exact_strength。兩筆的 composition_check 仍為 stop，因兩列處方標示皆空白。次 ATC J01DF01 不得替代主碼。單一規格核對未改變 52/82 筆抗生素候選、固定群組或臨床判斷。

tw_vial_equivalents.json 以指紋綁定 tw_vials.json。將兩份仿單分別保存為「vial-prior-完整證號.html」和「完整證號.html」，包裝保存為「vial-panel-完整證號.pdf」。與原有 12 份仿單放在同一目錄。兩次取得的 HTML 指紋不同，第 1.1 節正規化內容相符。生效日未知，Agent 轉錄尚未獨立覆核。

```bash
uv run --locked python scripts/tw_vial_replay.py .cache/vial-pages .cache/tw/r11.db .cache/vials-v2.json
```

#### 多規格比較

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
