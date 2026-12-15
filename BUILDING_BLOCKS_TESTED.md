# OpenMinion 0.1 — Building Blocks Tested

This document records empirical findings from building **MinionProbe** on **`openminion==0.1.27`** (PyPI) and stress-testing its core SDK building blocks across Python `3.14.3` and Python `3.13.5`.

## Test Environment

| Component | Exact Version / Details |
|---|---|
| `openminion` (PyPI) | **`0.1.27`** (`Requires-Python: >=3.11`) |
| Primary MinionProbe Runtime | **CPython `3.13.5`** (`uv` venv, macOS arm64 / Darwin) |
| Compatibility Probe Runtime | **CPython `3.14.3`** (`uv` venv, macOS arm64 / Darwin) |
| Key Dependencies | `pydantic==2.14.4`, `sqlalchemy==2.1.10`, `aiosqlite==0.22.1`, `httpx==0.29.0`, `typer==0.29.3`, `rich==15.0.0` |
| Providers Tested | `openai` (custom `base_url` local HTTP server speaking `/v1/chat/completions` JSON + SSE), `echo`; config & schema auditing verified for `ollama` and `cortensor` |

---

## Building-Block Evaluation Matrix

| # | OpenMinion 0.1 Building Block | Surface Tested | Verdict | Key Finding |
|---|---|---|---|---|
| 1 | Package install & Python 3.14 compatibility | `uv pip install openminion`, `openminion --help`, `APIRuntime`, `@tool` | **Works w/ caveat** | Installs & runs on 3.14.3, but `@tool` hits a PEP 649 `NameError` bug on `TYPE_CHECKING`-only return annotations (see Bug #1). |
| 2 | Lazy top-level API & `APIRuntime` bootstrap | `openminion.__init__`, `APIRuntime.from_config_path()`, `runtime_posture()`, `close()` | **Works w/ rough edges** | Clean facade, but eagerly imports & registers 35+ built-in tool families even when `Agent(tools=[...])` restricts tools. |
| 3 | `@openminion.tool` decorator & risk scopes | `@tool(min_scope="READ_ONLY", idempotent=True)` & `@tool(min_scope="WRITE_SAFE", idempotent=False)` | **Strong** | Automatic Pydantic schema generation, run-scoped registration/unregistration, clean risk mapping. |
| 4 | ActionPolicy & `approval_callback` gate | `PolicyCtl`, `policy.db`, `Agent.run_stream(..., approval_callback=...)` | **Strong (1 config bug)** | `READ_ONLY` runs without prompting; `WRITE_SAFE` invokes callback and fails closed immediately on denial (safe no-op). Invalid `action_policy.mode` silently coerces (Bug #3). |
| 5 | Durable SQLite sessions & `resume=True` | `Agent(session_id=...)`, `run_stream(..., resume=True)`, SQLite DB audit | **Strong (DB sprawl)** | Multi-turn token recall across `resume=True` works reliably; all DBs pass `PRAGMA integrity_check`, but a fresh runtime creates 17 SQLite DBs (including two `memory.db` files). |
| 6 | Typed structured outputs (`output_type`) | `Agent(output_type=AgentDiagnosisOutput)`, `AgentOutputValidationError` | **Works w/ bug** | Works when JSON is the sole/first object, but OpenMinion's `<agent_name>:` prefix forces fallback to `_extract_json_object()`, which breaks when prose contains any earlier JSON snippet (Bug #2). |
| 7 | Streaming phase telemetry (`on_delta`) | `Agent.run_stream(..., on_delta=...)` | **Strong** | Emits structured `openminion.phase-status.v1` events (`preparing_turn`, `executing`, `brain.closure_gate.*`, `completed`), ideal for JSONL traces. |
| 8 | BrainRunner Closure Gate Judge | Multi-tool turn (`inspect_project_config` + `inspect_sqlite_databases`) | **Rough edge** | Runs an internal LLM `ClosureJudgment` JSON check after multi-tool turns; if a model doesn't strictly emit `ClosureJudgment` JSON, the entire turn fails even after tools succeeded. |
| 9 | OpenAI / Cortensor providers & error handling | `OpenAIProviderConfig` (custom `base_url`), `CortensorProviderConfig`, HTTP 500 | **Strong** | Native tool calling works cleanly over custom `base_url`; HTTP 500 cleanly raises `openminion.ProviderError`; built-in `cortensor` config is thorough. |
| 10 | CLI (`config init`, `doctor`, `run`) vs Python API | `openminion --home-root ... config init --provider echo` | **Rough edge** | `config init` defaults to `process_mode: "daemon"` + `daemon_auto_start: true`, causing slow/stalled CLI runs in sandboxed/headless environments compared to embedded `APIRuntime`. |

---

## Detailed Evidence & Sanitized Logs

### 1. Python 3.14.3 vs 3.13.5 Compatibility
- **Install test:** `uv venv --python 3.14 && uv pip install openminion` resolved 42 packages and installed `openminion==0.1.27` with exit code `0`.
- **Runtime smoke test (Python 3.14.3):** `APIRuntime.from_config_path(...)` + `Agent.run('hello from python api')` succeeded with `run_id=9d467b126f9f46929f4a20ec90e14332` and reply `openminion: hello from python api`.
- **PEP 649 failure on Python 3.14.3:** Decorating a function with a `TYPE_CHECKING`-only return type annotation without `from __future__ import annotations` failed immediately at decoration time:
  ```text
  NameError: name 'OnlyForTypeCheck' is not defined
  ```
  Root cause & tested fix patch are documented in [`BUG_REPORTS_AND_FIXES.md`](BUG_REPORTS_AND_FIXES.md#bug-1-openminiontool-crashes-with-nameerror-on-python-314-pep-649-for-type_checking-only-returnvariadic-annotations).

### 2. Eager Built-In Tool Bootstrap & Dual Memory Migrations
During `APIRuntime.from_config_path()` startup on a fresh `--home-root`, OpenMinion logged registration of **35+ built-in tool families** even before any `Agent` was created:
```text
INFO openminion.modules.tool.bootstrap: Browser Playwright: registered via REGISTRAR (openminion.tools.browser.providers.playwright)
INFO openminion.modules.tool.bootstrap: PinchTab: registered via REGISTRAR (openminion.tools.browser.providers.pinchtab)
INFO openminion.modules.tool.bootstrap: Kubernetes operations: registered via REGISTRAR (openminion.tools.k8s)
INFO openminion.modules.tool.bootstrap: IaC planning: registered via REGISTRAR (openminion.tools.iac)
INFO openminion.modules.tool.bootstrap: Security scanning: registered via REGISTRAR (openminion.tools.security)
...
```
Inspecting the resulting `.openminion/` directory after a single `echo` turn revealed **17 SQLite databases**:
`state/openminion.db`, `state/brain/brain.db`, `state/brain/memory.db`, `state/brain/sessions.db`, `memory/memory.db`, `memory/memory.audit.db`, `identity/identity.db`, `skill/skills.db`, `authored_tools/store.sqlite`, `task/task.db`, `ops/plans.db`, `ops/jobs.db`, `ops/evidence.db`, `artifact/index.db`, `telemetry/telemetry.db`, `retrieve/retrieve.db`, `policy/policy.db`.

Because both `.openminion/memory/memory.db` and `.openminion/state/brain/memory.db` exist, SQLite memory migrations `v1_baseline` through `v10_capture_bundle_receipts` ran **twice** (once at runtime init, again on the first turn).

### 3. ActionPolicy Human-in-the-Loop Gating (Approve vs. Reject)
Under `action_policy.mode = "ask"` and `allow_read_only_without_prompt = true`:
- **Read-only diagnostic tools** (`@tool(min_scope="READ_ONLY", idempotent=True)`): executed with `approval_requested=False`.
- **Rejected write** (`apply_config_patch` and `write_repro_script`, `@tool(min_scope="WRITE_SAFE", idempotent=False)` with `approval_callback` returning `False`):
  - OpenMinion immediately invoked `approval_callback(tool_name, args, approval_id)`.
  - On `False`, `BrainRunner` returned `Confirmation denied. The action was not run.` without executing the tool handler and without making another LLM round-trip.
  - Verified byte-for-byte that target `agents.json` was untouched and no `.bak` file was created (`File unchanged after rejection: True`).
- **Approved write** (`approval_callback` returning `True`):
  - OpenMinion created a single-use policy grant in `policy/policy.db`, executed `apply_config_patch`, created `agents.json.bak`, and healed all 4 findings (`BROKEN` -> `HEALTHY`, findings `4 -> 0`).

### 4. BrainRunner Closure Gate Judge Behavior
During multi-tool diagnostic turns (`inspect_project_config` + `inspect_sqlite_databases`), `Agent.run_stream(..., on_delta=...)` captured OpenMinion's internal closure-gate sequence:
```json
{"event_type": "turn.delta", "data": {"source_event": "brain.closure_gate.started", "detail_code": "closure_gate"}}
```
When the upstream model failed to emit valid `ClosureJudgment` JSON (`{"satisfied": true, "next_action": "close", "final_answer": "..."}`), OpenMinion aborted the turn with:
```text
minionprobe: [act] closure judgment unavailable; turn marked unverified and stopped. Inspect the closure judge before retrying; earlier tool side effects may exist.
```
Once the model returned valid `ClosureJudgment` JSON, the turn completed cleanly and `Agent(output_type=AgentDiagnosisOutput)` validated the structured output.

### 5. Durable SQLite Session Resume & Provider Error Handling
- **Session resume (`durable_session_resume`):** Turn 1 stored `CORTENSOR-PROBE-42` under `session_id="minionprobe-regress-resume-session"`. Turn 2 called `agent.run_stream(..., resume=True)` and OpenMinion rehydrated turn 1 from SQLite so the model recalled `CORTENSOR-PROBE-42` accurately.
- **Provider errors (`upstream_provider_http_500`):** Returning HTTP `500` from the OpenAI-compatible server cleanly raised public `openminion.ProviderError` without hanging or corrupting session state.
