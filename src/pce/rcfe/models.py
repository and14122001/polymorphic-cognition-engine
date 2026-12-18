"""Immutable RCFE L2 model-recursion data contracts and isolated version snapshots.

All contracts use ``@dataclass(frozen=True)`` and deep-freeze nested mappings,
sequences, and sets via :func:`pce.schemas.deep_freeze` so external callers
cannot mutate any nested state in place.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from pce.cognition.roles import BASELINE_KNOWLEDGE, ConceptKnowledge, Interpretation
from pce.operators.library import OPERATORS
from pce.schemas import deep_freeze

__all__ = [
    "VALID_GATE_VERDICTS",
    "VALID_L2_SCOPES",
    "GateCheckResult",
    "L2RevisionBudget",
    "ModelRevisionProposal",
    "ModelVersionSnapshot",
    "RevisionEvaluationSummary",
]

VALID_L2_SCOPES: frozenset[str] = frozenset({"PARAMETER", "MODEL_STRUCTURE"})
VALID_GATE_VERDICTS: frozenset[str] = frozenset({"PASS", "FAIL", "UNKNOWN"})


def _freeze_recursive(value: Any) -> Any:
    """Deep-freeze mappings, lists, sets, tuples, and frozensets via ``deep_freeze``."""
    if isinstance(value, Mapping):
        return deep_freeze({k: _freeze_recursive(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return deep_freeze([_freeze_recursive(item) for item in value])
    if isinstance(value, (set, frozenset)):
        return deep_freeze({_freeze_recursive(item) for item in value})
    return deep_freeze(value)


def _thaw_to_plain(value: Any) -> Any:
    """Convert frozen mappings/tuples/frozensets into plain JSON-safe mutable copies."""
    if isinstance(value, Mapping):
        return {str(k): _thaw_to_plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_thaw_to_plain(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted(_thaw_to_plain(item) for item in value)
    return copy.deepcopy(value)


def _concept_knowledge_to_dict(knowledge: ConceptKnowledge) -> dict[str, Any]:
    return {
        "concept": knowledge.concept,
        "parts": [_thaw_to_plain(item) for item in knowledge.parts],
        "properties": [_thaw_to_plain(item) for item in knowledge.properties],
        "relations": [_thaw_to_plain(item) for item in knowledge.relations],
        "affordances": [_thaw_to_plain(item) for item in knowledge.affordances],
        "constraints": [_thaw_to_plain(item) for item in knowledge.constraints],
        "unknowns": list(knowledge.unknowns),
        "interpretations": [
            {
                "role": interp.role,
                "context": interp.context,
                "mechanisms": list(interp.mechanisms),
                "rationale": interp.rationale,
            }
            for interp in knowledge.interpretations
        ],
        "canonical_mechanisms": sorted(knowledge.canonical_mechanisms),
    }


def _dict_to_concept_knowledge(name: str, raw: Mapping[str, Any]) -> ConceptKnowledge:
    concept = str(raw.get("concept") or name)
    parts = tuple(MappingProxyType(_thaw_to_plain(item)) for item in raw.get("parts", ()))
    properties = tuple(
        MappingProxyType(_thaw_to_plain(item)) for item in raw.get("properties", ())
    )
    relations = tuple(MappingProxyType(_thaw_to_plain(item)) for item in raw.get("relations", ()))
    affordances = tuple(
        MappingProxyType(_thaw_to_plain(item)) for item in raw.get("affordances", ())
    )
    constraints = tuple(
        MappingProxyType(_thaw_to_plain(item)) for item in raw.get("constraints", ())
    )
    unknowns = tuple(str(item) for item in raw.get("unknowns", ()))

    raw_interps = raw.get("interpretations", ())
    interpretations: list[Interpretation] = []
    for entry in raw_interps:
        if isinstance(entry, Interpretation):
            interpretations.append(entry)
        elif isinstance(entry, Mapping):
            interpretations.append(
                Interpretation(
                    role=str(entry["role"]),
                    context=str(entry["context"]),
                    mechanisms=tuple(str(m) for m in entry["mechanisms"]),
                    rationale=str(entry["rationale"]),
                )
            )
        else:
            raise TypeError(f"Invalid interpretation entry in concept {concept!r}: {type(entry)}")

    canonical = frozenset(str(m) for m in raw.get("canonical_mechanisms", ()))
    return ConceptKnowledge(
        concept=concept,
        parts=parts,
        properties=properties,
        relations=relations,
        affordances=affordances,
        constraints=constraints,
        unknowns=unknowns,
        interpretations=tuple(interpretations),
        canonical_mechanisms=canonical,
    )


@dataclass(frozen=True)
class L2RevisionBudget:
    """Budget and triggering thresholds for RCFE L2 model-level recursion."""

    max_model_revisions_per_run: int = 2
    min_pattern_occurrences: int = 2

    def __post_init__(self) -> None:
        if self.max_model_revisions_per_run < 0:
            raise ValueError("max_model_revisions_per_run must be >= 0.")
        if self.min_pattern_occurrences < 1:
            raise ValueError("min_pattern_occurrences must be >= 1.")


@dataclass(frozen=True)
class ModelRevisionProposal:
    """Immutable staged L2 model revision proposal targeting PARAMETER or MODEL_STRUCTURE."""

    revision_id: str
    parent_version: str
    scope: str
    target_component: str
    patch_payload: Mapping[str, Any]
    rationale: str
    triggering_attributions: Sequence[Mapping[str, Any]] = ()
    evidence_refs: Sequence[str] = ()

    def __post_init__(self) -> None:
        if not self.revision_id.strip():
            raise ValueError("revision_id must be a non-empty string.")
        if not self.parent_version.strip():
            raise ValueError("parent_version must be a non-empty string.")
        if not self.target_component.strip():
            raise ValueError("target_component must be a non-empty string.")
        normalized_scope = self.scope.strip().upper()
        if normalized_scope not in VALID_L2_SCOPES:
            raise ValueError(
                f"Invalid L2 revision scope {self.scope!r}; expected one of "
                f"{sorted(VALID_L2_SCOPES)}."
            )
        if not isinstance(self.patch_payload, Mapping):
            raise TypeError("patch_payload must be a Mapping.")

        object.__setattr__(self, "scope", normalized_scope)
        object.__setattr__(self, "patch_payload", _freeze_recursive(self.patch_payload))
        object.__setattr__(
            self,
            "triggering_attributions",
            _freeze_recursive(tuple(self.triggering_attributions)),
        )
        object.__setattr__(
            self,
            "evidence_refs",
            tuple(str(ref) for ref in self.evidence_refs),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "revision_id": self.revision_id,
            "parent_version": self.parent_version,
            "scope": self.scope,
            "target_component": self.target_component,
            "patch_payload": _thaw_to_plain(self.patch_payload),
            "rationale": self.rationale,
            "triggering_attributions": _thaw_to_plain(self.triggering_attributions),
            "evidence_refs": list(self.evidence_refs),
        }


@dataclass(frozen=True)
class GateCheckResult:
    """Immutable result of one isolated promotion gate."""

    gate_name: str
    passed: bool
    verdict: str
    details: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.gate_name.strip():
            raise ValueError("gate_name must be a non-empty string.")
        normalized_verdict = self.verdict.strip().upper()
        if normalized_verdict not in VALID_GATE_VERDICTS:
            raise ValueError(
                f"Invalid gate verdict {self.verdict!r}; expected one of "
                f"{sorted(VALID_GATE_VERDICTS)}."
            )
        if self.passed and normalized_verdict != "PASS":
            raise ValueError("GateCheckResult cannot have passed=True unless verdict == 'PASS'.")
        if not self.passed and normalized_verdict == "PASS":
            raise ValueError("GateCheckResult cannot have passed=False when verdict == 'PASS'.")
        object.__setattr__(self, "verdict", normalized_verdict)
        object.__setattr__(self, "details", _freeze_recursive(self.details))

    def to_dict(self) -> dict[str, Any]:
        return {
            "gate_name": self.gate_name,
            "passed": self.passed,
            "verdict": self.verdict,
            "details": _thaw_to_plain(self.details),
        }


@dataclass(frozen=True)
class RevisionEvaluationSummary:
    """Immutable summary of all 5 isolated promotion gates for a revision proposal."""

    revision_id: str
    parent_version: str
    candidate_version: str
    approved: bool
    overall_verdict: str
    gate_results: tuple[GateCheckResult, ...]
    failed_gates: tuple[str, ...]
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        normalized_verdict = self.overall_verdict.strip().upper()
        if normalized_verdict not in VALID_GATE_VERDICTS:
            raise ValueError(
                f"Invalid overall_verdict {self.overall_verdict!r}; expected one of "
                f"{sorted(VALID_GATE_VERDICTS)}."
            )
        frozen_gates = tuple(self.gate_results)
        frozen_failed = tuple(str(name) for name in self.failed_gates)
        if self.approved and (
            normalized_verdict != "PASS"
            or not frozen_gates
            or any(not gate.passed for gate in frozen_gates)
        ):
            raise ValueError(
                "RevisionEvaluationSummary cannot be approved unless overall_verdict == 'PASS' "
                "and every gate passed."
            )
        object.__setattr__(self, "overall_verdict", normalized_verdict)
        object.__setattr__(self, "gate_results", frozen_gates)
        object.__setattr__(self, "failed_gates", frozen_failed)
        object.__setattr__(self, "metadata", _freeze_recursive(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "revision_id": self.revision_id,
            "parent_version": self.parent_version,
            "candidate_version": self.candidate_version,
            "approved": self.approved,
            "overall_verdict": self.overall_verdict,
            "gate_results": [gate.to_dict() for gate in self.gate_results],
            "failed_gates": list(self.failed_gates),
            "metadata": _thaw_to_plain(self.metadata),
        }


@dataclass(frozen=True)
class ModelVersionSnapshot:
    """Immutable versioned model/knowledge snapshot supporting isolated copy-on-write patching."""

    version_id: str
    parent_version: str | None
    knowledge_map: Mapping[str, Any]
    parameters: Mapping[str, Any] = field(default_factory=dict)
    operator_config: Mapping[str, Any] = field(default_factory=dict)
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.version_id.strip():
            raise ValueError("version_id must be a non-empty string.")
        if not isinstance(self.knowledge_map, Mapping):
            raise TypeError("knowledge_map must be a Mapping.")

        normalized_knowledge: dict[str, Any] = {}
        for key, value in self.knowledge_map.items():
            if isinstance(value, ConceptKnowledge):
                normalized_knowledge[str(key)] = _concept_knowledge_to_dict(value)
            else:
                normalized_knowledge[str(key)] = value

        object.__setattr__(self, "knowledge_map", _freeze_recursive(normalized_knowledge))
        object.__setattr__(self, "parameters", _freeze_recursive(self.parameters))
        object.__setattr__(self, "operator_config", _freeze_recursive(self.operator_config))
        object.__setattr__(self, "metadata", _freeze_recursive(self.metadata))

    @classmethod
    def from_baseline(
        cls,
        version_id: str = "model-v1",
        *,
        parent_version: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> ModelVersionSnapshot:
        """Create an immutable snapshot seeded from ``BASELINE_KNOWLEDGE`` and ``OPERATORS``."""
        knowledge_dict = {
            name: _concept_knowledge_to_dict(ck) for name, ck in BASELINE_KNOWLEDGE.items()
        }
        default_parameters: dict[str, Any] = {
            "enforce_hard_constraints": True,
            "allow_model_generated_self_confirmation": False,
            "confidence_cap": 0.95,
        }
        default_operator_config: dict[str, Any] = {
            "enabled_operators": tuple(op.name.value for op in OPERATORS),
        }
        return cls(
            version_id=version_id,
            parent_version=parent_version,
            knowledge_map=knowledge_dict,
            parameters=default_parameters,
            operator_config=default_operator_config,
            metadata=metadata if metadata is not None else {"source": "baseline"},
        )

    def to_analyst_knowledge(self) -> dict[str, ConceptKnowledge]:
        """Build an isolated ``dict[str, ConceptKnowledge]`` for ``AnalystAgent``."""
        result: dict[str, ConceptKnowledge] = {}
        for concept_name, entry in self.knowledge_map.items():
            if not isinstance(entry, Mapping):
                raise TypeError(
                    f"Knowledge entry for {concept_name!r} must be a mapping, "
                    f"got {type(entry).__name__}."
                )
            result[str(concept_name)] = _dict_to_concept_knowledge(str(concept_name), entry)
        return result

    def to_dict(self) -> dict[str, Any]:
        """Export a plain JSON-serializable copy of this version snapshot."""
        return {
            "version_id": self.version_id,
            "parent_version": self.parent_version,
            "knowledge_map": _thaw_to_plain(self.knowledge_map),
            "parameters": _thaw_to_plain(self.parameters),
            "operator_config": _thaw_to_plain(self.operator_config),
            "metadata": _thaw_to_plain(self.metadata),
        }

    def apply_proposal(
        self,
        proposal: ModelRevisionProposal,
        *,
        candidate_version_id: str | None = None,
    ) -> ModelVersionSnapshot:
        """Apply ``proposal`` onto an isolated deep copy and return a new frozen snapshot.

        Never mutates ``self``.
        """
        new_knowledge: dict[str, Any] = _thaw_to_plain(self.knowledge_map)
        new_parameters: dict[str, Any] = _thaw_to_plain(self.parameters)
        new_operator_config: dict[str, Any] = _thaw_to_plain(self.operator_config)
        new_metadata: dict[str, Any] = _thaw_to_plain(self.metadata)

        patch = _thaw_to_plain(proposal.patch_payload)

        if "remove_concepts" in patch:
            remove_list = patch["remove_concepts"]
            if not isinstance(remove_list, list):
                raise TypeError("patch_payload['remove_concepts'] must be a list of concept names.")
            for concept_name in remove_list:
                new_knowledge.pop(str(concept_name), None)

        if "knowledge_updates" in patch:
            updates = patch["knowledge_updates"]
            if not isinstance(updates, dict):
                raise TypeError("patch_payload['knowledge_updates'] must be a mapping.")
            for concept_name, concept_patch in updates.items():
                if not isinstance(concept_patch, dict):
                    # Preserve malformed value so schema gate can explicitly catch and reject it.
                    new_knowledge[str(concept_name)] = concept_patch
                    continue
                if concept_name in new_knowledge and isinstance(new_knowledge[concept_name], dict):
                    merged = copy.deepcopy(new_knowledge[concept_name])
                    for field_key, field_val in concept_patch.items():
                        if field_key.startswith("append_") and isinstance(field_val, list):
                            target_field = field_key[len("append_") :]
                            existing_list = merged.get(target_field, [])
                            if isinstance(existing_list, list):
                                merged[target_field] = existing_list + copy.deepcopy(field_val)
                            else:
                                merged[target_field] = copy.deepcopy(field_val)
                        else:
                            merged[field_key] = copy.deepcopy(field_val)
                    new_knowledge[str(concept_name)] = merged
                else:
                    new_knowledge[str(concept_name)] = copy.deepcopy(concept_patch)

        if "parameters" in patch:
            param_updates = patch["parameters"]
            if not isinstance(param_updates, dict):
                raise TypeError("patch_payload['parameters'] must be a mapping.")
            new_parameters.update(param_updates)

        if "operator_config" in patch:
            op_updates = patch["operator_config"]
            if not isinstance(op_updates, dict):
                raise TypeError("patch_payload['operator_config'] must be a mapping.")
            new_operator_config.update(op_updates)

        if "metadata" in patch and isinstance(patch["metadata"], dict):
            new_metadata.update(patch["metadata"])

        new_metadata["applied_revision_id"] = proposal.revision_id
        new_metadata["revision_scope"] = proposal.scope
        new_metadata["target_component"] = proposal.target_component

        next_version_id = candidate_version_id or f"{self.version_id}::{proposal.revision_id}"
        return ModelVersionSnapshot(
            version_id=next_version_id,
            parent_version=self.version_id,
            knowledge_map=new_knowledge,
            parameters=new_parameters,
            operator_config=new_operator_config,
            metadata=new_metadata,
        )
