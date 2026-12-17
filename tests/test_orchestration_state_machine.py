"""Unit tests for the authoritative StateMachine, RunBudget/BudgetTracker, and AuditEvent."""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest  # type: ignore[import-not-found]

from pce.core import ConceptState, Evidence
from pce.orchestration import (
    ALLOWED_TRANSITIONS,
    L2_L3_RESERVED_STATES,
    TERMINAL_STATES,
    AuditEvent,
    AuditLog,
    BudgetExhaustedError,
    BudgetTracker,
    InvalidStateTransitionError,
    RunBudget,
    RunState,
    StateMachine,
    canonical_hash,
)


def _advance_to_validated(sm: StateMachine) -> None:
    trunk = [
        RunState.NORMALIZED,
        RunState.PLANNED,
        RunState.DECOMPOSED,
        RunState.EXPLORED,
        RunState.TRANSFORMED,
        RunState.SYNTHESIZED,
        RunState.PREDICTED,
        RunState.GROUNDED,
        RunState.OBSERVED,
        RunState.VALIDATED,
    ]
    for state in trunk:
        sm.transition(state)


def test_canonical_run_state_enum_completeness() -> None:
    expected_values = {
        "RECEIVED",
        "NORMALIZED",
        "PLANNED",
        "DECOMPOSED",
        "EXPLORED",
        "TRANSFORMED",
        "SYNTHESIZED",
        "PREDICTED",
        "GROUNDED",
        "OBSERVED",
        "VALIDATED",
        "CRITIQUED",
        "EVALUATED",
        "COMPLETED",
        "ATTRIBUTED",
        "STATE_UPDATED",
        "RE-EXPLORED",
        "MODEL_REVISION_PROPOSED",
        "MODEL_REVISION_TESTED",
        "MODEL_PROMOTED",
        "ROLLBACK",
        "ARCHITECTURE_REVIEW",
        "NEEDS_INPUT",
        "WAITING_APPROVAL",
        "PARTIAL",
        "FAILED",
        "CANCELLED",
        "STOPPED_NO_IMPROVEMENT",
        "BUDGET_EXHAUSTED",
    }
    actual_values = {member.value for member in RunState}
    assert actual_values == expected_values
    assert RunState.RE_EXPLORED.value == "RE-EXPLORED"
    assert set(ALLOWED_TRANSITIONS.keys()) == set(RunState)


def test_forward_trunk_and_pass_completion() -> None:
    sm = StateMachine()
    assert sm.state is RunState.RECEIVED
    _advance_to_validated(sm)
    sm.record_validation_verdict("PASS")
    sm.transition(RunState.CRITIQUED, verdict="PASS")
    sm.transition(RunState.EVALUATED)
    sm.transition(RunState.COMPLETED)

    assert sm.state is RunState.COMPLETED
    assert sm.is_terminal is True
    assert sm.unfinished_stages() == []
    assert len(sm.history) == 13
    assert sm.history[-1].to_state is RunState.COMPLETED


def test_rcfe_l1_feedback_loop_transitions() -> None:
    sm = StateMachine()
    _advance_to_validated(sm)
    sm.record_validation_verdict("FAIL")
    sm.transition(RunState.ATTRIBUTED, verdict="FAIL", iteration_id=0)
    sm.transition(RunState.STATE_UPDATED, iteration_id=0)
    sm.transition(RunState.RE_EXPLORED, iteration_id=1)
    sm.transition(RunState.EXPLORED, iteration_id=1)

    for state in (
        RunState.TRANSFORMED,
        RunState.SYNTHESIZED,
        RunState.PREDICTED,
        RunState.GROUNDED,
        RunState.OBSERVED,
        RunState.VALIDATED,
    ):
        sm.transition(state, iteration_id=1)

    sm.record_validation_verdict("PASS")
    sm.transition(RunState.CRITIQUED, verdict="PASS", iteration_id=1)
    sm.transition(RunState.EVALUATED, iteration_id=1)
    sm.transition(RunState.COMPLETED, iteration_id=1)
    assert sm.state is RunState.COMPLETED


