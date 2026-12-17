"""Tests for the benchmark & exploration round (B1-B3).

Covers:

- classical diffusion: row-stochastic transition matrix, distribution summing
  to 1.0, same-seed determinism, entropy bounds and top-k concepts, Random
  Walk with Restart;
- the M6 quantum-inspired backend: explicit ``is_hermitian`` positive and
  negative cases, unitary evolution preserving the probability norm below
  1e-7, the three phase-ablation modes (``random_phase`` reproducible for a
  fixed seed) and the matched-baseline L1 / Jensen-Shannon comparison;
- the six benchmark task families: frozen tasks, valid splits, JSON
  round-trip and unfamiliar-object concepts outside ``BASELINE_KNOWLEDGE``;
- the nine-dimensional metric aggregation: no single scalar score anywhere,
  Pareto front (cost minimized), cross-seed mean/variance summaries and
  preserved negative-result statistics;
- every ablation mode running through constructor injection, the
  ``no_grounding`` control being behaviourally distinguishable and marked;
- the ``run_benchmark_suite`` cross-branch contract: exact keyword-only
  signature, top-level keys, JSON serializability, suite filtering, external
  task injection and negative-result preservation.
"""

from __future__ import annotations

import dataclasses
import inspect
import json
import math
import operator
from collections.abc import Mapping
from typing import Any

import pytest

from pce.cognition import (
    BASELINE_KNOWLEDGE,
    AnalystAgent,
    ExplorerAgent,
    NodeKind,
    TypedConceptGraph,
    build_graph_from_states,
)
from pce.evaluation import (
    BASE_ABLATIONS,
    BENCHMARK_TASKS,
    FORBIDDEN_AGGREGATE_KEYS,
    FULL_PCE,
    NO_GOAL_CONDITIONING,
    NO_GROUNDING,
    NO_OPERATORS,
    NO_POLYMORPHISM,
    OPERATOR_ABLATION_PREFIX,
    SUITES,
    TASK_FAMILIES,
    BenchmarkTask,
    TaskSplit,
    aggregate_evaluation,
    build_pipeline,
    known_operator_names,
    mean_dimensions,
    mechanism_diversity_ratio,
    negative_result_stats,
    pareto_front,
    run_benchmark_suite,
    select_tasks,
    status_summary,
    std_dimensions,
    summarize_across_seeds,
    tasks_of_family,
    validate_ablation_mode,
    validate_suite,
)
from pce.exploration import (
    ClassicalDiffusion,
    PhaseMode,
    build_hamiltonian,
    compare_with_classical,
    diffuse,
    is_hermitian,
    jensen_shannon_distance,
    l1_distance,
    quantum_walk,
    random_walk_with_restart,
    shannon_entropy,
)
from pce.schemas import EVALUATION_DIMENSIONS

SCREWDRIVER_GOAL: dict[str, Any] = {
    "task": "explore alternative uses of a screwdriver under workshop constraints",
    "constraints": [
        {
            "name": "shaft_yield_under_torque",
            "description": "applied torque must not permanently deform the shaft",
            "hard": True,
        }
    ],
}


def _walk_graph() -> TypedConceptGraph:
    """Small deterministic six-node concept graph with dangling nodes."""
    graph = TypedConceptGraph()
    for node_id, label, kind in (
        ("concept:hammer", "hammer", NodeKind.CONCEPT),
        ("state:hammer::striker", "hammer::striker", NodeKind.CONCEPT),
        ("feature:head", "head", NodeKind.PART),
        ("affordance:drive", "drive", NodeKind.AFFORDANCE),
        ("affordance:pull", "pull", NodeKind.AFFORDANCE),
        ("constraint:recoil", "recoil", NodeKind.CONSTRAINT),
    ):
        graph.add_node(node_id, label, kind)
    graph.add_edge("concept:hammer", "state:hammer::striker", "interpreted_as")
    graph.add_edge("state:hammer::striker", "feature:head", "has_feature")
    graph.add_edge("feature:head", "affordance:drive", "enabled_by")
    graph.add_edge("feature:head", "affordance:pull", "enabled_by")
    graph.add_edge("state:hammer::striker", "constraint:recoil", "constrained_by")
    return graph


def _screwdriver_graph() -> TypedConceptGraph:
    states = AnalystAgent().analyze("screwdriver", {}, {"task": "repurpose"}, seed=0)
    return build_graph_from_states(states)


def _vector(**overrides: float) -> dict[str, float]:
    values = {name: 0.5 for name in EVALUATION_DIMENSIONS}
    values.update(overrides)
    return values


