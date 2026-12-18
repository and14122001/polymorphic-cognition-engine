"""Lineage traversal and deterministic version diff utilities for PCE memory."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Mapping, Sequence
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

__all__ = [
    "compute_version_diff",
    "get_lineage_chain",
]


def _normalize_value(value: Any) -> Any:
    """Convert nested Python values into deterministic JSON-serializable structures."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Enum):
        return _normalize_value(value.value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field_info.name: _normalize_value(getattr(value, field_info.name))
            for field_info in dataclasses.fields(value)
        }
    if isinstance(value, Mapping):
        return {
            str(k): _normalize_value(v)
            for k, v in sorted(value.items(), key=lambda item: str(item[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_normalize_value(item) for item in value]
    if isinstance(value, (set, frozenset)):
        items = [_normalize_value(item) for item in value]
        return sorted(
            items,
            key=lambda item: json.dumps(item, sort_keys=True, separators=(",", ":")),
        )
    return str(value)


def _lookup_version(store_or_versions: Any, version_id: str) -> dict[str, Any] | None:
    """Resolve a single version record from a store, mapping, or sequence."""
    if hasattr(store_or_versions, "get_model_version") and callable(
        store_or_versions.get_model_version
    ):
        found = store_or_versions.get_model_version(version_id)
        return dict(found) if isinstance(found, Mapping) else None

    if isinstance(store_or_versions, Mapping):
        entry = store_or_versions.get(version_id)
        if entry is None:
            return None
        normalized = _normalize_value(entry)
        if isinstance(normalized, dict):
            normalized.setdefault("version_id", version_id)
            return normalized
        raise TypeError(f"Version entry for {version_id!r} must be a mapping.")

    if isinstance(store_or_versions, Sequence) and not isinstance(
        store_or_versions, (str, bytes)
    ):
        for item in store_or_versions:
            normalized = _normalize_value(item)
            if isinstance(normalized, dict) and str(normalized.get("version_id", "")) == version_id:
                return normalized
        return None

    raise TypeError(
        "store_or_versions must be a ProvenanceStore, Mapping[str, Mapping], or Sequence[Mapping]."
    )


def get_lineage_chain(store_or_versions: Any, version_id: str) -> list[dict[str, Any]]:
    """Trace the full ancestor lineage chain from root ancestor to ``version_id``.

    Guards against cycles in ``parent_version`` links and raises ``KeyError`` if
    ``version_id`` or any referenced ancestor is missing.
    """
    chain_reversed: list[dict[str, Any]] = []
    visited: set[str] = set()
    current_id: str | None = version_id

    while current_id is not None:
        if current_id in visited:
            raise ValueError(f"Cycle detected in model version lineage at {current_id!r}.")
        visited.add(current_id)

        record = _lookup_version(store_or_versions, current_id)
        if record is None:
            raise KeyError(f"Unknown model version in lineage: {current_id!r}.")

        chain_reversed.append(record)
        parent = record.get("parent_version")
        current_id = str(parent) if parent is not None and str(parent) != "" else None

    chain_reversed.reverse()
    return chain_reversed


def _diff_mappings(
    old_map: dict[str, Any],
    new_map: dict[str, Any],
    prefix: str,
    added: dict[str, Any],
    removed: dict[str, Any],
    modified: dict[str, dict[str, Any]],
) -> None:
    all_keys = sorted(set(old_map) | set(new_map))
    for key in all_keys:
        path = f"{prefix}.{key}" if prefix else key
        in_old = key in old_map
        in_new = key in new_map
        if not in_old and in_new:
            added[path] = new_map[key]
        elif in_old and not in_new:
            removed[path] = old_map[key]
        else:
            old_val = old_map[key]
            new_val = new_map[key]
            if old_val == new_val:
                continue
            if isinstance(old_val, dict) and isinstance(new_val, dict):
                _diff_mappings(old_val, new_val, path, added, removed, modified)
            else:
                modified[path] = {"old": old_val, "new": new_val}


def compute_version_diff(
    old_snapshot: Mapping[str, Any],
    new_snapshot: Mapping[str, Any],
) -> dict[str, Any]:
    """Compute a deterministic, JSON-serializable structural diff between two snapshots.

    Returns ``{"added": ..., "removed": ..., "modified": ...}`` keyed by sorted
    dotted field paths.
    """
    if not isinstance(old_snapshot, Mapping) or not isinstance(new_snapshot, Mapping):
        raise TypeError("old_snapshot and new_snapshot must both be Mapping instances.")

    old_norm = _normalize_value(old_snapshot)
    new_norm = _normalize_value(new_snapshot)

    added: dict[str, Any] = {}
    removed: dict[str, Any] = {}
    modified: dict[str, dict[str, Any]] = {}

    _diff_mappings(old_norm, new_norm, "", added, removed, modified)

    return {
        "added": dict(sorted(added.items())),
        "removed": dict(sorted(removed.items())),
        "modified": dict(sorted(modified.items())),
    }
