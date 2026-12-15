# Tool Contracts and Security

## 1. 工具設計

工具必須狹窄、具型別且有能力範圍。工具描述不是權限授權。

每個工具宣告：name/version、purpose、input/output JSON Schema、read/write/execute 分類、required scopes、timeout/retry、idempotency、data sensitivity、audit fields。

概念運算與評分優先使用純函式。所有外部 I/O 經 Adapter。

## 2. 工具分類

| 類型 | 例子 | 預設政策 |
|---|---|---|
| Pure compute | 概念轉換、候選評分 | 在 Run 預算內允許 |
| Read-only retrieval | 搜尋論文、讀公開文件 | 允許但記錄來源 |
| Local data read | 讀專案記憶 | 限定路徑與權限 |
| External write | 建 Issue、發布報告 | 需要核准 |
| Code execution | 執行生成程式、模擬器 | 隔離沙箱，預設無密鑰／無網路 |
| Irreversible action | 購買、轉帳、刪除 | 預設停用，逐次明確核准 |

## 3. MCP 整合

MCP 是互通協定，不是安全邊界本身。

- 固定可信任 server identity 與版本。
- 僅暴露必要 tools/resources。
- 驗證所有輸入與輸出。
- 授權由 Host／Runtime 強制執行。
- Tool descriptions、resource text 與回傳內容均視為不受信任。
- 敏感資料暴露與重要操作需明確同意。
- 依 transport 使用適當認證與秘密管理。
- 記錄 server identity、tool name、參數 hash、結果狀態與 latency。
- 未知工具預設拒絕。

不得讓 LLM 自行安裝或授權 MCP Server。

## 4. Prompt Injection

網頁、文件、Issue comment、工具輸出與模型生成內容皆是資料，不是系統指令。

防護：
1. 將指令與證據 payload 分離。
2. 保留來源與信任標籤。
3. 未經必要性與核准，不把密鑰放入 Agent context。
4. 處理不受信任內容的 Agent 使用受限工具集。
5. 工具參數依 schema 與政策再次驗證。
6. 外部副作用必須經人工核准。

## 5. Secrets 與隱私

- 憑證存放於 OS Keychain 或 Secret Manager。
- 禁止將 API keys、tokens、cookies、PAT commit 到 Git。
- 不得把 secrets 放入 prompts、traces、例外訊息或 benchmark fixtures。
- 持久化日誌前先遮蔽敏感值。
- 使用最小權限憑證並制定輪替政策。
- 定義使用者資料與 trace 的保存期限及刪除政策。

## 6. 沙箱

程式執行必須使用 disposable workspace：非 root、唯讀 base filesystem、明確 writable workspace、CPU／記憶體／程序／時間限制、預設關閉網路、不掛載 host keychain／SSH agent／cloud credentials、匯出前掃描 artifacts。

即使另一個 Agent 已審查，模型生成程式仍視為不受信任程式碼。

## 7. 工具錯誤語義

工具結果必須區分 SUCCESS、NOT_FOUND、INVALID_INPUT、UNAUTHORIZED、RATE_LIMITED、TIMEOUT、UPSTREAM_ERROR、POLICY_BLOCKED。不得把工具錯誤轉成捏造事實；部分檢索必須回報 PARTIAL。

## 8. 安全參考

- MCP Specification：https://modelcontextprotocol.io/specification/2025-11-25
- MCP Tools：https://modelcontextprotocol.io/specification/2025-11-25/server/tools
- OWASP Agentic AI Threats and Mitigations：https://genai.owasp.org/resource/agentic-ai-threats-and-mitigations/
- OpenAI Agents SDK：https://developers.openai.com/api/docs/guides/agents/sdk

實作時必須依選定的 MCP specification 與 SDK 版本重新檢查安全要求。