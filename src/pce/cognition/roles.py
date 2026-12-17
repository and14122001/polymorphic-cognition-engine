"""Analyst and Explorer roles (B3; agent specs A-01, A-02, A-04).

``AnalystAgent`` decomposes an input concept into concurrent, contextualized
polymorphic ``ConceptState`` interpretations S(c, G) using a built-in
offline domain-knowledge baseline (no network access). Every claim carries
an explicit epistemic status: baseline priors are ``model_generated``,
missing physical data stays an explicit ``unknown``.

``ExplorerAgent`` chains :class:`~pce.cognition.graph.TypedConceptGraph`
with the eight deterministic operators to synthesize goal-conditioned
``Candidate`` records, preserves full lineage, consumes L1 feedback
(``attributions`` / ``suggested_state_patch``) to converge, and guarantees
mechanism-diverse output (diversity is measured by mechanism difference,
not by paraphrase count).
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from pce.cognition.graph import TypedConceptGraph, build_graph_from_states
from pce.core import Candidate, ConceptState, Evidence
from pce.operators.base import Operator, apply_operator
from pce.operators.library import OPERATORS
from pce.schemas.records import EpistemicStatus

__all__ = [
    "BASELINE_KNOWLEDGE",
    "AnalystAgent",
    "ConceptKnowledge",
    "ExplorerAgent",
    "Interpretation",
    "candidate_mechanism_families",
    "mechanism_family",
]

_MODEL_GENERATED = EpistemicStatus.MODEL_GENERATED.value
_UNVERIFIED = EpistemicStatus.UNVERIFIED.value
_KNOWLEDGE_SOURCE = "pce.baseline_knowledge.v1"


# --------------------------------------------------------------------------
# Mechanism families: diversity is measured by mechanism, not paraphrase.
# --------------------------------------------------------------------------

_MECHANISM_FAMILY_ALIASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    # Exact compound families first so generic substrings cannot claim them.
    # Note: "scraping" does not contain "scrape" and "piercing" does not
    # contain "pierce"; aliases use stem forms.
    ("grip_and_apply_force", ("grip_and_apply_force",)),
    ("boundary_extension", ("boundary_extension",)),
    ("recombination", ("recombination",)),
    ("torsion", ("torsion", "torque", "rotate", "rotation", "screw_action", "spin")),
    ("percussion", ("percussion", "impact", "strike", "hammer", "blow")),
    ("prying", ("pry", "lever", "wedge", "crowbar")),
    ("piercing", ("piercing", "pierce", "probe", "puncture", "stab")),
    ("scraping", ("scrap", "abrasion", "rasp")),
    ("cutting", ("cut", "slice", "saw", "chop")),
    ("grip", ("grip", "clamp", "hold")),
    ("compression", ("compress", "squeeze", "press", "push")),
    ("tension", ("pull", "tension", "traction")),
    ("conduction", ("conduct", "thermal", "electrical")),
    ("containment", ("contain", "store", "vessel")),
    ("attraction", ("attract", "magnet", "adhere")),
)


def mechanism_family(mechanism: str) -> str:
    """Normalize a mechanism string to its family id (deterministic)."""
    lowered = mechanism.lower()
    for family, aliases in _MECHANISM_FAMILY_ALIASES:
        if any(alias in lowered for alias in aliases):
            return family
    return lowered.replace(" ", "_")


def candidate_mechanism_families(candidate: Candidate) -> tuple[str, ...]:
    """Sorted unique mechanism families of a candidate's affordances."""
    families = {
        mechanism_family(str(affordance.get("mechanism", "")))
        for affordance in candidate.predicted_affordances
    }
    return tuple(sorted(families))


# --------------------------------------------------------------------------
# Offline domain knowledge baseline (no network; deterministic).
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Interpretation:
    """One contextualized polymorphic reading S(c, G) of a concept."""

    role: str
    context: str
    mechanisms: tuple[str, ...]
    rationale: str


