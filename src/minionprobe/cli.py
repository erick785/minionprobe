"""MinionProbe Typer CLI — diagnose, regression-test, and safely patch OpenMinion 0.1 projects."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Any, Optional

import typer
from rich.console import Console
from rich.panel import Panel

from minionprobe import __version__
from minionprobe.config import load_provider_settings
from minionprobe.inspector import inspect_environment, inspect_openminion_project
from minionprobe.models import PatchProposal
from minionprobe.reporting import (
    regression_report_to_markdown,
    render_diagnostic_report,
    render_patch_result,
    render_regression_report,
    write_report_file,
)

app = typer.Typer(
    name="minionprobe",
    help=(
        "Local-first diagnostic, regression-testing, and human-approved patching CLI agent "
        "built on the OpenMinion 0.1 Python SDK."
    ),
    no_args_is_help=True,
)
console = Console()


def _resolve_settings(
    *,
    env_file: Optional[Path],
    provider: Optional[str],
    model: Optional[str],
    base_url: Optional[str],
    mock: bool,
):
    if mock:
        return None
    return load_provider_settings(
        env_file=env_file,
        provider_override=provider,
        model_override=model,
        base_url_override=base_url,
    )


def _interactive_approval(tool_name: str, args: dict[str, Any], approval_id: str) -> bool:
    console.print(
        Panel(
            f"[bold yellow]OpenMinion ActionPolicy Confirmation Required[/bold yellow]\n"
            f"[bold]Tool:[/bold] {tool_name} (WRITE_SAFE)\n"
            f"[bold]Approval ID:[/bold] {approval_id}\n"
            f"[bold]Arguments:[/bold]\n{json.dumps(args, indent=2)}",
            border_style="yellow",
        )
    )
    return typer.confirm("Approve this write operation?", default=False)


@app.command()
def version() -> None:
    """Show MinionProbe, OpenMinion SDK, and Python runtime versions."""
    info = inspect_environment()
    console.print(
        f"MinionProbe [bold]{__version__}[/bold] · "
        f"OpenMinion [bold]{info.openminion_version}[/bold] · "
        f"Python [bold]{info.python_version}[/bold] ({info.platform})"
    )
    for note in info.notes:
        console.print(f"[dim]Note: {note}[/dim]")


@app.command()
def diagnose(
    project_dir: Path = typer.Argument(
        Path("."),
        help="Path to the target OpenMinion project directory.",
    ),
    mock: bool = typer.Option(
        False,
        "--mock",
        help="Use MinionProbe's local deterministic OpenAI-compatible mock server (no API key needed).",
    ),
    static_only: bool = typer.Option(
        False,
        "--static-only",
        help="Run only fast read-only local diagnostics without booting an LLM Agent turn.",
    ),
    provider: Optional[str] = typer.Option(None, "--provider", help="Override provider (openai, ollama, cortensor, echo)."),
    model: Optional[str] = typer.Option(None, "--model", help="Override model name."),
    base_url: Optional[str] = typer.Option(None, "--base-url", help="Override provider base URL."),
    env_file: Optional[Path] = typer.Option(None, "--env-file", help="Path to .env file."),
    output: Optional[Path] = typer.Option(None, "--output", help="Write JSON diagnostic report to this path."),
    trace: Optional[Path] = typer.Option(None, "--trace", help="Write JSONL execution trace to this path."),
) -> None:
    """Audit an OpenMinion 0.1 project using read-only diagnostic tools (no side effects)."""
    if static_only:
        report = inspect_openminion_project(project_dir)
        render_diagnostic_report(console, report)
        if output is not None:
            write_report_file(output, report.model_dump_json(indent=2))
            console.print(f"[dim]Report written to {output}[/dim]")
        return

    from minionprobe.agent import run_agent_diagnosis
    from minionprobe.runtime import JsonlTraceWriter, open_probe_runtime

    settings = _resolve_settings(
        env_file=env_file,
        provider=provider,
        model=model,
        base_url=base_url,
        mock=mock,
    )
    trace_writer = JsonlTraceWriter(trace) if trace is not None else None

    with open_probe_runtime(settings=settings, use_mock=mock) as managed:
        report, agent_output, turn_meta = run_agent_diagnosis(
            managed=managed,
            target_project=project_dir,
            trace=trace_writer,
        )

    render_diagnostic_report(console, report, agent_output=agent_output, turn_meta=turn_meta)
    if output is not None:
        combined = {
            "diagnostic_report": report.model_dump(),
            "agent_diagnosis": agent_output.model_dump(),
            "turn_meta": turn_meta,
        }
        write_report_file(output, json.dumps(combined, indent=2))
        console.print(f"[dim]Report written to {output}[/dim]")


@app.command()
def regress(
    suite_path: Path = typer.Argument(
        Path("suites/default_regression.yaml"),
        help="Path to YAML regression suite definition.",
    ),
    target_project: Path = typer.Option(
        Path("examples/broken_agent_project"),
        "--target",
        help="Target OpenMinion project path substituted for {{TARGET_PROJECT}} in scenarios.",
    ),
    mock: bool = typer.Option(
        False,
        "--mock",
        help="Run against local deterministic OpenAI-compatible mock server (no API key needed).",
    ),
    provider: Optional[str] = typer.Option(None, "--provider", help="Override provider."),
    model: Optional[str] = typer.Option(None, "--model", help="Override model name."),
    base_url: Optional[str] = typer.Option(None, "--base-url", help="Override provider base URL."),
    env_file: Optional[Path] = typer.Option(None, "--env-file", help="Path to .env file."),
    report_md: Optional[Path] = typer.Option(
        Path("reports/regression_report.md"),
        "--report-md",
        help="Path to write Markdown regression report.",
    ),
    report_json: Optional[Path] = typer.Option(
        Path("reports/regression_report.json"),
        "--report-json",
        help="Path to write JSON regression report.",
    ),
    trace: Optional[Path] = typer.Option(
        Path("reports/regression_trace.jsonl"),
        "--trace",
        help="Path to write JSONL execution trace.",
    ),
) -> None:
    """Run a repeatable YAML regression suite through OpenMinion 0.1 durable sessions."""
    from minionprobe.runner import load_regression_suite, run_regression_suite
    from minionprobe.runtime import open_probe_runtime

    suite = load_regression_suite(suite_path)
    settings = _resolve_settings(
        env_file=env_file,
        provider=provider,
        model=model,
        base_url=base_url,
        mock=mock,
    )

    with open_probe_runtime(settings=settings, use_mock=mock, action_policy_mode="ask") as managed:
        report = run_regression_suite(
            managed=managed,
            suite=suite,
            target_project=target_project,
            trace_path=trace,
        )

    render_regression_report(console, report)
    if report_md is not None:
        write_report_file(report_md, regression_report_to_markdown(report))
        console.print(f"[dim]Markdown report: {report_md}[/dim]")
    if report_json is not None:
        write_report_file(report_json, report.model_dump_json(indent=2))
        console.print(f"[dim]JSON report: {report_json}[/dim]")

    if report.failed_cases > 0:
        raise typer.Exit(code=1)


@app.command()
def patch(
    project_dir: Path = typer.Argument(
        ...,
        help="Target OpenMinion project directory to diagnose and safely patch.",
    ),
    mock: bool = typer.Option(
        False,
        "--mock",
        help="Use local deterministic OpenAI-compatible mock server.",
    ),
    approve: bool = typer.Option(
        False,
        "--approve",
        help="Programmatically approve the WRITE_SAFE tool confirmation (for demos/CI).",
    ),
    reject: bool = typer.Option(
        False,
        "--reject",
        help="Programmatically reject the WRITE_SAFE tool confirmation (demonstrates safe no-op).",
    ),
    repro_out: Optional[Path] = typer.Option(
        None,
        "--repro-out",
        help="Instead of patching agents.json, propose writing a minimal repro script to this path.",
    ),
    provider: Optional[str] = typer.Option(None, "--provider", help="Override provider."),
    model: Optional[str] = typer.Option(None, "--model", help="Override model name."),
    base_url: Optional[str] = typer.Option(None, "--base-url", help="Override provider base URL."),
    env_file: Optional[Path] = typer.Option(None, "--env-file", help="Path to .env file."),
    trace: Optional[Path] = typer.Option(None, "--trace", help="Write JSONL execution trace."),
) -> None:
    """Propose and apply a guarded WRITE_SAFE patch through OpenMinion's ActionPolicy gate."""
    from minionprobe.agent import build_default_patch_proposal, run_guarded_patch
    from minionprobe.runtime import JsonlTraceWriter, open_probe_runtime

    if approve and reject:
        raise typer.BadParameter("Cannot specify both --approve and --reject.")

    report = inspect_openminion_project(project_dir)
    if repro_out is not None:
        proposal = PatchProposal(
            proposal_id="repro-script-1",
            kind="repro_script",
            target_path=str(repro_out.expanduser().resolve()),
            summary=f"Minimal diagnostic repro for {project_dir.name}",
            rationale="Creates a standalone Python script reproducing observed findings.",
        )
    else:
        proposal = build_default_patch_proposal(report)
        if proposal is None:
            console.print("[green]No config patches needed — project already passes config checks![/green]")
            return

    console.print(
        Panel.fit(
            f"[bold]Proposal:[/bold] {proposal.proposal_id} ({proposal.kind})\n"
            f"[bold]Target:[/bold] {proposal.target_path}\n"
            f"[bold]Summary:[/bold] {proposal.summary}",
            title="Proposed WRITE_SAFE Change",
            border_style="cyan",
        )
    )

    if approve:
        handler = lambda _t, _a, _id: True
    elif reject:
        handler = lambda _t, _a, _id: False
    else:
        handler = _interactive_approval

    settings = _resolve_settings(
        env_file=env_file,
        provider=provider,
        model=model,
        base_url=base_url,
        mock=mock,
    )
    trace_writer = JsonlTraceWriter(trace) if trace is not None else None

    with open_probe_runtime(settings=settings, use_mock=mock, action_policy_mode="ask") as managed:
        result = run_guarded_patch(
            managed=managed,
            proposal=proposal,
            approval_handler=handler,
            trace=trace_writer,
        )

    render_patch_result(console, result)