def _report(
    candidate_id: str,
    status: str,
    verdict: str,
    *,
    vector: Mapping[str, float] | None = None,
    checks: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "candidate_id": candidate_id,
        "status": status,
        "verdict": verdict,
        "constraint_checks": checks or [],
        "evaluation_vector": dict(vector if vector is not None else _vector()),
    }


def _assert_no_forbidden_keys(node: Any) -> None:
    if isinstance(node, Mapping):
        for key, value in node.items():
            assert str(key) not in FORBIDDEN_AGGREGATE_KEYS, f"scalar-collapse key {key!r}"
            _assert_no_forbidden_keys(value)
    elif isinstance(node, (list, tuple)):
        for item in node:
            _assert_no_forbidden_keys(item)


# ===========================================================================
# B1 — classical diffusion baseline
# ===========================================================================


def test_classical_diffusion_distribution_sums_to_one() -> None:
    graph = _walk_graph()
    for steps in (0, 1, 5, 12, 40):
        result = diffuse(graph, "concept:hammer", steps, seed=0)
        assert len(result.probabilities) == len(result.node_ids) == 6
        assert sum(result.probabilities) == pytest.approx(1.0, abs=1e-9)
        assert all(prob >= 0.0 for prob in result.probabilities)
    zero_step = diffuse(graph, "concept:hammer", 0, seed=0)
    start_index = zero_step.node_ids.index("concept:hammer")
    assert zero_step.probabilities[start_index] == pytest.approx(1.0)


def test_transition_matrix_is_row_stochastic_and_tamper_proof() -> None:
    diffusion = ClassicalDiffusion(_walk_graph())
    matrix = diffusion.transition_matrix()
    for matrix_row in matrix.values():
        assert sum(matrix_row.values()) == pytest.approx(1.0, abs=1e-9)
    # dangling node (no outgoing edges) spreads mass uniformly
    assert matrix["affordance:drive"]["concept:hammer"] == pytest.approx(1.0 / 6.0)
    frozen_row: Any = matrix["concept:hammer"]
    with pytest.raises(TypeError):
        operator.setitem(frozen_row, "extra", 1.0)


def test_classical_walk_same_seed_is_fully_deterministic() -> None:
    graph = _walk_graph()
    first = diffuse(graph, "concept:hammer", 8, seed=7)
    second = diffuse(graph, "concept:hammer", 8, seed=7)
    assert first.probabilities == second.probabilities
    assert first.top_k == second.top_k
    assert first.entropy == second.entropy

    restart_a = random_walk_with_restart(graph, "concept:hammer", alpha=0.2, seed=3)
    restart_b = random_walk_with_restart(graph, "concept:hammer", alpha=0.2, seed=3)
    assert restart_a.probabilities == restart_b.probabilities
    assert restart_a.top_k == restart_b.top_k


def test_classical_entropy_and_top_k() -> None:
    graph = _walk_graph()
    result = diffuse(graph, "concept:hammer", 30, seed=0)
    assert 0.0 <= result.entropy <= math.log2(6) + 1e-9
    # uniform distribution attains the maximum entropy bound
    assert shannon_entropy([1.0 / 6] * 6) == pytest.approx(math.log2(6))
    assert shannon_entropy([1.0, 0.0, 0.0]) == pytest.approx(0.0)

    assert len(result.top_k) == 5
    ranked = [prob for _, prob in result.top_k]
    assert ranked == sorted(ranked, reverse=True)
    top3 = result.top_concepts(3)
    assert len(top3) == 3
    assert result.top_concepts(0) == ()
    with pytest.raises(ValueError):
        result.top_concepts(-1)


def test_random_walk_with_restart_keeps_restart_mass() -> None:
    graph = _walk_graph()
    alpha = 0.15
    result = random_walk_with_restart(graph, "concept:hammer", alpha=alpha, seed=0)
    assert result.mode == "restart"
    assert sum(result.probabilities) == pytest.approx(1.0, abs=1e-9)
    start_index = result.node_ids.index("concept:hammer")
    # the fixed point always keeps at least the restart mass on the start node
    assert result.probabilities[start_index] >= alpha - 1e-6
    with pytest.raises(ValueError):
        random_walk_with_restart(graph, "concept:hammer", alpha=0.0)
    with pytest.raises(ValueError):
        random_walk_with_restart(graph, "concept:hammer", max_steps=0)


