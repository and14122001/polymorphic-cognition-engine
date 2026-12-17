"""Quantum-inspired complex-amplitude exploration backend (M6, experimental).

A classical numerical simulation of a quantum-walk-inspired process on a
:class:`~pce.cognition.graph.TypedConceptGraph` (docs/architecture/
math-model.md §5): a Hermitian Hamiltonian ``H`` with explicit phase
weights, unitary time evolution ``|psi(t)> = exp(-i H t) |psi(0)>`` via a
scaling-and-squaring matrix exponential with a convergent Taylor series
(pure standard-library ``cmath``/``math``), and node probabilities
``p_i(t) = |psi_i(t)|^2``.

This is explicitly NOT physical quantum computation and claims no quantum
speedup. Every result must be read against the matched classical baseline
(:mod:`pce.exploration.classical_walk`, same graph, same one-hot start,
same seed); higher entropy or wider spread alone is never evidence of
better reasoning (math-model §5 critical controls).
"""

from __future__ import annotations

import cmath
import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Any

from pce.cognition.graph import TypedConceptGraph
from pce.exploration.classical_walk import ClassicalDiffusion, shannon_entropy

__all__ = [
    "PhaseMode",
    "QuantumWalkResult",
    "build_hamiltonian",
    "compare_with_classical",
    "initial_state",
    "is_hermitian",
    "jensen_shannon_distance",
    "l1_distance",
    "matrix_exp",
    "node_coverage",
    "probability_distribution",
    "quantum_walk",
    "time_evolve",
]

_TWO_PI = 2.0 * math.pi
_TAYLOR_TERM_LIMIT = 1e-18
_TAYLOR_MAX_TERMS = 64


class PhaseMode(str, Enum):
    """Phase-assignment ablation modes (ROADMAP M6: no/fixed/random phase).

    ``NO_PHASE`` yields a real symmetric Hamiltonian (no interference);
    ``FIXED_PHASE`` assigns an explicit deterministic phase ladder per
    edge; ``RANDOM_PHASE`` draws phases from a seeded RNG. A learned-phase
    mode is intentionally out of scope for this offline backend.
    """

    NO_PHASE = "no_phase"
    FIXED_PHASE = "fixed_phase"
    RANDOM_PHASE = "random_phase"


def _coerce_phase_mode(mode: PhaseMode | str) -> PhaseMode:
    if isinstance(mode, PhaseMode):
        return mode
    try:
        return PhaseMode(str(mode))
    except ValueError as exc:
        valid = [member.value for member in PhaseMode]
        raise ValueError(
            f"unknown phase mode: {mode!r}; expected one of {valid}"
        ) from exc


def is_hermitian(matrix: Sequence[Sequence[complex]], tol: float = 1e-9) -> bool:
    """Explicit Hermiticity check: ``H_ij == conj(H_ji)`` within ``tol``.

    Non-square input (ragged rows) is never Hermitian. The empty matrix is
    Hermitian vacuously.
    """
    rows = [list(row) for row in matrix]
    n = len(rows)
    if any(len(row) != n for row in rows):
        return False
    for i in range(n):
        for j in range(n):
            if abs(rows[i][j] - rows[j][i].conjugate()) > tol:
                return False
    return True


def build_hamiltonian(
    graph: TypedConceptGraph,
    *,
    phase_mode: PhaseMode | str = "fixed_phase",
    seed: int = 0,
) -> list[list[complex]]:
    """Build the phase-weighted Hermitian Hamiltonian of ``graph``.

    Each directed edge ``(u -> v, w)`` contributes ``w * exp(i * phase)``
    to ``H[u][v]`` and its complex conjugate to ``H[v][u]``, so the matrix
    is Hermitian by construction. Phase assignment per mode:

    - ``no_phase``: phase 0 for every edge (real symmetric Hamiltonian);
    - ``fixed_phase``: explicit deterministic ladder ``(edge order % 8) *
      pi / 4`` over the graph's sorted edge list (independent of ``seed``);
    - ``random_phase``: phases drawn from ``random.Random(seed)`` and
      therefore reproducible for a fixed seed.

    Self-loops contribute only their real part ``w * cos(phase)`` so the
    diagonal stays real and Hermiticity is preserved.
    """
    mode = _coerce_phase_mode(phase_mode)
    node_ids = [node.node_id for node in graph.nodes()]
    if not node_ids:
        raise ValueError("cannot build a Hamiltonian over an empty graph")
    index = {node_id: position for position, node_id in enumerate(node_ids)}
    size = len(node_ids)
    hamiltonian: list[list[complex]] = [[0j] * size for _ in range(size)]
    rng = random.Random(seed)

    for order, edge in enumerate(graph.edges()):
        u = index[edge.source]
        v = index[edge.target]
        weight = max(float(edge.weight), 0.0)
        if mode is PhaseMode.NO_PHASE:
            phase = 0.0
        elif mode is PhaseMode.FIXED_PHASE:
            phase = (order % 8) * math.pi / 4.0
        else:
            phase = rng.uniform(0.0, _TWO_PI)
        if edge.source == edge.target:
            hamiltonian[u][u] += weight * math.cos(phase)  # real diagonal entry
            continue
        amplitude = weight * cmath.exp(1j * phase)
        hamiltonian[u][v] += amplitude
        hamiltonian[v][u] += amplitude.conjugate()
    return hamiltonian


