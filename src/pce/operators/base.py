"""Operator contract and enforcement engine (B2, agent spec A-03).

Every deterministic transformation operator declares its ``preconditions``,
``changed_fields``, ``invariants``, ``new_hypotheses`` and
``constraints_to_recheck`` explicitly. :func:`apply_operator` enforces the
contract for every operator:

- unmet preconditions are refused with a structured reason (no unhandled
  exception is raised);
- a transform that breaks a declared invariant is refused as well;
- on success the full operator lineage is appended to the output
  candidate's ``transformation_trace``;
- determinism: identical input plus identical seed always yields identical
  output (transforms are pure and receive the seed explicitly).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from pce.core import Candidate
from pce.schemas.records import deep_freeze, sha256_digest

__all__ = [
    "Invariant",
    "Operator",
    "OperatorName",
    "OperatorOutcome",
    "Precondition",
    "affordances_never_removed",
    "apply_operator",
    "derive_candidate_id",
    "features_bag",
    "features_never_removed",
    "source_concepts_preserved",
]


class OperatorName(str, Enum):
    """The eight deterministic A-03 transformation operators."""

    DECOMPOSE = "DECOMPOSE"
    INVERT = "INVERT"
    SCALE = "SCALE"
    SUBSTITUTE = "SUBSTITUTE"
    TRANSFER = "TRANSFER"
    RELAX_CONSTRAINT = "RELAX_CONSTRAINT"
    RECOMBINE = "RECOMBINE"
    BOUNDARY_SHIFT = "BOUNDARY_SHIFT"


@dataclass(frozen=True)
class Precondition:
    """A condition that must hold before an operator may run."""

    name: str
    description: str
    check: Callable[[Candidate, Mapping[str, Any]], bool]


@dataclass(frozen=True)
class Invariant:
    """A property that must hold between input and output candidates."""

    name: str
    description: str
    check: Callable[[Candidate, Candidate], bool]


@dataclass(frozen=True)
class Operator:
    """Declarative contract plus pure transform of one operator."""

    name: OperatorName
    summary: str
    preconditions: tuple[Precondition, ...]
    changed_fields: tuple[str, ...]
    invariants: tuple[Invariant, ...]
    new_hypotheses: tuple[str, ...]
    constraints_to_recheck: tuple[str, ...]
    transform: Callable[[Candidate, Mapping[str, Any], int], Candidate]


@dataclass(frozen=True)
class OperatorOutcome:
    """Result of one operator application.

    On refusal ``candidate`` is ``None`` and ``rejection_reason`` plus
    ``missing_preconditions`` / ``violated_invariants`` explain why.
    ``trace_entry`` is a read-only snapshot (``MappingProxyType``) isolated
    from the mutable ``Candidate.transformation_trace`` it was derived from.
    """

    accepted: bool
    operator: str
    candidate: Candidate | None = None
    trace_entry: Mapping[str, Any] = field(default_factory=dict)
    rejection_reason: str = ""
    missing_preconditions: tuple[str, ...] = ()
    violated_invariants: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        # deep-freeze so a directly constructed outcome is tamper-proof too
        object.__setattr__(self, "trace_entry", deep_freeze(self.trace_entry))


def features_bag(items: Sequence[Mapping[str, Any]]) -> tuple[str, ...]:
    """Deterministic multiset signature of feature/affordance dicts."""
    return tuple(sorted(_safe_key(item) for item in items))


def _safe_key(item: Mapping[str, Any]) -> str:
    try:
        return sha256_digest(dict(item))
    except TypeError:
        return repr(sorted((str(k), str(v)) for k, v in item.items()))


def source_concepts_preserved(before: Candidate, after: Candidate) -> bool:
    return set(before.source_concepts) <= set(after.source_concepts)


def features_never_removed(before: Candidate, after: Candidate) -> bool:
    return set(features_bag(before.inherited_features)) <= set(
        features_bag(after.inherited_features)
    )


def affordances_never_removed(before: Candidate, after: Candidate) -> bool:
    return set(features_bag(before.predicted_affordances)) <= set(
        features_bag(after.predicted_affordances)
    )


def derive_candidate_id(base_id: str, operator: OperatorName, context: Mapping[str, Any]) -> str:
    """Deterministically derive a new candidate id from base, operator, context."""
    try:
        digest = sha256_digest(dict(context))[:8]
    except TypeError:
        digest = sha256_digest(sorted(str(key) for key in context))[:8]
    return f"{base_id}::{operator.value.lower()}::{digest}"


def apply_operator(
    operator: Operator,
    candidate: Candidate,
    *,
    context: Mapping[str, Any] | None = None,
    seed: int = 0,
) -> OperatorOutcome:
    """Enforce the operator contract and apply it to ``candidate``.

    Never raises for contract violations: refusals are returned as an
    unaccepted :class:`OperatorOutcome` with a structured reason.
    """
    ctx: Mapping[str, Any] = context if context is not None else {}

    missing: list[str] = []
    for precondition in operator.preconditions:
        try:
            satisfied = bool(precondition.check(candidate, ctx))
        except Exception as exc:  # noqa: BLE001 - a broken check is a refusal, not a crash
            satisfied = False
            missing.append(f"{precondition.name} (check raised {exc!r})")
            continue
        if not satisfied:
            missing.append(f"{precondition.name}: {precondition.description}")
    if missing:
        return OperatorOutcome(
            accepted=False,
            operator=operator.name.value,
            rejection_reason=(
                f"operator {operator.name.value} refused: preconditions not met -> "
                + "; ".join(missing)
            ),
            missing_preconditions=tuple(missing),
        )

    try:
        output = operator.transform(candidate, ctx, seed)
    except Exception as exc:  # noqa: BLE001 - transforms must never raise unhandled
        return OperatorOutcome(
            accepted=False,
            operator=operator.name.value,
            rejection_reason=f"operator {operator.name.value} refused: transform raised {exc!r}",
        )
    if output is None:
        return OperatorOutcome(
            accepted=False,
            operator=operator.name.value,
            rejection_reason=f"operator {operator.name.value} produced no candidate",
        )

    violated: list[str] = []
    for invariant in operator.invariants:
        try:
            holds = bool(invariant.check(candidate, output))
        except Exception as exc:  # noqa: BLE001 - a broken invariant check counts as violation
            holds = False
            violated.append(f"{invariant.name} (check raised {exc!r})")
            continue
        if not holds:
            violated.append(f"{invariant.name}: {invariant.description}")
    if violated:
        return OperatorOutcome(
            accepted=False,
            operator=operator.name.value,
            rejection_reason=(
                f"operator {operator.name.value} refused: invariants violated -> "
                + "; ".join(violated)
            ),
            violated_invariants=tuple(violated),
        )

    try:
        context_digest = sha256_digest(dict(ctx))
    except TypeError:
        context_digest = ""
    trace_entry: dict[str, Any] = {
        "operator": operator.name.value,
        "seed": seed,
        "input_candidate_id": candidate.candidate_id,
        "output_candidate_id": output.candidate_id,
        "changed_fields": list(operator.changed_fields),
        "invariants_preserved": [invariant.name for invariant in operator.invariants],
        "new_hypotheses": list(operator.new_hypotheses),
        "constraints_to_recheck": list(operator.constraints_to_recheck),
        "context_digest": context_digest,
    }
    output.transformation_trace = list(candidate.transformation_trace) + [trace_entry]
    return OperatorOutcome(
        accepted=True,
        operator=operator.name.value,
        candidate=output,
        # isolated, deep-frozen snapshot: mutating the candidate's trace or
        # the outcome record later can never leak into either side
        trace_entry=deep_freeze(trace_entry),
    )
