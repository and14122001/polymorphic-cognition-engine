"""Tests for B3 (cognition: graph, Analyst, Explorer) and B4 (validation).

Covers: graph exploration reproducibility, exact agent method signatures,
polymorphic analysis output, >=2 mechanistically distinct candidates for the
screwdriver benchmark task, L1 feedback convergence, the exact validator
report contract, the anti-self-confirmation rule (model_generated /
unverified evidence can never yield PASS) and hard-limit FAIL candidates
staying rejected no matter how novel they are.
"""

import inspect
from collections.abc import Mapping
from typing import Any

import pytest  # type: ignore[import-not-found]

from pce.cognition import (
    BASELINE_KNOWLEDGE,
    AnalystAgent,
    ExplorerAgent,
    NodeKind,
    TypedConceptGraph,
    build_graph_from_states,
    candidate_mechanism_families,
)
from pce.core import Candidate
from pce.operators import DECOMPOSE, apply_operator
from pce.schemas import EVALUATION_DIMENSIONS, ErrorCategory
from pce.validation import ValidatorPipeline

SCREWDRIVER_GOAL = {
    "task": "explore alternative uses of a screwdriver under workshop constraints",
    "constraints": [
        {
            "name": "shaft_yield_under_torque",
            "description": "applied torque must not permanently deform the shaft",
            "hard": True,
        }
    ],
}


def _affordance(action: str, mechanism: str, confidence: float = 0.5) -> dict[str, object]:
    return {
        "action": action,
        "mechanism": mechanism,
        "source_feature": "body",
        "confidence": confidence,
        "epistemic_status": "model_generated",
    }


def _candidate(candidate_id: str, affordances: list[dict[str, object]]) -> Candidate:
    return Candidate(
        candidate_id=candidate_id,
        source_concepts=["widget"],
        inherited_features=[
            {
                "name": "body",
                "kind": "part",
                "value": "undifferentiated body",
                "role": "main_body",
                "source": "widget",
                "epistemic_status": "model_generated",
            }
        ],
        predicted_affordances=affordances,
        uncertainties=["unknown: material"],
    )


def _states(seed: int = 7) -> list:
    return AnalystAgent().analyze("screwdriver", {"environment": "workshop"}, SCREWDRIVER_GOAL, seed=seed)


# ------------------------------------------------------- B3: graph contract


def test_graph_exploration_is_reproducible_for_fixed_seed():
    graph = build_graph_from_states(_states())
    start = "concept:screwdriver"
    assert graph.seeded_walk(start, 6, seed=3) == graph.seeded_walk(start, 6, seed=3)
    assert graph.random_walks(start, 4, 5, seed=11) == graph.random_walks(start, 4, 5, seed=11)
    paths = graph.beam_search(start, ["torsion"], width=3, max_depth=4, seed=5)
    assert paths == graph.beam_search(start, ["torsion"], width=3, max_depth=4, seed=5)
    assert paths and paths[0][0] == start


def test_graph_from_states_is_typed():
    graph = build_graph_from_states(_states())
    state_node = graph.node("state:screwdriver::canonical_fastener_driver")
    assert state_node is not None
    relations = {edge.relation for edge in graph.neighbors(state_node.node_id)}
    assert {"has_feature", "has_affordance", "constrained_by"} <= relations
    torsion_nodes = [
        node
        for node in graph.nodes_of_kind(NodeKind.AFFORDANCE)
        if node.attributes.get("mechanism") == "torsion"
    ]
    assert torsion_nodes


# ---------------------------------------------------- B3: analyst contract


def test_analyze_signature_is_exact():
    parameters = inspect.signature(AnalystAgent.analyze).parameters
    assert list(parameters) == ["self", "concept", "context", "goal", "seed"]
    assert parameters["seed"].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameters["seed"].default == 0


def test_explore_and_synthesize_signature_is_exact():
    parameters = inspect.signature(ExplorerAgent.explore_and_synthesize).parameters
    assert list(parameters) == ["self", "states", "goal", "max_candidates", "seed", "feedback"]
    assert parameters["max_candidates"].default == 8
    assert parameters["seed"].default == 0
    assert parameters["feedback"].default is None