def test_unknown_start_node_raises_and_trajectories_are_seeded() -> None:
    graph = _walk_graph()
    with pytest.raises(KeyError):
        diffuse(graph, "concept:nope", 3, seed=0)
    diffusion = ClassicalDiffusion(graph)
    paths_a = diffusion.trajectories("concept:hammer", 3, 5, seed=2)
    paths_b = diffusion.trajectories("concept:hammer", 3, 5, seed=2)
    assert paths_a == paths_b
    assert len(paths_a) == 3
    for path in paths_a:
        assert path[0] == "concept:hammer"


def test_empty_graph_rejected() -> None:
    with pytest.raises(ValueError):
        ClassicalDiffusion(TypedConceptGraph())


# ===========================================================================
# B1 — M6 quantum-inspired complex-amplitude backend
# ===========================================================================


def test_is_hermitian_positive_cases() -> None:
    graph = _walk_graph()
    for mode in ("no_phase", "fixed_phase", "random_phase"):
        hamiltonian = build_hamiltonian(graph, phase_mode=mode, seed=5)
        assert is_hermitian(hamiltonian)
        assert is_hermitian(hamiltonian, tol=1e-6)
    assert is_hermitian([[2 + 0j, 0j], [0j, -1 + 0j]])
    assert is_hermitian([])  # vacuously


def test_is_hermitian_negative_cases() -> None:
    assert not is_hermitian([[0j, 1 + 0j], [0j, 0j]])  # asymmetric
    assert not is_hermitian([[0j, 1 + 0j], [1 + 0j, 0j], [0j, 0j]])  # ragged
    graph = _walk_graph()
    hamiltonian = [row[:] for row in build_hamiltonian(graph, phase_mode="random_phase", seed=1)]
    # break H[u][v] == conj(H[v][u]) on one off-diagonal pair
    hamiltonian[3][5] = hamiltonian[3][5] + 0.5
    assert not is_hermitian(hamiltonian)
    assert is_hermitian(build_hamiltonian(graph, phase_mode="random_phase", seed=1))


def test_hamiltonian_build_is_deterministic_and_hermitian() -> None:
    graph = _walk_graph()
    fixed_a = build_hamiltonian(graph, phase_mode="fixed_phase")
    fixed_b = build_hamiltonian(graph, phase_mode="fixed_phase")
    assert fixed_a == fixed_b  # fixed ladder ignores the seed entirely
    random_a = build_hamiltonian(graph, phase_mode="random_phase", seed=11)
    random_b = build_hamiltonian(graph, phase_mode="random_phase", seed=11)
    random_c = build_hamiltonian(graph, phase_mode="random_phase", seed=12)
    assert random_a == random_b
    assert random_a != random_c
    assert is_hermitian(random_a)
    with pytest.raises(ValueError):
        build_hamiltonian(TypedConceptGraph())


def test_unitary_evolution_preserves_probability_norm() -> None:
    graph = _walk_graph()
    for mode in ("no_phase", "fixed_phase", "random_phase"):
        for time in (0.0, 0.5, 2.5, 5.0):
            result = quantum_walk(graph, "concept:hammer", time=time, phase_mode=mode, seed=1)
            assert result.norm_error < 1e-7
            assert sum(result.probabilities) == pytest.approx(1.0, abs=1e-7)
            assert all(prob >= 0.0 for prob in result.probabilities)


def test_three_phase_modes_and_random_phase_reproducibility() -> None:
    graph = _walk_graph()
    no_phase = quantum_walk(graph, "concept:hammer", time=1.0, phase_mode="no_phase")
    fixed = quantum_walk(graph, "concept:hammer", time=1.0, phase_mode="fixed_phase")
    random_a = quantum_walk(graph, "concept:hammer", time=1.0, phase_mode="random_phase", seed=0)
    random_b = quantum_walk(graph, "concept:hammer", time=1.0, phase_mode="random_phase", seed=0)
    random_c = quantum_walk(graph, "concept:hammer", time=1.0, phase_mode="random_phase", seed=1)
    # same seed reproduces exactly; different seeds differ
    assert random_a.amplitudes == random_b.amplitudes
    assert random_a.amplitudes != random_c.amplitudes
    # phase assignment changes the dynamics
    assert no_phase.amplitudes != fixed.amplitudes
    assert no_phase.phase_mode == "no_phase"
    assert fixed.phase_mode == "fixed_phase"
    assert random_a.phase_mode == "random_phase"
    # enum members are accepted alongside raw strings
    enum_result = quantum_walk(graph, "concept:hammer", time=1.0, phase_mode=PhaseMode.NO_PHASE)
    assert enum_result.amplitudes == no_phase.amplitudes
    with pytest.raises(ValueError):
        quantum_walk(graph, "concept:hammer", phase_mode="bogus_phase")


