"""Typed concept graph with fully reproducible classical exploration (B3).

The graph stores concept nodes plus typed relations (``has_feature``,
``has_affordance``, ``constrained_by``, ...). Exploration is classical and
deterministic: seeded random walks and beam search over sorted adjacency,
using :class:`random.Random` instances so a fixed ``seed`` always
reproduces the exact same paths (docs/development/module-spec.md:
"deterministic mode with explicit random seed").
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from pce.core import ConceptState
from pce.schemas.records import deep_freeze

__all__ = [
    "ConceptNode",
    "NodeKind",
    "TypedConceptGraph",
    "TypedEdge",
    "build_graph_from_states",
]


class NodeKind(str, Enum):
    """Typed node kinds from the M1 concept schema."""

    CONCEPT = "concept"
    PART = "part"
    PROPERTY = "property"
    RELATION = "relation"
    AFFORDANCE = "affordance"
    CONSTRAINT = "constraint"
    CONTEXT = "context"
    GOAL = "goal"
    ATTRIBUTE = "attribute"


_FEATURE_KIND_MAP: dict[str, NodeKind] = {
    "part": NodeKind.PART,
    "property": NodeKind.PROPERTY,
    "relation": NodeKind.RELATION,
}


@dataclass(frozen=True)
class ConceptNode:
    """Immutable graph node; ``attributes`` is a read-only mapping snapshot.

    External code cannot mutate the stored attributes (``MappingProxyType``
    rejects ``__setitem__``); callers must pass a fresh mapping to change
    what a node carries.
    """

    node_id: str
    label: str
    kind: NodeKind
    attributes: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # deep-freeze so nested mutable values are tamper-proof at every level
        object.__setattr__(self, "attributes", deep_freeze(self.attributes))


@dataclass(frozen=True)
class TypedEdge:
    source: str
    target: str
    relation: str
    weight: float = 1.0


class TypedConceptGraph:
    """Directed typed graph over concept nodes with deterministic search."""

    def __init__(self) -> None:
        self._nodes: dict[str, ConceptNode] = {}
        self._edges: list[TypedEdge] = []
        self._out: dict[str, list[TypedEdge]] = {}

    # -- construction -------------------------------------------------------

    def add_node(
        self,
        node_id: str,
        label: str,
        kind: NodeKind,
        attributes: Mapping[str, Any] | None = None,
    ) -> ConceptNode:
        node = ConceptNode(
            node_id=node_id,
            label=label,
            kind=kind,
            attributes=dict(attributes or {}),
        )
        self._nodes[node_id] = node
        return node

    def add_edge(self, source: str, target: str, relation: str, weight: float = 1.0) -> TypedEdge:
        if source not in self._nodes or target not in self._nodes:
            raise KeyError(f"edge endpoints must exist: {source!r} -> {target!r}")
        edge = TypedEdge(source=source, target=target, relation=relation, weight=weight)
        self._edges.append(edge)
        self._out.setdefault(source, []).append(edge)
        return edge

    # -- access ---------------------------------------------------------------

    def node(self, node_id: str) -> ConceptNode | None:
        return self._nodes.get(node_id)

    def nodes(self) -> list[ConceptNode]:
        return [self._nodes[node_id] for node_id in sorted(self._nodes)]

    def edges(self) -> list[TypedEdge]:
        return sorted(self._edges, key=lambda e: (e.source, e.target, e.relation))

    def neighbors(
        self, node_id: str, relations: Sequence[str] | None = None
    ) -> list[TypedEdge]:
        """Sorted outgoing edges, optionally filtered by relation type."""
        if node_id not in self._nodes:
            raise KeyError(f"unknown node: {node_id!r}")
        wanted = set(relations) if relations is not None else None
        found = [
            edge
            for edge in self._out.get(node_id, [])
            if wanted is None or edge.relation in wanted
        ]
        return sorted(found, key=lambda e: (e.target, e.relation))

    def nodes_of_kind(self, kind: NodeKind) -> list[ConceptNode]:
        return [node for node in self.nodes() if node.kind is kind]

    def to_dict(self) -> dict[str, Any]:
        """Plain-dict snapshot for serialization; mutating it never affects the graph."""
        return {
            "nodes": [
                {
                    "node_id": node.node_id,
                    "label": node.label,
                    "kind": node.kind.value,
                    "attributes": dict(node.attributes),
                }
                for node in self.nodes()
            ],
            "edges": [
                {
                    "source": edge.source,
                    "target": edge.target,
                    "relation": edge.relation,
                    "weight": edge.weight,
                }
                for edge in self.edges()
            ],
        }

    # -- deterministic classical exploration ---------------------------------

    def seeded_walk(
        self,
        start_id: str,
        steps: int,
        *,
        seed: int = 0,
        relations: Sequence[str] | None = None,
    ) -> list[str]:
        """Random walk that is exactly reproducible for a fixed seed."""
        if start_id not in self._nodes:
            raise KeyError(f"unknown start node: {start_id!r}")
        rng = random.Random(seed)
        path = [start_id]
        current = start_id
        for _ in range(max(0, steps)):
            targets = [edge.target for edge in self.neighbors(current, relations)]
            if not targets:
                break
            current = targets[rng.randrange(len(targets))]
            path.append(current)
        return path

    def random_walks(
        self,
        start_id: str,
        count: int,
        steps: int,
        *,
        seed: int = 0,
        relations: Sequence[str] | None = None,
    ) -> list[list[str]]:
        """``count`` independent seeded walks (each derived deterministically)."""
        return [
            self.seeded_walk(start_id, steps, seed=seed + index, relations=relations)
            for index in range(max(0, count))
        ]

    def beam_search(
        self,
        start_id: str,
        goal_terms: Sequence[str],
        *,
        width: int = 3,
        max_depth: int = 5,
        seed: int = 0,
    ) -> list[list[str]]:
        """Deterministic beam search toward nodes matching ``goal_terms``.

        Paths are ranked by goal-term matches, then depth, then lexicographic
        order, so the same graph, terms and seed always return identical
        paths. ``seed`` is accepted for interface symmetry with the walk
        baselines; beam ranking itself is fully deterministic.
        """
        del seed  # reserved for interface symmetry; ranking is deterministic
        if start_id not in self._nodes:
            raise KeyError(f"unknown start node: {start_id!r}")
        terms = [term.lower() for term in goal_terms if term]
        beam: list[list[str]] = [[start_id]]
        for _ in range(max(0, max_depth)):
            extensions: list[list[str]] = []
            for path in beam:
                current = path[-1]
                for edge in self.neighbors(current):
                    if edge.target in path:
                        continue
                    extensions.append(path + [edge.target])
            if not extensions:
                break
            extensions.sort(key=lambda p: (-_path_match_score(self, p, terms), -len(p), p))
            beam = extensions[: max(1, width)]
        return [list(path) for path in beam]


def _path_match_score(graph: TypedConceptGraph, path: Sequence[str], terms: list[str]) -> int:
    """Total goal-term matches across the nodes of a path."""
    score = 0
    for node_id in path:
        node = graph.node(node_id)
        if node is None:
            continue
        haystack = " ".join(
            [node.label.lower(), node.kind.value]
            + [str(value).lower() for value in node.attributes.values()]
        )
        for term in terms:
            if term and term in haystack:
                score += 1
    return score


def build_graph_from_states(states: Iterable[ConceptState]) -> TypedConceptGraph:
    """Build a typed concept graph from polymorphic :class:`ConceptState` records."""
    graph = TypedConceptGraph()
    for state in states:
        concept_key = state.concept_id.split("::", 1)[0]
        concept_node_id = f"concept:{concept_key}"
        if graph.node(concept_node_id) is None:
            graph.add_node(concept_node_id, concept_key, NodeKind.CONCEPT)
        state_node_id = f"state:{state.concept_id}"
        graph.add_node(state_node_id, state.concept_id, NodeKind.CONCEPT)
        graph.add_edge(concept_node_id, state_node_id, "interpreted_as")

        feature_node_ids: dict[str, str] = {}
        for feature_key, feature_value in state.features.items():
            record = dict(feature_value) if isinstance(feature_value, Mapping) else {"value": feature_value}
            name = str(record.get("name", feature_key))
            node_id = f"feature:{state.concept_id}:{name}"
            kind = _FEATURE_KIND_MAP.get(str(record.get("kind", "")), NodeKind.ATTRIBUTE)
            graph.add_node(node_id, name, kind, record)
            graph.add_edge(state_node_id, node_id, "has_feature")
            feature_node_ids[name] = node_id
            feature_node_ids[str(feature_key)] = node_id

        for affordance in state.affordances:
            action = str(affordance.get("action", "unnamed"))
            node_id = f"affordance:{state.concept_id}:{action}"
            graph.add_node(node_id, action, NodeKind.AFFORDANCE, dict(affordance))
            graph.add_edge(state_node_id, node_id, "has_affordance")
            source_feature = str(affordance.get("source_feature", ""))
            if source_feature in feature_node_ids:
                graph.add_edge(node_id, feature_node_ids[source_feature], "enabled_by")

        for constraint in state.constraints:
            name = str(constraint.get("name", "unnamed"))
            node_id = f"constraint:{state.concept_id}:{name}"
            graph.add_node(node_id, name, NodeKind.CONSTRAINT, dict(constraint))
            graph.add_edge(state_node_id, node_id, "constrained_by")

        for relation in state.relations:
            source_name = str(relation.get("from", relation.get("source", "")))
            target_name = str(relation.get("to", relation.get("target", "")))
            relation_type = str(relation.get("type", relation.get("relation", "related_to")))
            if not source_name or not target_name:
                continue
            source_node = feature_node_ids.get(source_name, f"feature:{state.concept_id}:{source_name}")
            target_node = feature_node_ids.get(target_name, f"feature:{state.concept_id}:{target_name}")
            for node_id, label, kind in (
                (source_node, source_name, NodeKind.ATTRIBUTE),
                (target_node, target_name, NodeKind.ATTRIBUTE),
            ):
                if graph.node(node_id) is None:
                    graph.add_node(node_id, label, kind)
            graph.add_edge(source_node, target_node, relation_type)

        if state.goal:
            goal_node_id = f"goal:{state.concept_id}"
            graph.add_node(goal_node_id, str(state.goal.get("task", "goal")), NodeKind.GOAL, dict(state.goal))
            graph.add_edge(state_node_id, goal_node_id, "has_goal")
    return graph
