# Orchestration and State Machine

## 1. 控制原則

以確定性狀態機包住模型驅動子任務。模型可以提出計畫，但 Runtime 必須驗證計畫並在明確限制下執行。

## 2. 狀態流程

~~~text
RECEIVED
 -> NORMALIZED
 -> PLANNED
 -> DECOMPOSED
 -> EXPLORED
 -> TRANSFORMED
 -> SYNTHESIZED
 -> GROUNDED
 -> CRITIQUED
 -> EVALUATED
 -> COMPLETED
~~~

例外狀態：
- NEEDS_INPUT：缺少必要目標或情境。
- WAITING_APPROVAL：工具或動作需要人工核准。
- PARTIAL：已有有用結果，但必要階段不可用。
- FAILED：不可恢復的執行或 schema 錯誤。
- CANCELLED：使用者或操作者取消。

## 3. 狀態轉移閘門

| 轉移 | 條件 |
|---|---|
| RECEIVED → NORMALIZED | 輸入 schema 有效 |
| NORMALIZED → PLANNED | 目標與限制已解析或標記未知 |
| PLANNED → DECOMPOSED | Runtime 核准預算與階段 |
| DECOMPOSED → EXPLORED | 至少一個 typed concept state |
| EXPLORED → TRANSFORMED | 候選分支未超出預算 |
| TRANSFORMED → SYNTHESIZED | operator 前置條件通過 |
| SYNTHESIZED → GROUNDED | 候選 schema 與 provenance 有效 |
| GROUNDED → CRITIQUED | 硬性限制均有 PASS／FAIL／UNKNOWN |
| CRITIQUED → EVALUATED | 反例已處理或明確保留 |
| EVALUATED → COMPLETED | 停止條件成立且報告完成 |

失敗閘門可退回前一階段一次，並記錄修正理由。不得無限修復循環。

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
## 10. Recursive Cognitive Feedback Engine (RCFE) state machine

RCFE extends the forward state machine; it does not bypass the existing gates.

~~~text
... → SYNTHESIZED → PREDICTED → OBSERVED → VALIDATED → ATTRIBUTED
                                                     |
                      +------------------------------+----------------+
                      |                              |                |
                   STATE UPDATE                 MODEL REVISION   ARCHITECTURE REVIEW
                      |                              |                |
                      +------------------------------+----------------+
                                                     |
                                                RE-EXPLORED
                                                     |
                                                RE-EVALUATED
                                                  /       \
                                              PROMOTE   ROLLBACK
                                                  \       /
                                                   COMPLETED
~~~

### 10.1 New states

- PREDICTED: immutable prediction record persisted.
- OBSERVED: independent observation or evidence record persisted.
- VALIDATED: predeclared validation criteria evaluated as PASS / FAIL / UNKNOWN.
- ATTRIBUTED: error source classification recorded; multiple causes and UNKNOWN allowed.
- CORRECTED: scoped candidate/state update applied.
- MODEL_REVISION_PROPOSED: a versioned structural change is staged, not yet promoted.
- RE-EXPLORED: candidates regenerated under the corrected state/model.
- RE-EVALUATED: independent regression/held-out evaluation completed.
- ROLLBACK: staged revision rejected and prior known-good version restored.
- STOPPED_NO_IMPROVEMENT: bounded recursion ended without sufficient measured improvement.

### 10.2 Transition gates

| Transition | Required gate |
|---|---|
| SYNTHESIZED → PREDICTED | Prediction schema valid; immutable ID; model and criteria versions recorded. |
| PREDICTED → OBSERVED | Observation has independent provenance and timestamp; no generated prediction reused as evidence. |
| OBSERVED → VALIDATED | Predeclared criteria; PASS / FAIL / UNKNOWN; uncertainty retained. |
| VALIDATED → ATTRIBUTED | Error taxonomy applied; evidence and attribution confidence recorded. |
| ATTRIBUTED → CORRECTED | Update target and scope explicitly selected; state updates cannot mutate shared model rules. |
| ATTRIBUTED → MODEL_REVISION_PROPOSED | Evidence supports reusable failure pattern; explicit diff and rationale supplied. |
| MODEL_REVISION_PROPOSED → RE-EXPLORED | Revision passes schema, unit, regression and safety prechecks in an isolated version. |
| RE-EXPLORED → RE-EVALUATED | Same-budget comparison plus held-out and adversarial evaluation. |
| RE-EVALUATED → PROMOTE | Pre-registered acceptance thresholds pass; no critical regression. |
| RE-EVALUATED → ROLLBACK | Threshold fails, uncertainty is unacceptable, or safety/regression gate fails. |

### 10.3 Immutable record contract

Predictions and observations are append-only records. Corrections create new versions and link to prior records; they do not rewrite history. A prediction record includes expected outcome, uncertainty, model/version, input snapshot, timestamp and criteria. An observation record includes source type, source reference, collection time, measurement/evidence payload and quality metadata.

### 10.4 Recursion limits and safety

Set max_recursive_cycles, max_model_revisions_per_run, max_reexploration_candidates, time/token/tool budgets and minimum improvement thresholds. If evidence is insufficient, stop with UNKNOWN/PARTIAL rather than fabricate a correction. Keep the previous known-good model until independent acceptance passes. L3 architecture revision is an offline proposal/research branch by default, never an unreviewed live mutation.
