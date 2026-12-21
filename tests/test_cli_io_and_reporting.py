from __future__ import annotations

import importlib
import json
import types
from pathlib import Path
from typing import Any

import pytest

from pce.cli import FallbackBenchmarkRunner, main
from pce.config import EngineConfig
from pce.io import (
    attach_provenance_snapshot,
    export_audit_bundle,
    load_runtime_config,
    load_task_spec,
    load_task_suite,
)
from pce.orchestration import RunBudget


def _write_json(path: Path, data: Any) -> Path:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# C1: External JSON loaders and secret filtering
# ---------------------------------------------------------------------------


def test_load_task_spec_valid_and_defaults(tmp_path: Path) -> None:
    minimal_path = _write_json(tmp_path / "minimal.json", {"concept": "  hammer  "})
    minimal = load_task_spec(minimal_path)
    assert minimal == {
        "concept": "hammer",
        "context": {},
        "goal": "",
        "constraints": [],
    }

    rich_path = _write_json(
        tmp_path / "rich.json",
        {
            "concept": "screwdriver",
            "context": {"domain": "workshop", "temperature_c": 22},
            "goal": {"objective": "open_lid", "constraints": ["no_damage"]},
            "constraints": ["non_conductive"],
        },
    )
    rich = load_task_spec(rich_path)
    assert rich["concept"] == "screwdriver"
    assert rich["context"] == {"domain": "workshop", "temperature_c": 22}
    assert rich["goal"] == {"objective": "open_lid", "constraints": ["no_damage"]}
    assert rich["constraints"] == ["non_conductive"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"concept": ""},
        {"concept": "   "},
        {"concept": 123},
        {"concept": "screwdriver", "context": ["not", "a", "dict"]},
        {"concept": "screwdriver", "goal": 42},
        {"concept": "screwdriver", "goal": {"objective": 99}},
        {"concept": "screwdriver", "goal": {"constraints": "not-a-list"}},
        {"concept": "screwdriver", "constraints": "single_string"},
        {"concept": "screwdriver", "constraints": ["ok", 123]},
        ["not", "an", "object"],
    ],
)
def test_load_task_spec_validation_errors(tmp_path: Path, payload: Any) -> None:
    path = _write_json(tmp_path / "bad_task.json", payload)
    with pytest.raises(ValueError):
        load_task_spec(path)


def test_load_task_spec_invalid_json(tmp_path: Path) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid JSON"):
        load_task_spec(path)


def test_load_task_suite_list_and_wrapped_object(tmp_path: Path) -> None:
    tasks_data = [
        {"concept": "screwdriver", "goal": "open_lid", "constraints": ["no_damage"]},
        {"concept": "paperclip", "context": {"room": "office"}},
    ]
    list_path = _write_json(tmp_path / "suite_list.json", tasks_data)
    wrapped_path = _write_json(tmp_path / "suite_obj.json", {"tasks": tasks_data})

    suite_a = load_task_suite(list_path)
    suite_b = load_task_suite(wrapped_path)
    assert suite_a == suite_b
    assert len(suite_a) == 2
    assert suite_a[0]["concept"] == "screwdriver"
    assert suite_a[1]["context"] == {"room": "office"}


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"tasks": []},
        {"tasks": "not_a_list"},
        {"other": [{"concept": "a"}]},
        [{"concept": "ok"}, {"goal": "missing_concept"}],
    ],
)
def test_load_task_suite_validation_errors(tmp_path: Path, payload: Any) -> None:
    path = _write_json(tmp_path / "bad_suite.json", payload)
    with pytest.raises(ValueError):
        load_task_suite(path)


def test_load_runtime_config_flat_and_nested(tmp_path: Path) -> None:
    flat_path = _write_json(
        tmp_path / "flat_config.json",
        {
            "seed": 11,
            "max_candidates": 6,
            "strict_grounding": False,
            "max_total_model_calls": 16,
            "max_wall_clock_seconds": 12.5,
        },
    )
    cfg_flat, budget_flat = load_runtime_config(flat_path)
    assert cfg_flat == EngineConfig(seed=11, max_candidates=6, strict_grounding=False)
    assert budget_flat == {"max_total_model_calls": 16, "max_wall_clock_seconds": 12.5}
    assert RunBudget(**budget_flat).max_total_model_calls == 16

    nested_path = _write_json(
        tmp_path / "nested_config.json",
        {
            "engine": {"seed": 9, "max_recursive_cycles": 1},
            "budget_overrides": {
                "max_calls_per_agent": 4,
                "max_repair_attempts": 1,
                "max_recursive_cycles": 2,
            },
        },
    )
    cfg_nested, budget_nested = load_runtime_config(nested_path)
    assert cfg_nested == EngineConfig(seed=9, max_recursive_cycles=1)
    assert budget_nested == {
        "max_calls_per_agent": 4,
        "max_repair_attempts": 1,
        "max_recursive_cycles": 2,
    }


