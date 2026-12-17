"""Integration tests for Orchestrator, Protocol contracts, dynamic wiring, and RCFE L1."""

from __future__ import annotations

import importlib
import json
import sys
import types
from typing import Any

import pytest

from pce.cognition.roles import AnalystAgent, ExplorerAgent
from pce.core import Candidate, ConceptState
from pce.orchestration import (
    AnalystPort,
    ExplorerPort,
    FallbackAnalystDriver,
    FallbackExplorerDriver,
    FallbackValidatorDriver,
    Orchestrator,
    RunBudget,
    RunState,
    ValidatorPort,
    build_default_orchestrator,
)
from pce.validation.pipeline import ValidatorPipeline

_OPTIONAL_DRIVER_MODULES = frozenset({"pce.cognition.roles", "pce.validation.pipeline"})


def _simulate_missing_optional_modules(monkeypatch: pytest.MonkeyPatch) -> Any:
    real_import_module = importlib.import_module

    def missing_optional_import(name: str, package: str | None = None) -> Any:
        if name in _OPTIONAL_DRIVER_MODULES:
            raise ModuleNotFoundError(f"No module named {name!r}")
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", missing_optional_import)
    return real_import_module


class _StubAnalyst:
    def __init__(self, shared_state: ConceptState | None = None) -> None:
        self._shared_state = shared_state

    def analyze(
        self,
        concept: str,
        context: dict[str, Any],
        goal: dict[str, Any],
        *,
        seed: int = 0,
    ) -> list[ConceptState]:
        if self._shared_state is not None:
            return [self._shared_state]
        return [
            ConceptState(
                concept_id=concept,
                features={"material": "steel", "electrical_conductivity": "conductive"},
                context=dict(context),
                goal=dict(goal),
            )
        ]


class _StubExplorer:
    def __init__(self, *, static_mechanism: bool = False) -> None:
        self._static_mechanism = static_mechanism
        self.received_feedbacks: list[dict[str, Any] | None] = []
        self.received_max_candidates: list[int] = []

    def explore_and_synthesize(
        self,
        states: list[ConceptState],
        goal: dict[str, Any],
        *,
        max_candidates: int = 8,
        seed: int = 0,
        feedback: dict[str, Any] | None = None,
    ) -> list[Candidate]:
        self.received_feedbacks.append(feedback)
        self.received_max_candidates.append(max_candidates)
        state = states[0]
        if self._static_mechanism or feedback is None:
            return [
                Candidate(
                    candidate_id=f"{state.concept_id}_bare_probe_s{seed}",
                    source_concepts=[state.concept_id],
                    transformation_trace=[{"operator": "DECOMPOSE", "mechanism": "bare_probe"}],
                    predicted_affordances=[
                        {"action": "probe_gap", "mechanism": "bare_probe", "insulated": False}
                    ],
                )
            ]
        iter_id = int(feedback.get("iteration_id", 1))
        is_insulated = state.features.get("electrical_conductivity") == "insulated"
        return [
            Candidate(
                candidate_id=f"{state.concept_id}_insulated_probe_i{iter_id}",
                source_concepts=[state.concept_id],
                transformation_trace=[
                    {"operator": "SUBSTITUTE", "mechanism": "insulated_sleeve_probe"}
                ],
                predicted_affordances=[
                    {
                        "action": "safe_probe_gap",
                        "mechanism": "insulated_sleeve_probe",
                        "insulated": is_insulated,
                    }
                ],
            )
        ]