def test_analyze_produces_polymorphic_states_with_epistemic_separation():
    states = _states()
    assert len(states) >= 4  # the screwdriver baseline carries five readings
    assert len({state.concept_id for state in states}) == len(states)
    for state in states:
        assert state.features and state.constraints and state.affordances
        assert state.context["unknowns"]  # explicit unknowns are never hidden
        statuses = {evidence.epistemic_status for evidence in state.provenance}
        assert "model_generated" in statuses
        assert "unverified" in statuses
        # offline priors are never silently promoted to measured facts
        assert "measured" not in statuses
        assert "external_source" not in statuses
        for affordance in state.affordances:
            assert affordance["epistemic_status"] == "model_generated"


def test_analyze_deterministic_and_generic_fallback():
    goal = {"task": "repurpose an unknown widget"}
    first = AnalystAgent().analyze("flux capacitor", {}, goal, seed=2)
    second = AnalystAgent().analyze("flux capacitor", {}, goal, seed=2)
    assert len(first) >= 2
    assert [state.concept_id for state in first] == [state.concept_id for state in second]
    assert all(state.context["unknowns"] for state in first)


# --------------------------------------------------- B3: explorer contract


def test_screwdriver_task_yields_at_least_two_distinct_mechanisms():
    states = _states()
    candidates = ExplorerAgent().explore_and_synthesize(
        states, SCREWDRIVER_GOAL, max_candidates=8, seed=7
    )
    assert len(candidates) >= 2
    families = {
        family for candidate in candidates for family in candidate_mechanism_families(candidate)
    }
    assert len(families) >= 2  # mechanism difference, not paraphrase count
    for candidate in candidates:
        assert candidate.source_concepts
        assert candidate.inherited_features
        assert candidate.predicted_affordances
        assert candidate.transformation_trace  # lineage is always preserved
        assert isinstance(candidate.uncertainties, list)


def test_explorer_is_deterministic_and_respects_budget():
    states = _states()
    explorer = ExplorerAgent()
    first = explorer.explore_and_synthesize(states, SCREWDRIVER_GOAL, max_candidates=8, seed=7)
    second = explorer.explore_and_synthesize(_states(), SCREWDRIVER_GOAL, max_candidates=8, seed=7)
    assert [candidate.candidate_id for candidate in first] == [
        candidate.candidate_id for candidate in second
    ]
    assert len(explorer.explore_and_synthesize(states, SCREWDRIVER_GOAL, max_candidates=3, seed=7)) <= 3
    assert explorer.explore_and_synthesize(states, SCREWDRIVER_GOAL, max_candidates=0, seed=7) == []
    assert explorer.explore_and_synthesize([], SCREWDRIVER_GOAL, seed=7) == []


def test_feedback_with_blocked_mechanism_converges():
    states = _states()
    explorer = ExplorerAgent()
    goal = SCREWDRIVER_GOAL
    before = explorer.explore_and_synthesize(states, goal, max_candidates=8, seed=7)
    before_families = {
        family for candidate in before for family in candidate_mechanism_families(candidate)
    }
    assert "prying" in before_families
    feedback = {
        "attributions": [
            {
                "candidate_id": before[0].candidate_id,
                "category": "synthesis_conflict",
                "reason": "prying the brittle panel is unsafe",
                "suggested_state_patch": {"blocked_mechanisms": ["prying"]},
            }
        ]
    }
    after = explorer.explore_and_synthesize(states, goal, max_candidates=8, seed=7, feedback=feedback)
    after_families = {
        family for candidate in after for family in candidate_mechanism_families(candidate)
    }
    assert "prying" not in after_families
    assert after_families  # exploration still produces other mechanisms


def test_feedback_with_state_patch_removes_features_and_their_affordances():
    states = _states()
    feedback = {"suggested_state_patch": {"remove_features": ["tip"]}}
    candidates = ExplorerAgent().explore_and_synthesize(
        states, SCREWDRIVER_GOAL, max_candidates=8, seed=7, feedback=feedback
    )
    assert candidates
    for candidate in candidates:
        feature_names = {str(feature.get("name", "")) for feature in candidate.inherited_features}
        assert "tip" not in feature_names
        for affordance in candidate.predicted_affordances:
            assert affordance.get("source_feature") != "tip"