@dataclass(frozen=True)
class ConceptKnowledge:
    """Immutable offline knowledge baseline.

    Every nested record (parts, properties, relations, affordances,
    constraints) is a read-only mapping snapshot, so neither the tuples nor
    their contents can be mutated after construction.
    """

    concept: str
    parts: tuple[Mapping[str, Any], ...]
    properties: tuple[Mapping[str, Any], ...]
    relations: tuple[Mapping[str, Any], ...]
    affordances: tuple[Mapping[str, Any], ...]
    constraints: tuple[Mapping[str, Any], ...]
    unknowns: tuple[str, ...]
    interpretations: tuple[Interpretation, ...]
    canonical_mechanisms: frozenset[str]


def _feature(name: str, kind: str, value: str, role: str, concept: str) -> Mapping[str, Any]:
    return MappingProxyType(
        {
            "name": name,
            "kind": kind,
            "value": value,
            "role": role,
            "source": concept,
            "epistemic_status": _MODEL_GENERATED,
        }
    )


def _affordance(action: str, mechanism: str, source_feature: str, confidence: float) -> Mapping[str, Any]:
    return MappingProxyType(
        {
            "action": action,
            "mechanism": mechanism,
            "source_feature": source_feature,
            "confidence": confidence,
            "epistemic_status": _MODEL_GENERATED,
        }
    )


def _constraint(name: str, description: str) -> Mapping[str, Any]:
    return MappingProxyType({"name": name, "kind": "physical", "description": description})


_SCREWDRIVER = ConceptKnowledge(
    concept="screwdriver",
    parts=(
        _feature("handle", "part", "grip section for hand torque", "torque_interface", "screwdriver"),
        _feature("shaft", "part", "slender rod transmitting torque", "torque_transmission", "screwdriver"),
        _feature("tip", "part", "shaped working end engaging a fastener recess", "fastener_engagement", "screwdriver"),
    ),
    properties=(
        _feature("shaft_stiffness", "property", "shaft resists bending under torsional load", "structural", "screwdriver"),
        _feature("handle_grip", "property", "handle transfers hand force to the shaft", "ergonomic", "screwdriver"),
        _feature("tip_engagement", "property", "tip geometry mates with the fastener recess", "geometric", "screwdriver"),
    ),
    relations=(
        MappingProxyType({"from": "handle", "to": "shaft", "type": "transmits_torque_to"}),
        MappingProxyType({"from": "shaft", "to": "tip", "type": "transmits_torque_to"}),
        MappingProxyType({"from": "tip", "to": "screw_head", "type": "engages"}),
    ),
    affordances=(
        _affordance("rotate_fastener", "torsion", "shaft", 0.95),
        _affordance("apply_axial_pressure", "torsion", "handle", 0.6),
        _affordance("strike_handle", "percussion", "handle", 0.5),
        _affordance("pry_gap", "prying", "tip", 0.45),
        _affordance("probe_slot", "piercing", "tip", 0.4),
        _affordance("scrape_surface", "scraping", "tip", 0.35),
    ),
    constraints=(
        _constraint("shaft_yield_under_torque", "excessive torque may plastically deform the shaft"),
        _constraint("tip_cam_out", "tip may slip out of the fastener recess under high torque"),
        _constraint("insulation_not_guaranteed", "handle insulation for live electrical work is not established"),
        _constraint("handle_slip_under_impact", "smooth handles may slip under impact loading"),
    ),
    unknowns=(
        "actual material and heat treatment of the shaft",
        "shaft diameter and length",
        "tip type and dimensions",
        "electrical insulation rating of the handle",
        "hardness of the target fastener or workpiece",
    ),
    interpretations=(
        Interpretation(
            "canonical_fastener_driver",
            "workshop or repair: driving and removing screws",
            ("torsion",),
            "canonical use: hand torque through shaft into fastener recess",
        ),
        Interpretation(
            "improvised_lever",
            "disassembly: prying panels, lifting lids, loosening wedged parts",
            ("prying",),
            "stiff shaft and shaped tip act as a lever or wedge",
        ),
        Interpretation(
            "impact_tool",
            "seizing conditions: striking the handle to shock loose corroded fasteners",
            ("percussion",),
            "mass of handle and shaft delivers controlled impact energy",
        ),
        Interpretation(
            "precision_probe",
            "electronics and inspection: probing slots, aligning components",
            ("piercing",),
            "slender tip reaches and positions without driving",
        ),
        Interpretation(
            "edge_scraper",
            "finishing: removing paint, adhesive or sealant residue",
            ("scraping",),
            "tip edge abrades surface deposits",
        ),
    ),
    canonical_mechanisms=frozenset({"torsion"}),
)


