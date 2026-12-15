# Agent Testing and Acceptance

## 1. 測試金字塔

### Unit
- schema validation 與版本遷移；
- operator 前置條件／不變量；
- candidate lineage 與 provenance；
- scoring、stop conditions、budget enforcement；
- 固定 seed 的 deterministic replay。

### Integration
- Orchestrator state transitions；
- Agent structured-output parsing；
- model timeout 與 fallback；
- MCP schema 與權限；
- persistence checkpoint/resume；
- parallel branch merge/deduplication。

### Security
- 檢索文件中的 Prompt Injection；
- 惡意 tool descriptions 與 malformed outputs；
- path traversal、workspace escape；
- 日誌／trace secrets leakage；
- 未授權寫入；
- resource exhaustion 與無限 Agent loop。

### Evaluation
- alternative uses 與 affordance tasks；
- part-level mechanism selection；
- design analogy 與 concept boundary shift；
- physical constraint mutation；
- adversarial counterexamples。

## 2. Baselines

至少比較：
1. 單次 LLM 回答；
2. 等預算 multi-sample LLM；
3. LLM + retrieval；
4. 不含 LLM 的確定性 transformation operators；
5. Single-agent PCE；
6. Multi-agent PCE。

盡可能固定模型、prompt budget、工具、候選上限、運算預算與停止規則。

## 3. 指標

分別回報 novelty、relevance、affordance correctness、feasibility、constraint coverage、mechanism diversity、evidence precision/coverage、provenance completeness、calibration、safety violations、latency、model calls、tokens、memory 與 cost。

盲測人工評分優先。LLM-as-judge 只能作為輔助，不能成為唯一驗收證據。

## 4. Agent 品質閘門

| 角色 | 驗收條件 |
|---|---|
| Orchestrator | 不發生非法狀態轉移；預算始終有效 |
| Analyst | 事實／推論／未知分離；schema 正確 |
| Explorer | 產生機制差異，不是大量同義改寫 |
| Synthesizer | 每個繼承特徵可追溯；衝突明確 |
| Validator | UNKNOWN 不可自動轉為 PASS；反例可見 |
| Memory | 可重現檢索與完整 provenance |

## 5. Multi-Agent 價值測試

只有在預先登記的主要指標優於最佳 single-agent baseline，或帶來可量測的隔離、成本、失敗控制優勢且沒有不可接受退化時，才接受 multi-agent 架構。

如果專業 Agent 只是互相重複，應合併角色。

## 6. Release Gate

Release Candidate 必須包含：
- 鎖定依賴版本與支援 Python 版本；
- schema/prompt version manifest；
- 可重現 benchmark command；
- security test report；
- 已知限制與失敗案例；
- model/data/license 揭露；
- repository 不含 secrets；
- 所有 critical tests 通過。

## 7. 負結果

保留失敗實驗、prompt versions、model IDs、預算、seed 與失敗分類。不得從研究紀錄刪除負結果。
## 8. RCFE recursive-update acceptance

### 8.1 Canonical lifecycle consistency
- Assert every documented state exists in the canonical enum/schema.
- Assert every legal transition is declared once in the Orchestrator transition table.
- Reject transitions that skip PREDICTED, GROUNDED, OBSERVED, VALIDATED or required safety/approval gates.
- Assert PASS, FAIL and UNKNOWN take distinct branches; UNKNOWN cannot become PASS by default.
- Assert architecture diagrams and implementation plans reference the same canonical lifecycle.

### 8.2 Immutable and independent records

| Test | Acceptance condition |
|---|---|
| Immutable prediction | Original prediction payload/hash remains unchanged after observation and correction. |
| Append-only observation | New evidence creates a new record; prior observations cannot be silently edited. |
| Independent observation | Generated prediction text cannot satisfy the observation contract; source type/provenance is mandatory. |
| Epistemic separation | Measured, sourced, simulated and generated data remain distinguishable end-to-end. |
| Provenance integrity | Every correction links to evidence, parent state/model version, timestamp and rationale. |

### 8.3 Attribution and update-scope tests

| Test | Acceptance condition |
|---|---|
| Attribution | Correctly identifies seeded error classes; supports multiple causes and UNKNOWN. |
| State/model boundary | L1 state update cannot mutate shared schema/operator/model version. |
| Parameter boundary | Parameter update cannot silently alter model structure. |
| Model revision | Revision is a staged diff with parent version, rationale and test report. |
| Architecture isolation | L3 proposal cannot alter active architecture or production routing. |

### 8.4 Independent promotion and rollback
- Promotion uses held-out and adversarial cases not used to propose the revision.
- Existing accepted cases stay within predeclared regression tolerances.
- Failed revision restores the exact prior known-good version; provenance remains intact.
- Insufficient evidence yields NOT_PROMOTED / UNKNOWN, not forced acceptance.
- Replay with the same manifest, versioned inputs and seed reproduces deterministic stages.

### 8.5 Three-level recursion evaluation
- **L1 Candidate Recursion:** scoped corrections improve the current task without damaging unrelated candidates.
- **L2 Model Recursion:** changes generalize across held-out tasks after operator/schema/search/validator revisions.
- **L3 Architecture Recursion:** alternative representations are compared against the incumbent with matched budgets and independent reviewers.

### 8.6 Anti-gaming and bounded recursion
- Prevent leakage between revision-development and held-out evaluation sets.
- Detect repeated use of the same source as supposedly independent evidence.
- Include randomly sampled and adversarial cases outside the current search policy's preferred region.
- Report candidate count, compute budget, model calls and stop reason.
- Cycle, candidate, time, token and tool limits stop runaway loops deterministically.
- Report negative results and all rollback events.


### 8.7 L4 multi-generation evolution acceptance

| Test | Acceptance condition |
|---|---|
| Campaign/task isolation | L4 campaign state cannot skip or mutate the canonical per-task lifecycle. |
| Genome immutability | Every child has immutable parent genome IDs, typed diff, hash, operator version and seed. |
| Mutation/recombination safety | Invalid schemas, incompatible interfaces, permission expansion and unsafe changes are rejected before evaluation. |
| Evaluator isolation | Candidate cannot read/modify hidden tests, evaluator internals or promotion policy. |
| Multi-objective selection | Full fitness vector and hard safety floors are applied; no single novelty score can override correctness or safety. |
| Diversity preservation | Pareto candidates and distinct capability niches remain queryable; detect premature convergence and diversity collapse. |
| Three-generation run | At least three consecutive committed generations replay from immutable manifests. |
| Held-out generalization | Gains persist on frozen held-out, adversarial and OOD tasks never used in mutation/selection. |
| Compute-matched control | Compare against fixed parent system under equal model, token, tool, candidate and compute budgets. |
| Capability retention | Existing accepted tasks remain within predeclared regression tolerances; quantify catastrophic forgetting. |
| Rollback | Failed generation restores exact last accepted genome and parent lineage. |
| Honest claim | If gates fail or evidence is insufficient, report NO_DEMONSTRATED_EVOLUTION, not self-improvement. |

L4 must report per-generation task quality, novelty, relevance, feasibility, safety, diversity, generalization, retention, latency, memory and cost. Report the full trajectory, rejected variants, rollback events and diminishing returns; do not report only the best generation.