def test_l2_l3_transitions_blocked_in_mvp_unless_enabled() -> None:
    sm_mvp = StateMachine(allow_l2_l3=False)
    _advance_to_validated(sm_mvp)
    sm_mvp.transition(RunState.ATTRIBUTED, verdict="FAIL")
    assert sm_mvp.can_transition(RunState.MODEL_REVISION_PROPOSED) is False
    with pytest.raises(InvalidStateTransitionError) as exc_info:
        sm_mvp.transition(RunState.MODEL_REVISION_PROPOSED)
    assert exc_info.value.from_state is RunState.ATTRIBUTED
    assert exc_info.value.to_state is RunState.MODEL_REVISION_PROPOSED

    sm_l2 = StateMachine(allow_l2_l3=True)
    _advance_to_validated(sm_l2)
    sm_l2.transition(RunState.ATTRIBUTED, verdict="FAIL")
    sm_l2.transition(RunState.MODEL_REVISION_PROPOSED)
    sm_l2.transition(RunState.MODEL_REVISION_TESTED)
    sm_l2.transition(RunState.ROLLBACK)
    sm_l2.transition(RunState.RE_EXPLORED)
    assert sm_l2.state is RunState.RE_EXPLORED
    assert RunState.ARCHITECTURE_REVIEW in L2_L3_RESERVED_STATES


def test_illegal_skip_transition_raises_error() -> None:
    sm = StateMachine()
    assert sm.can_transition(RunState.EXPLORED) is False
    with pytest.raises(InvalidStateTransitionError) as exc_info:
        sm.transition(RunState.EXPLORED)
    assert exc_info.value.from_state is RunState.RECEIVED
    assert exc_info.value.to_state is RunState.EXPLORED
    assert sm.state is RunState.RECEIVED


@pytest.mark.parametrize("terminal_state", sorted(TERMINAL_STATES, key=lambda s: s.value))
def test_terminal_states_reject_further_transitions(terminal_state: RunState) -> None:
    sm = StateMachine(initial_state=terminal_state)
    assert sm.is_terminal is True
    assert sm.can_transition(RunState.NORMALIZED) is False
    with pytest.raises(InvalidStateTransitionError):
        sm.transition(RunState.NORMALIZED)


def test_unknown_verdict_cannot_transition_to_critiqued_or_completed() -> None:
    sm = StateMachine()
    _advance_to_validated(sm)
    sm.record_validation_verdict("UNKNOWN")

    assert sm.can_transition(RunState.CRITIQUED, verdict="UNKNOWN") is False
    assert sm.can_transition(RunState.COMPLETED, verdict="UNKNOWN") is False
    assert sm.can_transition(RunState.CRITIQUED) is False

    with pytest.raises(InvalidStateTransitionError):
        sm.transition(RunState.CRITIQUED, verdict="UNKNOWN")
    with pytest.raises(InvalidStateTransitionError):
        sm.transition(RunState.COMPLETED, verdict="UNKNOWN")
    with pytest.raises(InvalidStateTransitionError):
        sm.transition(RunState.CRITIQUED)

    assert sm.can_transition(RunState.PARTIAL, verdict="UNKNOWN") is True
    assert sm.can_transition(RunState.NEEDS_INPUT, verdict="UNKNOWN") is True
    assert sm.can_transition(RunState.RE_EXPLORED, verdict="UNKNOWN") is True
    sm.transition(RunState.PARTIAL, verdict="UNKNOWN")
    assert sm.state is RunState.PARTIAL


def test_fail_verdict_cannot_transition_to_critiqued_or_direct_re_explored() -> None:
    sm = StateMachine()
    _advance_to_validated(sm)
    sm.record_validation_verdict("FAIL")
    with pytest.raises(InvalidStateTransitionError):
        sm.transition(RunState.CRITIQUED, verdict="FAIL")
    with pytest.raises(InvalidStateTransitionError):
        sm.transition(RunState.RE_EXPLORED, verdict="FAIL")


def test_run_budget_validation_rejects_invalid_values() -> None:
    with pytest.raises(ValueError):
        RunBudget(max_total_model_calls=0)
    with pytest.raises(ValueError):
        RunBudget(max_wall_clock_seconds=0.0)
    with pytest.raises(ValueError):
        RunBudget(max_recursive_cycles=-1)


