# Agent Implementation Plan

## 1. 技術策略

先建立 framework-neutral domain core 與明確 orchestration interface，不要一開始就把領域邏輯綁進單一供應商 SDK。

建議分層：
- Python domain core：Pydantic／dataclasses 與確定性 operators。
- Orchestration adapter：先實作明確 state machine；再評估 OpenAI Agents SDK 或 LangGraph。
- Model adapters：供應商 client 統一介面。
- Tool adapters：MCP 與 native functions 使用型別化契約。
- Persistence：本機開發先 SQLite；先定義 repository interface。
- Observability：結構化 JSON events 與 trace IDs。

Framework 選擇須在最小 vertical slice 與依賴/API 審查後決定；本文件不預先指定。

## 2. MVP Runtime

1. Orchestrator：狀態機、預算與最終報告。
2. Concept Analyst：typed decomposition 與不確定性。
3. Explorer/Synthesizer：替代角色、變形候選與概念融合。
4. Validator/Critic：限制、反例與接受狀態。

Transformation operators 實作成一般函式。第一階段 Evidence lookup 與 Memory 使用 services，不建立自主 Agent。

## 3. 目標目錄

~~~text
src/pce/
  agents/             # agent definitions and prompts
  orchestration/      # state, transitions, budgets, events
  schemas/            # run, concept, candidate, evidence, evaluation
  operators/          # decomposition, inversion, scale, substitution...
  exploration/        # classical search and diversity
  grounding/          # rules, physics, evidence checks
  tools/              # contracts, registry, MCP adapter
  memory/              # repository and SQLite store
  evaluation/          # metrics, benchmark, experiment runner
  adapters/models/     # model providers
  adapters/simulators/ # simulation providers
tests/
  unit/
  integration/
  security/
  evaluations/
~~~

這是目標結構，不代表這些模組目前已存在。

## 4. 開發階段與 RCFE 交錯實作順序

RCFE is a cross-cutting capability implemented incrementally. It must not be postponed until after advanced exploration, quantum-inspired search, Agent scaling or Memory. Its foundational contracts are part of Phase A; L1 is added once a forward slice can be validated; L2 follows reliable provenance and independent validation; L3 remains an offline research track.

### Phase A — Contracts first (including RCFE foundation)
- Define Run, AgentTask, ConceptState, Candidate, Evidence, ToolResult and Evaluation schemas.
- Define immutable Prediction, append-only Observation, ValidationResult and ErrorAttribution contracts.
- Add IDs, timestamps, version fields, provenance, epistemic status and serialization tests.
- Explicitly distinguish measured, external-source, simulated and model-generated records.

### Phase B — Deterministic cognitive core
- Implement operator protocol, candidate lineage, graph structure, deterministic exploration baseline and seed management.
- Keep core transformations and hard constraints independently testable; no LLM required.

### Phase C — Single-agent forward vertical slice
- Implement one Agent calling the domain core.
- Complete one object-to-alternative-affordance task with trace and failure reporting.
- Produce immutable prediction records and predeclared validation criteria.
- Compare with a plain LLM response under matched budgets.

### Phase D — Grounding and L1 Candidate Recursion
- Implement evidence/physics/logic checks and independent observation ingestion.
- Implement PASS / FAIL / UNKNOWN validation.
- Implement scoped L1 ConceptState/Candidate updates with immutable parent versions.
- Re-explore affected branches under a new iteration_id; test that shared schemas/operators remain unchanged.

### Phase E — L2 Model Revision and evaluation gates
- Implement error attribution with multi-cause and UNKNOWN outcomes.
- Stage versioned model patches for schema, operator preconditions/invariants, search, synthesis or validator assumptions.
- Require repeated attributable patterns or strong independent evidence before proposing reusable changes.
- Run schema, unit, regression, held-out, adversarial and safety tests in an isolated candidate version.
- Promote only through acceptance gates; otherwise exact rollback.
- Preserve prior known-good model and append-only history.

### Phase F — Bounded Agent runtime and evidence services
- Add bounded specialists only when they demonstrate measurable value.
- Integrate read-only evidence lookup, MCP contracts, provenance store and run manifests.
- Orchestrator remains sole lifecycle authority; Agents cannot bypass state transitions or promote models.

