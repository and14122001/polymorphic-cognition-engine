"""Central PCE Orchestrator driving the authoritative state machine and RCFE L1 loop."""

from __future__ import annotations

import copy
import importlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pce.core import Candidate, ConceptState
from pce.orchestration.budgets import BudgetExhaustedError, BudgetTracker, RunBudget
from pce.orchestration.events import AuditLog, canonical_hash, canonical_json
from pce.orchestration.ports import (
    AnalystPort,
    ExplorerPort,
    FallbackAnalystDriver,
    FallbackExplorerDriver,
    FallbackValidatorDriver,
    ValidatorPort,
)
from pce.orchestration.state_machine import RunState, StateMachine

_VALID_UNKNOWN_POLICIES = frozenset({"partial", "needs_input", "retry"})


def _serialize_concept_state(state: ConceptState) -> dict[str, Any]:
    return {
        "concept_id": state.concept_id,
        "features": copy.deepcopy(state.features),
        "relations": copy.deepcopy(state.relations),
        "affordances": copy.deepcopy(state.affordances),
        "constraints": copy.deepcopy(state.constraints),
        "context": copy.deepcopy(state.context),
        "goal": copy.deepcopy(state.goal),
        "provenance": [
            {
                "source": ev.source,
                "claim": ev.claim,
                "epistemic_status": ev.epistemic_status,
            }
            for ev in state.provenance
        ],
    }


def _serialize_candidate(candidate: Candidate) -> dict[str, Any]:
    return {
        "candidate_id": candidate.candidate_id,
        "source_concepts": list(candidate.source_concepts),
        "transformation_trace": copy.deepcopy(candidate.transformation_trace),
        "inherited_features": copy.deepcopy(candidate.inherited_features),
        "predicted_affordances": copy.deepcopy(candidate.predicted_affordances),
        "constraints_checked": copy.deepcopy(candidate.constraints_checked),
        "uncertainties": list(candidate.uncertainties),
        "status": candidate.status,
    }


def _mechanism_signatures(candidates: list[Candidate]) -> set[str]:
    """Extract canonical mechanism signatures to detect genuine exploration novelty."""
    signatures: set[str] = set()
    for cand in candidates:
        operators = [
            (str(step.get("operator", "")), str(step.get("mechanism", "")))
            for step in cand.transformation_trace
        ]
        affordances = [
            (str(aff.get("action", "")), str(aff.get("mechanism", "")))
            for aff in cand.predicted_affordances
        ]
        signatures.add(canonical_json({"operators": operators, "affordances": affordances}))
    return signatures


def _quality_score(validation_report: dict[str, Any]) -> tuple[int, float]:
    """Summarize validation quality as (feasible_count, mean_feasibility_and_safety)."""
    reports = validation_report.get("candidate_reports", [])
    if not isinstance(reports, list) or not reports:
        return (0, 0.0)
    feasible = 0
    scores: list[float] = []
    for rep in reports:
        if not isinstance(rep, dict):
            continue
        if rep.get("verdict") == "PASS" or rep.get("status") == "feasible":
            feasible += 1
        vec = rep.get("evaluation_vector")
        if isinstance(vec, dict) and vec:
            numeric_vals = [float(v) for v in vec.values() if isinstance(v, (int, float))]
            if numeric_vals:
                scores.append(sum(numeric_vals) / len(numeric_vals))
    mean_score = sum(scores) / len(scores) if scores else 0.0
    return (feasible, round(mean_score, 6))


