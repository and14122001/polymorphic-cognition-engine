# Orchestration and State Machine

## 1. 控制原則

以確定性狀態機包住模型驅動子任務。模型可以提出計畫，但 Runtime 必須驗證計畫並在明確限制下執行。

## 2. Canonical integrated state lifecycle

This is the single authoritative task lifecycle for PCE, including RCFE. Other documents and diagrams must conform to it; they must not define competing state machines.

~~~text
RECEIVED → NORMALIZED → PLANNED → DECOMPOSED → EXPLORED
 → TRANSFORMED → SYNTHESIZED → PREDICTED → GROUNDED
 → OBSERVED → VALIDATED

VALIDATED(PASS) → CRITIQUED → EVALUATED → COMPLETED

VALIDATED(FAIL) → ATTRIBUTED → one scoped correction path:
  STATE_UPDATED
  MODEL_REVISION_PROPOSED → MODEL_REVISION_TESTED
      → MODEL_PROMOTED | ROLLBACK
  ARCHITECTURE_REVIEW (offline research branch; explicit human approval; not an automatic task retry)
  STATE_UPDATED / MODEL_PROMOTED / ROLLBACK → RE-EXPLORED → EXPLORED (new iteration_id; preserve parent lineage)

CRITIQUED(revision required) → ATTRIBUTED (same bounded correction protocol)\n\nVALIDATED(UNKNOWN) → PARTIAL | NEEDS_INPUT | bounded retry
~~~

**State meanings and invariants**
- PREDICTED: persist immutable prediction before outcome is observed.
- GROUNDED: collect/check relevant evidence and domain constraints; generated hypotheses remain distinct from facts.
- OBSERVED: persist independent outcome/evidence. Simulation outputs are labeled simulated, not physical measurements.
- VALIDATED: apply predeclared criteria; only PASS / FAIL / UNKNOWN.
- ATTRIBUTED: record one or more likely error causes, confidence and evidence; UNKNOWN attribution is allowed.
- STATE_UPDATED: update only the current task/candidate state.
- MODEL_REVISION_PROPOSED: stage a versioned structural patch; active model remains unchanged.
- MODEL_REVISION_TESTED: run schema, unit, regression, held-out, adversarial and safety gates.
- MODEL_PROMOTED: activate a new model version only after all required gates pass.
- ROLLBACK: reject the staged version and restore the exact prior known-good version.
- ARCHITECTURE_REVIEW: create an offline alternative-representation experiment; never mutate the live architecture automatically.
- RE-EXPLORED: create a new iteration linked to parent state/model versions; it re-enters EXPLORED, not an untracked side loop.

Exception states remain: NEEDS_INPUT, WAITING_APPROVAL, PARTIAL, FAILED, CANCELLED, STOPPED_NO_IMPROVEMENT, BUDGET_EXHAUSTED. UNKNOWN must never silently become PASS.

## 3. State transition gates

| Transition | Required gate |
|---|---|
| RECEIVED → NORMALIZED | Input schema and task identity valid. |
| SYNTHESIZED → PREDICTED | Immutable prediction ID, input snapshot, model/version, uncertainty and criteria persisted. |
| PREDICTED → GROUNDED | Evidence requests and constraint checks retain provenance and epistemic type. |
| GROUNDED → OBSERVED | Observation has timestamp, source type and independence declaration; no prediction reused as observation. |
| OBSERVED → VALIDATED | Predeclared criteria; result exactly PASS / FAIL / UNKNOWN. |
| VALIDATED(PASS) → CRITIQUED | Required grounding and validation evidence present; uncertainty disclosed. |
| VALIDATED(FAIL) → ATTRIBUTED | Error taxonomy, supporting evidence and attribution confidence persisted. |
| ATTRIBUTED → STATE_UPDATED | Update scope is task-local; shared schema/operator/model hashes unchanged. |
| ATTRIBUTED → MODEL_REVISION_PROPOSED | Repeated attributable pattern or strong independent evidence; explicit patch and parent version. |
| MODEL_REVISION_PROPOSED → MODEL_REVISION_TESTED | Isolated candidate version passes schema, unit and safety prechecks. |
| MODEL_REVISION_TESTED → MODEL_PROMOTED | Held-out, regression and adversarial acceptance thresholds pass; prior version remains recoverable. |
| MODEL_REVISION_TESTED → ROLLBACK | Any critical gate fails or evidence is insufficient. |
| ATTRIBUTED → ARCHITECTURE_REVIEW | Separate offline experiment with explicit hypothesis and matched evaluation budget; never auto-promote or auto-retry the live task. |
| STATE_UPDATED → RE-EXPLORED | New iteration ID; state diff and parent candidate lineage persisted; no shared model mutation. |
| MODEL_PROMOTED → RE-EXPLORED | New model version and parent version recorded; re-run with bounded budget. |
| ROLLBACK → RE-EXPLORED | Exact known-good version restored; re-run only if retry budget and stop policy permit. |\n| CRITIQUED(revision required) → ATTRIBUTED | Critic supplies a concrete counterexample or failed criterion; persist evidence and attribution request. |
| RE-EXPLORED → EXPLORED | New iteration ID, parent links, bounded budget and reproducible seed where applicable. |
| EVALUATED → COMPLETED | Acceptance criteria met; no unresolved critical safety failure. |