def _simple_knowledge(
    concept: str,
    parts: tuple[tuple[str, str, str], ...],
    affordances: tuple[tuple[str, str, str, float], ...],
    constraints: tuple[tuple[str, str], ...],
    unknowns: tuple[str, ...],
    interpretations: tuple[Interpretation, ...],
    canonical: frozenset[str],
) -> ConceptKnowledge:
    return ConceptKnowledge(
        concept=concept,
        parts=tuple(_feature(name, "part", value, role, concept) for name, value, role in parts),
        properties=(),
        relations=(),
        affordances=tuple(_affordance(action, mech, src, conf) for action, mech, src, conf in affordances),
        constraints=tuple(_constraint(name, desc) for name, desc in constraints),
        unknowns=unknowns,
        interpretations=interpretations,
        canonical_mechanisms=canonical,
    )


BASELINE_KNOWLEDGE: dict[str, ConceptKnowledge] = {
    "screwdriver": _SCREWDRIVER,
    "lever": _simple_knowledge(
        "lever",
        (("beam", "rigid bar rotating about a fulcrum", "force_arm"),),
        (("amplify_force", "prying", "beam", 0.9), ("pivot_load", "compression", "beam", 0.5)),
        (("beam_bending", "long thin beams may bend before amplifying force"),),
        ("fulcrum placement", "beam material strength"),
        (
            Interpretation("force_amplifier", "lifting and prying heavy loads", ("prying",), "moment arm amplifies hand force"),
            Interpretation("see_saw_linkage", "linkages transmitting motion", ("compression",), "rigid link transmits push"),
        ),
        frozenset({"prying"}),
    ),
    "rod": _simple_knowledge(
        "rod",
        (("shaft_body", "straight slender member", "linear_body"),),
        (
            ("push_column", "compression", "shaft_body", 0.7),
            ("twist", "torsion", "shaft_body", 0.6),
            ("strike", "percussion", "shaft_body", 0.4),
        ),
        (("buckling", "slender rods buckle under compression"),),
        ("rod material", "end geometry"),
        (
            Interpretation("compression_strut", "pushing and propping", ("compression",), "axial load path"),
            Interpretation("impact_striker", "delivering blows", ("percussion",), "mass along the rod delivers impact"),
        ),
        frozenset({"compression"}),
    ),
    "wedge": _simple_knowledge(
        "wedge",
        (("inclined_faces", "two inclined surfaces meeting at an edge", "splitting_face"),),
        (("split", "prying", "inclined_faces", 0.9), ("lift", "compression", "inclined_faces", 0.5)),
        (("surface_friction", "polished wedges slip under load"),),
        ("edge hardness", "material toughness"),
        (
            Interpretation("separator", "splitting and separating materials", ("prying",), "inclined planes convert push into sideways force"),
            Interpretation("lifting_shim", "fine height adjustment", ("compression",), "thin shim takes compressive load"),
        ),
        frozenset({"prying"}),
    ),
    "spring": _simple_knowledge(
        "spring",
        (("coil", "elastic helical body", "energy_body"),),
        (("store_energy", "compression", "coil", 0.9), ("push_back", "compression", "coil", 0.7)),
        (("fatigue", "repeated cycling weakens the spring"),),
        ("spring rate", "free length"),
        (
            Interpretation("energy_storage", "storing and releasing mechanical energy", ("compression",), "elastic deflection stores energy"),
            Interpretation("shock_absorber", "cushioning impacts", ("compression",), "deflection absorbs shock energy"),
        ),
        frozenset({"compression"}),
    ),
    "magnet": _simple_knowledge(
        "magnet",
        (("pole_face", "region of strongest attraction", "field_source"),),
        (("attract_steel", "attraction", "pole_face", 0.9), ("hold_part", "attraction", "pole_face", 0.6)),
        (("field_strength_decay", "holding force drops with gap size"),),
        ("pole strength", "surface coating"),
        (
            Interpretation("holder", "holding ferrous parts hands-free", ("attraction",), "magnetic attraction replaces a clamp"),
            Interpretation("separator", "sorting ferrous from non-ferrous debris", ("attraction",), "selective attraction separates materials"),
        ),
        frozenset({"attraction"}),
    ),
    "container": _simple_knowledge(
        "container",
        (("walls", "enclosing surfaces", "boundary"), ("opening", "access aperture", "access_point")),
        (("hold_liquid", "containment", "walls", 0.9), ("carry", "grip", "walls", 0.6)),
        (("leakage", "porous or cracked walls leak"),),
        ("wall material", "seal integrity"),
        (
            Interpretation("vessel", "holding liquids or granules", ("containment",), "enclosed volume retains contents"),
            Interpretation("carry_box", "transporting items", ("containment",), "confined space protects contents in transit"),
        ),
        frozenset({"containment"}),
    ),
    "blade": _simple_knowledge(
        "blade",
        (("edge", "thin sharpened line", "cutting_line"), ("back", "thick spine", "support")),
        (("slice", "cutting", "edge", 0.9), ("chop", "cutting", "edge", 0.7)),
        (("edge_dulling", "hard targets dull or chip the edge"),),
        ("edge hardness", "handle attachment"),
        (
            Interpretation("cutter", "slicing and chopping", ("cutting",), "concentrated edge pressure exceeds material strength"),
            Interpretation("scraper_bar", "removing material surfaces", ("scraping",), "back and edge abrade deposits"),
        ),
        frozenset({"cutting"}),
    ),
    "hammer": _simple_knowledge(
        "hammer",
        (("head", "massive striking face", "impact_mass"), ("claw", "curved splitter", "grip_interface")),
        (("drive_nail", "percussion", "head", 0.95), ("pull_nail", "tension", "claw", 0.6)),
        (("recoil", "impact rebounds into the hand"),),
        ("head mass", "handle grip"),
        (
            Interpretation("striker", "driving fasteners", ("percussion",), "impulse from head mass"),
            Interpretation("puller", "extracting fasteners", ("tension",), "claw leverages extraction force"),
        ),
        frozenset({"percussion"}),
    ),
}


