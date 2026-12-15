"""OpenMinion 0.1 @tool definitions for MinionProbe (READ_ONLY diagnostics + WRITE_SAFE patching)."""

from __future__ import annotations

import json
import shutil
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openminion import tool

from minionprobe.inspector import (
    find_config_path,
    inspect_config_file,
    inspect_environment,
    inspect_openminion_project,
    inspect_project_databases,
    inspect_project_traces,
)


@dataclass
class ToolAuditLog:
    """Thread-safe record of tool executions observed during a MinionProbe run."""

    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    invocations: list[dict[str, Any]] = field(default_factory=list)

    def record(self, tool_name: str, scope: str, args: dict[str, Any], result_summary: str) -> None:
        with self._lock:
            self.invocations.append(
                {
                    "tool_name": tool_name,
                    "scope": scope,
                    "args": args,
                    "result_summary": result_summary,
                }
            )

    def names(self) -> list[str]:
        with self._lock:
            return [item["tool_name"] for item in self.invocations]

    def write_invocations(self) -> list[dict[str, Any]]:
        with self._lock:
            return [item for item in self.invocations if item["scope"] == "WRITE_SAFE"]

    def clear(self) -> None:
        with self._lock:
            self.invocations.clear()


_ACTIVE_AUDIT_LOG = ToolAuditLog()


def get_tool_audit_log() -> ToolAuditLog:
    """Return the active in-process tool audit recorder."""
    return _ACTIVE_AUDIT_LOG