def test_distance_helpers() -> None:
    assert l1_distance([0.5, 0.5], [0.5, 0.5]) == pytest.approx(0.0)
    assert l1_distance([1.0, 0.0], [0.0, 1.0]) == pytest.approx(2.0)
    assert jensen_shannon_distance([0.5, 0.5], [0.5, 0.5]) == pytest.approx(0.0)
    # disjoint supports give the maximal JS distance of 1 bit
    assert jensen_shannon_distance([1.0, 0.0], [0.0, 1.0]) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        l1_distance([0.5], [0.5, 0.5])
    with pytest.raises(ValueError):
        jensen_shannon_distance([0.5], [0.5, 0.5])


def test_compare_with_classical_matched_baseline() -> None:
    graph = _walk_graph()
    comparison = compare_with_classical(graph, "concept:hammer", steps=10, time=1.5, seed=0)
    assert comparison["node_ids"] == list(diffuse(graph, "concept:hammer", 1, seed=0).node_ids)
    assert 0.0 <= comparison["l1_distance"] <= 2.0
    assert 0.0 <= comparison["total_variation_distance"] <= 1.0
    assert comparison["total_variation_distance"] == pytest.approx(
        comparison["l1_distance"] / 2.0
    )
    assert 0.0 <= comparison["jensen_shannon_distance"] <= 1.0
    assert comparison["classical"]["entropy"] >= 0.0
    assert comparison["quantum"]["entropy"] >= 0.0
    assert comparison["quantum"]["norm_error"] < 1e-7
    assert 0.0 <= comparison["classical"]["coverage"] <= 1.0
    assert 0.0 <= comparison["quantum"]["coverage"] <= 1.0
    assert comparison["budget"] == {
        "classical_steps": 10,
        "quantum_time": 1.5,
        "restart_alpha": 0.15,
    }
    # identical distributions have zero distance
    same = [0.25, 0.25, 0.25, 0.25]
    assert l1_distance(same, same) == pytest.approx(0.0)
    assert jensen_shannon_distance(same, same) == pytest.approx(0.0)


def test_quantum_walk_on_polymorphic_analyst_graph() -> None:
    graph = _screwdriver_graph()
    assert len(graph.nodes()) > 20  # the real polymorphic graph is non-trivial
    result = quantum_walk(graph, "concept:screwdriver", time=2.0, phase_mode="random_phase", seed=3)
    assert result.norm_error < 1e-7
    assert sum(result.probabilities) == pytest.approx(1.0, abs=1e-7)
    classical = diffuse(graph, "concept:screwdriver", 10, seed=3)
    assert sum(classical.probabilities) == pytest.approx(1.0, abs=1e-9)


# ===========================================================================
# B2 — benchmark task families
# ===========================================================================


def test_all_six_task_families_present_with_multiple_tasks() -> None:
    families = {task.family for task in BENCHMARK_TASKS}
    assert families == set(TASK_FAMILIES)
    for family in TASK_FAMILIES:
        members = tasks_of_family(family)
        assert len(members) >= 2
        assert all(task.family == family for task in members)
    with pytest.raises(ValueError):
        tasks_of_family("not_a_family")


def test_task_splits_are_valid_enum_values() -> None:
    valid = {TaskSplit.DEV, TaskSplit.HELD_OUT, TaskSplit.ADVERSARIAL}
    for task in BENCHMARK_TASKS:
        assert task.split in valid
        assert task.split.value in {"dev", "held_out", "adversarial"}
    adversarial = select_tasks("adversarial")
    assert adversarial
    assert all(task.split is TaskSplit.ADVERSARIAL for task in adversarial)


def test_benchmark_task_validation_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        BenchmarkTask(task_id="bad", family="nope", split=TaskSplit.DEV, concept="x")
    with pytest.raises(ValueError):
        BenchmarkTask.from_dict(
            {"task_id": "bad", "family": "tool_repurposing", "split": "nonsense", "concept": "x"}
        )
    with pytest.raises(ValueError):
        BenchmarkTask(task_id="  ", family="tool_repurposing", split=TaskSplit.DEV, concept="x")
    with pytest.raises(ValueError):
        BenchmarkTask(
            task_id="bad", family="tool_repurposing", split=TaskSplit.DEV, concept="x",
            expected_min_mechanisms=0,
        )


