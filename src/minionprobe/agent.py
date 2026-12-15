"""MinionProbe OpenMinion 0.1 Agent workflows: read-only diagnosis & human-approved patching."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from openminion import Agent, AgentOutputValidationError

from minionprobe.inspector import inspect_openminion_project
from minionprobe.models import (
    AgentDiagnosisOutput,
    PatchExecutionResult,
    PatchProposal,
    ProjectDiagnosticReport,
)
from minionprobe.runtime import (
    ApprovalHandler,
    ApprovalRecorder,
    JsonlTraceWriter,
    ManagedProbeRuntime,
    summarize_delta_event,
)
from minionprobe.tools import (
    READ_ONLY_TOOLS,
    WRITE_SAFE_TOOLS,
    get_tool_audit_log,
)

DIAGNOSIS_SYSTEM_PROMPT = (
    "You are MinionProbe, an OpenMinion 0.1 diagnostic agent. "
    "Use your read-only tools (`inspect_project_config`, `inspect_sqlite_databases`, "
    "`inspect_run_traces`, `inspect_runtime_environment`) to audit the target project. "
    "Never guess; base every issue and recommendation on tool outputs. "
    "Respond ONLY with valid JSON matching the AgentDiagnosisOutput schema: "
    '{"status": "healthy|degraded|broken", "summary": "...", '
    '"top_issues": [...], "recommended_actions": [...], "tools_used": [...]}.'
)

PATCH_SYSTEM_PROMPT = (
    "You are MinionProbe, a safe-patching agent for OpenMinion 0.1 projects. "
    "When asked to apply a configuration patch or write a reproduction script, "
    "invoke the appropriate WRITE_SAFE tool (`apply_config_patch` or `write_repro_script`) "
    "with the exact target path and payload provided. If the operator denies approval, "
    "do NOT retry the write; report clearly that the write was rejected as a safe no-op."
)


def run_agent_diagnosis(
    *,
    managed: ManagedProbeRuntime,
    target_project: str | Path,
    trace: JsonlTraceWriter | None = None,
    session_id: str | None = None,
) -> tuple[ProjectDiagnosticReport, AgentDiagnosisOutput, dict[str, Any]]:
    """Run deterministic read-only inspection + OpenMinion Agent structured diagnosis."""
    target_root = Path(target_project).expanduser().resolve()
    static_report = inspect_openminion_project(target_root)

    audit = get_tool_audit_log()
    start_idx = len(audit.invocations)

    agent: Agent[str, AgentDiagnosisOutput] = Agent(
        name="minionprobe-diagnose",
        runtime=managed.runtime,
        instructions=DIAGNOSIS_SYSTEM_PROMPT,
        tools=list(READ_ONLY_TOOLS),
        output_type=AgentDiagnosisOutput,
        session_id=session_id,
    )

    prompt = (
        f"[structured_diagnosis] Diagnose the OpenMinion project at project_dir={target_root} "
        "using your read-only inspection tools (inspect_project_config and inspect_sqlite_databases). "
        "Return JSON matching AgentDiagnosisOutput."
    )

    if trace is not None:
        trace.emit("diagnose.start", session_id=agent.session_id, data={"target_root": str(target_root)})

    def _on_delta(delta: object) -> None:
        if trace is not None:
            trace.emit(
                "turn.delta",
                session_id=agent.session_id,
                data=summarize_delta_event(delta),
            )

    try:
        result = agent.run_stream(prompt, on_delta=_on_delta)
        diagnosis_output = result.output
        turn_meta = {
            "run_id": result.run_id,
            "session_id": result.session_id,
            "thread_id": result.thread_id,
            "run_state": result.run_state,
            "tools_invoked": [item["tool_name"] for item in audit.invocations[start_idx:]],
            "raw_text": result.text,
            "validation_fallback": False,
        }
    except AgentOutputValidationError as exc:
        # Fallback cleanly if a live LLM wrapped JSON in prose that triggered the SDK edge case
        diagnosis_output = AgentDiagnosisOutput(
            status=static_report.overall_status,
            summary=exc.raw_text[:400] or "Agent output did not strictly match JSON schema.",
            top_issues=[f.code for f in static_report.findings[:5]],
            recommended_actions=[f.recommendation for f in static_report.findings[:5] if f.recommendation],
            tools_used=[item["tool_name"] for item in audit.invocations[start_idx:]],
        )
        turn_meta = {
            "run_id": None,
            "session_id": agent.session_id,
            "thread_id": None,
            "run_state": "output_validation_fallback",
            "tools_invoked": [item["tool_name"] for item in audit.invocations[start_idx:]],
            "raw_text": exc.raw_text,
            "validation_fallback": True,
        }

    if trace is not None:
        trace.emit(
            "diagnose.complete",
            session_id=turn_meta.get("session_id"),
            run_id=turn_meta.get("run_id"),
            data={
                "status": diagnosis_output.status,
                "tools_invoked": turn_meta["tools_invoked"],
            },
        )
    return static_report, diagnosis_output, turn_meta


def build_default_patch_proposal(report: ProjectDiagnosticReport) -> PatchProposal | None:
    """Combine suggested config fixes from a diagnostic report into one safe PatchProposal."""
    if not report.config_path or not report.suggested_patches:
        return None
    merged_patch: dict[str, Any] = {}
    summaries: list[str] = []

    def _merge(dst: dict[str, Any], src: dict[str, Any]) -> None:
        for k, v in src.items():
            if isinstance(v, dict) and isinstance(dst.get(k), dict):
                _merge(dst[k], v)
            else:
                dst[k] = v

    for item in report.suggested_patches:
        patch_obj = item.get("patch")
        if isinstance(patch_obj, dict):
            _merge(merged_patch, patch_obj)
        summary = str(item.get("summary") or "").strip()
        if summary:
            summaries.append(summary)

    if not merged_patch:
        return None

    return PatchProposal(
        proposal_id="config-autofix-1",
        kind="config_patch",
        target_path=report.config_path,
        summary="; ".join(summaries),
        patch_updates=merged_patch,
        rationale="Repairs configuration issues flagged by MinionProbe read-only audit.",
    )


def run_guarded_patch(
    *,
    managed: ManagedProbeRuntime,
    proposal: PatchProposal,
    approval_handler: ApprovalHandler,
    trace: JsonlTraceWriter | None = None,
    session_id: str | None = None,
) -> PatchExecutionResult:
    """Execute a WRITE_SAFE patch proposal via OpenMinion's ActionPolicy approval callback."""
    audit = get_tool_audit_log()
    writes_before = len(audit.write_invocations())

    recorder = ApprovalRecorder(decision_fn=approval_handler, trace=trace)
    agent: Agent[str, str] = Agent(
        name="minionprobe-patch",
        runtime=managed.runtime,
        instructions=PATCH_SYSTEM_PROMPT,
        tools=list(WRITE_SAFE_TOOLS),
        session_id=session_id,
    )

    if proposal.kind == "config_patch":
        tool_name = "apply_config_patch"
        patch_json = json.dumps(proposal.patch_updates, sort_keys=True)
        prompt = (
            f"Apply config patch using apply_config_patch to config_path={proposal.target_path} "
            f"with patch_json={patch_json} and create_backup=true."
        )
    else:
        tool_name = "write_repro_script"
        prompt = (
            f"Generate a repro script using write_repro_script at output_path={proposal.target_path} "
            f"with title '{proposal.summary}'."
        )

    if trace is not None:
        trace.emit(
            "patch.start",
            session_id=agent.session_id,
            data={"proposal_id": proposal.proposal_id, "tool_name": tool_name, "target_path": proposal.target_path},
        )

    def _on_delta(delta: object) -> None:
        if trace is not None:
            trace.emit("turn.delta", session_id=agent.session_id, data=summarize_delta_event(delta))

    result = agent.run_stream(
        prompt,
        on_delta=_on_delta,
        approval_callback=recorder,
    )

    writes_after = len(audit.write_invocations())
    applied = writes_after > writes_before
    approval_requested = len(recorder.records) > 0
    approved = any(r["approved"] for r in recorder.records)

    note = (
        "Operator approved WRITE_SAFE tool; change applied."
        if applied
        else (
            "Operator rejected WRITE_SAFE tool; OpenMinion ActionPolicy blocked execution (safe no-op)."
            if approval_requested and not approved
            else "Tool did not execute a write."
        )
    )

    exec_result = PatchExecutionResult(
        proposal_id=proposal.proposal_id,
        tool_name=tool_name,
        target_path=proposal.target_path,
        approval_requested=approval_requested,
        approved=approved,
        applied=applied,
        reply_text=result.text,
        run_id=result.run_id,
        session_id=result.session_id,
        note=note,
    )
    if trace is not None:
        trace.emit(
            "patch.complete",
            session_id=result.session_id,
            run_id=result.run_id,
            data=exec_result.model_dump(),
        )
    return exec_result
