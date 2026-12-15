"""Rich terminal rendering and Markdown / JSON report formatting for MinionProbe."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rich.console import Console
from rich.text import Text

from minionprobe.models import (
    AgentDiagnosisOutput,
    PatchExecutionResult,
    ProjectDiagnosticReport,
    RegressionReport,
)


def render_diagnostic_report(
    console: Console,
    report: ProjectDiagnosticReport,
    agent_output: AgentDiagnosisOutput | None = None,
    turn_meta: dict[str, Any] | None = None,
) -> None:
    colors = {"broken": "red", "healthy": "green", "degraded": "yellow"}
    console.print(
        Text(
            f"{report.overall_status.upper()} · {len(report.findings)} "
            f"{'finding' if len(report.findings) == 1 else 'findings'} · "
            f"{report.active_provider or '-'} / {report.action_policy_mode or '-'}",
            style=colors[report.overall_status],
        )
    )
    for finding in report.findings:
        console.print(Text(f"  {finding.severity.upper()} {finding.code}  {finding.field_path}"))
        if finding.severity == "error":
            console.print(Text("    " + finding.message))
    dbs = report.databases
    t = report.traces
    console.print(
        f"SQLite: {sum(not db.skipped for db in dbs)} checked, "
        f"{sum(db.skipped for db in dbs)} skipped, "
        f"{sum(not db.skipped and not db.integrity_ok for db in dbs)} failed"
        if dbs
        else "SQLite: none found"
    )
    if t.files_found:
        console.print(
            f"Traces: {t.files_checked} checked, {t.files_skipped} skipped, "
            f"{t.read_errors} unreadable, {t.error_events} error events, "
            f"{t.malformed_lines} malformed lines"
        )
    if agent_output and turn_meta:
        if turn_meta.get("synthesis_retry"):
            console.print(Text("Read-only synthesis retried with checked evidence.", style="yellow"))
        if turn_meta.get("validation_fallback"):
            console.print(Text("Static Fallback · " + agent_output.summary, style="yellow"))
        else:
            console.print(
                Text(f"Agent Verdict: {agent_output.status.upper()} · {agent_output.summary[:180]}")
            )
        console.print(Text("Tools: " + (", ".join(turn_meta["tools_invoked"]) or "none")))


def render_regression_report(console: Console, report: RegressionReport) -> None:
    console.print(
        Text(
            f"{report.model} · Passed: {report.passed_cases}/{report.total_cases} "
            f"({report.total_duration_ms / 1000:.1f}s)",
            style="red" if report.failed_cases else "green",
        )
    )
    for case in report.cases:
        console.print(Text(f"  {'PASS' if case.passed else 'FAIL'}  {case.id}"))
        for step in case.steps:
            for failure in step.failures:
                console.print(Text(f"    step {step.step_index + 1}: {failure}", style="red"))
    if report.trace_path:
        console.print(Text(f"Trace: {report.trace_path}"))


def render_patch_result(console: Console, result: PatchExecutionResult) -> None:
    style = "red" if not result.verified else ("green" if result.applied else "yellow")
    console.print(Text(result.note, style=style))
    console.print(Text(f"SHA-256: {result.before_hash[:12]} → {result.after_hash[:12]}"))
    if result.backup_path:
        console.print(Text(f"Backup: {Path(result.backup_path).name}"))
    if result.changes:
        console.print(Text("Changed: " + ", ".join(result.changes)))
    if result.recheck:
        console.print(Text(f"Re-check: {result.recheck.upper()}", style=style))


def regression_report_to_markdown(report: RegressionReport) -> str:
    """Serialize a RegressionReport into a clean Markdown report."""
    lines = [
        f"# MinionProbe Regression Report — {report.suite_name}",
        "",
        f"- **Generated:** {report.generated_at}",
        f"- **Provider / Model:** `{report.provider}` / `{report.model}`",
        f"- **OpenMinion SDK:** `{report.openminion_version}`",
        f"- **Python:** `{report.python_version}`",
        f"- **Result:** **{report.passed_cases}/{report.total_cases} passed** ({report.total_duration_ms:.0f} ms)",
        f"- **JSONL Trace:** `{report.trace_path or 'n/a'}`",
        "",
        "| Case ID | Category | Result | Duration (ms) | Tools / Approvals / Notes |",
        "|---|---|---|---:|---|",
    ]
    for case in report.cases:
        badge = "PASS" if case.passed else "FAIL"
        notes: list[str] = []
        for s in case.steps:
            if s.failures:
                notes.append(f"step {s.step_index} FAIL: {'; '.join(s.failures)}")
            elif s.error_type:
                notes.append(f"step {s.step_index}: expected {s.error_type}")
            else:
                parts = []
                if s.tools_invoked:
                    parts.append("tools=" + ",".join(s.tools_invoked))
                if s.approvals_requested:
                    parts.append(
                        "approvals=" + ",".join(str(a["approved"]) for a in s.approvals_requested)
                    )
                notes.append(f"step {s.step_index} ok" + (f" ({'; '.join(parts)})" if parts else ""))
        lines.append(
            f"| `{case.id}` | `{case.category}` | **{badge}** | {case.duration_ms:.1f} | {' <br> '.join(notes)} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_report_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