@pytest.mark.parametrize(
    "payload",
    [
        ["not", "a", "dict"],
        {"unknown_key": 1},
        {"engine": "not_a_dict"},
        {"budget": "not_a_dict"},
        {"seed": True},
        {"max_candidates": 0},
        {"budget": {"max_total_model_calls": 0}},
        {"budget": {"max_total_model_calls": True}},
        {"budget": {"max_wall_clock_seconds": 0}},
        {"budget": {"max_repair_attempts": -1}},
        {"budget": {"nonexistent_limit": 5}},
    ],
)
def test_load_runtime_config_validation_errors(tmp_path: Path, payload: Any) -> None:
    path = _write_json(tmp_path / "bad_cfg.json", payload)
    with pytest.raises(ValueError):
        load_runtime_config(path)


@pytest.mark.parametrize(
    "secret_payload",
    [
        {"concept": "screwdriver", "api_key": "plain"},
        {"concept": "screwdriver", "context": {"client_secret": "hidden"}},
        {"concept": "screwdriver", "context": {"auth_token": "abc"}},
        {"concept": "screwdriver", "context": {"db_password": "pw"}},
        {"concept": "screwdriver", "goal": "use sk-1234567890abcdef to call api"},
        {"concept": "screwdriver", "constraints": ["ghp_abcdef1234567890"]},
        {"concept": "screwdriver", "context": {"note": "Bearer eyJhbGciOiJIUzI1NiJ9"}},
        {"concept": "screwdriver", "context": {"pem": "-----BEGIN PRIVATE KEY-----"}},
    ],
)
def test_loaders_reject_sensitive_credentials(tmp_path: Path, secret_payload: dict[str, Any]) -> None:
    task_path = _write_json(tmp_path / "secret_task.json", secret_payload)
    with pytest.raises(ValueError, match="Sensitive credential"):
        load_task_spec(task_path)

    suite_path = _write_json(tmp_path / "secret_suite.json", {"tasks": [secret_payload]})
    with pytest.raises(ValueError, match="Sensitive credential"):
        load_task_suite(suite_path)


def test_runtime_config_rejects_sensitive_credentials(tmp_path: Path) -> None:
    cfg_path = _write_json(tmp_path / "secret_cfg.json", {"seed": 1, "api_key": "sk-test1234"})
    with pytest.raises(ValueError, match="Sensitive credential"):
        load_runtime_config(cfg_path)


# ---------------------------------------------------------------------------
# C2: Structured audit bundle export and optional ProvenanceStore integration
# ---------------------------------------------------------------------------


