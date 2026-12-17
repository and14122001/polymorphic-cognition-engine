"""Nine-dimensional, non-collapsed evaluation aggregation (A-08; benchmark §4).

Every aggregation in this module keeps the nine
:data:`~pce.schemas.records.EVALUATION_DIMENSIONS` separate and never
produces a single scalar ``score`` or ``total`` (math-model §6: "Do not
collapse everything into one opaque score"). ``cost`` is a minimization
dimension; :class:`~pce.schemas.records.EvaluationVector` already encodes
that direction in :meth:`~pce.schemas.records.EvaluationVector.dominates`,
which the Pareto analysis here reuses unchanged.

Negative results (``rejected`` candidates and ``UNKNOWN`` verdicts) are
first-class statistics: they are counted, listed and preserved, never
dropped from the aggregation (benchmark-plan §6: "include failed runs and
negative results").
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from pce.cognition.roles import candidate_mechanism_families
from pce.core import Candidate
from pce.schemas.records import EVALUATION_DIMENSIONS, EvaluationVector

__all__ = [
    "FORBIDDEN_AGGREGATE_KEYS",
    "aggregate_evaluation",
    "calibration_summary",
    "mean_dimensions",
    "mechanism_diversity_ratio",
    "negative_result_stats",
    "pareto_front",
    "status_summary",
    "std_dimensions",
    "summarize_across_seeds",
]

#: Keys that must never appear in any aggregated result (no scalar collapse).
FORBIDDEN_AGGREGATE_KEYS: frozenset[str] = frozenset(
    {"score", "total", "overall_score", "total_score", "composite_score"}
)

_STATUSES = ("feasible", "hypothesis", "rejected")


def _as_vector(value: EvaluationVector | Mapping[str, float]) -> EvaluationVector:
    if isinstance(value, EvaluationVector):
        return value
    return EvaluationVector.from_dict(value)


def _vectors_from_reports(reports: Sequence[Mapping[str, Any]]) -> list[EvaluationVector]:
    """Extract the nine-dimensional vectors of candidate reports, in order."""
    vectors: list[EvaluationVector] = []
    for report in reports:
        raw = report.get("evaluation_vector")
        if isinstance(raw, Mapping) and raw:
            vectors.append(EvaluationVector.from_dict(raw))
    return vectors


def mean_dimensions(
    vectors: Sequence[EvaluationVector | Mapping[str, float]],
) -> dict[str, float]:
    """Per-dimension arithmetic mean; the nine dimensions stay separate.

    An empty input yields all-zero means (with the candidate count carried
    alongside by the caller) — never a collapsed single number.
    """
    normalized = [_as_vector(value) for value in vectors]
    if not normalized:
        return {name: 0.0 for name in EVALUATION_DIMENSIONS}
    count = len(normalized)
    return {
        name: round(sum(getattr(vector, name) for vector in normalized) / count, 6)
        for name in EVALUATION_DIMENSIONS
    }


def std_dimensions(
    vectors: Sequence[EvaluationVector | Mapping[str, float]],
) -> dict[str, float]:
    """Per-dimension population standard deviation across the given vectors."""
    normalized = [_as_vector(value) for value in vectors]
    if not normalized:
        return {name: 0.0 for name in EVALUATION_DIMENSIONS}
    means = mean_dimensions(normalized)
    count = len(normalized)
    result: dict[str, float] = {}
    for name in EVALUATION_DIMENSIONS:
        variance = sum((getattr(vector, name) - means[name]) ** 2 for vector in normalized)
        result[name] = round(math.sqrt(variance / count), 6)
    return result


def pareto_front(
    vectors: Sequence[EvaluationVector | Mapping[str, float]],
) -> list[int]:
    """Indices of the Pareto non-dominated vectors (cost minimized).

    A vector belongs to the front when no other vector dominates it under
    :meth:`EvaluationVector.dominates` (``cost`` lower-is-better, the other
    eight dimensions higher-is-better). Mutually non-dominating ties all
    stay on the front.
    """
    normalized = [_as_vector(value) for value in vectors]
    front: list[int] = []
    for i, vector in enumerate(normalized):
        dominated = any(
            other.dominates(vector)
            for j, other in enumerate(normalized)
            if j != i
        )
        if not dominated:
            front.append(i)
    return front


def mechanism_diversity_ratio(candidates: Sequence[Candidate]) -> float:
    """Distinct mechanism families divided by candidate count.

    Diversity is measured by mechanism difference, not paraphrase count
    (roles module convention). ``0.0`` for an empty candidate set.
    """
    if not candidates:
        return 0.0
    families: set[str] = set()
    for candidate in candidates:
        families.update(candidate_mechanism_families(candidate))
    return len(families) / len(candidates)


def status_summary(reports: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Counts by candidate status plus the feasible rate."""
    counts = {status: 0 for status in _STATUSES}
    verdicts: dict[str, int] = {}
    for report in reports:
        status = str(report.get("status", ""))
        if status in counts:
            counts[status] += 1
        verdict = str(report.get("verdict", ""))
        if verdict:
            verdicts[verdict] = verdicts.get(verdict, 0) + 1
    total = len(reports)
    return {
        "candidate_count": total,
        "status_counts": dict(counts),
        "verdict_counts": verdicts,
        "feasible_rate": round(counts["feasible"] / total, 6) if total else 0.0,
    }


