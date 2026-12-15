# PCE Agent Development Documentation

本目錄定義 PCE Agent 系統的架構、角色契約、流程編排、工具安全、實作階段與驗收標準。

## 文件導覽
0. [完整架構圖（系統總覽、MVP Runtime、狀態機、資料血緣）](architecture-diagrams.md)
1. [系統架構](agent-system-architecture.md)
2. [Agent 角色規格](agent-specifications.md)
3. [流程編排與狀態機](orchestration-and-state-machine.md)
4. [工具契約與安全](tool-contracts-and-security.md)
5. [實作計畫](implementation-plan.md)
6. [測試與驗收](testing-and-acceptance.md)

## 核心原則
- 先建立可測試的單一流程，再拆分 Agent；多 Agent 不是預設目標。
- Orchestrator 掌握流程、預算、停止條件與最終輸出。
- 專業 Agent 以結構化資料交換，不依賴自由格式對話。
- LLM 提出假設與語意判讀，不直接裁定物理事實。
- 所有候選保留來源、轉換軌跡、信心與待驗證項目。
- 工具採最小權限；外部副作用必須經明確授權。
- Agent runtime、模型供應商、MCP Client 與儲存層均可替換。

本目錄是設計規格，不代表 Agent 已經實作或部署。
## RCFE（核心遞迴回饋）

RCFE 是跨越整個 PCE 的控制與學習閉環，不是 Memory 附加功能。它管理不可變預測、獨立觀察、驗證、誤差歸因、L1 狀態更新、L2 模型修正、L3 架構比較、重新探索、獨立驗收與 Rollback。完整規格見 [系統架構](agent-system-architecture.md#11-recursive-cognitive-feedback-engine-rcfe)、[狀態機](orchestration-and-state-machine.md#10-recursive-cognitive-feedback-engine-rcfe-state-machine) 與 [測試驗收](testing-and-acceptance.md#8-rcfe-recursive-update-acceptance)。