def _deep_merge(base: dict[str, Any], updates: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in updates.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


@tool(
    name="inspect_project_config",
    description=(
        "Read-only audit of an OpenMinion 0.1 project's agents.json configuration, "
        "checking schema validity, action_policy safety, timeouts, inline API keys, "
        "and Cortensor/provider settings."
    ),
    min_scope="READ_ONLY",
    idempotent=True,
    tags=("diagnostic", "config"),
)
def inspect_project_config(project_dir: str) -> str:
    """Inspect agents.json in project_dir without modifying any files."""
    root = Path(project_dir).expanduser().resolve()
    config_path = find_config_path(root)
    if config_path is None:
        payload = {
            "project_dir": str(root),
            "config_found": False,
            "config_valid": False,
            "findings": [
                {
                    "code": "CONFIG_MISSING",
                    "severity": "error",
                    "message": f"No agents.json found under {root}",
                }
            ],
            "suggested_patches": [],
        }
    else:
        valid, provider, policy_mode, findings, patches = inspect_config_file(config_path)
        payload = {
            "project_dir": str(root),
            "config_found": True,
            "config_path": str(config_path),
            "config_valid": valid,
            "active_provider": provider,
            "action_policy_mode": policy_mode,
            "findings": [f.model_dump() for f in findings],
            "suggested_patches": patches,
        }
    _ACTIVE_AUDIT_LOG.record(
        "inspect_project_config",
        "READ_ONLY",
        {"project_dir": project_dir},
        f"config_valid={payload['config_valid']} findings={len(payload['findings'])}",
    )
    return json.dumps(payload, indent=2)


@tool(
    name="inspect_sqlite_databases",
    description=(
        "Read-only audit of all SQLite databases inside an OpenMinion .openminion/ "
        "data root using SQLite mode=ro and PRAGMA integrity_check."
    ),
    min_scope="READ_ONLY",
    idempotent=True,
    tags=("diagnostic", "sqlite"),
)
def inspect_sqlite_databases(project_dir: str) -> str:
    """Check SQLite integrity, journal mode, and table row counts in read-only mode."""
    root = Path(project_dir).expanduser().resolve()
    dbs = inspect_project_databases(root)
    payload = {
        "project_dir": str(root),
        "database_count": len(dbs),
        "all_healthy": all(db.integrity_ok for db in dbs),
        "databases": [db.model_dump() for db in dbs],
    }
    _ACTIVE_AUDIT_LOG.record(
        "inspect_sqlite_databases",
        "READ_ONLY",
        {"project_dir": project_dir},
        f"dbs={len(dbs)} all_healthy={payload['all_healthy']}",
    )
    return json.dumps(payload, indent=2)


@tool(
    name="inspect_run_traces",
    description=(
        "Read-only audit of JSONL run trace files in a target OpenMinion project, "
        "reporting event counts, malformed JSONL lines, and recorded error events."
    ),
    min_scope="READ_ONLY",
    idempotent=True,
    tags=("diagnostic", "traces"),
)
def inspect_run_traces(project_dir: str) -> str:
    """Inspect JSONL traces in project_dir without mutating files."""
    root = Path(project_dir).expanduser().resolve()
    summary = inspect_project_traces(root)
    payload = summary.model_dump()
    payload["project_dir"] = str(root)
    _ACTIVE_AUDIT_LOG.record(
        "inspect_run_traces",
        "READ_ONLY",
        {"project_dir": project_dir},
        f"files={summary.files_found} events={summary.total_events}",
    )
    return json.dumps(payload, indent=2)


@tool(
    name="inspect_runtime_environment",
    description=(
        "Read-only check of the active Python version, installed OpenMinion SDK version, "
        "and known compatibility advisories (such as Python 3.14 PEP 649 notes)."
    ),
    min_scope="READ_ONLY",
    idempotent=True,
    tags=("diagnostic", "environment"),
)
def inspect_runtime_environment() -> str:
    """Inspect Python and OpenMinion runtime environment."""
    info = inspect_environment()
    _ACTIVE_AUDIT_LOG.record(
        "inspect_runtime_environment",
        "READ_ONLY",
        {},
        f"python={info.python_version} openminion={info.openminion_version}",
    )
    return info.model_dump_json(indent=2)


@tool(
    name="inspect_full_project",
    description=(
        "Run a comprehensive read-only diagnostic audit (config, SQLite DBs, JSONL traces, "
        "and Python/SDK environment) of an OpenMinion 0.1 project."
    ),
    min_scope="READ_ONLY",
    idempotent=True,
    tags=("diagnostic", "audit"),
)
def inspect_full_project(project_dir: str) -> str:
    """Run all read-only OpenMinion diagnostics in one call."""
    report = inspect_openminion_project(project_dir)
    _ACTIVE_AUDIT_LOG.record(
        "inspect_full_project",
        "READ_ONLY",
        {"project_dir": project_dir},
        f"status={report.overall_status} findings={len(report.findings)}",
    )
    return report.model_dump_json(indent=2)


@tool(
    name="apply_config_patch",
    description=(
        "Apply a safe JSON deep-merge patch to an OpenMinion agents.json file. "
        "Classified as WRITE_SAFE (non-idempotent), so OpenMinion's ActionPolicy "
        "requires explicit operator confirmation before any file modification."
    ),
    min_scope="WRITE_SAFE",
    idempotent=False,
    tags=("patch", "write"),
)
def apply_config_patch(
    config_path: str,
    patch_json: str,
    create_backup: bool = True,
) -> str:
    """Deep-merge patch_json into an OpenMinion agents.json file with optional .bak backup."""
    target = Path(config_path).expanduser().resolve()
    if not target.is_file():
        return json.dumps(
            {
                "applied": False,
                "error": f"Config file does not exist: {target}",
            }
        )

    try:
        updates = json.loads(patch_json)
    except json.JSONDecodeError as exc:
        return json.dumps(
            {
                "applied": False,
                "error": f"Invalid patch_json: {exc}",
            }
        )
    if not isinstance(updates, dict):
        return json.dumps(
            {
                "applied": False,
                "error": "patch_json must decode to a JSON object.",
            }
        )

    original = json.loads(target.read_text(encoding="utf-8"))
    backup_path: str | None = None
    if create_backup:
        bak = target.with_suffix(target.suffix + ".bak")
        shutil.copy2(target, bak)
        backup_path = str(bak)

    merged = _deep_merge(original, updates)
    target.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")

    result = {
        "applied": True,
        "config_path": str(target),
        "backup_path": backup_path,
        "updated_keys": sorted(updates.keys()),
    }
    _ACTIVE_AUDIT_LOG.record(
        "apply_config_patch",
        "WRITE_SAFE",
        {"config_path": str(target), "updated_keys": sorted(updates.keys())},
        "applied=True",
    )
    return json.dumps(result, indent=2)


@tool(
    name="write_repro_script",
    description=(
        "Write a minimal, self-contained Python reproduction script for a diagnosed "
        "OpenMinion issue. Classified as WRITE_SAFE (non-idempotent) and gated by "
        "OpenMinion's ActionPolicy approval callback."
    ),
    min_scope="WRITE_SAFE",
    idempotent=False,
    tags=("patch", "repro", "write"),
)
def write_repro_script(output_path: str, script_title: str, script_body: str) -> str:
    """Write a minimal Python reproduction script to output_path."""
    target = Path(output_path).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    header = f'"""Minimal OpenMinion reproduction: {script_title}."""\n\n'
    content = script_body if script_body.lstrip().startswith('"""') else header + script_body
    if not content.endswith("\n"):
        content += "\n"
    target.write_text(content, encoding="utf-8")

    result = {
        "applied": True,
        "output_path": str(target),
        "bytes_written": len(content.encode("utf-8")),
        "script_title": script_title,
    }
    _ACTIVE_AUDIT_LOG.record(
        "write_repro_script",
        "WRITE_SAFE",
        {"output_path": str(target), "script_title": script_title},
        f"bytes={result['bytes_written']}",
    )
    return json.dumps(result, indent=2)


READ_ONLY_TOOLS = [
    inspect_project_config,
    inspect_sqlite_databases,
    inspect_run_traces,
    inspect_runtime_environment,
]

WRITE_SAFE_TOOLS = [
    apply_config_patch,
    write_repro_script,
]

ALL_PROBE_TOOLS = [
    *READ_ONLY_TOOLS,
    inspect_full_project,
    *WRITE_SAFE_TOOLS,
]
