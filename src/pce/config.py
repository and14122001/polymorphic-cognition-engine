"""Engine configuration and reproducible run manifest contracts."""

from __future__ import annotations

import hashlib
import json
import platform
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pce import __version__


def _validate_int(value: Any, name: str, *, minimum: int | None = None) -> None:
    if type(value) is not int:
        raise ValueError(f"{name} must be an integer, got {type(value).__name__}")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}")


@dataclass(frozen=True)
class EngineConfig:
    """Immutable configuration controlling engine execution and reproducibility."""

    seed: int = 0
    max_candidates: int = 8
    max_recursive_cycles: int = 2
    max_repair_attempts: int = 2
    strict_grounding: bool = True

    def __post_init__(self) -> None:
        _validate_int(self.seed, "seed")
        _validate_int(self.max_candidates, "max_candidates", minimum=1)
        _validate_int(self.max_recursive_cycles, "max_recursive_cycles", minimum=0)
        _validate_int(self.max_repair_attempts, "max_repair_attempts", minimum=0)
        if type(self.strict_grounding) is not bool:
            raise ValueError(
                f"strict_grounding must be a bool, got {type(self.strict_grounding).__name__}"
            )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary representation of this config."""
        return {
            "seed": self.seed,
            "max_candidates": self.max_candidates,
            "max_recursive_cycles": self.max_recursive_cycles,
            "max_repair_attempts": self.max_repair_attempts,
            "strict_grounding": self.strict_grounding,
        }

    def config_hash(self) -> str:
        """Compute a canonical SHA-256 hex digest of this configuration."""
        canonical = json.dumps(
            self.to_dict(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class RunManifest:
    """Reproducible metadata record for a single engine run."""

    run_id: str
    seed: int
    pce_version: str
    python_version: str
    config_hash: str
    created_at_utc: str

    @classmethod
    def from_config(
        cls,
        config: EngineConfig,
        *,
        concept: str = "",
        timestamp_utc: str | None = None,
    ) -> RunManifest:
        """Create a deterministic RunManifest derived from config and concept."""
        cfg_hash = config.config_hash()
        id_payload = json.dumps(
            {
                "seed": config.seed,
                "config_hash": cfg_hash,
                "concept": concept,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        run_id = f"run-{hashlib.sha256(id_payload.encode('utf-8')).hexdigest()[:16]}"
        created_at = (
            timestamp_utc
            if timestamp_utc is not None
            else datetime.now(UTC).isoformat().replace("+00:00", "Z")
        )
        return cls(
            run_id=run_id,
            seed=config.seed,
            pce_version=__version__,
            python_version=platform.python_version(),
            config_hash=cfg_hash,
            created_at_utc=created_at,
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary representation of this manifest."""
        return {
            "run_id": self.run_id,
            "seed": self.seed,
            "pce_version": self.pce_version,
            "python_version": self.python_version,
            "config_hash": self.config_hash,
            "created_at_utc": self.created_at_utc,
        }

    def to_json(self) -> str:
        """Serialize this manifest as canonical JSON."""
        return json.dumps(
            self.to_dict(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
