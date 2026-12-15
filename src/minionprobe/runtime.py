"""Managed OpenMinion 0.1 APIRuntime session, tracing, and operator approval helpers."""

from __future__ import annotations

import json
import logging
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator

from openminion import APIRuntime

from minionprobe.config import ProbeProviderSettings, write_openminion_runtime_config
from minionprobe.mock_server import MockOpenAIServer
from minionprobe.models import TraceEvent

ApprovalHandler = Callable[[str, dict[str, Any], str], bool]


class JsonlTraceWriter:
    """Append-only JSONL execution trace writer."""

    def __init__(self, path: Path | None) -> None:
        self.path = path
        self.events: list[TraceEvent] = []
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text("", encoding="utf-8")

    def emit(
        self,
        event_type: str,
        *,
        case_id: str | None = None,
        step_index: int | None = None,
        session_id: str | None = None,
        run_id: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> TraceEvent:
        event = TraceEvent(
            event_type=event_type,
            case_id=case_id,
            step_index=step_index,
            session_id=session_id,
            run_id=run_id,
            data=data or {},
        )
        self.events.append(event)
        if self.path is not None:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(event.model_dump_json() + "\n")
        return event


@dataclass
class ApprovalRecorder:
    """Wraps an operator approval callback and records every confirmation decision."""

    decision_fn: ApprovalHandler
    records: list[dict[str, Any]] = field(default_factory=list)
    trace: JsonlTraceWriter | None = None
    case_id: str | None = None
    step_index: int | None = None

    def __call__(self, tool_name: str, args: dict[str, Any], approval_id: str) -> bool:
        approved = bool(self.decision_fn(tool_name, args, approval_id))
        entry = {
            "tool_name": tool_name,
            "args": args,
            "approval_id": approval_id,
            "approved": approved,
        }
        self.records.append(entry)
        if self.trace is not None:
            self.trace.emit(
                "approval.decision",
                case_id=self.case_id,
                step_index=self.step_index,
                data=entry,
            )
        return approved


@dataclass
class ManagedProbeRuntime:
    """Active OpenMinion APIRuntime plus its isolated home root and provider metadata."""

    runtime: APIRuntime
    home_root: Path
    config_path: Path
    settings: ProbeProviderSettings
    mock_server: MockOpenAIServer | None = None


def _silence_noisy_sdk_loggers() -> None:
    """Keep CLI output crisp while keeping warnings/errors visible."""
    for name in (
        "openminion",
        "alembic",
        "httpx",
        "httpcore",
    ):
        logging.getLogger(name).setLevel(logging.WARNING)


def summarize_delta_event(delta: object) -> dict[str, Any]:
    """Convert an OpenMinion progress/delta event into a JSON-serializable dict."""
    if isinstance(delta, dict):
        return {str(k): str(v)[:300] for k, v in delta.items()}
    if hasattr(delta, "model_dump"):
        try:
            dumped = delta.model_dump(mode="json")  # type: ignore[attr-defined]
            if isinstance(dumped, dict):
                return dumped
        except Exception:
            pass
    event_type = getattr(delta, "event_type", None) or getattr(delta, "type", None) or type(delta).__name__
    payload: dict[str, Any] = {"kind": str(event_type)}
    for attr in ("phase", "tool_name", "message", "text", "delta", "status"):
        val = getattr(delta, attr, None)
        if val is not None:
            payload[attr] = str(val)[:300]
    if len(payload) == 1:
        payload["repr"] = repr(delta)[:300]
    return payload


@contextmanager
def open_probe_runtime(
    *,
    settings: ProbeProviderSettings | None = None,
    use_mock: bool = False,
    home_root: Path | None = None,
    action_policy_mode: str = "ask",
    quiet_logs: bool = True,
) -> Iterator[ManagedProbeRuntime]:
    """Context manager that boots an isolated OpenMinion 0.1 APIRuntime and closes it cleanly."""
    if quiet_logs:
        _silence_noisy_sdk_loggers()

    mock_server: MockOpenAIServer | None = None
    temp_dir: tempfile.TemporaryDirectory[str] | None = None

    try:
        if use_mock:
            mock_server = MockOpenAIServer().start()
            effective_settings = ProbeProviderSettings(
                provider="openai",
                model="minionprobe-mock-1",
                base_url=mock_server.base_url,
                api_key="mock-local-key",
                api_key_env="OPENAI_API_KEY",
                timeout_seconds=30,
                is_mock=True,
            )
        else:
            if settings is None:
                raise ValueError("Either `settings` or `use_mock=True` must be provided.")
            effective_settings = settings

        if home_root is None:
            temp_dir = tempfile.TemporaryDirectory(prefix="minionprobe-om-")
            resolved_home = Path(temp_dir.name)
        else:
            resolved_home = home_root.expanduser().resolve()
            resolved_home.mkdir(parents=True, exist_ok=True)

        config_path = write_openminion_runtime_config(
            home_root=resolved_home,
            settings=effective_settings,
            action_policy_mode=action_policy_mode,
        )

        runtime = APIRuntime.from_config_path(
            str(config_path),
            home_root=resolved_home,
            logging_mode="interactive",
        )
        try:
            yield ManagedProbeRuntime(
                runtime=runtime,
                home_root=resolved_home,
                config_path=config_path,
                settings=effective_settings,
                mock_server=mock_server,
            )
        finally:
            runtime.close()
    finally:
        if mock_server is not None:
            mock_server.stop()
        if temp_dir is not None:
            temp_dir.cleanup()
