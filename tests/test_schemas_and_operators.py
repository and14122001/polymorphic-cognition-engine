"""Contract tests for B1 (immutable RCFE schemas) and B2 (operators).

Covers: enum values, frozen immutability, canonical_json / sha256_digest
stability, the nine-dimensional EvaluationVector with Pareto dominance,
operator precondition refusal, invariant enforcement, lineage writing and
determinism (same input + same seed => same output).
"""

import dataclasses
import hashlib
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

import pytest

from pce.core import Candidate
from pce.operators import (
    BOUNDARY_SHIFT,
    DECOMPOSE,
    INVERT,
    OPERATORS,
    RECOMBINE,
    RELAX_CONSTRAINT,
    SCALE,
    SUBSTITUTE,
    TRANSFER,
    Operator,
    OperatorName,
    apply_operator,
    get_operator,
)
from pce.operators.base import Invariant, features_never_removed
from pce.schemas import (
    EVALUATION_DIMENSIONS,
    ConstraintCheck,
    EpistemicStatus,
    ErrorAttribution,
    ErrorCategory,
    EvaluationVector,
    Observation,
    Prediction,
    ValidationResult,
    ValidationVerdict,
    aggregate_verdict,
    canonical_json,
    deep_freeze,
    sha256_digest,
)


def _rich_candidate() -> Candidate:
    return Candidate(
        candidate_id="cand-rich",
        source_concepts=["screwdriver"],
        inherited_features=[
            {
                "name": "shaft",
                "kind": "part",
                "value": "steel rod",
                "role": "transmission",
                "source": "screwdriver",
                "epistemic_status": "model_generated",
            },
            {
                "name": "handle",
                "kind": "part",
                "value": "grip section",
                "role": "interface",
                "source": "screwdriver",
                "epistemic_status": "model_generated",
            },
        ],
        predicted_affordances=[
            {
                "action": "rotate_fastener",
                "mechanism": "torsion",
                "source_feature": "shaft",
                "confidence": 0.9,
                "epistemic_status": "model_generated",
            }
        ],
        constraints_checked=[{"name": "shaft_yield", "kind": "physical"}],
        uncertainties=["unknown: material"],
    )


# ---------------------------------------------------------------- B1: enums


def test_epistemic_status_values():
    assert {member.value for member in EpistemicStatus} == {
        "measured",
        "external_source",
        "simulated",
        "model_generated",
        "unverified",
    }
    assert {member.name for member in EpistemicStatus} == {
        "MEASURED",
        "EXTERNAL_SOURCE",
        "SIMULATED",
        "MODEL_GENERATED",
        "UNVERIFIED",
    }


def test_validation_verdict_values():
    assert {member.value for member in ValidationVerdict} == {"PASS", "FAIL", "UNKNOWN"}


def test_error_category_covers_specified_taxonomy():
    assert {member.value for member in ErrorCategory} == {
        "evidence_quality",
        "decomposition_gap",
        "schema_insufficiency",
        "operator_precondition",
        "exploration_coverage",
        "synthesis_conflict",
        "prediction_calibration",
        "validator_assumption",
        "goal_ambiguity",
        "execution_failure",
        "unknown",
    }


def test_aggregate_verdict_semantics():
    assert aggregate_verdict([ValidationVerdict.PASS, ValidationVerdict.PASS]) is ValidationVerdict.PASS
    assert aggregate_verdict([ValidationVerdict.PASS, ValidationVerdict.UNKNOWN]) is ValidationVerdict.UNKNOWN
    assert aggregate_verdict([ValidationVerdict.FAIL, ValidationVerdict.UNKNOWN]) is ValidationVerdict.FAIL
    assert aggregate_verdict([]) is ValidationVerdict.UNKNOWN


# ------------------------------------------------- B1: frozen immutability


def test_records_are_frozen():
    records: list[Any] = [
        Prediction(prediction_id="p1", candidate_id="c1", claim="x", expected_outcome="y"),
        Observation(
            observation_id="o1",
            prediction_id="p1",
            source_type=EpistemicStatus.MEASURED,
            claim="x",
            supports=True,
        ),
        ConstraintCheck(name="k", verdict=ValidationVerdict.PASS),
        ValidationResult(validation_id="v1", prediction_id="p1", verdict=ValidationVerdict.PASS),
        ErrorAttribution(
            attribution_id="a1",
            validation_id="v1",
            categories=(ErrorCategory.UNKNOWN,),
        ),
        EvaluationVector(novelty=0.1),
    ]
    for record in records:
        field_name = dataclasses.fields(record)[0].name
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(record, field_name, "tampered")