def _apply_state_patches(
    states: list[ConceptState],
    attributions: list[dict[str, Any]],
    iteration_id: int,
) -> tuple[list[ConceptState], dict[str, Any]]:
    """Apply suggested_state_patch items to fresh deep copies of run-local ConceptState objects."""
    patched_states = copy.deepcopy(states)
    changes: list[dict[str, Any]] = []
    applied_patches: list[dict[str, Any]] = []

    for attribution in attributions:
        if not isinstance(attribution, dict):
            continue
        patch = attribution.get("suggested_state_patch")
        if not isinstance(patch, dict) or not patch:
            continue
        target_concept = patch.get("concept_id")
        applied_patches.append(copy.deepcopy(patch))

        for state in patched_states:
            if target_concept is not None and state.concept_id != target_concept:
                continue
            state_changes: dict[str, Any] = {}
            for key, value in patch.items():
                if key == "concept_id":
                    continue
                if key == "features" and isinstance(value, dict):
                    before = {k: copy.deepcopy(state.features.get(k)) for k in value}
                    state.features.update(copy.deepcopy(value))
                    state_changes["features"] = {
                        "before": before,
                        "after": copy.deepcopy(value),
                    }
                elif key == "context" and isinstance(value, dict):
                    before = {k: copy.deepcopy(state.context.get(k)) for k in value}
                    state.context.update(copy.deepcopy(value))
                    state_changes["context"] = {
                        "before": before,
                        "after": copy.deepcopy(value),
                    }
                elif key == "goal" and isinstance(value, dict):
                    before = {k: copy.deepcopy(state.goal.get(k)) for k in value}
                    state.goal.update(copy.deepcopy(value))
                    state_changes["goal"] = {
                        "before": before,
                        "after": copy.deepcopy(value),
                    }
                elif key == "constraints" and isinstance(value, list):
                    added = copy.deepcopy(value)
                    state.constraints.extend(added)
                    state_changes["constraints_added"] = added
                elif key == "affordances" and isinstance(value, list):
                    added = copy.deepcopy(value)
                    state.affordances.extend(added)
                    state_changes["affordances_added"] = added
                elif key == "relations" and isinstance(value, list):
                    added = copy.deepcopy(value)
                    state.relations.extend(added)
                    state_changes["relations_added"] = added
                else:
                    before_val = copy.deepcopy(state.features.get(key))
                    state.features[key] = copy.deepcopy(value)
                    state_changes[f"features.{key}"] = {
                        "before": before_val,
                        "after": copy.deepcopy(value),
                    }
            if state_changes:
                changes.append(
                    {
                        "concept_id": state.concept_id,
                        "candidate_id": attribution.get("candidate_id"),
                        "category": attribution.get("category"),
                        "changes": state_changes,
                    }
                )

    diff_record: dict[str, Any] = {
        "iteration_id": iteration_id,
        "scope": "STATE",
        "applied_patches": applied_patches,
        "changes": changes,
    }
    return patched_states, diff_record


@dataclass
class RunReport:
    """Structured final report emitted by Orchestrator.run()."""

    run_id: str
    concept: str
    final_state: RunState
    stop_reason: str
    iterations: int
    states: list[ConceptState]
    candidates: list[Candidate]
    validation_report: dict[str, Any]
    state_diffs: list[dict[str, Any]]
    state_history: list[dict[str, Any]]
    audit_events: list[dict[str, Any]]
    budget_snapshot: dict[str, Any]
    unfinished_stages: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "concept": self.concept,
            "final_state": self.final_state.value,
            "stop_reason": self.stop_reason,
            "iterations": self.iterations,
            "states": [_serialize_concept_state(s) for s in self.states],
            "candidates": [_serialize_candidate(c) for c in self.candidates],
            "validation_report": copy.deepcopy(self.validation_report),
            "state_diffs": copy.deepcopy(self.state_diffs),
            "state_history": copy.deepcopy(self.state_history),
            "audit_events": copy.deepcopy(self.audit_events),
            "budget_snapshot": copy.deepcopy(self.budget_snapshot),
            "unfinished_stages": list(self.unfinished_stages),
        }


