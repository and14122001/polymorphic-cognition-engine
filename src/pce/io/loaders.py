"""Secure JSON loaders for external task specifications, suites, and runtime configs."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, NoReturn

from pce.config import EngineConfig

_SENSITIVE_KEY_RE = re.compile(
    r"(api[_\-]?key|secret|token|password|passwd|private[_\-]?key|access[_\-]?key|auth[_\-]?key|credential)",
    re.IGNORECASE,
)

_SENSITIVE_VALUE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("sk_secret_key", re.compile(r"\bsk-[A-Za-z0-9_\-]{4,}")),
    ("github_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{4,}|github_pat_[A-Za-z0-9_]{4,})")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private_key_pem", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{8,}", re.IGNORECASE)),
    (
        "inline_credential",
        re.compile(r"\b(?:api_key|secret|token|password)\s*[:=]\s*\S+", re.IGNORECASE),
    ),
)

_ENGINE_CONFIG_FIELDS = frozenset(
    {
        "seed",
        "max_candidates",
        "max_recursive_cycles",
        "max_repair_attempts",
        "strict_grounding",
    }
)

_BUDGET_POSITIVE_INT_FIELDS = frozenset(
    {
        "max_total_model_calls",
        "max_calls_per_agent",
        "max_parallel_branches",
        "max_candidate_count",
        "max_reexploration_candidates",
    }
)

_BUDGET_NON_NEGATIVE_INT_FIELDS = frozenset(
    {
        "max_tool_calls",
        "max_repair_attempts",
        "max_recursive_cycles",
    }
)

_BUDGET_FLOAT_FIELDS = frozenset({"max_wall_clock_seconds"})

_BUDGET_ALL_FIELDS = (
    _BUDGET_POSITIVE_INT_FIELDS | _BUDGET_NON_NEGATIVE_INT_FIELDS | _BUDGET_FLOAT_FIELDS
)

_CONFIG_SECTION_KEYS = frozenset({"engine", "budget", "budget_overrides"})


def _fail(message: str) -> NoReturn:
    raise ValueError(message)


def _scan_for_secrets(value: Any, *, json_path: str = "$") -> None:
    """Recursively reject sensitive credential key names or secret-like string values."""
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                _fail(
                    f"JSON object key at {json_path} must be a string, got {type(key).__name__}"
                )
            child_path = f"{json_path}.{key}"
            if _SENSITIVE_KEY_RE.search(key):
                raise ValueError(
                    f"Sensitive credential key rejected at {child_path!r}"
                )
            _scan_for_secrets(item, json_path=child_path)
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            _scan_for_secrets(item, json_path=f"{json_path}[{idx}]")
    elif isinstance(value, str):
        for label, pattern in _SENSITIVE_VALUE_PATTERNS:
            if pattern.search(value):
                raise ValueError(
                    f"Sensitive credential pattern ({label}) rejected at {json_path!r}"
                )


def _read_json_file(path: str | Path) -> Any:
    file_path = Path(path)
    raw_text = file_path.read_text(encoding="utf-8")
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {file_path}: {exc}") from exc
    _scan_for_secrets(parsed)
    return parsed


def _validate_str_list(value: Any, field_name: str) -> list[str]:
    if not isinstance(value, list):
        _fail(f"{field_name} must be a list of strings, got {type(value).__name__}")
    result: list[str] = []
    for idx, item in enumerate(value):
        if not isinstance(item, str):
            _fail(f"{field_name}[{idx}] must be a string, got {type(item).__name__}")
        result.append(item)
    return result


def _validate_task_dict(raw: Any, *, index: int | None = None) -> dict[str, Any]:
    prefix = f"tasks[{index}]" if index is not None else "task"
    if not isinstance(raw, dict):
        _fail(f"{prefix} must be a JSON object, got {type(raw).__name__}")

    if "concept" not in raw:
        raise ValueError(f"{prefix} is missing required field 'concept'")
    concept_raw = raw["concept"]
    if not isinstance(concept_raw, str) or not concept_raw.strip():
        _fail(f"{prefix}.concept must be a non-empty string")
    concept = concept_raw.strip()

    context_raw = raw.get("context", {})
    if not isinstance(context_raw, dict):
        _fail(f"{prefix}.context must be a JSON object, got {type(context_raw).__name__}")
    context: dict[str, Any] = dict(context_raw)

    goal_raw = raw.get("goal", "")
    goal: str | dict[str, Any]
    if isinstance(goal_raw, str):
        goal = goal_raw
    elif isinstance(goal_raw, dict):
        goal_copy = dict(goal_raw)
        if "objective" in goal_copy and not isinstance(goal_copy["objective"], str):
            _fail(
                f"{prefix}.goal.objective must be a string, "
                f"got {type(goal_copy['objective']).__name__}"
            )
        if "constraints" in goal_copy:
            goal_copy["constraints"] = _validate_str_list(
                goal_copy["constraints"], f"{prefix}.goal.constraints"
            )
        goal = goal_copy
    else:
        _fail(f"{prefix}.goal must be a string or JSON object, got {type(goal_raw).__name__}")

    constraints_raw = raw.get("constraints", [])
    constraints = _validate_str_list(constraints_raw, f"{prefix}.constraints")

    return {
        "concept": concept,
        "context": context,
        "goal": goal,
        "constraints": constraints,
    }


def load_task_spec(path: str | Path) -> dict[str, Any]:
    """Load and strictly validate a single task specification from a JSON file."""
    parsed = _read_json_file(path)
    return _validate_task_dict(parsed)


def load_task_suite(path: str | Path) -> list[dict[str, Any]]:
    """Load and strictly validate a task suite (list or {'tasks': [...]}) from a JSON file."""
    parsed = _read_json_file(path)
    raw_tasks: Any
    if isinstance(parsed, list):
        raw_tasks = parsed
    elif isinstance(parsed, dict) and "tasks" in parsed:
        raw_tasks = parsed["tasks"]
    else:
        raise ValueError(
            "Task suite JSON must be a list of tasks or an object containing a 'tasks' list"
        )

    if not isinstance(raw_tasks, list):
        _fail(f"'tasks' must be a list, got {type(raw_tasks).__name__}")
    if not raw_tasks:
        raise ValueError("Task suite must contain at least one task")

    return [_validate_task_dict(item, index=idx) for idx, item in enumerate(raw_tasks)]


def _validate_budget_overrides(raw_budget: dict[str, Any]) -> dict[str, Any]:
    validated: dict[str, Any] = {}
    for key, value in raw_budget.items():
        if key not in _BUDGET_ALL_FIELDS:
            raise ValueError(f"Unknown budget override key: {key!r}")
        if key in _BUDGET_POSITIVE_INT_FIELDS:
            if type(value) is not int or value < 1:
                raise ValueError(f"Budget field {key!r} must be an integer >= 1, got {value!r}")
            validated[key] = value
        elif key in _BUDGET_NON_NEGATIVE_INT_FIELDS:
            if type(value) is not int or value < 0:
                raise ValueError(f"Budget field {key!r} must be an integer >= 0, got {value!r}")
            validated[key] = value
        elif key in _BUDGET_FLOAT_FIELDS:
            if type(value) not in (int, float) or float(value) <= 0.0:
                raise ValueError(f"Budget field {key!r} must be a number > 0, got {value!r}")
            validated[key] = float(value)
    return validated


def load_runtime_config(path: str | Path) -> tuple[EngineConfig, dict[str, Any]]:
    """Load runtime JSON config into an EngineConfig and optional RunBudget overrides."""
    parsed = _read_json_file(path)
    if not isinstance(parsed, dict):
        _fail(f"Runtime config JSON must be an object, got {type(parsed).__name__}")

    engine_kwargs: dict[str, Any] = {}
    raw_budget: dict[str, Any] = {}

    if "engine" in parsed:
        engine_section = parsed["engine"]
        if not isinstance(engine_section, dict):
            _fail(
                f"'engine' section must be a JSON object, got {type(engine_section).__name__}"
            )
        for key, value in engine_section.items():
            if key not in _ENGINE_CONFIG_FIELDS:
                raise ValueError(f"Unknown EngineConfig key in 'engine' section: {key!r}")
            engine_kwargs[key] = value

    for section_key in ("budget", "budget_overrides"):
        if section_key in parsed:
            budget_section = parsed[section_key]
            if not isinstance(budget_section, dict):
                _fail(
                    f"'{section_key}' section must be a JSON object, "
                    f"got {type(budget_section).__name__}"
                )
            raw_budget.update(budget_section)

    for key, value in parsed.items():
        if key in _CONFIG_SECTION_KEYS:
            continue
        if key in _ENGINE_CONFIG_FIELDS:
            engine_kwargs[key] = value
        elif key in _BUDGET_ALL_FIELDS:
            raw_budget[key] = value
        else:
            raise ValueError(f"Unknown runtime config key: {key!r}")

    engine_config = EngineConfig(**engine_kwargs)
    budget_overrides = _validate_budget_overrides(raw_budget)
    return engine_config, budget_overrides