class _StubValidator:
    def __init__(self, mode: str = "rcfe_pass_on_insulated") -> None:
        self._mode = mode

    def validate_and_evaluate(
        self,
        candidates: list[Candidate],
        states: list[ConceptState],
        goal: dict[str, Any],
    ) -> dict[str, Any]:
        if self._mode == "unknown":
            return {
                "overall_verdict": "UNKNOWN",
                "requires_revision": False,
                "candidate_reports": [
                    {
                        "candidate_id": c.candidate_id,
                        "verdict": "UNKNOWN",
                        "status": "hypothesis",
                        "constraint_checks": [
                            {"constraint": "external_measurement", "verdict": "UNKNOWN"}
                        ],
                        "critique": "Insufficient independent evidence.",
                        "evaluation_vector": {"feasibility": 0.5, "safety": 0.5},
                    }
                    for c in candidates
                ],
                "attributions": [],
                "rejected_candidates": [],
            }

        if self._mode == "always_fail":
            return {
                "overall_verdict": "FAIL",
                "requires_revision": True,
                "candidate_reports": [
                    {
                        "candidate_id": c.candidate_id,
                        "verdict": "FAIL",
                        "status": "rejected",
                        "constraint_checks": [{"constraint": "hard_rule", "verdict": "FAIL"}],
                        "critique": "Still fails hard rule.",
                        "evaluation_vector": {"feasibility": 0.1, "safety": 0.1},
                    }
                    for c in candidates
                ],
                "attributions": [
                    {
                        "candidate_id": candidates[0].candidate_id,
                        "category": "constraint_violation",
                        "reason": "Hard rule unmet.",
                        "suggested_state_patch": {"features": {"retry_flag": True}},
                    }
                ],
                "rejected_candidates": [
                    {"candidate_id": c.candidate_id, "reason": "Hard rule unmet."}
                    for c in candidates
                ],
            }

        # mode == "rcfe_pass_on_insulated"
        insulated = states[0].features.get("electrical_conductivity") == "insulated"
        if not insulated:
            return {
                "overall_verdict": "FAIL",
                "requires_revision": True,
                "candidate_reports": [
                    {
                        "candidate_id": c.candidate_id,
                        "verdict": "FAIL",
                        "status": "rejected",
                        "constraint_checks": [
                            {"constraint": "electrical_insulation", "verdict": "FAIL"}
                        ],
                        "critique": "Conductive shaft violates insulation constraint.",
                        "evaluation_vector": {"feasibility": 0.2, "safety": 0.0},
                    }
                    for c in candidates
                ],
                "attributions": [
                    {
                        "candidate_id": candidates[0].candidate_id,
                        "category": "constraint_violation",
                        "reason": "Requires insulated shaft.",
                        "suggested_state_patch": {
                            "features": {"electrical_conductivity": "insulated"}
                        },
                    }
                ],
                "rejected_candidates": [
                    {
                        "candidate_id": c.candidate_id,
                        "reason": "Conductive shaft violates insulation constraint.",
                    }
                    for c in candidates
                ],
            }

        return {
            "overall_verdict": "PASS",
            "requires_revision": False,
            "candidate_reports": [
                {
                    "candidate_id": c.candidate_id,
                    "verdict": "PASS",
                    "status": "feasible",
                    "constraint_checks": [
                        {"constraint": "electrical_insulation", "verdict": "PASS"}
                    ],
                    "critique": "Insulated probe satisfies all constraints.",
                    "evaluation_vector": {"feasibility": 0.9, "safety": 0.95},
                }
                for c in candidates
            ],
            "attributions": [],
            "rejected_candidates": [],
        }


def test_runtime_checkable_protocols_for_fallbacks_and_stubs() -> None:
    assert isinstance(FallbackAnalystDriver(), AnalystPort)
    assert isinstance(FallbackExplorerDriver(), ExplorerPort)
    assert isinstance(FallbackValidatorDriver(), ValidatorPort)

    assert isinstance(_StubAnalyst(), AnalystPort)
    assert isinstance(_StubExplorer(), ExplorerPort)
    assert isinstance(_StubValidator(), ValidatorPort)


def test_default_orchestrator_offline_screwdriver_benchmark_deterministic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _simulate_missing_optional_modules(monkeypatch)
    orch_a = build_default_orchestrator(seed=42)
    orch_b = build_default_orchestrator(seed=42)

    report_a = orch_a.run(
        "screwdriver",
        context={"environment": "workshop"},
        goal={"objective": "alternative_uses"},
        seed=42,
    )
    report_b = orch_b.run(
        "screwdriver",
        context={"environment": "workshop"},
        goal={"objective": "alternative_uses"},
        seed=42,
    )

    assert report_a.final_state is RunState.COMPLETED
    assert report_a.stop_reason == "completed_validated_pass"
    assert report_a.iterations == 1
    assert report_a.unfinished_stages == []
    assert len(report_a.candidates) >= 1
    assert [c.candidate_id for c in report_a.candidates] == [
        c.candidate_id for c in report_b.candidates
    ]
    assert report_a.run_id == report_b.run_id

    dict_a = report_a.to_dict()
    serialized = json.dumps(dict_a)
    assert "screwdriver" in serialized
    assert dict_a["final_state"] == "COMPLETED"
    assert len(dict_a["audit_events"]) >= 12