# ------------------------------------------------- B4: report contract


def test_validate_and_evaluate_returns_the_exact_report_contract():
    goal = dict(SCREWDRIVER_GOAL)
    goal["independent_evidence"] = [
        {
            "claim": "shaft_yield_under_torque verified within hand torque by bench test",
            "source": "bench test log",
            "epistemic_status": "measured",
            "supports_constraint": "shaft_yield_under_torque",
            "supports": True,
        }
    ]
    candidates = ExplorerAgent().explore_and_synthesize(_states(), goal, max_candidates=4, seed=7)
    result = ValidatorPipeline().validate_and_evaluate(candidates, _states(), goal)

    assert set(result) == {
        "overall_verdict",
        "requires_revision",
        "candidate_reports",
        "attributions",
        "rejected_candidates",
    }
    assert result["overall_verdict"] in {"PASS", "FAIL", "UNKNOWN"}
    assert isinstance(result["requires_revision"], bool)
    assert len(result["candidate_reports"]) == len(candidates)
    for report in result["candidate_reports"]:
        assert {
            "candidate_id",
            "verdict",
            "status",
            "constraint_checks",
            "critique",
            "evaluation_vector",
        } <= set(report)
        assert report["status"] in {"feasible", "hypothesis", "rejected"}
        assert set(report["evaluation_vector"]) == set(EVALUATION_DIMENSIONS)
        for check in report["constraint_checks"]:
            assert {
                "name",
                "verdict",
                "reason",
                "hard",
                "evidence_refs",
                "grounded_by_independent_evidence",
            } <= set(check)
        assert isinstance(report["critique"], list) and report["critique"]
    # checks are written back onto the candidates (L1 record keeping)
    assert all(len(candidate.constraints_checked) == 1 for candidate in candidates)


def test_empty_candidate_list_still_returns_full_contract():
    result = ValidatorPipeline().validate_and_evaluate([], [], {"task": "nothing"})
    assert set(result) == {
        "overall_verdict",
        "requires_revision",
        "candidate_reports",
        "attributions",
        "rejected_candidates",
    }
    assert result["overall_verdict"] == "UNKNOWN"
    assert result["requires_revision"] is False
    assert result["candidate_reports"] == []
    assert result["rejected_candidates"] == []


def test_feasible_hypothesis_and_rejected_status_mapping():
    pipeline = ValidatorPipeline()

    feasible_goal = {
        "task": "bear load",
        "constraints": [
            {"name": "load_bearing", "description": "must bear the load", "hard": True}
        ],
        "independent_evidence": [
            {
                "claim": "load_bearing confirmed by tensile bench",
                "source": "lab report",
                "epistemic_status": "external_source",
                "supports_constraint": "load_bearing",
                "supports": True,
            }
        ],
    }
    feasible = pipeline.validate_and_evaluate(
        [_candidate("c-feasible", [_affordance("hold_load", "compression")])], [], feasible_goal
    )
    assert feasible["candidate_reports"][0]["status"] == "feasible"
    assert feasible["candidate_reports"][0]["verdict"] == "PASS"
    assert feasible["overall_verdict"] == "PASS"
    assert feasible["requires_revision"] is False

    hypothesis_goal = {
        "task": "bear load",
        "constraints": [
            {"name": "load_bearing", "description": "must bear the load", "hard": True}
        ],
    }
    hypothesis = pipeline.validate_and_evaluate(
        [_candidate("c-hypo", [_affordance("hold_load", "compression")])], [], hypothesis_goal
    )
    assert hypothesis["candidate_reports"][0]["status"] == "hypothesis"
    assert hypothesis["candidate_reports"][0]["verdict"] == "UNKNOWN"
    assert hypothesis["overall_verdict"] == "UNKNOWN"
    assert hypothesis["requires_revision"] is False
    categories = {entry["category"] for entry in hypothesis["attributions"]}
    assert ErrorCategory.EVIDENCE_QUALITY.value in categories

    rejected_goal = {
        "task": "warp drive",
        "constraints": [
            {
                "name": "needs_warp_core",
                "description": "must expose a warp core interface",
                "hard": True,
                "requires_affordance": "engage_warp_core",
            }
        ],
    }
    rejected = pipeline.validate_and_evaluate(
        [_candidate("c-rej", [_affordance("hold_load", "compression")])], [], rejected_goal
    )
    assert rejected["candidate_reports"][0]["status"] == "rejected"
    assert rejected["overall_verdict"] == "FAIL"
    assert rejected["requires_revision"] is True
    assert len(rejected["rejected_candidates"]) == 1
    assert rejected["rejected_candidates"][0]["reasons"]


