# PCE Agent Architecture Diagrams

**狀態：** INTEGRATION_HYPOTHESIS  
**版本：** 0.1  
**用途：** 將 Agent 系統設計以可維護的 Mermaid 圖表保存，作為開發、實作與驗收共同依據。

> 本文件描述目標架構與 MVP 部署切片，不代表 Agent Runtime 已完成實作或部署。

## 1. 系統總覽：分層架構與資料流

```mermaid
flowchart TB
    U["使用者輸入<br/>概念・目標・情境・限制"]
    I["L0 Interface<br/>Intake / Normalizer"]
    O["L1 Orchestration<br/>中央 Orchestrator"]
    S[("Run State<br/>Budget・Checkpoint・Stop Rules")]

    subgraph C["L2 認知 Agent 層"]
        A["A-01 Concept Analyst<br/>概念結構化"]
        B["A-02 Polymorphic Explorer<br/>多態探索"]
        D["A-04 Concept Synthesizer<br/>概念合成"]
        X["A-07 Adversarial Critic<br/>反方挑戰"]
    end

    subgraph T["L3 確定性認知運算層"]
        T1["DECOMPOSE"]
        T2["INVERT / SCALE"]
        T3["SUBSTITUTE / TRANSFER"]
        T4["RECOMBINE / BOUNDARY_SHIFT"]
    end

    subgraph V["L4 Grounding / Validation"]
        E["A-05 Evidence Researcher<br/>外部證據"]
        G["A-06 Grounding Validator<br/>物理・因果・邏輯"]
        R["A-08 Evaluator / Ranker<br/>多維評估・Pareto"]
    end

    subgraph F["L5 記憶與可觀測性"]
        M[("A-09 Memory / Provenance")]
        L[("Run Logs / Traces / Metrics")]
    end

    subgraph AD["L6 可替換 Adapter"]
        MODEL["LLM Providers<br/>Local / Cloud"]
        MCP["MCP / Search / Tools"]
        SIM["Simulator / Vector Store"]
    end

    U --> I --> O
    O <--> S
    O --> A --> B
    B --> T1 --> T2 --> T3 --> T4
    T4 --> D
    D --> E --> G --> X --> R
    R -->|需要修正| O
    R -->|通過| O
    O --> M
    O --> L
    A -.模型呼叫.-> MODEL
    B -.模型呼叫.-> MODEL
    D -.模型呼叫.-> MODEL
    E -.查證.-> MCP
    G -.模擬驗證.-> SIM
    O --> OUT["Final Report<br/>候選・證據・限制・評估"]
    R --> OUT
```

## 2. MVP Runtime 部署圖

邏輯角色不等於獨立 LLM Agent。初期以四個 Runtime roles 承擔主要控制與認知工作，其餘先採確定性函式或服務。

```mermaid
flowchart TB
    U["User Request"] --> O["Orchestrator<br/>A-00"]
    O --> AN["Analyst Agent<br/>A-01"]
    AN --> EX["Explorer Agent<br/>A-02"]
    EX --> OP["Deterministic Operators<br/>A-03"]
    OP --> SYN["Explorer / Synthesizer<br/>A-04"]
    SYN --> VAL["Validator Pipeline<br/>A-05 ～ A-08"]
    VAL -->|修正要求| O
    VAL -->|驗證結果| O
    O --> MEM[("Memory Service<br/>A-09")]
    O --> OUT["Final Report"]
```

| Runtime／服務 | 對應角色 | 初期實作 |
|---|---|---|
| Orchestrator | A-00 | Agent＋確定性狀態機 |
| Analyst | A-01 | Agent |
| Explorer | A-02、A-04 | Agent；探索與合成分階段呼叫 |
| Transformation Operators | A-03 | Python 確定性函式 |
| Validator Pipeline | A-05～A-08 | 證據、規則、驗證及評估服務 |
| Memory | A-09 | 儲存與 provenance 服務 |

## 3. 任務狀態機

