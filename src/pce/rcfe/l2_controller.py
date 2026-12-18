"""RCFE L2 Model Recursion Controller and Rollback Loop.

Drives the authoritative :class:`~pce.orchestration.state_machine.StateMachine`
(with ``allow_l2_l3=True``) through:

- ``ATTRIBUTED -> MODEL_REVISION_PROPOSED -> MODEL_REVISION_TESTED -> MODEL_PROMOTED -> RE_EXPLORED``
  when all 5 isolated promotion gates pass, atomically switching ``active_snapshot``
  and recording version lineage + diff in :class:`~pce.memory.store.ProvenanceStore`.
- ``ATTRIBUTED -> MODEL_REVISION_PROPOSED -> MODEL_REVISION_TESTED -> ROLLBACK -> RE_EXPLORED``
  when any gate returns ``FAIL`` or ``UNKNOWN``, preserving the exact prior
  known-good ``active_snapshot`` and recording the negative result in
  :class:`~pce.memory.store.ProvenanceStore`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from pce.memory.lineage import compute_version_diff
from pce.memory.store import ProvenanceStore
from pce.orchestration.state_machine import RunState, StateMachine
from pce.rcfe.gates import PromotionGateSuite
from pce.rcfe.models import (
    L2RevisionBudget,
    ModelRevisionProposal,
    ModelVersionSnapshot,
    RevisionEvaluationSummary,
    _freeze_recursive,
)
from pce.schemas.records import EpistemicStatus, ErrorAttribution, Observation

__all__ = [
    "L2CycleOutcome",
    "L2RevisionController",
]

_INDEPENDENT_EVIDENCE_STATUSES: frozenset[str] = frozenset(
    {
        EpistemicStatus.MEASURED.value,
        EpistemicStatus.EXTERNAL_SOURCE.value,
    }
)


def _extract_attribution_pattern_keys(
    attributions: Sequence[Mapping[str, Any] | ErrorAttribution],
) -> list[str]:
    """Extract normalized error pattern keys from attribution records."""
    keys: list[str] = []
    for item in attributions:
        if isinstance(item, ErrorAttribution):
            for cat in item.categories:
                keys.append(cat.value)
        elif isinstance(item, Mapping):
            cats = item.get("categories")
            if isinstance(cats, (list, tuple)) and cats:
                for cat in cats:
                    keys.append(str(cat.value if isinstance(cat, EpistemicStatus) else cat).lower())
            else:
                cat_single = item.get("category")
                if cat_single is not None and str(cat_single).strip():
                    keys.append(str(cat_single).strip().lower())
    return keys


def _has_independent_evidence(
    evidence: Sequence[Mapping[str, Any] | Observation],
) -> bool:
    """Return True iff at least one record has MEASURED or EXTERNAL_SOURCE status."""
    for item in evidence:
        if isinstance(item, Observation):
            if item.source_type.value in _INDEPENDENT_EVIDENCE_STATUSES:
                return True
        elif isinstance(item, Mapping):
            raw_status = item.get("source_type") or item.get("epistemic_status")
            if raw_status is None:
                continue
            normalized = (
                raw_status.value.lower()
                if isinstance(raw_status, EpistemicStatus)
                else str(raw_status).strip().lower()
            )
            if normalized in _INDEPENDENT_EVIDENCE_STATUSES:
                return True
    return False


@dataclass(frozen=True)
class L2CycleOutcome:
    """Immutable outcome record for one RCFE L2 evaluation/promotion/rollback cycle."""

    triggered: bool
    decision: str
    active_version_id: str
    proposal: ModelRevisionProposal | None
    evaluation: RevisionEvaluationSummary | None
    state_history: tuple[Mapping[str, Any], ...]
    version_diff: Mapping[str, Any] | None
    stored_record_id: str | None
    reason: str

    def __post_init__(self) -> None:
        valid_decisions = {"L1_ONLY", "PROMOTED", "ROLLED_BACK", "BUDGET_EXHAUSTED"}
        if self.decision not in valid_decisions:
            raise ValueError(
                f"Invalid L2CycleOutcome decision {self.decision!r}; "
                f"expected one of {sorted(valid_decisions)}."
            )
        object.__setattr__(self, "state_history", _freeze_recursive(tuple(self.state_history)))
        if self.version_diff is not None:
            object.__setattr__(self, "version_diff", _freeze_recursive(self.version_diff))


class L2RevisionController:
    """Controls RCFE L2 model-level recursion, gating, atomic promotion, and rollback."""

    def __init__(
        self,
        *,
        active_snapshot: ModelVersionSnapshot,
        store: ProvenanceStore,
        gate_suite: PromotionGateSuite | None = None,
        budget: L2RevisionBudget | None = None,
    ) -> None:
        self._active_snapshot: ModelVersionSnapshot = active_snapshot
        self._store: ProvenanceStore = store
        self._gate_suite: PromotionGateSuite = (
            gate_suite if gate_suite is not None else PromotionGateSuite()
        )
        self._budget: L2RevisionBudget = budget if budget is not None else L2RevisionBudget()
        self._revisions_used: int = 0

        # Ensure the initial known-good model version is recorded as the lineage root.
        if self._store.get_model_version(active_snapshot.version_id) is None:
            self._store.record_model_version(
                active_snapshot.version_id,
                active_snapshot.to_dict(),
                parent_version=active_snapshot.parent_version,
                metadata={"role": "initial_active_snapshot"},
            )

    @property
    def active_snapshot(self) -> ModelVersionSnapshot:
        return self._active_snapshot

    @property
    def store(self) -> ProvenanceStore:
        return self._store

    @property
    def gate_suite(self) -> PromotionGateSuite:
        return self._gate_suite

    @property
    def budget(self) -> L2RevisionBudget:
        return self._budget

    @property
    def revisions_used(self) -> int:
        return self._revisions_used

    def should_trigger_l2(
        self,
        attributions: Sequence[Mapping[str, Any] | ErrorAttribution],
        evidence: Sequence[Mapping[str, Any] | Observation] = (),
    ) -> tuple[bool, str]:
        """Decide whether the error signal crosses the L1 -> L2 escalation boundary.

        Triggers L2 only when:
        - The same attributable error category recurs ``>= budget.min_pattern_occurrences`` times, OR
        - Independent empirical evidence (``MEASURED`` or ``EXTERNAL_SOURCE``) accompanies at least
          one attribution.

        A single isolated error without independent evidence stays in L1.
        """
        pattern_keys = _extract_attribution_pattern_keys(attributions)
        counts: dict[str, int] = {}
        for key in pattern_keys:
            counts[key] = counts.get(key, 0) + 1

        max_count = max(counts.values()) if counts else 0
        if max_count >= self._budget.min_pattern_occurrences:
            dominant = max(counts, key=lambda k: (counts[k], k))
            return (
                True,
                f"repeated_attributable_pattern:{dominant} (count={max_count})",
            )

        if attributions and _has_independent_evidence(evidence):
            return (True, "independent_empirical_evidence_present")

        return (
            False,
            "isolated_error_without_independent_evidence_remains_in_l1",
        )

    def run_cycle(
        self,
        *,
        proposal: ModelRevisionProposal,
        attributions: Sequence[Mapping[str, Any] | ErrorAttribution],
        evidence: Sequence[Mapping[str, Any] | Observation] = (),
        state_machine: StateMachine | None = None,
        iteration_id: int = 0,
        candidate_version_id: str | None = None,
    ) -> L2CycleOutcome:
        """Execute one bounded L2 evaluation, promotion, or rollback cycle."""
        should_trigger, trigger_reason = self.should_trigger_l2(attributions, evidence)
        if not should_trigger:
            existing_history = (
                tuple(rec.to_dict() for rec in state_machine.history)
                if state_machine is not None
                else ()
            )
            return L2CycleOutcome(
                triggered=False,
                decision="L1_ONLY",
                active_version_id=self._active_snapshot.version_id,
                proposal=None,
                evaluation=None,
                state_history=existing_history,
                version_diff=None,
                stored_record_id=None,
                reason=trigger_reason,
            )

        if self._revisions_used >= self._budget.max_model_revisions_per_run:
            sm_budget = (
                state_machine
                if state_machine is not None
                else StateMachine(initial_state=RunState.ATTRIBUTED, allow_l2_l3=True)
            )
            if not sm_budget.is_terminal and sm_budget.can_transition(RunState.BUDGET_EXHAUSTED):
                sm_budget.transition(
                    RunState.BUDGET_EXHAUSTED,
                    reason=(
                        f"L2 revision budget exhausted ({self._revisions_used}/"
                        f"{self._budget.max_model_revisions_per_run})."
                    ),
                    iteration_id=iteration_id,
                )
            return L2CycleOutcome(
                triggered=True,
                decision="BUDGET_EXHAUSTED",
                active_version_id=self._active_snapshot.version_id,
                proposal=proposal,
                evaluation=None,
                state_history=tuple(rec.to_dict() for rec in sm_budget.history),
                version_diff=None,
                stored_record_id=None,
                reason=(
                    f"L2 revision budget exhausted: {self._revisions_used}/"
                    f"{self._budget.max_model_revisions_per_run}."
                ),
            )

        if proposal.parent_version != self._active_snapshot.version_id:
            raise ValueError(
                f"Proposal parent_version {proposal.parent_version!r} does not match "
                f"active snapshot version {self._active_snapshot.version_id!r}."
            )

        if state_machine is not None:
            if state_machine.state != RunState.ATTRIBUTED:
                raise ValueError(
                    f"Provided StateMachine must be in ATTRIBUTED state, "
                    f"got {state_machine.state.value}."
                )
            sm = state_machine
        else:
            sm = StateMachine(initial_state=RunState.ATTRIBUTED, allow_l2_l3=True)

        # Consume L2 revision budget for this staged proposal attempt.
        self._revisions_used += 1

        # 1. ATTRIBUTED -> MODEL_REVISION_PROPOSED
        sm.transition(
            RunState.MODEL_REVISION_PROPOSED,
            reason=(
                f"Staged L2 revision '{proposal.revision_id}' ({proposal.scope}) "
                f"triggered by {trigger_reason}."
            ),
            iteration_id=iteration_id,
        )

        # 2. Isolated 5-gate evaluation on candidate snapshot (active_snapshot untouched).
        summary, candidate_snapshot = self._gate_suite.evaluate(
            self._active_snapshot,
            proposal,
            candidate_version_id=candidate_version_id,
        )

        # 3. MODEL_REVISION_PROPOSED -> MODEL_REVISION_TESTED
        sm.transition(
            RunState.MODEL_REVISION_TESTED,
            reason=(
                f"Evaluated 5 promotion gates for '{proposal.revision_id}': "
                f"overall={summary.overall_verdict}, approved={summary.approved}."
            ),
            iteration_id=iteration_id,
            verdict=summary.overall_verdict,
        )

        if summary.approved and candidate_snapshot is not None:
            previous_snapshot = self._active_snapshot
            diff = compute_version_diff(
                previous_snapshot.to_dict(),
                candidate_snapshot.to_dict(),
            )
            self._store.record_model_version(
                candidate_snapshot.version_id,
                candidate_snapshot.to_dict(),
                parent_version=previous_snapshot.version_id,
                diff=diff,
                metadata={
                    "revision_id": proposal.revision_id,
                    "scope": proposal.scope,
                    "target_component": proposal.target_component,
                    "rationale": proposal.rationale,
                    "trigger_reason": trigger_reason,
                },
            )
            validation_rec_id = self._store.record_validation(
                summary.to_dict(),
                metadata={
                    "decision": "PROMOTED",
                    "promoted_version": candidate_snapshot.version_id,
                },
            )

            # Atomic switch to the validated candidate snapshot.
            self._active_snapshot = candidate_snapshot

            # 4a. MODEL_REVISION_TESTED -> MODEL_PROMOTED -> RE_EXPLORED
            sm.transition(
                RunState.MODEL_PROMOTED,
                reason=(
                    f"Promoted model version '{candidate_snapshot.version_id}' "
                    f"from '{previous_snapshot.version_id}'."
                ),
                iteration_id=iteration_id,
            )
            sm.transition(
                RunState.RE_EXPLORED,
                reason=(
                    f"Re-entering exploration with promoted model "
                    f"'{candidate_snapshot.version_id}'."
                ),
                iteration_id=iteration_id + 1,
            )
            return L2CycleOutcome(
                triggered=True,
                decision="PROMOTED",
                active_version_id=self._active_snapshot.version_id,
                proposal=proposal,
                evaluation=summary,
                state_history=tuple(rec.to_dict() for rec in sm.history),
                version_diff=diff,
                stored_record_id=validation_rec_id,
                reason=(
                    f"Promoted '{candidate_snapshot.version_id}' after passing all 5 gates "
                    f"({trigger_reason})."
                ),
            )

        # Rollback path: active_snapshot stays strictly at the prior known-good version.
        rollback_reason = (
            f"Revision '{proposal.revision_id}' rejected "
            f"(overall={summary.overall_verdict}, failed_gates={list(summary.failed_gates)})."
        )
        neg_rec_id = self._store.record_negative_result(
            {
                "event": "l2_model_revision_rollback",
                "active_version_preserved": self._active_snapshot.version_id,
                "proposal": proposal.to_dict(),
                "evaluation": summary.to_dict(),
                "reason": rollback_reason,
                "trigger_reason": trigger_reason,
            },
            metadata={
                "decision": "ROLLED_BACK",
                "active_version_id": self._active_snapshot.version_id,
            },
        )

        # 4b. MODEL_REVISION_TESTED -> ROLLBACK -> RE_EXPLORED
        sm.transition(
            RunState.ROLLBACK,
            reason=rollback_reason,
            iteration_id=iteration_id,
        )
        sm.transition(
            RunState.RE_EXPLORED,
            reason=(
                f"Restored exact known-good model '{self._active_snapshot.version_id}' "
                "and re-entering exploration."
            ),
            iteration_id=iteration_id + 1,
        )
        return L2CycleOutcome(
            triggered=True,
            decision="ROLLED_BACK",
            active_version_id=self._active_snapshot.version_id,
            proposal=proposal,
            evaluation=summary,
            state_history=tuple(rec.to_dict() for rec in sm.history),
            version_diff=None,
            stored_record_id=neg_rec_id,
            reason=rollback_reason,
        )