No Agent or model may skip, forge or directly authorize a transition. Orchestrator validates every transition against persisted state and event history.

## 4. 預算契約

每次 Run 必須定義 max_total_model_calls、max_calls_per_agent、max_tool_calls、max_parallel_branches、max_candidate_count、max_repair_attempts、max_wall_clock_seconds 與 Token／成本上限。由 Runtime 強制執行，不依賴模型自行記住。

## 5. 平行化

只平行執行互相獨立的探索分支或證據查詢。不得平行寫入同一筆記憶或共享可變狀態。

每個分支記錄 branch_id、parent_state_version、random seed、隔離的 candidate namespace 與 branch budget。合併時去重並保留 lineage；不可把矛盾事實平均成虛假的共識。

## 6. 重試與恢復

- 暫時性傳輸錯誤：有限次 exponential backoff。
- Schema 無效：最多一次 repair，仍失敗則 PARTIAL／FAILED。
- 授權錯誤：不得自動重試。
- 有副作用工具：必須使用 idempotency key。
- 昂貴模型呼叫前後保存 checkpoint。
- 從最後一個已驗證 checkpoint 恢復，不從未驗證的部分 transcript 恢復。

## 7. 停止條件

1. 必要候選與驗證覆蓋已達成；
2. 連續 N 輪的邊際多樣性增益低於預先設定門檻；
3. 剩餘分支皆因缺少證據而阻塞；
4. 硬性安全限制失敗；
5. 預算耗盡；
6. 使用者取消。

輸出 stop_reason，並列出未完成階段。

## 8. Event schema

每個事件記錄 event_id、run_id、timestamp、stage、actor、input_hash、output_hash、status、latency_ms、model_ref、tool_ref、error_code。不能只依賴原始聊天紀錄作為稽核資料。

## 9. 人工核准

以下動作必須先取得明確核准：對外傳訊、發布或刪除內容、寫入使用者系統、花費金錢、建立付費資源、執行可接觸主機或網路的任意程式、存取未經同意的敏感資料。
## 10. RCFE record, correction and recursion contract

### 10.1 Immutable record contract

Predictions, observations, validation results and attribution records are append-only. Corrections create child records with parent references; they never overwrite the original record.

A Prediction includes expected outcome, uncertainty, input snapshot/hash, model/version, timestamp and predeclared criteria. An Observation includes source type (MEASURED, EXTERNAL_SOURCE, SIMULATED, MODEL_GENERATED), source reference, collection time, payload and quality metadata. The validation policy must explicitly state which source types can independently validate each prediction class.

### 10.2 Error attribution taxonomy

Attribution considers evidence quality/distribution shift; decomposition/missing feature; representation/schema insufficiency; operator precondition/invariant; exploration coverage; synthesis conflict; prediction/calibration; validator/simulator assumptions; goal/context/constraint ambiguity; and execution/runtime failure. Multiple causes and UNKNOWN are valid.

### 10.3 Update scope contract

Each correction declares exactly one primary scope: STATE, PARAMETER, MODEL_STRUCTURE or ARCHITECTURE. Coupled changes are separate linked patches. L1 state correction must not change shared schema/operator definitions. L2 model revisions remain staged until independent acceptance. L3 architecture work remains offline pending explicit approval.

### 10.4 Recursion limits and safety

Set max_recursive_cycles, max_model_revisions_per_run, max_reexploration_candidates, wall-time/token/tool/cost budgets and minimum improvement thresholds. Stop with UNKNOWN, PARTIAL, STOPPED_NO_IMPROVEMENT or BUDGET_EXHAUSTED rather than fabricate a correction. Keep the known-good model active until promotion passes. Failed revisions rollback exactly.

