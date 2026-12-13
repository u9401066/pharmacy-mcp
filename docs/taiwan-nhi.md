# 台灣健保品項與支付價

`tw-nhi` 與 `tw-tfda` 各自執行，明確指定來源即可限制查詢。原有台灣複合結果請改讀 `data.provider_results["tw-nhi"]` 和 `data.provider_results["tw-tfda"]`。另可選用 [tw-graph 與歷史藥證](agent-plugin.md)。

健保署[健保用藥品項查詢項目檔](https://info.nhi.gov.tw/IODE0000/IODE0000S09?id=111) 是月檔。預設不由 agent 查詢觸發下載。舊版 SQLite 請從官方 CSV 重建 v3 格式，使用新的資料庫檔名。

```bash
mkdir -p .cache/nhi
curl -fL 'https://info.nhi.gov.tw/api/iode0000s01/Dataset?rId=A21030000I-E41001-001' -o .cache/nhi/r1.csv
uv run --locked python -m pharmacy_mcp.presentation.tw_snapshot nhi .cache/nhi/r1.csv .cache/nhi/r1.db
export PHARMACY_MCP_NHI_INDEX_PATH="$PWD/.cache/nhi/r1.db"
uv run --locked pharmacy-query warfarin --capability reimbursement
```

`get_nhi_data_status` 回傳建置狀態及可用的時間、列數和 SHA-256。預設建置後七天需更新（`PHARMACY_MCP_NHI_REFRESH_DAYS`）。這個時限只衡量索引年齡，仍須核對原始檔版本。既有的 `PHARMACY_MCP_NHI_AUTO_DOWNLOAD=true` 供維運方選用，會自動替換指定快取，勿指向要保留的凍結檔案。

搜尋與精確碼取價皆依台北當日檢查民國起迄日，包含邊界。空檔、無效日期與不完整資料列不可發布。未取得新鮮索引時，統一入口回 `index_unavailable` 或 `index_stale`。同碼多筆有效價格相異時，精確碼查價停止。結果不宣告個別給付資格、供貨或可替代性。支付價為零也要回查官方規定。內建規則僅供參考。