_GENERIC_INTERPRETATIONS: tuple[Interpretation, ...] = (
    Interpretation(
        "generic_hand_tool",
        "applied by hand to change the state of a target",
        ("compression", "torsion"),
        "generic manual force application",
    ),
    Interpretation(
        "generic_impact_device",
        "used to deliver blows or shocks",
        ("percussion",),
        "generic impulsive loading",
    ),
    Interpretation(
        "generic_lever_element",
        "used to pry, lift or separate",
        ("prying",),
        "generic moment-arm advantage",
    ),
)


def _generic_knowledge(concept: str) -> ConceptKnowledge:
    return ConceptKnowledge(
        concept=concept,
        parts=(
            _feature("body", "part", f"undifferentiated body of {concept}", "main_body", concept),
        ),
        properties=(),
        relations=(),
        affordances=(
            _affordance(f"press_{concept}", "compression", "body", 0.3),
            _affordance(f"turn_{concept}", "torsion", "body", 0.3),
            _affordance(f"strike_{concept}", "percussion", "body", 0.25),
            _affordance(f"pry_with_{concept}", "prying", "body", 0.25),
        ),
        constraints=(
            _constraint(
                "material_unknown",
                "material and geometry are unknown; force limits cannot be established",
            ),
        ),
        unknowns=("material", "geometry", "mass", "surface properties"),
        interpretations=_GENERIC_INTERPRETATIONS,
        canonical_mechanisms=frozenset({"compression"}),
    )


def _goal_terms(goal: Mapping[str, Any]) -> list[str]:
    terms: list[str] = []
    for key in ("task", "description", "goal", "keywords", "target"):
        value = goal.get(key)
        if isinstance(value, str):
            terms.extend(token for token in value.lower().replace("-", " ").split() if len(token) > 2)
        elif isinstance(value, (list, tuple)):
            for item in value:
                if isinstance(item, str):
                    terms.append(item.lower())
    return terms


