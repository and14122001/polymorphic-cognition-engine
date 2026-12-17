"""Grounding validation and nine-dimensional evaluation pipeline (B4; A-05..A-08).

``ValidatorPipeline.validate_and_evaluate`` turns candidates plus polymorphic
states and a goal into the exact report contract consumed by the
Orchestrator. Hard rules enforced here:

1. **Anti-self-confirmation.** A physical or empirical constraint grounded
   only in ``model_generated`` / ``simulated`` / ``unverified`` evidence can
   never receive ``PASS``. Violations of known physics are ``FAIL``; missing
   independent evidence is ``UNKNOWN`` (absence of evidence is not
   confirmation).
2. **Hard floors.** A candidate that fails any hard constraint is
   ``"rejected"`` and can never be promoted to ``"feasible"`` by high
   novelty or any other dimension. All constraints ``PASS`` (and at least
   one check exists) is ``"feasible"``; no ``FAIL`` but at least one
   ``UNKNOWN`` is ``"hypothesis"``.
3. **No scalar collapse.** Every candidate is scored with the full nine
   dimensional :class:`~pce.schemas.records.EvaluationVector`; novelty never
   offsets a failed hard constraint.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from pce.cognition.roles import mechanism_family
from pce.core import Candidate, ConceptState
from pce.schemas.records import (
    ConstraintCheck,
    EvaluationVector,
    ValidationVerdict,
    aggregate_verdict,
)

__all__ = ["ValidatorPipeline"]

_INDEPENDENT = {"measured", "external_source"}
_STATUS_VALIDITY = {"feasible": 1.0, "hypothesis": 0.5, "rejected": 0.0}

# Offline rule-based physics adapters (docs/architecture/overview.md M6):
# (constraint keywords, candidate keywords, why). A match on both sides is a
# violation of known physics and yields FAIL regardless of evidence status.
_KNOWN_PHYSICS_RULES: tuple[tuple[tuple[str, ...], tuple[str, ...], str], ...] = (
    (
        ("fragile", "brittle", "glass", "ceramic", "fracture"),
        ("percussion", "impact", "strike", "blow", "hammer"),
        "impact loading on a brittle or fragile item causes fracture (known mechanics)",
    ),
    (
        ("no rotational motion", "rotation forbidden", "must not rotate", "no rotation"),
        ("torsion", "rotate", "rotation", "screw_action", "torque"),
        "the candidate's mechanism is rotation, which the constraint forbids",
    ),
    (
        ("no heat", "heat sensitive", "temperature sensitive", "must not heat", "no open flame"),
        ("heat", "thermal", "weld", "solder", "combust"),
        "the candidate relies on thermal action, which the constraint forbids",
    ),
)


def _normalize_status(value: Any) -> str | None:
    """Normalize an epistemic status given as value, enum or enum name."""
    text = str(value).strip().lower()
    if text in _INDEPENDENT or text in {"simulated", "model_generated", "unverified"}:
        return text
    return None


def _evidence_is_independent(status: Any) -> bool:
    return _normalize_status(status) in _INDEPENDENT


@dataclass(frozen=True)
class _Constraint:
    name: str
    description: str
    hard: bool
    requires_affordance: str | None
    requires_mechanism: str | None


def _parse_constraint(entry: Mapping[str, Any], index: int) -> _Constraint:
    name = str(entry.get("name") or entry.get("id") or f"constraint_{index}")
    return _Constraint(
        name=name,
        description=str(entry.get("description", "")),
        hard=bool(entry.get("hard", True)),
        requires_affordance=(
            str(entry["requires_affordance"]).lower()
            if entry.get("requires_affordance")
            else None
        ),
        requires_mechanism=(
            str(entry["requires_mechanism"]).lower() if entry.get("requires_mechanism") else None
        ),
    )


def _goal_terms(goal: Mapping[str, Any]) -> list[str]:
    terms: list[str] = []
    for key in ("task", "description", "goal", "keywords", "target"):
        value = goal.get(key)
        if isinstance(value, str):
            terms.extend(token for token in value.lower().split() if len(token) > 2)
        elif isinstance(value, (list, tuple)):
            terms.extend(str(item).lower() for item in value)
    return terms


class ValidatorPipeline:
    """A-05..A-08 combined into typed validation stages."""

    def validate_and_evaluate(
        self,
        candidates: list[Candidate],
        states: list[ConceptState],
        goal: dict[str, Any],
    ) -> dict[str, Any]:
        """Validate and evaluate candidates; returns the Orchestrator contract.

        Returned keys: ``overall_verdict``, ``requires_revision``,
        ``candidate_reports``, ``attributions``, ``rejected_candidates``.
        Also writes each check back into ``candidate.constraints_checked``
        (L1 record keeping; the candidate objects themselves are the run's
        working records).
        """
        constraints = [
            _parse_constraint(entry, index)
            for index, entry in enumerate(goal.get("constraints", []) or [])
            if isinstance(entry, Mapping)
        ]
        evidence_pool = self._evidence_pool(states, goal)
        canonical = self._canonical_families(states)
        terms = _goal_terms(goal)

        reports: list[dict[str, Any]] = []
        attributions: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []
        statuses: list[str] = []

        for candidate in candidates:
            checks = [
                self._check_constraint(candidate, constraint, evidence_pool)
                for constraint in constraints
            ]
            candidate.constraints_checked = [
                {
                    "name": check.name,
                    "verdict": check.verdict.value,
                    "reason": check.reason,
                    "hard": constraint.hard,
                    "grounded_by_independent_evidence": check.grounded_by_independent_evidence,
                }
                for check, constraint in zip(checks, constraints)
            ]
            hard_fail = any(
                check.verdict is ValidationVerdict.FAIL and constraint.hard
                for check, constraint in zip(checks, constraints)
            )
            verdict = aggregate_verdict([check.verdict for check in checks])
            if hard_fail:
                status = "rejected"
            elif checks and verdict is ValidationVerdict.PASS:
                status = "feasible"
            else:
                status = "hypothesis"
            statuses.append(status)

            vector = self._score(candidate, checks, constraints, status, states, candidates, canonical, terms)
            critique = self._critique(candidate, checks, constraints, status, evidence_pool)
            reports.append(
                {
                    "candidate_id": candidate.candidate_id,
                    "verdict": verdict.value,
                    "status": status,
                    "constraint_checks": [
                        {
                            "name": check.name,
                            "verdict": check.verdict.value,
                            "reason": check.reason,
                            "hard": constraint.hard,
                            "evidence_refs": list(check.evidence_refs),
                            "grounded_by_independent_evidence": check.grounded_by_independent_evidence,
                        }
                        for check, constraint in zip(checks, constraints)
                    ],
                    "critique": critique,
                    "evaluation_vector": vector.to_dict(),
                }
            )
            attributions.extend(self._attributions_for(candidate, checks, constraints, status))
            if status == "rejected":
                rejected.append(
                    {
                        "candidate_id": candidate.candidate_id,
                        "source_concepts": list(candidate.source_concepts),
                        "status": status,
                        "reasons": [
                            f"hard constraint '{check.name}' failed: {check.reason}"
                            for check, constraint in zip(checks, constraints)
                            if check.verdict is ValidationVerdict.FAIL and constraint.hard
                        ],
                        "constraint_checks": [
                            {
                                "name": check.name,
                                "verdict": check.verdict.value,
                                "reason": check.reason,
                                "hard": constraint.hard,
                            }
                            for check, constraint in zip(checks, constraints)
                        ],
                        "evaluation_vector": vector.to_dict(),
                        "transformation_trace": [dict(step) for step in candidate.transformation_trace],
                        "uncertainties": list(candidate.uncertainties),
                    }
                )

        if any(status == "rejected" for status in statuses):
            overall = ValidationVerdict.FAIL.value
        elif any(status == "feasible" for status in statuses):
            overall = ValidationVerdict.PASS.value
        else:
            overall = ValidationVerdict.UNKNOWN.value

        return {
            "overall_verdict": overall,
            "requires_revision": overall == ValidationVerdict.FAIL.value,
            "candidate_reports": reports,
            "attributions": attributions,
            "rejected_candidates": rejected,
        }

    # -- evidence -------------------------------------------------------------

    def _evidence_pool(
        self, states: Sequence[ConceptState], goal: Mapping[str, Any]
    ) -> list[dict[str, Any]]:
        pool: list[dict[str, Any]] = []
        for state in states:
            for evidence in state.provenance:
                pool.append(
                    {
                        "source": evidence.source,
                        "claim": evidence.claim,
                        "epistemic_status": evidence.epistemic_status,
                        "supports": None,
                    }
                )
        for entry in goal.get("independent_evidence", []) or []:
            if isinstance(entry, Mapping):
                pool.append(
                    {
                        "source": str(entry.get("source", "unknown")),
                        "claim": str(entry.get("claim", "")),
                        "epistemic_status": str(entry.get("epistemic_status", "unverified")),
                        "supports": entry.get("supports"),
                    }
                )
        return pool

    @staticmethod
    def _addresses(evidence: Mapping[str, Any], constraint: _Constraint) -> bool:
        for key in ("supports_constraint", "constraint", "for_constraint"):
            if str(evidence.get(key, "")) == constraint.name:
                return True
        name = constraint.name.lower()
        claim = str(evidence.get("claim", "")).lower()
        return len(name) >= 4 and name in claim

    @staticmethod
    def _evidence_refs(evidence: Sequence[Mapping[str, Any]]) -> tuple[str, ...]:
        return tuple(
            f"{item.get('source', '?')}::{item.get('claim', '')}" for item in evidence
        )

    # -- constraint checks ------------------------------------------------------

    def _check_constraint(
        self,
        candidate: Candidate,
        constraint: _Constraint,
        evidence_pool: Sequence[Mapping[str, Any]],
    ) -> ConstraintCheck:
        violation = self._known_physics_violation(candidate, constraint)
        if violation is not None:
            return ConstraintCheck(
                name=constraint.name,
                verdict=ValidationVerdict.FAIL,
                reason=violation,
            )

        if constraint.requires_affordance is not None or constraint.requires_mechanism is not None:
            return self._structural_check(candidate, constraint)

        matching = [item for item in evidence_pool if self._addresses(item, constraint)]
        independent = [item for item in matching if _evidence_is_independent(item["epistemic_status"])]
        independent_support = [item for item in independent if item["supports"] is True]
        independent_refute = [item for item in independent if item["supports"] is False]
        generated_refute = [
            item
            for item in matching
            if not _evidence_is_independent(item["epistemic_status"]) and item["supports"] is False
        ]

        if independent_refute:
            return ConstraintCheck(
                name=constraint.name,
                verdict=ValidationVerdict.FAIL,
                reason=(
                    f"independent evidence refutes '{constraint.name}': "
                    + "; ".join(str(item["claim"]) for item in independent_refute)
                ),
                evidence_refs=self._evidence_refs(independent_refute),
                grounded_by_independent_evidence=True,
            )
        if independent_support:
            return ConstraintCheck(
                name=constraint.name,
                verdict=ValidationVerdict.PASS,
                reason=(
                    f"independent evidence supports '{constraint.name}': "
                    + "; ".join(str(item["claim"]) for item in independent_support)
                ),
                evidence_refs=self._evidence_refs(independent_support),
                grounded_by_independent_evidence=True,
            )
        if generated_refute:
            return ConstraintCheck(
                name=constraint.name,
                verdict=ValidationVerdict.UNKNOWN,
                reason=(
                    f"suspected violation of '{constraint.name}' reported only by "
                    "non-independent evidence; not confirmed, not promotable"
                ),
                evidence_refs=self._evidence_refs(generated_refute),
            )
        if matching:
            return ConstraintCheck(
                name=constraint.name,
                verdict=ValidationVerdict.UNKNOWN,
                reason=(
                    f"'{constraint.name}' is addressed only by non-independent evidence "
                    "(model_generated/simulated/unverified); this can never yield PASS"
                ),
                evidence_refs=self._evidence_refs(matching),
            )
        return ConstraintCheck(
            name=constraint.name,
            verdict=ValidationVerdict.UNKNOWN,
            reason=(
                f"no evidence available for physical/empirical constraint '{constraint.name}'; "
                "absence of evidence is not confirmation"
            ),
        )

    def _structural_check(self, candidate: Candidate, constraint: _Constraint) -> ConstraintCheck:
        haystacks = [
            f"{affordance.get('action', '')} {affordance.get('mechanism', '')}".lower()
            for affordance in candidate.predicted_affordances
        ]
        required = constraint.requires_affordance or constraint.requires_mechanism
        assert required is not None
        for item in haystacks:
            if required in item:
                return ConstraintCheck(
                    name=constraint.name,
                    verdict=ValidationVerdict.PASS,
                    reason=(
                        f"candidate exposes an affordance matching structural requirement '{required}'"
                    ),
                )
        return ConstraintCheck(
            name=constraint.name,
            verdict=ValidationVerdict.FAIL,
            reason=f"candidate lacks the required affordance/mechanism '{required}'",
        )

    @staticmethod
    def _known_physics_violation(
        candidate: Candidate, constraint: _Constraint
    ) -> str | None:
        constraint_text = f"{constraint.name} {constraint.description}".lower()
        candidate_text = " ".join(
            [
                f"{affordance.get('action', '')} {affordance.get('mechanism', '')}"
                for affordance in candidate.predicted_affordances
            ]
            + [
                f"{feature.get('name', '')} {feature.get('value', '')}"
                for feature in candidate.inherited_features
            ]
        ).lower()
        for constraint_keys, candidate_keys, why in _KNOWN_PHYSICS_RULES:
            if any(key in constraint_text for key in constraint_keys) and any(
                key in candidate_text for key in candidate_keys
            ):
                return f"violates known physical limit: {why}"
        return None

    # -- evaluation (A-08): nine separate dimensions, never one scalar ----------

    @staticmethod
    def _canonical_families(states: Sequence[ConceptState]) -> frozenset[str]:
        for state in states:
            if "canonical" in str(state.context.get("role", "")):
                return frozenset(
                    mechanism_family(str(affordance.get("mechanism", "")))
                    for affordance in state.affordances
                )
        if states:
            return frozenset(
                mechanism_family(str(affordance.get("mechanism", "")))
                for affordance in states[0].affordances
            )
        return frozenset()

    def _score(
        self,
        candidate: Candidate,
        checks: Sequence[ConstraintCheck],
        constraints: Sequence[_Constraint],
        status: str,
        states: Sequence[ConceptState],
        candidates: Sequence[Candidate],
        canonical: frozenset[str],
        terms: Sequence[str],
    ) -> EvaluationVector:
        families = {
            mechanism_family(str(affordance.get("mechanism", "")))
            for affordance in candidate.predicted_affordances
        }
        novelty = (
            len(families - canonical) / len(families) if families else 0.0
        )

        candidate_text = " ".join(
            [
                f"{affordance.get('action', '')} {affordance.get('mechanism', '')}"
                for affordance in candidate.predicted_affordances
            ]
            + [str(feature.get("name", "")) for feature in candidate.inherited_features]
        ).lower()
        if terms:
            relevance = sum(1 for term in terms if term in candidate_text) / len(terms)
        else:
            relevance = 0.5

        feature_names = {str(feature.get("name", "")) for feature in candidate.inherited_features}
        if candidate.predicted_affordances:
            resolved = sum(
                1
                for affordance in candidate.predicted_affordances
                if str(affordance.get("source_feature", "")) in feature_names
            )
            affordance_correctness = resolved / len(candidate.predicted_affordances)
        else:
            affordance_correctness = 0.0

        if checks:
            scores = {
                ValidationVerdict.PASS: 1.0,
                ValidationVerdict.UNKNOWN: 0.5,
                ValidationVerdict.FAIL: 0.0,
            }
            feasibility = sum(scores[check.verdict] for check in checks) / len(checks)
            constraint_coverage = sum(
                1 for check in checks if check.verdict is not ValidationVerdict.UNKNOWN
            ) / len(checks)
        else:
            feasibility = 0.0
            constraint_coverage = 0.0

        diversity = 0.5
        if len(candidates) > 1 and families:
            overlaps = []
            for other in candidates:
                if other.candidate_id == candidate.candidate_id:
                    continue
                other_families = {
                    mechanism_family(str(affordance.get("mechanism", "")))
                    for affordance in other.predicted_affordances
                }
                if not other_families:
                    continue
                union = families | other_families
                intersection = families & other_families
                overlaps.append(len(intersection) / len(union))
            if overlaps:
                diversity = 1.0 - max(overlaps)

        if candidate.inherited_features:
            provenance = sum(
                1
                for feature in candidate.inherited_features
                if feature.get("source") and feature.get("epistemic_status")
            ) / len(candidate.inherited_features)
        else:
            provenance = 0.0

        validity = _STATUS_VALIDITY.get(status, 0.5)
        if candidate.predicted_affordances:
            calibration = 1.0 - sum(
                abs(float(affordance.get("confidence", 0.5)) - validity)
                for affordance in candidate.predicted_affordances
            ) / len(candidate.predicted_affordances)
        else:
            calibration = 0.5

        cost = min(
            1.0,
            (len(candidate.transformation_trace) + len(candidate.predicted_affordances)) / 20.0,
        )

        return EvaluationVector(
            novelty=round(novelty, 4),
            relevance=round(relevance, 4),
            affordance_correctness=round(affordance_correctness, 4),
            feasibility=round(feasibility, 4),
            constraint_coverage=round(constraint_coverage, 4),
            diversity=round(diversity, 4),
            provenance=round(provenance, 4),
            calibration=round(calibration, 4),
            cost=round(cost, 4),
        )

    # -- adversarial critique (A-07) and attribution -----------------------------

    @staticmethod
    def _critique(
        candidate: Candidate,
        checks: Sequence[ConstraintCheck],
        constraints: Sequence[_Constraint],
        status: str,
        evidence_pool: Sequence[Mapping[str, Any]],
    ) -> list[str]:
        findings: list[str] = []
        for check, constraint in zip(checks, constraints):
            if check.verdict is ValidationVerdict.FAIL:
                severity = "hard" if constraint.hard else "soft"
                findings.append(f"[{severity}] constraint '{check.name}' failed: {check.reason}")
            elif check.verdict is ValidationVerdict.UNKNOWN:
                findings.append(
                    f"constraint '{check.name}' is unconfirmed: {check.reason}"
                )
        if not constraints:
            findings.append("goal declares no constraints; nothing grounds this candidate")
        independent_refs = {
            f"{item.get('source', '?')}::{item.get('claim', '')}"
            for item in evidence_pool
            if _evidence_is_independent(item["epistemic_status"])
        }
        if candidate.predicted_affordances:
            all_generated = all(
                str(affordance.get("epistemic_status", "model_generated")) == "model_generated"
                for affordance in candidate.predicted_affordances
            )
            used_independent = any(
                check.grounded_by_independent_evidence for check in checks
            )
            if all_generated and not used_independent and independent_refs:
                findings.append(
                    "all affordance claims are model-generated; independent evidence exists "
                    "but was not used to ground this candidate"
                )
            elif all_generated and not independent_refs:
                findings.append(
                    "all affordance claims are model-generated with no independent evidence "
                    "anywhere in the run; treat every claim as hypothesis only"
                )
        for affordance in candidate.predicted_affordances:
            confidence = float(affordance.get("confidence", 0.0))
            if confidence >= 0.9 and str(
                affordance.get("epistemic_status", "model_generated")
            ) == "model_generated":
                findings.append(
                    f"affordance '{affordance.get('action', '?')}' asserts confidence "
                    f"{confidence} without independent evidence (over-claiming)"
                )
        if not findings:
            findings.append("no adversarial findings")
        return findings

    @staticmethod
    def _attributions_for(
        candidate: Candidate,
        checks: Sequence[ConstraintCheck],
        constraints: Sequence[_Constraint],
        status: str,
    ) -> list[dict[str, Any]]:
        if status == "feasible":
            return []
        entries: list[dict[str, Any]] = []
        families = sorted(
            {
                mechanism_family(str(affordance.get("mechanism", "")))
                for affordance in candidate.predicted_affordances
            }
        )
        for check, constraint in zip(checks, constraints):
            if check.verdict is ValidationVerdict.FAIL and constraint.hard:
                entries.append(
                    {
                        "candidate_id": candidate.candidate_id,
                        "category": "prediction_calibration",
                        "reason": (
                            f"hard constraint '{check.name}' failed: {check.reason}; the "
                            "predicted affordance exceeds a known physical or task limit"
                        ),
                        "suggested_state_patch": {
                            "candidate_id": candidate.candidate_id,
                            "action": "downgrade_or_remove_offending_affordance",
                            "blocked_mechanisms": families,
                            "confidence_cap": 0.2,
                        },
                    }
                )
            elif check.verdict is ValidationVerdict.UNKNOWN:
                entries.append(
                    {
                        "candidate_id": candidate.candidate_id,
                        "category": "evidence_quality",
                        "reason": check.reason,
                        "suggested_state_patch": {
                            "candidate_id": candidate.candidate_id,
                            "action": "request_independent_evidence",
                            "constraint": check.name,
                        },
                    }
                )
        if not constraints:
            entries.append(
                {
                    "candidate_id": candidate.candidate_id,
                    "category": "goal_ambiguity",
                    "reason": "the goal declares no constraints, so validation cannot ground any candidate",
                    "suggested_state_patch": {
                        "candidate_id": candidate.candidate_id,
                        "action": "clarify_goal_constraints",
                    },
                }
            )
        if not entries:
            entries.append(
                {
                    "candidate_id": candidate.candidate_id,
                    "category": "unknown",
                    "reason": "candidate is not feasible but no single cause dominates",
                    "suggested_state_patch": {"candidate_id": candidate.candidate_id},
                }
            )
        return entries