def _matrix_norm(matrix: Sequence[Sequence[complex]]) -> float:
    """Infinity norm: maximum absolute row sum."""
    return max((sum(abs(value) for value in row) for row in matrix), default=0.0)


def _eye(size: int) -> list[list[complex]]:
    return [[(1 + 0j) if i == j else 0j for j in range(size)] for i in range(size)]


def _matmul(a: Sequence[Sequence[complex]], b: Sequence[Sequence[complex]]) -> list[list[complex]]:
    n = len(a)
    inner = len(b)
    out = [[0j] * len(b[0]) for _ in range(n)]
    for i in range(n):
        row_a = a[i]
        row_out = out[i]
        for k in range(inner):
            factor = row_a[k]
            if factor == 0:
                continue
            row_b = b[k]
            for j in range(len(row_b)):
                row_out[j] += factor * row_b[j]
    return out


def matrix_exp(matrix: Sequence[Sequence[complex]]) -> list[list[complex]]:
    """``exp(M)`` by scaling-and-squaring with a convergent Taylor series.

    ``M`` is repeatedly halved until its infinity norm is at most 0.5, the
    exponential is summed as ``sum_k B^k / k!`` (terms decay faster than
    ``0.5^k / k!``), then the result is squared back. For an anti-Hermitian
    ``M`` (as produced by ``-i H t``) the result is unitary to machine
    precision, which is what preserves the probability norm.
    """
    rows = [list(row) for row in matrix]
    n = len(rows)
    if n == 0:
        return []
    if any(len(row) != n for row in rows):
        raise ValueError("matrix_exp requires a square matrix")
    squarings = 0
    while _matrix_norm(rows) > 0.5:
        rows = [[value / 2.0 for value in row] for row in rows]
        squarings += 1
    result = _eye(n)
    term = _eye(n)
    for k in range(1, _TAYLOR_MAX_TERMS + 1):
        term = _matmul(term, rows)
        term = [[value / k for value in row] for row in term]
        for i in range(n):
            for j in range(n):
                result[i][j] += term[i][j]
        if _matrix_norm(term) < _TAYLOR_TERM_LIMIT:
            break
    for _ in range(squarings):
        result = _matmul(result, result)
    return result


def initial_state(graph: TypedConceptGraph, start_id: str) -> list[complex]:
    """One-hot normalized start state at ``start_id`` (matches the
    classical baseline's delta start, as required by the matched-control
    rule in math-model §5)."""
    node_ids = [node.node_id for node in graph.nodes()]
    if start_id not in node_ids:
        raise KeyError(f"unknown start node: {start_id!r}")
    return [1 + 0j if node_id == start_id else 0j for node_id in node_ids]


def time_evolve(
    hamiltonian: Sequence[Sequence[complex]],
    psi0: Sequence[complex],
    *,
    time: float,
) -> list[complex]:
    """Unitary evolution ``|psi(t)> = exp(-i H t) |psi(0)>``."""
    if not math.isfinite(time):
        raise ValueError(f"time must be finite, got {time!r}")
    n = len(hamiltonian)
    if len(psi0) != n:
        raise ValueError("psi0 length must match the Hamiltonian dimension")
    generator = [
        [-1j * time * hamiltonian[i][j] for j in range(n)] for i in range(n)
    ]
    propagator = matrix_exp(generator)
    return [
        sum((propagator[i][j] * psi0[j] for j in range(n)), start=0j) for i in range(n)
    ]


def probability_distribution(amplitudes: Sequence[complex]) -> tuple[float, ...]:
    """Born-rule node probabilities ``p_i = |psi_i|^2``."""
    return tuple(abs(amplitude) ** 2 for amplitude in amplitudes)


def l1_distance(left: Sequence[float], right: Sequence[float]) -> float:
    """L1 distance ``sum_i |p_i - q_i|`` in ``[0, 2]``."""
    if len(left) != len(right):
        raise ValueError("distributions must have the same length")
    return sum(abs(a - b) for a, b in zip(left, right, strict=True))


def jensen_shannon_distance(left: Sequence[float], right: Sequence[float]) -> float:
    """Square root of the Jensen-Shannon divergence, in bits: ``[0, 1]``.

    ``JSD(P, Q) = H((P+Q)/2) - (H(P) + H(Q)) / 2`` with all entropies in
    base 2 and the ``0 * log 0`` convention. Zero for identical
    distributions, 1 for disjoint supports.
    """
    if len(left) != len(right):
        raise ValueError("distributions must have the same length")
    mean = [(a + b) / 2.0 for a, b in zip(left, right, strict=True)]
    divergence = shannon_entropy(mean) - 0.5 * (
        shannon_entropy(left) + shannon_entropy(right)
    )
    return math.sqrt(max(0.0, divergence))


def node_coverage(probabilities: Sequence[float], threshold: float = 1e-9) -> float:
    """Fraction of nodes carrying probability mass above ``threshold``."""
    if not probabilities:
        return 0.0
    reached = sum(1 for value in probabilities if value > threshold)
    return reached / len(probabilities)


