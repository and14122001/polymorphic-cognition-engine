"""Immutable RCFE record contracts (B1).

Versioned, frozen data contracts for the Recursive Cognitive Feedback Engine:
predictions, append-only observations, validation results and error
attribution, plus the nine-dimensional :class:`EvaluationVector` and
canonical serialization helpers.

Design rules (docs/architecture/overview.md §6.5-§6.6):

- Records are immutable; corrections create new records linked to parents.
- Every record distinguishes its epistemic status explicitly. Measured,
  externally sourced, simulated and model-generated evidence stay
  distinguishable end-to-end.
- Evaluation never collapses into a single scalar score; the evaluation
  vector keeps all nine benchmark dimensions separate (Pareto analysis).

Only the Python standard library is used.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Any

__all__ = [
    "ConstraintCheck",
    "EpistemicStatus",
    "ErrorAttribution",
    "ErrorCategory",
    "EvaluationVector",
    "Observation",
    "Prediction",
    "ValidationResult",
    "ValidationVerdict",
    "aggregate_verdict",
    "canonical_json",
    "deep_freeze",
    "sha256_digest",
]


class EpistemicStatus(str, Enum):
    """How a claim or record came to be known.

    ``MEASURED`` and ``EXTERNAL_SOURCE`` are the only statuses that may
    ground a physical or empirical constraint check to ``PASS``; simulated
    output remains simulation, and model-generated or unverified claims can
    never self-confirm (anti-self-confirmation rule).
    """

    MEASURED = "measured"
    EXTERNAL_SOURCE = "external_source"
    SIMULATED = "simulated"
    MODEL_GENERATED = "model_generated"
    UNVERIFIED = "unverified"


#: Statuses whose evidence counts as independent grounding for PASS verdicts.
INDEPENDENT_STATUSES: frozenset[EpistemicStatus] = frozenset(
    {EpistemicStatus.MEASURED, EpistemicStatus.EXTERNAL_SOURCE}
)

#: Statuses that must never produce a PASS verdict on their own.
NON_GROUNDING_STATUSES: frozenset[EpistemicStatus] = frozenset(
    {
        EpistemicStatus.SIMULATED,
        EpistemicStatus.MODEL_GENERATED,
        EpistemicStatus.UNVERIFIED,
    }
)


class ValidationVerdict(str, Enum):
    """Verdict semantics (docs/agents/agent-specifications.md A-06).

    ``UNKNOWN`` is not ``PASS``: missing evidence is not confirmation.
    """

    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


class ErrorCategory(str, Enum):
    """Error attribution taxonomy (docs/architecture/overview.md §6.6).

    Multiple causes and ``UNKNOWN`` are valid outcomes for one failure.
    """

    EVIDENCE_QUALITY = "evidence_quality"
    DECOMPOSITION_GAP = "decomposition_gap"
    SCHEMA_INSUFFICIENCY = "schema_insufficiency"
    OPERATOR_PRECONDITION = "operator_precondition"
    EXPLORATION_COVERAGE = "exploration_coverage"
    SYNTHESIS_CONFLICT = "synthesis_conflict"
    PREDICTION_CALIBRATION = "prediction_calibration"
    VALIDATOR_ASSUMPTION = "validator_assumption"
    GOAL_AMBIGUITY = "goal_ambiguity"
    EXECUTION_FAILURE = "execution_failure"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Prediction:
    """Immutable prediction record (append-only).

    A correction never overwrites this record; it creates a new record that
    links back via ``parent_prediction_id``.
    """

    prediction_id: str
    candidate_id: str
    claim: str
    expected_outcome: str
    epistemic_status: EpistemicStatus = EpistemicStatus.MODEL_GENERATED
    uncertainty: float = 0.0
    criteria_version: str = "1.0.0"
    model_id: str = ""
    model_version: str = "0.0.0"
    input_snapshot_hash: str = ""
    parent_prediction_id: str | None = None
    created_at: str | None = None


@dataclass(frozen=True)
class Observation:
    """Append-only independent observation record.

    ``source_type`` identifies whether the evidence is measured, externally
    sourced, simulated or model-generated. A model's own generated text
    cannot be recycled as an independent observation.
    """

    observation_id: str
    prediction_id: str
    source_type: EpistemicStatus
    claim: str
    supports: bool
    provenance: str = ""
    quality: float = 0.0
    recorded_at: str | None = None


@dataclass(frozen=True)
class ConstraintCheck:
    """One constraint evaluated to PASS / FAIL / UNKNOWN."""

    name: str
    verdict: ValidationVerdict
    reason: str = ""
    evidence_refs: tuple[str, ...] = ()
    grounded_by_independent_evidence: bool = False


def aggregate_verdict(checks: Sequence[ValidationVerdict]) -> ValidationVerdict:
    """Combine per-check verdicts: any FAIL wins, then UNKNOWN, else PASS.

    An empty check list yields ``UNKNOWN`` (no evidence is not confirmation).
    """
    verdicts = list(checks)
    if not verdicts:
        return ValidationVerdict.UNKNOWN
    if any(v is ValidationVerdict.FAIL for v in verdicts):
        return ValidationVerdict.FAIL
    if any(v is ValidationVerdict.UNKNOWN for v in verdicts):
        return ValidationVerdict.UNKNOWN
    return ValidationVerdict.PASS


@dataclass(frozen=True)
class ValidationResult:
    """Immutable validation result linked to its prediction."""

    validation_id: str
    prediction_id: str
    verdict: ValidationVerdict
    checks: tuple[ConstraintCheck, ...] = ()
    rationale: str = ""
    validated_at: str | None = None


@dataclass(frozen=True)
class ErrorAttribution:
    """Multi-cause error attribution for a failed or unknown validation.

    ``categories`` may hold several causes and may include
    ``ErrorCategory.UNKNOWN``. ``suggested_state_patch`` describes a scoped
    L1 correction; it never mutates shared schema or operator rules (those
    require an L2 revision with promotion gates). The patch is stored as a
    read-only :class:`~types.MappingProxyType` snapshot: external code
    cannot mutate the record's nested state after construction.
    """

    attribution_id: str
    validation_id: str
    categories: tuple[ErrorCategory, ...]
    reason: str = ""
    confidence: float = 0.0
    evidence_refs: tuple[str, ...] = ()
    unresolved_alternatives: tuple[str, ...] = ()
    suggested_scope: str = "L1"
    suggested_state_patch: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # deep-freeze: nested mutable values are snapshotted too, so no level
        # of the patch can be tampered with after construction
        object.__setattr__(self, "suggested_state_patch", deep_freeze(self.suggested_state_patch))


#: The nine separate evaluation dimensions from docs/experiments/benchmark-plan.md §4.
#: They are never collapsed into a single scalar total score.
EVALUATION_DIMENSIONS: tuple[str, ...] = (
    "novelty",
    "relevance",
    "affordance_correctness",
    "feasibility",
    "constraint_coverage",
    "diversity",
    "provenance",
    "calibration",
    "cost",
)

#: Dimensions where a larger value is better.
_MAXIMIZE_DIMENSIONS: frozenset[str] = frozenset(
    {
        "novelty",
        "relevance",
        "affordance_correctness",
        "feasibility",
        "constraint_coverage",
        "diversity",
        "provenance",
        "calibration",
    }
)

#: Dimensions where a smaller value is better (latency / tokens / cost).
_MINIMIZE_DIMENSIONS: frozenset[str] = frozenset({"cost"})


@dataclass(frozen=True)
class EvaluationVector:
    """Nine-dimensional evaluation vector (A-08 Evaluator / Ranker).

    Hard constraints are not traded away for novelty: this vector is used
    for Pareto analysis, never for a single opaque creativity score.
    ``cost`` is a minimization dimension; the other eight are maximization
    dimensions.
    """

    novelty: float = 0.0
    relevance: float = 0.0
    affordance_correctness: float = 0.0
    feasibility: float = 0.0
    constraint_coverage: float = 0.0
    diversity: float = 0.0
    provenance: float = 0.0
    calibration: float = 0.0
    cost: float = 0.0

    def to_dict(self) -> dict[str, float]:
        """Return all nine dimensions as a plain dict (no scalar total)."""
        return {name: getattr(self, name) for name in EVALUATION_DIMENSIONS}

    @classmethod
    def from_dict(cls, values: Mapping[str, float]) -> EvaluationVector:
        """Build a vector from a mapping; unknown keys are rejected."""
        unknown = set(values) - set(EVALUATION_DIMENSIONS)
        if unknown:
            raise ValueError(f"unknown evaluation dimensions: {sorted(unknown)}")
        return cls(**{name: float(values.get(name, 0.0)) for name in EVALUATION_DIMENSIONS})

    def dominates(self, other: EvaluationVector) -> bool:
        """Pareto dominance: at least as good everywhere, strictly better somewhere.

        ``cost`` is minimized (lower is better); all other dimensions are
        maximized. A vector never dominates itself.
        """
        strictly_better = False
        for name in EVALUATION_DIMENSIONS:
            mine = getattr(self, name)
            theirs = getattr(other, name)
            if name in _MINIMIZE_DIMENSIONS:
                if mine > theirs:
                    return False
                if mine < theirs:
                    strictly_better = True
            else:
                if mine < theirs:
                    return False
                if mine > theirs:
                    strictly_better = True
        return strictly_better


def deep_freeze(value: Any) -> Any:
    """Recursively replace mutable containers with immutable equivalents.

    ``Mapping`` becomes a read-only :class:`~types.MappingProxyType`,
    ``list`` becomes a ``tuple`` and ``set`` becomes a ``frozenset``; every
    other value is returned unchanged. Frozen records use this so that even
    nested mutable values cannot be tampered with after construction.
    """
    if isinstance(value, Mapping):
        return MappingProxyType({key: deep_freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(deep_freeze(item) for item in value)
    if isinstance(value, set):
        return frozenset(deep_freeze(item) for item in value)
    return value


def _canonical_default(obj: Any) -> Any:
    """Support enums, dataclasses, mappings and sets inside canonical JSON.

    Dataclasses are expanded field-by-field (never via ``dataclasses.asdict``,
    which deep-copies and would reject immutable mapping proxies). Any
    ``Mapping`` — including ``MappingProxyType`` snapshots held by frozen
    records — is flattened to a plain dict before serialization.
    """
    if isinstance(obj, Enum):
        return obj.value
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: getattr(obj, f.name) for f in dataclasses.fields(obj)}
    if isinstance(obj, Mapping):
        return dict(obj)
    if isinstance(obj, (set, frozenset)):
        return sorted(obj)
    raise TypeError(f"object of type {type(obj).__name__!r} is not canonically serializable")


def canonical_json(obj: Any) -> str:
    """Serialize ``obj`` to a canonical, deterministic JSON string.

    Keys are sorted, separators are compact (no extra whitespace), non-ASCII
    characters are emitted as UTF-8 (``ensure_ascii=False``), NaN/Infinity
    are rejected, and enums/dataclasses/sets are normalized. Content-equal
    objects always produce the same string.
    """
    return json.dumps(
        obj,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
        default=_canonical_default,
    )


def sha256_digest(obj: Any) -> str:
    """SHA-256 hex digest of the canonical JSON encoding of ``obj``."""
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()
