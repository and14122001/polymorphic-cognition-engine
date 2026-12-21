"""Exploration backends: classical diffusion baseline and M6 quantum-inspired walks.

The classical backends (:mod:`pce.exploration.classical_walk`) are the
matched baseline required by docs/architecture/math-model.md §5; the
quantum-inspired backend (:mod:`pce.exploration.quantum_walk`) is an
experimental complex-amplitude simulation that must always be read against
that baseline. Both are deterministic for a fixed seed and use only the
Python standard library.
"""

from pce.exploration.classical_walk import (
    DEFAULT_TOP_K,
    ClassicalDiffusion,
    ClassicalWalkResult,
    diffuse,
    random_walk_with_restart,
    shannon_entropy,
)
from pce.exploration.quantum_walk import (
    PhaseMode,
    QuantumWalkResult,
    build_hamiltonian,
    compare_with_classical,
    initial_state,
    is_hermitian,
    jensen_shannon_distance,
    l1_distance,
    matrix_exp,
    node_coverage,
    probability_distribution,
    quantum_walk,
    time_evolve,
)

__all__ = [
    "DEFAULT_TOP_K",
    "ClassicalDiffusion",
    "ClassicalWalkResult",
    "PhaseMode",
    "QuantumWalkResult",
    "build_hamiltonian",
    "compare_with_classical",
    "diffuse",
    "initial_state",
    "is_hermitian",
    "jensen_shannon_distance",
    "l1_distance",
    "matrix_exp",
    "node_coverage",
    "probability_distribution",
    "quantum_walk",
    "random_walk_with_restart",
    "shannon_entropy",
    "time_evolve",
]
