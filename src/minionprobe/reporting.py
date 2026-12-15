"""Rich terminal rendering and Markdown / JSON report formatting for MinionProbe."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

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
    """Render a diagnostic report clearly to the terminal using Rich."""
    color = {"healthy": "green", "degraded": "yellow", "broken": "red"}[report.overall_status]
    console.print(
        Panel.fit(
            f"[bold]Target:[/bold] {report.target_root}\n"
            f"[bold]Status:[/bold] [{color}]{report.overall_status.upper()}[/{color}]\n"
            f"[bold]Config:[/bold] {report.config_path or 'missing'} (valid={report.config_valid})\n"
            f"[bold]Provider / ActionPolicy:[/bold] {report.active_provider or 'n/a'} / {report.action_policy_mode or 'n/a'}\n"
            f"[bold]Runtime:[/bold] Python {report.environment.python_version} · OpenMinion {report.environment.openminion_version}",
            title="MinionProbe Diagnostic Audit",
            border_style=color,
        )
    )

    if report.findings:
        table = Table(title="Configuration & Integrity Findings", show_lines=True)
        table.add_column("Severity", width=10)
        table.add_column("Code", width=28)
        table.add_column("Details")
        table.add_column("Recommendation")
        for f in report.findings:
            sev_style = {"error": "bold red", "warning": "yellow", "info": "cyan"}[f.severity]
            table.add_row(
                f"[{sev_style}]{f.severity.upper()}[/{sev_style}]",
                f.code,
                f.message,
                f.recommendation,
            )
        console.print(table)
    else:
        console.print("[green]No configuration or integrity issues detected.[/green]")

    if report.databases:
        db_table = Table(title=f"SQLite Databases ({len(report.databases)} found)")
        db_table.add_column("Database")
        db_table.add_column("Integrity")
        db_table.add_column("Size", justify="right")
        db_table.add_column("Tables")
        for db in report.databases:
            status = "[green]OK[/green]" if db.integrity_ok else f"[red]FAIL ({db.error or db.integrity_detail})[/red]"
            tbl_summary = ", ".join(f"{k}({v})" for k, v in list(db.tables.items())[:5])
            if len(db.tables) > 5:
                tbl_summary += f" +{len(db.tables) - 5} more"
            db_table.add_row(db.name, status, f"{db.size_bytes:,} B", tbl_summary or "-")
        console.print(db_table)

    if agent_output is not None:
        meta_line = ""
        if turn_meta:
            meta_line = (
                f"\n[dim]OpenMinion run_id={turn_meta.get('run_id')} "
                f"session_id={turn_meta.get('session_id')} "
                f"tools={turn_meta.get('tools_invoked')}[/dim]"
            )
        console.print(
            Panel(
                f"[bold]Agent Verdict:[/bold] {agent_output.status.upper()}\n"
                f"{agent_output.summary}\n"
                f"[bold]Top Issues:[/bold] {', '.join(agent_output.top_issues) or 'none'}\n"
                f"[bold]Recommended Actions:[/bold] {'; '.join(agent_output.recommended_actions) or 'none'}"
                f"{meta_line}",
                title="OpenMinion Agent Structured Synthesis (output_type=AgentDiagnosisOutput)",
                border_style="blue",
            )
        )


def render_regression_report(console: Console, report: RegressionReport) -> None:
    """Render a regression suite summary table to the terminal."""
    color = "green" if report.failed_cases == 0 else "red"
    console.print(
        Panel.fit(
            f"[bold]Suite:[/bold] {report.suite_name}\n"
            f"[bold]Passed:[/bold] [{color}]{report.passed_cases}/{report.total_cases}[/{color}] "
            f"({report.total_duration_ms:.0f} ms)\n"
            f"[bold]Provider / Model:[/bold] {report.provider} / {report.model}\n"
            f"[bold]OpenMinion / Python:[/bold] {report.openminion_version} / {report.python_version}\n"
            f"[bold]JSONL Trace:[/bold] {report.trace_path or 'not written'}",
            title="MinionProbe Regression Report",
            border_style=color,
        )
    )

    table = Table(title="Regression Scenarios", show_lines=True)
    table.add_column("ID", width=22)
    table.add_column("Category", width=18)
    table.add_column("Result", width=8)
    table.add_column("Duration", justify="right", width=10)
    table.add_column("Details")
    for case in report.cases:
        badge = "[bold green]PASS[/bold green]" if case.passed else "[bold red]FAIL[/bold red]"
        step_notes: list[str] = []
        for s in case.steps:
            if s.failures:
                step_notes.append(f"step {s.step_index}: " + "; ".join(s.failures))
            elif s.error_type:
                step_notes.append(f"step {s.step_index}: expected {s.error_type}")
            else:
                tools_str = f" tools={s.tools_invoked}" if s.tools_invoked else ""
                appr_str = (
                    f" approvals={[a['approved'] for a in s.approvals_requested]}"
                    if s.approvals_requested
                    else ""
                )
                step_notes.append(f"step {s.step_index}: ok (run={str(s.run_id or '')[:8]}{tools_str}{appr_str})")
        table.add_row(
            case.id,
            case.category,
            badge,
            f"{case.duration_ms:.0f} ms",
            "\n".join(step_notes),
        )
    console.print(table)


def render_patch_result(console: Console, result: PatchExecutionResult) -> None:
    """Render a WRITE_SAFE patch execution result."""
    border = "green" if result.applied else "yellow"
    console.print(
        Panel.fit(
            f"[bold]Tool:[/bold] {result.tool_name} (min_scope=WRITE_SAFE, idempotent=False)\n"
            f"[bold]Target:[/bold] {result.target_path}\n"
            f"[bold]Approval Requested:[/bold] {result.approval_requested}\n"
            f"[bold]Operator Approved:[/bold] {result.approved}\n"
            f"[bold]Write Applied:[/bold] {result.applied}\n"
            f"[bold]Note:[/bold] {result.note}\n"
            f"[dim]run_id={result.run_id} session_id={result.session_id}[/dim]",
            title="OpenMinion ActionPolicy Guarded Write",
            border_style=border,
        )
    )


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
