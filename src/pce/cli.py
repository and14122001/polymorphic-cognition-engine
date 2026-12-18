"""Standard-library command-line interface for Polymorphic Cognition Engine."""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from pce import __version__
from pce.config import EngineConfig, RunManifest
from pce.core import Candidate, ConceptState
from pce.io.loaders import load_runtime_config, load_task_spec, load_task_suite
from pce.io.reporting import export_audit_bundle

_DEFAULT_BENCHMARK_TASKS: tuple[dict[str, Any], ...] = (
    {
        "concept": "screwdriver",
        "context": {"domain": "workshop"},
        "goal": {"objective": "open_lid", "constraints": ["no_damage"]},
        "constraints": ["no_damage"],
    },
    {
        "concept": "paperclip",
        "context": {"domain": "office"},
        "goal": {"objective": "fasten_sheets", "constraints": ["reusable"]},
        "constraints": ["reusable"],
    },
)


def _merge_unique(items: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    merged: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            merged.append(item)
    return merged


def _infer_export_format(output_path: str | Path) -> str:
    return "jsonl" if Path(output_path).suffix.lower() == ".jsonl" else "json"


def _emit_payload(
    payload: dict[str, Any],
    *,
    as_json: bool,
    output_path: str | None = None,
) -> None:
    if output_path is not None:
        export_audit_bundle(payload, output_path, fmt=_infer_export_format(output_path))
    if as_json:
        print(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False))
    else:
        print(json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False))


def _normalize_task_goal(
    task_spec: dict[str, Any],
    *,
    cli_goal: str | None = None,
    cli_constraints: Sequence[str] = (),
) -> tuple[dict[str, Any], list[str]]:
    raw_goal = task_spec.get("goal", "")
    task_constraints = list(task_spec.get("constraints", []))

    if isinstance(raw_goal, dict):
        goal_payload: dict[str, Any] = dict(raw_goal)
        goal_constraints = list(goal_payload.get("constraints", []))
        constraints = _merge_unique([*task_constraints, *goal_constraints, *cli_constraints])
        goal_payload["constraints"] = constraints
        if cli_goal is not None:
            goal_payload["objective"] = cli_goal
        elif "objective" not in goal_payload:
            goal_payload["objective"] = ""
        return goal_payload, constraints

    constraints = _merge_unique([*task_constraints, *cli_constraints])
    objective = cli_goal if cli_goal is not None else str(raw_goal)
    return {"objective": objective, "constraints": constraints}, constraints


