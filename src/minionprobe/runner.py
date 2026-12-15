"""Repeatable YAML regression suite runner backed by OpenMinion 0.1 durable sessions."""

from __future__ import annotations

import platform
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import yaml
from openminion import Agent

from minionprobe.models import (
    AgentDiagnosisOutput,
    RegressionCaseResult,
    RegressionReport,
    RegressionStepResult,
    RegressionSuite,
)
from minionprobe.runtime import (
    ApprovalRecorder,
    JsonlTraceWriter,
    ManagedProbeRuntime,
    summarize_delta_event,
)
from minionprobe.tools import ALL_PROBE_TOOLS, get_tool_audit_log

REGRESSION_SYSTEM_PROMPT = (
    "You are MinionProbe executing an automated OpenMinion 0.1 regression test case. "
    "Follow instructions precisely, call the appropriate read-only or write-safe tool when asked, "
    "and remember tokens across resumed turns in the same durable session."
)


def load_regression_suite(suite_path: str | Path) -> RegressionSuite:
    """Parse and validate a YAML regression suite file."""
    path = Path(suite_path).expanduser().resolve()
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return RegressionSuite.model_validate(raw)


def _expand_placeholders(text: str, *, target_project: Path, scratch_dir: Path) -> str:
    return (
        text.replace("{{TARGET_PROJECT}}", str(target_project))
        .replace("{{SCRATCH_DIR}}", str(scratch_dir))
    )