def test_default_orchestrator_real_drivers_screwdriver_benchmark_deterministic() -> None:
    orch_a = build_default_orchestrator(seed=42)
    orch_b = build_default_orchestrator(seed=42)

    assert isinstance(orch_a.analyst, AnalystAgent)
    assert isinstance(orch_a.explorer, ExplorerAgent)
    assert isinstance(orch_a.validator, ValidatorPipeline)

    report_a = orch_a.run(
        "screwdriver",
        context={"environment": "workshop"},
        goal={"objective": "alternative_uses"},
        seed=42,
    )
    report_b = orch_b.run(
        "screwdriver",
        context={"environment": "workshop"},
        goal={"objective": "alternative_uses"},
        seed=42,
    )

    assert report_a.final_state is RunState.PARTIAL
    assert report_a.stop_reason == "validation_unknown_partial"
    assert report_a.iterations == 1
    assert len(report_a.candidates) >= 2
    assert [c.candidate_id for c in report_a.candidates] == [
        c.candidate_id for c in report_b.candidates
    ]
    assert report_a.run_id == report_b.run_id

    dict_a = report_a.to_dict()
    serialized = json.dumps(dict_a)
    assert "screwdriver" in serialized
    assert dict_a["final_state"] == "PARTIAL"
    assert len(dict_a["audit_events"]) >= 10


def test_build_default_orchestrator_dynamic_importlib_injection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Case 1: modules absent -> fallback drivers used
    real_import_module = _simulate_missing_optional_modules(monkeypatch)
    fallback_orch = build_default_orchestrator()
    assert isinstance(fallback_orch.analyst, FallbackAnalystDriver)
    assert isinstance(fallback_orch.explorer, FallbackExplorerDriver)
    assert isinstance(fallback_orch.validator, FallbackValidatorDriver)

    # Case 2: fake cognition & validation modules injected -> custom drivers loaded
    monkeypatch.setattr(importlib, "import_module", real_import_module)
    fake_cognition_pkg = types.ModuleType("pce.cognition")
    fake_roles_mod = types.ModuleType("pce.cognition.roles")
    fake_roles_mod.AnalystAgent = _StubAnalyst  # type: ignore[attr-defined]
    fake_roles_mod.ExplorerAgent = _StubExplorer  # type: ignore[attr-defined]

    fake_validation_pkg = types.ModuleType("pce.validation")
    fake_pipeline_mod = types.ModuleType("pce.validation.pipeline")
    fake_pipeline_mod.ValidatorPipeline = _StubValidator  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "pce.cognition", fake_cognition_pkg)
    monkeypatch.setitem(sys.modules, "pce.cognition.roles", fake_roles_mod)
    monkeypatch.setitem(sys.modules, "pce.validation", fake_validation_pkg)
    monkeypatch.setitem(sys.modules, "pce.validation.pipeline", fake_pipeline_mod)

    injected_orch = build_default_orchestrator()
    assert isinstance(injected_orch.analyst, _StubAnalyst)
    assert isinstance(injected_orch.explorer, _StubExplorer)
    assert isinstance(injected_orch.validator, _StubValidator)


def test_rcfe_l1_loop_patches_local_state_without_mutating_original() -> None:
    original_state = ConceptState(
        concept_id="screwdriver",
        features={"material": "steel", "electrical_conductivity": "conductive"},
    )
    analyst = _StubAnalyst(shared_state=original_state)
    explorer = _StubExplorer(static_mechanism=False)
    validator = _StubValidator(mode="rcfe_pass_on_insulated")
    budget = RunBudget(
        max_candidate_count=8,
        max_reexploration_candidates=3,
        max_recursive_cycles=2,
        max_repair_attempts=2,
    )
    orch = Orchestrator(analyst=analyst, explorer=explorer, validator=validator, budget=budget)

    report = orch.run("screwdriver", goal={"require_insulation": True}, seed=7)

    assert report.final_state is RunState.COMPLETED
    assert report.iterations == 2
    assert len(report.state_diffs) == 1
    assert report.state_diffs[0]["scope"] == "STATE"
    assert report.states[0].features["electrical_conductivity"] == "insulated"
    # Critical invariant: caller/shared ConceptState must never be mutated in place.
    assert original_state.features["electrical_conductivity"] == "conductive"

    # Verify RCFE L1 transition sequence occurred in state_history
    states_visited = [entry["to_state"] for entry in report.state_history]
    assert "ATTRIBUTED" in states_visited
    assert "STATE_UPDATED" in states_visited
    assert "RE-EXPLORED" in states_visited
    re_explored_idx = states_visited.index("RE-EXPLORED")
    assert states_visited[re_explored_idx + 1] == "EXPLORED"

    # Verify feedback passed to Explorer on iteration 1 and candidate cap respected
    assert explorer.received_feedbacks[0] is None
    assert explorer.received_feedbacks[1] is not None
    assert explorer.received_feedbacks[1]["iteration_id"] == 1
    assert len(explorer.received_feedbacks[1]["attributions"]) == 1
    assert explorer.received_max_candidates == [8, 3]