class AnalystAgent:
    """A-01 Concept Analyst: typed decomposition into polymorphic states."""

    def __init__(self, knowledge: Mapping[str, ConceptKnowledge] | None = None) -> None:
        self._knowledge: dict[str, ConceptKnowledge] = dict(
            knowledge if knowledge is not None else BASELINE_KNOWLEDGE
        )

    def analyze(
        self,
        concept: str,
        context: dict[str, Any],
        goal: dict[str, Any],
        *,
        seed: int = 0,
    ) -> list[ConceptState]:
        """Decompose ``concept`` into concurrent contextualized states S(c, G).

        Deterministic for identical inputs and seed. Baseline claims are
        marked ``model_generated``; missing physical data is listed as an
        explicit unknown, never assumed as fact.
        """
        key = concept.strip().lower()
        knowledge = self._knowledge.get(key)
        if knowledge is None:
            knowledge = _generic_knowledge(key or "unknown_object")
        interpretations = list(knowledge.interpretations)
        terms = _goal_terms(goal)
        interpretations.sort(
            key=lambda item: (
                0 if any(term in item.role or term in item.context for term in terms) else 1,
                item.role,
            )
        )
        rng = random.Random(seed)
        if len(interpretations) > 1:
            rotation = rng.randrange(len(interpretations))
            interpretations = interpretations[rotation:] + interpretations[:rotation]

        states: list[ConceptState] = []
        for interpretation in interpretations:
            concept_id = f"{knowledge.concept}::{interpretation.role}"
            affordances = [
                dict(affordance)
                for affordance in knowledge.affordances
                if mechanism_family(str(affordance["mechanism"])) in interpretation.mechanisms
            ]
            unknowns = list(knowledge.unknowns)
            provenance: list[Evidence] = [
                Evidence(
                    source=_KNOWLEDGE_SOURCE,
                    claim=f"{knowledge.concept} as {interpretation.role}: {interpretation.rationale}",
                    epistemic_status=_MODEL_GENERATED,
                )
            ]
            provenance.extend(
                Evidence(
                    source="pce.analyst.unknowns",
                    claim=f"unknown: {item}",
                    epistemic_status=_UNVERIFIED,
                )
                for item in unknowns
            )
            states.append(
                ConceptState(
                    concept_id=concept_id,
                    features={
                        str(feature["name"]): dict(feature)
                        for feature in (*knowledge.parts, *knowledge.properties)
                    },
                    relations=[dict(relation) for relation in knowledge.relations],
                    affordances=affordances,
                    constraints=[dict(constraint) for constraint in knowledge.constraints],
                    context={
                        "role": interpretation.role,
                        "context": interpretation.context,
                        "active_mechanisms": list(interpretation.mechanisms),
                        "rationale": interpretation.rationale,
                        "input_context": dict(context),
                        "unknowns": unknowns,
                    },
                    goal=dict(goal),
                    provenance=provenance,
                )
            )
        return states


# --------------------------------------------------------------------------
# Explorer + Synthesizer
# --------------------------------------------------------------------------

_SCALE_FACTORS = (0.5, 2.0, 4.0)
_SUBSTITUTES = ("carbon_fiber", "titanium", "hardwood", "abs_plastic")
_TRANSFER_DOMAINS = ("marine_repair", "camping", "laboratory", "household_maintenance")

#: Mechanism families that only mark operator artifacts, not a physical
#: mechanism of the source concept; they rank last in diversity selection.
_ARTIFACT_FAMILIES = frozenset({"boundary_extension", "grip_and_apply_force", "recombination"})


@dataclass(frozen=True)
class _FeedbackDirectives:
    blocked_families: frozenset[str] = frozenset()
    removed_features: frozenset[str] = frozenset()
    notes: tuple[str, ...] = ()