### Phase G — Advanced exploration and L3 architecture research
- Add classical graph diffusion/search and compare with existing baselines.
- Implement quantum-inspired backend only as an independent optional experiment with matched budgets.
- L3 proposes competing concept representations/architectures in isolated branches; compare on identical tasks, splits and compute budgets.
- No architecture auto-replacement; require independent evaluation and explicit approval.
- Keep compression research separate from reasoning-quality claims.

### Cross-phase exit criteria
- Demonstrate a full prediction → independent observation → validation → attribution → scoped correction → re-exploration → independent re-evaluation cycle.
- Demonstrate immutable history, no self-confirmation, deterministic replay, bounded recursion and exact rollback.
- Demonstrate L1 state correction does not mutate L2 shared rules.
- Demonstrate L2 improvement generalizes to held-out tasks and does not create critical regressions.
- Record L3 as an experimental research protocol until comparative evidence exists.

## 5. 設定管理

版本化 TOML/YAML 設定包括 agent role、prompt version、model adapter/model ID、sampling、timeout/retry、max calls/tokens/cost、allowed tools/scopes、structured output schema version。

Git 設定檔不得含憑證。Secrets 在 runtime 從 Secret Manager 或環境取得。

## 6. 最小端到端驗收

輸入：「在指定目標與限制下，探索螺絲起子替代用途。」

必須輸出：
- 至少兩個機制上不同的候選；
- 每個候選有來源特徵與 transformation trace；
- 明確標記不確定性與缺少的物理資料；
- 每項限制有 PASS／FAIL／UNKNOWN；
- 最終報告分開列出可行與推測候選；
- 固定 seed 與 run manifest 可重現執行。

以上是驗收目標，不代表現有功能已達成。
## 7. Phase G — Recursive Cognitive Feedback Engine (RCFE)

RCFE is a core cross-cutting implementation phase, not a memory add-on. Implement it after the minimal forward vertical slice has stable schemas, provenance and deterministic validation interfaces.

### G1 — Immutable prediction and independent observation contracts
- Define Prediction, Observation, ValidationResult and ErrorAttribution schemas.
- Add immutable IDs, timestamps, input snapshot hashes, model/version references, criteria versions and provenance.
- Separate measured, externally sourced, simulated and model-generated records.
- Reject any attempt to use a prediction or generated claim as its own observation.

### G2 — L1 state recursion
- Implement typed, scoped updates to ConceptState and Candidate.
- Preserve prior state versions and explicit diffs.
- Re-run only affected transformations and validators.
- Test that a local correction does not mutate shared operator/model definitions.

### G3 — Error attribution
- Implement an initial taxonomy covering evidence, decomposition, representation, operator, exploration, synthesis, prediction, validator, goal/context and runtime failures.
- Support multi-cause and UNKNOWN outcomes.
- Store rationale, evidence and attribution confidence.

### G4 — L2 model revision staging
- Represent model changes as explicit versioned patches: schema, operator preconditions/invariants, search policy, synthesis rules or validator assumptions.
- Require a repeatable failure pattern or strong independent evidence before proposing reusable changes.
- Run unit, regression, adversarial and held-out tests in an isolated candidate version.
- Promote only through an acceptance gate; otherwise rollback.

### G5 — L3 architecture research loop
- Allow alternative concept representations and reasoning architectures to be proposed as separate experimental branches.
- Compare against the current architecture on the same tasks, data splits and compute budgets.
- Keep architecture changes offline until independent evaluation and human review approve promotion.

### G6 — Re-exploration and meta-learning
- Re-run exploration with explicit parent state/model versions and deterministic seeds where possible.
- Compare pre/post outcomes using pre-registered metrics.
- Aggregate cross-run patterns without treating correlated or self-generated data as independent evidence.

### G7 — Operational safeguards
- Bound recursive cycles, revisions, candidate count, wall time, model calls and tool calls.
- Preserve append-only prediction/observation/error history.
- Provide checkpoint, rollback and replay commands.
- Record stop reasons: accepted improvement, no improvement, insufficient evidence, budget exhaustion, safety failure or human cancellation.

**Phase G exit criteria:** demonstrate at least one complete prediction → independent observation → validation → attribution → scoped correction → re-exploration → independent re-evaluation cycle. Demonstrate immutable history, no self-confirmation, reproducible replay, bounded recursion, and successful rollback on a deliberately failing model revision.