class FallbackBenchmarkRunner:
    """Deterministic fallback benchmark runner used when pce.evaluation.harness is unavailable."""

    def run(
        self,
        *,
        suite: str = "default",
        ablations: Sequence[str] = (),
        seeds: Sequence[int] = (0,),
        tasks: Sequence[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        effective_seeds = list(seeds) if seeds else [0]
        effective_ablations = list(ablations)
        ablation_runs = effective_ablations if effective_ablations else ["none"]
        effective_tasks = (
            [dict(task) for task in tasks]
            if tasks is not None
            else [dict(task) for task in _DEFAULT_BENCHMARK_TASKS]
        )

        build_default_orchestrator: Any = None
        try:
            orch_module = importlib.import_module("pce.orchestration")
            build_default_orchestrator = getattr(orch_module, "build_default_orchestrator", None)
        except ModuleNotFoundError:
            build_default_orchestrator = None

        results: list[dict[str, Any]] = []
        negative_results: list[dict[str, Any]] = []
        completed_runs = 0
        total_candidates = 0
        total_feasible = 0

        for ablation_label in ablation_runs:
            for seed in effective_seeds:
                for task_index, task in enumerate(effective_tasks):
                    concept = str(task["concept"])
                    context = dict(task.get("context", {}))
                    goal_payload, constraints = _normalize_task_goal(task)

                    if callable(build_default_orchestrator):
                        orch = build_default_orchestrator(seed=seed)
                        report = orch.run(
                            concept,
                            context=context,
                            goal=goal_payload,
                            seed=seed,
                        )
                        report_dict = report.to_dict()
                        final_state = str(report_dict.get("final_state", "UNKNOWN"))
                        candidates = report_dict.get("candidates", [])
                        candidate_count = len(candidates) if isinstance(candidates, list) else 0
                        feasible_count = self._count_feasible(report_dict)
                        passed = final_state == "COMPLETED"
                        stop_reason = str(report_dict.get("stop_reason", final_state))

                        results.append(
                            {
                                "task_index": task_index,
                                "concept": concept,
                                "seed": seed,
                                "ablation": ablation_label,
                                "backend": "orchestrator",
                                "final_state": final_state,
                                "candidate_count": candidate_count,
                                "feasible_count": feasible_count,
                                "passed": passed,
                            }
                        )
                        total_candidates += candidate_count
                        total_feasible += feasible_count
                        if passed:
                            completed_runs += 1
                        if not passed or feasible_count == 0:
                            negative_results.append(
                                {
                                    "task_index": task_index,
                                    "concept": concept,
                                    "seed": seed,
                                    "ablation": ablation_label,
                                    "reason": stop_reason,
                                }
                            )
                    else:
                        config = EngineConfig(seed=seed)
                        manifest = RunManifest.from_config(config, concept=concept)
                        concept_state = ConceptState(
                            concept_id=concept,
                            constraints=[{"rule": item} for item in constraints],
                            context=context,
                            goal=goal_payload,
                        )
                        candidate = Candidate(
                            candidate_id=f"{manifest.run_id}-c1",
                            source_concepts=[concept_state.concept_id],
                            constraints_checked=[
                                {"rule": item, "status": "unchecked"} for item in constraints
                            ],
                            uncertainties=["orchestration_module_unavailable"],
                        )
                        results.append(
                            {
                                "task_index": task_index,
                                "concept": concept,
                                "seed": seed,
                                "ablation": ablation_label,
                                "backend": "baseline_core",
                                "final_state": "BASELINE_CORE",
                                "candidate_count": 1,
                                "feasible_count": 0,
                                "candidate_id": candidate.candidate_id,
                                "passed": False,
                            }
                        )
                        total_candidates += 1
                        negative_results.append(
                            {
                                "task_index": task_index,
                                "concept": concept,
                                "seed": seed,
                                "ablation": ablation_label,
                                "reason": "orchestration_module_unavailable",
                            }
                        )

        total_runs = len(results)
        summary = {
            "total_runs": total_runs,
            "completed_runs": completed_runs,
            "negative_count": len(negative_results),
            "total_candidates": total_candidates,
            "total_feasible": total_feasible,
            "pass_rate": round(completed_runs / total_runs, 6) if total_runs else 0.0,
        }
        return {
            "suite": suite,
            "seeds": effective_seeds,
            "ablations": effective_ablations,
            "results": results,
            "summary": summary,
            "negative_results": negative_results,
        }

    @staticmethod
    def _count_feasible(report_dict: dict[str, Any]) -> int:
        validation_report = report_dict.get("validation_report")
        if isinstance(validation_report, dict):
            candidate_reports = validation_report.get("candidate_reports")
            if isinstance(candidate_reports, list):
                return sum(
                    1
                    for rep in candidate_reports
                    if isinstance(rep, dict)
                    and (rep.get("verdict") == "PASS" or rep.get("status") == "feasible")
                )
        candidates = report_dict.get("candidates")
        if isinstance(candidates, list):
            return sum(
                1
                for cand in candidates
                if isinstance(cand, dict) and cand.get("status") == "feasible"
            )
        return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pce",
        description="Polymorphic Cognition Engine CLI",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="Print PCE version and exit.",
    )

    subparsers = parser.add_subparsers(dest="command")

    manifest_parser = subparsers.add_parser(
        "manifest",
        help="Generate a deterministic run manifest.",
    )
    manifest_parser.add_argument(
        "--seed",
        type=int,
        default=0,
        help="Deterministic random seed (default: 0).",
    )
    manifest_parser.add_argument(
        "--concept",
        type=str,
        default="",
        help="Optional concept name included in run_id derivation.",
    )
    manifest_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit structured JSON output.",
    )

    run_parser = subparsers.add_parser(
        "run",
        help="Run PCE for a target concept.",
    )
    run_parser.add_argument(
        "--concept",
        type=str,
        default=None,
        help="Target concept identifier (required unless provided via --task-file).",
    )
    run_parser.add_argument(
        "--goal",
        type=str,
        default=None,
        help="Optional objective string.",
    )
    run_parser.add_argument(
        "--constraint",
        dest="constraints",
        action="append",
        default=[],
        help="Constraint specification (may be repeated).",
    )
    run_parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Deterministic random seed (default: 0, or config seed if --config is used).",
    )
    run_parser.add_argument(
        "--task-file",
        dest="task_file",
        type=str,
        default=None,
        help="Optional path to a JSON task specification file.",
    )
    run_parser.add_argument(
        "--config",
        dest="config_path",
        type=str,
        default=None,
        help="Optional path to a JSON runtime configuration file.",
    )
    run_parser.add_argument(
        "--output",
        dest="output_path",
        type=str,
        default=None,
        help="Optional output path to export the structured audit bundle.",
    )
    run_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit compact structured JSON output.",
    )

    benchmark_parser = subparsers.add_parser(
        "benchmark",
        help="Run a benchmark suite via pce.evaluation.harness or deterministic fallback.",
    )
    benchmark_parser.add_argument(
        "--suite",
        type=str,
        default="default",
        help="Benchmark suite identifier (default: 'default').",
    )
    benchmark_parser.add_argument(
        "--ablation",
        dest="ablations",
        action="append",
        default=[],
        help="Ablation label to evaluate (may be repeated).",
    )
    benchmark_parser.add_argument(
        "--seed",
        dest="seeds",
        type=int,
        action="append",
        default=None,
        help="Deterministic seed to evaluate (may be repeated; default: [0]).",
    )
    benchmark_parser.add_argument(
        "--task-file",
        dest="task_file",
        type=str,
        default=None,
        help="Optional path to an external JSON task suite file.",
    )
    benchmark_parser.add_argument(
        "--output",
        dest="output_path",
        type=str,
        default=None,
        help="Optional output path to export the benchmark report.",
    )
    benchmark_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit compact single-line JSON output.",
    )

    return parser