class Orchestrator:
    """Central deterministic Orchestrator controlling PCE lifecycle, budgets, and RCFE L1."""

    def __init__(
        self,
        *,
        analyst: AnalystPort,
        explorer: ExplorerPort,
        validator: ValidatorPort,
        budget: RunBudget | None = None,
        unknown_policy: str = "partial",
        clock: Callable[[], float] | None = None,
        max_no_improvement_rounds: int = 1,
    ) -> None:
        if unknown_policy not in _VALID_UNKNOWN_POLICIES:
            raise ValueError(
                f"unknown_policy must be one of {sorted(_VALID_UNKNOWN_POLICIES)}, "
                f"got {unknown_policy!r}."
            )
        if max_no_improvement_rounds < 1:
            raise ValueError(
                f"max_no_improvement_rounds must be >= 1, got {max_no_improvement_rounds}."
            )
        self._analyst = analyst
        self._explorer = explorer
        self._validator = validator
        self._budget = budget if budget is not None else RunBudget()
        self._unknown_policy = unknown_policy
        self._clock: Callable[[], float] = clock if clock is not None else time.monotonic
        self._max_no_improvement_rounds = max_no_improvement_rounds

    @property
    def analyst(self) -> AnalystPort:
        return self._analyst

    @property
    def explorer(self) -> ExplorerPort:
        return self._explorer

    @property
    def validator(self) -> ValidatorPort:
        return self._validator

    @property
    def budget(self) -> RunBudget:
        return self._budget

    def run(
        self,
        concept: str,
        context: dict[str, Any] | None = None,
        goal: dict[str, Any] | None = None,
        *,
        seed: int = 0,
    ) -> RunReport:
        safe_context = copy.deepcopy(context) if context is not None else {}
        safe_goal = copy.deepcopy(goal) if goal is not None else {}
        normalized_concept = concept.strip()

        run_id = f"run-{canonical_hash({'concept': normalized_concept, 'context': safe_context, 'goal': safe_goal, 'seed': seed})[:12]}"
        sm = StateMachine(RunState.RECEIVED, allow_l2_l3=False)
        tracker = BudgetTracker(self._budget, clock=self._clock)
        audit_log = AuditLog()

        working_states: list[ConceptState] = []
        candidates: list[Candidate] = []
        validation_report: dict[str, Any] = {}
        state_diffs: list[dict[str, Any]] = []
        iteration_id = 0
        stop_reason = ""
        event_seq = 0

        def emit_event(
            *,
            stage: str,
            actor: str,
            input_payload: Any,
            output_payload: Any,
            status: str,
            latency_ms: float,
            model_ref: str | None = None,
            tool_ref: str | None = None,
            error_code: str | None = None,
        ) -> None:
            nonlocal event_seq
            event_seq += 1
            audit_log.record(
                run_id=run_id,
                iteration_id=iteration_id,
                stage=stage,
                actor=actor,
                input_payload=input_payload,
                output_payload=output_payload,
                status=status,
                latency_ms=latency_ms,
                model_ref=model_ref,
                tool_ref=tool_ref,
                error_code=error_code,
                event_id=f"{run_id}-evt-{event_seq:04d}",
            )

        try:
            # 1. RECEIVED -> NORMALIZED
            t0 = self._clock()
            tracker.check_wall_clock()
            if not normalized_concept:
                sm.transition(
                    RunState.NEEDS_INPUT,
                    reason="Concept input is empty.",
                    iteration_id=iteration_id,
                )
                stop_reason = "empty_concept_needs_input"
                emit_event(
                    stage=RunState.NEEDS_INPUT.value,
                    actor="orchestrator",
                    input_payload={"concept": concept},
                    output_payload={"stop_reason": stop_reason},
                    status="needs_input",
                    latency_ms=(self._clock() - t0) * 1000.0,
                    error_code="EMPTY_CONCEPT",
                )
                return self._build_report(
                    run_id=run_id,
                    concept=normalized_concept,
                    sm=sm,
                    stop_reason=stop_reason,
                    iterations=iteration_id + 1,
                    states=working_states,
                    candidates=candidates,
                    validation_report=validation_report,
                    state_diffs=state_diffs,
                    audit_log=audit_log,
                    tracker=tracker,
                )

            sm.transition(
                RunState.NORMALIZED,
                reason="Validated and normalized concept input.",
                iteration_id=iteration_id,
            )
            emit_event(
                stage=RunState.NORMALIZED.value,
                actor="orchestrator",
                input_payload={"concept": concept, "context": safe_context, "goal": safe_goal},
                output_payload={"concept": normalized_concept, "seed": seed},
                status="ok",
                latency_ms=(self._clock() - t0) * 1000.0,
            )

            # 2. NORMALIZED -> PLANNED
            t0 = self._clock()
            tracker.check_parallel_branches(1)
            plan_payload = {
                "budget": self._budget.to_dict(),
                "unknown_policy": self._unknown_policy,
                "seed": seed,
            }
            sm.transition(
                RunState.PLANNED,
                reason="Execution plan and runtime budget initialized.",
                iteration_id=iteration_id,
            )
            emit_event(
                stage=RunState.PLANNED.value,
                actor="orchestrator",
                input_payload={"concept": normalized_concept},
                output_payload=plan_payload,
                status="ok",
                latency_ms=(self._clock() - t0) * 1000.0,
            )

            # 3. PLANNED -> DECOMPOSED (Analyst)
            t0 = self._clock()
            tracker.consume_model_call("analyst")
            raw_states = self._analyst.analyze(
                normalized_concept,
                copy.deepcopy(safe_context),
                copy.deepcopy(safe_goal),
                seed=seed,
            )
            # Deep-copy into run-local state so external or shared objects are never mutated.
            working_states = copy.deepcopy(raw_states)
            sm.transition(
                RunState.DECOMPOSED,
                reason="Concept decomposed into typed ConceptState instances.",
                iteration_id=iteration_id,
            )
            emit_event(
                stage=RunState.DECOMPOSED.value,
                actor="analyst",
                input_payload={
                    "concept": normalized_concept,
                    "context": safe_context,
                    "goal": safe_goal,
                    "seed": seed,
                },
                output_payload={"state_count": len(working_states), "states": working_states},
                status="ok",
                latency_ms=(self._clock() - t0) * 1000.0,
                model_ref=type(self._analyst).__name__,
            )

            # 4. Exploration -> Validation -> RCFE L1 loop
            feedback: dict[str, Any] | None = None
            seen_mechanisms: set[str] = set()
            best_quality: tuple[int, float] = (0, -1.0)
            no_improvement_streak = 0

            while True:
                is_reexploration = iteration_id > 0
                candidate_limit = (
                    min(
                        self._budget.max_candidate_count,
                        self._budget.max_reexploration_candidates,
                    )
                    if is_reexploration
                    else self._budget.max_candidate_count
                )

                # DECOMPOSED / RE-EXPLORED -> EXPLORED
                t0 = self._clock()
                tracker.consume_model_call("explorer")
                candidates = copy.deepcopy(
                    self._explorer.explore_and_synthesize(
                        copy.deepcopy(working_states),
                        copy.deepcopy(safe_goal),
                        max_candidates=candidate_limit,
                        seed=seed + iteration_id,
                        feedback=copy.deepcopy(feedback),
                    )
                )
                tracker.check_candidate_count(
                    len(candidates),
                    is_reexploration=is_reexploration,
                )
                sm.transition(
                    RunState.EXPLORED,
                    reason=f"Explored candidate mechanisms (iteration {iteration_id}).",
                    iteration_id=iteration_id,
                )
                emit_event(
                    stage=RunState.EXPLORED.value,
                    actor="explorer",
                    input_payload={
                        "iteration_id": iteration_id,
                        "candidate_limit": candidate_limit,
                        "has_feedback": feedback is not None,
                    },
                    output_payload={"candidate_ids": [c.candidate_id for c in candidates]},
                    status="ok",
                    latency_ms=(self._clock() - t0) * 1000.0,
                    model_ref=type(self._explorer).__name__,
                )

                # EXPLORED -> TRANSFORMED
                t0 = self._clock()
                tracker.check_wall_clock()
                sm.transition(
                    RunState.TRANSFORMED,
                    reason="Recorded transformation operator traces.",
                    iteration_id=iteration_id,
                )
                emit_event(
                    stage=RunState.TRANSFORMED.value,
                    actor="explorer",
                    input_payload={"candidate_count": len(candidates)},
                    output_payload={
                        "traces": [c.transformation_trace for c in candidates],
                    },
                    status="ok",
                    latency_ms=(self._clock() - t0) * 1000.0,
                )

                # TRANSFORMED -> SYNTHESIZED
                t0 = self._clock()
                tracker.check_wall_clock()
                sm.transition(
                    RunState.SYNTHESIZED,
                    reason="Synthesized candidates with inherited features and affordances.",
                    iteration_id=iteration_id,
                )
                emit_event(
                    stage=RunState.SYNTHESIZED.value,
                    actor="explorer",
                    input_payload={"candidate_count": len(candidates)},
                    output_payload={"candidates": candidates},
                    status="ok",
                    latency_ms=(self._clock() - t0) * 1000.0,
                )

                # SYNTHESIZED -> PREDICTED (immutable prediction snapshot persisted before observation)
                t0 = self._clock()
                tracker.check_wall_clock()
                prediction_snapshot = {
                    "iteration_id": iteration_id,
                    "predictions": [
                        {
                            "candidate_id": c.candidate_id,
                            "predicted_affordances": copy.deepcopy(c.predicted_affordances),
                            "uncertainties": list(c.uncertainties),
                        }
                        for c in candidates
                    ],
                }
                sm.transition(
                    RunState.PREDICTED,
                    reason="Persisted immutable prediction snapshot prior to validation.",
                    iteration_id=iteration_id,
                )
                emit_event(
                    stage=RunState.PREDICTED.value,
                    actor="orchestrator",
                    input_payload={"candidate_ids": [c.candidate_id for c in candidates]},
                    output_payload=prediction_snapshot,
                    status="ok",
                    latency_ms=(self._clock() - t0) * 1000.0,
                )

                # PREDICTED -> GROUNDED
                t0 = self._clock()
                tracker.check_wall_clock()
                sm.transition(
                    RunState.GROUNDED,
                    reason="Prepared domain constraints and evidence context for validation.",
                    iteration_id=iteration_id,
                )
                emit_event(
                    stage=RunState.GROUNDED.value,
                    actor="validator",
                    input_payload={"states": working_states, "goal": safe_goal},
                    output_payload={"candidate_count": len(candidates)},
                    status="ok",
                    latency_ms=(self._clock() - t0) * 1000.0,
                )

                # GROUNDED -> OBSERVED (independent Validator evaluation)
                t0 = self._clock()
                tracker.consume_model_call("validator")
                validation_report = copy.deepcopy(
                    self._validator.validate_and_evaluate(
                        copy.deepcopy(candidates),
                        copy.deepcopy(working_states),
                        copy.deepcopy(safe_goal),
                    )
                )
                sm.transition(
                    RunState.OBSERVED,
                    reason="Collected independent validation observations.",
                    iteration_id=iteration_id,
                )
                emit_event(
                    stage=RunState.OBSERVED.value,
                    actor="validator",
                    input_payload=prediction_snapshot,
                    output_payload=validation_report,
                    status="ok",
                    latency_ms=(self._clock() - t0) * 1000.0,
                    model_ref=type(self._validator).__name__,
                )

                # OBSERVED -> VALIDATED
                t0 = self._clock()
                raw_verdict = str(validation_report.get("overall_verdict", "UNKNOWN"))
                verdict = sm.record_validation_verdict(raw_verdict)
                requires_revision = bool(validation_report.get("requires_revision", False))
                self._sync_candidate_statuses(candidates, validation_report)
                sm.transition(
                    RunState.VALIDATED,
                    reason=f"Validation verdict={verdict}, requires_revision={requires_revision}.",
                    iteration_id=iteration_id,
                    verdict=verdict,
                )
                emit_event(
                    stage=RunState.VALIDATED.value,
                    actor="validator",
                    input_payload={"candidate_ids": [c.candidate_id for c in candidates]},
                    output_payload={
                        "overall_verdict": verdict,
                        "requires_revision": requires_revision,
                    },
                    status=verdict.lower(),
                    latency_ms=(self._clock() - t0) * 1000.0,
                )

                # Branch A: PASS without revision -> CRITIQUED -> EVALUATED -> COMPLETED
                if verdict == "PASS" and not requires_revision:
                    t0 = self._clock()
                    sm.transition(
                        RunState.CRITIQUED,
                        reason="Validation passed with disclosed uncertainties.",
                        iteration_id=iteration_id,
                        verdict=verdict,
                    )
                    emit_event(
                        stage=RunState.CRITIQUED.value,
                        actor="validator",
                        input_payload={"overall_verdict": verdict},
                        output_payload={
                            "critiques": [
                                r.get("critique", "")
                                for r in validation_report.get("candidate_reports", [])
                                if isinstance(r, dict)
                            ]
                        },
                        status="ok",
                        latency_ms=(self._clock() - t0) * 1000.0,
                    )

                    t0 = self._clock()
                    sm.transition(
                        RunState.EVALUATED,
                        reason="Multi-dimensional evaluation vectors compiled.",
                        iteration_id=iteration_id,
                    )
                    emit_event(
                        stage=RunState.EVALUATED.value,
                        actor="validator",
                        input_payload={"candidate_count": len(candidates)},
                        output_payload={
                            "evaluation_vectors": [
                                r.get("evaluation_vector", {})
                                for r in validation_report.get("candidate_reports", [])
                                if isinstance(r, dict)
                            ]
                        },
                        status="ok",
                        latency_ms=(self._clock() - t0) * 1000.0,
                    )

                    t0 = self._clock()
                    sm.transition(
                        RunState.COMPLETED,
                        reason="All acceptance criteria met.",
                        iteration_id=iteration_id,
                    )
                    stop_reason = "completed_validated_pass"
                    emit_event(
                        stage=RunState.COMPLETED.value,
                        actor="orchestrator",
                        input_payload={"iteration_id": iteration_id},
                        output_payload={"stop_reason": stop_reason},
                        status="completed",
                        latency_ms=(self._clock() - t0) * 1000.0,
                    )
                    break

                # Branch B: UNKNOWN -> never silently transition to CRITIQUED or COMPLETED
                if verdict == "UNKNOWN":
                    if self._unknown_policy == "needs_input":
                        sm.transition(
                            RunState.NEEDS_INPUT,
                            reason="Validation returned UNKNOWN; additional input/evidence required.",
                            iteration_id=iteration_id,
                            verdict="UNKNOWN",
                        )
                        stop_reason = "validation_unknown_needs_input"
                        emit_event(
                            stage=RunState.NEEDS_INPUT.value,
                            actor="orchestrator",
                            input_payload={"overall_verdict": "UNKNOWN"},
                            output_payload={"stop_reason": stop_reason},
                            status="unknown",
                            latency_ms=0.0,
                            error_code="VALIDATION_UNKNOWN",
                        )
                        break

                    if self._unknown_policy == "partial":
                        sm.transition(
                            RunState.PARTIAL,
                            reason="Validation returned UNKNOWN; terminating with partial result.",
                            iteration_id=iteration_id,
                            verdict="UNKNOWN",
                        )
                        stop_reason = "validation_unknown_partial"
                        emit_event(
                            stage=RunState.PARTIAL.value,
                            actor="orchestrator",
                            input_payload={"overall_verdict": "UNKNOWN"},
                            output_payload={"stop_reason": stop_reason},
                            status="partial",
                            latency_ms=0.0,
                            error_code="VALIDATION_UNKNOWN",
                        )
                        break

                    # unknown_policy == "retry": bounded retry under budget
                    tracker.consume_recursive_cycle()
                    tracker.consume_repair_attempt()
                    iteration_id += 1
                    feedback = {
                        "iteration_id": iteration_id,
                        "attributions": copy.deepcopy(validation_report.get("attributions", [])),
                        "rejected_candidates": copy.deepcopy(
                            validation_report.get("rejected_candidates", [])
                        ),
                        "state_diff": None,
                        "previous_candidate_ids": [c.candidate_id for c in candidates],
                        "unknown_retry": True,
                    }
                    sm.transition(
                        RunState.RE_EXPLORED,
                        reason="Bounded retry triggered under UNKNOWN validation verdict.",
                        iteration_id=iteration_id,
                        verdict="UNKNOWN",
                    )
                    emit_event(
                        stage=RunState.RE_EXPLORED.value,
                        actor="orchestrator",
                        input_payload={"overall_verdict": "UNKNOWN"},
                        output_payload={"next_iteration_id": iteration_id},
                        status="retry",
                        latency_ms=0.0,
                    )
                    continue

                # Branch C: FAIL or requires_revision -> RCFE L1 Candidate Recursion
                current_mechanisms = _mechanism_signatures(candidates)
                current_quality = _quality_score(validation_report)
                new_mechanisms = current_mechanisms - seen_mechanisms
                improved_quality = current_quality > best_quality

                if iteration_id > 0 and not new_mechanisms and not improved_quality:
                    no_improvement_streak += 1
                    if no_improvement_streak >= self._max_no_improvement_rounds:
                        sm.transition(
                            RunState.STOPPED_NO_IMPROVEMENT,
                            reason=(
                                "RCFE L1 re-exploration produced no new mechanisms and "
                                "no quality improvement."
                            ),
                            iteration_id=iteration_id,
                            verdict=verdict,
                        )
                        stop_reason = "stopped_no_improvement_rcfe_l1"
                        emit_event(
                            stage=RunState.STOPPED_NO_IMPROVEMENT.value,
                            actor="orchestrator",
                            input_payload={
                                "iteration_id": iteration_id,
                                "no_improvement_streak": no_improvement_streak,
                            },
                            output_payload={"stop_reason": stop_reason},
                            status="stopped",
                            latency_ms=0.0,
                            error_code="NO_IMPROVEMENT",
                        )
                        break
                else:
                    no_improvement_streak = 0

                seen_mechanisms.update(current_mechanisms)
                if improved_quality:
                    best_quality = current_quality

                # Enforce recursion & repair budgets before entering RCFE L1 transition
                tracker.consume_recursive_cycle()
                tracker.consume_repair_attempt()

                attributions = copy.deepcopy(validation_report.get("attributions", []))
                rejected_candidates = copy.deepcopy(
                    validation_report.get("rejected_candidates", [])
                )

                # VALIDATED -> ATTRIBUTED
                t0 = self._clock()
                sm.transition(
                    RunState.ATTRIBUTED,
                    reason="Recorded validation failure attributions for RCFE L1.",
                    iteration_id=iteration_id,
                    verdict=verdict,
                )
                emit_event(
                    stage=RunState.ATTRIBUTED.value,
                    actor="orchestrator",
                    input_payload={"overall_verdict": verdict},
                    output_payload={"attributions": attributions},
                    status="ok",
                    latency_ms=(self._clock() - t0) * 1000.0,
                )

                # ATTRIBUTED -> STATE_UPDATED (task-local deep-copied state patch)
                t0 = self._clock()
                working_states, state_diff = _apply_state_patches(
                    working_states,
                    attributions if isinstance(attributions, list) else [],
                    iteration_id=iteration_id + 1,
                )
                state_diffs.append(state_diff)
                sm.transition(
                    RunState.STATE_UPDATED,
                    reason="Applied task-local L1 state patch without mutating shared definitions.",
                    iteration_id=iteration_id,
                )
                emit_event(
                    stage=RunState.STATE_UPDATED.value,
                    actor="orchestrator",
                    input_payload={"attributions": attributions},
                    output_payload=state_diff,
                    status="ok",
                    latency_ms=(self._clock() - t0) * 1000.0,
                )

                # STATE_UPDATED -> RE-EXPLORED -> EXPLORED (next iteration)
                previous_ids = [c.candidate_id for c in candidates]
                iteration_id += 1
                feedback = {
                    "iteration_id": iteration_id,
                    "attributions": attributions,
                    "rejected_candidates": rejected_candidates,
                    "state_diff": state_diff,
                    "previous_candidate_ids": previous_ids,
                }
                t0 = self._clock()
                sm.transition(
                    RunState.RE_EXPLORED,
                    reason=f"Entering RCFE L1 re-exploration iteration {iteration_id}.",
                    iteration_id=iteration_id,
                )
                emit_event(
                    stage=RunState.RE_EXPLORED.value,
                    actor="orchestrator",
                    input_payload={"previous_candidate_ids": previous_ids},
                    output_payload={"next_iteration_id": iteration_id, "state_diff": state_diff},
                    status="ok",
                    latency_ms=(self._clock() - t0) * 1000.0,
                )

        except BudgetExhaustedError as exc:
            stop_reason = exc.stop_reason
            if not sm.is_terminal:
                sm.transition(
                    RunState.BUDGET_EXHAUSTED,
                    reason=exc.stop_reason,
                    iteration_id=iteration_id,
                )
            emit_event(
                stage=RunState.BUDGET_EXHAUSTED.value,
                actor="orchestrator",
                input_payload={"limit_name": exc.limit_name, "limit_value": exc.limit_value},
                output_payload={
                    "actual_value": exc.actual_value,
                    "stop_reason": exc.stop_reason,
                },
                status="budget_exhausted",
                latency_ms=0.0,
                error_code=exc.limit_name.upper(),
            )

        return self._build_report(
            run_id=run_id,
            concept=normalized_concept,
            sm=sm,
            stop_reason=stop_reason,
            iterations=iteration_id + 1,
            states=working_states,
            candidates=candidates,
            validation_report=validation_report,
            state_diffs=state_diffs,
            audit_log=audit_log,
            tracker=tracker,
        )

    @staticmethod
    def _sync_candidate_statuses(
        candidates: list[Candidate],
        validation_report: dict[str, Any],
    ) -> None:
        reports_by_id: dict[str, dict[str, Any]] = {}
        for rep in validation_report.get("candidate_reports", []):
            if isinstance(rep, dict) and "candidate_id" in rep:
                reports_by_id[str(rep["candidate_id"])] = rep
        for candidate in candidates:
            rep = reports_by_id.get(candidate.candidate_id)
            if rep is None:
                continue
            status = rep.get("status")
            if isinstance(status, str) and status in {"feasible", "hypothesis", "rejected"}:
                candidate.status = status
            checks = rep.get("constraint_checks")
            if isinstance(checks, list):
                candidate.constraints_checked = copy.deepcopy(checks)

    @staticmethod
    def _build_report(
        *,
        run_id: str,
        concept: str,
        sm: StateMachine,
        stop_reason: str,
        iterations: int,
        states: list[ConceptState],
        candidates: list[Candidate],
        validation_report: dict[str, Any],
        state_diffs: list[dict[str, Any]],
        audit_log: AuditLog,
        tracker: BudgetTracker,
    ) -> RunReport:
        return RunReport(
            run_id=run_id,
            concept=concept,
            final_state=sm.state,
            stop_reason=stop_reason,
            iterations=iterations,
            states=states,
            candidates=candidates,
            validation_report=validation_report,
            state_diffs=state_diffs,
            state_history=[rec.to_dict() for rec in sm.history],
            audit_events=audit_log.to_list(),
            budget_snapshot=tracker.snapshot(),
            unfinished_stages=sm.unfinished_stages(),
        )