# ------------------------------------- B1: canonical JSON and digests


def test_canonical_json_sorts_keys_and_is_compact():
    left = {"b": 1, "a": {"d": 2, "c": [1, 2]}}
    right = {"a": {"c": [1, 2], "d": 2}, "b": 1}
    encoded = canonical_json(left)
    assert encoded == canonical_json(right)
    assert encoded == '{"a":{"c":[1,2],"d":2},"b":1}'
    assert " " not in encoded


def test_canonical_json_handles_unicode_consistently():
    first = {"名称": "螺絲起子", "kind": "tool"}
    second = {"kind": "tool", "名称": "螺絲起子"}
    encoded = canonical_json(first)
    assert encoded == canonical_json(second)
    assert "螺絲起子" in encoded  # raw UTF-8, not \u escapes


def test_canonical_json_normalizes_enums_dataclasses_and_sets():
    assert canonical_json({"status": EpistemicStatus.MEASURED}) == '{"status":"measured"}'
    prediction = Prediction(prediction_id="p1", candidate_id="c1", claim="x", expected_outcome="y")
    encoded = canonical_json(prediction)
    assert '"prediction_id":"p1"' in encoded
    assert canonical_json({"s": {"b", "a"}}) == '{"s":["a","b"]}'


def test_sha256_digest_is_stable_and_content_dependent():
    payload_a = {"b": 2, "a": 1}
    payload_b = {"a": 1, "b": 2}
    payload_c = {"a": 1, "b": 3}
    digest_a = sha256_digest(payload_a)
    assert digest_a == sha256_digest(payload_b)
    assert digest_a != sha256_digest(payload_c)
    assert digest_a == hashlib.sha256(canonical_json(payload_a).encode("utf-8")).hexdigest()


# ------------------------------------------ B1: EvaluationVector contract


