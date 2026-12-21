"""Structured audit bundle export and optional ProvenanceStore integration."""

from __future__ import annotations

import copy
import importlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any


def _canonical_json_line(record: Any) -> str:
    return json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _extract_jsonl_records(payload: Mapping[str, Any]) -> list[Any]:
    """Select per-event or per-result records for JSONL export."""
    report = payload.get("report")
    if isinstance(report, Mapping):
        report_events = report.get("audit_events")
        if isinstance(report_events, list) and report_events:
            return list(report_events)

    direct_events = payload.get("audit_events")
    if isinstance(direct_events, list) and direct_events:
        return list(direct_events)

    benchmark = payload.get("benchmark")
    if isinstance(benchmark, Mapping):
        bench_results = benchmark.get("results")
        if isinstance(bench_results, list) and bench_results:
            return list(bench_results)

    direct_results = payload.get("results")
    if isinstance(direct_results, list) and direct_results:
        return list(direct_results)

    candidates = payload.get("candidates")
    if isinstance(candidates, list) and candidates:
        return list(candidates)

    return [dict(payload)]


def _register_with_provenance_store(
    store: Any,
    run_id: str,
    payload_copy: dict[str, Any],
) -> None:
    """Register report payload with a ProvenanceStore instance using duck-typed methods."""
    for method_name in ("record_report", "register_report", "record", "add", "put"):
        method = getattr(store, method_name, None)
        if not callable(method):
            continue
        try:
            method(run_id, payload_copy)
            return
        except TypeError:
            try:
                method(payload_copy)
                return
            except TypeError:
                continue


def _snapshot_from_provenance_store(store: Any, run_id: str) -> Any:
    """Read a JSON-serializable snapshot from a ProvenanceStore instance."""
    for method_name in ("snapshot", "to_dict", "export", "list_records"):
        method = getattr(store, method_name, None)
        if callable(method):
            return method()
    get_method = getattr(store, "get", None)
    if callable(get_method):
        return get_method(run_id)
    return {"registered_run_id": run_id}


def attach_provenance_snapshot(
    payload: Mapping[str, Any],
    *,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Optionally register payload in pce.memory.store.ProvenanceStore and attach a snapshot.

    If pce.memory.store is unavailable (ModuleNotFoundError), safely skips registration
    and annotates ``provenance_backend`` as ``"unavailable"``.
    """
    enriched: dict[str, Any] = copy.deepcopy(dict(payload))

    try:
        store_module = importlib.import_module("pce.memory.store")
    except ModuleNotFoundError:
        enriched["provenance_backend"] = "unavailable"
        return enriched

    store_cls = getattr(store_module, "ProvenanceStore", None)
    if store_cls is None or not callable(store_cls):
        enriched["provenance_backend"] = "unavailable"
        return enriched

    effective_run_id = run_id
    if effective_run_id is None:
        manifest = enriched.get("manifest")
        report = enriched.get("report")
        if isinstance(manifest, Mapping) and isinstance(manifest.get("run_id"), str):
            effective_run_id = manifest["run_id"]
        elif isinstance(report, Mapping) and isinstance(report.get("run_id"), str):
            effective_run_id = report["run_id"]
        else:
            effective_run_id = "unknown-run"

    store = store_cls()
    _register_with_provenance_store(store, effective_run_id, copy.deepcopy(enriched))
    snapshot = _snapshot_from_provenance_store(store, effective_run_id)
    enriched["provenance_backend"] = "pce.memory.store"
    enriched["provenance_snapshot"] = snapshot
    return enriched


def export_audit_bundle(
    payload: Mapping[str, Any],
    output_path: str | Path,
    *,
    fmt: str = "json",
    include_provenance: bool = False,
) -> Path:
    """Export a structured audit or benchmark bundle as sorted JSON or JSONL."""
    normalized_fmt = fmt.lower()
    if normalized_fmt not in {"json", "jsonl"}:
        raise ValueError(f"Unsupported export format: {fmt!r}. Expected 'json' or 'jsonl'.")

    data_to_write: Mapping[str, Any] = (
        attach_provenance_snapshot(payload) if include_provenance else payload
    )

    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    if normalized_fmt == "json":
        serialized = json.dumps(
            dict(data_to_write),
            sort_keys=True,
            indent=2,
            ensure_ascii=False,
        )
        dest.write_text(f"{serialized}\n", encoding="utf-8")
    else:
        records = _extract_jsonl_records(data_to_write)
        lines = [_canonical_json_line(record) for record in records]
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return dest