@app.command()
def demo(
    mock: bool = typer.Option(
        True,
        "--mock/--live",
        help="Run with the deterministic local mock server (--mock, default) or live .env model (--live).",
    ),
    suite_path: Path = typer.Option(
        Path("suites/default_regression.yaml"),
        "--suite",
        help="Regression suite YAML to execute during the demo.",
    ),
    source_fixture: Path = typer.Option(
        Path("examples/broken_agent_project"),
        "--fixture",
        help="Sample broken OpenMinion project copied into a temp sandbox for the demo.",
    ),
    env_file: Optional[Path] = typer.Option(None, "--env-file", help="Path to .env file for --live mode."),
) -> None:
    """Run an end-to-end MinionProbe showcase: diagnose -> reject write -> approve write -> regress."""
    from minionprobe.agent import (
        build_default_patch_proposal,
        run_agent_diagnosis,
        run_guarded_patch,
    )
    from minionprobe.runner import load_regression_suite, run_regression_suite
    from minionprobe.runtime import JsonlTraceWriter, open_probe_runtime

    settings = _resolve_settings(
        env_file=env_file,
        provider=None,
        model=None,
        base_url=None,
        mock=mock,
    )

    with tempfile.TemporaryDirectory(prefix="minionprobe-demo-") as tmp_dir:
        sandbox_project = Path(tmp_dir) / "target_project"
        shutil.copytree(source_fixture, sandbox_project)
        trace_path = Path("reports/demo_trace.jsonl")
        trace_writer = JsonlTraceWriter(trace_path)

        console.rule("[bold cyan]Step 1: Read-Only Diagnosis (min_scope=READ_ONLY)")
        with open_probe_runtime(settings=settings, use_mock=mock, action_policy_mode="ask") as managed:
            report_before, agent_diag, turn_meta = run_agent_diagnosis(
                managed=managed,
                target_project=sandbox_project,
                trace=trace_writer,
            )
            render_diagnostic_report(console, report_before, agent_output=agent_diag, turn_meta=turn_meta)

            proposal = build_default_patch_proposal(report_before)
            if proposal is not None:
                console.rule("[bold yellow]Step 2: Human-in-the-Loop Safe Patch — REJECTED (Safe No-Op)")
                before_bytes = Path(proposal.target_path).read_bytes()
                rejected = run_guarded_patch(
                    managed=managed,
                    proposal=proposal,
                    approval_handler=lambda _t, _a, _id: False,
                    trace=trace_writer,
                )
                after_reject_bytes = Path(proposal.target_path).read_bytes()
                render_patch_result(console, rejected)
                console.print(
                    f"[bold]File unchanged after rejection:[/bold] {before_bytes == after_reject_bytes}"
                )

                console.rule("[bold green]Step 3: Human-in-the-Loop Safe Patch — APPROVED")
                approved = run_guarded_patch(
                    managed=managed,
                    proposal=proposal,
                    approval_handler=lambda _t, _a, _id: True,
                    trace=trace_writer,
                )
                render_patch_result(console, approved)

                report_after = inspect_openminion_project(sandbox_project)
                console.print(
                    f"[bold]Post-patch project status:[/bold] "
                    f"[green]{report_after.overall_status.upper()}[/green] "
                    f"(findings: {len(report_before.findings)} -> {len(report_after.findings)})"
                )

            if suite_path.is_file():
                console.rule("[bold blue]Step 4: Repeatable Regression Suite (Durable Sessions + Traces)")
                suite = load_regression_suite(suite_path)
                reg_report = run_regression_suite(
                    managed=managed,
                    suite=suite,
                    target_project=sandbox_project,
                    trace_path=Path("reports/demo_regression_trace.jsonl"),
                )
                render_regression_report(console, reg_report)
                write_report_file(
                    Path("reports/demo_regression_report.md"),
                    regression_report_to_markdown(reg_report),
                )
                console.print("[dim]Saved reports/demo_regression_report.md and reports/demo_regression_trace.jsonl[/dim]")


if __name__ == "__main__":
    app()
