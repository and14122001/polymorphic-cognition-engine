from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import pytest

from pce import __version__
from pce.cli import main
from pce.config import EngineConfig, RunManifest


def test_engine_config_defaults_and_to_dict() -> None:
    cfg = EngineConfig()
    assert cfg.seed == 0
    assert cfg.max_candidates == 8
    assert cfg.max_recursive_cycles == 2
    assert cfg.max_repair_attempts == 2
    assert cfg.strict_grounding is True
    assert cfg.to_dict() == {
        "seed": 0,
        "max_candidates": 8,
        "max_recursive_cycles": 2,
        "max_repair_attempts": 2,
        "strict_grounding": True,
    }


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_candidates": 0},
        {"max_candidates": -1},
        {"max_recursive_cycles": -1},
        {"max_repair_attempts": -2},
        {"seed": True},
        {"max_candidates": False},
        {"strict_grounding": "yes"},
    ],
)
def test_engine_config_validation_errors(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        EngineConfig(**kwargs)


def test_engine_config_hash_is_deterministic_and_sensitive() -> None:
    cfg_a = EngineConfig(seed=42, max_candidates=4)
    cfg_b = EngineConfig(seed=42, max_candidates=4)
    cfg_c = EngineConfig(seed=43, max_candidates=4)

    assert cfg_a.config_hash() == cfg_b.config_hash()
    assert len(cfg_a.config_hash()) == 64
    assert cfg_a.config_hash() != cfg_c.config_hash()


def test_run_manifest_reproducibility_and_to_json() -> None:
    cfg = EngineConfig(seed=42)
    m1 = RunManifest.from_config(
        cfg,
        concept="screwdriver",
        timestamp_utc="2026-01-01T00:00:00Z",
    )
    m2 = RunManifest.from_config(
        cfg,
        concept="screwdriver",
        timestamp_utc="2026-01-01T00:00:00Z",
    )
    m3 = RunManifest.from_config(
        cfg,
        concept="hammer",
        timestamp_utc="2026-01-01T00:00:00Z",
    )

    assert m1 == m2
    assert m1.run_id == m2.run_id
    assert m1.run_id != m3.run_id
    assert m1.pce_version == __version__
    assert m1.config_hash == cfg.config_hash()

    raw_json = m1.to_json()
    parsed = json.loads(raw_json)
    assert parsed == m1.to_dict()
    assert raw_json == m2.to_json()


def test_cli_version(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["--version"])
    captured = capsys.readouterr()
    assert code == 0
    assert captured.out.strip() == __version__


def test_cli_manifest_json_and_text(capsys: pytest.CaptureFixture[str]) -> None:
    code_json = main(["manifest", "--seed", "42", "--concept", "screwdriver", "--json"])
    out_json = capsys.readouterr().out.strip()
    assert code_json == 0

    data = json.loads(out_json)
    expected = RunManifest.from_config(
        EngineConfig(seed=42),
        concept="screwdriver",
        timestamp_utc=data["created_at_utc"],
    )
    assert data == expected.to_dict()

    code_text = main(["manifest", "--seed", "42", "--concept", "screwdriver"])
    out_text = capsys.readouterr().out
    assert code_text == 0
    assert f"run_id: {expected.run_id}" in out_text


def test_cli_run_baseline_core_mode(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    real_import_module = importlib.import_module

    def missing_orchestration(name: str, package: str | None = None) -> Any:
        if name == "pce.orchestration":
            raise ModuleNotFoundError("No module named 'pce.orchestration'")
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", missing_orchestration)

    code = main(
        [
            "run",
            "--concept",
            "screwdriver",
            "--goal",
            "open_lid",
            "--constraint",
            "no_damage",
            "--constraint",
            "non_conductive",
            "--seed",
            "42",
            "--json",
        ]
    )
    out = capsys.readouterr().out.strip()
    assert code == 0

    payload = json.loads(out)
    assert payload["mode"] == "baseline_core"
    assert payload["manifest"]["seed"] == 42
    assert payload["concept_state"]["concept_id"] == "screwdriver"
    assert payload["concept_state"]["goal"] == {
        "objective": "open_lid",
        "constraints": ["no_damage", "non_conductive"],
    }
    assert len(payload["candidates"]) == 1
    assert payload["candidates"][0]["source_concepts"] == ["screwdriver"]


def test_cli_run_real_orchestrator_integration(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(
        [
            "run",
            "--concept",
            "screwdriver",
            "--goal",
            "open_lid",
            "--constraint",
            "no_damage",
            "--seed",
            "42",
            "--json",
        ]
    )
    out = capsys.readouterr().out.strip()
    assert code == 0

    payload = json.loads(out)
    assert payload["mode"] == "orchestrator"
    assert payload["manifest"]["seed"] == 42
    assert payload["report"]["concept"] == "screwdriver"
    assert payload["report"]["final_state"] in {"COMPLETED", "PARTIAL"}
    assert len(payload["report"]["candidates"]) >= 1
    assert len(payload["report"]["audit_events"]) >= 1


def test_cli_run_orchestrator_mode(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    recorded: dict[str, Any] = {}

    class FakeReport:
        def to_dict(self) -> dict[str, Any]:
            return {"status": "ok", "candidates": [{"candidate_id": "orch-c1"}]}

    class FakeOrchestrator:
        def __init__(self, *, seed: int) -> None:
            recorded["init_seed"] = seed

        def run(
            self,
            concept: str,
            *,
            context: dict[str, Any],
            goal: dict[str, Any],
            seed: int,
        ) -> FakeReport:
            recorded["concept"] = concept
            recorded["context"] = context
            recorded["goal"] = goal
            recorded["run_seed"] = seed
            return FakeReport()

    fake_module = types.ModuleType("pce.orchestration")
    fake_module.build_default_orchestrator = lambda *, seed: FakeOrchestrator(seed=seed)  # type: ignore[attr-defined]

    real_import_module = importlib.import_module

    def fake_import_module(name: str, package: str | None = None) -> Any:
        if name == "pce.orchestration":
            return fake_module
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", fake_import_module)

    code = main(
        [
            "run",
            "--concept",
            "screwdriver",
            "--goal",
            "rotate_fastener",
            "--constraint",
            "insulated",
            "--seed",
            "7",
            "--json",
        ]
    )
    out = capsys.readouterr().out.strip()
    assert code == 0

    payload = json.loads(out)
    assert payload["mode"] == "orchestrator"
    assert payload["manifest"]["seed"] == 7
    assert payload["report"] == {"status": "ok", "candidates": [{"candidate_id": "orch-c1"}]}
    assert recorded == {
        "init_seed": 7,
        "concept": "screwdriver",
        "context": {},
        "goal": {"objective": "rotate_fastener", "constraints": ["insulated"]},
        "run_seed": 7,
    }


def test_python_m_pce_entrypoint() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    env = dict(os.environ)
    existing_pythonpath = env.get("PYTHONPATH", "")
    src_path = str(repo_root / "src")
    env["PYTHONPATH"] = (
        f"{src_path}{os.pathsep}{existing_pythonpath}" if existing_pythonpath else src_path
    )

    res_ver = subprocess.run(
        [sys.executable, "-m", "pce", "--version"],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    assert res_ver.stdout.strip() == __version__

    res_manifest = subprocess.run(
        [
            sys.executable,
            "-m",
            "pce",
            "manifest",
            "--seed",
            "42",
            "--concept",
            "screwdriver",
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    data = json.loads(res_manifest.stdout.strip())
    assert data["seed"] == 42
    assert data["pce_version"] == __version__
