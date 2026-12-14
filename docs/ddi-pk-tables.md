# 交互作用原研究的終點與樣本數

研究藥量、間隔與檢測值只描述實驗條件。此層未經專業覆核，沒有藥政生效日，不可用來決定給藥、替換藥品或推論臨床安全。

## 從台灣藥證與成分查同一個問題

Python、CLI 與 MCP 的共用查詢都讀取同一份隨包資料。以下第一個查詢需要另建 [台灣本機圖譜](https://github.com/u9401066/pharmacy-mcp/blob/main/README.zh-TW.md) 並指向 r11。其餘只用隨包資料。

```python
import asyncio
from pharmacy_mcp.application.harness import PharmacyHarness


async def show():
    h = PharmacyHarness()
    for query, source, ctx in [
        ("衛署藥製字第043966號", "tw-profile", {"interactor": "digoxin"}),
        ("clarithromycin", "ddi-evidence", {"partner": "digoxin"}),
        ("edoxaban", "ddi-evidence", {"partner": "itraconazole"}),
        ("apixaban", "ddi-evidence", {"partner": "voriconazole"}),
    ]:
        result = await h.query(query, sources=[source], context=ctx)
        data = result.data["provider_results"][source]
        if source == "tw-profile":
            if not data["ddi"]:
                continue
            data = data["ddi"][0]["result"]
        for row in (data["pk_tables"] or {}).get("rows", []):
            print(row["pmid"], row["stop"], row["endpoints"])


asyncio.run(show())
```

`pk_tables` 按本頁 PMID、作用藥與受影響成分三者精確連結。研究比較僅連結同研究兩側。角色、途徑假說或相同藥類都不會外推。空值表示本頁沒有這批表格。歷史批次原有的摘要或全文狀態維持不變，新增的原表查核獨立記錄在 `pk_sha256`。遇分頁依 `next_cursor` 續查。每列 `pmid` 對應 `studies` 的原文，`publisher_table` 對應 `sources` 中核對過的出版社資料。不同網站刊載同篇文章只計一份研究。

- [PMID 12848773 表 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC1884337/#tbl1) 的 digoxin 口服 AUC₀–₂₄ 有 12 人，靜脈子組有 3 人，因注射部位事件提前停止。給予 clarithromycin 的提前時間分別為 30 與 120 分鐘。靜脈子組沒有提供差值信賴區間或 p 值。口服總腎清除率與非腎絲球腎清除率各分析 10 人，p 值為 0.09 與 0.03。表中差值區間按用藥減安慰劑保留，勿與摘要報告的減少幅度混用。與 PMID 12362931 的差異尚無法歸因，這次未能取得該篇的出版商全文。
- [PMID 34273071](https://pmc.ncbi.nlm.nih.gov/articles/PMC8761715/#Tab2) 有 12 名健康受試者。6 種 azole 與 3 種口服微劑量藥物形成 18 個配對。AUC∞、Cmax、腎與非腎清除率各自列出兩組幾何平均及各自的 95% CI。區間並非比值的區間。例如 apixaban 併 voriconazole，AUC 有顯著變化，Cmax 則未達顯著。不能以組內檢定做藥間排名。
- Edoxaban 併 itraconazole 時，[正文](https://link.springer.com/article/10.1007/s40262-021-01051-9) 的 AUC 與 Cmax 倍數亦出現在同篇 isavuconazole 段落。[原表 2 的數值頁](https://link.springer.com/article/10.1007/s40262-021-01051-9/tables/3) 列 AUC∞ 51.7 與 96.0 ng·min/mL、Cmax 132 與 272 pg/mL。正文數字僅保留在 `discrepancy.disputed_text_only`，禁止當作已確認倍數，也不能從表格自行反算。附件圖 1 只涉及 ketoconazole。EudraCT 當次未提供公開結果，Crossref 未列更正關係，仍需勘誤或原始分析。

## 重建與驗收

[固定分母報告](architecture/audits/ddi-20261214-pk-tables.json) 比較 4c3ce22 與本批。新增欄位能重播的配對從 0/112 到 19/112，6 組差異中從 0 到 2 組附上原表。此分子只計本層的結構化表格。已有的 105 組原研究連結沒有增加，仍有 [8 組指定終點及 6 組研究差異](architecture/audits/ddi-20261214-revisit-queue.json) 待解。

在 [隨包索引](https://github.com/u9401066/pharmacy-mcp/blob/main/src/pharmacy_mcp/data/ddi_pk_tables.json) 的 `studies[].source` 和 `sources` 按 URL 與 file 取得合法原件。以 2026-12-14 當次雜湊相符的 9 個本機檔案重建，原件不入庫。出版社的網址序號包含未編號的摘要表，需核對成分、表題、劑量與所有欄位。頁面或版本若變更先另案比對，不能沿用舊觀測日期或覆寫凍結檔案。

```bash
uv run --locked --extra dev python scripts/ddi_pk_tables.py /path/to/captures /tmp/replayed-pk.json
PHARMACY_VERIFY_PK_DIR=/path/to/captures git hook run pre-commit -- --release
```

僅暫存相關變更時使用本機 hook。提供來源目錄時逐位元組核對重建輸出，未提供時只執行離線反例與固定分母回放。新版本須保留舊依據、未解項目與各自的下一步。
