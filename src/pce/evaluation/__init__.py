"""Evaluation package: benchmark tasks, nine-dimensional metrics, ablations, harness.

The public cross-branch hook is :func:`run_benchmark_suite` (see
:mod:`pce.evaluation.harness`); the other modules back it with the offline
task families, the non-collapsed nine-dimensional metric aggregation and
the constructor-injection ablation configurations.
"""

from pce.evaluation.ablations import (
    BASE_ABLATIONS,
    FULL_PCE,
    NO_GOAL_CONDITIONING,
    NO_GROUNDING,
    NO_OPERATORS,
    NO_POLYMORPHISM,
    OPERATOR_ABLATION_PREFIX,
    AblatedPipeline,
    build_pipeline,
    known_operator_names,
    validate_ablation_mode,
)
from pce.evaluation.harness import run_benchmark_suite
from pce.evaluation.metrics import (
    FORBIDDEN_AGGREGATE_KEYS,
    aggregate_evaluation,
    calibration_summary,
    mean_dimensions,
    mechanism_diversity_ratio,
    negative_result_stats,
    pareto_front,
    status_summary,
    std_dimensions,
    summarize_across_seeds,
)
from pce.evaluation.tasks import (
    BENCHMARK_TASKS,
    DEFAULT_SUITE,
    SUITES,
    TASK_FAMILIES,
    BenchmarkTask,
    TaskSplit,
    select_tasks,
    tasks_of_family,
    validate_suite,
)

__all__ = [
    "BASE_ABLATIONS",
    "BENCHMARK_TASKS",
    "DEFAULT_SUITE",
    "FORBIDDEN_AGGREGATE_KEYS",
    "FULL_PCE",
    "NO_GOAL_CONDITIONING",
    "NO_GROUNDING",
    "NO_OPERATORS",
    "NO_POLYMORPHISM",
    "OPERATOR_ABLATION_PREFIX",
    "SUITES",
    "TASK_FAMILIES",
    "AblatedPipeline",
    "BenchmarkTask",
    "TaskSplit",
    "aggregate_evaluation",
    "build_pipeline",
    "calibration_summary",
    "known_operator_names",
    "mean_dimensions",
    "mechanism_diversity_ratio",
    "negative_result_stats",
    "pareto_front",
    "run_benchmark_suite",
    "select_tasks",
    "status_summary",
    "std_dimensions",
    "summarize_across_seeds",
    "tasks_of_family",
    "validate_ablation_mode",
    "validate_suite",
]