def test_rcfe_l1_stops_on_no_improvement() -> None:
    analyst = _StubAnalyst()
    explorer = _StubExplorer(static_mechanism=True)
    validator = _StubValidator(mode="always_fail")
    budget = RunBudget(max_recursive_cycles=5, max_repair_attempts=5)
    orch = Orchestrator(
        analyst=analyst,
        explorer=explorer,
        validator=validator,
        budget=budget,
        max_no_improvement_rounds=1,
    )

    report = orch.run("screwdriver", goal={"objective": "probe"}, seed=1)
    assert report.final_state is RunState.STOPPED_NO_IMPROVEMENT
    assert "no_improvement" in report.stop_reason
    assert report.iterations == 2


@pytest.mark.parametrize(
    ("policy", "expected_state"),
    [
        ("partial", RunState.PARTIAL),
        ("needs_input", RunState.NEEDS_INPUT),
    ],
)
def test_unknown_validation_never_enters_critiqued_or_completed(
    policy: str,
    expected_state: RunState,
) -> None:
    orch = Orchestrator(
        analyst=_StubAnalyst(),
        explorer=_StubExplorer(),
        validator=_StubValidator(mode="unknown"),
        unknown_policy=policy,
    )
    report = orch.run("screwdriver", goal={"require_verified_evidence": True}, seed=3)

    assert report.final_state is expected_state
    visited = {entry["to_state"] for entry in report.state_history}
    assert "CRITIQUED" not in visited
    assert "COMPLETED" not in visited
    assert "unknown" in report.stop_reason


def test_budget_exhausted_on_recursive_cycles() -> None:
    orch = Orchestrator(
        analyst=_StubAnalyst(),
        explorer=_StubExplorer(static_mechanism=False),
        validator=_StubValidator(mode="always_fail"),
        budget=RunBudget(max_recursive_cycles=0, max_repair_attempts=2),
    )
    report = orch.run("screwdriver", seed=5)
    assert report.final_state is RunState.BUDGET_EXHAUSTED
    assert "max_recursive_cycles" in report.stop_reason
    assert len(report.audit_events) > 0


def test_budget_exhausted_on_total_model_calls() -> None:
    orch = Orchestrator(
        analyst=_StubAnalyst(),
        explorer=_StubExplorer(),
        validator=_StubValidator(mode="rcfe_pass_on_insulated"),
        budget=RunBudget(max_total_model_calls=2),
    )
    report = orch.run("screwdriver", seed=5)
    assert report.final_state is RunState.BUDGET_EXHAUSTED
    assert "max_total_model_calls" in report.stop_reason


def test_budget_exhausted_on_wall_clock() -> None:
    ticks = iter([0.0, 0.1, 0.2, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0])

    def advancing_clock() -> float:
        return next(ticks, 10.0)

    orch = Orchestrator(
        analyst=_StubAnalyst(),
        explorer=_StubExplorer(),
        validator=_StubValidator(mode="rcfe_pass_on_insulated"),
        budget=RunBudget(max_wall_clock_seconds=1.0),
        clock=advancing_clock,
    )
    report = orch.run("screwdriver", seed=5)
    assert report.final_state is RunState.BUDGET_EXHAUSTED
    assert "max_wall_clock_seconds" in report.stop_reason
    assert any(evt["status"] == "budget_exhausted" for evt in report.audit_events)


def test_budget_exhausted_on_repair_attempts() -> None:
    orch = Orchestrator(
        analyst=_StubAnalyst(),
        explorer=_StubExplorer(static_mechanism=False),
        validator=_StubValidator(mode="always_fail"),
        budget=RunBudget(max_recursive_cycles=3, max_repair_attempts=0),
    )
    report = orch.run("screwdriver", seed=5)
    assert report.final_state is RunState.BUDGET_EXHAUSTED
    assert "max_repair_attempts" in report.stop_reason


def test_default_fallback_drivers_complete_rcfe_l1_and_handle_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _simulate_missing_optional_modules(monkeypatch)
    orch = build_default_orchestrator(seed=11)

    rcfe_report = orch.run(
        "screwdriver",
        context={"environment": "electrical_panel"},
        goal={"objective": "probe_narrow_channel", "require_insulation": True},
        seed=11,
    )
    assert rcfe_report.final_state is RunState.COMPLETED
    assert rcfe_report.iterations == 2
    assert len(rcfe_report.state_diffs) == 1
    assert rcfe_report.states[0].features["electrical_conductivity"] == "insulated"

    unknown_report = orch.run(
        "screwdriver",
        goal={"objective": "verify_torque", "require_verified_evidence": True},
        seed=11,
    )
    assert unknown_report.final_state is RunState.PARTIAL
    assert "unknown" in unknown_report.stop_reason