def _handle_manifest(args: argparse.Namespace) -> int:
    config = EngineConfig(seed=args.seed)
    manifest = RunManifest.from_config(config, concept=args.concept)
    if args.as_json:
        print(manifest.to_json())
    else:
        for key, value in manifest.to_dict().items():
            print(f"{key}: {value}")
    return 0


def _handle_run(args: argparse.Namespace) -> int:
    budget_overrides: dict[str, Any] = {}
    if args.config_path is not None:
        loaded_config, budget_overrides = load_runtime_config(args.config_path)
        if args.seed is not None:
            config = EngineConfig(
                seed=args.seed,
                max_candidates=loaded_config.max_candidates,
                max_recursive_cycles=loaded_config.max_recursive_cycles,
                max_repair_attempts=loaded_config.max_repair_attempts,
                strict_grounding=loaded_config.strict_grounding,
            )
        else:
            config = loaded_config
    else:
        effective_seed = 0 if args.seed is None else args.seed
        config = EngineConfig(seed=effective_seed)

    context: dict[str, Any] = {}
    if args.task_file is not None:
        task_spec = load_task_spec(args.task_file)
        concept = args.concept if args.concept is not None else str(task_spec["concept"])
        context = dict(task_spec["context"])
        goal_payload, constraints = _normalize_task_goal(
            task_spec,
            cli_goal=args.goal,
            cli_constraints=args.constraints,
        )
    else:
        if args.concept is None:
            print(
                "error: --concept is required when --task-file is not provided",
                file=sys.stderr,
            )
            return 2
        concept = args.concept
        constraints = list(args.constraints)
        goal_payload = {
            "objective": "" if args.goal is None else args.goal,
            "constraints": constraints,
        }

    manifest = RunManifest.from_config(config, concept=concept)

    orch_module: Any = None
    build_default_orchestrator: Any = None
    try:
        orch_module = importlib.import_module("pce.orchestration")
        build_default_orchestrator = getattr(orch_module, "build_default_orchestrator", None)
    except ModuleNotFoundError:
        build_default_orchestrator = None

    if callable(build_default_orchestrator):
        if budget_overrides:
            run_budget_cls = getattr(orch_module, "RunBudget", None)
            if callable(run_budget_cls):
                orch = build_default_orchestrator(
                    seed=config.seed,
                    budget=run_budget_cls(**budget_overrides),
                )
            else:
                orch = build_default_orchestrator(seed=config.seed)
        else:
            orch = build_default_orchestrator(seed=config.seed)

        report = orch.run(
            concept,
            context=context,
            goal=goal_payload,
            seed=config.seed,
        )
        payload: dict[str, Any] = {
            "mode": "orchestrator",
            "manifest": manifest.to_dict(),
            "report": report.to_dict(),
        }
    else:
        concept_state = ConceptState(
            concept_id=concept,
            constraints=[{"rule": item} for item in constraints],
            context=context,
            goal=goal_payload,
        )
        candidate = Candidate(
            candidate_id=f"{manifest.run_id}-c1",
            source_concepts=[concept],
            constraints_checked=[
                {"rule": item, "status": "unchecked"} for item in constraints
            ],
            uncertainties=["orchestration_module_unavailable"],
        )
        payload = {
            "mode": "baseline_core",
            "manifest": manifest.to_dict(),
            "concept_state": asdict(concept_state),
            "candidates": [asdict(candidate)],
        }

    _emit_payload(payload, as_json=args.as_json, output_path=args.output_path)
    return 0