def test_benchmark_task_is_immutable() -> None:
    task = BENCHMARK_TASKS[0]
    assert dataclasses.is_dataclass(task)
    with pytest.raises(dataclasses.FrozenInstanceError):
        task.concept = "something-else"  # type: ignore[misc]
    # nested mappings are frozen too: no level can be tampered with
    goal: Any = task.goal
    with pytest.raises(TypeError):
        operator.setitem(goal, "task", "tampered")
    constraints = task.goal.get("constraints")
    if constraints:
        assert isinstance(constraints, tuple)
    snapshot = task.goal_snapshot()
    snapshot["task"] = "mutated copy"
    assert task.goal.get("task") != "mutated copy"


def test_task_json_roundtrip() -> None:
    for task in BENCHMARK_TASKS:
        payload = json.loads(json.dumps(task.to_dict(), allow_nan=False))
        restored = BenchmarkTask.from_dict(payload)
        assert restored == task
    with pytest.raises(ValueError):
        BenchmarkTask.from_dict({"task_id": "x"})  # missing required keys


def test_suite_selection_and_validation() -> None:
    assert validate_suite("default") == "default"
    assert select_tasks("default") == BENCHMARK_TASKS
    assert select_tasks("all") == BENCHMARK_TASKS
    assert len(select_tasks("dev")) < len(BENCHMARK_TASKS)
    assert len(select_tasks("held_out")) < len(BENCHMARK_TASKS)
    assert len(select_tasks("adversarial")) < len(BENCHMARK_TASKS)
    assert SUITES == {"default", "all", "dev", "held_out", "adversarial"}
    with pytest.raises(ValueError):
        validate_suite("nonsense")
    with pytest.raises(ValueError):
        select_tasks("nonsense")


def test_unfamiliar_object_tasks_use_concepts_outside_baseline() -> None:
    members = tasks_of_family("unfamiliar_object")
    assert members
    for task in members:
        assert task.concept not in BASELINE_KNOWLEDGE


# ===========================================================================
# B3 — nine-dimensional metrics (never collapsed)
# ===========================================================================


def test_mean_and_std_dimensions_keep_nine_separate_keys() -> None:
    vectors = [_vector(novelty=0.2), _vector(novelty=0.4)]
    means = mean_dimensions(vectors)
    assert set(means) == set(EVALUATION_DIMENSIONS)
    assert means["novelty"] == pytest.approx(0.3)
    stds = std_dimensions(vectors)
    assert stds["novelty"] == pytest.approx(0.1)
    assert std_dimensions([_vector()])["novelty"] == pytest.approx(0.0)
    assert mean_dimensions([]) == {name: 0.0 for name in EVALUATION_DIMENSIONS}


def test_aggregate_evaluation_never_produces_a_single_score() -> None:
    reports = [
        _report("a", "feasible", "PASS", vector=_vector(novelty=0.9, cost=0.2)),
        _report("b", "hypothesis", "UNKNOWN", vector=_vector(novelty=0.1, cost=0.9)),
        _report("c", "rejected", "FAIL", vector=_vector(feasibility=0.0)),
    ]
    bundle = aggregate_evaluation(reports)
    assert set(bundle["dimension_means"]) == set(EVALUATION_DIMENSIONS)
    assert set(bundle["dimension_std"]) == set(EVALUATION_DIMENSIONS)
    _assert_no_forbidden_keys(bundle)


def test_pareto_front_respects_cost_minimization() -> None:
    high_quality_expensive = _vector(
        novelty=0.9, relevance=0.9, feasibility=0.9, cost=0.9
    )
    low_quality_cheap = _vector(
        novelty=0.1, relevance=0.1, feasibility=0.1, cost=0.1
    )
    dominated = _vector(
        novelty=0.8, relevance=0.8, feasibility=0.8, cost=0.95
    )
    front = pareto_front([high_quality_expensive, low_quality_cheap, dominated])
    # the expensive/high and cheap/low pair trade off (cost direction), the
    # third is dominated by the first on every dimension
    assert front == [0, 1]
    assert pareto_front([]) == []
    identical = pareto_front([_vector(), _vector()])
    assert identical == [0, 1]  # mutual non-dominance keeps both


