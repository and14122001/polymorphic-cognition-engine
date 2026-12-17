"""Public benchmark harness: the cross-branch hook contract.

:func:`run_benchmark_suite` is the stable entry point other branches (for
example the ``pce benchmark`` CLI branch) call dynamically. Its
keyword-only signature and its top-level result keys (``suite``,
``seeds``, ``ablations``, ``results``, ``summary``, ``negative_results``)
are the contract; everything returned is plain JSON-serializable Python
data and deterministic for a fixed (suite, ablations, seeds, tasks)
configuration.

Evaluation stays nine-dimensional: ``summary`` reports per-ablation
dimension means, Pareto-front sizes, feasible rates and mechanism
diversity — it never contains a single collapsed score or total. Negative
results (rejected candidates and UNKNOWN verdicts) are aggregated and
preserved under ``negative_results``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from pce.core import Candidate
from pce.evaluation.ablations import (
    BASE_ABLATIONS,
    build_pipeline,
    validate_ablation_mode,
)
from pce.evaluation.metrics import (
    aggregate_evaluation,
    mean_dimensions,
    mechanism_diversity_ratio,
    std_dimensions,
    summarize_across_seeds,
)
from pce.evaluation.tasks import (
    BenchmarkTask,
    select_tasks,
    validate_suite,
)
from pce.orchestration.orchestrator import RunReport

__all__ = ["run_benchmark_suite"]


def run_benchmark_suite(
    *,
    suite: str = "default",
    ablations: Sequence[str] | None = None,
    seeds: Sequence[int] = (0,),
    tasks: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run the benchmark suite and return the JSON-serializable result dict.

    Parameters
    ----------
    suite:
        ``"default"`` (same task set as ``"all"``), ``"all"``, ``"dev"``,
        ``"held_out"`` or ``"adversarial"``. Unknown names raise
        ``ValueError``.
    ablations:
        Ablation mode names (see :mod:`pce.evaluation.ablations`);
        ``None`` selects :data:`BASE_ABLATIONS`. ``"ablate_operator:<NAME>"``
        removes exactly one named operator.
    seeds:
        Fixed random seeds; every (task, ablation, seed) combination runs
        once, deterministically.
    tasks:
        Optional external task dicts (``BenchmarkTask.from_dict`` contract).
        When given, exactly this task batch is evaluated instead of the
        built-in suite selection (the ``suite`` value is still validated
        and reported).

    Returns
    -------
    dict with top-level keys ``suite``, ``seeds``, ``ablations``,
    ``task_count``, ``results`` (per task x ablation x seed detail with the
    nine evaluation vectors kept separate), ``summary`` (per-ablation
    nine-dimension means, Pareto-front sizes, feasible rate, mechanism
    diversity and a cross-seed summary — no single total score) and
    ``negative_results`` (aggregated rejected and UNKNOWN cases).
    """
    suite_name = validate_suite(suite)
    selected: tuple[BenchmarkTask, ...]
    if tasks is not None:
        selected = tuple(BenchmarkTask.from_dict(item) for item in tasks)
    else:
        selected = select_tasks(suite_name)

    mode_list = [
        validate_ablation_mode(str(mode))
        for mode in (ablations if ablations is not None else BASE_ABLATIONS)
    ]
    seed_list = [int(seed) for seed in seeds]
    if not seed_list:
        raise ValueError("seeds must not be empty")

    results: list[dict[str, Any]] = []
    negative_results: dict[str, Any] = {"rejected": [], "unknown": []}
    buckets: dict[str, dict[str, Any]] = {}

    for task in selected:
        for mode in mode_list:
            pipeline = build_pipeline(mode)
            for seed in seed_list:
                report, iteration_reports = pipeline.run_with_history(
                    task.concept,
                    task.context_snapshot(),
                    task.goal_snapshot(),
                    seed=seed,
                )
                entry = _evaluate_run(
                    task, mode, seed, report, iteration_reports, negative_results
                )
                results.append(entry)
                _accumulate(buckets, mode, seed, entry, report)

    summary = {mode: _summarize_mode(mode, buckets[mode]) for mode in mode_list}
    negative_results["rejected_count"] = len(negative_results["rejected"])
    negative_results["unknown_count"] = len(negative_results["unknown"])
    return {
        "suite": suite_name,
        "seeds": seed_list,
        "ablations": mode_list,
        "task_count": len(selected),
        "results": results,
        "summary": summary,
        "negative_results": negative_results,
    }


# ---------------------------------------------------------------------------
# Per-run extraction
# ---------------------------------------------------------------------------


def _candidate_brief(report: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "candidate_id": str(report.get("candidate_id", "")),
        "verdict": str(report.get("verdict", "")),
        "status": str(report.get("status", "")),
        "constraint_checks": [
            {
                "name": str(check.get("name", "")),
                "verdict": str(check.get("verdict", "")),
                "hard": bool(check.get("hard", False)),
            }
            for check in report.get("constraint_checks", [])
            if isinstance(check, Mapping)
        ],
    }


