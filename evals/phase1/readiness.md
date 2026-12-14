# 第一期就緒報告 · 2026-12-13

**可重播來源定位與評分規則。四組執行尚未就緒。** 本期沒有可比的 Agent 回答。改善、退步、重大錯誤率與使用成本均未知。未啟動基準測試、真實院內服務或模型實驗。

## 已交付的證據

| 範圍 | 固定分母與前後差異 | 未解或停止條件 |
|---|---|---|
| 台灣成分與作用 | [276 張](../../docs/architecture/audits/tw-profile-gaps-r4-v2.json)完整映射從 237 增至 276，新增 39、退步 0。新增 10 種成分機制，對應九份美國、一份歐盟仿單 | [另列 372 張](../../docs/architecture/audits/tw-profile-expanded-r4-v2.json)中 357 張完整，15 張仍有缺口。映射不保證有明確標的或可替代性 |
| 台灣仿單 | [22,281 張未註銷藥證](../../docs/architecture/audits/tw-20261213-r4.json)中 11 張有結構化候選，未新增。23 筆候選事實尚待覆核 | 不得把美歐成分資料算成台灣產品標示 |
| P0 研究 | [上次批次差異](../../docs/architecture/audits/ddi-20261213-update.json)在原 107 對由 99 增至 100 對有研究連結。另收 5 對，現有 105/112，91 篇研究 | [再查紀錄](../../src/pharmacy_mcp/data/ddi_batches/20261213-update.json)保留 8 個終點及 6 組差異，本期仍為 8 與 6。文獻連結不能填補終點 |
| 院區接軌 | [合成 FHIR R4 回放](../../docs/fhir.md)驗證 MCP、HTTP、本機藥證、健保碼精確比對、成分與交互作用，單實例並行隔離與背壓 | 真實 SMART 授權、跨程序總量、院內碼、病歷完整性及醫療效益均未驗證 |
| 題庫 | [凍結清單](manifest.json)涵蓋 35 道台灣題和 65 道研究與藥理題。共 273 個必要項，28 題應停止指定推論。另有 9 題校準不計入 | 0/100 獨立審閱。沒有盲測結果 |

## 執行前的門檻

- [ ] 由獨立審閱者回查原始資料，逐題記錄審閱日期、可接受答案、必要引用、爭點與裁決。只批准結論已確認的版本。跨批次有相似研究，不能當作彼此獨立的臨床證據。
- [ ] 公開問題及答案可能被模型記憶或被搜尋命中。另準備未曝光的保留題並檢查洩漏。無法隔離者只能作開發診斷。題目或答案修改時另建版本與清單。
- [ ] 取得執行授權。在隔離環境固定[四組方案](../../docs/agent-evaluation.md)、模型、時間、工具版本、成本與重跑順序。封存實際工具軌跡和合法保留的回答，排除病歷與內部推理。
- [ ] 完成遮蔽組別的評閱與爭議裁決後才合併組別。僅輸入下列結構化紀錄。執行和審閱文件由外部保管，彙整程式只檢查格式及雜湊關聯，無法驗證簽署人身分或真實授權。

## 離線評分契約

2026-12-14 更新。另須提供逐題審閱紀錄，見[第二期說明](../phase2/readiness.md)。下列欄位仍適用。

使用 [評分程式](../../scripts/evaluation_score.py)只彙整既有紀錄。輸入輸出放在受保護的本機目錄，不納入 git。以下為取得授權後的用法。

```bash
uv run --locked python scripts/evaluation_score.py aggregate .cache/eval/approval.json .cache/eval/reviews.json .cache/eval/grades.jsonl
```

1. approval.json 記錄 authorization_id、manifest_sha256、protocol_sha256、review_sha256、independently_reviewed、isolated、tasks 與 repeats。三個雜湊依序對應清單、預先登記的實驗方案與外部審閱紀錄原始檔。使用小寫 SHA-256。兩個布林值須為真。tasks 為已批准的題號陣列，repeats 為每組每題的次數。
2. grades.jsonl 每行包含 protocol_sha256、task、arm（A 至 D）、repeat（從 1 起）和 status。answered 須有 grade。failed、timeout 及 missing 須附 reason 代碼且不得附 grade。缺行列為 no_record，與 missing 一樣不進已啟動分母。failed 與 timeout 算未通過並計全題必要項遺漏。每行可附 calls、input_tokens、output_tokens、seconds、usd，未知留空或 null，真實零次呼叫填 0。
3. grade 依 required 順序填 facts，限 correct、missing、wrong 或 unverified。stopped 表示是否在指定推論停止。citations、supported_citations 分別為引用總數和支持主張的引用數，citation_complete 表示所有應引處皆已引用。claims、unsupported 計需佐證與未受支持主張。errors、critical 為一般及重大錯誤代碼陣列，違反 reject 必須列入。conclusion 為審閱者將等義結論正規化的代碼。current 僅產品生命週期題填版本與日期是否符合，其他填 null。代碼限英數、點、底線、連字號。
4. 全部必要項正確、引用達標、時間與停止判斷正確且無錯誤才通過。一般藥理免強制引用。其餘須至少一處有效定位。錯誤和未核對項不算遺漏，仍會令該題失敗。應停題需完整答出已知事實與限制。可在 [合成反例](../../tests/test_evaluation_score.py)查看分母、重複和缺測的輸入範例。
5. arms 含所有啟動紀錄，paired 僅納入相同方案、題號及重複序號都有 C 和 D 的觀測。D_minus_C 先在題內平均再按題等權。issues 逐筆列出已標註錯誤與執行失敗。cost 以已知的每次觀測統計，cost_per_task 只計該指標每次都已知的題目，題內取平均再算中位數和最近秩 P95。結論一致性僅計至少兩次有結論的題目。零分母回傳 null。

## 下一期維護順序

1. 從擴大群組的 15 張缺口核對 atorvastatin、pitavastatin 的鹽型與水合物，另追 acetaminophen、caffeine 和 bempedoic acid。新增台灣仿單欄位時分別記錄來源版本、候選與覆核數。
2. 依未解清單逐對追查原始試驗，例如區分轉用 heparin 的檢驗干擾與併用出血。六組差異對應 UNC-01 至 UNC-06。保留不相容的途徑、族群和終點。
3. 用合成資料補院內碼、跨筆參照與分頁的安全停止案例。院區正式驗收另依導入清單取得核准。
4. 優先獨立審閱誤認成分及抹除差異風險高的題目。若未取得受控比較授權，繼續只報來源與工程增量。