def test_negative_results_and_status_summaries_are_preserved() -> None:
    reports = [
        _report("a", "feasible", "PASS"),
        _report(
            "b",
            "rejected",
            "FAIL",
            checks=[{"name": "c1", "verdict": "FAIL", "hard": True}],
        ),
        _report("c", "hypothesis", "UNKNOWN"),
    ]
    negative = negative_result_stats(reports)
    assert negative["rejected_count"] == 1
    assert negative["rejected_candidate_ids"] == ["b"]
    assert negative["unknown_verdict_count"] == 1
    assert negative["unknown_candidate_ids"] == ["c"]
    assert negative["failed_constraint_check_count"] == 1
    assert negative["preserved"] is True

    summary = status_summary(reports)
    assert summary["candidate_count"] == 3
    assert summary["status_counts"] == {
        "feasible": 1,
        "hypothesis": 1,
        "rejected": 1,
    }
    assert summary["feasible_rate"] == pytest.approx(1.0 / 3.0)


def test_calibration_summary_groups_by_status() -> None:
    reports = [
        _report("a", "feasible", "PASS", vector=_vector(calibration=0.8)),
        _report("b", "rejected", "FAIL", vector=_vector(calibration=0.2)),
    ]
    summary = aggregate_evaluation(reports)["calibration"]
    assert summary["candidate_count"] == 2
    assert summary["mean_calibration"] == pytest.approx(0.5)
    assert summary["mean_calibration_by_status"]["feasible"] == pytest.approx(0.8)
    assert summary["mean_calibration_by_status"]["rejected"] == pytest.approx(0.2)


def test_mechanism_diversity_ratio_counts_distinct_families() -> None:
    assert mechanism_diversity_ratio([]) == pytest.approx(0.0)
    goal = {"task": "repurpose the screwdriver"}
    states = AnalystAgent().analyze("screwdriver", {}, goal, seed=0)
    candidates = ExplorerAgent().explore_and_synthesize(states, goal, max_candidates=8, seed=0)
    ratio = mechanism_diversity_ratio(candidates)
    assert ratio > 0.0
    # deterministic and stable for the same candidate set
    assert ratio == mechanism_diversity_ratio(candidates)


def test_summarize_across_seeds_reports_mean_and_variance() -> None:
    seed_zero = aggregate_evaluation(
        [_report("a", "hypothesis", "UNKNOWN", vector=_vector(novelty=0.2))]
    )
    seed_one = aggregate_evaluation(
        [_report("a", "hypothesis", "UNKNOWN", vector=_vector(novelty=0.4))]
    )
    summary = summarize_across_seeds([seed_zero, seed_one])
    assert summary["seed_count"] == 2
    assert summary["dimension_means"]["novelty"] == pytest.approx(0.3)
    assert summary["dimension_std"]["novelty"] == pytest.approx(0.1)
    assert summary["feasible_rates"] == [0.0, 0.0]
    empty = summarize_across_seeds([])
    assert empty["seed_count"] == 0
    assert empty["dimension_means"] == {name: 0.0 for name in EVALUATION_DIMENSIONS}


# ===========================================================================
# B3 — ablation configurations
# ===========================================================================


def test_validate_ablation_mode_accepts_known_modes_only() -> None:
    for mode in BASE_ABLATIONS:
        assert validate_ablation_mode(mode) == mode
    for operator_name in known_operator_names():
        mode = f"{OPERATOR_ABLATION_PREFIX}{operator_name}"
        assert validate_ablation_mode(mode) == mode
    assert validate_ablation_mode("ablate_operator:substitute") == "ablate_operator:SUBSTITUTE"
    with pytest.raises(ValueError):
        validate_ablation_mode("bogus_mode")
    with pytest.raises(ValueError):
        validate_ablation_mode("ablate_operator:NOT_AN_OPERATOR")


def test_every_ablation_mode_runs_through_the_orchestrator() -> None:
    modes = [*BASE_ABLATIONS, "ablate_operator:SUBSTITUTE"]
    for mode in modes:
        pipeline = build_pipeline(mode)
        report = pipeline.run("screwdriver", {}, SCREWDRIVER_GOAL, seed=0)
        assert report.run_id
        assert report.validation_report.get("candidate_reports")
        assert report.final_state.value


def test_no_polymorphism_keeps_a_single_canonical_state() -> None:
    goal = {"task": "repurpose the screwdriver"}
    full_states = AnalystAgent().analyze("screwdriver", {}, goal, seed=0)
    assert len(full_states) > 1  # polymorphic baseline
    pipeline = build_pipeline(NO_POLYMORPHISM)
    states = pipeline.analyst.analyze("screwdriver", {}, goal, seed=0)
    assert len(states) == 1
    assert "canonical" in str(states[0].context.get("role", ""))