def _handle_benchmark(args: argparse.Namespace) -> int:
    seeds = list(args.seeds) if args.seeds else [0]
    ablations = list(args.ablations)
    tasks = load_task_suite(args.task_file) if args.task_file is not None else None

    run_benchmark_suite: Any = None
    try:
        harness_module = importlib.import_module("pce.evaluation.harness")
        run_benchmark_suite = getattr(harness_module, "run_benchmark_suite", None)
    except ModuleNotFoundError:
        run_benchmark_suite = None

    if callable(run_benchmark_suite):
        raw_result = run_benchmark_suite(
            suite=args.suite,
            ablations=ablations,
            seeds=seeds,
            tasks=tasks,
        )
        benchmark_data = raw_result.to_dict() if hasattr(raw_result, "to_dict") else raw_result
        payload: dict[str, Any] = {
            "mode": "evaluation_harness",
            "benchmark": benchmark_data,
        }
    else:
        runner = FallbackBenchmarkRunner()
        benchmark_data = runner.run(
            suite=args.suite,
            ablations=ablations,
            seeds=seeds,
            tasks=tasks,
        )
        payload = {
            "mode": "fallback_benchmark",
            "benchmark": benchmark_data,
        }

    _emit_payload(payload, as_json=args.as_json, output_path=args.output_path)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the `pce` CLI."""
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.version:
        print(__version__)
        return 0

    if args.command == "manifest":
        return _handle_manifest(args)

    if args.command == "run":
        return _handle_run(args)

    if args.command == "benchmark":
        return _handle_benchmark(args)

    parser.print_help()
    return 0