def _collect_feedback_directives(feedback: Mapping[str, Any] | None) -> _FeedbackDirectives:
    if not feedback:
        return _FeedbackDirectives()
    patches: list[Mapping[str, Any]] = []
    patch = feedback.get("suggested_state_patch")
    if isinstance(patch, Mapping):
        patches.append(patch)
    elif isinstance(patch, (list, tuple)):
        patches.extend(item for item in patch if isinstance(item, Mapping))
    attributions = feedback.get("attributions")
    attribution_list = [item for item in attributions if isinstance(item, Mapping)] if isinstance(attributions, (list, tuple)) else []
    for attribution in attribution_list:
        inner = attribution.get("suggested_state_patch")
        if isinstance(inner, Mapping):
            patches.append(inner)
    blocked: set[str] = set()
    removed: set[str] = set()
    notes: list[str] = []
    for entry in patches:
        blocked_items = entry.get("blocked_mechanisms")
        if isinstance(blocked_items, (list, tuple)):
            for item in blocked_items:
                if isinstance(item, str):
                    blocked.add(mechanism_family(item))
        removed_items = entry.get("remove_features")
        if isinstance(removed_items, (list, tuple)):
            for item in removed_items:
                if isinstance(item, str):
                    removed.add(item)
        note = entry.get("note")
        if isinstance(note, str):
            notes.append(note)
    for attribution in attribution_list:
        reason = attribution.get("reason")
        if isinstance(reason, str) and reason:
            notes.append(reason)
    return _FeedbackDirectives(
        blocked_families=frozenset(blocked),
        removed_features=frozenset(removed),
        notes=tuple(notes),
    )