def test_no_operators_yields_only_direct_state_candidates() -> None:
    goal = {"task": "repurpose the screwdriver"}
    states = AnalystAgent().analyze("screwdriver", {}, goal, seed=0)
    ablated = build_pipeline(NO_OPERATORS).explorer.explore_and_synthesize(
        states, goal, max_candidates=8, seed=0
    )
    full = ExplorerAgent().explore_and_synthesize(states, goal, max_candidates=8, seed=0)
    assert ablated
    assert len(ablated) < len(full)
    for candidate in ablated:
        operators = {str(step.get("operator", "")) for step in candidate.transformation_trace}
        assert operators <= {"DIRECT_STATE"}


def test_ablate_operator_substitute_injects_seven_operators() -> None:
    # the injection is verified structurally: exactly seven operators remain
    # and SUBSTITUTE is the one removed (its derivative candidates would be
    # merged into the torsion diversity group anyway)
    pipeline = build_pipeline("ablate_operator:SUBSTITUTE")
    explorer = pipeline.explorer
    assert isinstance(explorer, ExplorerAgent)
    injected = {op.name.value for op in explorer._operators}
    assert "SUBSTITUTE" not in injected
    assert len(injected) == len(known_operator_names()) - 1
    assert injected == set(known_operator_names()) - {"SUBSTITUTE"}

    goal = {"task": "repurpose the screwdriver"}
    states = AnalystAgent().analyze("screwdriver", {}, goal, seed=0)
    candidates = explorer.explore_and_synthesize(states, goal, max_candidates=8, seed=0)
    assert candidates  # the ablated pipeline still explores and synthesizes


def test_no_goal_conditioning_masks_exploration_goal_guidance() -> None:
    goal = {"task": "apply axial pressure to seat the fastener"}
    states = AnalystAgent().analyze("screwdriver", {}, goal, seed=0)
    canonical = [
        state for state in states if "canonical" in str(state.context.get("role", ""))
    ]
    assert canonical
    single = canonical[:1]
    full = ExplorerAgent().explore_and_synthesize(single, goal, max_candidates=8, seed=0)
    unconditioned = build_pipeline(NO_GOAL_CONDITIONING).explorer.explore_and_synthesize(
        single, goal, max_candidates=8, seed=0
    )
    # with goal conditioning the matching affordance is ranked first; the
    # unconditioned explorer keeps the baseline knowledge order
    assert any(
        candidate.predicted_affordances
        and str(candidate.predicted_affordances[0].get("action", "")) == "apply_axial_pressure"
        for candidate in full
    )
    assert not any(
        candidate.predicted_affordances
        and str(candidate.predicted_affordances[0].get("action", "")) == "apply_axial_pressure"
        for candidate in unconditioned
    )


def test_no_grounding_control_is_distinguishable_and_marked() -> None:
    goal = {
        "task": "probe an unmarked connector",
        "constraints": [
            {
                "name": "unverified_connector_rating",
                "description": "the connector voltage rating is unverified",
                "hard": True,
            }
        ],
    }
    full = build_pipeline(FULL_PCE).run("screwdriver", {}, goal, seed=0)
    control = build_pipeline(NO_GROUNDING).run("screwdriver", {}, goal, seed=0)
    full_reports = full.validation_report["candidate_reports"]
    control_reports = control.validation_report["candidate_reports"]
    assert full_reports and control_reports
    # the formal pipeline never lets ungrounded checks pass
    assert "grounding" not in full.validation_report
    assert any(
        check["verdict"] == "UNKNOWN"
        for report in full_reports
        for check in report["constraint_checks"]
    )
    assert all(
        report["status"] != "feasible" for report in full_reports
    )
    # the control rewrites UNKNOWN to PASS (false confirmation), is marked,
    # and never claims independent grounding
    assert control.validation_report["grounding"]["enabled"] is False
    assert not any(
        check["verdict"] == "UNKNOWN"
        for report in control_reports
        for check in report["constraint_checks"]
    )
    assert any(report["status"] == "feasible" for report in control_reports)
    assert all(
        not check.get("grounded_by_independent_evidence", False)
        for report in control_reports
        for check in report["constraint_checks"]
        if check.get("false_confirmation")
    )


# ===========================================================================
# B3 — run_benchmark_suite cross-branch contract
# ===========================================================================


def _external_task(task_id: str = "ext-001") -> dict[str, Any]:
    return {
        "task_id": task_id,
        "family": "tool_repurposing",
        "split": "dev",
        "concept": "screwdriver",
        "context": {"setting": "external_injection"},
        "goal": {"task": "repurpose the screwdriver as a panel spacer"},
        "expected_min_mechanisms": 2,
    }