```mermaid
flowchart TD
    A["RECEIVED"] --> B["NORMALIZED"]
    B --> C["PLANNED"]
    C --> D["DECOMPOSED"]
    D --> E["EXPLORED"]
    E --> F["TRANSFORMED"]
    F --> G["SYNTHESIZED"]
    G --> H["GROUNDED"]
    H --> I["CRITIQUED"]
    I --> J["EVALUATED"]
    J --> K["COMPLETED"]

    J -->|修正候選：有限次| F
    C -->|缺少必要輸入| N["NEEDS_INPUT"]
    C -->|等待人工核准| W["WAITING_APPROVAL"]
    H -->|證據不足但已有部分結果| P["PARTIAL"]
    D -.不可恢復錯誤.-> X["FAILED"]
    E -.預算耗盡.-> P
    I -.安全限制失敗.-> X
    U["使用者取消"] --> Z["CANCELLED"]
```

每次轉移由 Runtime 檢查 schema、預算、前置條件與驗證結果；模型不能自行跳過狀態閘門。修正循環必須有限次，並記錄原因。

## 4. 候選概念資料血緣

```mermaid
flowchart LR
    C1["原始概念 A"]
    C2["原始概念 B"]
    F["概念特徵／關係／可供性"]
    OP["Transformation Trace"]
    N["新候選概念"]
    EV["Evidence Records"]
    V["Validation Results"]
    M["Metrics／Evaluation"]

    C1 --> F
    C2 --> F
    F --> OP --> N
    N --> EV --> M
    N --> V --> M
```

每個候選至少保留：
- `candidate_id`、`parent_candidate_ids`、`source_concepts`
- `transformation_trace`、`inherited_features`
- `predicted_affordances`、`goal_context`
- `constraints_checked`、`evidence_refs`、`unknowns`
- `metrics`、`status`、`rejection_reasons`

## 5. 架構邊界與原則

1. Orchestrator 擁有狀態、預算、路由、停止條件與最終報告。
2. Agent 透過具型別的結構化資料交換，不以自由格式 transcript 作為正式狀態。
3. 概念變形、圖運算、硬性限制檢查及評分優先採可重現程式。
4. LLM 輸出視為假設；外部資料視為不受信任證據；物理可行性需獨立驗證。
5. 只有互相獨立的探索分支才可平行執行；共享狀態寫入需序列化。
6. 模型、Agent Runtime、MCP Client、搜尋、向量庫及模擬器均透過 Adapter 保持可替換。
7. 多 Agent 是否優於單 Agent 尚未成立，必須以相同模型、提示、token／工具／計算預算進行公平基準測試。

## 6. 與其他開發文件的關係

- [系統架構決策](agent-system-architecture.md)
- [Agent 角色規格](agent-specifications.md)
- [流程編排與狀態機](orchestration-and-state-machine.md)
- [工具契約與安全](tool-contracts-and-security.md)
- [實作計畫](implementation-plan.md)
- [測試與驗收](testing-and-acceptance.md)
## 7. RCFE：正向認知與反向遞迴更新

~~~mermaid
flowchart TB
    subgraph FWD["Forward cognition：產生與預測"]
        C["Concept Representation"] --> X["Polymorphic Exploration"]
        X --> T["Transformation Operators"]
        T --> S["Synthesis"]
        S --> P["Prediction Manager / immutable prediction_id"]
    end
    subgraph OBS["Independent evidence and validation"]
        O["Observation Manager / independent observation_id"] --> V["Validation Engine / PASS · FAIL · UNKNOWN"]
    end
    P --> V
    V --> A["Error Attribution Engine"]
    A --> D{"Update target?"}
    D -->|L1| SU["Recursive State Updater / Concept-Candidate state"]
    D -->|L2| MR["Model Revision Engine / Schema-Operators-Search-Validator"]
    D -->|L3| AR["Architecture Review / Alternative representation"]
    SU --> R["Re-exploration"]
    MR --> VM["Versioned candidate model / Regression + held-out tests"]
    AR --> VM
    VM --> G{"Independent acceptance?"}
    G -->|PASS| PR["Promote new version"]
    G -->|FAIL| RB["Rollback to known-good version"]
    PR --> R
    RB --> R
    R --> X
    A --> MEM[("Append-only provenance / error memory")]
    V --> MEM
~~~

### RCFE control invariants

1. Prediction records are immutable; corrections create new versions.
2. Observations are independent of the model output being evaluated.
3. State update, parameter update, model-structure revision and architecture revision are distinct scopes.
4. Structural revisions require a staged version and independent acceptance.
5. Failed revisions roll back; recursion is bounded and budgeted.
6. Counterexamples, rejected hypotheses and unresolved errors remain in provenance.
