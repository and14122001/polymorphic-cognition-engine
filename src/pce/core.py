"""Minimal typed contracts; algorithms are intentionally not implemented yet."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Evidence:
    source: str
    claim: str
    epistemic_status: str = "unverified"


@dataclass
class ConceptState:
    concept_id: str
    features: dict[str, Any] = field(default_factory=dict)
    relations: list[dict[str, Any]] = field(default_factory=list)
    affordances: list[dict[str, Any]] = field(default_factory=list)
    constraints: list[dict[str, Any]] = field(default_factory=list)
    context: dict[str, Any] = field(default_factory=dict)
    goal: dict[str, Any] = field(default_factory=dict)
    provenance: list[Evidence] = field(default_factory=list)


@dataclass
class Candidate:
    candidate_id: str
    source_concepts: list[str]
    transformation_trace: list[dict[str, Any]] = field(default_factory=list)
    inherited_features: list[dict[str, Any]] = field(default_factory=list)
    predicted_affordances: list[dict[str, Any]] = field(default_factory=list)
    constraints_checked: list[dict[str, Any]] = field(default_factory=list)
    uncertainties: list[str] = field(default_factory=list)
    status: str = "hypothesis"