# ---------------------------------------- B4: anti-self-confirmation rules


def test_non_independent_evidence_can_never_produce_pass():
    pipeline = ValidatorPipeline()
    candidate = _candidate("c-antivac", [_affordance("hold_load", "compression")])
    for status in (
        "model_generated",
        "MODEL_GENERATED",
        "unverified",
        "UNVERIFIED",
        "simulated",
    ):
        goal = {
            "task": "bear load",
            "constraints": [
                {"name": "load_bearing", "description": "must bear 500 N", "hard": True}
            ],
            "independent_evidence": [
                {
                    "claim": "load_bearing is fine",
                    "source": "internal model",
                    "epistemic_status": status,
                    "supports_constraint": "load_bearing",
                    "supports": True,
                }
            ],
        }
        result = pipeline.validate_and_evaluate([candidate], [], goal)
        check = result["candidate_reports"][0]["constraint_checks"][0]
        assert check["verdict"] != "PASS", status
        assert check["grounded_by_independent_evidence"] is False
        assert result["candidate_reports"][0]["status"] != "feasible", status


def test_independent_evidence_decides_pass_or_fail():
    pipeline = ValidatorPipeline()
    candidate = _candidate("c-grounded", [_affordance("hold_load", "compression")])

    def run(supports: bool, status: str) -> str:
        goal = {
            "task": "bear load",
            "constraints": [
                {"name": "load_bearing", "description": "must bear 500 N", "hard": True}
            ],
            "independent_evidence": [
                {
                    "claim": "load_bearing measurement",
                    "source": "bench",
                    "epistemic_status": status,
                    "supports_constraint": "load_bearing",
                    "supports": supports,
                }
            ],
        }
        return pipeline.validate_and_evaluate([candidate], [], goal)["candidate_reports"][0][
            "constraint_checks"
        ][0]["verdict"]

    assert run(True, "measured") == "PASS"
    assert run(True, "external_source") == "PASS"
    assert run(False, "measured") == "FAIL"
    # a refutation claimed only by generated evidence stays UNKNOWN (unconfirmed)
    assert run(False, "model_generated") == "UNKNOWN"


def test_known_physics_violation_fails_regardless_of_evidence():
    pipeline = ValidatorPipeline()
    candidate = _candidate("c-brittle", [_affordance("hammer_panel", "percussion")])
    goal = {
        "task": "protect the panel",
        "constraints": [
            {
                "name": "panel_integrity",
                "description": "the panel is fragile glass and must not shatter",
                "hard": True,
            }
        ],
        "independent_evidence": [
            {
                "claim": "panel_integrity is fine",
                "source": "model",
                "epistemic_status": "measured",
                "supports_constraint": "panel_integrity",
                "supports": True,
            }
        ],
    }
    result = pipeline.validate_and_evaluate([candidate], [], goal)
    report = result["candidate_reports"][0]
    assert report["constraint_checks"][0]["verdict"] == "FAIL"
    assert report["status"] == "rejected"
    assert result["overall_verdict"] == "FAIL"


# ------------------------------- B4: hard floors beat novelty promotion