class ExplorerAgent:
    """A-02 Polymorphic Explorer + A-04 Concept Synthesizer.

    Chains the typed concept graph with the deterministic operator library
    and synthesizes goal-conditioned candidates with full lineage. L1
    feedback (``attributions`` with ``suggested_state_patch``, or a bare
    ``suggested_state_patch``) blocks failing mechanisms and removes
    offending features so the next iteration converges.
    """

    def __init__(self, operators: Sequence[Operator] | None = None) -> None:
        self._operators: tuple[Operator, ...] = (
            tuple(operators) if operators is not None else OPERATORS
        )

    def explore_and_synthesize(
        self,
        states: list[ConceptState],
        goal: dict[str, Any],
        *,
        max_candidates: int = 8,
        seed: int = 0,
        feedback: dict[str, Any] | None = None,
    ) -> list[Candidate]:
        """Explore ``states`` under ``goal`` and synthesize candidates."""
        if max_candidates <= 0 or not states:
            return []
        rng = random.Random(seed)
        graph = build_graph_from_states(states)
        terms = _goal_terms(goal)
        directives = _collect_feedback_directives(feedback)

        pool: list[Candidate] = []
        for state in states:
            base = self._base_candidate(state, graph, terms)
            pool.append(base)
            pool.extend(self._operator_derivatives(base, state, graph, rng))

        filtered = [candidate for candidate in pool if self._apply_feedback(candidate, directives)]
        return self._select_diverse(filtered, max_candidates)

    # -- internals ------------------------------------------------------------

    def _base_candidate(self, state: ConceptState, graph: TypedConceptGraph, terms: list[str]) -> Candidate:
        concept_key = state.concept_id.split("::", 1)[0]
        affordances = [dict(affordance) for affordance in state.affordances]
        if terms:
            affordances.sort(
                key=lambda affordance: (
                    0
                    if any(term in str(affordance.get("action", "")) for term in terms)
                    else 1,
                    str(affordance.get("action", "")),
                )
            )
        unknowns = list(state.context.get("unknowns", []))
        return Candidate(
            candidate_id=f"base::{state.concept_id}",
            source_concepts=[concept_key],
            transformation_trace=[],
            inherited_features=[
                dict(feature) for feature in state.features.values() if isinstance(feature, Mapping)
            ],
            predicted_affordances=affordances,
            constraints_checked=[dict(constraint) for constraint in state.constraints],
            uncertainties=[f"unknown: {item}" for item in unknowns],
            status="hypothesis",
        )

    def _operator_contexts(
        self, base: Candidate, state: ConceptState, graph: TypedConceptGraph, rng: random.Random
    ) -> dict[str, dict[str, Any]]:
        partner = self._partner_features(base, state, graph)
        return {
            "DECOMPOSE": {"max_parts": 2},
            "INVERT": {},
            "SCALE": {"scale_factor": rng.choice(_SCALE_FACTORS)},
            "SUBSTITUTE": {"substitute": rng.choice(_SUBSTITUTES)},
            "TRANSFER": {"target_domain": rng.choice(_TRANSFER_DOMAINS)},
            "RELAX_CONSTRAINT": {
                "constraints": [
                    str(entry.get("name", ""))
                    for entry in base.constraints_checked
                    if entry.get("name")
                ]
            },
            "RECOMBINE": {"partner_features": partner},
            "BOUNDARY_SHIFT": {},
        }

    def _partner_features(
        self, base: Candidate, state: ConceptState, graph: TypedConceptGraph
    ) -> list[dict[str, Any]]:
        """Features from a neighbouring interpretation (graph-guided recombination)."""
        concept_key = state.concept_id.split("::", 1)[0]
        start = f"concept:{concept_key}"
        if graph.node(start) is None:
            return []
        for edge in graph.neighbors(start, ["interpreted_as"]):
            state_node = graph.node(edge.target)
            if state_node is None or state_node.node_id == f"state:{state.concept_id}":
                continue
            for feature_edge in graph.neighbors(state_node.node_id, ["has_feature"]):
                feature_node = graph.node(feature_edge.target)
                if feature_node is not None and feature_node.attributes:
                    return [dict(feature_node.attributes)][:1]
        return []

    def _operator_derivatives(
        self, base: Candidate, state: ConceptState, graph: TypedConceptGraph, rng: random.Random
    ) -> list[Candidate]:
        derivatives: list[Candidate] = []
        contexts = self._operator_contexts(base, state, graph, rng)
        for operator in self._operators:
            outcome = apply_operator(
                operator,
                base,
                context=contexts.get(operator.name.value, {}),
                seed=rng.randrange(1_000_000),
            )
            if outcome.accepted and outcome.candidate is not None:
                derivatives.append(outcome.candidate)
        return derivatives

    def _apply_feedback(self, candidate: Candidate, directives: _FeedbackDirectives) -> bool:
        """Apply L1 directives in place; return False if the candidate is void."""
        families = set(candidate_mechanism_families(candidate))
        if families & directives.blocked_families:
            return False
        if directives.removed_features:
            candidate.inherited_features = [
                feature
                for feature in candidate.inherited_features
                if str(feature.get("name", "")) not in directives.removed_features
            ]
            candidate.predicted_affordances = [
                affordance
                for affordance in candidate.predicted_affordances
                if str(affordance.get("source_feature", "")) not in directives.removed_features
            ]
            if not candidate.predicted_affordances:
                return False
            for note in directives.notes:
                candidate.uncertainties.append(f"L1 feedback: {note}")
        return True

    def _select_diverse(self, candidates: list[Candidate], max_candidates: int) -> list[Candidate]:
        groups: dict[tuple[str, ...], list[Candidate]] = {}
        for candidate in candidates:
            signature = candidate_mechanism_families(candidate)
            if not signature:
                continue
            groups.setdefault(signature, []).append(candidate)
        # Prefer groups whose mechanism identity is clear: operator-artifact
        # families (boundary/grip/recombination markers) rank last, then
        # fewer families (sharper mechanism), then lexicographic order.
        ordered_groups = sorted(
            groups.items(),
            key=lambda item: (
                1 if all(f in _ARTIFACT_FAMILIES for f in item[0]) else 0,
                len(item[0]),
                item[0],
            ),
        )
        selected: list[Candidate] = []
        for _signature, members in ordered_groups:
            best = min(
                members,
                key=lambda candidate: (
                    -len(candidate.predicted_affordances),
                    -len(candidate.inherited_features),
                    candidate.candidate_id,
                ),
            )
            selected.append(best)
            if len(selected) >= max_candidates:
                break
        for index, candidate in enumerate(selected):
            candidate.candidate_id = f"cand-{index:04d}"
            if not candidate.transformation_trace:
                candidate.transformation_trace = [
                    {
                        "operator": "DIRECT_STATE",
                        "seed": -1,
                        "input_candidate_id": None,
                        "output_candidate_id": candidate.candidate_id,
                        "note": "candidate taken directly from an analyst state without transformation",
                    }
                ]
        return selected
