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

RCFE 是橫跨 M1–M7 的控制與學習層。**唯一權威狀態機**位於 [orchestration-and-state-machine.md](orchestration-and-state-machine.md#2-canonical-integrated-state-lifecycle)；其他文件與圖表必須與其一致。

- [整體架構與 RCFE 控制層](agent-system-architecture.md#11-recursive-cognitive-feedback-engine-rcfe--cross-cutting-control-plane)
- [正向／反向整合架構圖](architecture-diagrams.md#1-系統總覽pce-正向認知與-rcfe-反向更新)
- [唯一權威狀態機](orchestration-and-state-machine.md#2-canonical-integrated-state-lifecycle)
- [交錯實作計畫](implementation-plan.md#4-開發階段與-rcfe-交錯實作順序)
- [RCFE 驗收規格](testing-and-acceptance.md#8-rcfe-recursive-update-acceptance)

RCFE 的 L1 狀態更新、L2 模型結構修正與 L3 架構遞迴是不同更新範圍。預測不可覆寫、觀察必須獨立、修正必須版本化、模型升級必須獨立驗收，失敗可 Rollback。

本目錄是設計規格，不代表功能已實作或通過測試。


## L4：跨世代遞迴進化

L4 是跨多次任務與多個系統世代的 campaign-level evolution，不是單次任務的另一個狀態，也不等同 L3 架構候選比較。由獨立 Evolution Controller 管理族群、譜系、品質多樣性、世代驗收、晉升與回復。

- [L4 架構定義與演化規則](../architecture/overview.md#610-l4--multi-generation-evolutionary-recursion)
- [Evolution Campaign 狀態機](orchestration-and-state-machine.md#11-l4-evolution-campaign-state-machine)
- [Evolution Controller 角色契約](agent-specifications.md#10-a-10-evolution-controller)
- [L4 實作階段](implementation-plan.md#phase-h--l4-multi-generation-evolution)
- [L4 驗收規格](testing-and-acceptance.md#87-l4-multi-generation-evolution-acceptance)

L4 未通過多代、跨任務、獨立測試前，不得宣稱系統已具備持續自我進化能力。