def calibration_summary(reports: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Calibration dimension summarized per candidate status (never pooled
    into a single quality number)."""
    per_status: dict[str, list[float]] = {status: [] for status in _STATUSES}
    other: list[float] = []
    for report in reports:
        raw = report.get("evaluation_vector")
        if not isinstance(raw, Mapping) or "calibration" not in raw:
            continue
        value = float(raw["calibration"])
        status = str(report.get("status", ""))
        if status in per_status:
            per_status[status].append(value)
        else:
            other.append(value)
    all_values = [value for values in per_status.values() for value in values] + other
    return {
        "candidate_count": len(all_values),
        "mean_calibration": round(sum(all_values) / len(all_values), 6) if all_values else 0.0,
        "mean_calibration_by_status": {
            status: round(sum(values) / len(values), 6) if values else 0.0
            for status, values in per_status.items()
        },
        "status_counts": {status: len(values) for status, values in per_status.items()},
    }


def negative_result_stats(reports: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Preserved statistics of rejected and UNKNOWN outcomes."""
    rejected = [
        str(report.get("candidate_id", ""))
        for report in reports
        if report.get("status") == "rejected"
    ]
    unknown = [
        str(report.get("candidate_id", ""))
        for report in reports
        if report.get("verdict") == "UNKNOWN"
    ]
    failed_checks = sum(
        1
        for report in reports
        for check in report.get("constraint_checks", [])
        if isinstance(check, Mapping) and check.get("verdict") == "FAIL"
    )
    return {
        "rejected_count": len(rejected),
        "rejected_candidate_ids": rejected,
        "unknown_verdict_count": len(unknown),
        "unknown_candidate_ids": unknown,
        "failed_constraint_check_count": failed_checks,
        "preserved": True,
    }


def aggregate_evaluation(
    reports: Sequence[Mapping[str, Any]],
    *,
    candidates: Sequence[Candidate] | None = None,
) -> dict[str, Any]:
    """Full nine-dimensional aggregate of one run's candidate reports.

    Returns dimension means and standard deviations (nine separate keys
    each), the Pareto front, status/feasible rates, calibration and
    negative-result summaries. ``mechanism_diversity_ratio`` is ``None``
    when no candidate objects were supplied. No scalar total exists here.
    """
    vectors = _vectors_from_reports(reports)
    front = pareto_front(vectors)
    return {
        "candidate_count": len(reports),
        "dimension_means": mean_dimensions(vectors),
        "dimension_std": std_dimensions(vectors),
        "pareto_front_indices": front,
        "pareto_front_size": len(front),
        "status": status_summary(reports),
        "mechanism_diversity_ratio": (
            mechanism_diversity_ratio(candidates) if candidates is not None else None
        ),
        "calibration": calibration_summary(reports),
        "negative_results": negative_result_stats(reports),
    }


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def summarize_across_seeds(
    per_seed: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Cross-seed mean and variance summary of per-seed aggregates.

    Each element is an :func:`aggregate_evaluation` bundle for one seed.
    The result reports the mean and standard deviation across seeds of the
    per-dimension means, plus Pareto-front sizes and feasible rates per
    seed — still without any single collapsed score.
    """
    if not per_seed:
        return {
            "seed_count": 0,
            "dimension_means": {name: 0.0 for name in EVALUATION_DIMENSIONS},
            "dimension_std": {name: 0.0 for name in EVALUATION_DIMENSIONS},
            "pareto_front_sizes": [],
            "mean_pareto_front_size": 0.0,
            "feasible_rates": [],
            "mean_feasible_rate": 0.0,
        }
    per_seed_means = [dict(bundle["dimension_means"]) for bundle in per_seed]
    dimension_means = {
        name: round(_mean([means[name] for means in per_seed_means]), 6)
        for name in EVALUATION_DIMENSIONS
    }
    dimension_std = {
        name: round(
            math.sqrt(
                sum((means[name] - dimension_means[name]) ** 2 for means in per_seed_means)
                / len(per_seed_means)
            ),
            6,
        )
        for name in EVALUATION_DIMENSIONS
    }
    pareto_sizes = [int(bundle["pareto_front_size"]) for bundle in per_seed]
    feasible_rates = [
        float(bundle["status"]["feasible_rate"]) for bundle in per_seed
    ]
    return {
        "seed_count": len(per_seed),
        "dimension_means": dimension_means,
        "dimension_std": dimension_std,
        "pareto_front_sizes": pareto_sizes,
        "mean_pareto_front_size": round(_mean([float(size) for size in pareto_sizes]), 6),
        "feasible_rates": feasible_rates,
        "mean_feasible_rate": round(_mean(feasible_rates), 6),
    }
