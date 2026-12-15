# PCE Agent Architecture Diagrams

**狀態：** INTEGRATION_HYPOTHESIS  
**版本：** 0.1  
**用途：** 將 Agent 系統設計以可維護的 Mermaid 圖表保存，作為開發、實作與驗收共同依據。

> 本文件描述目標架構與 MVP 部署切片，不代表 Agent Runtime 已完成實作或部署。

## 1. 系統總覽：PCE 正向認知與 RCFE 反向更新

~~~mermaid
flowchart TB
    U["User input / Goal / Context / Constraints"] --> I["Intake and normalization"]
    I --> O["Orchestrator / canonical state machine"]
    O <--> S[("Run state / budgets / checkpoints / versions")]

    subgraph FWD["Forward cognition: M1-M5"]
      A["M1 Concept decomposition"] --> B["M2 Polymorphic state space"]
      B --> D["M3 Transformation operators"]
      D --> C["M4 Exploration and path interaction"]
      D --> E["M5 Goal-conditioned synthesis"]
      E --> P["Prediction Manager / immutable prediction"]
    end
    O --> A
    P --> G["M6 Grounding and evidence checks"]
    G --> OBS["Independent Observation Manager"]
    OBS --> V["Validation Engine / PASS · FAIL · UNKNOWN"]
    V -->|PASS| CR["Critique and Evaluation"]
    CR --> OUT["Final report / candidates / evidence / limits"]

    subgraph RCFE["RCFE cross-cutting recursive feedback control plane"]
      AT["Error Attribution"]
      SU["L1 State Updater"]
      MR["L2 Staged Model Revision"]
      AR["L3 Offline Architecture Review"]
      HR["Explicit research / human approval gate"]
      EV["Held-out / regression / adversarial re-evaluation"]
      RB["Promote model version or exact rollback"]
      AT --> SU
      AT --> MR
      AT --> AR
      MR --> EV --> RB
      AR --> HR
    end
    V -->|FAIL| AT
    CR -->|revision required| AT
    SU -->|new iteration| O
    RB -->|approved model version| O
    HR -.->|separate approved experiment only| O
    V -->|PASS| CR
    V -->|UNKNOWN| STOP["PARTIAL / NEEDS_INPUT / bounded retry"]

    subgraph MEM["Append-only memory and observability"]
      M[("Predictions / observations / attribution / provenance")]
      L[("Run logs / traces / metrics")]
    end
    P --> M
    OBS --> M
    V --> M
    AT --> M
    O --> L

    subgraph AD["Replaceable adapters"]
      MODEL["Local / cloud LLM"]
      MCP["MCP / search / evidence tools"]
      SIM["Simulator / deterministic validators"]
    end
    A -.-> MODEL
    B -.-> MODEL
    E -.-> MODEL
    G -.-> MCP
    G -.-> SIM
~~~

RCFE is a control plane over M1–M7, not a terminal box after Evaluation or a Memory submodule. The Orchestrator is the only lifecycle authority; deterministic services own record immutability, scoped updates, promotion and rollback.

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

## 3. 任務狀態機（唯一權威版本）

The canonical state lifecycle is maintained in [orchestration-and-state-machine.md](orchestration-and-state-machine.md#2-canonical-integrated-state-lifecycle). This diagram is a synchronized view, not an independent definition.

~~~mermaid
flowchart TD
  A["RECEIVED"] --> B["NORMALIZED"] --> C["PLANNED"] --> D["DECOMPOSED"]
  D --> E["EXPLORED"] --> F["TRANSFORMED"] --> G["SYNTHESIZED"]
  G --> H["PREDICTED"] --> I["GROUNDED"] --> J["OBSERVED"] --> K{"VALIDATED"}
  K -->|PASS| L["CRITIQUED"] --> M["EVALUATED"] --> N["COMPLETED"]
  K -->|FAIL| O["ATTRIBUTED"]
  O --> P["STATE_UPDATED"]
  O --> Q["MODEL_REVISION_PROPOSED"] --> R["MODEL_REVISION_TESTED"]
  R -->|PASS| S["MODEL_PROMOTED"]
  R -->|FAIL| T["ROLLBACK"]
  O --> U["ARCHITECTURE_REVIEW / offline"]
  P --> V["RE-EXPLORED"]
  S --> V
  T --> V
  U -.-> U2["Offline architecture experiment; separate approval"]
  V --> E
  K -->|UNKNOWN| W["PARTIAL / NEEDS_INPUT / bounded retry"]
~~~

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
## 7. RCFE 控制不變條件

1. Prediction, Observation, ValidationResult and Attribution are append-only; never rewrite history.
2. The Orchestrator is the only state-transition authority; the state machine in Section 3 is synchronized with the canonical specification.
3. L1 state updates cannot mutate shared model structure.
4. L2 model changes are staged, versioned and independently evaluated before promotion.
5. L3 architecture changes remain isolated research branches until explicit approval.
6. Observations must declare epistemic type and independence; generated predictions cannot validate themselves.
7. Failed revisions restore the exact known-good version.
8. All recursive loops have bounded cycle, candidate, time, token, tool and cost budgets.
9. Counterexamples, rejected candidates, UNKNOWN outcomes and rollback events remain queryable.


## 8. L4 跨世代演化控制圖

~~~mermaid
flowchart TB
  subgraph TASK["Task-level PCE / RCFE"]
    T["Task Orchestrator"] --> R["Validated task runs"]
    R --> E["Evidence, outcomes, failure attribution"]
  end

  subgraph EVO["L4 Evolution Controller — campaign-level"]
    B["Freeze baseline + evaluator + budgets"]
    P["Population of versioned SystemGenomes"]
    V["Typed mutation / recombination"]
    C["Compatibility and sandbox checks"]
    F["Multi-objective fitness evaluation"]
    Q["Pareto selection + Quality-Diversity archive"]
    H["Held-out / adversarial / OOD challenger gate"]
    G["Commit generation or rollback"]
    B --> P --> V --> C --> F --> Q --> H --> G
    G -->|accepted parents| P
  end

  E -->|validated history only| P
  H -->|task suites| T
  G -->|approved champion version| T
  G -->|rejected generation| B
~~~

L4 consumes validated, provenance-complete outcomes from task runs. It may create new candidate SystemGenomes, but every candidate must return through the ordinary task-level RCFE validation and evaluation gates. The generation loop is not an infinite task retry loop.

## 9. L4 演化資料血緣

~~~mermaid
flowchart LR
  P1["Parent SystemGenome"] --> M["Typed mutation / recombination"]
  P2["Parent SystemGenome"] --> M
  M --> C["Child SystemGenome + immutable diff"]
  C --> R["Sandbox run manifests"]
  R --> F["Fitness vector + hard constraints"]
  F --> S["Pareto set / QD archive"]
  S --> H["Independent challenger evaluation"]
  H -->|pass| G["Committed generation"]
  H -->|fail| X["Rejected / rollback"]
  G -->|parent lineage| M
~~~

The per-task state machine remains authoritative for each sandbox run; L4 only governs the population and generation lifecycle.