def test_evaluation_vector_has_exactly_nine_separate_dimensions():
    assert EVALUATION_DIMENSIONS == (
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
    vector = EvaluationVector(novelty=0.9, cost=0.1)
    assert set(vector.to_dict()) == set(EVALUATION_DIMENSIONS)
    # no collapsed scalar total may exist
    assert "score" not in vector.to_dict()
    assert "total" not in vector.to_dict()
    assert not hasattr(vector, "total")
    assert not hasattr(vector, "score")


def test_evaluation_vector_round_trip_and_rejects_unknown_keys():
    vector = EvaluationVector(novelty=0.5, relevance=0.25, cost=0.75)
    assert EvaluationVector.from_dict(vector.to_dict()) == vector
    with pytest.raises(ValueError):
        EvaluationVector.from_dict({"novelty": 0.1, "creativity_score": 9.9})


def test_evaluation_vector_dominates_is_pareto_aware():
    low = EvaluationVector(novelty=0.2, relevance=0.2, cost=0.8)
    high = EvaluationVector(novelty=0.5, relevance=0.4, cost=0.3)
    assert high.dominates(low)
    assert not low.dominates(high)
    assert not high.dominates(high)  # never dominates itself

    # cost is minimized: lower cost with equal others still dominates
    cheaper = EvaluationVector(novelty=0.2, cost=0.1)
    equal_but_costlier = EvaluationVector(novelty=0.2, cost=0.9)
    assert cheaper.dominates(equal_but_costlier)
    assert not equal_but_costlier.dominates(cheaper)

    # trade-off vectors do not dominate each other
    novel_expensive = EvaluationVector(novelty=0.9, cost=0.9)
    boring_cheap = EvaluationVector(novelty=0.1, cost=0.1)
    assert not novel_expensive.dominates(boring_cheap)
    assert not boring_cheap.dominates(novel_expensive)


# ------------------------------------------------- B2: operator contract


def test_eight_operators_are_registered():
    assert len(OPERATORS) == 8
    assert {operator.name.value for operator in OPERATORS} == {
        member.value for member in OperatorName
    }
    assert get_operator("DECOMPOSE") is DECOMPOSE
    assert get_operator(OperatorName.BOUNDARY_SHIFT) is BOUNDARY_SHIFT
    with pytest.raises(KeyError):
        get_operator("TELEPORT")


def test_every_operator_declares_its_full_contract():
    for operator in OPERATORS:
        assert operator.preconditions, operator.name
        assert operator.changed_fields, operator.name
        assert operator.invariants, operator.name
        assert operator.new_hypotheses, operator.name
        assert operator.constraints_to_recheck, operator.name
        for precondition in operator.preconditions:
            assert precondition.name and precondition.description
        for invariant in operator.invariants:
            assert invariant.name and invariant.description


def test_precondition_refusal_is_structured_and_never_raises():
    empty = Candidate(candidate_id="empty", source_concepts=["x"])
    outcome = apply_operator(DECOMPOSE, empty)
    assert not outcome.accepted
    assert outcome.candidate is None
    assert outcome.missing_preconditions
    assert "has_features" in outcome.rejection_reason

    no_constraints = Candidate(
        candidate_id="nc",
        source_concepts=["x"],
        inherited_features=[{"name": "f", "kind": "part"}],
    )
    assert not apply_operator(RELAX_CONSTRAINT, no_constraints).accepted
    assert not apply_operator(SUBSTITUTE, _rich_candidate()).accepted
    assert not apply_operator(TRANSFER, _rich_candidate()).accepted

    single_feature = Candidate(
        candidate_id="sf",
        source_concepts=["x"],
        inherited_features=[{"name": "only", "kind": "part"}],
    )
    assert not apply_operator(RECOMBINE, single_feature).accepted

    rich = _rich_candidate()
    assert not apply_operator(SCALE, rich, context={"scale_factor": -2}).accepted
    assert not apply_operator(SCALE, rich, context={"scale_factor": "huge"}).accepted
    assert apply_operator(SCALE, rich, context={"scale_factor": 2}).accepted


def test_invariant_violation_is_refused():
    def destructive(candidate: Candidate, context: object, seed: int) -> Candidate:
        return Candidate(
            candidate_id="destructive",
            source_concepts=list(candidate.source_concepts),
            inherited_features=[],  # violates features_never_removed
            predicted_affordances=list(candidate.predicted_affordances),
        )

    bad_operator = Operator(
        name=OperatorName.DECOMPOSE,
        summary="deliberately destructive test operator",
        preconditions=(),
        changed_fields=("inherited_features",),
        invariants=(
            Invariant(
                "features_never_removed",
                "features must survive",
                features_never_removed,
            ),
        ),
        new_hypotheses=("none",),
        constraints_to_recheck=("none",),
        transform=destructive,
    )
    outcome = apply_operator(bad_operator, _rich_candidate())
    assert not outcome.accepted
    assert outcome.violated_invariants
    assert "features_never_removed" in outcome.rejection_reason


def test_transform_exception_is_refused_not_raised():
    def exploding(candidate: Candidate, context: object, seed: int) -> Candidate:
        raise RuntimeError("boom")

    operator = Operator(
        name=OperatorName.INVERT,
        summary="exploding test operator",
        preconditions=(),
        changed_fields=("predicted_affordances",),
        invariants=(),
        new_hypotheses=("none",),
        constraints_to_recheck=("none",),
        transform=exploding,
    )
    outcome = apply_operator(operator, _rich_candidate())
    assert not outcome.accepted
    assert "transform raised" in outcome.rejection_reason


# ------------------------------------- B2: lineage and determinism


def test_successful_application_writes_full_lineage():
    rich = _rich_candidate()
    outcome = apply_operator(DECOMPOSE, rich, context={"max_parts": 1}, seed=42)
    assert outcome.accepted
    assert outcome.candidate is not None
    trace = outcome.candidate.transformation_trace
    assert len(trace) == 1
    entry = trace[0]
    assert entry["operator"] == "DECOMPOSE"
    assert entry["seed"] == 42
    assert entry["input_candidate_id"] == "cand-rich"
    assert entry["output_candidate_id"] == outcome.candidate.candidate_id
    assert entry["changed_fields"] == list(DECOMPOSE.changed_fields)
    assert entry["invariants_preserved"] == [i.name for i in DECOMPOSE.invariants]
    assert entry["new_hypotheses"] == list(DECOMPOSE.new_hypotheses)
    assert entry["constraints_to_recheck"] == list(DECOMPOSE.constraints_to_recheck)
    # the input candidate is never mutated
    assert rich.transformation_trace == []
    # lineage chains across applications
    second = apply_operator(INVERT, outcome.candidate, seed=43)
    assert second.accepted and second.candidate is not None
    assert len(second.candidate.transformation_trace) == 2
    assert [step["operator"] for step in second.candidate.transformation_trace] == [
        "DECOMPOSE",
        "INVERT",
    ]


def test_same_input_and_seed_produce_identical_output():
    first = apply_operator(SCALE, _rich_candidate(), context={"scale_factor": 3}, seed=7)
    second = apply_operator(SCALE, _rich_candidate(), context={"scale_factor": 3}, seed=7)
    assert first.accepted and second.accepted
    assert first.candidate is not None and second.candidate is not None
    assert canonical_json(first.candidate.__dict__) == canonical_json(second.candidate.__dict__)
    # different seed with same input still satisfies the determinism contract
    # (same input + same seed => same output); outputs may legitimately differ
    other = apply_operator(SCALE, _rich_candidate(), context={"scale_factor": 3}, seed=8)
    assert other.accepted and other.candidate is not None


def test_non_serializable_context_does_not_break_application():
    outcome = apply_operator(
        DECOMPOSE, _rich_candidate(), context={"opaque": object()}, seed=1
    )
    assert outcome.accepted
    assert outcome.trace_entry["context_digest"] == ""


# ------------------------------- deep immutability of records and digests


def test_deep_freeze_converts_nested_mutable_containers():
    source: dict[str, Any] = {"m": {"inner": [1, {"deep": {"s": {"a"}}}]}}
    frozen = deep_freeze(source)
    assert isinstance(frozen, Mapping)
    inner: Any = frozen["m"]["inner"]
    assert isinstance(inner, tuple)
    deepest: Any = inner[1]["deep"]
    assert isinstance(deepest, Mapping)
    assert isinstance(deepest["s"], frozenset)
    # the caller's structure stays separate and mutable
    source["m"]["inner"].append(2)
    assert len(inner) == 2


def test_error_attribution_patch_is_deep_frozen_and_isolated():
    caller_patch: dict[str, Any] = {
        "action": "request_independent_evidence",
        "nested": {"values": [1, 2]},
    }
    attribution = ErrorAttribution(
        attribution_id="a1",
        validation_id="v1",
        categories=(ErrorCategory.EVIDENCE_QUALITY,),
        suggested_state_patch=caller_patch,
    )
    patch: Any = attribution.suggested_state_patch
    assert isinstance(patch, Mapping)
    # mutating the caller's own dict afterwards cannot leak into the record
    caller_patch["nested"]["values"].append(3)
    values: Any = patch["nested"]["values"]
    assert values == (1, 2)
    # mutation is rejected at every nesting level
    untyped_patch: Any = patch
    with pytest.raises(TypeError):
        untyped_patch["action"] = "tampered"
    nested: Any = patch["nested"]
    with pytest.raises(TypeError):
        nested["values"] = (9,)
    assert not hasattr(values, "append")


def test_record_digests_are_stable_under_nested_mutable_attacks():
    def build() -> ErrorAttribution:
        return ErrorAttribution(
            attribution_id="a1",
            validation_id="v1",
            categories=(ErrorCategory.EVIDENCE_QUALITY, ErrorCategory.UNKNOWN),
            reason="insufficient independent evidence",
            evidence_refs=("e1", "e2"),
            suggested_state_patch={"values": [1, 2], "meta": {"flag": True}},
        )

    first = build()
    second = build()
    assert canonical_json(first) == canonical_json(second)
    assert sha256_digest(first) == sha256_digest(second)
    # a nested mutation attack is rejected and cannot change the digest
    nested: Any = first.suggested_state_patch["meta"]
    with pytest.raises(TypeError):
        nested["flag"] = False
    assert sha256_digest(first) == sha256_digest(second)


def test_canonical_json_serializes_immutable_records_and_proxies():
    check = ConstraintCheck(name="c", verdict=ValidationVerdict.PASS, evidence_refs=("e1",))
    result = ValidationResult(
        validation_id="v1",
        prediction_id="p1",
        verdict=ValidationVerdict.PASS,
        checks=(check,),
    )
    attribution = ErrorAttribution(
        attribution_id="a1",
        validation_id="v1",
        categories=(ErrorCategory.UNKNOWN,),
        suggested_state_patch={"values": [1]},
    )
    payload: dict[str, Any] = {
        "snap": MappingProxyType({"b": 1, "a": (2,)}),
        "result": result,
        "attr": attribution,
    }
    encoded = canonical_json(payload)
    assert encoded == canonical_json(payload)  # stable across repeated calls
    assert '"validation_id":"v1"' in encoded
    assert '"values":[1]' in encoded
    assert canonical_json({"x": MappingProxyType({"k": 1})}) == '{"x":{"k":1}}'
