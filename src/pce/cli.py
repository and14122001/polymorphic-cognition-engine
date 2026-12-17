"""Standard-library command-line interface for Polymorphic Cognition Engine."""

from __future__ import annotations

import argparse
import importlib
import json
from collections.abc import Sequence
from dataclasses import asdict
from typing import Any

from pce import __version__
from pce.config import EngineConfig, RunManifest
from pce.core import Candidate, ConceptState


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
        required=True,
        help="Target concept identifier.",
    )
    run_parser.add_argument(
        "--goal",
        type=str,
        default="",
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
        default=0,
        help="Deterministic random seed (default: 0).",
    )
    run_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit compact structured JSON output.",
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
    config = EngineConfig(seed=args.seed)
    manifest = RunManifest.from_config(config, concept=args.concept)
    constraints = list(args.constraints)
    goal_payload: dict[str, Any] = {
        "objective": args.goal,
        "constraints": constraints,
    }

    build_default_orchestrator: Any = None
    try:
        orch_module = importlib.import_module("pce.orchestration")
        build_default_orchestrator = getattr(orch_module, "build_default_orchestrator", None)
    except ModuleNotFoundError:
        build_default_orchestrator = None

    if callable(build_default_orchestrator):
        orch = build_default_orchestrator(seed=config.seed)
        report = orch.run(
            args.concept,
            context={},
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
            concept_id=args.concept,
            constraints=[{"rule": item} for item in constraints],
            goal=goal_payload,
        )
        candidate = Candidate(
            candidate_id=f"{manifest.run_id}-c1",
            source_concepts=[args.concept],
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

    if args.as_json:
        print(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False))
    else:
        print(json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False))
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

    parser.print_help()
    return 0
