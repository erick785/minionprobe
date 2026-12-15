"""Deterministic local OpenAI-compatible HTTP server for offline tests & demos.

Runs a real HTTP server speaking OpenAI `/v1/chat/completions` (both JSON and
SSE streaming) so MinionProbe tests exercise OpenMinion 0.1's genuine HTTP
OpenAI adapter, native tool calling, ActionPolicy confirmation gating, durable
SQLite session resume, structured output validation, and error/timeout handling
without requiring external API keys.
"""

from __future__ import annotations

import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text") or ""))
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(parts)
    return str(content or "")


def _available_tools_map(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    mapping: dict[str, dict[str, Any]] = {}
    for entry in payload.get("tools") or []:
        if not isinstance(entry, dict):
            continue
        fn = entry.get("function")
        if isinstance(fn, dict) and fn.get("name"):
            mapping[str(fn["name"])] = fn
    return mapping


def _last_user_and_tool_messages(
    messages: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]], list[str]]:
    all_user_texts: list[str] = []
    tool_msgs: list[dict[str, Any]] = []
    for msg in messages:
        role = msg.get("role")
        if role == "user":
            all_user_texts.append(_extract_text(msg.get("content")))
        elif role == "tool":
            tool_msgs.append(msg)
    last_user = all_user_texts[-1] if all_user_texts else ""
    return last_user, tool_msgs, all_user_texts


def _extract_path_arg(prompt: str) -> str:
    patterns = [
        r"(?:config_path|target_path|output_path|project_dir)\s*=\s*([^\s,\n]+)",
        r"path\s*:\s*([^\s,\n]+)",
        r"(/[^\s'\"`]+)",
    ]
    for pat in patterns:
        match = re.search(pat, prompt)
        if match:
            return match.group(1).rstrip(".,;:")
    return "."


def _extract_json_block(prompt: str) -> str:
    decoder = json.JSONDecoder()
    for idx, ch in enumerate(prompt):
        if ch != "{":
            continue
        try:
            obj, end = decoder.raw_decode(prompt[idx:])
            if isinstance(obj, dict):
                return prompt[idx : idx + end]
        except json.JSONDecodeError:
            continue
    return '{"action_policy": {"mode": "ask"}}'


def _build_structured_diagnosis_json(text: str) -> str:
    status = (
        "broken"
        if '"severity": "error"' in text
        or '"config_valid": false' in text
        or "ACTION_POLICY_INVALID_MODE" in text
        else ("degraded" if '"severity": "warning"' in text else "healthy")
    )
    issues: list[str] = []
    for m in re.finditer(r'"code"\s*:\s*"([A-Z0-9_]+)"', text):
        code = m.group(1)
        if code not in issues:
            issues.append(code)
    return json.dumps(
        {
            "status": status,
            "summary": f"Diagnosed OpenMinion project via read-only tools ({len(issues)} issue code(s) detected).",
            "top_issues": issues[:5],
            "recommended_actions": (
                ["Run `minionprobe patch` with operator approval to repair invalid or unsafe settings."]
                if issues
                else ["Project configuration and SQLite state look healthy."]
            ),
            "tools_used": ["inspect_project_config", "inspect_sqlite_databases"],
        }
    )