def test_budget_tracker_enforces_all_limits() -> None:
    now = [100.0]

    def fake_clock() -> float:
        return now[0]

    budget = RunBudget(
        max_total_model_calls=3,
        max_calls_per_agent=2,
        max_tool_calls=1,
        max_parallel_branches=2,
        max_candidate_count=4,
        max_repair_attempts=1,
        max_wall_clock_seconds=5.0,
        max_recursive_cycles=1,
        max_reexploration_candidates=2,
    )
    tracker = BudgetTracker(budget, clock=fake_clock)

    # Per-agent limit
    tracker.consume_model_call("explorer")
    tracker.consume_model_call("explorer")
    with pytest.raises(BudgetExhaustedError) as agent_exc:
        tracker.consume_model_call("explorer")
    assert agent_exc.value.limit_name == "max_calls_per_agent"

    # Total model call limit
    tracker.consume_model_call("validator")
    with pytest.raises(BudgetExhaustedError) as total_exc:
        tracker.consume_model_call("analyst")
    assert total_exc.value.limit_name == "max_total_model_calls"

    # Tool calls
    tracker.consume_tool_call()
    with pytest.raises(BudgetExhaustedError) as tool_exc:
        tracker.consume_tool_call()
    assert tool_exc.value.limit_name == "max_tool_calls"

    # Parallel branches
    tracker.check_parallel_branches(2)
    with pytest.raises(BudgetExhaustedError) as branch_exc:
        tracker.check_parallel_branches(3)
    assert branch_exc.value.limit_name == "max_parallel_branches"

    # Candidate count & reexploration candidate count
    tracker.check_candidate_count(4, is_reexploration=False)
    with pytest.raises(BudgetExhaustedError) as cand_exc:
        tracker.check_candidate_count(5, is_reexploration=False)
    assert cand_exc.value.limit_name == "max_candidate_count"

    tracker.check_candidate_count(2, is_reexploration=True)
    with pytest.raises(BudgetExhaustedError) as reexp_exc:
        tracker.check_candidate_count(3, is_reexploration=True)
    assert reexp_exc.value.limit_name == "max_reexploration_candidates"

    # Repair attempts
    tracker.consume_repair_attempt()
    with pytest.raises(BudgetExhaustedError) as repair_exc:
        tracker.consume_repair_attempt()
    assert repair_exc.value.limit_name == "max_repair_attempts"

    # Recursive cycles
    tracker.consume_recursive_cycle()
    with pytest.raises(BudgetExhaustedError) as cycle_exc:
        tracker.consume_recursive_cycle()
    assert cycle_exc.value.limit_name == "max_recursive_cycles"

    # Wall clock
    now[0] = 105.5
    with pytest.raises(BudgetExhaustedError) as clock_exc:
        tracker.check_wall_clock()
    assert clock_exc.value.limit_name == "max_wall_clock_seconds"

    snap = tracker.snapshot()
    assert snap["usage"]["total_model_calls"] == 3
    assert snap["usage"]["calls_per_agent"] == {"explorer": 2, "validator": 1}
    assert json.dumps(snap)


def test_audit_event_immutability_canonical_hash_and_log() -> None:
    payload_a: dict[str, Any] = {
        "b": 2,
        "a": [1, 2],
        "state": RunState.VALIDATED,
        "tags": {"z", "a"},
        "concept": ConceptState(
            concept_id="screwdriver",
            provenance=[Evidence(source="test", claim="rigid", epistemic_status="observed")],
        ),
    }
    payload_b: dict[str, Any] = {
        "concept": ConceptState(
            concept_id="screwdriver",
            provenance=[Evidence(source="test", claim="rigid", epistemic_status="observed")],
        ),
        "tags": {"a", "z"},
        "state": RunState.VALIDATED,
        "a": [1, 2],
        "b": 2,
    }
    assert canonical_hash(payload_a) == canonical_hash(payload_b)

    log = AuditLog()
    evt = log.record(
        run_id="run-123",
        iteration_id=0,
        stage=RunState.DECOMPOSED.value,
        actor="analyst",
        input_payload=payload_a,
        output_payload=payload_b,
        status="ok",
        latency_ms=1.25,
        model_ref="FallbackAnalystDriver",
    )
    assert isinstance(evt, AuditEvent)
    assert evt.input_hash == evt.output_hash
    with pytest.raises(dataclasses.FrozenInstanceError):
        evt.status = "tampered"  # type: ignore[misc]

    serialized = json.dumps(evt.to_dict())
    assert "run-123" in serialized
    assert len(log) == 1
    assert isinstance(log.events, tuple)
    assert len(log.to_list()) == 1