def _evaluate_run(
    task: BenchmarkTask,
    mode: str,
    seed: int,
    report: RunReport,
    iteration_reports: Sequence[Mapping[str, Any]],
    negative_results: dict[str, Any],
) -> dict[str, Any]:
    """Flatten one Orchestrator RunReport into a JSON-safe result entry.

    The nine-dimensional summary fields come from the *final* validation
    report (the run's outcome); negative results are collected from every
    RCFE iteration so failed iterations stay visible (benchmark-plan §6).
    """
    validation = report.validation_report
    candidate_reports = [
        entry for entry in validation.get("candidate_reports", []) if isinstance(entry, Mapping)
    ]
    evaluation_vectors = [
        dict(entry["evaluation_vector"])
        for entry in candidate_reports
        if isinstance(entry.get("evaluation_vector"), Mapping) and entry.get("evaluation_vector")
    ]
    status_counts = {"feasible": 0, "hypothesis": 0, "rejected": 0}
    for entry in candidate_reports:
        status = str(entry.get("status", ""))
        if status in status_counts:
            status_counts[status] += 1

    for iteration_id, iteration_report in enumerate(iteration_reports):
        for entry in iteration_report.get("candidate_reports", []):
            if not isinstance(entry, Mapping):
                continue
            candidate_id = str(entry.get("candidate_id", ""))
            if entry.get("status") == "rejected":
                negative_results["rejected"].append(
                    {
                        "task_id": task.task_id,
                        "ablation": mode,
                        "seed": seed,
                        "iteration": iteration_id,
                        "candidate_id": candidate_id,
                        "reasons": [
                            f"{check.get('name', '?')}: {check.get('reason', '')}"
                            for check in entry.get("constraint_checks", [])
                            if isinstance(check, Mapping) and check.get("verdict") == "FAIL"
                        ],
                    }
                )
            elif entry.get("verdict") == "UNKNOWN":
                negative_results["unknown"].append(
                    {
                        "task_id": task.task_id,
                        "ablation": mode,
                        "seed": seed,
                        "iteration": iteration_id,
                        "candidate_id": candidate_id,
                        "reason": "no independent evidence grounds every declared constraint",
                    }
                )

    return {
        "task_id": task.task_id,
        "family": task.family,
        "split": task.split.value,
        "ablation": mode,
        "seed": seed,
        "run_id": report.run_id,
        "final_state": report.final_state.value,
        "stop_reason": report.stop_reason,
        "iterations": report.iterations,
        "validated_iterations": len(iteration_reports),
        "overall_verdict": str(validation.get("overall_verdict", "")),
        "requires_revision": bool(validation.get("requires_revision", False)),
        "candidate_count": len(candidate_reports),
        "status_counts": status_counts,
        "evaluation_vectors": evaluation_vectors,
        "candidates": [_candidate_brief(entry) for entry in candidate_reports],
        # present only for the no_grounding experimental control, so JSON
        # consumers can never mistake control output for formal semantics
        "grounding": validation.get("grounding"),
    }


# ---------------------------------------------------------------------------
# Per-ablation accumulation and summary
# ---------------------------------------------------------------------------


def _accumulate(
    buckets: dict[str, dict[str, Any]],
    mode: str,
    seed: int,
    entry: Mapping[str, Any],
    report: RunReport,
) -> None:
    bucket = buckets.setdefault(
        mode,
        {
            "vectors": [],
            "candidates": [],
            "reports": [],
            "pareto_front_sizes": [],
            "per_seed": {},
        },
    )
    candidates: list[Candidate] = list(report.candidates)
    reports = [
        item
        for item in report.validation_report.get("candidate_reports", [])
        if isinstance(item, Mapping)
    ]
    bucket["vectors"].extend(entry["evaluation_vectors"])
    bucket["candidates"].extend(candidates)
    bucket["reports"].extend(reports)
    bundle = aggregate_evaluation(reports, candidates=candidates)
    bucket["pareto_front_sizes"].append(int(bundle["pareto_front_size"]))
    per_seed = bucket["per_seed"].setdefault(
        seed, {"candidates": [], "reports": []}
    )
    per_seed["candidates"].extend(candidates)
    per_seed["reports"].extend(reports)


def _summarize_mode(mode: str, bucket: Mapping[str, Any]) -> dict[str, Any]:
    vectors = list(bucket["vectors"])
    candidates = list(bucket["candidates"])
    reports = [dict(report) for report in bucket["reports"]]
    feasible = sum(1 for report in reports if report.get("status") == "feasible")
    pareto_sizes = [int(size) for size in bucket["pareto_front_sizes"]]
    # Cross-seed summary: pool each seed's task results into one aggregate
    # bundle per seed, then summarize the means/variance across seeds.
    per_seed_bundles = [
        aggregate_evaluation(
            [dict(report) for report in seed_bucket["reports"]],
            candidates=list(seed_bucket["candidates"]),
        )
        for seed_bucket in bucket["per_seed"].values()
    ]
    return {
        "mode": mode,
        "run_count": len(pareto_sizes),
        "candidate_count": len(vectors),
        "dimension_means": mean_dimensions(vectors),
        "dimension_std": std_dimensions(vectors),
        "pareto_front_sizes": pareto_sizes,
        "mean_pareto_front_size": (
            sum(pareto_sizes) / len(pareto_sizes) if pareto_sizes else 0.0
        ),
        "feasible_rate": feasible / len(reports) if reports else 0.0,
        "mechanism_diversity_ratio": mechanism_diversity_ratio(candidates),
        "cross_seed": summarize_across_seeds(per_seed_bundles),
    }