### 10.5 Canonical lifecycle ownership

Section 2 is the only canonical state machine. This section defines record semantics and safeguards only; it does not introduce a second lifecycle. Architecture diagrams, README and roadmap must link to Section 2.


## 11. L4 Evolution Campaign State Machine

This is a separate **campaign-level** state machine, not a second task lifecycle. Each generation contains one or more ordinary PCE task runs, and every task run must still pass the canonical lifecycle in Section 2. The Evolution Controller cannot bypass task-level RCFE gates.

~~~text
CAMPAIGN_CREATED → BASELINE_FROZEN → POPULATION_INITIALIZED
 → VARIANTS_GENERATED → COMPATIBILITY_CHECKED → SANDBOX_EVALUATED
 → PARETO_SELECTED → DIVERSITY_ARCHIVE_UPDATED
 → CHALLENGER_VALIDATED
 → GENERATION_COMMITTED → NEXT_GENERATION

Any critical gate failure → VARIANT_REJECTED / GENERATION_ROLLBACK
Budget exhausted / no improvement / safety stop → CAMPAIGN_STOPPED
~~~

### 11.1 Campaign and generation records

Required records:
- campaign_id, generation_id, parent_generation_id;
- system_genome_id, parent_genome_ids, immutable genome hash and typed diff;
- mutation/recombination operator, operator version, random seed and trace;
- benchmark_manifest_id, evaluator_version, data split identifiers;
- fitness_vector, hard_constraint_results, Pareto membership and archive niche;
- compute/token/tool/time/cost budget and actual consumption;
- generation decision, approval record, rollback target and stop_reason.

### 11.2 Legal transition gates

| Transition | Required gate |
|---|---|
| CAMPAIGN_CREATED → BASELINE_FROZEN | Freeze champion genome, benchmark manifest, evaluator and resource budget. |
| BASELINE_FROZEN → POPULATION_INITIALIZED | Seed population with champion and bounded, lineage-tracked variants. |
| POPULATION_INITIALIZED → VARIANTS_GENERATED | Typed mutation/recombination; preserve parent IDs and random seeds. |
| VARIANTS_GENERATED → COMPATIBILITY_CHECKED | Schema, interface, dependency and safety compatibility pass. |
| COMPATIBILITY_CHECKED → SANDBOX_EVALUATED | Isolated execution; no production secrets, write access or uncontrolled network. |
| SANDBOX_EVALUATED → PARETO_SELECTED | Compute full fitness vectors; enforce hard safety/correctness floors. |
| PARETO_SELECTED → DIVERSITY_ARCHIVE_UPDATED | Preserve non-dominated candidates and underrepresented capability niches. |
| DIVERSITY_ARCHIVE_UPDATED → CHALLENGER_VALIDATED | Run frozen held-out, adversarial, regression and OOD tests with matched compute budgets. |
| CHALLENGER_VALIDATED → GENERATION_COMMITTED | Cross-task improvement, capability retention and all safety gates pass; approval policy satisfied. |
| GENERATION_COMMITTED → NEXT_GENERATION | Commit immutable generation manifest; use accepted genomes as parents for next generation. |
| Any pre-commit state → VARIANT_REJECTED | Critical incompatibility, safety failure or invalid provenance. |
| CHALLENGER_VALIDATED → GENERATION_ROLLBACK | Regression, insufficient evidence or failed acceptance; restore prior accepted generation. |
| Any active state → CAMPAIGN_STOPPED | Budget exhausted, no improvement, safety stop or explicit cancellation. |

### 11.3 Multi-generation claim requirements

- At least three consecutive committed generations; report every attempted and rejected generation.
- A compute-matched fixed-system baseline and frozen evaluation protocol.
- Held-out tasks, adversarial cases and OOD transfer probes never used for mutation or selection.
- Improvement must persist across generations and not be explained only by more tokens, candidates, tools or compute.
- Measure capability retention, forgetting, safety, diversity and cost alongside task performance.
- Keep evaluator and hidden test data outside candidate-controlled mutation.
- The Evolution Controller itself may not unilaterally change promotion policy or authorize production deployment.

### 11.4 Stop and rollback

Stop if safety floors fail, independent evidence is insufficient, no meaningful improvement persists, diversity collapses, catastrophic forgetting exceeds threshold, or campaign budget is exhausted. Preserve all attempted generations and negative results. Roll back to the last accepted generation; never delete lineage or rewrite historical fitness records.
