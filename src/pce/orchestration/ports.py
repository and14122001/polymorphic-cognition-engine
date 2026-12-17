"""Cross-module role protocols and deterministic offline fallback drivers."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from pce.core import Candidate, ConceptState, Evidence


@runtime_checkable
class AnalystPort(Protocol):
    """Contract for A-01 Concept Analyst role implementations."""

    def analyze(
        self,
        concept: str,
        context: dict[str, Any],
        goal: dict[str, Any],
        *,
        seed: int = 0,
    ) -> list[ConceptState]: ...


@runtime_checkable
class ExplorerPort(Protocol):
    """Contract for A-02/A-04 Explorer & Synthesizer role implementations."""

    def explore_and_synthesize(
        self,
        states: list[ConceptState],
        goal: dict[str, Any],
        *,
        max_candidates: int = 8,
        seed: int = 0,
        feedback: dict[str, Any] | None = None,
    ) -> list[Candidate]: ...


@runtime_checkable
class ValidatorPort(Protocol):
    """Contract for A-05..A-08 Grounding, Critique, and Evaluation pipeline."""

    def validate_and_evaluate(
        self,
        candidates: list[Candidate],
        states: list[ConceptState],
        goal: dict[str, Any],
    ) -> dict[str, Any]: ...


class FallbackAnalystDriver:
    """Deterministic offline AnalystPort implementation for standalone MVP execution."""

    def analyze(
        self,
        concept: str,
        context: dict[str, Any],
        goal: dict[str, Any],
        *,
        seed: int = 0,
    ) -> list[ConceptState]:
        normalized_id = concept.strip().lower().replace(" ", "_") or "unknown_concept"
        if normalized_id == "screwdriver":
            features: dict[str, Any] = {
                "parts": ["insulated_handle", "rigid_steel_shaft", "flat_or_phillips_tip"],
                "material": "hardened_steel_and_polymer",
                "geometry": "elongated_lever_with_narrow_tip",
                "rigidity": "high",
                "electrical_conductivity": "conductive_shaft",
                "seed_marker": seed,
            }
            relations: list[dict[str, Any]] = [
                {"source": "handle", "relation": "transfers_torque_to", "target": "shaft"},
                {"source": "shaft", "relation": "terminates_in", "target": "tip"},
            ]
            affordances: list[dict[str, Any]] = [
                {"action": "rotate_fastener", "mechanism": "axial_torque", "confidence": 0.98},
                {"action": "pry_lid", "mechanism": "first_class_lever", "confidence": 0.82},
                {"action": "probe_narrow_gap", "mechanism": "rigid_extension", "confidence": 0.78},
                {"action": "score_surface", "mechanism": "hard_tip_abrasion", "confidence": 0.70},
            ]
            constraints: list[dict[str, Any]] = [
                {"name": "tip_bending_limit", "type": "mechanical", "severity": "hard"},
                {"name": "conductive_shaft_hazard", "type": "electrical", "severity": "hard"},
            ]
            provenance = [
                Evidence(
                    source="fallback_analyst:structural_prior",
                    claim="Screwdriver consists of grip handle, rigid shaft, and narrow tip.",
                    epistemic_status="inferred",
                ),
                Evidence(
                    source="fallback_analyst:input_context",
                    claim=f"Task context keys provided: {sorted(context.keys())}",
                    epistemic_status="observed",
                ),
            ]
        else:
            features = {
                "parts": [f"{normalized_id}_body", f"{normalized_id}_interface"],
                "material": str(context.get("material", "unspecified")),
                "geometry": str(context.get("geometry", "generic_solid")),
                "rigidity": str(context.get("rigidity", "unknown")),
                "seed_marker": seed,
            }
            relations = [
                {
                    "source": f"{normalized_id}_body",
                    "relation": "supports",
                    "target": f"{normalized_id}_interface",
                }
            ]
            affordances = [
                {
                    "action": f"primary_use_{normalized_id}",
                    "mechanism": "canonical_interaction",
                    "confidence": 0.75,
                },
                {
                    "action": f"repurpose_{normalized_id}_as_spacer",
                    "mechanism": "geometric_separation",
                    "confidence": 0.55,
                },
                {
                    "action": f"repurpose_{normalized_id}_as_lever",
                    "mechanism": "mechanical_advantage",
                    "confidence": 0.50,
                },
            ]
            constraints = [
                {"name": "structural_integrity", "type": "mechanical", "severity": "hard"},
            ]
            provenance = [
                Evidence(
                    source="fallback_analyst:generic_decomposition",
                    claim=f"Generic structural decomposition generated for {normalized_id}.",
                    epistemic_status="inferred",
                )
            ]

        return [
            ConceptState(
                concept_id=normalized_id,
                features=features,
                relations=relations,
                affordances=affordances,
                constraints=constraints,
                context=dict(context),
                goal=dict(goal),
                provenance=provenance,
            )
        ]


class FallbackExplorerDriver:
    """Deterministic offline ExplorerPort implementation supporting RCFE L1 feedback."""

    def explore_and_synthesize(
        self,
        states: list[ConceptState],
        goal: dict[str, Any],
        *,
        max_candidates: int = 8,
        seed: int = 0,
        feedback: dict[str, Any] | None = None,
    ) -> list[Candidate]:
        if max_candidates < 1 or not states:
            return []

        primary = states[0]
        iteration_id = int(feedback.get("iteration_id", 0)) if feedback else 0
        rejected_ids = {
            str(item.get("candidate_id", ""))
            for item in (feedback.get("rejected_candidates", []) if feedback else [])
        }
        requires_insulation = bool(goal.get("require_insulation", False)) or bool(
            primary.features.get("insulation_sleeve_added", False)
        )
        target_task = str(goal.get("objective", "alternative_use"))

        candidates: list[Candidate] = []

        if feedback is None:
            templates: list[tuple[str, str, str, dict[str, Any], list[str]]] = [
                (
                    "lever_pry",
                    "TRANSFER",
                    "first_class_lever",
                    {
                        "action": "pry_or_lift_component",
                        "mechanism": "first_class_lever",
                        "goal_alignment": target_task,
                    },
                    ["exact_load_limit_unmeasured"],
                ),
                (
                    "gap_probe",
                    "DECOMPOSE",
                    "rigid_extension_probe",
                    {
                        "action": "probe_narrow_channel",
                        "mechanism": "rigid_extension_probe",
                        "goal_alignment": target_task,
                    },
                    ["gap_clearance_tolerance_unverified"],
                ),
                (
                    "wedge_spacer",
                    "RECOMBINE",
                    "tapered_wedge_retention",
                    {
                        "action": "hold_temporary_gap",
                        "mechanism": "tapered_wedge_retention",
                        "goal_alignment": target_task,
                    },
                    ["surface_friction_coefficient_unknown"],
                ),
            ]
        else:
            # RCFE L1 re-exploration: synthesize distinct mechanisms using patched state.
            patched_features = sorted(primary.features.keys())
            templates = [
                (
                    f"rcfe_iter{iteration_id}_insulated_probe",
                    "SUBSTITUTE",
                    "insulated_non_conductive_probe",
                    {
                        "action": "safe_insulated_probing",
                        "mechanism": "insulated_non_conductive_probe",
                        "goal_alignment": target_task,
                        "insulated": requires_insulation
                        or primary.features.get("electrical_conductivity") == "insulated",
                        "patched_features": patched_features,
                    },
                    [],
                ),
                (
                    f"rcfe_iter{iteration_id}_bounded_lever",
                    "SCALE",
                    "load_limited_fulcrum_lever",
                    {
                        "action": "controlled_low_force_prying",
                        "mechanism": "load_limited_fulcrum_lever",
                        "goal_alignment": target_task,
                        "insulated": requires_insulation
                        or primary.features.get("electrical_conductivity") == "insulated",
                        "patched_features": patched_features,
                    },
                    [],
                ),
            ]

        for idx, (slug, operator, mechanism, affordance, uncertainties) in enumerate(templates):
            if len(candidates) >= max_candidates:
                break
            cand_id = f"{primary.concept_id}_{slug}_s{seed}_i{iteration_id}_{idx}"
            if cand_id in rejected_ids:
                continue
            candidates.append(
                Candidate(
                    candidate_id=cand_id,
                    source_concepts=[primary.concept_id],
                    transformation_trace=[
                        {
                            "operator": operator,
                            "mechanism": mechanism,
                            "iteration_id": iteration_id,
                            "seed": seed,
                        }
                    ],
                    inherited_features=[
                        {
                            "source": primary.concept_id,
                            "feature": "geometry",
                            "value": primary.features.get("geometry", "generic_solid"),
                        },
                        {
                            "source": primary.concept_id,
                            "feature": "electrical_conductivity",
                            "value": primary.features.get("electrical_conductivity", "unknown"),
                        },
                    ],
                    predicted_affordances=[affordance],
                    constraints_checked=[],
                    uncertainties=list(uncertainties),
                    status="hypothesis",
                )
            )

        return candidates


class FallbackValidatorDriver:
    """Deterministic offline ValidatorPort enforcing PASS / FAIL / UNKNOWN semantics."""

    def validate_and_evaluate(
        self,
        candidates: list[Candidate],
        states: list[ConceptState],
        goal: dict[str, Any],
    ) -> dict[str, Any]:
        require_insulation = bool(goal.get("require_insulation", False))
        require_verified_evidence = bool(goal.get("require_verified_evidence", False))

        primary_features = states[0].features if states else {}
        state_is_insulated = (
            primary_features.get("electrical_conductivity") == "insulated"
            or bool(primary_features.get("insulation_sleeve_added", False))
        )

        candidate_reports: list[dict[str, Any]] = []
        attributions: list[dict[str, Any]] = []
        rejected_candidates: list[dict[str, Any]] = []

        pass_count = 0
        fail_count = 0
        unknown_count = 0

        for candidate in candidates:
            checks: list[dict[str, Any]] = []
            cand_failed = False
            cand_unknown = False

            # Check 1: Electrical insulation hard constraint if requested by goal.
            if require_insulation:
                affordance_insulated = any(
                    bool(aff.get("insulated", False)) for aff in candidate.predicted_affordances
                )
                if state_is_insulated or affordance_insulated:
                    checks.append(
                        {"constraint": "electrical_insulation", "verdict": "PASS", "severity": "hard"}
                    )
                else:
                    cand_failed = True
                    checks.append(
                        {"constraint": "electrical_insulation", "verdict": "FAIL", "severity": "hard"}
                    )
            else:
                checks.append(
                    {"constraint": "structural_feasibility", "verdict": "PASS", "severity": "hard"}
                )

            # Check 2: External/verified evidence requirement (triggers UNKNOWN if missing).
            if require_verified_evidence:
                has_verified = any(
                    ev.epistemic_status == "measured"
                    for st in states
                    for ev in st.provenance
                )
                if not has_verified:
                    cand_unknown = True
                    checks.append(
                        {
                            "constraint": "independent_measured_evidence",
                            "verdict": "UNKNOWN",
                            "severity": "hard",
                        }
                    )
                else:
                    checks.append(
                        {
                            "constraint": "independent_measured_evidence",
                            "verdict": "PASS",
                            "severity": "hard",
                        }
                    )

            if cand_failed:
                verdict = "FAIL"
                status = "rejected"
                fail_count += 1
                critique = (
                    "Candidate violates hard electrical_insulation constraint on conductive shaft."
                )
                eval_vector = {
                    "novelty": 0.6,
                    "goal_relevance": 0.5,
                    "feasibility": 0.1,
                    "safety": 0.0,
                }
                attributions.append(
                    {
                        "candidate_id": candidate.candidate_id,
                        "category": "constraint_violation",
                        "reason": critique,
                        "suggested_state_patch": {
                            "features": {
                                "electrical_conductivity": "insulated",
                                "insulation_sleeve_added": True,
                            }
                        },
                    }
                )
                rejected_candidates.append(
                    {
                        "candidate_id": candidate.candidate_id,
                        "reason": critique,
                    }
                )
            elif cand_unknown:
                verdict = "UNKNOWN"
                status = "hypothesis"
                unknown_count += 1
                critique = "Independent measured evidence is missing; cannot confirm feasibility."
                eval_vector = {
                    "novelty": 0.65,
                    "goal_relevance": 0.7,
                    "feasibility": 0.5,
                    "safety": 0.5,
                }
            else:
                verdict = "PASS"
                status = "feasible"
                pass_count += 1
                critique = "Candidate satisfies declared constraints with disclosed uncertainties."
                eval_vector = {
                    "novelty": 0.72,
                    "goal_relevance": 0.85,
                    "feasibility": 0.88,
                    "safety": 0.92,
                }

            candidate_reports.append(
                {
                    "candidate_id": candidate.candidate_id,
                    "verdict": verdict,
                    "status": status,
                    "constraint_checks": checks,
                    "critique": critique,
                    "evaluation_vector": eval_vector,
                }
            )

        if not candidates:
            overall_verdict = "UNKNOWN"
            requires_revision = False
        elif pass_count > 0 and fail_count == 0 and unknown_count == 0:
            overall_verdict = "PASS"
            requires_revision = False
        elif fail_count > 0 and pass_count == 0:
            overall_verdict = "FAIL"
            requires_revision = True
        elif unknown_count > 0 and fail_count == 0:
            overall_verdict = "UNKNOWN"
            requires_revision = False
        elif pass_count > 0:
            overall_verdict = "PASS"
            requires_revision = False
        else:
            overall_verdict = "FAIL"
            requires_revision = True

        return {
            "overall_verdict": overall_verdict,
            "requires_revision": requires_revision,
            "candidate_reports": candidate_reports,
            "attributions": attributions,
            "rejected_candidates": rejected_candidates,
        }