def test_run_benchmark_suite_has_the_exact_keyword_only_signature() -> None:
    signature = inspect.signature(run_benchmark_suite)
    parameters = signature.parameters
    assert list(parameters) == ["suite", "ablations", "seeds", "tasks"]
    for name, parameter in parameters.items():
        assert parameter.kind is inspect.Parameter.KEYWORD_ONLY, name
    assert parameters["suite"].default == "default"
    assert parameters["ablations"].default is None
    assert parameters["seeds"].default == (0,)
    assert parameters["tasks"].default is None


def test_run_benchmark_suite_top_level_keys_and_json_serializable() -> None:
    result = run_benchmark_suite(
        tasks=[_external_task()], ablations=[FULL_PCE], seeds=(0,)
    )
    for key in ("suite", "seeds", "ablations", "results", "summary", "negative_results"):
        assert key in result
    assert result["suite"] == "default"
    assert result["seeds"] == [0]
    assert result["ablations"] == [FULL_PCE]
    assert len(result["results"]) == 1
    entry = result["results"][0]
    assert entry["task_id"] == "ext-001"
    assert len(entry["evaluation_vectors"]) == entry["candidate_count"]
    for vector in entry["evaluation_vectors"]:
        assert set(vector) == set(EVALUATION_DIMENSIONS)
    # strict JSON round-trip (no NaN/Infinity allowed)
    restored = json.loads(json.dumps(result, allow_nan=False))
    assert restored == result


def test_run_benchmark_suite_never_reports_a_single_total() -> None:
    result = run_benchmark_suite(
        suite="dev", ablations=[FULL_PCE], seeds=(0,)
    )
    _assert_no_forbidden_keys(result)
    summary = result["summary"][FULL_PCE]
    assert set(summary["dimension_means"]) == set(EVALUATION_DIMENSIONS)
    assert set(summary["cross_seed"]["dimension_means"]) == set(EVALUATION_DIMENSIONS)
    assert "pareto_front_sizes" in summary
    assert "feasible_rate" in summary
    assert "mechanism_diversity_ratio" in summary


def test_run_benchmark_suite_filters_by_suite() -> None:
    result = run_benchmark_suite(suite="adversarial", ablations=[FULL_PCE], seeds=(0,))
    expected = select_tasks("adversarial")
    assert result["suite"] == "adversarial"
    assert result["task_count"] == len(expected)
    assert {entry["task_id"] for entry in result["results"]} == {
        task.task_id for task in expected
    }
    assert all(entry["split"] == "adversarial" for entry in result["results"])
    with pytest.raises(ValueError):
        run_benchmark_suite(suite="bogus", tasks=[_external_task()])
    with pytest.raises(ValueError):
        run_benchmark_suite(ablations=["not_a_mode"])


def test_run_benchmark_suite_injects_external_tasks() -> None:
    result = run_benchmark_suite(
        tasks=[_external_task("ext-a"), _external_task("ext-b")],
        ablations=[FULL_PCE],
        seeds=(0,),
    )
    assert result["task_count"] == 2
    assert {entry["task_id"] for entry in result["results"]} == {"ext-a", "ext-b"}
    with pytest.raises(ValueError):
        run_benchmark_suite(
            tasks=[{"task_id": "bad", "family": "nope", "split": "dev", "concept": "x"}]
        )


def test_run_benchmark_suite_preserves_negative_results() -> None:
    result = run_benchmark_suite(suite="adversarial", ablations=[FULL_PCE], seeds=(0,))
    negative = result["negative_results"]
    assert negative["rejected_count"] == len(negative["rejected"])
    assert negative["rejected_count"] >= 1  # cf-002: independent refutation rejects
    assert negative["unknown_count"] >= 1
    rejected_task_ids = {entry["task_id"] for entry in negative["rejected"]}
    assert "cf-002" in rejected_task_ids
    for entry in negative["rejected"]:
        assert entry["reasons"]
    _assert_no_forbidden_keys(negative)


def test_run_benchmark_suite_multi_seed_cross_summary() -> None:
    result = run_benchmark_suite(
        tasks=[_external_task()], ablations=[FULL_PCE], seeds=(0, 1, 2)
    )
    assert result["seeds"] == [0, 1, 2]
    cross = result["summary"][FULL_PCE]["cross_seed"]
    assert cross["seed_count"] == 3
    assert len(cross["feasible_rates"]) == 3
    with pytest.raises(ValueError):
        run_benchmark_suite(seeds=[])
