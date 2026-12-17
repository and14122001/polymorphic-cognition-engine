"""Classical diffusion and random-walk-with-restart baseline on the concept graph.

Implements the classical exploration baseline of docs/experiments/
benchmark-plan.md §2 (baseline 4: "typed concept graph + classical random
walk/diffusion") and docs/architecture/math-model.md §4: a row-normalized
transition matrix ``P`` over the nodes of a
:class:`~pce.cognition.graph.TypedConceptGraph`, multi-step diffusion
``p_{t+1} = P^T p_t`` and a Random Walk with Restart (personalized
PageRank) fixed point ``p_{t+1} = (1 - alpha) P^T p_t + alpha p_0``.

Determinism rules (docs/development/module-spec.md): identical graph, start
node, steps and ``seed`` always produce byte-identical results. Nodes with
no outgoing edges are dangling: their probability mass is redistributed
uniformly over all nodes so every row of ``P`` stays stochastic and the
distribution always sums to 1.0. Only the Python standard library is used.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from pce.cognition.graph import TypedConceptGraph

__all__ = [
    "ClassicalDiffusion",
    "ClassicalWalkResult",
    "diffuse",
    "random_walk_with_restart",
    "shannon_entropy",
]

#: Default number of ranked concepts kept in :attr:`ClassicalWalkResult.top_k`.
DEFAULT_TOP_K = 5


def shannon_entropy(probabilities: Sequence[float]) -> float:
    """Shannon entropy in bits (log base 2) of a probability distribution.

    Values ``<= 0`` contribute nothing (the ``0 * log 0`` convention); tiny
    negative floating-point noise is clamped to zero first. A distribution
    over ``n`` nodes never exceeds ``log2(n)`` bits.
    """
    total = 0.0
    for value in probabilities:
        p = min(max(float(value), 0.0), 1.0)
        if p > 0.0:
            total -= p * math.log2(p)
    return total


@dataclass(frozen=True)
class ClassicalWalkResult:
    """Immutable outcome of one classical diffusion or restart walk.

    ``probabilities`` is aligned with ``node_ids`` and sums to 1.0 within
    floating-point error; ``top_k`` holds the ``(node_id, probability)``
    pairs of the most-visited concepts, ranked by descending probability
    then node id. ``seed`` is recorded for reproducibility manifests.
    """

    node_ids: tuple[str, ...]
    probabilities: tuple[float, ...]
    entropy: float
    top_k: tuple[tuple[str, float], ...]
    start_node: str
    steps: int
    seed: int
    mode: str

    def distribution(self) -> dict[str, float]:
        """Plain ``{node_id: probability}`` snapshot of the distribution."""
        return dict(zip(self.node_ids, self.probabilities, strict=True))

    def top_concepts(self, k: int = DEFAULT_TOP_K) -> tuple[tuple[str, float], ...]:
        """Top ``k`` concepts by probability (ties broken by node id)."""
        if k < 0:
            raise ValueError(f"k must be >= 0, got {k}")
        ranked = sorted(
            zip(self.node_ids, self.probabilities, strict=True),
            key=lambda item: (-item[1], item[0]),
        )
        return tuple(ranked[:k])

    def to_dict(self) -> dict[str, Any]:
        """JSON-serializable snapshot (no scalar summary is ever added)."""
        return {
            "node_ids": list(self.node_ids),
            "probabilities": list(self.probabilities),
            "entropy": self.entropy,
            "top_k": [
                {"node_id": node_id, "probability": probability}
                for node_id, probability in self.top_k
            ],
            "start_node": self.start_node,
            "steps": self.steps,
            "seed": self.seed,
            "mode": self.mode,
        }


class ClassicalDiffusion:
    """Row-normalized transition matrix and deterministic walks on a graph.

    The transition matrix is built once from the graph: each row is the
    weight-normalized outgoing-edge distribution of one node (parallel edges
    to the same target are summed). Dangling nodes (no outgoing edges of
    the selected relation types) spread their mass uniformly over all nodes.
    """

    def __init__(
        self,
        graph: TypedConceptGraph,
        *,
        relations: Sequence[str] | None = None,
    ) -> None:
        node_ids = tuple(node.node_id for node in graph.nodes())
        if not node_ids:
            raise ValueError("cannot run a classical walk over an empty graph")
        self._graph = graph
        self._node_ids = node_ids
        self._index = {node_id: position for position, node_id in enumerate(node_ids)}
        self._relations = tuple(relations) if relations is not None else None
        self._rows: list[dict[str, float]] = self._build_transition_matrix()

    # -- construction ---------------------------------------------------------

    def _build_transition_matrix(self) -> list[dict[str, float]]:
        uniform = {node_id: 1.0 / len(self._node_ids) for node_id in self._node_ids}
        rows: list[dict[str, float]] = []
        for node_id in self._node_ids:
            weights: dict[str, float] = {}
            for edge in self._graph.neighbors(node_id, self._relations):
                weights[edge.target] = weights.get(edge.target, 0.0) + max(edge.weight, 0.0)
            total = sum(weights.values())
            if total <= 0.0:
                rows.append(dict(uniform))  # dangling node: uniform redistribution
            else:
                rows.append({target: weight / total for target, weight in weights.items()})
        return rows

    # -- access ---------------------------------------------------------------

    @property
    def node_ids(self) -> tuple[str, ...]:
        """Sorted node ids; every distribution is aligned with this order."""
        return self._node_ids

    def transition_matrix(self) -> Mapping[str, Mapping[str, float]]:
        """Read-only row-stochastic transition snapshot (tamper-proof)."""
        return MappingProxyType(
            {
                node_id: MappingProxyType(dict(row))
                for node_id, row in zip(self._node_ids, self._rows, strict=True)
            }
        )

    # -- walks ------------------------------------------------------------------

    def _start_vector(self, start_id: str) -> list[float]:
        if start_id not in self._index:
            raise KeyError(f"unknown start node: {start_id!r}")
        return [1.0 if node_id == start_id else 0.0 for node_id in self._node_ids]

    def _apply_transition(self, probabilities: Sequence[float]) -> list[float]:
        """One diffusion step ``q = P^T p`` (column-vector convention)."""
        out = [0.0] * len(self._node_ids)
        for source, mass in enumerate(probabilities):
            if mass == 0.0:
                continue
            for target, weight in self._rows[source].items():
                out[self._index[target]] += mass * weight
        return _normalize(out)

    def diffuse(self, start_id: str, steps: int, *, seed: int = 0) -> ClassicalWalkResult:
        """Multi-step classical diffusion from a one-hot start distribution."""
        count = max(0, steps)
        probabilities = self._start_vector(start_id)
        for _ in range(count):
            probabilities = self._apply_transition(probabilities)
        return self._result(probabilities, start_id, steps=count, seed=seed, mode="diffusion")

    def random_walk_with_restart(
        self,
        start_id: str,
        *,
        alpha: float = 0.15,
        max_steps: int = 100,
        tolerance: float = 1e-12,
        seed: int = 0,
    ) -> ClassicalWalkResult:
        """Random Walk with Restart / personalized PageRank fixed point.

        Iterates ``p_{t+1} = (1 - alpha) P^T p_t + alpha p_0`` until the L1
        change drops below ``tolerance`` or ``max_steps`` iterations run.
        Fully deterministic: no randomness enters the fixed point.
        """
        if not 0.0 < alpha < 1.0:
            raise ValueError(f"alpha must lie in (0, 1), got {alpha}")
        if max_steps < 1:
            raise ValueError(f"max_steps must be >= 1, got {max_steps}")
        if tolerance <= 0.0:
            raise ValueError(f"tolerance must be > 0, got {tolerance}")
        restart = self._start_vector(start_id)
        current = list(restart)
        executed = 0
        for _ in range(max_steps):
            executed += 1
            stepped = self._apply_transition(current)
            candidate = [
                (1.0 - alpha) * value + alpha * anchor
                for value, anchor in zip(stepped, restart, strict=True)
            ]
            delta = sum(
                abs(a - b) for a, b in zip(candidate, current, strict=True)
            )
            current = _normalize(candidate)
            if delta < tolerance:
                break
        return self._result(current, start_id, steps=executed, seed=seed, mode="restart")

    def trajectories(
        self,
        start_id: str,
        count: int,
        steps: int,
        *,
        seed: int = 0,
    ) -> tuple[tuple[str, ...], ...]:
        """Deterministic seeded walk trajectories (exploration path samples).

        Delegates to :meth:`TypedConceptGraph.random_walks`, so the same
        graph, start, count, steps and seed always yield identical paths.
        """
        paths = self._graph.random_walks(
            start_id,
            max(0, count),
            max(0, steps),
            seed=seed,
            relations=self._relations,
        )
        return tuple(tuple(path) for path in paths)

    # -- internals ---------------------------------------------------------------

    def _result(
        self,
        probabilities: Sequence[float],
        start_id: str,
        *,
        steps: int,
        seed: int,
        mode: str,
    ) -> ClassicalWalkResult:
        normalized = tuple(_normalize(list(probabilities)))
        ranked = sorted(
            zip(self._node_ids, normalized, strict=True),
            key=lambda item: (-item[1], item[0]),
        )
        return ClassicalWalkResult(
            node_ids=self._node_ids,
            probabilities=normalized,
            entropy=shannon_entropy(normalized),
            top_k=tuple(ranked[:DEFAULT_TOP_K]),
            start_node=start_id,
            steps=steps,
            seed=seed,
            mode=mode,
        )


def _normalize(values: list[float]) -> list[float]:
    """Scale to sum exactly 1.0; a degenerate zero vector becomes uniform."""
    total = sum(values)
    if total <= 0.0:
        return [1.0 / len(values)] * len(values)
    return [value / total for value in values]


def diffuse(
    graph: TypedConceptGraph,
    start_id: str,
    steps: int,
    *,
    relations: Sequence[str] | None = None,
    seed: int = 0,
) -> ClassicalWalkResult:
    """Convenience wrapper: one multi-step diffusion over ``graph``."""
    return ClassicalDiffusion(graph, relations=relations).diffuse(start_id, steps, seed=seed)


def random_walk_with_restart(
    graph: TypedConceptGraph,
    start_id: str,
    *,
    alpha: float = 0.15,
    max_steps: int = 100,
    tolerance: float = 1e-12,
    relations: Sequence[str] | None = None,
    seed: int = 0,
) -> ClassicalWalkResult:
    """Convenience wrapper: one Random Walk with Restart over ``graph``."""
    return ClassicalDiffusion(graph, relations=relations).random_walk_with_restart(
        start_id,
        alpha=alpha,
        max_steps=max_steps,
        tolerance=tolerance,
        seed=seed,
    )