def run_regression_suite(
    *,
    managed: ManagedProbeRuntime,
    suite: RegressionSuite,
    target_project: str | Path | None = None,
    trace_path: Path | None = None,
) -> RegressionReport:
    """Execute all YAML regression cases through OpenMinion APIRuntime + Agent."""
    import openminion

    trace = JsonlTraceWriter(trace_path)
    audit = get_tool_audit_log()
    suite_start = time.perf_counter()

    resolved_target = (
        Path(target_project).expanduser().resolve()
        if target_project is not None
        else (
            Path(suite.target_project).expanduser().resolve()
            if suite.target_project
            else Path.cwd().resolve()
        )
    )

    trace.emit(
        "suite.start",
        data={
            "suite_name": suite.name,
            "provider": managed.settings.provider,
            "model": managed.settings.model,
            "target_project": str(resolved_target),
            "case_count": len(suite.cases),
        },
    )

    case_results: list[RegressionCaseResult] = []

    with tempfile.TemporaryDirectory(prefix="minionprobe-regress-") as scratch_tmp:
        scratch_dir = Path(scratch_tmp)

        for case in suite.cases:
            case_start = time.perf_counter()
            step_results: list[RegressionStepResult] = []
            output_type: Any = AgentDiagnosisOutput if case.use_structured_output else None

            agent: Agent[str, Any] = Agent(
                name=f"regress-{case.id}",
                runtime=managed.runtime,
                instructions=REGRESSION_SYSTEM_PROMPT,
                tools=list(ALL_PROBE_TOOLS),
                output_type=output_type,
                session_id=case.session_id,
            )

            for idx, step in enumerate(case.steps):
                prompt = _expand_placeholders(
                    step.prompt,
                    target_project=resolved_target,
                    scratch_dir=scratch_dir,
                )
                step_start = time.perf_counter()
                invocations_before = len(audit.invocations)
                writes_before = len(audit.write_invocations())

                approve_flag = True if step.approve_writes is None else bool(step.approve_writes)
                approval_recorder = ApprovalRecorder(
                    decision_fn=lambda _t, _a, _id, allow=approve_flag: allow,
                    trace=trace,
                    case_id=case.id,
                    step_index=idx,
                )

                trace.emit(
                    "step.start",
                    case_id=case.id,
                    step_index=idx,
                    session_id=agent.session_id,
                    data={"prompt": prompt[:240], "resume": step.resume},
                )

                def _on_delta(delta: object, c_id: str = case.id, s_idx: int = idx) -> None:
                    trace.emit(
                        "turn.delta",
                        case_id=c_id,
                        step_index=s_idx,
                        session_id=agent.session_id,
                        data=summarize_delta_event(delta),
                    )

                error_type: str | None = None
                error_message: str | None = None
                reply_text = ""
                run_id: str | None = None
                session_id: str | None = agent.session_id
                thread_id: str | None = None
                run_state: str | None = None

                try:
                    res = agent.run_stream(
                        prompt,
                        resume=step.resume,
                        timeout_seconds=step.timeout_seconds,
                        on_delta=_on_delta,
                        approval_callback=approval_recorder,
                    )
                    reply_text = res.text
                    run_id = res.run_id
                    session_id = res.session_id
                    thread_id = res.thread_id
                    run_state = res.run_state
                except Exception as exc:
                    error_type = type(exc).__name__
                    error_message = str(exc)
                    trace.emit(
                        "step.error",
                        case_id=case.id,
                        step_index=idx,
                        session_id=session_id,
                        data={"error_type": error_type, "error_message": error_message},
                    )

                step_ms = (time.perf_counter() - step_start) * 1000.0
                tools_invoked = [item["tool_name"] for item in audit.invocations[invocations_before:]]
                writes_occurred = len(audit.write_invocations()) > writes_before

                # Evaluate assertions
                failures: list[str] = []
                exp = step.expect
                if exp.expect_error:
                    if error_type is None:
                        failures.append("Expected an error to be raised, but turn succeeded.")
                    elif exp.expect_error_contains and (
                        exp.expect_error_contains.lower()
                        not in f"{error_type}: {error_message}".lower()
                    ):
                        failures.append(
                            f"Expected error matching {exp.expect_error_contains!r}, got {error_type}: {error_message}"
                        )
                else:
                    if error_type is not None:
                        failures.append(f"Unexpected {error_type}: {error_message}")
                    if exp.require_run_id and not run_id:
                        failures.append("Expected non-empty run_id from OpenMinion runtime.")
                    if exp.require_session_id and not session_id:
                        failures.append("Expected non-empty session_id from OpenMinion runtime.")
                    for needle in exp.contains:
                        if needle.lower() not in reply_text.lower():
                            failures.append(f"Reply missing expected substring {needle!r}.")
                    for forbidden in exp.not_contains:
                        if forbidden.lower() in reply_text.lower():
                            failures.append(f"Reply contained forbidden substring {forbidden!r}.")
                    for req_tool in exp.require_tool_called:
                        if req_tool not in tools_invoked:
                            failures.append(
                                f"Expected tool {req_tool!r} to be invoked; observed {tools_invoked}."
                            )
                    if exp.require_approval_called is not None:
                        got_approval = len(approval_recorder.records) > 0
                        if got_approval != exp.require_approval_called:
                            failures.append(
                                f"Expected approval_callback called={exp.require_approval_called}, got {got_approval}."
                            )
                    if exp.require_write_occurred is not None:
                        if writes_occurred != exp.require_write_occurred:
                            failures.append(
                                f"Expected write_occurred={exp.require_write_occurred}, got {writes_occurred}."
                            )

                step_passed = len(failures) == 0
                step_result = RegressionStepResult(
                    step_index=idx,
                    prompt=prompt,
                    passed=step_passed,
                    duration_ms=round(step_ms, 2),
                    run_id=run_id,
                    session_id=session_id,
                    thread_id=thread_id,
                    run_state=run_state,
                    reply_preview=reply_text[:280],
                    error_type=error_type,
                    error_message=error_message,
                    tools_invoked=tools_invoked,
                    approvals_requested=approval_recorder.records,
                    failures=failures,
                )
                step_results.append(step_result)
                trace.emit(
                    "step.complete",
                    case_id=case.id,
                    step_index=idx,
                    session_id=session_id,
                    run_id=run_id,
                    data={
                        "passed": step_passed,
                        "duration_ms": step_result.duration_ms,
                        "tools_invoked": tools_invoked,
                        "failures": failures,
                    },
                )

            case_ms = (time.perf_counter() - case_start) * 1000.0
            case_passed = all(s.passed for s in step_results)
            case_results.append(
                RegressionCaseResult(
                    id=case.id,
                    title=case.title,
                    category=case.category,
                    passed=case_passed,
                    duration_ms=round(case_ms, 2),
                    steps=step_results,
                )
            )

    total_ms = (time.perf_counter() - suite_start) * 1000.0
    passed_cases = sum(1 for c in case_results if c.passed)
    failed_cases = len(case_results) - passed_cases

    report = RegressionReport(
        suite_name=suite.name,
        provider=managed.settings.provider,
        model=managed.settings.model,
        openminion_version=str(getattr(openminion, "__version__", "unknown")),
        python_version=f"{sys.version.split()[0]} ({platform.machine()})",
        total_cases=len(case_results),
        passed_cases=passed_cases,
        failed_cases=failed_cases,
        total_duration_ms=round(total_ms, 2),
        trace_path=str(trace_path) if trace_path is not None else None,
        cases=case_results,
    )
    trace.emit(
        "suite.complete",
        data={
            "total_cases": report.total_cases,
            "passed_cases": report.passed_cases,
            "failed_cases": report.failed_cases,
            "total_duration_ms": report.total_duration_ms,
        },
    )
    return report
