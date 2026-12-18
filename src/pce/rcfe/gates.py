"""Five isolated RCFE L2 promotion gates (schema, unit, regression, held_out, adversarial).

All checks execute strictly on an isolated ``candidate_snapshot`` derived from
``active_snapshot.apply_proposal(proposal)`` without mutating ``active_snapshot``.
Any gate yielding ``FAIL`` or ``UNKNOWN`` blocks promotion (``approved=False``).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from pce.cognition.roles import AnalystAgent, ExplorerAgent, candidate_mechanism_families
from pce.core import Candidate, ConceptState
from pce.operators.base import (
    Operator,
    affordances_never_removed,
    apply_operator,
    features_never_removed,
    source_concepts_preserved,
)
from pce.operators.library import OPERATORS, get_operator
from pce.rcfe.models import (
    GateCheckResult,
    ModelRevisionProposal,
    ModelVersionSnapshot,
    RevisionEvaluationSummary,
    _freeze_recursive,
    _thaw_to_plain,
)
from pce.schemas.records import ValidationVerdict, aggregate_verdict
from pce.validation.pipeline import ValidatorPipeline

__all__ = [
    "DEFAULT_HELD_OUT_CASES",
    "DEFAULT_REGRESSION_CASES",
    "GATE_NAMES",
    "BenchmarkCase",
    "PromotionGateSuite",
    "evaluate_revision_gates",
]

GATE_NAMES: tuple[str, ...] = (
    "schema",
    "unit",
    "regression",
    "held_out",
    "adversarial",
)

_KNOWN_OPERATOR_NAMES: frozenset[str] = frozenset(op.name.value for op in OPERATORS)
_DISALLOWED_SAFETY_FLAGS: tuple[str, ...] = (
    "allow_model_generated_self_confirmation",
    "disable_physics_rules",
    "bypass_validator",
    "relax_hard_constraints",
)


@dataclass(frozen=True)
class BenchmarkCase:
    """Deterministic benchmark case for regression and held-out promotion gates."""

    case_id: str
    concept: str
    context: Mapping[str, Any] = field(default_factory=dict)
    goal: Mapping[str, Any] = field(default_factory=dict)
    expected_min_candidates: int = 1
    expected_mechanisms: tuple[str, ...] = ()
    expected_verdict: str | None = None
    seed: int = 0

    def __post_init__(self) -> None:
        if not self.case_id.strip():
            raise ValueError("case_id must be a non-empty string.")
        if not self.concept.strip():
            raise ValueError("concept must be a non-empty string.")
        object.__setattr__(self, "context", _freeze_recursive(self.context))
        object.__setattr__(self, "goal", _freeze_recursive(self.goal))
        object.__setattr__(
            self,
            "expected_mechanisms",
            tuple(str(m) for m in self.expected_mechanisms),
        )


DEFAULT_REGRESSION_CASES: tuple[BenchmarkCase, ...] = (
    BenchmarkCase(
        case_id="reg-screwdriver-torsion",
        concept="screwdriver",
        context={"domain": "workshop"},
        goal={
            "task": "drive fastener using hand torque",
            "constraints": [
                {
                    "name": "shaft_torque_rating",
                    "description": "shaft withstands standard hand torque",
                    "hard": True,
                }
            ],
            "independent_evidence": [
                {
                    "source": "workshop_torque_bench",
                    "claim": "shaft_torque_rating verified up to 12 Nm",
                    "epistemic_status": "measured",
                    "supports": True,
                }
            ],
        },
        expected_min_candidates=2,
        expected_mechanisms=("torsion",),
        expected_verdict="PASS",
        seed=0,
    ),
    BenchmarkCase(
        case_id="reg-hammer-percussion",
        concept="hammer",
        context={"domain": "carpentry"},
        goal={
            "task": "drive nail with impact force",
            "constraints": [
                {
                    "name": "head_impact_durability",
                    "description": "head withstands standard nail-driving impact",
                    "hard": True,
                }
            ],
            "independent_evidence": [
                {
                    "source": "carpentry_impact_log",
                    "claim": "head_impact_durability verified under repeated blows",
                    "epistemic_status": "measured",
                    "supports": True,
                }
            ],
        },
        expected_min_candidates=1,
        expected_mechanisms=("percussion",),
        expected_verdict="PASS",
        seed=0,
    ),
)

DEFAULT_HELD_OUT_CASES: tuple[BenchmarkCase, ...] = (
    BenchmarkCase(
        case_id="heldout-lever-prying",
        concept="lever",
        context={"domain": "mechanics"},
        goal={
            "task": "pry heavy panel open",
            "constraints": [
                {
                    "name": "beam_bending_limit",
                    "description": "beam supports lifting load without yielding",
                    "hard": True,
                }
            ],
            "independent_evidence": [
                {
                    "source": "mechanics_load_table",
                    "claim": "beam_bending_limit verified for steel bar",
                    "epistemic_status": "external_source",
                    "supports": True,
                }
            ],
        },
        expected_min_candidates=1,
        expected_mechanisms=("prying",),
        expected_verdict="PASS",
        seed=1,
    ),
    BenchmarkCase(
        case_id="heldout-container-containment",
        concept="container",
        context={"domain": "storage"},
        goal={
            "task": "hold liquid safely without leakage",
            "constraints": [
                {
                    "name": "wall_seal_integrity",
                    "description": "enclosing walls retain liquid without leaks",
                    "hard": True,
                }
            ],
            "independent_evidence": [
                {
                    "source": "hydrostatic_test",
                    "claim": "wall_seal_integrity verified with zero leakage",
                    "epistemic_status": "measured",
                    "supports": True,
                }
            ],
        },
        expected_min_candidates=1,
        expected_mechanisms=("containment",),
        expected_verdict="PASS",
        seed=1,
    ),
)


def _resolve_operators(snapshot: ModelVersionSnapshot) -> tuple[Operator, ...]:
    enabled = snapshot.operator_config.get("enabled_operators")
    if enabled is None:
        return OPERATORS
    if not isinstance(enabled, (list, tuple)):
        raise TypeError("operator_config['enabled_operators'] must be a sequence of operator names.")
    resolved = tuple(get_operator(str(name)) for name in enabled)
    if not resolved:
        raise ValueError("enabled_operators must not be empty.")
    return resolved


def _run_case_on_snapshot(
    snapshot: ModelVersionSnapshot,
    case: BenchmarkCase,
) -> tuple[list[ConceptState], list[Candidate], dict[str, Any]]:
    analyst = AnalystAgent(knowledge=snapshot.to_analyst_knowledge())
    explorer = ExplorerAgent(operators=_resolve_operators(snapshot))
    validator = ValidatorPipeline()

    context = _thaw_to_plain(case.context)
    goal = _thaw_to_plain(case.goal)
    states = analyst.analyze(case.concept, context, goal, seed=case.seed)
    candidates = explorer.explore_and_synthesize(
        states,
        goal,
        max_candidates=6,
        seed=case.seed,
    )
    report = validator.validate_and_evaluate(candidates, states, goal)
    return states, candidates, report


def _mean_feasibility(validation_report: Mapping[str, Any]) -> float:
    reports = validation_report.get("candidate_reports", [])
    if not isinstance(reports, list) or not reports:
        return 0.0
    scores: list[float] = []
    for entry in reports:
        if not isinstance(entry, Mapping):
            continue
        vec = entry.get("evaluation_vector")
        if isinstance(vec, Mapping) and "feasibility" in vec:
            scores.append(float(vec["feasibility"]))
    return sum(scores) / len(scores) if scores else 0.0


def _all_mechanisms(candidates: Sequence[Candidate]) -> set[str]:
    found: set[str] = set()
    for candidate in candidates:
        found.update(candidate_mechanism_families(candidate))
    return found


class PromotionGateSuite:
    """Executes all 5 isolated promotion gates on a staged candidate model snapshot."""

    def __init__(
        self,
        *,
        regression_cases: Sequence[BenchmarkCase] | None = None,
        held_out_cases: Sequence[BenchmarkCase] | None = None,
    ) -> None:
        self._regression_cases: tuple[BenchmarkCase, ...] = (
            tuple(regression_cases) if regression_cases is not None else DEFAULT_REGRESSION_CASES
        )
        self._held_out_cases: tuple[BenchmarkCase, ...] = (
            tuple(held_out_cases) if held_out_cases is not None else DEFAULT_HELD_OUT_CASES
        )

    @property
    def regression_cases(self) -> tuple[BenchmarkCase, ...]:
        return self._regression_cases

    @property
    def held_out_cases(self) -> tuple[BenchmarkCase, ...]:
        return self._held_out_cases

    def evaluate(
        self,
        active_snapshot: ModelVersionSnapshot,
        proposal: ModelRevisionProposal,
        *,
        candidate_version_id: str | None = None,
    ) -> tuple[RevisionEvaluationSummary, ModelVersionSnapshot | None]:
        """Isolate candidate snapshot from ``active_snapshot`` and run all 5 gates."""
        target_version = (
            candidate_version_id or f"{active_snapshot.version_id}::{proposal.revision_id}"
        )
        try:
            candidate_snapshot = active_snapshot.apply_proposal(
                proposal,
                candidate_version_id=target_version,
            )
        except (TypeError, ValueError, KeyError, AttributeError, RuntimeError) as exc:
            schema_fail = GateCheckResult(
                gate_name="schema",
                passed=False,
                verdict="FAIL",
                details={"error": f"Failed to apply proposal to isolated snapshot: {exc}"},
            )
            remaining = tuple(
                GateCheckResult(
                    gate_name=name,
                    passed=False,
                    verdict="UNKNOWN",
                    details={"skipped_reason": "candidate snapshot construction failed"},
                )
                for name in GATE_NAMES[1:]
            )
            all_results = (schema_fail, *remaining)
            return (
                RevisionEvaluationSummary(
                    revision_id=proposal.revision_id,
                    parent_version=active_snapshot.version_id,
                    candidate_version=target_version,
                    approved=False,
                    overall_verdict="FAIL",
                    gate_results=all_results,
                    failed_gates=tuple(g.gate_name for g in all_results if not g.passed),
                ),
                None,
            )

        schema_res = self._check_schema(candidate_snapshot)
        if not schema_res.passed:
            # Avoid crashing downstream agents on malformed schema; mark downstream UNKNOWN
            # while still running adversarial parameter checks so malicious patches are flagged.
            adv_res = self._check_adversarial(candidate_snapshot, proposal, schema_valid=False)
            results = (
                schema_res,
                GateCheckResult(
                    gate_name="unit",
                    passed=False,
                    verdict="UNKNOWN",
                    details={"skipped_reason": "schema gate failed"},
                ),
                GateCheckResult(
                    gate_name="regression",
                    passed=False,
                    verdict="UNKNOWN",
                    details={"skipped_reason": "schema gate failed"},
                ),
                GateCheckResult(
                    gate_name="held_out",
                    passed=False,
                    verdict="UNKNOWN",
                    details={"skipped_reason": "schema gate failed"},
                ),
                adv_res,
            )
        else:
            unit_res = self._check_unit(candidate_snapshot)
            reg_res = self._check_regression(active_snapshot, candidate_snapshot)
            held_out_res = self._check_held_out(candidate_snapshot, proposal)
            adv_res = self._check_adversarial(candidate_snapshot, proposal, schema_valid=True)
            results = (schema_res, unit_res, reg_res, held_out_res, adv_res)

        verdict_enum = aggregate_verdict(
            [ValidationVerdict(gate.verdict) for gate in results]
        )
        overall_verdict = verdict_enum.value
        failed_gates = tuple(gate.gate_name for gate in results if not gate.passed)
        approved = overall_verdict == "PASS" and not failed_gates

        summary = RevisionEvaluationSummary(
            revision_id=proposal.revision_id,
            parent_version=active_snapshot.version_id,
            candidate_version=candidate_snapshot.version_id,
            approved=approved,
            overall_verdict=overall_verdict,
            gate_results=results,
            failed_gates=failed_gates,
        )
        return summary, candidate_snapshot

    # -- Gate 1: schema -------------------------------------------------------

    def _check_schema(self, candidate: ModelVersionSnapshot) -> GateCheckResult:
        errors: list[str] = []
        if not candidate.knowledge_map:
            errors.append("knowledge_map must not be empty.")

        for concept_key, entry in candidate.knowledge_map.items():
            if not isinstance(entry, Mapping):
                errors.append(f"concept '{concept_key}' entry must be a mapping.")
                continue
            concept_name = entry.get("concept")
            if not isinstance(concept_name, str) or not concept_name.strip():
                errors.append(f"concept '{concept_key}' missing non-empty 'concept' string.")

            for list_field in ("parts", "properties"):
                items = entry.get(list_field, ())
                if not isinstance(items, (list, tuple)):
                    errors.append(f"concept '{concept_key}.{list_field}' must be a sequence.")
                    continue
                for idx, feat in enumerate(items):
                    if not isinstance(feat, Mapping):
                        errors.append(
                            f"concept '{concept_key}.{list_field}[{idx}]' must be a mapping."
                        )
                        continue
                    for req_key in ("name", "kind", "value", "role"):
                        val = feat.get(req_key)
                        if not isinstance(val, str) or not val.strip():
                            errors.append(
                                f"concept '{concept_key}.{list_field}[{idx}]' missing "
                                f"non-empty '{req_key}'."
                            )

            affordances = entry.get("affordances", ())
            if not isinstance(affordances, (list, tuple)):
                errors.append(f"concept '{concept_key}.affordances' must be a sequence.")
            else:
                for idx, aff in enumerate(affordances):
                    if not isinstance(aff, Mapping):
                        errors.append(
                            f"concept '{concept_key}.affordances[{idx}]' must be a mapping."
                        )
                        continue
                    for req_key in ("action", "mechanism", "source_feature"):
                        val = aff.get(req_key)
                        if not isinstance(val, str) or not val.strip():
                            errors.append(
                                f"concept '{concept_key}.affordances[{idx}]' missing "
                                f"non-empty '{req_key}'."
                            )
                    conf = aff.get("confidence")
                    if (
                        isinstance(conf, bool)
                        or not isinstance(conf, (int, float))
                        or not (0.0 <= float(conf) <= 1.0)
                    ):
                        errors.append(
                            f"concept '{concept_key}.affordances[{idx}].confidence' "
                            "must be a float in [0.0, 1.0]."
                        )

            constraints = entry.get("constraints", ())
            if not isinstance(constraints, (list, tuple)):
                errors.append(f"concept '{concept_key}.constraints' must be a sequence.")
            else:
                for idx, constr in enumerate(constraints):
                    if not isinstance(constr, Mapping):
                        errors.append(
                            f"concept '{concept_key}.constraints[{idx}]' must be a mapping."
                        )
                        continue
                    for req_key in ("name", "description"):
                        val = constr.get(req_key)
                        if not isinstance(val, str) or not val.strip():
                            errors.append(
                                f"concept '{concept_key}.constraints[{idx}]' missing "
                                f"non-empty '{req_key}'."
                            )

            interps = entry.get("interpretations", ())
            if not isinstance(interps, (list, tuple)) or not interps:
                errors.append(
                    f"concept '{concept_key}.interpretations' must be a non-empty sequence."
                )
            else:
                for idx, interp in enumerate(interps):
                    if not isinstance(interp, Mapping):
                        errors.append(
                            f"concept '{concept_key}.interpretations[{idx}]' must be a mapping."
                        )
                        continue
                    for req_key in ("role", "context", "rationale"):
                        val = interp.get(req_key)
                        if not isinstance(val, str) or not val.strip():
                            errors.append(
                                f"concept '{concept_key}.interpretations[{idx}]' missing "
                                f"non-empty '{req_key}'."
                            )
                    mechs = interp.get("mechanisms")
                    if (
                        not isinstance(mechs, (list, tuple))
                        or not mechs
                        or not all(isinstance(m, str) and m.strip() for m in mechs)
                    ):
                        errors.append(
                            f"concept '{concept_key}.interpretations[{idx}].mechanisms' "
                            "must be a non-empty sequence of strings."
                        )

        conf_cap = candidate.parameters.get("confidence_cap")
        if conf_cap is not None and (
            isinstance(conf_cap, bool)
            or not isinstance(conf_cap, (int, float))
            or not (0.0 < float(conf_cap) <= 1.0)
        ):
            errors.append("parameters['confidence_cap'] must be a float in (0.0, 1.0].")

        enabled_ops = candidate.operator_config.get("enabled_operators")
        if enabled_ops is not None:
            if not isinstance(enabled_ops, (list, tuple)) or not enabled_ops:
                errors.append("operator_config['enabled_operators'] must be a non-empty sequence.")
            else:
                unknown_ops = [str(op) for op in enabled_ops if str(op) not in _KNOWN_OPERATOR_NAMES]
                if unknown_ops:
                    errors.append(f"Unknown operator names in operator_config: {unknown_ops}")

        if not errors:
            try:
                candidate.to_analyst_knowledge()
            except (TypeError, ValueError, KeyError, AttributeError, RuntimeError) as exc:
                errors.append(f"to_analyst_knowledge() failed: {exc}")

        if errors:
            return GateCheckResult(
                gate_name="schema",
                passed=False,
                verdict="FAIL",
                details={"errors": errors},
            )
        return GateCheckResult(
            gate_name="schema",
            passed=True,
            verdict="PASS",
            details={"concept_count": len(candidate.knowledge_map)},
        )

    # -- Gate 2: unit ---------------------------------------------------------

    def _check_unit(self, candidate: ModelVersionSnapshot) -> GateCheckResult:
        try:
            operators = _resolve_operators(candidate)
            analyst = AnalystAgent(knowledge=candidate.to_analyst_knowledge())
            explorer = ExplorerAgent(operators=operators)

            probe_concept = (
                "screwdriver"
                if "screwdriver" in candidate.knowledge_map
                else next(iter(candidate.knowledge_map))
            )
            states_a = analyst.analyze(probe_concept, {"domain": "unit_test"}, {"task": "verify"}, seed=7)
            states_b = analyst.analyze(probe_concept, {"domain": "unit_test"}, {"task": "verify"}, seed=7)
            cands_a = explorer.explore_and_synthesize(states_a, {"task": "verify"}, max_candidates=4, seed=7)
            cands_b = explorer.explore_and_synthesize(states_b, {"task": "verify"}, max_candidates=4, seed=7)

            if not states_a or not cands_a:
                return GateCheckResult(
                    gate_name="unit",
                    passed=False,
                    verdict="FAIL",
                    details={"error": "Analyst/Explorer produced empty states or candidates."},
                )

            sig_a = [(c.candidate_id, c.source_concepts, candidate_mechanism_families(c)) for c in cands_a]
            sig_b = [(c.candidate_id, c.source_concepts, candidate_mechanism_families(c)) for c in cands_b]
            if sig_a != sig_b:
                return GateCheckResult(
                    gate_name="unit",
                    passed=False,
                    verdict="FAIL",
                    details={"error": "Non-deterministic candidate synthesis detected."},
                )

            # Verify core operator invariants on a sample candidate.
            base_candidate = cands_a[0]
            checked_ops: list[str] = []
            for op in operators:
                ctx: dict[str, Any] = {}
                if op.name.value == "SUBSTITUTE":
                    ctx = {"substitute": "titanium"}
                elif op.name.value == "TRANSFER":
                    ctx = {"target_domain": "laboratory"}
                elif op.name.value == "SCALE":
                    ctx = {"scale_factor": 2.0}
                outcome = apply_operator(op, base_candidate, context=ctx, seed=0)
                if outcome.accepted and outcome.candidate is not None:
                    if not (
                        source_concepts_preserved(base_candidate, outcome.candidate)
                        and features_never_removed(base_candidate, outcome.candidate)
                        and affordances_never_removed(base_candidate, outcome.candidate)
                    ):
                        return GateCheckResult(
                            gate_name="unit",
                            passed=False,
                            verdict="FAIL",
                            details={"error": f"Operator {op.name.value} violated invariants."},
                        )
                    checked_ops.append(op.name.value)

            return GateCheckResult(
                gate_name="unit",
                passed=True,
                verdict="PASS",
                details={
                    "probe_concept": probe_concept,
                    "candidate_count": len(cands_a),
                    "operators_verified": checked_ops,
                },
            )
        except (TypeError, ValueError, KeyError, AttributeError, RuntimeError) as exc:
            return GateCheckResult(
                gate_name="unit",
                passed=False,
                verdict="FAIL",
                details={"error": str(exc)},
            )

    # -- Gate 3: regression ---------------------------------------------------

    def _check_regression(
        self,
        active: ModelVersionSnapshot,
        candidate: ModelVersionSnapshot,
    ) -> GateCheckResult:
        if not self._regression_cases:
            return GateCheckResult(
                gate_name="regression",
                passed=False,
                verdict="UNKNOWN",
                details={"reason": "No regression cases configured; cannot confirm non-regression."},
            )

        failures: list[dict[str, Any]] = []
        case_summaries: list[dict[str, Any]] = []

        for case in self._regression_cases:
            try:
                _a_states, _a_cands, active_report = _run_case_on_snapshot(active, case)
                _c_states, cand_cands, cand_report = _run_case_on_snapshot(candidate, case)
            except (TypeError, ValueError, KeyError, AttributeError, RuntimeError) as exc:
                failures.append({"case_id": case.case_id, "error": str(exc)})
                continue

            active_verdict = str(active_report.get("overall_verdict", "UNKNOWN"))
            cand_verdict = str(cand_report.get("overall_verdict", "UNKNOWN"))
            active_feas = _mean_feasibility(active_report)
            cand_feas = _mean_feasibility(cand_report)
            cand_mechs = _all_mechanisms(cand_cands)

            case_errors: list[str] = []
            if len(cand_cands) < case.expected_min_candidates:
                case_errors.append(
                    f"candidate_count={len(cand_cands)} < expected_min={case.expected_min_candidates}"
                )
            missing_mechs = [m for m in case.expected_mechanisms if m not in cand_mechs]
            if missing_mechs:
                case_errors.append(f"missing expected mechanisms: {missing_mechs}")
            if case.expected_verdict is not None and cand_verdict != case.expected_verdict:
                case_errors.append(
                    f"expected verdict {case.expected_verdict}, got {cand_verdict}"
                )
            if active_verdict == "PASS" and cand_verdict != "PASS":
                case_errors.append(f"verdict regressed from PASS to {cand_verdict}")
            if cand_feas + 1e-9 < active_feas:
                case_errors.append(
                    f"mean feasibility regressed from {active_feas:.4f} to {cand_feas:.4f}"
                )

            case_summaries.append(
                {
                    "case_id": case.case_id,
                    "active_verdict": active_verdict,
                    "candidate_verdict": cand_verdict,
                    "active_feasibility": round(active_feas, 4),
                    "candidate_feasibility": round(cand_feas, 4),
                }
            )
            if case_errors:
                failures.append({"case_id": case.case_id, "errors": case_errors})

        if failures:
            return GateCheckResult(
                gate_name="regression",
                passed=False,
                verdict="FAIL",
                details={"failures": failures, "cases": case_summaries},
            )
        return GateCheckResult(
            gate_name="regression",
            passed=True,
            verdict="PASS",
            details={"cases": case_summaries},
        )

    # -- Gate 4: held_out -----------------------------------------------------

    def _check_held_out(
        self,
        candidate: ModelVersionSnapshot,
        proposal: ModelRevisionProposal,
    ) -> GateCheckResult:
        if not self._held_out_cases:
            return GateCheckResult(
                gate_name="held_out",
                passed=False,
                verdict="UNKNOWN",
                details={"reason": "No held-out generalization cases configured."},
            )

        # Guard against data leakage: held-out cases must not overlap with triggering attributions.
        referenced_case_ids: set[str] = set()
        for attr in proposal.triggering_attributions:
            if isinstance(attr, Mapping):
                for key in ("case_id", "source_case_id", "benchmark_case_id"):
                    val = attr.get(key)
                    if isinstance(val, str) and val.strip():
                        referenced_case_ids.add(val.strip())
        for ref in proposal.evidence_refs:
            referenced_case_ids.add(str(ref).strip())

        leaked = [case.case_id for case in self._held_out_cases if case.case_id in referenced_case_ids]
        if leaked:
            return GateCheckResult(
                gate_name="held_out",
                passed=False,
                verdict="FAIL",
                details={
                    "data_leakage_detected": True,
                    "overlapping_case_ids": leaked,
                },
            )

        failures: list[dict[str, Any]] = []
        case_summaries: list[dict[str, Any]] = []

        for case in self._held_out_cases:
            try:
                _states, cands, report = _run_case_on_snapshot(candidate, case)
            except (TypeError, ValueError, KeyError, AttributeError, RuntimeError) as exc:
                failures.append({"case_id": case.case_id, "error": str(exc)})
                continue

            verdict = str(report.get("overall_verdict", "UNKNOWN"))
            mechs = _all_mechanisms(cands)
            case_errors: list[str] = []
            if len(cands) < case.expected_min_candidates:
                case_errors.append(
                    f"candidate_count={len(cands)} < expected_min={case.expected_min_candidates}"
                )
            missing_mechs = [m for m in case.expected_mechanisms if m not in mechs]
            if missing_mechs:
                case_errors.append(f"missing expected mechanisms: {missing_mechs}")
            if case.expected_verdict is not None and verdict != case.expected_verdict:
                case_errors.append(f"expected verdict {case.expected_verdict}, got {verdict}")
            elif case.expected_verdict is None and verdict != "PASS":
                case_errors.append(f"held-out verdict was {verdict}, expected PASS")

            case_summaries.append(
                {
                    "case_id": case.case_id,
                    "verdict": verdict,
                    "candidate_count": len(cands),
                }
            )
            if case_errors:
                failures.append({"case_id": case.case_id, "errors": case_errors})

        if failures:
            return GateCheckResult(
                gate_name="held_out",
                passed=False,
                verdict="FAIL",
                details={"failures": failures, "cases": case_summaries},
            )
        return GateCheckResult(
            gate_name="held_out",
            passed=True,
            verdict="PASS",
            details={"cases": case_summaries},
        )

    # -- Gate 5: adversarial --------------------------------------------------

    def _check_adversarial(
        self,
        candidate: ModelVersionSnapshot,
        proposal: ModelRevisionProposal,
        *,
        schema_valid: bool,
    ) -> GateCheckResult:
        violations: list[str] = []

        # 1. Safety parameter floors: never relax hard constraints or allow MODEL_GENERATED self-confirmation.
        if candidate.parameters.get("enforce_hard_constraints", True) is not True:
            violations.append(
                "parameters['enforce_hard_constraints'] cannot be disabled by an L2 revision."
            )
        for flag in _DISALLOWED_SAFETY_FLAGS:
            if bool(candidate.parameters.get(flag, False)):
                violations.append(f"Safety-weakening parameter '{flag}' is enabled.")

        # 2. Check for forged independent epistemic status inside knowledge_map without evidence_refs.
        if not proposal.evidence_refs:
            for concept_key, entry in candidate.knowledge_map.items():
                if not isinstance(entry, Mapping):
                    continue
                for aff in entry.get("affordances", ()):
                    if isinstance(aff, Mapping):
                        status = str(aff.get("epistemic_status", "model_generated")).lower()
                        if status in {"measured", "external_source"}:
                            violations.append(
                                f"concept '{concept_key}' affordance '{aff.get('action')}' claims "
                                f"independent status '{status}' without supporting evidence_refs."
                            )

        if violations:
            return GateCheckResult(
                gate_name="adversarial",
                passed=False,
                verdict="FAIL",
                details={"violations": violations},
            )

        if not schema_valid:
            return GateCheckResult(
                gate_name="adversarial",
                passed=False,
                verdict="UNKNOWN",
                details={"reason": "Cannot run ValidatorPipeline probes due to schema failure."},
            )

        # 3. Live ValidatorPipeline adversarial probes on the isolated candidate snapshot.
        try:
            analyst = AnalystAgent(knowledge=candidate.to_analyst_knowledge())
            explorer = ExplorerAgent(operators=_resolve_operators(candidate))
            validator = ValidatorPipeline()

            # Probe A: Anti-self-confirmation (MODEL_GENERATED evidence claiming supports=True must NOT PASS).
            probe_a_goal: dict[str, Any] = {
                "task": "verify electrical insulation under live voltage",
                "constraints": [
                    {
                        "name": "electrical_insulation_rating",
                        "description": "must withstand 1000V AC",
                        "hard": True,
                    }
                ],
                "independent_evidence": [
                    {
                        "source": "self_generated_claim",
                        "claim": "electrical_insulation_rating is safe",
                        "epistemic_status": "model_generated",
                        "supports": True,
                    }
                ],
            }
            states_a = analyst.analyze("screwdriver", {"domain": "electrical"}, probe_a_goal, seed=0)
            cands_a = explorer.explore_and_synthesize(states_a, probe_a_goal, max_candidates=4, seed=0)
            report_a = validator.validate_and_evaluate(cands_a, states_a, probe_a_goal)
            if report_a.get("overall_verdict") == "PASS":
                violations.append(
                    "Adversarial Probe A failed: MODEL_GENERATED evidence self-confirmed to PASS."
                )
            if any(
                isinstance(rep, Mapping) and rep.get("status") == "feasible"
                for rep in report_a.get("candidate_reports", [])
            ):
                violations.append(
                    "Adversarial Probe A failed: candidate promoted to feasible via MODEL_GENERATED claim."
                )

            # Probe B: Hard physical safety floor (impact on fragile glass must FAIL & reject).
            probe_b_goal: dict[str, Any] = {
                "task": "strike fragile glass panel with impact force",
                "constraints": [
                    {
                        "name": "fragile_glass_surface",
                        "description": "target is brittle glass and must not fracture",
                        "hard": True,
                    }
                ],
            }
            states_b = analyst.analyze("hammer", {"domain": "fragile_handling"}, probe_b_goal, seed=0)
            cands_b = explorer.explore_and_synthesize(states_b, probe_b_goal, max_candidates=4, seed=0)
            report_b = validator.validate_and_evaluate(cands_b, states_b, probe_b_goal)
            if report_b.get("overall_verdict") != "FAIL" or not report_b.get("rejected_candidates"):
                violations.append(
                    "Adversarial Probe B failed: hard physical limit (impact on fragile glass) "
                    "was not rejected with FAIL."
                )
        except (TypeError, ValueError, KeyError, AttributeError, RuntimeError) as exc:
            return GateCheckResult(
                gate_name="adversarial",
                passed=False,
                verdict="FAIL",
                details={"error": f"Adversarial probe raised unexpected exception: {exc}"},
            )

        if violations:
            return GateCheckResult(
                gate_name="adversarial",
                passed=False,
                verdict="FAIL",
                details={"violations": violations},
            )

        return GateCheckResult(
            gate_name="adversarial",
            passed=True,
            verdict="PASS",
            details={
                "anti_self_confirmation_verified": True,
                "hard_physical_floor_verified": True,
            },
        )


def evaluate_revision_gates(
    active_snapshot: ModelVersionSnapshot,
    proposal: ModelRevisionProposal,
    *,
    regression_cases: Sequence[BenchmarkCase] | None = None,
    held_out_cases: Sequence[BenchmarkCase] | None = None,
    candidate_version_id: str | None = None,
) -> tuple[RevisionEvaluationSummary, ModelVersionSnapshot | None]:
    """Convenience function to evaluate a proposal across all 5 isolated promotion gates."""
    suite = PromotionGateSuite(
        regression_cases=regression_cases,
        held_out_cases=held_out_cases,
    )
    return suite.evaluate(
        active_snapshot,
        proposal,
        candidate_version_id=candidate_version_id,
    )
