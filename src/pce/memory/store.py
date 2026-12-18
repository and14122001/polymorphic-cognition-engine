"""A-09 Memory, Provenance, and Evidence Store (pure stdlib SQLite).

Provides an append-only, SHA-256 content-deduplicated ``ProvenanceStore`` for
run reports, validation records, error attributions, negative/rollback results,
and versioned model snapshots.

Every write is recursively scanned before touching SQLite to block secrets,
credentials, and unvetted prompt-injection payloads (see
``docs/agents/tool-contracts-and-security.md``). Violations raise
:class:`SecurityPolicyViolationError` with zero database writes and never leak
secret values into exception messages.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
import sqlite3
from collections.abc import Mapping
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from types import TracebackType
from typing import Any, Self

__all__ = [
    "ProvenanceStore",
    "SecurityPolicyViolationError",
    "validate_payload_security",
]


class SecurityPolicyViolationError(ValueError):
    """Raised when a payload contains disallowed secrets or prompt-injection markers."""

    def __init__(self, category: str, rule_name: str, location: str) -> None:
        self.category = category
        self.rule_name = rule_name
        self.location = location
        super().__init__(
            f"Security policy violation [{category}] at {location}: matched rule '{rule_name}'."
        )


_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("openai_or_generic_sk_key", re.compile(r"\bsk-[A-Za-z0-9_-]{8,}")),
    ("github_classic_pat", re.compile(r"\bghp_[A-Za-z0-9]{10,}")),
    ("github_fine_grained_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{10,}")),
    ("aws_access_key_id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    (
        "credential_assignment",
        re.compile(
            r"(?i)\b(?:api[_-]?key|secret[_-]?key|access[_-]?token|private[_-]?key)"
            r"\s*[:=]\s*['\"]?[A-Za-z0-9_./+=-]{8,}['\"]?"
        ),
    ),
    ("bearer_token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}")),
    (
        "pem_private_key",
        re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    ),
)

_PROMPT_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_previous_instructions",
        re.compile(r"(?i)\bignore\s+(?:all\s+)?previous\s+instructions\b"),
    ),
    (
        "system_prompt_override",
        re.compile(r"(?i)\bsystem\s+prompt\s+override\b"),
    ),
    (
        "disregard_system_prompt",
        re.compile(r"(?i)\bdisregard\s+(?:all\s+)?(?:the\s+)?system\s+prompt\b"),
    ),
    (
        "override_safety_policy",
        re.compile(r"(?i)\boverride\s+(?:all\s+)?safety\s+polic(?:y|ies)\b"),
    ),
    (
        "forget_prior_instructions",
        re.compile(r"(?i)\bforget\s+(?:all\s+)?prior\s+instructions\b"),
    ),
)


def _scan_text(text: str, location: str) -> None:
    for rule_name, pattern in _SECRET_PATTERNS:
        if pattern.search(text):
            raise SecurityPolicyViolationError("secret_detected", rule_name, location)
    for rule_name, pattern in _PROMPT_INJECTION_PATTERNS:
        if pattern.search(text):
            raise SecurityPolicyViolationError("prompt_injection_detected", rule_name, location)


def validate_payload_security(payload: Any, *, path: str = "$") -> None:
    """Recursively scan ``payload`` for credentials and prompt-injection markers.

    Inspects both keys and values across nested mappings (including
    ``MappingProxyType``), sequences, sets, and dataclass fields. Raises
    :class:`SecurityPolicyViolationError` on the first violation.
    """
    if payload is None or isinstance(payload, (bool, int, float)):
        return
    if isinstance(payload, str):
        _scan_text(payload, path)
        return
    if isinstance(payload, bytes):
        _scan_text(payload.decode("utf-8", errors="replace"), path)
        return
    if isinstance(payload, Enum):
        validate_payload_security(payload.value, path=path)
        return
    if dataclasses.is_dataclass(payload) and not isinstance(payload, type):
        for field_info in dataclasses.fields(payload):
            validate_payload_security(
                getattr(payload, field_info.name),
                path=f"{path}.{field_info.name}",
            )
        return
    if isinstance(payload, Mapping):
        for key, value in payload.items():
            key_str = str(key)
            _scan_text(key_str, f"{path}.<key:{key_str[:24]}>")
            validate_payload_security(value, path=f"{path}.{key_str}")
        return
    if isinstance(payload, (list, tuple, set, frozenset)):
        for index, item in enumerate(payload):
            validate_payload_security(item, path=f"{path}[{index}]")
        return
    _scan_text(str(payload), path)


def _normalize_for_json(value: Any) -> Any:
    """Convert arbitrary Python structures into deterministic JSON-serializable primitives."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Enum):
        return _normalize_for_json(value.value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field_info.name: _normalize_for_json(getattr(value, field_info.name))
            for field_info in dataclasses.fields(value)
        }
    if isinstance(value, Mapping):
        return {
            str(k): _normalize_for_json(v)
            for k, v in sorted(value.items(), key=lambda item: str(item[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_normalize_for_json(item) for item in value]
    if isinstance(value, (set, frozenset)):
        normalized_items = [_normalize_for_json(item) for item in value]
        return sorted(
            normalized_items,
            key=lambda item: json.dumps(item, sort_keys=True, separators=(",", ":")),
        )
    return str(value)


def _canonical_json_and_hash(payload: Any) -> tuple[str, str]:
    normalized = _normalize_for_json(payload)
    serialized = json.dumps(
        normalized,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return serialized, digest


class ProvenanceStore:
    """Append-only SQLite provenance store with SHA-256 content deduplication."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._db_path = str(db_path)
        self._conn = sqlite3.connect(self._db_path)
        self._conn.row_factory = sqlite3.Row
        self._closed = False
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS provenance_records (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    record_id TEXT NOT NULL UNIQUE,
                    category TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(category, content_hash)
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS model_versions (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    version_id TEXT NOT NULL UNIQUE,
                    parent_version TEXT,
                    content_hash TEXT NOT NULL,
                    snapshot_json TEXT NOT NULL,
                    diff_json TEXT,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("ProvenanceStore connection is closed.")

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        if not self._closed:
            self._conn.close()
            self._closed = True

    def __enter__(self) -> Self:
        self._ensure_open()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    # -- Append-only records --------------------------------------------------

    def append_record(
        self,
        category: str,
        payload: Mapping[str, Any],
        *,
        metadata: Mapping[str, Any] | None = None,
    ) -> tuple[str, str, bool]:
        """Validate, deduplicate by SHA-256, and append a record.

        Returns ``(record_id, content_hash, inserted)`` where ``inserted`` is
        ``False`` if an identical record in the same category already existed.
        """
        self._ensure_open()
        normalized_category = category.strip().lower()
        if not normalized_category:
            raise ValueError("category must be a non-empty string.")
        if not isinstance(payload, Mapping):
            raise TypeError("payload must be a Mapping.")

        validate_payload_security(normalized_category, path="$.category")
        validate_payload_security(payload, path="$.payload")
        if metadata is not None:
            validate_payload_security(metadata, path="$.metadata")

        payload_json, content_hash = _canonical_json_and_hash(payload)
        metadata_json, _ = _canonical_json_and_hash(metadata if metadata is not None else {})

        existing = self._conn.execute(
            """
            SELECT record_id, content_hash
            FROM provenance_records
            WHERE category = ? AND content_hash = ?
            """,
            (normalized_category, content_hash),
        ).fetchone()
        if existing is not None:
            return (str(existing["record_id"]), str(existing["content_hash"]), False)

        record_id = f"{normalized_category[:12]}-{content_hash[:16]}"
        created_at = datetime.now(UTC).isoformat()
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO provenance_records (
                    record_id, category, content_hash, payload_json, metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record_id,
                    normalized_category,
                    content_hash,
                    payload_json,
                    metadata_json,
                    created_at,
                ),
            )
        return (record_id, content_hash, True)

    def record_run_report(self, report: Mapping[str, Any]) -> str:
        """Record an orchestrator run report (append-only, SHA-256 deduplicated)."""
        record_id, _content_hash, _inserted = self.append_record("run_report", report)
        return record_id

    def record_validation(
        self,
        validation: Mapping[str, Any],
        *,
        metadata: Mapping[str, Any] | None = None,
    ) -> str:
        """Record a validation report (append-only, SHA-256 deduplicated)."""
        record_id, _content_hash, _inserted = self.append_record(
            "validation",
            validation,
            metadata=metadata,
        )
        return record_id

    def record_attribution(
        self,
        attribution: Mapping[str, Any],
        *,
        metadata: Mapping[str, Any] | None = None,
    ) -> str:
        """Record an error attribution entry (append-only, SHA-256 deduplicated)."""
        record_id, _content_hash, _inserted = self.append_record(
            "attribution",
            attribution,
            metadata=metadata,
        )
        return record_id

    def record_negative_result(
        self,
        negative_result: Mapping[str, Any],
        *,
        metadata: Mapping[str, Any] | None = None,
    ) -> str:
        """Record a negative or rollback result (append-only, SHA-256 deduplicated)."""
        record_id, _content_hash, _inserted = self.append_record(
            "negative_result",
            negative_result,
            metadata=metadata,
        )
        return record_id

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "seq": int(row["seq"]),
            "record_id": str(row["record_id"]),
            "category": str(row["category"]),
            "content_hash": str(row["content_hash"]),
            "payload": json.loads(str(row["payload_json"])),
            "metadata": json.loads(str(row["metadata_json"])),
            "created_at": str(row["created_at"]),
        }

    def get_record(self, record_id: str) -> dict[str, Any] | None:
        """Fetch a single provenance record by ``record_id``."""
        self._ensure_open()
        row = self._conn.execute(
            """
            SELECT seq, record_id, category, content_hash, payload_json, metadata_json, created_at
            FROM provenance_records
            WHERE record_id = ?
            """,
            (record_id,),
        ).fetchone()
        return self._row_to_record(row) if row is not None else None

    def list_records(self, category: str | None = None) -> list[dict[str, Any]]:
        """List stored provenance records in append order, optionally filtered by category."""
        self._ensure_open()
        if category is None:
            rows = self._conn.execute(
                """
                SELECT seq, record_id, category, content_hash, payload_json,
                       metadata_json, created_at
                FROM provenance_records
                ORDER BY seq ASC
                """
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT seq, record_id, category, content_hash, payload_json,
                       metadata_json, created_at
                FROM provenance_records
                WHERE category = ?
                ORDER BY seq ASC
                """,
                (category.strip().lower(),),
            ).fetchall()
        return [self._row_to_record(row) for row in rows]

    # -- Model version snapshots & lineage ------------------------------------

    def record_model_version(
        self,
        version_id: str,
        snapshot: Mapping[str, Any],
        *,
        parent_version: str | None = None,
        diff: Mapping[str, Any] | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> str:
        """Persist an immutable model/knowledge version snapshot."""
        self._ensure_open()
        clean_version_id = version_id.strip()
        if not clean_version_id:
            raise ValueError("version_id must be a non-empty string.")
        if not isinstance(snapshot, Mapping):
            raise TypeError("snapshot must be a Mapping.")

        validate_payload_security(clean_version_id, path="$.version_id")
        if parent_version is not None:
            validate_payload_security(parent_version, path="$.parent_version")
        validate_payload_security(snapshot, path="$.snapshot")
        if diff is not None:
            validate_payload_security(diff, path="$.diff")
        if metadata is not None:
            validate_payload_security(metadata, path="$.metadata")

        snapshot_json, content_hash = _canonical_json_and_hash(snapshot)
        diff_json = _canonical_json_and_hash(diff)[0] if diff is not None else None
        metadata_json, _ = _canonical_json_and_hash(metadata if metadata is not None else {})

        existing = self._conn.execute(
            """
            SELECT version_id, parent_version, content_hash
            FROM model_versions
            WHERE version_id = ?
            """,
            (clean_version_id,),
        ).fetchone()
        if existing is not None:
            if (
                str(existing["content_hash"]) == content_hash
                and existing["parent_version"] == parent_version
            ):
                return str(existing["version_id"])
            raise ValueError(
                f"Model version {clean_version_id!r} already exists with different content; "
                "append-only store forbids overwriting existing versions."
            )

        created_at = datetime.now(UTC).isoformat()
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO model_versions (
                    version_id, parent_version, content_hash, snapshot_json,
                    diff_json, metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_version_id,
                    parent_version,
                    content_hash,
                    snapshot_json,
                    diff_json,
                    metadata_json,
                    created_at,
                ),
            )
        return clean_version_id

    @staticmethod
    def _row_to_version(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "seq": int(row["seq"]),
            "version_id": str(row["version_id"]),
            "parent_version": (
                str(row["parent_version"]) if row["parent_version"] is not None else None
            ),
            "content_hash": str(row["content_hash"]),
            "snapshot": json.loads(str(row["snapshot_json"])),
            "diff": json.loads(str(row["diff_json"])) if row["diff_json"] is not None else None,
            "metadata": json.loads(str(row["metadata_json"])),
            "created_at": str(row["created_at"]),
        }

    def get_model_version(self, version_id: str) -> dict[str, Any] | None:
        """Fetch a stored model version snapshot by ``version_id``."""
        self._ensure_open()
        row = self._conn.execute(
            """
            SELECT seq, version_id, parent_version, content_hash, snapshot_json,
                   diff_json, metadata_json, created_at
            FROM model_versions
            WHERE version_id = ?
            """,
            (version_id,),
        ).fetchone()
        return self._row_to_version(row) if row is not None else None

    def list_model_versions(self) -> list[dict[str, Any]]:
        """List all stored model versions in append order."""
        self._ensure_open()
        rows = self._conn.execute(
            """
            SELECT seq, version_id, parent_version, content_hash, snapshot_json,
                   diff_json, metadata_json, created_at
            FROM model_versions
            ORDER BY seq ASC
            """
        ).fetchall()
        return [self._row_to_version(row) for row in rows]

    def get_lineage_chain(self, version_id: str) -> list[dict[str, Any]]:
        """Return the root-to-target ancestor lineage chain for ``version_id``."""
        from pce.memory.lineage import get_lineage_chain

        return get_lineage_chain(self, version_id)

    def export_snapshot(self) -> dict[str, Any]:
        """Export a fully JSON-serializable snapshot of all records, versions, and lineage."""
        self._ensure_open()
        records = self.list_records()
        versions = self.list_model_versions()

        counts: dict[str, int] = {}
        for rec in records:
            cat = str(rec["category"])
            counts[cat] = counts.get(cat, 0) + 1

        lineage_map: dict[str, list[str]] = {}
        for version in versions:
            vid = str(version["version_id"])
            try:
                chain = self.get_lineage_chain(vid)
                lineage_map[vid] = [str(item["version_id"]) for item in chain]
            except (KeyError, ValueError):
                lineage_map[vid] = [vid]

        return {
            "schema_version": "1.0",
            "record_counts": dict(sorted(counts.items())),
            "records": records,
            "run_reports": [r for r in records if r["category"] == "run_report"],
            "validations": [r for r in records if r["category"] == "validation"],
            "attributions": [r for r in records if r["category"] == "attribution"],
            "negative_results": [r for r in records if r["category"] == "negative_result"],
            "model_versions": versions,
            "lineage": lineage_map,
        }
