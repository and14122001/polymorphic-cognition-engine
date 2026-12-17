"""The eight deterministic A-03 transformation operators (B2).

Each operator is a declarative :class:`~pce.operators.base.Operator` with a
pure transform. Feature convention::

    {"name": str, "kind": str, "value": str, "role": str,
     "source": str, "epistemic_status": str}

Affordance convention::

    {"action": str, "mechanism": str, "source_feature": str,
     "confidence": float, "epistemic_status": str}

Transforms only add structure (never remove inherited features or
affordances) and derive every new name deterministically from the input,
so identical input plus identical seed always yields identical output.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from pce.core import Candidate
from pce.operators.base import (
    Invariant,
    Operator,
    OperatorName,
    Precondition,
    affordances_never_removed,
    derive_candidate_id,
    features_bag,
    features_never_removed,
    source_concepts_preserved,
)

__all__ = [
    "BOUNDARY_SHIFT",
    "DECOMPOSE",
    "INVERT",
    "OPERATORS",
    "RECOMBINE",
    "RELAX_CONSTRAINT",
    "SCALE",
    "SUBSTITUTE",
    "TRANSFER",
    "get_operator",
]

_MODEL_GENERATED = "model_generated"


def _feature(
    name: str,
    kind: str,
    value: str,
    role: str,
    source: str,
    epistemic_status: str = _MODEL_GENERATED,
) -> dict[str, Any]:
    return {
        "name": name,
        "kind": kind,
        "value": value,
        "role": role,
        "source": source,
        "epistemic_status": epistemic_status,
    }


def _affordance(
    action: str,
    mechanism: str,
    source_feature: str,
    confidence: float = 0.4,
    epistemic_status: str = _MODEL_GENERATED,
) -> dict[str, Any]:
    return {
        "action": action,
        "mechanism": mechanism,
        "source_feature": source_feature,
        "confidence": confidence,
        "epistemic_status": epistemic_status,
    }


def _concept_of(candidate: Candidate) -> str:
    return candidate.source_concepts[0] if candidate.source_concepts else "unknown"


def _has_features(candidate: Candidate, _context: Mapping[str, Any]) -> bool:
    return len(candidate.inherited_features) > 0


def _has_affordances(candidate: Candidate, _context: Mapping[str, Any]) -> bool:
    return len(candidate.predicted_affordances) > 0


_INVARIANT_SOURCE_CONCEPTS = Invariant(
    "source_concepts_preserved",
    "all source concepts of the input candidate remain in the output",
    source_concepts_preserved,
)
_INVARIANT_FEATURES = Invariant(
    "features_never_removed",
    "inherited features are never dropped by a transformation",
    features_never_removed,
)
_INVARIANT_AFFORDANCES = Invariant(
    "affordances_never_removed",
    "predicted affordances are never dropped by a transformation",
    affordances_never_removed,
)

_COMMON_INVARIANTS = (_INVARIANT_SOURCE_CONCEPTS, _INVARIANT_FEATURES, _INVARIANT_AFFORDANCES)


def _new_candidate(candidate: Candidate, operator: OperatorName, context: Mapping[str, Any]) -> Candidate:
    return Candidate(
        candidate_id=derive_candidate_id(candidate.candidate_id, operator, context),
        source_concepts=list(candidate.source_concepts),
        transformation_trace=[],
        inherited_features=list(candidate.inherited_features),
        predicted_affordances=list(candidate.predicted_affordances),
        constraints_checked=list(candidate.constraints_checked),
        uncertainties=list(candidate.uncertainties),
        status=candidate.status,
    )


# ---------------------------------------------------------------- DECOMPOSE


def _decompose_transform(
    candidate: Candidate, context: Mapping[str, Any], _seed: int
) -> Candidate:
    out = _new_candidate(candidate, OperatorName.DECOMPOSE, context)
    concept = _concept_of(candidate)
    max_parts = int(context.get("max_parts", 3))
    for feature in candidate.inherited_features[:max_parts]:
        name = str(feature.get("name", "unknown"))
        out.inherited_features.append(
            _feature(
                f"{name}::component",
                "part",
                f"sub-component isolated from {name}",
                f"component_of_{name}",
                concept,
            )
        )
        out.predicted_affordances.append(
            _affordance(
                f"isolate_and_manipulate_{name}",
                "grip_and_apply_force",
                name,
                confidence=0.4,
            )
        )
    out.uncertainties.append("part-level behavior may differ from the assembled whole")
    return out


DECOMPOSE = Operator(
    name=OperatorName.DECOMPOSE,
    summary="split the whole into parts / subsystems with part-level affordances",
    preconditions=(
        Precondition("has_features", "candidate must expose at least one feature", _has_features),
    ),
    changed_fields=("inherited_features", "predicted_affordances", "uncertainties"),
    invariants=_COMMON_INVARIANTS,
    new_hypotheses=(
        "isolated parts expose part-level affordances distinct from the assembled whole",
    ),
    constraints_to_recheck=("part geometry fit", "connection strength", "assembly reversibility"),
    transform=_decompose_transform,
)


# -------------------------------------------------------------------- INVERT

_INVERSION_MAP = {
    "push": "pull",
    "pull": "push",
    "rotate": "counter_rotate",
    "counter_rotate": "rotate",
    "secure": "release",
    "release": "secure",
    "insert": "extract",
    "extract": "insert",
    "strike": "absorb_impact",
    "absorb_impact": "strike",
    "heat": "cool",
    "cool": "heat",
    "apply_torque": "absorb_torque",
    "absorb_torque": "apply_torque",
}


def _invert_action(action: str) -> str:
    lowered = action.lower()
    for key, value in _INVERSION_MAP.items():
        if lowered == key or lowered.startswith(key + "_") or lowered.endswith("_" + key):
            return lowered.replace(key, value, 1)
    return f"invert_{lowered}"


def _invert_transform(candidate: Candidate, context: Mapping[str, Any], _seed: int) -> Candidate:
    out = _new_candidate(candidate, OperatorName.INVERT, context)
    for affordance in candidate.predicted_affordances[:3]:
        action = str(affordance.get("action", "act"))
        mechanism = str(affordance.get("mechanism", "unknown"))
        out.predicted_affordances.append(
            _affordance(
                _invert_action(action),
                f"inverted_{mechanism}",
                str(affordance.get("source_feature", "unknown")),
                confidence=0.3,
            )
        )
    out.uncertainties.append("reversed action direction may not be physically realizable")
    return out


INVERT = Operator(
    name=OperatorName.INVERT,
    summary="reverse a function, flow, role or action direction",
    preconditions=(
        Precondition(
            "has_affordances",
            "candidate must expose at least one affordance to invert",
            _has_affordances,
        ),
    ),
    changed_fields=("predicted_affordances", "uncertainties"),
    invariants=_COMMON_INVARIANTS,
    new_hypotheses=(
        "the reversed action direction yields a viable alternative use",
    ),
    constraints_to_recheck=("force direction feasibility", "reaction forces", "stability under reversal"),
    transform=_invert_transform,
)


# --------------------------------------------------------------------- SCALE


def _scale_factor_valid(candidate: Candidate, context: Mapping[str, Any]) -> bool:
    if "scale_factor" not in context:
        return True
    try:
        factor = float(context["scale_factor"])
    except (TypeError, ValueError):
        return False
    return math.isfinite(factor) and factor > 0.0


def _scale_transform(candidate: Candidate, context: Mapping[str, Any], _seed: int) -> Candidate:
    out = _new_candidate(candidate, OperatorName.SCALE, context)
    concept = _concept_of(candidate)
    factor = float(context.get("scale_factor", 2.0))
    for feature in candidate.inherited_features[:2]:
        name = str(feature.get("name", "unknown"))
        out.inherited_features.append(
            _feature(
                f"{name}::scaled_x{factor:g}",
                "property",
                f"{name} rescaled by factor {factor:g}",
                "scaled_variant",
                concept,
            )
        )
    for affordance in candidate.predicted_affordances[:2]:
        out.predicted_affordances.append(
            _affordance(
                f"rescaled_{affordance.get('action', 'act')}",
                f"scaled_{affordance.get('mechanism', 'unknown')}",
                str(affordance.get("source_feature", "unknown")),
                confidence=0.3,
            )
        )
    out.uncertainties.append(
        "square-cube law: geometric scaling does not scale strength or stiffness linearly"
    )
    return out


SCALE = Operator(
    name=OperatorName.SCALE,
    summary="change scale while declaring preserved invariants",
    preconditions=(
        Precondition("has_features", "candidate must expose at least one feature", _has_features),
        Precondition(
            "scale_factor_positive",
            "context scale_factor, when given, must be a positive finite number",
            _scale_factor_valid,
        ),
    ),
    changed_fields=("inherited_features", "predicted_affordances", "uncertainties"),
    invariants=_COMMON_INVARIANTS,
    new_hypotheses=(
        "the rescaled variant preserves the target behavior at the new scale",
    ),
    constraints_to_recheck=("strength scaling", "stability", "mass and inertia", "ergonomics"),
    transform=_scale_transform,
)


# ---------------------------------------------------------------- SUBSTITUTE


def _substitute_provided(candidate: Candidate, context: Mapping[str, Any]) -> bool:
    return "substitute" in context


def _substitute_material(context: Mapping[str, Any]) -> str:
    substitute = context["substitute"]
    if isinstance(substitute, Mapping):
        return str(substitute.get("material", "unknown_material"))
    return str(substitute)


def _substitute_transform(candidate: Candidate, context: Mapping[str, Any], _seed: int) -> Candidate:
    out = _new_candidate(candidate, OperatorName.SUBSTITUTE, context)
    concept = _concept_of(candidate)
    material = _substitute_material(context)
    slug = material.lower().replace(" ", "_")
    out.inherited_features.append(
        _feature(
            f"material::{slug}",
            "property",
            f"component replaced with {material}",
            "substituted_material",
            concept,
        )
    )
    for affordance in candidate.predicted_affordances[:2]:
        out.predicted_affordances.append(
            _affordance(
                f"operate_with_{slug}_{affordance.get('action', 'act')}",
                str(affordance.get("mechanism", "unknown")),
                f"material::{slug}",
                confidence=0.3,
            )
        )
    out.uncertainties.append(
        f"substitute material '{material}' properties (stiffness, density, ductility) unverified"
    )
    return out


SUBSTITUTE = Operator(
    name=OperatorName.SUBSTITUTE,
    summary="replace a material or component while retaining target behavior assumptions",
    preconditions=(
        Precondition(
            "substitute_provided",
            "context must provide the substitute material ('substitute')",
            _substitute_provided,
        ),
    ),
    changed_fields=("inherited_features", "predicted_affordances", "uncertainties"),
    invariants=_COMMON_INVARIANTS,
    new_hypotheses=(
        "the substituted material retains the target behavior under the goal constraints",
    ),
    constraints_to_recheck=("material strength", "chemical compatibility", "cost and availability"),
    transform=_substitute_transform,
)


# ------------------------------------------------------------------ TRANSFER

_DEFAULT_TRANSFER_FAMILIES = {
    "torsion": "screw_action",
    "percussion": "impact_blow",
    "prying": "lever_action",
    "piercing": "puncture_action",
    "scraping": "abrasion",
}


def _target_domain_provided(candidate: Candidate, context: Mapping[str, Any]) -> bool:
    domain = context.get("target_domain")
    return isinstance(domain, str) and bool(domain.strip())


def _transfer_transform(candidate: Candidate, context: Mapping[str, Any], _seed: int) -> Candidate:
    out = _new_candidate(candidate, OperatorName.TRANSFER, context)
    domain = str(context["target_domain"]).strip()
    mapping = context.get("transfer_mapping")
    mapping = dict(mapping) if isinstance(mapping, Mapping) else {}
    for affordance in candidate.predicted_affordances[:3]:
        mechanism = str(affordance.get("mechanism", "unknown"))
        new_mechanism = mapping.get(mechanism) or _DEFAULT_TRANSFER_FAMILIES.get(
            mechanism, f"{domain}_analogue_of_{mechanism}"
        )
        out.predicted_affordances.append(
            _affordance(
                str(affordance.get("action", "act")),
                str(new_mechanism),
                str(affordance.get("source_feature", "unknown")),
                confidence=0.35,
            )
        )
        out.inherited_features.append(
            _feature(
                f"transfer::{domain}::{mechanism}",
                "relation",
                f"mechanism '{mechanism}' mapped into domain '{domain}'",
                "cross_domain_mapping",
                domain,
            )
        )
    out.uncertainties.append(f"analogy to domain '{domain}' may not preserve force/energy budgets")
    return out


TRANSFER = Operator(
    name=OperatorName.TRANSFER,
    summary="map a relation or mechanism from another domain",
    preconditions=(
        Precondition(
            "target_domain_provided",
            "context must provide a non-empty 'target_domain' string",
            _target_domain_provided,
        ),
    ),
    changed_fields=("inherited_features", "predicted_affordances", "uncertainties"),
    invariants=_COMMON_INVARIANTS,
    new_hypotheses=(
        "the mapped mechanism operates equivalently in the target domain",
    ),
    constraints_to_recheck=("domain compatibility", "force and energy budget", "scale match"),
    transform=_transfer_transform,
)


# ----------------------------------------------------------- RELAX_CONSTRAINT


def _constraints_available(candidate: Candidate, context: Mapping[str, Any]) -> bool:
    return bool(candidate.constraints_checked) or "constraints" in context


def _constraint_names(candidate: Candidate, context: Mapping[str, Any]) -> list[str]:
    names: list[str] = []
    for entry in candidate.constraints_checked:
        if isinstance(entry, Mapping) and entry.get("name"):
            names.append(str(entry["name"]))
    provided = context.get("constraints", [])
    if isinstance(provided, (list, tuple)):
        for entry in provided:
            if isinstance(entry, Mapping) and entry.get("name"):
                names.append(str(entry["name"]))
            elif isinstance(entry, str):
                names.append(entry)
    seen: set[str] = set()
    unique: list[str] = []
    for name in names:
        if name not in seen:
            seen.add(name)
            unique.append(name)
    return unique


def _relax_transform(candidate: Candidate, context: Mapping[str, Any], _seed: int) -> Candidate:
    out = _new_candidate(candidate, OperatorName.RELAX_CONSTRAINT, context)
    for name in sorted(set(_constraint_names(candidate, context)))[:3]:
        out.constraints_checked.append(
            {"name": name, "relaxed": True, "restoration_required": True}
        )
        out.uncertainties.append(
            f"assumption '{name}' temporarily relaxed; the real constraint must be "
            "reinstated before acceptance"
        )
    return out


RELAX_CONSTRAINT = Operator(
    name=OperatorName.RELAX_CONSTRAINT,
    summary="temporarily remove one assumption, then reintroduce reality checks",
    preconditions=(
        Precondition(
            "constraints_available",
            "candidate or context must expose at least one constraint",
            _constraints_available,
        ),
    ),
    changed_fields=("constraints_checked", "uncertainties"),
    invariants=(
        _INVARIANT_SOURCE_CONCEPTS,
        _INVARIANT_FEATURES,
        _INVARIANT_AFFORDANCES,
        Invariant(
            "constraints_never_removed",
            "existing constraint records are never dropped",
            lambda before, after: set(features_bag(before.constraints_checked))
            <= set(features_bag(after.constraints_checked)),
        ),
    ),
    new_hypotheses=(
        "a candidate infeasible under the assumption may become viable once it is relaxed",
    ),
    constraints_to_recheck=("every relaxed assumption must be reinstated",),
    transform=_relax_transform,
)


# ----------------------------------------------------------------- RECOMBINE


def _recombine_material_available(candidate: Candidate, context: Mapping[str, Any]) -> bool:
    partners = context.get("partner_features", [])
    partner_count = len(partners) if isinstance(partners, (list, tuple)) else 0
    return len(candidate.inherited_features) + partner_count >= 2


def _recombine_transform(candidate: Candidate, context: Mapping[str, Any], _seed: int) -> Candidate:
    out = _new_candidate(candidate, OperatorName.RECOMBINE, context)
    concept = _concept_of(candidate)
    partners = context.get("partner_features", [])
    partners = list(partners) if isinstance(partners, (list, tuple)) else []
    own = list(candidate.inherited_features)
    first = own[0] if own else (partners[0] if partners else {"name": "unknown"})
    second = partners[0] if partners else (own[1] if len(own) > 1 else {"name": "unknown"})
    first_name = str(first.get("name", "unknown"))
    second_name = str(second.get("name", "unknown"))
    out.inherited_features.append(
        _feature(
            f"{first_name}+{second_name}",
            "composite",
            f"recombined feature {first_name} with {second_name}",
            "composite_mechanism",
            concept,
        )
    )
    out.predicted_affordances.append(
        _affordance(
            f"combine_{first_name}_with_{second_name}",
            "recombination",
            f"{first_name}+{second_name}",
            confidence=0.35,
        )
    )
    out.uncertainties.append(
        "compatibility of recombined features is unverified; conflicting assumptions "
        "must be surfaced explicitly"
    )
    return out


RECOMBINE = Operator(
    name=OperatorName.RECOMBINE,
    summary="compose compatible parts, roles or features",
    preconditions=(
        Precondition(
            "recombine_material_available",
            "at least two features must be available (candidate plus context "
            "'partner_features')",
            _recombine_material_available,
        ),
    ),
    changed_fields=("inherited_features", "predicted_affordances", "uncertainties"),
    invariants=_COMMON_INVARIANTS,
    new_hypotheses=(
        "the composite exposes an affordance neither component had alone",
    ),
    constraints_to_recheck=("interface compatibility", "load path through the composite"),
    transform=_recombine_transform,
)


# ------------------------------------------------------------- BOUNDARY_SHIFT


def _boundary_transform(candidate: Candidate, context: Mapping[str, Any], _seed: int) -> Candidate:
    out = _new_candidate(candidate, OperatorName.BOUNDARY_SHIFT, context)
    concept = _concept_of(candidate)
    out.inherited_features.append(
        _feature(
            f"{concept}::system_boundary",
            "system_boundary",
            f"treat {concept} as a component of a larger system, not a standalone tool",
            "boundary_shift",
            concept,
        )
    )
    out.predicted_affordances.append(
        _affordance(
            f"integrate_{concept}_into_larger_system",
            "boundary_extension",
            f"{concept}::system_boundary",
            confidence=0.35,
        )
    )
    out.uncertainties.append(
        "boundary shift changes which constraints apply; environment constraints may dominate"
    )
    return out


BOUNDARY_SHIFT = Operator(
    name=OperatorName.BOUNDARY_SHIFT,
    summary="change what counts as the object or system boundary",
    preconditions=(
        Precondition("has_features", "candidate must expose at least one feature", _has_features),
    ),
    changed_fields=("inherited_features", "predicted_affordances", "uncertainties"),
    invariants=_COMMON_INVARIANTS,
    new_hypotheses=(
        "re-drawing the system boundary reveals roles invisible at the old boundary",
    ),
    constraints_to_recheck=("environment constraints", "interface to the larger system"),
    transform=_boundary_transform,
)


OPERATORS: tuple[Operator, ...] = (
    DECOMPOSE,
    INVERT,
    SCALE,
    SUBSTITUTE,
    TRANSFER,
    RELAX_CONSTRAINT,
    RECOMBINE,
    BOUNDARY_SHIFT,
)

_OPERATOR_BY_NAME: dict[str, Operator] = {operator.name.value: operator for operator in OPERATORS}


def get_operator(name: str | OperatorName) -> Operator:
    """Look up an operator by its declared name."""
    key = name.value if isinstance(name, OperatorName) else str(name)
    if key not in _OPERATOR_BY_NAME:
        raise KeyError(f"unknown operator: {key}")
    return _OPERATOR_BY_NAME[key]