def _decide_response(
    payload: dict[str, Any],
) -> tuple[int, dict[str, Any] | None, list[dict[str, Any]] | None, str]:
    """Return (http_status, error_body, tool_calls, assistant_text)."""
    messages = payload.get("messages") or []
    tools_map = _available_tools_map(payload)
    tool_names = set(tools_map.keys())
    last_user, tool_results, all_users = _last_user_and_tool_messages(messages)
    combined_user = "\n".join(all_users)
    lower_user = combined_user.lower()
    full_prompt_text = "\n".join(_extract_text(m.get("content")) for m in messages)

    # 0. OpenMinion BrainRunner internal structured-output calls (submit_output tool)
    if "submit_output" in tools_map:
        params = tools_map["submit_output"].get("parameters") or {}
        props = set((params.get("properties") or {}).keys())

        if "satisfied" in props:
            if "[structured_diagnosis]" in full_prompt_text or "AgentDiagnosisOutput" in full_prompt_text:
                final_answer = _build_structured_diagnosis_json(full_prompt_text)
            elif '"applied": true' in full_prompt_text.lower() or "write_repro_script" in full_prompt_text:
                final_answer = "Approved write tool executed successfully."
            else:
                final_answer = "Diagnostic tools completed and all requested checks finished."

            out_obj: dict[str, Any] = {
                "satisfied": True,
                "reason": "Requested tools executed and produced complete observations.",
                "next_action": "close",
                "final_answer": final_answer,
                "memory_use_refs": [],
                "mutation_claimed": False,
            }
        elif "time_sensitive" in props:
            out_obj = {
                "intent": "diagnose",
                "domain": "general",
                "time_sensitive": False,
                "needs_live_data": False,
                "needs_sources": False,
                "needs_exact_date": False,
                "answer_mode": "direct",
                "reason": "Local diagnostic inspection does not require live web data.",
                "confidence": 0.95,
            }
        else:
            out_obj = {"status": "ok"}

        return (200, None, None, json.dumps(out_obj))

    # 1. Explicit fault-injection markers for regression testing
    if "[TRIGGER_HTTP_500]" in last_user:
        return (
            500,
            {"error": {"message": "Simulated upstream 500 provider failure", "type": "server_error"}},
            None,
            "",
        )

    if "[TRIGGER_SLOW_RESPONSE]" in last_user:
        time.sleep(3.5)
        return 200, None, None, "Delayed response completed."

    if "[TRIGGER_MALFORMED_TOOL_ARGS]" in last_user and not tool_results:
        chosen = (
            "inspect_runtime_environment"
            if "inspect_runtime_environment" in tool_names
            else (sorted(tool_names)[0] if tool_names else "inspect_project_config")
        )
        return (
            200,
            None,
            [
                {
                    "id": "call_malformed_1",
                    "type": "function",
                    "function": {
                        "name": chosen,
                        "arguments": "{not-valid-json",
                    },
                }
            ],
            "",
        )

    # 2. If tool results already returned on this turn, synthesize final answer
    if tool_results:
        combined_tool_text = "\n".join(_extract_text(m.get("content")) for m in tool_results)
        lower_tools = combined_tool_text.lower()

        if "confirmation denied" in lower_tools or "denied" in lower_tools or "not run" in lower_tools:
            return (
                200,
                None,
                None,
                "Write operation was rejected by operator approval policy. Safe no-op confirmed; no files were modified.",
            )

        if '"applied": true' in lower_tools:
            return (
                200,
                None,
                None,
                f"Approved write completed successfully. Tool result: {combined_tool_text[:300]}",
            )

        if "return json matching agentdiagnosisoutput" in lower_user or "[structured_diagnosis]" in lower_user:
            return 200, None, None, _build_structured_diagnosis_json(combined_tool_text)

        return (
            200,
            None,
            None,
            f"Diagnostic complete based on tool observations. Summary: {combined_tool_text[:500]}",
        )

    # 3. WRITE_SAFE tool invocation: apply_config_patch
    if (
        "apply_config_patch" in tool_names
        and ("apply_config_patch" in lower_user or "patch config" in lower_user or "apply config patch" in lower_user)
    ):
        cfg_path = _extract_path_arg(last_user)
        patch_str = _extract_json_block(last_user)
        return (
            200,
            None,
            [
                {
                    "id": "call_patch_1",
                    "type": "function",
                    "function": {
                        "name": "apply_config_patch",
                        "arguments": json.dumps(
                            {
                                "config_path": cfg_path,
                                "patch_json": patch_str,
                                "create_backup": True,
                            }
                        ),
                    },
                }
            ],
            "",
        )

    # 4. WRITE_SAFE tool invocation: write_repro_script
    if "write_repro_script" in tool_names and (
        "write_repro_script" in lower_user or "repro script" in lower_user
    ):
        out_path = _extract_path_arg(last_user)
        return (
            200,
            None,
            [
                {
                    "id": "call_repro_1",
                    "type": "function",
                    "function": {
                        "name": "write_repro_script",
                        "arguments": json.dumps(
                            {
                                "output_path": out_path,
                                "script_title": "OpenMinion Diagnostic Repro",
                                "script_body": (
                                    "import openminion\n"
                                    "print('OpenMinion version:', openminion.__version__)\n"
                                ),
                            }
                        ),
                    },
                }
            ],
            "",
        )

    # 5. READ_ONLY tool invocations
    if "inspect_project_config" in tool_names and (
        "diagnose" in lower_user or "inspect_project_config" in lower_user or "audit" in lower_user
    ):
        proj_dir = _extract_path_arg(last_user)
        calls: list[dict[str, Any]] = [
            {
                "id": "call_cfg_1",
                "type": "function",
                "function": {
                    "name": "inspect_project_config",
                    "arguments": json.dumps({"project_dir": proj_dir}),
                },
            }
        ]
        if "inspect_sqlite_databases" in tool_names:
            calls.append(
                {
                    "id": "call_db_2",
                    "type": "function",
                    "function": {
                        "name": "inspect_sqlite_databases",
                        "arguments": json.dumps({"project_dir": proj_dir}),
                    },
                }
            )
        return 200, None, calls, ""

    if "inspect_runtime_environment" in tool_names and (
        "environment" in lower_user or "sdk version" in lower_user or "python version" in lower_user
    ):
        return (
            200,
            None,
            [
                {
                    "id": "call_env_1",
                    "type": "function",
                    "function": {
                        "name": "inspect_runtime_environment",
                        "arguments": "{}",
                    },
                }
            ],
            "",
        )

    # 6. Durable session recall (multi-turn / resume=True verification)
    last_lower = last_user.lower()
    if "what diagnostic token" in last_lower or "recall diagnostic token" in last_lower:
        # Search entire conversation history supplied by OpenMinion session resume
        full_history = "\n".join(_extract_text(m.get("content")) for m in messages[:-1])
        match = re.search(
            r"(?:remember diagnostic token:|stored diagnostic token)\s*([A-Za-z0-9_\-]+)",
            full_history,
            re.IGNORECASE,
        )
        if match:
            return 200, None, None, f"Recalled diagnostic token from resumed session: {match.group(1)}"
        return 200, None, None, "No diagnostic token found in prior session history."

    if "remember diagnostic token:" in last_lower:
        match = re.search(r"remember diagnostic token:\s*([^\s]+)", last_user, re.IGNORECASE)
        token = match.group(1) if match else "UNKNOWN"
        return 200, None, None, f"Stored diagnostic token {token} in session context."

    # 6b. Answer-only closure when tools are stripped after tool execution
    if not tool_names and (
        "[structured_diagnosis]" in lower_user
        or "return json matching agentdiagnosisoutput" in lower_user
    ):
        return 200, None, None, _build_structured_diagnosis_json(full_prompt_text)

    # 7. Edge-case / general prompt fallback
    preview = last_user.strip()[:120]
    return 200, None, None, f"MinionProbe mock acknowledged prompt cleanly: {preview}"


