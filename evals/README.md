# Agent 效益評測維護紀錄

依[評測規格](../docs/agent-evaluation.md)整理問題與核對方法。開發案例可以公開討論，**不計入正式 100 題，也不能用來宣稱模型效益**。正式題庫由另一批獨立核對的問題組成，執行時隔離工作區和參考答案。

## 第一期起點 · 2026-12-13

| 項目 | 進度 |
|---|---|
| 公開校準 | 九類各一題，未經獨立覆核 |
| 正式題庫 | 0 / 100 題完成獨立核對 |
| 四組比較 | 未執行，品質與成本增量未知 |
| 工程與資料 | 程式基線 `92f9afc`，台灣 [r4 快照與來源指紋](../docs/architecture/audits/tw-20261213-r4.json)，[八組案例及圖譜指紋](../docs/architecture/audits/tw-profile-cases-20261213.json) |

## 如何校準

1. 同一批次只讀 [questions.json](questions.json) 的問題。時間範圍固定於 2026-12-13 的資料觀測，不能據此宣稱後續狀態。
2. 由審閱者另開 [review.json](review.json)，以題號找到必要項、禁止推論與來源線索。TFDA 列號只適用於上述指紋，藥理仿單版本見 [tw-profile/1](../src/pharmacy_mcp/data/tw_profiles.json)，文獻見 [PMID 索引](../src/pharmacy_mcp/data/ddi_evidence.json)。要確認原文仍須回到主管機關或論文。
3. 對照必要項逐一註記正確、遺漏、錯誤或無法核對。觸發禁止推論時，即使成分正確也要記為錯誤。來源變更或審閱者有歧見時保留差異，另開版本。
4. 以下命令只示範如何手動重播來源查詢。例行 pre-commit 只驗證離線資料關聯，不啟動模型或四組實驗。

```bash
# DEV-03、DEV-09 需要已設定的同版 tw-graph/2，缺少時記為環境缺口
pharmacy-query 衛署藥輸字第025326號 --source tw-profile
pharmacy-query 衛署藥製字第049719號 --source tw-graph
# DEV-07 使用套件內建的研究索引
pharmacy-query omeprazole --source ddi-evidence --context-json '{"partner":"clopidogrel"}'
```

以 DEV-03 為例，第二版已補足 aspirin。要重現原題請使用基線 `92f9afc`。來源列可以辨認兩個成分，但基線的作用映射仍不完整。只列出 clopidogrel 就宣稱已完成整張處方的分析，會同時漏掉一個成分並超出證據範圍。若日後補全映射，應新增新版案例，保留本版停止條件。

## 下一批

優先從未公開校準的複方、相近名稱與批號異動選出相異產品，先核對官方資料，再建立盲測參考。每輪交接記錄任務版本、審閱範圍、兩條主線增量、前後分母、未解原因、授權和環境缺口。正式評測尚需獨立審閱、四組隔離環境、成本紀錄與執行授權。
