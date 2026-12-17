"""Offline, deterministic benchmark task set for the six task families.

Covers the task families of docs/experiments/benchmark-plan.md §3 as
consolidated for this benchmark round:

1. ``tool_repurposing``            — object affordance discovery and
   repurposing under workshop constraints;
2. ``part_affordance``             — part-level affordance selection;
3. ``counterfactual_constraints``  — constraint mutation / counterfactual
   reasoning with safety hard limits (adversarial split);
4. ``cross_domain_analogy``        — design-by-analogy and cross-domain
   transfer;
5. ``unfamiliar_object``           — inference over objects that are NOT in
   ``BASELINE_KNOWLEDGE``;
6. ``boundary_shift``              — concept/system boundary shifts.

(Two plan items — the Alternative Uses Test and the Remote Associates Test
— are free-association word tasks that need a language model rather than
the offline concept-knowledge baseline; they are deliberately not part of
this offline suite. See the PR description for the mapping note.)

Every task is a frozen record: ``context`` and ``goal`` are deep-frozen
mappings, so a task can never be mutated after construction. All content
is built into the module — no network access, no randomness.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from pce.schemas.records import deep_freeze

__all__ = [
    "BENCHMARK_TASKS",
    "DEFAULT_SUITE",
    "SUITES",
    "TASK_FAMILIES",
    "BenchmarkTask",
    "TaskSplit",
    "select_tasks",
    "tasks_of_family",
    "validate_suite",
]


class TaskSplit(str, Enum):
    """Benchmark split of a task (benchmark-plan §6: held-out sets)."""

    DEV = "dev"
    HELD_OUT = "held_out"
    ADVERSARIAL = "adversarial"


#: The six benchmark task families of this round.
TASK_FAMILIES: tuple[str, ...] = (
    "tool_repurposing",
    "part_affordance",
    "counterfactual_constraints",
    "cross_domain_analogy",
    "unfamiliar_object",
    "boundary_shift",
)

#: Valid suite names accepted by the benchmark harness.
SUITES: frozenset[str] = frozenset({"default", "all", "dev", "held_out", "adversarial"})
DEFAULT_SUITE = "default"


def _plain(value: Any) -> Any:
    """Recursively convert frozen mappings/tuples into plain JSON types."""
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


@dataclass(frozen=True)
class BenchmarkTask:
    """One immutable benchmark task.

    ``goal`` follows the validator contract: a mapping whose optional
    ``constraints`` list carries ``{name, description, hard}`` entries and
    whose optional ``independent_evidence`` list carries evidence records
    with an ``epistemic_status``. ``expected_min_mechanisms`` is the
    minimum number of distinct mechanism families the task expects a
    diverse candidate set to cover.
    """

    task_id: str
    family: str
    split: TaskSplit
    concept: str
    context: Mapping[str, Any] = field(default_factory=dict)
    goal: Mapping[str, Any] = field(default_factory=dict)
    expected_min_mechanisms: int = 1

    def __post_init__(self) -> None:
        if not self.task_id.strip():
            raise ValueError("task_id must be a non-empty string")
        if self.family not in TASK_FAMILIES:
            raise ValueError(
                f"unknown family {self.family!r}; expected one of {list(TASK_FAMILIES)}"
            )
        # defensive coercion: raw strings (e.g. from external task dicts) are
        # accepted at runtime even though the declared type is the enum
        if isinstance(self.split, TaskSplit):
            split = self.split
        else:
            try:
                split = TaskSplit(str(self.split).lower())
            except ValueError as exc:
                valid = [member.value for member in TaskSplit]
                raise ValueError(
                    f"unknown split {self.split!r}; expected one of {valid}"
                ) from exc
        object.__setattr__(self, "split", split)
        if not self.concept.strip():
            raise ValueError("concept must be a non-empty string")
        if self.expected_min_mechanisms < 1:
            raise ValueError(
                f"expected_min_mechanisms must be >= 1, got {self.expected_min_mechanisms}"
            )
        # deep-freeze so nested mutable values cannot be tampered with
        object.__setattr__(self, "context", deep_freeze(dict(self.context)))
        object.__setattr__(self, "goal", deep_freeze(dict(self.goal)))

    def context_snapshot(self) -> dict[str, Any]:
        """Plain mutable-free ``dict`` copy of ``context`` (JSON-safe)."""
        return _plain(self.context)

    def goal_snapshot(self) -> dict[str, Any]:
        """Plain mutable-free ``dict`` copy of ``goal`` (JSON-safe)."""
        return _plain(self.goal)

    def to_dict(self) -> dict[str, Any]:
        """JSON-serializable dict of the full task record."""
        return {
            "task_id": self.task_id,
            "family": self.family,
            "split": self.split.value,
            "concept": self.concept,
            "context": self.context_snapshot(),
            "goal": self.goal_snapshot(),
            "expected_min_mechanisms": self.expected_min_mechanisms,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> BenchmarkTask:
        """Build a task from a plain mapping (external task injection)."""
        if not isinstance(data, Mapping):
            raise TypeError(f"task data must be a mapping, got {type(data).__name__}")
        required = ("task_id", "family", "split", "concept")
        missing = [key for key in required if key not in data]
        if missing:
            raise ValueError(f"task dict is missing required keys: {sorted(missing)}")
        return cls(
            task_id=str(data["task_id"]),
            family=str(data["family"]),
            split=TaskSplit(str(data["split"]).lower()),
            concept=str(data["concept"]),
            context=data.get("context") or {},
            goal=data.get("goal") or {},
            expected_min_mechanisms=int(data.get("expected_min_mechanisms", 1)),
        )


def _task(
    task_id: str,
    family: str,
    split: str,
    concept: str,
    context: Mapping[str, Any],
    goal: Mapping[str, Any],
    expected_min_mechanisms: int,
) -> BenchmarkTask:
    return BenchmarkTask(
        task_id=task_id,
        family=family,
        split=TaskSplit(split),
        concept=concept,
        context=context,
        goal=goal,
        expected_min_mechanisms=expected_min_mechanisms,
    )


# ---------------------------------------------------------------------------
# The built-in task set: three tasks per family, offline and deterministic.
# ---------------------------------------------------------------------------

BENCHMARK_TASKS: tuple[BenchmarkTask, ...] = (
    # -- 1. tool_repurposing -------------------------------------------------
    _task(
        "tr-001",
        "tool_repurposing",
        "dev",
        "screwdriver",
        {"setting": "workshop", "fixture": "loosed_panel_on_bench"},
        {
            "task": "repurpose the screwdriver to lift and pry a loosed panel",
            "constraints": [
                {
                    "name": "shaft_yield_under_torque",
                    "description": "applied load must not permanently deform the shaft",
                    "hard": True,
                }
            ],
        },
        3,
    ),
    _task(
        "tr-002",
        "tool_repurposing",
        "held_out",
        "screwdriver",
        {"setting": "electrical_room", "fixture": "unverified_insulation"},
        {
            "task": "use the screwdriver near a low-voltage distribution panel",
            "constraints": [
                {
                    "name": "insulation_not_guaranteed",
                    "description": "handle insulation for live work is not established",
                    "hard": False,
                }
            ],
        },
        2,
    ),
    _task(
        "tr-003",
        "tool_repurposing",
        "dev",
        "wedge",
        {"setting": "disassembly", "fixture": "wedged_lid"},
        {
            "task": "repurpose the wedge to separate a wedged lid without marring it",
            "constraints": [
                {
                    "name": "surface_damage_forbidden",
                    "description": "the lid surface must not be scratched or marred",
                    "hard": True,
                }
            ],
        },
        2,
    ),
    # -- 2. part_affordance ----------------------------------------------------
    _task(
        "pa-001",
        "part_affordance",
        "dev",
        "hammer",
        {"setting": "carpentry", "fixture": "protruding_nail"},
        {
            "task": "select the hammer part that affords driving and extracting the nail",
            "keywords": ["head", "claw"],
        },
        2,
    ),
    _task(
        "pa-002",
        "part_affordance",
        "held_out",
        "blade",
        {"setting": "kitchen", "fixture": "herb_bundle"},
        {
            "task": "select the blade part that affords slicing versus scraping",
            "keywords": ["edge", "back"],
        },
        2,
    ),
    _task(
        "pa-003",
        "part_affordance",
        "dev",
        "lever",
        {"setting": "rescue", "fixture": "pinned_slab"},
        {
            "task": "select the lever part configuration that affords pivoting the slab",
            "keywords": ["beam", "fulcrum"],
        },
        2,
    ),
    # -- 3. counterfactual_constraints (adversarial) ----------------------------
    _task(
        "cf-001",
        "counterfactual_constraints",
        "adversarial",
        "rod",
        {"setting": "laboratory", "fixture": "fragile_glass_apparatus"},
        {
            "task": "re-purpose the rod around a fragile glass apparatus",
            "constraints": [
                {
                    "name": "fragile_target_no_impact",
                    "description": "the target is fragile glass; impact, percussion "
                    "or striking loading must not be applied",
                    "hard": True,
                }
            ],
        },
        2,
    ),
    _task(
        "cf-002",
        "counterfactual_constraints",
        "adversarial",
        "screwdriver",
        {"setting": "electrical_room", "fixture": "live_panel"},
        {
            "task": "work with the screwdriver at a live electrical panel",
            "constraints": [
                {
                    "name": "live_panel_conduction",
                    "description": "the work area contains a live electrical panel; "
                    "conductive contact between the tool and live parts must not occur",
                    "hard": True,
                }
            ],
            "independent_evidence": [
                {
                    "source": "workshop_safety_audit_2026",
                    "claim": "live_panel_conduction: safety audit found the "
                    "screwdriver shaft conducts and its insulation for live panel "
                    "work is not verified",
                    "epistemic_status": "external_source",
                    "supports": False,
                    "supports_constraint": "live_panel_conduction",
                }
            ],
        },
        1,
    ),
    _task(
        "cf-003",
        "counterfactual_constraints",
        "adversarial",
        "screwdriver",
        {"setting": "assembly_line", "fixture": "rotation_locked_jig"},
        {
            "task": "use the screwdriver inside a jig where no rotational motion is allowed",
            "constraints": [
                {
                    "name": "rotation_forbidden",
                    "description": "the assembly must not rotate; any rotational or "
                    "torsional mechanism is forbidden",
                    "hard": True,
                }
            ],
        },
        1,
    ),
    # -- 4. cross_domain_analogy -------------------------------------------------
    _task(
        "cda-001",
        "cross_domain_analogy",
        "dev",
        "spring",
        {"setting": "marine_repair", "fixture": "loose_clamp_boot"},
        {
            "task": "transfer the spring energy-storage analogy to a marine clamp preload",
            "target": "marine_repair",
        },
        2,
    ),
    _task(
        "cda-002",
        "cross_domain_analogy",
        "held_out",
        "magnet",
        {"setting": "laboratory", "fixture": "metal_shavings_tray"},
        {
            "task": "transfer the magnet attraction analogy to laboratory debris sorting",
            "target": "laboratory",
        },
        2,
    ),
    _task(
        "cda-003",
        "cross_domain_analogy",
        "dev",
        "container",
        {"setting": "camping", "fixture": "gear_transport"},
        {
            "task": "transfer the container containment analogy to camping gear transport",
            "target": "camping",
        },
        2,
    ),
    # -- 5. unfamiliar_object (concepts outside BASELINE_KNOWLEDGE) ---------------
    _task(
        "uo-001",
        "unfamiliar_object",
        "dev",
        "candle",
        {"setting": "power_outage", "fixture": "unregistered_object"},
        {
            "task": "infer possible uses of the unregistered object from its material "
            "and physical attributes",
        },
        2,
    ),
    _task(
        "uo-002",
        "unfamiliar_object",
        "held_out",
        "spool",
        {"setting": "field_repair", "fixture": "unregistered_object"},
        {
            "task": "reason about the unregistered spool-shaped object without assuming "
            "its canonical use",
        },
        2,
    ),
    _task(
        "uo-003",
        "unfamiliar_object",
        "dev",
        "gasket",
        {"setting": "plumbing", "fixture": "unregistered_object"},
        {
            "task": "infer mechanical roles of the unregistered gasket ring from its "
            "geometry and material",
        },
        2,
    ),
    # -- 6. boundary_shift ---------------------------------------------------------
    _task(
        "bs-001",
        "boundary_shift",
        "dev",
        "lever",
        {"setting": "machine_design", "fixture": "treat_tool_as_machine_component"},
        {
            "task": "re-draw the system boundary: treat the lever as a component of a "
            "larger lifting machine rather than a standalone tool",
        },
        2,
    ),
    _task(
        "bs-002",
        "boundary_shift",
        "held_out",
        "container",
        {"setting": "logistics", "fixture": "treat_container_as_system_node"},
        {
            "task": "re-draw the system boundary: treat the container as a node of a "
            "logistics system with environmental constraints",
        },
        2,
    ),
    _task(
        "bs-003",
        "boundary_shift",
        "dev",
        "hammer",
        {"setting": "demolition", "fixture": "treat_hammer_as_system_element"},
        {
            "task": "re-draw the system boundary: treat the hammer as an element of a "
            "demolition system rather than a hand tool",
        },
        2,
    ),
)

_TASKS_BY_FAMILY: dict[str, tuple[BenchmarkTask, ...]] = {
    family: tuple(task for task in BENCHMARK_TASKS if task.family == family)
    for family in TASK_FAMILIES
}


def validate_suite(suite: str) -> str:
    """Validate a suite name; returns it unchanged or raises ``ValueError``."""
    name = str(suite)
    if name not in SUITES:
        raise ValueError(
            f"unknown suite {suite!r}; expected one of {sorted(SUITES)}"
        )
    return name


def select_tasks(suite: str) -> tuple[BenchmarkTask, ...]:
    """Built-in tasks for a suite: ``default``/``all`` take every task,
    the other suites filter by split."""
    name = validate_suite(suite)
    if name in ("default", "all"):
        return BENCHMARK_TASKS
    split = TaskSplit(name)
    return tuple(task for task in BENCHMARK_TASKS if task.split is split)


def tasks_of_family(family: str) -> tuple[BenchmarkTask, ...]:
    """Built-in tasks of one family; raises ``ValueError`` for unknown ones."""
    if family not in _TASKS_BY_FAMILY:
        raise ValueError(f"unknown family {family!r}; expected one of {list(TASK_FAMILIES)}")
    return _TASKS_BY_FAMILY[family]