@dataclass(frozen=True)
class QuantumWalkResult:
    """Immutable outcome of one complex-amplitude evolution."""

    node_ids: tuple[str, ...]
    amplitudes: tuple[complex, ...]
    probabilities: tuple[float, ...]
    entropy: float
    phase_mode: str
    time: float
    seed: int
    norm_error: float

    def distribution(self) -> dict[str, float]:
        """Plain ``{node_id: probability}`` snapshot of ``|psi|^2``."""
        return dict(zip(self.node_ids, self.probabilities, strict=True))

    def top_concepts(self, k: int = 5) -> tuple[tuple[str, float], ...]:
        """Top ``k`` concepts by node probability (ties broken by node id)."""
        if k < 0:
            raise ValueError(f"k must be >= 0, got {k}")
        ranked = sorted(
            zip(self.node_ids, self.probabilities, strict=True),
            key=lambda item: (-item[1], item[0]),
        )
        return tuple(ranked[:k])

    def to_dict(self) -> dict[str, Any]:
        """JSON-serializable snapshot; amplitudes as ``[real, imag]`` pairs."""
        return {
            "node_ids": list(self.node_ids),
            "amplitudes": [[a.real, a.imag] for a in self.amplitudes],
            "probabilities": list(self.probabilities),
            "entropy": self.entropy,
            "phase_mode": self.phase_mode,
            "time": self.time,
            "seed": self.seed,
            "norm_error": self.norm_error,
        }


def quantum_walk(
    graph: TypedConceptGraph,
    start_id: str,
    *,
    time: float = 1.0,
    phase_mode: PhaseMode | str = "fixed_phase",
    seed: int = 0,
) -> QuantumWalkResult:
    """Run one complex-amplitude evolution and report the node distribution.

    ``norm_error = |sum_i |psi_i(t)|^2 - 1|`` is recorded so callers (and
    the test suite) can assert unitarity explicitly.
    """
    mode = _coerce_phase_mode(phase_mode)
    hamiltonian = build_hamiltonian(graph, phase_mode=mode, seed=seed)
    amplitudes = time_evolve(hamiltonian, initial_state(graph, start_id), time=time)
    probabilities = probability_distribution(amplitudes)
    node_ids = tuple(node.node_id for node in graph.nodes())
    return QuantumWalkResult(
        node_ids=node_ids,
        amplitudes=tuple(amplitudes),
        probabilities=probabilities,
        entropy=shannon_entropy(probabilities),
        phase_mode=mode.value,
        time=time,
        seed=seed,
        norm_error=abs(sum(probabilities) - 1.0),
    )


def compare_with_classical(
    graph: TypedConceptGraph,
    start_id: str,
    *,
    steps: int = 10,
    time: float = 1.0,
    alpha: float = 0.15,
    seed: int = 0,
    phase_mode: PhaseMode | str = "fixed_phase",
    relations: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Matched-baseline comparison: same graph, start, seed and budget scale.

    The classical side runs ``steps`` diffusion iterations from the one-hot
    start; the quantum side evolves for ``time`` under the phase-weighted
    Hamiltonian from the same one-hot start. Reports distribution distance
    (L1 / total variation / Jensen-Shannon), node coverage and entropy for
    both backends. Higher entropy or coverage alone is never evidence of
    better reasoning; the numbers exist to be read side by side.
    """
    mode = _coerce_phase_mode(phase_mode)
    classical = ClassicalDiffusion(graph, relations=relations).diffuse(
        start_id, steps, seed=seed
    )
    restart = ClassicalDiffusion(graph, relations=relations).random_walk_with_restart(
        start_id, alpha=alpha, seed=seed
    )
    quantum = quantum_walk(graph, start_id, time=time, phase_mode=mode, seed=seed)

    classical_probs = list(classical.probabilities)
    quantum_probs = list(quantum.probabilities)
    l1 = l1_distance(classical_probs, quantum_probs)
    return {
        "node_ids": list(classical.node_ids),
        "start_node": start_id,
        "seed": seed,
        "phase_mode": mode.value,
        "budget": {
            "classical_steps": steps,
            "quantum_time": time,
            "restart_alpha": alpha,
        },
        "classical": {
            "entropy": classical.entropy,
            "coverage": node_coverage(classical_probs),
            "top_concepts": [
                {"node_id": node_id, "probability": probability}
                for node_id, probability in classical.top_concepts(5)
            ],
        },
        "classical_restart": {
            "entropy": restart.entropy,
            "coverage": node_coverage(list(restart.probabilities)),
        },
        "quantum": {
            "entropy": quantum.entropy,
            "coverage": node_coverage(quantum_probs),
            "norm_error": quantum.norm_error,
            "top_concepts": [
                {"node_id": node_id, "probability": probability}
                for node_id, probability in quantum.top_concepts(5)
            ],
        },
        "l1_distance": l1,
        "total_variation_distance": l1 / 2.0,
        "jensen_shannon_distance": jensen_shannon_distance(classical_probs, quantum_probs),
    }
