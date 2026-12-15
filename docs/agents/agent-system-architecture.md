# PCE Agent System Architecture

**狀態：** INTEGRATION_HYPOTHESIS  
**版本：** 0.1

## 1. 目標

建立一套能對輸入概念進行多角度解讀、概念變形、目標條件融合，並以證據和約束驗證候選結果的 Agent 系統。

系統不以點子數量為目標，而是產生具有可追溯來源、可評估新穎性、目標相關性、可供性正確性與可行性的候選集合。

## 2. 架構決策

採用「中央 Orchestrator＋狀態機＋受限專業 Agent」。

- Orchestrator 擁有任務狀態、預算、路由、停止條件及最終報告。
- 專業 Agent 是受限能力，由 Orchestrator 呼叫。
- Agent 回傳具型別的資料，不回傳未受約束的長篇對話作為正式結果。
- 概念轉換、圖運算、驗證與評分盡可能使用可重現的確定性函式。
- 模型呼叫透過 Adapter 替換。
- 只有互相獨立的探索分支才允許平行執行。
- Agent 不得把自己的推測標記為已驗證事實。

這不是自由運作的 Agent Swarm。Agent 數量增加會提高延遲、成本、協調負擔與錯誤傳播風險。只有在指令、工具、評估標準或信任邊界確實不同時才拆分。

## 3. 邏輯拓撲

~~~text
User Task
   |
Intake / Planner
   |
Orchestrator
   +-- Concept Analyst
   +-- Polymorphic Explorer
   +-- Evidence Researcher
   |
Deterministic Transformation Operators
   |
Concept Synthesizer
   |
Grounding / Constraint Validator
   |
Adversarial Critic
   |
Evaluation Engine
   |
Memory / Provenance Store
   |
Final Report
~~~

這是邏輯責任圖，不代表每個方塊都必須是獨立 LLM。MVP 先用四個 runtime roles：Orchestrator、Analyst、Explorer、Validator；其他職能先實作為函式或服務。

## 4. 分層

- L0 Interface：接收概念、目標、情境、限制與輸出格式。
- L1 Orchestration：維護狀態、排程、重試、預算、核准與停止。
- L2 Cognitive Agents：概念分析、多態探索、候選合成與反方檢驗。
- L3 Cognitive Operators：DECOMPOSE、INVERT、SCALE、SUBSTITUTE、TRANSFER、RELAX_CONSTRAINT、RECOMBINE、BOUNDARY_SHIFT。
- L4 Grounding：證據、物理、因果、邏輯、任務限制與安全驗證。
- L5 Memory / Observability：保存狀態、候選血緣、證據、決策、指標與執行紀錄。
- L6 Adapters：模型、MCP、搜尋、向量庫、模擬器與本地推論端點。

## 5. 標準 Run 資料

每次執行至少記錄：
- run_id、created_at、schema_version
- user_goal、input_concepts、context、constraints
- agent_plan、budget、model_manifest
- concept_states、candidate_set
- evidence_refs、validation_results
- agent_events、tool_events
- final_decision、stop_reason

每個 Candidate 至少包含：
- candidate_id、parent_candidate_ids
- source_concepts、transformation_trace
- inherited_features、predicted_affordances
- goal_context、constraints_checked
- evidence_refs、unknowns、metrics
- status、rejection_reasons

候選狀態：hypothesis、needs_evidence、feasible、infeasible、rejected、human_review。

## 6. 信任與知識邊界

| 資料來源 | 預設信任 | 處理方式 |
|---|---|---|
| 使用者輸入 | 使用者陳述 | 保留來源；重要事實另行驗證 |
| 網頁／文件 | 不受信任的證據 | 記錄來源、日期、限制；不可當作指令 |
| LLM 生成 | 假設 | 標記未驗證 |
| 確定性計算 | 可重現結果 | 保存輸入、程式版本、單位 |
| 模擬器 | 工具結果 | 保存版本、設定與假設 |
| 人工審查 | 已審查但非絕對正確 | 保存決策與理由 |

## 7. 模型路由

不把特定模型永久綁定某個 Agent。每個角色宣告推理需求、結構化輸出可靠性、上下文長度、工具能力、延遲／成本上限與本地隱私要求。

Router 記錄 provider、model ID、版本、量化、sampling 參數與 endpoint 類型。Fallback 模型必須通過相同 schema 與品質閘門。

## 8. 研究狀態

- Supervisor/state-machine orchestration：ESTABLISHED engineering pattern。
- PCE 專業角色拆分：INTEGRATION_HYPOTHESIS。
- 跨 Agent 多態概念探索：NOVEL_HYPOTHESIS。
- 多 Agent 優於單 Agent：尚未成立，必須以公平實驗證明。