class MockOpenAIServer:
    """Context-managed local OpenAI-compatible HTTP server."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        if self._server is None:
            raise RuntimeError("MockOpenAIServer has not been started")
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}/v1"

    def start(self) -> "MockOpenAIServer":
        outer = self

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def do_GET(self) -> None:  # noqa: N802
                if self.path.rstrip("/").endswith("/models"):
                    body = json.dumps(
                        {"object": "list", "data": [{"id": "minionprobe-mock-1", "object": "model"}]}
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    payload = json.loads(raw.decode("utf-8"))
                except json.JSONDecodeError:
                    payload = {}

                with outer._lock:
                    outer.requests.append(payload)

                status, err_body, tool_calls, text = _decide_response(payload)
                if status != 200:
                    body = json.dumps(err_body or {"error": {"message": "error"}}).encode("utf-8")
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return

                model = str(payload.get("model") or "minionprobe-mock-1")
                want_stream = bool(payload.get("stream", False))

                if want_stream:
                    chunks: list[dict[str, Any]] = []
                    if tool_calls:
                        stream_tcs = []
                        for idx, tc in enumerate(tool_calls):
                            stream_tcs.append(
                                {
                                    "index": idx,
                                    "id": tc["id"],
                                    "type": "function",
                                    "function": {
                                        "name": tc["function"]["name"],
                                        "arguments": tc["function"]["arguments"],
                                    },
                                }
                            )
                        chunks.append(
                            {
                                "id": "chatcmpl-mock-stream",
                                "object": "chat.completion.chunk",
                                "created": int(time.time()),
                                "model": model,
                                "choices": [
                                    {
                                        "index": 0,
                                        "delta": {"role": "assistant", "tool_calls": stream_tcs},
                                        "finish_reason": None,
                                    }
                                ],
                            }
                        )
                        chunks.append(
                            {
                                "id": "chatcmpl-mock-stream",
                                "object": "chat.completion.chunk",
                                "created": int(time.time()),
                                "model": model,
                                "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}],
                            }
                        )
                    else:
                        chunks.append(
                            {
                                "id": "chatcmpl-mock-stream",
                                "object": "chat.completion.chunk",
                                "created": int(time.time()),
                                "model": model,
                                "choices": [
                                    {
                                        "index": 0,
                                        "delta": {"role": "assistant", "content": text},
                                        "finish_reason": None,
                                    }
                                ],
                            }
                        )
                        chunks.append(
                            {
                                "id": "chatcmpl-mock-stream",
                                "object": "chat.completion.chunk",
                                "created": int(time.time()),
                                "model": model,
                                "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                            }
                        )

                    sse_payload = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
                    encoded = sse_payload.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Content-Length", str(len(encoded)))
                    self.end_headers()
                    self.wfile.write(encoded)
                    return

                message: dict[str, Any] = {"role": "assistant"}
                finish_reason = "stop"
                if tool_calls:
                    message["content"] = None
                    message["tool_calls"] = tool_calls
                    finish_reason = "tool_calls"
                else:
                    message["content"] = text

                response_obj = {
                    "id": "chatcmpl-mock-1",
                    "object": "chat.completion",
                    "created": int(time.time()),
                    "model": model,
                    "choices": [
                        {
                            "index": 0,
                            "message": message,
                            "finish_reason": finish_reason,
                        }
                    ],
                    "usage": {"prompt_tokens": 32, "completion_tokens": 16, "total_tokens": 48},
                }
                body = json.dumps(response_obj).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def __enter__(self) -> "MockOpenAIServer":
        return self.start()

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.stop()
