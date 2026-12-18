"""RCFE L2 Model Recursion package: immutable contracts, 5 promotion gates, and rollback controller."""

from pce.rcfe.gates import (
    DEFAULT_HELD_OUT_CASES,
    DEFAULT_REGRESSION_CASES,
    GATE_NAMES,
    BenchmarkCase,
    PromotionGateSuite,
    evaluate_revision_gates,
)
from pce.rcfe.l2_controller import L2CycleOutcome, L2RevisionController
from pce.rcfe.models import (
    VALID_GATE_VERDICTS,
    VALID_L2_SCOPES,
    GateCheckResult,
    L2RevisionBudget,
    ModelRevisionProposal,
    ModelVersionSnapshot,
    RevisionEvaluationSummary,
)

__all__ = [
    "DEFAULT_HELD_OUT_CASES",
    "DEFAULT_REGRESSION_CASES",
    "GATE_NAMES",
    "VALID_GATE_VERDICTS",
    "VALID_L2_SCOPES",
    "BenchmarkCase",
    "GateCheckResult",
    "L2CycleOutcome",
    "L2RevisionBudget",
    "L2RevisionController",
    "ModelRevisionProposal",
    "ModelVersionSnapshot",
    "PromotionGateSuite",
    "RevisionEvaluationSummary",
    "evaluate_revision_gates",
]
