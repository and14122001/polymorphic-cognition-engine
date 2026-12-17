"""Authoritative PCE run state machine including RCFE lifecycle gates."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from typing import Any


class RunState(str, Enum):
    """Canonical task lifecycle states defined in orchestration-and-state-machine.md §2."""

    # Forward trunk
    RECEIVED = "RECEIVED"
    NORMALIZED = "NORMALIZED"
    PLANNED = "PLANNED"
    DECOMPOSED = "DECOMPOSED"
    EXPLORED = "EXPLORED"
    TRANSFORMED = "TRANSFORMED"
    SYNTHESIZED = "SYNTHESIZED"
    PREDICTED = "PREDICTED"
    GROUNDED = "GROUNDED"
    OBSERVED = "OBSERVED"
    VALIDATED = "VALIDATED"

    # Validation pass branch
    CRITIQUED = "CRITIQUED"
    EVALUATED = "EVALUATED"
    COMPLETED = "COMPLETED"

    # RCFE feedback branch (L1 active in MVP; L2/L3 reserved)
    ATTRIBUTED = "ATTRIBUTED"
    STATE_UPDATED = "STATE_UPDATED"
    RE_EXPLORED = "RE-EXPLORED"
    MODEL_REVISION_PROPOSED = "MODEL_REVISION_PROPOSED"
    MODEL_REVISION_TESTED = "MODEL_REVISION_TESTED"
    MODEL_PROMOTED = "MODEL_PROMOTED"
    ROLLBACK = "ROLLBACK"
    ARCHITECTURE_REVIEW = "ARCHITECTURE_REVIEW"

    # Exception and terminal states
    NEEDS_INPUT = "NEEDS_INPUT"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    STOPPED_NO_IMPROVEMENT = "STOPPED_NO_IMPROVEMENT"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"


L2_L3_RESERVED_STATES: frozenset[RunState] = frozenset(
    {
        RunState.MODEL_REVISION_PROPOSED,
        RunState.MODEL_REVISION_TESTED,
        RunState.MODEL_PROMOTED,
        RunState.ROLLBACK,
        RunState.ARCHITECTURE_REVIEW,
    }
)

EXCEPTION_STATES: frozenset[RunState] = frozenset(
    {
        RunState.NEEDS_INPUT,
        RunState.WAITING_APPROVAL,
        RunState.PARTIAL,
        RunState.FAILED,
        RunState.CANCELLED,
        RunState.STOPPED_NO_IMPROVEMENT,
        RunState.BUDGET_EXHAUSTED,
    }
)

TERMINAL_STATES: frozenset[RunState] = frozenset(
    {
        RunState.COMPLETED,
        RunState.NEEDS_INPUT,
        RunState.WAITING_APPROVAL,
        RunState.PARTIAL,
        RunState.FAILED,
        RunState.CANCELLED,
        RunState.STOPPED_NO_IMPROVEMENT,
        RunState.BUDGET_EXHAUSTED,
        RunState.ARCHITECTURE_REVIEW,
    }
)

FORWARD_TRUNK: tuple[RunState, ...] = (
    RunState.RECEIVED,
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
    RunState.CRITIQUED,
    RunState.EVALUATED,
    RunState.COMPLETED,
)

ALLOWED_TRANSITIONS: dict[RunState, frozenset[RunState]] = {
    RunState.RECEIVED: frozenset({RunState.NORMALIZED}) | EXCEPTION_STATES,
    RunState.NORMALIZED: frozenset({RunState.PLANNED}) | EXCEPTION_STATES,
    RunState.PLANNED: frozenset({RunState.DECOMPOSED}) | EXCEPTION_STATES,
    RunState.DECOMPOSED: frozenset({RunState.EXPLORED}) | EXCEPTION_STATES,
    RunState.EXPLORED: frozenset({RunState.TRANSFORMED}) | EXCEPTION_STATES,
    RunState.TRANSFORMED: frozenset({RunState.SYNTHESIZED}) | EXCEPTION_STATES,
    RunState.SYNTHESIZED: frozenset({RunState.PREDICTED}) | EXCEPTION_STATES,
    RunState.PREDICTED: frozenset({RunState.GROUNDED}) | EXCEPTION_STATES,
    RunState.GROUNDED: frozenset({RunState.OBSERVED}) | EXCEPTION_STATES,
    RunState.OBSERVED: frozenset({RunState.VALIDATED}) | EXCEPTION_STATES,
    RunState.VALIDATED: frozenset(
        {
            RunState.CRITIQUED,
            RunState.ATTRIBUTED,
            RunState.RE_EXPLORED,
        }
    )
    | EXCEPTION_STATES,
    RunState.CRITIQUED: frozenset({RunState.EVALUATED, RunState.ATTRIBUTED}) | EXCEPTION_STATES,
    RunState.EVALUATED: frozenset({RunState.COMPLETED}) | EXCEPTION_STATES,
    RunState.ATTRIBUTED: frozenset(
        {
            RunState.STATE_UPDATED,
            RunState.MODEL_REVISION_PROPOSED,
            RunState.ARCHITECTURE_REVIEW,
        }
    )
    | EXCEPTION_STATES,
    RunState.STATE_UPDATED: frozenset({RunState.RE_EXPLORED}) | EXCEPTION_STATES,
    RunState.MODEL_REVISION_PROPOSED: frozenset({RunState.MODEL_REVISION_TESTED})
    | EXCEPTION_STATES,
    RunState.MODEL_REVISION_TESTED: frozenset({RunState.MODEL_PROMOTED, RunState.ROLLBACK})
    | EXCEPTION_STATES,
    RunState.MODEL_PROMOTED: frozenset({RunState.RE_EXPLORED}) | EXCEPTION_STATES,
    RunState.ROLLBACK: frozenset({RunState.RE_EXPLORED}) | EXCEPTION_STATES,
    RunState.RE_EXPLORED: frozenset({RunState.EXPLORED}) | EXCEPTION_STATES,
    # Terminal states have no outgoing transitions
    RunState.COMPLETED: frozenset(),
    RunState.NEEDS_INPUT: frozenset(),
    RunState.WAITING_APPROVAL: frozenset(),
    RunState.PARTIAL: frozenset(),
    RunState.FAILED: frozenset(),
    RunState.CANCELLED: frozenset(),
    RunState.STOPPED_NO_IMPROVEMENT: frozenset(),
    RunState.BUDGET_EXHAUSTED: frozenset(),
    RunState.ARCHITECTURE_REVIEW: frozenset(),
}

_UNKNOWN_DISALLOWED_TARGETS: frozenset[RunState] = frozenset(
    {
        RunState.CRITIQUED,
        RunState.EVALUATED,
        RunState.COMPLETED,
    }
)


class InvalidStateTransitionError(Exception):
    """Raised whenever an illegal or policy-violating state transition is attempted."""

    def __init__(
        self,
        from_state: RunState,
        to_state: RunState,
        reason: str = "",
    ) -> None:
        self.from_state = from_state
        self.to_state = to_state
        self.reason = reason or f"Transition {from_state.value} -> {to_state.value} is not allowed."
        super().__init__(
            f"Invalid state transition {from_state.value} -> {to_state.value}: {self.reason}"
        )


@dataclass(frozen=True)
class StateTransitionRecord:
    """Immutable record of a single validated state transition."""

    from_state: RunState
    to_state: RunState
    iteration_id: int
    reason: str
    timestamp: str
    verdict: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "from_state": self.from_state.value,
            "to_state": self.to_state.value,
            "iteration_id": self.iteration_id,
            "reason": self.reason,
            "timestamp": self.timestamp,
            "verdict": self.verdict,
        }


class StateMachine:
    """Single authoritative PCE state machine enforcing canonical lifecycle gates."""

    def __init__(
        self,
        initial_state: RunState = RunState.RECEIVED,
        *,
        allow_l2_l3: bool = False,
    ) -> None:
        self._state: RunState = initial_state
        self._allow_l2_l3: bool = allow_l2_l3
        self._history: list[StateTransitionRecord] = []
        self._validation_verdict: str | None = None

    @property
    def state(self) -> RunState:
        return self._state

    @property
    def is_terminal(self) -> bool:
        return self._state in TERMINAL_STATES

    @property
    def history(self) -> tuple[StateTransitionRecord, ...]:
        return tuple(self._history)

    @property
    def validation_verdict(self) -> str | None:
        return self._validation_verdict

    def record_validation_verdict(self, verdict: str) -> str:
        """Record the active validation verdict (PASS, FAIL, or UNKNOWN) for VALIDATED gates."""
        normalized = verdict.strip().upper()
        if normalized not in {"PASS", "FAIL", "UNKNOWN"}:
            raise ValueError(f"Unsupported validation verdict: {verdict!r}")
        self._validation_verdict = normalized
        return normalized

    def _validate_transition(
        self,
        target: RunState,
        *,
        verdict: str | None = None,
    ) -> str | None:
        if self._state in TERMINAL_STATES:
            raise InvalidStateTransitionError(
                self._state,
                target,
                reason=f"Cannot transition out of terminal state {self._state.value}.",
            )

        effective_verdict: str | None = None
        if verdict is not None:
            effective_verdict = verdict.strip().upper()
            if effective_verdict not in {"PASS", "FAIL", "UNKNOWN"}:
                raise InvalidStateTransitionError(
                    self._state,
                    target,
                    reason=f"Unsupported validation verdict {verdict!r}.",
                )
        elif self._state == RunState.VALIDATED:
            effective_verdict = self._validation_verdict

        # Core safety guard: UNKNOWN verdict must never silently become PASS/CRITIQUED/COMPLETED.
        if (
            self._state == RunState.VALIDATED
            and effective_verdict == "UNKNOWN"
            and target in _UNKNOWN_DISALLOWED_TARGETS
        ):
            raise InvalidStateTransitionError(
                self._state,
                target,
                reason=(
                    "UNKNOWN validation verdict must never silently transition to "
                    "CRITIQUED, EVALUATED, or COMPLETED."
                ),
            )

        if (
            self._state == RunState.VALIDATED
            and effective_verdict == "FAIL"
            and target in _UNKNOWN_DISALLOWED_TARGETS
        ):
            raise InvalidStateTransitionError(
                self._state,
                target,
                reason="FAIL validation verdict cannot transition to CRITIQUED or COMPLETED.",
            )

        if target not in ALLOWED_TRANSITIONS[self._state]:
            raise InvalidStateTransitionError(
                self._state,
                target,
                reason=(
                    f"{target.value} is not a legal successor of {self._state.value} "
                    "in the canonical lifecycle."
                ),
            )

        if not self._allow_l2_l3 and target in L2_L3_RESERVED_STATES:
            raise InvalidStateTransitionError(
                self._state,
                target,
                reason=(
                    f"{target.value} is reserved for L2/L3 and disabled in the MVP L1 online loop."
                ),
            )

        if (
            self._state == RunState.VALIDATED
            and target == RunState.RE_EXPLORED
            and effective_verdict != "UNKNOWN"
        ):
            raise InvalidStateTransitionError(
                self._state,
                target,
                reason=(
                    "Direct VALIDATED -> RE-EXPLORED is only permitted for bounded retry "
                    "under UNKNOWN verdict; FAIL must route through ATTRIBUTED -> STATE_UPDATED."
                ),
            )

        return effective_verdict

    def can_transition(self, target: RunState, *, verdict: str | None = None) -> bool:
        """Return True if transitioning from the current state to target is permitted."""
        try:
            self._validate_transition(target, verdict=verdict)
        except InvalidStateTransitionError:
            return False
        return True

    def transition(
        self,
        target: RunState,
        *,
        reason: str = "",
        iteration_id: int = 0,
        verdict: str | None = None,
    ) -> StateTransitionRecord:
        """Validate and perform a state transition, appending an immutable history record."""
        effective_verdict = self._validate_transition(target, verdict=verdict)
        record = StateTransitionRecord(
            from_state=self._state,
            to_state=target,
            iteration_id=iteration_id,
            reason=reason,
            timestamp=datetime.now(UTC).isoformat(),
            verdict=effective_verdict,
        )
        self._state = target
        self._history.append(record)
        if target != RunState.VALIDATED:
            self._validation_verdict = None
        return record

    def unfinished_stages(self) -> list[str]:
        """List remaining forward trunk stages not yet reached."""
        if self._state == RunState.COMPLETED:
            return []
        reached = {rec.to_state for rec in self._history} | {RunState.RECEIVED}
        return [stage.value for stage in FORWARD_TRUNK if stage not in reached]