def _load_optional_driver(
    module_name: str,
    attr_name: str,
    fallback_factory: Callable[[], Any],
) -> Any:
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError:
        return fallback_factory()
    driver_cls = getattr(module, attr_name, None)
    if driver_cls is None:
        return fallback_factory()
    return driver_cls()


def build_default_orchestrator(
    *,
    seed: int = 0,
    budget: RunBudget | None = None,
    unknown_policy: str = "partial",
    clock: Callable[[], float] | None = None,
    max_no_improvement_rounds: int = 1,
) -> Orchestrator:
    """Build an Orchestrator wired to cognition/validation modules if installed, else fallbacks."""
    _ = seed  # Reserved for future stateful role initialization while preserving signature.
    analyst: AnalystPort = _load_optional_driver(
        "pce.cognition.roles",
        "AnalystAgent",
        FallbackAnalystDriver,
    )
    explorer: ExplorerPort = _load_optional_driver(
        "pce.cognition.roles",
        "ExplorerAgent",
        FallbackExplorerDriver,
    )
    validator: ValidatorPort = _load_optional_driver(
        "pce.validation.pipeline",
        "ValidatorPipeline",
        FallbackValidatorDriver,
    )
    return Orchestrator(
        analyst=analyst,
        explorer=explorer,
        validator=validator,
        budget=budget,
        unknown_policy=unknown_policy,
        clock=clock,
        max_no_improvement_rounds=max_no_improvement_rounds,
    )
