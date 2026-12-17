"""Ablation configurations built purely by constructor injection (benchmark §5).

None of the wrapped modules is modified: every ablation composes the
existing ``AnalystAgent``, ``ExplorerAgent``, ``ValidatorPipeline`` and
``Orchestrator`` through their injection points (``knowledge=`` /
``operators=`` constructor arguments and the analyst/explorer/validator
ports). Modes:

- ``full_pce``: polymorphic analysis + all eight operators + goal
  conditioning + anti-self-confirmation grounding + RCFE L1 (the formal
  pipeline; RQ1-RQ3 reference configuration).
- ``no_polymorphism``: only the single canonical (or primary) interpretation
  survives — validates the polymorphic gain of RQ1.
- ``no_operators``: the explorer keeps base candidates only (no operator
  derivatives) — validates RQ2.
- ``ablate_operator:<NAME>``: removes exactly one named operator from the
  eight — per-operator RQ2 ablation.
- ``no_goal_conditioning``: the exploration phase receives a neutralized
  goal (goal guidance masked); analyst and validator keep the real goal —
  validates RQ3.
- ``no_grounding``: EXPERIMENTAL CONTROL ONLY. The anti-self-confirmation
  gate is disabled by rewriting UNKNOWN checks to PASS so the harness can
  measure the false-pass rate and calibration degradation of a
  self-confirming validator. It never changes the semantics of the formal
  pipeline and must not be used for acceptance claims.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from pce.cognition.roles import AnalystAgent, ExplorerAgent
from pce.core import Candidate, ConceptState
from pce.operators.base import Operator
from pce.operators.library import OPERATORS
from pce.orchestration.budgets import RunBudget
from pce.orchestration.orchestrator import Orchestrator, RunReport
from pce.orchestration.ports import AnalystPort, ExplorerPort, ValidatorPort
from pce.validation.pipeline import ValidatorPipeline

__all__ = [
    "BASE_ABLATIONS",
    "FULL_PCE",
    "NO_GOAL_CONDITIONING",
    "NO_GROUNDING",
    "NO_OPERATORS",
    "NO_POLYMORPHISM",
    "OPERATOR_ABLATION_PREFIX",
    "AblatedPipeline",
    "build_pipeline",
    "known_operator_names",
    "validate_ablation_mode",
]

FULL_PCE = "full_pce"
NO_POLYMORPHISM = "no_polymorphism"
NO_OPERATORS = "no_operators"
NO_GOAL_CONDITIONING = "no_goal_conditioning"
NO_GROUNDING = "no_grounding"
OPERATOR_ABLATION_PREFIX = "ablate_operator:"

#: Default ablation set used by the harness when none is requested.
BASE_ABLATIONS: tuple[str, ...] = (
    FULL_PCE,
    NO_POLYMORPHISM,
    NO_OPERATORS,
    NO_GOAL_CONDITIONING,
    NO_GROUNDING,
)

_OPERATORS_BY_NAME: dict[str, Operator] = {
    operator.name.value: operator for operator in OPERATORS
}

_NEUTRAL_GOAL: dict[str, Any] = {
    "task": "",
    "description": "",
    "goal": "",
    "keywords": [],
    "target": "",
}


def known_operator_names() -> tuple[str, ...]:
    """The eight declared operator names, sorted."""
    return tuple(sorted(_OPERATORS_BY_NAME))


def validate_ablation_mode(mode: str) -> str:
    """Validate an ablation mode name; returns it or raises ``ValueError``."""
    name = str(mode)
    if name in (
        FULL_PCE,
        NO_POLYMORPHISM,
        NO_OPERATORS,
        NO_GOAL_CONDITIONING,
        NO_GROUNDING,
    ):
        return name
    if name.startswith(OPERATOR_ABLATION_PREFIX):
        operator_name = name[len(OPERATOR_ABLATION_PREFIX):].strip().upper()
        if operator_name not in _OPERATORS_BY_NAME:
            raise ValueError(
                f"unknown operator in ablation mode {mode!r}; known operators: "
                f"{known_operator_names()}"
            )
        return OPERATOR_ABLATION_PREFIX + operator_name
    raise ValueError(
        f"unknown ablation mode {mode!r}; expected one of {list(BASE_ABLATIONS)} "
        f"or '{OPERATOR_ABLATION_PREFIX}<OPERATOR_NAME>'"
    )


# ---------------------------------------------------------------------------
# Ablation wrappers (composition only; wrapped modules are never modified)
# ---------------------------------------------------------------------------


class _CanonicalOnlyAnalyst:
    """``no_polymorphism``: keep only the single canonical interpretation.

    Prefers the state whose contextual role declares ``canonical``; when no
    canonical role exists (generic-knowledge concepts) the primary (first)
    state is kept. This removes the polymorphic state set S(c, G) down to a
    single ConceptState to validate the RQ1 polymorphism gain.
    """

    def __init__(self, inner: AnalystPort) -> None:
        self._inner = inner

    def analyze(
        self,
        concept: str,
        context: dict[str, Any],
        goal: dict[str, Any],
        *,
        seed: int = 0,
    ) -> list[ConceptState]:
        states = self._inner.analyze(concept, context, goal, seed=seed)
        if not states:
            return []
        for state in states:
            if "canonical" in str(state.context.get("role", "")):
                return [state]
        return [states[0]]


class _UnconditionedExplorer:
    """``no_goal_conditioning``: mask exploration-phase goal guidance.

    The inner explorer receives a neutral goal, so no goal terms can steer
    affordance ordering or blending. The analyst and the validator still
    receive the real goal (contextualization and grounding stay intact);
    only the exploration stage is unconditioned.
    """

    def __init__(self, inner: ExplorerPort) -> None:
        self._inner = inner

    def explore_and_synthesize(
        self,
        states: list[ConceptState],
        goal: dict[str, Any],
        *,
        max_candidates: int = 8,
        seed: int = 0,
        feedback: dict[str, Any] | None = None,
    ) -> list[Candidate]:
        del goal  # masked on purpose: the exploration phase is unconditioned
        return self._inner.explore_and_synthesize(
            states,
            dict(_NEUTRAL_GOAL),
            max_candidates=max_candidates,
            seed=seed,
            feedback=feedback,
        )


class _UngroundedValidator:
    """``no_grounding`` EXPERIMENTAL CONTROL: disables anti-self-confirmation.

    Delegates to the real :class:`ValidatorPipeline`, then rewrites every
    UNKNOWN check (missing independent grounding) to PASS and recomputes
    statuses. The report is marked ``grounding.enabled == False`` so the
    harness and reviewers can never mistake this control for formal-pipeline
    semantics. Hard FAILs (known physics violations, independent refutes)
    are preserved — the control only removes the grounding requirement.
    """

    def __init__(self, inner: ValidatorPort) -> None:
        self._inner = inner

    def validate_and_evaluate(
        self,
        candidates: list[Candidate],
        states: list[ConceptState],
        goal: dict[str, Any],
    ) -> dict[str, Any]:
        report = self._inner.validate_and_evaluate(candidates, states, goal)
        rewritten_reports: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []
        for entry in report.get("candidate_reports", []):
            if not isinstance(entry, dict):
                continue
            checks = entry.get("constraint_checks", [])
            new_checks: list[dict[str, Any]] = []
            for check in checks:
                if not isinstance(check, dict):
                    new_checks.append(check)
                    continue
                if check.get("verdict") == "UNKNOWN":
                    new_checks.append(
                        {
                            **check,
                            "verdict": "PASS",
                            "false_confirmation": True,
                            "reason": (
                                f"{check.get('reason', '')} "
                                "[no_grounding control: UNKNOWN rewritten to PASS "
                                "without independent evidence]"
                            ).strip(),
                        }
                    )
                else:
                    new_checks.append(dict(check))
            hard_fail = any(
                isinstance(check, dict)
                and check.get("verdict") == "FAIL"
                and bool(check.get("hard"))
                for check in new_checks
            )
            any_fail = any(
                isinstance(check, dict) and check.get("verdict") == "FAIL"
                for check in new_checks
            )
            any_pass = any(
                isinstance(check, dict) and check.get("verdict") == "PASS"
                for check in new_checks
            )
            if hard_fail:
                status = "rejected"
                verdict = "FAIL"
            elif any_fail:
                status = "hypothesis"
                verdict = "FAIL"
            elif new_checks and any_pass:
                status = "feasible"
                verdict = "PASS"
            else:
                status = "hypothesis"
                verdict = "UNKNOWN"
            rewritten = {
                **entry,
                "verdict": verdict,
                "status": status,
                "constraint_checks": new_checks,
            }
            rewritten_reports.append(rewritten)
            if status == "rejected":
                rejected.append(
                    {
                        "candidate_id": str(entry.get("candidate_id", "")),
                        "status": status,
                        "reasons": [
                            f"hard constraint '{check.get('name', '?')}' failed"
                            for check in new_checks
                            if isinstance(check, dict)
                            and check.get("verdict") == "FAIL"
                            and bool(check.get("hard"))
                        ],
                    }
                )
        if any(entry["status"] == "rejected" for entry in rewritten_reports):
            overall = "FAIL"
        elif any(entry["status"] == "feasible" for entry in rewritten_reports):
            overall = "PASS"
        else:
            overall = "UNKNOWN"
        return {
            **report,
            "overall_verdict": overall,
            "requires_revision": overall == "FAIL",
            "candidate_reports": rewritten_reports,
            "rejected_candidates": rejected,
            "grounding": {
                "enabled": False,
                "control": NO_GROUNDING,
                "note": "experimental control: the anti-self-confirmation gate was "
                "disabled; UNKNOWN checks were rewritten to PASS. This report must "
                "never be used for acceptance claims.",
            },
        }


class _RecordingValidator:
    """``ValidatorPort`` proxy that keeps a snapshot of every report.

    The RCFE L1 loop replaces the run's validation report on each iteration;
    this proxy preserves the per-iteration history so the harness can keep
    negative results (rejections, UNKNOWNs) from *every* iteration instead
    of only the final one.
    """

    def __init__(self, inner: ValidatorPort) -> None:
        self._inner = inner
        self.reports: list[dict[str, Any]] = []

    def validate_and_evaluate(
        self,
        candidates: list[Candidate],
        states: list[ConceptState],
        goal: dict[str, Any],
    ) -> dict[str, Any]:
        report = self._inner.validate_and_evaluate(candidates, states, goal)
        self.reports.append(copy.deepcopy(report))
        return report


# ---------------------------------------------------------------------------
# Pipeline construction
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AblatedPipeline:
    """One ablation configuration: injected ports plus an Orchestrator run."""

    mode: str
    analyst: AnalystPort
    explorer: ExplorerPort
    validator: ValidatorPort

    def run(
        self,
        concept: str,
        context: Mapping[str, Any] | None = None,
        goal: Mapping[str, Any] | None = None,
        *,
        seed: int = 0,
        budget: RunBudget | None = None,
    ) -> RunReport:
        """Run one full RCFE L1 orchestration under this ablation."""
        report, _history = self.run_with_history(
            concept, context, goal, seed=seed, budget=budget
        )
        return report

    def run_with_history(
        self,
        concept: str,
        context: Mapping[str, Any] | None = None,
        goal: Mapping[str, Any] | None = None,
        *,
        seed: int = 0,
        budget: RunBudget | None = None,
    ) -> tuple[RunReport, list[dict[str, Any]]]:
        """Like :meth:`run`, plus the per-iteration validation history.

        The second element holds one deep-copied validation report per RCFE
        iteration (in iteration order), so callers can preserve negative
        results from failed iterations, not only from the final one.
        """
        recorder = _RecordingValidator(self.validator)
        orchestrator = Orchestrator(
            analyst=self.analyst,
            explorer=self.explorer,
            validator=recorder,
            budget=budget if budget is not None else RunBudget(),
            unknown_policy="partial",
        )
        report = orchestrator.run(
            concept,
            dict(context) if context is not None else {},
            dict(goal) if goal is not None else {},
            seed=seed,
        )
        return report, recorder.reports


def _operator_ablation(mode: str) -> tuple[Operator, ...]:
    operator_name = mode[len(OPERATOR_ABLATION_PREFIX):].strip().upper()
    return tuple(
        operator
        for operator in OPERATORS
        if operator.name.value != operator_name
    )


def build_pipeline(mode: str) -> AblatedPipeline:
    """Build the injected port triple for one validated ablation mode."""
    name = validate_ablation_mode(mode)
    validator: ValidatorPort = ValidatorPipeline()
    if name == FULL_PCE:
        return AblatedPipeline(name, AnalystAgent(), ExplorerAgent(), validator)
    if name == NO_POLYMORPHISM:
        return AblatedPipeline(
            name, _CanonicalOnlyAnalyst(AnalystAgent()), ExplorerAgent(), validator
        )
    if name == NO_OPERATORS:
        return AblatedPipeline(name, AnalystAgent(), ExplorerAgent(operators=()), validator)
    if name.startswith(OPERATOR_ABLATION_PREFIX):
        return AblatedPipeline(
            name,
            AnalystAgent(),
            ExplorerAgent(operators=_operator_ablation(name)),
            validator,
        )
    if name == NO_GOAL_CONDITIONING:
        return AblatedPipeline(
            name, AnalystAgent(), _UnconditionedExplorer(ExplorerAgent()), validator
        )
    if name == NO_GROUNDING:
        return AblatedPipeline(name, AnalystAgent(), ExplorerAgent(), _UngroundedValidator(validator))
    raise ValueError(f"unreachable ablation mode: {name!r}")  # pragma: no cover