def test_hard_fail_candidate_is_rejected_even_with_max_novelty():
    pipeline = ValidatorPipeline()
    exotic = _candidate(
        "c-exotic",
        [_affordance("fold_spacetime", "warp_displacement", confidence=0.99)],
    )
    goal = {
        "task": "impossible repair",
        "constraints": [
            {
                "name": "needs_standard_tooling",
                "description": "must use standard workshop tooling only",
                "hard": True,
                "requires_affordance": "turn_fastener",
            }
        ],
    }
    result = pipeline.validate_and_evaluate([exotic], [], goal)
    report = result["candidate_reports"][0]
    assert report["constraint_checks"][0]["verdict"] == "FAIL"
    assert report["status"] == "rejected"  # never promoted by novelty
    assert report["evaluation_vector"]["novelty"] >= 0.9  # genuinely novel ...
    assert report["evaluation_vector"]["feasibility"] == 0.0  # ... and still rejected
    assert result["overall_verdict"] == "FAIL"
    assert result["requires_revision"] is True
    assert [entry["candidate_id"] for entry in result["rejected_candidates"]] == ["c-exotic"]
    categories = {entry["category"] for entry in result["attributions"]}
    assert ErrorCategory.PREDICTION_CALIBRATION.value in categories


def test_attributions_carry_actionable_state_patches():
    pipeline = ValidatorPipeline()
    goal = {
        "task": "bear load",
        "constraints": [
            {"name": "load_bearing", "description": "must bear the load", "hard": True}
        ],
    }
    result = pipeline.validate_and_evaluate(
        [_candidate("c-patch", [_affordance("hold_load", "compression")])], [], goal
    )
    assert result["attributions"]
    for entry in result["attributions"]:
        assert {"candidate_id", "category", "reason", "suggested_state_patch"} <= set(entry)
        assert entry["category"] in {member.value for member in ErrorCategory}
        assert isinstance(entry["suggested_state_patch"], dict)


# ------------------------------------------- immutability of graph & knowledge


def test_concept_node_attributes_are_immutable():
    graph = TypedConceptGraph()
    node = graph.add_node(
        "n1", "steel shaft", NodeKind.PROPERTY, {"mechanism": "torsion", "tags": ["steel"]}
    )
    assert isinstance(node.attributes, Mapping)
    attributes: Any = node.attributes
    with pytest.raises(TypeError):
        attributes["mechanism"] = "hack"
    tags: Any = node.attributes["tags"]
    assert isinstance(tags, tuple)  # nested mutable values are frozen too
    assert not hasattr(tags, "append")
    # to_dict returns an independent plain snapshot; mutating it is harmless
    snapshot = graph.to_dict()
    snapshot["nodes"][0]["attributes"]["mechanism"] = "changed"
    assert node.attributes["mechanism"] == "torsion"


def test_baseline_knowledge_records_are_immutable():
    knowledge = BASELINE_KNOWLEDGE["screwdriver"]
    part: Any = knowledge.parts[0]
    affordance: Any = knowledge.affordances[0]
    constraint: Any = knowledge.constraints[0]
    relation: Any = knowledge.relations[0]
    with pytest.raises(TypeError):
        part["name"] = "hack"
    with pytest.raises(TypeError):
        affordance["mechanism"] = "hack"
    with pytest.raises(TypeError):
        constraint["description"] = "hack"
    with pytest.raises(TypeError):
        relation["type"] = "hack"
    # analyst outputs remain plain, mutable working records for downstream use
    state = AnalystAgent().analyze("screwdriver", {}, {"task": "repurpose"}, seed=1)[0]
    assert isinstance(state.features, dict)
    assert isinstance(state.affordances, list)


def test_operator_outcome_trace_entry_is_immutable_and_isolated():
    candidate = _candidate("c-lineage", [_affordance("rotate_fastener", "torsion")])
    outcome = apply_operator(DECOMPOSE, candidate, context={"max_parts": 1}, seed=1)
    assert outcome.accepted and outcome.candidate is not None
    assert isinstance(outcome.trace_entry, Mapping)
    entry: Any = outcome.trace_entry
    with pytest.raises(TypeError):
        entry["operator"] = "HACK"
    # the candidate's mutable trace and the outcome snapshot are isolated
    candidate_trace_entry = outcome.candidate.transformation_trace[0]
    candidate_trace_entry["operator"] = "HACK"
    assert outcome.trace_entry["operator"] == "DECOMPOSE"
