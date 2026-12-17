"""Runtime budget contract and deterministic enforcement tracker."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


class BudgetExhaustedError(Exception):
    """Raised when a run exceeds any configured runtime budget limit."""

    def __init__(
        self,
        limit_name: str,
        limit_value: float,
        actual_value: float,
        stop_reason: str | None = None,
    ) -> None:
        self.limit_name = limit_name
        self.limit_value = limit_value
        self.actual_value = actual_value
        self.stop_reason = stop_reason or (
            f"budget_exhausted:{limit_name} (actual={actual_value}, limit={limit_value})"
        )
        super().__init__(self.stop_reason)


@dataclass(frozen=True)
class RunBudget:
    """Immutable runtime resource and recursion budget for a single PCE run."""

    max_total_model_calls: int = 24
    max_calls_per_agent: int = 8
    max_tool_calls: int = 16
    max_parallel_branches: int = 4
    max_candidate_count: int = 8
    max_repair_attempts: int = 2
    max_wall_clock_seconds: float = 30.0
    max_recursive_cycles: int = 3
    max_reexploration_candidates: int = 6

    def __post_init__(self) -> None:
        positive_ints = (
            ("max_total_model_calls", self.max_total_model_calls),
            ("max_calls_per_agent", self.max_calls_per_agent),
            ("max_parallel_branches", self.max_parallel_branches),
            ("max_candidate_count", self.max_candidate_count),
            ("max_reexploration_candidates", self.max_reexploration_candidates),
        )
        for name, value in positive_ints:
            if value < 1:
                raise ValueError(f"{name} must be >= 1, got {value}.")

        non_negative_ints = (
            ("max_tool_calls", self.max_tool_calls),
            ("max_repair_attempts", self.max_repair_attempts),
            ("max_recursive_cycles", self.max_recursive_cycles),
        )
        for name, value in non_negative_ints:
            if value < 0:
                raise ValueError(f"{name} must be >= 0, got {value}.")

        if self.max_wall_clock_seconds <= 0:
            raise ValueError(
                f"max_wall_clock_seconds must be > 0, got {self.max_wall_clock_seconds}."
            )

    def to_dict(self) -> dict[str, int | float]:
        return {
            "max_total_model_calls": self.max_total_model_calls,
            "max_calls_per_agent": self.max_calls_per_agent,
            "max_tool_calls": self.max_tool_calls,
            "max_parallel_branches": self.max_parallel_branches,
            "max_candidate_count": self.max_candidate_count,
            "max_repair_attempts": self.max_repair_attempts,
            "max_wall_clock_seconds": self.max_wall_clock_seconds,
            "max_recursive_cycles": self.max_recursive_cycles,
            "max_reexploration_candidates": self.max_reexploration_candidates,
        }


class BudgetTracker:
    """Enforces RunBudget limits deterministically across a run lifecycle."""

    def __init__(
        self,
        budget: RunBudget,
        *,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._budget = budget
        self._clock: Callable[[], float] = clock if clock is not None else time.monotonic
        self._start_time: float = self._clock()
        self._total_model_calls: int = 0
        self._calls_per_agent: dict[str, int] = {}
        self._tool_calls: int = 0
        self._peak_parallel_branches: int = 0
        self._max_candidates_seen: int = 0
        self._max_reexploration_candidates_seen: int = 0
        self._repair_attempts: int = 0
        self._recursive_cycles: int = 0

    @property
    def budget(self) -> RunBudget:
        return self._budget

    def elapsed_seconds(self) -> float:
        return max(0.0, self._clock() - self._start_time)

    def check_wall_clock(self) -> float:
        elapsed = self.elapsed_seconds()
        if elapsed > self._budget.max_wall_clock_seconds:
            raise BudgetExhaustedError(
                limit_name="max_wall_clock_seconds",
                limit_value=self._budget.max_wall_clock_seconds,
                actual_value=round(elapsed, 6),
            )
        return elapsed

    def consume_model_call(self, agent_name: str, count: int = 1) -> None:
        if count < 0:
            raise ValueError(f"count must be >= 0, got {count}.")
        self.check_wall_clock()
        next_total = self._total_model_calls + count
        if next_total > self._budget.max_total_model_calls:
            raise BudgetExhaustedError(
                limit_name="max_total_model_calls",
                limit_value=self._budget.max_total_model_calls,
                actual_value=next_total,
            )
        next_agent = self._calls_per_agent.get(agent_name, 0) + count
        if next_agent > self._budget.max_calls_per_agent:
            raise BudgetExhaustedError(
                limit_name="max_calls_per_agent",
                limit_value=self._budget.max_calls_per_agent,
                actual_value=next_agent,
                stop_reason=(
                    f"budget_exhausted:max_calls_per_agent[{agent_name}] "
                    f"(actual={next_agent}, limit={self._budget.max_calls_per_agent})"
                ),
            )
        self._total_model_calls = next_total
        self._calls_per_agent[agent_name] = next_agent

    def consume_tool_call(self, count: int = 1) -> None:
        if count < 0:
            raise ValueError(f"count must be >= 0, got {count}.")
        self.check_wall_clock()
        next_tools = self._tool_calls + count
        if next_tools > self._budget.max_tool_calls:
            raise BudgetExhaustedError(
                limit_name="max_tool_calls",
                limit_value=self._budget.max_tool_calls,
                actual_value=next_tools,
            )
        self._tool_calls = next_tools

    def check_parallel_branches(self, branch_count: int) -> None:
        if branch_count < 0:
            raise ValueError(f"branch_count must be >= 0, got {branch_count}.")
        self.check_wall_clock()
        if branch_count > self._budget.max_parallel_branches:
            raise BudgetExhaustedError(
                limit_name="max_parallel_branches",
                limit_value=self._budget.max_parallel_branches,
                actual_value=branch_count,
            )
        self._peak_parallel_branches = max(self._peak_parallel_branches, branch_count)

    def check_candidate_count(
        self,
        candidate_count: int,
        *,
        is_reexploration: bool = False,
    ) -> None:
        if candidate_count < 0:
            raise ValueError(f"candidate_count must be >= 0, got {candidate_count}.")
        self.check_wall_clock()
        if candidate_count > self._budget.max_candidate_count:
            raise BudgetExhaustedError(
                limit_name="max_candidate_count",
                limit_value=self._budget.max_candidate_count,
                actual_value=candidate_count,
            )
        self._max_candidates_seen = max(self._max_candidates_seen, candidate_count)
        if is_reexploration:
            if candidate_count > self._budget.max_reexploration_candidates:
                raise BudgetExhaustedError(
                    limit_name="max_reexploration_candidates",
                    limit_value=self._budget.max_reexploration_candidates,
                    actual_value=candidate_count,
                )
            self._max_reexploration_candidates_seen = max(
                self._max_reexploration_candidates_seen,
                candidate_count,
            )

    def consume_repair_attempt(self, count: int = 1) -> None:
        if count < 0:
            raise ValueError(f"count must be >= 0, got {count}.")
        self.check_wall_clock()
        next_repairs = self._repair_attempts + count
        if next_repairs > self._budget.max_repair_attempts:
            raise BudgetExhaustedError(
                limit_name="max_repair_attempts",
                limit_value=self._budget.max_repair_attempts,
                actual_value=next_repairs,
            )
        self._repair_attempts = next_repairs

    def consume_recursive_cycle(self, count: int = 1) -> None:
        if count < 0:
            raise ValueError(f"count must be >= 0, got {count}.")
        self.check_wall_clock()
        next_cycles = self._recursive_cycles + count
        if next_cycles > self._budget.max_recursive_cycles:
            raise BudgetExhaustedError(
                limit_name="max_recursive_cycles",
                limit_value=self._budget.max_recursive_cycles,
                actual_value=next_cycles,
            )
        self._recursive_cycles = next_cycles

    def snapshot(self) -> dict[str, Any]:
        return {
            "limits": self._budget.to_dict(),
            "usage": {
                "total_model_calls": self._total_model_calls,
                "calls_per_agent": dict(sorted(self._calls_per_agent.items())),
                "tool_calls": self._tool_calls,
                "peak_parallel_branches": self._peak_parallel_branches,
                "max_candidates_seen": self._max_candidates_seen,
                "max_reexploration_candidates_seen": self._max_reexploration_candidates_seen,
                "repair_attempts": self._repair_attempts,
                "recursive_cycles": self._recursive_cycles,
                "elapsed_seconds": round(self.elapsed_seconds(), 6),
            },
        }