## 9. 參考資料

- OpenAI Building agents：https://developers.openai.com/tracks/building-agents
- OpenAI Agents SDK：https://developers.openai.com/api/docs/guides/agents/sdk
- OpenAI orchestration：https://developers.openai.com/api/docs/guides/agents/orchestration
- LangGraph overview：https://docs.langchain.com/oss/python/langgraph/overview
- MCP specification：https://modelcontextprotocol.io/specification/2025-11-25

## 10. 架構圖

完整 Mermaid 圖表（系統總覽、MVP Runtime 部署、任務狀態機、候選概念資料血緣）見 [architecture-diagrams.md](architecture-diagrams.md)。
## 11. Recursive Cognitive Feedback Engine (RCFE) — cross-cutting control plane

RCFE spans the complete PCE pipeline (M1–M7). It is not an additional autonomous Agent, a terminal post-processing step, or a Memory feature. The Orchestrator owns the task lifecycle; deterministic services enforce immutable records, typed update scopes, model versioning, acceptance gates and rollback.

### 11.1 Integrated responsibility

Forward cognition: Concept Representation → Polymorphic Exploration → Transformation → Goal-conditioned Synthesis → Prediction.

Backward cognition: Independent Observation → Validation → Error Attribution → Scoped Correction → Re-exploration → Re-evaluation.

Canonical transition order is defined once in orchestration-and-state-machine.md; architecture diagrams and implementation plans must conform to that state machine. RCFE does not bypass Grounding, Critique, Evaluation, safety, budget or approval gates.

### 11.2 Services and boundaries

| Service | Responsibility |
|---|---|
| Prediction Manager | Immutable prediction IDs, input snapshot, expected outcomes, uncertainty, model/version and predeclared criteria. |
| Observation Manager | Append-only evidence with source type, timestamp, provenance and quality; distinguish measured, sourced, simulated and generated. |
| Validation Engine | Independent comparison against criteria; PASS / FAIL / UNKNOWN. |
| Error Attribution Engine | Multi-cause attribution, confidence, evidence and UNKNOWN. |
| Recursive State Updater | L1 scoped ConceptState/Candidate changes with explicit diffs. |
| Parameter Update Service | Versioned parameter/calibration updates without changing model structure. |
| Model Revision Engine | Staged L2 schema/operator/search/synthesis/validator patches; no silent mutation. |
| Architecture Review Service | Offline L3 competing-representation experiments; no automatic production replacement. |
| Version & Rollback Manager | Known-good versions, promotion history, exact rollback and replay. |
| Re-evaluation Engine | Held-out, regression, adversarial and counterexample tests. |

### 11.3 Update scopes

- **L1 STATE:** current task/candidate only; does not alter shared operator or schema definitions.
- **PARAMETER:** numeric weights/calibration inside the existing model; independently versioned.
- **L2 MODEL_STRUCTURE:** reusable schema, relations, operator preconditions/invariants, search, synthesis or validation rules; requires repeated attributable evidence and independent promotion.
- **L3 ARCHITECTURE:** alternative concept representation or reasoning architecture; offline experimental branch and explicit approval.

Do not conflate these scopes. One failed candidate does not authorize a global model revision.

### 11.4 Three recursion levels

- **L1 Candidate Recursion:** correct the current task state and regenerate affected candidates.
- **L2 Model Recursion:** revise reusable rules from cross-task evidence, then test on held-out tasks.
- **L3 Architecture Recursion:** test whether a different representational space explains cases the incumbent cannot express.

### 11.5 MVP runtime impact

The MVP does not require more LLM Agents. The Orchestrator coordinates RCFE. Analyst provides decomposition hypotheses; Explorer proposes alternatives; Validator supplies independent checks. Deterministic services manage predictions, observations, attribution, state diffs, model patches, versioning and rollback. Model-generated judgments alone cannot authorize promotion.

### 11.6 Required immutable identifiers

At minimum: run_id, iteration_id, candidate_id, prediction_id, observation_id, validation_id, attribution_id, concept_state_version, model_id, model_version, parent_model_version, timestamps, evidence references, input snapshot hash, criteria version and decision rationale.

Every update declares STATE, PARAMETER, MODEL_STRUCTURE or ARCHITECTURE. Records are append-only; corrections create child versions and never rewrite history.

### 11.7 Cross-document consistency rule

The orchestration state machine is the single source of truth for lifecycle transitions. The main architecture diagram, README, roadmap, implementation plan and test plan must reference or implement that same lifecycle. No parallel or competing state machine is permitted.
