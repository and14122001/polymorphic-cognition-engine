"""Immutable audit events, canonical SHA-256 hashing, and append-only audit log."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from typing import Any


def _normalize_payload(value: Any) -> Any:
    """Convert arbitrary Python structures into deterministic JSON-serializable primitives."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Enum):
        return _normalize_payload(value.value)
    if isinstance(value, datetime):
        return value.isoformat()
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: _normalize_payload(getattr(value, field.name))
            for field in dataclasses.fields(value)
        }
    if isinstance(value, Mapping):
        return {
            str(k): _normalize_payload(v)
            for k, v in sorted(value.items(), key=lambda item: str(item[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_normalize_payload(item) for item in value]
    if isinstance(value, (set, frozenset)):
        normalized_items = [_normalize_payload(item) for item in value]
        return sorted(
            normalized_items,
            key=lambda item: json.dumps(item, sort_keys=True, separators=(",", ":")),
        )
    return str(value)


def canonical_json(payload: Any) -> str:
    """Serialize payload into a canonical, key-sorted, whitespace-free JSON string."""
    normalized = _normalize_payload(payload)
    return json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def canonical_hash(payload: Any) -> str:
    """Compute a deterministic SHA-256 hex digest over the canonical JSON of payload."""
    encoded = canonical_json(payload).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class AuditEvent:
    """Immutable audit trail entry conforming to orchestration-and-state-machine.md §8."""

    event_id: str
    run_id: str
    iteration_id: int
    timestamp: str
    stage: str
    actor: str
    input_hash: str
    output_hash: str
    status: str
    latency_ms: float
    model_ref: str | None = None
    tool_ref: str | None = None
    error_code: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "run_id": self.run_id,
            "iteration_id": self.iteration_id,
            "timestamp": self.timestamp,
            "stage": self.stage,
            "actor": self.actor,
            "input_hash": self.input_hash,
            "output_hash": self.output_hash,
            "status": self.status,
            "latency_ms": self.latency_ms,
            "model_ref": self.model_ref,
            "tool_ref": self.tool_ref,
            "error_code": self.error_code,
        }


class AuditLog:
    """Append-only audit log that preserves immutable AuditEvent history."""

    def __init__(self) -> None:
        self._events: list[AuditEvent] = []

    @property
    def events(self) -> tuple[AuditEvent, ...]:
        """Return a read-only tuple snapshot of recorded events."""
        return tuple(self._events)

    def __len__(self) -> int:
        return len(self._events)

    def append(self, event: AuditEvent) -> AuditEvent:
        self._events.append(event)
        return event

    def record(
        self,
        *,
        run_id: str,
        iteration_id: int,
        stage: str,
        actor: str,
        input_payload: Any,
        output_payload: Any,
        status: str,
        latency_ms: float,
        model_ref: str | None = None,
        tool_ref: str | None = None,
        error_code: str | None = None,
        event_id: str | None = None,
        timestamp: str | None = None,
    ) -> AuditEvent:
        event = AuditEvent(
            event_id=event_id or f"evt-{uuid.uuid4().hex[:12]}",
            run_id=run_id,
            iteration_id=iteration_id,
            timestamp=timestamp or datetime.now(UTC).isoformat(),
            stage=stage,
            actor=actor,
            input_hash=canonical_hash(input_payload),
            output_hash=canonical_hash(output_payload),
            status=status,
            latency_ms=round(max(0.0, latency_ms), 4),
            model_ref=model_ref,
            tool_ref=tool_ref,
            error_code=error_code,
        )
        return self.append(event)

    def to_list(self) -> list[dict[str, Any]]:
        return [event.to_dict() for event in self._events]