def test_export_audit_bundle_json_and_jsonl(tmp_path: Path) -> None:
    payload: dict[str, Any] = {
        "mode": "orchestrator",
        "manifest": {"run_id": "run-1234", "seed": 42},
        "report": {
            "concept": "screwdriver",
            "audit_events": [
                {"stage": "NORMALIZED", "seq": 1},
                {"stage": "COMPLETED", "seq": 2},
            ],
        },
    }

    json_out = export_audit_bundle(payload, tmp_path / "nested" / "dir" / "audit.json", fmt="json")
    assert json_out.exists()
    loaded = json.loads(json_out.read_text(encoding="utf-8"))
    assert loaded == payload

    jsonl_out = export_audit_bundle(payload, tmp_path / "nested" / "audit.jsonl", fmt="jsonl")
    assert jsonl_out.exists()
    lines = [line for line in jsonl_out.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 2
    assert json.loads(lines[0]) == {"seq": 1, "stage": "NORMALIZED"}
    assert json.loads(lines[1]) == {"seq": 2, "stage": "COMPLETED"}

    bench_payload = {
        "mode": "fallback_benchmark",
        "benchmark": {
            "suite": "default",
            "results": [{"concept": "a", "seed": 0}, {"concept": "b", "seed": 1}],
        },
    }
    bench_jsonl = export_audit_bundle(bench_payload, tmp_path / "bench.jsonl", fmt="jsonl")
    bench_lines = [json.loads(line) for line in bench_jsonl.read_text(encoding="utf-8").splitlines()]
    assert bench_lines == [{"concept": "a", "seed": 0}, {"concept": "b", "seed": 1}]

    with pytest.raises(ValueError, match="Unsupported export format"):
        export_audit_bundle(payload, tmp_path / "bad.xml", fmt="xml")


def test_provenance_snapshot_unavailable_fallback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    real_import_module = importlib.import_module

    def missing_memory_store(name: str, package: str | None = None) -> Any:
        if name == "pce.memory.store":
            raise ModuleNotFoundError("No module named 'pce.memory.store'")
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", missing_memory_store)

    payload = {"manifest": {"run_id": "run-abc"}, "report": {"status": "ok"}}
    enriched = attach_provenance_snapshot(payload)
    assert enriched["provenance_backend"] == "unavailable"
    assert "provenance_snapshot" not in enriched

    out_path = export_audit_bundle(
        payload,
        tmp_path / "with_prov_missing.json",
        fmt="json",
        include_provenance=True,
    )
    loaded = json.loads(out_path.read_text(encoding="utf-8"))
    assert loaded["provenance_backend"] == "unavailable"


def test_provenance_snapshot_when_memory_store_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeProvenanceStore:
        def __init__(self) -> None:
            self.records: dict[str, Any] = {}

        def record_report(self, run_id: str, report_payload: dict[str, Any]) -> None:
            self.records[run_id] = {"keys": sorted(report_payload.keys())}

        def snapshot(self) -> dict[str, Any]:
            return {"count": len(self.records), "records": self.records}

    fake_store_mod = types.ModuleType("pce.memory.store")
    fake_store_mod.ProvenanceStore = FakeProvenanceStore  # type: ignore[attr-defined]

    real_import_module = importlib.import_module

    def fake_import_module(name: str, package: str | None = None) -> Any:
        if name == "pce.memory.store":
            return fake_store_mod
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", fake_import_module)

    payload = {"manifest": {"run_id": "run-xyz"}, "report": {"final_state": "COMPLETED"}}
    enriched = attach_provenance_snapshot(payload)
    assert enriched["provenance_backend"] == "pce.memory.store"
    assert enriched["provenance_snapshot"] == {
        "count": 1,
        "records": {"run-xyz": {"keys": ["manifest", "report"]}},
    }


# ---------------------------------------------------------------------------
# C3: Backward-compatible CLI run extensions and benchmark subcommand
# ---------------------------------------------------------------------------


def test_cli_run_missing_concept_and_task_file_returns_nonzero(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["run", "--json"])
    captured = capsys.readouterr()
    assert code != 0
    assert "--concept" in captured.err


def test_cli_run_with_task_file_config_and_output(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    task_path = _write_json(
        tmp_path / "task.json",
        {
            "concept": "screwdriver",
            "context": {"domain": "workshop"},
            "goal": {"objective": "pry_lid", "constraints": ["no_damage"]},
            "constraints": ["non_conductive"],
        },
    )
    cfg_path = _write_json(
        tmp_path / "config.json",
        {
            "seed": 19,
            "max_candidates": 5,
            "budget": {"max_total_model_calls": 12, "max_wall_clock_seconds": 15.0},
        },
    )
    output_path = tmp_path / "exports" / "run_report.json"

    recorded: dict[str, Any] = {}

    class FakeReport:
        def to_dict(self) -> dict[str, Any]:
            return {
                "final_state": "COMPLETED",
                "candidates": [{"candidate_id": "c1", "status": "feasible"}],
                "audit_events": [{"stage": "COMPLETED"}],
            }

    class FakeOrchestrator:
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

    def fake_build(*, seed: int, budget: RunBudget | None = None) -> FakeOrchestrator:
        recorded["init_seed"] = seed
        recorded["budget"] = budget
        return FakeOrchestrator()

    fake_orch_mod = types.ModuleType("pce.orchestration")
    fake_orch_mod.build_default_orchestrator = fake_build  # type: ignore[attr-defined]
    fake_orch_mod.RunBudget = RunBudget  # type: ignore[attr-defined]

    real_import_module = importlib.import_module

    def fake_import_module(name: str, package: str | None = None) -> Any:
        if name == "pce.orchestration":
            return fake_orch_mod
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", fake_import_module)

    code = main(
        [
            "run",
            "--task-file",
            str(task_path),
            "--config",
            str(cfg_path),
            "--goal",
            "open_paint_can",
            "--constraint",
            "reusable",
            "--output",
            str(output_path),
            "--json",
        ]
    )
    out = capsys.readouterr().out.strip()
    assert code == 0

    payload = json.loads(out)
    assert payload["mode"] == "orchestrator"
    assert payload["manifest"]["seed"] == 19
    assert recorded["init_seed"] == 19
    assert recorded["run_seed"] == 19
    assert isinstance(recorded["budget"], RunBudget)
    assert recorded["budget"].max_total_model_calls == 12
    assert recorded["budget"].max_wall_clock_seconds == 15.0
    assert recorded["concept"] == "screwdriver"
    assert recorded["context"] == {"domain": "workshop"}
    assert recorded["goal"] == {
        "objective": "open_paint_can",
        "constraints": ["non_conductive", "no_damage", "reusable"],
    }

    assert output_path.exists()
    exported = json.loads(output_path.read_text(encoding="utf-8"))
    assert exported == payload


def test_cli_benchmark_with_evaluation_harness(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    suite_path = _write_json(
        tmp_path / "tasks.json",
        [{"concept": "coin", "goal": "turn_screw", "constraints": ["no_slip"]}],
    )
    output_path = tmp_path / "harness_out.json"
    captured_args: dict[str, Any] = {}

    def fake_run_benchmark_suite(
        *,
        suite: str,
        ablations: list[str],
        seeds: list[int],
        tasks: list[dict[str, Any]] | None,
    ) -> dict[str, Any]:
        captured_args["suite"] = suite
        captured_args["ablations"] = ablations
        captured_args["seeds"] = seeds
        captured_args["tasks"] = tasks
        return {
            "suite": suite,
            "seeds": seeds,
            "ablations": ablations,
            "results": [{"concept": "coin", "passed": True}],
            "summary": {"total_runs": 1, "pass_rate": 1.0},
            "negative_results": [],
        }

    fake_harness_mod = types.ModuleType("pce.evaluation.harness")
    fake_harness_mod.run_benchmark_suite = fake_run_benchmark_suite  # type: ignore[attr-defined]

    real_import_module = importlib.import_module

    def fake_import_module(name: str, package: str | None = None) -> Any:
        if name == "pce.evaluation.harness":
            return fake_harness_mod
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", fake_import_module)

    code = main(
        [
            "benchmark",
            "--suite",
            "phase2",
            "--ablation",
            "no_repair",
            "--ablation",
            "no_grounding",
            "--seed",
            "1",
            "--seed",
            "2",
            "--task-file",
            str(suite_path),
            "--output",
            str(output_path),
            "--json",
        ]
    )
    out = capsys.readouterr().out.strip()
    assert code == 0

    payload = json.loads(out)
    assert payload["mode"] == "evaluation_harness"
    assert payload["benchmark"]["suite"] == "phase2"
    assert captured_args == {
        "suite": "phase2",
        "ablations": ["no_repair", "no_grounding"],
        "seeds": [1, 2],
        "tasks": [
            {
                "concept": "coin",
                "context": {},
                "goal": "turn_screw",
                "constraints": ["no_slip"],
            }
        ],
    }
    assert output_path.exists()
    assert json.loads(output_path.read_text(encoding="utf-8")) == payload


def test_cli_benchmark_fallback_when_harness_missing(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    real_import_module = importlib.import_module

    def missing_harness(name: str, package: str | None = None) -> Any:
        if name == "pce.evaluation.harness":
            raise ModuleNotFoundError("No module named 'pce.evaluation.harness'")
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", missing_harness)

    output_path = tmp_path / "fallback_bench.jsonl"
    code = main(
        [
            "benchmark",
            "--suite",
            "smoke",
            "--ablation",
            "baseline",
            "--seed",
            "0",
            "--seed",
            "7",
            "--output",
            str(output_path),
            "--json",
        ]
    )
    out = capsys.readouterr().out.strip()
    assert code == 0

    payload = json.loads(out)
    assert payload["mode"] == "fallback_benchmark"
    bench = payload["benchmark"]
    assert bench["suite"] == "smoke"
    assert bench["seeds"] == [0, 7]
    assert bench["ablations"] == ["baseline"]
    assert len(bench["results"]) == 4  # 2 default tasks * 2 seeds * 1 ablation
    assert bench["summary"]["total_runs"] == 4
    assert isinstance(bench["negative_results"], list)

    assert output_path.exists()
    lines = [json.loads(line) for line in output_path.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 4


def test_fallback_benchmark_runner_without_orchestration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_import_module = importlib.import_module

    def missing_orch_and_harness(name: str, package: str | None = None) -> Any:
        if name in {"pce.evaluation.harness", "pce.orchestration"}:
            raise ModuleNotFoundError(f"No module named '{name}'")
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", missing_orch_and_harness)

    runner = FallbackBenchmarkRunner()
    res1 = runner.run(suite="core_only", seeds=[3], tasks=[{"concept": "wrench"}])
    res2 = runner.run(suite="core_only", seeds=[3], tasks=[{"concept": "wrench"}])
    assert res1 == res2
    assert res1["results"][0]["backend"] == "baseline_core"
    assert res1["summary"]["total_runs"] == 1
    assert res1["summary"]["negative_count"] == 1
    assert res1["negative_results"][0]["reason"] == "orchestration_module_unavailable"
