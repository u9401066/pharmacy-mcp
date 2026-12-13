# 讓 Agent 查證藥品身分、作用機制與研究差異

![Pharmacy MCP 以單一受控查詢路由至 FHIR、公共 API 與組織知識](assets/pharmacy-mcp-hero.svg)

<div class="pharmacy-hero" markdown>

從一張台灣藥證出發，核對完整成分、連結交互作用機制，並分辨研究量測的是藥物濃度、替代終點或臨床事件。Agent 可以透過 Plugin 使用 `query_pharmacy`，保留來源、日期與尚未解決的差異。

一般概念可直接解釋。需要核對產品或研究時，先讀[查詢與停止規則](agent-plugin.md)。[Agent 效益評測](agent-evaluation.md)說明如何驗證工具是否改善回答，目前未有對照結果。

[5 分鐘開始使用](agent-harness.md){ .md-button .md-button--primary }
[查看資料來源](data-sources.md){ .md-button }

</div>

[台灣藥證藥理比較](agent-plugin.md#tw-profile) · [研究追溯與未解差異](architecture/ddi-evidence.md) · [1.0.0a2 發布準備](release-alpha2.md)

<div class="grid cards" markdown>

-   :material-shield-check:{ .lg .middle } **穩定的 Agent 輸出**

    ---

    MCP `outputSchema`、七欄固定 envelope、deterministic renderer，以及
    `pharmacy-query-contract` prompt 共同防止格式漂移。

-   :material-source-branch:{ .lg .middle } **多來源、可追溯**

    ---

    每個 provider 保留來源 URI、版本、warning 與 error；單一來源失敗時，
    已成功資料仍以 `partial` 回傳。

-   :material-flag:{ .lg .middle } **台灣健保整合**

    ---

    以版本化 NHI 索引核對健保碼、藥價和有效日期。TFDA 藥證另查，
    未確認產品映射前分開呈現。

-   :material-hospital-building:{ .lg .middle } **院內預設接軌**

    ---

    設定 endpoint 即可啟用 read-only FHIR R4/R5 藥品、醫囑、調劑和
    Inventory/Supply 查詢，並能檢查 CapabilityStatement；組織資料連接器採
    operator allowlist。

</div>

## 快速查詢

=== "MCP tool"

    ```json
    {
      "query": "warfarin",
      "capabilities": ["identity", "label", "reimbursement", "formulary"],
      "sources": ["rxnorm", "dailymed", "tw-tfda", "tw-nhi", "local-formulary"],
      "limit": 10,
      "output_format": "json_compact",
      "locale": "zh-TW"
    }
    ```

=== "CLI"

    ```bash
    uv run pharmacy-query warfarin \
      --source local-formulary \
      --capability formulary \
      --format json_compact
    ```

=== "Python"

    ```python
    response = await PharmacyHarness().query(
        "warfarin",
        capabilities=["formulary"],
        sources=["local-formulary"],
        output_format="json_compact",
    )
    ```

## 統一資料流

![Pharmacy MCP clients、閘道分層、provider、回應契約與信任邊界](assets/pharmacy-mcp-architecture.svg)

!!! warning "臨床安全界線"
    本專案提供參考資料整合與可追溯查詢，不取代藥師、醫師或經核准的臨床
    決策支援系統。公開資料的缺漏與延遲會如實保留在 warnings/errors。

## 目前可直接使用

- RxNorm/RxClass、openFDA、DailyMed、PubChem、MedlinePlus Connect
- 台灣 TFDA 與健保署官方藥品項目月資料
- FHIR R4/R5 medication、patient order/dispense、inventory/supply
- operator-configured SOAP/WCF 藥品資料（field allowlist + TTL cache）
- PDF、DOC/DOCX、CSV、XLS/XLSX、Markdown、text
- 文件搜尋提供 SHA-256、行/字元 locator，並能用 opaque ID 安全調閱片段
- read-only SQLite、vendor-neutral vector gateway、固定 HTTPS 文件
- 原有劑量、交互作用、院內 formulary 與處方 workflow tools
- 具來源、假設、限制與驗證 fixtures 的 PK/DDI formula/simulation tools

需要商業授權的 DrugBank、FDB 與 Micromedex 只列入 catalog，不會被靜默
抓取或假裝已啟用。
